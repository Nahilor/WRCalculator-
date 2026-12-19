"""Offline tests for the clause-level tooltip parser and the reproducible import (M2).

All tooltip strings come from the official Tencent Wild Rift lrlib responses committed under
``data/raw/tencent_lrlib/7.3`` (the same strings each kit quotes in ``source_text``). No network.
"""

from __future__ import annotations

import importlib.util
import json
import re
from functools import lru_cache
from pathlib import Path

import pytest

from wr_damage_lab.champions.generic_kit import ComponentCondition, GenericChampionKitDefinition
from wr_damage_lab.importers import extract_damage_components, find_damage_clauses, parse_mana_costs

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw" / "tencent_lrlib" / "7.3"
KIT_DIR = ROOT / "data" / "kits"
SLOTS = ("passive", "q", "w", "e", "r")


@lru_cache(maxsize=None)
def _raw_hero(cid: str) -> dict:
    kit = json.loads((KIT_DIR / f"{cid}.json").read_text(encoding="utf-8"))
    (hero_id,) = {m for s in kit["sources"] for m in re.findall(r"hero/(\d+)\.js", s)}
    return json.loads((RAW_DIR / "hero" / f"{hero_id}.js").read_text(encoding="utf-8"))


def _spell(cid: str, slot: str) -> dict:
    return _raw_hero(cid)["spells"][SLOTS.index(slot)]


def _vari(spell: dict) -> dict[str, str]:
    return {spell[f"variType{i}"]: spell[f"variValue{i}"] for i in range(1, 21) if spell.get(f"variType{i}")}


def _parse(cid: str, slot: str):
    sp = _spell(cid, slot)
    return extract_damage_components(list(sp["detail"]), slot, _vari(sp))


# ------------------------------------------------------------------ clause-level behaviour


def test_ahri_q_outbound_magic_and_return_true_are_both_dealt() -> None:
    text = "放出宝珠，沿途造成40魔法伤害（40+45%），随后回收宝珠，返程造成40真实伤害（40+45%）。"
    assert [(c.damage_type, c.value) for c in find_damage_clauses(text)] == [("magical", 40.0), ("true", 40.0)]
    comps, cond = _parse("ahri", "q")
    assert [c["damage_type"] for c in comps] == ["magical", "true"]
    assert all(c["base_damage"] == [40.0, 75.0, 110.0, 145.0] for c in comps)
    # "45%" names no stat, so no AP ratio is invented (left to the no_scaling_ratio warning).
    assert all(c["ap_ratio"] == 0.0 for c in comps)
    assert cond == []


def test_fizz_q_magic_and_physical_in_one_hit() -> None:
    comps, _ = _parse("fizz", "q")
    assert [(c["damage_type"], c["base_damage"][:1]) for c in comps] == [("magical", [20.0]), ("physical", [])]
    assert comps[0]["ap_ratio"] == 0.6
    assert comps[1]["total_ad_ratio"] == 1.0  # "58物理伤害（100%攻击力）"


def test_pantheon_r_takes_type_from_the_clause_its_numbers_come_from() -> None:
    """M1's first-mentioned-type rule would label the 300 (+100% AP) landing damage *physical*."""
    comps, cond = _parse("pantheon", "r")
    assert comps[0]["damage_type"] == "magical"
    assert comps[0]["base_damage"] == [300.0, 500.0, 700.0]
    assert comps[0]["ap_ratio"] == 1.0
    # The spear (40 physical) is in a separate sentence: recorded, not summed.
    assert [(c["damage_type"], c["condition"]) for c in cond] == [("physical", ComponentCondition.UNCLASSIFIED)]


def test_shields_are_not_damage() -> None:
    """Morgana E and Kassadin's passive *absorb* magic damage; the old importer modelled them as damage."""
    for cid, slot in (("morgana", "e"), ("kassadin", "passive")):
        assert _parse(cid, slot) == ([], []), (cid, slot)


def test_passive_section_of_an_active_is_not_cast_damage() -> None:
    comps, cond = _parse("blitzcrank", "r")
    assert comps[0]["base_damage"] == [275.0, 400.0, 525.0]  # 主动 part
    assert [(c["base_damage"], c["condition"]) for c in cond] == [
        ([40.0, 80.0, 120.0], ComponentCondition.PASSIVE_EFFECT)
    ]
    # Kalista W deals damage only through its passive part: casting W deals none.
    comps, cond = _parse("kalista", "w")
    assert comps == [] and {c["condition"] for c in cond} == {ComponentCondition.PASSIVE_EFFECT}


