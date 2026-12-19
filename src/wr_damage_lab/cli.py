"""Thin CLI interface to test Wild Rift Damage Lab combo simulations and build optimizer."""

import argparse
from collections.abc import Sequence

from wr_damage_lab.localization import champion_display_name, champion_display_title
from wr_damage_lab.champions import (
    GenericSkillRanks,
    HweiSkillRanks,
    TargetProfile,
    YoneSkillRanks,
    is_generic_kit,
    is_hwei_kit,
)
from wr_damage_lab.data_loader import (
    ChampionKit,
    load_all_kits,
    load_champion_kit,
    load_game_database,
)
from wr_damage_lab.engine import CritMode
from wr_damage_lab.optimizer import (
    ChampionLeaderboardResult,
    OptimizationObjective,
    OptimizationResult,
    OptimizerConfig,
    analyze_enemy_champion,
    analyze_enemy_team,
    champion_archetype,
    kit_prefers_ap,
    optimize_champion_build,
    optimize_champion_build_progression,
    rank_strongest_champions,
)
from wr_damage_lab.simulator import (
    ComboSimulationResult,
    SimulationOptions,
    parse_combo_string,
    simulate_generic_combo,
    simulate_generic_timed_fight,
    simulate_hwei_combo,
    simulate_timed_hwei_fight,
    simulate_timed_yone_fight,
    simulate_yone_combo,
)


def format_simulation_report(result: ComboSimulationResult) -> str:
    """Render a human-readable chronological timeline and damage breakdown."""
    lines: list[str] = []
    lines.append(
        f"=== Wild Rift Damage Lab: {result.champion_id.upper()} "
        f"(Level {result.level}, Gold {result.total_gold_cost}g) ==="
    )
    lines.append(
        f"Total Damage: {result.totals.total:.1f} | Duration: {result.duration_seconds:.2f}s | "
        f"DPS: {result.dps:.1f}"
    )
    kill_str = (
        f"YES (TTK {result.time_to_kill:.2f}s)"
        if result.target_killed and result.time_to_kill is not None
        else f"NO (Remaining HP: {result.target_remaining_hp:.1f}/{result.target_initial_hp:.1f})"
    )
    lines.append(f"Target Killed: {kill_str}")
    lines.append("")
    lines.append("Damage by Type:")
    lines.append(
        f"  Physical: {result.totals.physical:8.1f} ({result.damage_type_shares['physical']:5.1f}%)"
    )
    lines.append(
        f"  Magical:  {result.totals.magical:8.1f} ({result.damage_type_shares['magical']:5.1f}%)"
    )
    lines.append(
        f"  True:     {result.totals.true:8.1f} ({result.damage_type_shares['true']:5.1f}%)"
    )
    lines.append("")
    lines.append("Breakdown by Action:")
    for action_name, b in result.breakdown_by_action.items():
        lines.append(
            f"  {action_name:<10} x{b.count:<2} | Total {b.total:8.1f} "
            f"(Phys {b.physical:7.1f}, Mag {b.magical:7.1f}, True {b.true:7.1f})"
        )
    lines.append("")
    lines.append("Chronological Timeline:")
    lines.append(
        "  Time(s)  Action     Event                                      Phys     Mag    True   Total   TargetHP"
    )
    for ev in result.events:
        lines.append(
            f"  {ev.timestamp:6.2f}   {ev.action.value:<9}  {ev.description:<40} "
            f"{ev.physical_damage:6.1f}  {ev.magical_damage:6.1f}  {ev.true_damage:6.1f}  "
            f"{ev.total_damage:6.1f}   {ev.target_hp_after:7.1f}"
        )
    return "\n".join(lines)


