"""Draft Optimizer tab helpers (M4.1): validation, engine calls, comparison and presentation.

Everything here is a thin layer over ``wr_damage_lab.draft``: the engine is the only scoring and
search implementation. Explanations are built only from what the evaluator returns
(dimension scores, weights, values, explanations and evidence statuses); nothing is inferred.
No Streamlit imports, so the module is unit-testable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Literal

import pandas as pd

from wr_damage_lab.draft import (
    POSITIONS,
    ChampionDraftTraits,
    DraftDataProvenance,
    DraftOption,
    DraftRequest,
    Evidence,
    HeuristicScore,
    beam_search,
    draft_data_provenance,
    exhaustive_search,
    generate_candidates,
    load_draft_traits,
    load_heuristics,
    score_composition,
)

POSITION_LABELS: dict[str, str] = {
    "baron": "Baron", "jungle": "Jungle", "mid": "Mid", "dragon": "Dragon", "support": "Support",
}

# Display order of dimensions in tables (engine ids).
DIMENSION_ORDER: tuple[str, ...] = (
    "position_fit", "damage_mix", "frontline", "hard_cc", "engage", "peel_vs_engage",
    "sustained_vs_frontline", "peel_vs_dive", "lockdown_vs_mobility", "escape_vs_pick",
    "utility", "damage_threat", "scaling",
)


def enemy_rules_dataframe(score: HeuristicScore) -> pd.DataFrame:
    """Every enemy-responsive rule for this draft: condition, what was observed, contribution."""
    return pd.DataFrame([{
        "Rule": r.label, "Active": "yes" if r.triggered else "no", "Condition": r.condition,
        "Observed in enemy": r.observed,
        "Contribution": f"scored ({r.dimension})" if r.contribution == "scored" else "advisory, 0 points",
        "Explanation": r.explanation, "Evidence": ", ".join(e.value for e in r.evidence),
        "Confidence": confidence(r.evidence),
    } for r in score.analysis.enemy_rules])

# Presentation rule (D-018): a dimension's confidence is the weakest evidence it uses.
CONFIDENCE_BY_EVIDENCE: dict[Evidence, tuple[int, str]] = {
    Evidence.OFFICIAL: (4, "High: official Tencent data (champion-select design ratings, not measured statistics)"),
    Evidence.VERIFIED: (3, "Reviewed: ability effect checked against quoted official text (AI review, not yet human-confirmed)"),
    Evidence.DERIVED: (2, "Medium: derived from official text by a documented keyword rule"),
    Evidence.ASSUMED: (1, "Low: project classification or assumption"),
    Evidence.UNKNOWN: (0, "None: no data; not scored"),
}

KNOWN_LIMITATIONS: tuple[str, ...] = (
    "Hard crowd control and mobility come from ability-level reviews of the official texts (all 720 abilities; "
    "an AI review, not yet human-confirmed). Engage, peel and reliability grades are assumed judgements. "
    "Slows, shields and heals are still keyword matches (derived). (D24, D-019)",
    "Damage, durability and utility are Tencent's 1-3 champion-select design ratings: official, but not "
    "measured competitive statistics. (D24)",
    "Combat styles (used by the sustained-damage rule) are assumed project classifications. Scaling is "
    "unknown and not scored. (D24)",
    "Count dimensions use diminishing returns, not caps, so ties are rarer, but drafts with identical inputs still "
    "tie. Tied drafts are listed alphabetically; that order is not a preference. (D25, D-021)",
    "Weights and targets are assumptions, not calibrated on match results. No matchup or counter-pick "
    "statistics are used. (D25)",
    "Search covers only the top candidates per open position (reduced sets). Exhaustive search is exact over "
    "those sets; beam search can miss the best draft. (D26)",
)


@dataclass
class DraftValidation:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


@dataclass
class DraftRun:
    """One Draft Optimizer run: the engine result plus presentation metadata."""

    mode: Literal["search", "score_only"]
    method: str
    options: list[DraftOption]
    candidates: dict[str, list[str]]
    evaluated: int
    seconds: float
    tied_at_top: int
    allies: dict[str, str]
    enemy: dict[str, str]
    label: str


def champion_options(traits: dict[str, ChampionDraftTraits]) -> list[str]:
    """Champion ids sorted by display name (for select boxes)."""
    return sorted(traits, key=lambda c: (traits[c].display_name.lower(), c))


def clean_picks(raw: dict[str, str | None]) -> dict[str, str]:
    """Drop open positions (None / empty) and keep the engine's position order."""
    return {p: raw[p] for p in POSITIONS if raw.get(p)}  # type: ignore[misc]


