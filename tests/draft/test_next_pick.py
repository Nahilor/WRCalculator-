"""M4.3: best next pick (heuristic next-pick assessment, never a win probability)."""

from __future__ import annotations

import math

import pytest

from wr_damage_lab.draft import load_draft_traits
from wr_damage_lab.draft import next_pick as np_mod
from wr_damage_lab.draft.composition import _total, analyze
from wr_damage_lab.draft.lane import evaluate_matchup
from wr_damage_lab.draft.next_pick import (
    DraftState,
    EnemyPick,
    Perspective,
    combine,
    enemy_members,
    load_next_pick_config,
    recommend_next_pick,
    requirements,
    validate_state,
)
from wr_damage_lab.draft.traits import Evidence


@pytest.fixture(scope="module")
def traits():  # type: ignore[no-untyped-def]
    return load_draft_traits()


ALLIES4 = {"baron": "darius", "jungle": "vi", "dragon": "jinx", "support": "janna"}
ENEMY5 = {"baron": "camille", "jungle": "lee_sin", "mid": "zed", "dragon": "kalista", "support": "rakan"}


def _enemy(d: dict[str, str], known: bool = True) -> list[EnemyPick]:
    return [EnemyPick(champion=c, position=p if known else None) for p, c in d.items()]


# ---- draft state -------------------------------------------------------------------------------


@pytest.mark.parametrize("state, msg", [
    (DraftState(allies={"top": "garen"}), "unknown ally position"),
    (DraftState(allies={"mid": "nobody"}), "unknown champions"),
    (DraftState(allies={"mid": "ahri"}, enemies=[EnemyPick(champion="ahri")]), "picked twice"),
    (DraftState(allies={"mid": "ahri"}, bans={"ahri"}), "banned but also picked"),
    (DraftState(enemies=[EnemyPick(champion="zed", position="mid"), EnemyPick(champion="ahri", position="mid")]), "share one position"),
    (DraftState(allies={"mid": "ahri"}, my_position="mid"), "not an open ally position"),
    (DraftState(allies={p: c for p, c in zip(("baron", "jungle", "mid", "dragon", "support"),
                                             ("garen", "vi", "ahri", "jinx", "janna"))}), "every ally position"),
])
def test_invalid_states_are_rejected(traits, state, msg) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(ValueError, match=msg):
        validate_state(state, traits)


def test_state_phase_follows_revealed_enemy_picks() -> None:
    assert DraftState().resolved_phase() == "early"
    assert DraftState(enemies=_enemy({"mid": "zed", "baron": "garen"})).resolved_phase() == "mid"
    assert DraftState(enemies=_enemy(ENEMY5)).resolved_phase() == "late"
    assert DraftState(phase="late").resolved_phase() == "late"


def test_unknown_enemy_positions_are_placed_but_never_used_as_laners(traits) -> None:  # type: ignore[no-untyped-def]
    s = DraftState(allies=ALLIES4, enemies=[EnemyPick(champion="zed"), EnemyPick(champion="garen", position="mid")])
    m = enemy_members(s, traits)
    assert m["mid"] == "garen" and "zed" in m.values() and len(m) == 2
    r = recommend_next_pick(s, traits, results=3, shortlist=3)
    for c in r.candidates:  # mid is the only open position; Garen is confirmed there
        assert c.lane is not None and c.lane.enemy == "garen"
    s2 = DraftState(allies=ALLIES4, enemies=[EnemyPick(champion="zed")])
    c = recommend_next_pick(s2, traits, results=1, shortlist=1).candidates[0]
    assert c.lane is None and c.perspective("lane").score is None
    assert c.possible_laners == ["zed"]  # Zed plays mid officially but is unconfirmed: listed, not scored


# ---- availability ------------------------------------------------------------------------------


