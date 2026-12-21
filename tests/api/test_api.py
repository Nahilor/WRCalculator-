"""Build Optimizer HTTP API: lists, defaults, and that /api/optimize returns what the optimizer finds."""

from __future__ import annotations

from fastapi.testclient import TestClient

from wr_damage_lab.api import app
from wr_damage_lab.champions.yone import TargetProfile
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.optimizer import OptimizationObjective, OptimizerConfig, optimize_champion_build
from wr_damage_lab.simulator import parse_combo_string
from wr_damage_lab.ui.helpers import TARGET_PRESETS

client = TestClient(app)


def test_lists() -> None:
    champs = client.get("/api/champions").json()
    assert len(champs) >= 140 and {"id", "name", "archetype", "icon", "defaults"} <= set(champs[0])
    items = client.get("/api/items").json()
    assert len(items) > 90 and any(i["is_boots"] for i in items)
    opts = client.get("/api/options").json()
    assert "Practice Dummy" in opts["target_presets"] and opts["goals"]


def test_optimize_matches_a_direct_optimizer_call() -> None:
    body = {"champion_id": "ahri", "goal": "total_damage", "combo": "Q, W, E, R, AA", "top_k": 3}
    r = client.post("/api/optimize", json=body)
    assert r.status_code == 200, r.text
    data = r.json()
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    direct = optimize_champion_build(
        db.get_champion("ahri"), kits["ahri"], list(db.items.values()), parse_combo_string("Q, W, E, R, AA"),
        level=15, target=TargetProfile(**TARGET_PRESETS["Practice Dummy"]),
        config=OptimizerConfig(objective=OptimizationObjective.TOTAL_DAMAGE, top_k=3, beam_width=10,
                               analyze_attribution=True),
        rune_catalog=list(db.runes.values()),
    )
    # D-027: the API reranks the search's finalists on one fixed reference, so its order can differ
    # from the search's own; every build it returns must still come from the search.
    direct10 = optimize_champion_build(
        db.get_champion("ahri"), kits["ahri"], list(db.items.values()), parse_combo_string("Q, W, E, R, AA"),
        level=15, target=TargetProfile(**TARGET_PRESETS["Practice Dummy"]),
        config=OptimizerConfig(objective=OptimizationObjective.TOTAL_DAMAGE, top_k=10, beam_width=10),
        rune_catalog=list(db.runes.values()),
    )
    found = [sorted(r.item_ids) for r in direct10.recommendations]
    assert len(data["builds"]) == 3 and all(sorted(i["id"] for i in b["items"]) in found for b in data["builds"])
    assert direct.recommendations
    assert data["why_top_build"] and "win probability" in " ".join(data["assumptions"])


def test_optimize_rejects_unknown_input() -> None:
    assert client.post("/api/optimize", json={"champion_id": "nobody"}).status_code == 404
    assert client.post("/api/optimize", json={"champion_id": "ahri", "target_preset": "Moon"}).status_code == 422
    assert client.post("/api/optimize", json={"champion_id": "ahri", "excluded_item_ids": ["not_an_item"],
                                              "fixed_item_ids": ["not_an_item"]}).status_code == 422
