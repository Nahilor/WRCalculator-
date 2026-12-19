"""Champion-specific and 5-champion Enemy Team Composition analysis for build optimization."""

from collections.abc import Sequence

from wr_damage_lab.champions import (
    CombatStyle,
    TargetProfile,
    classify_combat_style,
    is_hwei_kit,
    is_yone_kit,
    kit_prefers_ap,
)
from wr_damage_lab.data_loader import ChampionKit
from wr_damage_lab.engine import DamageType
from wr_damage_lab.models import ChampionDefinition, ItemDefinition, champion_base_stats_at_level
from wr_damage_lab.optimizer.models import (
    EnemyChampionAnalysis,
    OptimizationObjective,
    OptimizerConfig,
    TeamCompAnalysis,
    WeightedTarget,
)

ANTI_HEAL_ITEMS: frozenset[str] = frozenset(
    {"mortal_reminder", "morellonomicon", "chempunk_chainsword", "thornmail"}
)
ANTI_SHIELD_ITEMS: frozenset[str] = frozenset(
    {"serpents_fang", "oceanids_trident"}
)

_HEAVY_HEAL_CHAMPIONS: frozenset[str] = frozenset(
    {
        "aatrox",
        "darius",
        "dr_mundo",
        "fiora",
        "kayn",
        "maokai",
        "nami",
        "nilah",
        "nunu",
        "olaf",
        "renekton",
        "senna",
        "seraphine",
        "sona",
        "soraka",
        "swain",
        "sylas",
        "vladimir",
        "volibear",
        "warwick",
        "yuumi",
    }
)

_HEAVY_SHIELD_CHAMPIONS: frozenset[str] = frozenset(
    {
        "camille",
        "ekko",
        "galio",
        "karma",
        "lee_sin",
        "lulu",
        "lux",
        "malphite",
        "mordekaiser",
        "nautilus",
        "orianna",
        "rakan",
        "rell",
        "riven",
        "seraphine",
        "sett",
        "shen",
        "sion",
        "skarner",
        "sona",
        "urgot",
        "vi",
        "viktor",
        "yone",
        "yuumi",
    }
)

# Extra itemization expected on enemy archetypes at Level 15 (scaled smoothly by level)
_ARCHETYPE_ENEMY_GEAR: dict[str, tuple[float, float, float, float]] = {
    # (bonus_hp, bonus_armor, bonus_mr, priority_weight)
    "tank": (1450.0, 125.0, 75.0, 0.70),
    "fighter": (850.0, 55.0, 35.0, 1.00),
    "support": (500.0, 35.0, 30.0, 0.90),
    "mage": (350.0, 18.0, 22.0, 1.25),
    "assassin": (220.0, 22.0, 20.0, 1.20),
    "marksman": (180.0, 20.0, 15.0, 1.35),
}

PRESET_ENEMY_COMPS: dict[str, list[str]] = {
    "Heavy AD + Healers": ["aatrox", "lee_sin", "zed", "jinx", "soraka"],
    "Full AP Burst / Poke": ["malphite", "ekko", "ahri", "corki", "lux"],
    "Double Frontline Tank + Hypercarry": ["ornn", "amumu", "orianna", "vayne", "lulu"],
    "Shield + Dive Comp": ["sett", "vi", "galio", "xayah", "rakan"],
}


def _kit_damage_split(kit: ChampionKit) -> tuple[float, float]:
    """Estimate (physical_share, magical_share) dealt by an enemy champion."""
    if is_yone_kit(kit):
        return 0.65, 0.35
    if is_hwei_kit(kit):
        return 0.05, 0.95

    phys_weight = 0.0
    mag_weight = 0.0
    ap_sum = 0.0
    ad_sum = 0.0
    for ab in (kit.passive, kit.q, kit.w, kit.e, kit.r):
        for comp in ab.components:
            ap_sum += comp.ap_ratio
            ad_sum += comp.total_ad_ratio + comp.bonus_ad_ratio
            w = max(1.0, comp.ap_ratio * 2.0 + (comp.total_ad_ratio + comp.bonus_ad_ratio) * 2.0)
            if comp.damage_type == DamageType.PHYSICAL:
                phys_weight += w
            elif comp.damage_type == DamageType.MAGICAL:
                mag_weight += w

    style = classify_combat_style(kit)
    prefers_ap = kit_prefers_ap(kit)
    if style == CombatStyle.AUTO_DPS_CARRY:
        if prefers_ap:
            mag_weight += 1.5
            phys_weight += 0.5
        else:
            phys_weight += 2.0
    elif prefers_ap and phys_weight == 0.0 and mag_weight == 0.0:
        mag_weight += 1.0

    total = phys_weight + mag_weight
    if total <= 0.0:
        return (0.15, 0.85) if kit.archetype in ("mage", "support") else (0.85, 0.15)
    return round(phys_weight / total, 3), round(mag_weight / total, 3)


