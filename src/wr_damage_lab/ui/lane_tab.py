"""Lane Counter-Pick mode of the Draft Optimizer tab (M4.2). Rendering only; logic in lane_helpers."""

from __future__ import annotations

import streamlit as st

from wr_damage_lab.draft import POSITIONS, ChampionDraftTraits
from wr_damage_lab.draft.lane import LaneMatchup, LaneResult, load_lane_heuristics
from wr_damage_lab.ui.draft_helpers import POSITION_LABELS, champion_options
from wr_damage_lab.ui.lane_helpers import (
    PREFERENCE_LABELS,
    lane_explanation,
    lane_factor_dataframe,
    lane_ranking_dataframe,
    run_ui_lane,
    score_rank_labels,
    validate_lane_inputs,
)

_LANE_DISCLAIMER = (
    "**Heuristic lane assessment (0–100, 50 = no edge found).** Reasoning from kit simulations and reviewed "
    "ability traits. It is **not a win rate or a win probability**, uses **no matchup statistics**, and is not "
    "calibrated on match results."
)
_POOL_MODES = ("Entire available roster", "My champion pool")


def _render_lane_inputs(traits: dict[str, ChampionDraftTraits]) -> None:
    ids = champion_options(traits)

    def name(c: str) -> str:
        return traits[c].display_name

    c1, c2 = st.columns(2)
    c1.selectbox("Your lane", list(POSITIONS), format_func=lambda p: POSITION_LABELS[p], key="lane_position")
    pos = st.session_state.get("lane_position") or POSITIONS[0]
    show_all = c2.checkbox("List enemies outside their official positions", key="lane_enemy_all")
    enemies = ids if show_all else [c for c in ids if traits[c].plays(pos)]
    c2.selectbox("Enemy laner", [None, *enemies], format_func=lambda c: "— choose —" if c is None else name(c),
                 key="lane_enemy")
    st.radio("Candidates", _POOL_MODES, horizontal=True, key="lane_pool_mode")
    if st.session_state.get("lane_pool_mode") == _POOL_MODES[1]:
        st.multiselect("My champion pool", ids, format_func=name, key="lane_pool", placeholder="Champions you play")
        st.slider("Also show the best champions outside my pool (comparison only)", 0, 10, key="lane_compare")
    st.multiselect("Banned or already picked (unavailable)", ids, format_func=name, key="lane_unavailable",
                   placeholder="Unavailable champions")
    st.markdown("**Preferences** (change weights only; none adds data the engine does not have)")
    cols = st.columns(len(PREFERENCE_LABELS))
    for col, (k, label) in zip(cols, PREFERENCE_LABELS.items()):
        col.checkbox(label, key=f"lane_pref_{k}")
    st.slider("Recommendations to show", 3, 20, key="lane_results")


def _render_matchup(m: LaneMatchup, rank: str, traits: dict[str, ChampionDraftTraits]) -> None:
    tag = "In your pool" if m.in_pool else "Comparison only — not in your pool"
    with st.expander(f"#{rank} — {traits[m.candidate].display_name} — {m.score:.2f}/100 — {tag}"):
        for title, lines in lane_explanation(m, traits).items():
            st.markdown(f"**{title}**\n" + "\n".join(f"- {x}" for x in lines))
        st.dataframe(lane_factor_dataframe(m), hide_index=True, width="stretch")


def _render_lane_results(res: LaneResult, traits: dict[str, ChampionDraftTraits]) -> None:
    st.info(_LANE_DISCLAIMER)
    st.caption(f"Lane rules: {res.lane_note}")
    for w in res.warnings[: len(res.warnings) - 4]:  # request-specific warnings; the 4 standing ones are in the disclaimer
        st.warning(w)
    m1, m2, m3 = st.columns(3)
    m1.metric("Candidates assessed", res.candidates_considered)
    m2.metric("Tied at the top score", res.tied_at_top)
    m3.metric("Preferences", ", ".join(res.preferences) or "none")
    if res.tied_at_top > 1:
        st.warning(f"{res.tied_at_top} champions share the top score; their order is alphabetical, not a preference.")
    st.dataframe(lane_ranking_dataframe(res, traits), hide_index=True, width="stretch")
    ranks = score_rank_labels([m.score for m in res.recommendations])
    for r, m in zip(ranks, res.recommendations):
        _render_matchup(m, r, traits)
    if res.outside_pool:
        st.markdown("#### Outside your pool (comparison only)")
        for i, m in enumerate(res.outside_pool, start=1):
            _render_matchup(m, f"c{i}", traits)


def render_lane_mode(traits: dict[str, ChampionDraftTraits]) -> None:
    for key, default in (("lane_position", "baron"), ("lane_enemy", None), ("lane_pool_mode", _POOL_MODES[0]),
                         ("lane_pool", []), ("lane_compare", 0), ("lane_unavailable", []), ("lane_results", 8),
                         ("lane_result", None), ("lane_enemy_all", False)):
        st.session_state.setdefault(key, default)
    for k in PREFERENCE_LABELS:
        st.session_state.setdefault(f"lane_pref_{k}", False)
    st.caption("Given the enemy champion in your lane, rank the champions you could pick by a heuristic lane "
               "assessment. This mode evaluates the lane matchup only; team-composition value is shown beside it, "
               "never inside the score.")
    with st.expander("How the lane assessment works", expanded=False):
        h = load_lane_heuristics()
        st.markdown("\n".join(f"- **{d['label']}:** {d['rationale']}" for d in h["dimensions"].values()))
        st.caption(h["status_note"])
    _render_lane_inputs(traits)
    if not st.button("Find counter-picks", type="primary", key="lane_generate"):
        res = st.session_state.get("lane_result")
        if res is None:
            st.info("Choose your lane and the enemy laner, then press **Find counter-picks**.")
            return
        _render_lane_results(res, traits)
        return
    use_pool = st.session_state.get("lane_pool_mode") == _POOL_MODES[1]
    pos, enemy = st.session_state.get("lane_position"), st.session_state.get("lane_enemy")
    pool = list(st.session_state.get("lane_pool") or []) if use_pool else None
    unavailable = list(st.session_state.get("lane_unavailable") or [])
    check = validate_lane_inputs(pos, enemy, pool, unavailable, traits, use_pool=use_pool)
    if not check.ok:
        st.session_state["lane_result"] = None
        for e in check.errors:
            st.error(e)
        return
    for w in check.warnings:
        st.warning(w)
    prefs = [k for k in PREFERENCE_LABELS if st.session_state.get(f"lane_pref_{k}")]
    try:
        res = run_ui_lane(str(pos), str(enemy), pool, unavailable, prefs, results=int(st.session_state["lane_results"]),
                          compare_outside_pool=int(st.session_state.get("lane_compare") or 0))
    except ValueError as exc:
        st.session_state["lane_result"] = None
        st.error(str(exc))
        return
    st.session_state["lane_result"] = res
    _render_lane_results(res, traits)
