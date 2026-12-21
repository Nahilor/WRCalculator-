"""Import all Wild Rift champions from Tencent official lrlib API + Riot Data Dragon EN.

Two steps (``python scripts/import_wr_champions.py [fetch|build|all]``):
- ``fetch`` downloads the raw responses byte-for-byte into
  ``data/raw/tencent_lrlib/<api version>/`` with a sha256 manifest (needs network);
- ``build`` regenerates ``data/champions`` and ``data/kits`` from the latest raw
  snapshot, fully offline and reproducible.

Known limitations (see docs/KNOWN_ISSUES.md and docs/KIT_DATA_QUALITY.md):
- Every damage clause becomes a component (wr_damage_lab.importers.wr_tooltip); only
  clauses clearly dealt on every cast are summed, the rest are kept as
  ``conditional_components`` with a ``condition`` tag.
- Mana costs come from the API's MP fields; cast times are a constant placeholder.
- Base attack speed comes from PC Data Dragon, not Wild Rift data.

Before overwriting any existing champion/kit file whose content changes, the
previous version is preserved under ``data/history/<patch>/<UTC timestamp>/``.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from wr_damage_lab.data_quality.kit_audit import damage_types_in_text  # noqa: E402
from wr_damage_lab.importers.wr_tooltip import extract_damage_components, extract_utility, parse_mana_costs  # noqa: E402
DATA_DIR = ROOT / "data"
CHAMP_DIR = DATA_DIR / "champions"
KIT_DIR = DATA_DIR / "kits"
ICON_DIR = ROOT / "assets" / "icons" / "champions"

def _baseline_patch() -> str:
    """Effective game patch of the Tencent baseline, from data/patches/manifest.json.

    Imported records are *baseline* data: they are labelled with the patch the snapshot actually
    reflects (e.g. 7.3f), not the target patch. The loader applies the overlays in data/patches
    to reach the target. Importing a new snapshot: add or update its baseline entry first.
    """
    manifest = json.loads((DATA_DIR / "patches" / "manifest.json").read_text(encoding="utf-8"))
    baseline_id = manifest["baseline_assignment"]["champion"]["default"]
    return str(manifest["baselines"][baseline_id]["effective_patch"])


PATCH_VERSION = _baseline_patch()
PRESERVED_IDS = {"yone", "hwei"}

ROLE_MAP = {
    "战士": "fighter",
    "刺客": "assassin",
    "射手": "marksman",
    "法师": "mage",
    "坦克": "tank",
    "辅助": "support",
}


def _to_snake(name: str) -> str:
    if name.lower() == "monkeyking":
        return "wukong"
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def _parse_slash_nums(raw: str) -> list[float]:
    parts = [p.strip().rstrip("%％s秒") for p in raw.split("/") if p.strip()]
    out: list[float] = []
    for p in parts:
        try:
            out.append(float(p))
        except ValueError:
            pass
    return out


def _detect_damage_type(text: str) -> str:
    """Damage type of the *first* damage the tooltip says the ability deals.

    The previous implementation returned "true" whenever true damage was mentioned
    anywhere (e.g. Ahri Q's return pass), mislabelling the primary component.
    Mixed-type abilities are reported by the kit audit instead of being guessed.
    """
    types = damage_types_in_text(text)
    return types[0] if types else "physical"


def _preserve_previous(path: Path, new_text: str, history_root: Path) -> bool:
    """Copy an existing file into ``history_root`` if it is about to change. Returns True if preserved."""
    if not path.exists():
        return False
    old_text = path.read_text(encoding="utf-8")
    if old_text == new_text:
        return False
    dest = history_root / path.parent.name / path.name
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, dest)
    return True


def _is_hand_verified_kit(path: Path) -> bool:
    """Never overwrite a kit that a human has marked verified (manual corrections win)."""
    if not path.exists():
        return False
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("verification_status") == "verified"
    except (OSError, json.JSONDecodeError):
        return False


OVERRIDES_PATH = DATA_DIR / "kit_overrides.json"


def load_overrides(path: Path = OVERRIDES_PATH) -> dict[str, dict[str, dict[str, object]]]:
    """Manual field-level corrections (see data/kit_overrides.json). Every entry needs reason + source."""
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    out: dict[str, dict[str, dict[str, object]]] = {}
    for cid, slots in raw.items():
        if cid.startswith("_"):
            continue
        for slot, entry in slots.items():
            if not entry.get("reason") or not entry.get("source"):
                raise ValueError(f"kit_overrides.json {cid}.{slot}: 'reason' and 'source' are required")
            if slot not in ("passive", "q", "w", "e", "r"):
                raise ValueError(f"kit_overrides.json {cid}.{slot}: unknown slot")
        out[cid] = slots
    return out


def apply_overrides(kit_json: dict[str, object], overrides: dict[str, dict[str, object]]) -> list[str]:
    """Apply one champion's overrides in place and return provenance notes for the kit."""
    notes: list[str] = []
    own_ids = set(re.findall(r"hero/(\d+)\.js", " ".join(kit_json.get("sources", []))))  # type: ignore[arg-type]
    for slot, entry in overrides.items():
        cited = set(re.findall(r"hero/(\d+)\.js", str(entry["source"])))
        if cited and not cited <= own_ids:
            raise ValueError(
                f"kit_overrides.json {kit_json['champion_id']}.{slot}: cites hero {sorted(cited)} "
                f"but this champion's API record is {sorted(own_ids)}"
            )
        spell = kit_json[slot]
        assert isinstance(spell, dict)
        fields = dict(entry.get("fields") or {})  # type: ignore[arg-type]
        spell.update(fields)
        appended = dict(entry.get("append") or {})  # type: ignore[arg-type]
        for key, items in appended.items():
            spell[key] = list(spell.get(key) or []) + list(items)  # type: ignore[operator]
        fields.update(appended)
        status = "verified" if entry.get("verified") else "unverified"
        notes.append(
            f"Manual override ({status}) {slot.upper()} {', '.join(sorted(fields))}: {entry['reason']} "
            f"Source: {entry['source']}."
        )
        notes.extend(str(n) for n in entry.get("kit_notes", []) or [])  # type: ignore[union-attr]
    return notes


def _audit_notes_for_kit(kit_json: dict[str, object]) -> list[str]:
    """Run the kit data-quality audit on a freshly parsed kit and return error/warning notes."""
    from wr_damage_lab.champions.generic_kit import GenericChampionKitDefinition
    from wr_damage_lab.data_quality import IssueSeverity, audit_kit

    kit = GenericChampionKitDefinition.model_validate(kit_json)
    audit = audit_kit(kit)
    return [
        f"[audit:{i.code.value}] {i.slot.upper()}: {i.message}"
        for i in audit.issues
        if i.severity in (IssueSeverity.ERROR, IssueSeverity.WARNING)
    ]


def _extract_spell_component(
    detail_ranks: list[str], cd_vals: list[float], spell_slot: str, vari_map: dict[str, str]
) -> list[dict[str, object]]:
    """Components dealt on every cast (kept for backward compatibility; see extract_damage_components)."""
    return extract_damage_components(detail_ranks, spell_slot, vari_map)[0]


def _base_damage_conflict(components: list[dict[str, object]], vari_map: dict[str, str], slot: str) -> str | None:
    """Note when the tooltip's base damage disagrees with the API's own '基础伤害' field.

    Both come from the same official response (e.g. Lux Q tooltip 60/120/180/240 vs
    基础伤害 70/130/190/250). Neither is silently preferred: the tooltip value is kept and
    the conflict is recorded for manual verification.
    """
    field = vari_map.get("基础伤害")
    if not field or not components:
        return None
    api_vals = _parse_slash_nums(field)
    tip_vals = [float(x) for x in components[0].get("base_damage", [])]  # type: ignore[union-attr]
    if api_vals and tip_vals and len(api_vals) == len(tip_vals) and api_vals != tip_vals:
        return (
            f"{slot.upper()}: tooltip base damage {tip_vals} differs from the API field 基础伤害 {api_vals}; "
            "tooltip value kept, needs in-game verification."
        )
    return None


# Champions whose tooltips write bonus *mana* (not health) as a bare "额外" ratio ("+2%额外", Ryze Q):
# Ryze's other tooltips scale with 法力值 and none with health.
BARE_BONUS_IS_MANA = {"ryze"}
_RATIO_FIELDS = ("total_ad_ratio", "bonus_ad_ratio", "ap_ratio", "bonus_hp_ratio", "max_hp_ratio", "armor_ratio",
                 "magic_resist_ratio", "mana_ratio")


def resolve_utility_ratios(kit_json: dict[str, object], *, health_l1: float, ad_l1: float) -> list[str]:
    """Resolve unnamed heal/shield ratios with the D-025 evidence rules, and note each one (D-026).

    * "70+11%最大": own max health if the level-1 amount equals base + pct x level-1 health, else unknown.
    * "45+45%": AP when the level-1 amount equals the base (the stat is 0 at level 1) and every named
      damage or utility ratio in the kit is AP; own max health when the excess matches level-1 health.
    * "51+14%额外": bonus health, as for damage (Ryze: bonus mana, not modelled for utility -> dropped).
    * "N%生命值" is read as bonus health, but bonus health is 0 at level 1: when the level-1 amount
      exceeds the base by exactly N% of level-1 health, it is max health (Gragas passive).
    """
    slug = str(kit_json["champion_id"])
    utils = [(slot, u) for slot in ("passive", "q", "w", "e", "r") for u in kit_json[slot].get("utility", [])]  # type: ignore[union-attr]
    comps = [c for slot in ("passive", "q", "w", "e", "r") for key in ("components", "conditional_components")
             for c in kit_json[slot].get(key, [])]  # type: ignore[union-attr]
    named = {k for c in comps for k in _RATIO_FIELDS if c.get(k)} | {
        k for _, u in utils if not any(x in u for x in ("_bare_max", "_bare_pct")) for k in _RATIO_FIELDS if u.get(k)}
    notes: list[str] = []
    for slot, u in utils:
        shown = float(u.pop("_shown", 0.0))
        base0 = float(u["base"][0]) if u["base"] else 0.0  # type: ignore[index]
        where = f"{slot.upper()} {u['kind']} '{u['source_text']}'"
        # level-1 part of the amount we already know (AP and bonus stats are 0 at level 1)
        known_l1 = float(u.get("total_ad_ratio", 0.0)) * ad_l1 + float(u.get("max_hp_ratio", 0.0)) * health_l1
        excess = shown - base0 - known_l1
        was_bare_bonus = "_bare_bonus" in u
        if (b := u.pop("_bare_bonus", None)) is not None:
            if slug in BARE_BONUS_IS_MANA:
                u.pop("bonus_hp_ratio", None)
                notes.append(f"[unknown] {where}: bonus-mana scaling is not modelled for heals/shields (D-026).")
            else:
                notes.append(f"[inferred] {where}: bare '额外' read as bonus health ({b:g}); verify in game (D-026).")
        if (pct := u.pop("_bare_max", None)) is not None:
            if abs(shown - base0 - pct * health_l1) < 1.0:
                u["max_hp_ratio"] = pct
                notes.append(f"[inferred] {where}: level-1 amount {shown:g} = {base0:g} + {pct:.0%} of level-1 "
                             f"health {health_l1:g}, read as own max health (D-026).")
            else:
                notes.append(f"[unknown] {where}: '最大' names no stat and level-1 arithmetic does not settle it; "
                             "not applied (D-026).")
        hp = float(u.get("bonus_hp_ratio", 0.0))
        if hp and not was_bare_bonus and excess >= 1.0 and abs(excess - hp * health_l1) < 1.0:
            u["max_hp_ratio"] = u.pop("bonus_hp_ratio")
            notes.append(f"[inferred] {where}: level-1 amount {shown:g} exceeds the base by {hp:.1%} of level-1 "
                         f"health {health_l1:g}, so the health ratio is max health, not bonus health (D-026).")
            excess = 0.0
        if (pct := u.pop("_bare_pct", None)) is not None:
            if abs(excess - pct * health_l1) < 1.0 and excess >= 1.0:
                u["max_hp_ratio"] = pct
                notes.append(f"[inferred] {where}: level-1 amount {shown:g} = {base0:g} + {pct:.0%} of level-1 "
                             f"health {health_l1:g}, read as own max health (D-026).")
            elif abs(excess) < 0.6 and not any(u.get(k) for k in _RATIO_FIELDS) and named == {"ap_ratio"}:
                u["ap_ratio"] = pct
                notes.append(f"[inferred] {where}: bare ratio; the stat is 0 at level 1 and every named ratio in "
                             "this kit is AP, so read as AP; verify in game (D-026).")
            else:
                notes.append(f"[unknown] {where}: bare ratio names no stat; not applied (D-026).")
    return notes


def resolve_inferred_ratios(kit_json: dict[str, object], *, health_l1: float, ad_l1: float) -> list[str]:
    """Resolve what the tooltip parser could only record (D-025), and return kit notes for each inference.

    * Bare ratio "（40+45%）": the stat is not named. If the level-1 value shown in the tooltip exceeds
      the base, the excess pins the stat (Braum Q: 60 + 3% of his level-1 health = 79 -> own max health;
      or total AD). If it equals the base, the stat is 0 at level 1 (AP, bonus AD, bonus HP): AP is used
      only when every explicitly named damage ratio in the same kit is AP; otherwise no ratio is applied.
    * Bare "额外" ("60+15%额外"): the caster's bonus health (Ryze: bonus mana, stated by his passive). Bonus
      health is 0 at level 1, so every such clause must show exactly base + total-AD part at level 1; if any
      clause in the kit contradicts that (Lee Sin R's second hit), no bare "额外" ratio of the kit is applied.
    """
    slug = str(kit_json["champion_id"])
    comps = [c for slot in ("passive", "q", "w", "e", "r") for key in ("components", "conditional_components")
             for c in kit_json[slot].get(key, [])]  # type: ignore[union-attr]
    named = {k for c in comps if "_bare_ratio" not in c and "_bare_bonus" not in c for k in _RATIO_FIELDS if c.get(k)}
    bonus = [c for c in comps if "_bare_bonus" in c]
    clash = next((c for c in bonus if c["_bare_bonus"]["has_number"] and abs(
        float(c["_bare_bonus"]["shown"]) - float(c["_bare_bonus"]["base"]) - float(c.get("total_ad_ratio") or 0) * ad_l1
    ) >= 1.0), None)
    consistent = clash is None
    clash_vals = dict(clash["_bare_bonus"]) if clash is not None else None
    notes: list[str] = []
    for slot in ("passive", "q", "w", "e", "r"):
        for key in ("components", "conditional_components"):
            for c in kit_json[slot].get(key, []):  # type: ignore[union-attr]
                where = f"{slot.upper()} {c['label']}"
                for n in c.pop("_notes", []) or []:
                    notes.append(f"[inferred] {where}: {n}; verify in game (D-025).")
                if (bb := c.pop("_bare_bonus", None)) is not None:
                    pct = float(c["bonus_hp_ratio"])
                    if slug in BARE_BONUS_IS_MANA:
                        c["mana_ratio"], c["bonus_hp_ratio"] = pct, 0.0
                        notes.append(f"[inferred] {where}: bare '{pct * 100:g}%额外' read as bonus mana (Ryze's official "
                                     "passive: his abilities deal extra damage based on bonus mana, 基于额外法力值); "
                                     "verify in game (D-025).")
                    elif consistent:
                        notes.append(f"[inferred] {where}: bare '{pct * 100:g}%额外' read as bonus health (consistent "
                                     "with every level-1 value in this kit); verify in game (D-025).")
                    else:
                        c["bonus_hp_ratio"] = 0.0
                        ratios = c.get("ratio_by_rank") or {}
                        ratios.pop("bonus_hp_ratio", None)
                        if not ratios:
                            c.pop("ratio_by_rank", None)
                        cb = clash_vals or bb
                        notes.append(f"[unknown] {where}: bare '{pct * 100:g}%额外' not applied: a level-1 value in this "
                                     f"kit (shown {cb['shown']:g} vs base {cb['base']:g}) rules out the caster's bonus "
                                     "health (D-025).")
                bare = c.pop("_bare_ratio", None)
                if not bare:
                    continue
                pct, extra = float(bare["pct"]), float(bare["shown"]) - float(bare["base"])
                text = f"bare ratio '{bare['base']:g}+{pct * 100:g}%' names no stat"
                if abs(extra) >= 0.6 and abs(extra - pct * health_l1) <= 1.0:
                    c["max_hp_ratio"] = round(pct, 4)
                    notes.append(f"[inferred] {where}: {text}; level-1 value {bare['shown']:g} = {bare['base']:g} + "
                                 f"{pct * 100:g}% of level-1 health {health_l1:g}, read as own max health (D-025).")
                elif abs(extra) >= 0.6 and abs(extra - pct * ad_l1) <= 1.0:
                    c["total_ad_ratio"] = round(pct, 4)
                    notes.append(f"[inferred] {where}: {text}; level-1 excess matches {pct * 100:g}% AD (D-025).")
                elif abs(extra) < 0.6 and named == {"ap_ratio"}:
                    c["ap_ratio"] = round(pct, 4)
                    notes.append(f"[inferred] {where}: {text}; the stat is 0 at level 1 and every named damage ratio "
                                 "in this kit is AP, so read as AP; verify in game (D-025).")
                else:
                    notes.append(f"[unknown] {where}: {text}; not applied (level-1 value {bare['shown']:g} does not "
                                 "identify the stat and the kit's named ratios do not settle it) (D-025).")
    return notes


def _parse_spell(spell: dict[str, object], slot: str, slug: str) -> dict[str, object]:
    details = list(spell.get("detail") or [])  # type: ignore[arg-type]
    vari_map: dict[str, str] = {}
    for i in range(1, 21):
        vt = str(spell.get(f"variType{i}") or "").strip()
        vv = str(spell.get(f"variValue{i}") or "").strip()
        if vt and vv and vt != "None":
            vari_map[vt] = vv

    cd_raw = vari_map.get("cd", "") or str(spell.get("cdtime") or "0")
    cds = _parse_slash_nums(cd_raw)
    if not cds:
        try:
            cds = [float(str(spell.get("cdtime") or 0.0))]
        except ValueError:
            cds = [0.0]

    max_rank = 1 if slot == "passive" else (3 if slot == "r" else 4)
    first = details[0] if details else str(spell.get("description") or "")

    components, conditional = extract_damage_components(details, slot, vari_map)
    utility, utility_notes = extract_utility(details, slot)
    mana = parse_mana_costs(spell, max_rank) if slot != "passive" else None
    conflict = _base_damage_conflict(components, vari_map, slot)

    as_buffs: list[float] = []
    ad_pct_buffs: list[float] = []
    for txt in details:
        if m := re.search(r"(?:攻击速度|攻速)(?:提升|提高|增加)\s*(\d+(?:\.\d+)?)\s*[%％]|提升(?:自身)?\s*(\d+(?:\.\d+)?)\s*[%％]\s*(?:的)?攻击速度", txt):
            as_buffs.append(float(m.group(1) or m.group(2)) / 100.0)
        if m := re.search(r"(?:提升|提高|增加)\s*(\d+(?:\.\d+)?)\s*[%％]\s*(?:额外)?攻击力", txt):
            ad_pct_buffs.append(float(m.group(1)) / 100.0)

    return {
        "id": f"{slug}_{slot}",
        "name": str(spell.get("name") or slot.upper()),
        "slot": slot,
        "max_rank": max_rank,
        "cooldown": cds[:max_rank] if len(cds) >= max_rank else cds,
        "mana_cost": mana if mana else [0.0],
        "cast_time": 0.0 if slot == "passive" else 0.25,
        "components": components,
        "conditional_components": conditional,
        "utility": utility,
        "buff_attack_speed": as_buffs[:max_rank],
        "buff_ad_pct": ad_pct_buffs[:max_rank],
        "buff_ap_pct": [],
        "aa_reset": bool(re.search(r"重置.*(?:普通攻击|普攻)", first)),
        "applies_cc": bool(re.search(r"晕眩|眩晕|击飞|禁锢|恐惧|嘲讽|魅惑|压制|束缚|石化", first)),
        "is_dash": bool(re.search(r"突进|冲刺|闪烁|位移|跃向", first)),
        "cooldown_scales_with_as": bool(slot == "q" and re.search(r"(?:攻击速度|攻速).*(?:缩短|减少).*(?:冷却)", first)),
        "description": str(spell.get("description") or "").strip(),
        "_import_notes": ([conflict] if conflict else []) + utility_notes,
    }


TENCENT_BASE = "https://game.gtimg.cn/images/lgamem/act/lrlib/js"
DDRAGON_BASE = "https://ddragon.leagueoflegends.com"
# Official Wild Rift item ("equip") and rune lists, snapshotted alongside the heroes.
TENCENT_EXTRA_FILES: tuple[str, ...] = ("equip/equip.js", "rune/rune.js")
RAW_ROOT = DATA_DIR / "raw" / "tencent_lrlib"


def _http_get(url: str, *, attempts: int = 4, timeout: float = 20.0) -> bytes:
    """GET with retries using only the standard library."""
    import urllib.error
    import urllib.request

    req = urllib.request.Request(url, headers={"User-Agent": "wr-damage-lab-importer"})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (fixed https hosts)
                return resp.read()
        except (urllib.error.URLError, TimeoutError):
            if attempt == attempts - 1:
                raise
            time.sleep(0.5 * (attempt + 1))
    raise RuntimeError(f"Unreachable retry failure for {url}")


def fetch_raw(raw_root: Path = RAW_ROOT) -> Path:
    """Download the raw Tencent + Data Dragon responses into ``raw_root/<api version>/``.

    Bytes are stored exactly as served, with a manifest recording URL, UTC fetch time
    and sha256 per file, so every kit field can be traced back to an API response and
    the build step can be re-run (and tested) offline.
    """
    import hashlib

    fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    files: dict[str, bytes] = {}
    urls: dict[str, str] = {}

    def _get(name: str, url: str) -> bytes:
        body = _http_get(url)
        files[name], urls[name] = body, url
        return body

    dd_ver = json.loads(_get("ddragon_versions.json", f"{DDRAGON_BASE}/api/versions.json"))[0]
    _get("ddragon_champion.json", f"{DDRAGON_BASE}/cdn/{dd_ver}/data/en_US/champion.json")
    hero_list = json.loads(_get("hero_list.js", f"{TENCENT_BASE}/heroList/hero_list.js"))["heroList"]
    # Items and runes: not used by `build` yet; preserved so item/rune records can cite an
    # official response (KNOWN_ISSUES D8). Same API, same version field.
    for name in TENCENT_EXTRA_FILES:
        _get(name, f"{TENCENT_BASE}/{name}")

    def _detail(hid: str) -> tuple[str, bytes]:
        return hid, _http_get(f"{TENCENT_BASE}/hero/{hid}.js")

    with ThreadPoolExecutor(max_workers=8) as pool:
        for hid, body in pool.map(_detail, sorted(hero_list)):
            files[f"hero/{hid}.js"], urls[f"hero/{hid}.js"] = body, f"{TENCENT_BASE}/hero/{hid}.js"

    api_versions = sorted({str(json.loads(files[f"hero/{h}.js"]).get("version", "unknown")) for h in hero_list})
    out_dir = raw_root / "+".join(api_versions)
    for name, body in files.items():
        dest = out_dir / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
    manifest = {
        "fetched_at_utc": fetched_at,
        "api_versions": api_versions,
        "ddragon_version": dd_ver,
        "files": {
            name: {"url": urls[name], "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body)}
            for name, body in sorted(files.items())
        },
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    extra_versions = {n: str(json.loads(files[n]).get("version", "unknown")) for n in TENCENT_EXTRA_FILES}
    if any(v not in api_versions for v in extra_versions.values()):
        print(f"WARNING: item/rune API version(s) {extra_versions} differ from hero version(s) {api_versions}")
    print(f"Fetched {len(hero_list)} heroes (API version(s) {api_versions}, Data Dragon {dd_ver}) into {out_dir}")
    return out_dir


def latest_raw_dir(raw_root: Path = RAW_ROOT) -> Path:
    """Most recently fetched raw snapshot (by manifest fetch time)."""
    candidates = [p for p in raw_root.glob("*/manifest.json")]
    if not candidates:
        raise FileNotFoundError(f"No raw snapshot under {raw_root}; run with `fetch` first.")
    return max(candidates, key=lambda p: json.loads(p.read_text(encoding="utf-8"))["fetched_at_utc"]).parent


def load_raw(raw_dir: Path) -> tuple[str, dict[str, dict[str, object]], dict[str, dict[str, object]]]:
    """Load (ddragon version, ddragon champions keyed by lower-case id, hero details keyed by hero id)."""
    manifest = json.loads((raw_dir / "manifest.json").read_text(encoding="utf-8"))
    dd_champs = json.loads((raw_dir / "ddragon_champion.json").read_text(encoding="utf-8"))["data"]
    details = {
        p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((raw_dir / "hero").glob("*.js"))
    }
    return str(manifest["ddragon_version"]), {k.lower(): v for k, v in dd_champs.items()}, details


def main(argv: list[str] | None = None) -> None:
    import argparse

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "command",
        nargs="?",
        default="all",
        choices=("fetch", "build", "all"),
        help="fetch = download raw API data; build = regenerate data/ from the latest raw snapshot (offline); "
        "all = fetch then build (default)",
    )
    ap.add_argument("--raw-dir", type=Path, default=None, help="raw snapshot to build from (default: latest)")
    ap.add_argument("--no-icons", action="store_true", help="skip downloading missing champion icons")
    args = ap.parse_args(argv)

    if args.command in ("fetch", "all"):
        raw_dir = fetch_raw()
        if args.command == "fetch":
            return
    else:
        raw_dir = args.raw_dir or latest_raw_dir()
    build(raw_dir, download_icons=not args.no_icons)


def build(
    raw_dir: Path,
    *,
    out_root: Path = DATA_DIR,
    icon_dir: Path | None = ICON_DIR,
    download_icons: bool = True,
    overrides_path: Path = OVERRIDES_PATH,
) -> None:
    """Regenerate champion stat files and kits from a raw snapshot without network access.

    ``out_root`` receives ``champions/``, ``kits/`` and ``history/``; tests point it at a temp
    directory to check that committed data is exactly reproducible. ``icon_dir=None`` skips icons.
    """
    champ_dir, kit_dir = out_root / "champions", out_root / "kits"
    history_root = out_root / "history" / PATCH_VERSION / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    preserved = 0
    skipped_verified: list[str] = []
    dd_ver, dd_by_lower, details = load_raw(raw_dir)
    overrides = load_overrides(overrides_path)

    champ_dir.mkdir(parents=True, exist_ok=True)
    kit_dir.mkdir(parents=True, exist_ok=True)

    imported = 0
    icons_to_fetch: list[tuple[str, Path]] = []

    for hid, raw_detail in details.items():
        hero = raw_detail["hero"]  # type: ignore[index]
        poster_key = str(hero.get("poster", "")).split("/")[-1].split("_")[0]  # type: ignore[attr-defined]
        dd_entry = dd_by_lower.get(poster_key.lower())

        slug = _to_snake(dd_entry["id"]) if dd_entry else _to_snake(poster_key or hid)
        if slug in PRESERVED_IDS:
            continue
        if _is_hand_verified_kit(kit_dir / f"{slug}.json"):
            skipped_verified.append(slug)
            continue

        en_name = dd_entry["name"] if dd_entry else (poster_key or str(hero["name"]))
        en_title = dd_entry["title"] if dd_entry else str(hero.get("title", ""))
        dd_stats = dd_entry["stats"] if dd_entry else {}

        atk_range = float(dd_stats.get("attackrange", 175.0))
        range_type = "ranged" if atk_range >= 300.0 else "melee"
        base_as = float(dd_stats.get("attackspeed", 0.625))

        roles_cn = hero.get("roles", [])  # type: ignore[attr-defined]
        archetype = "fighter"
        for rc in roles_cn:
            if rc in ROLE_MAP:
                archetype = ROLE_MAP[rc]
                break

        hp_l1 = int(hero.get("hp", 6000000)) / 10000.0  # type: ignore[arg-type]
        hp_pl = int(hero.get("hpperlevel", 1000000)) / 10000.0  # type: ignore[arg-type]
        mp_l1 = int(hero.get("mp", 0)) / 10000.0  # type: ignore[arg-type]
        mp_pl = int(hero.get("mpperlevel", 0)) / 10000.0  # type: ignore[arg-type]
        ad_l1 = int(hero.get("attack", 550000)) / 10000.0  # type: ignore[arg-type]
        ad_pl = int(hero.get("attackperlevel", 35000)) / 10000.0  # type: ignore[arg-type]
        arm_l1 = int(hero.get("armor", 350000)) / 10000.0  # type: ignore[arg-type]
        arm_pl = int(hero.get("armorperlevel", 40000)) / 10000.0  # type: ignore[arg-type]
        mr_l1 = int(hero.get("spellblock", 350000)) / 10000.0  # type: ignore[arg-type]
        mr_pl = int(hero.get("spellblockperlevel", 15000)) / 10000.0  # type: ignore[arg-type]
        ms_l1 = int(hero.get("movespeed", 34500)) / 100.0  # type: ignore[arg-type]
        as_l1_bonus = max(0.0, int(hero.get("attackspeed", 0)) / 10000.0)  # type: ignore[arg-type]
        as_pl = max(0.0, int(hero.get("attackspeedperlevel", 200)) / 10000.0)  # type: ignore[arg-type]
        src_ver = str(raw_detail.get("version", "7.3"))  # type: ignore[attr-defined]

        champ_json = {
            "id": slug,
            "name": en_name,
            "title": en_title,
            "patch_version": PATCH_VERSION,
            "range_type": range_type,
            "resource_type": "mana" if mp_l1 > 0 else "none",
            "base_stats": {
                "level_1": {
                    "health": round(hp_l1, 2),
                    "mana": round(mp_l1, 2),
                    "attack_damage": round(ad_l1, 2),
                    "armor": round(arm_l1, 2),
                    "magic_resist": round(mr_l1, 2),
                    "move_speed": round(ms_l1, 2),
                    "base_attack_speed": round(base_as, 4),
                    "attack_speed_ratio": round(base_as, 4),
                    "base_bonus_attack_speed": round(as_l1_bonus, 4),
                },
                "per_level": {
                    "health": round(hp_pl, 2),
                    "mana": round(mp_pl, 2),
                    "attack_damage": round(ad_pl, 2),
                    "armor": round(arm_pl, 2),
                    "magic_resist": round(mr_pl, 2),
                    "attack_speed": round(as_pl, 4),
                },
            },
            "sources": [
                f"Tencent Official Wild Rift API hero/{hid}.js (version {src_ver})",
                f"Riot Data Dragon {dd_ver} EN metadata & Base Attack Speed",
            ],
            "unverified_notes": [
                f"Auto-imported from Tencent Wild Rift API v{src_ver}; baseline patch {PATCH_VERSION}, later patches applied from data/patches overlays; verify exact base AS ratio in Practice Tool."
            ],
        }
        champ_text = json.dumps(champ_json, ensure_ascii=False, indent=2)
        preserved += _preserve_previous(champ_dir / f"{slug}.json", champ_text, history_root)
        (champ_dir / f"{slug}.json").write_text(champ_text, encoding="utf-8")

        spells = list(raw_detail.get("spells", []))  # type: ignore[arg-type]
        slots = ("passive", "q", "w", "e", "r")
        parsed_spells: dict[str, dict[str, object]] = {}
        for idx, slot in enumerate(slots):
            sp = spells[idx] if idx < len(spells) else {"name": slot.upper(), "detail": []}
            parsed_spells[slot] = _parse_spell(sp, slot, slug)
        import_notes = [n for sp in parsed_spells.values() for n in sp.pop("_import_notes")]  # type: ignore[union-attr]

        kit_json = {
            "champion_id": slug,
            "patch_version": PATCH_VERSION,
            "archetype": archetype,
            **parsed_spells,
            "sources": [f"Tencent Official Wild Rift API hero/{hid}.js (version {src_ver})"],
            "unverified_notes": [
                "Spell ratios & cooldowns extracted automatically from official Wild Rift rank tooltips; complex multi-hit, form-swap, or stack mechanics require bespoke champion modeling and Practice Tool verification."
            ],
        }
        kit_json["unverified_notes"].extend(import_notes)  # type: ignore[union-attr]
        kit_json["unverified_notes"].extend(resolve_inferred_ratios(kit_json, health_l1=hp_l1, ad_l1=ad_l1))  # type: ignore[union-attr]
        kit_json["unverified_notes"].extend(resolve_utility_ratios(kit_json, health_l1=hp_l1, ad_l1=ad_l1))  # type: ignore[union-attr]
        if slug in overrides:
            kit_json["unverified_notes"].extend(apply_overrides(kit_json, overrides[slug]))  # type: ignore[union-attr]
        kit_json["unverified_notes"].extend(_audit_notes_for_kit(kit_json))  # type: ignore[union-attr]
        kit_text = json.dumps(kit_json, ensure_ascii=False, indent=2)
        preserved += _preserve_previous(kit_dir / f"{slug}.json", kit_text, history_root)
        (kit_dir / f"{slug}.json").write_text(kit_text, encoding="utf-8")

        icon_path = icon_dir / f"{slug}.png" if icon_dir is not None else None
        if icon_path is not None and not icon_path.exists():
            if dd_entry:
                url = f"https://ddragon.leagueoflegends.com/cdn/{dd_ver}/img/champion/{dd_entry['image']['full']}"
            else:
                url = str(hero.get("avatar") or "")
            if url:
                icons_to_fetch.append((url, icon_path))

        imported += 1

    def _dl_icon(pair: tuple[str, Path]) -> None:
        url, dest = pair
        try:
            dest.write_bytes(_http_get(url, attempts=2, timeout=15))
        except Exception:  # noqa: BLE001 - icons are cosmetic
            pass

    if icons_to_fetch and download_icons and icon_dir is not None:
        icon_dir.mkdir(parents=True, exist_ok=True)
        list(ThreadPoolExecutor(max_workers=16).map(_dl_icon, icons_to_fetch))

    print(
        f"Imported {imported} champions from {raw_dir.relative_to(ROOT) if raw_dir.is_relative_to(ROOT) else raw_dir} "
        f"(+{len(PRESERVED_IDS)} dedicated kits untouched); {len(icons_to_fetch)} missing icon(s)."
    )
    if skipped_verified:
        print(f"Skipped {len(skipped_verified)} hand-verified kit(s): {', '.join(sorted(skipped_verified))}")
    if preserved:
        print(f"Preserved {preserved} previous file version(s) under {history_root}")
    print("Re-run `python scripts/audit_kit_data.py` to refresh the data-quality report.")


if __name__ == "__main__":
    t0 = time.perf_counter()
    main()
    print(f"Done in {time.perf_counter() - t0:.1f}s")
