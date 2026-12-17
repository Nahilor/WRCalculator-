"""Core Pydantic models and enumerations for the mathematical damage engine."""

from enum import Enum

from pydantic import BaseModel, Field, field_validator


class DamageType(str, Enum):
    """Supported Wild Rift damage types."""

    PHYSICAL = "physical"
    MAGICAL = "magical"
    TRUE = "true"


class CritMode(str, Enum):
    """How critical strikes are evaluated in a damage calculation."""

    NONE = "none"
    GUARANTEED = "guaranteed"
    EXPECTED = "expected"


def _validate_unit_fraction_list(values: list[float]) -> list[float]:
    for value in values:
        if not 0.0 <= value <= 1.0:
            raise ValueError(f"Percentage value must be in [0.0, 1.0], got {value}")
    return values


class PenetrationProfile(BaseModel):
    """Resistance reduction and penetration inputs for a single target interaction.

    Wild Rift applies these in strict sequence:
    1. Flat reduction (can push resistance below 0)
    2. Percentage reduction (multiplicative, only if resistance > 0)
    3. Percentage penetration (multiplicative, only if resistance > 0)
    4. Flat penetration (direct value without level-scaled Lethality; floored at 0)
    """

    flat_reduction: float = Field(default=0.0, ge=0.0)
    pct_reduction: list[float] = Field(default_factory=list)
    pct_penetration: list[float] = Field(default_factory=list)
    flat_penetration: float = Field(default=0.0, ge=0.0)

    @field_validator("pct_reduction", "pct_penetration")
    @classmethod
    def check_fractions(cls, values: list[float]) -> list[float]:
        """Ensure every percentage source lies within [0.0, 1.0]."""
        return _validate_unit_fraction_list(values)


class CritConfig(BaseModel):
    """Configuration for critical strike damage calculation.

    Default `base_crit_multiplier=2.0` reflects Wild Rift Patch 7.3+ (200%).
    """

    crit_chance: float = Field(default=0.0, ge=0.0)
    base_crit_multiplier: float = Field(default=2.0, ge=1.0)
    bonus_crit_damage: float = Field(default=0.0, ge=0.0)
    crit_damage_modifier: float = Field(default=1.0, gt=0.0)
    mode: CritMode = CritMode.EXPECTED


class DamageModifiers(BaseModel):
    """Pre-mitigation and post-mitigation modifiers around resistance mitigation."""

    flat_pre_mitigation_bonus: float = Field(default=0.0, ge=0.0)
    pre_mitigation_multipliers: list[float] = Field(default_factory=list)
    post_mitigation_multipliers: list[float] = Field(default_factory=list)
    flat_post_mitigation_reduction: float = Field(default=0.0, ge=0.0)
    apply_modifiers_to_true_damage: bool = False

    @field_validator("pre_mitigation_multipliers", "post_mitigation_multipliers")
    @classmethod
    def check_non_negative_multipliers(cls, values: list[float]) -> list[float]:
        """Ensure all damage multipliers are non-negative."""
        for value in values:
            if value < 0.0:
                raise ValueError(f"Damage multiplier cannot be negative, got {value}")
        return values


class ResistanceCalculation(BaseModel):
    """Step-by-step output of the resistance reduction and penetration pipeline."""

    base_resistance: float
    after_flat_reduction: float
    after_pct_reduction: float
    after_pct_penetration: float
    effective_resistance: float
    damage_multiplier: float
    mitigation_percent: float


class DamageResult(BaseModel):
    """Detailed result of a single damage instance calculation."""

    damage_type: DamageType
    base_raw_damage: float
    crit_multiplier_used: float
    crit_applied_damage: float
    pre_mitigation_damage: float
    resistance_breakdown: ResistanceCalculation | None
    post_mitigation_damage: float
    final_damage: float


class DamageComponentInput(BaseModel):
    """Input descriptor for one component in a mixed-damage hit."""

    label: str = "component"
    raw_damage: float = Field(ge=0.0)
    damage_type: DamageType
    target_resistance: float = 0.0
    penetration: PenetrationProfile = Field(default_factory=PenetrationProfile)
    crit: CritConfig | None = None
    modifiers: DamageModifiers = Field(default_factory=DamageModifiers)


class MixedDamageResult(BaseModel):
    """Aggregated breakdown for a hit or event producing multiple damage types."""

    components: dict[str, DamageResult]
    physical_damage: float
    magical_damage: float
    true_damage: float
    total_damage: float
