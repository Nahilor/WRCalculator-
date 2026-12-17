"""Wild Rift champion fighting-style (CombatStyle) classification and rotation hints."""

from enum import Enum

from wr_damage_lab.champions.generic_kit import GenericChampionKitDefinition
from wr_damage_lab.champions.hwei_kit import HweiKitDefinition
from wr_damage_lab.champions.kit_types import is_hwei_kit, is_yone_kit
from wr_damage_lab.champions.yone_kit import YoneKitDefinition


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

# Explicit Wild Rift playstyle overrides across all 144 champions where kit role/ratios need
# champion-specific combat identity (e.g. Kayle/Diana/Gwen AA carries vs Hwei/Lux artillery).
_CHAMPION_STYLE_OVERRIDES: dict[str, CombatStyle] = {
    # Hand-verified
    "yone": CombatStyle.AUTO_DPS_CARRY,
    "hwei": CombatStyle.ARTILLERY_MAGE,
    # Auto-attack & on-hit AP/hybrid/AD carries (including skirmishers)
    "akshan": CombatStyle.AUTO_DPS_CARRY,
    "ashe": CombatStyle.AUTO_DPS_CARRY,
    "caitlyn": CombatStyle.AUTO_DPS_CARRY,
    "diana": CombatStyle.AUTO_DPS_CARRY,
    "draven": CombatStyle.AUTO_DPS_CARRY,
    "fiora": CombatStyle.AUTO_DPS_CARRY,
    "gnar": CombatStyle.AUTO_DPS_CARRY,
    "graves": CombatStyle.AUTO_DPS_CARRY,
    "gwen": CombatStyle.AUTO_DPS_CARRY,
    "irelia": CombatStyle.AUTO_DPS_CARRY,
    "jax": CombatStyle.AUTO_DPS_CARRY,
    "jinx": CombatStyle.AUTO_DPS_CARRY,
    "kaisa": CombatStyle.AUTO_DPS_CARRY,
    "kalista": CombatStyle.AUTO_DPS_CARRY,
    "kayle": CombatStyle.AUTO_DPS_CARRY,
    "kindred": CombatStyle.AUTO_DPS_CARRY,
    "kog_maw": CombatStyle.AUTO_DPS_CARRY,
    "master_yi": CombatStyle.AUTO_DPS_CARRY,
    "nilah": CombatStyle.AUTO_DPS_CARRY,
    "nocturne": CombatStyle.AUTO_DPS_CARRY,
    "olaf": CombatStyle.AUTO_DPS_CARRY,
    "rengar": CombatStyle.AUTO_DPS_CARRY,
    "senna": CombatStyle.AUTO_DPS_CARRY,
    "sivir": CombatStyle.AUTO_DPS_CARRY,
    "teemo": CombatStyle.AUTO_DPS_CARRY,
    "tristana": CombatStyle.AUTO_DPS_CARRY,
    "tryndamere": CombatStyle.AUTO_DPS_CARRY,
    "twisted_fate": CombatStyle.AUTO_DPS_CARRY,
    "twitch": CombatStyle.AUTO_DPS_CARRY,
    "vayne": CombatStyle.AUTO_DPS_CARRY,
    "varus": CombatStyle.AUTO_DPS_CARRY,
    "viego": CombatStyle.AUTO_DPS_CARRY,
    "warwick": CombatStyle.AUTO_DPS_CARRY,
    "xayah": CombatStyle.AUTO_DPS_CARRY,
    "xin_zhao": CombatStyle.AUTO_DPS_CARRY,
    "yasuo": CombatStyle.AUTO_DPS_CARRY,
    "yunara": CombatStyle.AUTO_DPS_CARRY,
    "zeri": CombatStyle.AUTO_DPS_CARRY,
    # Ability-weaving fighters & spell-carry marksmen
    "aatrox": CombatStyle.ABILITY_FIGHTER,
    "ambessa": CombatStyle.ABILITY_FIGHTER,
    "camille": CombatStyle.ABILITY_FIGHTER,
    "corki": CombatStyle.ABILITY_FIGHTER,
    "darius": CombatStyle.ABILITY_FIGHTER,
    "ezreal": CombatStyle.ABILITY_FIGHTER,
    "garen": CombatStyle.ABILITY_FIGHTER,
    "gragas": CombatStyle.ABILITY_FIGHTER,
    "hecarim": CombatStyle.ABILITY_FIGHTER,
    "jarvan_iv": CombatStyle.ABILITY_FIGHTER,
    "jayce": CombatStyle.ABILITY_FIGHTER,
    "jhin": CombatStyle.ABILITY_FIGHTER,
    "ksante": CombatStyle.ABILITY_FIGHTER,
    "lee_sin": CombatStyle.ABILITY_FIGHTER,
    "lillia": CombatStyle.ABILITY_FIGHTER,
    "lucian": CombatStyle.ABILITY_FIGHTER,
    "miss_fortune": CombatStyle.ABILITY_FIGHTER,
    "mordekaiser": CombatStyle.ABILITY_FIGHTER,
    "nasus": CombatStyle.ABILITY_FIGHTER,
    "pantheon": CombatStyle.ABILITY_FIGHTER,
    "poppy": CombatStyle.ABILITY_FIGHTER,
    "renekton": CombatStyle.ABILITY_FIGHTER,
    "riven": CombatStyle.ABILITY_FIGHTER,
    "rumble": CombatStyle.ABILITY_FIGHTER,
    "samira": CombatStyle.ABILITY_FIGHTER,
    "sett": CombatStyle.ABILITY_FIGHTER,
    "shyvana": CombatStyle.ABILITY_FIGHTER,
    "smolder": CombatStyle.ABILITY_FIGHTER,
    "urgot": CombatStyle.ABILITY_FIGHTER,
    "vi": CombatStyle.ABILITY_FIGHTER,
    "volibear": CombatStyle.ABILITY_FIGHTER,
    "wukong": CombatStyle.ABILITY_FIGHTER,
    # Burst Assassins
    "ahri": CombatStyle.ARTILLERY_MAGE,
    "akali": CombatStyle.ABILITY_ASSASSIN,
    "ekko": CombatStyle.ABILITY_ASSASSIN,
    "evelynn": CombatStyle.ABILITY_ASSASSIN,
    "fizz": CombatStyle.ABILITY_ASSASSIN,
    "kassadin": CombatStyle.ABILITY_ASSASSIN,
    "katarina": CombatStyle.ABILITY_ASSASSIN,
    "kayn": CombatStyle.ABILITY_ASSASSIN,
    "khazix": CombatStyle.ABILITY_ASSASSIN,
    "nidalee": CombatStyle.ABILITY_ASSASSIN,
    "pyke": CombatStyle.ABILITY_ASSASSIN,
    "talon": CombatStyle.ABILITY_ASSASSIN,
    "zed": CombatStyle.ABILITY_ASSASSIN,
    "zoe": CombatStyle.ARTILLERY_MAGE,
    # Frontline Tanks & Wardens
    "alistar": CombatStyle.TANK_VANGUARD,
    "amumu": CombatStyle.TANK_VANGUARD,
    "blitzcrank": CombatStyle.TANK_VANGUARD,
    "braum": CombatStyle.TANK_VANGUARD,
    "chogath": CombatStyle.TANK_VANGUARD,
    "dr_mundo": CombatStyle.TANK_VANGUARD,
    "galio": CombatStyle.TANK_VANGUARD,
    "leona": CombatStyle.TANK_VANGUARD,
    "malphite": CombatStyle.TANK_VANGUARD,
    "maokai": CombatStyle.TANK_VANGUARD,
    "nautilus": CombatStyle.TANK_VANGUARD,
    "nunu": CombatStyle.TANK_VANGUARD,
    "ornn": CombatStyle.TANK_VANGUARD,
    "rammus": CombatStyle.TANK_VANGUARD,
    "rell": CombatStyle.TANK_VANGUARD,
    "shen": CombatStyle.TANK_VANGUARD,
    "singed": CombatStyle.TANK_VANGUARD,
    "sion": CombatStyle.TANK_VANGUARD,
    "skarner": CombatStyle.TANK_VANGUARD,
    "thresh": CombatStyle.TANK_VANGUARD,
    # Artillery / Control / Enchanter Mages
    "annie": CombatStyle.ARTILLERY_MAGE,
    "aurelion_sol": CombatStyle.ARTILLERY_MAGE,
    "aurora": CombatStyle.ARTILLERY_MAGE,
    "bard": CombatStyle.ARTILLERY_MAGE,
    "brand": CombatStyle.ARTILLERY_MAGE,
    "heimerdinger": CombatStyle.ARTILLERY_MAGE,
    "karma": CombatStyle.ARTILLERY_MAGE,
    "kennen": CombatStyle.ARTILLERY_MAGE,
    "lissandra": CombatStyle.ARTILLERY_MAGE,
    "lulu": CombatStyle.ARTILLERY_MAGE,
    "lux": CombatStyle.ARTILLERY_MAGE,
    "mel": CombatStyle.ARTILLERY_MAGE,
    "milio": CombatStyle.ARTILLERY_MAGE,
    "morgana": CombatStyle.ARTILLERY_MAGE,
    "nami": CombatStyle.ARTILLERY_MAGE,
    "norra": CombatStyle.ARTILLERY_MAGE,
    "orianna": CombatStyle.ARTILLERY_MAGE,
    "rakan": CombatStyle.ARTILLERY_MAGE,
    "ryze": CombatStyle.ARTILLERY_MAGE,
    "seraphine": CombatStyle.ARTILLERY_MAGE,
    "sona": CombatStyle.ARTILLERY_MAGE,
    "soraka": CombatStyle.ARTILLERY_MAGE,
    "swain": CombatStyle.ARTILLERY_MAGE,
    "syndra": CombatStyle.ARTILLERY_MAGE,
    "taliyah": CombatStyle.ARTILLERY_MAGE,
    "veigar": CombatStyle.ARTILLERY_MAGE,
    "velkoz": CombatStyle.ARTILLERY_MAGE,
    "vex": CombatStyle.ARTILLERY_MAGE,
    "viktor": CombatStyle.ARTILLERY_MAGE,
    "vladimir": CombatStyle.ARTILLERY_MAGE,
    "yuumi": CombatStyle.ARTILLERY_MAGE,
    "ziggs": CombatStyle.ARTILLERY_MAGE,
    "zilean": CombatStyle.ARTILLERY_MAGE,
    "zyra": CombatStyle.ARTILLERY_MAGE,
}


def classify_combat_style(
    kit: GenericChampionKitDefinition | HweiKitDefinition | YoneKitDefinition,
) -> CombatStyle:
    """Return the champion's canonical Wild Rift CombatStyle."""
    if is_yone_kit(kit):
        return CombatStyle.AUTO_DPS_CARRY
    if is_hwei_kit(kit):
        return CombatStyle.ARTILLERY_MAGE

    override = _CHAMPION_STYLE_OVERRIDES.get(kit.champion_id)
    if override is not None:
        return override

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
