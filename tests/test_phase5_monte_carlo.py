"""Phase 5 tests: Monte Carlo stochastic simulation, multi-scenario batching, and Phase 5 charts."""

from __future__ import annotations

import pytest

from wr_damage_lab.champions import GenericSkillRanks, TargetProfile
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.simulator import (
    DEFAULT_EVALUATION_SCENARIOS,
    evaluate_build_across_scenarios,
    parse_combo_string,
    run_monte_carlo_simulation,
)
from wr_damage_lab.simulator.yone_simulator import SimulationOptions
from wr_damage_lab.ui import multi_scenario_dataframe, run_ui_monte_carlo, run_ui_multi_scenario


def test_monte_carlo_yone_variance_quantiles_and_reproducibility() -> None:
    db = load_game_database()
    kits = load_all_kits()
    yone = db.get_champion("yone")
    kit = kits["yone"]
    # 1 crit item -> Yone doubles 25% -> 50% effective crit -> clear stochastic variance
    items = db.get_items(["berserkers_greaves", "infinity_edge"])
    steps = parse_combo_string("E, AA, Q, AA, W, AA, R, E2")
    target = TargetProfile(max_hp=2400.0, armor=80.0, magic_resist=60.0)

    mc_1 = run_monte_carlo_simulation(
        champion=yone,
        kit=kit,  # type: ignore[arg-type]
        steps=steps,
        trials=120,
        seed=7,
        items=items,
        target=target,
    )
    mc_2 = run_monte_carlo_simulation(
        champion=yone,
        kit=kit,  # type: ignore[arg-type]
        steps=steps,
        trials=120,
        seed=7,
        items=items,
        target=target,
    )
    assert mc_1.mean_damage == mc_2.mean_damage
    assert mc_1.damage_samples == mc_2.damage_samples
    assert mc_1.std_damage > 0.0
    assert mc_1.min_damage <= mc_1.p10_damage <= mc_1.p50_damage <= mc_1.p90_damage <= mc_1.max_damage
    # Sample mean with 120 trials sits close to deterministic expected damage
    assert abs(mc_1.mean_damage - mc_1.deterministic_damage) / mc_1.deterministic_damage < 0.06
    assert 0.0 <= mc_1.kill_probability <= 1.0


def test_monte_carlo_generic_timed_fight_and_zero_variance_at_full_crit() -> None:
    db = load_game_database()
    kits = load_all_kits()
    jinx = db.get_champion("jinx")
    kit = kits["jinx"]
    target = TargetProfile(max_hp=2500.0, armor=80.0, magic_resist=60.0)

    partial_crit_items = db.get_items(["berserkers_greaves", "infinity_edge"])
    mc_partial = run_monte_carlo_simulation(
        champion=jinx,
        kit=kit,  # type: ignore[arg-type]
        steps=[],
        trials=80,
        seed=99,
        items=partial_crit_items,
        ranks=GenericSkillRanks(),
        target=target,
        fight_duration_seconds=4.0,
    )
    assert mc_partial.std_damage > 0.0

    # 100% crit (4x 25% crit items) eliminates Bernoulli crit variance
    full_crit_items = db.get_items(
        ["infinity_edge", "phantom_dancer", "rapid_firecannon", "mortal_reminder"]
    )
    mc_full = run_monte_carlo_simulation(
        champion=jinx,
        kit=kit,  # type: ignore[arg-type]
        steps=[],
        trials=30,
        seed=99,
        items=full_crit_items,
        ranks=GenericSkillRanks(),
        target=target,
        fight_duration_seconds=4.0,
    )
    assert mc_full.std_damage == pytest.approx(0.0, abs=1e-4)
    assert mc_full.mean_damage == pytest.approx(mc_full.deterministic_damage, rel=1e-4)


def test_multi_scenario_evaluation_and_phase5_ui_charts() -> None:
    pytest.importorskip("plotly")
    from wr_damage_lab.ui.charts import monte_carlo_distribution_figure, multi_scenario_comparison_figure

    db = load_game_database()
    kits = load_all_kits()
    draven = db.get_champion("draven")
    kit = kits["draven"]
    items = db.get_items(["berserkers_greaves", "bloodthirster", "infinity_edge"])
    steps = parse_combo_string("Q, AA, AA, AA, R")

    ms_res = evaluate_build_across_scenarios(
        champion=draven,
        kit=kit,  # type: ignore[arg-type]
        steps=steps,
        scenarios=DEFAULT_EVALUATION_SCENARIOS,
        items=items,
        ranks=GenericSkillRanks(),
    )
    by_name = {s.scenario_name: s for s in ms_res.scenarios}
    assert len(by_name) == 4
    assert by_name["Squishy Carry (ADC / Mage)"].total_damage > by_name["Frontline Tank"].total_damage
    assert by_name["Anti-Heal Diver (60% GW)"].healing_done < by_name["Bruiser / Skirmisher"].healing_done

    ui_mc = run_ui_monte_carlo(
        db,
        kit,
        champion_id="draven",
        level=15,
        item_ids=["berserkers_greaves", "bloodthirster", "infinity_edge"],
        rune_ids=[],
        combo_text="Q, AA, AA, AA",
        ranks=GenericSkillRanks(),
        target=TargetProfile(),
        options=SimulationOptions(),
        trials=60,
    )
    mc_fig = monte_carlo_distribution_figure(
        ui_mc.damage_samples,
        p10=ui_mc.p10_damage,
        p50=ui_mc.p50_damage,
        p90=ui_mc.p90_damage,
        deterministic=ui_mc.deterministic_damage,
    )
    assert len(mc_fig.data) == 1

    ui_ms = run_ui_multi_scenario(
        db,
        kit,
        champion_id="draven",
        level=15,
        item_ids=["berserkers_greaves", "bloodthirster", "infinity_edge"],
        rune_ids=[],
        combo_text="Q, AA, AA, AA",
        ranks=GenericSkillRanks(),
        options=SimulationOptions(),
    )
    ms_df = multi_scenario_dataframe(ui_ms, build_label="Crit Draven")
    assert len(ms_df) == 4
    ms_fig = multi_scenario_comparison_figure(ms_df)
    assert len(ms_fig.data) >= 1
