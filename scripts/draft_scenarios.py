"""Draft-score scenario report: saturation and enemy responsiveness (D25, D27).

Runs N seeded random enemy drafts with an empty ally side (exhaustive search, C candidates per
position) and prints how often each champion is in the top draft, the tie statistics and the
score spread. Used for before/after comparisons of composition-scoring changes.

    uv run python scripts/draft_scenarios.py [--runs 40] [--candidates 4] [--json out.json]
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
import random
import statistics

from wr_damage_lab.draft import POSITIONS, DraftRequest, exhaustive_search, load_draft_traits, score_composition


def random_enemy(rng: random.Random, traits: dict) -> dict[str, str]:  # type: ignore[type-arg]
    used: set[str] = set()
    out: dict[str, str] = {}
    for p in POSITIONS:
        c = rng.choice(sorted(c for c, t in traits.items() if t.plays(p) and c not in used))
        used.add(c)
        out[p] = c
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=40)
    ap.add_argument("--candidates", type=int, default=4)
    ap.add_argument("--json")
    a = ap.parse_args()
    traits = load_draft_traits()
    top: Counter[str] = Counter()
    ties, best, spread, distinct = [], [], [], set()
    for seed in range(a.runs):
        enemy = random_enemy(random.Random(seed), traits)
        res = exhaustive_search(DraftRequest(enemy=enemy, candidates_per_position=a.candidates, results=10), traits)
        o = res.options[0]
        distinct.add(tuple(sorted(o.picks.items())))
        top.update(f"{c} ({p})" for p, c in o.picks.items())
        ties.append(res.tied_at_top)
        best.append(o.score.value)
        spread.append(o.score.value - res.options[-1].score.value)
    fixed = {
        "engage_tanks": {"baron": "malphite", "jungle": "amumu", "mid": "galio", "dragon": "jinx", "support": "leona"},
        "all_physical": {"baron": "darius", "jungle": "lee_sin", "mid": "zed", "dragon": "jinx", "support": "pyke"},
        "enchanters": {"baron": "kennen", "jungle": "lillia", "mid": "lux", "dragon": "ezreal", "support": "soraka"},
    }
    fixed_scores = {k: score_composition(v, traits).value for k, v in fixed.items()}
    fixed_scores.update({f"{k}_vs_{e}": score_composition(v, traits, enemy_members=fixed[e]).value
                         for k, v in fixed.items() for e in fixed if e != k})
    report = {
        "runs": a.runs, "candidates": a.candidates,
        "distinct_top_drafts": len(distinct),
        "top_draft_members": top.most_common(10),
        "tied_at_top": {"median": statistics.median(ties), "max": max(ties), "runs_with_ties": sum(t > 1 for t in ties)},
        "best_score": {"min": min(best), "median": statistics.median(best), "max": max(best),
                       "at_100": sum(b >= 99.99 for b in best)},
        "top10_spread_median": round(statistics.median(spread), 2),
        "fixed_compositions": fixed_scores,
    }
    print(json.dumps(report, indent=1))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1)


if __name__ == "__main__":
    main()
