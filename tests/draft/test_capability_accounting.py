"""D-024: disengage is not self-escape, and kill threat counts each ability once."""

from __future__ import annotations

import pytest

from wr_damage_lab.draft import load_draft_traits
from wr_damage_lab.draft.abilities import (
    AbilityRecord,
    AbilityTrait,
    TraitStatus,
    champion_ability_summary,
    kill_threat_credit,
    load_ability_records,
    self_escape_credit,
)
from wr_damage_lab.draft.lane import lane_profile


@pytest.fixture(scope="module")
def recs() -> dict[str, dict[str, AbilityRecord]]:
    return load_ability_records()


@pytest.fixture(scope="module")
def traits():  # type: ignore[no-untyped-def]
    return load_draft_traits()


def _ab(recs, aid: str) -> AbilityRecord:  # type: ignore[no-untyped-def]
    cid, slot = aid.split(".")
    return recs[cid][slot]


def _synthetic(*traits: tuple[str, str, str | None], slot: str = "q") -> AbilityRecord:
    return AbilityRecord(champion_id="test", slot=slot, ability_id=f"test.{slot}", name="test", traits=[
        AbilityTrait(trait=t, family=f, status=TraitStatus.ASSUMED, qualifier=q) for t, f, q in traits])  # type: ignore[arg-type]


# ---- 1. disengage vs self-escape ---------------------------------------------------------------------

@pytest.mark.parametrize("aid", ["janna.r", "tristana.r", "vayne.e", "lee_sin.r", "draven.e"])
def test_knockback_that_protects_but_does_not_move_the_caster(recs, aid: str) -> None:
    r = _ab(recs, aid)
    assert r.has("disengage") and r.has("knockback")
    assert not r.has("self_escape")
    assert self_escape_credit(r) == (0.0, None)


@pytest.mark.parametrize("aid,weight", [("ezreal.e", 1.0), ("vayne.q", 1.0), ("kassadin.r", 1.0), ("ekko.r", 1.0)])
def test_self_targeted_dash_or_blink_is_self_escape(recs, aid: str, weight: float) -> None:
    r = _ab(recs, aid)
    assert not r.has("disengage")
    assert self_escape_credit(r) == (weight, "self_escape")


@pytest.mark.parametrize("aid", ["janna.r", "maokai.r", "nami.r", "braum.r", "poppy.r"])
def test_teamwide_disengage_gives_no_personal_escape(recs, aid: str) -> None:
    assert _ab(recs, aid).has("disengage")
    assert self_escape_credit(_ab(recs, aid))[0] == 0.0


@pytest.mark.parametrize("aid", ["maokai.q", "thresh.e", "gragas.r", "syndra.e"])
def test_cc_that_interrupts_engage_without_escape(recs, aid: str) -> None:
    r = _ab(recs, aid)
    assert r.hard_cc and r.has("disengage")
    assert self_escape_credit(r)[0] == 0.0
    assert kill_threat_credit(r)[0] > 0  # the CC still counts as kill threat


@pytest.mark.parametrize("aid", ["aurora.e", "caitlyn.e", "ziggs.w", "taliyah.r"])
def test_abilities_that_genuinely_give_both(recs, aid: str) -> None:
    r = _ab(recs, aid)
    assert r.has("disengage") and r.has("self_escape")
    assert self_escape_credit(r)[0] > 0


def test_engage_dash_toward_the_enemy_is_not_self_escape(recs) -> None:  # type: ignore[no-untyped-def]
    for aid in ("maokai.w", "darius.r", "pantheon.w", "nocturne.r", "rek_sai.r"):
        assert self_escape_credit(_ab(recs, aid))[0] == 0.0, aid


def test_disengage_alone_never_grants_escape() -> None:
    r = _synthetic(("knockback", "hard_cc", "reliable"), ("disengage", "role", "reliable"))
    assert self_escape_credit(r) == (0.0, None)
    assert self_escape_credit(_synthetic(("self_escape", "role", "conditional")))[0] == 0.5


def test_every_reposition_ability_was_reviewed_for_self_escape(recs) -> None:  # type: ignore[no-untyped-def]
    missing = [r.ability_id for c in recs.values() for r in c.values() if r.has("reposition") and not r.has("self_escape")]
    assert missing == []


def test_self_escape_keeps_provenance(recs) -> None:  # type: ignore[no-untyped-def]
    for c in recs.values():
        for r in c.values():
            t = r.get("self_escape")
            if t is None:
                continue
            assert t.status == TraitStatus.ASSUMED and "review" in t.sources, r.ability_id
            assert r.review is not None and r.review.review_status == "AI-reviewed", r.ability_id


