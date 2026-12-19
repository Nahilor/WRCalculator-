"""Best Next Pick mode of the Draft Optimizer tab (M4.3). Rendering only; logic in next_pick_helpers."""

from __future__ import annotations

import streamlit as st

from wr_damage_lab.draft import POSITIONS, ChampionDraftTraits
from wr_damage_lab.draft.next_pick import Candidate, NextPickResult, load_next_pick_config
from wr_damage_lab.ui.draft_helpers import POSITION_LABELS, champion_options
from wr_damage_lab.ui.lane_helpers import score_rank_labels
from wr_damage_lab.ui.next_pick_helpers import (
    PHASE_LABELS,
    PRIORITY_LABELS,
    build_state,
    check_state,
    evidence_dataframe,
    next_pick_ranking_dataframe,
    perspective_dataframe,
    run_ui_next_pick,
)

_DISCLAIMER = (
    "**Heuristic next-pick assessment (0–100).** It combines the composition, lane and enemy-response heuristics, "
    "kept as separate perspectives. It is **not a win rate or a win probability**; no pick-rate or matchup statistics "
    "are used and enemy picks still to come are not predicted."
)
_POOL_MODES = ("Entire available roster", "My champion pool")
_ANY = "Any open position"


def _inputs(traits: dict[str, ChampionDraftTraits]) -> None:
    ids = champion_options(traits)

    def name(c: str | None) -> str:
        return "— open —" if c is None else traits[c].display_name

    a, e = st.columns(2)
    with a:
        st.markdown("#### Your team (known positions)")
        for p in POSITIONS:
            st.selectbox(POSITION_LABELS[p], [None, *ids], format_func=name, key=f"np_ally_{p}")
    with e:
        st.markdown("#### Enemy picks (position optional)")
        for i in range(5):
            c1, c2 = st.columns([3, 2])
            c1.selectbox(f"Enemy pick {i + 1}", [None, *ids], format_func=name, key=f"np_enemy_{i}")
            c2.selectbox(f"Position {i + 1}", [None, *POSITIONS],
                         format_func=lambda p: "Unknown" if p is None else POSITION_LABELS[p], key=f"np_enemy_pos_{i}")
    st.multiselect("Bans", ids, format_func=name, key="np_bans", placeholder="Banned champions")
    c1, c2, c3 = st.columns(3)
    c1.selectbox("Picking for", [_ANY, *POSITIONS], format_func=lambda p: p if p == _ANY else POSITION_LABELS[p],
                 key="np_my_position")
    c2.selectbox("Draft priority", list(PRIORITY_LABELS), format_func=lambda k: PRIORITY_LABELS[k], key="np_priority")
    c3.selectbox("Pick timing", list(PHASE_LABELS), format_func=lambda k: PHASE_LABELS[k], key="np_phase")
    st.radio("Candidates", _POOL_MODES, horizontal=True, key="np_pool_mode")
    if st.session_state.get("np_pool_mode") == _POOL_MODES[1]:
        st.multiselect("My champion pool", ids, format_func=name, key="np_pool", placeholder="Champions you play")
    st.slider("Recommendations to show", 3, 12, key="np_results")


def _candidate(c: Candidate, rank: str, traits: dict[str, ChampionDraftTraits]) -> None:
    head = (f"#{rank} — {traits[c.champion].display_name} ({POSITION_LABELS[c.position]}) — {c.score:.2f}/100 — "
            f"confidence {c.confidence.level}, coverage {c.coverage.coverage:.0%}")
    with st.expander(head, expanded=rank in ("1", "=1")):
        st.dataframe(perspective_dataframe(c), hide_index=True, width="stretch")
        for title, lines in c.explanation.items():
            st.markdown(f"**{title}**\n" + "\n".join(f"- {x}" for x in lines))
        st.markdown("**Evidence behind the scored perspectives**")
        st.dataframe(evidence_dataframe(c), hide_index=True, width="stretch")


