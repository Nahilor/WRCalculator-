"""Best next pick (M4.3): which available champion adds the most as the next ally pick?

This module orchestrates the existing evaluators; it adds no champion knowledge of its own:

* **Team value**: ``composition.analyze`` (no enemy) on allies + candidate, averaged with the best
  completion of the remaining open positions found by ``search.beam_search``.
* **Lane counter**: ``lane.evaluate_matchup`` against the enemy *confirmed* at the candidate's
  position; unknown otherwise (never guessed).
* **Strategic counter**: the enemy-response dimensions of ``composition.analyze`` (D-021) that the
  revealed enemy picks activate. Advisory item rules are never credited to a champion.
* Early picks also weigh **flexibility** (official positions among open ones) and **blind-pick lane
  safety** (the candidate's lane assessments against every possible opponent).

The perspectives stay separate in the result and are combined by a weighted geometric mean, so one
disastrous perspective cannot be hidden by another excellent one. The output is a **heuristic
next-pick assessment**: never a win rate or a win probability. Weights: ``data/draft/next_pick.json``.
"""

from __future__ import annotations

from functools import lru_cache
import json
import math
import time
from typing import Any, Literal

from pydantic import BaseModel, Field

from wr_damage_lab.draft.composition import (
    CompositionAnalysis,
    EnemyRule,
    _total,
    analyze,
    load_heuristics,
)
from wr_damage_lab.draft.lane import LaneMatchup, LanePreferences, evaluate_matchup, kit_data_confidence
from wr_damage_lab.draft.search import DraftRequest, beam_search
from wr_damage_lab.draft.traits import POSITIONS, ChampionDraftTraits, Evidence, default_draft_data_dir

RESPONSE_DIMENSIONS = ("peel_vs_engage", "sustained_vs_frontline", "peel_vs_dive", "lockdown_vs_mobility", "escape_vs_pick")
TEAM_DIMENSION_IDS = ("position_fit", "damage_mix", "frontline", "hard_cc", "engage", "damage_threat", "utility")
Phase = Literal["early", "mid", "late"]


@lru_cache(maxsize=1)
def load_next_pick_config() -> dict[str, Any]:
    return json.loads((default_draft_data_dir() / "next_pick.json").read_text(encoding="utf-8"))  # type: ignore[no-any-return]


# ---- draft state -------------------------------------------------------------------------------


class EnemyPick(BaseModel):
    champion: str
    position: str | None = Field(None, description="None = position not confirmed")


class DraftState(BaseModel):
    """What is known in champion select. Positions of enemy picks may be unknown."""

    allies: dict[str, str] = Field(default_factory=dict, description="position -> champion (ally positions are known)")
    enemies: list[EnemyPick] = Field(default_factory=list)
    bans: set[str] = Field(default_factory=set)
    my_position: str | None = Field(None, description="position being picked now; None = any open ally position")
    pool: list[str] | None = Field(None, description="candidate pool; None = every available champion")
    phase: Literal["auto", "early", "mid", "late"] = "auto"

    def taken(self) -> set[str]:
        return set(self.allies.values()) | {e.champion for e in self.enemies}

    def open_positions(self) -> list[str]:
        return [p for p in POSITIONS if p not in self.allies]

    def enemy_known(self) -> dict[str, str]:
        return {e.position: e.champion for e in self.enemies if e.position}

    def enemy_unknown(self) -> list[str]:
        return [e.champion for e in self.enemies if not e.position]

    def resolved_phase(self) -> Phase:
        if self.phase != "auto":
            return self.phase
        n = len(self.enemies)
        return "early" if n <= 1 else "mid" if n <= 3 else "late"


