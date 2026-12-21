"""D-026 fix 2: heals and shields imported from official tooltips, and enchanter/tank scoring that uses them."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from wr_damage_lab.champions.generic import GenericSkillRanks
from wr_damage_lab.champions.yone import TargetProfile
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.models.build import aggregate_champion_stats
from wr_damage_lab.importers.wr_tooltip import extract_utility
from wr_damage_lab.optimizer import OptimizerConfig, optimize_champion_build
from wr_damage_lab.optimizer.role_defaults import TANK_SURVIVABILITY_WEIGHT, role_defaults
from wr_damage_lab.optimizer.yone_optimizer import kit_utility_output

ROOT = Path(__file__).resolve().parents[2]
db = load_game_database()
KITS = load_all_kits(expected_patch=db.metadata.patch_version)


# ---- parsing ------------------------------------------------------------------------------------------

def test_heal_and_overflow_shield() -> None:
    util, notes = extract_utility(["对一名我方英雄进行50生命值（50+55%法术强度）的治疗。 溢出的治疗量将转化为护盾，护盾值最大为50(50+55%法术强度)。"], "w")
    heal, shield = util
    assert (heal["kind"], heal["target"], heal["base"], heal["ap_ratio"], heal["conditional"]) == ("heal", "ally", [50.0], 0.55, False)
    assert shield["kind"] == "shield" and shield["conditional"] is True  # overflow only
    assert not notes


@pytest.mark.parametrize("text,kind,target,base,ap", [
    ("给自身以及血量最少的我方英雄施加一层可吸收80伤害（80+50%法术强度）的护盾", "shield", "self_and_ally", 80.0, 0.5),
    ("为一名我方英雄提供60护盾（60+65%法术强度），持续3秒", "shield", "ally", 60.0, 0.65),
    ("对自己及附近的我方英雄提供一个可以免受50伤害（50+30%法术强度）的护盾", "shield", "self_and_ally", 50.0, 0.3),
    ("获得可吸收80伤害的护盾（80+40%法术强度）和持续3秒的24%攻速加成", "shield", "self", 80.0, 0.4),
    ("并给自身回复13（7+10%攻击力+40%法术强度）生命值", "heal", "self", 7.0, 0.4),
])
def test_official_phrasings(text: str, kind: str, target: str, base: float, ap: float) -> None:
    (u,), _ = extract_utility([text], "e")
    assert (u["kind"], u["target"], u["base"], u["ap_ratio"]) == (kind, target, [base], ap)


def test_unknown_scaling_is_noted_not_guessed() -> None:
    (u,), notes = extract_utility(["同时获得一个可吸收105（35+15%损失生命值）伤害的护盾，持续2.5秒"], "e")
    assert u["base"] == [35.0] and not any(k.endswith("ratio") for k in u)
    assert notes and "[unknown]" in notes[0] and "损失生命值" in notes[0]


def test_not_a_heal_when_it_is_a_health_stat_or_damage() -> None:
    assert extract_utility(["获得300生命值（300+50%法术强度），持续5秒"], "w")[0] == []



def test_two_cast_modes_with_the_same_amount_are_one_entry() -> None:
    milio_w = KITS["milio"].w.utility
    assert len(milio_w) == 1 and milio_w[0].target == "self_and_ally"


# ---- imported data ------------------------------------------------------------------------------------

def test_every_utility_quotes_its_official_tooltip_and_leaks_no_private_keys() -> None:
    hero_text = {json.loads(f.read_text(encoding="utf-8"))["hero"]["alias"]: f.read_text(encoding="utf-8")
                 for f in (ROOT / "data" / "raw" / "tencent_lrlib" / "7.3" / "hero").glob("*.js")}
    raw_all = "\n".join(json.dumps(json.loads(t), ensure_ascii=False) for t in hero_text.values())
    n = 0
    for f in (ROOT / "data" / "kits").glob("*.json"):
        kit = json.loads(f.read_text(encoding="utf-8"))
        for slot in ("passive", "q", "w", "e", "r"):
            for u in kit[slot].get("utility", []):
                assert u["source"] == "tencent_7.3" and u["source_text"] in raw_all, (f.name, u["source_text"])
                assert not any(k.startswith("_") for k in u), (f.name, u)
                n += 1
    assert n > 60


def test_inferred_utility_ratios_are_noted() -> None:
    assert KITS["nautilus"].w.utility[0].max_hp_ratio == 0.11  # 146 = 70 + 11% x 690
    assert KITS["zilean"].w.utility[0].ap_ratio == 0.45
    for cid in ("nautilus", "zilean", "shen"):
        assert any("[inferred]" in n and "D-026" in n for n in KITS[cid].unverified_notes), cid


def test_enchanters_have_kit_utility() -> None:
    for cid in ("soraka", "janna", "nami", "lulu", "sona", "karma", "milio", "yuumi", "seraphine", "bard"):
        assert any(not u.conditional for s in ("q", "w", "e", "r") for u in getattr(KITS[cid], s).utility), cid


# ---- scoring ------------------------------------------------------------------------------------------

def _agg(cid: str, item_ids: list[str]):  # type: ignore[no-untyped-def]
    return aggregate_champion_stats(champion=db.get_champion(cid), level=15, items=[db.items[i] for i in item_ids], runes=[])


def test_kit_utility_follows_the_kit() -> None:
    ranks = GenericSkillRanks()
    base = _agg("soraka", [])
    u0 = kit_utility_output(KITS["soraka"], ranks, base, 0.0, 6.0)
    assert u0 > 0
    assert kit_utility_output(KITS["soraka"], ranks, base, 100.0, 6.0) > u0  # her heals scale with AP
    assert kit_utility_output(KITS["soraka"], ranks, base, 0.0, 12.0) > u0  # more casts in a longer fight
    assert kit_utility_output(KITS["jinx"], ranks, _agg("jinx", []), 100.0, 6.0) == 0.0  # no heals/shields
    # Soraka's AP heal ratio (55%) is larger than Nami's (30%): AP is worth more to her kit.
    gain = lambda c: kit_utility_output(KITS[c], ranks, _agg(c, []), 100.0, 6.0) - kit_utility_output(KITS[c], ranks, _agg(c, []), 0.0, 6.0)  # noqa: E731
    assert gain("soraka") > gain("nami") > 0


def test_tank_default_puts_survivability_first() -> None:
    assert role_defaults(KITS["leona"]).survivability_weight == TANK_SURVIVABILITY_WEIGHT
    assert role_defaults(KITS["darius"]).survivability_weight == 0.0


def _top(cid: str) -> list[str]:
    d = role_defaults(KITS[cid])
    cfg = OptimizerConfig(objective=d.goal, beam_width=10, top_k=1, fight_duration_seconds=d.fight_seconds,
                          survivability_weight=d.survivability_weight)
    res = optimize_champion_build(db.get_champion(cid), KITS[cid], list(db.items.values()), [], level=15,
                                  target=TargetProfile(max_hp=2500, armor=100, magic_resist=60, bonus_hp=500),
                                  config=cfg, rune_catalog=list(db.runes.values()))
    return res.recommendations[0].item_ids


def test_default_tank_and_enchanter_builds_fit_the_role() -> None:
    # Regression guard for the diagnostic that found AD lethality on Leona and mage builds on Janna (D-026).
    def defensive(i: str) -> bool:
        s = db.items[i].stats
        return (s.armor or 0) + (s.magic_resist or 0) > 0 or (s.health or 0) >= 300
    assert sum(defensive(i) for i in _top("leona")) >= 4
    support_items = {"redemption", "ardent_censer", "harmonic_echo", "imperial_mandate", "staff_of_flowing_water"}
    assert sum(i in support_items for i in _top("janna")) >= 2
