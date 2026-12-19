"""Regression tests for normalized objective scoring, Pareto separation, and build identity."""

import pytest

from wr_damage_lab.champions import TargetProfile
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.optimizer import (
    BuildRecommendation,
    CustomObjectiveWeights,
    OptimizationObjective,
    OptimizationResult,
    OptimizerConfig,
    ParetoPoint,
    compute_pareto_frontier_points,
    optimize_yone_build,
    recommendation_build_id,
    rescore_recommendations_normalized,
)
from wr_damage_lab.simulator import (
    CombatMode,
    ComboSimulationResult,
    DamageBreakdownTotals,
)
from wr_damage_lab.ui import optimization_results_dataframe, pareto_dataframe


def _synthetic_rec(
    *,
    item_ids: list[str],
    item_names: list[str],
    dps: float,
    total_damage: float,
    phys_ehp: float,
    mag_ehp: float,
    gold: int = 15800,
    keystone_id: str = "lethal_tempo",
    keystone_name: str = "Lethal Tempo",
    minor_rune_ids: list[str] | None = None,
    minor_rune_names: list[str] | None = None,
    enchantment_id: str | None = None,
    enchantment_name: str | None = None,
) -> BuildRecommendation:
    avg_ehp = 0.5 * (phys_ehp + mag_ehp)
    dur = total_damage / max(1.0, dps)
    sim = ComboSimulationResult(
        champion_id="yone",
        level=15,
        total_gold_cost=gold,
        duration_seconds=dur,
        dps=dps,
        target_initial_hp=2500.0,
        target_remaining_hp=max(0.0, 2500.0 - total_damage),
        target_killed=total_damage >= 2500.0,
        time_to_kill=(2500.0 / dps if total_damage >= 2500.0 else None),
        totals=DamageBreakdownTotals(
            physical=round(total_damage * 0.7, 2),
            magical=round(total_damage * 0.2, 2),
            true=round(total_damage * 0.1, 2),
            total=total_damage,
        ),
        damage_type_shares={"physical": 70.0, "magical": 20.0, "true": 10.0},
        breakdown_by_action={},
        events=[],
    )
    return BuildRecommendation(
        rank=0,
        item_ids=list(item_ids),
        item_names=list(item_names),
        keystone_id=keystone_id,
        keystone_name=keystone_name,
        minor_rune_ids=list(minor_rune_ids or ["brutal", "legend_alacrity", "coup_de_grace", "transcendence"]),
        minor_rune_names=list(minor_rune_names or ["Brutal", "Legend: Alacrity", "Coup de Grace", "Transcendence"]),
        enchantment_id=enchantment_id,
        enchantment_name=enchantment_name,
        total_gold_cost=gold,
        score=0.0,
        effective_crit_chance=0.5,
        effective_total_ad=250.0,
        total_attack_speed=1.8,
        q_cooldown=1.5,
        physical_ehp=phys_ehp,
        magical_ehp=mag_ehp,
        average_ehp=avg_ehp,
        threat_ehp=avg_ehp,
        simulation=sim,
    )


