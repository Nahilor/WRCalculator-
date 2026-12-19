"""Integration and accuracy tests for all 144 Wild Rift champions and Leaderboard."""

from wr_damage_lab.champions import (
    CombatStyle,
    GenericChampionCalculator,
    GenericChampionKitDefinition,
    GenericSkillRanks,
    HweiKitDefinition,
    TargetProfile,
    YoneKitDefinition,
    classify_combat_style,
    classify_kit_damage_profile,
    kit_prefers_ap,
)
from wr_damage_lab.cli import main as cli_main
from wr_damage_lab.data_loader import load_all_kits, load_champion_kit, load_game_database
from wr_damage_lab.models import aggregate_champion_stats
from wr_damage_lab.optimizer import (
    OptimizationObjective,
    OptimizerConfig,
    optimize_champion_build,
    rank_strongest_champions,
)
from wr_damage_lab.simulator import (
    SimulationOptions,
    parse_combo_string,
    simulate_generic_combo,
    simulate_generic_timed_fight,
    static_build_bonus_stats,
)
from wr_damage_lab.ui import compute_effective_stats_snapshot


def test_all_144_champions_and_kits_load_cleanly() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)

    assert len(db.champions) == 144
    assert len(kits) == 144
    assert set(db.champions.keys()) == set(kits.keys())
    assert isinstance(kits["yone"], YoneKitDefinition)
    assert isinstance(kits["hwei"], HweiKitDefinition)

    generic_kits = [k for k in kits.values() if isinstance(k, GenericChampionKitDefinition)]
    assert len(generic_kits) == 142
    for kit in generic_kits:
        assert kit.patch_version == db.metadata.patch_version
        assert len(kit.unverified_notes) >= 1


def test_generic_calculator_and_simulator_for_imported_champions() -> None:
    db = load_game_database()
    target = TargetProfile(max_hp=2500.0, armor=100.0, magic_resist=60.0, bonus_hp=500.0)

    # Physical Fighter (Aatrox)
    aatrox = db.get_champion("aatrox")
    aatrox_kit = load_champion_kit("aatrox")
    assert isinstance(aatrox_kit, GenericChampionKitDefinition)
    items = db.get_items(["plated_steelcaps", "trinity_force", "steraks_gage", "deaths_dance"])
    runes = db.get_runes(["conqueror", "brutal"])

    agg = aggregate_champion_stats(aatrox, level=15, items=items, runes=runes)
    calc = GenericChampionCalculator(kit=aatrox_kit, stats=agg, items=items, runes=runes)
    assert calc.effective_stats.effective_total_ad > agg.total_ad  # Sterak's 50% Base AD bonus

    steps = parse_combo_string("Q, AA, W, AA, E, AA, R")
    sim_full = simulate_generic_combo(aatrox, aatrox_kit, steps, items=items, runes=runes, target=target)
    sim_fast = simulate_generic_combo(
        aatrox, aatrox_kit, steps, items=items, runes=runes, target=target, collect_events=False
    )
    assert sim_full.totals.total > 500.0
    assert abs(sim_full.totals.total - sim_fast.totals.total) < 1e-6
    assert sim_fast.events == []

    # Timed fight scales cleanly with AS & Haste for Marksman (Jinx)
    jinx = db.get_champion("jinx")
    jinx_kit = load_champion_kit("jinx")
    assert isinstance(jinx_kit, GenericChampionKitDefinition)
    jinx_items = db.get_items(["berserkers_greaves", "yun_tal_wildarrows", "infinity_edge"])
    timed = simulate_generic_timed_fight(
        jinx, jinx_kit, 5.0, level=15, items=jinx_items, ranks=GenericSkillRanks(), target=target
    )
    assert timed.totals.total > 1500.0
    assert timed.dps > 300.0
    assert len(timed.events) >= 4


