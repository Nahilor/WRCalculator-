"""Unit tests for Yone's Wild Rift Patch 7.3h passive and abilities."""

import pytest

from wr_damage_lab.champions import (
    TargetProfile,
    YoneCalculator,
    YoneSkillRanks,
    apply_way_of_the_hunter,
)
from wr_damage_lab.data_loader import load_game_database, load_yone_kit
from wr_damage_lab.engine import CritMode, DamageType
from wr_damage_lab.models import StatBlock, aggregate_champion_stats


def test_load_yone_kit_matches_patch() -> None:
    db = load_game_database()
    kit = load_yone_kit(expected_patch=db.metadata.patch_version)
    assert kit.champion_id == "yone"
    assert kit.passive.excess_crit_to_ad_ratio == pytest.approx(0.5)
    assert kit.passive.crit_damage_modifier == pytest.approx(0.90)
    assert kit.w.target_max_hp_ratio == [0.09, 0.10, 0.11, 0.12]


def test_way_of_the_hunter_crit_doubling_excess_ad_and_q_cooldown() -> None:
    db = load_game_database()
    yone = db.get_champion("yone")
    kit = load_yone_kit()

    # Level 1 with no items: Q cooldown should start at 4.0s
    lvl1_stats = aggregate_champion_stats(yone, level=1)
    eff1 = apply_way_of_the_hunter(lvl1_stats, kit)
    assert eff1.q_bonus_as == pytest.approx(0.0)
    assert eff1.q_cooldown == pytest.approx(4.0)

    # 3 crit items (75% raw crit) -> doubled to 150% -> 50% excess crit -> +25 bonus AD (0.5 ratio)
    items = db.get_items(
        [
            "berserkers_greaves",
            "infinity_edge",
            "mortal_reminder",
            "immortal_shieldbow",
            "blade_of_the_ruined_king",
        ]
    )
    stats15 = aggregate_champion_stats(yone, level=15, items=items)
    eff15 = apply_way_of_the_hunter(stats15, kit)

    assert eff15.raw_crit_chance == pytest.approx(0.75)
    assert eff15.effective_crit_chance == pytest.approx(1.0)
    assert eff15.excess_crit_chance == pytest.approx(0.50)
    assert eff15.bonus_ad_from_excess_crit == pytest.approx(25.0)
    # Item bonus AD: 75 + 35 + 55 + 40 = 205; + 25 excess crit AD = 230
    assert eff15.effective_bonus_ad == pytest.approx(230.0)
    # Level 15 base AD = 110 -> total AD = 340
    assert eff15.effective_total_ad == pytest.approx(340.0)

    # Q bonus AS: 14*0.032 (0.448) + Greaves (0.30) + BotRK (0.30) = 1.048
    expected_q_cd = 4.0 * (1.0 - 0.60 * 1.048)
    assert eff15.q_cooldown == pytest.approx(expected_q_cd)

    # With extra AS pushing past 111.11%, Q caps at 1.33s
    capped_stats = aggregate_champion_stats(
        yone,
        level=15,
        items=items,
        extra_stats=StatBlock(attack_speed=0.50),
    )
    eff_capped = apply_way_of_the_hunter(capped_stats, kit)
    assert eff_capped.q_cooldown == pytest.approx(1.33)


def test_yone_basic_attacks_first_and_second_strike_with_on_hit() -> None:
    db = load_game_database()
    yone = db.get_champion("yone")
    kit = load_yone_kit()
    items = db.get_items(["infinity_edge", "blade_of_the_ruined_king", "wits_end"])
    runes = db.get_runes(["brutal"])

    # IE gives 25% raw -> 50% doubled crit, +30% crit dmg -> 2.30 * 0.90 = 2.07 crit mult
    stats = aggregate_champion_stats(yone, level=15, items=items, runes=runes)
    calc = YoneCalculator(kit, stats, items=items, runes=runes)
    target = TargetProfile(max_hp=2000.0, current_hp=2000.0, armor=100.0, magic_resist=100.0)

    # Base AD 110 + IE 75 + BotRK 40 = 225 total AD (115 bonus AD)
    # 1st AA (guaranteed crit): raw phys = 225 * 2.07 = 465.75
    # BotRK on-hit = 0.09 * 2000 = 180 phys; Brutal = 6 + 0.08 * 115 = 15.2 phys
    # Wit's End = 40 magic
    # Against 100 armor / 100 MR (0.5 multiplier each):
    aa1 = calc.basic_attack(target, is_second_strike=False, crit_mode=CritMode.GUARANTEED)
    assert aa1.physical_damage == pytest.approx((465.75 + 180.0 + 15.2) * 0.5)
    assert aa1.magical_damage == pytest.approx(40.0 * 0.5)
    assert aa1.true_damage == pytest.approx(0.0)

    # 2nd AA (Azakana blade, guaranteed crit): AA splits 50% phys (232.875) + 50% magic (232.875)
    aa2 = calc.basic_attack(target, is_second_strike=True, crit_mode=CritMode.GUARANTEED)
    assert aa2.physical_damage == pytest.approx((232.875 + 180.0 + 15.2) * 0.5)
    assert aa2.magical_damage == pytest.approx((232.875 + 40.0) * 0.5)


