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
import math
from typing import Any, Literal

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


class EnemyRule(BaseModel):
    """One enemy-responsive rule: when it activates, what it reads and what it contributes."""

    id: str
    label: str
    triggered: bool
    condition: str
    observed: str
    contribution: Literal["scored", "advisory"]
    dimension: str | None = Field(None, description="scored rules: the dimension that carries the points")
    explanation: str
    evidence: list[Evidence]


class CompositionAnalysis(BaseModel):
    members: dict[str, str]
    dimensions: list[DimensionScore]
    magical_share: float
    frontline_points: int
    hard_cc_abilities: int
    engage_tools: int
    hard_cc_weighted: float = 0.0
    engage_weighted: float = 0.0
    mobility_abilities: int = 0
    gap_closers: int = 0
    skillshot_hard_cc: int = 0
    heavy_healers: list[str] = Field(default_factory=list)
    heavy_shielders: list[str] = Field(default_factory=list)
    heal_shield_unknown: int = 0
    enemy_rules: list[EnemyRule] = Field(default_factory=list)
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


GAIN_AT_TARGET = 0.875  # share of a dimension's credit earned exactly at its target (D-021)


def _gain(x: float, target: float) -> float:
    """Diminishing returns instead of a hard cap (D-021).

    ``1 - exp(-k x / target)`` with ``k = ln 8``: 87.5% of the credit at the target, 98.4% at twice the
    target, 64.6% at half of it. Every extra unit still counts, each one a little less than the last,
    so drafts that pass the target are no longer tied at 1.0.
    """
    if target <= 0:
        return 1.0
    return 1.0 - math.exp(-math.log(1.0 / (1.0 - GAIN_AT_TARGET)) * max(0.0, x) / target)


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
    add("frontline", _gain(front, cfg["frontline"]["target_points"] * scale), f"{front} points",
        "Durability: " + ", ".join(f"{t.display_name} {t.durability_rating}" for t in team), [Evidence.OFFICIAL])

    cc = sum(t.hard_cc_abilities for t in team)
    ccw = sum(t.hard_cc_weighted for t in team)
    add("hard_cc", _gain(ccw, cfg["hard_cc"]["target_abilities"] * scale), f"{cc} abilities, {ccw:g} reliability-weighted",
        "; ".join(f"{t.display_name}: {', '.join(f'{s} ' + '/'.join(d) for s, d in sorted(t.hard_cc_detail.items()))}"
                  for t in team if t.hard_cc_detail) or "none found",
        [Evidence.VERIFIED, Evidence.ASSUMED])

    eng = sum(t.engage_tools for t in team)
    engw = sum(t.engage_weighted for t in team)
    add("engage", _gain(engw, cfg["engage"]["target_abilities"] * scale), f"{eng} tools, {engw:g} reliability-weighted",
        "; ".join(f"{t.display_name} {t.engage_tools}" for t in team if t.engage_tools) or "none",
        [Evidence.ASSUMED])

    add("damage_threat", _clip((dmg_w / k - 1.0) / 2.0), f"mean damage rating {dmg_w / k:.2f}",
        "Official 1-3 damage ratings.", [Evidence.OFFICIAL])

    util = sum(max(0, t.utility_rating - 1) for t in team)
    add("utility", _gain(util, cfg["utility"]["target_points"] * scale), f"{util} points",
        "Official 1-3 utility ratings.", [Evidence.OFFICIAL])

    if enemy is not None and enemy.engage_tools >= cfg["peel_vs_engage"]["trigger_enemy_engage"]:
        peel = sum(t.hard_cc_weighted for t in team if t.utility_rating >= 2 or t.durability_rating >= 2)
        add("peel_vs_engage", _gain(peel, cfg["peel_vs_engage"]["target_abilities"] * scale),
            f"{peel:g} reliability-weighted peel abilities",
            f"Enemy has {enemy.engage_tools} engage tools. Own reliability-weighted hard CC on champions with utility or "
            f"durability >= 2: {peel:g} ("
            + (", ".join(f"{t.display_name} {t.hard_cc_weighted:g}" for t in team
                         if (t.utility_rating >= 2 or t.durability_rating >= 2) and t.hard_cc_weighted) or "none") + ").",
            [Evidence.ASSUMED, Evidence.VERIFIED, Evidence.OFFICIAL])
    else:
        add("peel_vs_engage", None, "not triggered", "Enemy engage below the trigger (or no enemy given).",
            [Evidence.ASSUMED], active=False)

    if enemy is not None and enemy.frontline_points >= cfg["sustained_vs_frontline"]["trigger_enemy_frontline_points"]:
        n = sum(t.combat_style in SUSTAINED_STYLES for t in team)
        add("sustained_vs_frontline", _gain(n, cfg["sustained_vs_frontline"]["target_champions"] * scale),
            f"{n} sustained-damage champions", f"Enemy frontline {enemy.frontline_points} points.",
            [Evidence.ASSUMED, Evidence.OFFICIAL])
    else:
        add("sustained_vs_frontline", None, "not triggered", "Enemy frontline below the trigger (or no enemy given).",
            [Evidence.ASSUMED], active=False)

    rules = [EnemyRule(id=d.id, label=d.label, triggered=d.active,
                       condition=(f"enemy engage tools >= {cfg['peel_vs_engage']['trigger_enemy_engage']}" if d.id == "peel_vs_engage"
                                  else f"enemy frontline points >= {cfg['sustained_vs_frontline']['trigger_enemy_frontline_points']}"),
                       observed="no enemy" if enemy is None else
                       str(enemy.engage_tools if d.id == "peel_vs_engage" else enemy.frontline_points),
                       contribution="scored", dimension=d.id, explanation=d.explanation, evidence=d.evidence)
             for d in dims if d.id in ("peel_vs_engage", "sustained_vs_frontline")]
    rules += _respond(team, enemy, cfg, scale, add)
    add("scaling", None, "unknown", cfg["scaling"]["rationale"], [Evidence.UNKNOWN], active=False)
    return CompositionAnalysis(
        members=dict(members), dimensions=dims, magical_share=round(magic, 4), frontline_points=front,
        hard_cc_abilities=cc, engage_tools=eng, hard_cc_weighted=round(ccw, 3), engage_weighted=round(engw, 3),
        mobility_abilities=sum(t.mobility_abilities for t in team), gap_closers=sum(t.gap_closers for t in team),
        skillshot_hard_cc=sum(t.skillshot_hard_cc for t in team),
        heavy_healers=[t.display_name for t in team if t.heavy_healing is True],
        heavy_shielders=[t.display_name for t in team if t.heavy_shielding is True],
        heal_shield_unknown=sum(t.heavy_healing is None or t.heavy_shielding is None for t in team),
        enemy_rules=rules)


