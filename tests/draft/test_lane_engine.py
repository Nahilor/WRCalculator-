"""M4.2 Part 2: lane counter-pick engine (heuristic lane assessment, never a win rate)."""

from __future__ import annotations

import json

import pytest

from wr_damage_lab.draft import load_draft_traits
from wr_damage_lab.draft import lane as lane_mod
from wr_damage_lab.draft.lane import (
    LanePreferences,
    LaneRequest,
    evaluate_matchup,
    kit_data_confidence,
    load_lane_heuristics,
    recommend_counter_picks,
    trade_share,
)


@pytest.fixture(scope="module")
def traits():  # type: ignore[no-untyped-def]
    return load_draft_traits()


def test_label_and_data_never_claim_win_rates(traits) -> None:  # type: ignore[no-untyped-def]
    h = load_lane_heuristics()
    assert "NOT a win rate" in h["label"] and "NOT a win probability" in h["label"]
    res = recommend_counter_picks(LaneRequest(position="mid", enemy="ahri", results=3), traits)
    assert any("not a win rate" in w for w in res.warnings)
    assert "win rate" not in json.dumps(h["dimensions"]).lower()


def test_candidates_play_the_lane_and_respect_pool_and_availability(traits) -> None:  # type: ignore[no-untyped-def]
    res = recommend_counter_picks(LaneRequest(position="dragon", enemy="jinx", unavailable={"caitlyn"}, results=50), traits)
    ids = [m.candidate for m in res.recommendations]
    assert ids and all(traits[c].plays("dragon") for c in ids)
    assert "jinx" not in ids and "caitlyn" not in ids
    assert res.candidates_considered == len([c for c, t in traits.items() if t.plays("dragon")]) - 2
    pool = ["ezreal", "vayne", "jinx", "caitlyn", "lux"]
    res = recommend_counter_picks(LaneRequest(position="dragon", enemy="jinx", pool=pool, unavailable={"caitlyn"},
                                              compare_outside_pool=3), traits)
    assert {m.candidate for m in res.recommendations} == {"ezreal", "vayne"}
    assert all(m.in_pool for m in res.recommendations)
    assert len(res.outside_pool) == 3 and not any(m.in_pool for m in res.outside_pool)
    assert not {m.candidate for m in res.outside_pool} & set(pool)
    assert any("Not eligible here" in w and "Lux" in w for w in res.warnings)
    off = recommend_counter_picks(LaneRequest(position="dragon", enemy="jinx", pool=["lux"], allow_off_position=True), traits)
    assert [m.candidate for m in off.recommendations] == ["lux"]


@pytest.mark.parametrize("req", [
    {"position": "top", "enemy": "garen"},
    {"position": "baron", "enemy": "nobody"},
    {"position": "baron", "enemy": "garen", "pool": ["garen"]},
    {"position": "baron", "enemy": "garen", "pool": ["not_a_champion"]},
])
def test_invalid_lane_requests_are_rejected(traits, req) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(ValueError):
        recommend_counter_picks(LaneRequest(**req), traits)


def test_each_lane_uses_its_own_dimensions_and_weights(traits) -> None:  # type: ignore[no-untyped-def]
    h = load_lane_heuristics()
    for pos in ("baron", "mid", "dragon", "support", "jungle"):
        m = evaluate_matchup("nautilus", "leona", pos, traits)
        weights = {f.id: f.weight for f in m.factors if f.weight > 0}
        assert weights == {k: float(v) for k, v in h["lanes"][pos]["weights"].items()}, pos
    assert evaluate_matchup("lee_sin", "vi", "jungle", traits).factor("gank_threat").active
    assert all(f.id != "gank_threat" for f in evaluate_matchup("garen", "darius", "baron", traits).factors)


def test_trade_dimensions_follow_the_simulated_damage(traits) -> None:  # type: ignore[no-untyped-def]
    for snap in ("early_trade", "all_in"):
        mine, theirs = trade_share("fiora", "darius", snap), trade_share("darius", "fiora", snap)
        f = evaluate_matchup("fiora", "darius", "baron", traits).factor(snap)
        assert (f.score > 0.5) == (mine > theirs)  # type: ignore[operator]
        g = evaluate_matchup("darius", "fiora", "baron", traits).factor(snap)
        assert f.score + g.score == pytest.approx(1.0, abs=1e-3)  # type: ignore[operator]


def test_symmetric_pairs_sum_to_one_hundred(traits) -> None:  # type: ignore[no-untyped-def]
    for a, b in (("garen", "darius"), ("ahri", "lux"), ("leona", "nautilus")):
        pos = "support" if a == "leona" else ("mid" if a == "ahri" else "baron")
        if traits[a].range_type != traits[b].range_type:
            continue  # melee-vs-ranged spacing is intentionally asymmetric (gap closers)
        s = evaluate_matchup(a, b, pos, traits).score + evaluate_matchup(b, a, pos, traits).score
        assert s == pytest.approx(100.0, abs=0.05), (a, b)