def format_optimization_report(result: OptimizationResult) -> str:
    """Render top-K recommended builds from the optimizer."""
    lines: list[str] = []
    champ_title = (
        result.recommendations[0].simulation.champion_id.title()
        if result.recommendations
        else "Champion"
    )
    lines.append(
        f"=== {champ_title} Build Optimizer ({result.objective.value}) | "
        f"Evaluated {result.evaluated_builds} builds in {result.elapsed_ms:.1f} ms ==="
    )
    for rec in result.recommendations:
        sim = rec.simulation
        lines.append("")
        lines.append(
            f"#{rec.rank} | {rec.keystone_name + ' | ' if rec.keystone_name else ''}"
            f"Score: {rec.score:.1f} | Total Dmg: {sim.totals.total:.1f} | "
            f"DPS: {sim.dps:.1f} | EHP: {rec.average_ehp:.0f} | Cost: {rec.total_gold_cost}g"
        )
        if rec.effective_ap > rec.effective_total_ad:
            lines.append(
                f"   Stats: AP {rec.effective_ap:.1f} | AH {rec.ability_haste:.0f} | "
                f"Magic Pen {rec.flat_magic_pen:.0f} + {rec.pct_magic_pen * 100:.0f}% | Q CD {rec.q_cooldown:.2f}s"
            )
        else:
            lines.append(
                f"   Stats: AD {rec.effective_total_ad:.1f} | Crit {rec.effective_crit_chance * 100:.0f}% | "
                f"AS {rec.total_attack_speed:.2f} | Q CD {rec.q_cooldown:.2f}s"
            )
        lines.append(f"   Items: {', '.join(rec.item_names)}")
    return "\n".join(lines)


def format_leaderboard_report(result: ChampionLeaderboardResult) -> str:
    """Render cross-champion Strongest Champion rankings with each champion's optimal build."""
    lines: list[str] = [
        f"=== Wild Rift Strongest Champion Leaderboard ({result.objective.value}) | "
        f"{result.evaluated_champions} Champions, {result.evaluated_builds} Builds in {result.elapsed_ms:.1f} ms ==="
    ]
    for entry in result.rankings:
        ttk_str = f"{entry.time_to_kill:.2f}s" if entry.time_to_kill is not None else "No Kill"
        lines.append(
            f"#{entry.rank:<3} | {entry.champion_name:<16} ({entry.archetype:<8}) | "
            f"TTK: {ttk_str:<7} | Dmg: {entry.total_damage:7.1f} | DPS: {entry.dps:7.1f} | "
            f"Keystone: {entry.keystone_name} | {', '.join(entry.best_build.item_names)}"
            + (f" | Data: {entry.data_confidence}" if entry.data_confidence else "")
        )
    low = [e.champion_name for e in result.rankings if e.data_confidence == "low"]
    if low:
        lines.append(
            f"WARNING: {len(low)} ranked champion(s) have LOW kit-data confidence "
            f"(known import errors; run `wr-lab --audit-data`): {', '.join(low)}"
        )
    return "\n".join(lines)


def _default_loadout_for_kit(champion_id: str, kit: ChampionKit) -> tuple[str, str, str]:
    if champion_id == "yone":
        return (
            "berserkers_greaves,blade_of_the_ruined_king,infinity_edge,mortal_reminder,immortal_shieldbow",
            "lethal_tempo,brutal,legend_alacrity,coup_de_grace,sudden_impact",
            "E, AA, Q, AA, W, R, AA, Q, AA, E2",
        )
    if champion_id == "hwei":
        return (
            "boots_of_mana,ludens_echo,rabadons_deathcap,infinity_orb,void_staff",
            "electrocute,scorch,transcendence,gathering_storm,coup_de_grace",
            "WE, EE, QQ, R, QW, AA",
        )
    arch = champion_archetype(kit)
    if kit_prefers_ap(kit) or arch in ("mage", "support"):
        return (
            "boots_of_mana,ludens_echo,rabadons_deathcap,infinity_orb,void_staff",
            "electrocute,scorch,transcendence,gathering_storm,coup_de_grace",
            "Q, W, E, R, AA",
        )
    if arch == "marksman":
        return (
            "berserkers_greaves,yun_tal_wildarrows,infinity_edge,mortal_reminder,blade_of_the_ruined_king",
            "lethal_tempo,brutal,legend_alacrity,coup_de_grace,eyeball_collector",
            "AA, Q, AA, W, AA, E, AA, R",
        )
    if arch == "assassin":
        return (
            "boots_of_dynamism,youmuus_ghostblade,duskblade_of_draktharr,seryldas_grudge,edge_of_night",
            "electrocute,sudden_impact,eyeball_collector,chain_assault,coup_de_grace",
            "E, Q, AA, W, R, AA",
        )
    if arch == "tank":
        return (
            "plated_steelcaps,sunfire_aegis,heartsteel,amaranth_twinguard,thornmail",
            "grasp_of_the_undying,unshakeable,perseverance,overgrowth,triumph",
            "Q, AA, W, E, AA, R",
        )
    return (
        "berserkers_greaves,trinity_force,steraks_gage,blade_of_the_ruined_king,deaths_dance",
        "conqueror,brutal,legend_alacrity,coup_de_grace,sudden_impact",
        "Q, AA, E, AA, W, R, AA",
    )


