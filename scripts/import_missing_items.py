"""Add finished items that exist in the official Tencent snapshot but not in data/items/items.json (D-029).

Stats and cost come from the official record (data/raw/tencent_lrlib/7.3/equip/equip.js).
The English name and passive text come from the community LoL wiki snapshot
(data/raw/lol_wiki/<date>/WRItemData_data.lua), matched by the same item id and checked
against cost; four items the wiki has no id for are linked by their official passive text.
Passive effects are text only (not simulated). Nothing here is verified in-game.

Usage: python scripts/import_missing_items.py   (idempotent: items already present are skipped)
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_localization import _equip_signature  # noqa: E402

EQUIP = ROOT / "data/raw/tencent_lrlib/7.3/equip/equip.js"
WIKI = ROOT / "data/raw/lol_wiki/2026-12-21/WRItemData_data.lua"
ITEMS = ROOT / "data/items/items.json"

# official equipId -> (English name, how the name was matched, exclusive group or None)
WIKI_BY_ID = "wiki entry with the same id and cost"
ADD: dict[str, tuple[str, str, str | None]] = {
    "2142": ("Archangel's Staff", WIKI_BY_ID, "tear"),
    "2183": ("Hollow Radiance", WIKI_BY_ID, None),
    "2185": ("Dusk and Dawn", WIKI_BY_ID, None),
    "2188": ("Echoes of Helia", WIKI_BY_ID, None),
    "2291": ("Guinsoo's Rageblade", WIKI_BY_ID, None),
    "2292": ("Kraken Slayer", WIKI_BY_ID, None),
    "2296": ("Galeforce", WIKI_BY_ID, None),
    "2297": ("Mercurial Scimitar", WIKI_BY_ID, None),
    "2355": ("Winter's Approach", WIKI_BY_ID, "tear"),
    "2363": ("Mantle of the Twelfth Hour", WIKI_BY_ID, "lifeline"),
    "2374": ("Yordle Trap", WIKI_BY_ID, None),
    "2377": ("Radiant Virtue", WIKI_BY_ID, None),
    "2379": ("Knight's Vow", WIKI_BY_ID, None),
    "2380": ("Locket of the Iron Solari", WIKI_BY_ID, None),
    "2381": ("Shurelya's Battlesong", WIKI_BY_ID + " (the wiki also lists Mikael's under 2381; the official "
             "passive here is a movement-speed active, so Shurelya's)", None),
    "2383": ("Gargoyle Stoneplate", WIKI_BY_ID, None),
    "2385": ("Hextech Rocketbelt", WIKI_BY_ID, None),
    "2701": ("Stormsurge", WIKI_BY_ID, None),
    "2804": ("Blackfire Torch", WIKI_BY_ID, None),
    "2278": ("Lord Dominik's Regard", "official passive 巨人杀手 (Giant Slayer: bonus damage vs high bonus HP); "
             "the wiki has no id for it; the name is in WildRiftFire's 7.3h item list", "armor_pen"),
    "2386": ("Zhonya's Hourglass", "official active 凝滞 (Stasis); the wiki has no id for it; "
             "the name is in WildRiftFire's 7.3h item list", None),
    "2387": ("Mikael's Blessing", "official active 净除 (cleanse an ally); the wiki gives it 2381 by mistake", None),
    "2963": ("Bloodletter's Curse", "official passive 恶劣衰朽 (Vile Decay); the wiki has no id for it; "
             "the name is in WildRiftFire's 7.3h item list", None),
}
# Patch overlays newer than the snapshot (data/patches): applied here, as for hand-entered items.
POST_SNAPSHOT = {"guinsoos_rageblade": {"attack_speed": 0.25}}  # 7.3g: 30% -> 25%

_TEXT_STATS = (  # stat lines with no Tencent stat field
    (r"冷却 \+(\d+) 技能急速", "ability_haste", 1.0),
    (r"\+(\d+)% 基础法力回复", "mana_regen_pct", 0.01),
    (r"\+(\d+)% 基础生命回复", "health_regen_pct", 0.01),
)
_PCT_LIST = {"pct_armor_pen", "pct_magic_pen"}


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower().replace("'", "")).strip("_")


def _wiki_entries(lua: str) -> dict[str, dict[str, object]]:
    starts = [(m.start(), m.group(1)) for m in re.finditer(r'^\t\["([^"]+)"\]\s*=\s*\{', lua, re.M)]
    out: dict[str, dict[str, object]] = {}
    for (s, name), nxt in zip(starts, starts[1:] + [(len(lua), "")], strict=True):
        body = lua[s:nxt[0]]
        menu = dict(re.findall(r'\["(physical|magical|defense|support)"\]\s*=\s*(true|false)', body))
        effects = re.findall(r'\["name"\]\s*=\s*"([^"]+)".*?\["description"\]\s*=\s*"((?:[^"\\]|\\.)*)"', body, re.S)
        buy = re.search(r'\["buy"\]\s*=\s*(\d+)', body)
        out[name] = {"menu": menu, "effects": effects, "buy": int(buy.group(1)) if buy else None}
    return out


def _clean(text: str) -> str:
    text = re.sub(r"\{\{(?:[^{}|]+)\|([^{}|]+)(?:\|[^{}]*)?\}\}", r"\1", text)  # {{tmpl|shown|...}} -> shown
    text = re.sub(r"\{\{[^{}]*\}\}", "", text)
    text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]+)\]\]", r"\1", text)
    text = text.replace("'''", "").replace("''", "")  # wiki bold/italic markup
    return re.sub(r"\s+", " ", text.replace("\\n", " ")).strip()


def main() -> None:
    equip = {e["equipId"]: e for e in json.loads(EQUIP.read_text(encoding="utf-8"))["equipList"]}
    wiki = _wiki_entries(WIKI.read_text(encoding="utf-8"))
    catalog = json.loads(ITEMS.read_text(encoding="utf-8"))
    have = {i["id"] for i in catalog["items"]}
    added = []
    for eid, (name, how, group) in ADD.items():
        iid = _slug(name)
        if iid in have:
            continue
        e = equip[eid]
        stats: dict[str, object] = {}
        for k, v in _equip_signature(e).items():
            stats[k] = [v] if k in _PCT_LIST else v
        block = e["description"][0].split("\n\n")[0]
        for pat, field, scale in _TEXT_STATS:
            m = re.search(pat, block)
            if m:
                stats[field] = round(float(m.group(1)) * scale, 4)
        notes = [
            f"[added] Stats and cost from the official Tencent 7.3 snapshot (equip.js [{eid}] {e['name']}); "
            f"English name: {how} (community LoL wiki snapshot data/raw/lol_wiki/2026-12-21) (D-029). Not checked in-game.",
            "[not simulated] Passive and active effects are text only; only the stat lines count in the optimizer.",
        ]
        for field, value in POST_SNAPSHOT.get(iid, {}).items():
            notes.append(f"[patched] {field} {stats.get(field)} -> {value} by the 7.3g patch notes (data/patches/7.3g.json).")
            stats[field] = value
        w = wiki.get(name, {})
        if w.get("buy") not in (None, int(e["price"])):
            raise SystemExit(f"{name}: wiki cost {w['buy']} != official {e['price']}")
        menu = w.get("menu", {})
        # Support only when the wiki lists it under support alone; otherwise the stats decide.
        only_support = [c for c, v in menu.items() if v == "true"] == ["support"]
        category = ("support" if only_support else "physical" if "attack_damage" in stats
                    else "magical" if "ability_power" in stats else "defense")
        passives = [{"id": _slug(n), "name": n, "description": _clean(d) + " (Community wiki text; not simulated.)"}
                    for n, d in w.get("effects", [])]
        added.append({
            "id": iid, "name": name, "patch_version": catalog["patch_version"], "cost": int(e["price"]),
            "is_boots": False, "tier": 3, "category": category, "exclusive_group": group,
            "stats": stats, "passives": passives, "unverified_notes": notes,
        })
    catalog["items"].extend(added)
    ITEMS.write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"added {len(added)} items: {', '.join(a['id'] for a in added)}")


if __name__ == "__main__":
    main()
