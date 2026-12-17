"""Unit tests for Phase 4 chronological Yone combo simulator and CLI."""

import pytest

from wr_damage_lab.champions import TargetProfile, YoneSkillRanks
from wr_damage_lab.cli import main as cli_main
from wr_damage_lab.data_loader import load_game_database, load_yone_kit
from wr_damage_lab.engine import CritMode
from wr_damage_lab.simulator import (
    ComboActionType,
    SimulationOptions,
    parse_combo_string,
    simulate_timed_yone_fight,
    simulate_yone_combo,
)


def test_parse_combo_string_aliases_and_wait() -> None:
    steps = parse_combo_string("E, AA, Q, wait:1.5, W, R, E2")
    assert [s.action for s in steps] == [
        ComboActionType.E_START,
        ComboActionType.AA,
        ComboActionType.Q,
        ComboActionType.WAIT,
        ComboActionType.W,
        ComboActionType.R,
        ComboActionType.E_RECAST,
    ]
    assert steps[3].delay_seconds == pytest.approx(1.5)


def test_aa_alternation_and_e_echo_chronological_simulation() -> None:
    db = load_game_database()
    kit = load_yone_kit()
    yone = db.get_champion("yone")

    # No items/runes -> deterministic non-crit 1st AA (100% phys), 2nd AA (50/50 split), then E recast
    steps = parse_combo_string("E, AA, AA, E2")
    res = simulate_yone_combo(
        champion=yone,
        kit=kit,
        steps=steps,
        level=15,
        ranks=YoneSkillRanks(e=4),
        target=TargetProfile(max_hp=5000.0, armor=100.0, magic_resist=100.0),
        options=SimulationOptions(crit_mode=CritMode.NONE, dynamic_stacking=False),
    )

    assert [e.action for e in res.events] == [
        ComboActionType.E_START,
        ComboActionType.AA,
        ComboActionType.AA,
        ComboActionType.E_RECAST,
    ]

    aa1 = res.events[1]
    aa2 = res.events[2]
    e_det = res.events[3]

    # Level 15 AD = 110; against 100 armor/MR -> 55 per AA
    assert aa1.physical_damage == pytest.approx(55.0)
    assert aa1.magical_damage == pytest.approx(0.0)
    assert aa2.physical_damage == pytest.approx(27.5)
    assert aa2.magical_damage == pytest.approx(27.5)

    # E rank 4 repeats 35% of 110 post-mitigation damage as True Damage = 38.5
    assert e_det.true_damage == pytest.approx(110.0 * 0.35)
    assert res.totals.true == pytest.approx(38.5)
    assert res.totals.total == pytest.approx(110.0 + 38.5)
    assert res.events[1].timestamp < res.events[2].timestamp < res.events[3].timestamp


def test_botrk_and_coup_de_grace_react_to_sequential_hp_drop() -> None:
    db = load_game_database()
    kit = load_yone_kit()
    yone = db.get_champion("yone")
    items = db.get_items(["blade_of_the_ruined_king"])
    runes = db.get_runes(["coup_de_grace"])

    # Target starts at 1000 HP, drops each AA -> BotRK current HP proc must decrease each hit
    steps = parse_combo_string("AA, AA, AA")
    res = simulate_yone_combo(
        champion=yone,
        kit=kit,
        steps=steps,
        level=15,
        items=items,
        runes=runes,
        target=TargetProfile(max_hp=1000.0, armor=0.0, magic_resist=0.0),
        options=SimulationOptions(crit_mode=CritMode.NONE, dynamic_stacking=False),
    )

    # Hit 1 at 1000 HP (100%): 150 AD + 90 BotRK = 240 -> target drops to 760
    assert res.events[0].total_damage == pytest.approx(240.0)
    assert res.events[0].target_hp_after == pytest.approx(760.0)
    # Hit 2 at 760 HP (76%): 150 AD + 0.09*760 (68.4) = 218.4 -> target drops to 541.6
    assert res.events[1].total_damage == pytest.approx(218.4)
    assert res.events[1].target_hp_after == pytest.approx(541.6)
    # Hit 3 at 541.6 HP (54.16%, still >=40%): 150 + 0.09*541.6 = 198.744
    assert res.events[2].total_damage == pytest.approx(198.744)

    # If target starts at 35% HP (< 40%), Coup de Grace (+8%) amplifies damage
    low_hp_res = simulate_yone_combo(
        champion=yone,
        kit=kit,
        steps=parse_combo_string("AA"),
        level=15,
        items=items,
        runes=runes,
        target=TargetProfile(max_hp=1000.0, current_hp=350.0, armor=0.0, magic_resist=0.0),
        options=SimulationOptions(crit_mode=CritMode.NONE, dynamic_stacking=False),
    )
    # (150 + 0.09*350) * 1.08 = 181.5 * 1.08 = 196.02
    assert low_hp_res.events[0].total_damage == pytest.approx(196.02)


