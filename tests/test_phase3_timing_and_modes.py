"""Phase 3 tests: Attack windup/recovery/projectile timing & Theoretical vs. Realistic combat modes."""

from __future__ import annotations

import pytest

from wr_damage_lab.champions import (
    HweiSkillRanks,
    TargetProfile,
    YoneSkillRanks,
)
from wr_damage_lab.data_loader import (
    load_all_kits,
    load_game_database,
    load_hwei_kit,
    load_yone_kit,
)
from wr_damage_lab.engine import CritMode
from wr_damage_lab.models import AttackRangeType, VerificationStatus
from wr_damage_lab.simulator import (
    CombatMode,
    ComboActionType,
    ComboStep,
    RealisticModeProfile,
    SimulationOptions,
    compute_attack_timing,
    parse_combo_string,
    run_monte_carlo_simulation,
    simulate_generic_combo,
    simulate_generic_timed_fight,
    simulate_hwei_combo,
    simulate_timed_hwei_fight,
    simulate_timed_yone_fight,
    simulate_yone_combo,
)


def test_attack_windup_recovery_and_projectile_impact_events() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    target = TargetProfile(max_hp=3000.0, armor=80.0, magic_resist=60.0)

    # Timing formula decomposition
    melee_atk = compute_attack_timing(1.25, range_type=AttackRangeType.MELEE)
    ranged_atk = compute_attack_timing(1.25, range_type=AttackRangeType.RANGED)
    assert melee_atk.period == pytest.approx(0.8)
    assert melee_atk.windup + melee_atk.recovery == pytest.approx(melee_atk.period)
    assert melee_atk.projectile_travel == 0.0
    assert ranged_atk.projectile_travel > 0.0
    assert ranged_atk.impact_offset > melee_atk.impact_offset

    # Ranged AA hits strictly at windup + projectile_travel; next AA still obeys full period
    jinx = db.get_champion("jinx")
    jinx_res = simulate_generic_combo(
        jinx,
        kits["jinx"],  # type: ignore[arg-type]
        [ComboStep(action=ComboActionType.AA), ComboStep(action=ComboActionType.AA)],
        target=target,
        options=SimulationOptions(model_windup_and_projectile=True),
    )
    assert len(jinx_res.events) == 2
    t0 = jinx_res.events[0].timestamp
    t1 = jinx_res.events[1].timestamp
    assert t0 > 0.15
    assert t1 - t0 > 0.30

    # High-AS ranged build launches AAs faster than projectile flight, resolving PROJECTILE_IMPACT via queue
    fast_jinx = simulate_generic_combo(
        jinx,
        kits["jinx"],  # type: ignore[arg-type]
        [ComboStep(action=ComboActionType.AA) for _ in range(4)],
        items=db.get_items(["runaans_hurricane", "phantom_dancer", "nashors_tooth", "berserkers_greaves"]),
        target=target,
        options=SimulationOptions(model_windup_and_projectile=True),
    )
    assert len(fast_jinx.events) == 4
    assert [ev.timestamp for ev in fast_jinx.events] == sorted(ev.timestamp for ev in fast_jinx.events)

    # Ranged spell projectile (Lux Q) lands later than its 0.25s cast lock via CombatEventQueue
    lux = db.get_champion("lux")
    lux_cast_only = simulate_generic_combo(
        lux,
        kits["lux"],  # type: ignore[arg-type]
        [ComboStep(action=ComboActionType.Q)],
        target=target,
        options=SimulationOptions(model_windup_and_projectile=False),
    )
    lux_with_proj = simulate_generic_combo(
        lux,
        kits["lux"],  # type: ignore[arg-type]
        [ComboStep(action=ComboActionType.Q)],
        target=target,
        options=SimulationOptions(model_windup_and_projectile=True),
    )
    assert lux_cast_only.events[0].timestamp == pytest.approx(0.0)
    assert lux_with_proj.events[0].timestamp > 0.50
    assert lux_with_proj.totals.total == pytest.approx(lux_cast_only.totals.total)