def test_synthetic_normalized_90_10_dps_survivability_and_reversal() -> None:
    high_tank = _synthetic_rec(
        item_ids=["mercurys_treads", "kaenic_rookern", "amaranths_twinguard", "randuins_omen", "force_of_nature", "steraks_gage"],
        item_names=["Mercury's Treads", "Kaenic Rookern", "Amaranth's Twinguard", "Randuin's Omen", "Force of Nature", "Sterak's Gage"],
        dps=307.0,
        total_damage=1534.1,
        phys_ehp=27482.4,
        mag_ehp=27482.4,
        keystone_id="ice_overlord",
        keystone_name="Ice Overlord",
    )
    bruiser_dps = _synthetic_rec(
        item_ids=["mercurys_treads", "kaenic_rookern", "amaranths_twinguard", "infinity_edge", "yun_tal_wildarrows", "blade_of_the_ruined_king"],
        item_names=["Mercury's Treads", "Kaenic Rookern", "Amaranth's Twinguard", "Infinity Edge", "Yun Tal Wildarrows", "Blade of the Ruined King"],
        dps=762.0,
        total_damage=3810.1,
        phys_ehp=21353.1,
        mag_ehp=21353.1,
        gold=16000,
    )
    glass_dps = _synthetic_rec(
        item_ids=["berserkers_greaves", "infinity_edge", "yun_tal_wildarrows", "mortal_reminder", "stormrazor", "blade_of_the_ruined_king"],
        item_names=["Berserker's Greaves", "Infinity Edge", "Yun Tal Wildarrows", "Mortal Reminder", "Stormrazor", "Blade of the Ruined King"],
        dps=2100.0,
        total_damage=10500.0,
        phys_ehp=5700.0,
        mag_ehp=5700.0,
    )
    candidates = [high_tank, bruiser_dps, glass_dps]

    # 90% DPS / 10% Survivability via DPS + survivability_weight=0.10
    cfg_90_10 = OptimizerConfig(objective=OptimizationObjective.DPS, survivability_weight=0.10)
    ranked_90_10, _ = rescore_recommendations_normalized(candidates, cfg_90_10)
    assert ranked_90_10[0].item_ids == glass_dps.item_ids
    assert ranked_90_10[-1].item_ids == high_tank.item_ids
    assert ranked_90_10[0].score == pytest.approx(90.0, abs=1e-4)
    assert ranked_90_10[-1].score == pytest.approx(10.0, abs=1e-4)

    # Identical scoring via CUSTOM_WEIGHTED(dps=0.90, ehp=0.10, dmg=0) — even if survivability_weight=0.10 too (no double-count)
    cfg_custom = OptimizerConfig(
        objective=OptimizationObjective.CUSTOM_WEIGHTED,
        custom_weights=CustomObjectiveWeights(damage_weight=0.0, dps_weight=0.90, ehp_weight=0.10),
        survivability_weight=0.10,
    )
    ranked_custom, _ = rescore_recommendations_normalized(candidates, cfg_custom)
    assert ranked_custom[0].item_ids == glass_dps.item_ids
    assert ranked_custom[0].score == pytest.approx(90.0, abs=1e-4)
    assert ranked_custom[-1].score == pytest.approx(10.0, abs=1e-4)

    # Reversed weights (10% DPS / 90% Survivability): tank wins 90.0 vs 10.0
    cfg_10_90 = OptimizerConfig(objective=OptimizationObjective.DPS, survivability_weight=0.90)
    ranked_10_90, _ = rescore_recommendations_normalized(candidates, cfg_10_90)
    assert ranked_10_90[0].item_ids == high_tank.item_ids
    assert ranked_10_90[0].score == pytest.approx(90.0, abs=1e-4)
    assert ranked_10_90[-1].item_ids == glass_dps.item_ids
    assert ranked_10_90[-1].score == pytest.approx(10.0, abs=1e-4)

    # Equal weights (50% DPS / 50% Survivability): both extremes tie at 50.0, higher balanced combo wins
    mid_hybrid = _synthetic_rec(
        item_ids=["mercurys_treads", "infinity_edge", "yun_tal_wildarrows", "deaths_dance", "steraks_gage", "mortal_reminder"],
        item_names=["Mercury's Treads", "Infinity Edge", "Yun Tal Wildarrows", "Death's Dance", "Sterak's Gage", "Mortal Reminder"],
        dps=1560.0,  # ~70% normalized DPS
        total_damage=7800.0,
        phys_ehp=18800.0,  # ~60% normalized EHP
        mag_ehp=18800.0,
    )
    ranked_50_50, _ = rescore_recommendations_normalized(
        [high_tank, glass_dps, mid_hybrid],
        OptimizerConfig(objective=OptimizationObjective.DPS, survivability_weight=0.50),
    )
    assert ranked_50_50[0].item_ids == mid_hybrid.item_ids
    assert ranked_50_50[0].score > ranked_50_50[1].score
    assert ranked_50_50[1].score == pytest.approx(50.0, abs=1e-3)
    assert ranked_50_50[2].score == pytest.approx(50.0, abs=1e-3)