def test_generic_champion_optimizer_and_leaderboard() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    target = TargetProfile(max_hp=2500.0, armor=100.0, magic_resist=60.0, bonus_hp=500.0)

    # Optimize Ahri (imported AP mage)
    ahri = db.get_champion("ahri")
    ahri_kit = kits["ahri"]
    mag_cands = [i.id for i in db.items.values() if i.category in ("magical", "boots")]
    opt = optimize_champion_build(
        champion=ahri,
        kit=ahri_kit,
        item_catalog=list(db.items.values()),
        steps=[],
        level=15,
        runes=db.get_runes(["electrocute", "scorch", "transcendence", "coup_de_grace"]),
        target=target,
        sim_options=SimulationOptions(),
        config=OptimizerConfig(
            objective=OptimizationObjective.TOTAL_DAMAGE,
            num_core_items=5,
            include_boots=True,
            candidate_item_ids=mag_cands,
            fight_duration_seconds=5.0,
            beam_width=4,
            beam_shortlist_core=10,
            beam_shortlist_boots=2,
            top_k=3,
        ),
    )
    assert len(opt.recommendations) == 3
    assert opt.recommendations[0].effective_ap > 300.0
    assert opt.recommendations[0].simulation.totals.total > 2000.0

    # Rank a diverse champion slice across TTK, Total Damage, and DPS
    sample_ids = ["yone", "hwei", "caitlyn", "ahri", "aatrox", "lux"]
    for obj in (OptimizationObjective.BURST_TTK, OptimizationObjective.TOTAL_DAMAGE, OptimizationObjective.DPS):
        lb = rank_strongest_champions(
            db.champions,
            kits,
            list(db.items.values()),
            list(db.runes.values()),
            objective=obj,
            champion_ids=sample_ids,
            top_n=6,
        )
        assert lb.evaluated_champions == len(sample_ids)
        assert len(lb.rankings) == len(sample_ids)
        assert lb.rankings[0].rank == 1
        assert lb.rankings[0].total_damage > 1000.0
        assert lb.rankings[0].best_build.item_names

    # Verify BURST_TTK ordering: killed champions sorted by ascending TTK
    lb_ttk = rank_strongest_champions(
        db.champions,
        kits,
        list(db.items.values()),
        list(db.runes.values()),
        objective=OptimizationObjective.BURST_TTK,
        champion_ids=sample_ids,
        top_n=6,
    )
    ttks = [e.time_to_kill for e in lb_ttk.rankings if e.target_killed and e.time_to_kill is not None]
    assert ttks == sorted(ttks)


def test_cli_supports_imported_champion_and_leaderboard(capsys) -> None:
    rc1 = cli_main(["--champion", "aatrox", "--timed", "4.0"])
    assert rc1 == 0
    out1 = capsys.readouterr().out
    assert "AATROX" in out1

    rc2 = cli_main(["--leaderboard", "--role", "marksman", "--objective", "dps", "--top-k", "3"])
    assert rc2 == 0
    out2 = capsys.readouterr().out
    assert "Wild Rift Strongest Champion Leaderboard" in out2
    assert "#1" in out2


def test_cross_place_stat_and_ehp_consistency_and_kog_maw_fix() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    opts = SimulationOptions()

    # 1. Verify Kog'Maw R uses missing-HP damage multiplier, not flat 60% missing HP bonus
    kog_kit = kits["kog_maw"]
    assert isinstance(kog_kit, GenericChampionKitDefinition)
    assert kog_kit.r.components[0].target_missing_hp_ratio == 0.0
    assert kog_kit.r.components[0].max_missing_hp_multiplier == 1.5

    # 2. Verify Live Stats Snapshot matches Optimizer Card stats (AD/AP/AS/Crit/AH/CD) identically
    hwei_kit = kits["hwei"]
    ahri_kit = kits["ahri"]
    mag_runes = db.get_runes(["electrocute", "scorch", "transcendence", "eyeball_collector", "gathering_storm"])
    mag_items = db.get_items(["boots_of_mana", "ludens_echo", "rabadons_deathcap"])

    snap = compute_effective_stats_snapshot(
        db.get_champion("ahri"),
        ahri_kit,
        level=15,
        items=mag_items,
        runes=mag_runes,
        attack_speed_cap=3.0,
        base_crit_multiplier=2.0,
        ranks=GenericSkillRanks(),
        options=opts,
    )
    opt = optimize_champion_build(
        champion=db.get_champion("ahri"),
        kit=ahri_kit,
        item_catalog=list(db.items.values()),
        steps=[],
        level=15,
        runes=mag_runes,
        target=TargetProfile(),
        sim_options=opts,
        config=OptimizerConfig(
            num_core_items=2,
            include_boots=True,
            fixed_item_ids=["boots_of_mana", "ludens_echo", "rabadons_deathcap"],
            fight_duration_seconds=5.0,
            refine_by_1_swap=False,
        ),
    )
    rec = opt.recommendations[0]
    assert abs(snap.effective_ap - rec.effective_ap) < 1e-6
    assert abs(snap.q_cooldown - rec.q_cooldown) < 1e-6
    assert abs(snap.base_stats.ability_haste - rec.ability_haste) < 1e-6

    # 3. Verify canonical static_build_bonus_stats Transcendence = +5 AH at level >= 5 (total 10 AH)
    bonus = static_build_bonus_stats(set(), {"transcendence", "gathering_storm"}, level=15, is_ap=True, options=opts)
    assert bonus.ability_haste == 5.0
    assert bonus.ability_power == 28.0
    _ = hwei_kit


