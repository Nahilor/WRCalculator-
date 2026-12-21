"""Unit and Streamlit AppTest tests for Phase 6 visual UI helpers and app."""

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
pytest.importorskip("plotly")

from streamlit.testing.v1 import AppTest  # noqa: E402

from wr_damage_lab.champions import TargetProfile, YoneSkillRanks
from wr_damage_lab.data_loader import load_game_database, load_yone_kit
from wr_damage_lab.engine import CritMode
from wr_damage_lab.models import StatBlock
from wr_damage_lab.optimizer import OptimizationObjective
from wr_damage_lab.simulator import SimulationOptions
from wr_damage_lab.ui import (
    COMBO_PRESETS,
    action_breakdown_dataframe,
    format_stat_badges,
    get_icon_data_uri,
    get_icon_path,
    optimization_results_dataframe,
    resistance_sweep_dataframe,
    run_ui_optimization,
    run_ui_simulation,
    simulation_timeline_dataframe,
)


def test_all_items_runes_and_yone_have_local_icons() -> None:
    db = load_game_database()
    assert len(db.champions) == 144
    for champ_id in db.champions:
        assert get_icon_path("champions", champ_id) is not None, f"Missing icon for champion {champ_id}"
    for champ_id in ("yone", "hwei"):
        for suffix in ("passive", "q", "w", "e", "r"):
            assert get_icon_path("champions", f"{champ_id}_{suffix}") is not None

    for item_id in db.items:
        assert get_icon_path("items", item_id) is not None, f"Missing icon for item {item_id}"
    for rune_id in db.runes:
        assert get_icon_path("runes", rune_id) is not None, f"Missing icon for rune {rune_id}"

    uri = get_icon_data_uri("items", "infinity_edge")
    assert uri is not None and uri.startswith("data:image/png;base64,")


def test_format_stat_badges() -> None:
    badges = format_stat_badges(
        StatBlock(attack_damage=75.0, crit_chance=0.25, bonus_crit_damage=0.30, pct_armor_pen=[0.30])
    )
    assert badges == ["+75 AD", "+25% Crit", "+30% Crit Dmg", "+30% Armor Pen"]


def test_rendered_item_and_rune_cards_have_no_markdown_breaking_indents() -> None:
    from wr_streamlit.app import _render_item_card_html, _render_rune_card_html

    db = load_game_database()
    for item in db.items.values():
        for compact in (False, True):
            card = _render_item_card_html(item, compact=compact)
            lines = card.splitlines()
            assert all(line and not line.startswith(" ") for line in lines), f"Bad HTML lines in item {item.id}"
            assert card.count("<div") == card.count("</div>")

    for rune in db.runes.values():
        card = _render_rune_card_html(rune)
        lines = card.splitlines()
        assert all(line and not line.startswith(" ") for line in lines), f"Bad HTML lines in rune {rune.id}"
        assert card.count("<div") == card.count("</div>")


def test_ui_simulation_and_dataframes() -> None:
    db = load_game_database()
    kit = load_yone_kit()
    eff_stats, sim = run_ui_simulation(
        db,
        kit,
        level=15,
        item_ids=["berserkers_greaves", "infinity_edge", "blade_of_the_ruined_king"],
        rune_ids=["lethal_tempo", "brutal"],
        combo_text=next(iter(COMBO_PRESETS.values())),
        ranks=YoneSkillRanks(),
        target=TargetProfile(max_hp=2500.0, armor=100.0, magic_resist=60.0),
        options=SimulationOptions(crit_mode=CritMode.EXPECTED),
    )

    assert eff_stats.effective_total_ad > 0.0
    timeline_df = simulation_timeline_dataframe(sim)
    assert not timeline_df.empty
    assert list(timeline_df.columns) == [
        "Time (s)",
        "Action",
        "Event",
        "Physical",
        "Magical",
        "True",
        "Total",
        "Target HP",
        "E Active",
    ]

    action_df = action_breakdown_dataframe(sim)
    assert not action_df.empty

    curve_df = resistance_sweep_dataframe(eff_stats)
    assert curve_df.shape[0] > 5


