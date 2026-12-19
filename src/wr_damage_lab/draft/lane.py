"""Lane counter-pick engine (M4.2): a heuristic 1v1 lane assessment, separate from team composition.

Question answered: given the enemy champion in my lane, which available champion has the best lane
matchup according to documented rules? The result is a **heuristic lane assessment (0-100, 50 = no
edge found)**. It is never a win rate or a win probability and is not calibrated on match results.

Inputs per champion (with their evidence statuses):

* Trades: the project's damage simulator over the official (patch-overlaid) kit numbers, each
  champion attacking the other's real base stats at the same level and ranks, no items or runes
  (``derived``); the snapshots themselves are ``assumed`` (``data/draft/lane_heuristics.json``).
* Crowd control, mobility and role judgements: ability records (``draft/abilities.py``):
  ``verified`` presence, ``assumed`` reliability and roles.
* Heals, shields and defensive effects: keyword-derived ability traits (``derived``).
* Durability and difficulty: official 1-3 ratings; melee/ranged: ``assumed`` category.

Wave management and late-game scaling have no data and are reported as unknown, never guessed.
Weights differ per lane; team-composition value is reported beside the lane score, never in it.
"""

from __future__ import annotations

from functools import lru_cache
import json
import math
from typing import Any, Literal

from pydantic import BaseModel, Field

from wr_damage_lab.draft.abilities import (
    RELIABILITY_WEIGHT,
    AbilityRecord,
    kill_threat_credit,
    load_ability_records,
    self_escape_credit,
)
from wr_damage_lab.draft.traits import POSITIONS, ChampionDraftTraits, Evidence, default_draft_data_dir

DEFENSIVE_ESCAPES = ("untargetable", "invulnerable", "cc_immune")


@lru_cache(maxsize=1)
def load_lane_heuristics() -> dict[str, Any]:
    return json.loads((default_draft_data_dir() / "lane_heuristics.json").read_text(encoding="utf-8"))  # type: ignore[no-any-return]


@lru_cache(maxsize=None)
def official_difficulty(champion_id: str) -> int:
    """Official 1-3 difficulty rating (Tencent champion data)."""
    raw = json.loads((default_draft_data_dir() / "champion_traits.json").read_text(encoding="utf-8"))
    return int(raw["champions"][champion_id]["ratings"]["difficulty"])


def _squash(x: float, scale: float) -> float:
    """Map an edge onto 0..1 around 0.5 with diminishing returns (no hard cap)."""
    return 0.5 + 0.5 * math.tanh(x / scale)


# ---- simulated trades -------------------------------------------------------------------------


@lru_cache(maxsize=1)
def _sim_context() -> tuple[Any, Any]:
    from wr_damage_lab.data_loader import load_all_kits, load_game_database

    db = load_game_database()
    return db, load_all_kits(expected_patch=db.metadata.patch_version)


@lru_cache(maxsize=None)
def trade_share(attacker: str, defender: str, snapshot: str) -> float | None:
    """Share of the defender's health the attacker's simulated rotation removes (None if unavailable)."""
    from wr_damage_lab.champions.generic import GenericSkillRanks
    from wr_damage_lab.champions.hwei import HweiSkillRanks
    from wr_damage_lab.champions.kit_types import is_hwei_kit, is_yone_kit
    from wr_damage_lab.champions.yone import TargetProfile, YoneSkillRanks
    from wr_damage_lab.models.champion import champion_base_stats_at_level
    from wr_damage_lab.simulator.generic_simulator import simulate_generic_timed_fight
    from wr_damage_lab.simulator.hwei_simulator import simulate_timed_hwei_fight
    from wr_damage_lab.simulator.yone_simulator import simulate_timed_yone_fight

    snap = load_lane_heuristics()["snapshots"][snapshot]
    db, kits = _sim_context()
    if attacker not in kits or attacker not in db.champions or defender not in db.champions:
        return None
    lvl = int(snap["level"])
    st = champion_base_stats_at_level(db.champions[defender], lvl)
    target = TargetProfile(max_hp=st.health, armor=st.armor, magic_resist=st.magic_resist)
    kit, champ, secs, use_r = kits[attacker], db.champions[attacker], float(snap["seconds"]), bool(snap["include_r"])
    try:
        if is_yone_kit(kit):
            res = simulate_timed_yone_fight(champ, kit, fight_duration_seconds=secs, level=lvl,
                                            ranks=YoneSkillRanks(**snap["ranks"]), target=target, include_r=use_r,
                                            collect_events=False)
        elif is_hwei_kit(kit):
            res = simulate_timed_hwei_fight(champ, kit, secs, level=lvl, ranks=HweiSkillRanks(**snap["ranks"]),
                                            target=target, include_r=use_r, collect_events=False)
        else:
            res = simulate_generic_timed_fight(champ, kit, secs, level=lvl, ranks=GenericSkillRanks(**snap["ranks"]),
                                               target=target, include_r=use_r, collect_events=False)
    except Exception:  # noqa: BLE001  (a kit the simulator cannot run is reported as unknown)
        return None
    return round(min(res.totals.total, st.health) / st.health, 4)


