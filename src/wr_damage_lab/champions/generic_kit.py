"""Data-driven Pydantic kit schema supporting any Wild Rift champion."""

from typing import Literal

from pydantic import BaseModel, Field

from wr_damage_lab.engine import DamageType
from wr_damage_lab.models.provenance import ConfidenceLevel, VerificationStatus

ChampionArchetype = Literal["fighter", "assassin", "marksman", "mage", "tank", "support"]
SkillSlotName = Literal["passive", "q", "w", "e", "r"]


class DamageComponentSpec(BaseModel):
    """Structured formula for one damage instance within a Wild Rift ability."""

    label: str = ""
    damage_type: DamageType = DamageType.PHYSICAL
    base_damage: list[float] = Field(default_factory=list)
    total_ad_ratio: float = 0.0
    bonus_ad_ratio: float = 0.0
    ap_ratio: float = 0.0
    target_max_hp_ratio: list[float] = Field(default_factory=list)
    target_current_hp_ratio: float = 0.0
    target_missing_hp_ratio: float = 0.0
    max_missing_hp_multiplier: float = 1.0
    bonus_hp_ratio: float = 0.0
    # Ratio of the caster's own maximum health ("3%最大生命值" in a scaling block, no "目标"/"其").
    max_hp_ratio: float = 0.0
    armor_ratio: float = 0.0
    magic_resist_ratio: float = 0.0
    mana_ratio: float = 0.0
    can_crit: bool = False
    applies_on_hit: bool = False
    # Per-rank values of ratios that grow with ability rank (Graves Q blast 110/130/150/170% bonus AD),
    # keyed by ratio field name, from the official per-rank tooltips (D-025). The scalar field keeps the
    # rank-1 value for heuristics that read one number.
    ratio_by_rank: dict[str, list[float]] = Field(default_factory=dict)
    # Why the damage only applies in some situations (see ComponentCondition). ``None`` means
    # it is dealt on every cast; that is the only kind the calculator sums from ``components``.
    condition: str | None = None
    # The exact tooltip clause the numbers were parsed from (provenance; empty for hand-built data).
    source_text: str = ""


    def ratio_at(self, name: str, rank: int) -> float:
        """Ratio ``name`` at ability ``rank`` (1-based); the scalar field when it does not grow with rank."""
        values = self.ratio_by_rank.get(name)
        if values:
            return float(values[max(0, min(rank, len(values)) - 1)])
        return float(getattr(self, name))


class ComponentCondition:
    """Vocabulary for ``DamageComponentSpec.condition`` (plain strings keep kit JSON simple)."""

    NON_CHAMPION = "non_champion"  # value applies to minions / monsters / structures only
    RECAST = "recast"  # dealt by a second cast ("再次施放")
    PASSIVE_EFFECT = "passive_effect"  # the "被动：" part of an active ability
    CONDITIONAL = "conditional"  # "若/如果/当…时": needs a situation the simulator does not model
    UPPER_BOUND = "upper_bound"  # "最多/最高/~": a maximum or a total of other clauses
    PER_TICK = "per_tick"  # damage per second / per interval
    ALTERNATE_FORM = "alternate_form"  # empowered or transformed variant of the same ability
    UNCLASSIFIED = "unclassified"  # described separately; additive or alternative is not determined


class GenericAbilitySpec(BaseModel):
    """Data-driven specification for Passive, Q, W, E, or R."""

    id: str
    name: str
    slot: SkillSlotName
    max_rank: int = 4
    cooldown: list[float] = Field(default_factory=lambda: [0.0])
    mana_cost: list[float] = Field(default_factory=lambda: [0.0])
    cast_time: float = Field(default=0.25, ge=0.0)
    components: list[DamageComponentSpec] = Field(default_factory=list)
    # Damage clauses the tooltip describes but that are not dealt on every cast. They are kept
    # (typed, with numbers and source text) for auditing and future modelling, but no simulator
    # adds them. Optional: kits written before M2 simply omit it.
    conditional_components: list[DamageComponentSpec] = Field(default_factory=list)
    buff_attack_speed: list[float] = Field(default_factory=list)
    buff_ad_pct: list[float] = Field(default_factory=list)
    buff_ap_pct: list[float] = Field(default_factory=list)
    aa_reset: bool = False
    applies_cc: bool = False
    is_dash: bool = False
    is_skillshot: bool | None = None
    cooldown_scales_with_as: bool = False
    passive_trigger: Literal["once", "on_aa", "on_ability", "every_n_hits", "every_n_aas", "cooldown"] = "once"
    passive_every_n: int = Field(default=3, ge=1, le=10)
    description: str = ""


class GenericChampionKitDefinition(BaseModel):
    """Top-level schema for data-driven Wild Rift champion kits (`data/kits/<id>.json`)."""

    champion_id: str
    patch_version: str
    archetype: ChampionArchetype = "fighter"
    passive: GenericAbilitySpec
    q: GenericAbilitySpec
    w: GenericAbilitySpec
    e: GenericAbilitySpec
    r: GenericAbilitySpec
    sources: list[str] = Field(default_factory=list)
    unverified_notes: list[str] = Field(default_factory=list)
    verification_status: VerificationStatus = VerificationStatus.IMPLEMENTED_UNVERIFIED
    confidence_level: ConfidenceLevel = ConfidenceLevel.MEDIUM
    last_verified_date: str | None = None