def test_theoretical_vs_realistic_mode_across_all_three_executors() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    target = TargetProfile(max_hp=3200.0, armor=100.0, magic_resist=70.0)

    realistic_prof = RealisticModeProfile(
        skillshot_hit_probability=0.70,
        kiting_downtime_ratio=0.15,
        cc_disruption_seconds=0.80,
        cc_trigger_time=1.20,
        melee_gapclose_delay=0.20,
    )
    theo_opts = SimulationOptions(combat_mode=CombatMode.THEORETICAL, crit_mode=CritMode.EXPECTED)
    real_opts = SimulationOptions(
        combat_mode=CombatMode.REALISTIC,
        realistic_profile=realistic_prof,
        crit_mode=CritMode.EXPECTED,
    )

    # 1. Generic executor (Lux skillshots + AA)
    lux_theo = simulate_generic_timed_fight(
        db.get_champion("lux"),
        kits["lux"],  # type: ignore[arg-type]
        6.0,
        items=db.get_items(["ludens_echo", "rabadons_deathcap"]),
        target=target,
        options=theo_opts,
    )
    lux_real = simulate_generic_timed_fight(
        db.get_champion("lux"),
        kits["lux"],  # type: ignore[arg-type]
        6.0,
        items=db.get_items(["ludens_echo", "rabadons_deathcap"]),
        target=target,
        options=real_opts,
    )
    assert lux_theo.combat_mode == "theoretical"
    assert lux_real.combat_mode == "realistic"
    assert lux_real.totals.total < lux_theo.totals.total * 0.80
    assert lux_real.dps < lux_theo.dps
    assert lux_real.downtime_seconds > 0.5
    assert lux_real.verification is not None
    mode_comp_theo = next(c for c in lux_theo.verification.components if c.component == "Combat mode assumptions")
    mode_comp_real = next(c for c in lux_real.verification.components if c.component == "Combat mode assumptions")
    assert mode_comp_theo.status == VerificationStatus.VERIFIED
    assert mode_comp_real.status == VerificationStatus.ESTIMATED

    # 2. Yone executor
    yone = db.get_champion("yone")
    yone_kit = load_yone_kit()
    yone_theo = simulate_timed_yone_fight(
        yone, yone_kit, fight_duration_seconds=5.0, items=db.get_items(["infinity_edge"]), target=target, options=theo_opts
    )
    yone_real = simulate_timed_yone_fight(
        yone, yone_kit, fight_duration_seconds=5.0, items=db.get_items(["infinity_edge"]), target=target, options=real_opts
    )
    assert yone_real.totals.total < yone_theo.totals.total
    assert yone_real.downtime_seconds >= 0.80

    # 3. Hwei executor
    hwei = db.get_champion("hwei")
    hwei_kit = load_hwei_kit()
    hwei_theo = simulate_timed_hwei_fight(
        hwei, hwei_kit, fight_duration_seconds=6.0, items=db.get_items(["ludens_echo"]), target=target, options=theo_opts
    )
    hwei_real = simulate_timed_hwei_fight(
        hwei, hwei_kit, fight_duration_seconds=6.0, items=db.get_items(["ludens_echo"]), target=target, options=real_opts
    )
    assert hwei_real.totals.total < hwei_theo.totals.total
    assert hwei_real.downtime_seconds > 0.5


def test_realistic_escape_window_sampled_misses_and_monte_carlo_variance() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    target = TargetProfile(max_hp=4000.0, armor=80.0, magic_resist=60.0)

    # Target escape cutoff stops timed simulation early
    escape_opts = SimulationOptions(
        combat_mode=CombatMode.REALISTIC,
        realistic_profile=RealisticModeProfile(
            skillshot_hit_probability=0.90,
            kiting_downtime_ratio=0.05,
            cc_disruption_seconds=0.0,
            target_escape_after_seconds=2.0,
        ),
    )
    escaped_sim = simulate_generic_timed_fight(
        db.get_champion("jinx"),
        kits["jinx"],  # type: ignore[arg-type]
        8.0,
        target=target,
        options=escape_opts,
    )
    assert escaped_sim.events[-1].timestamp <= 2.5

    # Sampled misses with 0% hit rate cleanly count missed_actions on skillshots while executing AA steps
    zero_acc_opts = SimulationOptions(
        combat_mode=CombatMode.REALISTIC,
        realistic_profile=RealisticModeProfile(
            skillshot_hit_probability=0.0,
            kiting_downtime_ratio=0.0,
            cc_disruption_seconds=0.0,
            sample_skillshots=True,
            rng_seed=11,
        ),
    )
    yone_miss = simulate_yone_combo(
        db.get_champion("yone"),
        load_yone_kit(),
        parse_combo_string("Q, R, AA"),
        ranks=YoneSkillRanks(q=4, r=3),
        target=target,
        options=zero_acc_opts,
    )
    assert yone_miss.missed_actions == 2
    assert len(yone_miss.events) == 1
    assert yone_miss.events[0].action == ComboActionType.AA

    hwei_miss = simulate_hwei_combo(
        db.get_champion("hwei"),
        load_hwei_kit(),
        [ComboStep(action=ComboActionType.QQ), ComboStep(action=ComboActionType.EQ)],
        ranks=HweiSkillRanks(q=4, e=4),
        target=target,
        options=zero_acc_opts,
    )
    assert hwei_miss.missed_actions == 2
    assert hwei_miss.totals.total == 0.0

    # Realistic Monte Carlo captures skillshot hit variance even with 0% crit (mage spells)
    mc_a = run_monte_carlo_simulation(
        db.get_champion("lux"),
        kits["lux"],  # type: ignore[arg-type]
        [],
        trials=60,
        seed=77,
        items=db.get_items(["ludens_echo", "rabadons_deathcap"]),
        target=target,
        options=SimulationOptions(
            combat_mode=CombatMode.REALISTIC,
            realistic_profile=RealisticModeProfile(
                skillshot_hit_probability=0.65,
                kiting_downtime_ratio=0.10,
                cc_disruption_seconds=0.50,
            ),
        ),
        fight_duration_seconds=5.0,
    )
    mc_b = run_monte_carlo_simulation(
        db.get_champion("lux"),
        kits["lux"],  # type: ignore[arg-type]
        [],
        trials=60,
        seed=77,
        items=db.get_items(["ludens_echo", "rabadons_deathcap"]),
        target=target,
        options=SimulationOptions(
            combat_mode=CombatMode.REALISTIC,
            realistic_profile=RealisticModeProfile(
                skillshot_hit_probability=0.65,
                kiting_downtime_ratio=0.10,
                cc_disruption_seconds=0.50,
            ),
        ),
        fight_duration_seconds=5.0,
    )
    assert mc_a.combat_mode == "realistic"
    assert mc_a.std_damage > 0.0
    assert mc_a.p10_damage <= mc_a.p50_damage <= mc_a.p90_damage
    assert mc_a.damage_samples == mc_b.damage_samples
