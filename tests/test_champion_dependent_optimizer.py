"""Tests for 22 ChampionMechanic plugins, expanded Practice Tool calibration, and champion-dependent optimization."""

from __future__ import annotations

import pytest

from wr_damage_lab.champions import MECHANICS, GenericSkillRanks, TargetProfile
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.optimizer import (
    OptimizationObjective,
    OptimizerConfig,
    optimize_champion_build,
)
from wr_damage_lab.simulator import ComboActionType, ComboStep, parse_combo_string, simulate_generic_combo
from wr_damage_lab.ui import run_practice_tool_benchmarks


def test_expanded_champion_mechanic_plugins_all_execute_cleanly() -> None:
    db = load_game_database()
    kits = load_all_kits()
    champs = db.champions
    target = TargetProfile(max_hp=3000.0, armor=80.0, magic_resist=60.0)
    ranks = GenericSkillRanks(q=4, w=4, e=4, r=3)

    expected_registered = {
        "vayne", "darius", "jhin", "kaisa", "varus", "draven", "katarina", "kayle", "brand", "teemo",
        "master_yi", "lucian", "fiora", "camille", "irelia", "jax", "gwen", "ekko", "miss_fortune",
        "caitlyn", "kog_maw", "khazix",
    }
    assert expected_registered.issubset(set(MECHANICS.keys()))

    # Master Yi: E + 4 AAs -> Double Strike (4th hit +50% AD) + True Damage on-hit
    yi_sim = simulate_generic_combo(
        champs["master_yi"],
        kits["master_yi"],  # type: ignore[arg-type]
        [ComboStep(action=ComboActionType.E_START), *([ComboStep(action=ComboActionType.AA)] * 4)],
        items=db.get_items(["bloodthirster"]),
        ranks=ranks,
        target=target,
    )
    assert yi_sim.totals.true > 0.0
    assert yi_sim.events[-1].physical_damage > yi_sim.events[1].physical_damage

    # Lucian: Q -> AA fires Lightslinger empowered shot (higher than standalone AA)
    luc_aa = simulate_generic_combo(
        champs["lucian"], kits["lucian"], [ComboStep(action=ComboActionType.AA)],
        items=db.get_items(["infinity_edge"]), ranks=ranks, target=target,
    )
    luc_q_aa = simulate_generic_combo(
        champs["lucian"], kits["lucian"], [ComboStep(action=ComboActionType.Q), ComboStep(action=ComboActionType.AA)],
        items=db.get_items(["infinity_edge"]), ranks=ranks, target=target,
    )
    assert luc_q_aa.breakdown_by_action["aa"].physical > luc_aa.breakdown_by_action["aa"].physical

    # Fiora: Bonus AD scales Vital True Damage + healing
    fiora_base = simulate_generic_combo(
        champs["fiora"], kits["fiora"], [ComboStep(action=ComboActionType.AA)],
        items=[], ranks=ranks, target=target,
    )
    fiora_ad = simulate_generic_combo(
        champs["fiora"], kits["fiora"], [ComboStep(action=ComboActionType.AA)],
        items=db.get_items(["bloodthirster", "trinity_force"]), ranks=ranks, target=target,
    )
    assert fiora_ad.totals.true > fiora_base.totals.true > 0.0
    assert fiora_ad.healing_done > 0.0

    # Camille: Q2 converts part of the first attack >= 1.6 s after Q into True Damage (WR tooltip;
    # the attack right after Q is the Q1 attack, see test_plugin_kit_overlap / DECISIONS D-007)
    cam_q_aa = simulate_generic_combo(
        champs["camille"], kits["camille"],
        [
            ComboStep(action=ComboActionType.Q),
            ComboStep(action=ComboActionType.WAIT, delay_seconds=1.6),
            ComboStep(action=ComboActionType.AA),
        ],
        items=db.get_items(["trinity_force"]), ranks=ranks, target=target,
    )
    assert cam_q_aa.breakdown_by_action["aa"].true > 0.0

    # Irelia: Q/W/E/AA reaches 4 stacks -> Ionian Fervor magic on-hit
    irelia_sim = simulate_generic_combo(
        champs["irelia"], kits["irelia"],
        parse_combo_string("Q, E, W, AA, AA"),
        items=db.get_items(["trinity_force"]), ranks=ranks, target=target,
    )
    assert irelia_sim.events[-1].magical_damage > 0.0

    # Jax: 3rd AA Grandmaster's Might deals bonus AP-scaled magic damage
    jax_3aa = simulate_generic_combo(
        champs["jax"], kits["jax"], [ComboStep(action=ComboActionType.AA)] * 3,
        items=db.get_items(["nashors_tooth", "riftmaker"]), ranks=ranks, target=target,
    )
    assert jax_3aa.events[2].magical_damage > jax_3aa.events[0].magical_damage

    # Gwen: Thousand Cuts AP max-HP magic + heal
    gwen_sim = simulate_generic_combo(
        champs["gwen"], kits["gwen"], [ComboStep(action=ComboActionType.AA)] * 3,
        items=db.get_items(["nashors_tooth", "rabadons_deathcap"]), ranks=ranks, target=target,
    )
    assert gwen_sim.totals.magical > 0.0
    assert gwen_sim.healing_done > 0.0

    # Ekko: 3 hits trigger Z-Drive Resonance magic burst
    ekko_sim = simulate_generic_combo(
        champs["ekko"], kits["ekko"],
        [ComboStep(action=ComboActionType.Q), ComboStep(action=ComboActionType.E_START), ComboStep(action=ComboActionType.AA)],
        items=db.get_items(["lich_bane", "rabadons_deathcap"]), ranks=ranks, target=target,
    )
    assert ekko_sim.events[2].magical_damage > ekko_sim.events[1].magical_damage

    # Miss Fortune: Love Tap empowers 1st AA more than 2nd consecutive AA
    mf_2aa = simulate_generic_combo(
        champs["miss_fortune"], kits["miss_fortune"], [ComboStep(action=ComboActionType.AA)] * 2,
        items=db.get_items(["youmuus_ghostblade"]), ranks=ranks, target=target,
    )
    assert mf_2aa.events[0].physical_damage > mf_2aa.events[1].physical_damage

    # Caitlyn: 6th AA Headshot spikes physical damage (scales with crit)
    cait_6aa = simulate_generic_combo(
        champs["caitlyn"], kits["caitlyn"], [ComboStep(action=ComboActionType.AA)] * 6,
        items=db.get_items(["infinity_edge", "rapid_firecannon"]), ranks=ranks, target=target,
    )
    assert cait_6aa.events[5].physical_damage > cait_6aa.events[0].physical_damage

    # Kog'Maw: W -> AA adds Bio-Arcane Barrage % max-HP magic damage
    kog_sim = simulate_generic_combo(
        champs["kog_maw"], kits["kog_maw"],
        [ComboStep(action=ComboActionType.W), ComboStep(action=ComboActionType.AA)],
        items=db.get_items(["nashors_tooth"]), ranks=ranks, target=target,
    )
    assert kog_sim.breakdown_by_action["aa"].magical > 0.0

    # Kha'Zix: Isolated Q boost + Unseen Threat magic damage on first AA
    kha_q = simulate_generic_combo(
        champs["khazix"], kits["khazix"],
        [ComboStep(action=ComboActionType.AA), ComboStep(action=ComboActionType.Q)],
        items=db.get_items(["duskblade_of_draktharr"]), ranks=ranks, target=target,
    )
    assert kha_q.breakdown_by_action["aa"].magical > 0.0
    assert kha_q.breakdown_by_action["q"].physical > 0.0


