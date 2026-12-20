"""Build the in-game verification checklist from everything the repository marks as unverified.

Writes ``data/verification/ingame_checklist.csv`` (fill in ``result``, ``observed`` and ``notes``) and
``docs/INGAME_VERIFICATION_CHECKLIST.md`` (the same rows, grouped and readable).

Run: ``uv run python scripts/build_ingame_checklist.py``. Re-running keeps results already entered in the CSV
(matched by ``check_id``).
"""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from wr_damage_lab.draft.abilities import TRAITS, load_ability_records  # noqa: E402

CSV_OUT = ROOT / "data" / "verification" / "ingame_checklist.csv"
MD_OUT = ROOT / "docs" / "INGAME_VERIFICATION_CHECKLIST.md"
FIELDS = ["check_id", "priority", "category", "champion", "slot", "ability", "what_to_check", "our_value",
          "alternative_value", "how_to_test", "source", "result", "observed", "notes"]
SLOT = {"passive": "Passive", "q": "Q", "w": "W", "e": "E", "r": "R"}
CATEGORY = {
    "base_damage_conflict": "Base damage: official tooltip and official data field disagree",
    "unverified_override": "Manual kit corrections not yet checked in game",
    "inferred_ratio": "Ratios the importer inferred or left unknown (D-025)",
    "item_rune_value": "Item and rune values flagged for checking",
    "practice_tool_benchmark": "Formula benchmarks (computed, never measured)",
    "base_stats": "Champion level-1 stats (attack speed came from non-Wild Rift metadata)",
    "kit_note": "Other kit notes asking for a Practice Tool check",
    "kit_audit": "Kit audit warnings (probably a ratio or value was not parsed)",
    "unsimulated_clause": "Damage clauses the simulator does not deal (when do they apply?)",
    "ability_traits_priority": "Ability effects: high-impact AI grades",
    "ability_traits": "Ability effects: other AI grades",
    "ability_no_effects": "Ability effects: AI says no CC / mobility / escape",
}
TERMS = [("额外攻击力", "bonus AD"), ("攻击力", "AD"), ("法术强度", "AP"), ("目标最大生命值", "target max HP"),
         ("目标已损失生命值", "target missing HP"), ("额外生命值", "bonus HP"), ("最大生命值", "max HP"),
         ("魔法抗性", "MR"), ("护甲", "Armor"), ("随等级成长", "per level")]
QUAL = {"reliable": "reliable", "skillshot": "skillshot", "conditional": "conditional", "free": "any direction",
        "targeted": "needs a target", "self": "self", "ally": "ally"}

DAMAGE_TEST = ("Practice Tool, no items. Level only this ability to rank 1. Hit the training dummy once and record "
               "the damage number. Also record your AD and AP (stats panel) and the dummy's Armor and MR (tap it).")


def _ratio_text(s: str) -> str:
    m = re.search(r"[（(]([^）)]*)[）)]", s or "")
    if not m:
        return ""
    out = m.group(1)
    for zh, en in TERMS:
        out = out.replace(zh, en)
    return out.strip()


def _comp_ratios(c: dict) -> str:  # type: ignore[type-arg]
    parts = []
    for key, label in (("total_ad_ratio", "AD"), ("bonus_ad_ratio", "bonus AD"), ("ap_ratio", "AP"),
                       ("bonus_hp_ratio", "bonus HP"), ("armor_ratio", "Armor"), ("magic_resist_ratio", "MR")):
        if c.get(key):
            parts.append(f"{c[key] * 100:g}% {label}")
    if c.get("target_max_hp_ratio"):
        parts.append(f"{c['target_max_hp_ratio'][0] * 100:g}% target max HP")
    return " + ".join(parts)


def _ranks(v: list[float]) -> str:
    return "/".join(f"{x:g}" for x in v)


