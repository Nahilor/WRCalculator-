"""Unit tests for the core Wild Rift damage pipeline."""

import numpy as np
import pytest

from wr_damage_lab.engine import (
    CritConfig,
    CritMode,
    DamageComponentInput,
    DamageModifiers,
    DamageType,
    PenetrationProfile,
    calculate_damage,
    calculate_mixed_damage,
    damage_curve_over_resistance,
)


def test_physical_damage_with_crit_pen_and_modifiers() -> None:
    # 100 base raw damage, guaranteed crit at 200% -> 200
    # +20 flat pre-mitigation bonus -> 220, * 1.10 pre-mitigation amp -> 242
    # Target 100 armor, 30% armor pen + 10 flat pen -> 100 * 0.7 - 10 = 60 eff armor
    # Mitigation multiplier = 100 / 160 = 0.625 -> post-mit = 242 * 0.625 = 151.25
    # Post-mitigation 0.88 (e.g. Steelcaps) -> 133.1, minus 3.1 flat block -> 130.0
    result = calculate_damage(
        raw_damage=100.0,
        damage_type=DamageType.PHYSICAL,
        target_resistance=100.0,
        penetration=PenetrationProfile(pct_penetration=[0.30], flat_penetration=10.0),
        crit=CritConfig(crit_chance=1.0, mode=CritMode.GUARANTEED),
        modifiers=DamageModifiers(
            flat_pre_mitigation_bonus=20.0,
            pre_mitigation_multipliers=[1.10],
            post_mitigation_multipliers=[0.88],
            flat_post_mitigation_reduction=3.1,
        ),
    )

    assert result.crit_applied_damage == pytest.approx(200.0)
    assert result.pre_mitigation_damage == pytest.approx(242.0)
    assert result.resistance_breakdown is not None
    assert result.resistance_breakdown.effective_resistance == pytest.approx(60.0)
    assert result.post_mitigation_damage == pytest.approx(151.25)
    assert result.final_damage == pytest.approx(130.0)


def test_magical_damage_ignores_armor_style_crit_unless_configured() -> None:
    result = calculate_damage(
        raw_damage=250.0,
        damage_type=DamageType.MAGICAL,
        target_resistance=50.0,
        penetration=PenetrationProfile(flat_penetration=15.0),
    )
    # Effective MR = 35 -> 250 * (100 / 135)
    assert result.resistance_breakdown is not None
    assert result.resistance_breakdown.effective_resistance == pytest.approx(35.0)
    assert result.final_damage == pytest.approx(250.0 * (100.0 / 135.0))


def test_true_damage_bypasses_resistances_and_default_modifiers() -> None:
    result = calculate_damage(
        raw_damage=180.0,
        damage_type=DamageType.TRUE,
        target_resistance=400.0,
        penetration=PenetrationProfile(flat_reduction=50.0, pct_penetration=[0.33]),
        modifiers=DamageModifiers(
            pre_mitigation_multipliers=[1.20],
            post_mitigation_multipliers=[0.50],
            flat_post_mitigation_reduction=25.0,
            apply_modifiers_to_true_damage=False,
        ),
    )

    assert result.resistance_breakdown is None
    assert result.final_damage == pytest.approx(180.0)


def test_true_damage_can_opt_into_verified_amplifiers() -> None:
    result = calculate_damage(
        raw_damage=100.0,
        damage_type=DamageType.TRUE,
        target_resistance=200.0,
        modifiers=DamageModifiers(
            pre_mitigation_multipliers=[1.12],
            apply_modifiers_to_true_damage=True,
        ),
    )
    assert result.final_damage == pytest.approx(112.0)


def test_flat_post_mitigation_reduction_floors_at_zero() -> None:
    result = calculate_damage(
        raw_damage=20.0,
        damage_type=DamageType.PHYSICAL,
        target_resistance=100.0,
        modifiers=DamageModifiers(flat_post_mitigation_reduction=50.0),
    )
    assert result.post_mitigation_damage == pytest.approx(10.0)
    assert result.final_damage == pytest.approx(0.0)


def test_calculate_mixed_damage_breakdown() -> None:
    # Simulates a mixed physical + magical + true damage event (e.g., hybrid attack)
    mixed = calculate_mixed_damage(
        [
            DamageComponentInput(
                label="auto_physical",
                raw_damage=100.0,
                damage_type=DamageType.PHYSICAL,
                target_resistance=100.0,
            ),
            DamageComponentInput(
                label="passive_magic",
                raw_damage=100.0,
                damage_type=DamageType.MAGICAL,
                target_resistance=50.0,
            ),
            DamageComponentInput(
                label="spirit_echo_true",
                raw_damage=40.0,
                damage_type=DamageType.TRUE,
                target_resistance=999.0,
            ),
        ]
    )

    assert mixed.physical_damage == pytest.approx(50.0)
    assert mixed.magical_damage == pytest.approx(100.0 * (100.0 / 150.0))
    assert mixed.true_damage == pytest.approx(40.0)
    assert mixed.total_damage == pytest.approx(50.0 + (100.0 / 1.5) + 40.0)


def test_damage_curve_over_resistance_is_monotonically_non_increasing() -> None:
    resistances = np.array([0.0, 50.0, 100.0, 200.0, 300.0])
    curve = damage_curve_over_resistance(
        raw_damage=200.0,
        damage_type=DamageType.PHYSICAL,
        resistances=resistances,
        penetration=PenetrationProfile(pct_penetration=[0.30], flat_penetration=15.0),
    )

    assert curve.shape == (5,)
    assert np.all(np.diff(curve) <= 0.0)
    assert curve[0] == pytest.approx(200.0)
    # At 100 armor: eff = 100 * 0.7 - 15 = 55 -> 200 * (100 / 155)
    assert curve[2] == pytest.approx(200.0 * (100.0 / 155.0))


def test_damage_curve_for_true_damage_is_constant() -> None:
    resistances = np.array([0.0, 100.0, 300.0])
    curve = damage_curve_over_resistance(
        raw_damage=125.0,
        damage_type=DamageType.TRUE,
        resistances=resistances,
    )
    assert np.allclose(curve, np.array([125.0, 125.0, 125.0]))