def _results(res: NextPickResult, traits: dict[str, ChampionDraftTraits]) -> None:
    st.info(_DISCLAIMER)
    for w in res.warnings[: len(res.warnings) - 3]:
        st.warning(w)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Pick timing", res.phase)
    m2.metric("Priority", PRIORITY_LABELS[res.priority].split(" (")[0])
    m3.metric("Pairs assessed", res.evaluated_pairs)
    m4.metric("Tied at the top", res.tied_at_top)
    if res.requirements_now:
        st.markdown("**Your team still needs** (composition targets)\n"
                    + "\n".join(f"- {r.text}" for r in res.requirements_now))
    st.dataframe(next_pick_ranking_dataframe(res, traits), hide_index=True, width="stretch")
    st.caption("Unknown perspectives (blank) are left out of the combined score, never counted as low. "
               "The combined score is a weighted geometric mean, so one very weak perspective pulls it down.")
    for r, c in zip(score_rank_labels([c.score for c in res.candidates]), res.candidates):
        _candidate(c, r, traits)
    if res.others:
        st.caption(f"{len(res.others)} more champions were scored on the immediate perspectives only and not shortlisted.")


def render_next_pick_mode(traits: dict[str, ChampionDraftTraits]) -> None:
    defaults: dict[str, object] = {"np_bans": [], "np_my_position": _ANY, "np_priority": "balanced", "np_phase": "auto",
                                   "np_pool_mode": _POOL_MODES[0], "np_pool": [], "np_results": 6, "np_result": None}
    defaults.update({f"np_ally_{p}": None for p in POSITIONS})
    defaults.update({f"np_enemy_{i}": None for i in range(5)})
    defaults.update({f"np_enemy_pos_{i}": None for i in range(5)})
    for k, v in defaults.items():
        st.session_state.setdefault(k, v)
    st.caption("Recommend the single most valuable next pick for the current champion select. Each candidate is assessed "
               "for team value, lane counter and strategic counter separately; the rest of your draft is simulated with the "
               "existing search.")
    with st.expander("How the next-pick assessment works", expanded=False):
        cfg = load_next_pick_config()
        st.markdown("\n".join(f"- **{p['label']}:** {p['rationale']}" for p in cfg["perspectives"].values()))
        st.markdown(f"- **Combination:** {cfg['combination']['rationale']}\n- **Pick timing:** {cfg['phases']['rule']}")
        st.caption(cfg["status_note"])
    _inputs(traits)
    if not st.button("Recommend next pick", type="primary", key="np_generate"):
        res = st.session_state.get("np_result")
        if res is None:
            st.info("Enter what is known about the draft (any of it may be empty), then press **Recommend next pick**.")
        else:
            _results(res, traits)
        return
    pool_mode = st.session_state.get("np_pool_mode") == _POOL_MODES[1]
    my = st.session_state.get("np_my_position")
    state = build_state({p: st.session_state.get(f"np_ally_{p}") for p in POSITIONS},
                        [(st.session_state.get(f"np_enemy_{i}"), st.session_state.get(f"np_enemy_pos_{i}")) for i in range(5)],
                        list(st.session_state.get("np_bans") or []), None if my == _ANY else my,
                        list(st.session_state.get("np_pool") or []) if pool_mode else None,
                        str(st.session_state.get("np_phase")))
    check = check_state(state, traits, pool_mode=pool_mode)
    if not check.ok:
        st.session_state["np_result"] = None
        for e in check.errors:
            st.error(e)
        return
    try:
        with st.spinner("Assessing candidates and simulating the rest of the draft…"):
            res = run_ui_next_pick(state, str(st.session_state.get("np_priority")), int(st.session_state["np_results"]))
    except ValueError as exc:
        st.session_state["np_result"] = None
        st.error(str(exc))
        return
    st.session_state["np_result"] = res
    _results(res, traits)