def test_pareto_does_not_override_weighted_selection_and_export_preserves_unique_identity() -> None:
    # Candidate 1..3 share the EXACT SAME first 3 items, differing ONLY in 4th item, enchant, or minor runes.
    c1 = _synthetic_rec(
        item_ids=["mercurys_treads", "kaenic_rookern", "amaranths_twinguard", "randuins_omen", "force_of_nature", "steraks_gage"],
        item_names=["Mercury's Treads", "Kaenic Rookern", "Amaranth's Twinguard", "Randuin's Omen", "Force of Nature", "Sterak's Gage"],
        dps=310.0,
        total_damage=1550.0,
        phys_ehp=30000.0,
        mag_ehp=30000.0,
        keystone_id="ice_overlord",
        keystone_name="Ice Overlord",
    )
    c2 = _synthetic_rec(
        item_ids=["mercurys_treads", "kaenic_rookern", "amaranths_twinguard", "infinity_edge", "yun_tal_wildarrows", "blade_of_the_ruined_king"],
        item_names=["Mercury's Treads", "Kaenic Rookern", "Amaranth's Twinguard", "Infinity Edge", "Yun Tal Wildarrows", "Blade of the Ruined King"],
        dps=1200.0,
        total_damage=6000.0,
        phys_ehp=18000.0,
        mag_ehp=18000.0,
        keystone_id="ice_overlord",
        keystone_name="Ice Overlord",
        enchantment_id="meteor_enchant",
        enchantment_name="Meteor Enchant",
    )
    c3 = _synthetic_rec(
        item_ids=list(c2.item_ids),
        item_names=list(c2.item_names),
        dps=1180.0,
        total_damage=5900.0,
        phys_ehp=19500.0,
        mag_ehp=19500.0,
        keystone_id="ice_overlord",
        keystone_name="Ice Overlord",
        minor_rune_ids=["unshakeable", "perseverance", "overgrowth", "brutal"],
        minor_rune_names=["Unshakeable", "Perseverance", "Overgrowth", "Brutal"],
        enchantment_id="gargoyle_enchant",
        enchantment_name="Gargoyle Enchant",
    )

    cfg = OptimizerConfig(objective=OptimizationObjective.DPS, survivability_weight=0.10)
    scored, _ = rescore_recommendations_normalized([c1, c2, c3], cfg)
    scored = [r.model_copy(update={"rank": i}) for i, r in enumerate(scored, start=1)]

    # Mutating c1's input list afterwards cannot contaminate scored candidates
    c1.item_ids.clear()
    assert len(scored[-1].item_ids) == 6

    pareto_pts = [
        ParetoPoint(
            build_id=recommendation_build_id(r),
            label=f"{r.keystone_name} | {' + '.join(r.item_names)}" + (f" (+ {r.enchantment_name})" if r.enchantment_name else ""),
            item_ids=list(r.item_ids),
            item_names=list(r.item_names),
            keystone_name=r.keystone_name,
            minor_rune_names=list(r.minor_rune_names),
            enchantment_name=r.enchantment_name,
            total_damage=round(r.simulation.totals.total, 1),
            dps=round(r.simulation.dps, 2),
            score=round(r.score, 2),
            average_ehp=round(r.average_ehp, 1),
            physical_ehp=round(r.physical_ehp, 1),
            magical_ehp=round(r.magical_ehp, 1),
            total_gold_cost=r.total_gold_cost,
        )
        for r in scored
    ]
    f_ids = {p.build_id for p in compute_pareto_frontier_points(pareto_pts, maximize=("total_damage", "average_ehp"))}
    pareto_pts = [p.model_copy(update={"is_frontier": p.build_id in f_ids}) for p in pareto_pts]

    # All 3 builds are Pareto non-dominated (trade off DPS vs EHP), yet 90/10 winner is highest DPS c2
    assert all(p.is_frontier for p in pareto_pts)
    assert scored[0].item_ids == c2.item_ids and scored[0].enchantment_id == "meteor_enchant"

    opt_res = OptimizationResult(
        objective=OptimizationObjective.DPS,
        evaluated_builds=3,
        elapsed_ms=1.0,
        recommendations=scored,
        pareto_points=pareto_pts,
    )
    p_df = pareto_dataframe(opt_res)
    comp_df = optimization_results_dataframe(opt_res)

    # Every row uniquely identifies full build configuration & matches internal scores
    assert p_df["Build ID"].nunique() == 3
    assert p_df["Build"].nunique() == 3
    assert p_df["Score"].tolist() == [round(r.score, 2) for r in scored]
    assert comp_df["Score"].tolist() == [round(r.score, 2) for r in scored]
    assert "Enchantment" in p_df.columns and "Minor Runes" in p_df.columns and "DPS" in p_df.columns


def test_yone_optimizer_90_10_vs_10_90_end_to_end() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    yone = db.get_champion("yone")
    kit = kits["yone"]
    pool = [
        i.id
        for i in db.items.values()
        if not i.is_enchantment and i.category in ("physical", "defense", "boots") and (not i.is_boots or i.tier == 2)
    ]
    runes = db.get_runes(["lethal_tempo", "brutal", "legend_alacrity", "coup_de_grace"])
    target = TargetProfile(max_hp=2500.0, armor=100.0, magic_resist=60.0, bonus_hp=500.0)

    res_90_10 = optimize_yone_build(
        champion=yone,
        kit=kit,
        item_catalog=list(db.items.values()),
        steps=[],
        level=15,
        runes=runes,
        rune_catalog=list(db.runes.values()),
        target=target,
        config=OptimizerConfig(
            objective=OptimizationObjective.DPS,
            survivability_weight=0.10,
            candidate_item_ids=pool,
            fight_duration_seconds=5.0,
            optimize_keystones=True,
            candidate_keystone_ids=["lethal_tempo", "conqueror", "ice_overlord"],
            beam_width=5,
            beam_shortlist_core=10,
            top_k=3,
        ),
    )
    top_90 = res_90_10.recommendations[0]
    assert top_90.simulation.dps > 1800.0
    assert top_90.keystone_id != "ice_overlord"

    p_df = pareto_dataframe(res_90_10)
    assert p_df["Build ID"].nunique() == len(p_df)
    assert round(top_90.score, 2) in set(p_df["Score"])

    # Reversing weight to 90% survivability cleanly elevates defensive builds
    res_10_90 = optimize_yone_build(
        champion=yone,
        kit=kit,
        item_catalog=list(db.items.values()),
        steps=[],
        level=15,
        runes=runes,
        rune_catalog=list(db.runes.values()),
        target=target,
        config=OptimizerConfig(
            objective=OptimizationObjective.DPS,
            survivability_weight=0.90,
            candidate_item_ids=pool,
            fight_duration_seconds=5.0,
            optimize_keystones=True,
            candidate_keystone_ids=["lethal_tempo", "conqueror", "ice_overlord"],
            beam_width=5,
            beam_shortlist_core=10,
            top_k=3,
        ),
    )
    top_10 = res_10_90.recommendations[0]
    assert top_10.average_ehp > top_90.average_ehp * 2.0
    assert top_10.simulation.dps < top_90.simulation.dps
