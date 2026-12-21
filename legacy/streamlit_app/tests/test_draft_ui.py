"""M4.1 Draft Optimizer UI: integration with the M4 engine, validation, ties, explanations, transparency."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("streamlit")

from streamlit.testing.v1 import AppTest  # noqa: E402

from wr_damage_lab.data_loader import load_game_database  # noqa: E402
from wr_damage_lab.draft import (  # noqa: E402
    POSITIONS,
    DraftRequest,
    exhaustive_search,
    generate_candidates,
    load_draft_traits,
    score_composition,
)
from wr_streamlit.draft_helpers import (  # noqa: E402
    KNOWN_LIMITATIONS,
    comparison_dataframe,
    data_transparency,
    dimension_contributions,
    explain_difference,
    full_picks,
    rank_labels,
    run_ui_draft,
    validate_draft_inputs,
)

ROOT = Path(__file__).resolve().parents[3]  # legacy/streamlit_app/tests -> repo root
ENEMY = {"baron": "garen", "jungle": "amumu", "mid": "ahri", "dragon": "jinx", "support": "leona"}


@pytest.fixture(scope="module")
def traits():  # type: ignore[no-untyped-def]
    return load_draft_traits()


# ---- UI-to-engine integration -----------------------------------------------------------------


def test_ui_run_is_the_engine_result(traits) -> None:  # type: ignore[no-untyped-def]
    run = run_ui_draft({"mid": "lux"}, ENEMY, ["pyke"], candidates=5, results=5)
    req = DraftRequest(enemy=ENEMY, allies={"mid": "lux"}, bans={"pyke"}, candidates_per_position=5, results=5)
    direct = exhaustive_search(req, traits, generate_candidates(req, traits))
    assert run.method == "exhaustive"  # default
    assert [o.picks for o in run.options] == [o.picks for o in direct.options]
    assert [o.score.value for o in run.options] == [o.score.value for o in direct.options]
    assert run.tied_at_top == direct.tied_at_top and run.evaluated == direct.evaluated


def test_identical_requests_are_not_recomputed() -> None:
    a = run_ui_draft({"mid": "lux"}, ENEMY, ["zed", "pyke"], candidates=4)
    b = run_ui_draft({"mid": "lux"}, ENEMY, ["pyke", "zed"], candidates=4)  # same request, different ban order
    assert a is b
    assert run_ui_draft({"mid": "lux"}, ENEMY, ["pyke"], candidates=4) is not a


def test_beam_method_is_available_but_not_default() -> None:
    run = run_ui_draft({"mid": "lux"}, ENEMY, [], method="beam", candidates=4, beam_width=10)
    assert run.method == "beam"
    with pytest.raises(ValueError):
        run_ui_draft({}, {}, [], method="genetic")


# ---- validation -------------------------------------------------------------------------------


def test_validation_rejects_duplicates_conflicts_and_unknowns(traits) -> None:  # type: ignore[no-untyped-def]
    def errs(allies, enemy, bans):  # type: ignore[no-untyped-def]
        return validate_draft_inputs(allies, enemy, bans, traits).errors

    assert any("picked twice" in e for e in errs({"mid": "ahri"}, {"mid": "ahri"}, []))
    assert any("picked twice" in e for e in errs({"mid": "ahri", "support": "ahri"}, {}, []))
    assert any("banned but also picked" in e for e in errs({"mid": "lux"}, {}, ["lux"]))
    assert any("banned but also picked" in e for e in errs({}, {"mid": "lux"}, ["lux"]))
    assert any("banned twice" in e for e in errs({}, {}, ["lux", "lux"]))
    assert any("not one of" in e for e in errs({"top": "garen"}, {}, []))
    assert any("not a known champion" in e for e in errs({"mid": "nobody"}, {}, []))
    assert any("not a known champion" in e for e in errs({}, {}, ["nobody"]))
    assert errs({"mid": "lux"}, ENEMY, ["zed"]) == []


def test_validation_warns_on_off_position_and_incomplete_enemy(traits) -> None:  # type: ignore[no-untyped-def]
    w = validate_draft_inputs({"dragon": "leona"}, {"mid": "ahri"}, [], traits).warnings
    assert any("off-position" in x and "Support" in x for x in w)
    assert any("incomplete (1/5)" in x for x in w)
    assert any("No enemy picks" in x for x in validate_draft_inputs({}, {}, [], traits).warnings)


# ---- incomplete drafts ------------------------------------------------------------------------


def test_empty_draft_searches_all_positions() -> None:
    run = run_ui_draft({}, {}, [], candidates=3, results=3)
    assert run.mode == "search" and set(run.candidates) == set(POSITIONS)
    assert all(len(o.picks) == 5 for o in run.options)
    assert not run.options[0].score.analysis.dimension("peel_vs_engage").active  # no enemy, rule inactive


def test_partial_enemy_and_full_allies(traits) -> None:  # type: ignore[no-untyped-def]
    run = run_ui_draft({"mid": "lux", "support": "janna"}, {"mid": "ahri", "jungle": "amumu"}, [], candidates=4)
    assert all(set(full_picks(run, o)) == set(POSITIONS) for o in run.options)
    assert run.options[0].score.enemy is not None and len(run.options[0].score.enemy.members) == 2
    allies = {"baron": "darius", "jungle": "vi", "mid": "lux", "dragon": "jinx", "support": "janna"}
    full = run_ui_draft(allies, {"mid": "ahri"}, [])
    assert full.mode == "score_only" and len(full.options) == 1
    assert full.options[0].score.value == score_composition(allies, traits, enemy_members={"mid": "ahri"}).value


def test_no_eligible_candidates_is_a_clear_error(traits) -> None:  # type: ignore[no-untyped-def]
    bans = [c for c, t in traits.items() if t.plays("support")]
    with pytest.raises(ValueError, match="No eligible champions remain for: Support"):
        run_ui_draft({}, {}, bans, candidates=3)


# ---- consistency, ties and explanations -------------------------------------------------------


def test_contributions_sum_to_the_engine_score_and_reasons_are_the_evaluators(traits) -> None:  # type: ignore[no-untyped-def]
    run = run_ui_draft({"mid": "lux"}, ENEMY, [], candidates=5)
    for opt in run.options:
        df = dimension_contributions(opt.score)
        assert df["Points"].sum() == pytest.approx(opt.score.value, abs=0.05)
        engine = {d.id: d for d in opt.score.analysis.dimensions}
        for _, r in df.iterrows():
            assert r["Reason (from evaluator)"] == engine[r["id"]].explanation
            assert r["Value"] == engine[r["id"]].value
    values = [o.score.value for o in run.options]
    assert values == sorted(values, reverse=True)


def test_rank_labels_mark_ties_without_inventing_order() -> None:
    from types import SimpleNamespace as NS

    opts = [NS(score=NS(value=v)) for v in (100.0, 99.5, 99.5, 98.0)]
    assert rank_labels(opts) == ["1", "=2", "=2", "4"]  # type: ignore[arg-type]


def test_tied_drafts_are_explained_as_ties(traits) -> None:  # type: ignore[no-untyped-def]
    # Fixture: a draft that contains exact ties. Lux mid tied before D-024; the escape_vs_pick input change
    # (weighted self-escape) broke that tie, so the fixture moved to Ahri mid, which ties at #2 (DECISIONS D-024).
    run = run_ui_draft({"mid": "ahri"}, ENEMY, [], candidates=6, results=10)
    labels = rank_labels(run.options)
    tied = [i for i, lab in enumerate(labels) if lab.startswith("=")]
    assert len(tied) >= 2, "this fixture is expected to contain a tie"
    i, j = tied[0], tied[1]
    text = " ".join(explain_difference(run, i, j, traits))
    assert "tied" in text.lower()
    assert "higher overall" not in text


def test_difference_explanation_matches_dimension_points(traits) -> None:  # type: ignore[no-untyped-def]
    run = run_ui_draft({"mid": "lux"}, ENEMY, [], candidates=6)
    lines = explain_difference(run, 0, 1, traits)
    delta = run.options[0].score.value - run.options[1].score.value
    if delta > 0:
        assert f"Draft #1 scores {delta:.2f} points higher overall." in lines
    a = dimension_contributions(run.options[0].score).set_index("Dimension")["Points"].fillna(0)
    b = dimension_contributions(run.options[1].score).set_index("Dimension")["Points"].fillna(0)
    differing = {d for d in a.index if abs(a[d] - b[d]) >= 0.005}
    mentioned = {line.split(":")[0] for line in lines[2:] if " pts (" in line}
    assert mentioned == differing


def test_tied_points_with_different_values_are_disclosed(traits) -> None:  # type: ignore[no-untyped-def]
    run = run_ui_draft({"mid": "lux"}, ENEMY, ["pyke", "zed"], candidates=6, results=10)
    found = False
    for j in range(1, len(run.options)):
        lines = explain_difference(run, 0, j, traits)
        if any("values differ" in x for x in lines):
            found = True
            assert all("higher overall" not in x for x in lines if "values differ" in x)
    assert found, "expected at least one capped dimension whose raw values differ"


def test_comparison_table_lists_picks_and_dimensions(traits) -> None:  # type: ignore[no-untyped-def]
    run = run_ui_draft({"mid": "lux"}, ENEMY, [], candidates=4)
    df = comparison_dataframe(run, [0, 1], traits)
    assert list(df.columns) == ["Row", "Draft #1", "Draft #2"]
    rows = list(df["Row"])
    for label in ("Overall score", "Baron", "Damage mix", "Frontline", "Hard crowd control", "Engage tools",
                  "Peel against enemy engage", "Sustained damage against enemy frontline", "Utility"):
        assert label in rows
    assert df.loc[rows.index("Mid"), "Draft #1"] == "Lux (fixed)"


# ---- real-world validation: directional scenario checks ----------------------------------------
# Each scenario has a known draft-theory direction; the test checks the evaluator moves that way.
# These validate direction only (no claim that the recommendation is the best real pick).


def test_physical_heavy_allies_get_magic_damage_recommended(traits) -> None:  # type: ignore[no-untyped-def]
    allies = {"baron": "darius", "jungle": "master_yi", "dragon": "jinx"}
    before = score_composition(allies, traits).analysis.magical_share
    run = run_ui_draft(allies, {}, [], candidates=6)
    after = run.options[0].score.analysis.magical_share
    assert before < 0.3 <= after
    assert traits[run.options[0].picks["mid"]].magical_share > 0.5


def test_magic_heavy_allies_get_physical_damage_recommended(traits) -> None:  # type: ignore[no-untyped-def]
    allies = {"mid": "lux", "jungle": "amumu", "support": "lulu"}
    assert score_composition(allies, traits).analysis.magical_share > 0.7
    run = run_ui_draft(allies, {}, [], candidates=6)
    assert run.options[0].score.analysis.magical_share <= 0.7
    assert all(traits[c].physical_share > 0.5 for c in run.options[0].picks.values())


def test_squishy_allies_get_frontline_recommended(traits) -> None:  # type: ignore[no-untyped-def]
    allies = {"mid": "ahri", "dragon": "jinx", "support": "soraka"}
    assert score_composition(allies, traits).analysis.frontline_points == 0
    run = run_ui_draft(allies, {}, [], candidates=6)
    assert any(traits[c].durability_rating == 3 for c in run.options[0].picks.values())
    assert run.options[0].score.analysis.frontline_points >= 3


def test_heavy_engage_enemy_activates_peel(traits) -> None:  # type: ignore[no-untyped-def]
    enemy = {"baron": "malphite", "jungle": "vi", "mid": "galio", "dragon": "xayah", "support": "leona"}
    run = run_ui_draft({"mid": "lux"}, enemy, [], candidates=4)
    peel = run.options[0].score.analysis.dimension("peel_vs_engage")
    assert peel.active and "engage tools" in peel.explanation


# ---- data-version transparency ----------------------------------------------------------------


def test_transparency_reports_patches_and_status() -> None:
    prov = data_transparency()
    assert prov.effective_combat_patch == load_game_database().metadata.patch_version == "7.3h"
    manifest = json.loads((ROOT / "data" / "patches" / "manifest.json").read_text(encoding="utf-8"))
    tencent = manifest["baselines"]["tencent_lrlib_7.3"]
    assert prov.source_patch == tencent["effective_patch"] == "7.3f"
    assert "official" in prov.statuses["ratings"] and "champion-select" in prov.statuses["ratings"]
    assert any("not measured competitive statistics" in x for x in KNOWN_LIMITATIONS)


# ---- Streamlit rendering ----------------------------------------------------------------------


def _draft_page() -> None:
    from wr_streamlit.draft_tab import render_draft_tab

    render_draft_tab()


def _texts(at: AppTest) -> str:
    parts = [m.value for m in at.markdown] + [i.value for i in at.info] + [w.value for w in at.warning]
    parts += [c.value for c in at.caption] + [e.value for e in at.error]
    return "\n".join(str(p) for p in parts)


def test_draft_tab_flow_empty_state_errors_results_and_staleness() -> None:
    at = AppTest.from_function(_draft_page, default_timeout=180)
    at.run()
    assert not at.exception
    assert "Nothing generated yet" in _texts(at)
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Effective combat-data patch"] == "7.3h"
    assert metrics["Champion-trait source patch"] == "7.3f"

    # Conflicting pick and ban -> validation error, no engine call
    at.selectbox(key="draft_ally_mid").select("lux")
    at.multiselect(key="draft_bans").select("lux")
    at.button(key="draft_generate").click().run()
    assert not at.exception
    assert any("banned but also picked" in e.value for e in at.error)

    at.multiselect(key="draft_bans").unselect("lux")
    for pos, cid in ENEMY.items():
        at.selectbox(key=f"draft_enemy_{pos}").select(cid)
    at.slider(key="draft_candidates").set_value(4)
    at.button(key="draft_generate").click().run()
    assert not at.exception and not at.error
    text = _texts(at)
    assert "not a win probability" in text
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Search method"] == "exhaustive"
    assert any(x.label.startswith(("#1 ", "#=1 ")) for x in at.expander)  # '=' when the top is tied

    # Changing an input without regenerating marks results as stale
    at.selectbox(key="draft_ally_support").select("janna")
    at.run()
    assert "Inputs changed since these results were generated" in _texts(at)

    at.button(key="draft_clear").click().run()
    assert not at.exception and "Nothing generated yet" in _texts(at)


def test_full_app_keeps_build_optimizer_and_adds_draft_tab() -> None:
    at = AppTest.from_file(str(ROOT / "legacy" / "streamlit_app" / "wr_streamlit" / "app.py"), default_timeout=120)
    at.run()
    assert not at.exception
    labels = [t.label for t in at.tabs]
    assert "Auto Build Optimizer" in labels and "Draft Optimizer" in labels
    assert any("Total Combo Damage" in m.label for m in at.metric)
    find = next(b for b in at.button if b.label == "Find Best Builds")
    find.click().run()
    assert not at.exception


# ---- M4.2 Lane Counter-Pick mode ----------------------------------------------------------------

from wr_damage_lab.draft import load_draft_traits  # noqa: E402
from wr_streamlit.lane_helpers import (  # noqa: E402
    lane_explanation,
    lane_factor_dataframe,
    run_ui_lane,
    score_rank_labels,
    validate_lane_inputs,
)


def test_lane_validation_errors_and_warnings() -> None:
    t = load_draft_traits()
    assert not validate_lane_inputs(None, None, None, [], t, use_pool=False).ok
    assert not validate_lane_inputs("mid", "ahri", [], [], t, use_pool=True).ok
    assert not validate_lane_inputs("mid", "ahri", None, ["ahri"], t, use_pool=False).ok
    v = validate_lane_inputs("mid", "ahri", ["ahri", "lux", "zed"], ["zed"], t, use_pool=True)
    assert v.ok and any("enemy laner is in your pool" in w for w in v.warnings) and any("Zed" in w for w in v.warnings)
    assert any("official position" in w for w in validate_lane_inputs("dragon", "malphite", None, [], t, use_pool=False).warnings)


def test_lane_tables_come_from_the_evaluator() -> None:
    t = load_draft_traits()
    res = run_ui_lane("baron", "darius", None, [], [], results=3)
    m = res.recommendations[0]
    df = lane_factor_dataframe(m)
    assert df["Points"].sum() == pytest.approx(m.score, abs=0.05)  # points sum to the lane score
    assert set(df.loc[df["Dimension"].str.contains("Wave"), "Status"]) == {"unknown"}
    ex = lane_explanation(m, t)
    assert any("Confidence" in k for k in ex) and any("Team value" in k for k in ex)
    assert score_rank_labels([60.0, 55.5, 55.5, 50.0]) == ["1", "=2", "=2", "4"]
    assert run_ui_lane("baron", "darius", None, [], []) is run_ui_lane("baron", "darius", None, [], [])  # memoised


def test_lane_mode_flow_in_the_draft_tab() -> None:
    at = AppTest.from_function(_draft_page, default_timeout=180)
    at.run()
    assert not at.exception
    assert "Nothing generated yet" in _texts(at)  # full draft mode is the default
    at.radio(key="draft_mode").set_value("Lane counter-pick").run()
    assert not at.exception
    assert "Choose your lane and the enemy laner" in _texts(at)
    assert not any(b.key == "draft_generate" for b in at.button)  # modes are separate

    at.button(key="lane_generate").click().run()
    assert any("enemy champion" in e.value for e in at.error)

    at.selectbox(key="lane_position").select("mid").run()
    at.selectbox(key="lane_enemy").select("zed")
    at.radio(key="lane_pool_mode").set_value("My champion pool").run()
    at.multiselect(key="lane_pool").select("lux").select("ahri").select("yasuo")
    at.slider(key="lane_compare").set_value(2)
    at.checkbox(key="lane_pref_safe").check()
    at.button(key="lane_generate").click().run()
    assert not at.exception and not at.error
    text = _texts(at)
    assert "not a win rate or a win probability" in text
    assert "Outside your pool (comparison only)" in text
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Candidates assessed"] == "3" and metrics["Preferences"] == "safe"
    labels = [e.label for e in at.expander]
    assert sum("In your pool" in x for x in labels) == 3 and sum("Comparison only" in x for x in labels) == 2
    assert not any("%" in x and "win" in x.lower() for x in labels)


def test_every_engine_dimension_is_shown_and_enemy_rules_are_tabulated() -> None:
    from wr_damage_lab.draft import analyze
    from wr_streamlit.draft_helpers import DIMENSION_ORDER, enemy_rules_dataframe

    t = load_draft_traits()
    assert {d.id for d in analyze({"mid": "lux"}, t).dimensions} == set(DIMENSION_ORDER)
    run = run_ui_draft({"mid": "lux"}, ENEMY, [], candidates=3)
    df = enemy_rules_dataframe(run.options[0].score)
    assert len(df) == 8 and set(df["Active"]) <= {"yes", "no"}
    assert set(df.loc[df["Rule"].str.contains("Anti"), "Contribution"]) == {"advisory, 0 points"}


# ---- M4.3 Best Next Pick mode -------------------------------------------------------------------

from wr_streamlit.next_pick_helpers import (  # noqa: E402
    build_state,
    check_state,
    next_pick_ranking_dataframe,
    perspective_dataframe,
    run_ui_next_pick,
)


def test_next_pick_helpers_build_validate_and_tabulate() -> None:
    t = load_draft_traits()
    s = build_state({"support": "janna", "mid": None}, [("zed", "mid"), ("garen", None), (None, "baron")], ["ahri"],
                    None, None, "auto")
    assert s.allies == {"support": "janna"} and [(e.champion, e.position) for e in s.enemies] == [("zed", "mid"), ("garen", None)]
    assert check_state(s, t, pool_mode=False).ok
    assert not check_state(s.model_copy(update={"pool": []}), t, pool_mode=True).ok
    bad = build_state({"mid": "zed"}, [("zed", None)], [], None, None, "auto")
    assert any("picked twice" in e for e in check_state(bad, t, pool_mode=False).errors)
    res = run_ui_next_pick(s, "balanced", 3)
    assert run_ui_next_pick(s, "balanced", 3) is res  # memoised
    df = next_pick_ranking_dataframe(res, t)
    assert list(df.columns)[:4] == ["Rank", "Champion", "Position", "Next-pick score (0-100)"]
    p = perspective_dataframe(res.candidates[0])
    assert "unknown (left out, not counted as low)" in set(p["Status"]) or p["Score (0-100)"].notna().all()


def test_next_pick_mode_flow_and_other_modes_still_work() -> None:
    at = AppTest.from_function(_draft_page, default_timeout=240)
    at.run()
    at.radio(key="draft_mode").set_value("Best next pick").run()
    assert not at.exception
    assert "Recommend next pick" in [b.label for b in at.button]
    at.selectbox(key="np_ally_support").select("janna")
    at.selectbox(key="np_enemy_0").select("janna")
    at.button(key="np_generate").click().run()
    assert any("picked twice" in e.value for e in at.error)
    at.selectbox(key="np_enemy_0").select("zed")
    at.selectbox(key="np_enemy_pos_0").select("mid")
    at.selectbox(key="np_my_position").select("mid")
    at.selectbox(key="np_priority").select("lane")
    at.button(key="np_generate").click().run()
    assert not at.exception and not at.error
    text = _texts(at)
    assert "not a win rate or a win probability" in text
    labels = [e.label for e in at.expander]
    assert any(x.startswith("#1") and "Mid" in x and "confidence" in x for x in labels)
    at.radio(key="draft_mode").set_value("Lane counter-pick").run()
    assert not at.exception and any(b.key == "lane_generate" for b in at.button)
    at.radio(key="draft_mode").set_value("Full draft optimization").run()
    assert not at.exception and any(b.key == "draft_generate" for b in at.button)