def test_never_recommends_picked_banned_or_out_of_pool(traits) -> None:  # type: ignore[no-untyped-def]
    s = DraftState(allies={"support": "janna"}, enemies=_enemy({"mid": "zed"}), bans={"maokai", "nautilus"},
                   pool=["ahri", "lux", "zed", "janna", "maokai", "garen", "jinx"])
    r = recommend_next_pick(s, traits, results=10, shortlist=4)
    ids = {c.champion for c in [*r.candidates, *r.others]}
    assert ids and ids <= {"ahri", "lux", "garen", "jinx"}
    assert all(c.in_pool for c in r.candidates)
    assert any("already picked or banned" in w for w in r.warnings)
    with pytest.raises(ValueError, match="No available champion"):
        recommend_next_pick(DraftState(my_position="dragon", pool=["garen"]), traits)


def test_my_position_restricts_candidates_and_flexible_champions_are_reported(traits) -> None:  # type: ignore[no-untyped-def]
    r = recommend_next_pick(DraftState(my_position="support"), traits, results=5, shortlist=5)
    assert all(c.position == "support" for c in r.candidates)
    flex = next(c for c in [*r.candidates, *r.others] if traits[c.champion].plays("baron"))
    assert "baron" in flex.other_positions


# ---- perspectives and combination ---------------------------------------------------------------


def test_geometric_combination_punishes_one_disastrous_perspective() -> None:
    def ps(*scores: float) -> list[Perspective]:
        return [Perspective(id=str(i), label="x", score=s, weight=1.0, detail="", evidence=[]) for i, s in enumerate(scores)]

    assert combine(ps(70, 70, 70)) == pytest.approx(70.0)
    assert combine(ps(90, 90, 20)) < combine(ps(70, 70, 70))
    assert combine(ps(90, 90, 20)) == pytest.approx(100 * math.exp((2 * math.log(0.9) + math.log(0.2)) / 3), abs=0.01)
    unknown = ps(80, 60) + [Perspective(id="u", label="u", score=None, weight=5.0, detail="", evidence=[])]
    assert combine(unknown) == combine(ps(80, 60))  # unknown is left out, never counted as low


def test_lane_counter_uses_the_lane_engine_and_late_picks_weigh_it_more(traits) -> None:  # type: ignore[no-untyped-def]
    s = DraftState(allies=ALLIES4, enemies=_enemy(ENEMY5))
    r = recommend_next_pick(s, traits, results=3, shortlist=3)
    assert r.phase == "late"
    for c in r.candidates:
        assert c.perspective("lane").score == evaluate_matchup(c.champion, "zed", "mid", traits).score
    late = {k: v for k, v in np_mod._weights("balanced", "late").items()}
    early = np_mod._weights("balanced", "early")
    assert late["lane"] > early["lane"] and "flexibility" in early and "flexibility" not in late


def test_team_value_uses_composition_and_completion(traits) -> None:  # type: ignore[no-untyped-def]
    s = DraftState(allies={"mid": "lux", "dragon": "jinx", "support": "sona"}, enemies=_enemy({"support": "rakan"}))
    r = recommend_next_pick(s, traits, results=3, shortlist=3)
    c = r.candidates[0]
    now = _total(analyze({**s.allies, c.position: c.champion}, traits))
    assert c.completion and len(c.completion) == 1 and c.position not in c.completion
    full = {**s.allies, c.position: c.champion, **c.completion}
    assert c.perspective("team").score == pytest.approx(round(0.5 * round(now, 2) + 0.5 * round(_total(analyze(full, traits)), 2), 2), abs=0.02)


def test_strategic_counter_reads_enemy_rules_and_ignores_advisory(traits) -> None:  # type: ignore[no-untyped-def]
    s = DraftState(allies=ALLIES4, enemies=_enemy(ENEMY5))
    c = recommend_next_pick(s, traits, results=1, shortlist=2).candidates[0]
    a = analyze({**ALLIES4, "mid": c.champion}, traits, enemy=analyze(ENEMY5, traits))
    act = [a.dimension(d) for d in np_mod.RESPONSE_DIMENSIONS if a.dimension(d).active]
    expect = 100 * sum(d.weight * (d.score or 0) for d in act) / sum(d.weight for d in act)
    assert c.perspective("strategic").score == pytest.approx(round(expect, 2))
    no_enemy = recommend_next_pick(DraftState(allies=ALLIES4), traits, results=1, shortlist=1).candidates[0]
    assert no_enemy.perspective("strategic").score is None


