"""M4.2 Part 1: ability-level trait records, review validation, resolution and aggregation (D-019)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from wr_damage_lab.draft import load_draft_traits
from wr_damage_lab.draft.abilities import (
    SLOTS,
    TRAITS,
    TraitStatus,
    _resolve,
    champion_ability_summary,
    load_ability_records,
    load_reviews,
    official_texts,
    validate_reviews,
)

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def records():  # type: ignore[no-untyped-def]
    return load_ability_records()


def _load_script(name: str):  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


# ---- review files -----------------------------------------------------------------------------


def test_committed_reviews_are_consistent_and_quote_official_text() -> None:
    assert validate_reviews() == []


def test_every_ability_is_reviewed_for_crowd_control_and_mobility(records) -> None:  # type: ignore[no-untyped-def]
    assert len(records) == 144
    for cid, c in records.items():
        assert set(c) == set(SLOTS), cid
        for r in c.values():
            assert r.reviewed("hard_cc") and r.reviewed("mobility"), r.ability_id


def _write_batch(tmp_path: Path, reviews: dict[str, object]) -> Path:
    d = tmp_path / "reviews"
    d.mkdir()
    (d / "x.json").write_text(json.dumps({
        "batch": "t", "patch_reviewed": "7.3h", "reviewed_on": "2026-12-19", "reviewer": "test",
        "scope": ["hard_cc", "mobility"], "reviews": reviews}, ensure_ascii=False), encoding="utf-8")
    return d


def test_validator_rejects_a_fabricated_excerpt(tmp_path: Path) -> None:
    d = _write_batch(tmp_path, {"garen.q": {"traits": {"stun": "reliable"}, "evidence": ["Garen stuns everyone forever."],
                                            "rationale": "made up"}})
    problems = validate_reviews(d)
    assert any("excerpt not found" in p for p in problems)
    assert any("derived silence is in scope but neither kept nor rejected" in p for p in problems)


def test_validator_rejects_unknown_traits_bad_qualifiers_and_missing_evidence(tmp_path: Path) -> None:
    d = _write_batch(tmp_path, {
        "garen.q": {"traits": {"silence": "sometimes", "petrify": "reliable"}, "rationale": "x"},
        "lux.q": {"traits": {"root": "skillshot"}, "rejects": {"stun": "never derived"}, "rationale": "x"},
    })
    problems = validate_reviews(d)
    assert any("qualifier 'sometimes'" in p for p in problems)
    assert any("unknown trait 'petrify'" in p for p in problems)
    assert any("presence traits need at least one official excerpt" in p for p in problems)
    assert any("rejects stun, which no keyword derived" in p for p in problems)


def test_reviews_record_patch_reviewer_and_rationale() -> None:
    for aid, (rec, header) in load_reviews().items():
        assert header["patch_reviewed"] == "7.3h", aid
        assert "not yet confirmed by a human" in str(header["reviewer"]), aid
        assert str(rec["rationale"]).strip(), aid


# ---- resolution -------------------------------------------------------------------------------


def test_reviewed_traits_override_derived_and_keep_the_disagreement(records) -> None:  # type: ignore[no-untyped-def]
    aatrox_r = records["aatrox"]["r"]
    assert not aatrox_r.has("fear")  # derived (zh + en) but fears minions only
    d = next(x for x in aatrox_r.discrepancies if x.trait == "fear")
    assert d.kind == "rejected_derived" and "minions" in d.detail
    camille_e = records["camille"]["e"]
    assert camille_e.get("stun").status == TraitStatus.VERIFIED  # type: ignore[union-attr]
    assert not camille_e.has("pull")  # the hook pulls Camille herself
    assert any(x.trait == "knockup" and "Official sources disagree" in x.detail for x in camille_e.discrepancies)


def test_review_finds_crowd_control_the_keywords_missed(records) -> None:  # type: ignore[no-untyped-def]
    diana_r = records["diana"]["r"]
    assert diana_r.get("pull").status == TraitStatus.VERIFIED  # type: ignore[union-attr]
    assert any(d.kind == "review_only" and d.trait == "pull" for d in diana_r.discrepancies)
    assert records["thresh"]["e"].has("knockback")


def test_unreviewed_families_stay_derived_and_unknown_is_not_negative(records) -> None:  # type: ignore[no-untyped-def]
    janna_e = records["janna"]["e"]  # shield: defense family is not reviewed
    shield = janna_e.get("shield")
    assert shield is not None and shield.status == TraitStatus.DERIVED
    # Without a review the absence of CC is only a derived (keyword) absence, never a verified one.
    raw = json.loads((ROOT / "data" / "draft" / "champion_traits.json").read_text(encoding="utf-8"))["champions"]
    texts = official_texts()
    bare = {s: _resolve(f"kog_maw.{s}", raw["kog_maw"]["abilities"][s], None, texts[f"kog_maw.{s}"]["name"]) for s in SLOTS}
    assert champion_ability_summary(bare).hard_cc_status == TraitStatus.DERIVED
    reviewed = champion_ability_summary(records["kog_maw"])
    assert reviewed.hard_cc_abilities == 0 and reviewed.hard_cc_status == TraitStatus.VERIFIED


def test_one_ability_can_carry_several_traits_and_several_cc_types(records) -> None:  # type: ignore[no-untyped-def]
    assert {t.trait for t in records["nautilus"]["r"].hard_cc} == {"stun", "knockup"}
    assert {t.trait for t in records["hwei"]["e"].hard_cc} == {"fear", "root", "pull"}
    alistar_w = records["alistar"]["w"]
    assert {"knockback", "dash", "engage", "gap_closer", "peel"} <= {t.trait for t in alistar_w.traits}


def test_conditional_crowd_control_is_weighted_below_reliable(records) -> None:  # type: ignore[no-untyped-def]
    assert records["aatrox"]["q"].get("knockup").qualifier == "conditional"  # type: ignore[union-attr]
    assert records["leona"]["q"].get("stun").qualifier == "reliable"  # type: ignore[union-attr]
    aatrox = champion_ability_summary(records["aatrox"])
    assert aatrox.hard_cc_abilities == 2 and aatrox.hard_cc_weighted == pytest.approx(1.0)


def test_a_dash_is_not_automatically_an_engage_tool(records) -> None:  # type: ignore[no-untyped-def]
    for aid in ("aatrox.e", "ezreal.e", "lucian.e", "graves.e", "riven.e"):
        cid, slot = aid.split(".")
        r = records[cid][slot]
        assert (r.has("dash") or r.has("blink")) and not r.has("engage"), aid
    assert records["malphite"]["r"].has("engage")


def test_role_judgements_are_always_assumed(records) -> None:  # type: ignore[no-untyped-def]
    for c in records.values():
        for r in c.values():
            for t in r.traits:
                if TRAITS[t.trait].judgement and r.review is not None:
                    assert t.status == TraitStatus.ASSUMED, (r.ability_id, t.trait)
                if t.status == TraitStatus.VERIFIED:
                    assert r.review is not None and r.review.evidence, r.ability_id


# ---- aggregation ------------------------------------------------------------------------------


def test_champion_traits_are_aggregated_from_ability_records(records) -> None:  # type: ignore[no-untyped-def]
    traits = load_draft_traits()
    for cid, c in records.items():
        s = champion_ability_summary(c)
        t = traits[cid]
        assert t.hard_cc_abilities == s.hard_cc_abilities == sum(bool(r.hard_cc) for r in c.values()), cid
        assert t.engage_tools == sum(r.has("engage") for r in c.values()), cid
        assert set(t.hard_cc_types) == {slot for slot, r in c.items() if r.hard_cc}, cid
        assert t.hard_cc_status == s.hard_cc_status.value


def test_builder_vocabulary_matches_the_trait_table() -> None:
    b = _load_script("build_draft_data")
    assert set(b.ZH_ENEMY) | set(b.ZH_SELF) <= set(TRAITS)
    assert set(b.EN) <= set(TRAITS)


def test_trait_review_report_is_reproducible() -> None:
    r = _load_script("report_trait_review")
    committed = (ROOT / "docs" / "DRAFT_TRAIT_REVIEW.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert r.build_report() == committed
