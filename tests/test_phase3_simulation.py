"""Phase 3 tests: Discrete event scheduling, DoT/passive ticks, mana regen wakeups, and timeline charts."""

from __future__ import annotations

import pytest

from wr_damage_lab.champions import GenericSkillRanks, TargetProfile
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.simulator import (
    CombatEventQueue,
    ComboActionType,
    ComboStep,
    EventKind,
    SimulationOptions,
    simulate_generic_combo,
    simulate_generic_timed_fight,
)
from wr_damage_lab.ui import action_breakdown_dataframe, simulation_timeline_dataframe


def test_combat_event_queue_ordering_priority_and_cancellation() -> None:
    q = CombatEventQueue()
    q.schedule(2.0, EventKind.AUTO_ATTACK, source_id="aa", description="AA")
    q.schedule(1.0, EventKind.DOT_TICK, source_id="burn", description="Burn 1")
    q.schedule(1.0, EventKind.BUFF_EXPIRE, source_id="buff", description="Expire")
    q.schedule(2.0, EventKind.DOT_TICK, source_id="burn", description="Burn 2")
    assert len(q) == 4
    assert q.peek_time() == pytest.approx(1.0)

    cancelled = q.cancel_source("burn")
    assert cancelled == 2
    assert len(q) == 2

    due_at_1 = q.pop_ready(1.0)
    assert [ev.kind for ev in due_at_1] == [EventKind.BUFF_EXPIRE]

    due_at_2 = q.pop_ready(2.5)
    assert [ev.kind for ev in due_at_2] == [EventKind.AUTO_ATTACK]
    assert q.empty()


def test_item_dot_ticks_and_champion_on_tick_fire_chronologically() -> None:
    db = load_game_database()
    kits = load_all_kits()
    target = TargetProfile(max_hp=3000.0, armor=80.0, magic_resist=60.0)
    ranks = GenericSkillRanks(q=4, w=4, e=4, r=3)

    # Tank burn aura (Sunfire Aegis) emits scheduled DOT_TICK events
    malphite_sim = simulate_generic_timed_fight(
        db.champions["malphite"],
        kits["malphite"],  # type: ignore[arg-type]
        fight_duration_seconds=5.0,
        items=db.get_items(["sunfire_aegis"]),
        ranks=ranks,
        target=target,
    )
    assert malphite_sim.dot_damage > 0.0
    assert ComboActionType.DOT_TICK.value in malphite_sim.breakdown_by_action
    dot_timestamps = [ev.timestamp for ev in malphite_sim.events if ev.action == ComboActionType.DOT_TICK]
    assert len(dot_timestamps) >= 3
    assert dot_timestamps == sorted(dot_timestamps)

    # Brand Blaze passive on_tick triggers chronological PASSIVE DoT ticks after abilities
    brand_sim = simulate_generic_combo(
        db.champions["brand"],
        kits["brand"],  # type: ignore[arg-type]
        [
            ComboStep(action=ComboActionType.Q),
            ComboStep(action=ComboActionType.WAIT, delay_seconds=3.2),
        ],
        items=db.get_items(["ludens_echo"]),
        ranks=ranks,
        target=target,
    )
    assert brand_sim.dot_damage > 0.0
    passive_ticks = [ev for ev in brand_sim.events if ev.action == ComboActionType.PASSIVE and "Tick" in ev.description]
    assert len(passive_ticks) == 3

    # Teemo Toxic Shot poison ticks via on_tick after AA + delay
    teemo_sim = simulate_generic_combo(
        db.champions["teemo"],
        kits["teemo"],  # type: ignore[arg-type]
        [
            ComboStep(action=ComboActionType.AA),
            ComboStep(action=ComboActionType.WAIT, delay_seconds=4.2),
        ],
        items=db.get_items(["nashors_tooth"]),
        ranks=ranks,
        target=target,
    )
    poison_ticks = [ev for ev in teemo_sim.events if ev.action == ComboActionType.PASSIVE and "Tick" in ev.description]
    assert len(poison_ticks) == 4


def test_mana_tracking_and_phase3_plotly_figures() -> None:
    pytest.importorskip("plotly")
    from wr_damage_lab.ui.charts import cumulative_damage_timeline_figure, damage_by_action_bar_figure

    db = load_game_database()
    kits = load_all_kits()
    target = TargetProfile(max_hp=3500.0, armor=70.0, magic_resist=70.0)
    ranks = GenericSkillRanks(q=4, w=4, e=4, r=3)

    sim = simulate_generic_timed_fight(
        db.champions["lux"],
        kits["lux"],  # type: ignore[arg-type]
        fight_duration_seconds=8.0,
        items=db.get_items(["boots_of_mana", "ludens_echo", "liandrys_torment"]),
        ranks=ranks,
        target=target,
        options=SimulationOptions(track_mana_budget=True),
    )
    assert sim.mana_spent > 0.0
    assert sim.mana_remaining >= 0.0

    timeline_df = simulation_timeline_dataframe(sim)
    action_df = action_breakdown_dataframe(sim)
    tl_fig = cumulative_damage_timeline_figure(timeline_df)
    bar_fig = damage_by_action_bar_figure(action_df)

    trace_names = {trace.name for trace in tl_fig.data}
    assert {"Cumulative Damage", "Hit Damage", "Target Remaining HP"}.issubset(trace_names)
    assert len(bar_fig.data) == 3