@lru_cache(maxsize=None)
def kit_data_confidence(champion_id: str) -> str:
    from wr_damage_lab.data_quality import cached_kit_audit

    _, kits = _sim_context()
    return str(cached_kit_audit(kits[champion_id]).confidence.value) if champion_id in kits else "unknown"


# ---- trait views ------------------------------------------------------------------------------


def _w(t: Any) -> float:
    return RELIABILITY_WEIGHT.get(t.qualifier, 0.75)


def _abilities_with(recs: dict[str, AbilityRecord], *traits: str) -> list[AbilityRecord]:
    return [r for r in recs.values() if any(r.has(t) for t in traits)]


def _names(recs: list[AbilityRecord]) -> str:
    return ", ".join(f"{r.slot.upper() if r.slot != 'passive' else 'Passive'} ({r.name.title()})" for r in recs)


def credit_text(recs: dict[str, AbilityRecord], fn) -> str:  # type: ignore[no-untyped-def]
    """'Q 1 (hard_cc), R 0.75 (engage)': which abilities a per-ability credit came from."""
    parts = []
    for r in recs.values():
        v, why = fn(r)
        if v:
            parts.append(f"{r.slot.upper() if r.slot != 'passive' else 'Passive'} {v:g} ({why})")
    return ", ".join(parts) or "none"


class ChampionLaneProfile(BaseModel):
    champion_id: str
    threat: float = Field(description="sum of per-ability kill-threat credit, each ability counted once (D-024)")
    escape: float = Field(description="sum of per-ability self-escape credit; disengage alone gives none (D-024)")
    sustain: float
    ranged: bool | None
    has_heal: bool
    defensive_escapes: int


def lane_profile(cid: str, t: ChampionDraftTraits, recs: dict[str, AbilityRecord]) -> ChampionLaneProfile:
    escape = sum(self_escape_credit(r)[0] for r in recs.values())
    threat = sum(kill_threat_credit(r)[0] for r in recs.values())
    defensive = sum(any(r.has(d) for d in DEFENSIVE_ESCAPES) for r in recs.values())
    sustain = t.durability_rating + 0.5 * t.has_heal + 0.5 * t.has_shield + 0.25 * min(2, defensive)
    return ChampionLaneProfile(
        champion_id=cid, threat=round(threat, 3),
        escape=round(escape, 3), sustain=sustain,
        ranged=None if t.range_type not in ("melee", "ranged") else t.range_type == "ranged",
        has_heal=t.has_heal, defensive_escapes=defensive,
    )


# ---- result models ----------------------------------------------------------------------------


class LaneFactor(BaseModel):
    id: str
    label: str
    score: float | None = Field(description="0..1, 0.5 = even; None when unknown or not applicable")
    weight: float
    active: bool
    value: str
    explanation: str
    evidence: list[Evidence]


class CounterNote(BaseModel):
    kind: Literal["punishes", "threatened_by"]
    rule: str
    text: str
    contribution: float
    evidence: list[Evidence]


class LaneConfidence(BaseModel):
    level: Literal["Low", "Medium"]
    reasons: list[str]
    coverage: float = Field(description="share of this lane's dimensions that could be scored")


class LaneMatchup(BaseModel):
    candidate: str
    enemy: str
    position: str
    score: float = Field(ge=0.0, le=100.0)
    in_pool: bool
    factors: list[LaneFactor]
    counters: list[CounterNote]
    advantages: list[str]
    vulnerabilities: list[str]
    conditions: list[str]
    confidence: LaneConfidence
    team_value_note: str
    difficulty: int

    def factor(self, fid: str) -> LaneFactor:
        return next(f for f in self.factors if f.id == fid)