def analyze_enemy_champion(
    champion: ChampionDefinition,
    kit: ChampionKit,
    *,
    enemy_level: int = 15,
) -> EnemyChampionAnalysis:
    """Build a realistic Wild Rift target & threat profile for a single enemy champion."""
    lvl = max(1, min(15, enemy_level))
    base = champion_base_stats_at_level(champion, lvl)
    if is_yone_kit(kit):
        arch = "fighter"
    elif is_hwei_kit(kit):
        arch = "mage"
    else:
        arch = kit.archetype

    gear_hp, gear_armor, gear_mr, priority_weight = _ARCHETYPE_ENEMY_GEAR.get(
        arch, (400.0, 35.0, 25.0, 1.0)
    )
    item_scale = max(0.15, (lvl - 1) / 14.0)
    bonus_hp = round(gear_hp * item_scale, 1)
    max_hp = round(base.health + bonus_hp, 1)
    armor = round(base.armor + gear_armor * item_scale, 1)
    mr = round(base.magic_resist + gear_mr * item_scale, 1)

    phys_share, mag_share = _kit_damage_split(kit)
    if phys_share >= 0.70:
        bias = "physical"
    elif mag_share >= 0.70:
        bias = "magical"
    else:
        bias = "mixed"

    has_cc = (
        True
        if (is_yone_kit(kit) or is_hwei_kit(kit))
        else any(ab.applies_cc for ab in (kit.q, kit.w, kit.e, kit.r))
    )

    has_heal = champion.id in _HEAVY_HEAL_CHAMPIONS
    has_shield = champion.id in _HEAVY_SHIELD_CHAMPIONS
    enemy_hps = round(55.0 * item_scale, 1) if has_heal else 0.0
    enemy_shield = round(260.0 * item_scale, 1) if has_shield else 0.0

    return EnemyChampionAnalysis(
        champion_id=champion.id,
        champion_name=champion.name,
        archetype=arch,
        damage_bias=bias,
        physical_share=phys_share,
        magical_share=mag_share,
        is_tank=(arch == "tank" or max_hp >= 3100.0),
        has_heavy_healing=has_heal,
        has_heavy_shields=has_shield,
        has_heavy_cc=has_cc,
        priority_weight=priority_weight,
        target_profile=TargetProfile(
            max_hp=max_hp,
            armor=armor,
            magic_resist=mr,
            bonus_hp=bonus_hp,
            enemy_heal_per_sec=enemy_hps,
            enemy_shield_amount=enemy_shield,
            enemy_shield_cooldown=10.0,
        ),
    )