def _split_csv(raw: str) -> list[str]:
    return [s.strip() for s in raw.split(",") if s.strip()]


_COMBO_PRESETS: dict[str, str] = {
    "all-in": "E, AA, Q, AA, W, R, AA, Q, AA, E2",
    "short": "E, Q, AA, W, AA, E2",
    "dps": "AA, Q, AA, AA, Q, AA, W, AA, Q, AA",
    "burst": "R, AA, Q, W, AA",
}

_TARGET_PRESETS: dict[str, tuple[float, float, float, float]] = {
    "squishy": (2100.0, 65.0, 42.0, 150.0),
    "bruiser": (3100.0, 130.0, 75.0, 900.0),
    "tank": (4500.0, 250.0, 150.0, 2100.0),
    "dummy": (2500.0, 100.0, 60.0, 500.0),
}


def main(argv: Sequence[str] | None = None) -> int:
    """Run a champion combo simulation or build optimization from command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Wild Rift Damage Lab CLI (Champion Combo Simulator & Optimizer)"
    )
    parser.add_argument(
        "--champion",
        default="yone",
        help="Champion ID to simulate/optimize (any of all 144 Wild Rift champions, default: yone)",
    )
    parser.add_argument("--level", type=int, default=15, help="Champion level (1-15)")
    parser.add_argument(
        "--items",
        default=None,
        help="Comma-separated item IDs (defaults to champion starter build)",
    )
    parser.add_argument(
        "--runes",
        default=None,
        help="Comma-separated rune IDs (defaults to champion starter rune page)",
    )
    parser.add_argument(
        "--preset",
        choices=list(_COMBO_PRESETS.keys()),
        default=None,
        help="Optional combo preset (overrides --combo)",
    )
    parser.add_argument(
        "--combo",
        default=None,
        help="Combo sequence (e.g. 'E, AA, Q, AA, W, R, AA, Q, AA, E2' or 'WE, EE, QQ, R, QW, AA')",
    )
    parser.add_argument(
        "--target",
        choices=list(_TARGET_PRESETS.keys()),
        default=None,
        help="Optional target preset (squishy, bruiser, tank, dummy)",
    )
    parser.add_argument("--target-hp", type=float, default=2500.0, help="Target max HP")
    parser.add_argument("--target-armor", type=float, default=100.0, help="Target armor")
    parser.add_argument("--target-mr", type=float, default=60.0, help="Target magic resist")
    parser.add_argument("--target-bonus-hp", type=float, default=500.0, help="Target bonus HP")
    parser.add_argument(
        "--crit-mode",
        choices=[m.value for m in CritMode],
        default=CritMode.EXPECTED.value,
        help="Crit evaluation mode",
    )
    parser.add_argument("--list-champions", action="store_true", help="List available champions and exit")
    parser.add_argument("--list-items", action="store_true", help="List available items and exit")
    parser.add_argument("--list-runes", action="store_true", help="List available runes and exit")
    parser.add_argument(
        "--audit-data",
        action="store_true",
        help="Audit champion kit data quality (import errors, placeholders) and exit",
    )

    # Strongest Champion Leaderboard flags
    parser.add_argument(
        "--leaderboard",
        action="store_true",
        help="Rank all 144 Wild Rift champions with their optimized best builds",
    )
    parser.add_argument(
        "--role",
        choices=["marksman", "assassin", "fighter", "mage", "tank", "support"],
        default=None,
        help="Optional champion role filter for --leaderboard",
    )

    # Optimizer flags
    parser.add_argument("--optimize", action="store_true", help="Run item build optimizer")
    parser.add_argument(
        "--objective",
        choices=[o.value for o in OptimizationObjective],
        default=OptimizationObjective.TOTAL_DAMAGE.value,
        help="Optimization objective",
    )
    parser.add_argument("--core-items", type=int, default=5, help="Number of core non-boots items (0-5)")
    parser.add_argument("--no-boots", action="store_true", help="Exclude boots in optimizer")
    parser.add_argument("--fixed-items", default="", help="Comma-separated fixed item IDs")
    parser.add_argument("--exclude-items", default="", help="Comma-separated excluded item IDs")
    parser.add_argument("--max-gold", type=int, default=None, help="Maximum gold budget")
    parser.add_argument("--min-crit", type=float, default=0.0, help="Min effective crit chance (0.0-1.0)")
    parser.add_argument("--top-k", type=int, default=5, help="Number of top builds to display")
    parser.add_argument(
        "--beam-width",
        type=int,
        default=10,
        help="Beam search width for optimizer (default 10; pass --exact for exhaustive search)",
    )
    parser.add_argument(
        "--exact",
        action="store_true",
        help="Run exact exhaustive optimizer search instead of beam search",
    )
    parser.add_argument(
        "--timed",
        type=float,
        default=None,
        help="Optional timed fight duration in seconds (AS & CD-aware weaving)",
    )
    parser.add_argument(
        "--optimize-keystones",
        action="store_true",
        help="Co-optimize Keystone runes alongside items",
    )
    parser.add_argument(
        "--surv-weight",
        type=float,
        default=0.0,
        help="Survivability (Average EHP) weight in optimizer scoring",
    )
    parser.add_argument(
        "--pool",
        choices=["auto", "physical", "magical", "bruiser", "ap_bruiser", "all"],
        default="auto",
        help="Item pool for optimizer (default: auto by champion)",
    )
    parser.add_argument(
        "--enemy-team",
        default="",
        help="Comma-separated enemy champion IDs (1-5) for team-composition build optimization",
    )
    parser.add_argument(
        "--enemy-champ",
        default="",
        help="Single enemy champion ID for 1v1 matchup optimization",
    )
    parser.add_argument(
        "--buy-order",
        action="store_true",
        help="Also output the 1->5 item buy-order path in --optimize mode",
    )

    draft = parser.add_argument_group("draft engine (M4, heuristic composition score; not a win probability)")
    draft.add_argument("--draft", action="store_true", help="Analyze/complete a draft instead of simulating")
    draft.add_argument("--enemy", default="", help="Enemy picks, e.g. 'baron=garen,jungle=amumu,mid=ahri'")
    draft.add_argument("--allies", default="", help="Own fixed picks, same format")
    draft.add_argument("--bans", default="", help="Comma-separated banned champion IDs")
    draft.add_argument("--draft-method", choices=["exhaustive", "beam"], default="exhaustive",
                       help="exhaustive (exact over the reduced candidate sets, default) or beam")
    draft.add_argument("--draft-candidates", type=int, default=6, help="Candidates kept per open position")
    draft.add_argument("--draft-beam", type=int, default=25, help="Beam width for --draft-method beam")

    args = parser.parse_args(argv)
    if args.draft:
        return _run_draft(args)
    db = load_game_database()

    if args.list_champions:
        kits = load_all_kits(expected_patch=db.metadata.patch_version)
        for cid in sorted(db.champions.keys()):
            c = db.champions[cid]
            arch = champion_archetype(kits[cid]) if cid in kits else "-"
            print(f"{c.id:<18} | {champion_display_name(c.id, c.name):<18} | {arch:<9} | {champion_display_title(c.id, c.title)}")
        return 0

    if args.audit_data:
        from wr_damage_lab.data_quality import audit_all_kits, render_markdown_summary

        report = audit_all_kits(
            load_all_kits(expected_patch=db.metadata.patch_version),
            db.champions,
            patch_version=db.metadata.patch_version,
        )
        print(render_markdown_summary(report, max_rows=60))
        return 0

    if args.list_items:
        for item in db.items.values():
            print(f"{item.id:<26} | {item.name:<26} | {item.cost}g")
        return 0

    if args.list_runes:
        for rune in db.runes.values():
            print(f"{rune.id:<18} | {rune.name:<18} | {rune.slot.value}")
        return 0

    if args.target:
        hp, armor, mr, bonus_hp = _TARGET_PRESETS[args.target]
        target = TargetProfile(max_hp=hp, armor=armor, magic_resist=mr, bonus_hp=bonus_hp)
    else:
        target = TargetProfile(
            max_hp=args.target_hp,
            armor=args.target_armor,
            magic_resist=args.target_mr,
            bonus_hp=args.target_bonus_hp,
        )
    sim_options = SimulationOptions(
        crit_mode=CritMode(args.crit_mode),
        attack_speed_cap=db.metadata.system_constants.attack_speed_cap,
        base_crit_multiplier=db.metadata.system_constants.base_crit_multiplier,
    )

    if args.leaderboard:
        kits = load_all_kits(expected_patch=db.metadata.patch_version)
        lb = rank_strongest_champions(
            db.champions,
            kits,
            list(db.items.values()),
            list(db.runes.values()),
            objective=OptimizationObjective(args.objective),
            archetype_filter=args.role,
            level=args.level,
            fight_duration_seconds=args.timed or 5.0,
            num_core_items=args.core_items,
            include_boots=not args.no_boots,
            survivability_weight=args.surv_weight,
            target=target,
            sim_options=sim_options,
            top_n=args.top_k,
        )
        print(format_leaderboard_report(lb))
        return 0

    champ = db.get_champion(args.champion)
    kit = load_champion_kit(args.champion, expected_patch=db.metadata.patch_version)
    default_items, default_runes, default_combo = _default_loadout_for_kit(args.champion, kit)

    rune_ids = _split_csv(args.runes or default_runes)
    combo_str = _COMBO_PRESETS[args.preset] if args.preset else (args.combo or default_combo)
    steps = parse_combo_string(combo_str)

    if is_hwei_kit(kit):
        ranks: YoneSkillRanks | HweiSkillRanks | GenericSkillRanks = HweiSkillRanks()
    elif is_generic_kit(kit):
        ranks = GenericSkillRanks()
    else:
        ranks = YoneSkillRanks()

    if args.optimize:
        fixed_ids = _split_csv(args.fixed_items)
        enemy_team_ids = _split_csv(args.enemy_team)
        enemy_champ_id = args.enemy_champ.strip()
        target_weights = None
        phys_threat = 0.5
        mag_threat = 0.5
        heal_threats = 0
        shield_threats = 0
        opt_target = target

        if enemy_team_ids or enemy_champ_id:
            kits_all = load_all_kits(expected_patch=db.metadata.patch_version)
            if enemy_team_ids:
                comp = analyze_enemy_team(enemy_team_ids, db.champions, kits_all, enemy_level=args.level)
                target_weights = comp.weighted_targets
                phys_threat = comp.physical_threat_share
                mag_threat = comp.magical_threat_share
                heal_threats = len(comp.healing_threats)
                shield_threats = len(comp.shield_threats)
                print(
                    f"Enemy Team Analysis: {', '.join(e.champion_name for e in comp.enemies)} | "
                    f"Threat: {phys_threat * 100:.0f}% AD / {mag_threat * 100:.0f}% AP | "
                    f"Heals: {comp.healing_threats or 'None'} | Shields: {comp.shield_threats or 'None'}"
                )
            else:
                ec = analyze_enemy_champion(
                    db.get_champion(enemy_champ_id),
                    kits_all[enemy_champ_id],
                    enemy_level=args.level,
                )
                opt_target = ec.target_profile
                phys_threat = ec.physical_share
                mag_threat = ec.magical_share
                heal_threats = 1 if ec.has_heavy_healing else 0
                shield_threats = 1 if ec.has_heavy_shields else 0
                print(
                    f"Matchup Target: {ec.champion_name} ({ec.archetype}) | "
                    f"HP {opt_target.max_hp:.0f} Armor {opt_target.armor:.0f} MR {opt_target.magic_resist:.0f} | "
                    f"Threat {phys_threat * 100:.0f}% AD / {mag_threat * 100:.0f}% AP"
                )

        auto_pool = (
            ("ap_bruiser" if (enemy_team_ids and args.surv_weight > 0) else "magical")
            if kit_prefers_ap(kit)
            else ("bruiser" if (enemy_team_ids and args.surv_weight > 0) else "physical")
        )
        pool_mode = auto_pool if args.pool == "auto" else args.pool
        allowed_cats = (
            {"physical", "boots"}
            if pool_mode == "physical"
            else {"magical", "boots"}
            if pool_mode == "magical"
            else {"physical", "defense", "boots"}
            if pool_mode == "bruiser"
            else {"magical", "defense", "boots"}
            if pool_mode == "ap_bruiser"
            else None
        )
        candidate_ids = (
            [i.id for i in db.items.values() if i.category in allowed_cats or i.id in fixed_ids]
            if allowed_cats is not None
            else None
        )
        opt_cfg = OptimizerConfig(
            objective=OptimizationObjective(args.objective),
            num_core_items=args.core_items,
            include_boots=not args.no_boots,
            fixed_item_ids=fixed_ids,
            excluded_item_ids=_split_csv(args.exclude_items),
            candidate_item_ids=candidate_ids,
            max_gold=args.max_gold,
            min_effective_crit_chance=args.min_crit,
            fight_duration_seconds=args.timed,
            optimize_keystones=args.optimize_keystones,
            survivability_weight=args.surv_weight,
            target_weights=target_weights,
            physical_threat_share=phys_threat,
            magical_threat_share=mag_threat,
            enemy_heal_threat_count=heal_threats,
            enemy_shield_threat_count=shield_threats,
            champion_focus_id=enemy_champ_id or None,
            top_k=args.top_k,
            beam_width=None if args.exact else args.beam_width,
        )
        opt_result = optimize_champion_build(
            champion=champ,
            kit=kit,
            item_catalog=list(db.items.values()),
            steps=steps,
            level=args.level,
            runes=db.get_runes(rune_ids),
            ranks=ranks,
            target=opt_target,
            sim_options=sim_options,
            rune_catalog=list(db.runes.values()),
            config=opt_cfg,
        )
        print(format_optimization_report(opt_result))
        if args.buy_order:
            prog = optimize_champion_build_progression(
                champion=champ,
                kit=kit,
                item_catalog=list(db.items.values()),
                steps=steps,
                runes=db.get_runes(rune_ids),
                ranks=ranks,
                target=opt_target,
                sim_options=sim_options,
                config=opt_cfg,
            )
            print("\nRecommended 1->5 Buy Path:")
            for st_step in prog.steps:
                print(
                    f"  Buy #{st_step.stage} (Lvl {st_step.level:2d}): {st_step.added_item_name:<24} | "
                    f"{st_step.total_gold_cost:5d}g | Dmg {st_step.total_damage:7.1f} | DPS {st_step.dps:6.1f}"
                )
        return 0

    item_ids = _split_csv(args.items or default_items)
    if is_hwei_kit(kit):
        assert isinstance(ranks, HweiSkillRanks)
        if args.timed is not None:
            result = simulate_timed_hwei_fight(
                champion=champ,
                kit=kit,
                fight_duration_seconds=args.timed,
                level=args.level,
                items=db.get_items(item_ids),
                runes=db.get_runes(rune_ids),
                ranks=ranks,
                target=target,
                options=sim_options,
            )
        else:
            result = simulate_hwei_combo(
                champion=champ,
                kit=kit,
                steps=steps,
                level=args.level,
                items=db.get_items(item_ids),
                runes=db.get_runes(rune_ids),
                ranks=ranks,
                target=target,
                options=sim_options,
            )
    elif is_generic_kit(kit):
        assert isinstance(ranks, GenericSkillRanks)
        if args.timed is not None:
            result = simulate_generic_timed_fight(
                champion=champ,
                kit=kit,
                fight_duration_seconds=args.timed,
                level=args.level,
                items=db.get_items(item_ids),
                runes=db.get_runes(rune_ids),
                ranks=ranks,
                target=target,
                options=sim_options,
            )
        else:
            result = simulate_generic_combo(
                champion=champ,
                kit=kit,
                steps=steps,
                level=args.level,
                items=db.get_items(item_ids),
                runes=db.get_runes(rune_ids),
                ranks=ranks,
                target=target,
                options=sim_options,
            )
    elif args.timed is not None:
        assert isinstance(ranks, YoneSkillRanks)
        result = simulate_timed_yone_fight(
            champion=champ,
            kit=kit,
            fight_duration_seconds=args.timed,
            level=args.level,
            items=db.get_items(item_ids),
            runes=db.get_runes(rune_ids),
            ranks=ranks,
            target=target,
            options=sim_options,
        )
    else:
        assert isinstance(ranks, YoneSkillRanks)
        result = simulate_yone_combo(
            champion=champ,
            kit=kit,
            steps=steps,
            level=args.level,
            items=db.get_items(item_ids),
            runes=db.get_runes(rune_ids),
            ranks=ranks,
            target=target,
            options=sim_options,
        )
    print(format_simulation_report(result))
    return 0


def _parse_picks(text: str) -> dict[str, str]:
    picks: dict[str, str] = {}
    for part in filter(None, (p.strip() for p in text.split(","))):
        pos, _, cid = part.partition("=")
        if not cid:
            raise SystemExit(f"bad pick {part!r}; use position=champion_id")
        picks[pos.strip().lower()] = cid.strip().lower()
    return picks


def _format_score(score: object) -> list[str]:
    from wr_damage_lab.draft import HeuristicScore

    assert isinstance(score, HeuristicScore)
    lines = [f"  Heuristic composition score: {score.value:.1f}/100 (not a win probability)"]
    for d in score.analysis.dimensions:
        shown = "n/a" if d.score is None else f"{d.score:.2f}"
        lines.append(f"    {d.label:<42} {shown:>5}  w={d.weight:<4}  {d.value}  [{', '.join(e.value for e in d.evidence)}]")
    return lines


def _run_draft(args: argparse.Namespace) -> int:
    from wr_damage_lab.draft import DraftRequest, beam_search, exhaustive_search, load_draft_traits, score_composition

    traits = load_draft_traits()
    req = DraftRequest(
        enemy=_parse_picks(args.enemy), allies=_parse_picks(args.allies),
        bans={b.strip().lower() for b in args.bans.split(",") if b.strip()},
        candidates_per_position=args.draft_candidates, beam_width=args.draft_beam, results=args.top_k,
    )
    if req.enemy:
        enemy = score_composition(req.enemy, traits)
        print("Enemy composition:", ", ".join(f"{p}={traits[c].display_name}" for p, c in req.enemy.items()))
        print("\n".join(_format_score(enemy)))
    if len(req.allies) == 5:
        print("\nOwn composition:")
        print("\n".join(_format_score(score_composition(req.allies, traits, enemy_members=req.enemy or None))))
        return 0
    search = exhaustive_search if args.draft_method == "exhaustive" else beam_search
    result = search(req, traits)
    print(f"\n{result.label}")
    print(f"Method: {result.method}; evaluated {result.evaluated} drafts in {result.seconds:.2f}s; "
          f"{result.tied_at_top} share the top score (ties are ordered alphabetically, not by preference).")
    for i, opt in enumerate(result.options, 1):
        picks = {**req.allies, **opt.picks}
        print(f"\n#{i}: " + ", ".join(f"{p}={traits[c].display_name}" for p, c in picks.items()))
        print("\n".join(_format_score(opt.score)))
    print("\nWarnings:")
    for w in result.options[0].score.warnings if result.options else []:
        print(f"  - {w}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
