"""Data-integrity findings from the D18/D19 investigation (DECISIONS D-015, KNOWN_ISSUES D18-D21).

These tests pin evidence-backed corrections and documented conflicts so they cannot be undone
or "resolved" silently. When the raw Tencent snapshot is refreshed, the snapshot-state test is
expected to fail: re-check KNOWN_ISSUES D21 and update it together with the assertion.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from wr_damage_lab.localization import ability_display_description, load_localization
from wr_damage_lab.localization.data import LocalizedEntry

ROOT = Path(__file__).resolve().parents[2]
TENCENT = ROOT / "data" / "raw" / "tencent_lrlib" / "7.3"


def _items() -> dict[str, dict]:
    data = json.loads((ROOT / "data" / "items" / "items.json").read_text(encoding="utf-8"))
    return {i["id"]: i for i in data["items"]}


def _equip() -> dict[str, dict]:
    data = json.loads((TENCENT / "equip" / "equip.js").read_text(encoding="utf-8"))
    return {e["name"]: e for e in data["equipList"]}


def test_tencent_snapshot_reflects_global_7_3f_balance() -> None:
    """Evidence for D21: global 7.3b/7.3d/7.3f changes are present, 7.3g/7.3h changes are not."""
    eq = _equip()
    assert eq["神圣分离者"]["price"] == "3300"  # Divine Sunderer, 7.3d 3400 -> 3300 (present)
    assert eq["莫雷洛秘典"]["price"] == "2550"  # Morellonomicon, 7.3f 2650 -> 2550 (present)
    assert eq["夺萃之镰"]["ad"] == "550000"  # Essence Reaver, 7.3d AD 50 -> 55 (present)
    assert eq["狂战士胫甲"]["attackSpeed"] == "3500"  # Berserker's Greaves, 7.3g 35% -> 30% (absent)
    assert eq["炮铜胫甲"]["attackSpeed"] == "5000"  # Gunmetal Greaves, 7.3g 50% -> 45% (absent)
    viego = json.loads((TENCENT / "hero" / "10057.js").read_text(encoding="utf-8"))["hero"]
    assert viego["attack"] == "600000"  # Viego base AD, 7.3h 60 -> 64 (absent)


def test_item_corrections_are_sourced() -> None:
    items = _items()
    botrk, er = items["blade_of_the_ruined_king"], items["essence_reaver"]
    assert botrk["cost"] == 3100
    assert any("D-015" in n and "3200 -> 3100" in n for n in botrk["unverified_notes"])
    assert "6% (ranged)" in botrk["passives"][0]["description"]
    assert er["stats"]["attack_damage"] == 55.0
    assert any("D-015" in n and "50 -> 55" in n for n in er["unverified_notes"])


def test_infinity_edge_cost_conflict_stays_flagged() -> None:
    """Unresolved: patch-note build path sums to 3500, Tencent lists 3400. Not changed silently."""
    ie = _items()["infinity_edge"]
    assert ie["cost"] == 3500
    assert any("conflict" in n.lower() and "3400" in n for n in ie["unverified_notes"])
    assert _equip()["无尽之刃"]["price"] == "3400"


@pytest.mark.parametrize("item_id", ["berserkers_greaves", "gunmetal_greaves", "harmonic_echo"])
def test_project_items_follow_7_3g_not_the_older_tencent_values(item_id: str) -> None:
    stats = _items()[item_id]["stats"]
    expected = {"berserkers_greaves": ("attack_speed", 0.30), "gunmetal_greaves": ("attack_speed", 0.45),
                "harmonic_echo": ("ability_power", 25.0)}[item_id]
    assert stats[expected[0]] == pytest.approx(expected[1])


def test_only_infinity_edge_has_a_price_conflict_among_linked_items() -> None:
    loc = load_localization()
    flagged = sorted(k for k, e in loc.items.items() if any("price differs" in n for n in e.notes))
    assert flagged == ["infinity_edge"]


def test_linked_items_agree_with_official_stats_and_second_pass_with_price() -> None:
    loc = load_localization()
    equip = {e["equipId"]: e for e in _equip().values()}
    items = _items()
    for key, e in loc.items.items():
        if e.status.value != "matched_unverified":
            continue
        assert e.tencent_id in equip and key in items
        if any("second pass" in ev for ev in e.evidence):
            assert equip[e.tencent_id]["price"] == str(items[key]["cost"]), key


def test_outdated_official_descriptions_are_flagged_and_hidden() -> None:
    loc = load_localization()
    outdated = sorted(k for k, e in loc.abilities.items() if e.en_description_outdated)
    assert outdated == ["corki.passive", "corki.w"]
    assert ability_display_description("corki", "passive") is None
    assert ability_display_description("corki", "q")  # unaffected slot still shown
    assert "magic damage" in loc.abilities["corki.passive"].en_description  # official text kept, not rewritten


def test_outdated_flag_requires_reviewed_evidence() -> None:
    with pytest.raises(ValueError, match="outdated"):
        LocalizedEntry(id="x.q", kind="ability", internal_id="x.q", en_name="X", en_description="d",
                       en_description_outdated=True, status="official", source="s", source_version="v",
                       evidence=["only one"])
