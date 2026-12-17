"""Resistance mitigation, reduction, and penetration formulas for Wild Rift."""

from collections.abc import Sequence

import numpy as np

from wr_damage_lab.engine.types import PenetrationProfile, ResistanceCalculation


def combine_multiplicative_percentages(values: Sequence[float]) -> float:
    """Combine independent percentage reductions or penetrations multiplicatively.

    Formula:
        combined = 1 - prod(1 - v_i)
    """
    if not values:
        return 0.0
    if len(values) == 1:
        v = values[0]
        if v < 0.0 or v > 1.0:
            raise ValueError("All percentage values must lie within [0.0, 1.0].")
        return float(v)
    remaining = 1.0
    for v in values:
        if v < 0.0 or v > 1.0:
            raise ValueError("All percentage values must lie within [0.0, 1.0].")
        remaining *= 1.0 - v
    return float(1.0 - remaining)


def resistance_damage_multiplier(effective_resistance: float) -> float:
    """Return the Wild Rift incoming damage multiplier for a given resistance.

    Formula:
        if R >= 0: 100 / (100 + R)
        if R < 0:  2 - 100 / (100 - R)
    """
    if effective_resistance >= 0.0:
        return 100.0 / (100.0 + effective_resistance)
    return 2.0 - (100.0 / (100.0 - effective_resistance))


def effective_hp(max_hp: float, effective_resistance: float) -> float:
    """Compute effective HP against a damage type given target effective resistance."""
    if max_hp < 0.0:
        raise ValueError(f"max_hp must be non-negative, got {max_hp}")
    if effective_resistance >= 0.0:
        return max_hp * (1.0 + effective_resistance / 100.0)
    return max_hp / resistance_damage_multiplier(effective_resistance)


_DEFAULT_PENETRATION = PenetrationProfile()


def calculate_effective_resistance(
    base_resistance: float,
    penetration: PenetrationProfile | None = None,
) -> ResistanceCalculation:
    """Apply Wild Rift's 4-step resistance reduction and penetration sequence.

    Order:
        1. Flat reduction (can push resistance below 0)
        2. Percentage reduction (applied only if remaining resistance > 0)
        3. Percentage penetration (applied only if remaining resistance > 0)
        4. Flat penetration (applied only if remaining resistance > 0; floored at 0)
    """
    profile = penetration if penetration is not None else _DEFAULT_PENETRATION

    after_flat_red = base_resistance - profile.flat_reduction

    pct_red_total = combine_multiplicative_percentages(profile.pct_reduction)
    after_pct_red = (
        after_flat_red * (1.0 - pct_red_total)
        if after_flat_red > 0.0
        else after_flat_red
    )

    pct_pen_total = combine_multiplicative_percentages(profile.pct_penetration)
    after_pct_pen = (
        after_pct_red * (1.0 - pct_pen_total)
        if after_pct_red > 0.0
        else after_pct_red
    )

    # Flat penetration ignores remaining positive resistance and cannot go below 0,
    # while leaving negative resistance from flat reduction intact.
    if after_pct_pen > 0.0:
        effective = max(0.0, after_pct_pen - profile.flat_penetration)
    else:
        effective = after_pct_pen

    multiplier = resistance_damage_multiplier(effective)
    mitigation_percent = (1.0 - multiplier) * 100.0

    return ResistanceCalculation.model_construct(
        base_resistance=base_resistance,
        after_flat_reduction=after_flat_red,
        after_pct_reduction=after_pct_red,
        after_pct_penetration=after_pct_pen,
        effective_resistance=effective,
        damage_multiplier=multiplier,
        mitigation_percent=mitigation_percent,
    )
