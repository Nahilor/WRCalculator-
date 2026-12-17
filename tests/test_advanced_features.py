"""Tests covering bespoke champion passives, boot enchantments, 3+1 rune validation, duel/support goals, mana budget, Practice Tool bench, and build sharing."""

import pytest

from wr_damage_lab.champions import (
    CombatStyle,
    GenericSkillRanks,
    TargetProfile,
    apply_generic_stats,
)
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.models import (
    BuildValidationError,
    aggregate_champion_stats,
    validate_build_items,
    validate_build_runes,
)
from wr_damage_lab.optimizer import (
    OptimizationObjective,
    OptimizerConfig,
    compute_build_ehp,
    estimate_enemy_incoming_dps,
    optimize_champion_build,
    recommend_boot_enchantment,
)
from wr_damage_lab.simulator import (
    SimulationOptions,
    parse_combo_string,
    simulate_generic_combo,
    simulate_generic_timed_fight,
)
from wr_damage_lab.ui import (
    BULK_EXCLUDE_GROUPS,
    build_to_query_params,
    deserialize_build_payload,
    parse_query_params_build,
    resolve_bulk_excluded_item_ids,
    run_practice_tool_benchmarks,
    serialize_build_payload,
)


def test_bespoke_champion_mechanics_passives_and_stacks() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    dummy = TargetProfile(max_hp=3000.0, armor=80.0, magic_resist=60.0, bonus_hp=600.0)

    # Yasuo doubles crit (25% -> 50%) and keeps 0.95x crit damage modifier
    yasuo_agg = aggregate_champion_stats(db.get_champion("yasuo"), level=15, items=db.get_items(["infinity_edge"]))
    yasuo_eff = apply_generic_stats(yasuo_agg, kits["yasuo"])  # type: ignore[arg-type]
    assert yasuo_eff.effective_crit_chance == pytest.approx(0.50)
    assert yasuo_eff.crit_damage_modifier == pytest.approx(0.95)

    # Zeri caps effective AS at 1.50/s and gains Bonus AD from excess AS
    zeri_items = db.get_items(["berserkers_greaves", "phantom_dancer", "wits_end", "runaans_hurricane"])
    zeri_agg = aggregate_champion_stats(db.get_champion("zeri"), level=15, items=zeri_items)
    zeri_eff = apply_generic_stats(zeri_agg, kits["zeri"])  # type: ignore[arg-type]
    assert zeri_eff.effective_attack_speed == pytest.approx(1.50)
    assert zeri_eff.effective_total_ad > zeri_agg.total_ad

    # Veigar & Nasus stack scaling responds deterministically to champion_stacks
    veigar_agg = aggregate_champion_stats(db.get_champion("veigar"), level=15)
    v_eff_0 = apply_generic_stats(veigar_agg, kits["veigar"], champion_stacks=0)  # type: ignore[arg-type]
    v_eff_200 = apply_generic_stats(veigar_agg, kits["veigar"], champion_stacks=200)  # type: ignore[arg-type]
    assert v_eff_200.effective_ap - v_eff_0.effective_ap == pytest.approx(200.0)

    # Vayne Silver Bolts fires true damage every 3rd AA automatically
    vayne_3aa = simulate_generic_combo(
        champion=db.get_champion("vayne"),
        kit=kits["vayne"],  # type: ignore[arg-type]
        steps=parse_combo_string("AA, AA, AA"),
        level=15,
        ranks=GenericSkillRanks(),
        target=dummy,
    )
    assert vayne_3aa.totals.true > 0.0

    # Darius 5-bleed setup boosts Noxian Guillotine (R) true damage over 0-bleed R
    darius_cold_r = simulate_generic_combo(
        champion=db.get_champion("darius"),
        kit=kits["darius"],  # type: ignore[arg-type]
        steps=parse_combo_string("R"),
        level=15,
        target=dummy,
    )
    darius_stacked_r = simulate_generic_combo(
        champion=db.get_champion("darius"),
        kit=kits["darius"],  # type: ignore[arg-type]
        steps=parse_combo_string("AA, AA, AA, AA, AA, R"),
        level=15,
        target=dummy,
    )
    assert darius_stacked_r.totals.true > darius_cold_r.totals.true

    # Jhin 4-bullet Whisper fires 4th-shot guaranteed crit missing HP execute
    jhin_4 = simulate_generic_combo(
        champion=db.get_champion("jhin"),
        kit=kits["jhin"],  # type: ignore[arg-type]
        steps=parse_combo_string("AA, AA, AA, AA"),
        level=15,
        target=TargetProfile(max_hp=3000.0, current_hp=1200.0, armor=80.0, magic_resist=60.0),
    )
    assert jhin_4.events[3].total_damage > jhin_4.events[0].total_damage