def _respond(team: list[ChampionDraftTraits], enemy: CompositionAnalysis | None, cfg: dict[str, Any], scale: float,
             add: Any) -> list[EnemyRule]:
    """New enemy-responsive rules (D-021) and the record of every rule, triggered or not.

    A rule reads only recorded enemy facts; an unknown enemy trait never triggers a rule and never
    lowers a score. Advisory rules describe item-level responses that a champion pick cannot provide.
    """
    rules: list[EnemyRule] = []
    e = enemy
    for dim, observed_fn, own_fn, own_text, ev in (
        ("peel_vs_dive", lambda a: a.gap_closers, lambda t: t.peel_tools + t.disengage_tools,
         "abilities reviewed as peel or disengage", [Evidence.ASSUMED, Evidence.VERIFIED]),
        ("lockdown_vs_mobility", lambda a: a.mobility_abilities, lambda t: t.reliable_hard_cc,
         "abilities with reliable (point-click or unavoidable) hard CC", [Evidence.ASSUMED, Evidence.VERIFIED]),
        ("escape_vs_pick", lambda a: a.skillshot_hard_cc, lambda t: t.escape_tools,
         "reliability-weighted self-escape abilities (reviewed; disengage alone does not count)", [Evidence.ASSUMED, Evidence.VERIFIED]),
    ):
        c = cfg[dim]
        trig = float(c["trigger"])
        if e is None or observed_fn(e) < trig:
            add(dim, None, "not triggered", f"Enemy {c['enemy_signal']} below {trig:g} (or no enemy given).",
                [Evidence.ASSUMED], active=False)
            rules.append(EnemyRule(id=dim, label=c["label"], triggered=False, condition=f"enemy {c['enemy_signal']} >= {trig:g}",
                                   observed="no enemy" if e is None else f"{observed_fn(e):g}", contribution="scored",
                                   dimension=dim, explanation="Not active.", evidence=ev))
            continue
        own = sum(own_fn(t) for t in team)
        names = ", ".join(f"{t.display_name} {own_fn(t):g}" for t in team if own_fn(t)) or "none"
        text = f"Enemy {c['enemy_signal']}: {observed_fn(e):g}. Own {own_text}: {own:g} ({names})."
        add(dim, _gain(own, float(c["target"]) * scale), f"{own:g} vs enemy {observed_fn(e):g}", text, ev)
        rules.append(EnemyRule(id=dim, label=c["label"], triggered=True, condition=f"enemy {c['enemy_signal']} >= {trig:g}",
                               observed=f"{observed_fn(e):g}", contribution="scored", dimension=dim, explanation=text,
                               evidence=ev))
    adv = load_heuristics()["advisory_rules"]
    if e is not None:
        unknown = f" {e.heal_shield_unknown} enemy champions have no healing/shielding classification (unknown, not counted)." \
            if e.heal_shield_unknown else ""
        for rid, who in (("anti_heal", e.heavy_healers), ("anti_shield", e.heavy_shielders)):
            a = adv[rid]
            hit = len(who) >= int(a["trigger"])
            rules.append(EnemyRule(
                id=rid, label=a["label"], triggered=hit, condition=a["condition"], observed=", ".join(who) or "none flagged",
                contribution="advisory",
                explanation=(a["advice"] if hit else "Not active.") + unknown,
                evidence=[Evidence.ASSUMED]))
        a = adv["resist_focus"]
        lo, hi = a["band"]
        hit = not (lo <= e.magical_share <= hi)
        kind = "magic" if e.magical_share > hi else "physical"
        rules.append(EnemyRule(
            id="resist_focus", label=a["label"], triggered=hit, condition=a["condition"],
            observed=f"{e.magical_share:.0%} magic", contribution="advisory",
            explanation=a["advice"].format(kind=kind, resist="magic resist" if kind == "magic" else "armor") if hit else "Not active.",
            evidence=[Evidence.DERIVED, Evidence.OFFICIAL]))
    return rules


def _total(analysis: CompositionAnalysis) -> float:
    active = [d for d in analysis.dimensions if d.active and d.weight > 0]
    w = sum(d.weight for d in active)
    return 100.0 * sum(d.weight * (d.score or 0.0) for d in active) / w if w else 0.0


WARNINGS = (
    "Heuristic composition score: rule-based, not a win probability, not calibrated on match results.",
    "Hard crowd control is reviewed against official ability text (AI review, not human-confirmed); engage is an assumed judgement.",
    "Combat styles are assumed project classifications; scaling is unknown and not scored.",
    "Count dimensions use diminishing returns, not a hard cap; crowd control and engage are weighted by reliability (D-021).",
    "Ratings and positions are official Tencent champion-select data (7.3 snapshot), not measured statistics.",
)


def score_composition(members: dict[str, str], traits: dict[str, ChampionDraftTraits], *,
                      enemy_members: dict[str, str] | None = None) -> HeuristicScore:
    enemy = analyze(enemy_members, traits) if enemy_members else None
    analysis = analyze(members, traits, enemy=enemy)
    return HeuristicScore(value=round(_total(analysis), 2), label=load_heuristics()["label"], analysis=analysis,
                          enemy=enemy, warnings=list(WARNINGS))