def test_e_auto_snaps_after_5_seconds() -> None:
    db = load_game_database()
    kit = load_yone_kit()
    yone = db.get_champion("yone")

    steps = parse_combo_string("E, AA, wait:6.0, AA")
    res = simulate_yone_combo(
        champion=yone,
        kit=kit,
        steps=steps,
        level=15,
        ranks=YoneSkillRanks(e=4),
        target=TargetProfile(max_hp=3000.0, armor=0.0, magic_resist=0.0),
        options=SimulationOptions(crit_mode=CritMode.NONE, dynamic_stacking=False),
    )

    # E_START -> AA1 (stored) -> auto snap at t=5.0s -> AA2 (outside E)
    assert [e.action for e in res.events] == [
        ComboActionType.E_START,
        ComboActionType.AA,
        ComboActionType.E_RECAST,
        ComboActionType.AA,
    ]
    assert res.events[2].timestamp == pytest.approx(5.0)
    assert res.events[2].true_damage == pytest.approx(110.0 * 0.35)


def test_dynamic_stacking_increases_damage_over_combo() -> None:
    db = load_game_database()
    kit = load_yone_kit()
    yone = db.get_champion("yone")
    items = db.get_items(["black_cleaver"])
    runes = db.get_runes(["conqueror"])

    steps = parse_combo_string("AA, AA, AA")
    res = simulate_yone_combo(
        champion=yone,
        kit=kit,
        steps=steps,
        level=15,
        items=items,
        runes=runes,
        target=TargetProfile(max_hp=4000.0, armor=100.0, magic_resist=100.0),
        options=SimulationOptions(crit_mode=CritMode.NONE, dynamic_stacking=True),
    )

    # Hit 3 has 2 Conqueror stacks (+12 AD) and 2 Cleaver stacks (12% armor shred)
    assert res.events[2].total_damage > res.events[0].total_damage


def test_new_items_and_runes_cut_down_eclipse_and_steraks() -> None:
    db = load_game_database()
    kit = load_yone_kit()
    yone = db.get_champion("yone")

    # Sterak's Gage converts 50% base AD (55 at lvl 15); Cut Down +8% above 60% HP; Eclipse triggers on 2nd hit
    items = db.get_items(["steraks_gage", "eclipse"])
    runes = db.get_runes(["cut_down"])
    res = simulate_yone_combo(
        champion=yone,
        kit=kit,
        steps=parse_combo_string("AA, Q"),
        level=15,
        items=items,
        runes=runes,
        target=TargetProfile(max_hp=5000.0, armor=0.0, magic_resist=0.0),
        options=SimulationOptions(crit_mode=CritMode.NONE, dynamic_stacking=True),
    )

    # Base AD 110 + Eclipse 60 + Sterak's 55 = 225 AD.
    # AA1 (>60% HP): 225 * 1.08 = 243.0
    assert res.events[0].total_damage == pytest.approx(243.0)
    # Q (rank 4: 90 + 225 = 315) * 1.08 = 340.2, plus Eclipse 7% of 5000 (350) * 1.08 = 378.0 -> 718.2
    assert res.events[1].total_damage == pytest.approx(340.2 + 378.0)


