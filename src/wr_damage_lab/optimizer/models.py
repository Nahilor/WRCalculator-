"""Data models and objective definitions for the Phase 5 build optimizer."""

from enum import Enum

from pydantic import BaseModel, Field

from wr_damage_lab.champions import TargetProfile
from wr_damage_lab.simulator import ComboSimulationResult


class OptimizationObjective(str, Enum):
    """Supported build optimization criteria."""

    TOTAL_DAMAGE = "total_damage"
    DPS = "dps"
    GOLD_EFFICIENCY = "gold_efficiency"
    BURST_TTK = "burst_ttk"
    BALANCED_BRUISER = "balanced_bruiser"
    ANTI_TANK = "anti_tank"
    ABILITY_HASTE = "ability_haste"
    SUSTAIN_DUELIST = "sustain_duelist"
    DUEL_SURVIVAL = "duel_survival"
    ENCHANTER_UTILITY = "enchanter_utility"
    LETHALITY_BURST = "lethality_burst"
    CUSTOM_WEIGHTED = "custom_weighted"


class CustomObjectiveWeights(BaseModel):
    """User-defined normalized objective weights for custom multi-goal optimization."""

    damage_weight: float = Field(default=1.0, ge=0.0, le=5.0)
    dps_weight: float = Field(default=0.5, ge=0.0, le=5.0)
    ehp_weight: float = Field(default=0.0, ge=0.0, le=5.0)
    sustain_weight: float = Field(default=0.0, ge=0.0, le=5.0)
    haste_weight: float = Field(default=0.0, ge=0.0, le=5.0)
    crit_weight: float = Field(default=0.0, ge=0.0, le=5.0)
    penetration_weight: float = Field(default=0.0, ge=0.0, le=5.0)
    gold_efficiency_weight: float = Field(default=0.0, ge=0.0, le=5.0)


class WeightedTarget(BaseModel):
    """Single weighted target profile for multi-target / enemy-comp optimization."""

    label: str = "Target"
    target: TargetProfile
    weight: float = Field(gt=0.0)


class EnemyChampionAnalysis(BaseModel):
    """Realistic enemy champion target profile and threat classification."""

    champion_id: str
    champion_name: str
    archetype: str
    damage_bias: str
    physical_share: float
    magical_share: float
    is_tank: bool = False
    has_heavy_healing: bool = False
    has_heavy_shields: bool = False
    has_heavy_cc: bool = False
    priority_weight: float = 1.0
    target_profile: TargetProfile


class TeamCompAnalysis(BaseModel):
    """Aggregated threat profile and per-champion weighted targets for an enemy team."""

    enemies: list[EnemyChampionAnalysis] = Field(default_factory=list)
    physical_threat_share: float = 0.5
    magical_threat_share: float = 0.5
    frontline_count: int = 0
    squishy_count: int = 0
    healing_threats: list[str] = Field(default_factory=list)
    shield_threats: list[str] = Field(default_factory=list)
    cc_threats: list[str] = Field(default_factory=list)
    recommended_counters: list[str] = Field(default_factory=list)
    weighted_targets: list[WeightedTarget] = Field(default_factory=list)


