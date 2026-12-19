"""Composition analysis and the heuristic composition score.

A composition is a mapping position -> champion id (1 to 5 members). Every dimension is a
documented rule over traits with an evidence status; weights and targets live in
``data/draft/heuristics.json``. Targets scale with team size so partial drafts (beam search,
incomplete enemy picks) are scored on the same footing.

The result is a **heuristic composition score (0-100)**. It is not a win probability.
"""

from __future__ import annotations

from functools import lru_cache
import json
from typing import Any

from pydantic import BaseModel, Field

from wr_damage_lab.draft.traits import POSITIONS, ChampionDraftTraits, Evidence, default_draft_data_dir

SUSTAINED_STYLES = frozenset({"auto_dps_carry", "ability_fighter"})


@lru_cache(maxsize=1)
def load_heuristics() -> dict[str, Any]:
    return json.loads((default_draft_data_dir() / "heuristics.json").read_text(encoding="utf-8"))  # type: ignore[no-any-return]


class DimensionScore(BaseModel):
    id: str
    label: str
    score: float | None = Field(description="0..1; None when unknown or not triggered")
    weight: float
    active: bool
    value: str
    explanation: str
    evidence: list[Evidence]


class CompositionAnalysis(BaseModel):
    members: dict[str, str]
    dimensions: list[DimensionScore]
    magical_share: float
    frontline_points: int
    hard_cc_abilities: int
    engage_tools: int
    notes: list[str] = Field(default_factory=list)

    def dimension(self, dim_id: str) -> DimensionScore:
        return next(d for d in self.dimensions if d.id == dim_id)


class HeuristicScore(BaseModel):
    value: float = Field(ge=0.0, le=100.0)
    label: str
    analysis: CompositionAnalysis
    enemy: CompositionAnalysis | None = None
    warnings: list[str]


def _clip(x: float) -> float:
    return max(0.0, min(1.0, x))


def _validate(members: dict[str, str], traits: dict[str, ChampionDraftTraits]) -> None:
    for pos, cid in members.items():
        if pos not in POSITIONS:
            raise ValueError(f"unknown position {pos!r}; use one of {POSITIONS}")
        if cid not in traits:
            raise ValueError(f"unknown champion {cid!r}")
    if len(set(members.values())) != len(members):
        raise ValueError("a champion appears twice in one composition")


