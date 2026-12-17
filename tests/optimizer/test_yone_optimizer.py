"""Unit tests for Phase 5 Yone item build optimizer."""

import pytest

from wr_damage_lab.champions import TargetProfile
from wr_damage_lab.cli import main as cli_main
from wr_damage_lab.data_loader import load_game_database, load_yone_kit
from wr_damage_lab.models import BuildValidationError, validate_build_items
from wr_damage_lab.optimizer import (
    OptimizationObjective,
    OptimizerConfig,
    WeightedTarget,
    compute_build_ehp,
    optimize_yone_build,
    optimize_yone_build_progression,
)
from wr_damage_lab.simulator import SimulationOptions, parse_combo_string, simulate_yone_combo


def test_exhaustive_optimizer_respects_wild_rift_rules_and_ranks_descending() -> None:
    db = load_game_database()
    kit = load_yone_kit()
    yone = db.get_champion("yone")
    steps = parse_combo_string("E, AA, Q, AA, W, R, AA, E2")

    # Test with 2 core items + boots across a rich subset including conflicting armor_pen items
    subset = [
        "berserkers_greaves",
        "gluttonous_greaves",
        "blade_of_the_ruined_king",
        "infinity_edge",
        "mortal_reminder",
        "terminus",
        "bloodthirster",
        "immortal_shieldbow",
    ]
    res = optimize_yone_build(
        champion=yone,
        kit=kit,
        item_catalog=list(db.items.values()),
        steps=steps,
        level=15,
        runes=db.get_runes(["lethal_tempo", "brutal"]),
        target=TargetProfile(max_hp=3000.0, armor=140.0, magic_resist=70.0),
        config=OptimizerConfig(
            objective=OptimizationObjective.TOTAL_DAMAGE,
            num_core_items=2,
            include_boots=True,
            candidate_item_ids=subset,
            top_k=5,
        ),
    )

    assert len(res.recommendations) == 5
    scores = [r.score for r in res.recommendations]
    assert scores == sorted(scores, reverse=True)

    for rec in res.recommendations:
        items = db.get_items(rec.item_ids)
        validate_build_items(items)
        # Never equips both Mortal Reminder and Terminus
        assert not ({"mortal_reminder", "terminus"}.issubset(rec.item_ids))


def test_optimizer_fixed_excluded_gold_budget_and_crit_constraints() -> None:
    db = load_game_database()
    kit = load_yone_kit()
    yone = db.get_champion("yone")
    steps = parse_combo_string("E, AA, Q, AA, E2")

    res = optimize_yone_build(
        champion=yone,
        kit=kit,
        item_catalog=list(db.items.values()),
        steps=steps,
        level=12,
        target=TargetProfile(max_hp=2200.0, armor=90.0, magic_resist=50.0),
        config=OptimizerConfig(
            objective=OptimizationObjective.TOTAL_DAMAGE,
            num_core_items=3,
            include_boots=True,
            fixed_item_ids=["berserkers_greaves", "infinity_edge"],
            excluded_item_ids=["bloodthirster"],
            max_gold=10800,
            min_effective_crit_chance=1.0,
            top_k=3,
        ),
    )

    assert len(res.recommendations) >= 1
    for rec in res.recommendations:
        assert "berserkers_greaves" in rec.item_ids
        assert "infinity_edge" in rec.item_ids
        assert "bloodthirster" not in rec.item_ids
        assert rec.total_gold_cost <= 10800
        assert rec.effective_crit_chance == pytest.approx(1.0)


def test_optimizer_objectives_dps_gold_efficiency_and_burst_ttk() -> None:
    db = load_game_database()
    kit = load_yone_kit()
    yone = db.get_champion("yone")
    steps = parse_combo_string("E, AA, Q, AA, W, R, AA, E2")
    subset = [
        "berserkers_greaves",
        "blade_of_the_ruined_king",
        "infinity_edge",
        "phantom_dancer",
        "bloodthirster",
        "youmuus_ghostblade",
    ]

    for obj in (
        OptimizationObjective.DPS,
        OptimizationObjective.GOLD_EFFICIENCY,
        OptimizationObjective.BURST_TTK,
    ):
        res = optimize_yone_build(
            champion=yone,
            kit=kit,
            item_catalog=list(db.items.values()),
            steps=steps,
            level=15,
            target=TargetProfile(max_hp=2200.0, armor=80.0, magic_resist=50.0),
            config=OptimizerConfig(
                objective=obj,
                num_core_items=2,
                candidate_item_ids=subset,
                top_k=3,
            ),
        )
        assert len(res.recommendations) == 3
        assert res.recommendations[0].score >= res.recommendations[1].score >= res.recommendations[2].score


