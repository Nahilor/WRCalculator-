"""Phase 2 tests: Sustain/mitigation math, multiplicative tenacity, MS soft caps, and mechanic plugin wiring."""

from __future__ import annotations

import pytest

from wr_damage_lab.champions import GenericSkillRanks, TargetProfile
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.engine import (
    calculate_heal_amount,
    calculate_shield_amount,
    calculate_vamp_healing,
    combine_tenacity,
    effective_move_speed,
)
from wr_damage_lab.models import StatBlock, aggregate_champion_stats
from wr_damage_lab.simulator import (
    ComboActionType,
    ComboStep,
    SimulationOptions,
    simulate_generic_combo,
)


def test_heal_and_shield_formulas_with_amplification_and_reduction() -> None:
    assert calculate_heal_amount(200.0, heal_power=0.25, grievous_wounds=0.0) == pytest.approx(250.0)
    assert calculate_heal_amount(200.0, heal_power=0.25, grievous_wounds=0.60) == pytest.approx(100.0)
    assert calculate_shield_amount(400.0, shield_power=0.20, anti_shield_reduction=0.0) == pytest.approx(480.0)
    assert calculate_shield_amount(400.0, shield_power=0.20, anti_shield_reduction=0.50) == pytest.approx(240.0)

    with pytest.raises(ValueError):
        calculate_heal_amount(-10.0)
    with pytest.raises(ValueError):
        calculate_shield_amount(100.0, anti_shield_reduction=1.2)


def test_vamp_healing_respects_basic_attack_aoe_and_grievous_wounds() -> None:
    aa_heal = calculate_vamp_healing(
        physical_damage=500.0,
        magical_damage=100.0,
        lifesteal=0.10,
        omnivamp=0.08,
        heal_power=0.10,
        grievous_wounds=0.0,
        is_basic_attack=True,
    )
    # (500*0.10 + 600*0.08) * 1.10 = (50 + 48) * 1.10 = 107.8
    assert aa_heal == pytest.approx(107.8)

    aoe_spell_heal = calculate_vamp_healing(
        physical_damage=500.0,
        magical_damage=100.0,
        lifesteal=0.10,
        omnivamp=0.08,
        grievous_wounds=0.50,
        is_basic_attack=False,
        aoe_effectiveness=0.33,
    )
    # Lifesteal ignored on spell; omnivamp = 600 * 0.08 * 0.33 = 15.84 -> * (1 - 0.50) = 7.92
    assert aoe_spell_heal == pytest.approx(7.92)


def test_tenacity_multiplicative_stacking_and_stat_block_combine() -> None:
    assert combine_tenacity([]) == 0.0
    assert combine_tenacity([0.35, 0.25]) == pytest.approx(1.0 - (0.65 * 0.75))

    combined = StatBlock.combine([StatBlock(tenacity=0.35), StatBlock(tenacity=0.25)])
    assert combined.tenacity == pytest.approx(0.5125)
    assert combined.tenacity < 0.60


def test_effective_move_speed_soft_caps_and_aggregation() -> None:
    assert effective_move_speed(400.0) == pytest.approx(400.0)
    assert effective_move_speed(450.0) == pytest.approx(415.0 + 35.0 * 0.80)
    assert effective_move_speed(530.0) == pytest.approx(475.0 + 40.0 * 0.50)

    db = load_game_database()
    champ = db.champions["yone"]
    boots_item = next(i for i in db.items.values() if i.is_boots)
    pd_item = db.items["phantom_dancer"]
    agg = aggregate_champion_stats(champ, level=15, items=[boots_item, pd_item], runes=[])
    assert agg.move_speed > 415.0
    assert agg.effective_move_speed_capped == pytest.approx(effective_move_speed(agg.move_speed))
    assert agg.effective_move_speed_capped < agg.move_speed