def test_ratio_only_blocks_do_not_become_base_damage() -> None:
    """The old regex read "130%攻击力" as base damage 13 (Camille Q had base 13/14/15/16)."""
    comps, _ = _parse("camille", "q")
    assert comps[0]["base_damage"] == []
    assert comps[0]["total_ad_ratio"] == 1.3
    assert comps[0]["damage_type"] == "physical"


def test_missing_hp_amplifier_is_read_from_the_tooltip() -> None:
    """Kog'Maw R: "基于目标已损失生命值，提升此技能0% ~ 50%的伤害" -> up to x1.5."""
    comps, cond = _parse("kog_maw", "r")
    assert comps[0]["max_missing_hp_multiplier"] == 1.5
    assert comps[0]["target_missing_hp_ratio"] == 0.0
    assert any(c["condition"] == ComponentCondition.CONDITIONAL for c in cond)  # "<40% HP: 160 ..."


def test_same_type_alternatives_are_not_summed() -> None:
    """Zed Q: 70 to the first target, 49 to others. Summing both would double count."""
    comps, cond = _parse("zed", "q")
    assert len(comps) == 1 and comps[0]["base_damage"][0] == 70.0
    assert cond and cond[0]["base_damage"][0] == 49.0


def test_minion_only_values_are_tagged() -> None:
    comps, cond = _parse("chogath", "r")
    assert comps[0]["base_damage"][0] == 300.0
    assert ("true", ComponentCondition.NON_CHAMPION) in {(c["damage_type"], c["condition"]) for c in cond}


def test_components_without_numbers_are_never_emitted() -> None:
    """Zed passive: "相当于其7%（随等级成长）最大生命值的额外魔法伤害" has no parseable number in this form;
    a zero placeholder would only hide the gap from the audit."""
    comps, cond = _parse("zed", "passive")
    for c in comps + cond:
        assert any(b > 0 for b in c["base_damage"]) or c["target_max_hp_ratio"] or any(
            c[k] for k in ("total_ad_ratio", "bonus_ad_ratio", "ap_ratio", "target_current_hp_ratio")
        )


def test_mana_costs_come_from_the_api() -> None:
    lux_q = _spell("lux", "q")
    assert parse_mana_costs(lux_q, 4) == [45.0, 50.0, 55.0, 60.0]
    assert parse_mana_costs({"costtype": "None", "costvalue": "0"}, 4) is None
    assert parse_mana_costs({"costtype": "MP", "costvalue": "30"}, 4) == [30.0]


# ------------------------------------------------------------------ roster-wide guarantees