def test_early_pick_values_flexibility_and_blind_safety(traits) -> None:  # type: ignore[no-untyped-def]
    r = recommend_next_pick(DraftState(allies={"support": "janna"}, my_position="baron"), traits, results=3, shortlist=3)
    assert r.phase == "early"
    c = r.candidates[0]
    assert c.perspective("flexibility").score in (0.0, 50.0, 100.0)
    blind = c.perspective("blind_safety")
    assert blind.score is not None and len(c.blind_worst) == 3
    assert "percentile" in blind.detail and "Lane counter: unknown" in c.explanation["Lane matchup"][0]


def test_priorities_change_documented_weights_only(traits) -> None:  # type: ignore[no-untyped-def]
    cfg = load_next_pick_config()
    for p in cfg["priorities"]:
        w = np_mod._weights(p, "mid")
        assert w["team"] == cfg["priorities"][p]["weights"]["team"]
    s = DraftState(allies=ALLIES4, enemies=_enemy(ENEMY5))
    lane_first = recommend_next_pick(s, traits, priority="lane", results=1, shortlist=4).candidates[0]
    assert lane_first.perspective("lane").weight == 2.0 * 1.25
    scaling = recommend_next_pick(s, traits, priority="scaling", results=1, shortlist=1)
    assert any("not a late-game evaluation" in w for w in scaling.warnings)
    with pytest.raises(ValueError):
        recommend_next_pick(s, traits, priority="win_more")


def test_requirements_read_the_composition_targets(traits) -> None:  # type: ignore[no-untyped-def]
    reqs = {r.dimension: r for r in requirements(analyze({"mid": "lux", "dragon": "jinx"}, traits), 2)}
    assert reqs["frontline"].target == 3 and reqs["frontline"].have == 0
    assert requirements(None, 0)[0].have == 0
    full = analyze({"baron": "malphite", "jungle": "amumu", "mid": "galio", "dragon": "jinx", "support": "leona"}, traits)
    assert "frontline" not in {r.dimension for r in requirements(full, 5)}


def test_recommendation_responds_to_new_enemy_information(traits) -> None:  # type: ignore[no-untyped-def]
    base = DraftState(allies=ALLIES4)
    known = DraftState(allies=ALLIES4, enemies=_enemy(ENEMY5))
    a = recommend_next_pick(base, traits, results=5, shortlist=6)
    b = recommend_next_pick(known, traits, results=5, shortlist=6)
    assert [c.champion for c in a.candidates] != [c.champion for c in b.candidates]


def test_output_is_deterministic(traits) -> None:  # type: ignore[no-untyped-def]
    s = DraftState(allies={"support": "janna"}, enemies=_enemy({"mid": "zed"}))
    a = recommend_next_pick(s, traits, results=5, shortlist=5)
    b = recommend_next_pick(s, traits, results=5, shortlist=5)
    assert [(c.champion, c.score) for c in a.candidates] == [(c.champion, c.score) for c in b.candidates]


# ---- explainability and confidence --------------------------------------------------------------


def test_explanations_cover_every_required_section(traits) -> None:  # type: ignore[no-untyped-def]
    s = DraftState(allies={"mid": "lux", "dragon": "jinx", "support": "sona"},
                   enemies=[EnemyPick(champion="camille"), EnemyPick(champion="zed"), EnemyPick(champion="rakan", position="support")])
    c = recommend_next_pick(s, traits, results=1, shortlist=3).candidates[0]
    keys = " | ".join(c.explanation)
    for section in ("Why this pick", "Team value", "Lane matchup", "Strategic counter", "Supporting abilities",
                    "What it sacrifices", "Remaining draft", "Confidence and evidence", "Item advice"):
        assert section in keys
    assert any("Camille" in k for k in c.explanation)  # names the enemy picks it responds to
    assert any(slot in x for x in c.explanation["Supporting abilities and traits"] for slot in ("Q:", "W:", "E:", "R:", "Passive:")) \
        or traits[c.champion].hard_cc_abilities == 0