def test_ui_optimization_dataframe() -> None:
    db = load_game_database()
    kit = load_yone_kit()
    opt = run_ui_optimization(
        db,
        kit,
        level=15,
        rune_ids=["lethal_tempo"],
        combo_text="E, AA, Q, AA, W, E2",
        ranks=YoneSkillRanks(),
        target=TargetProfile(max_hp=2500.0, armor=100.0, magic_resist=60.0),
        options=SimulationOptions(),
        objective=OptimizationObjective.TOTAL_DAMAGE,
        num_core_items=3,
        include_boots=True,
        fixed_item_ids=["berserkers_greaves"],
        excluded_item_ids=[],
        max_gold=None,
        min_effective_crit_chance=0.0,
        top_k=3,
        beam_width=5,
    )
    df = optimization_results_dataframe(opt)
    assert len(df) == 3
    assert df.iloc[0]["Rank"] == 1


def test_streamlit_app_renders_and_handles_interactions() -> None:
    app_path = Path(__file__).resolve().parents[2] / "legacy" / "streamlit_app" / "wr_streamlit" / "app.py"
    at = AppTest.from_file(str(app_path), default_timeout=60)
    at.run()
    assert not at.exception
    assert any("Total Combo Damage" in m.label for m in at.metric)

    # Click "+ Q" combo button and re-run to verify stateful interaction works cleanly
    q_btn = next(b for b in at.button if b.label == "+ Q")
    q_btn.click().run()
    assert not at.exception
    assert len(at.session_state["combo_tokens"]) == 11

    # Enable "Require 100% Crit" and click "Find Best Builds" to verify build cards render
    crit_cb = next(c for c in at.checkbox if c.label == "Require 100% Crit")
    crit_cb.check().run()
    opt_btn = next(b for b in at.button if b.label == "Find Best Builds")
    opt_btn.click().run()
    assert not at.exception
    opt_res = at.session_state["last_opt_result"]
    assert opt_res is not None
    assert len(opt_res.recommendations) >= 1
    # Also click "Compute 1→5 Buy Order" and "Pin Current as Build A"
    pin_btn = next(b for b in at.button if b.label == "Pin Current as Build A")
    pin_btn.click().run()
    assert not at.exception
    assert at.session_state["pinned_build_a"] is not None

    prog_btn = next(b for b in at.button if b.label == "Compute 1→5 Buy Order")
    prog_btn.click().run()
    assert not at.exception
    assert at.session_state["last_prog_result"] is not None
    assert len(at.session_state["last_prog_result"].steps) >= 1

    # Click "Load Build" on rank #1 and verify Tab 1 syncs Simulation Mode, Damage, DPS, and EHP identically!
    load_btn = next(b for b in at.button if b.label == "Load Build")
    load_btn.click().run()
    assert not at.exception
    top_rec = opt_res.recommendations[0]
    assert at.session_state["lab_sim_mode"] == at.session_state["opt_sim_mode"]
    dmg_metric = next(m for m in at.metric if "Total Combo Damage" in m.label)
    assert dmg_metric.value == f"{top_rec.simulation.totals.total:,.1f}"

    # Switch Optimizer Target Evaluation to Enemy Team Composition (5 Champions) and verify Threat Card renders cleanly
    target_radio = next(r for r in at.radio if r.label == "Target Evaluation")
    target_radio.set_value("Enemy Team Composition (5 Champions)").run()
    assert not at.exception

    target_radio = next(r for r in at.radio if r.label == "Target Evaluation")
    target_radio.set_value("Specific Enemy Champion (1v1)").run()
    assert not at.exception

    # Switch champion to Hwei and verify Mage UI, simulator & optimizer render cleanly
    champ_sb = next(sb for sb in at.selectbox if sb.label == "Champion")
    champ_sb.select("hwei").run()
    assert not at.exception
    assert at.session_state["champion_id"] == "hwei"
    assert any("Total Combo Damage" in m.label for m in at.metric)

    # Switch champion to an imported Wild Rift champion (Aatrox) and verify UI renders cleanly
    champ_sb = next(sb for sb in at.selectbox if sb.label == "Champion")
    champ_sb.select("aatrox").run()
    assert not at.exception
    assert at.session_state["champion_id"] == "aatrox"
    assert any("Total Combo Damage" in m.label for m in at.metric)


