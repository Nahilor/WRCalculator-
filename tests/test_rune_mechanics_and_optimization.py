"""Tests covering completed rune mechanics, EHP credit, and unrestricted 3+1/keystone optimization."""

import pytest

from wr_damage_lab.champions import GenericChampionCalculator, TargetProfile
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.models import (
    BuildValidationError,
    aggregate_champion_stats,
    can_add_rune,
    classify_rune_page_slots,
    validate_build_runes,
)
from wr_damage_lab.optimizer import OptimizationObjective, OptimizerConfig, compute_build_ehp, optimize_champion_build
from wr_damage_lab.simulator import (
    parse_combo_string,
    simulate_generic_timed_fight,
    simulate_yone_combo,
    static_build_bonus_stats,
)


def test_static_build_bonus_stats_missing_runes_and_adaptive_brutal() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    dummy_target = TargetProfile(max_hp=2000.0, armor=80.0, magic_resist=50.0)

    # 1. legend_bloodline (+7% omnivamp), overgrowth (level-scaled HP), hubris (+AD or +AP), celerity (*1.07 MS)
    ad_block = static_build_bonus_stats(
        set(),
        {"legend_bloodline", "overgrowth", "hubris", "celerity"},
        level=15,
        is_ap=False,
    )
    assert ad_block.omnivamp == pytest.approx(0.07)
    assert ad_block.health >= 140.0 + 8.0 * 10
    assert ad_block.attack_damage == pytest.approx(7.0)
    assert ad_block.ability_power == pytest.approx(0.0)

    ap_block = static_build_bonus_stats(set(), {"hubris"}, level=15, is_ap=True)
    assert ap_block.ability_power == pytest.approx(14.0)
    assert ap_block.attack_damage == pytest.approx(0.0)

    celerity_off = static_build_bonus_stats({"mejais_soulstealer"}, set(), level=15)
    celerity_on = static_build_bonus_stats({"mejais_soulstealer"}, {"celerity"}, level=15)
    assert celerity_on.move_speed_pct > celerity_off.move_speed_pct

    # 2. Adaptive Brutal: Magic on-hit when AP > bonus_ad, Physical on-hit when AD >= AP
    ahri = db.get_champion("ahri")
    ahri_kit = kits["ahri"]
    ap_items = db.get_items(["rabadons_deathcap"])
    brutal = db.get_runes(["brutal"])

    ahri_stats_base = aggregate_champion_stats(ahri, 15, ap_items, [])
    ahri_stats_brutal = aggregate_champion_stats(ahri, 15, ap_items, brutal)
    ap_no_brutal = GenericChampionCalculator(ahri_kit, ahri_stats_base, items=ap_items, runes=[]).basic_attack(dummy_target)
    ap_with_brutal = GenericChampionCalculator(ahri_kit, ahri_stats_brutal, items=ap_items, runes=brutal).basic_attack(
        dummy_target
    )
    assert ap_with_brutal.magical_damage > ap_no_brutal.magical_damage
    assert ap_with_brutal.physical_damage == pytest.approx(ap_no_brutal.physical_damage)

    darius = db.get_champion("darius")
    darius_kit = kits["darius"]
    ad_items = db.get_items(["trinity_force"])
    darius_stats_base = aggregate_champion_stats(darius, 15, ad_items, [])
    darius_stats_brutal = aggregate_champion_stats(darius, 15, ad_items, brutal)
    ad_no_brutal = GenericChampionCalculator(darius_kit, darius_stats_base, items=ad_items, runes=[]).basic_attack(
        dummy_target
    )
    ad_with_brutal = GenericChampionCalculator(
        darius_kit, darius_stats_brutal, items=ad_items, runes=brutal
    ).basic_attack(dummy_target)
    assert ad_with_brutal.physical_damage > ad_no_brutal.physical_damage


