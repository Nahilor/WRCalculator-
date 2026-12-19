"""M4.3 reliability workstream (D-023): kit corrections that move lane trades, and review-status honesty."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import shutil

import pytest

from wr_damage_lab.draft.abilities import (
    load_ability_records,
    official_texts,
    validate_confirmations,
    validate_reviews,
)

ROOT = Path(__file__).resolve().parents[2]


def _script(name: str):  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


# ---- Darius Q -----------------------------------------------------------------------------------


def test_darius_q_models_the_blade_and_keeps_the_handle_as_an_alternative() -> None:
    kit = json.loads((ROOT / "data" / "kits" / "darius.json").read_text(encoding="utf-8"))
    q = kit["q"]
    assert [c["label"] for c in q["components"]] == ["q_blade"]
    blade = q["components"][0]
    assert blade["base_damage"] == [50.0, 90.0, 130.0, 170.0] and blade["total_ad_ratio"] == 1.0
    handle = next(c for c in q["conditional_components"] if c["label"] == "q_handle")
    assert handle["condition"] == "conditional" and handle["base_damage"] == [18.0, 32.0, 46.0, 60.0]
    zh = official_texts()["darius.q"]["zh"]
    assert blade["source_text"] in zh and handle["source_text"] in zh


def test_darius_q_override_is_cited_and_unverified() -> None:
    ov = json.loads((ROOT / "data" / "kit_overrides.json").read_text(encoding="utf-8"))["darius"]["q"]
    assert ov["verified"] is False
    assert "hero/10071.js" in ov["source"] and "en-us" in ov["source"]
    assert "more damage than those struck by the handle" in ov["reason"]


def test_darius_trades_now_include_the_blade_hit() -> None:
    from wr_damage_lab.champions.generic import GenericSkillRanks
    from wr_damage_lab.champions.yone import TargetProfile
    from wr_damage_lab.data_loader import load_all_kits, load_game_database
    from wr_damage_lab.models.champion import champion_base_stats_at_level
    from wr_damage_lab.simulator.generic_simulator import simulate_generic_timed_fight

    db = load_game_database()
    kit = load_all_kits(expected_patch=db.metadata.patch_version)["darius"]
    st = champion_base_stats_at_level(db.champions["garen"], 3)
    target = TargetProfile(max_hp=st.health, armor=st.armor, magic_resist=st.magic_resist)

    def total(k) -> float:  # type: ignore[no-untyped-def]
        return simulate_generic_timed_fight(db.champions["darius"], k, 3.0, level=3, ranks=GenericSkillRanks(q=1, w=1, e=1, r=1),
                                            target=target, include_r=False, collect_events=False).totals.total

    handle_only = kit.model_copy(update={"q": kit.q.model_copy(update={"components": list(kit.q.conditional_components[:1])})})
    assert total(kit) > total(handle_only) * 1.2


# ---- review status honesty ----------------------------------------------------------------------


def test_every_review_is_marked_ai_and_none_is_human_confirmed() -> None:
    levels = {r.review.review_status for c in load_ability_records().values() for r in c.values() if r.review}
    assert levels == {"AI-reviewed"}


def test_confirmations_require_a_person_and_a_valid_result() -> None:
    reviewed = {"ahri.e"}
    good = {"ahri.e": {"reviewer": "A. Tester", "checked_on": "2026-12-20", "method": "practice tool 7.3h", "result": "confirmed"}}
    assert validate_confirmations(good, reviewed) == []
    assert any("person" in p for p in validate_confirmations({"ahri.e": {**good["ahri.e"], "reviewer": "Claude"}}, reviewed))
    assert any("result" in p for p in validate_confirmations({"ahri.e": {**good["ahri.e"], "result": "maybe"}}, reviewed))
    assert any("notes" in p for p in validate_confirmations({"ahri.e": {**good["ahri.e"], "result": "corrected"}}, reviewed))
    assert any("no AI review" in p for p in validate_confirmations({"zed.q": good["ahri.e"]}, reviewed))


def test_batch_reviewer_kind_must_match_the_reviewer(tmp_path: Path) -> None:
    src = ROOT / "data" / "draft" / "ability_reviews"
    for f in src.glob("*.json"):
        shutil.copy(f, tmp_path / f.name)
    assert validate_reviews(tmp_path) == []
    f = tmp_path / "01_aatrox-fizz.json"
    d = json.loads(f.read_text(encoding="utf-8"))
    d["reviewer_kind"] = "human"
    f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    assert any("human batch names an AI reviewer" in p for p in validate_reviews(tmp_path))
    d.pop("reviewer_kind")
    f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    assert any("lacks reviewer_kind" in p for p in validate_reviews(tmp_path))


@pytest.mark.parametrize("script, attr, out", [
    ("report_trait_review", "build_spotcheck", "ABILITY_REVIEW_SPOTCHECK.md"),
    ("report_trade_reliability", "build", "TRADE_RELIABILITY.md"),
])
def test_generated_reliability_reports_are_reproducible(script: str, attr: str, out: str) -> None:
    text = getattr(_script(script), attr)()
    assert (ROOT / "docs" / out).read_text(encoding="utf-8").replace("\r\n", "\n") == text


def test_spotcheck_prioritises_the_language_disagreements() -> None:
    text = (ROOT / "docs" / "ABILITY_REVIEW_SPOTCHECK.md").read_text(encoding="utf-8")
    first = text.split("## 2.")[0]
    for aid in ("camille.e", "kalista.r", "nami.q", "riven.q"):
        assert f"`{aid}`" in first
