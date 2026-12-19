"""Build per-champion draft traits offline from the raw Tencent snapshot (deterministic).

Usage:  uv run python scripts/build_draft_data.py

Output: data/draft/champion_traits.json

* positions (official): the hero's ``lane`` field in hero_list.js, in the listed order
  (单人路 Baron, 打野 Jungle, 中路 Mid, 射手 Dragon, 辅助 Support).
* official design ratings (official): hero_list.js ``damage``, ``surviveL`` (durability),
  ``assistL`` (utility), ``difficultyL``; each 1-3. These are Tencent's own champion-select
  ratings, not measured statistics.
* ability traits (derived, schema 2): keyword matches per ability (passive, Q, W, E, R) in two
  official texts: the Tencent Chinese tooltip (all ranks) and the official Riot English site
  description (data/localization/en_us.json). Every match records the matched word. Keyword
  rules miss unusual wording and cannot judge reliability or conditions, so these values are
  ``derived``; hand-reviewed records in data/draft/ability_reviews.json take precedence
  (src/wr_damage_lab/draft/abilities.py). Where the two languages disagree the ability is a
  review priority.
* the v1 rule (``ability_traits``: hard CC types, slow, mobility over the Chinese tooltip) is
  kept unchanged for each active ability as ``v1`` so earlier results stay auditable.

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
ALL_SLOTS = ("passive", *SLOTS)

POSITIONS = {"单人路": "baron", "打野": "jungle", "中路": "mid", "射手": "dragon", "辅助": "support"}

# ---- v1 rule (M4), unchanged ------------------------------------------------------------------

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


def _first_match(pattern: str, text: str, flags: int = 0) -> str | None:
    m = re.search(pattern, text, flags)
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


# ---- schema 2 vocabulary ------------------------------------------------------------------------
# Trait ids are defined in src/wr_damage_lab/draft/abilities.py (TRAITS); a test checks both agree.
# Effects on the caster (immunity, speed, shields) are matched on the raw text; effects on enemies
# are matched after the immunity clauses are removed.

ZH_ENEMY: dict[str, str] = {
    "stun": r"眩晕|晕眩|击晕",
    "knockup": r"击飞|浮空|挑飞|击至空中",
    "knockback": r"击退|弹开",
    "pull": r"拉向|拉回|拖拽|勾住|拉至|拽向|拉到",
    "root": r"禁锢|束缚|定身",
    "suppression": r"压制",
    "charm": r"魅惑",
    "fear": r"恐惧",
    "taunt": r"嘲讽",
    "silence": r"沉默",
    "sleep": r"睡眠|昏睡|入睡",
    "polymorph": r"变形|变成[^。；，]{0,6}(?:小动物|动物)",
    "ground": r"缚地",
    "blind": r"致盲",
    "slow": SLOW,
}
ZH_SELF: dict[str, str] = {
    "dash": r"冲刺|冲锋|突进|跃向|跳跃|飞跃|跃至|冲向|跃起|翻滚",
    "blink": r"闪烁|瞬移|传送",
    "shield": r"护盾",
    "heal": r"治疗|回复[^。；，]{0,8}生命|生命偷取|吸血",
    "damage_reduction": r"伤害减免|减免[^。；，]{0,6}伤害|受到的伤害(?:降低|减少)|减少[^。；，]{0,8}受到的[^。；，]{0,4}伤害",
    "untargetable": r"不可选取|无法被选取|不可被选中|无法被选中|无法选中|不可被选取",
    "invulnerable": r"无敌|凝滞|免疫所有伤害|免疫伤害",
    "cc_immune": r"免疫[^。；，,]{0,6}(?:控制|限制)|不可阻挡|霸体",
    "cleanse": r"净化|(?:移除|解除)[^。；，]{0,10}(?:控制|减益|限制)",
    "stealth": r"隐身|隐形|潜行|伪装",
    "speed_boost": r"(?:提升|增加|提高|获得)[^。；，]{0,10}移(?:动)?速|移(?:动)?速(?:度)?(?:提升|提高|增加)|加速",
}
EN: dict[str, str] = {
    "stun": r"\bstun(?:s|ned|ning)?\b",
    "knockup": r"\bknock(?:s|ing|ed)? (?:\w+ ){0,3}(?:up|airborne|into the air)\b|\bairborne\b",
    "knockback": r"\bknock(?:s|ing|ed)? (?:\w+ ){0,3}(?:back|away|aside)\b|\bpush(?:es|ing)?\b",
    "pull": r"\bpull(?:s|ing|ed)?\b|\bhook|\bdrag(?:s|ging)?\b",
    "root": r"\broot(?:s|ed|ing)?\b",
    "suppression": r"\bsuppress",
    "charm": r"\bcharm",
    "fear": r"\bfear(?:s|ed|ing)?\b|\bflee(?:s|ing)?\b",
    "taunt": r"\btaunt",
    "silence": r"\bsilenc",
    "sleep": r"\bsleep|\bdrowsy|\basleep",
    "polymorph": r"\bpolymorph",
    "ground": r"\bgrounded\b",
    "blind": r"\bblind",
    "slow": r"\bslow(?:s|ed|ing)?\b",
    "dash": r"\bdash|\bleap|\blunge|\bjump|\bvault|\bcharges? (?:forward|toward|into|in a direction)",
    "blink": r"\bblink|\bteleport",
    "shield": r"\bshield",
    "heal": r"\bheal(?:s|ed|ing)?\b|\brestores? (?:\w+ ){0,2}health|\bvamp|\blife ?steal",
    "damage_reduction": r"damage reduction|\breduc\w* (?:the )?(?:incoming )?damage|\btakes? (?:\w+ ){0,2}less damage",
    "untargetable": r"\buntargetable",
    "invulnerable": r"\binvulnerab|\bstasis",
    "cc_immune": r"\bunstoppable|\bimmune to (?:crowd control|disables)|\bcannot be (?:stopped|interrupted)",
    "cleanse": r"\bcleans|\bremoves? (?:all )?(?:crowd control|disables|debuffs)",
    "stealth": r"\binvisib|\bcamouflage|\bstealth",
    "speed_boost": r"\b(?:gain|grant|increas)\w* (?:\w+ ){0,4}(?:movement|move) speed",
}


def derived_zh(text: str) -> dict[str, str]:
    stripped = re.sub(IMMUNITY, " ", text)
    out = {k: w for k, p in ZH_ENEMY.items() if (w := _first_match(p, stripped))}
    out.update({k: w for k, p in ZH_SELF.items() if (w := _first_match(p, text))})
    return dict(sorted(out.items()))


def derived_en(text: str) -> dict[str, str]:
    return dict(sorted((k, w) for k, p in EN.items() if (w := _first_match(p, text, re.IGNORECASE))))


def build(data_dir: Path = DATA) -> dict[str, object]:
    tencent = data_dir / "raw" / "tencent_lrlib" / "7.3"
    manifest = _read(tencent / "manifest.json")
    hero_list: dict[str, dict[str, object]] = _read(tencent / "hero_list.js")["heroList"]  # type: ignore[index]
    loc_all = _read(data_dir / "localization" / "en_us.json")
    loc = loc_all["champions"]  # type: ignore[index]
    loc_ab = loc_all["abilities"]  # type: ignore[index]
    src = f"Tencent Wild Rift lrlib API 7.3 (data/raw/tencent_lrlib/7.3, fetched {manifest['fetched_at_utc']})"  # type: ignore[index]
    champions: dict[str, object] = {}
    for cid, entry in sorted(loc.items()):  # type: ignore[union-attr]
        hid = str(entry["tencent_id"])
        hero = hero_list[hid]
        detail = _read(tencent / "hero" / f"{hid}.js")["spells"]  # type: ignore[index]
        lanes = [POSITIONS[x] for x in str(hero["lane"]).split(";") if x in POSITIONS]
        abilities = {}
        for i, slot in enumerate(ALL_SLOTS):  # spells are ordered P, Q, W, E, R
            sp = detail[i] if i < len(detail) else {}
            zh = " ".join(sp.get("detail") or [sp.get("description") or ""])
            en = str((loc_ab.get(f"{cid}.{slot}") or {}).get("en_description") or "")  # type: ignore[union-attr]
            rec: dict[str, object] = {"derived_zh": derived_zh(zh), "derived_en": derived_en(en), "has_en_text": bool(en)}
            if slot != "passive":
                rec["v1"] = ability_traits(zh)
            abilities[slot] = rec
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
        "schema_version": 2,
        "source": src,
        "source_patch": "7.3f",
        "en_source": "official Riot Wild Rift site descriptions (data/localization/en_us.json; pages are not patch-stamped)",
        "statuses": {
            "positions": "official (hero_list.js lane, listed order)",
            "ratings": "official (hero_list.js damage / surviveL / assistL / difficultyL, 1-3 champion-select ratings)",
            "abilities": ("derived (keyword match in the official Chinese tooltip and the official English description; "
                          "reviewed records in data/draft/ability_reviews.json take precedence)"),
        },
        "keywords": {
            "v1": {"hard_cc": HARD_CC, "slow": SLOW, "mobility": MOBILITY},
            "zh_enemy_effects": ZH_ENEMY, "zh_self_effects": ZH_SELF, "en": EN,
            "ignored_immunity_clauses": IMMUNITY,
        },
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