def test_beam_search_optimizer_on_full_catalog() -> None:
    db = load_game_database()
    kit = load_yone_kit()
    yone = db.get_champion("yone")
    steps = parse_combo_string("E, AA, Q, AA, W, R, AA, Q, E2")

    res = optimize_yone_build(
        champion=yone,
        kit=kit,
        item_catalog=list(db.items.values()),
        steps=steps,
        level=15,
        runes=db.get_runes(["lethal_tempo", "brutal", "legend_alacrity", "coup_de_grace"]),
        target=TargetProfile(max_hp=2800.0, armor=120.0, magic_resist=60.0),
        config=OptimizerConfig(
            objective=OptimizationObjective.TOTAL_DAMAGE,
            num_core_items=5,
            include_boots=True,
            beam_width=8,
            top_k=3,
        ),
    )

    assert len(res.recommendations) == 3
    for rec in res.recommendations:
        validate_build_items(db.get_items(rec.item_ids))
        assert len(rec.item_ids) == 6


def test_beam_search_with_100_pct_crit_constraint_never_returns_empty() -> None:
    from wr_damage_lab.engine import CritMode
    from wr_damage_lab.simulator import SimulationOptions

    db = load_game_database()
    kit = load_yone_kit()
    yone = db.get_champion("yone")
    steps = parse_combo_string("E, AA, Q, AA, W, R, AA, E2")

    # Even with CritMode.NONE (crit grants no crit damage bonus), feasibility pruning
    # must preserve builds that reach 100% effective crit across 88 items.
    res = optimize_yone_build(
        champion=yone,
        kit=kit,
        item_catalog=list(db.items.values()),
        steps=steps,
        level=15,
        target=TargetProfile(max_hp=2500.0, armor=100.0, magic_resist=60.0),
        sim_options=SimulationOptions(crit_mode=CritMode.NONE),
        config=OptimizerConfig(
            objective=OptimizationObjective.TOTAL_DAMAGE,
            num_core_items=5,
            include_boots=True,
            min_effective_crit_chance=1.0,
            beam_width=5,
            top_k=5,
        ),
    )

    assert len(res.recommendations) == 5
    for rec in res.recommendations:
        assert rec.effective_crit_chance == pytest.approx(1.0)


def test_optimizer_rejects_conflicting_fixed_items() -> None:
    db = load_game_database()
    kit = load_yone_kit()
    yone = db.get_champion("yone")
    steps = parse_combo_string("AA, Q")

    with pytest.raises(BuildValidationError, match="exclusive group"):
        optimize_yone_build(
            champion=yone,
            kit=kit,
            item_catalog=list(db.items.values()),
            steps=steps,
            config=OptimizerConfig(fixed_item_ids=["mortal_reminder", "seryldas_grudge"]),
        )


def test_exhaustive_search_guard_protects_against_combinatorial_explosion() -> None:
    db = load_game_database()
    kit = load_yone_kit()
    yone = db.get_champion("yone")
    steps = parse_combo_string("AA, Q")

    with pytest.raises(BuildValidationError, match="max_exhaustive_evaluations"):
        optimize_yone_build(
            champion=yone,
            kit=kit,
            item_catalog=list(db.items.values()),
            steps=steps,
            config=OptimizerConfig(num_core_items=5, beam_width=None, max_exhaustive_evaluations=500),
        )


def test_timed_weighted_survivability_keystone_and_progression_optimizer() -> None:
    db = load_game_database()
    kit = load_yone_kit()
    yone = db.get_champion("yone")

    pool = [
        "berserkers_greaves",
        "armored_advance",
        "blade_of_the_ruined_king",
        "infinity_edge",
        "mortal_reminder",
        "immortal_shieldbow",
        "deaths_dance",
        "phantom_dancer",
    ]
    targets = [
        WeightedTarget(label="Squishy", target=TargetProfile(max_hp=2100.0, armor=65.0, magic_resist=42.0), weight=0.5),
        WeightedTarget(label="Tank", target=TargetProfile(max_hp=4500.0, armor=250.0, magic_resist=150.0), weight=0.5),
    ]

    res = optimize_yone_build(
        champion=yone,
        kit=kit,
        item_catalog=list(db.items.values()),
        steps=[],
        level=15,
        runes=db.get_runes(["brutal", "legend_alacrity", "coup_de_grace"]),
        rune_catalog=list(db.runes.values()),
        config=OptimizerConfig(
            objective=OptimizationObjective.TOTAL_DAMAGE,
            num_core_items=3,
            candidate_item_ids=pool,
            fight_duration_seconds=5.0,
            target_weights=targets,
            min_physical_ehp=5500.0,
            survivability_weight=0.15,
            optimize_keystones=True,
            candidate_keystone_ids=["lethal_tempo", "conqueror"],
            beam_width=6,
            top_k=3,
        ),
    )

    assert len(res.recommendations) >= 1
    assert len(res.pareto_points) >= 1
    for rec in res.recommendations:
        assert rec.physical_ehp >= 5500.0
        assert rec.keystone_id in {"lethal_tempo", "conqueror"}

    prog = optimize_yone_build_progression(
        champion=yone,
        kit=kit,
        item_catalog=list(db.items.values()),
        steps=[],
        runes=db.get_runes(["lethal_tempo", "brutal"]),
        config=OptimizerConfig(
            num_core_items=3,
            include_boots=True,
            candidate_item_ids=pool,
            fight_duration_seconds=5.0,
        ),
    )
    assert len(prog.steps) == 4
    assert prog.steps[0].stage == 1
    assert prog.steps[-1].total_gold_cost > prog.steps[0].total_gold_cost


