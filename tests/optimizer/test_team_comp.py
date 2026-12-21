"""Unit and integration tests for champion-specific, enemy team composition, and goal optimization."""

from wr_damage_lab.cli import main as cli_main
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.optimizer import (
    ANTI_HEAL_ITEMS,
    ANTI_SHIELD_ITEMS,
    OptimizationObjective,
    OptimizerConfig,
    analyze_enemy_champion,
    analyze_enemy_team,
    optimize_champion_build,
    optimize_champion_build_progression,
)


def test_analyze_enemy_champion_and_team_threats() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)

    zed = analyze_enemy_champion(db.get_champion("zed"), kits["zed"], enemy_level=15)
    assert zed.physical_share >= 0.70
    assert zed.damage_bias == "physical"

    ad_heal_comp = analyze_enemy_team(
        ["aatrox", "lee_sin", "zed", "jinx", "soraka"],
        db.champions,
        kits,
        enemy_level=15,
    )
    assert len(ad_heal_comp.enemies) == 5
    assert ad_heal_comp.physical_threat_share > 0.60
    assert "Aatrox" in ad_heal_comp.healing_threats
    assert "Soraka" in ad_heal_comp.healing_threats
    assert len(ad_heal_comp.weighted_targets) == 5

    ap_shield_comp = analyze_enemy_team(
        ["malphite", "ekko", "ahri", "orianna", "lulu"],
        db.champions,
        kits,
        enemy_level=15,
    )
    assert ap_shield_comp.magical_threat_share > 0.70
    assert "Orianna" in ap_shield_comp.shield_threats
    assert "Lulu" in ap_shield_comp.shield_threats


