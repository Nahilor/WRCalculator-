"""Tests covering dynamic enemy sustain/shields, recurring passives, expanded plugins, and optimizer upgrades."""

from wr_damage_lab.champions import GenericAbilitySpec, GenericChampionKitDefinition, TargetProfile, mechanic_for_champion
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.engine import DamageType, applied_anti_shield_reduction, applied_grievous_wounds
from wr_damage_lab.optimizer import OptimizationObjective, OptimizerConfig, analyze_enemy_team, optimize_champion_build
from wr_damage_lab.simulator import (
    parse_combo_string,
    simulate_generic_timed_fight,
    simulate_hwei_combo,
    simulate_yone_combo,
)


def test_dynamic_enemy_heal_and_shield_counters_reduce_target_remaining_hp() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    darius = db.get_champion("darius")
    darius_kit = kits["darius"]

    assert applied_grievous_wounds({"mortal_reminder"}, has_physical=True, has_magical=False) == 0.50
    assert applied_grievous_wounds({"morellonomicon"}, has_physical=False, has_magical=True) == 0.50
    assert applied_anti_shield_reduction({"serpents_fang"}, is_ranged=False) == 0.50
    assert applied_anti_shield_reduction({"oceanids_trident"}, is_ranged=True) == 0.35

    # Enemy with strong healing-per-second: Mortal Reminder cuts healing by 50%, lowering remaining HP
    healer_target = TargetProfile(max_hp=3200.0, armor=120.0, magic_resist=70.0, enemy_heal_per_sec=140.0)
    no_gw = simulate_generic_timed_fight(
        darius,
        darius_kit,
        7.0,
        items=db.get_items(["trinity_force", "seryldas_grudge"]),
        target=healer_target,
    )
    with_gw = simulate_generic_timed_fight(
        darius,
        darius_kit,
        7.0,
        items=db.get_items(["trinity_force", "mortal_reminder"]),
        target=healer_target,
    )
    assert with_gw.target_remaining_hp < no_gw.target_remaining_hp

    # Enemy with periodic shield: Serpent's Fang / Oceanid's Trident cuts shield in combat
    shielded_target = TargetProfile(
        max_hp=2600.0, armor=80.0, magic_resist=50.0, enemy_shield_amount=700.0, enemy_shield_cooldown=8.0
    )
    hwei = db.get_champion("hwei")
    hwei_kit = kits["hwei"]
    hwei_steps = parse_combo_string("WE, EE, QQ, R, QW")
    no_anti_shield = simulate_hwei_combo(
        hwei, hwei_kit, hwei_steps, items=db.get_items(["ludens_echo", "horizon_focus"]), target=shielded_target
    )
    with_anti_shield = simulate_hwei_combo(
        hwei, hwei_kit, hwei_steps, items=db.get_items(["ludens_echo", "oceanids_trident"]), target=shielded_target
    )
    assert with_anti_shield.target_remaining_hp < no_anti_shield.target_remaining_hp

    # Team comp analyzer auto-populates sustain & shield parameters on WeightedTarget profiles
    comp = analyze_enemy_team(["aatrox", "soraka", "lulu", "orianna", "jinx"], db.champions, kits)
    aatrox_prof = next(e.target_profile for e in comp.enemies if e.champion_id == "aatrox")
    lulu_prof = next(e.target_profile for e in comp.enemies if e.champion_id == "lulu")
    assert aatrox_prof.enemy_heal_per_sec > 0.0
    assert lulu_prof.enemy_shield_amount > 0.0

    # Yone simulator also tracks enemy shields cleanly
    yone = db.get_champion("yone")
    yone_steps = parse_combo_string("E, AA, Q, AA, W, R, AA, E2")
    y_no_fang = simulate_yone_combo(
        yone, kits["yone"], yone_steps, items=db.get_items(["youmuus_ghostblade"]), target=shielded_target
    )
    y_with_fang = simulate_yone_combo(
        yone, kits["yone"], yone_steps, items=db.get_items(["serpents_fang"]), target=shielded_target
    )
    assert y_with_fang.target_remaining_hp < y_no_fang.target_remaining_hp


def test_expanded_champion_mechanics_and_recurring_data_passives() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    target = TargetProfile(max_hp=2500.0, armor=90.0, magic_resist=60.0)

    for cid in ("zed", "lux", "orianna", "akali", "aatrox", "garen", "ezreal", "tristana", "xayah", "kalista"):
        champ = db.get_champion(cid)
        kit = kits[cid]
        assert type(mechanic_for_champion(cid)).__name__ != "ChampionMechanic"
        sim = simulate_generic_timed_fight(champ, kit, 6.0, target=target)
        assert sim.totals.total > 500.0

    # Verify Ezreal's Rising Spell Force stacks bonus attack speed across casts
    ezreal = db.get_champion("ezreal")
    ez_sim = simulate_generic_timed_fight(ezreal, kits["ezreal"], 6.0, target=target)
    assert ez_sim.breakdown_by_action["aa"].count >= 3

    # Verify GenericAbilitySpec.passive_trigger="every_n_aas" fires repeatedly (no plugin override)
    custom_champ = db.get_champion("ashe")
    custom_passive = GenericAbilitySpec(
        id="test_onhit_passive",
        name="Recurring Bolt",
        slot="passive",
        passive_trigger="every_n_aas",
        passive_every_n=2,
        components=[
            {
                "label": "bolt",
                "damage_type": DamageType.MAGICAL,
                "base_damage": [50.0],
                "ap_ratio": 0.25,
            }
        ],
    )
    base_kit = kits["ashe"]
    assert isinstance(base_kit, GenericChampionKitDefinition)
    mod_kit = base_kit.model_copy(update={"passive": custom_passive})
    # Use a synthetic champion_id with no plugin override so generic data-passive engine fires directly
    synth_champ = custom_champ.model_copy(update={"id": "_synthetic_archer"})
    mod_kit = mod_kit.model_copy(update={"champion_id": "_synthetic_archer"})
    rec_sim = simulate_generic_timed_fight(
        synth_champ,
        mod_kit,
        8.0,
        items=db.get_items(["nashors_tooth"]),
        target=target,
    )
    assert rec_sim.breakdown_by_action["passive"].count >= 2


def test_simulated_boot_enchantment_and_2_swap_refinement() -> None:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    yone = db.get_champion("yone")

    res = optimize_champion_build(
        yone,
        kits["yone"],
        list(db.items.values()),
        parse_combo_string("E, AA, Q, AA, W, R, AA, E2"),
        level=15,
        target=TargetProfile(max_hp=2800.0, armor=110.0, magic_resist=70.0),
        config=OptimizerConfig(
            objective=OptimizationObjective.TOTAL_DAMAGE,
            num_core_items=3,
            include_boots=True,
            include_enchantment=True,
            beam_width=4,
            beam_shortlist_core=12,
            beam_shortlist_boots=2,
            refine_by_1_swap=True,
            refine_by_2_swap=True,
            top_k=2,
        ),
    )
    assert len(res.recommendations) == 2
    top = res.recommendations[0]
    # Base item_ids retains boots + num_core_items without bloating slot count, while enchantment is simulated
    assert len(top.item_ids) == 4
    assert top.enchantment_id is not None
    assert top.simulation.totals.total > 3000.0
