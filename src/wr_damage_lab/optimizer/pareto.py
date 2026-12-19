"""Multi-objective normalization, lexicographic ranking, and non-dominated Pareto filtering.

Incorporates multi-objective and Pareto frontier concepts from ``wildrift_optimizer``
directly onto ``WRCalculator``'s BuildRecommendation and ParetoPoint models.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from pydantic import BaseModel

from wr_damage_lab.optimizer.models import (
    BuildRecommendation,
    CustomObjectiveWeights,
    OptimizationObjective,
    OptimizerConfig,
    ParetoPoint,
)


class ScoringReference(BaseModel):
    """Champion-specific baseline reference scales for stage-1 normalized scoring."""

    base_total_damage: float = 1000.0
    base_dps: float = 200.0
    base_gold_efficiency: float = 300.0
    base_ehp: float = 3000.0
    base_sustain: float = 500.0
    base_support_utility: float = 500.0


def build_canonical_id(
    item_ids: Sequence[str],
    *,
    keystone_id: str | None = None,
    minor_rune_ids: Sequence[str] = (),
    enchantment_id: str | None = None,
) -> str:
    """Return a deterministic unique identity string covering full items, enchant, keystone, and minor runes."""
    core_part = ",".join(sorted(iid for iid in item_ids if iid and iid != enchantment_id))
    minor_part = ",".join(sorted(rid for rid in minor_rune_ids if rid))
    return f"ks={keystone_id or 'none'}|mr={minor_part or 'none'}|items={core_part or 'none'}|ench={enchantment_id or 'none'}"


def recommendation_build_id(rec: BuildRecommendation) -> str:
    """Return the unique canonical configuration ID of a BuildRecommendation."""
    return build_canonical_id(
        rec.item_ids,
        keystone_id=rec.keystone_id,
        minor_rune_ids=rec.minor_rune_ids,
        enchantment_id=rec.enchantment_id,
    )


def format_full_build_label(rec: BuildRecommendation) -> str:
    """Format complete build identity (keystone + all items + enchantment) without truncating slots."""
    items_str = " + ".join(rec.item_names)
    if rec.enchantment_name and rec.enchantment_name not in rec.item_names:
        items_str = f"{items_str} (+ {rec.enchantment_name})"
    if rec.keystone_name:
        return f"{rec.keystone_name} | {items_str}"
    return items_str


def objective_metric_weights(config: OptimizerConfig) -> dict[str, float] | None:
    """Return normalized multi-objective metric weights when trade-off normalization applies.

    Returns ``None`` for single-metric presets when ``survivability_weight == 0.0`` so pure
    single-goal runs preserve their direct unit scores (e.g., raw DPS or raw Total Damage).
    """
    w_surv = min(1.0, max(0.0, float(config.survivability_weight)))
    w_prim = max(0.0, 1.0 - w_surv)
    obj = config.objective

    if obj == OptimizationObjective.CUSTOM_WEIGHTED:
        cw = config.custom_weights or CustomObjectiveWeights()
        # Prevent double-counting survivability: only fall back to survivability_weight
        # when explicit ehp_weight is zero.
        eff_ehp = cw.ehp_weight if cw.ehp_weight > 0.0 else w_surv
        raw_map = {
            "total_damage": cw.damage_weight,
            "dps": cw.dps_weight,
            "threat_ehp": eff_ehp,
            "sustain": cw.sustain_weight,
            "ability_haste": cw.haste_weight,
            "effective_crit_chance": cw.crit_weight,
            "penetration": cw.penetration_weight,
            "damage_per_1000g": cw.gold_efficiency_weight,
        }
        active = {k: float(v) for k, v in raw_map.items() if v > 0.0}
        return active or {"total_damage": 1.0}

    if obj == OptimizationObjective.BALANCED_BRUISER:
        eff_surv = max(0.35, w_surv)
        return {"total_damage": max(0.0, 1.0 - eff_surv), "capped_ehp": eff_surv}

    if obj == OptimizationObjective.SUSTAIN_DUELIST:
        eff_surv = max(0.25, w_surv)
        rem = max(0.0, 1.0 - eff_surv)
        return {"dps": 0.75 * rem, "sustain": 0.25 * rem, "capped_ehp": eff_surv}

    if obj == OptimizationObjective.DUEL_SURVIVAL:
        if config.enemy_incoming_dps > 0.0:
            if w_surv <= 0.0:
                return None
            return {"duel_margin": w_prim, "threat_ehp": w_surv}
        eff_surv = max(0.35, w_surv)
        return {"dps": max(0.0, 1.0 - eff_surv), "threat_ehp": eff_surv}

    if w_surv <= 0.0:
        return None

    if obj == OptimizationObjective.DPS:
        weights = {"dps": w_prim, "threat_ehp": w_surv}
    elif obj == OptimizationObjective.TOTAL_DAMAGE:
        weights = {"total_damage": w_prim, "threat_ehp": w_surv}
    elif obj == OptimizationObjective.GOLD_EFFICIENCY:
        weights = {"damage_per_1000g": w_prim, "threat_ehp": w_surv}
    elif obj == OptimizationObjective.BURST_TTK:
        weights = {"burst_ttk": w_prim, "threat_ehp": w_surv}
    elif obj == OptimizationObjective.ANTI_TANK:
        weights = {
            "total_damage": 0.50 * w_prim,
            "dps": 0.35 * w_prim,
            "penetration": 0.15 * w_prim,
            "threat_ehp": w_surv,
        }
    elif obj == OptimizationObjective.ABILITY_HASTE:
        weights = {"total_damage": 0.65 * w_prim, "ability_haste": 0.35 * w_prim, "threat_ehp": w_surv}
    elif obj == OptimizationObjective.LETHALITY_BURST:
        weights = {
            "total_damage": 0.70 * w_prim,
            "penetration": 0.25 * w_prim,
            "effective_crit_chance": 0.05 * w_prim,
            "threat_ehp": w_surv,
        }
    elif obj == OptimizationObjective.ENCHANTER_UTILITY:
        weights = {"support_utility_score": 0.75 * w_prim, "total_damage": 0.25 * w_prim, "threat_ehp": w_surv}
    else:
        weights = {"total_damage": w_prim, "threat_ehp": w_surv}

    return {k: v for k, v in weights.items() if v > 0.0} or {"threat_ehp": 1.0}


def recommendation_metric_value(
    rec: BuildRecommendation,
    metric: str,
    config: OptimizerConfig,
) -> float:
    """Extract a canonical numeric metric value from a BuildRecommendation."""
    if metric == "dps":
        return float(rec.simulation.dps)
    if metric == "total_damage":
        return float(rec.simulation.totals.total)
    if metric == "damage_per_1000g":
        return (rec.simulation.totals.total / rec.total_gold_cost) * 1000.0 if rec.total_gold_cost > 0 else 0.0
    if metric == "threat_ehp":
        if rec.threat_ehp > 0.0:
            return float(rec.threat_ehp)
        denom = config.physical_threat_share + config.magical_threat_share
        if denom > 0.0 and (rec.physical_ehp > 0.0 or rec.magical_ehp > 0.0):
            return (config.physical_threat_share * rec.physical_ehp + config.magical_threat_share * rec.magical_ehp) / denom
        return float(rec.average_ehp)
    if metric == "capped_ehp":
        raw_t = recommendation_metric_value(rec, "threat_ehp", config)
        return min(raw_t, 11000.0) + 0.25 * max(0.0, raw_t - 11000.0)
    if metric == "sustain":
        if rec.sustain_score > 0.0:
            return float(rec.sustain_score)
        return float(rec.simulation.healing_done + rec.simulation.shielding_done)
    if metric == "penetration":
        if rec.penetration_score > 0.0:
            return float(rec.penetration_score)
        return float(rec.flat_magic_pen / 50.0 + rec.pct_magic_pen)
    if metric == "burst_ttk":
        if rec.simulation.target_killed and rec.simulation.time_to_kill is not None:
            return 100.0 - min(99.0, float(rec.simulation.time_to_kill) * 5.0) + float(rec.simulation.totals.total) * 1e-4
        return float(rec.simulation.totals.total) * 1e-3
    if metric == "duel_margin":
        return float(rec.duel_win_margin_seconds) if rec.duel_win_margin_seconds is not None else float(rec.simulation.dps) * 1e-3
    return float(getattr(rec, metric, 0.0))


def score_candidate_with_reference(
    rec: BuildRecommendation,
    config: OptimizerConfig,
    ref: ScoringReference,
) -> float | None:
    """Compute baseline-normalized single-candidate score during search before cohort bounds exist.

    Returns ``None`` when ``objective_metric_weights(config)`` is ``None`` so single-objective
    runs continue using their raw metric values directly.
    """
    weights = objective_metric_weights(config)
    if not weights:
        return None

    total_w = sum(weights.values()) or 1.0
    ehp_val = recommendation_metric_value(rec, "threat_ehp", config)
    gold_eff = recommendation_metric_value(rec, "damage_per_1000g", config)
    sustain_val = recommendation_metric_value(rec, "sustain", config)
    pen_val = recommendation_metric_value(rec, "penetration", config)

    norm_terms: dict[str, float] = {
        "total_damage": (rec.simulation.totals.total - ref.base_total_damage) / max(150.0, ref.base_total_damage * 3.0),
        "dps": (rec.simulation.dps - ref.base_dps) / max(30.0, ref.base_dps * 3.0),
        "damage_per_1000g": (gold_eff - ref.base_gold_efficiency) / max(50.0, ref.base_gold_efficiency * 2.5),
        "threat_ehp": (ehp_val - ref.base_ehp) / max(14000.0, ref.base_ehp * 6.5),
        "capped_ehp": (recommendation_metric_value(rec, "capped_ehp", config) - ref.base_ehp) / max(7500.0, ref.base_ehp * 3.0),
        "sustain": sustain_val / max(1500.0, ref.base_ehp * 0.55),
        "ability_haste": rec.ability_haste / 80.0,
        "effective_crit_chance": min(1.0, rec.effective_crit_chance),
        "penetration": pen_val / 1.5,
        "support_utility_score": rec.support_utility_score / max(1200.0, ref.base_support_utility * 3.0),
        "burst_ttk": recommendation_metric_value(rec, "burst_ttk", config) / 100.0,
        "duel_margin": (rec.duel_win_margin_seconds or 0.0) / 10.0,
    }
    weighted = sum(w * norm_terms.get(m, 0.0) for m, w in weights.items()) / total_w
    counter_adj = min(12.0, max(0.0, rec.counter_bonus) / 70.0)
    return 100.0 * weighted + counter_adj


def rescore_recommendations_normalized(
    recommendations: Sequence[BuildRecommendation],
    config: OptimizerConfig,
    *,
    bounds_override: dict[str, tuple[float, float]] | None = None,
) -> tuple[list[BuildRecommendation], dict[str, tuple[float, float]]]:
    """Re-score candidates with exact cohort min-max normalization on a 0-100 weighted scale."""
    if not recommendations:
        return [], {}
    weights = objective_metric_weights(config)
    if not weights:
        return sorted(recommendations, key=lambda r: r.score, reverse=True), {}

    total_w = sum(weights.values()) or 1.0
    bounds: dict[str, tuple[float, float]] = {}
    for metric in weights:
        if bounds_override and metric in bounds_override:
            bounds[metric] = bounds_override[metric]
        else:
            vals = [recommendation_metric_value(r, metric, config) for r in recommendations]
            lo, hi = min(vals), max(vals)
            bounds[metric] = (lo, hi)

    rescored: list[BuildRecommendation] = []
    for rec in recommendations:
        norm_sum = 0.0
        for metric, weight in weights.items():
            lo, hi = bounds[metric]
            val = recommendation_metric_value(rec, metric, config)
            norm = (val - lo) / (hi - lo) if hi > lo + 1e-12 else 0.0
            norm_sum += weight * norm
        counter_adj = min(12.0, max(0.0, rec.counter_bonus) / 70.0)
        new_score = (100.0 * norm_sum / total_w) + counter_adj
        rescored.append(
            rec.model_copy(
                update={
                    "score": new_score,
                    "item_ids": list(rec.item_ids),
                    "item_names": list(rec.item_names),
                    "minor_rune_ids": list(rec.minor_rune_ids),
                    "minor_rune_names": list(rec.minor_rune_names),
                }
            )
        )

    rescored.sort(key=lambda r: r.score, reverse=True)
    return rescored, bounds


def compute_pareto_frontier_points(
    points: Sequence[ParetoPoint],
    *,
    maximize: tuple[str, ...] = ("total_damage", "average_ehp"),
    minimize: tuple[str, ...] = (),
) -> list[ParetoPoint]:
    """Filter non-dominated ``ParetoPoint`` entries using strict Pareto dominance."""
    frontier: list[ParetoPoint] = []
    for candidate in points:
        dominated = False
        for other in points:
            if other is candidate:
                continue
            ge_all = all(
                getattr(other, m) >= getattr(candidate, m) for m in maximize
            ) and all(
                getattr(other, m) <= getattr(candidate, m) for m in minimize
            )
            gt_any = any(
                getattr(other, m) > getattr(candidate, m) for m in maximize
            ) or any(
                getattr(other, m) < getattr(candidate, m) for m in minimize
            )
            if ge_all and gt_any:
                dominated = True
                break
        if not dominated:
            frontier.append(candidate)
    frontier.sort(key=lambda p: p.total_damage, reverse=True)
    return frontier


def compute_pareto_frontier_recommendations(
    recommendations: Sequence[BuildRecommendation],
    *,
    metrics: tuple[str, ...] = ("dps", "total_damage", "average_ehp", "ability_haste"),
) -> list[BuildRecommendation]:
    """Return non-dominated ``BuildRecommendation`` rows across multiple metrics."""

    def _metric_val(rec: BuildRecommendation, metric: str) -> float:
        if metric == "dps":
            return rec.simulation.dps
        if metric == "total_damage":
            return rec.simulation.totals.total
        if metric == "damage_per_1000g":
            return (
                (rec.simulation.totals.total / rec.total_gold_cost) * 1000.0
                if rec.total_gold_cost > 0
                else 0.0
            )
        return float(getattr(rec, metric, 0.0))

    frontier: list[BuildRecommendation] = []
    for cand in recommendations:
        dominated = False
        for other in recommendations:
            if other is cand:
                continue
            ge_all = all(_metric_val(other, m) >= _metric_val(cand, m) for m in metrics)
            gt_any = any(_metric_val(other, m) > _metric_val(cand, m) for m in metrics)
            if ge_all and gt_any:
                dominated = True
                break
        if not dominated:
            frontier.append(cand)
    return frontier


def normalized_weighted_scores(
    recommendations: Sequence[BuildRecommendation],
    weights: dict[str, float],
) -> list[float]:
    """Compute min-max normalized weighted multi-objective scores across candidates."""
    if not recommendations:
        return []

    def _raw(rec: BuildRecommendation, metric: str) -> float:
        if metric == "dps":
            return rec.simulation.dps
        if metric == "total_damage":
            return rec.simulation.totals.total
        if metric == "damage_per_1000g":
            return (
                (rec.simulation.totals.total / rec.total_gold_cost) * 1000.0
                if rec.total_gold_cost > 0
                else 0.0
            )
        if metric == "gold_saved":
            return max(0.0, 20000.0 - rec.total_gold_cost)
        return float(getattr(rec, metric, 0.0))

    bounds: dict[str, tuple[float, float]] = {}
    for m in weights:
        vals = [_raw(r, m) for r in recommendations]
        lo, hi = min(vals), max(vals)
        bounds[m] = (lo, hi if hi > lo else lo + 1.0)

    out: list[float] = []
    for rec in recommendations:
        total = 0.0
        for m, w in weights.items():
            lo, hi = bounds[m]
            norm = (_raw(rec, m) - lo) / (hi - lo)
            total += norm * w
        out.append(total)
    return out


def multi_pass_local_refine(
    seed_recommendations: Sequence[BuildRecommendation],
    *,
    evaluate_fn: Callable[[list[str]], BuildRecommendation | None],
    candidate_pool_ids: Sequence[str],
    iterations: int = 2,
    elite_width: int = 6,
) -> list[BuildRecommendation]:
    """Iterative k-pass single-item swap local search inspired by wildrift_optimizer.search.refine_search."""
    elite = list(seed_recommendations[:elite_width])
    best_by_key: dict[tuple[str, ...], BuildRecommendation] = {
        tuple(sorted(r.item_ids)): r for r in elite
    }
    pool_list = list(candidate_pool_ids)

    for _ in range(max(0, iterations)):
        improved = False
        proposals: list[BuildRecommendation] = []
        for rec in elite:
            current = list(rec.item_ids)
            current_set = set(current)
            for idx, old_id in enumerate(current):
                for cand_id in pool_list:
                    if cand_id in current_set:
                        continue
                    trial = [*current[:idx], cand_id, *current[idx + 1 :]]
                    key = tuple(sorted(trial))
                    if key in best_by_key:
                        continue
                    cand_rec = evaluate_fn(trial)
                    if cand_rec is not None:
                        best_by_key[key] = cand_rec
                        proposals.append(cand_rec)
                        if cand_rec.score > rec.score:
                            improved = True
        elite = sorted(best_by_key.values(), key=lambda r: r.score, reverse=True)[:elite_width]
        if not proposals or not improved:
            break

    return sorted(best_by_key.values(), key=lambda r: r.score, reverse=True)


def lexicographic_rank_recommendations(
    recommendations: Sequence[BuildRecommendation],
    *,
    order: Sequence[str] = ("dps", "average_ehp", "ability_haste"),
    relative_tolerance: float = 0.03,
) -> list[BuildRecommendation]:
    """Rank builds lexicographically, promoting secondary metrics when primary values tie within tolerance."""
    if not recommendations:
        return []
    tol = max(0.0, min(0.5, float(relative_tolerance)))

    def _val(rec: BuildRecommendation, metric: str) -> float:
        if metric == "dps":
            return rec.simulation.dps
        if metric == "total_damage":
            return rec.simulation.totals.total
        if metric == "damage_per_1000g":
            return (
                (rec.simulation.totals.total / rec.total_gold_cost) * 1000.0
                if rec.total_gold_cost > 0
                else 0.0
            )
        if metric == "gold_saved":
            return max(0.0, 20000.0 - rec.total_gold_cost)
        return float(getattr(rec, metric, 0.0))

    max_per_metric = {m: max(1e-9, max(_val(r, m) for r in recommendations)) for m in order}

    def _sort_key(rec: BuildRecommendation) -> tuple[float, ...]:
        parts: list[float] = []
        for idx, metric in enumerate(order):
            raw = _val(rec, metric)
            if idx < len(order) - 1 and tol > 0.0:
                bucket_size = max(1e-9, max_per_metric[metric] * tol)
                parts.append(round(raw / bucket_size))
            else:
                parts.append(raw)
        return tuple(parts)

    return sorted(recommendations, key=_sort_key, reverse=True)
