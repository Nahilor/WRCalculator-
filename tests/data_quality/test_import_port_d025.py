"""D-025: parser fixes ported from the 2026-12-20 importer patch, and the parts deliberately not ported."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from wr_damage_lab.champions.generic_kit import ComponentCondition, DamageComponentSpec
from wr_damage_lab.importers import extract_damage_components
from wr_damage_lab.importers.wr_tooltip import normalize_tooltip

ROOT = Path(__file__).resolve().parents[2]


def _kit(cid: str) -> dict:  # type: ignore[type-arg]
    return json.loads((ROOT / "data" / "kits" / f"{cid}.json").read_text(encoding="utf-8"))


def _comps(cid: str, slot: str, key: str = "components") -> list[dict]:  # type: ignore[type-arg]
    return _kit(cid)[slot].get(key, [])


# ---- percent-of-health with per-stat growth (KNOWN_ISSUES D15) ------------------------------------------

def test_percent_growth_block_keeps_flat_and_percent() -> None:
    text = "对其造成50+8%（8%+0.02%额外护甲+0.02%额外魔法抗性）目标最大生命值的物理伤害。"
    comps, _ = extract_damage_components([text], "w")
    assert comps[0]["base_damage"] == [50.0]
    assert comps[0]["target_max_hp_ratio"] == [0.08]
    assert comps[0]["armor_ratio"] == 0.0 and comps[0]["magic_resist_ratio"] == 0.0  # not 0.0002


def test_percent_block_standing_for_the_percentage() -> None:
    norm, notes = normalize_tooltip("造成（2.5%+2%法术强度）目标最大生命值的魔法伤害 。")
    assert "2.5%目标最大生命值" in norm and notes


@pytest.mark.parametrize("cid,slot,base,pct", [("amumu", "w", 25.0, 0.012), ("ksante", "w", 50.0, 0.08),
                                               ("rell", "e", None, 0.055), ("aurora", "passive", None, 0.025)])
def test_real_kits_percent_health_hits(cid: str, slot: str, base: float | None, pct: float) -> None:
    c = _comps(cid, slot)[0]
    assert c["target_max_hp_ratio"][0] == pct
    if base is not None:
        assert c["base_damage"][0] == base
    assert c["ap_ratio"] < 0.01 or c["ap_ratio"] >= 0.1  # no 0.0004-style growth read as a ratio


def test_armour_ratio_placeholder_is_armour() -> None:
    assert _comps("malphite", "e")[0]["armor_ratio"] == 0.4


# ---- bare ratios ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("cid,slot,ap", [("ahri", "q", 0.45), ("ahri", "w", 0.35), ("diana", "q", 0.7), ("singed", "q", 0.3)])
def test_bare_ratio_read_as_ap_only_with_kit_evidence(cid: str, slot: str, ap: float) -> None:
    assert _comps(cid, slot)[0]["ap_ratio"] == ap
    assert any("[inferred]" in n and "read as AP" in n for n in _kit(cid)["unverified_notes"])


def test_bare_ratio_pinned_by_level_one_arithmetic() -> None:
    c = _comps("braum", "q")[0]
    assert c["max_hp_ratio"] == 0.03 and c["ap_ratio"] == 0.0  # 79 = 60 + 3% x 630


def test_bare_ratio_left_unknown_without_evidence() -> None:
    for slot in ("q", "w", "e", "r"):
        c = _comps("leona", slot)[0]
        assert not any(c[k] for k in ("ap_ratio", "bonus_ad_ratio", "bonus_hp_ratio", "max_hp_ratio"))
    assert sum("[unknown]" in n for n in _kit("leona")["unverified_notes"]) == 4


@pytest.mark.parametrize("cid,slot,ratio", [("shen", "e", 0.15), ("maokai", "e", 0.06), ("dr_mundo", "e", 0.05),
                                            ("nunu", "q", 0.05)])
def test_bare_bonus_read_as_bonus_health(cid: str, slot: str, ratio: float) -> None:
    assert _comps(cid, slot)[0]["bonus_hp_ratio"] == ratio


def test_ryze_bare_bonus_is_mana() -> None:
    c = _comps("ryze", "q")[0]
    assert c["mana_ratio"] == 0.02 and c["bonus_hp_ratio"] == 0.0


def test_bare_bonus_not_applied_when_level_one_value_contradicts() -> None:
    for c in _comps("lee_sin", "r") + _comps("lee_sin", "r", "conditional_components"):
        assert c["bonus_hp_ratio"] == 0.0
    assert any("[unknown]" in n and "12%额外" in n for n in _kit("lee_sin")["unverified_notes"])


# ---- own max health ----------------------------------------------------------------------------------

@pytest.mark.parametrize("cid,slot,ratio", [("vladimir", "e", 0.03), ("vladimir", "w", 0.02), ("gnar", "e", 0.06)])
def test_own_max_health_ratio(cid: str, slot: str, ratio: float) -> None:
    c = _comps(cid, slot)[0]
    assert c["max_hp_ratio"] == ratio and c["target_max_hp_ratio"] == []


def test_target_max_health_in_plain_text_stays_target() -> None:
    c = _comps("ornn", "w")[0]
    assert c["target_max_hp_ratio"] == [0.1] and c["max_hp_ratio"] == 0.0


def test_vladimir_patch_overlay_targets_own_health() -> None:
    from wr_damage_lab.data_loader.loader import load_generic_kit

    kit = load_generic_kit("vladimir")
    assert kit.e.components[0].max_hp_ratio == 0.02  # 7.3h: "Max Health Damage Ratio: 3% -> 2%"


# ---- per-rank ratios and stated totals --------------------------------------------------------------

def test_ratio_by_rank_from_official_rank_tooltips() -> None:
    blast = next(c for c in _comps("graves", "q", "conditional_components") if c["base_damage"][0] == 80.0)
    assert blast["ratio_by_rank"]["bonus_ad_ratio"] == [1.1, 1.3, 1.5, 1.7]
    assert _comps("caitlyn", "q")[0]["ratio_by_rank"]


def test_calculator_reads_the_rank_ratio() -> None:
    spec = DamageComponentSpec(bonus_ad_ratio=1.1, ratio_by_rank={"bonus_ad_ratio": [1.1, 1.3, 1.5, 1.7]})
    assert [spec.ratio_at("bonus_ad_ratio", r) for r in (1, 2, 4, 9)] == [1.1, 1.3, 1.7, 1.7]
    assert DamageComponentSpec(ap_ratio=0.5).ratio_at("ap_ratio", 3) == 0.5


def test_per_tick_damage_uses_the_stated_total() -> None:
    r = _kit("fiddlesticks")["r"]
    assert r["components"][0]["base_damage"] == [600.0, 1000.0, 1400.0]
    assert r["components"][0]["ap_ratio"] == 2.0  # 10% AP per tick x 20 ticks
    assert any(c.get("condition") == ComponentCondition.PER_TICK for c in r["conditional_components"])


def test_shyvana_second_hit_is_a_cited_override() -> None:
    q = _comps("shyvana", "q")
    second = next(c for c in q if c["label"] == "q_second_hit")
    assert second["ratio_by_rank"]["total_ad_ratio"] == [0.2, 0.4, 0.6, 0.8]
    overrides = json.loads((ROOT / "data" / "kit_overrides.json").read_text(encoding="utf-8"))
    assert overrides["shyvana"]["q"]["verified"] is False and "hero/10049.js" in overrides["shyvana"]["q"]["source"]


# ---- deliberately not ported ------------------------------------------------------------------------

def test_not_ported_shield_as_damage_and_passive_effects() -> None:
    assert _comps("nunu", "r")[0]["base_damage"][0] == 180.0  # not the 65 shield the patch read
    assert _comps("kalista", "w") == []  # passive mark damage is not cast damage (D14)
    assert _comps("twisted_fate", "e") == []  # every-4th-attack passive (D14)


def test_ability_names_stay_from_wild_rift_data() -> None:
    # The patch replaced names and descriptions with PC League (Data Dragon) text; Wild Rift text is kept.
    assert _kit("ahri")["q"]["name"] == "欺诈宝珠"
    assert "宝珠" in _kit("ahri")["q"]["description"]


def test_every_inference_is_noted() -> None:
    for f in (ROOT / "data" / "kits").glob("*.json"):
        kit = json.loads(f.read_text(encoding="utf-8"))
        for slot in ("passive", "q", "w", "e", "r"):
            for c in kit[slot].get("components", []) + kit[slot].get("conditional_components", []):
                assert not any(k.startswith("_") for k in c), (f.name, slot, c["label"])
        if any(c.get("max_hp_ratio") for s in ("q", "w", "e", "r") for c in kit[s].get("components", [])):
            assert kit["champion_id"] in {"braum", "gnar", "vladimir"}, kit["champion_id"]