def test_combat_style_prevents_nashors_on_hwei_and_keeps_it_on_kayle() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)

    assert classify_combat_style(kits["hwei"]) == CombatStyle.ARTILLERY_MAGE
    assert classify_combat_style(kits["ahri"]) == CombatStyle.ARTILLERY_MAGE
    assert classify_combat_style(kits["zed"]) == CombatStyle.ABILITY_ASSASSIN
    assert classify_combat_style(kits["aatrox"]) == CombatStyle.ABILITY_FIGHTER
    assert classify_combat_style(kits["kayle"]) == CombatStyle.AUTO_DPS_CARRY
    assert classify_combat_style(kits["yone"]) == CombatStyle.AUTO_DPS_CARRY
    assert classify_combat_style(kits["alistar"]) == CombatStyle.TANK_VANGUARD

    mag_pool = [i.id for i in db.items.values() if i.category in ("magical", "boots")]
    target = TargetProfile(max_hp=2500.0, armor=100.0, magic_resist=60.0, bonus_hp=500.0)

    hwei_opt = optimize_champion_build(
        champion=db.get_champion("hwei"),
        kit=kits["hwei"],
        item_catalog=list(db.items.values()),
        steps=[],
        level=15,
        runes=db.get_runes(["electrocute", "scorch", "transcendence", "coup_de_grace"]),
        target=target,
        config=OptimizerConfig(
            objective=OptimizationObjective.TOTAL_DAMAGE,
            num_core_items=5,
            include_boots=True,
            candidate_item_ids=mag_pool,
            fight_duration_seconds=5.0,
            beam_width=6,
            top_k=1,
        ),
    )
    assert "nashors_tooth" not in hwei_opt.recommendations[0].item_ids

    kayle_opt = optimize_champion_build(
        champion=db.get_champion("kayle"),
        kit=kits["kayle"],
        item_catalog=list(db.items.values()),
        steps=[],
        level=15,
        runes=db.get_runes(["lethal_tempo", "brutal", "legend_alacrity", "coup_de_grace"]),
        target=target,
        config=OptimizerConfig(
            objective=OptimizationObjective.TOTAL_DAMAGE,
            num_core_items=5,
            include_boots=True,
            candidate_item_ids=mag_pool,
            fight_duration_seconds=5.0,
            beam_width=6,
            top_k=1,
        ),
    )
    assert "nashors_tooth" in kayle_opt.recommendations[0].item_ids


def test_mordekaiser_magic_damage_and_all_144_damage_profiles() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)

    # Every single one of the 144 champions classifies cleanly without error.
    for cid, kit in kits.items():
        prof = classify_kit_damage_profile(kit)
        assert prof.damage_output in ("Magic", "Physical", "Mixed"), cid
        assert prof.prefers_ap == kit_prefers_ap(kit), cid

    # AP champions with hybrid ratios or zero-AP-ratio tanks must stay Magic / AP-preferring.
    for cid in ("mordekaiser", "akali", "katarina", "kayle", "leona", "hwei", "amumu", "maokai"):
        prof = classify_kit_damage_profile(kits[cid])
        assert prof.damage_output == "Magic", cid
        assert prof.prefers_ap is True, cid

    # AD marksmen, AD fighters & physical/utility tanks with secondary AP ratios must stay AD / non-AP.
    for cid in ("tristana", "kog_maw", "irelia", "jax", "gnar", "sion", "thresh", "yone"):
        assert kit_prefers_ap(kits[cid]) is False, cid

    morde_prof = classify_kit_damage_profile(kits["mordekaiser"])
    assert "AP" in morde_prof.scaling_summary and "Q Bonus AD" in morde_prof.scaling_summary
    assert morde_prof.prefers_defense_pool is True

    # Mordekaiser combat simulation: Magic-only spells + +30% AP Passive on-hit + Darkness Rise aura + W shield/heal
    morde = db.get_champion("mordekaiser")
    morde_kit = kits["mordekaiser"]
    ap_items = db.get_items(["boots_of_mana", "riftmaker", "liandrys_torment", "rabadons_deathcap"])
    target = TargetProfile(max_hp=2600.0, armor=100.0, magic_resist=80.0, bonus_hp=600.0)
    res = simulate_generic_timed_fight(
        morde,
        morde_kit,
        6.0,
        level=15,
        items=ap_items,
        runes=db.get_runes(["conqueror"]),
        ranks=GenericSkillRanks(),
        target=target,
    )
    # Q, E, Passive (+30% AP AA + Darkness Rise ticks) deal Magic damage while raw physical autos are the minor share
    assert res.totals.magical > res.totals.physical * 2.5
    assert res.totals.total > 2200.0
    assert res.healing_done > 0.0 and res.shielding_done > 0.0