def test_root_streamlit_entrypoint_boots() -> None:
    entrypoint = Path(__file__).resolve().parents[2] / "legacy" / "streamlit_app" / "streamlit_app.py"
    at = AppTest.from_file(str(entrypoint), default_timeout=30)
    at.run()
    assert not at.exception
    assert any("Total Combo Damage" in m.label for m in at.metric)


def test_stale_reloaded_kit_types_and_cache_guard() -> None:
    from wr_damage_lab.champions import (
        CombatStyle,
        YoneKitDefinition,
        classify_combat_style,
        is_generic_kit,
        is_hwei_kit,
        is_yone_kit,
    )
    from wr_damage_lab.data_loader import load_all_kits
    from wr_damage_lab.optimizer import champion_archetype, kit_prefers_ap
    from wr_streamlit.app import _resources_match_current_classes

    # Simulate hot-reloaded Pydantic kit classes that fail isinstance(..., CurrentClass)
    StaleYoneKit = type("YoneKitDefinition", (), {"champion_id": "yone"})
    StaleHweiKit = type("HweiKitDefinition", (), {"champion_id": "hwei"})
    stale_yone = StaleYoneKit()
    stale_hwei = StaleHweiKit()

    assert not isinstance(stale_yone, YoneKitDefinition)
    assert is_yone_kit(stale_yone)
    assert not is_generic_kit(stale_yone)
    assert champion_archetype(stale_yone) == "fighter"  # type: ignore[arg-type]
    assert kit_prefers_ap(stale_yone) is False  # type: ignore[arg-type]
    assert classify_combat_style(stale_yone) == CombatStyle.AUTO_DPS_CARRY  # type: ignore[arg-type]

    assert is_hwei_kit(stale_hwei)
    assert not is_generic_kit(stale_hwei)
    assert champion_archetype(stale_hwei) == "mage"  # type: ignore[arg-type]
    assert kit_prefers_ap(stale_hwei) is True  # type: ignore[arg-type]
    assert classify_combat_style(stale_hwei) == CombatStyle.ARTILLERY_MAGE  # type: ignore[arg-type]

    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    assert _resources_match_current_classes(db, kits) is True
    assert _resources_match_current_classes(db, {**kits, "yone": stale_yone}) is False
    assert _resources_match_current_classes(db, {**kits, "hwei": stale_hwei}) is False


