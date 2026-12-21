"""D-027: no fastest-kill cliff, enemy team input, boots comparison, and item stats from the official snapshot."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from wr_damage_lab.api import app
from wr_damage_lab.optimizer.yone_optimizer import kill_progress

ROOT = Path(__file__).resolve().parents[2]
client = TestClient(app)


class _Sim:  # the fields kill_progress reads
    def __init__(self, remaining: float, killed: bool, ttk: float | None) -> None:
        self.target_initial_hp, self.target_remaining_hp = 3000.0, remaining
        self.target_killed, self.time_to_kill, self.duration_seconds = killed, ttk, 6.0


def test_kill_progress_has_no_cliff_at_the_kill() -> None:
    almost = kill_progress(_Sim(20.0, False, None))  # 20 HP short
    just = kill_progress(_Sim(0.0, True, 5.99))  # kills at the last moment
    fast = kill_progress(_Sim(0.0, True, 3.0))
    assert 0.99 < almost < 1.0 <= just < 1.01 < fast <= 2.0


def test_enemy_team_sets_targets_and_incoming_damage() -> None:
    r = client.post("/api/optimize", json={"champion_id": "jinx", "top_k": 2,
                                           "enemies": ["zed", "talon", "draven", "lee_sin", "jarvan_iv"]}).json()
    e = r["enemies"]
    assert [c["id"] for c in e["champions"]] == ["zed", "talon", "draven", "lee_sin", "jarvan_iv"]
    assert e["physical_share"] > 0.8 and e["incoming_dps"] > 0
    boots = {b["id"] for b in r["builds"][0]["items"]} & {"plated_steelcaps", "armored_advance"}
    assert boots, "an all-AD team should make armor boots worth taking"
    assert "fights back" not in r["assumptions"][0] and "average enemy" in r["assumptions"][0]


def test_unknown_enemy_is_rejected() -> None:
    assert client.post("/api/optimize", json={"champion_id": "jinx", "enemies": ["nobody"]}).status_code == 404


def test_boot_options_compare_every_boot_with_real_differences() -> None:
    r = client.post("/api/optimize", json={"champion_id": "yone", "top_k": 2}).json()
    opts = r["boot_options"]
    assert len(opts) == 14 and opts[0]["vs_best"] == {"damage_pct": 0.0, "ehp_pct": 0.0, "close_call": True}
    assert all({"damage_pct", "ehp_pct", "close_call"} <= set(o["vs_best"]) for o in opts)
    assert r["builds"][0]["vs_best"]["close_call"] is True


def test_corrected_items_match_the_snapshot_and_say_so() -> None:
    items = {i["id"]: i for i in json.loads((ROOT / "data/items/items.json").read_text(encoding="utf-8"))["items"]}
    ac = items["armorcrusher_boots"]
    assert ac["stats"]["attack_damage"] == 20.0 and ac["stats"]["flat_armor_pen"] == 10.0
    assert any("D-027" in n and "2418" in n for n in ac["unverified_notes"])
    # Items a 7.3g/7.3h patch overlay changed keep the newer patch-note values, not the older snapshot.
    assert items["berserkers_greaves"]["stats"]["attack_speed"] == 0.3
    assert not any("D-027" in n for n in items["berserkers_greaves"].get("unverified_notes", []))