def build_rows() -> list[dict[str, str]]:
    loc = json.loads((ROOT / "data" / "localization" / "en_us.json").read_text(encoding="utf-8"))
    champ_name = {k: v.get("en_name") or k for k, v in loc["champions"].items()}
    records = load_ability_records()
    ab_name = {(c, s): (r.name.title() if r.name.isupper() else r.name) for c, rs in records.items() for s, r in rs.items()}
    rows: list[dict[str, str]] = []

    def add(cid: str, cat: str, prio: int, slot: str = "", what: str = "", ours: str = "", alt: str = "",
            how: str = "", src: str = "", suffix: str = "") -> None:
        rows.append({
            "check_id": f"{cat}:{cid}{('.' + slot) if slot else ''}{(':' + suffix) if suffix else ''}",
            "priority": str(prio), "category": cat, "champion": champ_name.get(cid, cid),
            "slot": SLOT.get(slot, slot), "ability": ab_name.get((cid, slot), ""), "what_to_check": what,
            "our_value": ours, "alternative_value": alt, "how_to_test": how, "source": src,
            "result": "", "observed": "", "notes": ""})

    # ---- kits: tooltip/field conflicts, other notes, unsimulated clauses ----
    conflict = re.compile(r"^(Passive|Q|W|E|R): tooltip base damage \[([^\]]*)\] differs from the API field "
                          r"基础伤害 \[([^\]]*)\]")
    generic = "Spell ratios & cooldowns extracted automatically"
    for f in sorted((ROOT / "data" / "kits").glob("*.json")):
        kit = json.loads(f.read_text(encoding="utf-8"))
        cid = kit["champion_id"]
        for n in kit.get("unverified_notes", []):
            m = conflict.match(n)
            if m:
                slot = m.group(1).lower()
                tip = [float(x) for x in m.group(2).split(",")]
                api = [float(x) for x in m.group(3).split(",")]
                comp = next((c for c in kit.get(slot, {}).get("components", []) if c["base_damage"] == tip), None)
                ratio = f" + {_comp_ratios(comp)}" if comp and _comp_ratios(comp) else ""
                add(cid, "base_damage_conflict", 1, slot,
                    f"Which base damage is live: rank 1 = {tip[0]:g} (tooltip) or {api[0]:g} (data field)?",
                    f"{_ranks(tip)}{ratio} (official tooltip, used now)", f"{_ranks(api)} (official API field)",
                    DAMAGE_TEST, "Tencent Wild Rift API 7.3 (KNOWN_ISSUES D13)")
            elif n.startswith("[inferred]") or n.startswith("[unknown]"):
                m2 = re.match(r"\[(inferred|unknown)\] (PASSIVE|Q|W|E|R) (\S+): (.*)", n)
                slot = m2.group(2).lower() if m2 else ""
                add(cid, "inferred_ratio", 1, slot, m2.group(4) if m2 else n,
                    "inferred (applied)" if n.startswith("[inferred]") else "unknown (not applied)",
                    how=DAMAGE_TEST, src=f"data/kits/{cid}.json", suffix=hashlib.sha1(n.encode()).hexdigest()[:6])
            elif n.startswith(generic) or n.startswith("[audit") or n.startswith("Manual override") \
                    or n.startswith("M4.3 (D-023)"):
                continue
            else:
                add(cid, "kit_note", 2, "", n, how="Practice Tool, as the note describes.", src=f"data/kits/{cid}.json",
                    suffix=hashlib.sha1(n.encode()).hexdigest()[:6])
        for slot in ("passive", "q", "w", "e", "r"):
            for i, c in enumerate(kit.get(slot, {}).get("conditional_components", [])):
                if c.get("condition") != "unclassified":
                    continue
                ratio = _ratio_text(c.get("source_text", ""))
                add(cid, "unsimulated_clause", 2, slot,
                    "When does this extra damage happen, and is it added to the main hit or does it replace it?",
                    f"{_ranks(c['base_damage'])}" + (f" ({ratio})" if ratio else "") + " — not dealt in simulations",
                    how="Practice Tool: cast the ability in the situation the tooltip describes and compare the damage "
                        "number with a plain cast.",
                    src=f"official zh tooltip: {c.get('source_text', '')}", suffix=c.get("label", str(i)))

    # ---- manual overrides ----
    ov = json.loads((ROOT / "data" / "kit_overrides.json").read_text(encoding="utf-8"))
    for cid, slots in ov.items():
        if cid.startswith("_"):
            continue
        for slot, o in slots.items():
            if o.get("verified"):
                continue
            add(cid, "unverified_override", 1, slot, o.get("reason", ""),
                how="Practice Tool, no items: reproduce the situation the reason describes and record the damage "
                    "number, your AD and AP, and the dummy's Armor and MR.",
                src=o.get("source", ""))

    # ---- items and runes ----
    for kind, path, key in (("item", ROOT / "data" / "items" / "items.json", "items"),
                            ("rune", ROOT / "data" / "runes" / "runes.json", "runes")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        entries = raw.get(key, raw) if isinstance(raw, dict) else raw
        if isinstance(entries, dict):
            entries = list(entries.values())
        for e in entries:
            if not isinstance(e, dict):
                continue
            for j, n in enumerate(e.get("unverified_notes", []) or []):
                if not (n.startswith("Verify") or "conflict" in n.lower()):
                    continue
                rows.append({"check_id": f"item_rune_value:{e.get('id')}:{j}", "priority": "1",
                             "category": "item_rune_value", "champion": "", "slot": kind,
                             "ability": e.get("name") or e.get("id", ""), "what_to_check": n, "our_value": "",
                             "alternative_value": "", "how_to_test": "In-game shop / item or rune tooltip, or Practice Tool.",
                             "source": str(path.relative_to(ROOT)), "result": "", "observed": "", "notes": ""})

    # ---- formula benchmarks ----
    bench = json.loads((ROOT / "data" / "verification" / "practice_tool_benchmarks.json").read_text(encoding="utf-8"))
    for b in bench["benchmarks"]:
        add(b.get("champion_id", ""), "practice_tool_benchmark", 2, "", b["label"],
            f"{b.get('expected_damage', '')}", how="Practice Tool: reproduce the setup in the description; record the "
            "damage number.", src=f"data/verification/practice_tool_benchmarks.json ({b['status']})", suffix=b["id"])

    # ---- base stats ----
    for f in sorted((ROOT / "data" / "champions").glob("*.json")):
        c = json.loads(f.read_text(encoding="utf-8"))
        s = c["base_stats"]["level_1"]
        ours = (f"HP {s['health']:g}, AD {s['attack_damage']:g}, Armor {s['armor']:g}, MR {s['magic_resist']:g}, "
                f"Attack speed {s['base_attack_speed']:g}, Move speed {s['move_speed']:g}")
        add(c["id"], "base_stats", 2, "", "Level-1 stats; attack speed is the most likely to be wrong.", ours,
            how="Practice Tool, level 1, no items, runes that give no stats: open the stats panel and read each value.",
            src="Tencent API 7.3; base attack speed from Riot Data Dragon (not Wild Rift)")

    # ---- kit audit warnings ----
    audit = json.loads((ROOT / "data" / "verification" / "kit_quality_report.json").read_text(encoding="utf-8"))
    for a in audit["audits"]:
        kit = json.loads((ROOT / "data" / "kits" / f"{a['champion_id']}.json").read_text(encoding="utf-8"))
        for k, i in enumerate(a["issues"]):
            if i.get("severity") in ("error", "warning"):
                label = (i.get("evidence") or {}).get("component")
                comp = next((c for c in kit.get(i.get("slot", ""), {}).get("components", []) if c["label"] == label), None)
                ours = (_ranks(comp["base_damage"]) + (f" + {_comp_ratios(comp)}" if _comp_ratios(comp) else "")
                        + (f" ({_ratio_text(comp.get('source_text', ''))} in the tooltip)" if _ratio_text(comp.get("source_text", "")) else "")
                        ) if comp else ""
                add(a["champion_id"], "kit_audit", 2, i.get("slot", ""), i["message"], ours,
                    how=DAMAGE_TEST, src=f"kit audit: {i['code']} ({i['severity']})", suffix=f"{i['code']}{k}")

    # ---- ability traits ----
    for cid, recs in sorted(records.items()):
        for slot, r in recs.items():
            if r.review is None:
                continue
            if not r.traits:
                add(cid, "ability_no_effects", 5, slot, "Confirm: no hard CC, no dash/blink, no escape.",
                    "none", how="Use the ability in game and watch what it does.", src=f"AI review batch {r.review.batch}")
                continue
            desc = "; ".join(f"{TRAITS[t.trait].label}" + (f" ({QUAL.get(t.qualifier, t.qualifier)})" if t.qualifier and t.status.value != 'derived' else "")
                             for t in r.traits if t.trait in TRAITS)
            lang = any(d.kind == "language_disagreement" for d in r.discrepancies)
            high = lang or slot == "r" or any(t.qualifier == "conditional" for t in r.traits) \
                or r.has("engage") or r.has("self_escape") or r.has("disengage")
            add(cid, "ability_traits_priority" if high else "ability_traits", 3 if high else 4, slot,
                ("English and Chinese texts name different effects. " if lang else "")
                + "Confirm each listed effect and its grade.", desc,
                how="Use the ability in game (on a dummy or in a match) and check each effect; note any that is "
                    "wrong or missing.", src=f"AI review batch {r.review.batch}")

    order = list(CATEGORY)
    rows.sort(key=lambda r: (int(r["priority"]), order.index(r["category"]), r["champion"], r["slot"]))
    return rows


def main() -> int:
    rows = build_rows()
    if CSV_OUT.exists():  # keep results already entered
        with CSV_OUT.open(encoding="utf-8-sig", newline="") as fh:
            old = {r["check_id"]: r for r in csv.DictReader(fh)}
        for r in rows:
            if r["check_id"] in old:
                for k in ("result", "observed", "notes"):
                    r[k] = old[r["check_id"]].get(k, "")
    with CSV_OUT.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)

    from collections import Counter
    by_cat = Counter(r["category"] for r in rows)
    lines = ["# In-game verification checklist (generated)", "",
             "Generated by `scripts/build_ingame_checklist.py` from everything the repository marks as unverified. "
             "Fill in `data/verification/ingame_checklist.csv` (columns `result`: confirmed / different / unsure, "
             "`observed`, `notes`); re-running the script keeps your entries.", "",
             f"Total checks: {len(rows)}. Work top to bottom: priority 1 changes the most numbers per check.", "",
             "| Priority | Category | Checks |", "|---|---|---|"]
    for cat in CATEGORY:
        if by_cat[cat]:
            prio = next(r["priority"] for r in rows if r["category"] == cat)
            lines.append(f"| {prio} | {CATEGORY[cat]} | {by_cat[cat]} |")
    lines += ["", "Grades: *reliable* = point-and-click or unavoidable; *skillshot* = can be dodged; *conditional* = only "
              "in a stated situation; *any direction* / *needs a target* for dashes and blinks.", "",
              "Not listed: the 142 cast-time placeholders (cannot be timed reliably by eye) and modelling assumptions "
              "for item actives (they are design choices, not game data).", ""]
    for cat in CATEGORY:
        cat_rows = [r for r in rows if r["category"] == cat]
        if not cat_rows:
            continue
        lines += [f"## P{cat_rows[0]['priority']}: {CATEGORY[cat]} ({len(cat_rows)})", "",
                  f"How to test: {cat_rows[0]['how_to_test']}", "",
                  "| # | Champion / item | Slot | Ability | Check | Our value | Alternative |", "|---|---|---|---|---|---|---|"]
        for i, r in enumerate(cat_rows, 1):
            cell = lambda s: s.replace("|", "/").replace("\n", " ")  # noqa: E731
            lines.append(f"| {i} | {cell(r['champion'])} | {r['slot']} | {cell(r['ability'])} | {cell(r['what_to_check'])} "
                         f"| {cell(r['our_value'])} | {cell(r['alternative_value'])} |")
        lines.append("")
    MD_OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {CSV_OUT.relative_to(ROOT)} and {MD_OUT.relative_to(ROOT)}: {len(rows)} checks")
    for cat in CATEGORY:
        print(f"  {by_cat[cat]:4d}  {cat}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