def validate_state(state: DraftState, traits: dict[str, ChampionDraftTraits]) -> list[str]:
    """Raise ValueError on an impossible state; return warnings for unusual but valid ones."""
    errors: list[str] = []
    warnings: list[str] = []
    for p in state.allies:
        if p not in POSITIONS:
            errors.append(f"unknown ally position {p!r}")
    for e in state.enemies:
        if e.position is not None and e.position not in POSITIONS:
            errors.append(f"unknown enemy position {e.position!r}")
    names = [*state.allies.values(), *(e.champion for e in state.enemies), *state.bans, *(state.pool or [])]
    unknown = sorted({c for c in names if c not in traits})
    if unknown:
        errors.append(f"unknown champions: {unknown}")
    picks = [*state.allies.values(), *(e.champion for e in state.enemies)]
    dup = sorted({c for c in picks if picks.count(c) > 1})
    if dup:
        errors.append(f"picked twice: {dup}")
    banned_picks = sorted(set(picks) & state.bans)
    if banned_picks:
        errors.append(f"banned but also picked: {banned_picks}")
    if len(state.enemies) > 5:
        errors.append("the enemy team has more than 5 picks")
    known = [e.position for e in state.enemies if e.position]
    if len(known) != len(set(known)):
        errors.append("two enemy picks share one position")
    if not state.open_positions():
        errors.append("every ally position is already picked")
    if state.my_position is not None and (state.my_position not in POSITIONS or state.my_position in state.allies):
        errors.append(f"position {state.my_position!r} is not an open ally position")
    if errors:
        raise ValueError("; ".join(errors))
    for e in state.enemies:
        if e.position and e.champion in traits and not traits[e.champion].plays(e.position):
            warnings.append(f"{traits[e.champion].display_name} is not officially a {e.position} champion.")
    if state.pool is not None:
        gone = sorted(c for c in state.pool if c in state.taken() | state.bans)
        if gone:
            warnings.append("Pool champions already picked or banned: " + ", ".join(traits[c].display_name for c in gone) + ".")
    return warnings


def enemy_members(state: DraftState, traits: dict[str, ChampionDraftTraits]) -> dict[str, str]:
    """Enemy picks as a position map for ``analyze``.

    Unconfirmed picks are placed on free positions (their official ones first). The enemy analysis only
    reads position-independent facts (engage, mobility, frontline, damage split, CC), so this placement
    never feeds a lane matchup.
    """
    out = dict(state.enemy_known())
    for c in state.enemy_unknown():
        free = [p for p in POSITIONS if p not in out]
        out[next((p for p in free if traits[c].plays(p)), free[0])] = c
    return out


# ---- results -----------------------------------------------------------------------------------


class Perspective(BaseModel):
    id: str
    label: str
    score: float | None = Field(description="0-100; None = unknown")
    weight: float
    detail: str
    evidence: list[Evidence]


class Requirement(BaseModel):
    dimension: str
    have: float
    target: float
    text: str


class EvidenceCoverage(BaseModel):
    shares: dict[str, float] = Field(description="share of the weighted inputs per evidence status")
    unknown_perspectives: list[str]
    coverage: float = Field(description="share of the configured perspective weight that could be scored")


class NextPickConfidence(BaseModel):
    level: Literal["Low", "Medium"]
    reasons: list[str]


class Candidate(BaseModel):
    champion: str
    position: str
    other_positions: list[str]
    in_pool: bool
    score: float = Field(description="combined heuristic next-pick assessment, 0-100")
    preliminary: float
    shortlisted: bool
    perspectives: list[Perspective]
    team: CompositionAnalysis
    team_before: CompositionAnalysis | None
    strategic_rules: list[EnemyRule]
    lane: LaneMatchup | None
    possible_laners: list[str]
    blind_worst: list[tuple[str, float]] = Field(default_factory=list)
    completion: dict[str, str] = Field(default_factory=dict)
    completion_score: float | None = None
    requirements_after: list[Requirement] = Field(default_factory=list)
    coverage: EvidenceCoverage
    confidence: NextPickConfidence
    explanation: dict[str, list[str]] = Field(default_factory=dict)

    def perspective(self, pid: str) -> Perspective:
        return next(p for p in self.perspectives if p.id == pid)


class NextPickResult(BaseModel):
    label: str
    phase: Phase
    priority: str
    candidates: list[Candidate] = Field(description="shortlisted candidates, best first")
    others: list[Candidate] = Field(description="not shortlisted (stage-1 scores only)")
    requirements_now: list[Requirement]
    tied_at_top: int
    evaluated_pairs: int
    seconds: float
    warnings: list[str]


NEXT_PICK_WARNINGS = (
    "Heuristic next-pick assessment: rule-based, not a win rate or win probability, not calibrated on match results.",
    "No pick-rate, ban-rate or matchup statistics are used; enemy picks still to come are not predicted.",
    "Lane counters are scored only against an enemy confirmed in that position.",
)


# ---- helpers -----------------------------------------------------------------------------------


def _weights(priority: str, phase: Phase) -> dict[str, float]:
    cfg = load_next_pick_config()
    if priority not in cfg["priorities"]:
        raise ValueError(f"unknown priority {priority!r}; use one of {sorted(cfg['priorities'])}")
    w = {k: float(v) for k, v in cfg["priorities"][priority]["weights"].items()}
    ph = cfg["phases"][phase]
    for k, m in ph["multipliers"].items():
        w[k] = w.get(k, 0.0) * float(m)
    for k, a in ph["adds"].items():
        w[k] = w.get(k, 0.0) + float(a)
    return w


