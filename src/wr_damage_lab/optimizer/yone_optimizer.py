"""Phase 5: Automatic item build & keystone optimizer for Yone in Wild Rift."""

from collections.abc import Callable, Sequence
import math
import time

from wr_damage_lab.profiles.service import default_profile_service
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
    kit_prefers_ap,
)
from wr_damage_lab.engine import (
    calculate_shield_amount,
    calculate_vamp_healing,
    combine_multiplicative_percentages,
    effective_hp,
)
from wr_damage_lab.patching import mechanic_param
from wr_damage_lab.models import (
    AggregatedStats,
    BuildValidationError,
    ChampionDefinition,
    ItemDefinition,
    RuneDefinition,
    RuneSlot,
    aggregate_champion_stats,
    validate_build_items,
    validate_build_runes,
)
from wr_damage_lab.optimizer.attribution import analyze_build_attribution
from wr_damage_lab.optimizer.champion_context import (
    ChampionOptimizationContext,
    build_champion_optimization_context,
    item_axis_alignment,
    score_item_mechanistic_potential,
)
from wr_damage_lab.optimizer.sequence_search import optimize_combat_sequence
from wr_damage_lab.optimizer.models import (
    BuildProgressionResult,
    BuildRecommendation,
    CustomObjectiveWeights,
    OptimizationObjective,
    OptimizationResult,
    OptimizerConfig,
    ParetoPoint,
    ProgressionStep,
    WeightedTarget,
)
from wr_damage_lab.optimizer.pareto import (
    ScoringReference,
    compute_pareto_frontier_points,
    format_full_build_label,
    objective_metric_weights,
    recommendation_build_id,
    rescore_recommendations_normalized,
    score_candidate_with_reference,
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


def kill_progress(result: ComboSimulationResult) -> float:
    """Fastest-kill progress without a cliff (D-027).

    Below a kill: the fraction of the target's HP removed (0..1). With a kill: 1 plus the share of
    the fight still left at the kill (1..2). Both sides meet at 1.0, so a build that falls 20 HP
    short is scored next to one that just kills, not a million points below it.
    """
    hp0 = max(1.0, result.target_initial_hp)
    if result.target_killed and result.time_to_kill is not None:
        window = max(result.duration_seconds, result.time_to_kill, 1e-6)
        return 1.0 + max(0.0, window - result.time_to_kill) / window
    return max(0.0, min(1.0, (hp0 - result.target_remaining_hp) / hp0))


def score_simulation(
    result: ComboSimulationResult,
    objective: OptimizationObjective,
    *,
    custom_weights: CustomObjectiveWeights | None = None,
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
        return kill_progress(result) * 1_000.0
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
    if objective == OptimizationObjective.LETHALITY_BURST:
        return result.totals.total
    if objective == OptimizationObjective.CUSTOM_WEIGHTED:
        w = custom_weights or CustomObjectiveWeights()
        gold_eff = (result.totals.total / result.total_gold_cost) * 1000.0 if result.total_gold_cost > 0 else 0.0
        return (
            result.totals.total * w.damage_weight
            + result.dps * 4.0 * w.dps_weight
            + result.healing_done * 1.5 * w.sustain_weight
            + gold_eff * 6.0 * w.gold_efficiency_weight
        )
    raise ValueError(f"Unsupported objective: {objective}")


UTILITY_WINDOW_SECONDS = 6.0  # fight length used for kit heals/shields when the run is a scripted combo


def kit_utility_output(
    kit: ChampionKit,
    ranks: ChampionSkillRanks,
    agg: AggregatedStats,
    eff_ap: float,
    window_seconds: float,
) -> float:
    """Heals and shields the champion's own kit grants in a fight window (D-026).

    Sums every unconditional heal/shield in the kit's tooltips (``utility``): its amount with the
    build's stats, times the casts that fit in the window (cooldown after ability haste; one for a
    passive), times heal and shield power. Kits without parsed heals/shields give 0.
    """
    if not is_generic_kit(kit):
        return 0.0
    rank_of = {"passive": 1, "q": ranks.q, "w": ranks.w, "e": ranks.e, "r": ranks.r}  # type: ignore[union-attr]
    total = 0.0
    for slot, rank in rank_of.items():
        ability = getattr(kit, slot)
        for u in ability.utility:
            if u.conditional:
                continue
            amount = u.amount(rank, ap=eff_ap, total_ad=agg.total_ad, bonus_ad=agg.bonus_ad,
                              bonus_hp=agg.bonus_health, max_hp=agg.total_health)
            casts = 1.0
            if slot != "passive" and ability.cooldown:
                cd = ability.cooldown[min(rank, len(ability.cooldown)) - 1]
                haste = agg.ability_haste + (agg.ultimate_haste if slot == "r" else 0.0)
                cd_hasted = cd / (1.0 + max(0.0, haste) / 100.0)
                if cd_hasted > 0.0:
                    casts = 1.0 + math.floor(window_seconds / cd_hasted)
            total += max(0.0, amount) * casts
    return total * (1.0 + max(0.0, agg.heal_and_shield_power))


def _compute_support_utility_score(
    agg: AggregatedStats,
    item_ids: set[str],
    eff_ap: float,
    avg_ehp: float,
    kit_utility: float,
) -> float:
    """Enchanter utility: the kit's own heals/shields (kit_utility_output) plus support-item effects."""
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
    # Item effects are still fixed estimates (not yet modelled from item data); see KNOWN_ISSUES.
    return kit_utility + item_utility + 0.05 * avg_ehp


def _candidate_minor_rune_pages(
    prefers_ap: bool,
    style: CombatStyle,
    rune_catalog: Sequence[RuneDefinition],
) -> list[list[RuneDefinition]]:
    """Build legal Wild Rift 3-primary + 1-secondary candidate minor pages covering all rune trees."""
    by_tree: dict[RuneSlot, list[RuneDefinition]] = {}
    for r in rune_catalog:
        if r.slot != RuneSlot.KEYSTONE:
            by_tree.setdefault(r.slot, []).append(r)

    pages: list[list[RuneDefinition]] = []
    seen_keys: set[tuple[str, ...]] = set()
    for p_tree, p_list in by_tree.items():
        if len(p_list) < 3:
            continue
        prim = p_list[:3]
        for s_tree, s_list in by_tree.items():
            if s_tree == p_tree or not s_list:
                continue
            page = [*prim, s_list[0]]
            key = tuple(sorted(r.id for r in page))
            if key not in seen_keys:
                seen_keys.add(key)
                pages.append(page)
    return pages


def _optimize_minor_rune_page_for_build(
    probe_items: Sequence[ItemDefinition],
    *,
    champion: ChampionDefinition,
    kit: ChampionKit,
    steps: Sequence[ComboStep],
    level: int,
    ranks: ChampionSkillRanks,
    target: TargetProfile,
    sim_options: SimulationOptions,
    cfg: OptimizerConfig,
    keystone: RuneDefinition | None,
    baseline_minor: Sequence[RuneDefinition],
    rune_catalog: Sequence[RuneDefinition],
    score_ref: ScoringReference | None = None,
) -> tuple[list[RuneDefinition], int]:
    """Systematically discover the optimal legal 3+1 minor rune page for a build via simulation.

    Phase A probes all individual minor runes across all 5 Wild Rift rune trees.
    Phase B tests the best (3 primary + 1 secondary) tree combination per tree jointly.
    Phase C performs coordinate-ascent swaps to capture multi-rune synergies.
    """
    minor_all = [r for r in rune_catalog if r.slot != RuneSlot.KEYSTONE]
    if not minor_all:
        return list(baseline_minor), 0

    evals = 0
    ks_prefix = [keystone] if keystone else []

    # Phase A: individual marginal contribution of every minor rune
    solo_scores: dict[str, float] = {}
    for r in minor_all:
        evals += 1
        rec = _evaluate_loadout(
            probe_items,
            champion=champion,
            kit=kit,
            steps=steps,
            level=level,
            runes=[*ks_prefix, r],
            ranks=ranks,
            target=target,
            sim_options=sim_options,
            config=cfg,
            keystone=keystone,
            collect_events=False,
            score_ref=score_ref,
        )
        solo_scores[r.id] = rec.score

    by_tree: dict[RuneSlot, list[RuneDefinition]] = {}
    for r in minor_all:
        by_tree.setdefault(r.slot, []).append(r)
    for slot_runes in by_tree.values():
        slot_runes.sort(key=lambda r: solo_scores.get(r.id, -1e18), reverse=True)

    def _is_valid_3_plus_1(page: Sequence[RuneDefinition]) -> bool:
        if len(page) != 4:
            return False
        counts: dict[RuneSlot, int] = {}
        for rune in page:
            if rune.slot == RuneSlot.KEYSTONE:
                return False
            counts[rune.slot] = counts.get(rune.slot, 0) + 1
        if sorted(counts.values(), reverse=True) != [3, 1]:
            return False
        try:
            validate_build_runes(page)
            return True
        except BuildValidationError:
            return False

    # Phase B: construct legal 3+1 champion-ranked pages from EVERY tree with >=3 runes
    candidate_pages: list[list[RuneDefinition]] = []
    seen_keys: set[tuple[str, ...]] = set()
    if _is_valid_3_plus_1(baseline_minor):
        bkey = tuple(sorted(r.id for r in baseline_minor))
        seen_keys.add(bkey)
        candidate_pages.append(list(baseline_minor))
    for p_tree, p_runes in by_tree.items():
        if len(p_runes) < 3:
            continue
        prim_3 = p_runes[:3]
        other_best = sorted(
            (r for r in minor_all if r.slot != p_tree),
            key=lambda r: solo_scores.get(r.id, -1e18),
            reverse=True,
        )
        for sec_cand in other_best[:3]:
            page = [*prim_3, sec_cand]
            key = tuple(sorted(r.id for r in page))
            if key not in seen_keys and _is_valid_3_plus_1(page):
                seen_keys.add(key)
                candidate_pages.append(page)

    best_score = -1e18
    best_page: list[RuneDefinition] = list(candidate_pages[0]) if candidate_pages else list(baseline_minor)
    for page in candidate_pages:
        evals += 1
        rec = _evaluate_loadout(
            probe_items,
            champion=champion,
            kit=kit,
            steps=steps,
            level=level,
            runes=[*ks_prefix, *page],
            ranks=ranks,
            target=target,
            sim_options=sim_options,
            config=cfg,
            keystone=keystone,
            collect_events=False,
        )
        if rec.score > best_score:
            best_score = rec.score
            best_page = list(page)

    # Phase C: 1-pass coordinate-ascent legal slot refinement around the winning 3+1 page
    if _is_valid_3_plus_1(best_page):
        counts: dict[RuneSlot, int] = {}
        for r in best_page:
            counts[r.slot] = counts.get(r.slot, 0) + 1
        prim_tree = max(counts, key=lambda sl: counts[sl]) if counts else None
        if prim_tree is not None:
            current = list(best_page)
            tested_keys = {tuple(sorted(r.id for r in current))}
            for idx, cur_rune in enumerate(list(current)):
                current_ids = {r.id for r in current}
                pool = (
                    by_tree.get(prim_tree, [])[:6]
                    if cur_rune.slot == prim_tree
                    else sorted(
                        (r for r in minor_all if r.slot != prim_tree),
                        key=lambda r: solo_scores.get(r.id, -1e18),
                        reverse=True,
                    )[:6]
                )
                for alt in pool:
                    if alt.id in current_ids:
                        continue
                    trial = [*current[:idx], alt, *current[idx + 1 :]]
                    if not _is_valid_3_plus_1(trial):
                        continue
                    tkey = tuple(sorted(r.id for r in trial))
                    if tkey in tested_keys:
                        continue
                    tested_keys.add(tkey)
                    evals += 1
                    rec = _evaluate_loadout(
                        probe_items,
                        champion=champion,
                        kit=kit,
                        steps=steps,
                        level=level,
                        runes=[*ks_prefix, *trial],
                        ranks=ranks,
                        target=target,
                        sim_options=sim_options,
                        config=cfg,
                        keystone=keystone,
                        collect_events=False,
                        score_ref=score_ref,
                    )
                    if rec.score > best_score:
                        best_score = rec.score
                        current = trial
            best_page = current

    return best_page, evals


def compute_build_ehp(
    agg: AggregatedStats,
    item_ids: set[str],
    level: int,
    *,
    sim: ComboSimulationResult | None = None,
    rune_ids: set[str] | None = None,
) -> tuple[float, float]:
    """Estimate Physical and Magical Effective HP including shields, sustain, Resolve runes, Cauterize & boots."""
    r_ids = rune_ids or set()
    hp_pool = agg.total_health
    phys_shield = 0.0
    mag_shield = 0.0

    if "immortal_shieldbow" in item_ids:
        lo, hi = mechanic_param("immortal_shieldbow", "lifeline_shield_melee")  # Yone is melee
        shieldbow = lo + ((hi - lo) / 14.0) * (level - 1)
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

    if "nullifying_orb" in r_ids:
        orb_shield = 60.0 + (120.0 / 14.0) * (level - 1)
        phys_shield += orb_shield
        mag_shield += orb_shield
    if "bone_plating" in r_ids:
        bp_block = 4.0 * (30.0 + (30.0 / 14.0) * (level - 1))
        phys_shield += bp_block
        mag_shield += bp_block
    if "guardian" in r_ids and (sim is None or sim.shielding_done <= 0.0):
        guard_shield = 70.0 + (90.0 / 14.0) * (level - 1) + 0.25 * agg.ability_power + 0.12 * max(0.0, agg.bonus_health)
        phys_shield += guard_shield
        mag_shield += guard_shield
    if "courage_of_the_colossus" in r_ids and (sim is None or sim.shielding_done <= 0.0):
        col_shield = 25.0 + (20.0 / 14.0) * (level - 1) + 0.01 * hp_pool
        phys_shield += col_shield
        mag_shield += col_shield

    sustain_heal = 0.0
    if sim is not None:
        conqueror_omnivamp = (
            (0.05 if agg.champion_id == "hwei" else 0.08)
            if "conqueror" in r_ids
            else 0.0
        )
        riftmaker_omnivamp = (0.06 if agg.champion_id == "hwei" else 0.10) if "riftmaker" in item_ids else 0.0
        total_omnivamp = agg.omnivamp + conqueror_omnivamp + riftmaker_omnivamp
        vamp_heal = calculate_vamp_healing(
            physical_damage=sim.totals.physical,
            magical_damage=sim.totals.magical,
            true_damage=sim.totals.true,
            lifesteal=agg.lifesteal,
            omnivamp=total_omnivamp,
            heal_power=agg.heal_and_shield_power,
            is_basic_attack=True,
        )
        raw_heal = max(vamp_heal, sim.healing_done)
        if "second_wind" in r_ids:
            raw_heal += 0.05 * hp_pool
        if "perseverance" in r_ids:
            raw_heal += 0.04 * hp_pool
        sustain_heal = min(0.60 * hp_pool, raw_heal)
        phys_shield += sim.shielding_done
        mag_shield += sim.shielding_done
    else:
        if "second_wind" in r_ids:
            sustain_heal += 0.05 * hp_pool
        if "perseverance" in r_ids:
            sustain_heal += 0.04 * hp_pool

    phys_shield = calculate_shield_amount(phys_shield, shield_power=agg.heal_and_shield_power)
    mag_shield = calculate_shield_amount(mag_shield, shield_power=agg.heal_and_shield_power)

    eff_armor = agg.total_armor
    eff_mr = agg.total_magic_resist
    if "unshakeable" in r_ids:
        eff_armor *= 1.08
        eff_mr *= 1.08
    if "perseverance" in r_ids:
        res_bonus = 15.0 + (10.0 / 14.0) * (level - 1)
        eff_armor += res_bonus
        eff_mr += res_bonus
    if "ice_overlord" in r_ids:
        ice_res = 35.0 + 0.35 * max(0.0, agg.bonus_armor + agg.bonus_magic_resist)
        eff_armor += ice_res
        eff_mr += ice_res

    phys_ehp = effective_hp(hp_pool + phys_shield + sustain_heal, eff_armor)
    mag_ehp = effective_hp(hp_pool + mag_shield + sustain_heal, eff_mr)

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
    """One simulation, or for a timed fight with ``fight_length_spread`` the average of three lengths (D-027).

    A fixed fight length counts a cast at 5.97 s fully and one at 6.01 s not at all. Averaging the
    damage *rate* over T - spread, T and T + spread removes most of that edge effect. The returned
    result is the T run with its damage totals and DPS rescaled to the averaged rate.
    """
    kw = dict(level=level, loadout=loadout, runes=runes, ranks=ranks, target=target, sim_options=sim_options)
    spread = config.fight_length_spread
    T = config.fight_duration_seconds
    main = _run_simulation_once(champion, kit, steps, config=config, collect_events=collect_events, **kw)
    if T is None or spread <= 0.0 or T - spread <= 0.0:
        return main
    rates = [main.totals.total / T]
    for w in (T - spread, T + spread):
        other = _run_simulation_once(champion, kit, steps, config=config.model_copy(update={"fight_duration_seconds": w}), **kw)
        rates.append(other.totals.total / w)
    if main.totals.total <= 0.0:
        return main
    f = (sum(rates) / len(rates)) * T / main.totals.total
    t = main.totals
    totals = t.model_copy(update={"physical": t.physical * f, "magical": t.magical * f, "true": t.true * f, "total": t.total * f})
    return main.model_copy(update={"totals": totals, "dps": main.dps * f})


def _run_simulation_once(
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
    score_ref: ScoringReference | None = None,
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
        weighted_net_hp_removed = 0.0
        all_killed = True
        has_enemy_sustain_or_shield = any(
            (wt.target.enemy_heal_per_sec > 0.0 or wt.target.enemy_shield_amount > 0.0)
            for wt in config.target_weights
        )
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
            weighted_score += w_norm * score_simulation(
                sim_t, config.objective, custom_weights=config.custom_weights
            )
            weighted_phys += w_norm * sim_t.totals.physical
            weighted_mag += w_norm * sim_t.totals.magical
            weighted_true += w_norm * sim_t.totals.true
            weighted_dmg += w_norm * sim_t.totals.total
            weighted_dps += w_norm * sim_t.dps
            weighted_net_hp_removed += w_norm * max(0.0, sim_t.target_initial_hp - sim_t.target_remaining_hp)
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
        net_hp_removed = weighted_net_hp_removed
    else:
        has_enemy_sustain_or_shield = target.enemy_heal_per_sec > 0.0 or target.enemy_shield_amount > 0.0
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
        base_score = score_simulation(
            sim, config.objective, custom_weights=config.custom_weights
        )
        net_hp_removed = max(0.0, sim.target_initial_hp - sim.target_remaining_hp)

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
    # D-027: with an enemy that fights back, a build only contributes while it is alive.
    alive_fraction: float | None = None
    kit_util = kit_utility_output(kit, ranks, agg, eff_ap, config.fight_duration_seconds or UTILITY_WINDOW_SECONDS)
    support_util = _compute_support_utility_score(agg, item_ids, eff_ap, avg_ehp, kit_util)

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
        window = config.fight_duration_seconds or sim.duration_seconds
        if window > 0.0:
            alive_fraction = min(1.0, survive_time_s / window)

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
    elif config.objective == OptimizationObjective.LETHALITY_BURST:
        pct_apen = combine_multiplicative_percentages(agg.pct_armor_pen)
        goal_bonus += agg.flat_armor_pen * 35.0 + pct_apen * 550.0 + min(1.0, eff_crit) * 280.0
    elif config.objective == OptimizationObjective.CUSTOM_WEIGHTED:
        w = config.custom_weights or CustomObjectiveWeights()
        pct_apen = combine_multiplicative_percentages(agg.pct_armor_pen)
        pct_mpen = combine_multiplicative_percentages(agg.pct_magic_pen)
        goal_bonus += (
            0.28 * capped_ehp * w.ehp_weight
            + (agg.lifesteal * 2600.0 + agg.omnivamp * 3000.0) * w.sustain_weight
            + agg.ability_haste * 22.0 * w.haste_weight
            + min(1.0, eff_crit) * 1800.0 * w.crit_weight
            + (agg.flat_armor_pen * 35.0 + agg.flat_magic_pen * 35.0 + max(pct_apen, pct_mpen) * 1400.0)
            * w.penetration_weight
        )

    if has_enemy_sustain_or_shield and len(loadout) >= 1:
        goal_bonus += 0.55 * net_hp_removed + (220.0 if sim.target_killed else 0.0)

    pct_apen_val = combine_multiplicative_percentages(agg.pct_armor_pen)
    pct_mpen_val = combine_multiplicative_percentages(agg.pct_magic_pen)
    sustain_metric = sim.healing_done + sim.shielding_done + agg.lifesteal * 2600.0 + agg.omnivamp * 3000.0
    pen_metric = (agg.flat_armor_pen + agg.flat_magic_pen) / 50.0 + max(pct_apen_val, pct_mpen_val)
    counter_bonus = enemy_counter_bonus_score(item_ids, config) if len(loadout) >= 2 else 0.0

    # Only add raw survivability directly when NOT using normalized multi-objective weighting.
    multi_weights = objective_metric_weights(config)
    final_score = (
        base_score + goal_bonus + counter_bonus
        if multi_weights is not None
        else base_score + goal_bonus + config.survivability_weight * threat_ehp + counter_bonus
    )
    if alive_fraction is not None:
        final_score *= alive_fraction
    resolved_keystone = keystone or next((r for r in runes if r.slot == RuneSlot.KEYSTONE), None)
    minor_runes_used = [r for r in runes if r.slot != RuneSlot.KEYSTONE]
    enchant_item = next((i for i in loadout if i.is_enchantment), None)

    rec = BuildRecommendation(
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
        pct_magic_pen=pct_mpen_val,
        q_cooldown=q_cd,
        physical_ehp=phys_ehp,
        magical_ehp=mag_ehp,
        average_ehp=avg_ehp,
        threat_ehp=threat_ehp,
        sustain_score=round(sustain_metric, 3),
        penetration_score=round(pen_metric, 4),
        counter_bonus=round(counter_bonus, 3),
        support_utility_score=round(support_util, 1),
        duel_win_margin_seconds=duel_margin,
        alive_fraction=alive_fraction,
        simulation=sim,
    )
    if multi_weights is not None:
        eff_ref = score_ref or ScoringReference(
            base_total_damage=max(300.0, sim.totals.total * 0.40),
            base_dps=max(60.0, sim.dps * 0.40),
            base_gold_efficiency=250.0,
            base_ehp=max(2000.0, (champion.base_stats.level_1.health + (level - 1) * 120.0) * 1.6),
            base_support_utility=max(320.0, support_util * 0.6),
        )
        ref_score = score_candidate_with_reference(rec, config, eff_ref)
        if ref_score is not None:
            if alive_fraction is not None:
                ref_score *= alive_fraction
            return rec.model_copy(update={"score": ref_score})
    return rec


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
    if rec.ability_haste + 1e-9 < config.min_ability_haste:
        return False
    return True


def _item_raw_crit(item: ItemDefinition, assume_stacked: bool) -> float:
    crit = item.stats.crit_chance
    if assume_stacked and item.id == "yun_tal_wildarrows":
        crit += 0.25
    return crit


def _kit_is_ap_primary(kit: ChampionKit) -> bool:
    return default_profile_service().prefers_ap(kit)


def _select_synergy_beam(
    candidates: Sequence[BuildRecommendation],
    catalog_map: dict[str, ItemDefinition],
    beam_width: int,
    assume_stacked: bool,
    champ_ctx: ChampionOptimizationContext | None = None,
    has_ehp_tradeoff: bool = False,
) -> list[list[ItemDefinition]]:
    """Keep diverse champion-sensitivity-aligned builds and top Overall simulated seeds."""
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

    if has_ehp_tradeoff and candidates and beam_width >= 3:
        # Preserve extreme high-DPS/damage and high-EHP anchors so trade-off frontiers remain explored.
        _try_add(max(candidates, key=lambda r: (r.simulation.dps, r.simulation.totals.total)))
        _try_add(max(candidates, key=lambda r: r.average_ehp))

    if champ_ctx is not None:
        active_axes = [ax for ax, sens in champ_ctx.top_axes if sens >= 0.12][:3]
        axis_buckets: list[list[BuildRecommendation]] = []
        for ax in active_axes:
            aligned = [
                rec
                for rec in candidates
                if sum(
                    item_axis_alignment(catalog_map[iid], champ_ctx, assume_stacked=assume_stacked).get(ax, 0.0)
                    for iid in rec.item_ids
                )
                > 0.15
            ]
            if aligned:
                axis_buckets.append(aligned)

        max_bucket_len = max((len(b) for b in axis_buckets), default=0)
        for idx in range(max_bucket_len):
            if len(selected) >= beam_width:
                break
            for bucket in axis_buckets:
                if len(selected) >= beam_width:
                    break
                if idx < len(bucket):
                    _try_add(bucket[idx])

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
    champ_ctx: ChampionOptimizationContext | None = None,
    score_ref: ScoringReference | None = None,
) -> tuple[list[ItemDefinition], list[ItemDefinition], int, ChampionOptimizationContext]:
    """Pre-rank large item pools via solo combat sims + champion-mechanistic synergy potential."""
    evals = 0
    if champ_ctx is None:
        def _probe_fn(probe_items: Sequence[ItemDefinition]) -> tuple[float, float, float, float]:
            nonlocal evals
            evals += 1
            rec = _evaluate_loadout(
                probe_items,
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
                score_ref=score_ref,
            )
            t = rec.simulation.totals
            return rec.score, t.physical, t.magical, t.true

        champ_ctx = build_champion_optimization_context(
            champion=champion,
            kit=kit,
            fixed_items=fixed_items,
            target=target,
            probe_eval_fn=_probe_fn,
        )

    has_fixed_boots = any(i.is_boots for i in fixed_items)
    fixed_groups = {i.exclusive_group for i in fixed_items if i.exclusive_group}
    eligible_core = [
        i for i in core_pool if not (i.exclusive_group and i.exclusive_group in fixed_groups)
    ]
    weights = objective_metric_weights(cfg)
    has_ehp_tradeoff = weights is not None and ("threat_ehp" in weights or "capped_ehp" in weights)

    if has_fixed_boots or not cfg.include_boots:
        short_boots: list[ItemDefinition] = []
    elif len(boots_pool) > max_boots:
        boot_recs: list[tuple[float, float, float, ItemDefinition]] = []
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
                score_ref=score_ref,
            )
            boot_recs.append((rec.score, rec.simulation.dps, rec.average_ehp, b))
        boot_recs.sort(key=lambda pair: pair[0], reverse=True)
        short_boots = [b for _, _, _, b in boot_recs[:max_boots]]
        if has_ehp_tradeoff and max_boots >= 2:
            # Ensure both top DPS boots and top EHP boots remain represented when blending weights.
            best_dps_boot = max(boot_recs, key=lambda pair: pair[1])[3]
            best_ehp_boot = max(boot_recs, key=lambda pair: pair[2])[3]
            for extra_b in (best_dps_boot, best_ehp_boot):
                if extra_b not in short_boots:
                    short_boots[-1] = extra_b
    else:
        short_boots = list(boots_pool)

    if len(eligible_core) <= max_core:
        return short_boots, eligible_core, evals, champ_ctx

    core_recs: list[tuple[float, BuildRecommendation, ItemDefinition]] = []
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
            score_ref=score_ref,
        )
        core_recs.append((rec.score, rec, item))
    core_recs.sort(key=lambda pair: pair[0], reverse=True)

    selected: list[ItemDefinition] = []
    seen: set[str] = set()
    direct_quota = min(12, max(4, max_core // 2))
    for _, _, item in core_recs[:direct_quota]:
        seen.add(item.id)
        selected.append(item)

    if has_ehp_tradeoff:
        by_dps = sorted(core_recs, key=lambda p: (p[1].simulation.dps, p[1].simulation.totals.total), reverse=True)
        by_ehp = sorted(core_recs, key=lambda p: p[1].average_ehp, reverse=True)
        for _, _, item in by_dps[:3] + by_ehp[:2]:
            if len(selected) >= max_core:
                break
            if item.id not in seen:
                seen.add(item.id)
                selected.append(item)

    # 2-item synergy lookahead: test top mechanistic multiplier candidates paired with the #1 anchor
    # item so items needing a companion (Deathcap, IE, Twinguard, Muramana, Navori) aren't pruned early.
    pair_gains: dict[str, float] = {}
    if core_recs:
        anchor = core_recs[0][2]
        synergy_cands = sorted(
            core_recs,
            key=lambda pair: (
                score_item_mechanistic_potential(
                    pair[2], champ_ctx, assume_stacked=sim_options.assume_stacked_items
                ),
                pair[0],
            ),
            reverse=True,
        )
        for solo_sc, _, cand in synergy_cands[:8]:
            if cand.id == anchor.id:
                continue
            if anchor.exclusive_group and cand.exclusive_group == anchor.exclusive_group:
                continue
            evals += 1
            pair_rec = _evaluate_loadout(
                [*fixed_items, anchor, cand],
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
                score_ref=score_ref,
            )
            pair_gains[cand.id] = max(solo_sc, pair_rec.score - core_recs[0][0])

    # Fill remaining shortlist slots by 2-item lookahead + champion-mechanistic synergy potential.
    synergy_ranked = sorted(
        core_recs,
        key=lambda pair: (
            pair_gains.get(pair[2].id, -1e18),
            score_item_mechanistic_potential(
                pair[2], champ_ctx, assume_stacked=sim_options.assume_stacked_items
            ),
            pair[0],
        ),
        reverse=True,
    )
    for _, _, item in synergy_ranked:
        if len(selected) >= max_core:
            break
        if item.id not in seen:
            seen.add(item.id)
            selected.append(item)

    for _, _, item in core_recs:
        if len(selected) >= max_core:
            break
        if item.id not in seen:
            seen.add(item.id)
            selected.append(item)

    return short_boots, selected, evals, champ_ctx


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
                enemy_heal_per_sec=sum(g.target.enemy_heal_per_sec * g.weight for g in group) / tot_w,
                enemy_shield_amount=sum(g.target.enemy_shield_amount * g.weight for g in group) / tot_w,
                enemy_shield_cooldown=sum(g.target.enemy_shield_cooldown * g.weight for g in group) / tot_w,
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
    progress_callback: Callable[[int, int, str], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
    champ_ctx: ChampionOptimizationContext | None = None,
    score_ref: ScoringReference | None = None,
) -> tuple[list[BuildRecommendation], int, str | None, bool]:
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
    was_cancelled = False
    eval_cache: dict[tuple[str, ...], BuildRecommendation] = {}
    search_cfg = _search_proxy_config(cfg) if cfg.beam_width is not None else cfg
    use_proxy = search_cfg is not cfg
    keystone = next((r for r in runes if r.slot == RuneSlot.KEYSTONE), None)
    eff_weights = objective_metric_weights(cfg)
    has_ehp_tradeoff = eff_weights is not None and ("threat_ehp" in eff_weights or "capped_ehp" in eff_weights)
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
            score_ref=score_ref,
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
            eff_boots, eff_core, sl_evals, champ_ctx = _shortlist_beam_pools(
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
                champ_ctx=champ_ctx,
                score_ref=score_ref,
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
        total_loadouts = max(1, len(loadouts))
        for idx, loadout in enumerate(loadouts, start=1):
            if cancel_check is not None and cancel_check():
                was_cancelled = True
                break
            rec = _cached_eval(loadout)
            if _passes_final_constraints(rec, cfg):
                recommendations.append(rec)
            if progress_callback is not None and (idx == 1 or idx == total_loadouts or idx % 64 == 0):
                progress_callback(idx, total_loadouts, f"Exhaustive search ({idx}/{total_loadouts})")
        if use_proxy and recommendations and not was_cancelled:
            recommendations.sort(key=lambda r: r.score, reverse=True)
            exact_top: list[BuildRecommendation] = []
            for rec in recommendations[: min(len(recommendations), max(12, cfg.top_k * 3))]:
                trial = [catalog_map[iid] for iid in rec.item_ids]
                exact_rec = _cached_eval(trial, active_cfg=cfg)
                if _passes_final_constraints(exact_rec, cfg):
                    exact_top.append(exact_rec)
            if exact_top:
                recommendations = exact_top
        return recommendations, evaluated, narrowed_msg, was_cancelled

    # Staged beam search with solo-item shortlisting on large pools + crit-feasibility pruning
    fixed_boots = [item for item in fixed_items if item.is_boots]
    fixed_core = [item for item in fixed_items if not item.is_boots and not item.is_enchantment]
    if len(fixed_core) > cfg.num_core_items:
        raise BuildValidationError(
            f"Fixed non-boots items ({len(fixed_core)}) exceed num_core_items ({cfg.num_core_items})."
        )
    if not cfg.include_boots and fixed_boots:
        raise BuildValidationError("Fixed items include boots while include_boots=False.")

    beam_boots, beam_core, shortlist_evals, champ_ctx = _shortlist_beam_pools(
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
        champ_ctx=champ_ctx,
        score_ref=score_ref,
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

    total_stages = max(1, remaining_core + (cfg.local_search_iterations if cfg.refine_by_1_swap else 0))
    for stage in range(remaining_core):
        if cancel_check is not None and cancel_check():
            was_cancelled = True
            break
        if progress_callback is not None:
            progress_callback(stage + 1, total_stages, f"Beam stage {stage + 1}/{remaining_core}")
        slots_after_this = remaining_core - (stage + 1)
        max_future_crit = sum(sorted_crit_desc[:slots_after_this])
        seen_keys: set[tuple[str, ...]] = set()
        next_candidates: list[BuildRecommendation] = []
        for partial in beam:
            if cancel_check is not None and cancel_check():
                was_cancelled = True
                break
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
        beam = _select_synergy_beam(
            next_candidates,
            catalog_map,
            cfg.beam_width,
            sim_options.assume_stacked_items,
            champ_ctx=champ_ctx,
            has_ehp_tradeoff=has_ehp_tradeoff,
        )
        if next_candidates and (stage == remaining_core - 1 or was_cancelled):
            final_stage_recs = next_candidates
        if not beam or was_cancelled:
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

    # Iterative multi-pass 1-swap local refinement searches the FULL catalog pools around top seeds
    if cfg.refine_by_1_swap and recommendations and not was_cancelled:
        seen_full = {tuple(sorted(r.item_ids)) for r in recommendations}
        fixed_set = set(cfg.fixed_item_ids)
        for it_pass in range(max(1, cfg.local_search_iterations)):
            if cancel_check is not None and cancel_check():
                was_cancelled = True
                break
            if progress_callback is not None:
                progress_callback(
                    min(total_stages, remaining_core + it_pass + 1),
                    total_stages,
                    f"1-swap local refinement (pass {it_pass + 1})",
                )
            recommendations.sort(key=lambda r: r.score, reverse=True)
            best_before = recommendations[0].score
            seeds = list(recommendations[: min(5, len(recommendations))])
            improved_any = False
            for seed in seeds:
                if cancel_check is not None and cancel_check():
                    was_cancelled = True
                    break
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
                            if rec.score > best_before:
                                improved_any = True
                if was_cancelled:
                    break
            if not improved_any or was_cancelled:
                break

    # Bounded 2-swap local refinement around top build to capture 2-item multiplicative breakpoints
    if cfg.refine_by_2_swap and recommendations and not was_cancelled:
        recommendations.sort(key=lambda r: r.score, reverse=True)
        top_seed = recommendations[0]
        top_items = [catalog_map[iid] for iid in top_seed.item_ids]
        fixed_set = set(cfg.fixed_item_ids)
        top_ids = {it.id for it in top_items}
        mutable_indices = [
            idx for idx, it in enumerate(top_items) if it.id not in fixed_set and not it.is_boots
        ]
        pair_pool = [it for it in beam_core if it.id not in top_ids][:5]
        if len(mutable_indices) >= 2 and len(pair_pool) >= 2:
            seen_2 = {tuple(sorted(r.item_ids)) for r in recommendations}
            best_2_score = top_seed.score
            for pos_a in range(len(mutable_indices)):
                idx_a = mutable_indices[pos_a]
                for pos_b in range(pos_a + 1, len(mutable_indices)):
                    idx_b = mutable_indices[pos_b]
                    base_others = [
                        it for k, it in enumerate(top_items) if k != idx_a and k != idx_b
                    ]
                    base_ids = {i.id for i in base_others}
                    base_groups = {i.exclusive_group for i in base_others if i.exclusive_group}
                    base_gold = sum(i.cost for i in base_others)
                    for ca_i, cand_a in enumerate(pair_pool):
                        if not _can_add_item(cand_a, base_ids, base_groups, base_gold, cfg.max_gold):
                            continue
                        next_ids = base_ids | {cand_a.id}
                        next_groups = base_groups | ({cand_a.exclusive_group} if cand_a.exclusive_group else set())
                        next_gold = base_gold + cand_a.cost
                        for cand_b in pair_pool[ca_i + 1 :]:
                            if not _can_add_item(cand_b, next_ids, next_groups, next_gold, cfg.max_gold):
                                continue
                            trial = [*base_others, cand_a, cand_b]
                            key = tuple(sorted(i.id for i in trial))
                            if key in seen_2:
                                continue
                            seen_2.add(key)
                            raw_crit = sum(_item_raw_crit(i, sim_options.assume_stacked_items) for i in trial)
                            if min(1.0, raw_crit * crit_mult) + 1e-9 < cfg.min_effective_crit_chance:
                                continue
                            rec = _cached_eval(trial)
                            if _passes_final_constraints(rec, cfg):
                                recommendations.append(rec)
                                if rec.score > best_2_score:
                                    best_2_score = rec.score

    # Re-evaluate top proxy candidates against ALL exact enemy targets when a proxy was used during beam search
    if use_proxy and recommendations and not was_cancelled:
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

    return recommendations, evaluated, None, was_cancelled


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
    progress_callback: Callable[[int, int, str], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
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

    all_recs: list[BuildRecommendation] = []
    total_evaluated = 0
    narrowed_note: str | None = None
    was_cancelled = False
    catalog_map_probe = {item.id: item for item in item_catalog}
    probe_fixed = [catalog_map_probe[fid] for fid in cfg.fixed_item_ids if fid in catalog_map_probe]
    probe_cfg = _search_proxy_config(cfg) if cfg.beam_width is not None else cfg
    probe_runes = list(runes)
    probe_ks = next((r for r in probe_runes if r.slot == RuneSlot.KEYSTONE), None)
    probe_evals = 0

    baseline_rec = _evaluate_loadout(
        probe_fixed,
        champion=champion,
        kit=kit,
        steps=steps,
        level=level,
        runes=probe_runes,
        ranks=skill_ranks,
        target=target_profile,
        sim_options=opts,
        config=probe_cfg,
        keystone=probe_ks,
        collect_events=False,
    )
    total_evaluated += 1
    b_gold = max(1, baseline_rec.total_gold_cost)
    score_ref = ScoringReference(
        base_total_damage=max(200.0, baseline_rec.simulation.totals.total),
        base_dps=max(40.0, baseline_rec.simulation.dps),
        base_gold_efficiency=max(50.0, (baseline_rec.simulation.totals.total / b_gold) * 1000.0),
        base_ehp=max(1200.0, baseline_rec.threat_ehp or baseline_rec.average_ehp),
        base_support_utility=max(320.0, baseline_rec.support_utility_score),
    )

    def _top_probe_fn(probe_items: Sequence[ItemDefinition]) -> tuple[float, float, float, float]:
        nonlocal probe_evals
        probe_evals += 1
        rec = _evaluate_loadout(
            probe_items,
            champion=champion,
            kit=kit,
            steps=steps,
            level=level,
            runes=probe_runes,
            ranks=skill_ranks,
            target=target_profile,
            sim_options=opts,
            config=probe_cfg,
            keystone=probe_ks,
            collect_events=False,
            score_ref=score_ref,
        )
        t = rec.simulation.totals
        return rec.score, t.physical, t.magical, t.true

    champ_ctx = build_champion_optimization_context(
        champion=champion,
        kit=kit,
        fixed_items=probe_fixed,
        target=target_profile,
        probe_eval_fn=_top_probe_fn,
    )
    total_evaluated += probe_evals

    rune_pages: list[list[RuneDefinition]]
    if cfg.optimize_keystones:
        minor_runes = [r for r in runes if r.slot != RuneSlot.KEYSTONE]
        all_keystones = [
            r for r in (rune_catalog or runes) if r.slot == RuneSlot.KEYSTONE
        ]
        if cfg.candidate_keystone_ids is not None:
            allowed_ks = set(cfg.candidate_keystone_ids)
            all_keystones = [k for k in all_keystones if k.id in allowed_ks]
        elif len(all_keystones) > 5:
            # Unrestricted multi-seed champion-dependent keystone tournament:
            # test EVERY keystone across up to 3 distinct 2-item archetype cores
            # (top context-aligned, burst/penetration, and sustained/AS/bruiser) so
            # hybrid or build-defining keystones are never pruned by a single narrow seed.
            excl = set(cfg.excluded_item_ids) | {i.id for i in probe_fixed}
            allowed_cands = set(cfg.candidate_item_ids) if cfg.candidate_item_ids is not None else None
            seed_pool = [
                it
                for it in item_catalog
                if not it.is_boots
                and not it.is_enchantment
                and it.id not in excl
                and (allowed_cands is None or it.id in allowed_cands)
            ]

            def _pick_2_item_seed(ranked_items: Sequence[ItemDefinition]) -> list[ItemDefinition]:
                seed = list(probe_fixed)
                used_groups = {i.exclusive_group for i in seed if i.exclusive_group}
                for cand in ranked_items:
                    if len(seed) >= len(probe_fixed) + 2:
                        break
                    if cand.exclusive_group and cand.exclusive_group in used_groups:
                        continue
                    seed.append(cand)
                    if cand.exclusive_group:
                        used_groups.add(cand.exclusive_group)
                return seed

            ctx_ranked = sorted(
                seed_pool,
                key=lambda it: score_item_mechanistic_potential(
                    it, champ_ctx, assume_stacked=opts.assume_stacked_items
                ),
                reverse=True,
            )
            burst_ranked = sorted(
                seed_pool,
                key=lambda it: (
                    (it.stats.attack_damage * max(0.25, champ_ctx.ad_sensitivity))
                    + (it.stats.ability_power * 0.65 * max(0.25, champ_ctx.ap_sensitivity))
                    + (it.stats.flat_armor_pen + it.stats.flat_magic_pen) * 3.5
                    + it.stats.crit_chance * 140.0
                ),
                reverse=True,
            )
            sustain_ranked = sorted(
                seed_pool,
                key=lambda it: (
                    it.stats.attack_speed * 220.0 * max(0.25, champ_ctx.attack_speed_sensitivity + 0.15)
                    + (it.stats.lifesteal + it.stats.omnivamp) * 400.0
                    + (it.stats.health * 0.08 + it.stats.armor * 1.2 + it.stats.magic_resist * 1.2)
                    * max(0.25, champ_ctx.durability_sensitivity + 0.15)
                ),
                reverse=True,
            )
            seed_sets: list[list[ItemDefinition]] = []
            seen_seed_keys: set[tuple[str, ...]] = set()
            for ranked_list in (ctx_ranked, burst_ranked, sustain_ranked):
                s = _pick_2_item_seed(ranked_list)
                skey = tuple(sorted(i.id for i in s))
                if skey not in seen_seed_keys:
                    seen_seed_keys.add(skey)
                    seed_sets.append(s)

            ks_scores: list[tuple[float, RuneDefinition]] = []
            for ks_cand in all_keystones:
                best_ks_score = -1e18
                for seed_items in seed_sets:
                    total_evaluated += 1
                    probe = _evaluate_loadout(
                        seed_items,
                        champion=champion,
                        kit=kit,
                        steps=steps,
                        level=level,
                        runes=[ks_cand, *minor_runes],
                        ranks=skill_ranks,
                        target=target_profile,
                        sim_options=opts,
                        config=probe_cfg,
                        keystone=ks_cand,
                        collect_events=False,
                        score_ref=score_ref,
                    )
                    if probe.score > best_ks_score:
                        best_ks_score = probe.score
                ks_scores.append((best_ks_score, ks_cand))
            ks_scores.sort(key=lambda pair: pair[0], reverse=True)
            all_keystones = [k for _, k in ks_scores[:5]]
        rune_pages = [[ks, *minor_runes] for ks in all_keystones] if all_keystones else [list(runes)]
    else:
        rune_pages = [list(runes)]

    per_page_budget = (
        max(600, min(12000, cfg.max_exhaustive_evaluations // max(1, len(rune_pages))))
        if (cfg.beam_width is None and cfg.exhaustive_auto_narrow)
        else None
    )
    total_pages = max(1, len(rune_pages))
    for page_idx, page in enumerate(rune_pages):
        if cancel_check is not None and cancel_check():
            was_cancelled = True
            break

        def _page_progress(step_done: int, step_total: int, label: str, *, _idx: int = page_idx) -> None:
            if progress_callback is None:
                return
            overall_done = _idx * 100 + int((step_done / max(1, step_total)) * 100)
            prefix = f"[Keystone {_idx + 1}/{total_pages}] " if total_pages > 1 else ""
            progress_callback(min(overall_done, total_pages * 100), total_pages * 100, f"{prefix}{label}")

        recs, count, page_note, page_cancelled = _optimize_single_rune_page(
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
            progress_callback=_page_progress if progress_callback is not None else None,
            cancel_check=cancel_check,
            champ_ctx=champ_ctx,
            score_ref=score_ref,
        )
        all_recs.extend(recs)
        total_evaluated += count
        if page_note and narrowed_note is None:
            narrowed_note = page_note
        if page_cancelled:
            was_cancelled = True
            break

    # Deduplicate raw candidates and re-score with exact cohort min-max normalization
    # before selecting top contenders for hydration, ensuring zero scale bias.
    dedup_by_id: dict[str, BuildRecommendation] = {}
    for rec in all_recs:
        bid = recommendation_build_id(rec)
        prev = dedup_by_id.get(bid)
        if prev is None or rec.score > prev.score:
            dedup_by_id[bid] = rec
    all_recs, _ = rescore_recommendations_normalized(list(dedup_by_id.values()), cfg)

    # Hydrate full DamageEvent timelines only for the top_k winners (and optimize minor runes if enabled)
    catalog_map = {item.id: item for item in item_catalog}
    ks_map = {r.id: r for r in (rune_catalog or runes) if r.slot == RuneSlot.KEYSTONE}
    minor_base = [r for r in runes if r.slot != RuneSlot.KEYSTONE]

    best_minor_by_build: dict[tuple[str | None, tuple[str, ...]], list[RuneDefinition]] = {}
    if cfg.optimize_minor_runes and rune_catalog and all_recs:
        probe_limit = max(cfg.top_k, 5)
        for rec in all_recs[: min(probe_limit, len(all_recs))]:
            build_key = (rec.keystone_id, tuple(sorted(rec.item_ids)))
            if build_key in best_minor_by_build:
                continue
            ks_obj = ks_map.get(rec.keystone_id) if rec.keystone_id else None
            probe_items = [catalog_map[iid] for iid in rec.item_ids]
            opt_minor, minor_evals = _optimize_minor_rune_page_for_build(
                probe_items,
                champion=champion,
                kit=kit,
                steps=steps,
                level=level,
                ranks=skill_ranks,
                target=target_profile,
                sim_options=opts,
                cfg=cfg,
                keystone=ks_obj,
                baseline_minor=minor_base,
                rune_catalog=rune_catalog,
                score_ref=score_ref,
            )
            total_evaluated += minor_evals
            best_minor_by_build[build_key] = opt_minor

    enchant_pool = [item for item in item_catalog if item.is_enchantment]
    rec_enchant_id: str | None = None
    rec_enchant_name: str | None = None
    if cfg.include_enchantment and cfg.include_boots:
        rec_enchant_id, rec_enchant_name = recommend_boot_enchantment(
            default_profile_service().combat_style(kit),
            prefers_ap=_kit_is_ap_primary(kit),
            phys_threat_share=cfg.physical_threat_share,
            objective=cfg.objective,
        )

    hydrated_map: dict[str, BuildRecommendation] = {}
    hydrate_limit = max(cfg.top_k, 5) if (cfg.optimize_minor_runes and rune_catalog) else cfg.top_k
    for idx, rec in enumerate(all_recs[:hydrate_limit], start=1):
        winner_items = [catalog_map[iid] for iid in rec.item_ids]
        ks_obj = ks_map.get(rec.keystone_id) if rec.keystone_id else None
        build_key = (rec.keystone_id, tuple(sorted(rec.item_ids)))
        chosen_minor = best_minor_by_build.get(build_key, minor_base)
        winner_runes = ([ks_obj] if ks_obj else []) + chosen_minor

        base_hydrated = _evaluate_loadout(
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
            score_ref=score_ref,
        )
        hydrated = base_hydrated
        # Co-simulate boot enchantments when boots are equipped and affordable under max_gold
        if (
            cfg.include_enchantment
            and enchant_pool
            and any(i.is_boots for i in winner_items)
            and not any(i.is_enchantment for i in winner_items)
        ):
            best_ench_rec: BuildRecommendation | None = None
            base_gold = sum(i.cost for i in winner_items)
            for ench in enchant_pool:
                if cfg.max_gold is not None and (base_gold + ench.cost) > cfg.max_gold:
                    continue
                total_evaluated += 1
                trial_ench = _evaluate_loadout(
                    [*winner_items, ench],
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
                    collect_events=False,
                    score_ref=score_ref,
                )
                if _passes_final_constraints(trial_ench, cfg) and trial_ench.score > (
                    best_ench_rec.score if best_ench_rec is not None else base_hydrated.score + 1e-6
                ):
                    best_ench_rec = trial_ench
            if best_ench_rec is not None:
                best_ench_item = catalog_map[best_ench_rec.enchantment_id]  # type: ignore[index]
                hydrated = _evaluate_loadout(
                    [*winner_items, best_ench_item],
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
                    score_ref=score_ref,
                )

        update_fields: dict[str, object] = {
            "rank": idx,
            "item_ids": [i.id for i in winner_items],
            "item_names": [i.name for i in winner_items],
        }
        has_boots = any(i.is_boots for i in winner_items)
        if has_boots and not hydrated.enchantment_id and rec_enchant_id:
            update_fields["enchantment_id"] = rec_enchant_id
            update_fields["enchantment_name"] = rec_enchant_name
        elif not has_boots:
            update_fields["enchantment_id"] = None
            update_fields["enchantment_name"] = None
        hydrated_rec = hydrated.model_copy(update=update_fields)
        hydrated_map[recommendation_build_id(hydrated_rec)] = hydrated_rec

    # Re-score the combined candidate pool (hydrated winners + evaluated candidates) under
    # identical final cohort bounds so recommendations and Pareto export match 1-to-1.
    unified_map: dict[str, BuildRecommendation] = {
        recommendation_build_id(r): r for r in all_recs
    }
    for bid, hrec in hydrated_map.items():
        unified_map[bid] = hrec
    unified_scored, _ = rescore_recommendations_normalized(list(unified_map.values()), cfg)
    unified_by_id = {recommendation_build_id(r): r for r in unified_scored}

    hydrated_ids = set(hydrated_map.keys())
    top_recs = [
        r.model_copy(update={"rank": i})
        for i, r in enumerate(
            [rec for rec in unified_scored if recommendation_build_id(rec) in hydrated_ids][: cfg.top_k],
            start=1,
        )
    ]

    # Sample up to 60 diverse builds (all top_recs + true Pareto frontier + top scored candidates)
    # for Damage vs. Survivability visualization and CSV export. Pareto status never overrides
    # weighted objective selection in top_recs.
    def _to_pareto(rec: BuildRecommendation) -> ParetoPoint:
        return ParetoPoint(
            build_id=recommendation_build_id(rec),
            label=format_full_build_label(rec),
            item_ids=list(rec.item_ids),
            item_names=list(rec.item_names),
            keystone_name=rec.keystone_name,
            minor_rune_names=list(rec.minor_rune_names),
            enchantment_name=rec.enchantment_name,
            total_damage=round(rec.simulation.totals.total, 1),
            dps=round(rec.simulation.dps, 2),
            score=round(rec.score, 2),
            average_ehp=round(rec.average_ehp, 1),
            physical_ehp=round(rec.physical_ehp, 1),
            magical_ehp=round(rec.magical_ehp, 1),
            total_gold_cost=rec.total_gold_cost,
        )

    all_pareto_pool = [_to_pareto(rec) for rec in unified_scored]
    full_frontier_ids = {
        p.build_id
        for p in compute_pareto_frontier_points(all_pareto_pool, maximize=("total_damage", "average_ehp"))
    }
    pareto_selected: list[ParetoPoint] = []
    pareto_seen: set[str] = set()
    for rec in top_recs:
        pt = _to_pareto(unified_by_id.get(recommendation_build_id(rec), rec))
        if pt.build_id not in pareto_seen:
            pareto_seen.add(pt.build_id)
            pareto_selected.append(pt)
    for pt in all_pareto_pool:
        if len(pareto_selected) >= 60:
            break
        if pt.build_id in full_frontier_ids and pt.build_id not in pareto_seen:
            pareto_seen.add(pt.build_id)
            pareto_selected.append(pt)
    for pt in all_pareto_pool:
        if len(pareto_selected) >= 60:
            break
        if pt.build_id not in pareto_seen:
            pareto_seen.add(pt.build_id)
            pareto_selected.append(pt)

    frontier_ids = {
        p.build_id
        for p in compute_pareto_frontier_points(pareto_selected, maximize=("total_damage", "average_ehp"))
    }
    pareto_points = [
        pt.model_copy(update={"is_frontier": pt.build_id in frontier_ids})
        for pt in pareto_selected
    ]

    seq_analysis = None
    attr_report = None
    if top_recs and not was_cancelled:
        best_rec = top_recs[0]
        best_items = [catalog_map[iid] for iid in best_rec.item_ids if iid in catalog_map]
        if (
            any(i.is_boots for i in best_items)
            and best_rec.enchantment_id
            and best_rec.enchantment_id in catalog_map
            and best_rec.enchantment_id not in best_rec.item_ids
        ):
            best_ench = catalog_map[best_rec.enchantment_id]
        else:
            best_ench = None
        best_runes: list[RuneDefinition] = []
        if best_rec.keystone_id and best_rec.keystone_id in ks_map:
            best_runes.append(ks_map[best_rec.keystone_id])
        best_runes.extend(best_minor_by_build.get((best_rec.keystone_id, tuple(sorted(best_rec.item_ids))), minor_base))
        if cfg.optimize_combat_sequence:
            seq_analysis = optimize_combat_sequence(
                champion,
                kit,
                level=level,
                items=[*best_items, *([best_ench] if best_ench else [])],
                runes=best_runes,
                ranks=skill_ranks,
                target=target_profile,
                options=opts,
                objective=cfg.objective,
                custom_weights=cfg.custom_weights,
                max_duration_seconds=cfg.fight_duration_seconds or 5.0,
                include_e=cfg.include_e,
                include_r=cfg.include_r,
            )
        if cfg.analyze_attribution:
            attr_report = analyze_build_attribution(
                champion,
                kit,
                [*best_items, *([best_ench] if best_ench else [])],
                steps=steps,
                level=level,
                runes=best_runes,
                ranks=skill_ranks,
                target=target_profile,
                sim_options=opts,
                config=cfg,
            )

    if progress_callback is not None:
        progress_callback(
            total_pages * 100,
            total_pages * 100,
            "Cancelled (returning best partial builds)" if was_cancelled else "Optimization complete",
        )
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
        cancelled=was_cancelled,
        champion_context=champ_ctx,
        sequence_analysis=seq_analysis,
        attribution=attr_report,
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


def evaluate_builds(
    champion: ChampionDefinition,
    kit: ChampionKit,
    item_catalog: Sequence[ItemDefinition],
    steps: Sequence[ComboStep],
    builds: Sequence[Sequence[str]],
    *,
    level: int = 15,
    target: TargetProfile | None = None,
    config: OptimizerConfig | None = None,
) -> list[BuildRecommendation]:
    """Score given builds (item id lists) on one fixed reference, best first (D-027).

    Unlike the search's final scores, which are rescaled against the other results, these scores
    use one reference (the champion with no items), so a build's score does not depend on which
    other builds are in the list. Used to rerank the search's finalists, compare boots and explain
    each item.
    """
    cfg = config or OptimizerConfig()
    opts = SimulationOptions()
    if is_hwei_kit(kit):
        skill_ranks: ChampionSkillRanks = HweiSkillRanks()
    elif is_generic_kit(kit):
        skill_ranks = GenericSkillRanks()
    else:
        skill_ranks = YoneSkillRanks()
    tgt = target or TargetProfile()
    by_id = {i.id: i for i in item_catalog}
    common = dict(champion=champion, kit=kit, steps=steps, level=level, runes=[], ranks=skill_ranks,
                  target=tgt, sim_options=opts, config=cfg)
    base = _evaluate_loadout([], **common)  # type: ignore[arg-type]
    gold = max(1, base.total_gold_cost)
    ref = ScoringReference(
        base_total_damage=max(200.0, base.simulation.totals.total),
        base_dps=max(40.0, base.simulation.dps),
        base_gold_efficiency=max(50.0, (base.simulation.totals.total / gold) * 1000.0),
        base_ehp=max(1200.0, base.threat_ehp or base.average_ehp),
        base_support_utility=max(320.0, base.support_utility_score),
    )
    recs = [_evaluate_loadout([by_id[i] for i in b], score_ref=ref, **common) for b in builds]  # type: ignore[arg-type]
    return sorted(recs, key=lambda r: r.score, reverse=True)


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

        stage_base_rec = _evaluate_loadout(
            chosen,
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
        sb_gold = max(1, stage_base_rec.total_gold_cost)
        stage_ref = ScoringReference(
            base_total_damage=max(150.0, stage_base_rec.simulation.totals.total),
            base_dps=max(30.0, stage_base_rec.simulation.dps),
            base_gold_efficiency=max(40.0, (stage_base_rec.simulation.totals.total / sb_gold) * 1000.0),
            base_ehp=max(1000.0, stage_base_rec.threat_ehp or stage_base_rec.average_ehp),
            base_support_utility=max(320.0, stage_base_rec.support_utility_score),
        )

        stage_cands: list[tuple[BuildRecommendation, ItemDefinition]] = []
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
                score_ref=stage_ref,
            )
            stage_cands.append((rec, item))

        if not stage_cands:
            break
        rescored_stage, _ = rescore_recommendations_normalized([r for r, _ in stage_cands], screen_cfg)
        top_stage_bid = recommendation_build_id(rescored_stage[0])
        best_rec, best_item = next(
            (r, it) for r, it in stage_cands if recommendation_build_id(r) == top_stage_bid
        )
        best_rec = best_rec.model_copy(update={"score": rescored_stage[0].score})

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
                score_ref=stage_ref,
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
