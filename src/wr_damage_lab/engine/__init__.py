"""Phase 1: Pure mathematical damage engine for League of Legends: Wild Rift."""

from wr_damage_lab.engine.critical import (
    apply_critical_strike,
    effective_crit_multiplier,
    expected_crit_multiplier,
)
from wr_damage_lab.engine.damage import (
    calculate_damage,
    calculate_mixed_damage,
    damage_curve_over_resistance,
)
from wr_damage_lab.engine.effects import (
    EFFECT_CATALOG,
    EffectSourceKind,
    EffectSpec,
    EffectTrigger,
    ProcEffectTracker,
    ProcHitResult,
)
from wr_damage_lab.engine.resistance import (
    calculate_effective_resistance,
    combine_multiplicative_percentages,
    effective_hp,
    resistance_damage_multiplier,
)
from wr_damage_lab.engine.sustain import (
    EnemyDefenseTracker,
    applied_anti_shield_reduction,
    applied_grievous_wounds,
    calculate_heal_amount,
    calculate_shield_amount,
    calculate_vamp_healing,
    combine_tenacity,
    effective_move_speed,
)
from wr_damage_lab.engine.types import (
    CritConfig,
    CritMode,
    DamageComponentInput,
    DamageModifiers,
    DamageResult,
    DamageType,
    MixedDamageResult,
    PenetrationProfile,
    ResistanceCalculation,
)

__all__ = [
    "CritConfig",
    "CritMode",
    "DamageComponentInput",
    "DamageModifiers",
    "DamageResult",
    "DamageType",
    "EFFECT_CATALOG",
    "EffectSourceKind",
    "EffectSpec",
    "EffectTrigger",
    "EnemyDefenseTracker",
    "MixedDamageResult",
    "PenetrationProfile",
    "ProcEffectTracker",
    "ProcHitResult",
    "ResistanceCalculation",
    "applied_anti_shield_reduction",
    "applied_grievous_wounds",
    "apply_critical_strike",
    "calculate_damage",
    "calculate_effective_resistance",
    "calculate_heal_amount",
    "calculate_mixed_damage",
    "calculate_shield_amount",
    "calculate_vamp_healing",
    "combine_multiplicative_percentages",
    "combine_tenacity",
    "damage_curve_over_resistance",
    "effective_crit_multiplier",
    "effective_hp",
    "effective_move_speed",
    "expected_crit_multiplier",
    "resistance_damage_multiplier",
]
