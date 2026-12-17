"""Unit tests for Phase 5 (Champion #2): Hwei build & keystone optimizer."""

from wr_damage_lab.champions import TargetProfile
from wr_damage_lab.data_loader import load_game_database, load_hwei_kit
from wr_damage_lab.models import validate_build_items
from wr_damage_lab.optimizer import (
    OptimizationObjective,
    OptimizerConfig,
    optimize_hwei_build,
    optimize_hwei_build_progression,
)
from wr_damage_lab.simulator import parse_combo_string


def test_hwei_optimizer_selects_valid_ap_builds_and_progression() -> None:
    db = load_game_database()
    kit = load_hwei_kit()
    hwei = db.get_champion("hwei")
    mage_pool = [
        "boots_of_mana",
        "spellslingers_shoes",
        "ludens_echo",
        "rabadons_deathcap",
        "infinity_orb",
        "void_staff",
        "horizon_focus",
        "liandrys_torment",
    ]
    res = optimize_hwei_build(
        champion=hwei,
        kit=kit,
        item_catalog=list(db.items.values()),
        steps=parse_combo_string("WE, EE, QQ, R, QW"),
        level=15,
        runes=db.get_runes(["electrocute", "scorch", "transcendence", "coup_de_grace"]),
        rune_catalog=list(db.runes.values()),
        target=TargetProfile(max_hp=2500.0, armor=80.0, magic_resist=80.0),
        config=OptimizerConfig(
            objective=OptimizationObjective.TOTAL_DAMAGE,
            num_core_items=3,
            include_boots=True,
            candidate_item_ids=mage_pool,
            optimize_keystones=True,
            candidate_keystone_ids=["electrocute", "arcane_comet"],
            beam_width=6,
            top_k=3,
        ),
    )

    assert len(res.recommendations) == 3
    for rec in res.recommendations:
        validate_build_items(db.get_items(rec.item_ids))
        assert rec.effective_ap > 0.0
        assert rec.keystone_id in {"electrocute", "arcane_comet"}

    prog = optimize_hwei_build_progression(
        champion=hwei,
        kit=kit,
        item_catalog=list(db.items.values()),
        steps=[],
        runes=db.get_runes(["electrocute", "scorch"]),
        config=OptimizerConfig(
            num_core_items=3,
            include_boots=True,
            candidate_item_ids=mage_pool,
            fight_duration_seconds=5.0,
        ),
    )
    assert len(prog.steps) == 4
    assert prog.steps[-1].total_gold_cost > prog.steps[0].total_gold_cost
