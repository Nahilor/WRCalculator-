"""Controlled leave-one-out item marginal contribution and 2-item synergy analyzer."""

from __future__ import annotations

from collections.abc import Sequence

from wr_damage_lab.champions import (
    GenericSkillRanks,
    HweiSkillRanks,
    TargetProfile,
    YoneSkillRanks,
    is_generic_kit,
    is_hwei_kit,
)
from wr_damage_lab.models import ChampionDefinition, ItemDefinition, RuneDefinition, RuneSlot
from wr_damage_lab.optimizer.champion_context import (
    ChampionOptimizationContext,
    build_champion_optimization_context,
    item_axis_alignment,
)
from wr_damage_lab.optimizer.models import (
    BuildAttributionReport,
    BuildRecommendation,
    ItemAlternativeComparison,
    ItemMarginalContribution,
    ItemPairSynergy,
    ItemSelectionExplanation,
    OptimizerConfig,
)
from wr_damage_lab.simulator import ComboStep, SimulationOptions


def _burst_1_5s(rec: BuildRecommendation) -> float:
    return sum(ev.total_damage for ev in rec.simulation.events if ev.timestamp <= 1.5001)


def _strip_orphan_enchantments(trial_items: Sequence[ItemDefinition]) -> list[ItemDefinition]:
    """Drop boot enchantments from a subset if removing boots left them without boots."""
    if any(it.is_boots for it in trial_items):
        return list(trial_items)
    return [it for it in trial_items if not it.is_enchantment]


