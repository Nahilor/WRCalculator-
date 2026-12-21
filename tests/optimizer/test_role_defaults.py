"""D-026 fix 1: the Build Optimizer's default goal and fight model follow the champion's role."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from wr_damage_lab.api import app
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.optimizer import OptimizationObjective as O
from wr_damage_lab.optimizer.role_defaults import ONE_ROTATION, role_defaults

db = load_game_database()
KITS = load_all_kits(expected_patch=db.metadata.patch_version)


@pytest.mark.parametrize("cid,goal,timed", [
    ("jinx", O.DPS, True), ("darius", O.BALANCED_BRUISER, True), ("ahri", O.BURST_TTK, False),
    ("zed", O.BURST_TTK, False), ("leona", O.BALANCED_BRUISER, True), ("soraka", O.ENCHANTER_UTILITY, True),
])
def test_role_picks_goal_and_fight_model(cid: str, goal: O, timed: bool) -> None:
    d = role_defaults(KITS[cid])
    assert d.goal == goal and (d.fight_seconds is not None) == timed and d.reason
    assert (d.combo is None) == timed
    if not timed:
        assert d.combo == ONE_ROTATION  # one cast of each ability, not the old double-Q, triple-attack combo


def test_every_champion_has_defaults_and_dedicated_kits_keep_their_combo() -> None:
    for cid, kit in KITS.items():
        assert role_defaults(kit).reason, cid
    assert role_defaults(KITS["yone"]).combo and "E2" in str(role_defaults(KITS["yone"]).combo)
    assert role_defaults(KITS["hwei"]).combo and "QQ" in str(role_defaults(KITS["hwei"]).combo)


def test_api_uses_role_defaults_unless_the_user_overrides() -> None:
    client = TestClient(app)
    leona = next(c for c in client.get("/api/champions").json() if c["id"] == "leona")
    assert leona["defaults"]["goal"] == "balanced_bruiser" and leona["defaults"]["fight_seconds"] == 6.0
    r = client.post("/api/optimize", json={"champion_id": "leona", "top_k": 1}).json()
    assert r["goal"]["id"] == "balanced_bruiser" and r["fight_seconds"] == 6.0 and r["defaults_reason"]
    r = client.post("/api/optimize", json={"champion_id": "leona", "goal": "total_damage", "combo": "Q, E, AA", "top_k": 1}).json()
    assert r["goal"]["id"] == "total_damage" and r["combo"] == "Q, E, AA" and r["fight_seconds"] is None
    assert r["defaults_reason"] is None
