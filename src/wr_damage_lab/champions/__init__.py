"""Phase 3: Champion-specific abilities and passive mechanics."""

from wr_damage_lab.champions.combat_style import (
    CombatStyle,
    classify_combat_style,
    combat_style_description,
    combat_style_label,
)
from wr_damage_lab.champions.generic import (
    GenericChampionCalculator,
    GenericEffectiveStats,
    GenericSkillRanks,
    apply_generic_stats,
)
from wr_damage_lab.champions.generic_kit import (
    ChampionArchetype,
    DamageComponentSpec,
    GenericAbilitySpec,
    GenericChampionKitDefinition,
)
from wr_damage_lab.champions.hwei import (
    HweiCalculator,
    HweiEffectiveStats,
    HweiSkillRanks,
    apply_hwei_stats,
)
from wr_damage_lab.champions.hwei_kit import (
    DevastatingFireData,
    HweiEData,
    HweiKitDefinition,
    HweiPassiveData,
    HweiQData,
    HweiWData,
    MoltenFissureData,
    PoolOfReflectionData,
    SeveringBoltData,
    SpiralingDespairData,
    StirringLightsData,
    TormentSpellData,
)
from wr_damage_lab.champions.yone import (
    TargetProfile,
    YoneCalculator,
    YoneEffectiveStats,
    YoneSkillRanks,
    apply_way_of_the_hunter,
)
from wr_damage_lab.champions.yone_kit import (
    FateSealedData,
    MortalSteelData,
    SoulUnboundData,
    SpiritCleaveData,
    YoneKitDefinition,
    YonePassiveData,
)

__all__ = [
    "ChampionArchetype",
    "CombatStyle",
    "DamageComponentSpec",
    "DevastatingFireData",
    "FateSealedData",
    "GenericAbilitySpec",
    "GenericChampionCalculator",
    "GenericChampionKitDefinition",
    "GenericEffectiveStats",
    "GenericSkillRanks",
    "HweiCalculator",
    "HweiEData",
    "HweiEffectiveStats",
    "HweiKitDefinition",
    "HweiPassiveData",
    "HweiQData",
    "HweiSkillRanks",
    "HweiWData",
    "MoltenFissureData",
    "MortalSteelData",
    "PoolOfReflectionData",
    "SeveringBoltData",
    "SoulUnboundData",
    "SpiralingDespairData",
    "SpiritCleaveData",
    "StirringLightsData",
    "TargetProfile",
    "TormentSpellData",
    "YoneCalculator",
    "YoneEffectiveStats",
    "YoneKitDefinition",
    "YonePassiveData",
    "YoneSkillRanks",
    "apply_generic_stats",
    "apply_hwei_stats",
    "apply_way_of_the_hunter",
    "classify_combat_style",
    "combat_style_description",
    "combat_style_label",
]
