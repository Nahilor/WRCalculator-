"""Phase 6: Streamlit user interface."""

from wr_damage_lab.ui.helpers import (
    COMBO_PRESETS,
    GENERIC_COMBO_PRESETS,
    TARGET_PRESETS,
    action_breakdown_dataframe,
    compute_effective_stats_snapshot,
    format_stat_badges,
    get_icon_data_uri,
    get_icon_path,
    leaderboard_dataframe,
    optimization_results_dataframe,
    resistance_sweep_dataframe,
    run_ui_leaderboard,
    run_ui_optimization,
    run_ui_simulation,
    simulation_timeline_dataframe,
    starter_loadout_for_champion,
)

__all__ = [
    "COMBO_PRESETS",
    "GENERIC_COMBO_PRESETS",
    "TARGET_PRESETS",
    "action_breakdown_dataframe",
    "compute_effective_stats_snapshot",
    "format_stat_badges",
    "get_icon_data_uri",
    "get_icon_path",
    "leaderboard_dataframe",
    "optimization_results_dataframe",
    "resistance_sweep_dataframe",
    "run_ui_leaderboard",
    "run_ui_optimization",
    "run_ui_simulation",
    "simulation_timeline_dataframe",
    "starter_loadout_for_champion",
]