def _generated_kits() -> list[str]:
    out = []
    for p in sorted(KIT_DIR.glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        if "q" in d and isinstance(d["q"], dict) and "components" in d["q"] and d.get("verification_status") != "verified":
            out.append(p.stem)
    return out


def test_every_component_quotes_its_official_tooltip() -> None:
    """Provenance: each imported component's source_text occurs verbatim in that champion's API record."""
    checked = 0
    for cid in _generated_kits():
        raw_text = json.dumps(_raw_hero(cid), ensure_ascii=False)
        kit = GenericChampionKitDefinition.model_validate_json((KIT_DIR / f"{cid}.json").read_text(encoding="utf-8"))
        for slot in SLOTS:
            ab = getattr(kit, slot)
            for comp in ab.components + ab.conditional_components:
                assert comp.source_text, f"{cid}.{slot} {comp.label} has no source_text"
                assert comp.source_text in raw_text, f"{cid}.{slot}: {comp.source_text!r} not in API record"
                checked += 1
    assert checked > 500


def _load_importer():
    spec = importlib.util.spec_from_file_location("wr_importer_build", ROOT / "scripts" / "import_wr_champions.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_committed_kits_are_reproducible_from_the_raw_snapshot(tmp_path: Path) -> None:
    """Rebuilding offline from data/raw + data/kit_overrides.json yields exactly the committed data."""
    mod = _load_importer()
    mod.build(RAW_DIR, out_root=tmp_path, icon_dir=None, download_icons=False)
    for cid in _generated_kits():
        built = json.loads((tmp_path / "kits" / f"{cid}.json").read_text(encoding="utf-8"))
        committed = json.loads((KIT_DIR / f"{cid}.json").read_text(encoding="utf-8"))
        assert built == committed, f"data/kits/{cid}.json differs from a rebuild; re-run the importer"
    for p in (tmp_path / "champions").glob("*.json"):
        assert json.loads(p.read_text(encoding="utf-8")) == json.loads(
            (ROOT / "data" / "champions" / p.name).read_text(encoding="utf-8")
        ), p.name


def test_overrides_must_cite_reason_source_and_the_right_hero(tmp_path: Path) -> None:
    mod = _load_importer()
    bad = tmp_path / "o.json"
    bad.write_text(json.dumps({"sett": {"w": {"fields": {}, "reason": "x"}}}), encoding="utf-8")
    with pytest.raises(ValueError, match="required"):
        mod.load_overrides(bad)
    kit = {"champion_id": "sett", "sources": ["Tencent Official Wild Rift API hero/10068.js (version 7.3)"], "w": {}}
    with pytest.raises(ValueError, match="cites hero"):
        mod.apply_overrides(kit, {"w": {"fields": {}, "reason": "r", "source": "hero/10132.js"}})


def test_damage_reference_wording_is_not_a_damage_clause() -> None:
    """Singed R deals no damage: "造成的魔法伤害附带…重伤" refers to damage dealt by other abilities."""
    from wr_damage_lab.data_quality import damage_types_in_text

    text = _spell("singed", "r")["detail"][0]
    assert damage_types_in_text(text) == []
    assert find_damage_clauses(text) == []


def test_cited_overrides_append_conditional_components() -> None:
    """Derived clauses from data/kit_overrides.json are typed, sourced and never summed."""
    kit = GenericChampionKitDefinition.model_validate_json((KIT_DIR / "rek_sai.json").read_text(encoding="utf-8"))
    full_fury = [c for c in kit.e.conditional_components if c.label == "e_true_full_fury"]
    assert len(full_fury) == 1 and full_fury[0].damage_type.value == "true"
    assert full_fury[0].base_damage == [120.0, 165.0, 210.0, 255.0]  # 1.5 x tooltip 80/110/140/170
    assert [c.damage_type.value for c in kit.e.components] == ["physical"]
    assert any("Manual override (unverified) E" in n for n in kit.unverified_notes)


def test_plugin_declared_damage_types_count_as_modelled() -> None:
    from wr_damage_lab.data_quality import KitIssueCode, audit_kit

    kit = GenericChampionKitDefinition.model_validate_json((KIT_DIR / "camille.json").read_text(encoding="utf-8"))
    codes = {(i.slot, i.code) for i in audit_kit(kit).issues}
    assert ("q", KitIssueCode.MIXED_DAMAGE_TYPES_COLLAPSED) in codes  # true damage not in the kit itself
    codes = {(i.slot, i.code) for i in audit_kit(kit, plugin_damage_types={"q": {"true"}}).issues}
    assert ("q", KitIssueCode.MIXED_DAMAGE_TYPES_COLLAPSED) not in codes


def test_raw_snapshot_files_match_manifest_including_items_and_runes() -> None:
    """Every snapshot file (heroes, items, runes) is the exact byte stream recorded in the manifest."""
    import hashlib

    raw_dir = RAW_DIR
    manifest = json.loads((raw_dir / "manifest.json").read_text(encoding="utf-8"))
    files = manifest["files"]
    assert {"equip/equip.js", "rune/rune.js"} <= set(files)
    for name, meta in files.items():
        assert hashlib.sha256((raw_dir / name).read_bytes()).hexdigest() == meta["sha256"], name
    equip = json.loads((raw_dir / "equip/equip.js").read_text(encoding="utf-8"))
    rune = json.loads((raw_dir / "rune/rune.js").read_text(encoding="utf-8"))
    assert len(equip["equipList"]) > 100 and len(rune["runeList"]) > 40
    assert equip["version"] in manifest["api_versions"] and rune["version"] in manifest["api_versions"]
