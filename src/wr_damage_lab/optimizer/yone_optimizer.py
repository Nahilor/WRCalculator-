"""Phase 5: Automatic item build & keystone optimizer for Yone in Wild Rift."""

from collections.abc import Sequence
import math
import time

from wr_damage_lab.champions import (
    CombatStyle,
    GenericChampionKitDefinition,
    GenericSkillRanks,
    HweiKitDefinition,
    HweiSkillRanks,
    TargetProfile,
    YoneKitDefinition,
    YoneSkillRanks,
    apply_generic_stats,
    apply_hwei_stats,
    apply_way_of_the_hunter,
    classify_combat_style,
    is_generic_kit,
    is_hwei_kit,
    is_yone_kit,
)
from wr_damage_lab.engine import combine_multiplicative_percentages, effective_hp
from wr_damage_lab.models import (
    AggregatedStats,
    BuildValidationError,
    ChampionDefinition,
    ItemDefinition,
    RuneDefinition,
    RuneSlot,
    aggregate_champion_stats,
    validate_build_items,
)
from wr_damage_lab.optimizer.models import (
    BuildProgressionResult,
    BuildRecommendation,
    OptimizationObjective,
    OptimizationResult,
    OptimizerConfig,
    ParetoPoint,
    ProgressionStep,
    WeightedTarget,
)
from wr_damage_lab.optimizer.team_comp import (
    ANTI_HEAL_ITEMS,
    ANTI_SHIELD_ITEMS,
    enemy_counter_bonus_score,
    recommend_boot_enchantment,
)
from wr_damage_lab.simulator import (
    ComboSimulationResult,
    ComboStep,
    SimulationOptions,
    prestacked_item_bonus_stats,
    simulate_generic_combo,
    simulate_generic_timed_fight,
    simulate_hwei_combo,
    simulate_timed_hwei_fight,
    simulate_timed_yone_fight,
    simulate_yone_combo,
    static_build_bonus_stats,
)

ChampionKit = YoneKitDefinition | HweiKitDefinition | GenericChampionKitDefinition
ChampionSkillRanks = YoneSkillRanks | HweiSkillRanks | GenericSkillRanks


def score_simulation(
    result: ComboSimulationResult,
    objective: OptimizationObjective,
) -> float:
    """Compute scalar objective score (higher is always better)."""
    if objective == OptimizationObjective.TOTAL_DAMAGE:
        return result.totals.total
    if objective == OptimizationObjective.DPS:
        return result.dps
    if objective == OptimizationObjective.GOLD_EFFICIENCY:
        if result.total_gold_cost <= 0:
            return 0.0
        return (result.totals.total / result.total_gold_cost) * 1000.0
    if objective == OptimizationObjective.BURST_TTK:
        if result.target_killed and result.time_to_kill is not None:
            return 1_000_000.0 - result.time_to_kill * 1_000.0 + result.totals.total * 1e-3
        return result.totals.total
    if objective == OptimizationObjective.BALANCED_BRUISER:
        return result.totals.total * 0.80
    if objective == OptimizationObjective.ANTI_TANK:
        return result.totals.total + result.dps * 1.5
    if objective == OptimizationObjective.ABILITY_HASTE:
        return result.totals.total
    if objective == OptimizationObjective.SUSTAIN_DUELIST:
        return result.dps * 1.25
    if objective == OptimizationObjective.DUEL_SURVIVAL:
        return result.dps
    if objective == OptimizationObjective.ENCHANTER_UTILITY:
        return result.totals.total * 0.45
    raise ValueError(f"Unsupported objective: {objective}")


def _compute_support_utility_score(
    agg: AggregatedStats,
    item_ids: set[str],
    eff_ap: float,
    avg_ehp: float,
) -> float:
    """Estimate enchanter shield/heal utility output for support optimization."""
    hsp_mult = 1.0 + max(0.0, agg.heal_and_shield_power)
    base_kit_utility = 320.0 + 0.65 * eff_ap + 0.12 * agg.bonus_health
    item_utility = 0.0
    if "ardent_censer" in item_ids:
        item_utility += 250.0
    if "staff_of_flowing_water" in item_ids:
        item_utility += 250.0
    if "harmonic_echo" in item_ids:
        item_utility += 290.0 + 0.10 * eff_ap
    if "redemption" in item_ids:
        item_utility += 310.0
    if "imperial_mandate" in item_ids:
        item_utility += 220.0
    if "locket_enchant" in item_ids:
        item_utility += 260.0
    return (base_kit_utility * hsp_mult) + item_utility + agg.ability_haste * 6.0 + 0.05 * avg_ehp


def _candidate_minor_rune_pages(
    prefers_ap: bool,
    style: CombatStyle,
    rune_catalog: Sequence[RuneDefinition],
) -> list[list[RuneDefinition]]:
    """Build curated legal Wild Rift 3-primary + 1-secondary minor rune pages."""
    by_id = {r.id: r for r in rune_catalog if r.slot != RuneSlot.KEYSTONE}
    if not by_id:
        return []

    if prefers_ap:
        prim_sets = [
            ["scorch", "transcendence", "gathering_storm"],
            ["scorch", "absolute_focus", "gathering_storm"],
            ["cheap_shot", "eyeball_collector", "tyrant"],
            ["brutal", "giant_slayer", "coup_de_grace"],
        ]
        sec_pool = ["coup_de_grace", "giant_slayer", "sudden_impact", "eyeball_collector", "manaflow_band", "overgrowth"]
    elif style == CombatStyle.TANK_VANGUARD:
        prim_sets = [
            ["courage_of_the_colossus", "bone_plating", "overgrowth"],
            ["font_of_life", "second_wind", "overgrowth"],
            ["brutal", "giant_slayer", "coup_de_grace"],
        ]
        sec_pool = ["transcendence", "triumph", "giant_slayer", "perseverance"]
    elif style == CombatStyle.ABILITY_ASSASSIN:
        prim_sets = [
            ["sudden_impact", "eyeball_collector", "tyrant"],
            ["sudden_impact", "hubris", "eyeball_collector"],
            ["brutal", "giant_slayer", "coup_de_grace"],
        ]
        sec_pool = ["coup_de_grace", "transcendence", "scorch", "bone_plating"]
    else:
        prim_sets = [
            ["brutal", "legend_alacrity", "coup_de_grace"],
            ["brutal", "giant_slayer", "coup_de_grace"],
            ["brutal", "legend_bloodline", "last_stand"],
            ["sudden_impact", "eyeball_collector", "tyrant"],
        ]
        sec_pool = ["sudden_impact", "eyeball_collector", "transcendence", "gathering_storm", "bone_plating", "overgrowth"]

    pages: list[list[RuneDefinition]] = []
    seen_keys: set[tuple[str, ...]] = set()
    for p_ids in prim_sets:
        prim = [by_id[rid] for rid in p_ids if rid in by_id]
        if len(prim) != 3:
            continue
        prim_slots = {r.slot for r in prim}
        for s_id in sec_pool:
            sec = by_id.get(s_id)
            if sec is None or sec.slot in prim_slots:
                continue
            page = [*prim, sec]
            key = tuple(sorted(r.id for r in page))
            if key not in seen_keys:
                seen_keys.add(key)
                pages.append(page)
    return pages[:14]