def test_cli_optimize_mode_runs_cleanly(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = cli_main(
        [
            "--optimize",
            "--core-items",
            "3",
            "--fixed-items",
            "berserkers_greaves,infinity_edge",
            "--top-k",
            "3",
        ]
    )
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Yone Build Optimizer" in captured.out
    assert "#1 |" in captured.out


def test_compute_build_ehp_sustain_ichorshield_and_deaths_dance() -> None:
    from wr_damage_lab.models import aggregate_champion_stats

    db = load_game_database()
    kit = load_yone_kit()
    yone = db.get_champion("yone")
    items = db.get_items(["bloodthirster", "deaths_dance"])
    runes = db.get_runes(["conqueror"])

    agg = aggregate_champion_stats(yone, level=15, items=items, runes=runes)
    sim = simulate_yone_combo(
        yone,
        kit,
        parse_combo_string("E, AA, Q, W, R, E2"),
        level=15,
        items=items,
        runes=runes,
    )
    base_phys, base_mag = compute_build_ehp(agg, {"bloodthirster"}, level=15)
    sust_phys, sust_mag = compute_build_ehp(
        agg,
        {"bloodthirster", "deaths_dance"},
        level=15,
        sim=sim,
        rune_ids={"conqueror"},
    )
    assert sust_phys > base_phys
    assert sust_mag > base_mag


def test_prestacked_yun_tal_crit_constraint_and_weighted_shares() -> None:
    db = load_game_database()
    kit = load_yone_kit()
    yone = db.get_champion("yone")
    pool = ["berserkers_greaves", "yun_tal_wildarrows", "infinity_edge"]
    targets = [
        WeightedTarget(label="Squishy", target=TargetProfile(max_hp=2100.0, armor=65.0, magic_resist=42.0), weight=0.6),
        WeightedTarget(label="Tank", target=TargetProfile(max_hp=4500.0, armor=250.0, magic_resist=150.0), weight=0.4),
    ]
    res = optimize_yone_build(
        champion=yone,
        kit=kit,
        item_catalog=list(db.items.values()),
        steps=parse_combo_string("AA, Q, W"),
        sim_options=SimulationOptions(assume_stacked_items=True),
        config=OptimizerConfig(
            num_core_items=2,
            include_boots=True,
            candidate_item_ids=pool,
            min_effective_crit_chance=1.0,
            target_weights=targets,
            beam_width=None,
            top_k=1,
        ),
    )
    assert len(res.recommendations) == 1
    rec = res.recommendations[0]
    assert rec.effective_crit_chance == pytest.approx(1.0)
    totals = rec.simulation.totals
    assert totals.physical + totals.magical + totals.true == pytest.approx(totals.total)
    assert sum(rec.simulation.damage_type_shares.values()) == pytest.approx(100.0)


def test_level_scaled_progression_differs_from_unscaled() -> None:
    db = load_game_database()
    kit = load_yone_kit()
    yone = db.get_champion("yone")
    pool = ["berserkers_greaves", "infinity_edge", "phantom_dancer"]
    late_target = TargetProfile(max_hp=4000.0, armor=200.0, magic_resist=120.0, bonus_hp=1600.0)

    scaled = optimize_yone_build_progression(
        champion=yone,
        kit=kit,
        item_catalog=list(db.items.values()),
        steps=parse_combo_string("AA, Q"),
        target=late_target,
        config=OptimizerConfig(num_core_items=2, candidate_item_ids=pool),
        scale_target_by_level=True,
    )
    unscaled = optimize_yone_build_progression(
        champion=yone,
        kit=kit,
        item_catalog=list(db.items.values()),
        steps=parse_combo_string("AA, Q"),
        target=late_target,
        config=OptimizerConfig(num_core_items=2, candidate_item_ids=pool),
        scale_target_by_level=False,
    )
    assert scaled.steps[0].total_damage > unscaled.steps[0].total_damage