def test_generic_and_yone_keystone_and_minor_rune_procs() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    darius = db.get_champion("darius")
    darius_kit = kits["darius"]
    items = db.get_items(["trinity_force", "steraks_gage", "warmogs_armor"])
    target = TargetProfile(max_hp=3000.0, armor=100.0, magic_resist=70.0)

    # Grasp of the Undying: deals bonus magic damage AND heals on melee AA cadence
    base_timed = simulate_generic_timed_fight(darius, darius_kit, 8.0, items=items, runes=[], target=target)
    grasp_timed = simulate_generic_timed_fight(
        darius, darius_kit, 8.0, items=items, runes=db.get_runes(["grasp_of_the_undying"]), target=target
    )
    assert grasp_timed.totals.magical > base_timed.totals.magical
    assert grasp_timed.healing_done > base_timed.healing_done

    # Fleet Footwork: provides healing on energized AA triggers
    fleet_timed = simulate_generic_timed_fight(
        darius, darius_kit, 8.0, items=items, runes=db.get_runes(["fleet_footwork"]), target=target
    )
    assert fleet_timed.healing_done > base_timed.healing_done

    # Guardian: adds shielding
    guard_timed = simulate_generic_timed_fight(
        darius, darius_kit, 8.0, items=items, runes=db.get_runes(["guardian"]), target=target
    )
    assert guard_timed.shielding_done > base_timed.shielding_done

    # Summon Aery & Ice Overlord
    aery_timed = simulate_generic_timed_fight(
        darius, darius_kit, 8.0, items=items, runes=db.get_runes(["summon_aery"]), target=target
    )
    assert aery_timed.totals.total > base_timed.totals.total

    ice_timed = simulate_generic_timed_fight(
        darius, darius_kit, 8.0, items=items, runes=db.get_runes(["ice_overlord"]), target=target
    )
    assert ice_timed.totals.magical > base_timed.totals.magical

    # Empowered Attack & Tyrant (Tyrant procs once target falls below 50% HP)
    emp_timed = simulate_generic_timed_fight(
        darius, darius_kit, 8.0, items=items, runes=db.get_runes(["empowered_attack"]), target=target
    )
    assert emp_timed.totals.total > base_timed.totals.total

    tyrant_target = TargetProfile(max_hp=2000.0, armor=80.0, magic_resist=50.0)
    tyrant_base = simulate_generic_timed_fight(darius, darius_kit, 8.0, items=items, runes=[], target=tyrant_target)
    tyrant_timed = simulate_generic_timed_fight(
        darius, darius_kit, 8.0, items=items, runes=db.get_runes(["tyrant"]), target=tyrant_target
    )
    assert tyrant_timed.totals.total > tyrant_base.totals.total

    # Yone simulator also credits Grasp healing/magic damage & Guardian shielding legally
    yone = db.get_champion("yone")
    yone_kit = kits["yone"]
    yone_steps = parse_combo_string("Q, AA, W, AA, Q, AA")
    yone_base = simulate_yone_combo(yone, yone_kit, yone_steps, items=items, runes=[], target=target)
    yone_grasp = simulate_yone_combo(
        yone, yone_kit, yone_steps, items=items, runes=db.get_runes(["grasp_of_the_undying"]), target=target
    )
    yone_guard = simulate_yone_combo(
        yone, yone_kit, yone_steps, items=items, runes=db.get_runes(["guardian"]), target=target
    )
    assert yone_grasp.healing_done > yone_base.healing_done
    assert yone_grasp.totals.magical > yone_base.totals.magical
    assert yone_guard.shielding_done > yone_base.shielding_done


def test_compute_build_ehp_credits_resolve_and_defensive_runes() -> None:
    db = load_game_database()
    malphite = db.get_champion("malphite")
    items = db.get_items(["sunfire_aegis", "thornmail", "armored_advance"])

    agg_base = aggregate_champion_stats(malphite, 15, items, [])
    phys_base, mag_base = compute_build_ehp(agg_base, {i.id for i in items}, 15, rune_ids=set())

    # Legal 1 keystone + 3 Resolve + 1 Precision page
    defensive_runes_a = ["ice_overlord", "unshakeable", "perseverance", "bone_plating", "legend_bloodline"]
    agg_def_a = aggregate_champion_stats(malphite, 15, items, db.get_runes(defensive_runes_a))
    phys_def_a, mag_def_a = compute_build_ehp(
        agg_def_a, {i.id for i in items}, 15, rune_ids=set(defensive_runes_a)
    )
    assert phys_def_a > phys_base * 1.10
    assert mag_def_a > mag_base * 1.10

    # Also verify nullifying_orb & second_wind in legal 3 Resolve + 1 Inspiration page
    defensive_runes_b = ["guardian", "nullifying_orb", "second_wind", "overgrowth", "botanist"]
    agg_def_b = aggregate_champion_stats(malphite, 15, items, db.get_runes(defensive_runes_b))
    phys_def_b, mag_def_b = compute_build_ehp(
        agg_def_b, {i.id for i in items}, 15, rune_ids=set(defensive_runes_b)
    )
    assert phys_def_b > phys_base * 1.10
    assert mag_def_b > mag_base * 1.10


