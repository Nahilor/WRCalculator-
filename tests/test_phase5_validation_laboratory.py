"""Phase 5 Validation Laboratory tests: Level 1-4 benchmarks, Relative Error & confidence reporting."""

from __future__ import annotations

import pytest

from wr_damage_lab.champions import TargetProfile
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.models import VerificationStatus
from wr_damage_lab.simulator import (
    CombatMode,
    SimulationOptions,
    simulate_generic_timed_fight,
)
from wr_damage_lab.ui import run_practice_tool_benchmarks
from wr_damage_lab.validation import (
    compute_relative_error_pct,
    format_verification_rows,
    run_validation_laboratory,
    summarize_roster_verification,
)


def test_relative_error_formula_and_validation_laboratory_levels_1_to_4() -> None:
    assert compute_relative_error_pct(105.0, 100.0) == pytest.approx(5.0)
    assert compute_relative_error_pct(258.5, 258.5) == pytest.approx(0.0)

    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    report = run_validation_laboratory(db, kits)

    assert report.patch_version == db.metadata.patch_version
    assert report.total_benchmarks >= 13
    assert report.passed_count == report.total_benchmarks
    assert report.failed_count == 0
    assert report.max_relative_error_pct <= 0.1

    levels_seen = {r.level for r in report.results}
    assert levels_seen == {
        "Level 1: Mechanics",
        "Level 2: Interactions",
        "Level 3: Simulations",
        "Level 4: Practice Tool",
    }

    # UI helper preserves existing columns while surfacing Level and Relative Error (%)
    bench_df = run_practice_tool_benchmarks(db, kits)
    assert {"Benchmark", "Level", "Description", "Expected", "Measured", "Relative Error (%)", "Status", "Source"}.issubset(
        bench_df.columns
    )
    assert (bench_df["Status"] == "PASS").all()


def test_roster_verification_summary_and_simulation_matrix_rows() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    roster = summarize_roster_verification(db, kits)

    assert roster.total_champions == len(db.champions) == 144
    assert roster.dedicated_kits == ["hwei", "yone"]
    assert len(roster.calibrated_plugins) >= 39
    assert len(roster.dedicated_kits) + len(roster.calibrated_plugins) + len(roster.data_driven_fallback) == 144

    # SimulationVerificationReport formats cleanly across Realistic vs Theoretical runs
    sim = simulate_generic_timed_fight(
        db.get_champion("morgana"),
        kits["morgana"],  # type: ignore[arg-type]
        5.0,
        items=db.get_items(["ludens_echo"]),
        target=TargetProfile(max_hp=2400.0, armor=80.0, magic_resist=60.0),
        options=SimulationOptions(combat_mode=CombatMode.REALISTIC),
    )
    assert sim.verification is not None
    rows = format_verification_rows(sim.verification)
    # 6 components: base stats, ability mechanics, kit data quality (added in takeover M1),
    # items, runes, combat mode.
    assert len(rows) == 6
    by_comp = {row["Component"]: row for row in rows}
    assert "Ability kit data quality" in by_comp
    assert by_comp["Passive & ability mechanics"]["Status"] == VerificationStatus.CALIBRATED_PLUGIN.value
    assert by_comp["Combat mode assumptions"]["Status"] == VerificationStatus.ESTIMATED.value
