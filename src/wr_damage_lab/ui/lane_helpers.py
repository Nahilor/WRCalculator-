"""Pure helpers for the Lane Counter-Pick mode (no Streamlit import; unit-tested).

The lane engine (``wr_damage_lab.draft.lane``) is the only evaluator: these helpers validate input,
memoise engine calls and lay out its factors, notes and confidence without adding judgements.
"""

from __future__ import annotations

from functools import lru_cache

import pandas as pd

from wr_damage_lab.draft import POSITIONS, ChampionDraftTraits, load_draft_traits
from wr_damage_lab.draft.lane import LanePreferences, LaneRequest, LaneResult, LaneMatchup, recommend_counter_picks
from wr_damage_lab.ui.draft_helpers import CONFIDENCE_BY_EVIDENCE, POSITION_LABELS, DraftValidation, confidence

PREFERENCE_LABELS: dict[str, str] = {
    "aggressive": "Aggressive lane pressure",
    "safe": "Safe lane",
    "early": "Strong early game",
    "late": "Stronger later (kit level curve only; items not modelled)",
    "easy": "Easy to execute",
}


def validate_lane_inputs(position: str | None, enemy: str | None, pool: list[str] | None, unavailable: list[str],
                         traits: dict[str, ChampionDraftTraits], *, use_pool: bool) -> DraftValidation:
    v = DraftValidation()
    if position not in POSITIONS:
        v.errors.append("Choose your lane.")
    if not enemy:
        v.errors.append("Choose the enemy champion in your lane.")
    elif enemy not in traits:
        v.errors.append(f"Unknown enemy champion: {enemy}.")
    elif position in POSITIONS and not traits[enemy].plays(str(position)):
        v.warnings.append(f"{traits[enemy].display_name} does not list {POSITION_LABELS[str(position)]} as an official "
                          "position; the assessment still runs.")
    if enemy and enemy in unavailable:
        v.errors.append("The enemy laner is also listed as banned or picked.")
    if use_pool:
        if not pool:
            v.errors.append("Your champion pool is empty: add champions or choose the entire roster.")
        else:
            bad = sorted(c for c in pool if c not in traits)
            if bad:
                v.errors.append(f"Unknown champions in the pool: {', '.join(bad)}.")
            if enemy in pool:
                v.warnings.append("The enemy laner is in your pool; it is skipped (no mirror assessment).")
            gone = [traits[c].display_name for c in pool if c in unavailable]
            if gone:
                v.warnings.append("Banned or picked, so skipped: " + ", ".join(gone) + ".")
    return v


@lru_cache(maxsize=32)
def _run_cached(position: str, enemy: str, pool: tuple[str, ...] | None, unavailable: tuple[str, ...],
                prefs: tuple[str, ...], results: int, compare: int, off: bool) -> LaneResult:
    req = LaneRequest(position=position, enemy=enemy, pool=list(pool) if pool is not None else None,
                      unavailable=set(unavailable), preferences=LanePreferences(**{p: True for p in prefs}),
                      allow_off_position=off, results=results, compare_outside_pool=compare)
    return recommend_counter_picks(req, load_draft_traits())


def run_ui_lane(position: str, enemy: str, pool: list[str] | None, unavailable: list[str], prefs: list[str], *,
                results: int = 10, compare_outside_pool: int = 0, allow_off_position: bool = False) -> LaneResult:
    """Memoised engine call; arguments are normalised so equal requests share one result."""
    return _run_cached(position, enemy, tuple(sorted(pool)) if pool is not None else None, tuple(sorted(unavailable)),
                       tuple(sorted(prefs)), results, compare_outside_pool if pool is not None else 0,
                       allow_off_position)


def score_rank_labels(values: list[float]) -> list[str]:
    """Competition ranks on the 2-decimal lane score; ties share a rank marked with '='."""
    return [f"={1 + sum(w > v for w in values)}" if values.count(v) > 1 else str(1 + sum(w > v for w in values))
            for v in values]


def lane_ranking_dataframe(result: LaneResult, traits: dict[str, ChampionDraftTraits]) -> pd.DataFrame:
    ms = result.recommendations
    ranks = score_rank_labels([m.score for m in ms])
    return pd.DataFrame([{
        "Rank": r, "Champion": traits[m.candidate].display_name, "Lane score (0-100)": m.score,
        "Availability": "In your pool" if m.in_pool else "Comparison only",
        "Advantages": len(m.advantages), "Vulnerabilities": len(m.vulnerabilities),
        "Confidence": m.confidence.level, "Difficulty (official 1-3)": m.difficulty,
    } for r, m in zip(ranks, ms)])


def lane_factor_dataframe(m: LaneMatchup) -> pd.DataFrame:
    active = [f for f in m.factors if f.active]
    wsum = sum(f.weight for f in active) or 1.0
    return pd.DataFrame([{
        "Dimension": f.label,
        "Status": "scored" if f.active else ("unknown" if f.value == "unknown" else "not applicable"),
        "Score (0-1, 0.5 even)": f.score, "Weight": f.weight,
        "Points": round(100 * f.weight * (f.score or 0.0) / wsum, 2) if f.active else None,
        "Value": f.value, "Reason (from evaluator)": f.explanation,
        "Evidence": ", ".join(e.value for e in f.evidence), "Confidence": confidence(f.evidence),
    } for f in m.factors])


def lane_explanation(m: LaneMatchup, traits: dict[str, ChampionDraftTraits]) -> dict[str, list[str]]:
    """Every section is taken from the evaluator's own factors and counter notes."""
    cn, en = traits[m.candidate].display_name, traits[m.enemy].display_name
    why = m.advantages[:3] or [f"No dimension favours {cn} by a clear margin; the score reflects small edges."]
    return {
        "Why this pick": why,
        f"What {cn} punishes": [n.text for n in m.counters if n.kind == "punishes"] or ["No documented counter rule fires."],
        f"{en} mechanics that threaten {cn}": [n.text for n in m.counters if n.kind == "threatened_by"]
        or ["No documented counter rule fires."],
        "Where it is vulnerable": m.vulnerabilities or ["No dimension is clearly unfavourable."],
        "Depends on execution or conditions": m.conditions or ["No skillshot or conditional crowd control recorded."],
        "Confidence and evidence coverage": [f"{m.confidence.level} (never High: uncalibrated heuristic). "
                                             f"{m.confidence.coverage:.0%} of this lane's dimensions could be scored.",
                                             *m.confidence.reasons],
        "Team value (not in the lane score)": [m.team_value_note],
    }


__all__ = [
    "CONFIDENCE_BY_EVIDENCE",
    "PREFERENCE_LABELS",
    "lane_explanation",
    "lane_factor_dataframe",
    "lane_ranking_dataframe",
    "score_rank_labels",
    "run_ui_lane",
    "validate_lane_inputs",
]