def combine(perspectives: list[Perspective]) -> float:
    """Weighted geometric mean of the scored perspectives (unknown ones are left out)."""
    floor = float(load_next_pick_config()["combination"]["floor"])
    known = [p for p in perspectives if p.score is not None and p.weight > 0]
    w = sum(p.weight for p in known)
    if not w:
        return 50.0
    return round(100.0 * math.exp(sum(p.weight * math.log(max(floor, p.score) / 100.0) for p in known) / w), 2)  # type: ignore[arg-type]


def requirements(team: CompositionAnalysis | None, size: int) -> list[Requirement]:
    """What a full five still needs, against the composition targets (heuristics.json)."""
    dims = load_heuristics()["dimensions"]
    units = load_next_pick_config()["requirements"]
    have = {"frontline": 0.0, "hard_cc": 0.0, "engage": 0.0, "utility": 0.0}
    if team is not None:
        have = {"frontline": float(team.frontline_points), "hard_cc": team.hard_cc_weighted,
                "engage": team.engage_weighted,
                "utility": float(_utility_points(team))}
    targets = {"frontline": dims["frontline"]["target_points"], "hard_cc": dims["hard_cc"]["target_abilities"],
               "engage": dims["engage"]["target_abilities"], "utility": dims["utility"]["target_points"]}
    out = [Requirement(dimension=k, have=round(have[k], 2), target=float(targets[k]),
                       text=f"{units[k]['unit']}: {have[k]:g} of {targets[k]} ({max(0.0, targets[k] - have[k]):g} still needed)")
           for k in targets if have[k] < targets[k]]
    if team is not None and size >= 2:
        lo, hi = dims["damage_mix"]["band"]
        if team.magical_share < lo:
            out.append(Requirement(dimension="damage_mix", have=team.magical_share, target=lo,
                                   text=f"magic damage: {team.magical_share:.0%} of the team's damage (aim for at least {lo:.0%})"))
        elif team.magical_share > hi:
            out.append(Requirement(dimension="damage_mix", have=team.magical_share, target=hi,
                                   text=f"physical damage: magic is {team.magical_share:.0%} (aim for at most {hi:.0%})"))
    return out


def _utility_points(team: CompositionAnalysis) -> int:
    d = team.dimension("utility")
    return int(d.value.split()[0]) if d.value and d.value.split()[0].isdigit() else 0


def _response_score(a: CompositionAnalysis) -> tuple[float | None, list[Evidence]]:
    act = [a.dimension(d) for d in RESPONSE_DIMENSIONS if a.dimension(d).active]
    if not act:
        return None, [Evidence.UNKNOWN]
    w = sum(d.weight for d in act)
    return 100.0 * sum(d.weight * (d.score or 0.0) for d in act) / w, sorted({e for d in act for e in d.evidence}, key=lambda x: x.value)


def _flexibility(c: str, state: DraftState, traits: dict[str, ChampionDraftTraits]) -> tuple[float, list[str]]:
    opens = [p for p in state.open_positions() if traits[c].plays(p)]
    return {0: 0.0, 1: 0.0, 2: 50.0}.get(len(opens), 100.0), opens


def _lane_opponents(position: str, state: DraftState, traits: dict[str, ChampionDraftTraits], cand: str) -> list[str]:
    taken = state.taken() | state.bans | {cand}
    return sorted(c for c, t in traits.items() if t.plays(position) and c not in taken)


def blind_safety(cand: str, position: str, state: DraftState, traits: dict[str, ChampionDraftTraits],
                 prefs: LanePreferences) -> tuple[float | None, list[tuple[str, float]]]:
    """Low percentile of the lane assessment against every possible opponent at this position."""
    opps = _lane_opponents(position, state, traits, cand)
    if not opps:
        return None, []
    scores = sorted((evaluate_matchup(cand, o, position, traits, preferences=prefs).score, o) for o in opps)
    q = float(load_next_pick_config()["search"]["blind_percentile"])
    k = min(len(scores) - 1, int(q * (len(scores) - 1)))
    return scores[k][0], [(o, s) for s, o in scores[:3]]


# ---- evaluation --------------------------------------------------------------------------------


