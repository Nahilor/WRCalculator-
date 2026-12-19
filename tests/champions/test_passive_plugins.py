"""Corki and Amumu passive plugins: tooltip values from the official WR API (version 7.3).

Each test isolates the plugin's contribution (the kits deal no true damage of their own) on a
target with no resistances, so mitigated damage equals raw damage and the expected values
follow directly from the tooltip ratios.
"""

from __future__ import annotations

import pytest

from wr_damage_lab.champions import TargetProfile
from wr_damage_lab.champions.generic import GenericSkillRanks
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.simulator import parse_combo_string, simulate_generic_combo

LEVEL = 15
RANKS = GenericSkillRanks()
NAKED_TARGET = TargetProfile(max_hp=3000.0, armor=0.0, magic_resist=0.0)


@pytest.fixture(scope="module")
def game():
    db = load_game_database()
    return db, load_all_kits(expected_patch=db.metadata.patch_version)


def _sim(game, cid: str, combo: str):
    db, kits = game
    return simulate_generic_combo(
        db.get_champion(cid), kits[cid], parse_combo_string(combo), level=LEVEL, ranks=RANKS, target=NAKED_TARGET
    )


def test_corki_basic_attacks_deal_16_percent_extra_true_damage(game) -> None:
    """Tooltip: "普通攻击和咒刃效果造成16%额外真实伤害"."""
    sim = _sim(game, "corki", "AA, AA, AA")
    assert sim.totals.physical > 0.0
    assert sim.totals.true == pytest.approx(0.16 * sim.totals.physical, rel=1e-6)


def test_corki_abilities_do_not_trigger_the_passive(game) -> None:
    kits = game[1]
    assert not any(c.damage_type.value == "true" for c in kits["corki"].q.components)
    sim = _sim(game, "corki", "Q")
    assert sim.totals.true == pytest.approx(0.0)


def test_amumu_curse_adds_10_percent_of_later_magic_damage_as_true(game) -> None:
    """Tooltip: after an attack curses the target, its *subsequent* magic damage taken adds 10% true."""
    kits = game[1]
    assert all(c.damage_type.value == "magical" for s in "qwer" for c in getattr(kits["amumu"], s).components)

    uncursed = _sim(game, "amumu", "Q, AA")  # Q lands before any curse
    assert uncursed.totals.true == pytest.approx(0.0)

    cursed = _sim(game, "amumu", "AA, Q")  # Q lands within 3 s of the cursing attack
    assert cursed.totals.true == pytest.approx(0.10 * uncursed.totals.magical, rel=1e-6)


def test_amumu_curse_expires_after_three_seconds(game) -> None:
    sim = _sim(game, "amumu", "AA, wait:3.5, Q")
    assert sim.totals.true == pytest.approx(0.0)


def test_amumu_cursing_attack_itself_is_not_amplified(game) -> None:
    sim = _sim(game, "amumu", "AA")
    assert sim.totals.true == pytest.approx(0.0)