def analyze_build_attribution(
    champion: ChampionDefinition,
    kit,
    loadout: Sequence[ItemDefinition],
    *,
    steps: Sequence[ComboStep] = (),
    level: int = 15,
    runes: Sequence[RuneDefinition] = (),
    ranks: YoneSkillRanks | HweiSkillRanks | GenericSkillRanks | None = None,
    target: TargetProfile | None = None,
    sim_options: SimulationOptions | None = None,
    config: OptimizerConfig | None = None,
    include_pair_synergies: bool = True,
) -> BuildAttributionReport:
    """Measure marginal item deltas (damage/DPS/burst/EHP/CD/AS) and 2-item interaction synergies.

    Leave-one-out evaluates ``build \\ {i}`` under identical conditions to isolate each item's
    actual contribution. Pairwise synergy computes the exact second-order discrete difference:

    ``synergy(A, B) = f(S) - f(S \\ {A}) - f(S \\ {B}) + f(S \\ {A, B})``

    which is positive when two items amplify each other multiplicatively (e.g. Infinity Edge +
    Crit Chance, Rabadon's Deathcap + AP, or Blade of the Ruined King + Attack Speed) and
    negative when items overlap redundantly or overcap caps.
    """
    from wr_damage_lab.optimizer.pareto import ScoringReference
    from wr_damage_lab.optimizer.yone_optimizer import _evaluate_loadout

    items = list(loadout)
    opts = sim_options or SimulationOptions()
    cfg = config or OptimizerConfig(fight_duration_seconds=5.0)
    tgt = target or TargetProfile()
    if ranks is not None:
        resolved_ranks = ranks
    elif is_hwei_kit(kit):
        resolved_ranks = HweiSkillRanks()
    elif is_generic_kit(kit):
        resolved_ranks = GenericSkillRanks()
    else:
        resolved_ranks = YoneSkillRanks()
    ks = next((r for r in runes if r.slot == RuneSlot.KEYSTONE), None)

    base_attr_rec = _evaluate_loadout(
        [],
        champion=champion,
        kit=kit,
        steps=steps,
        level=level,
        runes=runes,
        ranks=resolved_ranks,
        target=tgt,
        sim_options=opts,
        config=cfg,
        keystone=ks,
        collect_events=False,
    )
    attr_ref = ScoringReference(
        base_total_damage=max(200.0, base_attr_rec.simulation.totals.total),
        base_dps=max(40.0, base_attr_rec.simulation.dps),
        base_gold_efficiency=250.0,
        base_ehp=max(1200.0, base_attr_rec.threat_ehp or base_attr_rec.average_ehp),
        base_support_utility=max(320.0, base_attr_rec.support_utility_score),
    )

    def _eval(trial_items: Sequence[ItemDefinition], *, events: bool = False) -> BuildRecommendation:
        return _evaluate_loadout(
            _strip_orphan_enchantments(trial_items),
            champion=champion,
            kit=kit,
            steps=steps,
            level=level,
            runes=runes,
            ranks=resolved_ranks,
            target=tgt,
            sim_options=opts,
            config=cfg,
            keystone=ks,
            collect_events=events,
            score_ref=attr_ref,
        )

    full_rec = _eval(items, events=True)
    full_dmg = full_rec.simulation.totals.total
    full_dps = full_rec.simulation.dps
    full_burst = _burst_1_5s(full_rec)
    full_score = full_rec.score
    full_ehp = full_rec.average_ehp
    full_heal = full_rec.simulation.healing_done
    full_shield = full_rec.simulation.shielding_done
    full_qcd = full_rec.q_cooldown
    full_as = full_rec.total_attack_speed

    without_one: list[BuildRecommendation] = []
    contributions: list[ItemMarginalContribution] = []
    for idx, item in enumerate(items):
        reduced = [*items[:idx], *items[idx + 1 :]]
        red_rec = _eval(reduced, events=True)
        without_one.append(red_rec)

        dmg_delta = full_dmg - red_rec.simulation.totals.total
        score_delta = full_score - red_rec.score
        burst_delta = full_burst - _burst_1_5s(red_rec)
        contributions.append(
            ItemMarginalContribution(
                item_id=item.id,
                item_name=item.name,
                cost=item.cost,
                score_delta=round(score_delta, 2),
                score_delta_pct=round((score_delta / max(1e-6, full_score)) * 100.0, 2),
                damage_delta=round(dmg_delta, 2),
                damage_delta_pct=round((dmg_delta / max(1e-6, full_dmg)) * 100.0, 2),
                dps_delta=round(full_dps - red_rec.simulation.dps, 2),
                burst_delta=round(burst_delta, 2),
                ehp_delta=round(full_ehp - red_rec.average_ehp, 2),
                healing_delta=round(full_heal - red_rec.simulation.healing_done, 2),
                shielding_delta=round(full_shield - red_rec.simulation.shielding_done, 2),
                cooldown_delta=round(full_qcd - red_rec.q_cooldown, 3),
                attack_speed_delta=round(full_as - red_rec.total_attack_speed, 3),
                damage_per_1000g_delta=round((dmg_delta / max(1, item.cost)) * 1000.0, 2) if item.cost > 0 else 0.0,
            )
        )

    contributions.sort(key=lambda c: (c.score_delta, c.damage_delta), reverse=True)

    pair_synergies: list[ItemPairSynergy] = []
    if include_pair_synergies and len(items) >= 2:
        # Restrict pairwise analysis to up to 6 non-enchantment items (max 15 evaluations)
        core_indices = [i for i, it in enumerate(items) if not it.is_enchantment][:6]
        for pos_a, idx_a in enumerate(core_indices):
            item_a = items[idx_a]
            rec_no_a = without_one[idx_a]
            for idx_b in core_indices[pos_a + 1 :]:
                item_b = items[idx_b]
                rec_no_b = without_one[idx_b]
                reduced_ab = [it for k, it in enumerate(items) if k != idx_a and k != idx_b]
                rec_no_ab = _eval(reduced_ab, events=False)

                base_dmg = rec_no_ab.simulation.totals.total
                solo_a_gain = rec_no_b.simulation.totals.total - base_dmg
                solo_b_gain = rec_no_a.simulation.totals.total - base_dmg
                comb_gain = full_dmg - base_dmg
                syn_dmg = comb_gain - (solo_a_gain + solo_b_gain)

                base_sc = rec_no_ab.score
                syn_sc = (full_score - base_sc) - ((rec_no_b.score - base_sc) + (rec_no_a.score - base_sc))
                pair_synergies.append(
                    ItemPairSynergy(
                        item_a_id=item_a.id,
                        item_a_name=item_a.name,
                        item_b_id=item_b.id,
                        item_b_name=item_b.name,
                        solo_a_damage_gain=round(solo_a_gain, 2),
                        solo_b_damage_gain=round(solo_b_gain, 2),
                        combined_damage_gain=round(comb_gain, 2),
                        interaction_synergy_damage=round(syn_dmg, 2),
                        interaction_synergy_score=round(syn_sc, 2),
                    )
                )
        pair_synergies.sort(key=lambda p: p.interaction_synergy_damage, reverse=True)

    return BuildAttributionReport(
        champion_id=champion.id,
        full_damage=round(full_dmg, 2),
        full_dps=round(full_dps, 2),
        full_burst_1_5s=round(full_burst, 2),
        full_score=round(full_score, 2),
        full_average_ehp=round(full_ehp, 2),
        contributions=contributions,
        pair_synergies=pair_synergies,
    )


