"""Build the English localization layer offline from committed raw snapshots.

Usage:  uv run python scripts/build_localization.py

Inputs (never modified):
* data/raw/tencent_lrlib/<version>/   official Chinese hero, item ("equip") and rune data
* data/raw/wildrift_site/en-us/<date>/ official English champion + ability text (Riot WR site)
* data/champions, data/items, data/runes   project records (English item/rune names are
  hand-entered and unsourced)

Outputs:
* data/localization/en_us.json
* data/verification/localization_report.json, docs/LOCALIZATION_COVERAGE.md

Source hierarchy (first available wins; nothing is machine-translated):
1. Official Riot Wild Rift English text (champion name/title, ability names + descriptions).
2. Project records linked to an official Tencent id by a documented rule
   (status ``matched_unverified``): items by identical stat signature, runes by the English
   words in the official icon file name. Only one-to-one matches are accepted.
3. Otherwise ``missing``: the original Chinese is kept and shown.

Reviewed annotations (hand-maintained, each with official evidence) are read from
data/localization/reviews.json: official English descriptions known to be outdated are kept
but flagged (``en_description_outdated``) and are not displayed.
"""

from __future__ import annotations

from collections import Counter
from datetime import date
import html
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT_PATH = DATA / "localization" / "en_us.json"
REPORT_JSON = DATA / "verification" / "localization_report.json"
REPORT_MD = ROOT / "docs" / "LOCALIZATION_COVERAGE.md"
SLOTS = ("passive", "q", "w", "e", "r")

# Tencent equip stat field -> (project StatBlock field, divisor). Derived from records whose
# values are known on both sides (e.g. magicAttack 200000 = +20 AP, critRate 2500 = 25%).
EQUIP_STATS: dict[str, tuple[str, float]] = {
    "ad": ("attack_damage", 1e4),
    "magicAttack": ("ability_power", 1e4),
    "hp": ("health", 1e4),
    "armor": ("armor", 1e4),
    "magicBlock": ("magic_resist", 1e4),
    "critRate": ("crit_chance", 1e4),
    "attackSpeed": ("attack_speed", 1e4),
    "moveSpeed": ("move_speed_flat", 100.0),
    "moveRate": ("move_speed_pct", 1e4),
    "mp": ("mana", 1e4),
    "armorPene": ("flat_armor_pen", 1e4),
    "armorPeneRate": ("pct_armor_pen", 1e4),
    "magicPene": ("flat_magic_pen", 1e4),
    "magicPeneRate": ("pct_magic_pen", 1e4),
    "ductRate": ("tenacity", 1e4),
}
# Third pass (D-027): items the stat signature cannot link, because several records share the
# same stats or a 7.3g/7.3h patch changed them since the snapshot. Linked by the official record's
# passive text, read by hand (not an authoritative translation). Each entry: equipId, evidence.
MANUAL_ITEM_LINKS: dict[str, tuple[str, str]] = {
    "berserkers_greaves": ("2403", "锋愈 heal on hit; AS differs by the 7.3g change (35% -> 30%)"),
    "gunmetal_greaves": ("2412", "Tier 3 of 2403, 诺克萨斯的步法 MS on hit; AS differs by the 7.3g change"),
    "harmonic_echo": ("2155", "和声 shares heals/shields with a second ally; AP differs by the 7.3g change"),
    "ionian_boots_of_lucidity": ("2407", "召唤 summoner spell haste, 15 ability haste"),
    "crimson_lucidity": ("2415", "Tier 3 of 2407, 诺克萨斯的急速"),
    "gluttonous_greaves": ("2408", "均势 adaptive AD/AP and 转化 omnivamp (amounts are {0} placeholders)"),
    "immortal_treads": ("2416", "Tier 3 of 2408, 现在到永远 bonus damage above 50% HP"),
    "essence_reaver": ("2267", "咒刃 spellblade that restores mana, 20 ability haste"),
    "immortal_shieldbow": ("2279", "救主灵刃 low-HP shield"),
    "navori_quickblades": ("2271", "灵巧打击: attacks cut non-ultimate cooldowns by 15%"),
    "rapid_firecannon": ("2250", "神射手 energized attack with bonus range"),
    "runaans_hurricane": ("2251", "风怒 bolts at 2 nearby targets"),
    "oceanids_trident": ("2170", "强戈: ability damage reduces enemy shields"),
    "guinsoos_rageblade": ("2291", "怨怒 on-hit magic damage and 沸腾打击 stacking attack speed; AS differs by the 7.3g change"),
}