def test_mechanic_plugins_drive_vayne_darius_jhin_kaisa_varus_draven_katarina_kayle() -> None:
    db = load_game_database()
    kits = load_all_kits()
    champs = db.champions
    items_by_id = db.items
    target = TargetProfile(max_hp=2500.0, armor=80.0, magic_resist=80.0)
    ranks = GenericSkillRanks(q=4, w=4, e=4, r=3)

    # Vayne: 3rd AA triggers Silver Bolts true damage
    vayne_3aa = simulate_generic_combo(
        champs["vayne"],
        kits["vayne"],
        [ComboStep(action=ComboActionType.AA)] * 3,
        level=15,
        items=[],
        runes=[],
        ranks=ranks,
        target=target,
    )
    assert vayne_3aa.totals.true > 0.0

    # Darius: 5 attacks build Hemorrhage & Noxian Might -> higher R true damage
    darius_cold_r = simulate_generic_combo(
        champs["darius"],
        kits["darius"],
        [ComboStep(action=ComboActionType.R)],
        level=15,
        items=[],
        runes=[],
        ranks=ranks,
        target=target,
    )
    darius_stacked_r = simulate_generic_combo(
        champs["darius"],
        kits["darius"],
        [*([ComboStep(action=ComboActionType.AA)] * 5), ComboStep(action=ComboActionType.R)],
        level=15,
        items=[],
        runes=[],
        ranks=ranks,
        target=target,
    )
    assert darius_stacked_r.breakdown_by_action["r"].true > darius_cold_r.breakdown_by_action["r"].true

    # Jhin: 4th shot guarantees crit + adds missing-HP physical damage
    injured_target = TargetProfile(max_hp=2500.0, current_hp=1200.0, armor=60.0, magic_resist=60.0)
    jhin_4aa = simulate_generic_combo(
        champs["jhin"],
        kits["jhin"],
        [ComboStep(action=ComboActionType.AA)] * 4,
        level=15,
        items=[],
        runes=[],
        ranks=ranks,
        target=injured_target,
    )
    assert len(jhin_4aa.events) == 4
    assert jhin_4aa.events[3].physical_damage > jhin_4aa.events[0].physical_damage

    # Kai'Sa: 5 plasma stacks detonate for missing-HP magic damage
    kaisa_5aa = simulate_generic_combo(
        champs["kaisa"],
        kits["kaisa"],
        [ComboStep(action=ComboActionType.AA)] * 5,
        level=15,
        items=[items_by_id["nashors_tooth"]],
        runes=[],
        ranks=ranks,
        target=injured_target,
    )
    assert kaisa_5aa.events[4].magical_damage > kaisa_5aa.events[0].magical_damage

    # Varus: AA applies blight detonated by Q
    varus_q_cold = simulate_generic_combo(
        champs["varus"],
        kits["varus"],
        [ComboStep(action=ComboActionType.Q)],
        level=15,
        items=[],
        runes=[],
        ranks=ranks,
        target=target,
    )
    varus_aa3_q = simulate_generic_combo(
        champs["varus"],
        kits["varus"],
        [*([ComboStep(action=ComboActionType.AA)] * 3), ComboStep(action=ComboActionType.Q)],
        level=15,
        items=[],
        runes=[],
        ranks=ranks,
        target=target,
    )
    assert varus_aa3_q.breakdown_by_action["q"].magical > varus_q_cold.breakdown_by_action["q"].magical

    # Draven: Q Spinning Axe empowers basic attacks
    draven_aa = simulate_generic_combo(
        champs["draven"],
        kits["draven"],
        [ComboStep(action=ComboActionType.AA)],
        level=15,
        items=[items_by_id["bloodthirster"]],
        runes=[],
        ranks=ranks,
        target=target,
    )
    draven_q_aa = simulate_generic_combo(
        champs["draven"],
        kits["draven"],
        [ComboStep(action=ComboActionType.Q), ComboStep(action=ComboActionType.AA)],
        level=15,
        items=[items_by_id["bloodthirster"]],
        runes=[],
        ranks=ranks,
        target=target,
    )
    assert draven_q_aa.breakdown_by_action["aa"].physical > draven_aa.breakdown_by_action["aa"].physical

    # Katarina: Q -> E triggers dagger magic pickup
    kata_e_only = simulate_generic_combo(
        champs["katarina"],
        kits["katarina"],
        [ComboStep(action=ComboActionType.E_START)],
        level=15,
        items=[items_by_id["rabadons_deathcap"]],
        runes=[],
        ranks=ranks,
        target=target,
    )
    kata_q_e = simulate_generic_combo(
        champs["katarina"],
        kits["katarina"],
        [ComboStep(action=ComboActionType.Q), ComboStep(action=ComboActionType.E_START)],
        level=15,
        items=[items_by_id["rabadons_deathcap"]],
        runes=[],
        ranks=ranks,
        target=target,
    )
    assert kata_q_e.breakdown_by_action["e_start"].magical > kata_e_only.breakdown_by_action["e_start"].magical

    # Kayle: 3+ attacks trigger Starfire wave magic damage
    kayle_5aa = simulate_generic_combo(
        champs["kayle"],
        kits["kayle"],
        [ComboStep(action=ComboActionType.AA)] * 5,
        level=15,
        items=[items_by_id["nashors_tooth"]],
        runes=[],
        ranks=ranks,
        target=target,
    )
    assert kayle_5aa.events[2].magical_damage > kayle_5aa.events[0].magical_damage


def test_simulation_healing_done_and_grievous_wounds_integration() -> None:
    db = load_game_database()
    kits = load_all_kits()
    champs = db.champions
    items_by_id = db.items
    bt = items_by_id["bloodthirster"]
    steps = [ComboStep(action=ComboActionType.AA)] * 4

    sim_clean = simulate_generic_combo(
        champs["draven"],
        kits["draven"],
        steps,
        level=15,
        items=[bt],
        runes=[],
        ranks=GenericSkillRanks(q=4, w=4, e=4, r=3),
        target=TargetProfile(max_hp=3000.0, armor=80.0, magic_resist=60.0, grievous_wounds=0.0),
        options=SimulationOptions(),
    )
    sim_gw = simulate_generic_combo(
        champs["draven"],
        kits["draven"],
        steps,
        level=15,
        items=[bt],
        runes=[],
        ranks=GenericSkillRanks(q=4, w=4, e=4, r=3),
        target=TargetProfile(max_hp=3000.0, armor=80.0, magic_resist=60.0, grievous_wounds=0.60),
        options=SimulationOptions(),
    )
    assert sim_clean.healing_done > 0.0
    assert sim_gw.healing_done == pytest.approx(sim_clean.healing_done * 0.40, rel=0.02)