def test_lane_escape_counts_only_self_escape(recs, traits) -> None:  # type: ignore[no-untyped-def]
    janna = lane_profile("janna", traits["janna"], recs["janna"])
    assert janna.escape == 0.0  # Q and R are disengage only
    maokai = lane_profile("maokai", traits["maokai"], recs["maokai"])
    assert maokai.escape == 0.0  # Q/R disengage, W an engage dash: previously 2.25
    ezreal = lane_profile("ezreal", traits["ezreal"], recs["ezreal"])
    assert ezreal.escape == 1.0


def test_escape_vs_pick_uses_weighted_self_escape(traits) -> None:  # type: ignore[no-untyped-def]
    assert traits["janna"].escape_tools == 0.0
    assert traits["ezreal"].escape_tools == 1.0
    # W shroud (reliable 1) + E flip (reliable 1) + R (conditional 0.5: the first cast is a targeted dash)
    assert traits["akali"].escape_tools == 2.5


# ---- 2. kill threat counted once per ability ------------------------------------------------------------

def test_one_ability_with_cc_engage_and_gap_closer_counts_once() -> None:
    r = _synthetic(("stun", "hard_cc", "reliable"), ("engage", "role", "reliable"), ("gap_closer", "role", "reliable"),
                   ("dash", "mobility", "targeted"))
    assert kill_threat_credit(r) == (1.0, "hard_cc")  # old sum: 1 + 1 + 0.5 = 2.5


def test_independent_abilities_add_up() -> None:
    q = _synthetic(("stun", "hard_cc", "reliable"), slot="q")
    e = _synthetic(("gap_closer", "role", "reliable"), slot="e")
    r = _synthetic(("engage", "role", "skillshot"), slot="r")
    assert sum(kill_threat_credit(x)[0] for x in (q, e, r)) == 1.0 + 0.5 + 0.75


def test_kill_threat_reliability_and_conditional_activation() -> None:
    assert kill_threat_credit(_synthetic(("root", "hard_cc", "skillshot")))[0] == 0.75
    assert kill_threat_credit(_synthetic(("knockup", "hard_cc", "conditional"), ("engage", "role", "conditional")))[0] == 0.5
    # a conditional CC with a reliable engage role takes the better of the two, not the sum
    assert kill_threat_credit(_synthetic(("stun", "hard_cc", "conditional"), ("engage", "role", "reliable")))[0] == 1.0
    assert kill_threat_credit(_synthetic(("gap_closer", "role", "conditional")))[0] == 0.25
    assert kill_threat_credit(_synthetic(("slow", "soft_cc", None))) == (0.0, None)


def test_real_kits_no_longer_double_count(recs, traits) -> None:  # type: ignore[no-untyped-def]
    # Maokai W (root + engage + gap closer) and R (root + engage): old threat 5.0
    assert kill_threat_credit(_ab(recs, "maokai.w"))[0] == 1.0
    assert lane_profile("maokai", traits["maokai"], recs["maokai"]).threat == 2.75
    assert lane_profile("nautilus", traits["nautilus"], recs["nautilus"]).threat == 2.75
    # summary kill threat equals the lane threat (one definition)
    for cid in ("maokai", "leona", "ezreal", "janna"):
        assert champion_ability_summary(recs[cid]).kill_threat == lane_profile(cid, traits[cid], recs[cid]).threat


def test_composition_dimensions_keep_their_cc_engage_and_gap_closer_value(traits) -> None:  # type: ignore[no-untyped-def]
    # unchanged from before D-024: the composition evaluator still credits each trait in its own dimension
    m = traits["maokai"]
    assert (m.hard_cc_weighted, m.engage_weighted, m.gap_closers, m.disengage_tools) == (2.75, 1.75, 1, 1.75)
    n = traits["nautilus"]
    assert (n.hard_cc_weighted, n.engage_weighted, n.gap_closers, n.peel_tools) == (2.75, 1.75, 1, 2.0)


def test_lane_explanation_names_per_ability_credit(traits) -> None:  # type: ignore[no-untyped-def]
    from wr_damage_lab.draft.lane import evaluate_matchup

    m = evaluate_matchup("maokai", "nautilus", "support", traits)
    pressure = next(f for f in m.factors if f.id == "pressure")
    assert "counted once" in pressure.explanation and "W 1 (hard_cc)" in pressure.explanation
    safety = next(f for f in m.factors if f.id == "safety")
    assert "disengage alone does not count" in safety.explanation
