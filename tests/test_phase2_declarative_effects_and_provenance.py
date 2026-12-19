"""Phase 2 tests: provenance confidence, declarative ProcEffectTracker gating, attribution, and new champion plugins."""

from wr_damage_lab.champions import GenericChampionCalculator, TargetProfile, mechanic_for_champion
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.engine import (
    DamageModifiers,
    EffectTrigger,
    PenetrationProfile,
    ProcEffectTracker,
)
from wr_damage_lab.models import ConfidenceLevel, VerificationStatus, aggregate_champion_stats
from wr_damage_lab.simulator import (
    parse_combo_string,
    simulate_generic_combo,
    simulate_generic_timed_fight,
    simulate_hwei_combo,
    simulate_yone_combo,
)


def test_verification_confidence_reports_across_tiers() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    target = TargetProfile(max_hp=2200.0, armor=80.0, magic_resist=50.0)

    # Dedicated Yone/Hwei kits report VERIFIED passive & ability mechanics
    y_sim = simulate_yone_combo(db.get_champion("yone"), kits["yone"], parse_combo_string("Q, AA"), target=target)
    assert y_sim.verification is not None
    assert any(
        c.component == "Passive & ability mechanics" and c.status == VerificationStatus.VERIFIED
        for c in y_sim.verification.components
    )

    h_sim = simulate_hwei_combo(db.get_champion("hwei"), kits["hwei"], parse_combo_string("QQ"), target=target)
    assert h_sim.verification is not None
    assert any(
        c.component == "Passive & ability mechanics" and c.status == VerificationStatus.VERIFIED
        for c in h_sim.verification.components
    )

    # Registered plugin (Rumble) reports CALIBRATED_PLUGIN
    r_sim = simulate_generic_timed_fight(db.get_champion("rumble"), kits["rumble"], 5.0, target=target)
    assert r_sim.verification is not None
    assert any(
        c.component == "Passive & ability mechanics" and c.status == VerificationStatus.CALIBRATED_PLUGIN
        for c in r_sim.verification.components
    )

    # Unregistered kit reports IMPLEMENTED_UNVERIFIED rather than claiming verified certainty
    unplugged_id = next(
        cid for cid in db.champions if cid not in ("yone", "hwei") and type(mechanic_for_champion(cid)).__name__ == "NoSpecialMechanic"
    )
    u_sim = simulate_generic_timed_fight(db.get_champion(unplugged_id), kits[unplugged_id], 4.0, target=target)
    assert u_sim.verification is not None
    # Overall confidence is never HIGH for an imported kit; it drops to LOW when the kit
    # data-quality audit finds error-level defects (e.g. Ahri Q's collapsed magic+true damage).
    from wr_damage_lab.data_quality import cached_kit_audit

    u_audit = cached_kit_audit(kits[unplugged_id], db.get_champion(unplugged_id))
    expected = ConfidenceLevel.LOW if u_audit.error_count else ConfidenceLevel.MEDIUM
    assert u_sim.verification.overall_confidence == expected
    assert any(
        c.component == "Passive & ability mechanics" and c.status == VerificationStatus.IMPLEMENTED_UNVERIFIED
        for c in u_sim.verification.components
    )