def test_expanded_practice_tool_benchmarks_all_pass() -> None:
    db = load_game_database()
    kits = load_all_kits()
    bench_df = run_practice_tool_benchmarks(db, kits)
    assert len(bench_df) >= 10
    drifts = bench_df[bench_df["Status"] != "PASS"]
    assert drifts.empty, f"Unexpected Practice Tool drifts: {drifts.to_dict(orient='records')}"


def test_champion_dependent_context_and_emergent_objective_divergence() -> None:
    db = load_game_database()
    kits = load_all_kits()
    all_items = list(db.items.values())

    # 1. Context probing distinguishes Yone (AS->Q CD + Crit) vs Hwei (AP + Pen + Haste, 0 AS value)
    yone_dps = optimize_champion_build(
        champion=db.get_champion("yone"),
        kit=kits["yone"],  # type: ignore[arg-type]
        item_catalog=all_items,
        steps=[],
        target=TargetProfile(max_hp=3000.0, armor=110.0, magic_resist=70.0),
        config=OptimizerConfig(
            objective=OptimizationObjective.DPS,
            fight_duration_seconds=5.0,
            num_core_items=4,
            beam_width=8,
            top_k=3,
        ),
    )
    hwei_dps = optimize_champion_build(
        champion=db.get_champion("hwei"),
        kit=kits["hwei"],  # type: ignore[arg-type]
        item_catalog=all_items,
        steps=[],
        target=TargetProfile(max_hp=2500.0, armor=70.0, magic_resist=70.0),
        config=OptimizerConfig(
            objective=OptimizationObjective.DPS,
            fight_duration_seconds=5.0,
            num_core_items=4,
            beam_width=8,
            top_k=3,
        ),
    )
    assert yone_dps.champion_context is not None
    assert hwei_dps.champion_context is not None
    assert yone_dps.champion_context.q_cd_scales_with_as is True
    assert yone_dps.champion_context.has_crit_conversion is True
    assert yone_dps.champion_context.attack_speed_sensitivity > 0.10
    assert hwei_dps.champion_context.ap_sensitivity > 0.50
    assert hwei_dps.champion_context.attack_speed_sensitivity == pytest.approx(0.0, abs=0.05)

    # 2. Same champion (Yone) discovers distinct optimal builds across objectives
    yone_lethality = optimize_champion_build(
        champion=db.get_champion("yone"),
        kit=kits["yone"],  # type: ignore[arg-type]
        item_catalog=all_items,
        steps=parse_combo_string("E, R, AA, Q, W, E2"),
        target=TargetProfile(max_hp=1900.0, armor=60.0, magic_resist=45.0),
        config=OptimizerConfig(
            objective=OptimizationObjective.LETHALITY_BURST,
            num_core_items=4,
            beam_width=8,
            top_k=3,
        ),
    )
    yone_bruiser = optimize_champion_build(
        champion=db.get_champion("yone"),
        kit=kits["yone"],  # type: ignore[arg-type]
        item_catalog=all_items,
        steps=[],
        target=TargetProfile(max_hp=3000.0, armor=120.0, magic_resist=80.0),
        config=OptimizerConfig(
            objective=OptimizationObjective.BALANCED_BRUISER,
            fight_duration_seconds=6.0,
            num_core_items=4,
            beam_width=8,
            top_k=3,
        ),
    )
    assert set(yone_lethality.recommendations[0].item_ids) != set(yone_bruiser.recommendations[0].item_ids)
    assert yone_bruiser.recommendations[0].average_ehp > yone_lethality.recommendations[0].average_ehp

    # 3. Kog'Maw (AP + W % max-HP magic vs 200 Armor/100 MR Tank) discovers hybrid AP/Pen/On-hit,
    # while Vayne on the exact same Tank discovers pure Attack Speed + Silver Bolts shred!
    tank_target = TargetProfile(max_hp=4200.0, armor=200.0, magic_resist=100.0, bonus_hp=1600.0)
    kog_tank = optimize_champion_build(
        champion=db.get_champion("kog_maw"),
        kit=kits["kog_maw"],  # type: ignore[arg-type]
        item_catalog=all_items,
        steps=[],
        target=tank_target,
        config=OptimizerConfig(
            objective=OptimizationObjective.ANTI_TANK,
            fight_duration_seconds=5.0,
            num_core_items=4,
            beam_width=8,
            top_k=3,
        ),
    )
    vayne_tank = optimize_champion_build(
        champion=db.get_champion("vayne"),
        kit=kits["vayne"],  # type: ignore[arg-type]
        item_catalog=all_items,
        steps=[],
        target=tank_target,
        config=OptimizerConfig(
            objective=OptimizationObjective.ANTI_TANK,
            fight_duration_seconds=5.0,
            num_core_items=4,
            beam_width=8,
            top_k=3,
        ),
    )
    assert kog_tank.champion_context is not None
    assert vayne_tank.champion_context is not None
    assert kog_tank.champion_context.attack_speed_sensitivity > 0.15
    assert kog_tank.champion_context.ap_sensitivity > 0.30
    assert kog_tank.recommendations[0].effective_ap > 200.0
    assert kog_tank.recommendations[0].simulation.target_killed is True
    assert vayne_tank.champion_context.attack_speed_sensitivity > 0.30
    assert vayne_tank.recommendations[0].total_attack_speed > 1.8
    assert vayne_tank.recommendations[0].simulation.totals.true > 600.0
    assert set(kog_tank.recommendations[0].item_ids) != set(vayne_tank.recommendations[0].item_ids)