class OptimizerConfig(BaseModel):
    """Constraints and search configuration for item build optimization."""

    objective: OptimizationObjective = OptimizationObjective.TOTAL_DAMAGE
    num_core_items: int = Field(default=5, ge=0, le=5)
    include_boots: bool = True
    fixed_item_ids: list[str] = Field(default_factory=list)
    excluded_item_ids: list[str] = Field(default_factory=list)
    candidate_item_ids: list[str] | None = None
    max_gold: int | None = Field(default=None, ge=0)
    min_effective_crit_chance: float = Field(default=0.0, ge=0.0, le=1.0)
    min_physical_ehp: float = Field(default=0.0, ge=0.0)
    min_magical_ehp: float = Field(default=0.0, ge=0.0)
    min_ability_haste: float = Field(default=0.0, ge=0.0)
    custom_weights: CustomObjectiveWeights | None = None
    survivability_weight: float = Field(default=0.0, ge=0.0)
    physical_threat_share: float = Field(default=0.5, ge=0.0, le=1.0)
    magical_threat_share: float = Field(default=0.5, ge=0.0, le=1.0)
    enemy_heal_threat_count: int = Field(default=0, ge=0)
    enemy_shield_threat_count: int = Field(default=0, ge=0)
    champion_focus_id: str | None = None
    fight_duration_seconds: float | None = Field(default=None, gt=0.0)
    # D-027: average a timed fight over T - spread, T, T + spread to remove fight-length edge effects (0 = off).
    fight_length_spread: float = Field(default=0.0, ge=0.0)
    include_e: bool = True
    include_r: bool = True
    target_weights: list[WeightedTarget] | None = None
    optimize_keystones: bool = False
    optimize_minor_runes: bool = False
    include_enchantment: bool = True
    candidate_keystone_ids: list[str] | None = None
    enemy_incoming_dps: float = Field(default=0.0, ge=0.0)
    enemy_damage_phys_share: float = Field(default=0.5, ge=0.0, le=1.0)
    track_mana_budget: bool = False
    refine_by_1_swap: bool = True
    refine_by_2_swap: bool = True
    local_search_iterations: int = Field(default=1, ge=1, le=5)
    top_k: int = Field(default=5, ge=1, le=50)
    beam_width: int | None = Field(default=None, ge=1)
    beam_shortlist_core: int = Field(default=20, ge=4, le=100)
    beam_shortlist_boots: int = Field(default=3, ge=1, le=14)
    max_exhaustive_evaluations: int = Field(default=20000, ge=100)
    exhaustive_auto_narrow: bool = False
    optimize_combat_sequence: bool = False
    analyze_attribution: bool = False


class ParetoPoint(BaseModel):
    """Summary point for Damage vs. Survivability visualization and CSV export."""

    label: str
    item_ids: list[str]
    total_damage: float
    average_ehp: float
    physical_ehp: float
    magical_ehp: float
    total_gold_cost: int
    is_frontier: bool = False
    build_id: str = ""
    item_names: list[str] = Field(default_factory=list)
    keystone_name: str | None = None
    minor_rune_names: list[str] = Field(default_factory=list)
    enchantment_name: str | None = None
    dps: float = 0.0
    score: float = 0.0


class BuildRecommendation(BaseModel):
    """A ranked build candidate with key stats, survivability, and full simulation."""

    rank: int
    item_ids: list[str]
    item_names: list[str]
    keystone_id: str | None = None
    keystone_name: str | None = None
    minor_rune_ids: list[str] = Field(default_factory=list)
    minor_rune_names: list[str] = Field(default_factory=list)
    enchantment_id: str | None = None
    enchantment_name: str | None = None
    total_gold_cost: int
    score: float
    effective_crit_chance: float
    effective_total_ad: float
    effective_ap: float = 0.0
    total_attack_speed: float
    ability_haste: float = 0.0
    flat_magic_pen: float = 0.0
    pct_magic_pen: float = 0.0
    q_cooldown: float
    physical_ehp: float = 0.0
    magical_ehp: float = 0.0
    average_ehp: float = 0.0
    threat_ehp: float = 0.0
    sustain_score: float = 0.0
    penetration_score: float = 0.0
    counter_bonus: float = 0.0
    support_utility_score: float = 0.0
    duel_win_margin_seconds: float | None = None
    alive_fraction: float | None = None  # share of the fight survived vs the enemy's damage (D-027)
    simulation: ComboSimulationResult


class SequenceEvaluation(BaseModel):
    """Evaluated legal combat sequence for a specific champion and build."""

    sequence_name: str
    description: str = ""
    steps_notation: str
    score: float
    total_damage: float
    dps: float
    burst_1_5s_damage: float = 0.0
    duration_seconds: float = 0.0
    target_killed: bool = False
    time_to_kill: float | None = None
    simulation: ComboSimulationResult | None = None