def test_range_and_gap_closers(traits) -> None:  # type: ignore[no-untyped-def]
    assert evaluate_matchup("caitlyn", "darius", "baron", traits, ).factor("range").score == 0.7
    with_gap = evaluate_matchup("fiora", "caitlyn", "baron", traits).factor("range").score
    assert with_gap is not None and with_gap > 0.3  # Fiora Q is a reviewed gap closer


def test_peel_against_engage_and_the_reverse(traits) -> None:  # type: ignore[no-untyped-def]
    janna = evaluate_matchup("janna", "leona", "support", traits)
    punish = [n for n in janna.counters if n.rule == "peel_vs_engage" and n.kind == "punishes"]
    assert punish and "Leona" in punish[0].text and "Janna" in punish[0].text
    leona = evaluate_matchup("leona", "janna", "support", traits)
    assert any(n.rule == "peel_vs_engage" and n.kind == "threatened_by" for n in leona.counters)


def test_defensive_escapes_against_crowd_control(traits) -> None:  # type: ignore[no-untyped-def]
    m = evaluate_matchup("fizz", "lux", "mid", traits)
    assert any(n.rule == "dodge_cc" and n.kind == "punishes" for n in m.counters)


def test_unknown_data_is_inactive_not_negative(traits, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    m = evaluate_matchup("garen", "darius", "baron", traits)
    for fid in ("wave", "late_game"):
        f = m.factor(fid)
        assert f.score is None and not f.active and f.value == "unknown"
    monkeypatch.setattr(lane_mod, "trade_share", lambda *a: None)
    u = evaluate_matchup("garen", "darius", "baron", traits)
    assert not u.factor("early_trade").active and u.factor("early_trade").value == "unknown"
    assert 0.0 <= u.score <= 100.0 and u.confidence.coverage < m.confidence.coverage


def test_counter_dimension_is_inactive_when_no_rule_applies(traits) -> None:  # type: ignore[no-untyped-def]
    found = None
    for c, t in traits.items():
        if t.plays("dragon") and c != "jinx":
            m = evaluate_matchup(c, "jinx", "dragon", traits)
            if not m.counters:
                found = m
                break
    assert found is not None
    assert not found.factor("counter").active


def test_explanations_and_confidence(traits) -> None:  # type: ignore[no-untyped-def]
    res = recommend_counter_picks(LaneRequest(position="baron", enemy="darius", results=5), traits)
    for m in res.recommendations:
        assert m.advantages or m.vulnerabilities
        assert "not part of the lane score" in m.team_value_note
        assert m.confidence.level in ("Low", "Medium")  # never High: uncalibrated
        assert 0 < m.confidence.coverage < 1  # wave and late game are always unknown
    low = next(c for c in traits if traits[c].plays("mid") and kit_data_confidence(c) == "low")
    other = "ahri" if low != "ahri" else "lux"
    assert evaluate_matchup(low, other, "mid", traits).confidence.level == "Low"


def test_preferences_change_weights_only_as_documented(traits) -> None:  # type: ignore[no-untyped-def]
    base = {f.id: f.weight for f in evaluate_matchup("garen", "darius", "baron", traits).factors}
    agg = {f.id: f.weight for f in evaluate_matchup("garen", "darius", "baron", traits,
                                                    preferences=LanePreferences(aggressive=True)).factors}
    assert agg["early_trade"] == base["early_trade"] * 1.5 and agg["sustain"] == base["sustain"]
    late = evaluate_matchup("garen", "darius", "baron", traits, preferences=LanePreferences(late=True))
    assert late.factor("level_curve").active
    easy = evaluate_matchup("garen", "darius", "baron", traits, preferences=LanePreferences(easy=True))
    assert easy.factor("ease").evidence[0].value == "official"


def test_tied_scores_are_reported_and_ordered_alphabetically(traits, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    real = lane_mod.evaluate_matchup

    def flat(c, e, pos, tr, **kw):  # type: ignore[no-untyped-def]
        m = real(c, e, pos, tr, **kw)
        return m.model_copy(update={"score": 55.0})

    monkeypatch.setattr(lane_mod, "evaluate_matchup", flat)
    res = recommend_counter_picks(LaneRequest(position="mid", enemy="ahri", pool=["zed", "lux", "annie"]), traits)
    assert res.tied_at_top == 3
    assert [m.candidate for m in res.recommendations] == ["annie", "lux", "zed"]