def analyze_enemy_team(
    enemy_ids: Sequence[str],
    champions: dict[str, ChampionDefinition],
    kits: dict[str, ChampionKit],
    *,
    enemy_level: int = 15,
) -> TeamCompAnalysis:
    """Analyze a custom enemy team (1-5 champions) into threat shares, targets, and counters."""
    analyses: list[EnemyChampionAnalysis] = []
    for cid in enemy_ids:
        if cid in champions and cid in kits:
            analyses.append(analyze_enemy_champion(champions[cid], kits[cid], enemy_level=enemy_level))

    if not analyses:
        return TeamCompAnalysis()

    # Weight carry/damage-threat shares cleanly (tanks contribute less incoming threat weight than carries)
    threat_weights = [1.25 if e.archetype in ("marksman", "mage", "assassin") else (0.75 if e.is_tank else 1.0) for e in analyses]
    w_sum = sum(threat_weights) or 1.0
    phys_threat = sum(e.physical_share * tw for e, tw in zip(analyses, threat_weights, strict=True)) / w_sum
    mag_threat = max(0.0, 1.0 - phys_threat)

    frontline_count = sum(1 for e in analyses if e.is_tank or e.target_profile.max_hp >= 2900.0)
    squishy_count = sum(1 for e in analyses if e.target_profile.max_hp <= 2550.0)
    healers = [e.champion_name for e in analyses if e.has_heavy_healing]
    shielders = [e.champion_name for e in analyses if e.has_heavy_shields]
    cc_users = [e.champion_name for e in analyses if e.has_heavy_cc]

    counters: list[str] = []
    if phys_threat >= 0.68:
        counters.append(f"Heavy Physical Threat ({phys_threat * 100:.0f}% AD): Plated Steelcaps / Armorcrusher, Death's Dance, Randuin's/Thornmail.")
    elif mag_threat >= 0.68:
        counters.append(f"Heavy Magic Threat ({mag_threat * 100:.0f}% AP): Mercury's Treads / Chainlaced, Maw of Malmortius, Kaenic Rookern, Wit's End.")
    else:
        counters.append(f"Balanced Mixed Threat ({phys_threat * 100:.0f}% AD / {mag_threat * 100:.0f}% AP): Amaranth's Twinguard or balanced HP/Sustain.")

    if healers:
        counters.append(f"Healing Threat ({', '.join(healers)}): Grievous Wounds via Mortal Reminder, Morellonomicon, Chempunk Chainsword, or Thornmail.")
    if shielders:
        counters.append(f"Shield Threat ({', '.join(shielders)}): Anti-Shield via Serpent's Fang or Oceanid's Trident.")
    if frontline_count >= 2:
        counters.append(f"Tanky Frontline ({frontline_count} bruisers/tanks): % Armor/Magic Pen (Serylda's, Mortal Reminder, Void Staff, Terminus) + BotRK/Liandry's.")
    elif squishy_count >= 3:
        counters.append(f"Squishy Carry Comp ({squishy_count} targets <=2550 HP): Flat Penetration + Burst (Infinity Orb, Luden's, Duskblade, Collector).")

    weighted_targets = [
        WeightedTarget(
            label=f"{e.champion_name} ({e.archetype.capitalize()})",
            target=e.target_profile,
            weight=e.priority_weight,
        )
        for e in analyses
    ]

    return TeamCompAnalysis(
        enemies=analyses,
        physical_threat_share=round(phys_threat, 3),
        magical_threat_share=round(mag_threat, 3),
        frontline_count=frontline_count,
        squishy_count=squishy_count,
        healing_threats=healers,
        shield_threats=shielders,
        cc_threats=cc_users,
        recommended_counters=counters,
        weighted_targets=weighted_targets,
    )


def enemy_counter_bonus_score(item_ids: set[str], config: OptimizerConfig) -> float:
    """Compute counter-item utility bonus when optimizing against a specific enemy team comp."""
    bonus = 0.0
    if config.enemy_heal_threat_count > 0 and (item_ids & ANTI_HEAL_ITEMS):
        bonus += 340.0 * min(3, config.enemy_heal_threat_count)
    if config.enemy_shield_threat_count > 0 and (item_ids & ANTI_SHIELD_ITEMS):
        bonus += 290.0 * min(3, config.enemy_shield_threat_count)
    return bonus


def recommend_boot_enchantment(
    style: CombatStyle,
    *,
    prefers_ap: bool,
    cc_threat_count: int = 0,
    phys_threat_share: float = 0.5,
    objective: OptimizationObjective | None = None,
) -> tuple[str, str]:
    """Recommend the highest-value Wild Rift boot enchantment for champion style and enemy comp."""
    if objective == OptimizationObjective.ENCHANTER_UTILITY:
        return ("locket_enchant", "Locket Enchant")
    if style == CombatStyle.TANK_VANGUARD:
        return ("gargoyle_enchant", "Gargoyle Enchant")
    if cc_threat_count >= 2 and style in (CombatStyle.AUTO_DPS_CARRY, CombatStyle.ABILITY_FIGHTER):
        return ("quicksilver_enchant", "Quicksilver Enchant")
    if prefers_ap and style == CombatStyle.ARTILLERY_MAGE:
        if phys_threat_share >= 0.62 or cc_threat_count >= 2:
            return ("stasis_enchant", "Stasis Enchant")
        return ("protobelt_enchant", "Protobelt Enchant")
    if style == CombatStyle.ABILITY_ASSASSIN:
        return ("stasis_enchant", "Stasis Enchant")
    if cc_threat_count >= 1:
        return ("quicksilver_enchant", "Quicksilver Enchant")
    return ("stasis_enchant", "Stasis Enchant")


