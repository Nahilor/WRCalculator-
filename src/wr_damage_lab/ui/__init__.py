"""Phase 6: Streamlit user interface."""

from wr_damage_lab.ui.helpers import (
    COMBO_PRESETS,
    TARGET_PRESETS,
    action_breakdown_dataframe,
    compute_effective_stats_snapshot,
    format_stat_badges,
    get_icon_data_uri,
    get_icon_path,
    optimization_results_dataframe,
    resistance_sweep_dataframe,
    run_ui_optimization,
    run_ui_simulation,
    simulation_timeline_dataframe,
)

__all__ = [
    "COMBO_PRESETS",
    "TARGET_PRESETS",
    "action_breakdown_dataframe",
    "compute_effective_stats_snapshot",
    "format_stat_badges",
    "get_icon_data_uri",
    "get_icon_path",
    "optimization_results_dataframe",
    "resistance_sweep_dataframe",
    "run_ui_optimization",
    "run_ui_simulation",
    "simulation_timeline_dataframe",
]
