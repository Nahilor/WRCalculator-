"""Phase 5: Monte Carlo stochastic simulation and multi-scenario build evaluation."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from pydantic import BaseModel, Field

from wr_damage_lab.champions import (
    GenericChampionKitDefinition,
    GenericSkillRanks,
    HweiKitDefinition,
    HweiSkillRanks,
    TargetProfile,
    YoneKitDefinition,
    YoneSkillRanks,
    is_generic_kit,
    is_hwei_kit,
)
from wr_damage_lab.engine import CritMode
from wr_damage_lab.models import ChampionDefinition, ItemDefinition, RuneDefinition
from wr_damage_lab.simulator.generic_simulator import (
    simulate_generic_combo,
    simulate_generic_timed_fight,
)
from wr_damage_lab.simulator.hwei_simulator import (
    simulate_hwei_combo,
    simulate_timed_hwei_fight,
)
from wr_damage_lab.simulator.models import (
    CombatMode,
    ComboSimulationResult,
    ComboStep,
    RealisticModeProfile,
)
from wr_damage_lab.simulator.yone_simulator import (
    SimulationOptions,
    simulate_timed_yone_fight,
    simulate_yone_combo,
)

AnyKit = YoneKitDefinition | HweiKitDefinition | GenericChampionKitDefinition
AnyRanks = YoneSkillRanks | HweiSkillRanks | GenericSkillRanks


class MonteCarloResult(BaseModel):
    """Statistical summary across N stochastic combat runs sharing core simulator mechanics."""

    champion_id: str
    trials: int
    seed: int
    mean_damage: float
    std_damage: float
    min_damage: float
    max_damage: float
    p10_damage: float
    p50_damage: float
    p90_damage: float
    mean_dps: float
    std_dps: float
    kill_probability: float
    mean_ttk: float | None = None
    deterministic_damage: float
    combat_mode: str = "theoretical"
    damage_samples: list[float] = Field(default_factory=list)
    dps_samples: list[float] = Field(default_factory=list)


class ScenarioDefinition(BaseModel):
    """Single target evaluation scenario for multi-scenario build analysis."""

    name: str
    target: TargetProfile
    weight: float = Field(default=1.0, gt=0.0)


class ScenarioOutcome(BaseModel):
    """Per-scenario simulation metrics for one evaluated loadout."""

    scenario_name: str
    weight: float
    total_damage: float
    dps: float
    healing_done: float
    dot_damage: float
    target_killed: bool
    time_to_kill: float | None = None


class MultiScenarioResult(BaseModel):
    """Aggregated performance summary of a loadout across multiple enemy scenarios."""

    champion_id: str
    total_gold_cost: int
    weighted_mean_damage: float
    weighted_mean_dps: float
    kill_rate: float
    scenarios: list[ScenarioOutcome]


DEFAULT_EVALUATION_SCENARIOS: tuple[ScenarioDefinition, ...] = (
    ScenarioDefinition(
        name="Squishy Carry (ADC / Mage)",
        target=TargetProfile(max_hp=1850.0, armor=55.0, magic_resist=45.0, bonus_hp=0.0),
        weight=1.0,
    ),
    ScenarioDefinition(
        name="Bruiser / Skirmisher",
        target=TargetProfile(max_hp=2900.0, armor=120.0, magic_resist=80.0, bonus_hp=700.0),
        weight=1.0,
    ),
    ScenarioDefinition(
        name="Frontline Tank",
        target=TargetProfile(max_hp=4200.0, armor=220.0, magic_resist=140.0, bonus_hp=1600.0),
        weight=1.0,
    ),
    ScenarioDefinition(
        name="Anti-Heal Diver (60% GW)",
        target=TargetProfile(
            max_hp=2400.0,
            armor=95.0,
            magic_resist=65.0,
            bonus_hp=350.0,
            grievous_wounds=0.60,
        ),
        weight=1.0,
    ),
)


def _execute_single_run(
    *,
    champion: ChampionDefinition,
    kit: AnyKit,
    steps: Sequence[ComboStep],
    level: int,
    items: Sequence[ItemDefinition],
    runes: Sequence[RuneDefinition],
    ranks: AnyRanks | None,
    target: TargetProfile,
    options: SimulationOptions,
    fight_duration_seconds: float | None,
    include_e: bool,
    include_r: bool,
    collect_events: bool = False,
) -> ComboSimulationResult:
    if is_hwei_kit(kit):
        h_ranks = ranks if isinstance(ranks, HweiSkillRanks) else HweiSkillRanks()
        if fight_duration_seconds is not None:
            return simulate_timed_hwei_fight(
                champion=champion,
                kit=kit,
                fight_duration_seconds=fight_duration_seconds,
                level=level,
                items=items,
                runes=runes,
                ranks=h_ranks,
                target=target,
                options=options,
                include_r=include_r,
                collect_events=collect_events,
            )
        return simulate_hwei_combo(
            champion=champion,
            kit=kit,
            steps=steps,
            level=level,
            items=items,
            runes=runes,
            ranks=h_ranks,
            target=target,
            options=options,
            collect_events=collect_events,
        )

    if is_generic_kit(kit):
        g_ranks = (
            ranks
            if isinstance(ranks, GenericSkillRanks)
            else GenericSkillRanks(
                q=getattr(ranks, "q", 4),
                w=getattr(ranks, "w", 4),
                e=getattr(ranks, "e", 4),
                r=getattr(ranks, "r", 3),
            )
        )
        if fight_duration_seconds is not None:
            return simulate_generic_timed_fight(
                champion=champion,
                kit=kit,
                fight_duration_seconds=fight_duration_seconds,
                level=level,
                items=items,
                runes=runes,
                ranks=g_ranks,
                target=target,
                options=options,
                include_r=include_r,
                collect_events=collect_events,
            )
        return simulate_generic_combo(
            champion=champion,
            kit=kit,
            steps=steps,
            level=level,
            items=items,
            runes=runes,
            ranks=g_ranks,
            target=target,
            options=options,
            collect_events=collect_events,
        )

    y_ranks = ranks if isinstance(ranks, YoneSkillRanks) else YoneSkillRanks()
    if fight_duration_seconds is not None:
        return simulate_timed_yone_fight(
            champion=champion,
            kit=kit,
            fight_duration_seconds=fight_duration_seconds,
            level=level,
            items=items,
            runes=runes,
            ranks=y_ranks,
            target=target,
            options=options,
            include_e=include_e,
            include_r=include_r,
            collect_events=collect_events,
        )
    return simulate_yone_combo(
        champion=champion,
        kit=kit,
        steps=steps,
        level=level,
        items=items,
        runes=runes,
        ranks=y_ranks,
        target=target,
        options=options,
        collect_events=collect_events,
    )


def run_monte_carlo_simulation(
    champion: ChampionDefinition,
    kit: AnyKit,
    steps: Sequence[ComboStep],
    *,
    trials: int = 200,
    seed: int = 42,
    level: int = 15,
    items: Sequence[ItemDefinition] = (),
    runes: Sequence[RuneDefinition] = (),
    ranks: AnyRanks | None = None,
    target: TargetProfile | None = None,
    options: SimulationOptions | None = None,
    fight_duration_seconds: float | None = None,
    include_e: bool = True,
    include_r: bool = True,
) -> MonteCarloResult:
    """Run N seeded stochastic combat simulations and compute empirical distribution statistics."""
    if trials < 1:
        raise ValueError(f"trials must be >= 1, got {trials}")

    opts = options or SimulationOptions()
    tgt = target or TargetProfile()

    det_real = (
        (opts.realistic_profile or RealisticModeProfile()).model_copy(update={"sample_skillshots": False})
        if opts.combat_mode == CombatMode.REALISTIC
        else opts.realistic_profile
    )
    det_opts = opts.model_copy(
        update={"crit_mode": CritMode.EXPECTED, "crit_rng_seed": None, "realistic_profile": det_real}
    )
    det_res = _execute_single_run(
        champion=champion,
        kit=kit,
        steps=steps,
        level=level,
        items=items,
        runes=runes,
        ranks=ranks,
        target=tgt,
        options=det_opts,
        fight_duration_seconds=fight_duration_seconds,
        include_e=include_e,
        include_r=include_r,
        collect_events=False,
    )

    dmg_samples: list[float] = []
    dps_samples: list[float] = []
    kills = 0
    ttks: list[float] = []

    trial_real = (
        (opts.realistic_profile or RealisticModeProfile()).model_copy(update={"sample_skillshots": True})
        if opts.combat_mode == CombatMode.REALISTIC
        else opts.realistic_profile
    )
    for idx in range(trials):
        trial_opts = opts.model_copy(
            update={
                "crit_mode": CritMode.EXPECTED,
                "crit_rng_seed": seed + idx,
                "realistic_profile": trial_real,
            }
        )
        sim = _execute_single_run(
            champion=champion,
            kit=kit,
            steps=steps,
            level=level,
            items=items,
            runes=runes,
            ranks=ranks,
            target=tgt,
            options=trial_opts,
            fight_duration_seconds=fight_duration_seconds,
            include_e=include_e,
            include_r=include_r,
            collect_events=False,
        )
        dmg_samples.append(round(sim.totals.total, 2))
        dps_samples.append(round(sim.dps, 2))
        if sim.target_killed:
            kills += 1
            if sim.time_to_kill is not None:
                ttks.append(sim.time_to_kill)

    dmg_arr = np.asarray(dmg_samples, dtype=float)
    dps_arr = np.asarray(dps_samples, dtype=float)
    p10, p50, p90 = np.percentile(dmg_arr, [10.0, 50.0, 90.0])

    return MonteCarloResult(
        champion_id=champion.id,
        trials=trials,
        seed=seed,
        mean_damage=round(float(np.mean(dmg_arr)), 2),
        std_damage=round(float(np.std(dmg_arr)), 2),
        min_damage=round(float(np.min(dmg_arr)), 2),
        max_damage=round(float(np.max(dmg_arr)), 2),
        p10_damage=round(float(p10), 2),
        p50_damage=round(float(p50), 2),
        p90_damage=round(float(p90), 2),
        mean_dps=round(float(np.mean(dps_arr)), 2),
        std_dps=round(float(np.std(dps_arr)), 2),
        kill_probability=round(kills / trials, 4),
        mean_ttk=round(float(np.mean(ttks)), 3) if ttks else None,
        deterministic_damage=round(det_res.totals.total, 2),
        combat_mode=opts.combat_mode.value,
        damage_samples=dmg_samples,
        dps_samples=dps_samples,
    )


def evaluate_build_across_scenarios(
    champion: ChampionDefinition,
    kit: AnyKit,
    steps: Sequence[ComboStep],
    *,
    scenarios: Sequence[ScenarioDefinition] = DEFAULT_EVALUATION_SCENARIOS,
    level: int = 15,
    items: Sequence[ItemDefinition] = (),
    runes: Sequence[RuneDefinition] = (),
    ranks: AnyRanks | None = None,
    options: SimulationOptions | None = None,
    fight_duration_seconds: float | None = None,
    include_e: bool = True,
    include_r: bool = True,
) -> MultiScenarioResult:
    """Evaluate a build deterministically across multiple realistic enemy scenarios."""
    if not scenarios:
        raise ValueError("scenarios must contain at least one ScenarioDefinition")

    opts = options or SimulationOptions()
    outcomes: list[ScenarioOutcome] = []
    tot_weight = sum(s.weight for s in scenarios)
    w_dmg = 0.0
    w_dps = 0.0
    kills = 0
    gold_cost = sum(i.cost for i in items)

    for scen in scenarios:
        sim = _execute_single_run(
            champion=champion,
            kit=kit,
            steps=steps,
            level=level,
            items=items,
            runes=runes,
            ranks=ranks,
            target=scen.target,
            options=opts,
            fight_duration_seconds=fight_duration_seconds,
            include_e=include_e,
            include_r=include_r,
            collect_events=False,
        )
        w_norm = scen.weight / tot_weight
        w_dmg += w_norm * sim.totals.total
        w_dps += w_norm * sim.dps
        if sim.target_killed:
            kills += 1
        outcomes.append(
            ScenarioOutcome(
                scenario_name=scen.name,
                weight=scen.weight,
                total_damage=round(sim.totals.total, 1),
                dps=round(sim.dps, 1),
                healing_done=round(sim.healing_done, 1),
                dot_damage=round(sim.dot_damage, 1),
                target_killed=sim.target_killed,
                time_to_kill=sim.time_to_kill,
            )
        )

    return MultiScenarioResult(
        champion_id=champion.id,
        total_gold_cost=gold_cost,
        weighted_mean_damage=round(w_dmg, 1),
        weighted_mean_dps=round(w_dps, 1),
        kill_rate=round(kills / len(scenarios), 3),
        scenarios=outcomes,
    )
