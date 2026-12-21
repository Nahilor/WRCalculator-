"""Phase 1 integration tests: SQLite persistence, Pareto/local-search/lethality optimizer upgrades, mechanic registry, Plotly charts, and app.py entrypoint."""

from pathlib import Path

import pytest

from wr_damage_lab.champions import (
    ChampionMechanic,
    MECHANICS,
    MechanicContext,
    NoSpecialMechanic,
    TargetProfile,
    mechanic_for_champion,
    register_champion_mechanic,
)
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.database import BuildLabRepository, SavedBuildRecord
from wr_damage_lab.optimizer import (
    OptimizationObjective,
    OptimizerConfig,
    ParetoPoint,
    compute_pareto_frontier_points,
    optimize_champion_build,
)
from wr_damage_lab.simulator import parse_combo_string, simulate_yone_combo
from wr_damage_lab.ui import pareto_dataframe, simulation_timeline_dataframe


def _ui_charts():
    """Import Plotly chart builders lazily so core tests run without the UI stack."""
    pytest.importorskip("plotly")
    from wr_damage_lab.ui import charts

    return charts


def test_sqlite_repository_saves_queries_and_tracks_history(tmp_path: Path) -> None:
    db_file = tmp_path / "test_build_lab.db"
    repo = BuildLabRepository(db_file)

    saved = repo.save_build(
        SavedBuildRecord(
            name="Yone Lethality Crit Burst",
            champion_id="yone",
            level=15,
            boots_id="boots_of_dynamism",
            enchantment_id="stasis_enchant",
            core_item_ids=["infinity_edge", "duskblade_of_draktharr", "immortal_shieldbow"],
            keystone_id="electrocute",
            minor_rune_ids=["sudden_impact", "eyeball_collector", "tyrant", "coup_de_grace"],
            combo_tokens=["E", "Q", "AA", "W", "R", "E2"],
            total_damage=3120.5,
            dps=890.2,
            average_ehp=2950.0,
            total_gold_cost=10500,
        )
    )
    assert saved.id is not None and saved.id > 0

    all_saved = repo.list_saved_builds()
    assert len(all_saved) == 1
    assert all_saved[0].enchantment_id == "stasis_enchant"
    assert repo.list_saved_builds(champion_id="hwei") == []

    assert repo.delete_build(saved.id) is True
    assert repo.list_saved_builds() == []

    repo.record_analysis(entry_type="champion_view", champion_id="yone", summary="Fighter • AD")
    repo.record_analysis(entry_type="champion_view", champion_id="hwei", summary="Mage • AP")
    repo.record_analysis(entry_type="champion_view", champion_id="yone", summary="Fighter • AD")
    recent_champs = repo.list_recent_champions()
    assert [c.champion_id for c in recent_champs] == ["yone", "hwei"]

    repo.record_analysis(
        entry_type="optimization",
        champion_id="yone",
        objective="lethality_burst",
        summary="Yone top burst build",
        best_score=3400.0,
        best_dps=920.0,
    )
    assert len(repo.list_recent_optimizations()) == 1


def test_pareto_frontier_filtering_and_lethality_burst_yone() -> None:
    pts = [
        ParetoPoint(label="Pure Glass", item_ids=["a"], total_damage=4000.0, average_ehp=2000.0, physical_ehp=2000.0, magical_ehp=2000.0, total_gold_cost=12000),
        ParetoPoint(label="Balanced", item_ids=["b"], total_damage=3500.0, average_ehp=3800.0, physical_ehp=3800.0, magical_ehp=3800.0, total_gold_cost=12500),
        ParetoPoint(label="Strictly Dominated", item_ids=["c"], total_damage=3200.0, average_ehp=3100.0, physical_ehp=3100.0, magical_ehp=3100.0, total_gold_cost=13000),
    ]
    frontier = compute_pareto_frontier_points(pts)
    assert [p.label for p in frontier] == ["Pure Glass", "Balanced"]

    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    squishy = TargetProfile(max_hp=2100.0, armor=60.0, magic_resist=40.0, bonus_hp=100.0)
    res = optimize_champion_build(
        champion=db.get_champion("yone"),
        kit=kits["yone"],
        item_catalog=list(db.items.values()),
        steps=parse_combo_string("E, AA, Q, R, AA, E2"),
        runes=db.get_runes(["electrocute", "sudden_impact", "eyeball_collector", "tyrant"]),
        target=squishy,
        config=OptimizerConfig(
            objective=OptimizationObjective.LETHALITY_BURST,
            num_core_items=3,
            local_search_iterations=2,
            beam_width=4,
            beam_shortlist_core=10,
            top_k=3,
        ),
    )
    assert res.recommendations
    assert any(p.is_frontier for p in res.pareto_points)
    p_df = pareto_dataframe(res)
    assert "Pareto Frontier" in p_df.columns
    fig = _ui_charts().pareto_frontier_figure(p_df)
    assert len(fig.data) >= 1


def test_champion_mechanic_registry_plugin_hooks() -> None:
    assert isinstance(mechanic_for_champion("unregistered_champ"), NoSpecialMechanic)

    @register_champion_mechanic("test_dummy_champ")
    class _TestMechanic(ChampionMechanic):
        def before_attack(self, ctx: MechanicContext) -> None:
            ctx.counters["hits"] = ctx.counters.get("hits", 0) + 1
            if ctx.counters["hits"] % 2 == 0:
                ctx.raw_damage += 50.0

    try:
        mech = mechanic_for_champion("test_dummy_champ")
        ctx = MechanicContext(time=0.0, champion_id="test_dummy_champ", raw_damage=100.0)
        mech.before_attack(ctx)
        assert ctx.raw_damage == 100.0
        mech.before_attack(ctx)
        assert ctx.raw_damage == 150.0
    finally:
        MECHANICS.pop("test_dummy_champ", None)


def test_root_app_py_entrypoint_and_plotly_figures() -> None:
    charts = _ui_charts()
    AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
    cumulative_damage_timeline_figure = charts.cumulative_damage_timeline_figure
    damage_type_donut_figure = charts.damage_type_donut_figure
    build_comparison_figure = charts.build_comparison_figure
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    sim = simulate_yone_combo(
        champion=db.get_champion("yone"),
        kit=kits["yone"],  # type: ignore[arg-type]
        steps=parse_combo_string("E, AA, Q, E2"),
        items=db.get_items(["berserkers_greaves", "infinity_edge"]),
    )
    tl_df = simulation_timeline_dataframe(sim)
    assert len(cumulative_damage_timeline_figure(tl_df).data) == 3
    assert len(damage_type_donut_figure(sim.totals.physical, sim.totals.magical, sim.totals.true).data) == 1
    assert len(build_comparison_figure([{"Metric": "DPS", "Build": "A", "Value": 500.0}]).data) == 1

    app_py = Path(__file__).resolve().parents[1] / "legacy" / "streamlit_app" / "app.py"  # moved in D-026
    at = AppTest.from_file(str(app_py), default_timeout=45)
    at.run()
    assert not at.exception
    assert any("Active Patch" in m.label for m in at.metric)
