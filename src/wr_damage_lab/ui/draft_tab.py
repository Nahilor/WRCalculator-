"""Draft Optimizer tab (M4.1): Streamlit rendering over ``ui.draft_helpers`` and the M4 draft engine."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from wr_damage_lab.draft import POSITIONS, ChampionDraftTraits, load_draft_traits, score_composition
from wr_damage_lab.ui.charts import draft_dimension_comparison_figure
from wr_damage_lab.ui.lane_tab import render_lane_mode
from wr_damage_lab.ui.next_pick_tab import render_next_pick_mode
from wr_damage_lab.ui.draft_helpers import (
    KNOWN_LIMITATIONS,
    POSITION_LABELS,
    DraftRun,
    champion_options,
    clean_picks,
    comparison_dataframe,
    data_transparency,
    dimension_contributions,
    enemy_rules_dataframe,
    explain_difference,
    full_picks,
    rank_labels,
    run_ui_draft,
    team_traits_dataframe,
    validate_draft_inputs,
)

_MODES = ("Full draft optimization", "Lane counter-pick", "Best next pick")

_DISCLAIMER = (
    "**Heuristic composition score (0–100).** Rule-based and transparent. It is **not a win probability** "
    "and is not calibrated on match results. No matchup or counter-pick statistics are used."
)
_BREAKDOWN_COLUMNS = ["Dimension", "Status", "Score (0-1)", "Weight", "Points", "Value", "Reason (from evaluator)",
                      "Evidence", "Confidence"]


@st.cache_resource
def _draft_traits() -> dict[str, ChampionDraftTraits]:
    return load_draft_traits()


def _picks_from_state(team: str) -> dict[str, str]:
    return clean_picks({p: st.session_state.get(f"draft_{team}_{p}") for p in POSITIONS})


def _signature(allies: dict[str, str], enemy: dict[str, str], bans: list[str], settings: dict[str, object]) -> str:
    return repr((sorted(allies.items()), sorted(enemy.items()), sorted(bans), sorted(settings.items())))


def _clear_draft() -> None:
    for team in ("ally", "enemy"):
        for p in POSITIONS:
            st.session_state[f"draft_{team}_{p}"] = None
    st.session_state["draft_bans"] = []
    st.session_state["draft_run"] = None
    st.session_state["draft_run_sig"] = None
    st.session_state["draft_run_warnings"] = []


def _render_transparency() -> None:
    prov = data_transparency()
    with st.expander("Data sources, versions and known limitations", expanded=False):
        c1, c2, c3 = st.columns(3)
        c1.metric("Effective combat-data patch", prov.effective_combat_patch)
        c2.metric("Champion-trait source patch", prov.source_patch)
        c3.metric("Champions with traits", prov.champions)
        st.markdown(f"**Champion-trait source:** {prov.source}")
        st.markdown(
            "\n".join(f"- **{k.capitalize()}:** {v}" for k, v in prov.statuses.items())
            + "\n- **Damage split and combat style:** Champion Profile Service over effective "
            f"{prov.effective_combat_patch} kits (damage split derived; combat style assumed)."
        )
        st.caption(
            "Tencent's 1–3 damage / durability / utility ratings are official champion-select design ratings. "
            "They are not measured competitive statistics."
        )
        st.markdown("**Known limitations**\n" + "\n".join(f"- {x}" for x in KNOWN_LIMITATIONS))


def _render_inputs(traits: dict[str, ChampionDraftTraits]) -> None:
    ids = champion_options(traits)
    options: list[str | None] = [None, *ids]

    def fmt(c: str | None) -> str:
        return "— open —" if c is None else traits[c].display_name

    col_a, col_e = st.columns(2)
    for col, team, title in ((col_a, "ally", "Your team"), (col_e, "enemy", "Enemy team")):
        with col:
            st.markdown(f"#### {title}")
            for p in POSITIONS:
                key = f"draft_{team}_{p}"
                st.session_state.setdefault(key, None)
                st.selectbox(POSITION_LABELS[p], options, format_func=fmt, key=key, placeholder="— open —")
    st.multiselect("Bans", ids, format_func=lambda c: traits[c].display_name, key="draft_bans",
                   placeholder="Choose banned champions")


def _render_settings() -> dict[str, object]:
    with st.expander("Search settings", expanded=False):
        s1, s2, s3, s4 = st.columns(4)
        method = s1.radio("Search method", ["exhaustive", "beam"], key="draft_method",
                          help="Exhaustive is exact over the reduced candidate sets (default). Beam is faster but can miss the best draft (D26).")
        cands = s2.slider("Candidates per open position", 3, 8, key="draft_candidates",
                          help="Top champions per open position kept for the search (reduced sets).")
        results = s3.slider("Recommendations shown", 2, 10, key="draft_results")
        beam = s4.slider("Beam width", 5, 200, key="draft_beam", disabled=method != "beam")
        off = st.checkbox("Allow off-position candidates", key="draft_off_position",
                          help="By default only champions officially listed for a position are candidates.")
    return {"method": method, "candidates": cands, "results": results, "beam": beam if method == "beam" else 0,
            "off": off}


def _render_option(run: DraftRun, i: int, rank: str, traits: dict[str, ChampionDraftTraits]) -> None:
    opt = run.options[i]
    picks = full_picks(run, opt)
    head = " · ".join(f"{POSITION_LABELS[p]}: {traits[c].display_name}" for p, c in picks.items())
    with st.expander(f"#{rank} — {opt.score.value:.2f}/100 — {head}", expanded=i == 0):
        new = [POSITION_LABELS[p] for p in opt.picks]
        if new:
            st.caption("Recommended for: " + ", ".join(new) + ". Other positions are your fixed picks.")
        st.dataframe(dimension_contributions(opt.score)[_BREAKDOWN_COLUMNS], hide_index=True, width="stretch")
        st.caption("Points = weight × score ÷ total active weight × 100; they sum to the overall score "
                   "(up to rounding). Inactive dimensions are excluded from the total.")
        if opt.score.enemy is not None:
            st.markdown("**Enemy-responsive rules** (unknown enemy traits never trigger a rule)")
            st.dataframe(enemy_rules_dataframe(opt.score), hide_index=True, width="stretch")
        st.markdown("**Evaluator inputs for this draft**")
        st.dataframe(team_traits_dataframe(picks, traits), hide_index=True, width="stretch")


def _render_comparison(run: DraftRun, ranks: list[str], traits: dict[str, ChampionDraftTraits]) -> None:
    st.markdown("### Compare drafts")
    labels = [f"Draft #{i + 1} (rank {ranks[i]}, {o.score.value:.2f})" for i, o in enumerate(run.options)]
    chosen = st.multiselect("Drafts to compare", list(range(len(labels))), default=list(range(min(3, len(labels)))),
                            format_func=lambda i: labels[i], key="draft_compare")
    if len(chosen) < 2:
        st.info("Choose at least two drafts to compare.")
        return
    chosen = sorted(chosen)
    table = comparison_dataframe(run, chosen, traits)
    st.dataframe(table, hide_index=True, width="stretch", height=36 * (len(table) + 1) + 4)
    rows = []
    for i in chosen:
        c = dimension_contributions(run.options[i].score)
        for _, r in c[c["Points"].notna()].iterrows():
            rows.append({"Dimension": r["Dimension"], "Draft": f"Draft #{i + 1}", "Points": r["Points"]})
    st.plotly_chart(draft_dimension_comparison_figure(pd.DataFrame(rows)), width="stretch")
    st.markdown("**Why the scores differ (from the evaluator's dimension points)**")
    base = chosen[0]
    for j in chosen[1:]:
        st.markdown("\n".join(f"- {line}" for line in explain_difference(run, base, j, traits)))


def _render_results(run: DraftRun, traits: dict[str, ChampionDraftTraits]) -> None:
    st.info(_DISCLAIMER)
    if run.enemy:
        enemy_score = score_composition(run.enemy, traits)
        with st.expander(f"Enemy composition analysis ({len(run.enemy)}/5 picks)", expanded=False):
            st.dataframe(dimension_contributions(enemy_score)[_BREAKDOWN_COLUMNS], hide_index=True,
                         width="stretch")
            st.caption(f"Enemy heuristic composition score: {enemy_score.value:.2f}/100 (not a win probability).")
    if run.mode == "score_only":
        st.markdown("### Your composition")
        _render_option(run, 0, "1", traits)
        return
    if not run.options:
        st.warning("The search found no complete draft. Try more candidates per position or fewer bans.")
        return
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Search method", run.method)
    m2.metric("Drafts evaluated", f"{run.evaluated:,}")
    m3.metric("Search time", f"{run.seconds:.2f} s")
    m4.metric("Drafts tied at the top score", run.tied_at_top)
    if run.tied_at_top > 1:
        st.warning(
            f"{run.tied_at_top} evaluated drafts share the top score of {run.options[0].score.value:.2f}. "
            "The evaluator has no evidence that separates them; they are listed alphabetically, not by preference."
        )
    with st.expander("Candidates considered per open position", expanded=False):
        st.dataframe(pd.DataFrame([{"Position": POSITION_LABELS[p], "Candidates (best marginal score first)":
                                    ", ".join(traits[c].display_name for c in cs)} for p, cs in run.candidates.items()]),
                     hide_index=True, width="stretch")
    ranks = rank_labels(run.options)
    st.markdown("### Recommended drafts")
    st.caption("Ranks marked '=' are ties on the engine's two-decimal score.")
    for i in range(len(run.options)):
        _render_option(run, i, ranks[i], traits)
    _render_comparison(run, ranks, traits)


@st.fragment
def render_draft_tab() -> None:
    """Render the Draft Optimizer tab.

    A fragment: widget changes here rerun only this tab, not the whole app (whose full run
    recomputes the simulator and optimizer tabs, ~35 s on first load).
    """
    st.subheader("Draft Optimizer")
    traits = _draft_traits()
    st.radio("Mode", _MODES, horizontal=True, key="draft_mode",
             help="Full draft optimization scores whole team compositions; Lane counter-pick assesses one lane "
                  "matchup; Best next pick recommends the next single pick. They are separate evaluations.")
    _render_transparency()
    if st.session_state.get("draft_mode") == _MODES[1]:
        render_lane_mode(traits)
        return
    if st.session_state.get("draft_mode") == _MODES[2]:
        render_next_pick_mode(traits)
        return
    _render_full_draft(traits)


def _render_full_draft(traits: dict[str, ChampionDraftTraits]) -> None:
    st.caption("Pick allies and enemies by position, leave positions open, add bans, and generate recommended "
               "compositions. " + "Scores are heuristics, never win probabilities.")
    for key, default in (("draft_run", None), ("draft_run_sig", None), ("draft_run_warnings", []),
                         ("draft_method", "exhaustive"), ("draft_candidates", 6), ("draft_results", 5),
                         ("draft_beam", 25), ("draft_off_position", False), ("draft_bans", [])):
        st.session_state.setdefault(key, default)
    _render_inputs(traits)
    settings = _render_settings()
    allies, enemy = _picks_from_state("ally"), _picks_from_state("enemy")
    bans = list(st.session_state.get("draft_bans") or [])
    sig = _signature(allies, enemy, bans, settings)

    b1, b2, _ = st.columns([1.4, 1, 3])
    generate = b1.button("Generate recommendations", type="primary", width="stretch", key="draft_generate")
    b2.button("Clear draft", on_click=_clear_draft, width="stretch", key="draft_clear")

    if generate:
        check = validate_draft_inputs(allies, enemy, bans, traits)
        if not check.ok:
            st.session_state["draft_run"] = None
            st.session_state["draft_run_sig"] = None
            for e in check.errors:
                st.error(e)
            return
        try:
            run = run_ui_draft(allies, enemy, bans, method=str(settings["method"]),
                               candidates=int(settings["candidates"]),  # type: ignore[call-overload]
                               beam_width=int(settings["beam"]) or 25,  # type: ignore[call-overload]
                               results=int(settings["results"]),  # type: ignore[call-overload]
                               allow_off_position=bool(settings["off"]))
        except ValueError as exc:
            st.session_state["draft_run"] = None
            st.error(str(exc))
            return
        st.session_state["draft_run"] = run
        st.session_state["draft_run_sig"] = sig
        st.session_state.pop("draft_compare", None)  # draft count may differ from the previous run
        st.session_state["draft_run_warnings"] = check.warnings

    run = st.session_state.get("draft_run")
    if run is None:
        st.info("Nothing generated yet. Choose any picks (or none), then press **Generate recommendations**. "
                "Open positions are filled by the search; with all five ally positions filled, your draft is scored.")
        return
    if st.session_state.get("draft_run_sig") != sig:
        st.warning("Inputs changed since these results were generated. Press **Generate recommendations** to update.")
    for w in st.session_state.get("draft_run_warnings") or []:
        st.caption(f"⚠ {w}")
    _render_results(run, traits)