def _stage1(c: str, p: str, state: DraftState, traits: dict[str, ChampionDraftTraits], enemy: CompositionAnalysis | None,
            before: CompositionAnalysis | None, w: dict[str, float], prefs: LanePreferences, phase: Phase) -> Candidate:
    members = {**state.allies, p: c}
    team = analyze(members, traits)
    with_enemy = analyze(members, traits, enemy=enemy) if enemy is not None else team
    persp: list[Perspective] = []
    team_now = _total(team)
    persp.append(Perspective(id="team", label="Team value", score=round(team_now, 2), weight=w["team"],
                             detail=f"Composition of the allies plus {traits[c].display_name}: {team_now:.1f}.",
                             evidence=sorted({e for d in team.dimensions if d.active for e in d.evidence}, key=lambda x: x.value)))
    lane: LaneMatchup | None = None
    known = state.enemy_known().get(p)
    if known:
        lane = evaluate_matchup(c, known, p, traits, preferences=prefs)
        persp.append(Perspective(id="lane", label="Lane counter", score=lane.score, weight=w["lane"],
                                 detail=f"Lane assessment against {traits[known].display_name}: {lane.score:.1f}.",
                                 evidence=sorted({e for f in lane.factors if f.active for e in f.evidence}, key=lambda x: x.value)))
    else:
        persp.append(Perspective(id="lane", label="Lane counter", score=None, weight=w["lane"],
                                 detail="No enemy confirmed in this position: lane matchup unknown.", evidence=[Evidence.UNKNOWN]))
    strat, ev = _response_score(with_enemy)
    persp.append(Perspective(
        id="strategic", label="Strategic counter", score=None if strat is None else round(strat, 2), weight=w["strategic"],
        detail=("No enemy-response rule is active for the revealed enemy picks." if strat is None else
                "Active response rules: " + ", ".join(r.label for r in with_enemy.enemy_rules if r.triggered and r.contribution == "scored") + "."),
        evidence=ev))
    if w.get("flexibility"):
        f, opens = _flexibility(c, state, traits)
        persp.append(Perspective(id="flexibility", label="Flexibility", score=f, weight=w["flexibility"],
                                 detail=f"Plays {len(opens)} open position(s): {', '.join(opens)}.", evidence=[Evidence.OFFICIAL]))
    pos_options = [q for q in state.open_positions() if traits[c].plays(q) and q != p]
    possible = [x for x in state.enemy_unknown() if traits[x].plays(p)]
    cand = Candidate(champion=c, position=p, other_positions=pos_options, in_pool=state.pool is None or c in state.pool,
                     score=0.0, preliminary=0.0, shortlisted=False, perspectives=persp, team=with_enemy, team_before=before,
                     strategic_rules=with_enemy.enemy_rules, lane=lane, possible_laners=possible,
                     coverage=EvidenceCoverage(shares={}, unknown_perspectives=[], coverage=0.0),
                     confidence=NextPickConfidence(level="Low", reasons=[]))
    cand.preliminary = cand.score = combine(persp)
    return cand


def _stage2(cand: Candidate, state: DraftState, traits: dict[str, ChampionDraftTraits], enemy_map: dict[str, str],
            w: dict[str, float], prefs: LanePreferences) -> None:
    cfg = load_next_pick_config()["search"]
    c, p = cand.champion, cand.position
    members = {**state.allies, p: c}
    remaining = [q for q in POSITIONS if q not in members]
    team = cand.perspective("team")
    if remaining:
        res = beam_search(DraftRequest(enemy=enemy_map, allies=members, bans=set(state.bans),
                                       candidates_per_position=int(cfg["completion_candidates_per_position"]),
                                       beam_width=int(cfg["completion_beam_width"]), results=1), traits)
        cand.completion = dict(res.options[0].picks)
        full = {**members, **cand.completion}
        fut = _total(analyze(full, traits))
        cand.completion_score = round(fut, 2)
        now = team.score or 0.0
        team.score = round(0.5 * now + 0.5 * fut, 2)
        team.detail = (f"Allies plus {traits[c].display_name} now: {now:.1f}; best completion of the remaining "
                       f"{len(remaining)} position(s) found by the search: {fut:.1f}; team value = mean.")
    cand.requirements_after = requirements(analyze(members, traits), len(members))
    if cand.perspective("lane").score is None and w.get("blind_safety"):
        s, worst = blind_safety(c, p, state, traits, prefs)
        cand.blind_worst = worst
        cand.perspectives.append(Perspective(
            id="blind_safety", label="Blind-pick lane safety", score=s, weight=w["blind_safety"],
            detail=(f"25th percentile of lane assessments against {len(_lane_opponents(p, state, traits, c))} possible opponents; "
                    "hardest: " + ", ".join(f"{traits[o].display_name} {v:.0f}" for o, v in worst) + ".") if s is not None
            else "No possible opponents left.",
            evidence=[Evidence.DERIVED, Evidence.VERIFIED, Evidence.ASSUMED] if s is not None else [Evidence.UNKNOWN]))
    cand.score = combine(cand.perspectives)
    cand.shortlisted = True


