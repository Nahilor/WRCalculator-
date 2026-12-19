"""Build per-champion draft traits offline from the raw Tencent snapshot (deterministic).

Usage:  uv run python scripts/build_draft_data.py

Output: data/draft/champion_traits.json

* positions (official): the hero's ``lane`` field in hero_list.js, in the listed order
  (单人路 Baron, 打野 Jungle, 中路 Mid, 射手 Dragon, 辅助 Support).
* official design ratings (official): hero_list.js ``damage``, ``surviveL`` (durability),
  ``assistL`` (utility), ``difficultyL``; each 1-3. These are Tencent's own champion-select
  ratings, not measured statistics.
* ability control traits (derived): keyword matches in each active ability's official Chinese
  tooltip: hard crowd control by type, slows, and self-mobility. Every match records the matched
  word. Keyword rules miss unusual wording and cannot judge reliability (range, cast time), so
  these values are labelled ``derived``.

Champion ids map to Tencent hero ids through data/localization/en_us.json (tested mapping).
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "draft" / "champion_traits.json"
SLOTS = ("q", "w", "e", "r")

POSITIONS = {"单人路": "baron", "打野": "jungle", "中路": "mid", "射手": "dragon", "辅助": "support"}

# Hard crowd control: the target loses control of movement or actions.
HARD_CC: dict[str, str] = {
    "stun": r"眩晕|晕眩|击晕",
    "knockup": r"击飞|浮空",
    "root": r"禁锢|束缚|定身",
    "taunt": r"嘲讽",
    "fear": r"恐惧",
    "charm": r"魅惑",
    "silence": r"沉默",
    "suppress": r"压制",
    "sleep": r"睡眠|昏睡",
    "knockback": r"击退",
    "pull": r"拉向|拉回|拖拽|勾住|拉至",
}
SLOW = r"减速|降低[^。；]{0,12}移(?:动)?速|移(?:动)?速(?:度)?降低"
MOBILITY = r"冲刺|冲锋|跃向|跳跃|突进|闪烁|位移|飞跃|跃至|冲向|跃起|拽向|拉到|传送至"


def _read(p: Path) -> object:
    return json.loads(p.read_text(encoding="utf-8"))


def _first_match(pattern: str, text: str) -> str | None:
    m = re.search(pattern, text)
    return m.group(0) if m else None


# Immunity clauses ("免疫所有减速效果", "免疫控制", "不受...影响") describe the caster, not CC dealt.
IMMUNITY = r"免疫[^。；，,]{0,10}|不受[^。；，,]{0,10}"


def ability_traits(text: str) -> dict[str, object]:
    text = re.sub(IMMUNITY, " ", text)
    hard = {k: w for k, p in HARD_CC.items() if (w := _first_match(p, text))}
    slow = _first_match(SLOW, text)
    mob = _first_match(MOBILITY, text)
    return {
        "hard_cc": sorted(hard),
        "slow": slow is not None,
        "mobility": mob is not None,
        "evidence": sorted({*hard.values(), *(x for x in (slow, mob) if x)}),
    }


def build(data_dir: Path = DATA) -> dict[str, object]:
    tencent = data_dir / "raw" / "tencent_lrlib" / "7.3"
    manifest = _read(tencent / "manifest.json")
    hero_list: dict[str, dict[str, object]] = _read(tencent / "hero_list.js")["heroList"]  # type: ignore[index]
    loc = _read(data_dir / "localization" / "en_us.json")["champions"]  # type: ignore[index]
    src = f"Tencent Wild Rift lrlib API 7.3 (data/raw/tencent_lrlib/7.3, fetched {manifest['fetched_at_utc']})"  # type: ignore[index]
    champions: dict[str, object] = {}
    for cid, entry in sorted(loc.items()):  # type: ignore[union-attr]
        hid = str(entry["tencent_id"])
        hero = hero_list[hid]
        detail = _read(tencent / "hero" / f"{hid}.js")["spells"]  # type: ignore[index]
        lanes = [POSITIONS[x] for x in str(hero["lane"]).split(";") if x in POSITIONS]
        abilities = {}
        for i, slot in enumerate(SLOTS, start=1):  # spells are ordered P, Q, W, E, R
            sp = detail[i] if i < len(detail) else {}
            abilities[slot] = ability_traits(" ".join(sp.get("detail") or []))
        champions[cid] = {
            "tencent_id": hid,
            "positions": lanes,
            "ratings": {
                "damage": int(hero["damage"]), "durability": int(hero["surviveL"]),
                "utility": int(hero["assistL"]), "difficulty": int(hero["difficultyL"]),
            },
            "abilities": abilities,
        }
    return {
        "schema_version": 1,
        "source": src,
        "source_patch": "7.3f",
        "statuses": {
            "positions": "official (hero_list.js lane, listed order)",
            "ratings": "official (hero_list.js damage / surviveL / assistL / difficultyL, 1-3 champion-select ratings)",
            "abilities": "derived (keyword match in the official Chinese tooltip; see scripts/build_draft_data.py)",
        },
        "keywords": {"hard_cc": HARD_CC, "slow": SLOW, "mobility": MOBILITY, "ignored_immunity_clauses": IMMUNITY},
        "champions": champions,
    }


def _dump(obj: object) -> str:
    return json.dumps(obj, indent=1, ensure_ascii=False) + "\n"


def main() -> int:
    data = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(_dump(data).encode("utf-8"))
    print(f"wrote {OUT.relative_to(ROOT)}: {len(data['champions'])} champions")  # type: ignore[arg-type]
    return 0


if __name__ == "__main__":
    sys.exit(main())
