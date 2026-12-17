"""Core damage calculation pipeline for physical, magical, and true damage."""

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from wr_damage_lab.engine.critical import apply_critical_strike
from wr_damage_lab.engine.resistance import (
    calculate_effective_resistance,
    resistance_damage_multiplier,
)
from wr_damage_lab.engine.types import (
    CritConfig,
    DamageComponentInput,
    DamageModifiers,
    DamageResult,
    DamageType,
    MixedDamageResult,
    PenetrationProfile,
)


_DEFAULT_MODIFIERS = DamageModifiers()


def _multiply_factors(factors: Sequence[float]) -> float:
    if not factors:
        return 1.0
    if len(factors) == 1:
        return float(factors[0])
    total = 1.0
    for f in factors:
        total *= f
    return float(total)


def calculate_damage(
    raw_damage: float,
    damage_type: DamageType,
    target_resistance: float = 0.0,
    penetration: PenetrationProfile | None = None,
    crit: CritConfig | None = None,
    modifiers: DamageModifiers | None = None,
) -> DamageResult:
    """Compute final damage for a single physical, magical, or true damage instance.

    Pipeline:
        1. Apply critical strike multiplier (if `crit` is provided).
        2. Add `flat_pre_mitigation_bonus` and apply `pre_mitigation_multipliers`
           (skipped for TRUE damage unless `apply_modifiers_to_true_damage=True`).
        3. Apply Armor/MR resistance mitigation (TRUE damage uses multiplier 1.0).
        4. Apply `post_mitigation_multipliers` and subtract `flat_post_mitigation_reduction`
           (floored at 0.0; skipped for TRUE damage unless `apply_modifiers_to_true_damage=True`).
    """
    if raw_damage < 0.0:
        raise ValueError(f"raw_damage must be non-negative, got {raw_damage}")

    mods = modifiers if modifiers is not None else _DEFAULT_MODIFIERS
    crit_damage, crit_mult_used = apply_critical_strike(raw_damage, crit)

    apply_mods = damage_type != DamageType.TRUE or mods.apply_modifiers_to_true_damage
    if apply_mods:
        pre_mitigation = (crit_damage + mods.flat_pre_mitigation_bonus) * _multiply_factors(
            mods.pre_mitigation_multipliers
        )
    else:
        pre_mitigation = crit_damage

    if damage_type == DamageType.TRUE:
        resistance_breakdown = None
        post_mitigation = pre_mitigation
    else:
        resistance_breakdown = calculate_effective_resistance(target_resistance, penetration)
        post_mitigation = pre_mitigation * resistance_breakdown.damage_multiplier

    if apply_mods:
        final_damage = max(
            0.0,
            post_mitigation * _multiply_factors(mods.post_mitigation_multipliers)
            - mods.flat_post_mitigation_reduction,
        )
    else:
        final_damage = post_mitigation

    return DamageResult.model_construct(
        damage_type=damage_type,
        base_raw_damage=raw_damage,
        crit_multiplier_used=crit_mult_used,
        crit_applied_damage=crit_damage,
        pre_mitigation_damage=pre_mitigation,
        resistance_breakdown=resistance_breakdown,
        post_mitigation_damage=post_mitigation,
        final_damage=final_damage,
    )


def calculate_mixed_damage(components: Sequence[DamageComponentInput]) -> MixedDamageResult:
    """Evaluate and aggregate multiple simultaneous damage components by damage type."""
    results: dict[str, DamageResult] = {}
    totals = {
        DamageType.PHYSICAL: 0.0,
        DamageType.MAGICAL: 0.0,
        DamageType.TRUE: 0.0,
    }

    for idx, comp in enumerate(components):
        key = comp.label if comp.label not in results else f"{comp.label}_{idx}"
        res = calculate_damage(
            raw_damage=comp.raw_damage,
            damage_type=comp.damage_type,
            target_resistance=comp.target_resistance,
            penetration=comp.penetration,
            crit=comp.crit,
            modifiers=comp.modifiers,
        )
        results[key] = res
        totals[comp.damage_type] += res.final_damage

    physical = totals[DamageType.PHYSICAL]
    magical = totals[DamageType.MAGICAL]
    true_dmg = totals[DamageType.TRUE]

    return MixedDamageResult.model_construct(
        components=results,
        physical_damage=physical,
        magical_damage=magical,
        true_damage=true_dmg,
        total_damage=physical + magical + true_dmg,
    )


def damage_curve_over_resistance(
    raw_damage: float,
    damage_type: DamageType,
    resistances: Sequence[float] | NDArray[np.float64],
    penetration: PenetrationProfile | None = None,
    crit: CritConfig | None = None,
    modifiers: DamageModifiers | None = None,
) -> NDArray[np.float64]:
    """Vectorized evaluation of final damage across an array of target resistances."""
    res_array = np.asarray(resistances, dtype=np.float64)
    if damage_type == DamageType.TRUE:
        single = calculate_damage(
            raw_damage=raw_damage,
            damage_type=damage_type,
            target_resistance=0.0,
            penetration=penetration,
            crit=crit,
            modifiers=modifiers,
        ).final_damage
        return np.full(res_array.shape, single, dtype=np.float64)

    # Compute the pre-mitigation scalar once, then apply vectorized resistance mitigation.
    base_eval = calculate_damage(
        raw_damage=raw_damage,
        damage_type=damage_type,
        target_resistance=0.0,
        penetration=None,
        crit=crit,
        modifiers=modifiers,
    )
    pre_mit = base_eval.pre_mitigation_damage
    mods = modifiers or DamageModifiers()
    post_mult = _multiply_factors(mods.post_mitigation_multipliers)
    flat_post = mods.flat_post_mitigation_reduction

    out = np.empty_like(res_array, dtype=np.float64)
    for idx, base_res in np.ndenumerate(res_array):
        eff = calculate_effective_resistance(float(base_res), penetration).effective_resistance
        mult = resistance_damage_multiplier(eff)
        out[idx] = max(0.0, pre_mit * mult * post_mult - flat_post)
    return out
