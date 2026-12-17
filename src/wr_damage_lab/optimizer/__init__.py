"""Phase 5: Automatic item build & keystone optimizer."""

from wr_damage_lab.optimizer.leaderboard import (
    ChampionLeaderboardEntry,
    ChampionLeaderboardResult,
    champion_archetype,
    kit_prefers_ap,
    rank_strongest_champions,
)
from wr_damage_lab.optimizer.models import (
    BuildProgressionResult,
    BuildRecommendation,
    OptimizationObjective,
    OptimizationResult,
    OptimizerConfig,
    ParetoPoint,
    ProgressionStep,
    WeightedTarget,
)
from wr_damage_lab.optimizer.yone_optimizer import (
    compute_build_ehp,
    optimize_champion_build,
    optimize_champion_build_progression,
    optimize_hwei_build,
    optimize_hwei_build_progression,
    optimize_yone_build,
    optimize_yone_build_progression,
    score_simulation,
)

__all__ = [
    "BuildProgressionResult",
    "BuildRecommendation",
    "ChampionLeaderboardEntry",
    "ChampionLeaderboardResult",
    "OptimizationObjective",
    "OptimizationResult",
    "OptimizerConfig",
    "ParetoPoint",
    "ProgressionStep",
    "WeightedTarget",
    "champion_archetype",
    "compute_build_ehp",
    "kit_prefers_ap",
    "optimize_champion_build",
    "optimize_champion_build_progression",
    "optimize_hwei_build",
    "optimize_hwei_build_progression",
    "optimize_yone_build",
    "optimize_yone_build_progression",
    "rank_strongest_champions",
    "score_simulation",
]
