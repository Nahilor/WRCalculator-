"""Wild Rift champion fighting-style (CombatStyle) classification and rotation hints."""

from enum import Enum

from wr_damage_lab.champions.generic_kit import GenericChampionKitDefinition
from wr_damage_lab.champions.hwei_kit import HweiKitDefinition
from wr_damage_lab.champions.kit_types import is_hwei_kit, is_yone_kit
from wr_damage_lab.champions.yone_kit import YoneKitDefinition
from wr_damage_lab.profiles.data import ChampionClassificationData, default_classification_data


class CombatStyle(str, Enum):
    """Distinct Wild Rift fighting style governing spell sequencing and AA uptime."""

    ARTILLERY_MAGE = "artillery_mage"
    ABILITY_ASSASSIN = "ability_assassin"
    ABILITY_FIGHTER = "ability_fighter"
    AUTO_DPS_CARRY = "auto_dps_carry"
    TANK_VANGUARD = "tank_vanguard"


_STYLE_LABELS: dict[CombatStyle, str] = {
    CombatStyle.ARTILLERY_MAGE: "Artillery / Control Mage",
    CombatStyle.ABILITY_ASSASSIN: "Burst Assassin",
    CombatStyle.ABILITY_FIGHTER: "Ability Fighter / Spell-Carry",
    CombatStyle.AUTO_DPS_CARRY: "Auto-Attack / On-Hit Carry",
    CombatStyle.TANK_VANGUARD: "Frontline Tank / Warden",
}

_STYLE_DESCRIPTIONS: dict[CombatStyle, str] = {
    CombatStyle.ARTILLERY_MAGE: (
        "Long-range spellcaster: prioritizes ability rotations and weaves basic attacks only "
        "to trigger procs (WE, Spellblade, Passive), without standing still to spam Attack Speed autos."
    ),
    CombatStyle.ABILITY_ASSASSIN: (
        "Burst combo specialist: opens with dash/setup, casts burst abilities with single AA weaves, "
        "and saves execute ultimates rather than standing in sustained ADC auto-attack duels."
    ),
    CombatStyle.ABILITY_FIGHTER: (
        "Spell-weave bruiser / caster carry: casts setup buffs and abilities on cooldown while "
        "weaving basic attacks between spells (Spellblade / Conqueror cadence) and holding executes."
    ),
    CombatStyle.AUTO_DPS_CARRY: (
        "Continuous auto-attacker: triggers Attack Speed / AD steroids immediately and maintains "
        "full 1/AS basic-attack uptime between ability casts."
    ),
    CombatStyle.TANK_VANGUARD: (
        "Frontline engage tank: prioritizes CC/AoE rotations and weaves occasional basic attacks "
        "without building pure glass-cannon Attack Speed."
    ),
}

# Per-champion playstyle assignments live in data/profiles/champion_classifications.json
# ("combat_style"), each with status, rationale and evidence. Champions without one get the
# archetype rule below (a derived value).


def classify_combat_style(
    kit: GenericChampionKitDefinition | HweiKitDefinition | YoneKitDefinition,
    *,
    classifications: ChampionClassificationData | None = None,
) -> CombatStyle:
    """Return the champion's canonical Wild Rift CombatStyle.

    A manual assignment in the classification data wins; otherwise the style is derived from
    the kit archetype (see ``derived_combat_style``).
    """
    if is_yone_kit(kit):
        return CombatStyle.AUTO_DPS_CARRY
    if is_hwei_kit(kit):
        return CombatStyle.ARTILLERY_MAGE

    data = classifications or default_classification_data()
    assigned = data.value("combat_style", kit.champion_id)
    if assigned is not None:
        return CombatStyle(assigned)
    return derived_combat_style(kit)


def derived_combat_style(kit: GenericChampionKitDefinition) -> CombatStyle:
    """Style from kit data alone: archetype plus whether any ability grants attack speed."""
    arch = kit.archetype
    has_as_buff = any(bool(ab.buff_attack_speed) for ab in (kit.q, kit.w, kit.e, kit.r))
    if arch == "marksman":
        return CombatStyle.AUTO_DPS_CARRY if has_as_buff else CombatStyle.ABILITY_FIGHTER
    if arch == "assassin":
        return CombatStyle.ABILITY_ASSASSIN
    if arch == "tank":
        return CombatStyle.TANK_VANGUARD
    if arch in ("mage", "support"):
        return CombatStyle.ARTILLERY_MAGE
    return CombatStyle.AUTO_DPS_CARRY if has_as_buff else CombatStyle.ABILITY_FIGHTER


def combat_style_label(style: CombatStyle) -> str:
    """Return a concise UI display name for a CombatStyle."""
    return _STYLE_LABELS[style]


def combat_style_description(style: CombatStyle) -> str:
    """Return an explanation of how this CombatStyle rotates spells and basic attacks."""
    return _STYLE_DESCRIPTIONS[style]
