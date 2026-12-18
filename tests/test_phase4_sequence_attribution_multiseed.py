"""Phase 4 tests: Legal combat sequence optimization, marginal item/synergy attribution & multi-seed keystones."""

from __future__ import annotations

from wr_damage_lab.champions import TargetProfile
from wr_damage_lab.data_loader import load_all_kits, load_game_database, load_hwei_kit, load_yone_kit
from wr_damage_lab.optimizer import (
    OptimizationObjective,
    OptimizerConfig,
    analyze_build_attribution,
    optimize_champion_build,
    optimize_combat_sequence,
)


def test_legal_combat_sequence_search_adapts_to_champion_and_objective() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)

    # 1. Generic marksman (Jinx): Sustained DPS over 5s vs Fast Burst TTK on squishy target diverge
    jinx = db.get_champion("jinx")
    jinx_items = db.get_items(["infinity_edge", "runaans_hurricane", "bloodthirster", "berserkers_greaves"])
    tank_target = TargetProfile(max_hp=3600.0, armor=140.0, magic_resist=80.0)
    squishy_target = TargetProfile(max_hp=1550.0, armor=50.0, magic_resist=40.0)

    jinx_sustained = optimize_combat_sequence(
        jinx,
        kits["jinx"],  # type: ignore[arg-type]
        items=jinx_items,
        target=tank_target,
        objective=OptimizationObjective.DPS,
        max_duration_seconds=5.0,
    )
    jinx_burst = optimize_combat_sequence(
        jinx,
        kits["jinx"],  # type: ignore[arg-type]
        items=jinx_items,
        target=squishy_target,
        objective=OptimizationObjective.BURST_TTK,
        max_duration_seconds=3.0,
    )
    assert jinx_sustained.evaluated_sequences >= 4
    assert jinx_sustained.best_sequence.sequence_name == "Sustained Auto-DPS"
    assert jinx_sustained.best_sequence.total_damage > 1600.0
    assert jinx_burst.best_sequence.target_killed
    assert jinx_burst.best_sequence.time_to_kill is not None

    # 2. Yone and Hwei legal sequence optimization both succeed and rank multiple candidates
    yone_seq = optimize_combat_sequence(
        db.get_champion("yone"),
        load_yone_kit(),
        items=db.get_items(["infinity_edge", "phantom_dancer", "berserkers_greaves"]),
        target=tank_target,
        objective=OptimizationObjective.TOTAL_DAMAGE,
        max_duration_seconds=5.0,
    )
    assert yone_seq.evaluated_sequences >= 3
    assert yone_seq.best_sequence.total_damage > 1500.0

    hwei_seq = optimize_combat_sequence(
        db.get_champion("hwei"),
        load_hwei_kit(),
        items=db.get_items(["ludens_echo", "rabadons_deathcap", "boots_of_mana"]),
        target=squishy_target,
        objective=OptimizationObjective.TOTAL_DAMAGE,
        max_duration_seconds=4.5,
    )
    assert hwei_seq.evaluated_sequences >= 3
    assert hwei_seq.best_sequence.total_damage > 1200.0


def test_marginal_item_contribution_and_pairwise_synergy_attribution() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    target = TargetProfile(max_hp=2800.0, armor=90.0, magic_resist=60.0)

    # 1. AP multiplicative synergy: Rabadon's Deathcap amplifies AP from Luden's Echo & Horizon Focus
    lux_report = analyze_build_attribution(
        db.get_champion("lux"),
        kits["lux"],  # type: ignore[arg-type]
        db.get_items(["ludens_echo", "rabadons_deathcap", "horizon_focus", "boots_of_mana"]),
        target=target,
        config=OptimizerConfig(objective=OptimizationObjective.TOTAL_DAMAGE, fight_duration_seconds=5.0),
    )
    assert len(lux_report.contributions) == 4
    assert all(c.damage_delta > 0.0 for c in lux_report.contributions)
    assert lux_report.pair_synergies
    rabadon_pairs = [
        p
        for p in lux_report.pair_synergies
        if "rabadons_deathcap" in (p.item_a_id, p.item_b_id)
        and ("ludens_echo" in (p.item_a_id, p.item_b_id) or "horizon_focus" in (p.item_a_id, p.item_b_id))
    ]
    assert rabadon_pairs
    assert max(p.interaction_synergy_damage for p in rabadon_pairs) > 5.0

    # 2. AD crit multiplicative synergy on Yone: Infinity Edge + Phantom Dancer
    yone_report = analyze_build_attribution(
        db.get_champion("yone"),
        load_yone_kit(),
        db.get_items(["infinity_edge", "phantom_dancer", "bloodthirster", "berserkers_greaves"]),
        target=target,
        config=OptimizerConfig(objective=OptimizationObjective.TOTAL_DAMAGE, fight_duration_seconds=5.0),
    )
    ie_pd = [
        p
        for p in yone_report.pair_synergies
        if {"infinity_edge", "phantom_dancer"} == {p.item_a_id, p.item_b_id}
    ]
    assert ie_pd
    assert ie_pd[0].interaction_synergy_damage > 10.0


def test_multiseed_keystone_tournament_and_integrated_phase4_outputs() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    kaisa = db.get_champion("kaisa")

    cfg = OptimizerConfig(
        objective=OptimizationObjective.DPS,
        fight_duration_seconds=5.0,
        optimize_keystones=True,
        optimize_combat_sequence=True,
        analyze_attribution=True,
        beam_width=2,
        beam_shortlist_core=8,
        beam_shortlist_boots=2,
        top_k=3,
    )
    res = optimize_champion_build(
        kaisa,
        kits["kaisa"],  # type: ignore[arg-type]
        list(db.items.values()),
        [],
        runes=[
            db.runes["conqueror"],
            db.runes["brutal"],
            db.runes["giant_slayer"],
            db.runes["legend_alacrity"],
            db.runes["eyeball_collector"],
        ],
        rune_catalog=list(db.runes.values()),
        target=TargetProfile(max_hp=3000.0, armor=110.0, magic_resist=70.0),
        config=cfg,
    )
    assert res.recommendations
    assert res.sequence_analysis is not None
    assert res.sequence_analysis.best_sequence.total_damage > 0.0
    assert res.attribution is not None
    assert len(res.attribution.contributions) >= 5