def compute_build_ehp(
    agg: AggregatedStats,
    item_ids: set[str],
    level: int,
    *,
    sim: ComboSimulationResult | None = None,
    rune_ids: set[str] | None = None,
) -> tuple[float, float]:
    """Estimate Physical and Magical Effective HP including shields, sustain, Cauterize & boots."""
    hp_pool = agg.total_health
    phys_shield = 0.0
    mag_shield = 0.0

    if "immortal_shieldbow" in item_ids:
        shieldbow = 380.0 + (320.0 / 14.0) * (level - 1)
        phys_shield += shieldbow
        mag_shield += shieldbow
    elif "steraks_gage" in item_ids:
        steraks = 0.75 * agg.bonus_health
        phys_shield += steraks
        mag_shield += steraks
    elif "maw_of_malmortius" in item_ids:
        mag_shield += 350.0
    elif "seraphs_embrace" in item_ids:
        seraphs = 200.0 + 0.15 * agg.total_mana
        phys_shield += seraphs
        mag_shield += seraphs

    if "bloodthirster" in item_ids:
        ichorshield = 165.0 + (180.0 / 14.0) * (level - 1)
        phys_shield += ichorshield
        mag_shield += ichorshield

    if "armored_advance" in item_ids:
        phys_shield += 20.0 + (120.0 / 14.0) * (level - 1) + 0.05 * hp_pool
    if "chainlaced_crushers" in item_ids:
        mag_shield += 10.0 + (110.0 / 14.0) * (level - 1) + 0.05 * hp_pool
    if "kaenic_rookern" in item_ids:
        mag_shield += 50.0 + (100.0 / 14.0) * (level - 1) + 0.14 * hp_pool
    if "gargoyle_enchant" in item_ids:
        gargoyle = 0.30 * hp_pool
        phys_shield += gargoyle
        mag_shield += gargoyle
    if "locket_enchant" in item_ids:
        locket = 120.0 + (280.0 / 14.0) * (level - 1)
        phys_shield += locket
        mag_shield += locket

    sustain_heal = 0.0
    if sim is not None:
        conqueror_omnivamp = (
            (0.05 if agg.champion_id == "hwei" else 0.08)
            if rune_ids and "conqueror" in rune_ids
            else 0.0
        )
        riftmaker_omnivamp = (0.06 if agg.champion_id == "hwei" else 0.10) if "riftmaker" in item_ids else 0.0
        total_omnivamp = agg.omnivamp + conqueror_omnivamp + riftmaker_omnivamp
        raw_heal = sim.totals.physical * agg.lifesteal + sim.totals.total * total_omnivamp
        sustain_heal = min(0.60 * hp_pool, raw_heal)

    phys_ehp = effective_hp(hp_pool + phys_shield + sustain_heal, agg.total_armor)
    mag_ehp = effective_hp(hp_pool + mag_shield + sustain_heal, agg.total_magic_resist)

    if "plated_steelcaps" in item_ids or "armored_advance" in item_ids:
        phys_ehp /= 0.90
    if "mercurys_treads" in item_ids or "chainlaced_crushers" in item_ids:
        mag_ehp /= 0.88
    if "deaths_dance" in item_ids:
        # Cauterize stores 30% of post-mitigation burst as a bleed cleared on takedowns.
        phys_ehp *= 1.15
        mag_ehp *= 1.15
    if "stasis_enchant" in item_ids:
        phys_ehp *= 1.25
        mag_ehp *= 1.25
    elif "quicksilver_enchant" in item_ids:
        phys_ehp *= 1.12
        mag_ehp *= 1.12
    elif "repulsor_enchant" in item_ids:
        phys_ehp *= 1.10
        mag_ehp *= 1.10

    return phys_ehp, mag_ehp


def _can_add_item(
    item: ItemDefinition,
    used_ids: set[str],
    used_groups: set[str],
    current_gold: int,
    max_gold: int | None,
) -> bool:
    if item.id in used_ids:
        return False
    if item.exclusive_group and item.exclusive_group in used_groups:
        return False
    if max_gold is not None and (current_gold + item.cost) > max_gold:
        return False
    return True


def _fit_exhaustive_shortlist_dims(
    *,
    num_core_pool: int,
    num_boots_pool: int,
    remaining_core: int,
    include_boots: bool,
    has_fixed_boots: bool,
    budget: int,
) -> tuple[int, int]:
    """Choose the largest (max_core, max_boots) whose exact combinations fit within budget."""
    if remaining_core <= 0:
        return num_core_pool, min(num_boots_pool, 3)
    target_budget = max(250, min(budget, 12000))
    eff_boots = 1 if (not include_boots or has_fixed_boots or num_boots_pool <= 1) else min(2, num_boots_pool)
    best_core = min(num_core_pool, remaining_core)
    for cand_core in range(min(num_core_pool, 24), remaining_core - 1, -1):
        if math.comb(cand_core, remaining_core) * eff_boots <= target_budget:
            best_core = cand_core
            break
    return max(best_core, min(num_core_pool, remaining_core)), eff_boots


def _generate_valid_loadouts(
    fixed_items: Sequence[ItemDefinition],
    boots_pool: Sequence[ItemDefinition],
    core_pool: Sequence[ItemDefinition],
    config: OptimizerConfig,
    *,
    crit_mult: float = 1.0,
    assume_stacked_items: bool = True,
) -> list[list[ItemDefinition]]:
    """Enumerate all valid Wild Rift loadouts via constraint-pruned backtracking."""
    fixed_boots = [item for item in fixed_items if item.is_boots]
    fixed_core = [item for item in fixed_items if not item.is_boots and not item.is_enchantment]

    if len(fixed_core) > config.num_core_items:
        raise BuildValidationError(
            f"Fixed non-boots items ({len(fixed_core)}) exceed num_core_items ({config.num_core_items})."
        )
    if not config.include_boots and fixed_boots:
        raise BuildValidationError("Fixed items include boots while include_boots=False.")

    remaining_core = config.num_core_items - len(fixed_core)
    base_ids = {item.id for item in fixed_items}
    base_groups = {item.exclusive_group for item in fixed_items if item.exclusive_group}
    base_gold = sum(item.cost for item in fixed_items)

    if config.max_gold is not None and base_gold > config.max_gold:
        return []

    boots_choices: list[list[ItemDefinition]]
    if not config.include_boots or fixed_boots:
        boots_choices = [[]]
    elif boots_pool:
        boots_choices = [
            [b]
            for b in boots_pool
            if _can_add_item(b, base_ids, base_groups, base_gold, config.max_gold)
        ]
    else:
        boots_choices = [[]]

    fixed_crit = sum(_item_raw_crit(i, assume_stacked_items) for i in fixed_items)
    core_crits = [_item_raw_crit(i, assume_stacked_items) for i in core_pool]

    loadouts: list[list[ItemDefinition]] = []

    def backtrack_core(
        start_idx: int,
        chosen_core: list[ItemDefinition],
        chosen_crit: float,
        used_ids: set[str],
        used_groups: set[str],
        gold: int,
        boots: list[ItemDefinition],
    ) -> None:
        if len(loadouts) >= config.max_exhaustive_evaluations:
            raise BuildValidationError(
                f"Exhaustive search exceeded max_exhaustive_evaluations={config.max_exhaustive_evaluations}. "
                "Enable beam search (beam_width) or narrow candidate/fixed items."
            )
        if len(chosen_core) == remaining_core:
            total_crit = min(1.0, (fixed_crit + chosen_crit) * crit_mult)
            if total_crit + 1e-9 >= config.min_effective_crit_chance:
                loadouts.append([*fixed_items, *boots, *chosen_core])
            return

        needed = remaining_core - len(chosen_core)
        if len(core_pool) - start_idx < needed:
            return
        if config.min_effective_crit_chance > 0.0:
            top_rem_crit = sum(sorted(core_crits[start_idx:], reverse=True)[:needed])
            if min(1.0, (fixed_crit + chosen_crit + top_rem_crit) * crit_mult) + 1e-9 < config.min_effective_crit_chance:
                return

        for idx in range(start_idx, len(core_pool)):
            item = core_pool[idx]
            if not _can_add_item(item, used_ids, used_groups, gold, config.max_gold):
                continue
            used_ids.add(item.id)
            if item.exclusive_group:
                used_groups.add(item.exclusive_group)
            chosen_core.append(item)

            backtrack_core(
                idx + 1,
                chosen_core,
                chosen_crit + core_crits[idx],
                used_ids,
                used_groups,
                gold + item.cost,
                boots,
            )

            chosen_core.pop()
            used_ids.remove(item.id)
            if item.exclusive_group:
                used_groups.remove(item.exclusive_group)

    for boots in boots_choices:
        b_ids = set(base_ids)
        b_groups = set(base_groups)
        b_gold = base_gold
        for b in boots:
            b_ids.add(b.id)
            if b.exclusive_group:
                b_groups.add(b.exclusive_group)
            b_gold += b.cost
        backtrack_core(0, [], 0.0, b_ids, b_groups, b_gold, boots)

    return loadouts


