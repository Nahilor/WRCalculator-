"""Unit tests for Wild Rift critical strike calculations."""

import pytest

from wr_damage_lab.engine import (
    CritConfig,
    CritMode,
    apply_critical_strike,
    effective_crit_multiplier,
    expected_crit_multiplier,
)


def test_patch_7_3_default_crit_multiplier_is_200_percent() -> None:
    config = CritConfig(crit_chance=0.5)
    assert effective_crit_multiplier(config) == pytest.approx(2.0)


def test_infinity_edge_adds_30_percent_in_patch_7_3() -> None:
    config = CritConfig(
        crit_chance=0.25,
        base_crit_multiplier=2.0,
        bonus_crit_damage=0.30,
        mode=CritMode.GUARANTEED,
    )
    assert effective_crit_multiplier(config) == pytest.approx(2.30)
    dmg, mult = apply_critical_strike(100.0, config)
    assert mult == pytest.approx(2.30)
    assert dmg == pytest.approx(230.0)


def test_historical_patch_175_crit_support() -> None:
    config = CritConfig(
        crit_chance=1.0,
        base_crit_multiplier=1.75,
        bonus_crit_damage=0.30,
        mode=CritMode.GUARANTEED,
    )
    assert effective_crit_multiplier(config) == pytest.approx(2.05)


def test_champion_crit_damage_modifier() -> None:
    # Example: 10% crit damage penalty -> 2.0 * 0.90 = 1.80
    config = CritConfig(
        crit_chance=1.0,
        base_crit_multiplier=2.0,
        crit_damage_modifier=0.90,
        mode=CritMode.GUARANTEED,
    )
    assert effective_crit_multiplier(config) == pytest.approx(1.80)


def test_crit_modes_none_guaranteed_expected_and_overcap_clamping() -> None:
    none_cfg = CritConfig(crit_chance=0.75, mode=CritMode.NONE)
    assert expected_crit_multiplier(none_cfg) == pytest.approx(1.0)

    guaranteed_cfg = CritConfig(crit_chance=0.0, mode=CritMode.GUARANTEED)
    assert expected_crit_multiplier(guaranteed_cfg) == pytest.approx(2.0)

    expected_cfg = CritConfig(crit_chance=0.50, mode=CritMode.EXPECTED)
    # 0.5 * 1.0 + 0.5 * 2.0 = 1.5
    assert expected_crit_multiplier(expected_cfg) == pytest.approx(1.5)

    # Overcapped crit chance (> 1.0) clamps to 1.0 in expected value
    overcap_cfg = CritConfig(crit_chance=1.40, mode=CritMode.EXPECTED)
    assert expected_crit_multiplier(overcap_cfg) == pytest.approx(2.0)


def test_apply_critical_strike_without_config_and_negative_guard() -> None:
    dmg, mult = apply_critical_strike(120.0, None)
    assert dmg == pytest.approx(120.0)
    assert mult == pytest.approx(1.0)

    with pytest.raises(ValueError, match="non-negative"):
        apply_critical_strike(-10.0)
