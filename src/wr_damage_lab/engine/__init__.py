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
from wr_damage_lab.engine.resistance import (
    calculate_effective_resistance,
    combine_multiplicative_percentages,
    effective_hp,
    resistance_damage_multiplier,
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
    "MixedDamageResult",
    "PenetrationProfile",
    "ResistanceCalculation",
    "apply_critical_strike",
    "calculate_damage",
    "calculate_effective_resistance",
    "calculate_mixed_damage",
    "combine_multiplicative_percentages",
    "damage_curve_over_resistance",
    "effective_crit_multiplier",
    "effective_hp",
    "expected_crit_multiplier",
    "resistance_damage_multiplier",
]