def explain_item_choice(
    champion: ChampionDefinition,
    kit,
    loadout: Sequence[ItemDefinition],
    target_item_id: str,
    item_catalog: Sequence[ItemDefinition],
    *,
    steps: Sequence[ComboStep] = (),
    level: int = 15,
    runes: Sequence[RuneDefinition] = (),
    ranks: YoneSkillRanks | HweiSkillRanks | GenericSkillRanks | None = None,
    target: TargetProfile | None = None,
    sim_options: SimulationOptions | None = None,
    config: OptimizerConfig | None = None,
    champ_ctx: ChampionOptimizationContext | None = None,
    max_alternatives: int = 12,
) -> ItemSelectionExplanation:
    """Explain exactly why ``target_item_id`` was chosen in ``loadout`` vs. same-slot alternatives.

    Measures:
    1. Leave-one-out marginal deltas (damage, DPS, 1.5s burst, EHP, healing, shielding, AS, cooldown).
    2. Proc damage attributed directly to ``target_item_id`` plus champion sensitivity axis alignment.
    3. 2-item interaction synergies (`f(S) - f(S\\{X}) - f(S\\{Y}) + f(S\\{X,Y})`) with teammates in ``loadout``.
    4. Head-to-head single-slot replacement against EVERY legal candidate in the same slot category
       (and rejection reasons for blocked exclusive-group / constraint / budget items).
    """
    from wr_damage_lab.optimizer.pareto import ScoringReference
    from wr_damage_lab.optimizer.yone_optimizer import (
        _evaluate_loadout,
        _passes_final_constraints,
    )

    items = list(loadout)
    target_idx = next((i for i, it in enumerate(items) if it.id == target_item_id), None)
    if target_idx is None:
        raise ValueError(f"Item '{target_item_id}' is not present in the inspected build.")
    chosen_item = items[target_idx]
    others = [*items[:target_idx], *items[target_idx + 1 :]]

    opts = sim_options or SimulationOptions()
    cfg = config or OptimizerConfig(fight_duration_seconds=5.0)
    tgt = target or TargetProfile()
    if ranks is not None:
        resolved_ranks = ranks
    elif is_hwei_kit(kit):
        resolved_ranks = HweiSkillRanks()
    elif is_generic_kit(kit):
        resolved_ranks = GenericSkillRanks()
    else:
        resolved_ranks = YoneSkillRanks()
    ks = next((r for r in runes if r.slot == RuneSlot.KEYSTONE), None)

    base_attr_rec = _evaluate_loadout(
        [],
        champion=champion,
        kit=kit,
        steps=steps,
        level=level,
        runes=runes,
        ranks=resolved_ranks,
        target=tgt,
        sim_options=opts,
        config=cfg,
        keystone=ks,
        collect_events=False,
    )
    attr_ref = ScoringReference(
        base_total_damage=max(200.0, base_attr_rec.simulation.totals.total),
        base_dps=max(40.0, base_attr_rec.simulation.dps),
        base_gold_efficiency=250.0,
        base_ehp=max(1200.0, base_attr_rec.threat_ehp or base_attr_rec.average_ehp),
        base_support_utility=max(320.0, base_attr_rec.support_utility_score),
    )

    def _eval(trial_items: Sequence[ItemDefinition], *, events: bool = False) -> BuildRecommendation:
        return _evaluate_loadout(
            _strip_orphan_enchantments(trial_items),
            champion=champion,
            kit=kit,
            steps=steps,
            level=level,
            runes=runes,
            ranks=resolved_ranks,
            target=tgt,
            sim_options=opts,
            config=cfg,
            keystone=ks,
            collect_events=events,
            score_ref=attr_ref,
        )

    full_rec = _eval(items, events=True)
    no_target_rec = _eval(others, events=True)

    full_dmg = full_rec.simulation.totals.total
    full_dps = full_rec.simulation.dps
    full_burst = _burst_1_5s(full_rec)
    full_score = full_rec.score
    full_ehp = full_rec.average_ehp

    dmg_delta = full_dmg - no_target_rec.simulation.totals.total
    score_delta = full_score - no_target_rec.score
    dps_delta = full_dps - no_target_rec.simulation.dps
    burst_delta = full_burst - _burst_1_5s(no_target_rec)
    ehp_delta = full_ehp - no_target_rec.average_ehp
    heal_delta = full_rec.simulation.healing_done - no_target_rec.simulation.healing_done
    shield_delta = full_rec.simulation.shielding_done - no_target_rec.simulation.shielding_done
    as_delta = full_rec.total_attack_speed - no_target_rec.total_attack_speed
    cd_delta = full_rec.q_cooldown - no_target_rec.q_cooldown
    proc_dmg = float(full_rec.simulation.proc_damage_by_source.get(chosen_item.id, 0.0))

    # Build/reuse ChampionOptimizationContext to report exact stat-axis alignment
    ctx = champ_ctx
    if ctx is None:
        def _ctx_probe(probe_items: Sequence[ItemDefinition]) -> tuple[float, float, float, float]:
            r = _eval(probe_items, events=False)
            t = r.simulation.totals
            return r.score, t.physical, t.magical, t.true

        ctx = build_champion_optimization_context(
            champion=champion,
            kit=kit,
            fixed_items=[],
            target=tgt,
            probe_eval_fn=_ctx_probe,
        )
    raw_axes = item_axis_alignment(chosen_item, ctx, assume_stacked=opts.assume_stacked_items)
    aligned_axes = sorted(
        ((ax, round(val, 3)) for ax, val in raw_axes.items() if val > 0.02),
        key=lambda kv: kv[1],
        reverse=True,
    )

    # Pairwise 2-item synergies involving chosen_item
    synergies: list[ItemPairSynergy] = []
    if not chosen_item.is_enchantment:
        for idx_o, other_it in enumerate(others):
            if other_it.is_enchantment:
                continue
            rec_no_other = _eval([chosen_item, *others[:idx_o], *others[idx_o + 1 :]], events=False)
            rec_no_both = _eval([*others[:idx_o], *others[idx_o + 1 :]], events=False)
            base_dmg = rec_no_both.simulation.totals.total
            solo_x = rec_no_other.simulation.totals.total - base_dmg
            solo_y = no_target_rec.simulation.totals.total - base_dmg
            comb = full_dmg - base_dmg
            syn_dmg = comb - (solo_x + solo_y)

            base_sc = rec_no_both.score
            syn_sc = (full_score - base_sc) - ((rec_no_other.score - base_sc) + (no_target_rec.score - base_sc))
            synergies.append(
                ItemPairSynergy(
                    item_a_id=chosen_item.id,
                    item_a_name=chosen_item.name,
                    item_b_id=other_it.id,
                    item_b_name=other_it.name,
                    solo_a_damage_gain=round(solo_x, 2),
                    solo_b_damage_gain=round(solo_y, 2),
                    combined_damage_gain=round(comb, 2),
                    interaction_synergy_damage=round(syn_dmg, 2),
                    interaction_synergy_score=round(syn_sc, 2),
                )
            )
        synergies.sort(key=lambda s: s.interaction_synergy_damage, reverse=True)

    # Head-to-head comparison against ALL same-slot alternatives in catalog
    slot_kind = (
        "enchantment"
        if chosen_item.is_enchantment
        else ("boots" if chosen_item.is_boots else "core")
    )
    other_ids = {it.id for it in others}
    other_groups = {it.exclusive_group: it.name for it in others if it.exclusive_group}
    other_gold = sum(it.cost for it in others)
    excluded_ids = set(cfg.excluded_item_ids)
    allowed_ids = set(cfg.candidate_item_ids) if cfg.candidate_item_ids is not None else None

    legal_alts: list[ItemAlternativeComparison] = []
    blocked_alts: list[ItemAlternativeComparison] = []

    for cand in item_catalog:
        if cand.id == chosen_item.id or cand.id in other_ids:
            continue
        if slot_kind == "enchantment" and not cand.is_enchantment:
            continue
        if slot_kind == "boots" and not cand.is_boots:
            continue
        if slot_kind == "core" and (cand.is_boots or cand.is_enchantment):
            continue

        cost_diff = cand.cost - chosen_item.cost

        if cand.id in excluded_ids or (allowed_ids is not None and cand.id not in allowed_ids):
            blocked_alts.append(
                ItemAlternativeComparison(
                    alternative_item_id=cand.id,
                    alternative_item_name=cand.name,
                    alternative_cost=cand.cost,
                    cost_delta=cost_diff,
                    legal=False,
                    reason="Excluded by Item Pool or user filter",
                )
            )
            continue

        if cand.exclusive_group and cand.exclusive_group in other_groups:
            conflict_name = other_groups[cand.exclusive_group]
            blocked_alts.append(
                ItemAlternativeComparison(
                    alternative_item_id=cand.id,
                    alternative_item_name=cand.name,
                    alternative_cost=cand.cost,
                    cost_delta=cost_diff,
                    legal=False,
                    reason=f"Blocked: shares '{cand.exclusive_group}' group with {conflict_name}",
                )
            )
            continue

        if cfg.max_gold is not None and (other_gold + cand.cost) > cfg.max_gold:
            blocked_alts.append(
                ItemAlternativeComparison(
                    alternative_item_id=cand.id,
                    alternative_item_name=cand.name,
                    alternative_cost=cand.cost,
                    cost_delta=cost_diff,
                    legal=False,
                    reason=f"Blocked: {other_gold + cand.cost:,}g exceeds max gold {cfg.max_gold:,}g",
                )
            )
            continue

        alt_rec = _eval([*others, cand], events=False)
        sc_diff = alt_rec.score - full_score
        d_diff = alt_rec.simulation.totals.total - full_dmg
        dps_diff = alt_rec.simulation.dps - full_dps
        ehp_diff = alt_rec.average_ehp - full_ehp

        if not _passes_final_constraints(alt_rec, cfg):
            reasons: list[str] = []
            if alt_rec.effective_crit_chance + 1e-9 < cfg.min_effective_crit_chance:
                reasons.append("Min Crit")
            if alt_rec.physical_ehp < cfg.min_physical_ehp:
                reasons.append("Min Phys EHP")
            if alt_rec.magical_ehp < cfg.min_magical_ehp:
                reasons.append("Min Mag EHP")
            if alt_rec.ability_haste + 1e-9 < cfg.min_ability_haste:
                reasons.append("Min Ability Haste")
            blocked_alts.append(
                ItemAlternativeComparison(
                    alternative_item_id=cand.id,
                    alternative_item_name=cand.name,
                    alternative_cost=cand.cost,
                    cost_delta=cost_diff,
                    legal=False,
                    score_delta=round(sc_diff, 2),
                    damage_delta=round(d_diff, 2),
                    dps_delta=round(dps_diff, 2),
                    ehp_delta=round(ehp_diff, 2),
                    reason=f"Rejected: fails {', '.join(reasons) or 'constraint'}",
                )
            )
            continue

        verdict = (
            f"Beats chosen by {sc_diff:+.1f} score ({d_diff:+.1f} Dmg, {ehp_diff:+.0f} EHP)"
            if sc_diff > 1e-4
            else (
                f"Tied on score ({d_diff:+.1f} Dmg, {ehp_diff:+.0f} EHP)"
                if abs(sc_diff) <= 1e-4
                else f"Lost by {sc_diff:.1f} score ({d_diff:+.1f} Dmg, {ehp_diff:+.0f} EHP)"
            )
        )
        legal_alts.append(
            ItemAlternativeComparison(
                alternative_item_id=cand.id,
                alternative_item_name=cand.name,
                alternative_cost=cand.cost,
                cost_delta=cost_diff,
                legal=True,
                score_delta=round(sc_diff, 2),
                damage_delta=round(d_diff, 2),
                dps_delta=round(dps_diff, 2),
                ehp_delta=round(ehp_diff, 2),
                reason=verdict,
            )
        )

    legal_alts.sort(key=lambda a: (a.score_delta, a.damage_delta), reverse=True)
    # Keep top legal contenders plus up to 3 notable exclusive/constraint-blocked alternatives
    notable_blocked = [b for b in blocked_alts if "shares" in b.reason or "Rejected" in b.reason or "exceeds" in b.reason][:3]
    selected_alts = legal_alts[:max_alternatives] + notable_blocked

    is_fixed = chosen_item.id in set(cfg.fixed_item_ids)
    summary: list[str] = []
    if is_fixed:
        summary.append(f"Locked via 'Must Include Items' constraint ({chosen_item.cost:,}g).")
    summary.append(
        f"Adding {chosen_item.name} contributed {dmg_delta:+.1f} Damage ({dps_delta:+.1f} DPS), "
        f"{ehp_delta:+.0f} Avg EHP, and {score_delta:+.1f} objective score."
    )
    if proc_dmg > 0.0:
        summary.append(f"Its unique passive/active proc dealt {proc_dmg:.1f} attributed damage in this combat window.")
    if legal_alts:
        top_alt = legal_alts[0]
        if top_alt.score_delta <= 1e-4:
            margin = -top_alt.score_delta
            summary.append(
                f"Beat closest legal alternative {top_alt.alternative_item_name} by +{margin:.1f} score "
                f"({-top_alt.damage_delta:+.1f} Dmg, {-top_alt.ehp_delta:+.0f} Avg EHP)."
            )
        else:
            summary.append(
                f"Note: {top_alt.alternative_item_name} would actually gain {top_alt.score_delta:+.1f} score "
                f"({top_alt.damage_delta:+.1f} Dmg) in this slot."
            )
    if aligned_axes:
        axes_txt = ", ".join(f"{ax.replace('_', ' ').title()} ({val:.2f})" for ax, val in aligned_axes[:3])
        summary.append(f"Matches {champion.name}'s top sensitivity axes: {axes_txt}.")
    if synergies and synergies[0].interaction_synergy_damage > 1.0:
        top_syn = synergies[0]
        summary.append(
            f"Synergizes with {top_syn.item_b_name}: +{top_syn.interaction_synergy_damage:.1f} bonus interaction damage beyond solo sum."
        )

    return ItemSelectionExplanation(
        champion_id=champion.id,
        target_item_id=chosen_item.id,
        target_item_name=chosen_item.name,
        slot_kind=slot_kind,
        cost=chosen_item.cost,
        is_fixed=is_fixed,
        score_delta=round(score_delta, 2),
        damage_delta=round(dmg_delta, 2),
        damage_delta_pct=round((dmg_delta / max(1e-6, full_dmg)) * 100.0, 2),
        dps_delta=round(dps_delta, 2),
        burst_delta=round(burst_delta, 2),
        ehp_delta=round(ehp_delta, 2),
        healing_delta=round(heal_delta, 2),
        shielding_delta=round(shield_delta, 2),
        attack_speed_delta=round(as_delta, 3),
        cooldown_delta=round(cd_delta, 3),
        proc_damage_attributed=round(proc_dmg, 2),
        aligned_axes=aligned_axes,
        top_synergy_partners=synergies,
        alternatives=selected_alts,
        summary_reasons=summary,
    )
