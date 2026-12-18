"""Multi-objective normalization, lexicographic ranking, and non-dominated Pareto filtering.

Incorporates multi-objective and Pareto frontier concepts from ``wildrift_optimizer``
directly onto ``WRCalculator``'s BuildRecommendation and ParetoPoint models.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from wr_damage_lab.optimizer.models import BuildRecommendation, ParetoPoint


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