def test_unrestricted_rune_co_optimization_produces_legal_goal_responsive_pages() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    yone = db.get_champion("yone")
    yone_kit = kits["yone"]
    malphite = db.get_champion("malphite")
    malphite_kit = kits["malphite"]
    steps = parse_combo_string("AA, Q, AA, W, AA")
    all_items = list(db.items.values())
    all_runes = list(db.runes.values())

    # Unrestricted keystone tournament + systematic 3+1 minor rune optimization for Yone Burst Damage
    yone_dmg = optimize_champion_build(
        yone,
        yone_kit,
        all_items,
        steps,
        level=15,
        target=TargetProfile(max_hp=2200.0, armor=80.0, magic_resist=50.0),
        config=OptimizerConfig(
            objective=OptimizationObjective.TOTAL_DAMAGE,
            num_core_items=2,
            include_boots=True,
            beam_width=3,
            beam_shortlist_core=8,
            beam_shortlist_boots=2,
            optimize_keystones=True,
            optimize_minor_runes=True,
            candidate_keystone_ids=None,
            fight_duration_seconds=6.0,
            top_k=2,
        ),
        rune_catalog=all_runes,
    )
    assert yone_dmg.recommendations
    top_yone = yone_dmg.recommendations[0]
    assert top_yone.keystone_id is not None
    assert len(top_yone.minor_rune_ids) == 4
    validate_build_runes(db.get_runes([top_yone.keystone_id, *top_yone.minor_rune_ids]), require_complete=True)

    # Unrestricted keystone tournament + minor runes for Malphite maximizing Duel Survival
    malph_surv = optimize_champion_build(
        malphite,
        malphite_kit,
        all_items,
        [],
        level=15,
        target=TargetProfile(max_hp=2600.0, armor=100.0, magic_resist=60.0),
        config=OptimizerConfig(
            objective=OptimizationObjective.DUEL_SURVIVAL,
            num_core_items=2,
            include_boots=True,
            beam_width=3,
            beam_shortlist_core=8,
            beam_shortlist_boots=2,
            optimize_keystones=True,
            optimize_minor_runes=True,
            candidate_keystone_ids=None,
            fight_duration_seconds=8.0,
            enemy_incoming_dps=350.0,
            top_k=2,
        ),
        rune_catalog=all_runes,
    )
    assert malph_surv.recommendations
    top_malph = malph_surv.recommendations[0]
    assert top_malph.keystone_id is not None
    assert len(top_malph.minor_rune_ids) == 4
    validate_build_runes(db.get_runes([top_malph.keystone_id, *top_malph.minor_rune_ids]), require_complete=True)