def _run_simulation(
    champion: ChampionDefinition,
    kit: ChampionKit,
    steps: Sequence[ComboStep],
    *,
    level: int,
    loadout: Sequence[ItemDefinition],
    runes: Sequence[RuneDefinition],
    ranks: ChampionSkillRanks,
    target: TargetProfile,
    sim_options: SimulationOptions,
    config: OptimizerConfig,
    collect_events: bool = False,
) -> ComboSimulationResult:
    if is_hwei_kit(kit):
        h_ranks = HweiSkillRanks(q=ranks.q, w=ranks.w, e=ranks.e, r=ranks.r)
        if config.fight_duration_seconds is not None:
            return simulate_timed_hwei_fight(
                champion=champion,
                kit=kit,
                fight_duration_seconds=config.fight_duration_seconds,
                level=level,
                items=loadout,
                runes=runes,
                ranks=h_ranks,
                target=target,
                options=sim_options,
                include_r=config.include_r,
                collect_events=collect_events,
            )
        return simulate_hwei_combo(
            champion=champion,
            kit=kit,
            steps=steps,
            level=level,
            items=loadout,
            runes=runes,
            ranks=h_ranks,
            target=target,
            options=sim_options,
            collect_events=collect_events,
        )

    if is_generic_kit(kit):
        g_ranks = GenericSkillRanks(q=ranks.q, w=ranks.w, e=ranks.e, r=ranks.r)
        if config.fight_duration_seconds is not None:
            return simulate_generic_timed_fight(
                champion=champion,
                kit=kit,
                fight_duration_seconds=config.fight_duration_seconds,
                level=level,
                items=loadout,
                runes=runes,
                ranks=g_ranks,
                target=target,
                options=sim_options,
                include_r=config.include_r,
                collect_events=collect_events,
            )
        return simulate_generic_combo(
            champion=champion,
            kit=kit,
            steps=steps,
            level=level,
            items=loadout,
            runes=runes,
            ranks=g_ranks,
            target=target,
            options=sim_options,
            collect_events=collect_events,
        )

    y_ranks = YoneSkillRanks(q=ranks.q, w=ranks.w, e=ranks.e, r=ranks.r)
    if config.fight_duration_seconds is not None:
        return simulate_timed_yone_fight(
            champion=champion,
            kit=kit,
            fight_duration_seconds=config.fight_duration_seconds,
            level=level,
            items=loadout,
            runes=runes,
            ranks=y_ranks,
            target=target,
            options=sim_options,
            include_e=config.include_e,
            include_r=config.include_r,
            collect_events=collect_events,
        )
    return simulate_yone_combo(
        champion=champion,
        kit=kit,
        steps=steps,
        level=level,
        items=loadout,
        runes=runes,
        ranks=y_ranks,
        target=target,
        options=sim_options,
        collect_events=collect_events,
    )


def _evaluate_loadout(
    loadout: Sequence[ItemDefinition],
    *,
    champion: ChampionDefinition,
    kit: ChampionKit,
    steps: Sequence[ComboStep],
    level: int,
    runes: Sequence[RuneDefinition],
    ranks: ChampionSkillRanks,
    target: TargetProfile,
    sim_options: SimulationOptions,
    config: OptimizerConfig,
    keystone: RuneDefinition | None = None,
    collect_events: bool = False,
) -> BuildRecommendation:
    item_ids = {item.id for item in loadout}
    rune_ids = {r.id for r in runes}
    if is_hwei_kit(kit):
        is_ap_adaptive = True
    elif is_yone_kit(kit):
        is_ap_adaptive = False
    else:
        item_ap = sum(i.stats.ability_power for i in loadout) + (
            (60.0 if "rod_of_ages" in item_ids else 0.0)
            + (50.0 if "mejais_soulstealer" in item_ids else 0.0)
            if sim_options.assume_stacked_items
            else 0.0
        )
        item_ad = sum(i.stats.attack_damage for i in loadout)
        is_ap_adaptive = (item_ap > item_ad * 1.4) if (item_ap > 0.0 or item_ad > 0.0) else kit.archetype in ("mage", "support")

    extra_stats = static_build_bonus_stats(
        item_ids,
        rune_ids,
        level=level,
        is_ap=is_ap_adaptive,
        options=sim_options,
    )
    agg = aggregate_champion_stats(
        champion=champion,
        level=level,
        items=loadout,
        runes=runes,
        extra_stats=extra_stats,
        attack_speed_cap=sim_options.attack_speed_cap,
        validate_loadout=False,
    )
    if is_hwei_kit(kit):
        h_ranks = HweiSkillRanks(q=ranks.q, w=ranks.w, e=ranks.e, r=ranks.r)
        h_eff = apply_hwei_stats(agg, kit, ranks=h_ranks, item_ids=item_ids)
        eff_crit = agg.crit_chance
        eff_ad = agg.total_ad
        eff_ap = h_eff.effective_ap
        q_cd = h_eff.q_cooldown
    elif is_generic_kit(kit):
        g_ranks = GenericSkillRanks(q=ranks.q, w=ranks.w, e=ranks.e, r=ranks.r)
        g_eff = apply_generic_stats(
            agg,
            kit,
            ranks=g_ranks,
            item_ids=item_ids,
            champion_stacks=sim_options.champion_stacks,
            assume_stacked=sim_options.assume_stacked_items,
        )
        eff_crit = g_eff.effective_crit_chance
        eff_ad = g_eff.effective_total_ad
        eff_ap = g_eff.effective_ap
        q_cd = g_eff.q_cooldown
    else:
        y_eff = apply_way_of_the_hunter(
            agg,
            kit,
            base_crit_multiplier=sim_options.base_crit_multiplier,
            item_ids=item_ids,
        )
        eff_crit = y_eff.effective_crit_chance
        eff_ad = y_eff.effective_total_ad
        eff_ap = agg.ability_power
        q_cd = y_eff.q_cooldown

    if config.target_weights:
        total_weight = sum(wt.weight for wt in config.target_weights)
        weighted_score = 0.0
        weighted_phys = 0.0
        weighted_mag = 0.0
        weighted_true = 0.0
        weighted_dmg = 0.0
        weighted_dps = 0.0
        weighted_ttk = 0.0
        all_killed = True
        primary_sim: ComboSimulationResult | None = None
        for wt in config.target_weights:
            sim_t = _run_simulation(
                champion,
                kit,
                steps,
                level=level,
                loadout=loadout,
                runes=runes,
                ranks=ranks,
                target=wt.target,
                sim_options=sim_options,
                config=config,
                collect_events=collect_events,
            )
            if primary_sim is None:
                primary_sim = sim_t
            w_norm = wt.weight / total_weight
            weighted_score += w_norm * score_simulation(sim_t, config.objective)
            weighted_phys += w_norm * sim_t.totals.physical
            weighted_mag += w_norm * sim_t.totals.magical
            weighted_true += w_norm * sim_t.totals.true
            weighted_dmg += w_norm * sim_t.totals.total
            weighted_dps += w_norm * sim_t.dps
            if sim_t.target_killed and sim_t.time_to_kill is not None:
                weighted_ttk += w_norm * sim_t.time_to_kill
            else:
                all_killed = False

        assert primary_sim is not None
        denom = weighted_dmg if weighted_dmg > 0.0 else 1.0
        weighted_shares = {
            "physical": (weighted_phys / denom) * 100.0,
            "magical": (weighted_mag / denom) * 100.0,
            "true": (weighted_true / denom) * 100.0,
        }
        sim = primary_sim.model_copy(
            update={
                "dps": weighted_dps,
                "target_killed": all_killed,
                "time_to_kill": round(weighted_ttk, 3) if all_killed else None,
                "damage_type_shares": weighted_shares,
                "totals": primary_sim.totals.model_copy(
                    update={
                        "physical": weighted_phys,
                        "magical": weighted_mag,
                        "true": weighted_true,
                        "total": weighted_dmg,
                    }
                ),
            }
        )
        base_score = weighted_score
    else:
        sim = _run_simulation(
            champion,
            kit,
            steps,
            level=level,
            loadout=loadout,
            runes=runes,
            ranks=ranks,
            target=target,
            sim_options=sim_options,
            config=config,
            collect_events=collect_events,
        )
        base_score = score_simulation(sim, config.objective)

    rune_ids = {r.id for r in runes}
    phys_ehp, mag_ehp = compute_build_ehp(agg, item_ids, level, sim=sim, rune_ids=rune_ids)
    avg_ehp = 0.5 * (phys_ehp + mag_ehp)
    threat_denom = config.physical_threat_share + config.magical_threat_share
    threat_ehp = (
        (config.physical_threat_share * phys_ehp + config.magical_threat_share * mag_ehp) / threat_denom
        if threat_denom > 0.0
        else avg_ehp
    )

    # Diminishing returns cap on survivability bonus so pure tank stacking doesn't erase damage carries
    capped_ehp = min(threat_ehp, 11000.0) + 0.25 * max(0.0, threat_ehp - 11000.0)

    goal_bonus = 0.0
    duel_margin: float | None = None
    support_util = _compute_support_utility_score(agg, item_ids, eff_ap, avg_ehp)

    if config.enemy_incoming_dps > 0.0:
        enemy_p = config.enemy_damage_phys_share
        enemy_m = max(0.0, 1.0 - enemy_p)
        duel_denom = enemy_p + enemy_m
        duel_ehp = (enemy_p * phys_ehp + enemy_m * mag_ehp) / duel_denom if duel_denom > 0.0 else avg_ehp
        # incoming_dps is benchmarked at ~100 avg resistance baseline (0.50 mit factor -> divide EHP by ~2*dps or use pre-mitigation incoming DPS directly)
        survive_time_s = duel_ehp / max(1.0, config.enemy_incoming_dps)
        kill_time_s = (
            sim.time_to_kill
            if (sim.target_killed and sim.time_to_kill is not None)
            else (target.resolved_current_hp() / max(1.0, sim.dps))
        )
        duel_margin = round(survive_time_s - kill_time_s, 3)

    if config.objective == OptimizationObjective.BALANCED_BRUISER:
        goal_bonus += 0.24 * capped_ehp
    elif config.objective == OptimizationObjective.ANTI_TANK and len(loadout) >= 2:
        pct_apen = combine_multiplicative_percentages(agg.pct_armor_pen)
        pct_mpen = combine_multiplicative_percentages(agg.pct_magic_pen)
        goal_bonus += 900.0 * max(pct_apen, pct_mpen)
    elif config.objective == OptimizationObjective.ABILITY_HASTE:
        goal_bonus += agg.ability_haste * 18.0
    elif config.objective == OptimizationObjective.SUSTAIN_DUELIST:
        goal_bonus += 0.14 * capped_ehp + agg.lifesteal * 2500.0 + agg.omnivamp * 3000.0
    elif config.objective == OptimizationObjective.DUEL_SURVIVAL:
        if duel_margin is not None:
            goal_bonus += duel_margin * 500.0 + 0.12 * capped_ehp
        else:
            goal_bonus += 0.20 * capped_ehp + sim.dps * 1.15
    elif config.objective == OptimizationObjective.ENCHANTER_UTILITY:
        goal_bonus += support_util * 3.0

    counter_bonus = enemy_counter_bonus_score(item_ids, config) if len(loadout) >= 2 else 0.0
    final_score = base_score + goal_bonus + config.survivability_weight * threat_ehp + counter_bonus
    resolved_keystone = keystone or next((r for r in runes if r.slot == RuneSlot.KEYSTONE), None)
    minor_runes_used = [r for r in runes if r.slot != RuneSlot.KEYSTONE]
    enchant_item = next((i for i in loadout if i.is_enchantment), None)

    return BuildRecommendation(
        rank=0,
        item_ids=[item.id for item in loadout],
        item_names=[item.name for item in loadout],
        keystone_id=resolved_keystone.id if resolved_keystone else None,
        keystone_name=resolved_keystone.name if resolved_keystone else None,
        minor_rune_ids=[r.id for r in minor_runes_used],
        minor_rune_names=[r.name for r in minor_runes_used],
        enchantment_id=enchant_item.id if enchant_item else None,
        enchantment_name=enchant_item.name if enchant_item else None,
        total_gold_cost=sim.total_gold_cost,
        score=final_score,
        effective_crit_chance=eff_crit,
        effective_total_ad=eff_ad,
        effective_ap=eff_ap,
        total_attack_speed=agg.total_attack_speed,
        ability_haste=agg.ability_haste,
        flat_magic_pen=agg.flat_magic_pen,
        pct_magic_pen=combine_multiplicative_percentages(agg.pct_magic_pen),
        q_cooldown=q_cd,
        physical_ehp=phys_ehp,
        magical_ehp=mag_ehp,
        average_ehp=avg_ehp,
        support_utility_score=round(support_util, 1),
        duel_win_margin_seconds=duel_margin,
        simulation=sim,
    )