def analyze(members: dict[str, str], traits: dict[str, ChampionDraftTraits], *,
            enemy: CompositionAnalysis | None = None) -> CompositionAnalysis:
    """Analyze 1-5 members; pass the enemy analysis to activate the response dimensions."""
    _validate(members, traits)
    cfg = load_heuristics()["dimensions"]
    team = [traits[c] for c in members.values()]
    k = len(team)
    if k == 0:
        raise ValueError("empty composition")
    scale = k / 5.0
    dims: list[DimensionScore] = []

    def add(dim_id: str, score: float | None, value: str, explanation: str, evidence: list[Evidence], active: bool = True) -> None:
        c = cfg[dim_id]
        dims.append(DimensionScore(id=dim_id, label=c["label"], score=None if score is None else round(score, 4),
                                   weight=float(c["weight"]), active=active and score is not None, value=value,
                                   explanation=explanation, evidence=evidence))

    on = [(p, c) for p, c in members.items() if traits[c].plays(p)]
    off = [f"{traits[c].display_name} ({p})" for p, c in members.items() if not traits[c].plays(p)]
    add("position_fit", len(on) / k, f"{len(on)}/{k} on an official position",
        "Off-position: " + ", ".join(off) if off else "Every champion plays a listed position.", [Evidence.OFFICIAL])

    dmg_w = sum(t.damage_rating for t in team)
    magic = sum(t.magical_share * t.damage_rating for t in team) / dmg_w
    lo, hi = cfg["damage_mix"]["band"]
    mix = 1.0 if lo <= magic <= hi else _clip(1.0 - (lo - magic) / lo) if magic < lo else _clip(1.0 - (magic - hi) / (1.0 - hi))
    add("damage_mix", mix, f"{magic:.0%} magic / {1 - magic:.0%} physical (incl. true)",
        f"Full score while the magic share is between {lo:.0%} and {hi:.0%}.", [Evidence.DERIVED, Evidence.OFFICIAL])

    front = sum(max(0, t.durability_rating - 1) for t in team)
    add("frontline", _clip(front / (cfg["frontline"]["target_points"] * scale)), f"{front} points",
        "Durability: " + ", ".join(f"{t.display_name} {t.durability_rating}" for t in team), [Evidence.OFFICIAL])

    cc = sum(t.hard_cc_abilities for t in team)
    add("hard_cc", _clip(cc / (cfg["hard_cc"]["target_abilities"] * scale)), f"{cc} abilities",
        "; ".join(f"{t.display_name}: {', '.join(sorted(t.hard_cc_evidence))}" for t in team if t.hard_cc_evidence) or "none found",
        [Evidence.VERIFIED])

    eng = sum(t.engage_tools for t in team)
    add("engage", _clip(eng / (cfg["engage"]["target_abilities"] * scale)), f"{eng} tools",
        "; ".join(f"{t.display_name} {t.engage_tools}" for t in team if t.engage_tools) or "none",
        [Evidence.ASSUMED])

    add("damage_threat", _clip((dmg_w / k - 1.0) / 2.0), f"mean damage rating {dmg_w / k:.2f}",
        "Official 1-3 damage ratings.", [Evidence.OFFICIAL])

    util = sum(max(0, t.utility_rating - 1) for t in team)
    add("utility", _clip(util / (cfg["utility"]["target_points"] * scale)), f"{util} points",
        "Official 1-3 utility ratings.", [Evidence.OFFICIAL])

    if enemy is not None and enemy.engage_tools >= cfg["peel_vs_engage"]["trigger_enemy_engage"]:
        peel = sum(t.hard_cc_abilities for t in team if t.utility_rating >= 2 or t.durability_rating >= 2)
        add("peel_vs_engage", _clip(peel / (cfg["peel_vs_engage"]["target_abilities"] * scale)), f"{peel} peel abilities",
            f"Enemy has {enemy.engage_tools} engage tools.", [Evidence.ASSUMED, Evidence.VERIFIED, Evidence.OFFICIAL])
    else:
        add("peel_vs_engage", None, "not triggered", "Enemy engage below the trigger (or no enemy given).",
            [Evidence.ASSUMED], active=False)

    if enemy is not None and enemy.frontline_points >= cfg["sustained_vs_frontline"]["trigger_enemy_frontline_points"]:
        n = sum(t.combat_style in SUSTAINED_STYLES for t in team)
        add("sustained_vs_frontline", _clip(n / (cfg["sustained_vs_frontline"]["target_champions"] * scale)),
            f"{n} sustained-damage champions", f"Enemy frontline {enemy.frontline_points} points.",
            [Evidence.ASSUMED, Evidence.OFFICIAL])
    else:
        add("sustained_vs_frontline", None, "not triggered", "Enemy frontline below the trigger (or no enemy given).",
            [Evidence.ASSUMED], active=False)

    add("scaling", None, "unknown", cfg["scaling"]["rationale"], [Evidence.UNKNOWN], active=False)
    return CompositionAnalysis(members=dict(members), dimensions=dims, magical_share=round(magic, 4),
                               frontline_points=front, hard_cc_abilities=cc, engage_tools=eng)


def _total(analysis: CompositionAnalysis) -> float:
    active = [d for d in analysis.dimensions if d.active and d.weight > 0]
    w = sum(d.weight for d in active)
    return 100.0 * sum(d.weight * (d.score or 0.0) for d in active) / w if w else 0.0


WARNINGS = (
    "Heuristic composition score: rule-based, not a win probability, not calibrated on match results.",
    "Hard crowd control is reviewed against official ability text (AI review, not human-confirmed); engage is an assumed judgement.",
    "Combat styles are assumed project classifications; scaling is unknown and not scored.",
    "Ratings and positions are official Tencent champion-select data (7.3 snapshot), not measured statistics.",
)


def score_composition(members: dict[str, str], traits: dict[str, ChampionDraftTraits], *,
                      enemy_members: dict[str, str] | None = None) -> HeuristicScore:
    enemy = analyze(enemy_members, traits) if enemy_members else None
    analysis = analyze(members, traits, enemy=enemy)
    return HeuristicScore(value=round(_total(analysis), 2), label=load_heuristics()["label"], analysis=analysis,
                          enemy=enemy, warnings=list(WARNINGS))
