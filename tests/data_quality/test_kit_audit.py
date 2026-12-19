"""Kit data-quality audit: detectors, roster ratchet, importer fix, and confidence integration."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from wr_damage_lab.champions import TargetProfile, mechanic_for_champion
from wr_damage_lab.champions.generic_kit import GenericChampionKitDefinition
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.data_quality import (
    IssueSeverity,
    KitIssueCode,
    audit_all_kits,
    audit_kit,
    damage_types_in_text,
)
from wr_damage_lab.models import ConfidenceLevel
from wr_damage_lab.simulator import simulate_generic_timed_fight

ROOT = Path(__file__).resolve().parents[2]
REPORT_JSON = ROOT / "data" / "verification" / "kit_quality_report.json"


@pytest.fixture(scope="module")
def roster():
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    report = audit_all_kits(kits, db.champions, patch_version=db.metadata.patch_version)
    return db, kits, report


def _ability(slot: str, description: str, components: list[dict], **kw) -> dict:
    return {
        "id": f"t_{slot}",
        "name": kw.pop("name", f"Test {slot.upper()}"),
        "slot": slot,
        "max_rank": 1 if slot == "passive" else (3 if slot == "r" else 4),
        "cooldown": kw.pop("cooldown", [0.0] if slot == "passive" else [8.0]),
        "mana_cost": kw.pop("mana_cost", [0.0] if slot == "passive" else [50.0]),
        "cast_time": kw.pop("cast_time", 0.0 if slot == "passive" else 0.3),
        "components": components,
        "description": description,
        **kw,
    }


def _kit(**overrides: dict) -> GenericChampionKitDefinition:
    clean_comp = {"label": "x", "damage_type": "magical", "base_damage": [50, 80, 110, 140], "ap_ratio": 0.5}
    slots = {
        "passive": _ability("passive", "", []),
        "q": _ability("q", "造成50魔法伤害。", [clean_comp]),
        "w": _ability("w", "提升移动速度。", []),
        "e": _ability("e", "造成50魔法伤害。", [clean_comp]),
        "r": _ability("r", "造成50魔法伤害。", [{**clean_comp, "base_damage": [100, 200, 300]}]),
    }
    slots.update(overrides)
    return GenericChampionKitDefinition.model_validate(
        {"champion_id": "test_champ", "patch_version": "7.3h", "archetype": "mage", **slots}
    )


# ---------------------------------------------------------------- detectors


def test_damage_types_in_text_orders_by_first_dealt_and_ignores_shields() -> None:
    ahri_q = "放出宝珠，沿途造成40魔法伤害，随后回收宝珠，返程造成40真实伤害。"
    assert damage_types_in_text(ahri_q) == ["magical", "true"]
    shield = "被动：将获得一个可吸收51魔法伤害的护盾。主动：造成80物理伤害"
    assert damage_types_in_text(shield) == ["physical"]
    assert damage_types_in_text("所受物理伤害减少1。主动：造成90魔法伤害") == ["magical"]
    assert damage_types_in_text("提升移动速度。") == []


def test_clean_kit_has_no_errors_or_warnings() -> None:
    audit = audit_kit(_kit())
    assert audit.kit_kind == "generic"
    assert audit.error_count == 0 and audit.warning_count == 0
    assert audit.confidence == ConfidenceLevel.MEDIUM  # imported kits never reach HIGH


def test_detects_each_error_class() -> None:
    mixed = _ability(
        "q",
        "沿途造成40魔法伤害，返程造成40真实伤害。",
        [{"label": "q", "damage_type": "true", "base_damage": [40, 75, 110, 145], "ap_ratio": 0.3}],
    )
    mismatch = _ability(
        "e", "造成80物理伤害。", [{"label": "e", "damage_type": "magical", "base_damage": [80], "ap_ratio": 0.4}]
    )
    missing = _ability("w", "造成60魔法伤害。", [])
    audit = audit_kit(_kit(q=mixed, e=mismatch, w=missing))
    codes = {(i.slot, i.code) for i in audit.issues}
    assert ("q", KitIssueCode.MIXED_DAMAGE_TYPES_COLLAPSED) in codes
    assert ("e", KitIssueCode.DAMAGE_TYPE_MISMATCH) in codes
    assert ("w", KitIssueCode.DAMAGE_DESCRIBED_NO_COMPONENT) in codes
    assert audit.error_count == 3
    assert audit.confidence == ConfidenceLevel.LOW


def test_detects_warning_and_info_classes() -> None:
    flat = _ability("q", "造成50魔法伤害。", [{"label": "q", "damage_type": "magical", "base_damage": [50, 80]}])
    no_cd = _ability("e", "造成50魔法伤害。", [{"label": "e", "damage_type": "magical", "base_damage": [50], "ap_ratio": 0.2}], cooldown=[0.0])
    cn_name = _ability("w", "提升移动速度。", [], name="欺诈宝珠", cast_time=0.25)
    audit = audit_kit(_kit(q=flat, e=no_cd, w=cn_name))
    codes = {i.code for i in audit.issues}
    assert KitIssueCode.NO_SCALING_RATIO in codes
    assert KitIssueCode.RANK_LENGTH_MISMATCH in codes  # 2 base values for 4 ranks
    assert KitIssueCode.ZERO_COOLDOWN_ACTIVE in codes
    assert KitIssueCode.NON_ENGLISH_NAME in codes
    assert audit.error_count == 0


def test_mana_placeholder_flag_depends_on_resource_type() -> None:
    zero_mana = {s: _ability(s, "造成50魔法伤害。", [{"label": s, "damage_type": "magical", "base_damage": [50], "ap_ratio": 0.3}], mana_cost=[0.0]) for s in ("q", "w", "e", "r")}
    kit = _kit(**zero_mana)

    class _Champ:
        def __init__(self, resource: str) -> None:
            self.resource_type = resource
            self.id = "test_champ"

    assert any(i.code == KitIssueCode.MANA_COST_MISSING for i in audit_kit(kit, _Champ("mana")).issues)
    assert not any(i.code == KitIssueCode.MANA_COST_MISSING for i in audit_kit(kit, _Champ("energy")).issues)


def test_plugin_downgrades_only_passive_no_component() -> None:
    passive = _ability("passive", "普攻造成额外7%最大生命值的魔法伤害。", [])
    without = audit_kit(_kit(passive=passive))
    with_plugin = audit_kit(_kit(passive=passive), has_mechanic_plugin=True)
    assert without.error_count == 1
    assert with_plugin.error_count == 0 and with_plugin.warning_count == 1


# ---------------------------------------------------------------- roster


def test_dedicated_kits_are_not_text_audited(roster) -> None:
    _, _, report = roster
    audits = report.by_champion()
    for cid in ("yone", "hwei"):
        assert audits[cid].kit_kind == "dedicated"
        assert audits[cid].issues == []
        assert audits[cid].confidence == ConfidenceLevel.HIGH


def test_known_ahri_q_import_error_is_flagged_and_fixed(roster) -> None:
    """Ahri Q: magic outbound + true on return. M1 detected the collapsed pre-M2 kit (one *true*
    component); since M2 the clause parser models both clauses, so the audit is clean for Q."""
    _, kits, report = roster
    ahri_kit = kits["ahri"]
    assert [c.damage_type.value for c in ahri_kit.q.components] == ["magical", "true"]
    assert "返程造成40真实伤害" in ahri_kit.q.components[1].source_text
    ahri = report.by_champion()["ahri"]
    assert not any(i.slot == "q" and i.code == KitIssueCode.MIXED_DAMAGE_TYPES_COLLAPSED for i in ahri.issues)

    # The detector still catches the pre-M2 shape of the same real kit.
    old_q = ahri_kit.q.model_copy(
        update={
            "components": [ahri_kit.q.components[1]],  # the single true component the old importer kept
            "conditional_components": [],
        }
    )
    old_kit = ahri_kit.model_copy(update={"q": old_q})
    old_audit = audit_kit(old_kit)
    assert any(i.slot == "q" and i.code == KitIssueCode.MIXED_DAMAGE_TYPES_COLLAPSED for i in old_audit.issues)
    assert old_audit.confidence == ConfidenceLevel.LOW


def test_roster_counts_never_exceed_committed_report(roster) -> None:
    """Ratchet: data-quality findings may shrink but must not silently grow.

    If you fixed kit data, regenerate with `python scripts/audit_kit_data.py`.
    If a count grew, a data or importer change introduced new defects.
    """
    _, _, report = roster
    committed = json.loads(REPORT_JSON.read_text(encoding="utf-8"))
    assert committed["kits_audited"] == report.kits_audited == 144
    grew = {
        code: (committed["issue_counts"].get(code, 0), n)
        for code, n in report.issue_counts.items()
        if n > committed["issue_counts"].get(code, 0)
    }
    assert not grew, f"Kit data-quality regressions (committed, current): {grew}"


# ---------------------------------------------------------------- integration


def test_simulation_confidence_report_includes_kit_quality(roster) -> None:
    db, kits, report = roster
    target = TargetProfile(max_hp=2200.0, armor=80.0, magic_resist=50.0)
    # Ahri with her pre-M2 (collapsed, true-only) Q: a real defect shape that stays available
    # even when every committed kit is clean.
    ahri = kits["ahri"]
    broken = ahri.model_copy(
        update={"q": ahri.q.model_copy(update={"components": [ahri.q.components[1]], "conditional_components": []})}
    )
    sim = simulate_generic_timed_fight(db.get_champion("ahri"), broken, 4.0, target=target)
    assert sim.verification is not None
    comp = {c.component: c for c in sim.verification.components}["Ability kit data quality"]
    assert comp.confidence == ConfidenceLevel.LOW
    assert sim.verification.overall_confidence == ConfidenceLevel.LOW
    assert any("Kit data (Q)" in w for w in sim.verification.unverified_warnings)

    clean_id = next(
        cid
        for cid, a in report.by_champion().items()
        if a.kit_kind == "generic"
        and a.error_count == 0
        and type(mechanic_for_champion(cid)).__name__ == "NoSpecialMechanic"
    )
    clean = simulate_generic_timed_fight(db.get_champion(clean_id), kits[clean_id], 4.0, target=target)
    assert clean.verification is not None
    assert clean.verification.overall_confidence == ConfidenceLevel.MEDIUM


def test_importer_damage_type_fix_offline() -> None:
    spec = importlib.util.spec_from_file_location("wr_importer", ROOT / "scripts" / "import_wr_champions.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # must not require network or `requests`
    assert mod._detect_damage_type("沿途造成40魔法伤害，返程造成40真实伤害。") == "magical"
    assert mod._detect_damage_type("造成300真实伤害。") == "true"
    assert mod._detect_damage_type("提升移动速度。") == "physical"


def test_importer_preserves_previous_versions(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location("wr_importer2", ROOT / "scripts" / "import_wr_champions.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    kits_dir = tmp_path / "kits"
    kits_dir.mkdir()
    target = kits_dir / "ahri.json"
    target.write_text('{"old": true}', encoding="utf-8")
    history = tmp_path / "history"
    assert mod._preserve_previous(target, '{"old": true}', history) is False  # unchanged -> no copy
    assert mod._preserve_previous(target, '{"new": true}', history) is True
    assert (history / "kits" / "ahri.json").read_text(encoding="utf-8") == '{"old": true}'

    target.write_text('{"verification_status": "verified"}', encoding="utf-8")
    assert mod._is_hand_verified_kit(target) is True
