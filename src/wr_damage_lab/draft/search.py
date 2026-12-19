"""Draft search: fill open positions to maximise the heuristic composition score.

Candidate generation: for each open position, champions whose official positions include it
(optionally any champion), excluding bans and champions already picked by either team. Each
candidate is ranked by the score of the fixed allies plus that candidate alone; the top
``candidates_per_position`` are kept (the reduced set).

* ``exhaustive``: every combination of the reduced sets (exact optimum over the reduced sets).
* ``beam``: positions are filled one by one, keeping the best ``beam_width`` partial drafts.

``benchmark`` compares the two on the same reduced sets.
"""

from __future__ import annotations

from dataclasses import dataclass
import itertools
import time
from typing import Literal

from pydantic import BaseModel, Field

from wr_damage_lab.draft.composition import HeuristicScore, analyze, load_heuristics, score_composition, _total
from wr_damage_lab.draft.traits import POSITIONS, ChampionDraftTraits


class DraftRequest(BaseModel):
    enemy: dict[str, str] = Field(default_factory=dict, description="position -> champion id (0-5 picks)")
    allies: dict[str, str] = Field(default_factory=dict, description="fixed own picks, position -> champion id")
    bans: set[str] = Field(default_factory=set)
    open_positions: list[str] | None = Field(None, description="default: every position without an ally pick")
    candidates_per_position: int = Field(8, ge=1, le=40)
    beam_width: int = Field(25, ge=1, le=5000)
    allow_off_position: bool = False
    results: int = Field(5, ge=1, le=50)


class DraftOption(BaseModel):
    picks: dict[str, str]
    score: HeuristicScore


class DraftResult(BaseModel):
    method: Literal["exhaustive", "beam"]
    label: str
    options: list[DraftOption]
    candidates: dict[str, list[str]]
    evaluated: int
    seconds: float
    tied_at_top: int = Field(description="Evaluated drafts sharing the best score; their order is alphabetical, not a preference.")


def _open_positions(req: DraftRequest) -> list[str]:
    opens = req.open_positions or [p for p in POSITIONS if p not in req.allies]
    bad = [p for p in opens if p not in POSITIONS or p in req.allies]
    if bad:
        raise ValueError(f"invalid open positions {bad}")
    return opens


def generate_candidates(req: DraftRequest, traits: dict[str, ChampionDraftTraits]) -> dict[str, list[str]]:
    taken = set(req.allies.values()) | set(req.enemy.values()) | set(req.bans)
    enemy = analyze(req.enemy, traits) if req.enemy else None
    out: dict[str, list[str]] = {}
    for pos in _open_positions(req):
        pool = [c for c, t in traits.items() if c not in taken and (req.allow_off_position or t.plays(pos))]
        ranked = sorted(pool, key=lambda c: (-_total(analyze({**req.allies, pos: c}, traits, enemy=enemy)), c))
        out[pos] = ranked[: req.candidates_per_position]
    return out


def _finish(method: Literal["exhaustive", "beam"], scored: list[tuple[float, dict[str, str]]], req: DraftRequest,
            traits: dict[str, ChampionDraftTraits], cands: dict[str, list[str]], evaluated: int, t0: float) -> DraftResult:
    scored.sort(key=lambda x: (-x[0], sorted(x[1].items())))
    best = round(scored[0][0], 2) if scored else 0.0
    tied = sum(1 for v, _ in scored if round(v, 2) == best)
    options = [
        DraftOption(picks=picks, score=score_composition({**req.allies, **picks}, traits, enemy_members=req.enemy or None))
        for _, picks in scored[: req.results]
    ]
    return DraftResult(method=method, label=load_heuristics()["label"], options=options, candidates=cands,
                       evaluated=evaluated, seconds=round(time.perf_counter() - t0, 4), tied_at_top=tied)


def exhaustive_search(req: DraftRequest, traits: dict[str, ChampionDraftTraits],
                      candidates: dict[str, list[str]] | None = None) -> DraftResult:
    t0 = time.perf_counter()
    cands = candidates or generate_candidates(req, traits)
    enemy = analyze(req.enemy, traits) if req.enemy else None
    positions = list(cands)
    scored: list[tuple[float, dict[str, str]]] = []
    evaluated = 0
    for combo in itertools.product(*(cands[p] for p in positions)):
        if len(set(combo)) != len(combo):
            continue
        picks = dict(zip(positions, combo))
        evaluated += 1
        scored.append((_total(analyze({**req.allies, **picks}, traits, enemy=enemy)), picks))
    return _finish("exhaustive", scored, req, traits, cands, evaluated, t0)


def beam_search(req: DraftRequest, traits: dict[str, ChampionDraftTraits],
                candidates: dict[str, list[str]] | None = None) -> DraftResult:
    t0 = time.perf_counter()
    cands = candidates or generate_candidates(req, traits)
    enemy = analyze(req.enemy, traits) if req.enemy else None
    beam: list[tuple[float, dict[str, str]]] = [(0.0, {})]
    evaluated = 0
    for pos in cands:
        nxt: list[tuple[float, dict[str, str]]] = []
        for _, picks in beam:
            used = set(picks.values())
            for c in cands[pos]:
                if c in used:
                    continue
                new = {**picks, pos: c}
                evaluated += 1
                nxt.append((_total(analyze({**req.allies, **new}, traits, enemy=enemy)), new))
        nxt.sort(key=lambda x: (-x[0], sorted(x[1].items())))
        beam = nxt[: req.beam_width]
    return _finish("beam", beam, req, traits, cands, evaluated, t0)


@dataclass
class BenchmarkRow:
    exhaustive_best: float
    beam_best: float
    exhaustive_evaluated: int
    beam_evaluated: int
    exhaustive_seconds: float
    beam_seconds: float

    @property
    def gap(self) -> float:
        return round(self.exhaustive_best - self.beam_best, 6)


def benchmark(req: DraftRequest, traits: dict[str, ChampionDraftTraits]) -> BenchmarkRow:
    """Run both searches on the same reduced candidate sets."""
    cands = generate_candidates(req, traits)
    ex = exhaustive_search(req, traits, cands)
    bm = beam_search(req, traits, cands)
    return BenchmarkRow(ex.options[0].score.value, bm.options[0].score.value, ex.evaluated, bm.evaluated,
                        ex.seconds, bm.seconds)