def _passes_final_constraints(
    rec: BuildRecommendation,
    config: OptimizerConfig,
) -> bool:
    if rec.effective_crit_chance + 1e-9 < config.min_effective_crit_chance:
        return False
    if rec.physical_ehp < config.min_physical_ehp:
        return False
    if rec.magical_ehp < config.min_magical_ehp:
        return False
    return True


def _item_raw_crit(item: ItemDefinition, assume_stacked: bool) -> float:
    crit = item.stats.crit_chance
    if assume_stacked and item.id == "yun_tal_wildarrows":
        crit += 0.25
    return crit


def _kit_is_ap_primary(kit: ChampionKit) -> bool:
    if is_hwei_kit(kit):
        return True
    if is_yone_kit(kit):
        return False
    ap_sum = sum(c.ap_ratio for ab in (kit.passive, kit.q, kit.w, kit.e, kit.r) for c in ab.components)
    ad_sum = sum(
        c.total_ad_ratio + c.bonus_ad_ratio
        for ab in (kit.passive, kit.q, kit.w, kit.e, kit.r)
        for c in ab.components
    )
    if ap_sum == 0.0 and ad_sum == 0.0:
        return kit.archetype in ("mage", "support")
    return ap_sum > ad_sum * 1.1


def _select_synergy_beam(
    candidates: Sequence[BuildRecommendation],
    catalog_map: dict[str, ItemDefinition],
    beam_width: int,
    assume_stacked: bool,
    combat_style: CombatStyle = CombatStyle.AUTO_DPS_CARRY,
    prefers_ap: bool = False,
) -> list[list[ItemDefinition]]:
    """Keep diverse playstyle-matched archetype buckets and top Overall seeds at each beam stage."""
    selected: list[BuildRecommendation] = []
    seen: set[tuple[str, ...]] = set()

    def _try_add(rec: BuildRecommendation) -> None:
        if len(selected) >= beam_width:
            return
        key = tuple(sorted(rec.item_ids))
        if key not in seen:
            seen.add(key)
            selected.append(rec)

    overall_quota = max(1, (beam_width + 1) // 2)
    for rec in candidates:
        if len(selected) >= overall_quota:
            break
        _try_add(rec)

    if prefers_ap:
        if combat_style == CombatStyle.AUTO_DPS_CARRY:
            ap_onhit_a = {"rabadons_deathcap", "riftmaker", "infinity_orb", "lich_bane"}
            ap_onhit_b = {"nashors_tooth", "terminus", "wits_end", "void_staff"}
            bucket_a = [rec for rec in candidates if any(iid in ap_onhit_a for iid in rec.item_ids)]
            bucket_b = [rec for rec in candidates if any(iid in ap_onhit_b for iid in rec.item_ids)]
        else:
            burst_ap_ids = {"rabadons_deathcap", "ludens_echo", "infinity_orb", "horizon_focus", "seraphs_embrace"}
            pen_burn_ids = {"void_staff", "cryptbloom", "liandrys_torment", "cosmic_drive", "malignance", "spellslingers_shoes"}
            bucket_a = [rec for rec in candidates if any(iid in burst_ap_ids for iid in rec.item_ids)]
            bucket_b = [
                rec
                for rec in candidates
                if any(iid in pen_burn_ids or catalog_map[iid].stats.flat_magic_pen > 0.0 for iid in rec.item_ids)
            ]
    elif combat_style == CombatStyle.ABILITY_ASSASSIN:
        lethality_ids = {"duskblade_of_draktharr", "youmuus_ghostblade", "edge_of_night", "the_collector", "boots_of_dynamism"}
        caster_pen_ids = {"seryldas_grudge", "mortal_reminder", "eclipse", "spear_of_shojin", "manamune", "black_cleaver"}
        bucket_a = [rec for rec in candidates if any(iid in lethality_ids for iid in rec.item_ids)]
        bucket_b = [rec for rec in candidates if any(iid in caster_pen_ids for iid in rec.item_ids)]
    elif combat_style in (CombatStyle.ABILITY_FIGHTER, CombatStyle.TANK_VANGUARD):
        bruiser_a = {"trinity_force", "sundered_sky", "spear_of_shojin", "eclipse", "steraks_gage", "sunfire_aegis"}
        bruiser_b = {"black_cleaver", "seryldas_grudge", "mortal_reminder", "blade_of_the_ruined_king", "deaths_dance", "heartsteel"}
        bucket_a = [rec for rec in candidates if any(iid in bruiser_a for iid in rec.item_ids)]
        bucket_b = [rec for rec in candidates if any(iid in bruiser_b for iid in rec.item_ids)]
    else:
        as_onhit_ids = {"blade_of_the_ruined_king", "wits_end", "terminus", "nashors_tooth"}
        bucket_a = [
            rec
            for rec in candidates
            if any(_item_raw_crit(catalog_map[iid], assume_stacked) > 0.0 or iid in {"infinity_edge", "rabadons_deathcap"} for iid in rec.item_ids)
        ]
        bucket_b = [
            rec
            for rec in candidates
            if any(
                catalog_map[iid].stats.attack_speed > 0.0 or iid in as_onhit_ids or iid in {"mortal_reminder", "seryldas_grudge"}
                for iid in rec.item_ids
            )
        ]

    max_bucket_len = max(len(bucket_a), len(bucket_b))
    for idx in range(max_bucket_len):
        if len(selected) >= beam_width:
            break
        if idx < len(bucket_a):
            _try_add(bucket_a[idx])
        if idx < len(bucket_b):
            _try_add(bucket_b[idx])

    for rec in candidates:
        if len(selected) >= beam_width:
            break
        _try_add(rec)

    return [[catalog_map[item_id] for item_id in rec.item_ids] for rec in selected]


def _shortlist_beam_pools(
    fixed_items: Sequence[ItemDefinition],
    boots_pool: Sequence[ItemDefinition],
    core_pool: Sequence[ItemDefinition],
    *,
    champion: ChampionDefinition,
    kit: ChampionKit,
    steps: Sequence[ComboStep],
    level: int,
    runes: Sequence[RuneDefinition],
    ranks: ChampionSkillRanks,
    target: TargetProfile,
    sim_options: SimulationOptions,
    cfg: OptimizerConfig,
    keystone: RuneDefinition | None,
    max_core: int = 20,
    max_boots: int = 3,
) -> tuple[list[ItemDefinition], list[ItemDefinition], int]:
    """Pre-rank large item pools via 1-item solo evaluations + key synergy multipliers."""
    evals = 0
    has_fixed_boots = any(i.is_boots for i in fixed_items)
    fixed_groups = {i.exclusive_group for i in fixed_items if i.exclusive_group}
    eligible_core = [
        i for i in core_pool if not (i.exclusive_group and i.exclusive_group in fixed_groups)
    ]

    if has_fixed_boots or not cfg.include_boots:
        short_boots: list[ItemDefinition] = []
    elif len(boots_pool) > max_boots:
        boot_recs: list[tuple[float, ItemDefinition]] = []
        for b in boots_pool:
            evals += 1
            rec = _evaluate_loadout(
                [*fixed_items, b],
                champion=champion,
                kit=kit,
                steps=steps,
                level=level,
                runes=runes,
                ranks=ranks,
                target=target,
                sim_options=sim_options,
                config=cfg,
                keystone=keystone,
                collect_events=False,
            )
            boot_recs.append((rec.score, b))
        boot_recs.sort(key=lambda pair: pair[0], reverse=True)
        short_boots = [b for _, b in boot_recs[:max_boots]]
    else:
        short_boots = list(boots_pool)

    if len(eligible_core) <= max_core:
        return short_boots, eligible_core, evals

    core_recs: list[tuple[float, ItemDefinition]] = []
    for item in eligible_core:
        evals += 1
        rec = _evaluate_loadout(
            [*fixed_items, item],
            champion=champion,
            kit=kit,
            steps=steps,
            level=level,
            runes=runes,
            ranks=ranks,
            target=target,
            sim_options=sim_options,
            config=cfg,
            keystone=keystone,
            collect_events=False,
        )
        core_recs.append((rec.score, item))
    core_recs.sort(key=lambda pair: pair[0], reverse=True)

    # Guarantee multiplicative synergy staples (Crit, Pen, Deathcap, Lethality, Spellblade) remain eligible
    synergy_ids = {
        "infinity_edge",
        "yun_tal_wildarrows",
        "mortal_reminder",
        "seryldas_grudge",
        "terminus",
        "black_cleaver",
        "duskblade_of_draktharr",
        "youmuus_ghostblade",
        "serpents_fang",
        "trinity_force",
        "sundered_sky",
        "spear_of_shojin",
        "rabadons_deathcap",
        "void_staff",
        "cryptbloom",
        "infinity_orb",
        "seraphs_embrace",
        "ludens_echo",
        "horizon_focus",
        "malignance",
        "morellonomicon",
        "oceanids_trident",
        "kaenic_rookern",
        "maw_of_malmortius",
        "deaths_dance",
        "thornmail",
    }
    selected: list[ItemDefinition] = []
    seen: set[str] = set()
    for _, item in core_recs[:14]:
        seen.add(item.id)
        selected.append(item)
    for _, item in core_recs:
        if len(selected) >= max_core:
            break
        if item.id not in seen and (
            item.id in synergy_ids
            or _item_raw_crit(item, sim_options.assume_stacked_items) > 0.0
            or bool(item.stats.pct_armor_pen or item.stats.pct_magic_pen)
        ):
            seen.add(item.id)
            selected.append(item)
    for _, item in core_recs:
        if len(selected) >= max_core:
            break
        if item.id not in seen:
            seen.add(item.id)
            selected.append(item)

    return short_boots, selected, evals


def _search_proxy_config(cfg: OptimizerConfig) -> OptimizerConfig:
    """Summarize 3+ enemy targets into <=2 weighted clusters (Carry vs Frontline) for fast beam search."""
    if not cfg.target_weights or len(cfg.target_weights) <= 2:
        return cfg

    carries = [wt for wt in cfg.target_weights if wt.target.max_hp <= 2750.0]
    bruisers = [wt for wt in cfg.target_weights if wt.target.max_hp > 2750.0]

    def _cluster(label: str, group: list[WeightedTarget]) -> WeightedTarget | None:
        if not group:
            return None
        tot_w = sum(g.weight for g in group) or 1.0
        return WeightedTarget(
            label=label,
            weight=tot_w,
            target=TargetProfile(
                max_hp=sum(g.target.max_hp * g.weight for g in group) / tot_w,
                armor=sum(g.target.armor * g.weight for g in group) / tot_w,
                magic_resist=sum(g.target.magic_resist * g.weight for g in group) / tot_w,
                bonus_hp=sum(g.target.bonus_hp * g.weight for g in group) / tot_w,
            ),
        )

    clusters = [c for c in (_cluster("Carries", carries), _cluster("Frontline", bruisers)) if c is not None]
    if not clusters or len(clusters) >= len(cfg.target_weights):
        return cfg
    return cfg.model_copy(update={"target_weights": clusters})


def _optimize_single_rune_page(
    champion: ChampionDefinition,
    kit: ChampionKit,
    item_catalog: Sequence[ItemDefinition],
    steps: Sequence[ComboStep],
    *,
    level: int,
    runes: Sequence[RuneDefinition],
    ranks: ChampionSkillRanks,
    target: TargetProfile,
    sim_options: SimulationOptions,
    cfg: OptimizerConfig,
    exhaustive_budget_override: int | None = None,
) -> tuple[list[BuildRecommendation], int, str | None]:
    catalog_map = {item.id: item for item in item_catalog}
    for fixed_id in cfg.fixed_item_ids:
        if fixed_id not in catalog_map:
            raise KeyError(f"Fixed item '{fixed_id}' not found in item catalog.")

    fixed_items = [catalog_map[item_id] for item_id in cfg.fixed_item_ids]
    validate_build_items(fixed_items)

    excluded = set(cfg.excluded_item_ids) | set(cfg.fixed_item_ids)
    allowed_ids = set(cfg.candidate_item_ids) if cfg.candidate_item_ids is not None else None
    candidates = [
        item
        for item in item_catalog
        if item.id not in excluded and (allowed_ids is None or item.id in allowed_ids)
    ]
    boots_pool = [item for item in candidates if item.is_boots]
    core_pool = sorted(
        (item for item in candidates if not item.is_boots and not item.is_enchantment),
        key=lambda i: i.id,
    )

    recommendations: list[BuildRecommendation] = []
    evaluated = 0
    eval_cache: dict[tuple[str, ...], BuildRecommendation] = {}
    search_cfg = _search_proxy_config(cfg) if cfg.beam_width is not None else cfg
    use_proxy = search_cfg is not cfg
    keystone = next((r for r in runes if r.slot == RuneSlot.KEYSTONE), None)
    crit_mult = (
        kit.passive.crit_chance_multiplier
        if is_yone_kit(kit)
        else (2.0 if kit.champion_id == "yasuo" else 1.0)
    )

    def _cached_eval(trial: Sequence[ItemDefinition], active_cfg: OptimizerConfig | None = None) -> BuildRecommendation:
        nonlocal evaluated
        eff_cfg = active_cfg or search_cfg
        ckey = tuple(sorted(i.id for i in trial))
        if eff_cfg is search_cfg:
            cached = eval_cache.get(ckey)
            if cached is not None:
                return cached
        evaluated += 1
        rec = _evaluate_loadout(
            trial,
            champion=champion,
            kit=kit,
            steps=steps,
            level=level,
            runes=runes,
            ranks=ranks,
            target=target,
            sim_options=sim_options,
            config=eff_cfg,
            keystone=keystone,
            collect_events=False,
        )
        if eff_cfg is search_cfg:
            eval_cache[ckey] = rec
        return rec

    if cfg.beam_width is None:
        fixed_boots = [item for item in fixed_items if item.is_boots]
        fixed_core = [item for item in fixed_items if not item.is_boots and not item.is_enchantment]
        if len(fixed_core) > cfg.num_core_items:
            raise BuildValidationError(
                f"Fixed non-boots items ({len(fixed_core)}) exceed num_core_items ({cfg.num_core_items})."
            )
        if not cfg.include_boots and fixed_boots:
            raise BuildValidationError("Fixed items include boots while include_boots=False.")
        rem_core = max(0, cfg.num_core_items - len(fixed_core))
        num_boots_opts = (
            1 if (not cfg.include_boots or fixed_boots or not boots_pool) else len(boots_pool)
        )
        raw_combos = math.comb(len(core_pool), rem_core) * num_boots_opts if rem_core <= len(core_pool) else 0
        eff_budget = exhaustive_budget_override or cfg.max_exhaustive_evaluations
        eff_boots = boots_pool
        eff_core = core_pool
        narrowed_msg: str | None = None

        if cfg.exhaustive_auto_narrow and raw_combos > eff_budget:
            fit_core, fit_boots = _fit_exhaustive_shortlist_dims(
                num_core_pool=len(core_pool),
                num_boots_pool=len(boots_pool),
                remaining_core=rem_core,
                include_boots=cfg.include_boots,
                has_fixed_boots=bool(fixed_boots),
                budget=eff_budget,
            )
            eff_boots, eff_core, sl_evals = _shortlist_beam_pools(
                fixed_items,
                boots_pool,
                core_pool,
                champion=champion,
                kit=kit,
                steps=steps,
                level=level,
                runes=runes,
                ranks=ranks,
                target=target,
                sim_options=sim_options,
                cfg=search_cfg,
                keystone=keystone,
                max_core=fit_core,
                max_boots=fit_boots,
            )
            evaluated += sl_evals
            narrowed_msg = (
                f"Exact Exhaustive auto-shortlisted the top {len(eff_core)} items x {len(eff_boots) or 1} boots "
                f"(full C({len(core_pool)}, {rem_core}) x {num_boots_opts} = {raw_combos:,} exceeded budget) "
                "and evaluated every combination in that shortlisted pool."
            )

        loadouts = _generate_valid_loadouts(
            fixed_items,
            eff_boots,
            eff_core,
            cfg,
            crit_mult=crit_mult,
            assume_stacked_items=sim_options.assume_stacked_items,
        )
        for loadout in loadouts:
            rec = _cached_eval(loadout)
            if _passes_final_constraints(rec, cfg):
                recommendations.append(rec)
        if use_proxy and recommendations:
            recommendations.sort(key=lambda r: r.score, reverse=True)
            exact_top: list[BuildRecommendation] = []
            for rec in recommendations[: min(len(recommendations), max(12, cfg.top_k * 3))]:
                trial = [catalog_map[iid] for iid in rec.item_ids]
                exact_rec = _cached_eval(trial, active_cfg=cfg)
                if _passes_final_constraints(exact_rec, cfg):
                    exact_top.append(exact_rec)
            if exact_top:
                recommendations = exact_top
        return recommendations, evaluated, narrowed_msg

    # Staged beam search with solo-item shortlisting on large pools + crit-feasibility pruning
    fixed_boots = [item for item in fixed_items if item.is_boots]
    fixed_core = [item for item in fixed_items if not item.is_boots and not item.is_enchantment]
    if len(fixed_core) > cfg.num_core_items:
        raise BuildValidationError(
            f"Fixed non-boots items ({len(fixed_core)}) exceed num_core_items ({cfg.num_core_items})."
        )
    if not cfg.include_boots and fixed_boots:
        raise BuildValidationError("Fixed items include boots while include_boots=False.")

    beam_boots, beam_core, shortlist_evals = _shortlist_beam_pools(
        fixed_items,
        boots_pool,
        core_pool,
        champion=champion,
        kit=kit,
        steps=steps,
        level=level,
        runes=runes,
        ranks=ranks,
        target=target,
        sim_options=sim_options,
        cfg=search_cfg,
        keystone=keystone,
        max_core=cfg.beam_shortlist_core,
        max_boots=cfg.beam_shortlist_boots,
    )
    evaluated += shortlist_evals

    beam: list[list[ItemDefinition]]
    if cfg.include_boots and not fixed_boots and beam_boots:
        beam = [
            [*fixed_items, b]
            for b in beam_boots
            if cfg.max_gold is None or (sum(i.cost for i in fixed_items) + b.cost) <= cfg.max_gold
        ]
    else:
        beam = [list(fixed_items)]

    sorted_crit_desc = sorted(
        (_item_raw_crit(i, sim_options.assume_stacked_items) for i in beam_core),
        reverse=True,
    )
    remaining_core = cfg.num_core_items - len(fixed_core)
    final_stage_recs: list[BuildRecommendation] = []

    for stage in range(remaining_core):
        slots_after_this = remaining_core - (stage + 1)
        max_future_crit = sum(sorted_crit_desc[:slots_after_this])
        seen_keys: set[tuple[str, ...]] = set()
        next_candidates: list[BuildRecommendation] = []
        for partial in beam:
            used_ids = {i.id for i in partial}
            used_groups = {i.exclusive_group for i in partial if i.exclusive_group}
            gold = sum(i.cost for i in partial)
            for item in beam_core:
                if not _can_add_item(item, used_ids, used_groups, gold, cfg.max_gold):
                    continue
                candidate = [*partial, item]
                max_reachable_crit = (
                    sum(_item_raw_crit(i, sim_options.assume_stacked_items) for i in candidate)
                    + max_future_crit
                )
                if (
                    min(1.0, max_reachable_crit * crit_mult) + 1e-9
                    < cfg.min_effective_crit_chance
                ):
                    continue
                key = tuple(sorted(i.id for i in candidate))
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                next_candidates.append(_cached_eval(candidate))
        next_candidates.sort(key=lambda r: r.score, reverse=True)
        combat_style = classify_combat_style(kit)
        prefers_ap = _kit_is_ap_primary(kit)
        beam = _select_synergy_beam(
            next_candidates,
            catalog_map,
            cfg.beam_width,
            sim_options.assume_stacked_items,
            combat_style=combat_style,
            prefers_ap=prefers_ap,
        )
        if stage == remaining_core - 1:
            final_stage_recs = next_candidates
        if not beam:
            break

    if remaining_core == 0:
        for loadout in beam:
            rec = _cached_eval(loadout)
            if _passes_final_constraints(rec, cfg):
                recommendations.append(rec)
    else:
        for rec in final_stage_recs:
            if _passes_final_constraints(rec, cfg):
                recommendations.append(rec)

    # 1-swap local refinement searches the FULL catalog pools around top seeds
    if cfg.refine_by_1_swap and recommendations:
        recommendations.sort(key=lambda r: r.score, reverse=True)
        seen_full = {tuple(sorted(r.item_ids)) for r in recommendations}
        fixed_set = set(cfg.fixed_item_ids)
        seeds = list(recommendations[: min(5, len(recommendations))])
        for seed in seeds:
            seed_items = [catalog_map[iid] for iid in seed.item_ids]
            for swap_idx, old_item in enumerate(seed_items):
                if old_item.id in fixed_set:
                    continue
                pool = boots_pool if old_item.is_boots else core_pool
                other_items = [it for idx, it in enumerate(seed_items) if idx != swap_idx]
                used_ids = {i.id for i in other_items}
                used_groups = {i.exclusive_group for i in other_items if i.exclusive_group}
                other_gold = sum(i.cost for i in other_items)

                for cand in pool:
                    if cand.id == old_item.id:
                        continue
                    if not _can_add_item(cand, used_ids, used_groups, other_gold, cfg.max_gold):
                        continue
                    trial = [*other_items, cand]
                    key = tuple(sorted(i.id for i in trial))
                    if key in seen_full:
                        continue
                    seen_full.add(key)
                    raw_crit = sum(_item_raw_crit(i, sim_options.assume_stacked_items) for i in trial)
                    if min(1.0, raw_crit * crit_mult) + 1e-9 < cfg.min_effective_crit_chance:
                        continue
                    rec = _cached_eval(trial)
                    if _passes_final_constraints(rec, cfg):
                        recommendations.append(rec)

    # Re-evaluate top proxy candidates against ALL exact enemy targets when a proxy was used during beam search
    if use_proxy and recommendations:
        recommendations.sort(key=lambda r: r.score, reverse=True)
        exact_top: list[BuildRecommendation] = []
        exact_n = min(len(recommendations), max(12, cfg.top_k * 3))
        for rec in recommendations[:exact_n]:
            trial = [catalog_map[iid] for iid in rec.item_ids]
            exact_rec = _cached_eval(trial, active_cfg=cfg)
            if _passes_final_constraints(exact_rec, cfg):
                exact_top.append(exact_rec)
        if exact_top:
            recommendations = exact_top

    return recommendations, evaluated, None


def optimize_champion_build(
    champion: ChampionDefinition,
    kit: ChampionKit,
    item_catalog: Sequence[ItemDefinition],
    steps: Sequence[ComboStep],
    *,
    level: int = 15,
    runes: Sequence[RuneDefinition] = (),
    ranks: ChampionSkillRanks | None = None,
    target: TargetProfile | None = None,
    sim_options: SimulationOptions | None = None,
    config: OptimizerConfig | None = None,
    rune_catalog: Sequence[RuneDefinition] = (),
) -> OptimizationResult:
    """Find top-K Wild Rift item builds (and optionally Keystones) maximizing the objective."""
    started = time.perf_counter()
    cfg = config or OptimizerConfig()
    opts = sim_options or SimulationOptions()
    if ranks is not None:
        skill_ranks = ranks
    elif is_hwei_kit(kit):
        skill_ranks = HweiSkillRanks()
    elif is_generic_kit(kit):
        skill_ranks = GenericSkillRanks()
    else:
        skill_ranks = YoneSkillRanks()
    target_profile = target or TargetProfile()

    rune_pages: list[list[RuneDefinition]]
    if cfg.optimize_keystones:
        minor_runes = [r for r in runes if r.slot != RuneSlot.KEYSTONE]
        all_keystones = [
            r for r in (rune_catalog or runes) if r.slot == RuneSlot.KEYSTONE
        ]
        if cfg.candidate_keystone_ids is not None:
            allowed_ks = set(cfg.candidate_keystone_ids)
            all_keystones = [k for k in all_keystones if k.id in allowed_ks]
        else:
            if is_hwei_kit(kit) or (
                is_generic_kit(kit) and kit.archetype in ("mage", "support")
            ):
                combat_ks = {"electrocute", "arcane_comet", "first_strike", "conqueror", "dark_harvest", "summon_aery"}
            else:
                combat_ks = {"lethal_tempo", "conqueror", "empowerment", "electrocute", "first_strike", "dark_harvest"}
            filtered_ks = [k for k in all_keystones if k.id in combat_ks]
            if filtered_ks:
                all_keystones = filtered_ks
        rune_pages = [[ks, *minor_runes] for ks in all_keystones] if all_keystones else [list(runes)]
    else:
        rune_pages = [list(runes)]

    all_recs: list[BuildRecommendation] = []
    total_evaluated = 0
    narrowed_note: str | None = None
    per_page_budget = (
        max(600, min(12000, cfg.max_exhaustive_evaluations // max(1, len(rune_pages))))
        if (cfg.beam_width is None and cfg.exhaustive_auto_narrow)
        else None
    )
    for page in rune_pages:
        recs, count, page_note = _optimize_single_rune_page(
            champion=champion,
            kit=kit,
            item_catalog=item_catalog,
            steps=steps,
            level=level,
            runes=page,
            ranks=skill_ranks,
            target=target_profile,
            sim_options=opts,
            cfg=cfg,
            exhaustive_budget_override=per_page_budget,
        )
        all_recs.extend(recs)
        total_evaluated += count
        if page_note and narrowed_note is None:
            narrowed_note = page_note

    all_recs.sort(key=lambda r: r.score, reverse=True)

    # Hydrate full DamageEvent timelines only for the top_k winners (and optimize minor runes if enabled)
    catalog_map = {item.id: item for item in item_catalog}
    ks_map = {r.id: r for r in (rune_catalog or runes) if r.slot == RuneSlot.KEYSTONE}
    minor_base = [r for r in runes if r.slot != RuneSlot.KEYSTONE]

    best_minor_by_ks: dict[str | None, list[RuneDefinition]] = {}
    if cfg.optimize_minor_runes and rune_catalog and all_recs:
        prefers_ap_opt = _kit_is_ap_primary(kit)
        style_opt = classify_combat_style(kit)
        minor_pages = _candidate_minor_rune_pages(prefers_ap_opt, style_opt, rune_catalog)
        if minor_base and minor_base not in minor_pages:
            minor_pages = [minor_base, *minor_pages]
        for rec in all_recs[: min(3, len(all_recs))]:
            ks_key = rec.keystone_id
            if ks_key in best_minor_by_ks:
                continue
            ks_obj = ks_map.get(ks_key) if ks_key else None
            probe_items = [catalog_map[iid] for iid in rec.item_ids]
            best_score = -1e18
            best_page = minor_base
            for m_page in minor_pages:
                total_evaluated += 1
                trial_runes = ([ks_obj] if ks_obj else []) + m_page
                probe = _evaluate_loadout(
                    probe_items,
                    champion=champion,
                    kit=kit,
                    steps=steps,
                    level=level,
                    runes=trial_runes,
                    ranks=skill_ranks,
                    target=target_profile,
                    sim_options=opts,
                    config=cfg,
                    keystone=ks_obj,
                    collect_events=False,
                )
                if probe.score > best_score:
                    best_score = probe.score
                    best_page = m_page
            best_minor_by_ks[ks_key] = best_page

    rec_enchant_id: str | None = None
    rec_enchant_name: str | None = None
    if cfg.include_enchantment:
        rec_enchant_id, rec_enchant_name = recommend_boot_enchantment(
            classify_combat_style(kit),
            prefers_ap=_kit_is_ap_primary(kit),
            phys_threat_share=cfg.physical_threat_share,
            objective=cfg.objective,
        )

    top_recs: list[BuildRecommendation] = []
    for idx, rec in enumerate(all_recs[: cfg.top_k], start=1):
        winner_items = [catalog_map[iid] for iid in rec.item_ids]
        ks_obj = ks_map.get(rec.keystone_id) if rec.keystone_id else None
        chosen_minor = best_minor_by_ks.get(rec.keystone_id, minor_base)
        winner_runes = ([ks_obj] if ks_obj else []) + chosen_minor
        hydrated = _evaluate_loadout(
            winner_items,
            champion=champion,
            kit=kit,
            steps=steps,
            level=level,
            runes=winner_runes,
            ranks=skill_ranks,
            target=target_profile,
            sim_options=opts,
            config=cfg,
            keystone=ks_obj,
            collect_events=True,
        )
        update_fields: dict[str, object] = {"rank": idx}
        if not hydrated.enchantment_id and rec_enchant_id:
            update_fields["enchantment_id"] = rec_enchant_id
            update_fields["enchantment_name"] = rec_enchant_name
        top_recs.append(hydrated.model_copy(update=update_fields))
    top_recs.sort(key=lambda r: r.score, reverse=True)
    top_recs = [r.model_copy(update={"rank": i}) for i, r in enumerate(top_recs, start=1)]

    # Sample up to 60 top diverse builds for Damage vs. Survivability Pareto visualization
    pareto_points = [
        ParetoPoint(
            label=f"{rec.keystone_name + ' | ' if rec.keystone_name else ''}" + " + ".join(rec.item_names[:3]),
            item_ids=rec.item_ids,
            total_damage=round(rec.simulation.totals.total, 1),
            average_ehp=round(rec.average_ehp, 1),
            physical_ehp=round(rec.physical_ehp, 1),
            magical_ehp=round(rec.magical_ehp, 1),
            total_gold_cost=rec.total_gold_cost,
        )
        for rec in all_recs[:60]
    ]

    elapsed_ms = (time.perf_counter() - started) * 1000.0
    return OptimizationResult(
        objective=cfg.objective,
        evaluated_builds=total_evaluated,
        elapsed_ms=round(elapsed_ms, 2),
        recommendations=top_recs,
        pareto_points=pareto_points,
        recommended_enchant_id=rec_enchant_id,
        recommended_enchant_name=rec_enchant_name,
        narrowed_note=narrowed_note,
    )


def optimize_yone_build(
    champion: ChampionDefinition,
    kit: YoneKitDefinition,
    item_catalog: Sequence[ItemDefinition],
    steps: Sequence[ComboStep],
    *,
    level: int = 15,
    runes: Sequence[RuneDefinition] = (),
    ranks: YoneSkillRanks | None = None,
    target: TargetProfile | None = None,
    sim_options: SimulationOptions | None = None,
    config: OptimizerConfig | None = None,
    rune_catalog: Sequence[RuneDefinition] = (),
) -> OptimizationResult:
    """Find top-K Yone builds maximizing the objective."""
    return optimize_champion_build(
        champion=champion,
        kit=kit,
        item_catalog=item_catalog,
        steps=steps,
        level=level,
        runes=runes,
        ranks=ranks,
        target=target,
        sim_options=sim_options,
        config=config,
        rune_catalog=rune_catalog,
    )


def optimize_hwei_build(
    champion: ChampionDefinition,
    kit: HweiKitDefinition,
    item_catalog: Sequence[ItemDefinition],
    steps: Sequence[ComboStep],
    *,
    level: int = 15,
    runes: Sequence[RuneDefinition] = (),
    ranks: HweiSkillRanks | None = None,
    target: TargetProfile | None = None,
    sim_options: SimulationOptions | None = None,
    config: OptimizerConfig | None = None,
    rune_catalog: Sequence[RuneDefinition] = (),
) -> OptimizationResult:
    """Find top-K Hwei builds maximizing the objective."""
    return optimize_champion_build(
        champion=champion,
        kit=kit,
        item_catalog=item_catalog,
        steps=steps,
        level=level,
        runes=runes,
        ranks=ranks,
        target=target,
        sim_options=sim_options,
        config=config,
        rune_catalog=rune_catalog,
    )


def optimize_champion_build_progression(
    champion: ChampionDefinition,
    kit: ChampionKit,
    item_catalog: Sequence[ItemDefinition],
    steps: Sequence[ComboStep],
    *,
    runes: Sequence[RuneDefinition] = (),
    ranks: ChampionSkillRanks | None = None,
    target: TargetProfile | None = None,
    sim_options: SimulationOptions | None = None,
    config: OptimizerConfig | None = None,
    stage_levels: Sequence[int] = (5, 7, 9, 11, 13, 15),
    scale_target_by_level: bool = True,
) -> BuildProgressionResult:
    """Find the optimal 1-by-1 purchase order (boots + up to 5 core items) across game levels."""
    cfg = config or OptimizerConfig()
    opts = sim_options or SimulationOptions()
    if ranks is not None:
        skill_ranks = ranks
    elif is_hwei_kit(kit):
        skill_ranks = HweiSkillRanks()
    elif is_generic_kit(kit):
        skill_ranks = GenericSkillRanks()
    else:
        skill_ranks = YoneSkillRanks()
    target_profile = target or TargetProfile()

    excluded = set(cfg.excluded_item_ids)
    allowed_ids = set(cfg.candidate_item_ids) if cfg.candidate_item_ids is not None else None
    pool = [
        item
        for item in item_catalog
        if not item.is_enchantment
        and item.id not in excluded
        and (allowed_ids is None or item.id in allowed_ids)
    ]

    chosen: list[ItemDefinition] = []
    used_ids: set[str] = set()
    used_groups: set[str] = set()
    has_boots = False
    progression_steps: list[ProgressionStep] = []

    total_stages = cfg.num_core_items + (1 if cfg.include_boots else 0)
    for stage_idx in range(total_stages):
        lvl = stage_levels[min(stage_idx, len(stage_levels) - 1)]
        if scale_target_by_level:
            scale = 0.35 + 0.65 * ((lvl - 1) / 14.0)
            bonus_scale = max(0.0, (lvl - 5) / 10.0)
            stage_target = TargetProfile(
                max_hp=target_profile.max_hp * scale,
                armor=target_profile.armor * scale,
                magic_resist=target_profile.magic_resist * scale,
                bonus_hp=target_profile.bonus_hp * bonus_scale,
            )
            stage_weights = (
                [
                    WeightedTarget(
                        label=wt.label,
                        weight=wt.weight,
                        target=TargetProfile(
                            max_hp=wt.target.max_hp * scale,
                            armor=wt.target.armor * scale,
                            magic_resist=wt.target.magic_resist * scale,
                            bonus_hp=wt.target.bonus_hp * bonus_scale,
                        ),
                    )
                    for wt in cfg.target_weights
                ]
                if cfg.target_weights
                else None
            )
        else:
            stage_target = target_profile
            stage_weights = cfg.target_weights

        # Hold counter items (Anti-Heal / Anti-Shield) until after Boots/1st core spike so build curve stays strong
        stage_cfg = cfg.model_copy(
            update={
                "target_weights": stage_weights,
                "enemy_heal_threat_count": cfg.enemy_heal_threat_count if stage_idx >= 2 else 0,
                "enemy_shield_threat_count": cfg.enemy_shield_threat_count if stage_idx >= 2 else 0,
            }
        )
        screen_cfg = _search_proxy_config(stage_cfg)

        best_rec: BuildRecommendation | None = None
        best_item: ItemDefinition | None = None

        core_count = sum(1 for i in chosen if not i.is_boots)
        for item in pool:
            if item.is_boots and (not cfg.include_boots or has_boots):
                continue
            if not item.is_boots and core_count >= cfg.num_core_items:
                continue
            if not _can_add_item(item, used_ids, used_groups, 0, None):
                continue

            rec = _evaluate_loadout(
                [*chosen, item],
                champion=champion,
                kit=kit,
                steps=steps,
                level=lvl,
                runes=runes,
                ranks=skill_ranks,
                target=stage_target,
                sim_options=opts,
                config=screen_cfg,
            )
            if best_rec is None or rec.score > best_rec.score:
                best_rec = rec
                best_item = item

        if best_rec is None or best_item is None:
            break

        if screen_cfg is not stage_cfg:
            best_rec = _evaluate_loadout(
                [*chosen, best_item],
                champion=champion,
                kit=kit,
                steps=steps,
                level=lvl,
                runes=runes,
                ranks=skill_ranks,
                target=stage_target,
                sim_options=opts,
                config=stage_cfg,
            )

        chosen.append(best_item)
        used_ids.add(best_item.id)
        if best_item.exclusive_group:
            used_groups.add(best_item.exclusive_group)
        if best_item.is_boots:
            has_boots = True

        dmg_per_k = (
            (best_rec.simulation.totals.total / best_rec.total_gold_cost) * 1000.0
            if best_rec.total_gold_cost > 0
            else 0.0
        )
        progression_steps.append(
            ProgressionStep(
                stage=stage_idx + 1,
                level=lvl,
                added_item_id=best_item.id,
                added_item_name=best_item.name,
                item_ids=best_rec.item_ids,
                item_names=best_rec.item_names,
                total_gold_cost=best_rec.total_gold_cost,
                total_damage=round(best_rec.simulation.totals.total, 1),
                dps=round(best_rec.simulation.dps, 1),
                damage_per_1000g=round(dmg_per_k, 1),
                physical_ehp=round(best_rec.physical_ehp, 1),
                magical_ehp=round(best_rec.magical_ehp, 1),
            )
        )

    return BuildProgressionResult(steps=progression_steps)


def optimize_yone_build_progression(
    champion: ChampionDefinition,
    kit: YoneKitDefinition,
    item_catalog: Sequence[ItemDefinition],
    steps: Sequence[ComboStep],
    *,
    runes: Sequence[RuneDefinition] = (),
    ranks: YoneSkillRanks | None = None,
    target: TargetProfile | None = None,
    sim_options: SimulationOptions | None = None,
    config: OptimizerConfig | None = None,
    stage_levels: Sequence[int] = (5, 7, 9, 11, 13, 15),
    scale_target_by_level: bool = True,
) -> BuildProgressionResult:
    """Find optimal 1-by-1 Yone buy order progression across game levels."""
    return optimize_champion_build_progression(
        champion=champion,
        kit=kit,
        item_catalog=item_catalog,
        steps=steps,
        runes=runes,
        ranks=ranks,
        target=target,
        sim_options=sim_options,
        config=config,
        stage_levels=stage_levels,
        scale_target_by_level=scale_target_by_level,
    )


def optimize_hwei_build_progression(
    champion: ChampionDefinition,
    kit: HweiKitDefinition,
    item_catalog: Sequence[ItemDefinition],
    steps: Sequence[ComboStep],
    *,
    runes: Sequence[RuneDefinition] = (),
    ranks: HweiSkillRanks | None = None,
    target: TargetProfile | None = None,
    sim_options: SimulationOptions | None = None,
    config: OptimizerConfig | None = None,
    stage_levels: Sequence[int] = (5, 7, 9, 11, 13, 15),
    scale_target_by_level: bool = True,
) -> BuildProgressionResult:
    """Find optimal 1-by-1 Hwei buy order progression across game levels."""
    return optimize_champion_build_progression(
        champion=champion,
        kit=kit,
        item_catalog=item_catalog,
        steps=steps,
        runes=runes,
        ranks=ranks,
        target=target,
        sim_options=sim_options,
        config=config,
        stage_levels=stage_levels,
        scale_target_by_level=scale_target_by_level,
    )