def test_declarative_effect_engine_enforces_trigger_gating_and_attribution() -> None:
    tracker = ProcEffectTracker(["arcane_comet", "scorch", "electrocute", "cheap_shot", "sudden_impact", "courage_of_the_colossus"])
    pen = PenetrationProfile()
    mods = DamageModifiers()

    # 1. DoT ticks MUST NOT trigger spell/CC/dash procs
    dot_res = tracker.evaluate_hit(
        elapsed=0.0,
        level=15,
        event_triggers={EffectTrigger.ANY_HIT, EffectTrigger.ABILITY, EffectTrigger.DOT_TICK},
        is_ranged=False,
        is_ap_champ=True,
        bonus_ad=0.0,
        ap=200.0,
        attacker_total_hp=2000.0,
        attacker_bonus_hp=0.0,
        heal_and_shield_power=0.0,
        target_grievous_wounds=0.0,
        target_max_hp=2000.0,
        target_current_hp=2000.0,
        target_armor=80.0,
        target_mr=50.0,
        phys_pen=pen,
        mag_pen=pen,
        modifiers=mods,
    )
    assert dot_res.magical_damage == 0.0
    assert dot_res.true_damage == 0.0
    assert dot_res.shielding_done == 0.0

    # 2. Non-CC / non-dash ability triggers Comet & Scorch, NOT Cheap Shot / Colossus / Sudden Impact
    spell_res = tracker.evaluate_hit(
        elapsed=0.5,
        level=15,
        event_triggers={EffectTrigger.ANY_HIT, EffectTrigger.ABILITY},
        is_ranged=False,
        is_ap_champ=True,
        bonus_ad=0.0,
        ap=200.0,
        attacker_total_hp=2000.0,
        attacker_bonus_hp=0.0,
        heal_and_shield_power=0.0,
        target_grievous_wounds=0.0,
        target_max_hp=2000.0,
        target_current_hp=2000.0,
        target_armor=80.0,
        target_mr=50.0,
        phys_pen=pen,
        mag_pen=pen,
        modifiers=mods,
    )
    assert spell_res.magical_damage > 0.0
    assert spell_res.true_damage == 0.0
    assert spell_res.shielding_done == 0.0
    assert "arcane_comet" in spell_res.damage_by_source
    assert "scorch" in spell_res.damage_by_source

    # 3. CC + Dash hit triggers Cheap Shot, Sudden Impact, and Colossus shield
    cc_dash_res = tracker.evaluate_hit(
        elapsed=1.0,
        level=15,
        event_triggers={EffectTrigger.ANY_HIT, EffectTrigger.ABILITY, EffectTrigger.CC, EffectTrigger.DASH},
        is_ranged=False,
        is_ap_champ=True,
        bonus_ad=0.0,
        ap=200.0,
        attacker_total_hp=2400.0,
        attacker_bonus_hp=400.0,
        heal_and_shield_power=0.0,
        target_grievous_wounds=0.0,
        target_max_hp=2000.0,
        target_current_hp=2000.0,
        target_armor=80.0,
        target_mr=50.0,
        phys_pen=pen,
        mag_pen=pen,
        modifiers=mods,
    )
    assert cc_dash_res.true_damage > 0.0
    assert cc_dash_res.shielding_done > 0.0
    assert "cheap_shot" in cc_dash_res.damage_by_source
    assert "sudden_impact" in cc_dash_res.damage_by_source

    # 4. Simulator attribution populates proc_damage_by_source
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    ahri_sim = simulate_generic_timed_fight(
        db.get_champion("ahri"),
        kits["ahri"],
        5.0,
        items=db.get_items(["ludens_echo"]),
        runes=db.get_runes(["arcane_comet", "scorch"]),
        target=TargetProfile(max_hp=2200.0, armor=80.0, magic_resist=50.0),
    )
    assert ahri_sim.proc_damage_by_source.get("ludens_echo", 0.0) > 0.0
    assert ahri_sim.proc_damage_by_source.get("arcane_comet", 0.0) > 0.0


def test_vladimir_sett_rumble_morgana_riven_swain_fiddlesticks_mechanics() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    target = TargetProfile(max_hp=2600.0, armor=90.0, magic_resist=60.0)

    # Vladimir Crimson Pact: Warmog's bonus HP increases AP; Deathcap AP increases bonus HP
    vlad = db.get_champion("vladimir")
    vlad_kit = kits["vladimir"]
    v_naked = GenericChampionCalculator(vlad_kit, aggregate_champion_stats(vlad, 15, [], [])).effective_stats
    v_warmog = GenericChampionCalculator(
        vlad_kit, aggregate_champion_stats(vlad, 15, db.get_items(["warmogs_armor"]), [])
    ).effective_stats
    v_dcap = GenericChampionCalculator(
        vlad_kit, aggregate_champion_stats(vlad, 15, db.get_items(["rabadons_deathcap"]), [])
    ).effective_stats
    assert v_warmog.effective_ap > v_naked.effective_ap
    assert v_dcap.base_stats.bonus_health > v_naked.base_stats.bonus_health

    # Sett W Haymaker deals substantial true damage + grants Grit shield (replacing 2.0 stub)
    sett_sim = simulate_generic_combo(
        db.get_champion("sett"),
        kits["sett"],
        parse_combo_string("Q, AA, AA, W"),
        items=db.get_items(["trinity_force", "steraks_gage"]),
        target=target,
    )
    assert sett_sim.totals.true > 150.0
    assert sett_sim.shielding_done > 200.0

    assert kits["morgana"].e.components == []  # shield only, no damage
    # Rumble, Morgana, Riven, Swain, Fiddlesticks, Vladimir all execute rich multi-tick/heal/shield simulations
    for cid in ("rumble", "morgana", "riven", "swain", "fiddlesticks", "vladimir"):
        sim = simulate_generic_timed_fight(
            db.get_champion(cid),
            kits[cid],
            7.0,
            target=target,
        )
        # Morgana E (Black Shield) is a shield; until M2 the importer turned "可吸收70魔法伤害"
        # into 70-310 magic *damage* per cast, which is what lifted her above 650 (DECISIONS D-007).
        assert sim.totals.total > (450.0 if cid == "morgana" else 650.0)
        if cid in ("morgana", "swain", "fiddlesticks", "vladimir"):
            assert sim.healing_done > 50.0
        if cid in ("rumble", "riven"):
            assert sim.shielding_done > 50.0

    # With AP items, Morgana W multi-tick and total damage scale strongly
    morgana_ap = simulate_generic_timed_fight(
        db.get_champion("morgana"),
        kits["morgana"],
        7.0,
        items=db.get_items(["ludens_echo", "rabadons_deathcap"]),
        target=target,
    )
    # Floor was 1200 while Black Shield dealt phantom damage (D-007); assert the AP scaling directly.
    morgana_naked = simulate_generic_timed_fight(db.get_champion("morgana"), kits["morgana"], 7.0, target=target)
    assert morgana_ap.totals.total > 900.0
    assert morgana_ap.totals.total > 1.5 * morgana_naked.totals.total
    assert morgana_ap.healing_done > 150.0