def estimate_enemy_incoming_dps(
    champion: ChampionDefinition,
    kit: ChampionKit,
    item_catalog: Sequence[ItemDefinition],
    *,
    level: int = 15,
    target_armor: float = 100.0,
    target_mr: float = 60.0,
) -> float:
    """Estimate incoming enemy raw DPS using a standard 4-item archetype baseline over 5s.

    Returns effective DPS scaled back to unmitigated/pre-EHP threat so ``threat_ehp / dps``
    cleanly yields realistic survival seconds for two-sided 1v1 duel modeling.
    """
    from wr_damage_lab.champions import GenericSkillRanks, HweiSkillRanks, YoneSkillRanks
    from wr_damage_lab.simulator import (
        SimulationOptions,
        simulate_generic_timed_fight,
        simulate_timed_hwei_fight,
        simulate_timed_yone_fight,
    )

    by_id = {i.id: i for i in item_catalog}
    style = classify_combat_style(kit)
    if is_yone_kit(kit):
        ids = ["berserkers_greaves", "blade_of_the_ruined_king", "infinity_edge", "mortal_reminder", "immortal_shieldbow"]
    elif is_hwei_kit(kit):
        ids = ["boots_of_mana", "ludens_echo", "rabadons_deathcap", "infinity_orb", "void_staff"]
    elif kit.archetype == "tank":
        ids = ["plated_steelcaps", "sunfire_aegis", "heartsteel", "amaranth_twinguard", "thornmail"]
    elif style == CombatStyle.ARTILLERY_MAGE:
        ids = ["boots_of_mana", "ludens_echo", "rabadons_deathcap", "infinity_orb", "void_staff"]
    elif style == CombatStyle.ABILITY_ASSASSIN:
        ids = ["boots_of_dynamism", "youmuus_ghostblade", "duskblade_of_draktharr", "seryldas_grudge", "edge_of_night"]
    elif style == CombatStyle.AUTO_DPS_CARRY:
        ids = ["berserkers_greaves", "yun_tal_wildarrows", "infinity_edge", "mortal_reminder", "blade_of_the_ruined_king"]
    else:
        ids = ["plated_steelcaps", "trinity_force", "steraks_gage", "deaths_dance", "sundered_sky"]

    scale = max(1, min(5, 1 + (level // 3)))
    loadout = [by_id[iid] for iid in ids[:scale] if iid in by_id]
    neutral_target = TargetProfile(max_hp=3000.0, armor=target_armor, magic_resist=target_mr, bonus_hp=600.0)
    opts = SimulationOptions()
    if is_yone_kit(kit):
        sim = simulate_timed_yone_fight(
            champion=champion,
            kit=kit,
            fight_duration_seconds=5.0,
            level=level,
            items=loadout,
            ranks=YoneSkillRanks(),
            target=neutral_target,
            options=opts,
            collect_events=False,
        )
    elif is_hwei_kit(kit):
        sim = simulate_timed_hwei_fight(
            champion=champion,
            kit=kit,
            fight_duration_seconds=5.0,
            level=level,
            items=loadout,
            ranks=HweiSkillRanks(),
            target=neutral_target,
            options=opts,
            collect_events=False,
        )
    else:
        sim = simulate_generic_timed_fight(
            champion=champion,
            kit=kit,
            fight_duration_seconds=5.0,
            level=level,
            items=loadout,
            ranks=GenericSkillRanks(),
            target=neutral_target,
            options=opts,
            collect_events=False,
        )
    # Approximate equivalent pre-mitigation DPS relative to neutral benchmark resistance (~80 avg).
    mit_factor = 100.0 / (100.0 + 0.5 * (target_armor + target_mr))
    return max(50.0, sim.dps / max(0.25, mit_factor))
