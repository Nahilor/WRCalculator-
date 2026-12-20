"""Phase 6: Wild Rift–inspired visual Streamlit interface for Wild Rift Damage Lab."""

import html

import pandas as pd
import streamlit as st

from wr_damage_lab.localization import (
    ability_display_description,
    ability_display_name,
    champion_display_name,
    champion_display_title,
)
from wr_damage_lab.champions import (
    CombatStyle,
    GenericChampionKitDefinition,
    GenericSkillRanks,
    HweiKitDefinition,
    HweiSkillRanks,
    TargetProfile,
    YoneKitDefinition,
    YoneSkillRanks,
    classify_combat_style,
    classify_kit_damage_profile,
    combat_style_description,
    combat_style_label,
    is_generic_kit,
    is_generic_stats,
    is_hwei_kit,
    is_hwei_stats,
    is_yone_kit,
    resolve_champion_stacks,
)
from wr_damage_lab.data_loader import (
    ChampionKit,
    GameDatabase,
    load_all_kits,
    load_game_database,
)
from wr_damage_lab.database import BuildLabRepository, SavedBuildRecord
from wr_damage_lab.engine import CritMode
from wr_damage_lab.models import (
    BuildValidationError,
    ItemDefinition,
    RuneDefinition,
    RuneSlot,
    can_add_rune,
    classify_rune_page_slots,
    validate_build_runes,
)
from wr_damage_lab.optimizer import (
    PRESET_ENEMY_COMPS,
    BuildProgressionResult,
    ChampionLeaderboardResult,
    CustomObjectiveWeights,
    OptimizationObjective,
    OptimizationResult,
    WeightedTarget,
    champion_archetype,
    estimate_enemy_incoming_dps,
    kit_prefers_ap,
)
from wr_damage_lab.simulator import (
    CombatMode,
    ComboSimulationResult,
    RealisticModeProfile,
    SimulationOptions,
)
from wr_damage_lab.ui.draft_tab import render_draft_tab
from wr_damage_lab.ui.charts import (
    build_comparison_figure,
    combat_sequence_comparison_figure,
    cumulative_damage_timeline_figure,
    damage_by_action_bar_figure,
    damage_type_donut_figure,
    item_marginal_attribution_figure,
    leaderboard_bar_figure,
    monte_carlo_distribution_figure,
    multi_scenario_comparison_figure,
    pareto_frontier_figure,
    resistance_curve_figure,
)
from wr_damage_lab.ui.helpers import (
    BULK_EXCLUDE_GROUPS,
    CHAMPION_STARTER_LOADOUTS,
    COMBO_PRESETS,
    GENERIC_COMBO_PRESETS,
    HWEI_COMBO_PRESETS,
    OBJECTIVE_LABELS,
    TARGET_PRESETS,
    SkillRanks,
    action_breakdown_dataframe,
    analyze_ui_enemy_champion,
    analyze_ui_enemy_team,
    build_to_query_params,
    combat_sequence_dataframe,
    compute_effective_stats_snapshot,
    compute_ehp_snapshot,
    deserialize_build_payload,
    format_stat_badges,
    get_icon_data_uri,
    item_alternatives_dataframe,
    leaderboard_dataframe,
    marginal_attribution_dataframe,
    multi_scenario_dataframe,
    optimization_results_dataframe,
    pair_synergy_dataframe,
    pareto_dataframe,
    parse_query_params_build,
    proc_attribution_dataframe,
    progression_dataframe,
    resistance_sweep_dataframe,
    resolve_bulk_excluded_item_ids,
    run_practice_tool_benchmarks,
    run_ui_explain_item,
    run_ui_leaderboard,
    run_ui_monte_carlo,
    run_ui_multi_scenario,
    run_ui_optimization,
    run_ui_progression,
    run_ui_sequence_and_attribution,
    run_ui_simulation,
    serialize_build_payload,
    simulation_timeline_dataframe,
    starter_loadout_for_champion,
    verification_matrix_dataframe,
)
from wr_damage_lab.validation import run_validation_laboratory

_HEXTECH_CSS = """
<style>
    .stApp {
        background: radial-gradient(circle at top right, #112240 0%, #091428 55%, #060D1A 100%);
        color: #F0E6D2;
    }
    .wr-card {
        background: linear-gradient(145deg, rgba(16, 30, 56, 0.95), rgba(9, 20, 40, 0.95));
        border: 1px solid rgba(200, 155, 60, 0.45);
        border-radius: 10px;
        padding: 10px 12px;
        margin-bottom: 8px;
    }
    .wr-slot-empty {
        background: rgba(12, 22, 42, 0.65);
        border: 1px dashed rgba(200, 155, 60, 0.35);
        border-radius: 10px;
        padding: 12px;
        text-align: center;
        color: #7A8BA6;
        font-size: 0.85rem;
        margin-bottom: 8px;
    }
    .wr-hero-banner {
        background: linear-gradient(90deg, rgba(18, 36, 66, 0.98) 0%, rgba(11, 22, 44, 0.92) 100%);
        border: 1px solid #C89B3C;
        border-radius: 12px;
        padding: 14px 18px;
        margin-bottom: 12px;
    }
    .wr-badge {
        display: inline-block;
        background: rgba(200, 155, 60, 0.16);
        border: 1px solid rgba(200, 155, 60, 0.45);
        color: #F0E6D2;
        border-radius: 5px;
        padding: 1px 6px;
        margin: 2px 3px 2px 0;
        font-size: 0.74rem;
        font-weight: 600;
    }
    .wr-gold {
        color: #F0B941;
        font-weight: 700;
        font-size: 0.82rem;
    }
    .wr-stat-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(110px, 1fr));
        gap: 8px;
        margin: 8px 0 14px 0;
    }
    .wr-stat-box {
        background: rgba(14, 27, 50, 0.9);
        border: 1px solid rgba(100, 130, 175, 0.3);
        border-radius: 8px;
        padding: 8px 10px;
    }
    .wr-stat-label {
        font-size: 0.72rem;
        color: #9AA9C2;
        text-transform: uppercase;
        letter-spacing: 0.04em;
    }
    .wr-stat-value {
        font-size: 1.05rem;
        font-weight: 700;
        color: #F0E6D2;
    }
    .wr-dmg-bar {
        display: flex;
        height: 14px;
        border-radius: 7px;
        overflow: hidden;
        background: #101D34;
        border: 1px solid rgba(200, 155, 60, 0.35);
        margin: 6px 0 12px 0;
    }
    .wr-combo-chip {
        display: inline-block;
        background: #16294B;
        border: 1px solid #C89B3C;
        color: #F0E6D2;
        border-radius: 14px;
        padding: 3px 10px;
        margin: 2px 3px;
        font-size: 0.8rem;
        font-weight: 700;
    }
</style>
"""


def _compact_html(raw: str) -> str:
    """Strip indentation and blank lines so CommonMark never splits HTML blocks into code/text."""
    return "\n".join(line.strip() for line in raw.splitlines() if line.strip())


_CACHE_SCHEMA_VERSION = "7.3h-kit-guard-2"


@st.cache_resource
def _load_resources(
    schema_version: str = _CACHE_SCHEMA_VERSION,
) -> tuple[GameDatabase, dict[str, ChampionKit]]:
    _ = schema_version
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    return db, kits


def _resources_match_current_classes(db: object, kits: object) -> bool:
    """Detect stale ``@st.cache_resource`` Pydantic objects left behind by module reloads."""
    if not isinstance(db, GameDatabase) or not isinstance(kits, dict):
        return False
    yone = kits.get("yone")
    hwei = kits.get("hwei")
    if yone is None or not isinstance(yone, YoneKitDefinition):
        return False
    if hwei is None or not isinstance(hwei, HweiKitDefinition):
        return False
    for cid, kit in kits.items():
        if cid not in ("yone", "hwei") and not isinstance(kit, GenericChampionKitDefinition):
            return False
    return True


def _load_fresh_resources() -> tuple[GameDatabase, dict[str, ChampionKit]]:
    db, kits = _load_resources()
    if not _resources_match_current_classes(db, kits):
        _load_resources.clear()
        db, kits = _load_resources()
    return db, kits


def _sanitize_session_state() -> None:
    """Drop stale Pydantic instances from ``st.session_state`` after module hot-reloads."""
    expected: tuple[tuple[str, type], ...] = (
        ("last_opt_result", OptimizationResult),
        ("last_prog_result", BuildProgressionResult),
        ("last_leaderboard_result", ChampionLeaderboardResult),
    )
    for key, cls in expected:
        val = st.session_state.get(key)
        if val is not None and not isinstance(val, cls):
            st.session_state[key] = None
    pinned = st.session_state.get("pinned_build_a")
    if isinstance(pinned, dict):
        res = pinned.get("result")
        if res is not None and not isinstance(res, ComboSimulationResult):
            st.session_state["pinned_build_a"] = None


@st.cache_resource
def _get_repository() -> BuildLabRepository:
    return BuildLabRepository()


def _apply_starter_loadout(champion_id: str, kit: ChampionKit) -> None:
    starter = starter_loadout_for_champion(champion_id, kit)
    st.session_state.champion_id = champion_id
    st.session_state.boots_id = starter["boots_id"]
    st.session_state.enchantment_id = None
    st.session_state.core_item_ids = list(starter["core_item_ids"])  # type: ignore[arg-type]
    st.session_state.keystone_id = starter["keystone_id"]
    st.session_state.minor_rune_ids = list(starter["minor_rune_ids"])  # type: ignore[arg-type]
    st.session_state.combo_tokens = list(starter["combo_tokens"])  # type: ignore[arg-type]
    st.session_state.champion_stacks_override = None
    st.session_state.last_opt_result = None
    st.session_state.last_prog_result = None
    st.session_state.pinned_build_a = None


