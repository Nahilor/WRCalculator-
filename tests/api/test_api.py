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


# --- D-030: player builds and the build calculator ---------------------------------------------

def test_player_builds_come_from_the_saved_guide_with_provenance() -> None:
    j = client.get("/api/builds/yone").json()
    assert j["author"] and j["patch"] and j["url"].startswith("https://www.wildriftfire.com/guide/")
    assert "not measured win rates" in j["note"]
    items = client.get("/api/items").json()
    known = {i["id"] for i in items}
    for b in j["builds"]:
        assert len(b["final"]) == 6 and set(b["final"]) <= known
        assert all(s["replace"] in b["final"] for s in b["situational"])
    assert client.get("/api/builds/no_such_champion").json() == {"builds": []}


def test_evaluate_scores_given_builds_and_suggests_one_swap_per_item() -> None:
    build = ["berserkers_greaves", "blade_of_the_ruined_king", "essence_reaver", "lord_dominiks_regard",
             "navori_quickblades", "guardian_angel"]
    other = build[:4] + ["infinity_edge", "guardian_angel"]
    r = client.post("/api/evaluate", json={"champion_id": "yone", "enemies": ["zed", "leona"],
                                           "builds": [{"label": "a", "items": build}, {"label": "b", "items": other}]})
    assert r.status_code == 200, r.text
    j = r.json()
    assert [b["label"] for b in j["builds"]] == ["a", "b"]  # in the order given, not reranked
    assert [i["id"] for i in j["builds"][0]["items"]] == build
    assert any(not i["simulated"] for i in j["builds"][0]["items"])  # Lord Dominik's passive is text only (D44)
    best = max(j["builds"], key=lambda b: b["score"])
    assert best["vs_best"]["damage_pct"] == 0.0 and best["vs_best"]["ehp_pct"] == 0.0
    swaps = j["swaps"]
    assert {s["replace"]["id"] for s in swaps} == set(build)
    for s in swaps:
        assert s["with"]["id"] not in build
    assert j["enemies"]["focus"] and "not a win probability" in j["assumptions"][-1]


def test_evaluate_rejects_unknown_items() -> None:
    r = client.post("/api/evaluate", json={"champion_id": "yone", "builds": [{"items": ["no_such_item"]}]})
    assert r.status_code == 422 and "no_such_item" in r.text
