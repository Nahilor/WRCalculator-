"""Phase 6: Wild Rift–inspired visual Streamlit interface for Wild Rift Damage Lab."""

import html

import streamlit as st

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
from wr_damage_lab.engine import CritMode
from wr_damage_lab.models import BuildValidationError, ItemDefinition, RuneDefinition, RuneSlot
from wr_damage_lab.optimizer import (
    PRESET_ENEMY_COMPS,
    BuildProgressionResult,
    ChampionLeaderboardResult,
    OptimizationObjective,
    OptimizationResult,
    WeightedTarget,
    champion_archetype,
    estimate_enemy_incoming_dps,
    kit_prefers_ap,
)
from wr_damage_lab.simulator import ComboSimulationResult, SimulationOptions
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
    compute_effective_stats_snapshot,
    compute_ehp_snapshot,
    deserialize_build_payload,
    format_stat_badges,
    get_icon_data_uri,
    leaderboard_dataframe,
    optimization_results_dataframe,
    pareto_dataframe,
    parse_query_params_build,
    progression_dataframe,
    resistance_sweep_dataframe,
    resolve_bulk_excluded_item_ids,
    run_practice_tool_benchmarks,
    run_ui_leaderboard,
    run_ui_optimization,
    run_ui_progression,
    run_ui_simulation,
    serialize_build_payload,
    simulation_timeline_dataframe,
    starter_loadout_for_champion,
)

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
        format_func=lambda cid: f"{db.get_champion(cid).name} — {db.get_champion(cid).title}",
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
    champion_stacks: int | None = None
    stackable_champs = {"veigar", "nasus", "senna", "smolder", "aurelion_sol", "kindred"}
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
        t_c3.caption(f"Role: **{arch}** | Style: **{style_lbl}** | Scaling: **{'AP' if kit_prefers_ap(kit) else 'AD / Physical'}**")
    else:
        e_stores_procs = True
        qw_empowered = True
        t_c2.caption(f"Role: **{arch}** | Style: **{style_lbl}** | Scaling: **{'AP' if kit_prefers_ap(kit) else 'AD / Physical'}**")
        t_c3.caption(style_desc)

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
                c_card, c_btn = st.columns([5, 1])
                c_card.markdown(_render_item_card_html(item, compact=True), unsafe_allow_html=True)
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

        st.subheader("Equipped Runes")
        active_rune_ids = (
            [st.session_state.keystone_id] if st.session_state.keystone_id else []
        ) + list(st.session_state.minor_rune_ids)
        if active_rune_ids:
            rune_cols = st.columns(min(5, len(active_rune_ids)))
            for idx, r_id in enumerate(active_rune_ids):
                rune = db.get_rune(r_id)
                uri = get_icon_data_uri("runes", rune.id)
                with rune_cols[idx]:
                    if uri:
                        st.image(uri, width=42)
                    st.caption(rune.name)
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

        t1, t2, t3, t4 = st.columns(4)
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
            path_filter = st.selectbox(
                "Rune Path",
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
                        minor_full = (not is_ks) and (not selected) and len(st.session_state.minor_rune_ids) >= 4
                        label = "Selected (Click to Remove)" if selected else ("Max 4 Minor" if minor_full else "Select")
                        if st.button(
                            label,
                            key=f"rune_btn_{rune.id}",
                            disabled=minor_full,
                            use_container_width=True,
                        ):
                            if is_ks:
                                st.session_state.keystone_id = None if selected else rune.id
                            else:
                                minors = list(st.session_state.minor_rune_ids)
                                if selected:
                                    minors.remove(rune.id)
                                else:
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

    c_left, c_right = st.columns([1, 1.5])
    with c_left:
        st.markdown("**Damage by Ability**")
        st.dataframe(action_breakdown_dataframe(sim_result), hide_index=True, use_container_width=True)
    with c_right:
        st.markdown("**Chronological Hit-by-Hit Timeline**")
        st.dataframe(simulation_timeline_dataframe(sim_result), hide_index=True, use_container_width=True)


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
            format_func=lambda cid: f"{db.get_champion(cid).name} ({db.get_champion(cid).title})",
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
        pool_options = (
            ["ap_magical", "ap_bruiser", "all"]
            if prefers_ap
            else ["ad_physical", "bruiser", "all"]
        )
        default_pool_idx = (
            1
            if (
                target_mode in ("Enemy Team Composition (5 Champions)", "Specific Enemy Champion (1v1)")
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
        top_k = int(ec3.slider("Builds to Show", min_value=1, max_value=10, value=5))
        scale_prog_target = ec3.checkbox(
            "Scale Target by Level (Buy Order)",
            value=True,
            help="Scale enemy HP/Armor/MR by level (5->15) during 1->5 item buy-order optimization.",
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

    b1, b2 = st.columns([2, 1])
    if b1.button("Find Best Builds", type="primary", use_container_width=True):
        try:
            with st.spinner("Optimizing builds (+ 1-swap refinement)..."):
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
                )
            st.session_state["last_opt_result"] = opt_result
        except (BuildValidationError, ValueError, KeyError) as exc:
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
        st.success(f"Evaluated {opt_result.evaluated_builds} valid builds in {opt_result.elapsed_ms:.1f} ms")
        if opt_result.narrowed_note:
            st.caption(opt_result.narrowed_note)
        if not opt_result.recommendations:
            st.warning("No valid builds matched all of your constraints. Try relaxing Min EHP, Gold Budget, or 100% Crit.")
        else:
            res_tab1, res_tab2, res_tab3 = st.tabs(
                ["Top Builds", "Damage vs. Survivability (Pareto)", "Comparison Table"]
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

            with res_tab2:
                p_df = pareto_dataframe(opt_result)
                if not p_df.empty:
                    st.caption("Higher & further right = both higher damage and higher survivability (Average EHP).")
                    st.scatter_chart(p_df, x="Average EHP", y="Total Damage", size="Gold")
                    st.dataframe(p_df, hide_index=True, use_container_width=True)

            with res_tab3:
                st.dataframe(optimization_results_dataframe(opt_result), hide_index=True, use_container_width=True)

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
    chart_df = lb_df.head(15).set_index("Champion")[[chart_metric]]
    st.bar_chart(chart_df)
    st.dataframe(lb_df, hide_index=True, use_container_width=True)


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

    tab_lab, tab_opt, tab_lb, tab_ref = st.tabs(
        [
            "Build & Combo Lab",
            "Auto Build Optimizer",
            "Strongest Champion Finder (All 144)",
            "Damage Curves & Patch Notes",
        ]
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

    with tab_lb:
        _render_leaderboard_tab(
            db,
            kits,
            level=level,
            target=target,
            sim_options=sim_options,
        )

    with tab_ref:
        if eff_snapshot is not None:
            st.subheader("Single-Hit Damage vs. Target Resistance")
            curve_df = resistance_sweep_dataframe(eff_snapshot, crit_mode=crit_mode)
            st.line_chart(curve_df)

        st.subheader("Practice Tool & Formula Calibration Bench")
        bench_df = run_practice_tool_benchmarks(db, kits)
        st.dataframe(bench_df, hide_index=True, use_container_width=True)

        st.subheader(f"Patch {db.metadata.patch_version} Verification & Notes")
        for note in [*db.metadata.unverified_mechanics, *champ.unverified_notes, *kit.unverified_notes]:
            st.warning(note)


if __name__ == "__main__":
    main()