def validate_draft_inputs(
    allies: dict[str, str], enemy: dict[str, str], bans: list[str], traits: dict[str, ChampionDraftTraits],
) -> DraftValidation:
    """Check positions, champion ids, duplicates and pick/ban conflicts before calling the engine."""
    v = DraftValidation()
    for team, picks in (("Ally", allies), ("Enemy", enemy)):
        for pos, cid in picks.items():
            if pos not in POSITIONS:
                v.errors.append(f"{team} position '{pos}' is not one of: {', '.join(POSITIONS)}.")
            if cid not in traits:
                v.errors.append(f"{team} pick '{cid}' is not a known champion id.")
    for cid in bans:
        if cid not in traits:
            v.errors.append(f"Ban '{cid}' is not a known champion id.")
    if len(set(bans)) != len(bans):
        v.errors.append("A champion is banned twice.")

    def name(c: str) -> str:
        return traits[c].display_name if c in traits else c

    seen: dict[str, str] = {}
    for team, picks in (("ally", allies), ("enemy", enemy)):
        for pos, cid in picks.items():
            where = f"{team} {POSITION_LABELS.get(pos, pos)}"
            if cid in seen:
                v.errors.append(f"{name(cid)} is picked twice ({seen[cid]} and {where}); each champion can be picked once.")
            else:
                seen[cid] = where
            if cid in bans:
                v.errors.append(f"{name(cid)} is banned but also picked ({where}).")
    if v.errors:
        return v
    for team, picks in (("Ally", allies), ("Enemy", enemy)):
        for pos, cid in picks.items():
            if not traits[cid].plays(pos):
                listed = ", ".join(POSITION_LABELS[p] for p in traits[cid].positions)
                v.warnings.append(
                    f"{team} {name(cid)} is off-position in {POSITION_LABELS[pos]} (official positions: {listed}); "
                    "the position-fit dimension is lowered."
                )
    if len(allies) == 5:
        v.warnings.append("All five ally positions are filled: the draft is scored, not searched.")
    if 0 < len(enemy) < 5:
        v.warnings.append(
            f"Enemy draft is incomplete ({len(enemy)}/5). Enemy-response rules use only the known enemy picks."
        )
    if not enemy:
        v.warnings.append("No enemy picks: enemy-response dimensions (peel, sustained damage) stay inactive.")
    return v


@lru_cache(maxsize=32)
def _run_cached(
    allies: tuple[tuple[str, str], ...], enemy: tuple[tuple[str, str], ...], bans: tuple[str, ...],
    method: str, candidates: int, beam_width: int, results: int, allow_off_position: bool,
) -> DraftRun:
    traits = load_draft_traits()
    a, e = dict(allies), dict(enemy)
    label = str(load_heuristics()["label"])
    if len(a) == 5:
        score = score_composition(a, traits, enemy_members=e or None)
        return DraftRun("score_only", "score only", [DraftOption(picks={}, score=score)], {}, 1, 0.0, 1, a, e, label)
    req = DraftRequest(enemy=e, allies=a, bans=set(bans), candidates_per_position=candidates,
                       beam_width=beam_width, results=results, allow_off_position=allow_off_position)
    cands = generate_candidates(req, traits)
    empty = [p for p, cs in cands.items() if not cs]
    if empty:
        raise ValueError(
            "No eligible champions remain for: " + ", ".join(POSITION_LABELS[p] for p in empty)
            + ". Remove bans, or allow off-position candidates."
        )
    search = exhaustive_search if method == "exhaustive" else beam_search
    res = search(req, traits, cands)
    return DraftRun("search", res.method, res.options, res.candidates, res.evaluated, res.seconds,
                    res.tied_at_top, a, e, res.label)