def test_boot_enchantments_validation_ehp_and_active_procs() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    yone = db.get_champion("yone")

    # 1 boots + 5 core + 1 boot enchantment (7 total entries) is valid in Wild Rift
    full_with_enchant = db.get_items(
        [
            "berserkers_greaves",
            "gargoyle_enchant",
            "blade_of_the_ruined_king",
            "infinity_edge",
            "mortal_reminder",
            "immortal_shieldbow",
            "deaths_dance",
        ]
    )
    validate_build_items(full_with_enchant)
    agg = aggregate_champion_stats(yone, level=15, items=full_with_enchant)
    no_ench_agg = aggregate_champion_stats(
        yone,
        level=15,
        items=[i for i in full_with_enchant if not i.is_enchantment],
    )
    p1, m1 = compute_build_ehp(agg, {i.id for i in full_with_enchant}, 15)
    p0, m0 = compute_build_ehp(no_ench_agg, {i.id for i in full_with_enchant if not i.is_enchantment}, 15)
    assert p1 > p0 and m1 > m0

    # Enchantment without boots or two enchantments raises BuildValidationError
    with pytest.raises(BuildValidationError, match="requires equipped boots"):
        validate_build_items(db.get_items(["stasis_enchant", "infinity_edge"]))
    with pytest.raises(BuildValidationError, match="boot enchantment"):
        validate_build_items(db.get_items(["berserkers_greaves", "stasis_enchant", "gargoyle_enchant"]))

    # Protobelt Enchant active adds magic burst damage cleanly
    ahri_base = simulate_generic_combo(
        champion=db.get_champion("ahri"),
        kit=kits["ahri"],  # type: ignore[arg-type]
        steps=parse_combo_string("Q"),
        items=db.get_items(["boots_of_mana", "ludens_echo"]),
    )
    ahri_proto = simulate_generic_combo(
        champion=db.get_champion("ahri"),
        kit=kits["ahri"],  # type: ignore[arg-type]
        steps=parse_combo_string("Q"),
        items=db.get_items(["boots_of_mana", "protobelt_enchant", "ludens_echo"]),
    )
    assert ahri_proto.totals.magical > ahri_base.totals.magical

    enc_id, _ = recommend_boot_enchantment(CombatStyle.TANK_VANGUARD, prefers_ap=False, cc_threat_count=1)
    assert enc_id == "gargoyle_enchant"


def test_rune_tree_validation_and_minor_rune_optimization() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)

    # Legal: 1 keystone + 3 primary Precision + 1 secondary Domination
    legal = db.get_runes(["lethal_tempo", "brutal", "legend_alacrity", "coup_de_grace", "sudden_impact"])
    validate_build_runes(legal)

    # Illegal: 2+2 split across trees
    with pytest.raises(BuildValidationError, match="secondary"):
        validate_build_runes(db.get_runes(["electrocute", "scorch", "transcendence", "coup_de_grace", "brutal"]))

    # Illegal: 3 distinct minor trees
    with pytest.raises(BuildValidationError, match="at most 2 trees"):
        validate_build_runes(db.get_runes(["electrocute", "scorch", "coup_de_grace", "cheap_shot"]))

    # Optimizer with optimize_minor_runes=True returns a valid 3+1 minor rune page
    opt = optimize_champion_build(
        champion=db.get_champion("yone"),
        kit=kits["yone"],
        item_catalog=list(db.items.values()),
        steps=parse_combo_string("E, AA, Q, AA, W, E2"),
        runes=legal,
        rune_catalog=list(db.runes.values()),
        config=OptimizerConfig(
            objective=OptimizationObjective.DPS,
            num_core_items=2,
            optimize_keystones=False,
            optimize_minor_runes=True,
            beam_width=3,
            beam_shortlist_core=6,
            top_k=2,
        ),
    )
    assert opt.recommendations
    top = opt.recommendations[0]
    assert len(top.minor_rune_ids) == 4
    validate_build_runes(db.get_runes([top.keystone_id, *top.minor_rune_ids]))  # type: ignore[list-item]
    assert opt.recommended_enchant_id is not None