def _coverage_and_confidence(cand: Candidate, w: dict[str, float], traits: dict[str, ChampionDraftTraits]) -> None:
    shares: dict[str, float] = {}
    total = 0.0
    for p in cand.perspectives:
        if p.score is None or not p.evidence:
            continue
        for e in p.evidence:
            shares[e.value] = shares.get(e.value, 0.0) + p.weight / len(p.evidence)
        total += p.weight
    shares = {k: round(v / total, 3) for k, v in sorted(shares.items())} if total else {}
    configured = sum(v for k, v in w.items() if v > 0)
    unknown = [p.label for p in cand.perspectives if p.score is None and p.weight > 0]
    scored_w = sum(p.weight for p in cand.perspectives if p.score is not None)
    cand.coverage = EvidenceCoverage(shares=shares, unknown_perspectives=unknown,
                                     coverage=round(scored_w / configured, 3) if configured else 0.0)
    reasons = ["Uncalibrated heuristic: never High confidence."]
    low = False
    if unknown:
        reasons.append("Unknown: " + ", ".join(unknown) + ".")
        low = low or "Team value" in unknown or len(unknown) >= 2
    if shares.get("assumed", 0.0) > 0.5:
        reasons.append(f"Mostly assumed inputs ({shares['assumed']:.0%}).")
        low = True
    kc = kit_data_confidence(cand.champion)
    if kc in ("low", "unknown"):
        reasons.append(f"{traits[cand.champion].display_name}'s kit data quality is {kc}.")
        low = True
    if cand.coverage.coverage < 0.6:
        reasons.append(f"Only {cand.coverage.coverage:.0%} of the configured weight could be scored.")
        low = True
    reasons.append("Crowd control and mobility come from AI reviews of official text, not human-confirmed.")
    cand.confidence = NextPickConfidence(level="Low" if low else "Medium", reasons=reasons)


