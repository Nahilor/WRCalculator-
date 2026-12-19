"""KNOWN_ISSUES D10: a mechanic plugin must not re-add damage the kit already models for a slot.

Each test isolates the plugin's contribution as (simulated damage) - (kit-only damage of the
same cast) and compares it with what the plugin is supposed to add on top of the kit.
Wild Rift references are the official lrlib tooltips stored in
``data/raw/tencent_lrlib/7.3`` (and quoted in each kit's ``source_text``).
"""

from __future__ import annotations

import pytest

from wr_damage_lab.champions import GenericChampionCalculator, TargetProfile
from wr_damage_lab.champions.generic import GenericSkillRanks
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.models import aggregate_champion_stats
from wr_damage_lab.simulator import parse_combo_string, simulate_generic_combo

LEVEL = 15
RANKS = GenericSkillRanks()  # Q/W/E rank 4, R rank 3
# No resistances: raw damage == dealt damage, so the arithmetic below is exact.
NAKED_TARGET = TargetProfile(max_hp=3000.0, armor=0.0, magic_resist=0.0)


@pytest.fixture(scope="module")
def game():
    db = load_game_database()
    return db, load_all_kits(expected_patch=db.metadata.patch_version)


def _kit_only(game, cid: str, slot: str):
    db, kits = game
    kit = kits[cid]
    calc = GenericChampionCalculator(kit, aggregate_champion_stats(db.get_champion(cid), LEVEL, [], []), ranks=RANKS)
    rank = getattr(RANKS, slot)
    return calc.cast_ability(getattr(kit, slot), NAKED_TARGET, rank=rank), calc.effective_stats


def _sim(game, cid: str, combo: str):
    db, kits = game
    return simulate_generic_combo(
        db.get_champion(cid), kits[cid], parse_combo_string(combo), level=LEVEL, ranks=RANKS, target=NAKED_TARGET
    )


def test_sett_w_plugin_adds_only_grit_damage_on_top_of_kit_base(game) -> None:
    """Tooltip: 80 + 25% (+0.275% per bonus AD) of Grit spent as true damage.

    The kit models the 80/105/130/155 base; the plugin must add only the Grit-dependent part.
    Before the D10 fix the plugin also added its own 80/110/140/170 base (counted twice).
    """
    kit_w, eff = _kit_only(game, "sett", "w")
    sim = _sim(game, "sett", "W")
    plugin_true = sim.totals.true - kit_w.true_damage
    grit = 240.0 + 18.0 * LEVEL  # plugin's assumed Grit pool (KNOWN_ISSUES D9: unsourced)
    expected_grit_part = grit * (0.25 + 0.00275 * eff.effective_bonus_ad)
    assert kit_w.true_damage == pytest.approx(155.0)  # rank-4 tooltip base, no AD ratio
    assert plugin_true == pytest.approx(expected_grit_part, abs=0.5)


def test_xayah_e_plugin_does_not_recount_the_first_feather(game) -> None:
    """The kit E component is one feather (tooltip: each feather deals 70/80/90/100 + 50% bonus AD).

    The plugin may add the *other* feathers only; before the fix its formula included the first one.
    """
    kit_e, eff = _kit_only(game, "xayah", "e")
    sim = _sim(game, "xayah", "E")
    plugin_phys = sim.totals.physical - kit_e.physical_damage
    feathers = 3  # plugin minimum when no feathers were laid down
    per_feather = 85.0 + 0.60 * eff.effective_bonus_ad  # plugin constants (D9), crit chance 0 here
    assert eff.effective_crit_chance == 0.0
    assert plugin_phys == pytest.approx(per_feather * 0.55 * (feathers - 1), abs=0.5)


def test_camille_q2_does_not_empower_the_attack_right_after_q(game) -> None:
    """Tooltip: Q empowers the next attack (130% AD, modelled by the kit Q component); 1.6 s after
    that attack, Precision Protocol empowers the *next* attack and converts part of it to true damage.

    Before the fix the plugin applied Q2 to the very first attack after Q, so "Q, AA" counted
    Q1 and Q2 on the same attack window.
    """
    early = _sim(game, "camille", "Q, AA")
    assert early.totals.true == pytest.approx(0.0)

    late = _sim(game, "camille", "Q, wait:1.6, AA")
    assert late.totals.true > 0.0


def test_declared_plugin_damage_types_are_really_dealt(game) -> None:
    """A plugin's `kit_damage_types` lets the audit treat a type as modelled; it must not be a claim
    the hooks do not back up."""
    from wr_damage_lab.champions.mechanic_registry import MECHANICS

    combos = {
        ("camille", "q", "true"): "Q, wait:1.6, AA",
        ("corki", "passive", "true"): "AA",
        ("amumu", "passive", "true"): "AA, Q",
    }
    declared = {
        (cid, slot, t) for cid, cls in MECHANICS.items() for slot, ts in cls.kit_damage_types.items() for t in ts
    }
    assert declared == set(combos), "add a combo that exercises every declared plugin damage type"
    for (cid, _slot, dtype), combo in combos.items():
        sim = _sim(game, cid, combo)
        assert getattr(sim.totals, dtype) > 0.0