def test_phase6_ui_controls_charts_and_realistic_mode() -> None:
    from wr_damage_lab.data_loader import load_all_kits
    from wr_damage_lab.simulator import CombatMode, RealisticModeProfile
    from wr_damage_lab.ui import (
        combat_sequence_dataframe,
        marginal_attribution_dataframe,
        pair_synergy_dataframe,
        proc_attribution_dataframe,
        run_ui_sequence_and_attribution,
        verification_matrix_dataframe,
    )
    from wr_damage_lab.ui.charts import (
        combat_sequence_comparison_figure,
        item_marginal_attribution_figure,
    )

    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    _, sim = run_ui_simulation(
        db,
        kits["morgana"],
        champion_id="morgana",
        level=15,
        item_ids=["ludens_echo", "rabadons_deathcap", "boots_of_mana"],
        rune_ids=["arcane_comet", "brutal"],
        combo_text="",
        ranks=YoneSkillRanks(),
        target=TargetProfile(max_hp=2600.0, armor=80.0, magic_resist=60.0, enemy_heal_per_sec=30.0),
        options=SimulationOptions(
            combat_mode=CombatMode.REALISTIC,
            realistic_profile=RealisticModeProfile(skillshot_hit_probability=0.75),
        ),
        fight_duration_seconds=5.0,
    )
    assert sim.verification is not None
    v_df = verification_matrix_dataframe(sim.verification)
    # Six components since M1 added "Ability kit data quality" (DECISIONS D-002).
    assert len(v_df) == 6
    assert "Ability kit data quality" in set(v_df.iloc[:, 0])
    p_df = proc_attribution_dataframe(sim)
    assert not p_df.empty

    seq_res, attr_res = run_ui_sequence_and_attribution(
        db,
        kits["lux"],
        champion_id="lux",
        level=15,
        item_ids=["ludens_echo", "rabadons_deathcap", "boots_of_mana"],
        rune_ids=["electrocute"],
        ranks=YoneSkillRanks(),
        target=TargetProfile(max_hp=2400.0, armor=70.0, magic_resist=50.0),
        options=SimulationOptions(),
    )
    s_df = combat_sequence_dataframe(seq_res)
    a_df = marginal_attribution_dataframe(attr_res)
    sy_df = pair_synergy_dataframe(attr_res)
    assert not s_df.empty and not a_df.empty and not sy_df.empty
    assert len(combat_sequence_comparison_figure(s_df).data) >= 1
    assert len(item_marginal_attribution_figure(a_df).data) >= 1

    # AppTest toggles Combat Fidelity Mode -> Realistic and verifies clean re-render with lower Realistic DPS
    app_path = Path(__file__).resolve().parents[2] / "legacy" / "streamlit_app" / "wr_streamlit" / "app.py"
    at = AppTest.from_file(str(app_path), default_timeout=30)
    at.run()
    assert not at.exception
    theo_dmg = float(next(m for m in at.metric if m.label == "Total Combo Damage").value.replace(",", ""))

    fidelity_sb = next(sb for sb in at.selectbox if sb.label == "Combat Fidelity Mode")
    fidelity_sb.select(CombatMode.REALISTIC.value).run()
    assert not at.exception
    real_dmg = float(next(m for m in at.metric if m.label == "Total Combo Damage").value.replace(",", ""))
    assert real_dmg < theo_dmg
    assert any(m.label == "Benchmarks Passed" for m in at.metric)

    from wr_damage_lab.ui import item_alternatives_dataframe, run_ui_explain_item

    exp = run_ui_explain_item(
        db,
        kits["lux"],
        champion_id="lux",
        level=15,
        item_ids=["ludens_echo", "rabadons_deathcap", "boots_of_mana"],
        target_item_id="ludens_echo",
        rune_ids=["electrocute"],
        ranks=YoneSkillRanks(),
        target=TargetProfile(max_hp=2400.0, armor=70.0, magic_resist=50.0),
        options=SimulationOptions(),
    )
    alt_df = item_alternatives_dataframe(exp)
    assert not alt_df.empty
    assert "Decision / Reason" in alt_df.columns

    # Mordekaiser starter loadout & AppTest hero banner verify Magic output and AP Bruiser starter items
    from wr_damage_lab.champions import classify_kit_damage_profile
    from wr_damage_lab.ui import starter_loadout_for_champion

    morde_prof = classify_kit_damage_profile(kits["mordekaiser"])
    assert morde_prof.damage_output == "Magic"
    morde_starter = starter_loadout_for_champion("mordekaiser", kits["mordekaiser"])
    assert "riftmaker" in morde_starter["core_item_ids"]

    at_morde = AppTest.from_file(str(app_path), default_timeout=30)
    at_morde.run()
    champ_sb = next(sb for sb in at_morde.selectbox if sb.label == "Champion")
    champ_sb.select("mordekaiser").run()
    assert not at_morde.exception
    assert any("Damage: **Magic**" in c.value for c in at_morde.caption)
