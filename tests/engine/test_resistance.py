"""Unit tests for Wild Rift resistance, reduction, and penetration formulas."""

import pytest
from pydantic import ValidationError

from wr_damage_lab.engine import (
    PenetrationProfile,
    calculate_effective_resistance,
    combine_multiplicative_percentages,
    effective_hp,
    resistance_damage_multiplier,
)


def test_positive_resistance_damage_multiplier() -> None:
    assert resistance_damage_multiplier(0.0) == pytest.approx(1.0)
    assert resistance_damage_multiplier(100.0) == pytest.approx(0.5)
    assert resistance_damage_multiplier(300.0) == pytest.approx(0.25)
    assert resistance_damage_multiplier(50.0) == pytest.approx(100.0 / 150.0)


def test_negative_resistance_damage_amplification() -> None:
    # At -100 resistance: 2 - 100 / (100 - (-100)) = 2 - 0.5 = 1.5
    assert resistance_damage_multiplier(-100.0) == pytest.approx(1.5)
    # At -25 resistance: 2 - 100 / 125 = 1.2
    assert resistance_damage_multiplier(-25.0) == pytest.approx(1.2)


def test_effective_hp_linear_scaling() -> None:
    # Every +100 resistance adds +100% effective HP
    assert effective_hp(1000.0, 0.0) == pytest.approx(1000.0)
    assert effective_hp(1000.0, 100.0) == pytest.approx(2000.0)
    assert effective_hp(1000.0, 250.0) == pytest.approx(3500.0)
    assert effective_hp(1500.0, -100.0) == pytest.approx(1000.0)


def test_effective_hp_rejects_negative_hp() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        effective_hp(-1.0, 50.0)


def test_multiplicative_percentage_stacking() -> None:
    assert combine_multiplicative_percentages([]) == 0.0
    assert combine_multiplicative_percentages([0.30]) == pytest.approx(0.30)
    # 20% + 20% multiplicatively = 1 - (0.8 * 0.8) = 36%
    assert combine_multiplicative_percentages([0.20, 0.20]) == pytest.approx(0.36)
    # 30% + 24% multiplicatively = 1 - (0.7 * 0.76) = 46.8%
    assert combine_multiplicative_percentages([0.30, 0.24]) == pytest.approx(0.468)


def test_strict_four_step_penetration_order() -> None:
    # Target has 200 armor
    # 1. Flat reduction 20 -> 180
    # 2. Pct reduction 24% (e.g. Black Cleaver max) -> 180 * 0.76 = 136.8
    # 3. Pct penetration 33% (e.g. Mortal Reminder) -> 136.8 * 0.67 = 91.656
    # 4. Flat penetration 15 (e.g. Youmuu's, direct flat in WR) -> 76.656
    profile = PenetrationProfile(
        flat_reduction=20.0,
        pct_reduction=[0.24],
        pct_penetration=[0.33],
        flat_penetration=15.0,
    )
    res = calculate_effective_resistance(200.0, profile)

    assert res.after_flat_reduction == pytest.approx(180.0)
    assert res.after_pct_reduction == pytest.approx(136.8)
    assert res.after_pct_penetration == pytest.approx(91.656)
    assert res.effective_resistance == pytest.approx(76.656)
    assert res.damage_multiplier == pytest.approx(100.0 / 176.656)
    assert res.mitigation_percent == pytest.approx((1.0 - 100.0 / 176.656) * 100.0)


def test_flat_penetration_floors_at_zero_and_cannot_go_negative() -> None:
    profile = PenetrationProfile(pct_penetration=[0.30], flat_penetration=50.0)
    res = calculate_effective_resistance(40.0, profile)

    # 40 * 0.7 = 28 -> 28 - 50 -> clamped to 0
    assert res.after_pct_penetration == pytest.approx(28.0)
    assert res.effective_resistance == pytest.approx(0.0)
    assert res.damage_multiplier == pytest.approx(1.0)


def test_flat_reduction_can_push_below_zero_and_is_not_diluted_by_pct_or_flat_pen() -> None:
    profile = PenetrationProfile(
        flat_reduction=40.0,
        pct_reduction=[0.30],
        pct_penetration=[0.33],
        flat_penetration=18.0,
    )
    res = calculate_effective_resistance(20.0, profile)

    # 20 - 40 = -20; % reduction, % pen, and flat pen must leave -20 intact
    assert res.after_flat_reduction == pytest.approx(-20.0)
    assert res.after_pct_reduction == pytest.approx(-20.0)
    assert res.after_pct_penetration == pytest.approx(-20.0)
    assert res.effective_resistance == pytest.approx(-20.0)
    assert res.damage_multiplier == pytest.approx(2.0 - 100.0 / 120.0)
    assert res.mitigation_percent < 0.0


def test_penetration_profile_validation() -> None:
    with pytest.raises(ValidationError):
        PenetrationProfile(pct_penetration=[1.2])
    with pytest.raises(ValidationError):
        PenetrationProfile(flat_penetration=-5.0)