def _explain(cand: Candidate, traits: dict[str, ChampionDraftTraits], state: DraftState) -> None:
    t = traits[cand.champion]
    name = t.display_name
    before = {d.id: d for d in cand.team_before.dimensions} if cand.team_before else {}
    after = {d.id: d for d in cand.team.dimensions}
    gains, sacrifices, gaps, redundant = [], [], [], []
    for d in TEAM_DIMENSION_IDS:
        a = after[d].score or 0.0
        b = (before[d].score or 0.0) if d in before else None
        if b is None:
            continue
        if a - b >= 0.05:
            gains.append(f"{after[d].label}: {b:.2f} -> {a:.2f} ({after[d].value}).")
            if b < 0.5:
                gaps.append(f"{after[d].label} was weak ({b:.2f}) and rises to {a:.2f}.")
        elif b - a >= 0.05:
            sacrifices.append(f"{after[d].label}: {b:.2f} -> {a:.2f} ({after[d].value}).")
        elif b >= 0.85 and d in ("frontline", "hard_cc", "engage", "utility"):
            redundant.append(f"{after[d].label} is already covered ({b:.2f}); {name} adds little there.")
    abilities = []
    for slot, det in sorted(t.hard_cc_detail.items()):
        abilities.append(f"{slot.upper() if slot != 'passive' else 'Passive'}: {', '.join(det)} ({t.hard_cc_status}).")
    if t.engage_tools:
        abilities.append(f"{t.engage_tools} engage tool(s), {t.peel_tools} peel, {t.disengage_tools} disengage, "
                         f"{t.gap_closers} gap closer(s) (roles assumed on reviewed abilities).")
    abilities.append(f"Official ratings: damage {t.damage_rating}, durability {t.durability_rating}, utility {t.utility_rating}.")
    team = [f"{cand.perspective('team').detail}"] + (gains or [f"{name} does not raise any team dimension by 0.05 or more."])
    lane: list[str]
    if cand.lane is not None:
        lane = [cand.perspective("lane").detail] + cand.lane.advantages[:2] + \
            [n.text for n in cand.lane.counters if n.kind == "punishes"][:2] + \
            [f"Threat: {n.text}" for n in cand.lane.counters if n.kind == "threatened_by"][:2]
    else:
        lane = ["Lane counter: unknown, no enemy is confirmed in " + cand.position + "."]
        if cand.possible_laners:
            lane.append("Possible opponents (position unconfirmed): " + ", ".join(traits[x].display_name for x in cand.possible_laners) + ".")
        if cand.blind_worst:
            lane.append(next(p.detail for p in cand.perspectives if p.id == "blind_safety"))
    strategic = []
    for r in cand.strategic_rules:
        if r.triggered and r.contribution == "scored":
            strategic.append(f"{r.label}: {r.explanation}")
    if not strategic:
        strategic = ["No enemy-response rule is active (no or too few revealed enemy picks)."]
    advisory = [f"{r.label}: {r.explanation}" for r in cand.strategic_rules if r.triggered and r.contribution == "advisory"]
    enemies = [traits[e.champion].display_name for e in state.enemies]
    future = [f"After this pick the team still needs: {r.text}." for r in cand.requirements_after] or \
        ["No composition target is left short after this pick."]
    if cand.completion:
        future.append("Best completion found: " + ", ".join(f"{q} {traits[x].display_name}" for q, x in cand.completion.items())
                      + f" ({cand.completion_score:.1f}).")
    cand.explanation = {
        "Why this pick": [x for x in (gaps[:2] + gains[:2] + strategic[:1]) if x][:4] or ["Small edges across perspectives."],
        "Team value": team + redundant,
        "Lane matchup": lane,
        "Strategic counter" + (f" (enemy: {', '.join(enemies)})" if enemies else ""): strategic,
        "Item advice (not credited to the pick)": advisory or ["None active."],
        "Supporting abilities and traits": abilities,
        "What it sacrifices": sacrifices or ["No team dimension drops by 0.05 or more."],
        "Remaining draft": future,
        "Confidence and evidence": [f"{cand.confidence.level}. Coverage {cand.coverage.coverage:.0%}. Evidence mix: "
                                    + ", ".join(f"{k} {v:.0%}" for k, v in cand.coverage.shares.items()) + "."]
        + cand.confidence.reasons,
    }


def recommend_next_pick(state: DraftState, traits: dict[str, ChampionDraftTraits], *, priority: str = "balanced",
                        results: int = 5, shortlist: int | None = None) -> NextPickResult:
    t0 = time.perf_counter()
    warnings = validate_state(state, traits)
    cfg = load_next_pick_config()
    phase = state.resolved_phase()
    w = _weights(priority, phase)
    pr = cfg["priorities"][priority]
    prefs = LanePreferences(late=pr.get("lane_preference") == "late")
    if pr.get("note"):
        warnings.append(pr["note"])
    emap = enemy_members(state, traits)
    enemy = analyze(emap, traits) if emap else None
    before = analyze(state.allies, traits) if state.allies else None
    positions = [state.my_position] if state.my_position else state.open_positions()
    unavailable = state.taken() | state.bans
    pool = set(state.pool) if state.pool is not None else None
    pairs = [(c, p) for p in positions for c, t in traits.items()
             if t.plays(p) and c not in unavailable and (pool is None or c in pool)]
    if not pairs:
        raise ValueError("No available champion plays the open position(s) within the selected pool.")
    stage1 = [_stage1(c, p, state, traits, enemy, before, w, prefs, phase) for c, p in pairs]
    best: dict[str, Candidate] = {}
    for cand in sorted(stage1, key=lambda x: (-x.preliminary, x.champion, x.position)):
        best.setdefault(cand.champion, cand)
    ranked = list(best.values())
    k = shortlist or int(cfg["search"]["shortlist"])
    short, rest = ranked[: max(k, results)], ranked[max(k, results):]
    for cand in short:
        _stage2(cand, state, traits, emap, w, prefs)
    for cand in [*short, *rest]:
        _coverage_and_confidence(cand, w, traits)
    for cand in short:
        _explain(cand, traits, state)
    short.sort(key=lambda x: (-x.score, x.champion))
    top = short[0].score
    return NextPickResult(
        label=cfg["label"], phase=phase, priority=priority, candidates=short[:results], others=rest,
        requirements_now=requirements(before, len(state.allies)), tied_at_top=sum(1 for c in short if c.score == top),
        evaluated_pairs=len(pairs), seconds=round(time.perf_counter() - t0, 3),
        warnings=[*warnings, *NEXT_PICK_WARNINGS])
