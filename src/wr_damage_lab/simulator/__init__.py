"""Phase 4: Chronological combo & timed-fight simulation engine."""

from wr_damage_lab.simulator.event_queue import (
    CombatEventQueue,
    EventKind,
    ScheduledEvent,
)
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
    ComboActionType,
    ComboSimulationResult,
    ComboStep,
    DamageBreakdownTotals,
    DamageEvent,
    RealisticModeProfile,
)
from wr_damage_lab.simulator.timing import (
    AbilityTiming,
    AttackTiming,
    RealisticCombatTracker,
    ability_is_skillshot,
    compute_ability_timing,
    compute_attack_timing,
)
from wr_damage_lab.simulator.monte_carlo import (
    DEFAULT_EVALUATION_SCENARIOS,
    MonteCarloResult,
    MultiScenarioResult,
    ScenarioDefinition,
    ScenarioOutcome,
    evaluate_build_across_scenarios,
    run_monte_carlo_simulation,
)
from wr_damage_lab.simulator.yone_simulator import (
    SimulationOptions,
    parse_combo_string,
    prestacked_item_bonus_stats,
    resolve_stochastic_crit_mode,
    simulate_timed_yone_fight,
    simulate_yone_combo,
    static_build_bonus_stats,
)

__all__ = [
    "AbilityTiming",
    "AttackTiming",
    "CombatEventQueue",
    "CombatMode",
    "ComboActionType",
    "ComboSimulationResult",
    "ComboStep",
    "DEFAULT_EVALUATION_SCENARIOS",
    "DamageBreakdownTotals",
    "DamageEvent",
    "EventKind",
    "MonteCarloResult",
    "MultiScenarioResult",
    "RealisticCombatTracker",
    "RealisticModeProfile",
    "ScenarioDefinition",
    "ScenarioOutcome",
    "ScheduledEvent",
    "SimulationOptions",
    "ability_is_skillshot",
    "compute_ability_timing",
    "compute_attack_timing",
    "evaluate_build_across_scenarios",
    "parse_combo_string",
    "prestacked_item_bonus_stats",
    "resolve_stochastic_crit_mode",
    "run_monte_carlo_simulation",
    "simulate_generic_combo",
    "simulate_generic_timed_fight",
    "simulate_hwei_combo",
    "simulate_timed_hwei_fight",
    "simulate_timed_yone_fight",
    "simulate_yone_combo",
    "static_build_bonus_stats",
]
