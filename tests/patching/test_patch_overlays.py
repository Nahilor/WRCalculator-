"""Versioned patch overlays (data/patches): DECISIONS D-016, KNOWN_ISSUES D21.

Covers: raw snapshots untouched, application order, no overwrite of later corrections, only
listed fields change, provenance validity, historical reconstruction, visible missing
corrections, and the effective 7.3h values against the official notes.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.data_loader.loader import _read_json, load_patch_provenance
from wr_damage_lab.patching import (
    OverlayAction,
    OverlayEntry,
    PatchConflictError,
    PatchManifest,
    PatchOverlay,
    PatchSet,
    effective_mechanic_parameters,
    get_path,
)

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
TENCENT = DATA / "raw" / "tencent_lrlib" / "7.3"


@pytest.fixture(scope="module")
def ps() -> PatchSet:
    return PatchSet.load(DATA)


@pytest.fixture(scope="module")
def db():  # type: ignore[no-untyped-def]
    return load_game_database()


@pytest.fixture(scope="module")
def kits(db):  # type: ignore[no-untyped-def]
    return load_all_kits(expected_patch=db.metadata.patch_version)


def _baseline_records() -> list[tuple[str, str, dict[str, Any]]]:
    out: list[tuple[str, str, dict[str, Any]]] = []
    for etype, folder in (("champion", "champions"), ("kit", "kits")):
        out += [(etype, f.stem, _read_json(f)) for f in sorted((DATA / folder).glob("*.json"))]  # type: ignore[misc]
    out += [("item", i["id"], i) for i in _read_json(DATA / "items" / "items.json")["items"]]  # type: ignore[index,union-attr]
    out += [("rune", r["id"], r) for r in _read_json(DATA / "runes" / "runes.json")["runes"]]  # type: ignore[index,union-attr]
    params = _read_json(DATA / "mechanics" / "parameters.json")
    out += [("mechanic", k, v) for k, v in params.items() if isinstance(v, dict) and "values" in v]  # type: ignore[misc]
    return out


def _diff(a: Any, b: Any, path: str = "") -> set[str]:
    """Leaf paths where two JSON values differ (lists compared as values)."""
    if isinstance(a, dict) and isinstance(b, dict):
        out: set[str] = set()
        for k in set(a) | set(b):
            out |= _diff(a.get(k), b.get(k), f"{path}.{k}" if path else k)
        return out
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b) and all(isinstance(x, dict) for x in a + b):
        out = set()
        for x, y in zip(a, b):
            label = x.get("label") or x.get("id")
            out |= _diff(x, y, f"{path}[{'label' if 'label' in x else 'id'}={label}]")
        return out
    return set() if a == b else {path}


# ---- 1. raw snapshots stay byte-identical ---------------------------------------------------


def test_raw_tencent_snapshot_is_byte_identical_and_matches_the_baseline_record(ps: PatchSet) -> None:
    man_bytes = (TENCENT / "manifest.json").read_bytes()
    base = ps.manifest.baselines["tencent_lrlib_7.3"]  # type: ignore[union-attr]
    assert hashlib.sha256(man_bytes).hexdigest() == base.snapshot_manifest_sha256
    man = json.loads(man_bytes)
    for name, meta in man["files"].items():
        assert hashlib.sha256((TENCENT / name).read_bytes()).hexdigest() == meta["sha256"], name
    assert base.collected_utc == man["fetched_at_utc"]


# ---- 2/3. order and no overwrite of later corrections ---------------------------------------


def _toy(entries_g: list[dict[str, Any]], entries_h: list[dict[str, Any]], order: list[str] | None = None) -> PatchSet:
    manifest = PatchManifest.model_validate({
        "target_patch": "7.3h", "patch_sequence": ["7.3f", "7.3g", "7.3h"],
        "trusted_source_prefixes": ["https://wildrift.leagueoflegends.com/"],
        "baselines": {
            "b": {"id": "b", "description": "toy", "effective_patch": "7.3f", "effective_patch_evidence": ["toy"]},
            "late": {"id": "late", "description": "toy", "effective_patch": "7.3h", "effective_patch_evidence": ["toy"]},
        },
        "baseline_assignment": {"champion": {"default": "b", "late_champ": "late"}},
        "overlays": ["g", "h"],
    })
    url = "https://wildrift.leagueoflegends.com/x/"
    ovs = {
        "7.3g": PatchOverlay(patch="7.3g", previous_patch="7.3f", published="d", source_url=url, scope="toy scope text",
                             entries=[OverlayEntry.model_validate(e) for e in entries_g]),
        "7.3h": PatchOverlay(patch="7.3h", previous_patch="7.3g", published="d", source_url=url, scope="toy scope text",
                             entries=[OverlayEntry.model_validate(e) for e in entries_h]),
    }
    if order:
        ovs = {k: ovs[k] for k in order}
    return PatchSet(manifest, ovs)


def _set(eid: str, field: str, prev: Any, val: Any) -> dict[str, Any]:
    return {"entity_type": "champion", "entity_id": eid, "field": field, "previous": prev, "value": val,
            "notes_text": "X: a → b", "status": "official_explicit"}


def test_overlays_apply_in_patch_order() -> None:
    ps = _toy([_set("c", "x", 1, 2)], [_set("c", "x", 2, 3)])
    rec, prov = ps.apply("champion", "c", {"x": 1, "patch_version": "7.3f"})
    assert rec == {"x": 3, "patch_version": "7.3h"}
    assert [(c.patch, c.before, c.after) for c in prov.changes] == [("7.3g", 1, 2), ("7.3h", 2, 3)]  # type: ignore[union-attr]
    with pytest.raises(ValueError, match="patch order"):
        _toy([_set("c", "x", 1, 2)], [_set("c", "x", 2, 3)], order=["7.3h", "7.3g"])


def test_an_earlier_patch_cannot_overwrite_a_later_correction() -> None:
    ps = _toy([_set("c", "x", 1, 2)], [_set("c", "x", 2, 3)])
    already_late = {"x": 3}
    with pytest.raises(PatchConflictError, match="expected 1, found 3"):
        PatchSet._apply_entry(already_late, ps.overlays["7.3g"].entries[0], ps.overlays["7.3g"],
                              ps.apply("champion", "c", {"x": 1})[1], forward=True)  # type: ignore[arg-type]
    # A changed baseline (or an entry with a stale 'previous') is rejected, never overwritten.
    with pytest.raises(PatchConflictError):
        ps.apply("champion", "c", {"x": 5})


def test_the_same_field_cannot_be_set_twice_in_one_patch() -> None:
    with pytest.raises(ValueError, match="set twice"):
        _toy([_set("c", "x", 1, 2), _set("c", "x", 2, 3)], [])


# ---- 4. only listed fields change ------------------------------------------------------------


def test_only_listed_fields_change(ps: PatchSet) -> None:
    changed_total = 0
    for etype, eid, rec in _baseline_records():
        eff, prov = ps.apply(etype, eid, rec)
        changed = _diff(rec, eff) - {"patch_version"}
        listed = {c.field for c in prov.changes}  # type: ignore[union-attr]
        assert changed == listed, (etype, eid, changed ^ listed)
        changed_total += len(changed)
    assert changed_total == 28


def test_every_set_entry_is_applied_or_verified(ps: PatchSet) -> None:
    """No overlay entry is silently skipped: forward-applied, or checked against a later baseline."""
    records = {(t, i): r for t, i, r in _baseline_records()}
    applied = {(c.patch, p.entity_type, p.entity_id, c.field) for p in load_patch_provenance().values() for c in p.changes}
    m = ps.manifest
    assert m is not None
    for ov in ps.overlays.values():
        for e in ov.entries:
            if e.action != OverlayAction.SET:
                continue
            assert (e.entity_type, e.entity_id) in records, e.key
            base = m.baseline_for(e.entity_type, e.entity_id)
            if m.order(base.effective_patch) < m.order(ov.patch):
                assert (ov.patch, e.entity_type, e.entity_id, e.field) in applied, e.key
            else:
                assert get_path(records[(e.entity_type, e.entity_id)], e.field) == e.value, e.key  # type: ignore[arg-type]


def test_hand_entered_baselines_hold_every_post_patch_value(ps: PatchSet) -> None:
    conflicts = [c for t, i, r in _baseline_records() for c in ps.baseline_conflicts(t, i, r)]
    assert conflicts == []


# ---- 5. provenance ---------------------------------------------------------------------------


def test_every_entry_has_valid_provenance(ps: PatchSet) -> None:
    m = ps.manifest
    assert m is not None
    for ov in ps.overlays.values():
        assert ov.source_url.startswith("https://wildrift.leagueoflegends.com/en-us/news/game-updates/wild-rift-patch-notes-")
        assert ov.source_url.rstrip("/").endswith(ov.patch.replace(".", "-"))
        for e in ov.entries:
            assert "→" in e.notes_text or e.action != OverlayAction.SET, e.key
            if e.notes_previous is not None and e.notes_previous != e.previous:
                assert e.explanation, e.key


@pytest.mark.parametrize(
    ("entry", "message"),
    [
        ({"previous": None}, "previous and value"),
        ({"status": "official_converted"}, "explanation"),
        ({"notes_previous": 99}, "explain why"),
        ({"status": "documented_only"}, "official_explicit"),
        ({"action": "not_represented", "explanation": None, "status": "documented_only"}, "explanation"),
        ({"entity_type": "system"}, "system entries"),
    ],
)
def test_invalid_entries_are_rejected(entry: dict[str, Any], message: str) -> None:
    base = _set("c", "x", 1, 2)
    base.update(entry)
    with pytest.raises(ValueError, match=message):
        OverlayEntry.model_validate(base)


def test_untrusted_sources_are_rejected() -> None:
    bad = _set("c", "x", 1, 2)
    bad["source_url"] = "https://example.com/fan-site"
    with pytest.raises(ValueError, match="untrusted source"):
        _toy([bad], [])


# ---- 6. historical reconstruction --------------------------------------------------------------


def test_historical_7_3f_matches_the_raw_tencent_values() -> None:
    old = load_game_database(target_patch="7.3f")
    heroes = {json.loads(f.read_text(encoding="utf-8"))["hero"]["heroId"]: json.loads(f.read_text(encoding="utf-8"))["hero"]
              for f in (TENCENT / "hero").glob("*.js")}
    for cid, hid, field, key in [("viego", "10057", "attack_damage", "attack"), ("irelia", "10094", "attack_damage", "attack"),
                                 ("vladimir", "10090", "armor", "armor"), ("fizz", "10086", "armor", "armor"),
                                 ("nocturne", "10151", "attack_damage", "attack")]:
        assert getattr(old.get_champion(cid).base_stats.level_1, field) == int(heroes[hid][key]) / 10000, cid
    assert old.get_champion("viego").patch_version == "7.3f"
    # A hand-entered 7.3h baseline is reconstructed backwards: Hwei 600 -> 630, Berserker's 30% -> 35%.
    assert old.get_champion("hwei").base_stats.level_1.health == 630.0
    assert old.get_item("berserkers_greaves").stats.attack_speed == pytest.approx(0.35)
    assert old.get_item("harmonic_echo").stats.ability_power == 40.0


def test_historical_7_3g_has_7_3g_but_not_7_3h_changes() -> None:
    g = load_game_database(target_patch="7.3g")
    assert g.get_champion("irelia").base_stats.level_1.attack_damage == 62.0  # 7.3g
    assert g.get_champion("viego").base_stats.level_1.attack_damage == 60.0  # changed only in 7.3h
    assert g.get_champion("hwei").base_stats.level_1.health == 630.0
    assert effective_mechanic_parameters(None, "7.3g")["blade_of_the_ruined_king"]["ruined_strike_melee_current_hp"] == 0.08


def test_reverse_then_forward_round_trips(ps: PatchSet) -> None:
    for etype, eid, rec in _baseline_records():
        back, _ = ps.apply(etype, eid, rec, target="7.3f")
        eff, _ = ps.apply(etype, eid, rec)
        if ps.manifest.baseline_for(etype, eid).effective_patch == "7.3f":  # type: ignore[union-attr]
            assert _diff(back, rec) == set(), (etype, eid)
        else:
            fwd = copy.deepcopy(back)
            for patch in ("7.3g", "7.3h"):
                for e in ps.entries_for(patch, etype, eid):
                    if e.action == OverlayAction.SET:
                        PatchSet._apply_entry(fwd, e, ps.overlays[patch], ps.apply(etype, eid, rec)[1], forward=True)  # type: ignore[arg-type]
            assert _diff(fwd, eff) - {"patch_version"} == set(), (etype, eid)


# ---- 7. missing corrections stay identifiable --------------------------------------------------


def test_documented_but_unapplied_changes_are_reported(ps: PatchSet) -> None:
    rep = json.loads((DATA / "verification" / "patch_overlay_report.json").read_text(encoding="utf-8"))
    documented = {(d["patch"], d["entity"], d["notes_text"]) for d in rep["documented_not_applied"]}
    expected = {(ov.patch, f"{e.entity_type}:{e.entity_id}", e.notes_text)
                for ov in ps.overlays.values() for e in ov.entries if e.action != OverlayAction.SET}
    assert documented == expected and len(expected) == 23  # D-029: Guinsoo's Rageblade added, its 7.3g change now applied
    unresolved = [d for d in rep["documented_not_applied"] if d["action"] == "unresolved"]
    assert [d["entity"] for d in unresolved] == ["champion:rek_sai"]
    prov = load_patch_provenance()
    assert any("Final Hour" in e.notes_text for e in prov["kit:vayne"].unapplied)


def test_every_champion_in_the_notes_is_covered(ps: PatchSet) -> None:
    reviewed = {
        "7.3g": {"vayne", "irelia", "garen", "aurora", "smolder", "sylas"},
        "7.3h": {"tryndamere", "fizz", "viego", "lulu", "tristana", "yunara", "nasus", "hwei", "vladimir", "nocturne", "rek_sai"},
    }
    for patch, champs in reviewed.items():
        covered = {e.entity_id for e in ps.overlays[patch].entries if e.entity_type in ("champion", "kit")}
        covered |= {e.entity_id for e in ps.overlays[patch].entries if e.entity_type == "mechanic" and e.entity_id in champs}
        assert covered == champs, (patch, covered ^ champs)


def test_effective_records_state_what_was_not_verified() -> None:
    p = load_patch_provenance()["champion:viego"]
    assert p.baseline_patch == "7.3f" and p.effective_patch == "7.3h"
    assert p.applied_overlays == ["7.3g", "7.3h"]
    assert "carried forward from 7.3f" in (p.unverified_note or "")


def test_report_is_reproducible() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("bpr", ROOT / "scripts" / "build_patch_report.py")
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    report = mod.build()
    # read_text normalises line endings, so a CRLF checkout (git autocrlf) still compares equal.
    assert (DATA / "verification" / "patch_overlay_report.json").read_text(encoding="utf-8") == mod._dump(report)
    assert (ROOT / "docs" / "PATCH_COVERAGE.md").read_text(encoding="utf-8") == mod.render_markdown(report)


# ---- 8. effective 7.3h values ------------------------------------------------------------------


def test_effective_7_3h_values_match_the_official_notes(db, kits) -> None:  # type: ignore[no-untyped-def]
    c = db.get_champion
    assert c("irelia").base_stats.level_1.attack_damage == 62.0
    assert c("viego").base_stats.level_1.attack_damage == 64.0
    assert c("fizz").base_stats.level_1.armor == 34.0
    assert c("vladimir").base_stats.level_1.armor == 34.0
    assert c("nocturne").base_stats.level_1.attack_damage == 56.0
    assert c("nocturne").base_stats.per_level.attack_damage == 4.0
    assert c("tristana").base_stats.per_level.attack_damage == 4.5
    assert c("rek_sai").base_stats.level_1.move_speed == 350.0
    assert c("hwei").base_stats.level_1.health == 600.0
    assert all(ch.patch_version == "7.3h" for ch in db.champions.values())
    assert kits["irelia"].q.cooldown == [8.0, 7.0, 6.0, 5.0]
    assert kits["garen"].e.components[0].base_damage == [10.0, 13.0, 16.0, 19.0]
    assert kits["garen"].e.components[0].total_ad_ratio == pytest.approx(0.30)
    assert kits["smolder"].w.cooldown == [13.0, 12.0, 11.0, 10.0]
    assert kits["smolder"].e.cooldown == [22.0, 19.0, 16.0, 13.0]
    assert kits["tryndamere"].q.cooldown == [10.5]
    assert kits["fizz"].w.cooldown == [8.0, 7.0, 6.0, 5.0]
    assert kits["fizz"].r.components[0].base_damage == [175.0, 275.0, 375.0]
    assert kits["lulu"].q.components[0].base_damage == [60.0, 105.0, 150.0, 195.0]
    assert kits["lulu"].q.components[0].ap_ratio == pytest.approx(0.50)
    assert kits["lulu"].e.cooldown == [10.0, 9.5, 9.0, 8.5]
    # D-025: the 3% -> 2% is Vladimir's own max health (7.3 tooltip: 49 = 30 + 3% x 630), not the target's.
    assert kits["vladimir"].e.components[0].max_hp_ratio == 0.02
    assert kits["vladimir"].e.components[0].target_max_hp_ratio == []
    assert kits["nocturne"].r.components[0].bonus_ad_ratio == pytest.approx(1.1)
    assert kits["rek_sai"].q.cooldown == [3.5, 3.0, 2.5, 2.0]
    r = kits["rek_sai"].r.components[0]
    assert (r.base_damage, r.bonus_ad_ratio, r.target_max_hp_ratio) == ([175.0, 275.0, 375.0], pytest.approx(1.1), [0.15, 0.20, 0.25])
    assert all(k.patch_version == "7.3h" for k in kits.values())
    p = effective_mechanic_parameters()
    assert p["vayne"]["silver_bolts_max_hp_ratio"] == [0.055, 0.07, 0.085, 0.10]
    assert p["garen"]["judgment_armor_shred"] == 0.15
    assert p["absolute_focus"] == {"hp_threshold": 0.70, "ad_range": [2.0, 18.0], "ap_range": [3.3, 30.0]}
    assert p["blade_of_the_ruined_king"]["ruined_strike_melee_current_hp"] == 0.09


def test_unaffected_values_are_carried_from_the_baseline(db) -> None:  # type: ignore[no-untyped-def]
    raw = _read_json(DATA / "champions" / "ahri.json")
    assert db.get_champion("ahri").base_stats.level_1.attack_damage == raw["base_stats"]["level_1"]["attack_damage"]  # type: ignore[index]
    assert raw["patch_version"] == "7.3f" and db.get_champion("ahri").patch_version == "7.3h"
