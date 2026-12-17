"""Module-reload-safe type predicates for champion kits and effective-stats snapshots.

When Streamlit hot-reloads modules while ``@st.cache_resource`` holds previously
instantiated Pydantic models, ``isinstance(obj, Class)`` can return ``False``
because ``Class`` is a newly created class object. These predicates combine the
fast ``isinstance`` check with class-name / structural fallbacks so attribute
routing never falls through to the wrong champion type.
"""

from __future__ import annotations

from typing import TypeGuard

from wr_damage_lab.champions.generic import GenericEffectiveStats
from wr_damage_lab.champions.generic_kit import GenericChampionKitDefinition
from wr_damage_lab.champions.hwei import HweiEffectiveStats
from wr_damage_lab.champions.hwei_kit import HweiKitDefinition
from wr_damage_lab.champions.yone import YoneEffectiveStats
from wr_damage_lab.champions.yone_kit import YoneKitDefinition


def is_yone_kit(kit: object) -> TypeGuard[YoneKitDefinition]:
    """Return True if ``kit`` is a YoneKitDefinition (including reloaded instances)."""
    if isinstance(kit, YoneKitDefinition):
        return True
    if type(kit).__name__ == "YoneKitDefinition":
        return True
    return getattr(kit, "champion_id", None) == "yone" and not hasattr(kit, "archetype")


def is_hwei_kit(kit: object) -> TypeGuard[HweiKitDefinition]:
    """Return True if ``kit`` is an HweiKitDefinition (including reloaded instances)."""
    if isinstance(kit, HweiKitDefinition):
        return True
    if type(kit).__name__ == "HweiKitDefinition":
        return True
    return getattr(kit, "champion_id", None) == "hwei" and not hasattr(kit, "archetype")


def is_generic_kit(kit: object) -> TypeGuard[GenericChampionKitDefinition]:
    """Return True if ``kit`` is a GenericChampionKitDefinition."""
    if isinstance(kit, GenericChampionKitDefinition):
        return True
    if type(kit).__name__ == "GenericChampionKitDefinition":
        return True
    return hasattr(kit, "archetype") and not is_yone_kit(kit) and not is_hwei_kit(kit)


def is_yone_stats(eff: object) -> TypeGuard[YoneEffectiveStats]:
    """Return True if ``eff`` is a YoneEffectiveStats snapshot."""
    if isinstance(eff, YoneEffectiveStats):
        return True
    return type(eff).__name__ == "YoneEffectiveStats" or hasattr(eff, "q_cooldown_capped")


def is_hwei_stats(eff: object) -> TypeGuard[HweiEffectiveStats]:
    """Return True if ``eff`` is an HweiEffectiveStats snapshot."""
    if isinstance(eff, HweiEffectiveStats):
        return True
    return type(eff).__name__ == "HweiEffectiveStats" or (
        hasattr(eff, "effective_ap") and not hasattr(eff, "effective_total_ad")
    )


def is_generic_stats(eff: object) -> TypeGuard[GenericEffectiveStats]:
    """Return True if ``eff`` is a GenericEffectiveStats snapshot."""
    if isinstance(eff, GenericEffectiveStats):
        return True
    return type(eff).__name__ == "GenericEffectiveStats" or (
        hasattr(eff, "effective_ap") and hasattr(eff, "effective_total_ad")
    )