def test_duel_survival_support_utility_and_mana_budget() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)

    incoming = estimate_enemy_incoming_dps(
        db.get_champion("aatrox"),
        kits["aatrox"],
        list(db.items.values()),
        level=15,
    )
    assert incoming > 100.0

    duel_opt = optimize_champion_build(
        champion=db.get_champion("yone"),
        kit=kits["yone"],
        item_catalog=list(db.items.values()),
        steps=[],
        runes=db.get_runes(["conqueror", "brutal", "legend_alacrity", "coup_de_grace"]),
        target=TargetProfile(max_hp=3200.0, armor=135.0, magic_resist=75.0, bonus_hp=900.0),
        config=OptimizerConfig(
            objective=OptimizationObjective.DUEL_SURVIVAL,
            num_core_items=3,
            fight_duration_seconds=5.0,
            enemy_incoming_dps=incoming,
            enemy_damage_phys_share=0.85,
            beam_width=3,
            beam_shortlist_core=8,
            top_k=2,
        ),
    )
    assert duel_opt.recommendations[0].duel_win_margin_seconds is not None

    supp_opt = optimize_champion_build(
        champion=db.get_champion("lulu"),
        kit=kits["lulu"],
        item_catalog=list(db.items.values()),
        steps=parse_combo_string("Q, E, AA"),
        runes=db.get_runes(["summon_aery", "scorch", "transcendence", "coup_de_grace"]),
        config=OptimizerConfig(
            objective=OptimizationObjective.ENCHANTER_UTILITY,
            num_core_items=2,
            beam_width=3,
            beam_shortlist_core=10,
            top_k=2,
        ),
    )
    assert supp_opt.recommendations[0].support_utility_score > 0.0

    # Long fight mana tracking favors high-mana items over 0-mana items
    lux = db.get_champion("lux")
    lux_kit = kits["lux"]
    oom_sim = simulate_generic_timed_fight(
        champion=lux,
        kit=lux_kit,  # type: ignore[arg-type]
        fight_duration_seconds=30.0,
        level=7,
        options=SimulationOptions(track_mana_budget=True),
    )
    mana_sim = simulate_generic_timed_fight(
        champion=lux,
        kit=lux_kit,  # type: ignore[arg-type]
        fight_duration_seconds=30.0,
        level=7,
        items=db.get_items(["boots_of_mana", "seraphs_embrace"]),
        options=SimulationOptions(track_mana_budget=True),
    )
    assert mana_sim.totals.total > oom_sim.totals.total


def test_practice_tool_benchmarks_and_build_sharing() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    bench_df = run_practice_tool_benchmarks(db, kits)
    assert len(bench_df) >= 5
    assert (bench_df["Status"] == "PASS").all()

    raw_json = serialize_build_payload(
        champion_id="yasuo",
        level=15,
        boots_id="berserkers_greaves",
        enchantment_id="quicksilver_enchant",
        core_item_ids=["infinity_edge", "immortal_shieldbow"],
        keystone_id="lethal_tempo",
        minor_rune_ids=["brutal", "legend_alacrity", "coup_de_grace"],
        combo_tokens=["Q", "AA", "R"],
    )
    parsed = deserialize_build_payload(raw_json, db)
    assert parsed["champion_id"] == "yasuo"
    assert parsed["enchantment_id"] == "quicksilver_enchant"

    qp = build_to_query_params(
        champion_id="yasuo",
        level=14,
        boots_id="berserkers_greaves",
        enchantment_id="quicksilver_enchant",
        core_item_ids=["infinity_edge", "immortal_shieldbow"],
        keystone_id="lethal_tempo",
        minor_rune_ids=["brutal", "legend_alacrity", "coup_de_grace"],
    )
    restored = parse_query_params_build(qp, db)
    assert restored is not None
    assert restored["champion_id"] == "yasuo"
    assert restored["enchantment_id"] == "quicksilver_enchant"
    assert restored["hero_level"] == 14


def test_exhaustive_search_auto_narrows_on_full_catalog_without_error() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    res = optimize_champion_build(
        champion=db.get_champion("yone"),
        kit=kits["yone"],
        item_catalog=list(db.items.values()),
        steps=parse_combo_string("E, AA, Q, AA, W, E2"),
        runes=db.get_runes(["lethal_tempo", "brutal", "legend_alacrity", "coup_de_grace"]),
        config=OptimizerConfig(
            objective=OptimizationObjective.TOTAL_DAMAGE,
            num_core_items=5,
            beam_width=None,
            exhaustive_auto_narrow=True,
            min_effective_crit_chance=1.0,
            top_k=3,
        ),
    )
    assert len(res.recommendations) == 3
    assert res.narrowed_note is not None
    assert all(rec.effective_crit_chance >= 1.0 - 1e-9 for rec in res.recommendations)


def test_bulk_exclude_groups_filter_items_cleanly() -> None:
    db = load_game_database()
    all_items = list(db.items.values())
    assert "no_stacking" in BULK_EXCLUDE_GROUPS
    assert "no_lethality" in BULK_EXCLUDE_GROUPS

    excluded = resolve_bulk_excluded_item_ids(
        all_items,
        ["no_stacking", "no_crit", "no_defense"],
        fixed_ids={"infinity_edge"},
    )
    assert "manamune" in excluded
    assert "rod_of_ages" in excluded
    assert "mortal_reminder" in excluded
    assert "thornmail" in excluded
    assert "infinity_edge" not in excluded  # Must-Include overrides bulk exclude
