"""Unit tests for build validation, stat aggregation, and Phase 1 engine bridge."""

import pytest

from wr_damage_lab.data_loader import load_game_database
from wr_damage_lab.engine import CritMode, DamageType, calculate_damage
from wr_damage_lab.models import (
    BuildValidationError,
    StatBlock,
    aggregate_champion_stats,
)


def test_stat_block_combine_and_scale() -> None:
    a = StatBlock(attack_damage=40.0, pct_armor_pen=[0.30])
    b = StatBlock(attack_damage=35.0, attack_speed=0.30, pct_armor_pen=[0.10])
    combined = a + b
    assert combined.attack_damage == pytest.approx(75.0)
    assert combined.attack_speed == pytest.approx(0.30)
    assert combined.pct_armor_pen == [0.30, 0.10]

    scaled = StatBlock(attack_speed=0.06, move_speed_pct=0.01).scaled(5)
    assert scaled.attack_speed == pytest.approx(0.30)
    assert scaled.move_speed_pct == pytest.approx(0.05)


def test_aggregate_yone_patch_7_3_build_and_bridge_to_engine() -> None:
    db = load_game_database()
    yone = db.get_champion("yone")
    items = db.get_items(
        [
            "berserkers_greaves",
            "blade_of_the_ruined_king",
            "infinity_edge",
            "mortal_reminder",
            "immortal_shieldbow",
        ]
    )
    runes = db.get_runes(["lethal_tempo", "brutal", "legend_alacrity", "coup_de_grace"])

    # Simulate 6 Lethal Tempo stacks (6*8%=48%) + 10 Alacrity stacks (10*1.5%=15%)
    extra = StatBlock(attack_speed=0.48 + 0.15)
    stats = aggregate_champion_stats(
        champion=yone,
        level=15,
        items=items,
        runes=runes,
        extra_stats=extra,
        attack_speed_cap=db.metadata.system_constants.attack_speed_cap,
    )

    assert stats.base_ad == pytest.approx(110.0)
    # AD: BotRK 40 + IE 75 + MR 35 + Shieldbow 55 = 205
    assert stats.bonus_ad == pytest.approx(205.0)
    assert stats.total_ad == pytest.approx(315.0)
    # Crit chance: IE 25% + MR 25% + Shieldbow 25% = 75% raw (before Yone passive)
    assert stats.crit_chance == pytest.approx(0.75)
    assert stats.bonus_crit_damage == pytest.approx(0.30)
    assert stats.pct_armor_pen == [0.30]
    # BotRK 3100 (corrected from 3000 in DECISIONS D-015: WR patch notes 7.3 + Tencent equip.js)
    assert stats.total_gold_cost == 1200 + 3100 + 3500 + 3000 + 3000

    # AS: base_bonus 0.28 + 14*0.032 (0.448) + Greaves 0.30 + BotRK 0.30 + Alacrity base 0.03 + extra 0.63 = 1.988
    expected_uncapped_as = 0.625 + 0.625 * (0.28 + 0.448 + 0.30 + 0.30 + 0.03 + 0.63)
    assert stats.uncapped_attack_speed == pytest.approx(expected_uncapped_as)
    assert stats.total_attack_speed == pytest.approx(min(3.0, expected_uncapped_as))

    # Bridge into Phase 1 calculate_damage (guaranteed crit against 100 armor)
    dmg = calculate_damage(
        raw_damage=stats.total_ad,
        damage_type=DamageType.PHYSICAL,
        target_resistance=100.0,
        penetration=stats.to_penetration_profile(DamageType.PHYSICAL),
        crit=stats.to_crit_config(mode=CritMode.GUARANTEED),
    )
    # Effective armor = 100 * 0.70 = 70 -> mult = 100 / 170; crit = 2.30 * 315 = 724.5
    assert dmg.final_damage == pytest.approx((315.0 * 2.30) * (100.0 / 170.0))


def test_attack_speed_cap_at_3_0() -> None:
    db = load_game_database()
    yone = db.get_champion("yone")
    stats = aggregate_champion_stats(
        champion=yone,
        level=15,
        extra_stats=StatBlock(attack_speed=5.0),
        attack_speed_cap=3.0,
    )
    assert stats.uncapped_attack_speed > 3.0
    assert stats.total_attack_speed == pytest.approx(3.0)


def test_ability_haste_and_move_speed_aggregation() -> None:
    db = load_game_database()
    yone = db.get_champion("yone")
    items = db.get_items(["berserkers_greaves", "youmuus_ghostblade", "phantom_dancer"])
    stats = aggregate_champion_stats(champion=yone, level=1, items=items)

    # AH = 15 -> CDR = 15 / 115
    assert stats.ability_haste == pytest.approx(15.0)
    assert stats.cooldown_reduction_pct == pytest.approx(15.0 / 115.0)
    # MS = (345 + 45) * (1 + 0.04 + 0.07) = 390 * 1.11
    assert stats.move_speed == pytest.approx(390.0 * 1.11)


def test_build_validation_rejects_invalid_combinations() -> None:
    db = load_game_database()
    yone = db.get_champion("yone")

    # Two armor_pen exclusive group items
    with pytest.raises(BuildValidationError, match="exclusive group"):
        aggregate_champion_stats(
            yone,
            level=10,
            items=db.get_items(["mortal_reminder", "terminus"]),
        )

    # Two boots
    with pytest.raises(BuildValidationError, match="at most 1 boots"):
        aggregate_champion_stats(
            yone,
            level=10,
            items=db.get_items(["berserkers_greaves", "gluttonous_greaves"]),
        )

    # Duplicate item
    with pytest.raises(BuildValidationError, match="Duplicate item"):
        aggregate_champion_stats(
            yone,
            level=10,
            items=db.get_items(["infinity_edge", "infinity_edge"]),
        )

    # More than 5 non-boots items
    with pytest.raises(BuildValidationError, match="at most 5 non-boots"):
        aggregate_champion_stats(
            yone,
            level=10,
            items=db.get_items(
                [
                    "infinity_edge",
                    "phantom_dancer",
                    "bloodthirster",
                    "blade_of_the_ruined_king",
                    "wits_end",
                    "deaths_dance",
                ]
            ),
        )

    # Two keystones
    with pytest.raises(BuildValidationError, match="keystone"):
        aggregate_champion_stats(
            yone,
            level=10,
            runes=db.get_runes(["lethal_tempo", "conqueror"]),
        )
