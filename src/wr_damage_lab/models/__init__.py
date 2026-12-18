"""Phase 2: Champion, item, rune, and stat aggregation models."""

from wr_damage_lab.models.build import (
    MAX_BOOTS_ITEMS,
    MAX_KEYSTONE_RUNES,
    MAX_MINOR_RUNES,
    MAX_NON_BOOTS_ITEMS,
    MAX_TOTAL_ITEMS,
    MAX_TOTAL_RUNES,
    AggregatedStats,
    BuildValidationError,
    aggregate_champion_stats,
    can_add_rune,
    classify_rune_page_slots,
    validate_build_items,
    validate_build_runes,
)
from wr_damage_lab.models.champion import (
    WILD_RIFT_MAX_LEVEL,
    ChampionBaseStats,
    ChampionDefinition,
    ChampionLevelStats,
    LevelOneStats,
    PerLevelGrowth,
    champion_base_stats_at_level,
)
from wr_damage_lab.models.item import ItemCatalog, ItemDefinition, PassiveEffect
from wr_damage_lab.models.provenance import (
    ComponentConfidence,
    ConfidenceLevel,
    SimulationVerificationReport,
    VerificationStatus,
    assess_simulation_verification,
)
from wr_damage_lab.models.rune import RuneCatalog, RuneDefinition, RuneSlot
from wr_damage_lab.models.stats import AttackRangeType, StatBlock

__all__ = [
    "MAX_BOOTS_ITEMS",
    "MAX_KEYSTONE_RUNES",
    "MAX_MINOR_RUNES",
    "MAX_NON_BOOTS_ITEMS",
    "MAX_TOTAL_ITEMS",
    "MAX_TOTAL_RUNES",
    "WILD_RIFT_MAX_LEVEL",
    "AggregatedStats",
    "AttackRangeType",
    "BuildValidationError",
    "ChampionBaseStats",
    "ChampionDefinition",
    "ChampionLevelStats",
    "ComponentConfidence",
    "ConfidenceLevel",
    "ItemCatalog",
    "ItemDefinition",
    "LevelOneStats",
    "PassiveEffect",
    "PerLevelGrowth",
    "RuneCatalog",
    "RuneDefinition",
    "RuneSlot",
    "SimulationVerificationReport",
    "StatBlock",
    "VerificationStatus",
    "aggregate_champion_stats",
    "assess_simulation_verification",
    "can_add_rune",
    "champion_base_stats_at_level",
    "classify_rune_page_slots",
    "validate_build_items",
    "validate_build_runes",
]