def test_timed_fight_attack_speed_and_navori_increase_hit_count() -> None:
    db = load_game_database()
    kit = load_yone_kit()
    yone = db.get_champion("yone")
    target = TargetProfile(max_hp=5000.0, armor=100.0, magic_resist=60.0)

    slow_build = db.get_items(["boots_of_dynamism", "youmuus_ghostblade", "duskblade_of_draktharr"])
    fast_build = db.get_items(["gunmetal_greaves", "phantom_dancer", "navori_quickblades"])

    slow_res = simulate_timed_yone_fight(
        yone,
        kit,
        fight_duration_seconds=6.0,
        items=slow_build,
        target=target,
    )
    fast_res = simulate_timed_yone_fight(
        yone,
        kit,
        fight_duration_seconds=6.0,
        items=fast_build,
        target=target,
    )

    slow_hits = slow_res.breakdown_by_action["aa"].count + slow_res.breakdown_by_action["q"].count
    fast_hits = fast_res.breakdown_by_action["aa"].count + fast_res.breakdown_by_action["q"].count
    assert fast_hits > slow_hits
    assert fast_res.breakdown_by_action["q"].count >= slow_res.breakdown_by_action["q"].count


def test_spellblade_shojin_fiendhunter_and_rune_procs() -> None:
    db = load_game_database()
    kit = load_yone_kit()
    yone = db.get_champion("yone")
    target = TargetProfile(max_hp=4000.0, armor=0.0, magic_resist=0.0)

    # Trinity Force (130% base AD Spellblade) + Fiendhunter Bolts (+17.5% true dmg after R) + Shojin
    items = db.get_items(["trinity_force", "fiendhunter_bolts", "spear_of_shojin"])
    runes = db.get_runes(["cheap_shot", "sudden_impact", "eyeball_collector"])
    res = simulate_yone_combo(
        yone,
        kit,
        parse_combo_string("R, AA, Q, AA"),
        level=15,
        items=items,
        runes=runes,
        target=target,
        options=SimulationOptions(crit_mode=CritMode.NONE),
    )

    # R + Sudden Impact + Cheap Shot produces True Damage, and post-R AAs get Fiendhunter +17.5% True Damage
    assert res.totals.true > 0.0
    # Trinity Force Spellblade adds 130% * 110 = 143 raw physical on AA1 after R
    assert res.events[1].physical_damage > (110.0 + 36.0 + 40.0 + 20.0 + 143.0)


def test_cli_runs_cleanly(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = cli_main(["--combo", "E, AA, Q, W, R, E2", "--crit-mode", "expected"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Wild Rift Damage Lab: YONE" in captured.out
    assert "Chronological Timeline:" in captured.out


def test_prestacked_yun_tal_and_manamune_scale_correctly() -> None:
    db = load_game_database()
    kit = load_yone_kit()
    yone = db.get_champion("yone")
    target = TargetProfile(max_hp=3000.0, armor=50.0, magic_resist=30.0)
    items = db.get_items(["yun_tal_wildarrows", "manamune"])

    stacked = simulate_yone_combo(
        yone,
        kit,
        parse_combo_string("AA, Q, AA"),
        level=15,
        items=items,
        target=target,
        options=SimulationOptions(crit_mode=CritMode.EXPECTED, assume_stacked_items=True),
    )
    unstacked = simulate_yone_combo(
        yone,
        kit,
        parse_combo_string("AA, Q, AA"),
        level=15,
        items=items,
        target=target,
        options=SimulationOptions(crit_mode=CritMode.EXPECTED, assume_stacked_items=False),
    )

    assert stacked.totals.total > unstacked.totals.total


def test_timed_fight_aa_cadence_and_energized_rate() -> None:
    db = load_game_database()
    kit = load_yone_kit()
    yone = db.get_champion("yone")
    target = TargetProfile(max_hp=6000.0, armor=50.0, magic_resist=30.0)
    items = db.get_items(["statikk_shiv", "berserkers_greaves"])

    timed = simulate_timed_yone_fight(
        yone,
        kit,
        fight_duration_seconds=5.0,
        level=15,
        items=items,
        target=target,
        options=SimulationOptions(crit_mode=CritMode.NONE),
    )
    aa_timestamps = [e.timestamp for e in timed.events if e.action == ComboActionType.AA]
    assert len(aa_timestamps) >= 3
    for idx in range(1, len(aa_timestamps)):
        # Wait between any two consecutive AAs must be >= 1 / AS_cap (0.33s)
        assert aa_timestamps[idx] - aa_timestamps[idx - 1] >= 0.33

