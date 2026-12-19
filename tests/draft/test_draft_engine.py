"""M4 draft engine v0: traits provenance, composition rules, score labelling, search (D-017)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from wr_damage_lab.cli import main as cli_main
from wr_damage_lab.draft import (
    POSITIONS,
    DraftRequest,
    Evidence,
    analyze,
    beam_search,
    benchmark,
    exhaustive_search,
    generate_candidates,
    load_draft_traits,
    load_heuristics,
    score_composition,
)

ROOT = Path(__file__).resolve().parents[2]
ENEMY = {"baron": "garen", "jungle": "amumu", "mid": "ahri", "dragon": "jinx", "support": "leona"}


@pytest.fixture(scope="module")
def traits():  # type: ignore[no-untyped-def]
    return load_draft_traits()


def _builder():  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location("bdd", ROOT / "scripts" / "build_draft_data.py")
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


# ---- traits ----------------------------------------------------------------------------------


def test_trait_data_is_reproducible_from_the_raw_snapshot() -> None:
    b = _builder()
    committed = (ROOT / "data" / "draft" / "champion_traits.json").read_text(encoding="utf-8")
    assert b._dump(b.build()) == committed


def test_every_champion_has_official_positions_and_ratings(traits) -> None:  # type: ignore[no-untyped-def]
    assert len(traits) == 144
    raw = json.loads((ROOT / "data" / "raw" / "tencent_lrlib" / "7.3" / "hero_list.js").read_text(encoding="utf-8"))["heroList"]
    data = json.loads((ROOT / "data" / "draft" / "champion_traits.json").read_text(encoding="utf-8"))["champions"]
    for cid, t in traits.items():
        assert t.positions and set(t.positions) <= set(POSITIONS), cid
        hero = raw[data[cid]["tencent_id"]]
        assert (t.damage_rating, t.durability_rating, t.utility_rating) == (
            int(hero["damage"]), int(hero["surviveL"]), int(hero["assistL"])), cid
    assert traits["malphite"].positions == ["support", "baron"]  # official order kept
    assert traits["jinx"].positions == ["dragon"]


# Reviewed by reading the official tooltips (2026-12-19): slots that apply hard crowd control.
# M4.2 (D-019): passives are included (Nautilus's first attack roots), and Ahri W only names
# Charm as a targeting priority, so it is not crowd control (the M4 sample had kept that
# keyword false positive).
REVIEWED_HARD_CC = {
    "leona": {"q", "e", "r"}, "amumu": {"q", "r"}, "lux": {"q"}, "garen": {"q"}, "nautilus": {"passive", "q", "r"},
    "janna": {"q", "r"}, "malphite": {"r"}, "jinx": {"e"}, "ahri": {"e"}, "soraka": {"e"},
}


def test_resolved_crowd_control_matches_the_reviewed_sample(traits) -> None:  # type: ignore[no-untyped-def]
    for cid, slots in REVIEWED_HARD_CC.items():
        assert set(traits[cid].hard_cc_evidence) == slots, cid


def test_immunity_clauses_are_not_counted_as_crowd_control() -> None:
    b = _builder()
    assert b.ability_traits("提升自身35%移动速度，并免疫所有减速效果，持续7秒。")["slow"] is False
    assert b.ability_traits("主动：免疫控制效果，获得攻击速度。")["hard_cc"] == []
    assert b.ability_traits("对目标造成1秒晕眩。")["hard_cc"] == ["stun"]


# ---- composition score -----------------------------------------------------------------------


def test_score_is_labelled_heuristic_and_never_a_probability(traits) -> None:  # type: ignore[no-untyped-def]
    s = score_composition(ENEMY, traits)
    assert "not a win probability" in s.label.lower() or "NOT a win probability" in s.label
    assert 0.0 <= s.value <= 100.0
    assert any("not a win probability" in w for w in s.warnings)
    assert "probability" not in json.dumps(load_heuristics()["dimensions"]).lower()


def test_total_is_the_weighted_mean_of_active_dimensions(traits) -> None:  # type: ignore[no-untyped-def]
    s = score_composition(ENEMY, traits)
    active = [d for d in s.analysis.dimensions if d.active]
    expected = 100 * sum(d.weight * d.score for d in active) / sum(d.weight for d in active)  # type: ignore[operator]
    assert s.value == pytest.approx(expected, abs=0.01)
    weights = {d.id: d.weight for d in s.analysis.dimensions}
    assert weights == {k: float(v["weight"]) for k, v in load_heuristics()["dimensions"].items()}


def test_every_dimension_carries_evidence_and_scaling_is_unknown(traits) -> None:  # type: ignore[no-untyped-def]
    a = analyze(ENEMY, traits)
    assert all(d.evidence for d in a.dimensions)
    sc = a.dimension("scaling")
    assert sc.score is None and not sc.active and sc.evidence == [Evidence.UNKNOWN]


def test_enemy_response_dimensions_trigger_only_with_evidence(traits) -> None:  # type: ignore[no-untyped-def]
    ally = {"baron": "darius", "jungle": "vi", "mid": "lux", "dragon": "jinx", "support": "janna"}
    alone = analyze(ally, traits)
    assert not alone.dimension("peel_vs_engage").active
    enemy = analyze(ENEMY, traits)
    vs = analyze(ally, traits, enemy=enemy)
    assert vs.dimension("sustained_vs_frontline").active == (enemy.frontline_points >= 3)
    assert vs.dimension("peel_vs_engage").active == (enemy.engage_tools >= 2)


def test_off_position_picks_lower_position_fit(traits) -> None:  # type: ignore[no-untyped-def]
    swapped = {**ENEMY, "dragon": "leona", "support": "jinx"}
    assert analyze(swapped, traits).dimension("position_fit").score == pytest.approx(0.6)


def test_partial_compositions_scale_targets(traits) -> None:  # type: ignore[no-untyped-def]
    one = analyze({"support": "leona"}, traits)
    assert one.dimension("frontline").score == 1.0  # 2 points vs target 3 x 1/5


@pytest.mark.parametrize("members", [{"top": "garen"}, {"mid": "nobody"}, {"mid": "ahri", "support": "ahri"}])
def test_invalid_compositions_are_rejected(traits, members) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(ValueError):
        analyze(members, traits)


# ---- search -----------------------------------------------------------------------------------


def test_candidates_respect_bans_picks_and_official_positions(traits) -> None:  # type: ignore[no-untyped-def]
    req = DraftRequest(enemy=ENEMY, allies={"mid": "lux"}, bans={"pyke", "aatrox"}, candidates_per_position=10)
    cands = generate_candidates(req, traits)
    assert set(cands) == {"baron", "jungle", "dragon", "support"}
    for pos, cs in cands.items():
        assert len(cs) == 10
        for c in cs:
            assert c not in {"pyke", "aatrox", "lux", *ENEMY.values()}
            assert traits[c].plays(pos)


def test_exhaustive_is_optimal_over_the_reduced_sets_and_beam_never_beats_it(traits) -> None:  # type: ignore[no-untyped-def]
    req = DraftRequest(enemy=ENEMY, allies={"mid": "lux", "support": "janna"}, candidates_per_position=5)
    row = benchmark(req, traits)
    assert row.gap >= 0  # exhaustive is the exact optimum over the same reduced sets
    assert row.exhaustive_evaluated <= 5 ** 3  # 3 open positions x 5 candidates (duplicates skipped)


def test_wide_beam_equals_exhaustive(traits) -> None:  # type: ignore[no-untyped-def]
    req = DraftRequest(enemy=ENEMY, allies={"mid": "lux", "support": "janna"}, candidates_per_position=4, beam_width=5000)
    cands = generate_candidates(req, traits)
    ex = exhaustive_search(req, traits, cands)
    bm = beam_search(req, traits, cands)
    assert bm.options[0].score.value == ex.options[0].score.value
    assert [o.picks for o in bm.options] == [o.picks for o in ex.options]


def test_search_is_deterministic_and_reports_ties(traits) -> None:  # type: ignore[no-untyped-def]
    req = DraftRequest(enemy=ENEMY, allies={"mid": "lux"}, candidates_per_position=4)
    a, b = exhaustive_search(req, traits), exhaustive_search(req, traits)
    assert [o.picks for o in a.options] == [o.picks for o in b.options]
    assert a.tied_at_top >= 1
    assert all(o.score.value <= a.options[0].score.value for o in a.options)
    assert "not a win probability" in a.label.lower() or "NOT a win probability" in a.label


def test_cli_draft_mode(capsys) -> None:  # type: ignore[no-untyped-def]
    assert cli_main(["--draft", "--enemy", "baron=garen,jungle=amumu,mid=ahri,dragon=jinx,support=leona",
                     "--allies", "mid=lux", "--draft-candidates", "3", "--top-k", "1"]) == 0
    out = capsys.readouterr().out
    assert "not a win probability" in out
    assert "Lux" in out and "%" not in out.split("Heuristic composition score:")[1].split("\n")[0]
