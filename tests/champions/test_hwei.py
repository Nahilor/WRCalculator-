"""Unit tests for Phase 3 (Champion #2): Hwei abilities, passive, and AP conversions."""

import pytest

from wr_damage_lab.champions import (
    HweiCalculator,
    HweiSkillRanks,
    TargetProfile,
    apply_hwei_stats,
)
from wr_damage_lab.data_loader import load_game_database, load_hwei_kit
from wr_damage_lab.models import aggregate_champion_stats


def test_load_hwei_kit_and_ap_conversions() -> None:
    db = load_game_database()
    kit = load_hwei_kit(expected_patch=db.metadata.patch_version)
    hwei = db.get_champion("hwei")

    assert hwei.patch_version == "7.3h"
    assert hwei.base_stats.level_1.health == pytest.approx(600.0)
    assert hwei.base_stats.level_1.mana == pytest.approx(480.0)

    # Level 15 base mana = 480 + 42 * 14 = 1068
    # Items: Seraph's (+1200 mana, +60 AP), Riftmaker (+350 HP, +70 AP), Rabadon's (+130 AP, +30% total AP)
    items = db.get_items(["seraphs_embrace", "riftmaker", "rabadons_deathcap"])
    agg = aggregate_champion_stats(hwei, level=15, items=items)
    eff = apply_hwei_stats(agg, kit, item_ids={i.id for i in items})

    expected_raw_ap = 260.0 + 0.03 * (1068.0 + 1200.0) + 0.02 * 350.0
    assert eff.effective_ap == pytest.approx(expected_raw_ap * 1.30)


def test_hwei_passive_and_spellbook_formulas() -> None:
    db = load_game_database()
    kit = load_hwei_kit()
    hwei = db.get_champion("hwei")
    # Use Luden's Echo (+100 AP) -> raw AP = 100
    items = db.get_items(["ludens_echo"])
    agg = aggregate_champion_stats(hwei, level=15, items=items)
    calc = HweiCalculator(kit, agg, items=items, ranks=HweiSkillRanks(q=4, w=4, e=4, r=3))

    zero_mr = TargetProfile(max_hp=2000.0, current_hp=2000.0, armor=0.0, magic_resist=0.0)

    # Passive at lvl 15 = 285 + 0.30 * 100 = 315.0
    assert calc.passive_signature(zero_mr).magical_damage == pytest.approx(315.0)

    # QQ rank 4 = 155 + 0.70 * 100 + 0.07 * 2000 = 155 + 70 + 140 = 365.0
    assert calc.qq_devastating_fire(zero_mr).magical_damage == pytest.approx(365.0)

    # QW rank 4: full HP = 170 + 0.30 * 100 = 200.0; at 50% missing HP = 170*(1+2.5*0.5) + (0.30+0.45*0.5)*100
    assert calc.qw_severing_bolt(zero_mr, is_isolated_or_cc=True).magical_damage == pytest.approx(200.0)
    half_hp = TargetProfile(max_hp=2000.0, current_hp=1000.0, armor=0.0, magic_resist=0.0)
    assert calc.qw_severing_bolt(half_hp, is_isolated_or_cc=True).magical_damage == pytest.approx(
        170.0 * 2.25 + 0.525 * 100.0
    )
    assert calc.qw_severing_bolt(half_hp, is_isolated_or_cc=False).magical_damage == pytest.approx(200.0)

    # QE rank 4 (eruption + 2.5s lava) = (65 + 30) + (80 + 30) * 2.5 = 95 + 275 = 370.0
    assert calc.qe_molten_fissure(zero_mr, lava_seconds=2.5).magical_damage == pytest.approx(370.0)

    # WE single charge = 50 + 0.15 * 100 = 65.0
    assert calc.we_stirring_lights_hit(zero_mr).magical_damage == pytest.approx(65.0)

    # EQ / EW = 220 + 0.70 * 100 = 290.0; EE = 210 + 0.60 * 100 = 270.0
    assert calc.eq_grim_visage(zero_mr).magical_damage == pytest.approx(290.0)
    assert calc.ew_gaze_of_abyss(zero_mr).magical_damage == pytest.approx(290.0)
    assert calc.ee_crushing_maw(zero_mr).magical_damage == pytest.approx(270.0)

    # R rank 3 explosion = 400 + 0.70 * 100 = 470.0
    assert calc.r_spiraling_despair(zero_mr).magical_damage == pytest.approx(470.0)