def test_new_optimization_goals_and_team_comp_progression() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    yone = db.get_champion("yone")
    yone_kit = kits["yone"]
    yone_runes = db.get_runes(["lethal_tempo", "brutal", "legend_alacrity", "coup_de_grace"])
    phys_pool = [i.id for i in db.items.values() if i.category in ("physical", "boots")]

    for obj in (
        OptimizationObjective.BALANCED_BRUISER,
        OptimizationObjective.ANTI_TANK,
        OptimizationObjective.ABILITY_HASTE,
        OptimizationObjective.SUSTAIN_DUELIST,
    ):
        res = optimize_champion_build(
            champion=yone,
            kit=yone_kit,
            item_catalog=list(db.items.values()),
            steps=[],
            level=15,
            runes=yone_runes,
            config=OptimizerConfig(
                objective=obj,
                num_core_items=5,
                include_boots=True,
                candidate_item_ids=phys_pool,
                fight_duration_seconds=5.0,
                beam_width=4,
                beam_shortlist_core=10,
                beam_shortlist_boots=2,
                top_k=2,
            ),
        )
        assert len(res.recommendations) >= 1
        assert res.recommendations[0].simulation.totals.total > 2000.0

    # Verify Anti-Heal counter selection against AD + Healers enemy comp
    heal_comp = analyze_enemy_team(
        ["aatrox", "lee_sin", "zed", "jinx", "soraka"],
        db.champions,
        kits,
    )
    comp_cfg = OptimizerConfig(
        objective=OptimizationObjective.BALANCED_BRUISER,
        num_core_items=5,
        include_boots=True,
        candidate_item_ids=phys_pool,
        fight_duration_seconds=5.0,
        target_weights=heal_comp.weighted_targets,
        physical_threat_share=heal_comp.physical_threat_share,
        magical_threat_share=heal_comp.magical_threat_share,
        enemy_heal_threat_count=len(heal_comp.healing_threats),
        enemy_shield_threat_count=len(heal_comp.shield_threats),
        beam_width=4,
        beam_shortlist_core=12,
        beam_shortlist_boots=2,
        top_k=1,
    )
    comp_opt = optimize_champion_build(
        champion=yone,
        kit=yone_kit,
        item_catalog=list(db.items.values()),
        steps=[],
        level=15,
        runes=yone_runes,
        config=comp_cfg,
    )
    # D-029: with Lord Dominik's Regard in the catalog, a Lord Dominik's build out-scores Mortal
    # Reminder here: enemy healing is a fixed ~55 HP/s estimate, so Grievous Wounds barely changes
    # damage (KNOWN_ISSUES D43). What this checks is the counter mechanism: the heal threat adds a
    # bonus to the anti-heal build and raises its score.
    with_mr = optimize_champion_build(champion=yone, kit=yone_kit, item_catalog=list(db.items.values()), steps=[],
                                      level=15, runes=yone_runes,
                                      config=comp_cfg.model_copy(update={"fixed_item_ids": ["mortal_reminder"]}))
    no_threat = optimize_champion_build(champion=yone, kit=yone_kit, item_catalog=list(db.items.values()), steps=[],
                                        level=15, runes=yone_runes,
                                        config=comp_cfg.model_copy(update={"fixed_item_ids": ["mortal_reminder"],
                                                                           "enemy_heal_threat_count": 0}))
    assert heal_comp.healing_threats and comp_opt.recommendations
    assert with_mr.recommendations[0].counter_bonus > 0.0 == no_threat.recommendations[0].counter_bonus
    assert with_mr.recommendations[0].score > no_threat.recommendations[0].score

    prog = optimize_champion_build_progression(
        champion=yone,
        kit=yone_kit,
        item_catalog=list(db.items.values()),
        steps=[],
        runes=yone_runes,
        config=comp_cfg,
    )
    assert len(prog.steps) == 6
    assert set(prog.steps[-1].item_ids) & ANTI_HEAL_ITEMS

    # Verify Anti-Shield counter selection on Hwei vs shield-heavy AP comp
    hwei = db.get_champion("hwei")
    hwei_kit = kits["hwei"]
    mag_pool = [i.id for i in db.items.values() if i.category in ("magical", "boots")]
    shield_comp = analyze_enemy_team(
        ["ornn", "amumu", "orianna", "vayne", "lulu"],
        db.champions,
        kits,
    )
    # D-027: Oceanid's Trident lost an unsourced 7% magic pen (official 7.3 record), so it no longer
    # wins this search outright. What this checks is the counter mechanism: the shield threat adds a
    # bonus to the anti-shield build and raises its score.
    def _hwei(shields: int):  # type: ignore[no-untyped-def]
        return optimize_champion_build(
            champion=hwei,
            kit=hwei_kit,
            item_catalog=list(db.items.values()),
            steps=[],
            level=15,
            runes=db.get_runes(["electrocute", "scorch", "transcendence", "coup_de_grace"]),
            config=OptimizerConfig(
                objective=OptimizationObjective.ANTI_TANK,
                num_core_items=5,
                include_boots=True,
                candidate_item_ids=mag_pool,
                fixed_item_ids=["oceanids_trident"],
                fight_duration_seconds=5.0,
                target_weights=shield_comp.weighted_targets,
                physical_threat_share=shield_comp.physical_threat_share,
                magical_threat_share=shield_comp.magical_threat_share,
                enemy_heal_threat_count=len(shield_comp.healing_threats),
                enemy_shield_threat_count=shields,
                beam_width=4,
                beam_shortlist_core=12,
                beam_shortlist_boots=2,
                top_k=1,
            ),
        ).recommendations[0]

    with_threat, without = _hwei(len(shield_comp.shield_threats)), _hwei(0)
    assert shield_comp.shield_threats and set(with_threat.item_ids) & ANTI_SHIELD_ITEMS
    assert with_threat.counter_bonus > 0.0 == without.counter_bonus
    assert with_threat.score > without.score


def test_cli_enemy_team_and_matchup_optimization(capsys) -> None:
    rc = cli_main(
        [
            "--champion",
            "hwei",
            "--optimize",
            "--timed",
            "5.0",
            "--enemy-team",
            "ornn,amumu,orianna,vayne,lulu",
            "--objective",
            "anti_tank",
            "--buy-order",
            "--beam-width",
            "3",
            "--top-k",
            "1",
        ]
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "Enemy Team Analysis:" in out
    assert "Recommended 1->5 Buy Path:" in out
