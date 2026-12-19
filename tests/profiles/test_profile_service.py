"""Champion Profile Service and its classification data (M3)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from wr_damage_lab.champions import CombatStyle, TargetProfile
from wr_damage_lab.champions.combat_style import derived_combat_style
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.optimizer import champion_context, leaderboard, team_comp, yone_optimizer
from wr_damage_lab.profiles import (
    ChampionClassificationData,
    ChampionProfileService,
    ClassificationStatus,
    default_classification_data,
)

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw" / "tencent_lrlib" / "7.3"


@pytest.fixture(scope="module")
def game():
    db = load_game_database()
    return db, load_all_kits(expected_patch=db.metadata.patch_version)


def _hero_text(source: str) -> str:
    """Tooltip text of the API hero file a classification cites as its source."""
    hid = re.search(r"hero/(\d+)\.js", source).group(1)  # type: ignore[union-attr]
    hero = json.loads((RAW_DIR / "hero" / f"{hid}.js").read_text(encoding="utf-8"))
    return " ".join(" ".join(sp.get("detail") or []) for sp in hero["spells"])


def _hero_ids_by_champion() -> dict[str, str]:
    out: dict[str, str] = {}
    for f in (ROOT / "data" / "kits").glob("*.json"):
        for s in json.loads(f.read_text(encoding="utf-8")).get("sources", []):
            m = re.search(r"hero/(\d+)\.js", s)
            if m:
                out[f.stem] = m.group(1)
    return out


# ---- the data ------------------------------------------------------------------------------


def test_classification_data_matches_the_game_data(game) -> None:
    db, kits = game
    data = default_classification_data()
    assert data.patch_version == db.metadata.patch_version
    for name, spec in data.classifications.items():
        unknown = sorted(set(spec.assignments) - set(db.champions))
        assert unknown == [], f"{name}: assignments for unknown champions {unknown}"


def test_every_manual_assignment_has_status_rationale_and_review_patch() -> None:
    for name, spec in default_classification_data().classifications.items():
        for cid, a in spec.assignments.items():
            assert a.status in (ClassificationStatus.ASSUMED, ClassificationStatus.VERIFIED), (name, cid)
            assert len(a.rationale) > 20, (name, cid)
            assert a.last_reviewed_patch, (name, cid)
            if a.status == ClassificationStatus.VERIFIED:
                assert a.source, (name, cid)


def test_no_assignment_is_marked_verified_yet() -> None:
    """Nothing has been checked in-game yet; flipping a value to verified must come with a source."""
    verified = [
        (n, c) for n, s in default_classification_data().classifications.items()
        for c, a in s.assignments.items() if a.status == ClassificationStatus.VERIFIED
    ]
    assert verified == []


def test_tooltip_evidence_is_quoted_from_the_official_api(game) -> None:
    hero_ids = _hero_ids_by_champion()
    checked = 0
    for name, spec in default_classification_data().classifications.items():
        if name == "combat_style":
            continue
        for cid, a in spec.assignments.items():
            if not a.evidence:
                continue
            assert a.source and "hero/" in a.source, (name, cid)
            hid = re.search(r"hero/(\d+)\.js", a.source).group(1)  # type: ignore[union-attr]
            if cid in hero_ids:  # the cited file must be this champion's own record
                assert hero_ids[cid] == hid, (name, cid, a.source)
            text = _hero_text(a.source)
            for ev in a.evidence:
                excerpt = ev.split(": ", 1)[1].strip("…")
                assert excerpt in text, (name, cid, ev)
                checked += 1
    assert checked >= 50


def test_combat_style_evidence_states_the_derived_rule_correctly(game) -> None:
    _, kits = game
    spec = default_classification_data().spec("combat_style")
    for cid, a in spec.assignments.items():
        if cid in ("yone", "hwei"):
            continue
        rule = derived_combat_style(kits[cid]).value
        assert a.evidence and f"would give: {rule} " in a.evidence[0], cid
        assert ("(agrees)" in a.evidence[0]) == (rule == a.value), cid


def test_invalid_data_is_rejected() -> None:
    base = default_classification_data().model_dump(mode="json")
    bad = json.loads(json.dumps(base))
    bad["classifications"]["heavy_healing"]["assignments"]["zed"] = {
        "value": True, "status": "verified", "rationale": "checked somewhere, somehow", "last_reviewed_patch": "7.3h"
    }
    with pytest.raises(ValueError, match="source"):
        ChampionClassificationData.model_validate(bad)
    bad = json.loads(json.dumps(base))
    bad["classifications"]["combat_style"]["assignments"]["zed"]["value"] = "jungle_god"
    with pytest.raises(ValueError):
        ChampionClassificationData.model_validate(bad)


# ---- the service ---------------------------------------------------------------------------


def test_profile_distinguishes_assumed_derived_and_unknown(game) -> None:
    _, kits = game
    svc = ChampionProfileService()
    soraka = svc.profile(kits["soraka"])
    assert soraka.classifications["heavy_healing"].status == ClassificationStatus.ASSUMED
    assert soraka.classifications["heavy_healing"].evidence
    assert soraka.combat_style.status == ClassificationStatus.ASSUMED
    assert soraka.damage.prefers_ap is True
    assert soraka.archetype.status == ClassificationStatus.DERIVED

    zed = svc.profile(kits["zed"])
    assert zed.classifications["heavy_healing"].status == ClassificationStatus.UNKNOWN
    assert zed.flag("heavy_healing") is False

    janna = svc.profile(kits["janna"])  # no manual combat style
    assert janna.combat_style.status == ClassificationStatus.DERIVED
    assert janna.style == derived_combat_style(kits["janna"])


def test_new_champion_gets_a_profile_without_code_changes(game) -> None:
    _, kits = game
    newcomer = kits["ahri"].model_copy(update={"champion_id": "brand_new_champion"})
    prof = ChampionProfileService().profile(newcomer)
    assert prof.champion_id == "brand_new_champion"
    assert prof.combat_style.status == ClassificationStatus.DERIVED
    assert all(v.status == ClassificationStatus.UNKNOWN for v in prof.classifications.values())
    assert prof.physical_share + prof.magical_share == pytest.approx(1.0, abs=0.01)
    assert prof.has_mechanic_plugin is False


def test_mechanics_stay_out_of_profiles(game) -> None:
    """Profiles only note that a plugin exists; mechanics live in champions/mechanic_plugins.py."""
    _, kits = game
    prof = ChampionProfileService().profile(kits["sett"])
    assert prof.has_mechanic_plugin is True
    names = set(default_classification_data().classifications)
    assert not any("grit" in n or "mechanic" in n for n in names)


# ---- both consumers read through the service ------------------------------------------------


def _service_with(**flags: list[str]) -> ChampionProfileService:
    data = default_classification_data().model_dump(mode="json")
    for name, cids in flags.items():
        for cid in cids:
            data["classifications"][name]["assignments"][cid] = {
                "value": True, "status": "assumed", "rationale": "test-only assignment for consumer wiring",
                "last_reviewed_patch": "7.3h",
            }
    return ChampionProfileService(ChampionClassificationData.model_validate(data))


def test_matchup_analysis_reads_classifications_from_the_service(game, monkeypatch) -> None:
    db, kits = game
    before = team_comp.analyze_enemy_champion(db.get_champion("zed"), kits["zed"])
    assert before.has_heavy_healing is False
    svc = _service_with(heavy_healing=["zed"])
    monkeypatch.setattr(team_comp, "default_profile_service", lambda: svc)
    after = team_comp.analyze_enemy_champion(db.get_champion("zed"), kits["zed"])
    assert after.has_heavy_healing is True
    assert after.target_profile.enemy_heal_per_sec > 0.0


def test_build_optimizer_reads_classifications_from_the_service(game, monkeypatch) -> None:
    db, kits = game
    svc = _service_with(crit_conversion=["zed"])
    monkeypatch.setattr(champion_context, "default_profile_service", lambda: svc)
    ctx = champion_context.build_champion_optimization_context(
        champion=db.get_champion("zed"),
        kit=kits["zed"],
        fixed_items=[],
        target=TargetProfile(),
        probe_eval_fn=lambda items: (100.0 + len(items), 60.0, 40.0, 0.0),
    )
    assert ctx.has_crit_conversion is True

    calls: list[str] = []

    class Spy(ChampionProfileService):
        def prefers_ap(self, kit):  # type: ignore[override]
            calls.append("prefers_ap")
            return super().prefers_ap(kit)

        def combat_style(self, kit):  # type: ignore[override]
            calls.append("combat_style")
            return super().combat_style(kit)

    spy = Spy()
    monkeypatch.setattr(yone_optimizer, "default_profile_service", lambda: spy)
    monkeypatch.setattr(leaderboard, "default_profile_service", lambda: spy)
    assert yone_optimizer._kit_is_ap_primary(kits["ahri"]) is True
    assert "prefers_ap" in calls


def test_no_hard_coded_champion_sets_remain_in_consumers() -> None:
    src = ROOT / "src" / "wr_damage_lab"
    for rel in ("optimizer/team_comp.py", "optimizer/champion_context.py", "champions/damage_profile.py", "champions/combat_style.py"):
        text = (src / rel).read_text(encoding="utf-8")
        assert "_HEAVY_HEAL_CHAMPIONS" not in text and "_HEAVY_SHIELD_CHAMPIONS" not in text, rel
        assert "_AP_AUTO_CARRIES" not in text and "_NON_AP_TANKS" not in text, rel
        assert "_CHAMPION_STYLE_OVERRIDES" not in text, rel
        assert not re.search(r'champion\.id in \{"', text), rel
        assert not re.search(r'cid (==|!=) "', text), rel


def test_style_enum_round_trips() -> None:
    spec = default_classification_data().spec("combat_style")
    assert set(spec.allowed_values) == {s.value for s in CombatStyle}