class LanePreferences(BaseModel):
    aggressive: bool = False
    safe: bool = False
    early: bool = False
    late: bool = False
    easy: bool = False

    def active(self) -> list[str]:
        return [k for k, v in self.model_dump().items() if v]


class LaneRequest(BaseModel):
    position: str
    enemy: str
    pool: list[str] | None = Field(None, description="the user's champion pool; None = the whole available roster")
    unavailable: set[str] = Field(default_factory=set, description="bans and champions already picked")
    preferences: LanePreferences = Field(default_factory=LanePreferences)
    allow_off_position: bool = False
    results: int = Field(10, ge=1, le=144)
    compare_outside_pool: int = Field(0, ge=0, le=20, description="also list the best N champions outside the pool")


class LaneResult(BaseModel):
    label: str
    position: str
    enemy: str
    lane_note: str
    recommendations: list[LaneMatchup]
    outside_pool: list[LaneMatchup]
    candidates_considered: int
    tied_at_top: int
    preferences: list[str]
    warnings: list[str]


LANE_WARNINGS = (
    "Heuristic lane assessment: rule-based, not a win rate, not a win probability, not calibrated on match results.",
    "No Wild Rift matchup statistics are used; counter relationships are reasoning from kits, not observed results.",
    "Trades are kit simulations with no items, runes, minions, dodging or skill-order differences.",
    "Wave management and late-game scaling are unknown and not scored.",
)


# ---- evaluation -------------------------------------------------------------------------------


def _weights(position: str, prefs: LanePreferences) -> dict[str, float]:
    h = load_lane_heuristics()
    w = {k: float(v) for k, v in h["lanes"][position]["weights"].items()}
    for p in prefs.active():
        spec = h["preferences"][p]
        for k, m in spec.get("multipliers", {}).items():
            if k in w:
                w[k] *= float(m)
        for k, a in spec.get("adds", {}).items():
            w[k] = w.get(k, 0.0) + float(a)
    return w


def _counter_rules(c: str, e: str, tc: ChampionDraftTraits, te: ChampionDraftTraits, rc: dict[str, AbilityRecord],
                   re_: dict[str, AbilityRecord], pc: ChampionLaneProfile, pe: ChampionLaneProfile) -> list[CounterNote]:
    """Named ability interactions. Each rule fires only on recorded traits; unknown never counts against."""
    notes: list[CounterNote] = []
    cn, en = tc.display_name, te.display_name
    # C1: peel or disengage against an engage-dependent enemy (and the reverse).
    for (a, b, ta, tb, ra, rb, sign) in ((c, e, tc, te, rc, re_, 1.0), (e, c, te, tc, re_, rc, -1.0)):
        engage = _abilities_with(rb, "engage")
        stop = _abilities_with(ra, "peel", "disengage")
        if engage and stop:
            amount = 0.5 * min(1.0, sum(_w(x) for r in stop for x in r.traits if x.trait in ("peel", "disengage")) / 2)
            notes.append(CounterNote(
                kind="punishes" if sign > 0 else "threatened_by", rule="peel_vs_engage", contribution=sign * amount,
                text=f"{ta.display_name}'s {_names(stop)} can stop or punish {tb.display_name}'s engage ({_names(engage)}).",
                evidence=[Evidence.VERIFIED, Evidence.ASSUMED]))
    # C2: reliable lock-down against a champion with no reviewed escape (and the reverse).
    for (ta, tb, ra, pb, sign) in ((tc, te, rc, pe, 1.0), (te, tc, re_, pc, -1.0)):
        lock = [r for r in ra.values() if any(x.family == "hard_cc" and x.qualifier == "reliable" for x in r.traits)]
        if lock and pb.escape == 0:
            notes.append(CounterNote(
                kind="punishes" if sign > 0 else "threatened_by", rule="lockdown_vs_no_escape", contribution=sign * 0.4,
                text=f"{tb.display_name} has no reviewed self-escape; {ta.display_name}'s reliable CC "
                     f"({_names(lock)}) lands without a dodge.",
                evidence=[Evidence.VERIFIED, Evidence.ASSUMED]))
    # C3: untargetability / CC immunity against hard CC (derived defensive effects).
    for (ta, tb, ra, rb, sign) in ((tc, te, rc, re_, 1.0), (te, tc, re_, rc, -1.0)):
        dodge = _abilities_with(ra, *DEFENSIVE_ESCAPES)
        cc = [r for r in rb.values() if r.hard_cc]
        if dodge and cc:
            notes.append(CounterNote(
                kind="punishes" if sign > 0 else "threatened_by", rule="dodge_cc", contribution=sign * 0.25,
                text=f"{ta.display_name} can avoid or ignore crowd control with {_names(dodge)} (keyword-derived; "
                     f"depends on timing) against {tb.display_name}'s {_names(cc)}.",
                evidence=[Evidence.DERIVED, Evidence.VERIFIED]))
    # C4: poke from range against a melee champion; weaker if the melee champion heals.
    for (ta, tb, pa, pb, sign) in ((tc, te, pc, pe, 1.0), (te, tc, pe, pc, -1.0)):
        if pa.ranged is True and pb.ranged is False:
            amount = 0.15 if pb.has_heal else 0.35
            heal = " (it can heal back some poke)" if pb.has_heal else " with no healing found"
            notes.append(CounterNote(
                kind="punishes" if sign > 0 else "threatened_by", rule="poke_vs_melee", contribution=sign * amount,
                text=f"Ranged {ta.display_name} can poke melee {tb.display_name}{heal}.",
                evidence=[Evidence.ASSUMED, Evidence.DERIVED]))
    return notes


