"""Unit tests for champion models and Wild Rift linear level scaling."""

import pytest

from wr_damage_lab.data_loader import load_game_database
from wr_damage_lab.models import champion_base_stats_at_level


def test_yone_linear_scaling_level_1_and_15() -> None:
    db = load_game_database()
    yone = db.get_champion("yone")

    lvl1 = champion_base_stats_at_level(yone, 1)
    assert lvl1.health == pytest.approx(650.0)
    assert lvl1.attack_damage == pytest.approx(54.0)
    assert lvl1.armor == pytest.approx(43.0)
    assert lvl1.magic_resist == pytest.approx(38.0)
    assert lvl1.bonus_attack_speed_from_champion == pytest.approx(0.28)
    # Level 1 AS = 0.625 + 0.625 * 0.28 = 0.80
    assert (
        lvl1.base_attack_speed
        + lvl1.attack_speed_ratio * lvl1.bonus_attack_speed_from_champion
    ) == pytest.approx(0.80)

    lvl15 = champion_base_stats_at_level(yone, 15)
    # Linear growth over 14 level-ups
    assert lvl15.health == pytest.approx(650.0 + 14 * 120.0)
    assert lvl15.attack_damage == pytest.approx(54.0 + 14 * 4.0)
    assert lvl15.armor == pytest.approx(43.0 + 14 * 4.4)
    assert lvl15.magic_resist == pytest.approx(38.0 + 14 * 2.0)
    assert lvl15.bonus_attack_speed_from_champion == pytest.approx(0.28 + 14 * 0.032)


def test_champion_level_bounds_enforced() -> None:
    db = load_game_database()
    yone = db.get_champion("yone")

    with pytest.raises(ValueError, match="between 1 and 15"):
        champion_base_stats_at_level(yone, 0)
    with pytest.raises(ValueError, match="between 1 and 15"):
        champion_base_stats_at_level(yone, 16)
