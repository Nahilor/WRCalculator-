"""Phase 3: Champion-specific abilities and passive mechanics."""

from wr_damage_lab.champions.bespoke_mechanics import (
    GenericStatOverride,
    compute_generic_stat_override,
    resolve_champion_stacks,
)
from wr_damage_lab.champions.combat_style import (
    CombatStyle,
    classify_combat_style,
    combat_style_description,
    combat_style_label,
)
from wr_damage_lab.champions.damage_profile import (
    KitDamageProfile,
    classify_kit_damage_profile,
    kit_prefers_ap,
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
from wr_damage_lab.champions.kit_types import (
    is_generic_kit,
    is_generic_stats,
    is_hwei_kit,
    is_hwei_stats,
    is_yone_kit,
    is_yone_stats,
)
from wr_damage_lab.champions.mechanic_registry import (
    MECHANICS,
    ChampionMechanic,
    MechanicContext,
    NoSpecialMechanic,
    mechanic_for_champion,
    register_champion_mechanic,
)
import wr_damage_lab.champions.mechanic_plugins as _mechanic_plugins  # noqa: F401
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
    "GenericStatOverride",
    "KitDamageProfile",
    "classify_kit_damage_profile",
    "kit_prefers_ap",
    "compute_generic_stat_override",
    "resolve_champion_stacks",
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
    "is_generic_kit",
    "is_generic_stats",
    "is_hwei_kit",
    "is_hwei_stats",
    "is_yone_kit",
    "is_yone_stats",
    "MECHANICS",
    "ChampionMechanic",
    "MechanicContext",
    "NoSpecialMechanic",
    "mechanic_for_champion",
    "register_champion_mechanic",
]
