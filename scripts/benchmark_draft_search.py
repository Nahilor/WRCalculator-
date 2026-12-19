"""Benchmark beam search against exhaustive search on the same reduced candidate sets.

Usage:  uv run python scripts/benchmark_draft_search.py [--scenarios 30] [--k 6] [--beam 25] [--seed 7]

Scenarios are seeded random drafts: a full enemy team (one champion per position, each on an
official position) and 0-2 fixed ally picks. Exhaustive search is the exact optimum over the
reduced sets, so the gap (exhaustive best - beam best) is always >= 0.
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from wr_damage_lab.draft import POSITIONS, DraftRequest, benchmark, load_draft_traits  # noqa: E402


def scenario(rng: random.Random, traits: dict, n_allies: int) -> DraftRequest:  # type: ignore[type-arg]
    used: set[str] = set()
    enemy: dict[str, str] = {}
    for pos in POSITIONS:
        pool = sorted(c for c, t in traits.items() if t.plays(pos) and c not in used)
        enemy[pos] = rng.choice(pool)
        used.add(enemy[pos])
    allies: dict[str, str] = {}
    for pos in rng.sample(POSITIONS, n_allies):
        pool = sorted(c for c, t in traits.items() if t.plays(pos) and c not in used)
        allies[pos] = rng.choice(pool)
        used.add(allies[pos])
    return DraftRequest(enemy=enemy, allies=allies)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenarios", type=int, default=30)
    ap.add_argument("--k", type=int, default=6, help="candidates per position")
    ap.add_argument("--beam", type=int, default=25)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    traits = load_draft_traits()
    rng = random.Random(a.seed)
    rows = []
    for i in range(a.scenarios):
        req = scenario(rng, traits, n_allies=i % 3)
        req.candidates_per_position, req.beam_width = a.k, a.beam
        rows.append(benchmark(req, traits))
    gaps = [r.gap for r in rows]
    print(f"scenarios={len(rows)} k={a.k} beam={a.beam} seed={a.seed}")
    print(f"beam found the exhaustive optimum in {sum(g == 0 for g in gaps)}/{len(rows)} scenarios")
    print(f"gap (score points): mean {statistics.mean(gaps):.3f}, max {max(gaps):.3f}")
    print(f"evaluated: exhaustive mean {statistics.mean(r.exhaustive_evaluated for r in rows):.0f}, "
          f"beam mean {statistics.mean(r.beam_evaluated for r in rows):.0f}")
    print(f"seconds: exhaustive mean {statistics.mean(r.exhaustive_seconds for r in rows):.3f}, "
          f"beam mean {statistics.mean(r.beam_seconds for r in rows):.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
