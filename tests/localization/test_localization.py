"""English localization layer: coverage, integrity, provenance and integration."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import re

import pytest

from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.localization import (
    LocalizationData,
    LocStatus,
    ability_display_name,
    champion_display_name,
    default_localization,
    load_localization,
)

ROOT = Path(__file__).resolve().parents[2]
TENCENT = ROOT / "data" / "raw" / "tencent_lrlib" / "7.3"
SITE_ROOT = ROOT / "data" / "raw" / "wildrift_site"


@pytest.fixture(scope="module")
def loc() -> LocalizationData:
    data = default_localization()
    assert data is not None
    return data


@pytest.fixture(scope="module")
def game():
    db = load_game_database()
    return db, load_all_kits(expected_patch=db.metadata.patch_version)


def _builder():
    spec = importlib.util.spec_from_file_location("build_localization", ROOT / "scripts" / "build_localization.py")
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


# ---- champions & abilities -------------------------------------------------------------------


def test_every_champion_has_an_official_english_name_and_title(loc, game) -> None:
    db, _ = game
    assert set(loc._by_internal("champions")) == set(db.champions)
    for cid in db.champions:
        e = loc.champion(cid)
        assert e is not None and e.status == LocStatus.OFFICIAL, cid
        assert e.en_name and e.en_title and e.zh_name, cid
    assert loc.champion("ahri").en_name == "Ahri"
    assert loc.champion("ahri").zh_name == "阿狸"
    # Wild Rift-only champion: the project record had a Chinese title, the official site has English.
    assert loc.champion("norra").en_title == "The Portal Mistress"
    assert loc.champion("norra").zh_title == "奇妙远旅"


def test_official_names_are_not_substituted(loc) -> None:
    """Official site text is upper case; only casing may come from elsewhere, never other words."""
    for cid in loc._by_internal("champions"):
        e = loc.champion(cid)
        page = next((SITE_ROOT / "en-us").glob(f"*/champions/{e.evidence[0].split('/champions/')[1].strip('/')}.json"))
        official = json.loads(page.read_text(encoding="utf-8"))["characterMasthead"]
        assert e.en_name.upper() == official["title"].upper(), cid
        assert e.en_title.upper() == official["subtitle"].upper(), cid


def test_every_kit_ability_is_localized_in_slot_order(loc, game) -> None:
    _, kits = game
    assert len(loc.abilities) == 5 * len(loc.champions)
    for cid in kits:
        for slot in ("passive", "q", "w", "e", "r"):
            e = loc.ability(cid, slot)
            assert e is not None and e.status == LocStatus.OFFICIAL and e.en_name and e.en_description, (cid, slot)
    assert [loc.ability("ahri", s).en_name for s in ("passive", "q", "w", "e", "r")] == [
        "Essence Theft", "Orb of Deception", "Fox-Fire", "Charm", "Spirit Rush",
    ]
    assert loc.ability("ahri", "q").zh_name == "欺诈宝珠"


def test_english_and_chinese_ability_text_agree_on_damage_types(loc) -> None:
    """Slot-order cross-check between two independent official sources.

    Neither source labels slots explicitly (the site lists abilities passive, Q, W, E, R; the
    importer has always read Tencent spells in that order). If either order were wrong, the
    damage types named in the EN and ZH text of the same slot would disagree widely.
    """
    en = {"physical": r"physical damage", "magical": r"magic(al)? damage", "true": r"true damage"}
    zh = {"physical": "物理伤害", "magical": "魔法伤害", "true": "真实伤害"}
    compared = disagree = 0
    for e in loc.abilities.values():
        et = {t for t, p in en.items() if re.search(p, (e.en_description or "").lower())}
        zt = {t for t, p in zh.items() if p in (e.zh_description or "")}
        if et and zt:
            compared += 1
            disagree += not (et & zt)
    assert compared >= 180  # 186 slots name a damage type in both texts (2026-12-19 snapshot)
    assert disagree == 1
    flagged = sorted(k for k, e in loc.abilities.items() if any("damage, official ZH" in n for n in e.notes))
    assert flagged == ["corki.passive"]


# ---- items & runes ---------------------------------------------------------------------------


def test_item_localization(loc, game) -> None:
    db, _ = game
    rab = loc.item("rabadons_deathcap")
    assert rab is not None and rab.status == LocStatus.MATCHED_UNVERIFIED
    assert rab.zh_name == "灭世者之帽" and rab.en_name == "Rabadon's Deathcap" and rab.tencent_id == "2145"
    ie = loc.item("infinity_edge")
    assert any("price differs" in n for n in ie.notes)
    for e in loc.items.values():
        if e.internal_id:
            assert e.internal_id in db.items, e.id
        assert e.status != LocStatus.OFFICIAL  # no official English item source exists
    assert {e.internal_id for e in loc.items.values() if e.internal_id} == set(db.items)


def test_rune_localization(loc, game) -> None:
    db, _ = game
    c = loc.rune("conqueror")
    assert c is not None and c.status == LocStatus.MATCHED_UNVERIFIED and c.zh_name == "征服者"
    assert "Keystone_Conqueror" in c.evidence[0]
    for e in loc.runes.values():
        if e.internal_id:
            assert e.internal_id in db.runes, e.id
    assert {e.internal_id for e in loc.runes.values() if e.internal_id} == set(db.runes)


def test_every_official_item_and_rune_record_is_represented(loc) -> None:
    equip = json.loads((TENCENT / "equip" / "equip.js").read_text(encoding="utf-8"))["equipList"]
    runes = json.loads((TENCENT / "rune" / "rune.js").read_text(encoding="utf-8"))["runeList"]
    assert {e["equipId"] for e in equip} == {e.tencent_id for e in loc.items.values() if e.tencent_id}
    assert {r["runeId"] for r in runes} == {e.tencent_id for e in loc.runes.values() if e.tencent_id}


# ---- missing translations, duplicates, invalid mappings -------------------------------------


def test_missing_translations_keep_chinese_and_have_no_english(loc) -> None:
    missing = [e for g in (loc.items, loc.runes) for e in g.values() if e.status == LocStatus.MISSING]
    assert missing
    for e in missing:
        assert e.en_name is None and e.zh_name, e.id
        assert e.display_name() == e.zh_name


def _raw() -> dict[str, object]:
    return json.loads((ROOT / "data" / "localization" / "en_us.json").read_text(encoding="utf-8"))


def test_invented_english_for_a_missing_entry_is_rejected() -> None:
    data = _raw()
    key = next(k for k, e in data["items"].items() if e["status"] == "missing")
    data["items"][key]["en_name"] = "Some Guessed Name"
    with pytest.raises(ValueError, match="must not carry an English name"):
        LocalizationData.model_validate(data)


def test_duplicate_identifiers_are_rejected() -> None:
    data = _raw()
    data["items"]["infinity_edge"]["tencent_id"] = data["items"]["rabadons_deathcap"]["tencent_id"]
    with pytest.raises(ValueError, match="mapped twice"):
        LocalizationData.model_validate(data)
    data = _raw()
    data["runes"]["conqueror"]["internal_id"] = "electrocute"
    with pytest.raises(ValueError, match="mapped twice"):
        LocalizationData.model_validate(data)


def test_invalid_mappings_are_rejected() -> None:
    data = _raw()
    data["abilities"]["ahri.q"]["internal_id"] = "ahri.x"
    with pytest.raises(ValueError, match="champion>.<slot"):
        LocalizationData.model_validate(data)
    data = _raw()
    data["runes"]["conqueror"]["evidence"] = []
    with pytest.raises(ValueError, match="evidence"):
        LocalizationData.model_validate(data)
    data = _raw()
    data["champions"]["ahri"]["kind"] = "item"
    with pytest.raises(ValueError, match="id/kind"):
        LocalizationData.model_validate(data)


# ---- versions, reproducibility, raw preservation ---------------------------------------------


def test_patch_and_source_versions_are_consistent(loc, game) -> None:
    db, _ = game
    assert loc.patch_version == db.metadata.patch_version
    manifest = json.loads((TENCENT / "manifest.json").read_text(encoding="utf-8"))
    assert loc.sources["tencent_lrlib"].version == "+".join(manifest["api_versions"])
    assert loc.sources["wildrift_site"].authority == "official"
    for e in list(loc.champions.values()) + list(loc.abilities.values()):
        assert e.source.startswith("wildrift.leagueoflegends.com"), e.id
    assert not any("Data Dragon" in e.source for g in (loc.champions, loc.abilities, loc.items, loc.runes) for e in g.values())


def test_localization_is_reproducible_from_raw_snapshots() -> None:
    b = _builder()
    built, report = b.build()
    assert b._dump(built) == (ROOT / "data" / "localization" / "en_us.json").read_text(encoding="utf-8")
    assert b._dump(report) == (ROOT / "data" / "verification" / "localization_report.json").read_text(encoding="utf-8")
    assert b.render_markdown(report) == (ROOT / "docs" / "LOCALIZATION_COVERAGE.md").read_text(encoding="utf-8")
    load_localization()  # committed file validates


def test_raw_english_snapshot_matches_its_manifest() -> None:
    manifests = list(SITE_ROOT.glob("*/*/manifest.json"))
    assert manifests
    for m in manifests:
        man = json.loads(m.read_text(encoding="utf-8"))
        for name, meta in man["files"].items():
            body = (m.parent / name).read_bytes()
            assert hashlib.sha256(body).hexdigest() == meta["extract_sha256"], name


def test_raw_chinese_snapshot_is_untouched() -> None:
    man = json.loads((TENCENT / "manifest.json").read_text(encoding="utf-8"))
    for name, meta in man["files"].items():
        assert hashlib.sha256((TENCENT / name).read_bytes()).hexdigest() == meta["sha256"], name


def test_coverage_report_counts_match_the_data(loc) -> None:
    rep = json.loads((ROOT / "data" / "verification" / "localization_report.json").read_text(encoding="utf-8"))
    for group in ("champions", "abilities", "items", "runes"):
        entries = getattr(loc, group)
        assert rep["groups"][group]["total"] == len(entries)
        assert rep["groups"][group]["missing"] == sum(1 for e in entries.values() if e.status == LocStatus.MISSING)


# ---- integration: display only, ids unchanged ------------------------------------------------


def test_display_helpers_fall_back_without_inventing(loc) -> None:
    assert champion_display_name("ahri", "fallback") == "Ahri"
    assert ability_display_name("ahri", "q", "欺诈宝珠") == "Orb of Deception"
    assert champion_display_name("not_a_champion", "Fallback Name") == "Fallback Name"


def test_simulator_events_show_english_names_and_ids_are_unchanged(game) -> None:
    from wr_damage_lab.simulator import parse_combo_string, simulate_generic_combo

    db, kits = game
    sim = simulate_generic_combo(db.get_champion("ahri"), kits["ahri"], parse_combo_string("Q, E"), level=15)
    descs = " ".join(ev.description for ev in sim.events)
    assert "Orb of Deception" in descs and "Charm" in descs
    assert not re.search(r"[\u4e00-\u9fff]", descs)
    assert kits["ahri"].q.name == "欺诈宝珠"  # kit data (mechanics source) is not rewritten


def test_profile_service_carries_the_english_display_name(game) -> None:
    from wr_damage_lab.profiles import ChampionProfileService

    _, kits = game
    prof = ChampionProfileService().profile(kits["norra"])
    assert prof.display_name == "Norra" and prof.display_title == "The Portal Mistress"
