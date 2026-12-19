"""Pure helpers for the Best Next Pick mode (no Streamlit import; unit-tested)."""

from __future__ import annotations

from functools import lru_cache

import pandas as pd

from wr_damage_lab.draft import ChampionDraftTraits, load_draft_traits
from wr_damage_lab.draft.next_pick import Candidate, DraftState, EnemyPick, NextPickResult, recommend_next_pick, validate_state
from wr_damage_lab.ui.draft_helpers import DraftValidation
from wr_damage_lab.ui.lane_helpers import score_rank_labels

PRIORITY_LABELS = {"balanced": "Balanced", "lane": "Lane priority", "teamfight": "Teamfight",
                   "counter": "Counter-pick", "scaling": "Scaling (limited: kit level curve only)"}
PHASE_LABELS = {"auto": "Auto (from revealed enemy picks)", "early": "Early pick", "mid": "Middle pick", "late": "Late pick"}


def build_state(allies: dict[str, str | None], enemies: list[tuple[str | None, str | None]], bans: list[str],
                my_position: str | None, pool: list[str] | None, phase: str) -> DraftState:
    return DraftState(
        allies={p: c for p, c in allies.items() if c},
        enemies=[EnemyPick(champion=c, position=p or None) for c, p in enemies if c],
        bans=set(bans), my_position=my_position or None, pool=pool, phase=phase)  # type: ignore[arg-type]


def check_state(state: DraftState, traits: dict[str, ChampionDraftTraits], *, pool_mode: bool) -> DraftValidation:
    v = DraftValidation()
    if pool_mode and not state.pool:
        v.errors.append("Your champion pool is empty: add champions or choose the entire roster.")
    try:
        v.warnings.extend(validate_state(state, traits))
    except ValueError as exc:
        v.errors.extend(str(exc).split("; "))
    return v


@lru_cache(maxsize=16)
def _run(state_json: str, priority: str, results: int) -> NextPickResult:
    return recommend_next_pick(DraftState.model_validate_json(state_json), load_draft_traits(), priority=priority,
                               results=results)


def run_ui_next_pick(state: DraftState, priority: str, results: int = 8) -> NextPickResult:
    """Memoised engine call keyed on the normalised state."""
    norm = state.model_copy(update={"bans": set(sorted(state.bans)),
                                    "pool": sorted(state.pool) if state.pool is not None else None})
    return _run(norm.model_dump_json(), priority, results)


def _p(c: Candidate, pid: str) -> float | None:
    return next((p.score for p in c.perspectives if p.id == pid), None)


def next_pick_ranking_dataframe(res: NextPickResult, traits: dict[str, ChampionDraftTraits]) -> pd.DataFrame:
    ranks = score_rank_labels([c.score for c in res.candidates])
    return pd.DataFrame([{
        "Rank": r, "Champion": traits[c.champion].display_name, "Position": c.position,
        "Next-pick score (0-100)": c.score, "Team value": _p(c, "team"),
        "Lane counter": _p(c, "lane"), "Strategic counter": _p(c, "strategic"),
        "Blind lane safety": _p(c, "blind_safety"), "Flexibility": _p(c, "flexibility"),
        "Confidence": c.confidence.level, "Coverage": f"{c.coverage.coverage:.0%}",
    } for r, c in zip(ranks, res.candidates)])


def perspective_dataframe(c: Candidate) -> pd.DataFrame:
    return pd.DataFrame([{
        "Perspective": p.label, "Score (0-100)": p.score, "Weight": p.weight,
        "Status": "scored" if p.score is not None else "unknown (left out, not counted as low)",
        "Detail": p.detail, "Evidence": ", ".join(e.value for e in p.evidence),
    } for p in c.perspectives])


def evidence_dataframe(c: Candidate) -> pd.DataFrame:
    labels = {"official": "Official source data", "verified": "AI-reviewed against quoted official text (not human-confirmed)",
              "derived": "Derived (keywords, simulation)", "assumed": "Assumed (project judgement)", "unknown": "Unknown"}
    return pd.DataFrame([{"Evidence": labels.get(k, k), "Share of weighted inputs": f"{v:.0%}"}
                         for k, v in c.coverage.shares.items()])