# Project stats with no Tencent field; ignored when comparing signatures.
_UNCOMPARABLE = {
    "ability_haste", "ultimate_haste", "mana_regen_pct", "health_regen_pct", "omnivamp",
    "lifesteal", "heal_and_shield_power", "bonus_crit_damage",
}
_EN_DMG = {"physical": r"physical damage", "magical": r"magic(al)? damage", "true": r"true damage"}
_ZH_DMG = {"physical": "物理伤害", "magical": "魔法伤害", "true": "真实伤害"}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _read(p: Path) -> object:
    return json.loads(p.read_text(encoding="utf-8"))


def _latest(root: Path, key: str) -> Path:
    mans = list(root.glob("**/manifest.json"))
    if not mans:
        raise FileNotFoundError(f"no snapshot under {root}")
    return max(mans, key=lambda p: _read(p)[key]).parent  # type: ignore[index]


def _clean_html(s: str) -> str:
    s = re.sub(r"<br\s*/?>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    return html.unescape(s).strip()


def _recase(official: str, reference: str | None) -> tuple[str, list[str]]:
    """Official site text is often upper case; borrow a reference's casing only if the letters match."""
    if reference and reference.upper() == official.upper():
        if reference != official:
            return reference, [f"casing from project record ({reference!r}); official text: {official!r}"]
        return official, []
    return official, []


def _equip_signature(e: dict[str, str]) -> dict[str, float]:
    sig: dict[str, float] = {}
    for k, (field, div) in EQUIP_STATS.items():
        v = int(e.get(k, "0") or 0)
        if v:
            sig[field] = round(v / div, 4)
    return sig


def _item_signature(item: dict[str, object]) -> dict[str, float]:
    sig: dict[str, float] = {}
    for k, v in dict(item.get("stats") or {}).items():  # type: ignore[arg-type]
        if k in _UNCOMPARABLE:
            continue
        val = sum(v) if isinstance(v, list) else float(v)
        if val:
            sig[k] = round(val, 4)
    return sig


def _one_to_one(pairs: dict[str, list[str]]) -> dict[str, str]:
    """Keep a -> b only if a has exactly one candidate b and b is claimed by exactly one a."""
    claims = Counter(b for bs in pairs.values() for b in bs)
    return {a: bs[0] for a, bs in pairs.items() if len(bs) == 1 and claims[bs[0]] == 1}


def build(
    *,
    tencent_dir: Path | None = None,
    site_dir: Path | None = None,
    data_dir: Path = DATA,
) -> tuple[dict[str, object], dict[str, object]]:
    tencent_dir = tencent_dir or _latest(data_dir / "raw" / "tencent_lrlib", "fetched_at_utc")
    site_dir = site_dir or _latest(data_dir / "raw" / "wildrift_site", "fetched_at_utc")
    t_manifest = _read(tencent_dir / "manifest.json")
    s_manifest = _read(site_dir / "manifest.json")
    metadata = _read(data_dir / "metadata.json")
    patch = str(metadata["patch_version"])  # type: ignore[index]
    t_version = "+".join(t_manifest["api_versions"])  # type: ignore[index]
    t_src = f"Tencent Wild Rift lrlib API version {t_version} (zh-CN), snapshot {tencent_dir.relative_to(ROOT).as_posix()}"
    s_date = str(s_manifest["fetched_at_utc"])[:10]  # type: ignore[index]
    s_src = f"wildrift.leagueoflegends.com/{s_manifest['locale']} (official Riot), snapshot {site_dir.relative_to(ROOT).as_posix()}"  # type: ignore[index]
    s_version = f"site content as of {s_date} (pages are not patch-stamped)"

    hero_list: dict[str, dict[str, object]] = _read(tencent_dir / "hero_list.js")["heroList"]  # type: ignore[index]
    champions = {p.stem: _read(p) for p in sorted((data_dir / "champions").glob("*.json"))}

    # champion id -> Tencent hero id (kit/champion sources first, then the official poster name)
    hero_of: dict[str, str] = {}
    for cid in champions:
        for src_file in (data_dir / "kits" / f"{cid}.json", data_dir / "champions" / f"{cid}.json"):
            if not src_file.exists():
                continue
            for s in _read(src_file).get("sources", []):  # type: ignore[union-attr]
                m = re.search(r"hero/(\d+)\.js", str(s))
                if m:
                    hero_of.setdefault(cid, m.group(1))
    poster_index = {
        _norm(re.sub(r"_\d+\.jpg$", "", str(h.get("poster", "")).rsplit("/", 1)[-1])): hid for hid, h in hero_list.items()
    }
    for cid, ch in champions.items():
        if cid not in hero_of:
            hid = poster_index.get(_norm(str(ch["name"]))) or poster_index.get(_norm(cid))  # type: ignore[index]
            if hid:
                hero_of[cid] = hid

    site_pages = {p.stem: _read(p) for p in sorted((site_dir / "champions").glob("*.json"))}
    page_of: dict[str, str] = {}
    by_name = {_norm(str(pg["characterMasthead"]["title"])): slug for slug, pg in site_pages.items()}  # type: ignore[index]
    for cid, ch in champions.items():
        slug = by_name.get(_norm(str(ch["name"]))) or (_norm(cid) in {_norm(s) for s in site_pages} and next(  # type: ignore[index]
            s for s in site_pages if _norm(s) == _norm(cid)
        ))
        if slug:
            page_of[cid] = str(slug)

    loc_champions: dict[str, dict[str, object]] = {}
    loc_abilities: dict[str, dict[str, object]] = {}
    for cid, ch in champions.items():
        hid = hero_of.get(cid)
        hero = hero_list.get(hid, {}) if hid else {}
        detail = _read(tencent_dir / "hero" / f"{hid}.js") if hid else {"spells": []}
        page = site_pages.get(page_of.get(cid, ""))
        zh_name, zh_title = hero.get("name"), hero.get("title")
        if page:
            mast = page["characterMasthead"]  # type: ignore[index]
            en_name, notes = _recase(str(mast["title"]), str(ch["name"]))  # type: ignore[index]
            en_title, tnotes = _recase(str(mast.get("subtitle") or ""), str(ch.get("title") or ""))  # type: ignore[union-attr]
            if ch.get("name") and _norm(str(ch["name"])) != _norm(en_name):  # type: ignore[index]
                notes.append(f"project record name {ch['name']!r} differs from the official name")  # type: ignore[index]
            loc_champions[cid] = {
                "id": cid, "kind": "champion", "internal_id": cid, "tencent_id": hid,
                "zh_name": zh_name, "zh_title": zh_title, "en_name": en_name, "en_title": en_title or None,
                "status": "official", "source": s_src, "source_version": s_version,
                "evidence": [f"page {page['url']}"], "notes": notes + tnotes,  # type: ignore[index]
            }
        else:
            loc_champions[cid] = {
                "id": cid, "kind": "champion", "internal_id": cid, "tencent_id": hid, "zh_name": zh_name,
                "zh_title": zh_title, "status": "missing", "source": t_src, "source_version": t_version,
                "notes": ["no official English page found"],
            }

        groups = (page["abilities"] or {}).get("groups", []) if page else []  # type: ignore[index,union-attr]
        spells = detail["spells"]  # type: ignore[index]
        for i, slot in enumerate(SLOTS):
            sp = spells[i] if i < len(spells) else {}
            zh_desc = " ".join(sp.get("detail") or []) or None
            key = f"{cid}.{slot}"
            entry: dict[str, object] = {
                "id": key, "kind": "ability", "internal_id": key,
                "tencent_id": f"{hid}:{slot}" if hid and sp else None,
                "zh_name": sp.get("name"), "zh_description": zh_desc, "notes": [],
            }
            if i < len(groups):
                g = groups[i]
                en_desc = _clean_html(str(((g.get("content") or {}).get("description") or {}).get("body") or "")) or None
                en_types = {t for t, p in _EN_DMG.items() if en_desc and re.search(p, en_desc.lower())}
                zh_types = {t for t, p in _ZH_DMG.items() if zh_desc and p in zh_desc}
                if en_types and zh_types and not (en_types & zh_types):
                    entry["notes"].append(  # type: ignore[union-attr]
                        f"official EN text names {sorted(en_types)} damage, official ZH tooltip names {sorted(zh_types)}"
                    )
                entry.update({
                    "en_name": str(g["label"]).strip(), "en_description": en_desc, "status": "official",
                    "source": s_src, "source_version": s_version,
                    "evidence": [f"ability {i + 1} of 5 on {page['url']} (site order passive, Q, W, E, R)"],  # type: ignore[index]
                })
            elif entry["zh_name"] or zh_desc:
                entry.update({"status": "missing", "source": t_src, "source_version": t_version})
            else:
                continue
            loc_abilities[key] = entry

    # ---- items ----------------------------------------------------------------------------
    equip: list[dict[str, str]] = _read(tencent_dir / "equip" / "equip.js")["equipList"]  # type: ignore[index]
    items: list[dict[str, object]] = _read(data_dir / "items" / "items.json")["items"]  # type: ignore[index]
    item_by_id = {str(i["id"]): i for i in items}
    cand: dict[str, list[str]] = {}
    for it in items:
        isig = _item_signature(it)
        if not isig:
            continue
        cand[str(it["id"])] = [e["equipId"] for e in equip if _equip_signature(e) == isig]
    item_match = _one_to_one(cand)
    # Second pass: the stat signature alone is ambiguous for several items (e.g. three 2650-gold
    # 25% crit / 40% AS / 4% MS items). Adding the price as a second independent field resolves
    # some of them; still one-to-one, and only among records the first pass left unlinked.
    equip_by_id = {e["equipId"]: e for e in equip}
    taken = set(item_match.values())
    cand2 = {
        iid: [t for t in ts if t not in taken and equip_by_id[t]["price"] == str(item_by_id[iid].get("cost"))]
        for iid, ts in cand.items() if iid not in item_match
    }
    item_match2 = _one_to_one({k: v for k, v in cand2.items() if v})
    item_match.update(item_match2)
    manual_evidence: dict[str, str] = {}
    taken = set(item_match.values())
    for iid, (eid, why) in MANUAL_ITEM_LINKS.items():
        if iid in item_by_id and iid not in item_match and eid in equip_by_id and eid not in taken:
            item_match[iid] = eid
            taken.add(eid)
            manual_evidence[iid] = f"linked by hand from the official passive text ({why}); not by stats (D-027)"
    equip_to_item = {v: k for k, v in item_match.items()}
    loc_items: dict[str, dict[str, object]] = {}
    for e in equip:
        eid = e["equipId"]
        zh_desc = "".join(e.get("description") or []).strip() or None  # type: ignore[arg-type]
        base = {"kind": "item", "tencent_id": eid, "zh_name": e["name"], "zh_description": zh_desc}
        iid = equip_to_item.get(eid)
        if iid:
            it = item_by_id[iid]
            notes = []
            if str(it.get("cost")) != e["price"]:
                notes.append(f"price differs: project {it.get('cost')} vs official {e['price']}")
            if iid in manual_evidence:
                o, mine = _equip_signature(e), _item_signature(it)
                diff = {k: (o.get(k, 0.0), mine.get(k, 0.0)) for k in sorted(set(o) | set(mine)) if o.get(k, 0.0) != mine.get(k, 0.0)}
                if diff:
                    notes.append(f"stats differ (official vs project): {diff}")
            desc = " ".join(str(p.get("description", "")) for p in it.get("passives", []) or []) or None  # type: ignore[union-attr]
            loc_items[iid] = {
                **base, "id": iid, "internal_id": iid, "en_name": it["name"], "en_description": desc,
                "status": "matched_unverified",
                "source": "data/items/items.json (hand-entered English, unsourced) linked to " + t_src,
                "source_version": f"{patch} / {t_version}",
                "evidence": [
                    manual_evidence[iid] if iid in manual_evidence else
                    f"identical comparable stats {_equip_signature(e)} and price {e['price']}; unique on both sides only with the price (second pass)"
                    if iid in item_match2 else f"identical comparable stats {_equip_signature(e)}; unique on both sides"
                ],
                "notes": notes,
            }
        else:
            loc_items[f"tencent_equip_{eid}"] = {
                **base, "id": f"tencent_equip_{eid}", "internal_id": None, "status": "missing",
                "source": t_src, "source_version": t_version,
                "notes": ["no one-to-one stat match with a project item record"],
            }
    for iid, it in item_by_id.items():
        if iid in loc_items:
            continue
        reason = "no comparable stats" if not cand.get(iid) and not _item_signature(it) else (
            "ambiguous stat match" if len(cand.get(iid, [])) > 1 or iid in cand and cand[iid] and iid not in item_match else "no stat match"
        )
        notes = [f"not linked to an official record: {reason}"]
        # Review queue only (never a mapping): unlinked official records with the same stat fields.
        isig = _item_signature(it)
        near = sorted(
            (e for e in equip if f"tencent_equip_{e['equipId']}" in loc_items and isig and set(_equip_signature(e)) == set(isig)),
            key=lambda e: (sum(_equip_signature(e)[k] != isig[k] for k in isig), e["price"] != str(it.get("cost")), e["equipId"]),
        )[:3]
        if near:
            notes.append("review candidates (same stat fields, not linked): " + ", ".join(
                f"{e['name']} [{e['equipId']}] {e['price']}g {_equip_signature(e)}" for e in near
            ))
        loc_items[iid] = {
            "id": iid, "kind": "item", "internal_id": iid, "tencent_id": None, "en_name": it["name"],
            "status": "unverified", "source": "data/items/items.json (hand-entered English, unsourced)",
            "source_version": patch, "notes": notes,
        }

    # ---- runes ----------------------------------------------------------------------------
    rune_raw: list[dict[str, str]] = _read(tencent_dir / "rune" / "rune.js")["runeList"]  # type: ignore[index]
    runes: list[dict[str, object]] = _read(data_dir / "runes" / "runes.json")["runes"]  # type: ignore[index]
    rune_by_id = {str(r["id"]): r for r in runes}

    def _icon_words(r: dict[str, str]) -> str:
        stem = r["iconPath"].rsplit("/", 1)[-1].rsplit(".", 1)[0]
        return _norm(re.sub(r"^[A-Za-z]+_", "", stem))

    rcand: dict[str, list[str]] = {}
    for rr in rune_raw:
        icon = _icon_words(rr)
        hits = [
            rid for rid, r in rune_by_id.items()
            if len(_norm(str(r["name"]))) >= 5 and len(icon) >= 5
            and (_norm(str(r["name"])) == icon or _norm(str(r["name"])) in icon or icon in _norm(str(r["name"])))
        ]
        rcand[rr["runeId"]] = hits
    rune_match = _one_to_one(rcand)
    loc_runes: dict[str, dict[str, object]] = {}
    for rr in rune_raw:
        tid = rr["runeId"]
        base = {"kind": "rune", "tencent_id": tid, "zh_name": rr["name"],
                "zh_description": (rr.get("detailInfo") or rr.get("description") or "").strip() or None}
        rid = rune_match.get(tid)
        if rid:
            r = rune_by_id[rid]
            desc = " ".join(str(p.get("description", "")) for p in r.get("passives", []) or []) or None  # type: ignore[union-attr]
            loc_runes[rid] = {
                **base, "id": rid, "internal_id": rid, "en_name": r["name"], "en_description": desc,
                "status": "matched_unverified",
                "source": "data/runes/runes.json (hand-entered English, unsourced) linked to " + t_src,
                "source_version": f"{patch} / {t_version}",
                "evidence": [f"official icon file {rr['iconPath'].rsplit('/', 1)[-1]!r} contains the name; unique on both sides"],
                "notes": [],
            }
        else:
            loc_runes[f"tencent_rune_{tid}"] = {
                **base, "id": f"tencent_rune_{tid}", "internal_id": None, "status": "missing",
                "source": t_src, "source_version": t_version,
                "notes": ["icon file name does not identify a project rune record one-to-one"],
            }
    for rid, r in rune_by_id.items():
        if rid not in loc_runes:
            loc_runes[rid] = {
                "id": rid, "kind": "rune", "internal_id": rid, "tencent_id": None, "en_name": r["name"],
                "status": "unverified", "source": "data/runes/runes.json (hand-entered English, unsourced)",
                "source_version": patch, "notes": ["not linked to an official record"],
            }

    # ---- reviewed annotations (hand-maintained, evidence required) ---------------------------
    reviews_path = data_dir / "localization" / "reviews.json"
    reviews = _read(reviews_path) if reviews_path.exists() else {}
    for key, rv in dict(reviews.get("ability_description_outdated", {})).items():  # type: ignore[union-attr]
        entry = loc_abilities[key]  # KeyError = a review for an unknown ability: fail loudly
        entry["en_description_outdated"] = True
        entry["evidence"] = list(entry.get("evidence", [])) + list(rv["evidence"])  # type: ignore[arg-type]
        entry["notes"].append("official EN description is outdated (not displayed): " + str(rv["summary"]))  # type: ignore[union-attr]

    loc = {
        "schema_version": 1,
        "locale": "en-US",
        "patch_version": patch,
        "sources": {
            "wildrift_site": {"description": "Official Riot Wild Rift website, champion pages (English).",
                              "authority": "official", "snapshot": site_dir.relative_to(ROOT).as_posix(), "version": s_version},
            "tencent_lrlib": {"description": "Official Tencent Wild Rift data API (Chinese source text and ids).",
                              "authority": "official_zh", "snapshot": tencent_dir.relative_to(ROOT).as_posix(), "version": t_version},
            "project_records": {"description": "Hand-entered English item/rune records in data/items, data/runes (no per-record source).",
                                "authority": "project_unverified", "snapshot": None, "version": patch},
        },
        "champions": dict(sorted(loc_champions.items())),
        "abilities": dict(sorted(loc_abilities.items())),
        "items": dict(sorted(loc_items.items())),
        "runes": dict(sorted(loc_runes.items())),
    }
    return loc, coverage(loc)


def coverage(loc: dict[str, object]) -> dict[str, object]:
    groups: dict[str, object] = {}
    missing_rows: list[dict[str, object]] = []
    for group in ("champions", "abilities", "items", "runes"):
        entries = loc[group]  # type: ignore[index]
        counts = Counter(e["status"] for e in entries.values())  # type: ignore[union-attr]
        groups[group] = {"total": len(entries), **{s: counts.get(s, 0) for s in ("official", "matched_unverified", "unverified", "missing")}}  # type: ignore[arg-type]
        for key, e in entries.items():  # type: ignore[union-attr]
            if e["status"] in ("missing", "unverified") or e.get("notes") or e.get("en_description_outdated"):
                missing_rows.append({"group": group, "id": key, "status": e["status"], "zh_name": e.get("zh_name"),
                                     "en_name": e.get("en_name"), "notes": e.get("notes", [])})
    return {"patch_version": loc["patch_version"], "groups": groups, "findings": missing_rows}


def render_markdown(report: dict[str, object]) -> str:
    lines = [
        "# Localization coverage (English)",
        "",
        "Generated by `scripts/build_localization.py`; do not edit by hand. "
        f"Patch {report['patch_version']}. Statuses: official / matched_unverified / unverified / missing "
        "(see `src/wr_damage_lab/localization/data.py`).",
        "",
        "| Group | Total | Official | Matched (unverified) | Unverified | Missing |",
        "|---|---|---|---|---|---|",
    ]
    for g, c in report["groups"].items():  # type: ignore[union-attr]
        lines.append(f"| {g} | {c['total']} | {c['official']} | {c['matched_unverified']} | {c['unverified']} | {c['missing']} |")
    lines += ["", "## Missing, unverified or annotated entries", "", "| Group | Id | Status | Chinese | English | Notes |", "|---|---|---|---|---|---|"]
    for r in report["findings"]:  # type: ignore[union-attr]
        notes = "; ".join(r["notes"]).replace("|", "/")
        lines.append(f"| {r['group']} | `{r['id']}` | {r['status']} | {r['zh_name'] or ''} | {r['en_name'] or ''} | {notes} |")
    return "\n".join(lines) + "\n"


def _dump(obj: object) -> str:
    return json.dumps(obj, indent=1, ensure_ascii=False) + "\n"


def main() -> int:
    loc, report = build()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(_dump(loc), encoding="utf-8")
    REPORT_JSON.write_text(_dump(report), encoding="utf-8")
    REPORT_MD.write_text(render_markdown(report), encoding="utf-8")
    for g, c in report["groups"].items():  # type: ignore[union-attr]
        print(f"{g:10} {c}")
    print(f"built {date.today().isoformat()}: {OUT_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
