"""Unit tests for Phase 4 (Champion #2): Hwei combo & timed fight simulator."""

import pytest

from wr_damage_lab.champions import HweiSkillRanks, TargetProfile
from wr_damage_lab.cli import main as cli_main
from wr_damage_lab.data_loader import load_game_database, load_hwei_kit
from wr_damage_lab.simulator import (
    ComboActionType,
    SimulationOptions,
    parse_combo_string,
    simulate_hwei_combo,
    simulate_timed_hwei_fight,
)


def test_hwei_signature_passive_triggers_only_on_distinct_spell_slots() -> None:
    db = load_game_database()
    kit = load_hwei_kit()
    hwei = db.get_champion("hwei")
    target = TargetProfile(max_hp=3000.0, armor=50.0, magic_resist=0.0)

    same_slot = simulate_hwei_combo(
        hwei,
        kit,
        parse_combo_string("QQ, QW"),
        level=15,
        target=target,
    )
    assert same_slot.totals.count == 2
    assert ComboActionType.PASSIVE.value not in same_slot.breakdown_by_action

    distinct_slots = simulate_hwei_combo(
        hwei,
        kit,
        parse_combo_string("EQ, QQ"),
        level=15,
        target=target,
    )
    assert distinct_slots.breakdown_by_action["passive"].count == 1
    assert distinct_slots.breakdown_by_action["passive"].total == pytest.approx(285.0)


def test_hwei_we_charges_and_mage_item_procs() -> None:
    db = load_game_database()
    kit = load_hwei_kit()
    hwei = db.get_champion("hwei")
    target = TargetProfile(max_hp=4000.0, armor=50.0, magic_resist=50.0)

    base_res = simulate_hwei_combo(
        hwei,
        kit,
        parse_combo_string("EE, QQ, R, AA"),
        level=15,
        items=db.get_items(["boots_of_mana"]),
        target=target,
    )
    buffed_res = simulate_hwei_combo(
        hwei,
        kit,
        parse_combo_string("WE, EE, QQ, R, AA"),
        level=15,
        items=db.get_items(["boots_of_mana", "ludens_echo", "liandrys_torment", "horizon_focus", "malignance"]),
        runes=db.get_runes(["electrocute", "scorch"]),
        target=target,
    )

    assert buffed_res.totals.magical > base_res.totals.magical
    assert buffed_res.breakdown_by_action["passive"].count == 1


def test_hwei_timed_fight_haste_increases_casts_and_cli_runs() -> None:
    db = load_game_database()
    kit = load_hwei_kit()
    hwei = db.get_champion("hwei")
    target = TargetProfile(max_hp=4000.0, armor=60.0, magic_resist=60.0)

    low_haste = simulate_timed_hwei_fight(
        hwei,
        kit,
        fight_duration_seconds=8.0,
        items=db.get_items(["rabadons_deathcap"]),
        ranks=HweiSkillRanks(),
        target=target,
        options=SimulationOptions(),
    )
    high_haste = simulate_timed_hwei_fight(
        hwei,
        kit,
        fight_duration_seconds=8.0,
        items=db.get_items(["rabadons_deathcap", "cosmic_drive", "seraphs_embrace", "horizon_focus"]),
        ranks=HweiSkillRanks(),
        target=target,
        options=SimulationOptions(),
    )

    assert high_haste.totals.count >= low_haste.totals.count
    assert high_haste.totals.total > low_haste.totals.total

    exit_code = cli_main(["--champion", "hwei", "--combo", "WE, EE, QQ, R, QW"])
    assert exit_code == 0