def run_ui_draft(
    allies: dict[str, str], enemy: dict[str, str], bans: list[str], *, method: str = "exhaustive",
    candidates: int = 6, beam_width: int = 25, results: int = 5, allow_off_position: bool = False,
) -> DraftRun:
    """Validate-free engine call; identical requests reuse the cached run (no recomputation)."""
    if method not in ("exhaustive", "beam"):
        raise ValueError(f"unknown search method {method!r}")
    return _run_cached(
        tuple(sorted(allies.items())), tuple(sorted(enemy.items())), tuple(sorted(set(bans))),
        method, int(candidates), int(beam_width), int(results), bool(allow_off_position),
    )


def full_picks(run: DraftRun, option: DraftOption) -> dict[str, str]:
    merged = {**run.allies, **option.picks}
    return {p: merged[p] for p in POSITIONS if p in merged}


def rank_labels(options: list[DraftOption]) -> list[str]:
    """Competition ranking on the engine's 2-decimal score; ties share a rank marked with '='."""
    values = [o.score.value for o in options]
    labels: list[str] = []
    for v in values:
        rank = 1 + sum(1 for w in values if w > v)
        labels.append(f"={rank}" if values.count(v) > 1 else str(rank))
    return labels


def confidence(evidence: list[Evidence]) -> str:
    return min((CONFIDENCE_BY_EVIDENCE[e] for e in evidence), key=lambda x: x[0])[1]


def dimension_contributions(score: HeuristicScore) -> pd.DataFrame:
    """Per-dimension breakdown from the evaluator; ``points`` sum to the overall score."""
    dims = {d.id: d for d in score.analysis.dimensions}
    active_w = sum(d.weight for d in dims.values() if d.active and d.weight > 0)
    rows = []
    for dim_id in DIMENSION_ORDER:
        d = dims[dim_id]
        pts = 100.0 * d.weight * (d.score or 0.0) / active_w if d.active and active_w else None
        rows.append({
            "id": d.id, "Dimension": d.label,
            "Score (0-1)": d.score, "Weight": d.weight if d.active else 0.0,
            "Points": None if pts is None else round(pts, 2),
            "Status": "scored" if d.active else ("unknown" if Evidence.UNKNOWN in d.evidence else "not triggered"),
            "Value": d.value, "Reason (from evaluator)": d.explanation,
            "Evidence": ", ".join(e.value for e in d.evidence), "Confidence": confidence(d.evidence),
        })
    return pd.DataFrame(rows)


def comparison_dataframe(run: DraftRun, indices: list[int], traits: dict[str, ChampionDraftTraits]) -> pd.DataFrame:
    """Side-by-side: picks per position, overall score, then each dimension's points (score)."""
    ranks = rank_labels(run.options)
    cols: dict[str, list[object]] = {"Row": []}
    rows: list[str] = ["Rank", "Overall score"] + [POSITION_LABELS[p] for p in POSITIONS]
    contribs = {i: dimension_contributions(run.options[i].score).set_index("id") for i in indices}
    first = contribs[indices[0]]
    rows += list(first["Dimension"])
    cols["Row"] = rows  # type: ignore[assignment]
    for i in indices:
        opt = run.options[i]
        picks = full_picks(run, opt)
        c = contribs[i]
        vals: list[object] = [ranks[i], f"{opt.score.value:.2f}"]
        vals += [traits[picks[p]].display_name + (" (fixed)" if p in run.allies else "") if p in picks else "open"
                 for p in POSITIONS]
        for dim_id in first.index:
            r = c.loc[dim_id]
            vals.append(r["Status"] if r["Points"] is None or pd.isna(r["Points"])
                        else f"{r['Points']:.2f} pts ({r['Score (0-1)']:.2f}) · {r['Value']}")
        cols[f"Draft #{i + 1}"] = vals
    return pd.DataFrame(cols)