def test_confidence_is_never_high_and_unknowns_lower_it(traits) -> None:  # type: ignore[no-untyped-def]
    empty = recommend_next_pick(DraftState(my_position="mid"), traits, results=3, shortlist=3)
    for c in empty.candidates:
        assert c.confidence.level == "Low"  # lane and strategic unknown
        assert set(c.coverage.unknown_perspectives) == {"Lane counter", "Strategic counter"}
        assert c.coverage.coverage < 1
    late = recommend_next_pick(DraftState(allies=ALLIES4, enemies=_enemy(ENEMY5)), traits, results=3, shortlist=3)
    for c in late.candidates:
        assert c.confidence.level in ("Low", "Medium")
        assert c.coverage.coverage == 1.0
        assert sum(c.coverage.shares.values()) == pytest.approx(1.0, abs=0.01)
        assert set(c.coverage.shares) <= {e.value for e in Evidence}


def test_label_is_never_a_probability(traits) -> None:  # type: ignore[no-untyped-def]
    r = recommend_next_pick(DraftState(my_position="support"), traits, results=1, shortlist=1)
    assert "NOT a win rate" in r.label and "NOT a win probability" in r.label
    assert any("not a win rate or win probability" in w for w in r.warnings)


def test_search_cost_stays_bounded(traits) -> None:  # type: ignore[no-untyped-def]
    s = DraftState(allies={"support": "janna"}, enemies=_enemy({"mid": "zed", "baron": "garen"}))
    recommend_next_pick(s, traits, results=5)  # warm the trade cache
    r = recommend_next_pick(s, traits, results=5)
    assert r.seconds < 15.0
    assert r.evaluated_pairs == sum(1 for p in ("baron", "jungle", "mid", "dragon") for c, t in traits.items()
                                    if t.plays(p) and c not in {"janna", "zed", "garen"})


SQUISHY = DraftState(allies={"mid": "lux", "dragon": "jinx", "support": "sona"},
                     enemies=[EnemyPick(champion="camille"), EnemyPick(champion="zed"), EnemyPick(champion="rakan", position="support")])


def test_composition_gaps_are_detected_and_named(traits) -> None:  # type: ignore[no-untyped-def]
    r = recommend_next_pick(SQUISHY, traits, results=3, shortlist=4)
    assert any(q.dimension == "frontline" and q.have == 0 for q in r.requirements_now)
    top = r.candidates[0]
    assert traits[top.champion].durability_rating >= 2
    assert any("Frontline was weak" in x for x in top.explanation["Why this pick"])


def test_lookahead_can_reorder_the_immediate_ranking(traits) -> None:  # type: ignore[no-untyped-def]
    r = recommend_next_pick(SQUISHY, traits, results=8, shortlist=8)
    by_pre = [c.champion for c in sorted(r.candidates, key=lambda c: (-c.preliminary, c.champion))]
    assert by_pre != [c.champion for c in r.candidates]  # completion and blind safety change the order
    assert all(c.completion and c.requirements_after is not None for c in r.candidates)


def test_completion_matches_exhaustive_search_for_one_open_position(traits) -> None:  # type: ignore[no-untyped-def]
    from wr_damage_lab.draft import DraftRequest, exhaustive_search

    s = DraftState(allies={"baron": "darius", "jungle": "vi", "dragon": "jinx"}, enemies=_enemy({"mid": "zed"}))
    c = recommend_next_pick(s, traits, results=1, shortlist=1).candidates[0]
    members = {**s.allies, c.position: c.champion}
    cfg = load_next_pick_config()["search"]
    ex = exhaustive_search(DraftRequest(enemy={"mid": "zed"}, allies=members,
                                        candidates_per_position=int(cfg["completion_candidates_per_position"]), results=1), traits)
    assert c.completion == ex.options[0].picks


def test_benchmark_scenarios_are_valid_states(traits) -> None:  # type: ignore[no-untyped-def]
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "scripts" / "next_pick_benchmark.py"
    spec = importlib.util.spec_from_file_location("next_pick_benchmark", path)
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    assert len(mod.SCENARIOS) >= 8
    for sc in mod.SCENARIOS:
        validate_state(mod._state(sc), traits)
        if sc.get("reveal"):
            validate_state(mod._state(sc, sc["reveal"]), traits)