class CombatSequenceResult(BaseModel):
    """Ranked legal combat sequences discovered for a champion and loadout."""

    champion_id: str
    evaluated_sequences: int
    best_sequence: SequenceEvaluation
    alternatives: list[SequenceEvaluation] = Field(default_factory=list)


class ItemMarginalContribution(BaseModel):
    """Controlled leave-one-out marginal combat contribution of one equipped item."""

    item_id: str
    item_name: str
    cost: int
    score_delta: float
    score_delta_pct: float
    damage_delta: float
    damage_delta_pct: float
    dps_delta: float
    burst_delta: float
    ehp_delta: float
    healing_delta: float = 0.0
    shielding_delta: float = 0.0
    cooldown_delta: float = 0.0
    attack_speed_delta: float = 0.0
    damage_per_1000g_delta: float = 0.0


class ItemPairSynergy(BaseModel):
    """Non-additive second-order interaction synergy between two equipped items."""

    item_a_id: str
    item_a_name: str
    item_b_id: str
    item_b_name: str
    solo_a_damage_gain: float
    solo_b_damage_gain: float
    combined_damage_gain: float
    interaction_synergy_damage: float
    interaction_synergy_score: float


class BuildAttributionReport(BaseModel):
    """Complete item marginal contribution and pairwise synergy report for a build."""

    champion_id: str
    full_damage: float
    full_dps: float
    full_burst_1_5s: float
    full_score: float
    full_average_ehp: float
    contributions: list[ItemMarginalContribution] = Field(default_factory=list)
    pair_synergies: list[ItemPairSynergy] = Field(default_factory=list)


class ItemAlternativeComparison(BaseModel):
    """Head-to-head comparison replacing the chosen item with one same-slot alternative."""

    alternative_item_id: str
    alternative_item_name: str
    alternative_cost: int
    cost_delta: int
    legal: bool = True
    score_delta: float = 0.0
    damage_delta: float = 0.0
    dps_delta: float = 0.0
    ehp_delta: float = 0.0
    reason: str = ""


class ItemSelectionExplanation(BaseModel):
    """Exact quantitative explanation of why the optimizer selected one specific item."""

    champion_id: str
    target_item_id: str
    target_item_name: str
    slot_kind: str
    cost: int
    is_fixed: bool = False
    score_delta: float
    damage_delta: float
    damage_delta_pct: float
    dps_delta: float
    burst_delta: float
    ehp_delta: float
    healing_delta: float = 0.0
    shielding_delta: float = 0.0
    attack_speed_delta: float = 0.0
    cooldown_delta: float = 0.0
    proc_damage_attributed: float = 0.0
    aligned_axes: list[tuple[str, float]] = Field(default_factory=list)
    top_synergy_partners: list[ItemPairSynergy] = Field(default_factory=list)
    alternatives: list[ItemAlternativeComparison] = Field(default_factory=list)
    summary_reasons: list[str] = Field(default_factory=list)


class OptimizationResult(BaseModel):
    """Summary, top-K recommendations, and Pareto data returned by the build optimizer."""

    objective: OptimizationObjective
    evaluated_builds: int
    elapsed_ms: float
    recommendations: list[BuildRecommendation]
    pareto_points: list[ParetoPoint] = Field(default_factory=list)
    recommended_enchant_id: str | None = None
    recommended_enchant_name: str | None = None
    narrowed_note: str | None = None
    cancelled: bool = False
    champion_context: object | None = None
    sequence_analysis: CombatSequenceResult | None = None
    attribution: BuildAttributionReport | None = None


class ProgressionStep(BaseModel):
    """Single power-spike stage in a 1-item to 5-item buy order progression."""

    stage: int
    level: int
    added_item_id: str
    added_item_name: str
    item_ids: list[str]
    item_names: list[str]
    total_gold_cost: int
    total_damage: float
    dps: float
    damage_per_1000g: float
    physical_ehp: float
    magical_ehp: float


class BuildProgressionResult(BaseModel):
    """Complete 1-item to N-item buy order progression."""

    steps: list[ProgressionStep]
