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
from wr_damage_lab.optimizer.models import (
    BuildAttributionReport,
    BuildRecommendation,
    ItemMarginalContribution,
    ItemPairSynergy,
    OptimizerConfig,
)
from wr_damage_lab.simulator import ComboStep, SimulationOptions


def _burst_1_5s(rec: BuildRecommendation) -> float:
    return sum(ev.total_damage for ev in rec.simulation.events if ev.timestamp <= 1.5001)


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

    def _eval(trial_items: Sequence[ItemDefinition], *, events: bool = False) -> BuildRecommendation:
        return _evaluate_loadout(
            trial_items,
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