def test_mortal_steel_base_damage_does_not_crit_and_on_hit_respects_first_target() -> None:
    db = load_game_database()
    yone = db.get_champion("yone")
    kit = load_yone_kit()
    items = db.get_items(["infinity_edge", "wits_end"])

    stats = aggregate_champion_stats(yone, level=15, items=items)
    calc = YoneCalculator(kit, stats, items=items, ranks=YoneSkillRanks(q=4))
    target = TargetProfile(max_hp=2000.0, armor=100.0, magic_resist=100.0)

    # Total AD = 110 + 75 = 185. Crit mult = 2.30 * 0.90 = 2.07
    # Q base (rank 4) = 90 (no crit!) + 185 * 2.07 = 472.95 raw physical
    # Plus Wit's End 40 magic on first target
    q_first = calc.mortal_steel(target, crit_mode=CritMode.GUARANTEED, is_first_target=True)
    assert q_first.physical_damage == pytest.approx((90.0 + 185.0 * 2.07) * 0.5)
    assert q_first.magical_damage == pytest.approx(40.0 * 0.5)

    q_secondary = calc.mortal_steel(target, crit_mode=CritMode.GUARANTEED, is_first_target=False)
    assert q_secondary.physical_damage == pytest.approx((90.0 + 185.0 * 2.07) * 0.5)
    assert q_secondary.magical_damage == pytest.approx(0.0)


def test_spirit_cleave_and_fate_sealed_mixed_splits() -> None:
    db = load_game_database()
    yone = db.get_champion("yone")
    kit = load_yone_kit()
    items = db.get_items(["infinity_edge"])

    stats = aggregate_champion_stats(yone, level=15, items=items)
    calc = YoneCalculator(kit, stats, items=items, ranks=YoneSkillRanks(w=4, r=3))
    target = TargetProfile(max_hp=3000.0, armor=100.0, magic_resist=0.0)

    # W rank 4: 65 + 12% of 3000 = 65 + 360 = 425 total -> 212.5 phys + 212.5 magic
    w_res = calc.spirit_cleave(target)
    assert w_res.physical_damage == pytest.approx(212.5 * 0.5)
    assert w_res.magical_damage == pytest.approx(212.5 * 1.0)

    # R rank 3: 550 + 60% of 185 AD = 550 + 111 = 661 total -> 330.5 phys + 330.5 magic
    r_res = calc.fate_sealed(target)
    assert r_res.physical_damage == pytest.approx(330.5 * 0.5)
    assert r_res.magical_damage == pytest.approx(330.5 * 1.0)


def test_soul_unbound_detonation_true_damage() -> None:
    db = load_game_database()
    yone = db.get_champion("yone")
    kit = load_yone_kit()
    stats = aggregate_champion_stats(yone, level=15)
    calc = YoneCalculator(kit, stats, ranks=YoneSkillRanks(e=4))

    # Rank 4 E repeats 35% of post-mitigation damage as True Damage
    e_with_procs = calc.soul_unbound_detonation(
        post_mitigation_attack_and_ability_damage=1000.0,
        post_mitigation_item_and_rune_damage=200.0,
    )
    assert e_with_procs.damage_type == DamageType.TRUE
    assert e_with_procs.final_damage == pytest.approx(1200.0 * 0.35)

    e_abilities_only = calc.soul_unbound_detonation(
        post_mitigation_attack_and_ability_damage=1000.0,
        post_mitigation_item_and_rune_damage=200.0,
        include_item_and_rune_damage=False,
    )
    assert e_abilities_only.final_damage == pytest.approx(1000.0 * 0.35)