def evaluate_matchup(candidate: str, enemy: str, position: str, traits: dict[str, ChampionDraftTraits], *,
                     preferences: LanePreferences | None = None, in_pool: bool = True) -> LaneMatchup:
    if position not in POSITIONS:
        raise ValueError(f"unknown position {position!r}; use one of {POSITIONS}")
    for x in (candidate, enemy):
        if x not in traits:
            raise ValueError(f"unknown champion {x!r}")
    if candidate == enemy:
        raise ValueError("candidate and enemy are the same champion")
    prefs = preferences or LanePreferences()
    h = load_lane_heuristics()
    cfg, sc = h["dimensions"], h["scales"]
    weights = _weights(position, prefs)
    records = load_ability_records()
    tc, te, rc, re_ = traits[candidate], traits[enemy], records[candidate], records[enemy]
    pc, pe = lane_profile(candidate, tc, rc), lane_profile(enemy, te, re_)
    factors: list[LaneFactor] = []

    def add(fid: str, score: float | None, value: str, explanation: str, evidence: list[Evidence]) -> None:
        w = weights.get(fid, 0.0)
        factors.append(LaneFactor(id=fid, label=cfg[fid]["label"], score=None if score is None else round(score, 4),
                                  weight=w, active=score is not None and w > 0, value=value, explanation=explanation,
                                  evidence=evidence))

    edges: dict[str, float] = {}
    for snap in ("early_trade", "all_in"):
        mine, theirs = trade_share(candidate, enemy, snap), trade_share(enemy, candidate, snap)
        if mine is None or theirs is None:
            add(snap, None, "unknown", "The simulator could not run one of the kits.", [Evidence.UNKNOWN])
            continue
        edges[snap] = mine - theirs
        s = h["snapshots"][snap]
        add(snap, _squash(mine - theirs, sc[snap]), f"{mine:.0%} vs {theirs:.0%} of health",
            f"In {s['seconds']:g} s at level {s['level']}, {tc.display_name} removes {mine:.0%} of {te.display_name}'s "
            f"health; {te.display_name} removes {theirs:.0%} of {tc.display_name}'s.", [Evidence.DERIVED, Evidence.ASSUMED])

    if pc.ranged is None or pe.ranged is None:
        add("range", None, "unknown", "Melee/ranged category missing.", [Evidence.UNKNOWN])
    elif pc.ranged == pe.ranged:
        add("range", 0.5, "same range type", "Both are " + ("ranged." if pc.ranged else "melee."), [Evidence.ASSUMED])
    elif pc.ranged:
        add("range", 0.7, "ranged vs melee", f"{tc.display_name} is ranged; {te.display_name} is melee.", [Evidence.ASSUMED])
    else:
        gc = _abilities_with(rc, "gap_closer")
        add("range", 0.3 + 0.1 * min(2, len(gc)), f"melee vs ranged, {len(gc)} gap closers",
            f"{tc.display_name} is melee against ranged {te.display_name}; gap closers: {_names(gc) or 'none'}.",
            [Evidence.ASSUMED, Evidence.VERIFIED])

    add("sustain", _squash(pc.sustain - pe.sustain, sc["sustain"]), f"{pc.sustain:g} vs {pe.sustain:g}",
        f"Durability {tc.durability_rating} vs {te.durability_rating}; heal {tc.has_heal} vs {te.has_heal}; "
        f"shield {tc.has_shield} vs {te.has_shield}; defensive effects {pc.defensive_escapes} vs {pe.defensive_escapes}.",
        [Evidence.OFFICIAL, Evidence.DERIVED])
    add("pressure", _squash(pc.threat - pe.threat, sc["pressure"]), f"threat {pc.threat:g} vs {pe.threat:g}",
        f"Kill-enabling abilities, each counted once at its best credit (hard CC, engage, or half a gap closer): "
        f"{tc.display_name} {pc.threat:g} [{credit_text(rc, kill_threat_credit)}]; "
        f"{te.display_name} {pe.threat:g} [{credit_text(re_, kill_threat_credit)}].", [Evidence.VERIFIED, Evidence.ASSUMED])
    add("safety", _squash(pc.escape - pe.escape, sc["safety"]), f"escape {pc.escape:g} vs {pe.escape:g}",
        f"Self-escape (reviewed; disengage alone does not count): {tc.display_name} {pc.escape:g} "
        f"[{credit_text(rc, self_escape_credit)}]; {te.display_name} {pe.escape:g} [{credit_text(re_, self_escape_credit)}].",
        [Evidence.VERIFIED, Evidence.ASSUMED, Evidence.DERIVED])
    notes = _counter_rules(candidate, enemy, tc, te, rc, re_, pc, pe)
    if notes:
        total = sum(n.contribution for n in notes)
        add("counter", _squash(total, sc["counter"]), f"{len(notes)} rules, net {total:+.2f}",
            " ".join(n.text for n in notes), sorted({e for n in notes for e in n.evidence}, key=lambda x: x.value))
    else:
        add("counter", None, "no rule applies", "None of the documented counter rules applies to this pair.",
            [Evidence.ASSUMED])
    if "gank_threat" in weights:
        add("gank_threat", math.tanh(pc.threat / sc["gank_threat"]), f"threat {pc.threat:g}",
            f"{tc.display_name}'s own CC, engage and gap closers for ganks.", [Evidence.VERIFIED, Evidence.ASSUMED])
    if "level_curve" in weights:
        if "early_trade" in edges and "all_in" in edges:
            d = edges["all_in"] - edges["early_trade"]
            add("level_curve", _squash(d, sc["level_curve"]), f"{d:+.0%} edge from level 3 to 9",
                "Kit-only level curve; items are not modelled, so this is not late-game strength.",
                [Evidence.DERIVED, Evidence.ASSUMED])
        else:
            add("level_curve", None, "unknown", "Trade simulation unavailable.", [Evidence.UNKNOWN])
    if "ease" in weights:
        diff = official_difficulty(candidate)
        add("ease", 1.0 - (diff - 1) / 2.0, f"difficulty {diff}/3", "Official 1-3 difficulty rating (preference).",
            [Evidence.OFFICIAL])
    add("wave", None, "unknown", cfg["wave"]["rationale"], [Evidence.UNKNOWN])
    add("late_game", None, "unknown", cfg["late_game"]["rationale"], [Evidence.UNKNOWN])

    active = [f for f in factors if f.active]
    wsum = sum(f.weight for f in active)
    score = 100.0 * sum(f.weight * (f.score or 0.0) for f in active) / wsum if wsum else 50.0
    ranked = sorted(active, key=lambda f: -f.weight * ((f.score or 0.5) - 0.5))
    adv = [f"{f.label}: {f.explanation}" for f in ranked if (f.score or 0.5) >= 0.6]
    vul = [f"{f.label}: {f.explanation}" for f in reversed(ranked) if (f.score or 0.5) <= 0.4]
    conditions = [f"Relies on {r.slot.upper() if r.slot != 'passive' else 'passive'} ({r.name.title()}): "
                  + ", ".join(f"{x.trait} {x.qualifier}" for x in r.traits if x.family == "hard_cc" and x.qualifier in ("skillshot", "conditional"))
                  for r in rc.values() if any(x.family == "hard_cc" and x.qualifier in ("skillshot", "conditional") for x in r.traits)]
    difficulty = official_difficulty(candidate)
    if difficulty >= 3:
        conditions.append("High execution difficulty (official rating 3/3).")
    reasons = []
    kc, ke = kit_data_confidence(candidate), kit_data_confidence(enemy)
    if "low" in (kc, ke) or "unknown" in (kc, ke):
        reasons.append(f"Kit data quality: {tc.display_name} {kc}, {te.display_name} {ke} (trade simulations less reliable).")
    reasons.append("Uncalibrated heuristic: weights and snapshots are assumptions; no matchup statistics.")
    reasons.append("Crowd control and mobility reviews are AI reviews of official text, not human-confirmed.")
    scored = [f for f in factors if f.weight > 0 or f.id in ("wave", "late_game")]
    coverage = sum(f.active for f in scored) / len(scored)
    level: Literal["Low", "Medium"] = "Low" if ("low" in (kc, ke) or "unknown" in (kc, ke) or coverage < 0.6) else "Medium"
    return LaneMatchup(
        candidate=candidate, enemy=enemy, position=position, score=round(score, 2), in_pool=in_pool, factors=factors,
        counters=notes, advantages=adv, vulnerabilities=vul, conditions=conditions,
        confidence=LaneConfidence(level=level, reasons=reasons, coverage=round(coverage, 3)),
        team_value_note=(f"Utility rating {tc.utility_rating}/3, {tc.hard_cc_abilities} hard-CC abilities, "
                         f"{tc.engage_tools} engage tools. Composition value; not part of the lane score."),
        difficulty=difficulty,
    )


