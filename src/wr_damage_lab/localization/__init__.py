"""English localization layer (display text only; never game mechanics). See ``localization.data``."""

from wr_damage_lab.localization.data import (
    ABILITY_SLOTS,
    LocalizationData,
    LocalizationSource,
    LocalizedEntry,
    LocStatus,
    ability_display_description,
    ability_display_name,
    champion_display_name,
    champion_display_title,
    default_localization,
    default_localization_path,
    item_display_name,
    load_localization,
    rune_display_name,
)

__all__ = [
    "ABILITY_SLOTS",
    "LocStatus",
    "LocalizationData",
    "LocalizationSource",
    "LocalizedEntry",
    "ability_display_description",
    "ability_display_name",
    "champion_display_name",
    "champion_display_title",
    "default_localization",
    "default_localization_path",
    "item_display_name",
    "load_localization",
    "rune_display_name",
]