def test_strict_1_keystone_3_primary_1_secondary_rule_everywhere() -> None:
    from wr_damage_lab.cli import _default_loadout_for_kit
    from wr_damage_lab.models import RuneSlot
    from wr_damage_lab.ui import starter_loadout_for_champion

    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)

    # 1. Valid 1 Keystone + 3 Primary + 1 Different Secondary passes strict require_complete=True
    valid_page = db.get_runes(["lethal_tempo", "brutal", "legend_alacrity", "coup_de_grace", "sudden_impact"])
    validate_build_runes(valid_page, require_complete=True)
    info = classify_rune_page_slots(valid_page)
    assert info["is_complete"] is True
    assert info["primary_tree"] == RuneSlot.PRECISION
    assert info["secondary_tree"] == RuneSlot.DOMINATION

    # 2. Rejects 2 Keystones, 4 from same tree, 2+2 split, and 3 distinct trees
    with pytest.raises(BuildValidationError):
        validate_build_runes(
            db.get_runes(["lethal_tempo", "conqueror", "brutal", "legend_alacrity", "coup_de_grace"])
        )
    with pytest.raises(BuildValidationError):
        validate_build_runes(
            db.get_runes(["lethal_tempo", "brutal", "legend_alacrity", "coup_de_grace", "giant_slayer"])
        )
    with pytest.raises(BuildValidationError):
        validate_build_runes(
            db.get_runes(["lethal_tempo", "brutal", "coup_de_grace", "sudden_impact", "eyeball_collector"])
        )
    with pytest.raises(BuildValidationError):
        validate_build_runes(
            db.get_runes(["lethal_tempo", "brutal", "sudden_impact", "overgrowth"])
        )
    with pytest.raises(BuildValidationError):
        # 3 primary + 0 secondary fails require_complete=True
        validate_build_runes(
            db.get_runes(["lethal_tempo", "brutal", "legend_alacrity", "coup_de_grace"]),
            require_complete=True,
        )

    # 3. UI helper can_add_rune enforces 3 primary + 1 different secondary step-by-step
    step_page = db.get_runes(["lethal_tempo", "brutal", "legend_alacrity", "coup_de_grace"])
    allowed_same, reason_same = can_add_rune(step_page, db.get_rune("giant_slayer"))
    assert allowed_same is False and reason_same == "Primary Full (3/3)"
    allowed_diff, _ = can_add_rune(step_page, db.get_rune("sudden_impact"))
    assert allowed_diff is True

    full_page = [*step_page, db.get_rune("sudden_impact")]
    allowed_extra, _ = can_add_rune(full_page, db.get_rune("overgrowth"))
    assert allowed_extra is False
    # Swapping keystone is allowed even on a full page
    allowed_ks, _ = can_add_rune(full_page, db.get_rune("conqueror"))
    assert allowed_ks is True

    # 4. Every starter/CLI default rune page across archetypes is a legal complete 1+3+1 page
    for cid in ("yone", "hwei", "jinx", "zed", "malphite", "darius"):
        starter = starter_loadout_for_champion(cid, kits[cid])
        rune_objs = db.get_runes([str(starter["keystone_id"]), *list(starter["minor_rune_ids"])])  # type: ignore[arg-type]
        validate_build_runes(rune_objs, require_complete=True)

        _, cli_runes_csv, _ = _default_loadout_for_kit(cid, kits[cid])
        cli_runes = db.get_runes([r.strip() for r in cli_runes_csv.split(",")])
        validate_build_runes(cli_runes, require_complete=True)

    # 5. Optimizer rejects an illegal 2+2 starting page, and repairs an incomplete page to legal 1+3+1
    illegal_2_plus_2 = db.get_runes(["lethal_tempo", "brutal", "coup_de_grace", "sudden_impact", "eyeball_collector"])
    yone = db.get_champion("yone")
    with pytest.raises(BuildValidationError):
        optimize_champion_build(
            yone,
            kits["yone"],
            list(db.items.values()),
            parse_combo_string("AA, Q, AA"),
            level=15,
            runes=illegal_2_plus_2,
            target=TargetProfile(max_hp=2200.0, armor=80.0, magic_resist=50.0),
            config=OptimizerConfig(
                objective=OptimizationObjective.TOTAL_DAMAGE,
                num_core_items=2,
                include_boots=True,
                beam_width=2,
                beam_shortlist_core=6,
                beam_shortlist_boots=2,
                optimize_keystones=False,
                optimize_minor_runes=True,
                fight_duration_seconds=5.0,
                top_k=1,
            ),
            rune_catalog=list(db.runes.values()),
        )

    incomplete = db.get_runes(["lethal_tempo", "brutal", "legend_alacrity"])
    repaired = optimize_champion_build(
        yone,
        kits["yone"],
        list(db.items.values()),
        parse_combo_string("AA, Q, AA"),
        level=15,
        runes=incomplete,
        target=TargetProfile(max_hp=2200.0, armor=80.0, magic_resist=50.0),
        config=OptimizerConfig(
            objective=OptimizationObjective.TOTAL_DAMAGE,
            num_core_items=2,
            include_boots=True,
            beam_width=2,
            beam_shortlist_core=6,
            beam_shortlist_boots=2,
            optimize_keystones=False,
            optimize_minor_runes=True,
            fight_duration_seconds=5.0,
            top_k=1,
        ),
        rune_catalog=list(db.runes.values()),
    )
    top_rep = repaired.recommendations[0]
    validate_build_runes(db.get_runes([top_rep.keystone_id or "lethal_tempo", *top_rep.minor_rune_ids]), require_complete=True)