def explain_difference(run: DraftRun, i: int, j: int, traits: dict[str, ChampionDraftTraits]) -> list[str]:
    """Why draft i scores differently from draft j, using only the evaluator's dimension points."""
    a, b = run.options[i], run.options[j]
    ca = dimension_contributions(a.score).set_index("id")
    cb = dimension_contributions(b.score).set_index("id")
    pa, pb = full_picks(run, a), full_picks(run, b)
    swaps = [f"{POSITION_LABELS[p]}: {traits[pa[p]].display_name} vs {traits[pb[p]].display_name}"
             for p in POSITIONS if pa.get(p) != pb.get(p)]
    out = [f"Draft #{i + 1} vs Draft #{j + 1}: " + ("; ".join(swaps) if swaps else "same picks") + "."]
    diffs = []
    same_points_other_values = []
    for dim_id in ca.index:
        x, y = ca.loc[dim_id, "Points"], cb.loc[dim_id, "Points"]
        if pd.isna(x) and pd.isna(y):
            continue
        dx = (0.0 if pd.isna(x) else float(x)) - (0.0 if pd.isna(y) else float(y))
        if abs(dx) >= 0.005:
            diffs.append((dx, ca.loc[dim_id, "Dimension"], ca.loc[dim_id, "Value"], cb.loc[dim_id, "Value"]))
        elif ca.loc[dim_id, "Value"] != cb.loc[dim_id, "Value"]:
            same_points_other_values.append(
                f"{ca.loc[dim_id, 'Dimension']}: values differ (#{i + 1}: {ca.loc[dim_id, 'Value']}; "
                f"#{j + 1}: {cb.loc[dim_id, 'Value']}) but both score {float(ca.loc[dim_id, 'Score (0-1)']):.2f}, "
                "so the evaluator does not separate them."
            )
    delta = round(a.score.value - b.score.value, 2)
    if delta == 0:
        if diffs:
            out.append("Overall scores are tied: the dimension differences below cancel out in the weighted total.")
        else:
            out.append("Overall scores are tied and every dimension scores the same. The evaluator has no evidence "
                       "separating these drafts; their order is alphabetical, not a preference.")
            out.extend(same_points_other_values)
    else:
        better = i if delta > 0 else j
        out.append(f"Draft #{better + 1} scores {abs(delta):.2f} points higher overall.")
    for dx, label, va, vb in sorted(diffs, key=lambda t: -abs(t[0])):
        lead = i if dx > 0 else j
        out.append(f"{label}: Draft #{lead + 1} +{abs(dx):.2f} pts (#{i + 1}: {va}; #{j + 1}: {vb}).")
    if delta != 0 or diffs:
        out.extend(same_points_other_values)
    return out


def team_traits_dataframe(picks: dict[str, str], traits: dict[str, ChampionDraftTraits]) -> pd.DataFrame:
    """The evaluator's inputs for one draft, with their evidence statuses."""
    rows = []
    for pos, cid in picks.items():
        t = traits[cid]
        rows.append({
            "Position": POSITION_LABELS[pos], "Champion": t.display_name,
            "Official positions": ", ".join(POSITION_LABELS[p] for p in t.positions),
            "Damage / Durability / Utility (official 1-3 ratings)": f"{t.damage_rating} / {t.durability_rating} / {t.utility_rating}",
            f"Hard-CC abilities ({t.hard_cc_status})": "; ".join(
                f"{s.upper()}: {', '.join(d)}" for s, d in sorted(t.hard_cc_detail.items()))
            or ("none (reviewed)" if t.hard_cc_status == "verified" else "none found"),
            f"Engage tools ({t.engage_status})": t.engage_tools,
            "Magic damage share (derived)": f"{t.magical_share:.0%}",
            "Combat style (assumed)": t.combat_style.replace("_", " "),
        })
    return pd.DataFrame(rows)


def data_transparency() -> DraftDataProvenance:
    return draft_data_provenance()


__all__ = [
    "CONFIDENCE_BY_EVIDENCE",
    "DIMENSION_ORDER",
    "enemy_rules_dataframe",
    "KNOWN_LIMITATIONS",
    "POSITION_LABELS",
    "DraftRun",
    "DraftValidation",
    "champion_options",
    "clean_picks",
    "comparison_dataframe",
    "confidence",
    "data_transparency",
    "dimension_contributions",
    "explain_difference",
    "full_picks",
    "rank_labels",
    "run_ui_draft",
    "team_traits_dataframe",
    "validate_draft_inputs",
]
