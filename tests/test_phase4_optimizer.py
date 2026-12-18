"""Phase 4 tests: Custom weighted objectives, constraints, progress/cancellation callbacks, and lexicographic ranking."""

from __future__ import annotations

from wr_damage_lab.champions import TargetProfile
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.optimizer import (
    CustomObjectiveWeights,
    OptimizationObjective,
    OptimizerConfig,
    lexicographic_rank_recommendations,
    optimize_champion_build,
)
from wr_damage_lab.simulator import parse_combo_string


def test_custom_weighted_objective_shifts_build_priorities() -> None:
    db = load_game_database()
    kits = load_all_kits()
    hwei = db.get_champion("hwei")
    kit = kits["hwei"]
    pool = db.get_items(
        [
            "boots_of_mana",
            "ionian_boots_of_lucidity",
            "ludens_echo",
            "rabadons_deathcap",
            "infinity_orb",
            "liandrys_torment",
            "cosmic_drive",
            "rod_of_ages",
            "banshees_veil",
            "amaranths_twinguard",
        ]
    )
    steps = parse_combo_string("WE, EE, QQ, R, QW")
    target = TargetProfile(max_hp=2800.0, armor=70.0, magic_resist=60.0)

    dmg_opt = optimize_champion_build(
        champion=hwei,
        kit=kit,
        item_catalog=pool,
        steps=steps,
        target=target,
        config=OptimizerConfig(
            objective=OptimizationObjective.CUSTOM_WEIGHTED,
            custom_weights=CustomObjectiveWeights(
                damage_weight=3.0,
                dps_weight=1.0,
                ehp_weight=0.0,
                haste_weight=0.0,
            ),
            num_core_items=3,
            beam_width=8,
            top_k=3,
        ),
    )
    bruiser_haste_opt = optimize_champion_build(
        champion=hwei,
        kit=kit,
        item_catalog=pool,
        steps=steps,
        target=target,
        config=OptimizerConfig(
            objective=OptimizationObjective.CUSTOM_WEIGHTED,
            custom_weights=CustomObjectiveWeights(
                damage_weight=0.0,
                dps_weight=0.0,
                ehp_weight=3.0,
                haste_weight=3.0,
            ),
            num_core_items=3,
            beam_width=8,
            top_k=3,
        ),
    )
    assert dmg_opt.recommendations and bruiser_haste_opt.recommendations
    assert (
        bruiser_haste_opt.recommendations[0].average_ehp
        + bruiser_haste_opt.recommendations[0].ability_haste * 10.0
    ) > (
        dmg_opt.recommendations[0].average_ehp
        + dmg_opt.recommendations[0].ability_haste * 10.0
    )


def test_ability_haste_and_magical_ehp_constraints() -> None:
    db = load_game_database()
    kits = load_all_kits()
    hwei = db.get_champion("hwei")
    kit = kits["hwei"]
    pool = db.get_items(
        [
            "ionian_boots_of_lucidity",
            "cosmic_drive",
            "seraphs_embrace",
            "horizon_focus",
            "abyssal_mask",
            "amaranths_twinguard",
            "rabadons_deathcap",
            "ludens_echo",
        ]
    )
    res = optimize_champion_build(
        champion=hwei,
        kit=kit,
        item_catalog=pool,
        steps=parse_combo_string("QQ, EE"),
        config=OptimizerConfig(
            objective=OptimizationObjective.TOTAL_DAMAGE,
            num_core_items=3,
            min_ability_haste=50.0,
            min_magical_ehp=3500.0,
            beam_width=8,
            top_k=3,
        ),
    )
    assert res.recommendations
    for rec in res.recommendations:
        assert rec.ability_haste >= 50.0
        assert rec.magical_ehp >= 3500.0


def test_progress_callback_cancellation_and_lexicographic_ranking() -> None:
    db = load_game_database()
    kits = load_all_kits()
    yone = db.get_champion("yone")
    kit = kits["yone"]
    pool = db.get_items(
        [
            "berserkers_greaves",
            "plated_steelcaps",
            "infinity_edge",
            "bloodthirster",
            "blade_of_the_ruined_king",
            "immortal_shieldbow",
            "phantom_dancer",
            "deaths_dance",
            "guardian_angel",
        ]
    )
    steps = parse_combo_string("E, AA, Q, AA, W, R, E2")

    progress_events: list[tuple[int, int, str]] = []
    full_res = optimize_champion_build(
        champion=yone,
        kit=kit,
        item_catalog=pool,
        steps=steps,
        config=OptimizerConfig(
            objective=OptimizationObjective.TOTAL_DAMAGE,
            num_core_items=3,
            beam_width=6,
            top_k=5,
        ),
        progress_callback=lambda done, tot, label: progress_events.append((done, tot, label)),
    )
    assert not full_res.cancelled
    assert len(progress_events) >= 2
    assert progress_events[-1][0] == progress_events[-1][1]

    lex_ranked = lexicographic_rank_recommendations(
        full_res.recommendations,
        order=("total_damage", "average_ehp"),
        relative_tolerance=0.25,
    )
    assert len(lex_ranked) == len(full_res.recommendations)

    # Cancel during stage 2 of beam search cleanly returns partial best results
    calls = {"n": 0}

    def _cancel_after_stage1() -> bool:
        calls["n"] += 1
        return calls["n"] >= 3

    cancelled_res = optimize_champion_build(
        champion=yone,
        kit=kit,
        item_catalog=pool,
        steps=steps,
        config=OptimizerConfig(
            objective=OptimizationObjective.TOTAL_DAMAGE,
            num_core_items=3,
            beam_width=6,
            top_k=3,
        ),
        cancel_check=_cancel_after_stage1,
    )
    assert cancelled_res.cancelled is True