def _init_state() -> None:
    yone_starter = CHAMPION_STARTER_LOADOUTS["yone"]
    defaults: dict[str, object] = {
        "champion_id": "yone",
        "hero_champ_select": "yone",
        "hero_level": 15,
        "boots_id": yone_starter["boots_id"],
        "enchantment_id": None,
        "core_item_ids": list(yone_starter["core_item_ids"]),  # type: ignore[arg-type]
        "keystone_id": yone_starter["keystone_id"],
        "minor_rune_ids": list(yone_starter["minor_rune_ids"]),  # type: ignore[arg-type]
        "combo_tokens": list(yone_starter["combo_tokens"]),  # type: ignore[arg-type]
        "champion_stacks_override": None,
        "track_mana_budget": False,
        "query_params_loaded": False,
        "target_preset": "Practice Dummy",
        "target_max_hp": 2500.0,
        "target_armor": 100.0,
        "target_mr": 60.0,
        "target_bonus_hp": 500.0,
        "target_grievous_wounds": 0.0,
        "target_heal_per_sec": 0.0,
        "target_shield_amount": 0.0,
        "target_shield_cooldown": 10.0,
        "combat_mode": CombatMode.THEORETICAL.value,
        "real_hit_prob": 0.80,
        "real_downtime_pct": 12,
        "real_cc_disruption": 0.60,
        "lab_sim_mode": "Fixed Combo",
        "lab_fight_window": 5.0,
        "lab_include_e": True,
        "lab_include_r": True,
        "opt_sim_mode": "Timed Fight (AS & CD Aware)",
        "opt_fight_window": 5.0,
        "opt_include_e": True,
        "opt_include_r": True,
        "pinned_build_a": None,
        "last_opt_result": None,
        "last_prog_result": None,
        "last_leaderboard_result": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value
    pending = st.session_state.pop("_pending_updates", None)
    if isinstance(pending, dict):
        for key, value in pending.items():
            st.session_state[key] = value


def _icon_img_tag(kind: str, asset_id: str, size: int = 44, radius: int = 8) -> str:
    uri = get_icon_data_uri(kind, asset_id)
    if uri:
        return (
            f'<img src="{uri}" width="{size}" height="{size}" '
            f'style="border-radius:{radius}px; border:1px solid #C89B3C; object-fit:cover; flex-shrink:0;" />'
        )
    return (
        f'<div style="width:{size}px; height:{size}px; border-radius:{radius}px; '
        'border:1px solid #C89B3C; background:#16294B; display:flex; align-items:center; '
        'justify-content:center; font-weight:700; color:#F0E6D2; flex-shrink:0;">?</div>'
    )


def _render_item_explanation_panel(exp) -> None:
    """Display exact quantitative reasons why a specific item was selected over alternatives."""
    st.markdown(f"#### Why `{exp.target_item_name}` Was Chosen ({exp.slot_kind.title()} • {exp.cost:,}g)")
    for reason in exp.summary_reasons:
        st.markdown(f"- {reason}")
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Score Delta", f"{exp.score_delta:+.1f}")
    m2.metric("Damage Delta", f"{exp.damage_delta:+.1f}", f"{exp.damage_delta_pct:+.1f}%")
    m3.metric("DPS Delta", f"{exp.dps_delta:+.1f} / s", f"Burst 1.5s {exp.burst_delta:+.1f}")
    m4.metric("Avg EHP Delta", f"{exp.ehp_delta:+,.0f}")
    m5.metric(
        "Proc Dmg",
        f"{exp.proc_damage_attributed:.1f}" if exp.proc_damage_attributed > 0.0 else "Stat / Crit",
        f"AS {exp.attack_speed_delta:+.2f} | CD {exp.cooldown_delta:+.2f}s",
    )
    if exp.alternatives:
        st.markdown("**Head-to-Head Slot Replacement Comparison (Same Build, Only This Slot Swapped)**")
        st.dataframe(item_alternatives_dataframe(exp), hide_index=True, use_container_width=True)


def _render_item_card_html(item: ItemDefinition, *, compact: bool = False) -> str:
    img_html = _icon_img_tag("items", item.id, size=40 if compact else 48)
    badges = format_stat_badges(item.stats)
    badges_html = "".join(f'<span class="wr-badge">{html.escape(b)}</span>' for b in badges[:5])
    passive_line = ""
    if not compact and item.passives:
        desc = html.escape(item.passives[0].description)
        pname = html.escape(item.passives[0].name)
        passive_line = f'<div style="font-size:0.75rem; color:#9EB0CC; margin-top:4px;"><b>{pname}:</b> {desc}</div>'
    t3_tag = ' <span style="font-size:0.7rem; color:#F0B941;">[T3]</span>' if item.tier == 3 else ""
    group_note = (
        f' <span style="font-size:0.72rem; color:#E88B68;">[{html.escape(item.exclusive_group)}]</span>'
        if item.exclusive_group and not item.is_boots
        else ""
    )
    return _compact_html(
        f"""
    <div class="wr-card">
      <div style="display:flex; gap:10px; align-items:flex-start;">
        {img_html}
        <div style="flex:1; min-width:0;">
          <div style="display:flex; justify-content:space-between; gap:6px;">
            <span style="font-weight:700; color:#F0E6D2; font-size:0.9rem;">{html.escape(item.name)}{t3_tag}{group_note}</span>
            <span class="wr-gold">{item.cost}g</span>
          </div>
          <div style="margin-top:3px;">{badges_html or '<span style="font-size:0.74rem; color:#8A9BB8;">Passive / Utility</span>'}</div>
          {passive_line}
        </div>
      </div>
    </div>
    """
    )


def _render_rune_card_html(rune: RuneDefinition) -> str:
    img_html = _icon_img_tag("runes", rune.id, size=38, radius=19)
    desc = html.escape(rune.passives[0].description) if rune.passives else ""
    return _compact_html(
        f"""
    <div class="wr-card">
      <div style="display:flex; gap:10px; align-items:center;">
        {img_html}
        <div style="flex:1; min-width:0;">
          <div style="font-weight:700; color:#F0E6D2; font-size:0.86rem;">
            {html.escape(rune.name)}
            <span style="font-size:0.7rem; color:#C89B3C; text-transform:uppercase; margin-left:6px;">{html.escape(rune.slot.value)}</span>
          </div>
          <div style="font-size:0.74rem; color:#9EB0CC; margin-top:2px;">{desc}</div>
        </div>
      </div>
    </div>
    """
    )


def _render_hero_banner(
    db: GameDatabase,
    kits: dict[str, ChampionKit],
) -> tuple[str, int, SkillRanks, CritMode, bool, int, bool, bool, bool, bool, int | None]:
    champ_ids = sorted(
        (cid for cid in db.champions if cid in kits),
        key=lambda cid: (0 if cid == "yone" else 1 if cid == "hwei" else 2, db.champions[cid].name),
    )
    if st.session_state.hero_champ_select not in champ_ids:
        st.session_state.hero_champ_select = champ_ids[0]
    h_left, h_right = st.columns([3.4, 1.3], vertical_alignment="center")
    selected_champ_id = h_right.selectbox(
        "Champion",
        options=champ_ids,
        key="hero_champ_select",
        format_func=lambda cid: (
            f"{champion_display_name(cid, db.get_champion(cid).name)} — "
            f"{champion_display_title(cid, db.get_champion(cid).title)}"
        ),
    )
    if selected_champ_id != st.session_state.champion_id:
        _apply_starter_loadout(selected_champ_id, kits[selected_champ_id])
        st.rerun()

    champ = db.get_champion(selected_champ_id)
    kit = kits[selected_champ_id]
    arch = champion_archetype(kit).capitalize()
    c_style = classify_combat_style(kit)
    style_lbl = combat_style_label(c_style)
    style_desc = combat_style_description(c_style)
    champ_uri = get_icon_data_uri("champions", selected_champ_id)
    avatar_html = (
        f'<img src="{champ_uri}" width="64" height="64" '
        'style="border-radius:50%; border:2px solid #C89B3C; object-fit:cover;" />'
        if champ_uri
        else ""
    )

    h_left.markdown(
        _compact_html(
            f"""
        <div class="wr-hero-banner">
          <div style="display:flex; align-items:center; gap:14px; flex-wrap:wrap;">
            {avatar_html}
            <div>
              <div style="font-size:1.45rem; font-weight:800; color:#F0E6D2; line-height:1.15;">
                Wild Rift Damage Lab — {html.escape(champ.name)}
                <span class="wr-badge" style="margin-left:8px; vertical-align:middle;">{html.escape(arch)}</span>
                <span class="wr-badge" style="vertical-align:middle;">{html.escape(style_lbl)}</span>
              </div>
              <div style="font-size:0.85rem; color:#9EB0CC; margin-top:3px;">
                Patch <b style="color:#F0B941;">{html.escape(db.metadata.patch_version)}</b> •
                {len(champ_ids)} Champions • {len(db.items)} Items • {len(db.runes)} Runes • Base Crit 200% • AS Cap 3.0
              </div>
            </div>
          </div>
        </div>
        """
        ),
        unsafe_allow_html=True,
    )

    c_lvl, c_q, c_w, c_e, c_r, c_crit, c_stack, c_alac = st.columns([1.8, 0.7, 0.7, 0.7, 0.7, 1.3, 1.1, 1.2])
    level = int(c_lvl.slider("Level", min_value=1, max_value=15, key="hero_level"))
    q_rank = int(c_q.number_input("Q Rank", min_value=1, max_value=4, value=4))
    w_rank = int(c_w.number_input("W Rank", min_value=1, max_value=4, value=4))
    e_rank = int(c_e.number_input("E Rank", min_value=1, max_value=4, value=4))
    r_rank = int(c_r.number_input("R Rank", min_value=1, max_value=3, value=3))
    crit_mode_str = c_crit.selectbox(
        "Crit Mode",
        options=[CritMode.EXPECTED.value, CritMode.GUARANTEED.value, CritMode.NONE.value],
        format_func=lambda m: {"expected": "Expected Avg", "guaranteed": "100% Crit", "none": "No Crits"}[m],
    )
    dynamic_stacking = c_stack.checkbox("In-Combat Stacks", value=True)
    alacrity_stacks = c_alac.slider("Alacrity Stacks", min_value=0, max_value=10, value=10)

    t_c1, t_c2, t_c3, t_c4 = st.columns([1.3, 1.5, 1.8, 1.1])
    assume_stacked = t_c1.checkbox(
        "Pre-Stacked Items (Yun Tal / Muramana)",
        value=True,
        help="Assume completed Yun Tal Wildarrows (+25% Crit), Muramana (+700 Mana), and RoA are fully stacked.",
    )
    track_mana = t_c4.checkbox(
        "Track Mana (OOM)",
        key="track_mana_budget",
        help="Track mana pool depletion & regen in extended generic-kit fights.",
    )
    cm_c1, cm_c2, cm_c3, cm_c4 = st.columns([1.4, 1.1, 1.1, 1.1])
    cm_c1.selectbox(
        "Combat Fidelity Mode",
        options=[CombatMode.THEORETICAL.value, CombatMode.REALISTIC.value],
        format_func=lambda v: "Theoretical (100% Hit)" if v == CombatMode.THEORETICAL.value else "Realistic (Accuracy & CC)",
        key="combat_mode",
        help="Compare idealized Theoretical uptime against Realistic skillshot accuracy, kiting downtime, and CC lockout.",
    )
    if st.session_state.combat_mode == CombatMode.REALISTIC.value:
        st.session_state.real_hit_prob = (
            float(cm_c2.slider("Skillshot Hit %", min_value=30, max_value=100, value=int(round(float(st.session_state.real_hit_prob) * 100)), step=5))
            / 100.0
        )
        st.session_state.real_downtime_pct = int(
            cm_c3.slider("Kiting Downtime %", min_value=0, max_value=40, value=int(st.session_state.real_downtime_pct), step=2)
        )
        st.session_state.real_cc_disruption = float(
            cm_c4.slider("Enemy CC Pause (s)", min_value=0.0, max_value=2.5, value=float(st.session_state.real_cc_disruption), step=0.2)
        )
    else:
        cm_c2.caption("Skillshot Hit: **100%**")
        cm_c3.caption("Downtime: **0%**")
        cm_c4.caption("CC Interrupt: **0.0s**")
    champion_stacks: int | None = None
    stackable_champs = {"veigar", "nasus", "senna", "smolder", "aurelion_sol", "kindred"}
    dmg_prof = classify_kit_damage_profile(kit)
    hero_summary_line = (
        f"Role: **{arch}** | Style: **{style_lbl}** | "
        f"Damage: **{dmg_prof.damage_output}** | Scaling: **{dmg_prof.scaling_summary}**"
    )
    if selected_champ_id == "hwei":
        e_stores_procs = True
        qw_empowered = t_c2.checkbox(
            "QW Isolated / CC Empowered",
            value=True,
            help="Assume target is isolated or immobilized when casting QW (Severing Bolt missing-HP bonus).",
        )
        t_c3.caption("Patch 7.3h Hwei: Passive 40-285 + 30% AP · QQ 70% AP + %MaxHP · R Explosion 70% AP.")
    elif selected_champ_id == "yone":
        qw_empowered = True
        e_stores_procs = t_c2.checkbox(
            "E Echoes Item/Rune Procs (Practice Tool)",
            value=True,
            help="Toggle off if Practice Tool testing shows Yone's Soul Unbound only stores champion basic attacks & abilities.",
        )
        t_c3.caption("Patch 7.3b Energized: 7 stacks/AA + movement · Fiendhunter Crit model editable via Practice Tool toggle.")
    elif selected_champ_id in stackable_champs:
        e_stores_procs = True
        qw_empowered = True
        default_st = resolve_champion_stacks(selected_champ_id, level=level, assume_stacked=assume_stacked)
        champion_stacks = int(
            t_c2.number_input(
                "Passive Stacks",
                min_value=0,
                max_value=2000,
                value=default_st,
                step=10,
                help=f"Configure infinite passive stacks for {champ.name}.",
            )
        )
        t_c3.caption(hero_summary_line)
    else:
        e_stores_procs = True
        qw_empowered = True
        t_c2.caption(hero_summary_line)
        t_c3.caption(style_desc)

    if is_generic_kit(kit):
        with st.expander(f"{champ.name} Kit, Ratios & Damage Types ({dmg_prof.damage_output} • {dmg_prof.scaling_summary})"):
            if kit.sources:
                st.caption(f"Source: {', '.join(kit.sources)} · Verification: {kit.verification_status.value}")
            for ab in (kit.passive, kit.q, kit.w, kit.e, kit.r):
                slot_lbl = "Passive" if ab.slot == "passive" else ab.slot.upper()
                ab_name = ability_display_name(kit.champion_id, ab.slot, ab.name)
                ab_desc_en = ability_display_description(kit.champion_id, ab.slot)
                cd_txt = f"CD: {'/'.join(f'{c:g}s' for c in ab.cooldown)}" if any(c > 0 for c in ab.cooldown) else "Passive / Toggle"
                if ab.components:
                    comp_parts = []
                    for comp in ab.components:
                        bits = []
                        if comp.base_damage:
                            bits.append("/".join(f"{b:g}" for b in comp.base_damage))
                        if comp.ap_ratio:
                            bits.append(f"{comp.ap_ratio * 100:g}% AP")
                        if comp.total_ad_ratio:
                            bits.append(f"{comp.total_ad_ratio * 100:g}% AD")
                        if comp.bonus_ad_ratio:
                            bits.append(f"{comp.bonus_ad_ratio * 100:g}% Bonus AD")
                        if comp.target_max_hp_ratio:
                            bits.append(f"{'/'.join(f'{x * 100:g}%' for x in comp.target_max_hp_ratio)} Max HP")
                        if comp.bonus_hp_ratio:
                            bits.append(f"{comp.bonus_hp_ratio * 100:g}% Bonus HP")
                        if comp.max_hp_ratio:
                            bits.append(f"{comp.max_hp_ratio * 100:g}% Max HP (own)")
                        if comp.armor_ratio:
                            bits.append(f"{comp.armor_ratio * 100:g}% Armor")
                        if comp.magic_resist_ratio:
                            bits.append(f"{comp.magic_resist_ratio * 100:g}% MR")
                        formula = " + ".join(bits) if bits else "Special / Proc"
                        comp_parts.append(f"**{comp.damage_type.value.upper()}** ({formula})")
                    st.markdown(f"- **{slot_lbl} — {ab_name}** ({cd_txt}): " + " · ".join(comp_parts))
                else:
                    st.markdown(f"- **{slot_lbl} — {ab_name}** ({cd_txt}): Utility / Buff / Crowd Control")
                if ab_desc_en:
                    st.caption(ab_desc_en)

    if is_hwei_kit(kit):
        ranks: SkillRanks = HweiSkillRanks(q=q_rank, w=w_rank, e=e_rank, r=r_rank)
    elif is_generic_kit(kit):
        ranks = GenericSkillRanks(q=q_rank, w=w_rank, e=e_rank, r=r_rank)
    else:
        ranks = YoneSkillRanks(q=q_rank, w=w_rank, e=e_rank, r=r_rank)
    return (
        selected_champ_id,
        level,
        ranks,
        CritMode(crit_mode_str),
        dynamic_stacking,
        alacrity_stacks,
        assume_stacked,
        e_stores_procs,
        qw_empowered,
        track_mana,
        champion_stacks,
    )


def _render_live_stats_strip(
    db: GameDatabase,
    kit: ChampionKit,
    *,
    champion_id: str,
    ranks: SkillRanks,
    level: int,
    item_ids: list[str],
    rune_ids: list[str],
    options: SimulationOptions,
    sim=None,
) -> None:
    eff = compute_effective_stats_snapshot(
        db.get_champion(champion_id),
        kit,
        level=level,
        items=db.get_items(item_ids),
        runes=db.get_runes(rune_ids),
        attack_speed_cap=options.attack_speed_cap,
        base_crit_multiplier=options.base_crit_multiplier,
        assume_stacked_items=options.assume_stacked_items,
        ranks=ranks,
        options=options,
    )
    phys_ehp, mag_ehp = compute_ehp_snapshot(eff, item_ids, level, sim=sim, rune_ids=rune_ids)
    s = eff.base_stats
    if is_hwei_stats(eff) or (
        is_generic_stats(eff) and eff.effective_ap > eff.effective_total_ad
    ):
        mpen_str = f"{s.flat_magic_pen:g} Flat"
        if s.pct_magic_pen:
            mpen_str += f" + {sum(s.pct_magic_pen) * 100:.0f}%"
        stat_boxes = [
            ("Health", f"{s.total_health:,.0f}"),
            ("Mana", f"{s.total_mana:,.0f}"),
            ("Effective AP", f"{eff.effective_ap:,.0f}"),
            ("Ability Haste", f"{s.ability_haste:,.0f} ({s.cooldown_reduction_pct * 100:.0f}% CDR)"),
            ("Q / W / E / R CD", f"{eff.q_cooldown:.1f}s / {eff.w_cooldown:.1f}s / {eff.e_cooldown:.1f}s / {eff.r_cooldown:.0f}s"),
            ("Magic Pen", mpen_str),
            ("Armor / MR", f"{s.total_armor:.0f} / {s.total_magic_resist:.0f}"),
            ("Phys / Mag EHP", f"{phys_ehp:,.0f} / {mag_ehp:,.0f}"),
            ("Build Gold", f"{s.total_gold_cost:,} g"),
        ]
    elif is_generic_stats(eff):
        pen_str = f"{s.flat_armor_pen:g} Flat"
        if s.pct_armor_pen:
            pen_str += f" + {sum(s.pct_armor_pen) * 100:.0f}%"
        stat_boxes = [
            ("Health", f"{s.total_health:,.0f}"),
            ("Total AD", f"{eff.effective_total_ad:,.0f}"),
            ("Attack Speed", f"{(eff.effective_attack_speed or s.total_attack_speed):.2f} / s"),
            ("Crit Chance", f"{min(1.0, eff.effective_crit_chance) * 100:.0f}%"),
            ("Q / W / E / R CD", f"{eff.q_cooldown:.1f}s / {eff.w_cooldown:.1f}s / {eff.e_cooldown:.1f}s / {eff.r_cooldown:.0f}s"),
            ("Armor / MR", f"{s.total_armor:.0f} / {s.total_magic_resist:.0f}"),
            ("Phys / Mag EHP", f"{phys_ehp:,.0f} / {mag_ehp:,.0f}"),
            ("Armor Pen", pen_str),
            ("Build Gold", f"{s.total_gold_cost:,} g"),
        ]
    else:
        pen_str = f"{s.flat_armor_pen:g} Flat"
        if s.pct_armor_pen:
            pen_str += f" + {sum(s.pct_armor_pen) * 100:.0f}%"
        stat_boxes = [
            ("Health", f"{s.total_health:,.0f}"),
            ("Total AD", f"{eff.effective_total_ad:,.0f}"),
            ("Attack Speed", f"{s.total_attack_speed:.2f} / s"),
            ("Crit Chance", f"{eff.effective_crit_chance * 100:.0f}%"),
            ("Q Cooldown", f"{eff.q_cooldown:.2f} s"),
            ("Armor / MR", f"{s.total_armor:.0f} / {s.total_magic_resist:.0f}"),
            ("Phys / Mag EHP", f"{phys_ehp:,.0f} / {mag_ehp:,.0f}"),
            ("Armor Pen", pen_str),
            ("Build Gold", f"{s.total_gold_cost:,} g"),
        ]
    boxes_html = "".join(
        f'<div class="wr-stat-box"><div class="wr-stat-label">{lbl}</div>'
        f'<div class="wr-stat-value">{val}</div></div>'
        for lbl, val in stat_boxes
    )
    st.markdown(f'<div class="wr-stat-grid">{boxes_html}</div>', unsafe_allow_html=True)


def _equip_item(item: ItemDefinition) -> None:
    if item.is_boots:
        st.session_state.boots_id = item.id
        return
    if item.is_enchantment:
        st.session_state.enchantment_id = item.id
        return
    core_ids: list[str] = list(st.session_state.core_item_ids)
    if item.id not in core_ids and len(core_ids) < 5:
        core_ids.append(item.id)
        st.session_state.core_item_ids = core_ids


def _render_loadout_and_shop(db: GameDatabase, *, prefers_ap: bool = False) -> None:
    left_col, right_col = st.columns([1.05, 1.35], gap="large")

    with left_col:
        h1, h2 = st.columns([2, 1])
        h1.subheader("Equipped Loadout (6 + Enchant)")
        if h2.button("Clear Items", use_container_width=True):
            st.session_state.boots_id = None
            st.session_state.enchantment_id = None
            st.session_state.core_item_ids = []
            st.rerun()

        boots_id = st.session_state.boots_id
        if boots_id:
            boots_item = db.get_item(boots_id)
            b_card, b_btn = st.columns([5, 1])
            b_card.markdown(_render_item_card_html(boots_item, compact=True), unsafe_allow_html=True)
            if b_btn.button("✕", key="rm_boots", help="Remove boots"):
                st.session_state.boots_id = None
                st.session_state.enchantment_id = None
                st.rerun()
        else:
            st.markdown('<div class="wr-slot-empty">Boots Slot (Empty)</div>', unsafe_allow_html=True)

        ench_id = st.session_state.get("enchantment_id")
        if ench_id and ench_id in db.items:
            ench_item = db.get_item(ench_id)
            e_card, e_btn = st.columns([5, 1])
            e_card.markdown(_render_item_card_html(ench_item, compact=True), unsafe_allow_html=True)
            if e_btn.button("✕", key="rm_enchant", help="Remove boot enchantment"):
                st.session_state.enchantment_id = None
                st.rerun()
        else:
            st.markdown('<div class="wr-slot-empty">Boot Enchantment Slot (Optional +500g)</div>', unsafe_allow_html=True)

        core_ids: list[str] = list(st.session_state.core_item_ids)
        for slot_idx in range(5):
            if slot_idx < len(core_ids):
                item = db.get_item(core_ids[slot_idx])
                c_card, c_up, c_dn, c_btn = st.columns([4.4, 0.55, 0.55, 0.65])
                c_card.markdown(_render_item_card_html(item, compact=True), unsafe_allow_html=True)
                if c_up.button("↑", key=f"up_core_{slot_idx}", disabled=(slot_idx == 0), help="Move item earlier"):
                    updated = list(st.session_state.core_item_ids)
                    updated[slot_idx - 1], updated[slot_idx] = updated[slot_idx], updated[slot_idx - 1]
                    st.session_state.core_item_ids = updated
                    st.rerun()
                if c_dn.button(
                    "↓",
                    key=f"dn_core_{slot_idx}",
                    disabled=(slot_idx >= len(core_ids) - 1),
                    help="Move item later",
                ):
                    updated = list(st.session_state.core_item_ids)
                    updated[slot_idx + 1], updated[slot_idx] = updated[slot_idx], updated[slot_idx + 1]
                    st.session_state.core_item_ids = updated
                    st.rerun()
                if c_btn.button("✕", key=f"rm_core_{slot_idx}", help=f"Remove {item.name}"):
                    updated = list(st.session_state.core_item_ids)
                    updated.pop(slot_idx)
                    st.session_state.core_item_ids = updated
                    st.rerun()
            else:
                st.markdown(
                    f'<div class="wr-slot-empty">Core Item Slot {slot_idx + 1} (Empty)</div>',
                    unsafe_allow_html=True,
                )

        st.subheader("Equipped Runes (1 Keystone + 3 Primary + 1 Secondary)")
        active_rune_ids = (
            [st.session_state.keystone_id] if st.session_state.keystone_id else []
        ) + list(st.session_state.minor_rune_ids)
        active_rune_objs = db.get_runes(active_rune_ids) if active_rune_ids else []
        rune_page_info = classify_rune_page_slots(active_rune_objs)
        ks_equipped: RuneDefinition | None = rune_page_info["keystone"]  # type: ignore[assignment]
        prim_tree: RuneSlot | None = rune_page_info["primary_tree"]  # type: ignore[assignment]
        sec_tree: RuneSlot | None = rune_page_info["secondary_tree"]  # type: ignore[assignment]
        prim_runes: list[RuneDefinition] = rune_page_info["primary_runes"]  # type: ignore[assignment]
        sec_runes: list[RuneDefinition] = rune_page_info["secondary_runes"]  # type: ignore[assignment]
        try:
            validate_build_runes(active_rune_objs)
        except BuildValidationError as exc:
            st.warning(str(exc))

        if active_rune_objs:
            ordered_display: list[tuple[str, RuneDefinition]] = []
            if ks_equipped is not None:
                ordered_display.append(("Keystone", ks_equipped))
            for r in prim_runes:
                ordered_display.append((f"Primary • {r.slot.value.capitalize()}", r))
            for r in sec_runes:
                ordered_display.append((f"Secondary • {r.slot.value.capitalize()}", r))
            rune_cols = st.columns(len(ordered_display))
            for idx, (slot_tag, rune) in enumerate(ordered_display):
                uri = get_icon_data_uri("runes", rune.id)
                with rune_cols[idx]:
                    if uri:
                        st.image(uri, width=42)
                    st.caption(f"**{rune.name}**\n{slot_tag}")
                    if st.button("✕", key=f"eq_rm_rune_{rune.id}", help=f"Remove {rune.name}"):
                        if rune.slot == RuneSlot.KEYSTONE:
                            st.session_state.keystone_id = None
                        else:
                            st.session_state.minor_rune_ids = [
                                rid for rid in st.session_state.minor_rune_ids if rid != rune.id
                            ]
                        st.rerun()
            prim_lbl = f"{prim_tree.value.capitalize()} ({len(prim_runes)}/3)" if prim_tree else "Primary (0/3)"
            sec_lbl = f"{sec_tree.value.capitalize()} ({len(sec_runes)}/1)" if sec_tree else "Secondary (0/1 different tree)"
            if rune_page_info["is_complete"]:
                st.caption(f"Legal 1+3+1 Rune Page • Keystone + {prim_lbl} + {sec_lbl}")
            else:
                st.caption(f"Incomplete Page • Keystone {'1/1' if ks_equipped else '0/1'} • {prim_lbl} • {sec_lbl}")
        else:
            st.caption("No runes selected.")

        st.subheader("Target Dummy")
        preset_names = list(TARGET_PRESETS.keys())
        chosen_preset = st.selectbox(
            "Target Preset",
            options=preset_names,
            index=preset_names.index(st.session_state.target_preset)
            if st.session_state.target_preset in preset_names
            else 0,
        )
        if chosen_preset != st.session_state.target_preset:
            st.session_state.target_preset = chosen_preset
            vals = TARGET_PRESETS[chosen_preset]
            st.session_state.target_max_hp = vals["max_hp"]
            st.session_state.target_armor = vals["armor"]
            st.session_state.target_mr = vals["magic_resist"]
            st.session_state.target_bonus_hp = vals["bonus_hp"]
            st.rerun()

        t1, t2, t3, t4, t5 = st.columns(5)
        st.session_state.target_max_hp = float(
            t1.number_input("Max HP", min_value=100.0, max_value=15000.0, value=float(st.session_state.target_max_hp), step=100.0)
        )
        st.session_state.target_armor = float(
            t2.number_input("Armor", min_value=0.0, max_value=600.0, value=float(st.session_state.target_armor), step=10.0)
        )
        st.session_state.target_mr = float(
            t3.number_input("Magic Resist", min_value=0.0, max_value=600.0, value=float(st.session_state.target_mr), step=10.0)
        )
        st.session_state.target_bonus_hp = float(
            t4.number_input("Bonus HP", min_value=0.0, max_value=10000.0, value=float(st.session_state.target_bonus_hp), step=100.0)
        )
        st.session_state.target_grievous_wounds = float(
            t5.selectbox(
                "Anti-Heal (GW)",
                options=[0.0, 0.40, 0.60],
                format_func=lambda v: f"{int(round(v * 100))}%",
                index=[0.0, 0.40, 0.60].index(
                    min([0.0, 0.40, 0.60], key=lambda v: abs(v - float(st.session_state.target_grievous_wounds)))
                ),
                help="Enemy Grievous Wounds anti-heal applied against self-sustain.",
            )
        )
        td1, td2, td3 = st.columns(3)
        st.session_state.target_heal_per_sec = float(
            td1.number_input("Enemy Heal/s", min_value=0.0, max_value=1500.0, value=float(st.session_state.target_heal_per_sec), step=20.0)
        )
        st.session_state.target_shield_amount = float(
            td2.number_input("Enemy Shield", min_value=0.0, max_value=4000.0, value=float(st.session_state.target_shield_amount), step=50.0)
        )
        st.session_state.target_shield_cooldown = float(
            td3.number_input("Shield CD (s)", min_value=1.0, max_value=30.0, value=float(st.session_state.target_shield_cooldown), step=1.0)
        )

    with right_col:
        shop_tab, rune_tab = st.tabs(["Item Shop", "Rune Page"])

        with shop_tab:
            f1, f2, f3 = st.columns([1.3, 1.0, 0.9])
            search_q = f1.text_input("Search items", placeholder="Infinity Edge, Spellblade, Crit...")
            cat_filter = f2.selectbox(
                "Category",
                options=["all", "physical", "boots", "enchantment", "magical", "defense", "support"],
                format_func=lambda c: c.capitalize(),
            )
            boot_tier_filter = f3.selectbox(
                "Boots Tier",
                options=["all", "tier2", "tier3"],
                format_func=lambda t: {"all": "All Tiers", "tier2": "Tier 2 Boots", "tier3": "Tier 3 (10:00+)"}[t],
            )

            equipped_ids = (
                ({st.session_state.boots_id} if st.session_state.boots_id else set())
                | ({st.session_state.enchantment_id} if st.session_state.get("enchantment_id") else set())
                | set(st.session_state.core_item_ids)
            )
            used_groups = {
                db.get_item(iid).exclusive_group
                for iid in st.session_state.core_item_ids
                if db.get_item(iid).exclusive_group
            }

            filtered = [
                item
                for item in db.items.values()
                if (cat_filter == "all" or item.category == cat_filter)
                and (
                    not item.is_boots
                    or boot_tier_filter == "all"
                    or (boot_tier_filter == "tier2" and item.tier == 2)
                    or (boot_tier_filter == "tier3" and item.tier == 3)
                )
                and (
                    not search_q.strip()
                    or search_q.lower() in item.name.lower()
                    or any(search_q.lower() in b.lower() for b in format_stat_badges(item.stats))
                    or any(search_q.lower() in p.description.lower() for p in item.passives)
                )
            ]
            preferred_cat = "magical" if prefers_ap else "physical"
            filtered.sort(key=lambda i: (i.category != preferred_cat, i.category, i.tier, i.name))

            with st.container(height=640):
                grid_cols = st.columns(2)
                for idx, item in enumerate(filtered):
                    with grid_cols[idx % 2]:
                        st.markdown(_render_item_card_html(item), unsafe_allow_html=True)
                        is_equipped = item.id in equipped_ids
                        has_conflict = bool(
                            not item.is_boots
                            and not item.is_enchantment
                            and item.exclusive_group
                            and item.exclusive_group in used_groups
                            and not is_equipped
                        )
                        needs_boots = item.is_enchantment and not st.session_state.boots_id
                        is_full = bool(
                            not item.is_boots
                            and not item.is_enchantment
                            and len(st.session_state.core_item_ids) >= 5
                            and not is_equipped
                        )

                        btn_label = (
                            "Equipped"
                            if is_equipped
                            else "Equip Boots First"
                            if needs_boots
                            else f"Conflict ({item.exclusive_group})"
                            if has_conflict
                            else "Slots Full"
                            if is_full
                            else (
                                "Equip Boots"
                                if item.is_boots
                                else ("Equip Enchant" if item.is_enchantment else "+ Equip")
                            )
                        )
                        if st.button(
                            btn_label,
                            key=f"shop_add_{item.id}",
                            disabled=is_equipped or has_conflict or is_full or needs_boots,
                            use_container_width=True,
                        ):
                            _equip_item(item)
                            st.rerun()

        with rune_tab:
            current_rune_ids = (
                [st.session_state.keystone_id] if st.session_state.keystone_id else []
            ) + list(st.session_state.minor_rune_ids)
            current_runes = db.get_runes(current_rune_ids) if current_rune_ids else []
            page_status = classify_rune_page_slots(current_runes)
            p_tree: RuneSlot | None = page_status["primary_tree"]  # type: ignore[assignment]
            s_tree: RuneSlot | None = page_status["secondary_tree"]  # type: ignore[assignment]
            p_cnt = len(page_status["primary_runes"])  # type: ignore[arg-type]
            s_cnt = len(page_status["secondary_runes"])  # type: ignore[arg-type]
            ks_txt = db.get_rune(st.session_state.keystone_id).name if st.session_state.keystone_id else "None"
            p_txt = f"{p_tree.value.capitalize()} ({p_cnt}/3)" if p_tree else "Unchosen (0/3)"
            s_txt = f"{s_tree.value.capitalize()} ({s_cnt}/1)" if s_tree else "Different tree (0/1)"
            st.caption(
                f"Wild Rift Rule: **1 Keystone** + **3 Primary** (same characteristic) + **1 Secondary** (different characteristic).  \n"
                f"Active: Keystone **{ks_txt}** • Primary **{p_txt}** • Secondary **{s_txt}**"
            )

            path_filter = st.selectbox(
                "Rune Characteristic",
                options=["keystone", "precision", "domination", "resolve", "sorcery", "inspiration"],
                format_func=lambda s: s.capitalize(),
            )
            path_runes = [r for r in db.runes.values() if r.slot.value == path_filter]

            with st.container(height=640):
                r_cols = st.columns(2)
                for idx, rune in enumerate(path_runes):
                    with r_cols[idx % 2]:
                        st.markdown(_render_rune_card_html(rune), unsafe_allow_html=True)
                        is_ks = rune.slot == RuneSlot.KEYSTONE
                        selected = (
                            st.session_state.keystone_id == rune.id
                            if is_ks
                            else rune.id in st.session_state.minor_rune_ids
                        )
                        if selected:
                            allowed = True
                            block_reason = None
                            label = "Selected (Click to Remove)"
                        elif is_ks:
                            allowed = True
                            block_reason = None
                            label = "Swap Keystone" if st.session_state.keystone_id else "Select Keystone"
                        else:
                            allowed, block_reason = can_add_rune(current_runes, rune)
                            label = "Select" if allowed else (block_reason or "Restricted")

                        if st.button(
                            label,
                            key=f"rune_btn_{rune.id}",
                            disabled=not allowed,
                            use_container_width=True,
                        ):
                            if is_ks:
                                st.session_state.keystone_id = None if selected else rune.id
                            else:
                                minors = list(st.session_state.minor_rune_ids)
                                if selected:
                                    minors.remove(rune.id)
                                elif can_add_rune(current_runes, rune)[0]:
                                    minors.append(rune.id)
                                st.session_state.minor_rune_ids = minors
                            st.rerun()


def _render_combo_builder_and_results(
    db: GameDatabase,
    kit: ChampionKit,
    *,
    champion_id: str,
    level: int,
    ranks: SkillRanks,
    item_ids: list[str],
    rune_ids: list[str],
    target: TargetProfile,
    sim_options: SimulationOptions,
) -> None:
    st.divider()
    st.subheader("Combo / Fight Simulator & Build Comparison")

    is_hwei = is_hwei_kit(kit)
    is_yone = is_yone_kit(kit)
    presets = HWEI_COMBO_PRESETS if is_hwei else (COMBO_PRESETS if is_yone else GENERIC_COMBO_PRESETS)
    m_col1, m_col2, m_col3 = st.columns([1.4, 1.0, 1.0])
    sim_mode = m_col1.radio(
        "Simulation Mode",
        options=["Fixed Combo", "Timed Fight (AS & CD Aware)"],
        horizontal=True,
        key="lab_sim_mode",
    )
    fight_duration: float | None = None
    include_e = True
    include_r = True
    if sim_mode == "Timed Fight (AS & CD Aware)":
        fight_duration = float(m_col2.slider("Fight Window (s)", min_value=2.0, max_value=12.0, step=0.5, key="lab_fight_window"))
        if is_yone:
            include_e = m_col3.checkbox("Use Soul Unbound (E)", key="lab_include_e")
            include_r = m_col3.checkbox("Use Fate Sealed (R)", key="lab_include_r")
        elif is_hwei:
            include_r = m_col3.checkbox("Use Spiraling Despair (R)", key="lab_include_r")
        else:
            include_r = m_col3.checkbox("Use Ultimate (R)", key="lab_include_r")
    else:
        if is_hwei:
            ability_buttons = [
                ("WE", "WE", "champions", "hwei_w"),
                ("QQ", "QQ", "champions", "hwei_q"),
                ("QW", "QW", "champions", "hwei_q"),
                ("QE", "QE", "champions", "hwei_q"),
                ("EQ", "EQ", "champions", "hwei_e"),
                ("EW", "EW", "champions", "hwei_e"),
                ("EE", "EE", "champions", "hwei_e"),
                ("R", "R", "champions", "hwei_r"),
                ("AA", "AA", "champions", "hwei_passive"),
            ]
            b_cols = st.columns([1, 1, 1, 1, 1, 1, 1, 1, 1, 0.9, 0.9, 2.3])
        elif is_yone:
            ability_buttons = [
                ("AA", "AA", "champions", "yone_passive"),
                ("Q", "Q", "champions", "yone_q"),
                ("W", "W", "champions", "yone_w"),
                ("E", "E Start", "champions", "yone_e"),
                ("E2", "E Recast", "champions", "yone_e"),
                ("R", "R", "champions", "yone_r"),
            ]
            b_cols = st.columns([1, 1, 1, 1, 1, 1, 0.8, 0.8, 2.2])
        else:
            ability_buttons = [
                ("AA", "AA", "champions", champion_id),
                ("PASSIVE", "Passive", "champions", champion_id),
                ("Q", "Q", "champions", champion_id),
                ("W", "W", "champions", champion_id),
                ("E", "E", "champions", champion_id),
                ("R", "R", "champions", champion_id),
            ]
            b_cols = st.columns([1, 1, 1, 1, 1, 1, 0.8, 0.8, 2.2])

        n_btns = len(ability_buttons)
        for col, (token, label, kind, icon_id) in zip(b_cols[:n_btns], ability_buttons, strict=True):
            with col:
                uri = get_icon_data_uri(kind, icon_id)
                if uri:
                    st.image(uri, width=32)
                if st.button(f"+ {label}", key=f"combo_add_{token}", use_container_width=True):
                    st.session_state.combo_tokens = [*st.session_state.combo_tokens, token]
                    st.rerun()

        with b_cols[n_btns]:
            st.write("")
            if st.button("Undo", use_container_width=True):
                if st.session_state.combo_tokens:
                    st.session_state.combo_tokens = st.session_state.combo_tokens[:-1]
                    st.rerun()
        with b_cols[n_btns + 1]:
            st.write("")
            if st.button("Clear", use_container_width=True):
                st.session_state.combo_tokens = []
                st.rerun()
        with b_cols[n_btns + 2]:
            preset_choice = st.selectbox("Load Combo Preset", options=["(Choose Preset)", *presets.keys()])
            if preset_choice in presets:
                st.session_state.combo_tokens = [
                    tok.strip() for tok in presets[preset_choice].split(",") if tok.strip()
                ]
                st.rerun()

        tokens = list(st.session_state.combo_tokens)
        if tokens:
            chips = " ".join(f'<span class="wr-combo-chip">{html.escape(tok)}</span>' for tok in tokens)
            st.markdown(f'<div style="margin:6px 0 12px 0;">{chips}</div>', unsafe_allow_html=True)
        else:
            st.info("Click the ability buttons above to build a combo.")
            return

    combo_text = ", ".join(st.session_state.combo_tokens)
    try:
        eff_stats, sim_result = run_ui_simulation(
            db,
            kit,
            champion_id=champion_id,
            level=level,
            item_ids=item_ids,
            rune_ids=rune_ids,
            combo_text=combo_text,
            ranks=ranks,
            target=target,
            options=sim_options,
            fight_duration_seconds=fight_duration,
            include_e=include_e,
            include_r=include_r,
        )
    except (BuildValidationError, ValueError, KeyError) as exc:
        st.error(f"Cannot simulate build: {exc}")
        return

    phys_ehp, mag_ehp = compute_ehp_snapshot(eff_stats, item_ids, level, sim=sim_result, rune_ids=rune_ids)

    # Pin / Compare Build A vs Current Build
    cmp1, cmp2 = st.columns([1.2, 2.8])
    if cmp1.button("Pin Current as Build A", use_container_width=True):
        st.session_state.pinned_build_a = {
            "items": [db.get_item(iid).name for iid in item_ids],
            "item_ids": list(item_ids),
            "rune_ids": list(rune_ids),
            "total_damage": sim_result.totals.total,
            "dps": sim_result.dps,
            "cost": sim_result.total_gold_cost,
            "phys_ehp": phys_ehp,
            "mag_ehp": mag_ehp,
        }
        st.rerun()

    pinned = st.session_state.get("pinned_build_a")
    if pinned is not None:
        dmg_delta = sim_result.totals.total - pinned["total_damage"]
        dps_delta = sim_result.dps - pinned["dps"]
        cost_delta = sim_result.total_gold_cost - pinned["cost"]
        ehp_delta = 0.5 * (phys_ehp + mag_ehp) - 0.5 * (pinned["phys_ehp"] + pinned["mag_ehp"])
        cmp2.info(
            f"**vs. Pinned Build A** ({', '.join(pinned['items'][:3])}...): "
            f"Damage **{dmg_delta:+.1f}** | DPS **{dps_delta:+.1f}** | "
            f"Avg EHP **{ehp_delta:+.0f}** | Gold **{cost_delta:+d}g**"
        )

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Combo Damage", f"{sim_result.totals.total:,.1f}")
    m2.metric("DPS", f"{sim_result.dps:,.1f} / s", f"{sim_result.duration_seconds:.2f}s duration")
    m3.metric(
        "Target Outcome",
        f"KILLED ({sim_result.time_to_kill:.2f}s)"
        if sim_result.target_killed and sim_result.time_to_kill is not None
        else f"{sim_result.target_remaining_hp:,.0f} HP Left",
    )
    m4.metric(
        "Damage Split",
        f"{sim_result.damage_type_shares['physical']:.0f}% / "
        f"{sim_result.damage_type_shares['magical']:.0f}% / "
        f"{sim_result.damage_type_shares['true']:.0f}%",
        "Phys / Mag / True",
    )

    p_pct = sim_result.damage_type_shares["physical"]
    m_pct = sim_result.damage_type_shares["magical"]
    t_pct = sim_result.damage_type_shares["true"]
    st.markdown(
        _compact_html(
            f"""
        <div class="wr-dmg-bar">
          <div style="width:{p_pct:.2f}%; background:#E06C4A;" title="Physical {p_pct:.1f}%"></div>
          <div style="width:{m_pct:.2f}%; background:#4AA3E0;" title="Magical {m_pct:.1f}%"></div>
          <div style="width:{t_pct:.2f}%; background:#F0E6D2;" title="True {t_pct:.1f}%"></div>
        </div>
        <div style="font-size:0.8rem; color:#9EB0CC; margin-bottom:10px;">
          <span style="color:#E06C4A;">● Physical: <b>{sim_result.totals.physical:,.1f}</b> ({p_pct:.1f}%)</span> &nbsp;|&nbsp;
          <span style="color:#4AA3E0;">● Magical: <b>{sim_result.totals.magical:,.1f}</b> ({m_pct:.1f}%)</span> &nbsp;|&nbsp;
          <span style="color:#F0E6D2;">● True: <b>{sim_result.totals.true:,.1f}</b> ({t_pct:.1f}%)</span>
        </div>
        """
        ),
        unsafe_allow_html=True,
    )

    s1, s2, s3, s4 = st.columns(4)
    s1.metric("Healing Done", f"{sim_result.healing_done:,.1f}")
    s2.metric("Shielding Done", f"{sim_result.shielding_done:,.1f}")
    s3.metric("DoT / Tick Damage", f"{sim_result.dot_damage:,.1f}")
    s4.metric(
        "Mana Spent / Left",
        f"{sim_result.mana_spent:,.0f} / {sim_result.mana_remaining:,.0f}"
        if sim_result.mana_spent > 0 or sim_result.mana_remaining > 0
        else "N/A",
    )

    timeline_df = simulation_timeline_dataframe(sim_result)
    action_df = action_breakdown_dataframe(sim_result)

    ch1, ch2 = st.columns([1.65, 1.0])
    with ch1:
        st.plotly_chart(cumulative_damage_timeline_figure(timeline_df), use_container_width=True)
    with ch2:
        st.plotly_chart(
            damage_type_donut_figure(
                sim_result.totals.physical,
                sim_result.totals.magical,
                sim_result.totals.true,
            ),
            use_container_width=True,
        )

    st.plotly_chart(damage_by_action_bar_figure(action_df), use_container_width=True)

    c_left, c_right = st.columns([1, 1.5])
    with c_left:
        st.markdown("**Damage by Ability**")
        st.dataframe(action_df, hide_index=True, use_container_width=True)
    with c_right:
        st.markdown("**Chronological Hit-by-Hit Timeline**")
        st.dataframe(timeline_df, hide_index=True, use_container_width=True)

    with st.expander("Combat Sequence Search, Item Attribution & Proc Breakdown", expanded=False):
        if sim_result.combat_mode == CombatMode.REALISTIC.value:
            st.info(
                f"**Realistic Mode** — Missed Skillshots: **{sim_result.missed_actions}** | "
                f"Downtime: **{sim_result.downtime_seconds:.2f}s** — "
                + (" ".join(sim_result.mode_assumptions))
            )
        if sim_result.proc_damage_by_source:
            st.markdown("**Item & Rune Proc Attribution**")
            st.dataframe(proc_attribution_dataframe(sim_result), hide_index=True, use_container_width=True)
        sa1, sa2 = st.columns(2)
        seq_obj_choice = sa1.selectbox(
            "Sequence Search Objective",
            options=[OptimizationObjective.TOTAL_DAMAGE.value, OptimizationObjective.DPS.value, OptimizationObjective.BURST_TTK.value],
            format_func=lambda k: OBJECTIVE_LABELS.get(k, k),
            key="lab_seq_obj",
        )
        if sa2.button("Discover Best Sequence & Item Attribution", key="run_lab_seq_attr", use_container_width=True):
            seq_r, attr_r = run_ui_sequence_and_attribution(
                db,
                kit,
                champion_id=champion_id,
                level=level,
                item_ids=item_ids,
                rune_ids=rune_ids,
                ranks=ranks,
                target=target,
                options=sim_options,
                objective=OptimizationObjective(seq_obj_choice),
                fight_duration_seconds=fight_duration or 5.0,
                include_e=include_e,
                include_r=include_r,
            )
            st.session_state["last_lab_seq_res"] = seq_r
            st.session_state["last_lab_attr_res"] = attr_r
        lab_seq = st.session_state.get("last_lab_seq_res")
        lab_attr = st.session_state.get("last_lab_attr_res")
        if lab_seq is not None and lab_seq.champion_id == champion_id:
            st.success(
                f"Best Legal Sequence: **{lab_seq.best_sequence.sequence_name}** (`{lab_seq.best_sequence.steps_notation}`) "
                f"→ **{lab_seq.best_sequence.total_damage:,.1f}** Damage ({lab_seq.best_sequence.dps:,.1f} DPS)"
            )
            seq_df = combat_sequence_dataframe(lab_seq)
            st.dataframe(seq_df, hide_index=True, use_container_width=True)
            st.plotly_chart(combat_sequence_comparison_figure(seq_df), use_container_width=True)
        if lab_attr is not None and lab_attr.champion_id == champion_id and lab_attr.contributions:
            attr_df = marginal_attribution_dataframe(lab_attr)
            syn_df = pair_synergy_dataframe(lab_attr)
            st.markdown("**Leave-One-Out Item Contributions**")
            st.dataframe(attr_df, hide_index=True, use_container_width=True)
            st.plotly_chart(item_marginal_attribution_figure(attr_df), use_container_width=True)
            if not syn_df.empty:
                st.markdown("**2-Item Multiplicative Interaction Synergies**")
                st.dataframe(syn_df, hide_index=True, use_container_width=True)
        if item_ids:
            st.divider()
            eq_item_map = {db.get_item(iid).name: iid for iid in item_ids}
            ei1, ei2 = st.columns([2, 1])
            chosen_lbl = ei1.selectbox("Inspect Specific Equipped Item", options=list(eq_item_map.keys()), key="lab_inspect_item_sel")
            if ei2.button("Why This Item vs. Alternatives?", key="lab_inspect_item_btn", use_container_width=True):
                st.session_state["last_lab_item_exp"] = run_ui_explain_item(
                    db,
                    kit,
                    champion_id=champion_id,
                    level=level,
                    item_ids=item_ids,
                    target_item_id=eq_item_map[chosen_lbl],
                    rune_ids=rune_ids,
                    ranks=ranks,
                    target=target,
                    options=sim_options,
                    combo_text=combo_text,
                    objective=OptimizationObjective(seq_obj_choice),
                    fight_duration_seconds=fight_duration,
                    include_e=include_e,
                    include_r=include_r,
                )
            lab_item_exp = st.session_state.get("last_lab_item_exp")
            if (
                lab_item_exp is not None
                and lab_item_exp.champion_id == champion_id
                and lab_item_exp.target_item_id in item_ids
            ):
                _render_item_explanation_panel(lab_item_exp)

    if sim_result.verification is not None:
        with st.expander(
            f"Simulation Confidence & Verification Matrix (Overall: {sim_result.verification.overall_confidence.value.upper()})",
            expanded=False,
        ):
            st.dataframe(verification_matrix_dataframe(sim_result.verification), hide_index=True, use_container_width=True)
            for warn in sim_result.verification.unverified_warnings:
                st.caption(f"Note: {warn}")

    with st.expander("Monte Carlo Stochastic Crit Simulation & Multi-Scenario Benchmark", expanded=False):
        mc_col, ms_col = st.columns(2)
        with mc_col:
            mc_trials = int(st.slider("Monte Carlo Trials", min_value=50, max_value=500, value=150, step=50, key="mc_trials"))
            if st.button("Run Monte Carlo Simulation", key="run_mc_btn", use_container_width=True):
                mc_res = run_ui_monte_carlo(
                    db,
                    kit,
                    champion_id=champion_id,
                    level=level,
                    item_ids=item_ids,
                    rune_ids=rune_ids,
                    combo_text=combo_text,
                    ranks=ranks,
                    target=target,
                    options=sim_options,
                    trials=mc_trials,
                    fight_duration_seconds=fight_duration,
                    include_e=include_e,
                    include_r=include_r,
                )
                st.session_state["last_mc_result"] = mc_res
            mc_res = st.session_state.get("last_mc_result")
            if mc_res is not None:
                m_a, m_b, m_c, m_d = st.columns(4)
                m_a.metric("Mean Damage", f"{mc_res.mean_damage:,.1f}", f"EV {mc_res.deterministic_damage:,.1f}")
                m_b.metric("Std Dev", f"{mc_res.std_damage:,.1f}")
                m_c.metric("P10 / P90", f"{mc_res.p10_damage:,.0f} / {mc_res.p90_damage:,.0f}")
                m_d.metric("Kill Probability", f"{mc_res.kill_probability * 100:.1f}%")
                st.plotly_chart(
                    monte_carlo_distribution_figure(
                        mc_res.damage_samples,
                        p10=mc_res.p10_damage,
                        p50=mc_res.p50_damage,
                        p90=mc_res.p90_damage,
                        deterministic=mc_res.deterministic_damage,
                    ),
                    use_container_width=True,
                )
        with ms_col:
            st.caption("Evaluate current build simultaneously vs. Squishy, Bruiser, Tank & 60% Grievous Wounds.")
            if st.button("Run Multi-Scenario Stress Test", key="run_ms_btn", use_container_width=True):
                ms_res = run_ui_multi_scenario(
                    db,
                    kit,
                    champion_id=champion_id,
                    level=level,
                    item_ids=item_ids,
                    rune_ids=rune_ids,
                    combo_text=combo_text,
                    ranks=ranks,
                    options=sim_options,
                    fight_duration_seconds=fight_duration,
                    include_e=include_e,
                    include_r=include_r,
                )
                st.session_state["last_ms_result"] = ms_res
            ms_res = st.session_state.get("last_ms_result")
            if ms_res is not None:
                ms_df = multi_scenario_dataframe(ms_res)
                st.dataframe(ms_df, hide_index=True, use_container_width=True)
                st.plotly_chart(multi_scenario_comparison_figure(ms_df), use_container_width=True)


def _render_optimizer_tab(
    db: GameDatabase,
    kits: dict[str, ChampionKit],
    kit: ChampionKit,
    *,
    champion_id: str,
    level: int,
    ranks: SkillRanks,
    rune_ids: list[str],
    target: TargetProfile,
    sim_options: SimulationOptions,
) -> None:
    st.subheader("Auto Build & Keystone Optimizer")
    is_hwei = is_hwei_kit(kit)
    is_yone = is_yone_kit(kit)
    prefers_ap = kit_prefers_ap(kit)

    f1, f2, f3 = st.columns([1.4, 1.2, 1.1])
    opt_fight_mode = f1.radio(
        "Evaluation Mode",
        options=["Timed Fight (AS & CD Aware)", "Fixed Combo"],
        horizontal=True,
        key="opt_sim_mode",
        help="Timed Fight rewards Attack Speed and Cooldown Reduction with extra Qs and AAs inside the fight window.",
    )
    fight_duration: float | None = None
    include_e = True
    include_r = True
    default_combo = (
        HWEI_COMBO_PRESETS["Full Mage All-In"]
        if is_hwei
        else (COMBO_PRESETS["Full E-R All-In"] if is_yone else GENERIC_COMBO_PRESETS["Full R-Q-E-W-AA"])
    )
    combo_text = ", ".join(st.session_state.combo_tokens) if st.session_state.combo_tokens else default_combo

    if opt_fight_mode == "Timed Fight (AS & CD Aware)":
        fight_duration = float(f2.slider("Fight Window (seconds)", min_value=2.0, max_value=12.0, step=0.5, key="opt_fight_window"))
        if is_yone:
            include_e = f3.checkbox("Opt: Soul Unbound (E)", key="opt_include_e")
            include_r = f3.checkbox("Opt: Fate Sealed (R)", key="opt_include_r")
        elif is_hwei:
            include_r = f3.checkbox("Opt: Spiraling Despair (R)", key="opt_include_r")
        else:
            include_r = f3.checkbox("Opt: Ultimate (R)", key="opt_include_r")

    oc1, oc2, oc3, oc4, oc5 = st.columns(5)
    objective_str = oc1.selectbox(
        "Goal",
        options=[o.value for o in OptimizationObjective],
        format_func=lambda o: OBJECTIVE_LABELS.get(o, o),
    )
    num_core = oc2.slider("Core Items", min_value=1, max_value=5, value=5)
    include_boots = oc3.checkbox("Include Boots", value=True)
    if prefers_ap:
        oc4.checkbox("Require 100% Crit", value=False, disabled=True, help="Crit constraint applies to Crit carries.")
        require_100_crit = False
    else:
        require_100_crit = oc4.checkbox("Require 100% Crit", value=False)
    optimize_keystones = oc5.checkbox("Co-Optimize Keystones", value=False)
    optimize_minor_runes = oc5.checkbox("Co-Optimize Minor Runes (3+1)", value=False)

    custom_weights: CustomObjectiveWeights | None = None
    if objective_str == OptimizationObjective.CUSTOM_WEIGHTED.value:
        with st.container():
            st.caption("Custom Objective Weights (0 = ignore, higher = prioritize)")
            cw1, cw2, cw3, cw4 = st.columns(4)
            w_dmg = float(cw1.slider("Damage", 0.0, 3.0, 1.0, 0.1, key="cw_dmg"))
            w_dps = float(cw2.slider("DPS", 0.0, 3.0, 0.5, 0.1, key="cw_dps"))
            w_ehp = float(cw3.slider("Survivability (EHP)", 0.0, 3.0, 0.3, 0.1, key="cw_ehp"))
            w_sus = float(cw4.slider("Sustain / Vamp", 0.0, 3.0, 0.2, 0.1, key="cw_sus"))
            cw5, cw6, cw7, cw8 = st.columns(4)
            w_ah = float(cw5.slider("Ability Haste", 0.0, 3.0, 0.2, 0.1, key="cw_ah"))
            w_crit = float(cw6.slider("Critical Strike", 0.0, 3.0, 0.0, 0.1, key="cw_crit"))
            w_pen = float(cw7.slider("Armor / Magic Pen", 0.0, 3.0, 0.2, 0.1, key="cw_pen"))
            w_gold = float(cw8.slider("Gold Efficiency", 0.0, 3.0, 0.0, 0.1, key="cw_gold"))
            custom_weights = CustomObjectiveWeights(
                damage_weight=w_dmg,
                dps_weight=w_dps,
                ehp_weight=w_ehp,
                sustain_weight=w_sus,
                haste_weight=w_ah,
                crit_weight=w_crit,
                penetration_weight=w_pen,
                gold_efficiency_weight=w_gold,
            )

    # Enemy Mode: Single Dummy, Specific Enemy Champion, 5-Champ Enemy Team Comp, or Role Weights
    target_mode = st.radio(
        "Target Evaluation",
        options=[
            "Current Target Dummy",
            "Specific Enemy Champion (1v1)",
            "Enemy Team Composition (5 Champions)",
            "Weighted Enemy Team Comp",
        ],
        horizontal=True,
    )
    all_enemy_ids = sorted(
        (cid for cid in db.champions if cid in kits),
        key=lambda cid: db.champions[cid].name,
    )
    opt_target = target
    target_weights: list[WeightedTarget] | None = None
    phys_threat = 0.5
    mag_threat = 0.5
    heal_threat_count = 0
    shield_threat_count = 0
    champion_focus_id: str | None = None
    enemy_incoming_dps = 0.0

    if target_mode == "Specific Enemy Champion (1v1)":
        e_col1, e_col2 = st.columns([1.4, 2.6])
        default_enemy = "aatrox" if champion_id != "aatrox" else "yone"
        focus_id = e_col1.selectbox(
            "Enemy Champion",
            options=all_enemy_ids,
            index=all_enemy_ids.index(default_enemy) if default_enemy in all_enemy_ids else 0,
            format_func=lambda cid: (
                f"{champion_display_name(cid, db.get_champion(cid).name)} "
                f"({champion_display_title(cid, db.get_champion(cid).title)})"
            ),
        )
        enemy_lvl = int(e_col1.slider("Enemy Level", min_value=1, max_value=15, value=level, key="opt_enemy_1v1_lvl"))
        ec = analyze_ui_enemy_champion(db, kits, focus_id, enemy_level=enemy_lvl)
        enemy_incoming_dps = estimate_enemy_incoming_dps(
            db.get_champion(focus_id),
            kits[focus_id],
            list(db.items.values()),
            level=enemy_lvl,
        )
        opt_target = ec.target_profile
        phys_threat = ec.physical_share
        mag_threat = ec.magical_share
        heal_threat_count = 1 if ec.has_heavy_healing else 0
        shield_threat_count = 1 if ec.has_heavy_shields else 0
        champion_focus_id = focus_id
        tags = []
        if ec.has_heavy_healing:
            tags.append("Heavy Healing")
        if ec.has_heavy_shields:
            tags.append("Heavy Shields")
        if ec.has_heavy_cc:
            tags.append("Crowd Control")
        e_icon = _icon_img_tag("champions", focus_id, size=48, radius=24)
        e_col2.markdown(
            _compact_html(
                f"""
            <div class="wr-card">
              <div style="display:flex; gap:12px; align-items:center;">
                {e_icon}
                <div>
                  <div style="font-weight:800; color:#F0B941;">
                    1v1 Matchup: {html.escape(ec.champion_name)} ({html.escape(ec.archetype.capitalize())})
                  </div>
                  <div style="font-size:0.84rem; color:#F0E6D2; margin-top:2px;">
                    Est. Stats (Lvl {enemy_lvl}): <b>{ec.target_profile.max_hp:,.0f} HP</b> •
                    <b>{ec.target_profile.armor:.0f} Armor</b> • <b>{ec.target_profile.magic_resist:.0f} MR</b> •
                    Est. Threat DPS: <b>{enemy_incoming_dps:,.0f}/s ({ec.physical_share * 100:.0f}% AD / {ec.magical_share * 100:.0f}% AP)</b>
                  </div>
                  <div style="font-size:0.78rem; color:#9EB0CC; margin-top:2px;">
                    Threats: {', '.join(tags) if tags else 'Standard Damage'}
                  </div>
                </div>
              </div>
            </div>
            """
            ),
            unsafe_allow_html=True,
        )

    elif target_mode == "Enemy Team Composition (5 Champions)":
        pc1, pc2, pc3 = st.columns([1.4, 0.9, 1.0])
        comp_preset = pc1.selectbox(
            "Quick Enemy Comp Preset",
            options=["(Custom Team)", *PRESET_ENEMY_COMPS.keys()],
            key="opt_comp_preset_pick",
        )
        if pc2.button("Apply Preset Team", use_container_width=True) and comp_preset in PRESET_ENEMY_COMPS:
            st.session_state["_pending_updates"] = {
                "opt_enemy_team_select": [cid for cid in PRESET_ENEMY_COMPS[comp_preset] if cid in db.champions]
            }
            st.rerun()
        enemy_team_lvl = int(pc3.slider("Enemy Team Level", min_value=1, max_value=15, value=level, key="opt_enemy_team_lvl"))

        if "opt_enemy_team_select" not in st.session_state:
            st.session_state["opt_enemy_team_select"] = [
                cid for cid in PRESET_ENEMY_COMPS["Heavy AD + Healers"] if cid in db.champions
            ]
        chosen_enemies = st.multiselect(
            "Select Enemy Champions (1 to 5)",
            options=all_enemy_ids,
            max_selections=5,
            key="opt_enemy_team_select",
            format_func=lambda cid: f"{db.get_champion(cid).name} ({champion_archetype(kits[cid]).capitalize()})",
        )
        if chosen_enemies:
            comp = analyze_ui_enemy_team(db, kits, chosen_enemies, enemy_level=enemy_team_lvl)
            target_weights = comp.weighted_targets
            phys_threat = comp.physical_threat_share
            mag_threat = comp.magical_threat_share
            heal_threat_count = len(comp.healing_threats)
            shield_threat_count = len(comp.shield_threats)

            portraits_html = "".join(_icon_img_tag("champions", e.champion_id, size=38, radius=19) for e in comp.enemies)
            ad_w = comp.physical_threat_share * 100.0
            ap_w = comp.magical_threat_share * 100.0
            counter_html = "".join(f"<li>{html.escape(line)}</li>" for line in comp.recommended_counters)
            st.markdown(
                _compact_html(
                    f"""
                <div class="wr-card">
                  <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
                    <div style="display:flex; gap:6px; align-items:center;">{portraits_html}</div>
                    <div style="font-size:0.84rem; color:#F0E6D2;">
                      Incoming Threat: <b style="color:#E06C4A;">{ad_w:.0f}% Physical</b> /
                      <b style="color:#4AA3E0;">{ap_w:.0f}% Magical</b> •
                      Frontline: <b>{comp.frontline_count}</b> • Squishies: <b>{comp.squishy_count}</b>
                    </div>
                  </div>
                  <div class="wr-dmg-bar" style="height:10px; margin:8px 0 6px 0;">
                    <div style="width:{ad_w:.1f}%; background:#E06C4A;"></div>
                    <div style="width:{ap_w:.1f}%; background:#4AA3E0;"></div>
                  </div>
                  <ul style="margin:4px 0 0 18px; padding:0; font-size:0.8rem; color:#C8D4E6;">{counter_html}</ul>
                </div>
                """
                ),
                unsafe_allow_html=True,
            )
        else:
            st.warning("Select at least 1 enemy champion above to analyze the enemy composition.")

    elif target_mode == "Weighted Enemy Team Comp":
        w1, w2, w3 = st.columns(3)
        w_sq = w1.slider("Squishy Weight %", 0, 100, 50)
        w_br = w2.slider("Bruiser Weight %", 0, 100, 30)
        w_tk = w3.slider("Tank Weight %", 0, 100, 20)
        raw_weights = [
            ("Squishy", TargetProfile(**TARGET_PRESETS["Squishy (ADC / Mage)"]), w_sq),
            ("Bruiser", TargetProfile(**TARGET_PRESETS["Bruiser / Fighter"]), w_br),
            ("Tank", TargetProfile(**TARGET_PRESETS["Frontline Tank"]), w_tk),
        ]
        target_weights = [
            WeightedTarget(label=lbl, target=prof, weight=float(w))
            for lbl, prof, w in raw_weights
            if w > 0
        ]
        if not target_weights:
            target_weights = [WeightedTarget(label="Dummy", target=target, weight=1.0)]

    with st.expander("Survivability, Item Pool & Search Settings"):
        ec0, ec1, ec2, ec3 = st.columns(4)
        dmg_prof_opt = classify_kit_damage_profile(kit)
        pool_options = (
            ["ap_magical", "ap_bruiser", "all"]
            if prefers_ap
            else ["ad_physical", "bruiser", "all"]
        )
        default_pool_idx = (
            1
            if (
                dmg_prof_opt.prefers_defense_pool
                or target_mode in ("Enemy Team Composition (5 Champions)", "Specific Enemy Champion (1v1)")
                or objective_str in (
                    OptimizationObjective.BALANCED_BRUISER.value,
                    OptimizationObjective.SUSTAIN_DUELIST.value,
                )
            )
            else 0
        )
        pool_choice = ec0.selectbox(
            "Item Pool",
            options=pool_options,
            index=default_pool_idx,
            format_func=lambda p: {
                "ad_physical": "Physical + Boots (Fastest)",
                "bruiser": "Physical + Defense + Boots",
                "ap_magical": "Mage (AP) + Boots (Fastest)",
                "ap_bruiser": "Mage + Defense + Boots",
                "all": f"All {len(db.items)} Items",
            }[p],
        )
        boot_tier = ec0.selectbox(
            "Boot Tier",
            options=["tier2", "tier3", "all"],
            format_func=lambda t: {"tier2": "Tier 2 Boots", "tier3": "Tier 3 Boots (10:00+)", "all": "Any Boots"}[t],
        )
        min_phys_ehp = float(ec1.number_input("Min Physical EHP", min_value=0.0, max_value=20000.0, value=0.0, step=500.0))
        min_mag_ehp = float(ec1.number_input("Min Magical EHP", min_value=0.0, max_value=20000.0, value=0.0, step=500.0))
        min_ah = float(ec1.number_input("Min Ability Haste", min_value=0.0, max_value=150.0, value=0.0, step=10.0))
        surv_weight = float(ec1.slider("Survivability Weight", min_value=0.0, max_value=1.0, value=0.0, step=0.05, help="Blends Avg EHP into the build score (e.g. 0.25 balances damage & tankiness)."))
        use_budget = ec2.checkbox("Enforce Gold Budget", value=False)
        max_gold = (
            int(ec2.number_input("Max Gold", min_value=1000, max_value=25000, value=14500, step=500))
            if use_budget
            else None
        )
        search_mode = ec2.radio("Search Mode", options=["Beam Search (Fast)", "Exact Exhaustive"])
        beam_width = (
            int(ec3.slider("Beam Width", min_value=3, max_value=20, value=10))
            if search_mode == "Beam Search (Fast)"
            else None
        )
        local_passes = int(ec3.slider("Local Refinement Passes", min_value=1, max_value=3, value=1))
        top_k = int(ec3.slider("Builds to Show", min_value=1, max_value=10, value=5))
        scale_prog_target = ec3.checkbox(
            "Scale Target by Level (Buy Order)",
            value=True,
            help="Scale enemy HP/Armor/MR by level (5->15) during 1->5 item buy-order optimization.",
        )
        opt_seq_search = ec0.checkbox(
            "Discover Best Sequence for Winner",
            value=False,
            help="Search legal combat rotations tailored to the #1 recommended build.",
        )
        opt_attr_analysis = ec1.checkbox(
            "Analyze Item Marginal Attribution",
            value=False,
            help="Compute leave-one-out item contributions & 2-item synergies for the #1 build.",
        )

        all_item_map = {
            f"{i.name} ({i.cost}g)": i.id
            for i in sorted(db.items.values(), key=lambda x: (x.category, x.name))
            if not i.is_enchantment
        }
        f_col, b_exc_col, e_col = st.columns([1.0, 1.15, 1.15])
        fixed_labels = f_col.multiselect("Must Include Items", options=list(all_item_map.keys()))
        bulk_exclude_keys = b_exc_col.multiselect(
            "Quick Bulk Exclude Groups",
            options=list(BULK_EXCLUDE_GROUPS.keys()),
            format_func=lambda k: BULK_EXCLUDE_GROUPS[k],
            help="Exclude entire item categories or archetypes in one click instead of picking individual items.",
        )
        excluded_labels = e_col.multiselect("Exclude Specific Items", options=list(all_item_map.keys()))

    fixed_ids = [all_item_map[lbl] for lbl in fixed_labels]
    bulk_excluded_ids = resolve_bulk_excluded_item_ids(
        list(db.items.values()),
        bulk_exclude_keys,
        fixed_ids=set(fixed_ids),
    )
    excluded_ids = sorted({*(all_item_map[lbl] for lbl in excluded_labels), *bulk_excluded_ids})

    allowed_cats = (
        {"physical", "boots"}
        if pool_choice == "ad_physical"
        else {"physical", "defense", "boots"}
        if pool_choice == "bruiser"
        else {"magical", "boots"}
        if pool_choice == "ap_magical"
        else {"magical", "defense", "boots"}
        if pool_choice == "ap_bruiser"
        else None
    )
    candidate_ids: list[str] = []
    for item in db.items.values():
        if item.is_enchantment:
            continue
        if item.id in fixed_ids:
            candidate_ids.append(item.id)
            continue
        if item.id in excluded_ids:
            continue
        if allowed_cats is not None and item.category not in allowed_cats:
            continue
        if item.is_boots and boot_tier != "all":
            if (boot_tier == "tier2" and item.tier != 2) or (boot_tier == "tier3" and item.tier != 3):
                continue
        candidate_ids.append(item.id)

    active_core_count = sum(1 for iid in candidate_ids if not db.get_item(iid).is_boots and iid not in fixed_ids)
    active_boots_count = sum(1 for iid in candidate_ids if db.get_item(iid).is_boots)
    st.caption(
        f"Active Pool: **{active_core_count}** core items + **{active_boots_count}** boots "
        f"({len(excluded_ids)} excluded via filters)"
    )

    b1, b2, b3 = st.columns([1.8, 1.0, 0.7])
    if b3.button("Cancel Run", key="opt_cancel_btn", use_container_width=True):
        st.session_state["opt_cancel_requested"] = True

    if b1.button("Find Best Builds", type="primary", use_container_width=True):
        st.session_state["opt_cancel_requested"] = False
        progress_bar = st.progress(0.0, text="Starting build optimization...")

        def _ui_progress(done: int, total: int, msg: str) -> None:
            frac = min(1.0, max(0.0, done / max(1, total)))
            progress_bar.progress(frac, text=msg)

        try:
            opt_result = run_ui_optimization(
                db,
                kit,
                champion_id=champion_id,
                level=level,
                rune_ids=rune_ids,
                combo_text=combo_text,
                ranks=ranks,
                target=opt_target,
                options=sim_options,
                objective=OptimizationObjective(objective_str),
                num_core_items=num_core,
                include_boots=include_boots,
                fixed_item_ids=fixed_ids,
                excluded_item_ids=excluded_ids,
                candidate_item_ids=candidate_ids,
                max_gold=max_gold,
                min_effective_crit_chance=1.0 if require_100_crit else 0.0,
                min_physical_ehp=min_phys_ehp,
                min_magical_ehp=min_mag_ehp,
                min_ability_haste=min_ah,
                custom_weights=custom_weights,
                local_search_iterations=local_passes,
                survivability_weight=surv_weight,
                physical_threat_share=phys_threat,
                magical_threat_share=mag_threat,
                enemy_heal_threat_count=heal_threat_count,
                enemy_shield_threat_count=shield_threat_count,
                champion_focus_id=champion_focus_id,
                fight_duration_seconds=fight_duration,
                include_e=include_e,
                include_r=include_r,
                target_weights=target_weights,
                optimize_keystones=optimize_keystones,
                optimize_minor_runes=optimize_minor_runes,
                include_enchantment=True,
                enemy_incoming_dps=enemy_incoming_dps,
                enemy_damage_phys_share=phys_threat,
                top_k=top_k,
                beam_width=beam_width,
                optimize_combat_sequence=opt_seq_search,
                analyze_attribution=opt_attr_analysis,
                progress_callback=_ui_progress,
                cancel_check=lambda: bool(st.session_state.get("opt_cancel_requested", False)),
            )
            progress_bar.empty()
            st.session_state["last_opt_result"] = opt_result
            if opt_result.recommendations:
                top_r = opt_result.recommendations[0]
                _get_repository().record_analysis(
                    entry_type="optimization",
                    champion_id=champion_id,
                    objective=objective_str,
                    summary=f"{db.get_champion(champion_id).name}: {top_r.simulation.totals.total:,.0f} Dmg ({top_r.simulation.dps:,.0f} DPS) — {', '.join(top_r.item_names[:3])}...",
                    best_score=top_r.score,
                    best_dps=top_r.simulation.dps,
                    payload={"item_ids": top_r.item_ids, "keystone_id": top_r.keystone_id},
                )
        except (BuildValidationError, ValueError, KeyError) as exc:
            progress_bar.empty()
            st.error(f"Optimizer error: {exc}")

    if b2.button("Compute 1→5 Buy Order", use_container_width=True):
        try:
            with st.spinner("Computing power-spike buy progression..."):
                prog_result = run_ui_progression(
                    db,
                    kit,
                    champion_id=champion_id,
                    rune_ids=rune_ids,
                    combo_text=combo_text,
                    ranks=ranks,
                    target=opt_target,
                    options=sim_options,
                    objective=OptimizationObjective(objective_str),
                    num_core_items=num_core,
                    include_boots=include_boots,
                    candidate_item_ids=candidate_ids,
                    excluded_item_ids=excluded_ids,
                    fight_duration_seconds=fight_duration,
                    include_e=include_e,
                    include_r=include_r,
                    survivability_weight=surv_weight,
                    physical_threat_share=phys_threat,
                    magical_threat_share=mag_threat,
                    enemy_heal_threat_count=heal_threat_count,
                    enemy_shield_threat_count=shield_threat_count,
                    target_weights=target_weights,
                    scale_target_by_level=scale_prog_target,
                )
            st.session_state["last_prog_result"] = prog_result
        except (BuildValidationError, ValueError, KeyError) as exc:
            st.error(f"Progression error: {exc}")

    opt_result = st.session_state.get("last_opt_result")
    prog_result = st.session_state.get("last_prog_result")

    if opt_result is not None:
        if getattr(opt_result, "cancelled", False):
            st.warning(f"Optimization cancelled after {opt_result.evaluated_builds} builds ({opt_result.elapsed_ms:.1f} ms) — showing best partial builds.")
        else:
            st.success(f"Evaluated {opt_result.evaluated_builds} valid builds in {opt_result.elapsed_ms:.1f} ms")
        champ_ctx = getattr(opt_result, "champion_context", None)
        if champ_ctx is not None and getattr(champ_ctx, "top_axes", None):
            top_lbls = " • ".join(f"{ax.replace('_', ' ').title()}: {val:.2f}" for ax, val in champ_ctx.top_axes[:4] if val > 0.05)
            flags = []
            if getattr(champ_ctx, "q_cd_scales_with_as", False):
                flags.append("Q CD scales with AS")
            if getattr(champ_ctx, "has_crit_conversion", False):
                flags.append("Passive Crit Conversion")
            flag_str = f" | Mechanics: {', '.join(flags)}" if flags else ""
            if top_lbls:
                st.caption(f"Simulated Champion Sensitivity Profile — **{top_lbls}**{flag_str}")
        if opt_result.narrowed_note:
            st.caption(opt_result.narrowed_note)
        if not opt_result.recommendations:
            st.warning("No valid builds matched all of your constraints. Try relaxing Min EHP, Gold Budget, or 100% Crit.")
        else:
            res_tab1, res_tab2, res_tab3, res_tab4 = st.tabs(
                [
                    "Top Builds",
                    "Damage vs. Survivability (Pareto)",
                    "Comparison Table",
                    "Sequence & Item Attribution",
                ]
            )
            with res_tab1:
                if opt_result.recommended_enchant_name:
                    st.info(
                        f"Recommended Boot Enchantment: **{opt_result.recommended_enchant_name}** (+500g upgrade)"
                    )
                for rec in opt_result.recommendations:
                    icons_html = "".join(_icon_img_tag("items", iid, size=38) for iid in rec.item_ids)
                    ks_badge = (
                        f'<span class="wr-badge">{html.escape(rec.keystone_name)}</span>'
                        if rec.keystone_name
                        else ""
                    )
                    ench_badge = (
                        f'<span class="wr-badge">+ {html.escape(rec.enchantment_name)}</span>'
                        if rec.enchantment_name
                        else ""
                    )
                    duel_badge = ""
                    if rec.duel_win_margin_seconds is not None:
                        won = rec.duel_win_margin_seconds >= 0.0
                        duel_col = "#36B37E" if won else "#E06C4A"
                        duel_txt = f"{'WIN' if won else 'LOSS'} {rec.duel_win_margin_seconds:+.2f}s 1v1"
                        duel_badge = f'<span class="wr-badge" style="border-color:{duel_col}; color:{duel_col};">{duel_txt}</span>'
                    names_str = " • ".join(rec.item_names)
                    minor_str = (
                        f"<br/>Minor Runes: {' • '.join(rec.minor_rune_names)}"
                        if rec.minor_rune_names
                        else ""
                    )
                    stats_line = (
                        f"AP {rec.effective_ap:.0f} | AH {rec.ability_haste:.0f} | M.Pen {rec.flat_magic_pen:.0f}+{rec.pct_magic_pen * 100:.0f}% | EHP {rec.average_ehp:,.0f}"
                        if rec.effective_ap > rec.effective_total_ad
                        else f"AD {rec.effective_total_ad:.0f} | Crit {rec.effective_crit_chance * 100:.0f}% | AS {rec.total_attack_speed:.2f} | EHP {rec.average_ehp:,.0f}"
                    )
                    c_rec, c_load = st.columns([5, 1.2])
                    c_rec.markdown(
                        _compact_html(
                            f"""
                        <div class="wr-card">
                          <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                            <div>
                              <span style="font-size:1rem; font-weight:800; color:#F0B941;">#{rec.rank}</span>
                              {ks_badge}
                              {ench_badge}
                              {duel_badge}
                              <span style="font-weight:700; color:#F0E6D2; margin-left:6px;">
                                {rec.simulation.totals.total:,.1f} Damage ({rec.simulation.dps:,.1f} DPS)
                              </span>
                              <span class="wr-gold" style="margin-left:10px;">{rec.total_gold_cost:,}g</span>
                            </div>
                            <div style="font-size:0.8rem; color:#9EB0CC;">
                              {stats_line}
                            </div>
                          </div>
                          <div style="display:flex; gap:6px; margin:8px 0 4px 0; flex-wrap:wrap;">{icons_html}</div>
                          <div style="font-size:0.8rem; color:#C8D4E6;">{html.escape(names_str)}{minor_str}</div>
                        </div>
                        """
                        ),
                        unsafe_allow_html=True,
                    )
                    with c_load:
                        st.write("")
                        if st.button("Load Build", key=f"load_opt_{rec.rank}", use_container_width=True):
                            loaded_items = db.get_items(rec.item_ids)
                            boots = [i.id for i in loaded_items if i.is_boots]
                            cores = [i.id for i in loaded_items if not i.is_boots and not i.is_enchantment]
                            updates: dict[str, object] = {
                                "boots_id": boots[0] if boots else None,
                                "enchantment_id": rec.enchantment_id if boots else None,
                                "core_item_ids": cores,
                                "lab_sim_mode": opt_fight_mode,
                            }
                            if rec.keystone_id:
                                updates["keystone_id"] = rec.keystone_id
                            if rec.minor_rune_ids:
                                updates["minor_rune_ids"] = list(rec.minor_rune_ids)
                            if fight_duration is not None:
                                updates["lab_fight_window"] = fight_duration
                                updates["lab_include_e"] = include_e
                                updates["lab_include_r"] = include_r
                            st.session_state["_pending_updates"] = updates
                            st.rerun()

                st.divider()
                st.markdown("**Why Did the Optimizer Choose a Specific Item?**")
                rec_options = {f"#{r.rank}: {', '.join(r.item_names[:3])}...": r for r in opt_result.recommendations}
                ex_c1, ex_c2, ex_c3 = st.columns([1.4, 1.4, 1.0])
                picked_build_lbl = ex_c1.selectbox(
                    "Build to Inspect",
                    options=list(rec_options.keys()),
                    key="opt_explain_build_sel",
                )
                inspected_rec = rec_options[picked_build_lbl]
                inspected_has_boots = any(db.get_item(iid).is_boots for iid in inspected_rec.item_ids)
                inspected_items_map = {
                    f"{db.get_item(iid).name} ({db.get_item(iid).cost}g)": iid
                    for iid in inspected_rec.item_ids
                }
                if (
                    inspected_has_boots
                    and inspected_rec.enchantment_id
                    and inspected_rec.enchantment_id not in inspected_rec.item_ids
                ):
                    ench_obj = db.get_item(inspected_rec.enchantment_id)
                    inspected_items_map[f"{ench_obj.name} ({ench_obj.cost}g)"] = ench_obj.id
                picked_item_lbl = ex_c2.selectbox(
                    "Specific Item",
                    options=list(inspected_items_map.keys()),
                    key="opt_explain_item_sel",
                )
                if ex_c3.button("Explain Item Choice", key="opt_explain_item_btn", use_container_width=True):
                    inspected_loadout_ids = list(inspected_rec.item_ids)
                    if (
                        inspected_has_boots
                        and inspected_rec.enchantment_id
                        and inspected_rec.enchantment_id not in inspected_loadout_ids
                    ):
                        inspected_loadout_ids.append(inspected_rec.enchantment_id)
                    inspected_runes = (
                        ([inspected_rec.keystone_id] if inspected_rec.keystone_id else [])
                        + list(inspected_rec.minor_rune_ids)
                    )
                    st.session_state["last_opt_item_exp"] = run_ui_explain_item(
                        db,
                        kit,
                        champion_id=champion_id,
                        level=level,
                        item_ids=inspected_loadout_ids,
                        target_item_id=inspected_items_map[picked_item_lbl],
                        rune_ids=inspected_runes,
                        ranks=ranks,
                        target=opt_target,
                        options=sim_options,
                        combo_text=combo_text,
                        objective=OptimizationObjective(objective_str),
                        fight_duration_seconds=fight_duration,
                        include_e=include_e,
                        include_r=include_r,
                        fixed_item_ids=fixed_ids,
                        excluded_item_ids=excluded_ids,
                        candidate_item_ids=candidate_ids,
                        max_gold=max_gold,
                        min_effective_crit_chance=1.0 if require_100_crit else 0.0,
                        min_physical_ehp=min_phys_ehp,
                        min_magical_ehp=min_mag_ehp,
                        min_ability_haste=min_ah,
                        survivability_weight=surv_weight,
                        physical_threat_share=phys_threat,
                        magical_threat_share=mag_threat,
                        enemy_heal_threat_count=heal_threat_count,
                        enemy_shield_threat_count=shield_threat_count,
                        custom_weights=custom_weights,
                        target_weights=target_weights,
                        champ_ctx=champ_ctx,
                    )
                opt_item_exp = st.session_state.get("last_opt_item_exp")
                if opt_item_exp is not None and opt_item_exp.champion_id == champion_id:
                    _render_item_explanation_panel(opt_item_exp)

            with res_tab2:
                p_df = pareto_dataframe(opt_result)
                if not p_df.empty:
                    st.caption(
                        "Gold diamonds = True non-dominated Pareto frontier builds (no other build beats them on BOTH Damage and Average EHP). "
                        "Weighted ranking remains controlled strictly by your Goal & weights; exported table includes full build identity, runes, enchantment, Score, and DPS."
                    )
                    st.plotly_chart(pareto_frontier_figure(p_df), use_container_width=True)
                    st.dataframe(p_df, hide_index=True, use_container_width=True)

            with res_tab3:
                st.dataframe(optimization_results_dataframe(opt_result), hide_index=True, use_container_width=True)

            with res_tab4:
                top_winner = opt_result.recommendations[0]
                seq_data = getattr(opt_result, "sequence_analysis", None)
                attr_data = getattr(opt_result, "attribution", None)
                if seq_data is None and attr_data is None:
                    st.caption(
                        "Enable **Discover Best Sequence** / **Analyze Item Marginal Attribution** in Search Settings, "
                        "or run deep explainability on the #1 recommended build right now:"
                    )
                    if st.button("Analyze Winner Sequence & Item Attribution", key="opt_winner_attr_btn"):
                        w_runes = (
                            ([top_winner.keystone_id] if top_winner.keystone_id else [])
                            + list(top_winner.minor_rune_ids)
                        )
                        seq_data, attr_data = run_ui_sequence_and_attribution(
                            db,
                            kit,
                            champion_id=champion_id,
                            level=level,
                            item_ids=top_winner.item_ids,
                            rune_ids=w_runes,
                            ranks=ranks,
                            target=opt_target,
                            options=sim_options,
                            objective=OptimizationObjective(objective_str),
                            fight_duration_seconds=fight_duration or 5.0,
                            include_e=include_e,
                            include_r=include_r,
                        )
                        opt_result = opt_result.model_copy(
                            update={"sequence_analysis": seq_data, "attribution": attr_data}
                        )
                        st.session_state["last_opt_result"] = opt_result
                if seq_data is not None:
                    st.success(
                        f"Best Legal Sequence (#1 Build): **{seq_data.best_sequence.sequence_name}** "
                        f"(`{seq_data.best_sequence.steps_notation}`) → **{seq_data.best_sequence.total_damage:,.1f}** Damage"
                    )
                    s_df = combat_sequence_dataframe(seq_data)
                    st.dataframe(s_df, hide_index=True, use_container_width=True)
                    st.plotly_chart(combat_sequence_comparison_figure(s_df), use_container_width=True)
                if attr_data is not None and attr_data.contributions:
                    a_df = marginal_attribution_dataframe(attr_data)
                    sy_df = pair_synergy_dataframe(attr_data)
                    st.markdown("**Winner Build — Leave-One-Out Item Contributions**")
                    st.dataframe(a_df, hide_index=True, use_container_width=True)
                    st.plotly_chart(item_marginal_attribution_figure(a_df), use_container_width=True)
                    if not sy_df.empty:
                        st.markdown("**2-Item Multiplicative Interaction Synergies**")
                        st.dataframe(sy_df, hide_index=True, use_container_width=True)

    if prog_result is not None and prog_result.steps:
        st.subheader("1-Item → 5-Item Power-Spike Buy Order")
        prog_df = progression_dataframe(prog_result)
        st.dataframe(prog_df, hide_index=True, use_container_width=True)
        st.line_chart(prog_df.set_index("Total Gold")[["Total Damage", "Phys EHP"]])


def _render_leaderboard_tab(
    db: GameDatabase,
    kits: dict[str, ChampionKit],
    *,
    level: int,
    target: TargetProfile,
    sim_options: SimulationOptions,
) -> None:
    st.subheader("Strongest Champion Finder (Optimized Full-Build Rankings)")
    st.caption(
        "Automatically finds each champion's strongest build for their role & scaling, "
        "then ranks all champions by Time-to-Kill (TTK), Total Damage, or DPS against the active Target Dummy."
    )

    c1, c2, c3, c4, c5 = st.columns([1.3, 1.1, 1.0, 1.0, 0.9])
    lb_obj_str = c1.selectbox(
        "Rank Champions By",
        options=[
            OptimizationObjective.BURST_TTK.value,
            OptimizationObjective.TOTAL_DAMAGE.value,
            OptimizationObjective.DPS.value,
        ],
        format_func=lambda o: {
            "burst_ttk": "Fastest Kill (Lowest TTK)",
            "total_damage": "Highest Total Damage",
            "dps": "Highest Sustained DPS",
        }[o],
        key="lb_objective",
    )
    role_filter = c2.selectbox(
        "Role Filter",
        options=["all", "marksman", "assassin", "fighter", "mage", "tank", "support"],
        format_func=lambda r: "All 144 Champions" if r == "all" else r.capitalize(),
        key="lb_role",
    )
    lb_window = float(
        c3.slider("Fight Window (s)", min_value=2.0, max_value=10.0, value=5.0, step=0.5, key="lb_window")
    )
    lb_surv = float(
        c4.slider("Survivability Weight", min_value=0.0, max_value=1.0, value=0.0, step=0.05, key="lb_surv")
    )
    lb_top_n = int(
        c5.slider("Top Champions", min_value=10, max_value=144, value=25, step=5, key="lb_top_n")
    )

    if st.button("Rank All Wild Rift Champions", type="primary", use_container_width=True):
        with st.spinner("Optimizing builds across champions..."):
            lb_result = run_ui_leaderboard(
                db,
                kits,
                objective=OptimizationObjective(lb_obj_str),
                archetype_filter=None if role_filter == "all" else role_filter,
                level=level,
                fight_duration_seconds=lb_window,
                survivability_weight=lb_surv,
                target=target,
                options=sim_options,
                top_n=lb_top_n,
            )
        st.session_state["last_leaderboard_result"] = lb_result

    lb_result = st.session_state.get("last_leaderboard_result")
    if lb_result is None:
        st.info("Click **Rank All Wild Rift Champions** above to optimize and compare all Wild Rift champions.")
        return

    st.success(
        f"Ranked {lb_result.evaluated_champions} champions across {lb_result.evaluated_builds:,} optimized builds "
        f"in {lb_result.elapsed_ms:,.1f} ms"
    )
    if not lb_result.rankings:
        return

    champ_one = lb_result.rankings[0]
    c_icon = _icon_img_tag("champions", champ_one.champion_id, size=56, radius=28)
    item_icons = "".join(_icon_img_tag("items", iid, size=36) for iid in champ_one.best_build.item_ids)
    ttk_txt = f"{champ_one.time_to_kill:.2f}s TTK" if champ_one.time_to_kill is not None else "Did Not Kill"

    sp_left, sp_btn = st.columns([5, 1.3])
    sp_left.markdown(
        _compact_html(
            f"""
        <div class="wr-hero-banner">
          <div style="display:flex; align-items:center; gap:14px; flex-wrap:wrap;">
            {c_icon}
            <div>
              <div style="font-size:1.15rem; font-weight:800; color:#F0B941;">
                #1 Strongest: {html.escape(champ_one.champion_name)} ({html.escape(champ_one.archetype.capitalize())})
              </div>
              <div style="font-size:0.88rem; color:#F0E6D2; margin-top:2px;">
                <b>{ttk_txt}</b> • <b>{champ_one.total_damage:,.1f}</b> Damage • <b>{champ_one.dps:,.1f}</b> DPS •
                Avg EHP <b>{champ_one.average_ehp:,.0f}</b> • Keystone: <b>{html.escape(champ_one.keystone_name)}</b>
              </div>
              <div style="display:flex; gap:5px; margin-top:8px; flex-wrap:wrap;">{item_icons}</div>
            </div>
          </div>
        </div>
        """
        ),
        unsafe_allow_html=True,
    )
    with sp_btn:
        st.write("")
        if st.button("Load #1 Champion & Build", use_container_width=True):
            loaded_items = db.get_items(champ_one.best_build.item_ids)
            starter = starter_loadout_for_champion(champ_one.champion_id, kits[champ_one.champion_id])
            st.session_state["_pending_updates"] = {
                "champion_id": champ_one.champion_id,
                "hero_champ_select": champ_one.champion_id,
                "boots_id": next((i.id for i in loaded_items if i.is_boots), None),
                "core_item_ids": [i.id for i in loaded_items if not i.is_boots],
                "keystone_id": champ_one.best_build.keystone_id or starter["keystone_id"],
                "minor_rune_ids": list(starter["minor_rune_ids"]),  # type: ignore[arg-type]
                "combo_tokens": list(starter["combo_tokens"]),  # type: ignore[arg-type]
                "last_opt_result": None,
                "last_prog_result": None,
                "pinned_build_a": None,
                "lab_sim_mode": "Timed Fight (AS & CD Aware)",
                "lab_fight_window": lb_window,
                "lab_include_e": True,
                "lab_include_r": True,
            }
            st.rerun()

    lb_df = leaderboard_dataframe(lb_result)
    chart_metric = "DPS" if lb_result.objective == OptimizationObjective.DPS else "Total Damage"
    st.plotly_chart(leaderboard_bar_figure(lb_df, metric=chart_metric), use_container_width=True)
    st.dataframe(lb_df, hide_index=True, use_container_width=True)


def _render_dashboard_tab(
    db: GameDatabase,
    kits: dict[str, ChampionKit],
    repo: BuildLabRepository,
    *,
    champion_id: str,
    level: int,
    active_item_ids: list[str],
    active_rune_ids: list[str],
    sim_strip=None,
    eff_snapshot=None,
) -> None:
    """Render Build Lab Dashboard showing saved SQLite builds, recent champions, and opt history."""
    d1, d2, d3, d4 = st.columns(4)
    saved_builds = repo.list_saved_builds(limit=25)
    recent_champs = repo.list_recent_champions(limit=8)
    recent_opts = repo.list_recent_optimizations(limit=8)
    d1.metric("Active Patch", db.metadata.patch_version)
    d2.metric("Catalog Coverage", f"{len(db.champions)} Champs / {len(db.items)} Items")
    d3.metric("Saved Builds (SQLite)", str(len(saved_builds)))
    d4.metric("Recent Optimizations", str(len(recent_opts)))

    with st.expander("Save Current Loadout to Build Library (SQLite)", expanded=False):
        s_col1, s_col2, s_col3 = st.columns([1.4, 2.0, 0.9])
        default_name = f"{db.get_champion(champion_id).name} Lvl {level} Build"
        save_name = s_col1.text_input("Build Name", value=default_name, key="dash_save_build_name")
        save_notes = s_col2.text_input("Notes (Optional)", placeholder="e.g. Anti-tank / 100% Crit", key="dash_save_notes")
        if s_col3.button("Save Build", key="dash_save_btn", use_container_width=True):
            phys_ehp = mag_ehp = 0.0
            if eff_snapshot is not None:
                phys_ehp, mag_ehp = compute_ehp_snapshot(
                    eff_snapshot, active_item_ids, level, sim=sim_strip, rune_ids=active_rune_ids
                )
            repo.save_build(
                SavedBuildRecord(
                    name=save_name.strip() or default_name,
                    champion_id=champion_id,
                    patch_version=db.metadata.patch_version,
                    level=level,
                    boots_id=st.session_state.boots_id,
                    enchantment_id=st.session_state.get("enchantment_id"),
                    core_item_ids=list(st.session_state.core_item_ids),
                    keystone_id=st.session_state.keystone_id,
                    minor_rune_ids=list(st.session_state.minor_rune_ids),
                    combo_tokens=list(st.session_state.combo_tokens),
                    total_damage=round(sim_strip.totals.total, 1) if sim_strip is not None else 0.0,
                    dps=round(sim_strip.dps, 1) if sim_strip is not None else 0.0,
                    average_ehp=round(0.5 * (phys_ehp + mag_ehp), 1),
                    total_gold_cost=sum(db.get_item(iid).cost for iid in active_item_ids if iid in db.items),
                    notes=save_notes.strip(),
                )
            )
            st.success(f"Saved **{save_name.strip() or default_name}** to SQLite!")
            st.rerun()

    left_d, right_d = st.columns([1.3, 1.0], gap="large")
    with left_d:
        st.subheader("Saved Builds Library")
        if not saved_builds:
            st.info("No saved builds yet. Save your active build above to revisit or compare it anytime.")
        else:
            for sb in saved_builds:
                sb_items = [sb.boots_id] if sb.boots_id else []
                if sb.enchantment_id:
                    sb_items.append(sb.enchantment_id)
                sb_items.extend(sb.core_item_ids)
                icons = "".join(_icon_img_tag("items", iid, size=32) for iid in sb_items if iid in db.items)
                sb_c, sb_b1, sb_b2 = st.columns([4.2, 1.1, 0.7])
                sb_c.markdown(
                    _compact_html(
                        f"""
                    <div class="wr-card">
                      <div style="font-weight:800; color:#F0B941;">{html.escape(sb.name)} — {html.escape(db.get_champion(sb.champion_id).name)} (Lvl {sb.level})</div>
                      <div style="font-size:0.78rem; color:#9EB0CC; margin-bottom:4px;">
                        Dmg {sb.total_damage:,.0f} • DPS {sb.dps:,.0f} • Avg EHP {sb.average_ehp:,.0f} • {sb.total_gold_cost:,}g • {html.escape(sb.created_at)}
                      </div>
                      <div style="display:flex; gap:5px; flex-wrap:wrap;">{icons}</div>
                    </div>
                    """
                    ),
                    unsafe_allow_html=True,
                )
                with sb_b1:
                    st.write("")
                    if st.button("Load Saved Build", key=f"load_saved_{sb.id}", use_container_width=True):
                        st.session_state["_pending_updates"] = {
                            "champion_id": sb.champion_id,
                            "hero_champ_select": sb.champion_id,
                            "hero_level": sb.level,
                            "boots_id": sb.boots_id,
                            "enchantment_id": sb.enchantment_id,
                            "core_item_ids": list(sb.core_item_ids),
                            "keystone_id": sb.keystone_id,
                            "minor_rune_ids": list(sb.minor_rune_ids),
                            "combo_tokens": list(sb.combo_tokens),
                        }
                        st.rerun()
                with sb_b2:
                    st.write("")
                    if sb.id is not None and st.button("Del", key=f"del_saved_{sb.id}", use_container_width=True):
                        repo.delete_build(sb.id)
                        st.rerun()

    with right_d:
        st.subheader("Recently Analyzed Champions")
        if not recent_champs:
            st.caption("Select champions in the banner above to populate recent champion history.")
        else:
            for rc in recent_champs:
                if rc.champion_id not in db.champions:
                    continue
                c_col1, c_col2 = st.columns([3.5, 1.2])
                c_col1.markdown(
                    f"**{db.get_champion(rc.champion_id).name}** — {html.escape(rc.summary)}  \n"
                    f"<span style='font-size:0.75rem; color:#9EB0CC;'>{html.escape(rc.created_at)}</span>",
                    unsafe_allow_html=True,
                )
                if c_col2.button("Inspect", key=f"dash_champ_{rc.id}_{rc.champion_id}", use_container_width=True):
                    if rc.champion_id in kits:
                        _apply_starter_loadout(rc.champion_id, kits[rc.champion_id])
                        st.session_state["hero_champ_select"] = rc.champion_id
                        st.rerun()

        st.subheader("Recent Optimization Runs")
        if not recent_opts:
            st.caption("Run the Auto Build Optimizer to log top discovered builds here.")
        else:
            for ro in recent_opts:
                st.caption(f"• {ro.summary} ({ro.created_at})")


def _render_comparison_tab(
    db: GameDatabase,
    *,
    sim_strip,
    eff_snapshot,
    active_item_ids: list[str],
    active_rune_ids: list[str],
    level: int,
    kit: ChampionKit | None = None,
    champion_id: str | None = None,
    ranks: SkillRanks | None = None,
    sim_options: SimulationOptions | None = None,
) -> None:
    """Render side-by-side Build A vs Build B comparison with Plotly visuals."""
    st.subheader("Side-by-Side Build Comparison")
    pinned = st.session_state.get("pinned_build_a")
    if pinned is None:
        st.info(
            "Pin a baseline build using **Pin Current as Build A** in **Build & Combo Lab**, "
            "then modify items/runes/enchantment to compare side-by-side metrics and Plotly charts here."
        )
        return
    if sim_strip is None or eff_snapshot is None:
        st.warning("Equip a valid build in Build & Combo Lab to compare against Pinned Build A.")
        return

    phys_b, mag_b = compute_ehp_snapshot(eff_snapshot, active_item_ids, level, sim=sim_strip, rune_ids=active_rune_ids)
    cur_names = [db.get_item(iid).name for iid in active_item_ids if iid in db.items]
    a_avg_ehp = 0.5 * (pinned["phys_ehp"] + pinned["mag_ehp"])
    b_avg_ehp = 0.5 * (phys_b + mag_b)

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Build A (Pinned Baseline)**")
        st.caption(", ".join(pinned["items"]))
        st.metric("Total Damage", f"{pinned['total_damage']:,.1f}")
        st.metric("DPS", f"{pinned['dps']:,.1f}")
        st.metric("Average EHP", f"{a_avg_ehp:,.0f}")
        st.metric("Gold Cost", f"{pinned['cost']:,}g")
    with c2:
        st.markdown("**Build B (Current Active Loadout)**")
        st.caption(", ".join(cur_names))
        st.metric("Total Damage", f"{sim_strip.totals.total:,.1f}", f"{sim_strip.totals.total - pinned['total_damage']:+.1f}")
        st.metric("DPS", f"{sim_strip.dps:,.1f}", f"{sim_strip.dps - pinned['dps']:+.1f}")
        st.metric("Average EHP", f"{b_avg_ehp:,.0f}", f"{b_avg_ehp - a_avg_ehp:+.0f}")
        st.metric("Gold Cost", f"{sim_strip.total_gold_cost:,}g", f"{sim_strip.total_gold_cost - pinned['cost']:+d}g")

    added = [n for n in cur_names if n not in pinned["items"]]
    removed = [n for n in pinned["items"] if n not in cur_names]
    if added or removed:
        st.info(f"Item Diff — **Added**: {', '.join(added) or 'None'} | **Removed**: {', '.join(removed) or 'None'}")

    chart_rows = [
        {"Metric": "Total Damage", "Build": "Build A (Pinned)", "Value": pinned["total_damage"]},
        {"Metric": "Total Damage", "Build": "Build B (Current)", "Value": sim_strip.totals.total},
        {"Metric": "DPS", "Build": "Build A (Pinned)", "Value": pinned["dps"]},
        {"Metric": "DPS", "Build": "Build B (Current)", "Value": sim_strip.dps},
        {"Metric": "Avg EHP", "Build": "Build A (Pinned)", "Value": a_avg_ehp},
        {"Metric": "Avg EHP", "Build": "Build B (Current)", "Value": b_avg_ehp},
    ]
    st.plotly_chart(build_comparison_figure(chart_rows), use_container_width=True)

    if kit is not None and champion_id and ranks is not None and sim_options is not None and pinned.get("item_ids"):
        combo_text = ", ".join(st.session_state.combo_tokens) if st.session_state.get("combo_tokens") else "R, Q, E, W, AA"
        fight_dur = (
            float(st.session_state.lab_fight_window)
            if st.session_state.get("lab_sim_mode") == "Timed Fight (AS & CD Aware)"
            else None
        )
        ms_a = run_ui_multi_scenario(
            db,
            kit,
            champion_id=champion_id,
            level=level,
            item_ids=pinned["item_ids"],
            rune_ids=pinned.get("rune_ids", active_rune_ids),
            combo_text=combo_text,
            ranks=ranks,
            options=sim_options,
            fight_duration_seconds=fight_dur,
        )
        ms_b = run_ui_multi_scenario(
            db,
            kit,
            champion_id=champion_id,
            level=level,
            item_ids=active_item_ids,
            rune_ids=active_rune_ids,
            combo_text=combo_text,
            ranks=ranks,
            options=sim_options,
            fight_duration_seconds=fight_dur,
        )
        df_cmp = pd.concat(
            [
                multi_scenario_dataframe(ms_a, build_label="Build A (Pinned)"),
                multi_scenario_dataframe(ms_b, build_label="Build B (Current)"),
            ],
            ignore_index=True,
        )
        st.subheader("Multi-Scenario Stress Test: Build A vs. Build B")
        st.plotly_chart(multi_scenario_comparison_figure(df_cmp), use_container_width=True)
        st.dataframe(df_cmp, hide_index=True, use_container_width=True)


def main() -> None:
    """Render the Wild Rift Damage Lab Streamlit application."""
    st.set_page_config(
        page_title="Wild Rift Damage Lab",
        page_icon="⚔️",
        layout="wide",
    )
    st.markdown(_HEXTECH_CSS, unsafe_allow_html=True)
    _init_state()
    _sanitize_session_state()

    db, kits = _load_fresh_resources()
    repo = _get_repository()
    if not st.session_state.get("query_params_loaded"):
        st.session_state.query_params_loaded = True
        qp_updates = parse_query_params_build({k: str(v) for k, v in st.query_params.items()}, db)
        if qp_updates:
            for k, v in qp_updates.items():
                st.session_state[k] = v

    (
        champion_id,
        level,
        ranks,
        crit_mode,
        dynamic_stacking,
        alacrity_stacks,
        assume_stacked,
        e_stores_procs,
        qw_empowered,
        track_mana,
        champion_stacks,
    ) = _render_hero_banner(db, kits)
    champ = db.get_champion(champion_id)
    kit = kits[champion_id]
    prefers_ap = kit_prefers_ap(kit)
    dmg_prof_main = classify_kit_damage_profile(kit)
    if st.session_state.get("_last_logged_champ") != champion_id:
        st.session_state["_last_logged_champ"] = champion_id
        repo.record_analysis(
            entry_type="champion_view",
            champion_id=champion_id,
            summary=f"{champion_archetype(kit).capitalize()} • {dmg_prof_main.damage_output} ({dmg_prof_main.scaling_summary})",
        )

    active_item_ids = (
        ([st.session_state.boots_id] if st.session_state.boots_id else [])
        + (
            [st.session_state.enchantment_id]
            if st.session_state.boots_id and st.session_state.get("enchantment_id")
            else []
        )
        + list(st.session_state.core_item_ids)
    )
    active_rune_ids = (
        [st.session_state.keystone_id] if st.session_state.keystone_id else []
    ) + list(st.session_state.minor_rune_ids)

    target = TargetProfile(
        max_hp=float(st.session_state.target_max_hp),
        armor=float(st.session_state.target_armor),
        magic_resist=float(st.session_state.target_mr),
        bonus_hp=float(st.session_state.target_bonus_hp),
        grievous_wounds=float(st.session_state.target_grievous_wounds),
        enemy_heal_per_sec=float(st.session_state.target_heal_per_sec),
        enemy_shield_amount=float(st.session_state.target_shield_amount),
        enemy_shield_cooldown=float(st.session_state.target_shield_cooldown),
    )
    active_combat_mode = CombatMode(st.session_state.combat_mode)
    realistic_prof = (
        RealisticModeProfile(
            skillshot_hit_probability=float(st.session_state.real_hit_prob),
            kiting_downtime_ratio=float(st.session_state.real_downtime_pct) / 100.0,
            cc_disruption_seconds=float(st.session_state.real_cc_disruption),
        )
        if active_combat_mode == CombatMode.REALISTIC
        else None
    )
    sim_options = SimulationOptions(
        crit_mode=crit_mode,
        dynamic_stacking=dynamic_stacking,
        alacrity_stacks=alacrity_stacks,
        assume_stacked_items=assume_stacked,
        include_e_item_rune_damage=e_stores_procs,
        hwei_qw_empowered=qw_empowered,
        attack_speed_cap=db.metadata.system_constants.attack_speed_cap,
        base_crit_multiplier=db.metadata.system_constants.base_crit_multiplier,
        champion_stacks=champion_stacks,
        track_mana_budget=track_mana,
        combat_mode=active_combat_mode,
        realistic_profile=realistic_prof,
    )

    try:
        strip_sim = None
        if st.session_state.lab_sim_mode == "Timed Fight (AS & CD Aware)" or st.session_state.combo_tokens:
            _, strip_sim = run_ui_simulation(
                db,
                kit,
                champion_id=champion_id,
                level=level,
                item_ids=active_item_ids,
                rune_ids=active_rune_ids,
                combo_text=", ".join(st.session_state.combo_tokens),
                ranks=ranks,
                target=target,
                options=sim_options,
                fight_duration_seconds=(
                    float(st.session_state.lab_fight_window)
                    if st.session_state.lab_sim_mode == "Timed Fight (AS & CD Aware)"
                    else None
                ),
                include_e=bool(st.session_state.lab_include_e),
                include_r=bool(st.session_state.lab_include_r),
            )
        _render_live_stats_strip(
            db,
            kit,
            champion_id=champion_id,
            ranks=ranks,
            level=level,
            item_ids=active_item_ids,
            rune_ids=active_rune_ids,
            options=sim_options,
            sim=strip_sim,
        )
        eff_snapshot = compute_effective_stats_snapshot(
            champ,
            kit,
            level=level,
            items=db.get_items(active_item_ids),
            runes=db.get_runes(active_rune_ids),
            attack_speed_cap=sim_options.attack_speed_cap,
            base_crit_multiplier=sim_options.base_crit_multiplier,
            assume_stacked_items=assume_stacked,
            ranks=ranks,
            options=sim_options,
        )
    except (BuildValidationError, ValueError, KeyError) as exc:
        st.error(f"Build validation error: {exc}")
        eff_snapshot = None

    tab_dash, tab_lab, tab_opt, tab_cmp, tab_lb, tab_draft, tab_ref = st.tabs(
        [
            "Dashboard",
            "Build & Combo Lab",
            "Auto Build Optimizer",
            "Build Comparison",
            "Strongest Champion Finder (All 144)",
            "Draft Optimizer",
            "Damage Curves & Patch Notes",
        ]
    )

    with tab_dash:
        _render_dashboard_tab(
            db,
            kits,
            repo,
            champion_id=champion_id,
            level=level,
            active_item_ids=active_item_ids,
            active_rune_ids=active_rune_ids,
            sim_strip=strip_sim,
            eff_snapshot=eff_snapshot,
        )

    with tab_lab:
        _render_loadout_and_shop(db, prefers_ap=prefers_ap)
        with st.expander("Share Link / Export & Import Build JSON", expanded=False):
            sh1, sh2 = st.columns([1.1, 1.4])
            build_json = serialize_build_payload(
                champion_id=champion_id,
                level=level,
                boots_id=st.session_state.boots_id,
                enchantment_id=st.session_state.get("enchantment_id"),
                core_item_ids=st.session_state.core_item_ids,
                keystone_id=st.session_state.keystone_id,
                minor_rune_ids=st.session_state.minor_rune_ids,
                combo_tokens=st.session_state.combo_tokens,
            )
            if sh1.button("Sync Build to Shareable URL", use_container_width=True):
                qp = build_to_query_params(
                    champion_id=champion_id,
                    level=level,
                    boots_id=st.session_state.boots_id,
                    enchantment_id=st.session_state.get("enchantment_id"),
                    core_item_ids=st.session_state.core_item_ids,
                    keystone_id=st.session_state.keystone_id,
                    minor_rune_ids=st.session_state.minor_rune_ids,
                )
                st.query_params.clear()
                for qk, qv in qp.items():
                    st.query_params[qk] = qv
                st.success("URL query parameters updated! Copy the browser URL to share this build.")
            sh1.download_button(
                "Download Build JSON",
                data=build_json,
                file_name=f"{champion_id}_build.json",
                mime="application/json",
                use_container_width=True,
            )
            imported_txt = sh2.text_area("Paste Build JSON to Import", height=110, key="build_json_import_box")
            if sh2.button("Import Build JSON", use_container_width=True) and imported_txt.strip():
                try:
                    parsed_updates = deserialize_build_payload(imported_txt, db)
                    st.session_state["_pending_updates"] = parsed_updates
                    st.rerun()
                except Exception as exc:
                    st.error(f"Invalid Build JSON: {exc}")
        _render_combo_builder_and_results(
            db,
            kit,
            champion_id=champion_id,
            level=level,
            ranks=ranks,
            item_ids=active_item_ids,
            rune_ids=active_rune_ids,
            target=target,
            sim_options=sim_options,
        )

    with tab_opt:
        _render_optimizer_tab(
            db,
            kits,
            kit,
            champion_id=champion_id,
            level=level,
            ranks=ranks,
            rune_ids=active_rune_ids,
            target=target,
            sim_options=sim_options,
        )

    with tab_cmp:
        _render_comparison_tab(
            db,
            sim_strip=strip_sim,
            eff_snapshot=eff_snapshot,
            active_item_ids=active_item_ids,
            active_rune_ids=active_rune_ids,
            level=level,
            kit=kit,
            champion_id=champion_id,
            ranks=ranks,
            sim_options=sim_options,
        )

    with tab_lb:
        _render_leaderboard_tab(
            db,
            kits,
            level=level,
            target=target,
            sim_options=sim_options,
        )

    with tab_draft:
        render_draft_tab()

    with tab_ref:
        if eff_snapshot is not None:
            st.subheader("Single-Hit Damage vs. Target Resistance")
            curve_df = resistance_sweep_dataframe(eff_snapshot, crit_mode=crit_mode)
            st.plotly_chart(resistance_curve_figure(curve_df), use_container_width=True)

        st.subheader("Validation Laboratory (Levels 1–4) & Roster Confidence")
        val_report = run_validation_laboratory(db, kits)
        vr1, vr2, vr3, vr4 = st.columns(4)
        vr1.metric("Benchmarks Passed", f"{val_report.passed_count}/{val_report.total_benchmarks}")
        vr2.metric("Max Relative Error", f"{val_report.max_relative_error_pct:.2f}%")
        vr3.metric("Mean Relative Error", f"{val_report.mean_relative_error_pct:.2f}%")
        vr4.metric(
            "Champion Mechanics",
            f"{len(val_report.roster_summary.dedicated_kits) + len(val_report.roster_summary.calibrated_plugins)}/{val_report.roster_summary.total_champions}",
            f"{len(val_report.roster_summary.dedicated_kits)} Dedicated • {len(val_report.roster_summary.calibrated_plugins)} Plugins",
        )
        bench_df = run_practice_tool_benchmarks(db, kits)
        st.dataframe(bench_df, hide_index=True, use_container_width=True)

        st.subheader(f"Patch {db.metadata.patch_version} Verification & Notes")
        for note in [*db.metadata.unverified_mechanics, *champ.unverified_notes, *kit.unverified_notes]:
            st.warning(note)


if __name__ == "__main__":
    main()
