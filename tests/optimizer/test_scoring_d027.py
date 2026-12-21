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
    assert "focus you" in r["assumptions"][0] and "a build only scores while it is alive" in r["assumptions"][0]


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


def test_focus_count_adds_the_hardest_hitters() -> None:
    team = ["zed", "talon", "draven", "lee_sin", "jarvan_iv"]
    one = client.post("/api/optimize", json={"champion_id": "jinx", "top_k": 1, "enemies": team}).json()["enemies"]
    two = client.post("/api/optimize", json={"champion_id": "jinx", "top_k": 1, "enemies": team, "focus_count": 2}).json()["enemies"]
    dps = {c["id"]: c["dps"] for c in one["champions"]}
    hardest = sorted(dps, key=lambda e: -dps[e])
    assert [c["id"] for c in one["champions"] if c["focusing"]] == hardest[:1]
    assert one["incoming_dps"] == dps[hardest[0]]
    assert abs(two["incoming_dps"] - dps[hardest[0]] - dps[hardest[1]]) <= 1


def test_fight_length_averaging_smooths_the_cut_off() -> None:
    from wr_damage_lab.champions.yone import TargetProfile
    from wr_damage_lab.data_loader import load_all_kits, load_game_database
    from wr_damage_lab.optimizer import OptimizerConfig
    from wr_damage_lab.optimizer.yone_optimizer import evaluate_builds

    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    build = [["armorcrusher_boots", "yun_tal_wildarrows", "infinity_edge", "mortal_reminder", "navori_quickblades", "bloodthirster"]]
    args = (db.get_champion("yone"), kits["yone"], list(db.items.values()), [], build)
    t = TargetProfile(max_hp=2500, armor=70, magic_resist=60, bonus_hp=500)
    rate = {}
    for w in (5.0, 6.0, 7.0):
        r = evaluate_builds(*args, target=t, config=OptimizerConfig(fight_duration_seconds=w))[0]
        rate[w] = r.simulation.totals.total / w
    avg = evaluate_builds(*args, target=t, config=OptimizerConfig(fight_duration_seconds=6.0, fight_length_spread=1.0))[0]
    assert abs(avg.simulation.totals.total / 6.0 - sum(rate.values()) / 3) < 1.0


def test_items_without_a_stat_match_are_linked_by_their_passive_text() -> None:
    loc = json.loads((ROOT / "data/localization/en_us.json").read_text(encoding="utf-8"))["items"]
    assert loc["navori_quickblades"]["tencent_id"] == "2271" and "D-027" in loc["navori_quickblades"]["evidence"][0]
    unlinked = sorted(k for k, v in loc.items() if v.get("status") == "unverified")
    assert unlinked and all(k.endswith("_enchant") for k in unlinked)  # enchantments have no official record