def recommend_counter_picks(req: LaneRequest, traits: dict[str, ChampionDraftTraits]) -> LaneResult:
    if req.position not in POSITIONS:
        raise ValueError(f"unknown position {req.position!r}; use one of {POSITIONS}")
    if req.enemy not in traits:
        raise ValueError(f"unknown enemy champion {req.enemy!r}")
    unknown = sorted(c for c in (req.pool or []) if c not in traits)
    if unknown:
        raise ValueError(f"unknown champions in the pool: {unknown}")
    warnings: list[str] = []
    if not traits[req.enemy].plays(req.position):
        warnings.append(f"{traits[req.enemy].display_name} does not list {req.position} as an official position.")
    blocked = set(req.unavailable) | {req.enemy}
    eligible = [c for c, t in traits.items() if c not in blocked and (req.allow_off_position or t.plays(req.position))]
    pool = set(req.pool) if req.pool is not None else None
    if pool is not None:
        dropped = sorted(pool - set(eligible))
        if dropped:
            warnings.append("Not eligible here (banned, picked, the enemy, or off-position): "
                            + ", ".join(traits[c].display_name for c in dropped) + ".")
    in_pool = [c for c in eligible if pool is None or c in pool]
    if not in_pool:
        raise ValueError("No eligible champions in the selected pool for this lane.")
    evals = [evaluate_matchup(c, req.enemy, req.position, traits, preferences=req.preferences) for c in in_pool]
    evals.sort(key=lambda m: (-m.score, m.candidate))
    best = evals[0].score
    tied = sum(1 for m in evals if m.score == best)
    outside: list[LaneMatchup] = []
    if pool is not None and req.compare_outside_pool:
        others = [evaluate_matchup(c, req.enemy, req.position, traits, preferences=req.preferences, in_pool=False)
                  for c in eligible if c not in pool]
        outside = sorted(others, key=lambda m: (-m.score, m.candidate))[: req.compare_outside_pool]
    h = load_lane_heuristics()
    return LaneResult(label=h["label"], position=req.position, enemy=req.enemy, lane_note=h["lanes"][req.position]["note"],
                      recommendations=evals[: req.results], outside_pool=outside, candidates_considered=len(evals),
                      tied_at_top=tied, preferences=req.preferences.active(), warnings=[*warnings, *LANE_WARNINGS])
