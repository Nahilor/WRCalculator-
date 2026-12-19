"""Pure data-formatting, icon resolution, and bridge helpers for the Streamlit UI layer."""

import base64
from collections.abc import Callable, Sequence
from functools import lru_cache
import json
from pathlib import Path

import numpy as np
import pandas as pd

from wr_damage_lab.champions import (
    GenericChampionKitDefinition,
    GenericEffectiveStats,
    GenericSkillRanks,
    HweiEffectiveStats,
    HweiKitDefinition,
    HweiSkillRanks,
    TargetProfile,
    YoneEffectiveStats,
    YoneKitDefinition,
    YoneSkillRanks,
    apply_generic_stats,
    apply_hwei_stats,
    apply_way_of_the_hunter,
    is_generic_kit,
    is_generic_stats,
    is_hwei_kit,
    is_hwei_stats,
    is_yone_kit,
    is_yone_stats,
)
from wr_damage_lab.data_loader import ChampionKit, GameDatabase
from wr_damage_lab.engine import CritMode, DamageType, damage_curve_over_resistance
from wr_damage_lab.models import (
    BuildValidationError,
    ChampionDefinition,
    ItemDefinition,
    RuneDefinition,
    RuneSlot,
    StatBlock,
    aggregate_champion_stats,
    validate_build_runes,
)
from wr_damage_lab.optimizer import (
    BuildProgressionResult,
    ChampionLeaderboardResult,
    CustomObjectiveWeights,
    EnemyChampionAnalysis,
    OptimizationObjective,
    OptimizationResult,
    OptimizerConfig,
    TeamCompAnalysis,
    WeightedTarget,
    analyze_enemy_champion,
    analyze_enemy_team,
    champion_archetype,
    compute_build_ehp,
    estimate_enemy_incoming_dps,
    kit_prefers_ap,
    optimize_champion_build,
    optimize_champion_build_progression,
    rank_strongest_champions,
)
from wr_damage_lab.simulator import (
    ComboSimulationResult,
    MonteCarloResult,
    MultiScenarioResult,
    SimulationOptions,
    evaluate_build_across_scenarios,
    parse_combo_string,
    prestacked_item_bonus_stats,
    run_monte_carlo_simulation,
    simulate_generic_combo,
    simulate_generic_timed_fight,
    simulate_hwei_combo,
    simulate_timed_hwei_fight,
    simulate_timed_yone_fight,
    simulate_yone_combo,
    static_build_bonus_stats,
)

EffectiveStats = YoneEffectiveStats | HweiEffectiveStats | GenericEffectiveStats
SkillRanks = YoneSkillRanks | HweiSkillRanks | GenericSkillRanks

COMBO_PRESETS: dict[str, str] = {
    "Full E-R All-In": "E, AA, Q, AA, W, R, AA, Q, AA, E2",
    "Short Trade": "E, Q, AA, W, AA, E2",
    "Sustained DPS": "AA, Q, AA, AA, Q, AA, W, AA, Q, AA",
    "Quick Burst": "R, AA, Q, W, AA",
}

HWEI_COMBO_PRESETS: dict[str, str] = {
    "Full Mage All-In": "WE, EE, QQ, R, QW, AA",
    "Long-Range Pick": "EW, QW, R, WE, QQ",
    "Poke & Zone Trade": "WE, EQ, QQ, AA",
    "AOE Teamfight Burn": "WE, EE, QE, R, QW",
}

GENERIC_COMBO_PRESETS: dict[str, str] = {
    "Full R-Q-E-W-AA": "R, Q, E, W, AA, AA, Q, AA",
    "Ability Weave": "Q, AA, W, AA, E, AA, R",
    "Auto + Q Sustain": "AA, Q, AA, W, AA, E, AA",
    "Quick Pick Burst": "Q, E, R, AA, W",
}

CHAMPION_STARTER_LOADOUTS: dict[str, dict[str, object]] = {
    "yone": {
        "boots_id": "berserkers_greaves",
        "core_item_ids": [
            "blade_of_the_ruined_king",
            "infinity_edge",
            "mortal_reminder",
            "immortal_shieldbow",
        ],
        "keystone_id": "lethal_tempo",
        "minor_rune_ids": ["brutal", "legend_alacrity", "coup_de_grace", "sudden_impact"],
        "combo_tokens": ["E", "AA", "Q", "AA", "W", "R", "AA", "Q", "AA", "E2"],
    },
    "hwei": {
        "boots_id": "boots_of_mana",
        "core_item_ids": [
            "ludens_echo",
            "rabadons_deathcap",
            "infinity_orb",
            "void_staff",
        ],
        "keystone_id": "electrocute",
        "minor_rune_ids": ["scorch", "transcendence", "gathering_storm", "coup_de_grace"],
        "combo_tokens": ["WE", "EE", "QQ", "R", "QW", "AA"],
    },
}


def starter_loadout_for_champion(champion_id: str, kit: ChampionKit) -> dict[str, object]:
    """Return an archetype-matched starter loadout for any Wild Rift champion."""
    if champion_id in CHAMPION_STARTER_LOADOUTS:
        return CHAMPION_STARTER_LOADOUTS[champion_id]
    arch = champion_archetype(kit)
    if kit_prefers_ap(kit) or arch in ("mage", "support"):
        if arch == "fighter":
            return {
                "boots_id": "boots_of_mana",
                "core_item_ids": ["riftmaker", "liandrys_torment", "rylais_crystal_scepter", "rabadons_deathcap"],
                "keystone_id": "conqueror",
                "minor_rune_ids": ["scorch", "transcendence", "gathering_storm", "coup_de_grace"],
                "combo_tokens": ["E", "Q", "AA", "W", "AA", "R", "AA"],
            }
        if arch == "tank":
            return {
                "boots_id": "plated_steelcaps",
                "core_item_ids": ["sunfire_aegis", "heartsteel", "amaranth_twinguard", "liandrys_torment"],
                "keystone_id": "grasp_of_the_undying",
                "minor_rune_ids": ["unshakeable", "perseverance", "overgrowth", "triumph"],
                "combo_tokens": ["Q", "AA", "W", "E", "AA", "R"],
            }
        return {
            "boots_id": "boots_of_mana",
            "core_item_ids": ["ludens_echo", "rabadons_deathcap", "infinity_orb", "void_staff"],
            "keystone_id": "electrocute",
            "minor_rune_ids": ["scorch", "transcendence", "gathering_storm", "coup_de_grace"],
            "combo_tokens": ["Q", "W", "E", "R", "AA"],
        }
    if arch == "marksman":
        return {
            "boots_id": "berserkers_greaves",
            "core_item_ids": ["yun_tal_wildarrows", "infinity_edge", "mortal_reminder", "blade_of_the_ruined_king"],
            "keystone_id": "lethal_tempo",
            "minor_rune_ids": ["brutal", "legend_alacrity", "coup_de_grace", "eyeball_collector"],
            "combo_tokens": ["AA", "Q", "AA", "W", "AA", "E", "AA", "R"],
        }
    if arch == "assassin":
        return {
            "boots_id": "boots_of_dynamism",
            "core_item_ids": ["youmuus_ghostblade", "duskblade_of_draktharr", "seryldas_grudge", "edge_of_night"],
            "keystone_id": "electrocute",
            "minor_rune_ids": ["sudden_impact", "eyeball_collector", "chain_assault", "coup_de_grace"],
            "combo_tokens": ["E", "Q", "AA", "W", "R", "AA"],
        }
    if arch == "tank":
        return {
            "boots_id": "plated_steelcaps",
            "core_item_ids": ["sunfire_aegis", "heartsteel", "amaranth_twinguard", "thornmail"],
            "keystone_id": "grasp_of_the_undying",
            "minor_rune_ids": ["unshakeable", "perseverance", "overgrowth", "triumph"],
            "combo_tokens": ["Q", "AA", "W", "E", "AA", "R"],
        }
    return {
        "boots_id": "berserkers_greaves",
        "core_item_ids": ["trinity_force", "steraks_gage", "blade_of_the_ruined_king", "deaths_dance"],
        "keystone_id": "conqueror",
        "minor_rune_ids": ["brutal", "legend_alacrity", "coup_de_grace", "sudden_impact"],
        "combo_tokens": ["Q", "AA", "E", "AA", "W", "R", "AA"],
    }

TARGET_PRESETS: dict[str, dict[str, float]] = {
    "Squishy (ADC / Mage)": {"max_hp": 2100.0, "armor": 65.0, "magic_resist": 42.0, "bonus_hp": 150.0},
    "Bruiser / Fighter": {"max_hp": 3100.0, "armor": 130.0, "magic_resist": 75.0, "bonus_hp": 900.0},
    "Frontline Tank": {"max_hp": 4500.0, "armor": 250.0, "magic_resist": 150.0, "bonus_hp": 2100.0},
    "Practice Dummy": {"max_hp": 2500.0, "armor": 100.0, "magic_resist": 60.0, "bonus_hp": 500.0},
}


def default_icons_dir() -> Path:
    """Resolve the repository's `assets/icons` directory."""
    return Path(__file__).resolve().parents[3] / "assets" / "icons"


def get_icon_path(kind: str, asset_id: str) -> Path | None:
    """Return local PNG icon path for a champion, item, or rune if present."""
    path = default_icons_dir() / kind / f"{asset_id}.png"
    return path if path.exists() else None


@lru_cache(maxsize=256)
def get_icon_data_uri(kind: str, asset_id: str) -> str | None:
    """Encode a local PNG icon as an inline HTML data URI for fast card rendering."""
    path = get_icon_path(kind, asset_id)
    if path is None:
        return None
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def format_stat_badges(stats: StatBlock) -> list[str]:
    """Return concise Wild Rift–style stat badges (e.g., '+75 AD', '+25% Crit') for an item or rune."""
    badges: list[str] = []
    if stats.attack_damage:
        badges.append(f"+{stats.attack_damage:g} AD")
    if stats.ability_power:
        badges.append(f"+{stats.ability_power:g} AP")
    if stats.attack_speed:
        badges.append(f"+{stats.attack_speed * 100:g}% AS")
    if stats.crit_chance:
        badges.append(f"+{stats.crit_chance * 100:g}% Crit")
    if stats.bonus_crit_damage:
        badges.append(f"+{stats.bonus_crit_damage * 100:g}% Crit Dmg")
    if stats.flat_armor_pen:
        badges.append(f"+{stats.flat_armor_pen:g} Armor Pen")
    for pct in stats.pct_armor_pen:
        badges.append(f"+{pct * 100:g}% Armor Pen")
    if stats.flat_magic_pen:
        badges.append(f"+{stats.flat_magic_pen:g} Magic Pen")
    for pct in stats.pct_magic_pen:
        badges.append(f"+{pct * 100:g}% Magic Pen")
    if stats.health:
        badges.append(f"+{stats.health:g} HP")
    if stats.mana:
        badges.append(f"+{stats.mana:g} Mana")
    if stats.armor:
        badges.append(f"+{stats.armor:g} Armor")
    if stats.magic_resist:
        badges.append(f"+{stats.magic_resist:g} MR")
    if stats.ability_haste:
        badges.append(f"+{stats.ability_haste:g} AH")
    if stats.ultimate_haste:
        badges.append(f"+{stats.ultimate_haste:g} Ult Haste")
    if stats.lifesteal:
        badges.append(f"+{stats.lifesteal * 100:g}% Lifesteal")
    if stats.omnivamp:
        badges.append(f"+{stats.omnivamp * 100:g}% Omnivamp")
    if stats.heal_and_shield_power:
        badges.append(f"+{stats.heal_and_shield_power * 100:g}% H&S")
    if stats.tenacity:
        badges.append(f"+{stats.tenacity * 100:g}% Tenacity")
    if stats.move_speed_flat:
        badges.append(f"+{stats.move_speed_flat:g} MS")
    if stats.move_speed_pct:
        badges.append(f"+{stats.move_speed_pct * 100:g}% MS")
    return badges


def compute_effective_stats_snapshot(
    champion: ChampionDefinition,
    kit: ChampionKit,
    *,
    level: int,
    items: Sequence[ItemDefinition],
    runes: Sequence[RuneDefinition] = (),
    attack_speed_cap: float = 3.0,
    base_crit_multiplier: float = 2.0,
    assume_stacked_items: bool = True,
    ranks: SkillRanks | None = None,
    options: SimulationOptions | None = None,
) -> EffectiveStats:
    """Aggregate stats and apply champion passives/item conversions for display cards."""
    item_ids = {item.id for item in items}
    rune_ids = {r.id for r in runes}
    opts = options or SimulationOptions(
        assume_stacked_items=assume_stacked_items,
        attack_speed_cap=attack_speed_cap,
        base_crit_multiplier=base_crit_multiplier,
    )
    if is_hwei_kit(kit):
        is_ap_adaptive = True
    elif is_yone_kit(kit):
        is_ap_adaptive = False
    else:
        item_ap = sum(i.stats.ability_power for i in items) + (
            (60.0 if "rod_of_ages" in item_ids else 0.0)
            + (50.0 if "mejais_soulstealer" in item_ids else 0.0)
            if opts.assume_stacked_items
            else 0.0
        )
        item_ad = sum(i.stats.attack_damage for i in items)
        is_ap_adaptive = (item_ap > item_ad * 1.4) if (item_ap > 0.0 or item_ad > 0.0) else kit.archetype in ("mage", "support")

    agg = aggregate_champion_stats(
        champion=champion,
        level=level,
        items=items,
        runes=runes,
        extra_stats=static_build_bonus_stats(
            item_ids,
            rune_ids,
            level=level,
            is_ap=is_ap_adaptive,
            options=opts,
        ),
        attack_speed_cap=attack_speed_cap,
    )
    if is_hwei_kit(kit):
        h_ranks = HweiSkillRanks(q=ranks.q, w=ranks.w, e=ranks.e, r=ranks.r) if ranks else HweiSkillRanks()
        return apply_hwei_stats(
            agg,
            kit,
            ranks=h_ranks,
            item_ids=item_ids,
        )
    if is_generic_kit(kit):
        g_ranks = GenericSkillRanks(q=ranks.q, w=ranks.w, e=ranks.e, r=ranks.r) if ranks else GenericSkillRanks()
        return apply_generic_stats(
            agg,
            kit,
            ranks=g_ranks,
            item_ids=item_ids,
            champion_stacks=opts.champion_stacks,
            assume_stacked=opts.assume_stacked_items,
        )
    return apply_way_of_the_hunter(
        agg,
        kit,
        base_crit_multiplier=base_crit_multiplier,
        item_ids=item_ids,
    )


def compute_ehp_snapshot(
    eff_stats: EffectiveStats,
    item_ids: Sequence[str],
    level: int,
    *,
    sim: ComboSimulationResult | None = None,
    rune_ids: Sequence[str] = (),
) -> tuple[float, float]:
    """Return (physical_ehp, magical_ehp) matching the optimizer's sustain-aware EHP model."""
    return compute_build_ehp(
        eff_stats.base_stats,
        set(item_ids),
        level,
        sim=sim,
        rune_ids=set(rune_ids),
    )


def simulation_timeline_dataframe(result: ComboSimulationResult) -> pd.DataFrame:
    """Convert chronological simulation events into a display DataFrame."""
    rows = [
        {
            "Time (s)": ev.timestamp,
            "Action": ev.action.value.upper(),
            "Event": ev.description,
            "Physical": round(ev.physical_damage, 1),
            "Magical": round(ev.magical_damage, 1),
            "True": round(ev.true_damage, 1),
            "Total": round(ev.total_damage, 1),
            "Target HP": round(ev.target_hp_after, 1),
            "E Active": ev.e_active,
        }
        for ev in result.events
    ]
    return pd.DataFrame(rows)


def action_breakdown_dataframe(result: ComboSimulationResult) -> pd.DataFrame:
    """Convert per-action damage totals into a display DataFrame."""
    rows = [
        {
            "Action": action.upper(),
            "Hits": bucket.count,
            "Physical": round(bucket.physical, 1),
            "Magical": round(bucket.magical, 1),
            "True": round(bucket.true, 1),
            "Total": round(bucket.total, 1),
        }
        for action, bucket in result.breakdown_by_action.items()
    ]
    return pd.DataFrame(rows)


def optimization_results_dataframe(opt_result: OptimizationResult) -> pd.DataFrame:
    """Convert ranked optimizer build recommendations into a display DataFrame."""
    is_ap = bool(
        opt_result.recommendations
        and (
            opt_result.recommendations[0].simulation.champion_id == "hwei"
            or opt_result.recommendations[0].effective_ap > opt_result.recommendations[0].effective_total_ad
        )
    )
    rows: list[dict[str, object]] = []
    for rec in opt_result.recommendations:
        row: dict[str, object] = {
            "Rank": rec.rank,
            "Keystone": rec.keystone_name or "-",
            "Items": ", ".join(rec.item_names),
            "Cost (g)": rec.total_gold_cost,
            "Score": round(rec.score, 1),
            "Total Dmg": round(rec.simulation.totals.total, 1),
            "DPS": round(rec.simulation.dps, 1),
            "Phys EHP": round(rec.physical_ehp, 0),
            "Mag EHP": round(rec.magical_ehp, 0),
        }
        if is_ap:
            row["Effective AP"] = round(rec.effective_ap, 1)
            row["AH"] = round(rec.ability_haste, 0)
            row["Flat M.Pen"] = round(rec.flat_magic_pen, 0)
            row["% M.Pen"] = round(rec.pct_magic_pen * 100.0, 0)
        else:
            row["Total AD"] = round(rec.effective_total_ad, 1)
            row["Crit %"] = round(rec.effective_crit_chance * 100.0, 0)
            row["Attack Speed"] = round(rec.total_attack_speed, 2)
        row["Q CD (s)"] = round(rec.q_cooldown, 2)
        rows.append(row)
    return pd.DataFrame(rows)


def proc_attribution_dataframe(sim: ComboSimulationResult) -> pd.DataFrame:
    """Tabulate per-item / per-rune triggered proc damage on a simulation."""
    if not sim.proc_damage_by_source:
        return pd.DataFrame(columns=["Source", "Proc Damage", "Share (%)"])
    total_proc = max(1e-6, sum(sim.proc_damage_by_source.values()))
    rows = [
        {
            "Source": src.replace("_", " ").title(),
            "Proc Damage": round(val, 1),
            "Share (%)": round(val / total_proc * 100.0, 1),
        }
        for src, val in sorted(sim.proc_damage_by_source.items(), key=lambda kv: kv[1], reverse=True)
    ]
    return pd.DataFrame(rows)


def marginal_attribution_dataframe(report) -> pd.DataFrame:
    """Convert BuildAttributionReport leave-one-out contributions into a display DataFrame."""
    rows = [
        {
            "Item": c.item_name,
            "Cost": c.cost,
            "Damage Delta": c.damage_delta,
            "Damage (%)": c.damage_delta_pct,
            "1.5s Burst Delta": c.burst_delta,
            "DPS Delta": c.dps_delta,
            "EHP Delta": c.ehp_delta,
            "Score Delta": c.score_delta,
            "Dmg/1000g": c.damage_per_1000g_delta,
        }
        for c in report.contributions
    ]
    return pd.DataFrame(rows)


def pair_synergy_dataframe(report) -> pd.DataFrame:
    """Convert BuildAttributionReport pairwise synergies into a display DataFrame."""
    rows = [
        {
            "Item Pair": f"{p.item_a_name} + {p.item_b_name}",
            "Combined Gain": p.combined_damage_gain,
            "Solo A Gain": p.solo_a_damage_gain,
            "Solo B Gain": p.solo_b_damage_gain,
            "Interaction Synergy": p.interaction_synergy_damage,
        }
        for p in report.pair_synergies
    ]
    return pd.DataFrame(rows)


def combat_sequence_dataframe(seq_res) -> pd.DataFrame:
    """Convert CombatSequenceResult candidates into a ranked DataFrame."""
    all_evals = [seq_res.best_sequence, *seq_res.alternatives]
    rows = [
        {
            "Rank": idx,
            "Sequence": ev.sequence_name,
            "Rotation": ev.steps_notation,
            "Total Damage": ev.total_damage,
            "DPS": ev.dps,
            "Burst 1.5s": ev.burst_1_5s_damage,
            "Duration (s)": ev.duration_seconds,
            "TTK (s)": round(ev.time_to_kill, 2) if ev.time_to_kill is not None else None,
        }
        for idx, ev in enumerate(all_evals, start=1)
    ]
    return pd.DataFrame(rows)


def verification_matrix_dataframe(report) -> pd.DataFrame:
    """Convert SimulationVerificationReport into a display DataFrame."""
    from wr_damage_lab.validation import format_verification_rows

    return pd.DataFrame(format_verification_rows(report))


def run_ui_sequence_and_attribution(
    db: GameDatabase,
    kit: ChampionKit,
    *,
    champion_id: str,
    level: int,
    item_ids: Sequence[str],
    rune_ids: Sequence[str],
    ranks: SkillRanks,
    target: TargetProfile,
    options: SimulationOptions,
    objective: OptimizationObjective = OptimizationObjective.TOTAL_DAMAGE,
    fight_duration_seconds: float = 5.0,
    include_e: bool = True,
    include_r: bool = True,
):
    """Run both Combat Sequence Search and Marginal/Synergy Attribution for the active UI build."""
    from wr_damage_lab.optimizer import (
        OptimizerConfig,
        analyze_build_attribution,
        optimize_combat_sequence,
    )

    champ = db.get_champion(champion_id)
    items = db.get_items(list(item_ids))
    runes = db.get_runes(list(rune_ids))
    seq_res = optimize_combat_sequence(
        champ,
        kit,
        level=level,
        items=items,
        runes=runes,
        ranks=ranks,
        target=target,
        options=options,
        objective=objective,
        max_duration_seconds=fight_duration_seconds,
        include_e=include_e,
        include_r=include_r,
    )
    attr_res = analyze_build_attribution(
        champ,
        kit,
        items,
        steps=[],
        level=level,
        runes=runes,
        ranks=ranks,
        target=target,
        sim_options=options,
        config=OptimizerConfig(objective=objective, fight_duration_seconds=fight_duration_seconds),
    )
    return seq_res, attr_res


def item_alternatives_dataframe(explanation) -> pd.DataFrame:
    """Format head-to-head slot alternatives for an ItemSelectionExplanation into a DataFrame."""
    rows = [
        {
            "Alternative Item": alt.alternative_item_name,
            "Cost": alt.alternative_cost,
            "Cost Diff": f"{alt.cost_delta:+d}g",
            "Legal": "Yes" if alt.legal else "Blocked",
            "Score Diff": f"{alt.score_delta:+.1f}" if alt.legal or abs(alt.score_delta) > 1e-6 else "—",
            "Damage Diff": f"{alt.damage_delta:+.1f}" if alt.legal or abs(alt.damage_delta) > 1e-6 else "—",
            "DPS Diff": f"{alt.dps_delta:+.1f}" if alt.legal or abs(alt.dps_delta) > 1e-6 else "—",
            "EHP Diff": f"{alt.ehp_delta:+.0f}" if alt.legal or abs(alt.ehp_delta) > 1e-6 else "—",
            "Decision / Reason": alt.reason,
        }
        for alt in explanation.alternatives
    ]
    return pd.DataFrame(rows)


def run_ui_explain_item(
    db: GameDatabase,
    kit: ChampionKit,
    *,
    champion_id: str,
    level: int,
    item_ids: Sequence[str],
    target_item_id: str,
    rune_ids: Sequence[str],
    ranks: SkillRanks,
    target: TargetProfile,
    options: SimulationOptions,
    combo_text: str = "",
    objective: OptimizationObjective = OptimizationObjective.TOTAL_DAMAGE,
    fight_duration_seconds: float | None = 5.0,
    include_e: bool = True,
    include_r: bool = True,
    fixed_item_ids: Sequence[str] = (),
    excluded_item_ids: Sequence[str] = (),
    candidate_item_ids: Sequence[str] | None = None,
    max_gold: int | None = None,
    min_effective_crit_chance: float = 0.0,
    min_physical_ehp: float = 0.0,
    min_magical_ehp: float = 0.0,
    min_ability_haste: float = 0.0,
    survivability_weight: float = 0.0,
    physical_threat_share: float = 0.5,
    magical_threat_share: float = 0.5,
    enemy_heal_threat_count: int = 0,
    enemy_shield_threat_count: int = 0,
    custom_weights: CustomObjectiveWeights | None = None,
    target_weights: list[WeightedTarget] | None = None,
    champ_ctx=None,
):
    """Run deep per-item choice explanation against same-slot alternatives under exact UI constraints."""
    from wr_damage_lab.optimizer import OptimizerConfig, explain_item_choice

    steps = [] if fight_duration_seconds is not None else parse_combo_string(combo_text)
    cfg = OptimizerConfig(
        objective=objective,
        fixed_item_ids=list(fixed_item_ids),
        excluded_item_ids=list(excluded_item_ids),
        candidate_item_ids=list(candidate_item_ids) if candidate_item_ids is not None else None,
        max_gold=max_gold,
        min_effective_crit_chance=min_effective_crit_chance,
        min_physical_ehp=min_physical_ehp,
        min_magical_ehp=min_magical_ehp,
        min_ability_haste=min_ability_haste,
        survivability_weight=survivability_weight,
        physical_threat_share=physical_threat_share,
        magical_threat_share=magical_threat_share,
        enemy_heal_threat_count=enemy_heal_threat_count,
        enemy_shield_threat_count=enemy_shield_threat_count,
        custom_weights=custom_weights,
        target_weights=target_weights,
        fight_duration_seconds=fight_duration_seconds,
        include_e=include_e,
        include_r=include_r,
    )
    return explain_item_choice(
        champion=db.get_champion(champion_id),
        kit=kit,
        loadout=db.get_items(list(item_ids)),
        target_item_id=target_item_id,
        item_catalog=list(db.items.values()),
        steps=steps,
        level=level,
        runes=db.get_runes(list(rune_ids)),
        ranks=ranks,
        target=target,
        sim_options=options,
        config=cfg,
        champ_ctx=champ_ctx,
    )


def pareto_dataframe(opt_result: OptimizationResult) -> pd.DataFrame:
    """Convert Pareto points into a DataFrame for Damage vs. Survivability scatter chart."""
    rows = [
        {
            "Build": pt.label,
            "Average EHP": pt.average_ehp,
            "Total Damage": pt.total_damage,
            "Gold": pt.total_gold_cost,
            "Pareto Frontier": pt.is_frontier,
        }
        for pt in opt_result.pareto_points
    ]
    return pd.DataFrame(rows)


def progression_dataframe(prog_result: BuildProgressionResult) -> pd.DataFrame:
    """Convert 1-to-5 buy order progression into a display DataFrame."""
    rows = [
        {
            "Buy #": step.stage,
            "Lvl": step.level,
            "Added Item": step.added_item_name,
            "Total Gold": step.total_gold_cost,
            "Total Damage": step.total_damage,
            "DPS": step.dps,
            "Dmg / 1000g": step.damage_per_1000g,
            "Phys EHP": step.physical_ehp,
            "Mag EHP": step.magical_ehp,
        }
        for step in prog_result.steps
    ]
    return pd.DataFrame(rows)


def resistance_sweep_dataframe(
    eff_stats: EffectiveStats,
    *,
    crit_mode: CritMode = CritMode.EXPECTED,
    max_resistance: int = 350,
    step: int = 25,
) -> pd.DataFrame:
    """Generate a resistance curve DataFrame comparing Physical, Magical, and True hit scaling."""
    resistances = np.arange(0, max_resistance + 1, step, dtype=np.float64)
    if is_hwei_stats(eff_stats) or (
        is_generic_stats(eff_stats) and eff_stats.effective_ap > eff_stats.effective_total_ad
    ):
        raw_qq = 155.0 + 0.70 * eff_stats.effective_ap
        raw_eq = 220.0 + 0.70 * eff_stats.effective_ap
        mag_qq = damage_curve_over_resistance(
            raw_damage=raw_qq,
            damage_type=DamageType.MAGICAL,
            resistances=resistances,
            penetration=eff_stats.base_stats.to_penetration_profile(DamageType.MAGICAL),
        )
        mag_eq = damage_curve_over_resistance(
            raw_damage=raw_eq,
            damage_type=DamageType.MAGICAL,
            resistances=resistances,
            penetration=eff_stats.base_stats.to_penetration_profile(DamageType.MAGICAL),
        )
        true_pass = damage_curve_over_resistance(
            raw_damage=raw_qq,
            damage_type=DamageType.TRUE,
            resistances=resistances,
        )
        return pd.DataFrame(
            {
                "Resistance": resistances,
                "Burst Spell Magic Dmg (Base+AP)": np.round(mag_qq, 1),
                "Heavy Spell Magic Dmg (Base+AP)": np.round(mag_eq, 1),
                "Unmitigated Reference": np.round(true_pass, 1),
            }
        ).set_index("Resistance")

    raw = eff_stats.effective_total_ad
    crit_cfg = (
        eff_stats.crit_config(crit_mode)
        if is_yone_stats(eff_stats)
        else eff_stats.base_stats.to_crit_config(mode=crit_mode)
    )

    phys = damage_curve_over_resistance(
        raw_damage=raw,
        damage_type=DamageType.PHYSICAL,
        resistances=resistances,
        penetration=eff_stats.base_stats.to_penetration_profile(DamageType.PHYSICAL),
        crit=crit_cfg,
    )
    mag = damage_curve_over_resistance(
        raw_damage=raw,
        damage_type=DamageType.MAGICAL,
        resistances=resistances,
        penetration=eff_stats.base_stats.to_penetration_profile(DamageType.MAGICAL),
        crit=crit_cfg,
    )
    true_dmg = damage_curve_over_resistance(
        raw_damage=raw,
        damage_type=DamageType.TRUE,
        resistances=resistances,
    )
    return pd.DataFrame(
        {
            "Resistance": resistances,
            "Physical (Basic Attack Crit)": np.round(phys, 1),
            "Magical (Mixed Crit)": np.round(mag, 1),
            "True (Unmitigated Base)": np.round(true_dmg, 1),
        }
    ).set_index("Resistance")


def run_ui_simulation(
    db: GameDatabase,
    kit: ChampionKit,
    *,
    level: int,
    item_ids: Sequence[str],
    rune_ids: Sequence[str],
    combo_text: str,
    ranks: SkillRanks,
    target: TargetProfile,
    options: SimulationOptions,
    fight_duration_seconds: float | None = None,
    include_e: bool = True,
    include_r: bool = True,
    champion_id: str | None = None,
) -> tuple[EffectiveStats, ComboSimulationResult]:
    """Validate inputs and execute either a fixed combo or timed AS/CD-aware fight."""
    resolved_id = champion_id or kit.champion_id
    champ = db.get_champion(resolved_id)
    items = db.get_items(list(item_ids))
    runes = db.get_runes(list(rune_ids))
    eff_stats = compute_effective_stats_snapshot(
        champ,
        kit,
        level=level,
        items=items,
        runes=runes,
        attack_speed_cap=options.attack_speed_cap,
        base_crit_multiplier=options.base_crit_multiplier,
        assume_stacked_items=options.assume_stacked_items,
        ranks=ranks,
        options=options,
    )
    if is_hwei_kit(kit):
        h_ranks = HweiSkillRanks(q=ranks.q, w=ranks.w, e=ranks.e, r=ranks.r)
        if fight_duration_seconds is not None:
            sim = simulate_timed_hwei_fight(
                champion=champ,
                kit=kit,
                fight_duration_seconds=fight_duration_seconds,
                level=level,
                items=items,
                runes=runes,
                ranks=h_ranks,
                target=target,
                options=options,
                include_r=include_r,
            )
        else:
            steps = parse_combo_string(combo_text)
            sim = simulate_hwei_combo(
                champion=champ,
                kit=kit,
                steps=steps,
                level=level,
                items=items,
                runes=runes,
                ranks=h_ranks,
                target=target,
                options=options,
            )
        return eff_stats, sim

    if is_generic_kit(kit):
        g_ranks = GenericSkillRanks(q=ranks.q, w=ranks.w, e=ranks.e, r=ranks.r)
        if fight_duration_seconds is not None:
            sim = simulate_generic_timed_fight(
                champion=champ,
                kit=kit,
                fight_duration_seconds=fight_duration_seconds,
                level=level,
                items=items,
                runes=runes,
                ranks=g_ranks,
                target=target,
                options=options,
                include_r=include_r,
            )
        else:
            steps = parse_combo_string(combo_text)
            sim = simulate_generic_combo(
                champion=champ,
                kit=kit,
                steps=steps,
                level=level,
                items=items,
                runes=runes,
                ranks=g_ranks,
                target=target,
                options=options,
            )
        return eff_stats, sim

    y_ranks = YoneSkillRanks(q=ranks.q, w=ranks.w, e=ranks.e, r=ranks.r)
    if fight_duration_seconds is not None:
        sim = simulate_timed_yone_fight(
            champion=champ,
            kit=kit,
            fight_duration_seconds=fight_duration_seconds,
            level=level,
            items=items,
            runes=runes,
            ranks=y_ranks,
            target=target,
            options=options,
            include_e=include_e,
            include_r=include_r,
        )
    else:
        steps = parse_combo_string(combo_text)
        sim = simulate_yone_combo(
            champion=champ,
            kit=kit,
            steps=steps,
            level=level,
            items=items,
            runes=runes,
            ranks=y_ranks,
            target=target,
            options=options,
        )
    return eff_stats, sim


OBJECTIVE_LABELS: dict[str, str] = {
    OptimizationObjective.TOTAL_DAMAGE.value: "Max Total Damage",
    OptimizationObjective.DPS.value: "Max DPS",
    OptimizationObjective.GOLD_EFFICIENCY.value: "Best Damage / 1000g",
    OptimizationObjective.BURST_TTK.value: "Fastest Kill (TTK)",
    OptimizationObjective.BALANCED_BRUISER.value: "Balanced Bruiser (Damage + EHP)",
    OptimizationObjective.ANTI_TANK.value: "Anti-Tank / Tank Shred",
    OptimizationObjective.ABILITY_HASTE.value: "Ability Haste / Spell Rotation",
    OptimizationObjective.SUSTAIN_DUELIST.value: "Sustain Duelist (DPS + Healing)",
    OptimizationObjective.DUEL_SURVIVAL.value: "1v1 Duel Survival (Beat Enemy TTK vs EHP)",
    OptimizationObjective.ENCHANTER_UTILITY.value: "Enchanter Heal / Shield Utility",
    OptimizationObjective.LETHALITY_BURST.value: "Lethality + Armor Pen Squishy Burst",
    OptimizationObjective.CUSTOM_WEIGHTED.value: "Custom Weighted Objective",
}


def analyze_ui_enemy_champion(
    db: GameDatabase,
    kits: dict[str, ChampionKit],
    enemy_id: str,
    *,
    enemy_level: int = 15,
) -> EnemyChampionAnalysis:
    """Return champion-specific target & threat profile for UI 1v1 matchup optimization."""
    return analyze_enemy_champion(db.get_champion(enemy_id), kits[enemy_id], enemy_level=enemy_level)


def analyze_ui_enemy_team(
    db: GameDatabase,
    kits: dict[str, ChampionKit],
    enemy_ids: Sequence[str],
    *,
    enemy_level: int = 15,
) -> TeamCompAnalysis:
    """Return aggregated threat breakdown & per-champion targets for UI enemy comp optimization."""
    return analyze_enemy_team(enemy_ids, db.champions, kits, enemy_level=enemy_level)


def run_ui_optimization(
    db: GameDatabase,
    kit: ChampionKit,
    *,
    level: int,
    rune_ids: Sequence[str],
    combo_text: str,
    ranks: SkillRanks,
    target: TargetProfile,
    options: SimulationOptions,
    objective: OptimizationObjective,
    num_core_items: int,
    include_boots: bool,
    fixed_item_ids: Sequence[str],
    excluded_item_ids: Sequence[str],
    candidate_item_ids: Sequence[str] | None = None,
    max_gold: int | None,
    min_effective_crit_chance: float,
    min_physical_ehp: float = 0.0,
    min_magical_ehp: float = 0.0,
    min_ability_haste: float = 0.0,
    custom_weights: CustomObjectiveWeights | None = None,
    local_search_iterations: int = 1,
    survivability_weight: float = 0.0,
    physical_threat_share: float = 0.5,
    magical_threat_share: float = 0.5,
    enemy_heal_threat_count: int = 0,
    enemy_shield_threat_count: int = 0,
    champion_focus_id: str | None = None,
    fight_duration_seconds: float | None = None,
    include_e: bool = True,
    include_r: bool = True,
    target_weights: list[WeightedTarget] | None = None,
    optimize_keystones: bool = False,
    optimize_minor_runes: bool = False,
    include_enchantment: bool = True,
    exhaustive_auto_narrow: bool = True,
    enemy_incoming_dps: float = 0.0,
    enemy_damage_phys_share: float = 0.5,
    top_k: int = 5,
    beam_width: int | None = 10,
    champion_id: str | None = None,
    optimize_combat_sequence: bool = False,
    analyze_attribution: bool = False,
    progress_callback: Callable[[int, int, str], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> OptimizationResult:
    """Execute build optimization for the Streamlit UI."""
    resolved_id = champion_id or kit.champion_id
    steps = [] if fight_duration_seconds is not None else parse_combo_string(combo_text)
    runes = db.get_runes(list(rune_ids))
    return optimize_champion_build(
        champion=db.get_champion(resolved_id),
        kit=kit,
        item_catalog=list(db.items.values()),
        steps=steps,
        level=level,
        runes=runes,
        ranks=ranks,
        target=target,
        sim_options=options,
        rune_catalog=list(db.runes.values()),
        progress_callback=progress_callback,
        cancel_check=cancel_check,
        config=OptimizerConfig(
            objective=objective,
            num_core_items=num_core_items,
            include_boots=include_boots,
            fixed_item_ids=list(fixed_item_ids),
            excluded_item_ids=list(excluded_item_ids),
            candidate_item_ids=list(candidate_item_ids) if candidate_item_ids is not None else None,
            max_gold=max_gold,
            min_effective_crit_chance=min_effective_crit_chance,
            min_physical_ehp=min_physical_ehp,
            min_magical_ehp=min_magical_ehp,
            min_ability_haste=min_ability_haste,
            custom_weights=custom_weights,
            local_search_iterations=local_search_iterations,
            survivability_weight=survivability_weight,
            physical_threat_share=physical_threat_share,
            magical_threat_share=magical_threat_share,
            enemy_heal_threat_count=enemy_heal_threat_count,
            enemy_shield_threat_count=enemy_shield_threat_count,
            champion_focus_id=champion_focus_id,
            fight_duration_seconds=fight_duration_seconds,
            include_e=include_e,
            include_r=include_r,
            target_weights=target_weights,
            optimize_keystones=optimize_keystones,
            optimize_minor_runes=optimize_minor_runes,
            include_enchantment=include_enchantment,
            enemy_incoming_dps=enemy_incoming_dps,
            enemy_damage_phys_share=enemy_damage_phys_share,
            top_k=top_k,
            beam_width=beam_width,
            exhaustive_auto_narrow=exhaustive_auto_narrow,
            optimize_combat_sequence=optimize_combat_sequence,
            analyze_attribution=analyze_attribution,
        ),
    )


def run_ui_progression(
    db: GameDatabase,
    kit: ChampionKit,
    *,
    rune_ids: Sequence[str],
    combo_text: str,
    ranks: SkillRanks,
    target: TargetProfile,
    options: SimulationOptions,
    objective: OptimizationObjective,
    num_core_items: int = 5,
    include_boots: bool = True,
    candidate_item_ids: Sequence[str] | None = None,
    excluded_item_ids: Sequence[str] = (),
    fight_duration_seconds: float | None = None,
    include_e: bool = True,
    include_r: bool = True,
    survivability_weight: float = 0.0,
    physical_threat_share: float = 0.5,
    magical_threat_share: float = 0.5,
    enemy_heal_threat_count: int = 0,
    enemy_shield_threat_count: int = 0,
    target_weights: list[WeightedTarget] | None = None,
    scale_target_by_level: bool = True,
    champion_id: str | None = None,
) -> BuildProgressionResult:
    """Compute optimal 1-item to 5-item buy order progression."""
    resolved_id = champion_id or kit.champion_id
    steps = [] if fight_duration_seconds is not None else parse_combo_string(combo_text)
    runes = db.get_runes(list(rune_ids))
    return optimize_champion_build_progression(
        champion=db.get_champion(resolved_id),
        kit=kit,
        item_catalog=list(db.items.values()),
        steps=steps,
        runes=runes,
        ranks=ranks,
        target=target,
        sim_options=options,
        scale_target_by_level=scale_target_by_level,
        config=OptimizerConfig(
            objective=objective,
            num_core_items=num_core_items,
            include_boots=include_boots,
            candidate_item_ids=list(candidate_item_ids) if candidate_item_ids is not None else None,
            excluded_item_ids=list(excluded_item_ids),
            fight_duration_seconds=fight_duration_seconds,
            include_e=include_e,
            include_r=include_r,
            survivability_weight=survivability_weight,
            physical_threat_share=physical_threat_share,
            magical_threat_share=magical_threat_share,
            enemy_heal_threat_count=enemy_heal_threat_count,
            enemy_shield_threat_count=enemy_shield_threat_count,
            target_weights=target_weights,
        ),
    )


def run_ui_leaderboard(
    db: GameDatabase,
    kits: dict[str, ChampionKit],
    *,
    objective: OptimizationObjective = OptimizationObjective.TOTAL_DAMAGE,
    archetype_filter: str | None = None,
    level: int = 15,
    fight_duration_seconds: float = 5.0,
    survivability_weight: float = 0.0,
    target: TargetProfile,
    options: SimulationOptions,
    top_n: int = 30,
) -> ChampionLeaderboardResult:
    """Rank all champions (with their optimal builds) for the UI Strongest Champion Leaderboard."""
    return rank_strongest_champions(
        db.champions,
        kits,
        list(db.items.values()),
        list(db.runes.values()),
        objective=objective,
        archetype_filter=archetype_filter,
        level=level,
        fight_duration_seconds=fight_duration_seconds,
        survivability_weight=survivability_weight,
        target=target,
        sim_options=options,
        top_n=top_n,
    )


def leaderboard_dataframe(result: ChampionLeaderboardResult) -> pd.DataFrame:
    """Convert ChampionLeaderboardResult rankings into a formatted DataFrame."""
    rows = [
        {
            "Rank": entry.rank,
            "Champion": entry.champion_name,
            "Role": entry.archetype.capitalize(),
            "Style": entry.combat_style or entry.archetype.capitalize(),
            "TTK (s)": round(entry.time_to_kill, 2) if entry.time_to_kill is not None else None,
            "Total Damage": round(entry.total_damage, 1),
            "DPS": round(entry.dps, 1),
            "Avg EHP": round(entry.average_ehp, 0),
            "Cost (g)": entry.total_gold_cost,
            "Keystone": entry.keystone_name,
            "Best Build": ", ".join(entry.best_build.item_names),
            "Data": entry.verification_status,
            "Data Confidence": entry.data_confidence.capitalize() if entry.data_confidence else "",
        }
        for entry in result.rankings
    ]
    return pd.DataFrame(rows)


def serialize_build_payload(
    *,
    champion_id: str,
    level: int,
    boots_id: str | None,
    enchantment_id: str | None,
    core_item_ids: Sequence[str],
    keystone_id: str | None,
    minor_rune_ids: Sequence[str],
    combo_tokens: Sequence[str],
) -> str:
    """Serialize an active Wild Rift build & combo into portable JSON."""
    payload = {
        "champion_id": champion_id,
        "level": int(level),
        "boots_id": boots_id,
        "enchantment_id": enchantment_id,
        "core_item_ids": list(core_item_ids),
        "keystone_id": keystone_id,
        "minor_rune_ids": list(minor_rune_ids),
        "combo_tokens": list(combo_tokens),
    }
    return json.dumps(payload, indent=2)


def deserialize_build_payload(raw_json: str, db: GameDatabase) -> dict[str, object]:
    """Validate and parse an imported JSON build payload against the database."""
    raw = json.loads(raw_json)
    if not isinstance(raw, dict):
        raise ValueError("Build JSON must be a JSON object.")
    cid = str(raw.get("champion_id", "yone"))
    db.get_champion(cid)
    lvl = max(1, min(15, int(raw.get("level", 15))))
    boots_id = raw.get("boots_id")
    if boots_id is not None:
        item = db.get_item(str(boots_id))
        if not item.is_boots:
            raise ValueError(f"Item '{boots_id}' is not boots.")
    enchant_id = raw.get("enchantment_id")
    if enchant_id is not None:
        ench = db.get_item(str(enchant_id))
        if not ench.is_enchantment:
            raise ValueError(f"Item '{enchant_id}' is not a boot enchantment.")
    cores = [str(x) for x in raw.get("core_item_ids", [])][:5]
    for iid in cores:
        db.get_item(iid)
    ks_id = raw.get("keystone_id")
    if ks_id is not None:
        ks_rune = db.get_rune(str(ks_id))
        if ks_rune.slot != RuneSlot.KEYSTONE:
            raise ValueError(f"Rune '{ks_id}' is not a keystone rune.")
    minors = [str(x) for x in raw.get("minor_rune_ids", [])][:4]
    minor_objs = [db.get_rune(rid) for rid in minors]
    if any(r.slot == RuneSlot.KEYSTONE for r in minor_objs):
        raise ValueError("minor_rune_ids cannot contain a keystone rune.")
    validate_build_runes(minor_objs)
    combo = [str(x) for x in raw.get("combo_tokens", []) if str(x).strip()]
    return {
        "champion_id": cid,
        "hero_champ_select": cid,
        "hero_level": lvl,
        "boots_id": str(boots_id) if boots_id else None,
        "enchantment_id": str(enchant_id) if enchant_id else None,
        "core_item_ids": cores,
        "keystone_id": str(ks_id) if ks_id else None,
        "minor_rune_ids": minors,
        "combo_tokens": combo,
    }


def build_to_query_params(
    *,
    champion_id: str,
    level: int,
    boots_id: str | None,
    enchantment_id: str | None,
    core_item_ids: Sequence[str],
    keystone_id: str | None,
    minor_rune_ids: Sequence[str],
) -> dict[str, str]:
    """Encode an active loadout into compact URL query parameters."""
    params: dict[str, str] = {
        "champ": champion_id,
        "lvl": str(level),
    }
    if boots_id:
        params["boots"] = boots_id
    if enchantment_id:
        params["enchant"] = enchantment_id
    if core_item_ids:
        params["items"] = ",".join(core_item_ids)
    if keystone_id:
        params["ks"] = keystone_id
    if minor_rune_ids:
        params["runes"] = ",".join(minor_rune_ids)
    return params


def parse_query_params_build(params: dict[str, str], db: GameDatabase) -> dict[str, object] | None:
    """Parse URL query parameters into validated session-state updates if valid."""
    cid = params.get("champ")
    if not cid or cid not in db.champions:
        return None
    updates: dict[str, object] = {
        "champion_id": cid,
        "hero_champ_select": cid,
    }
    if "lvl" in params:
        try:
            updates["hero_level"] = max(1, min(15, int(params["lvl"])))
        except ValueError:
            pass
    if "boots" in params and params["boots"] in db.items and db.items[params["boots"]].is_boots:
        updates["boots_id"] = params["boots"]
    if "enchant" in params and params["enchant"] in db.items and db.items[params["enchant"]].is_enchantment:
        updates["enchantment_id"] = params["enchant"]
    if "items" in params:
        cores = [i.strip() for i in params["items"].split(",") if i.strip() in db.items][:5]
        if cores:
            updates["core_item_ids"] = cores
    if "ks" in params and params["ks"] in db.runes and db.runes[params["ks"]].slot == RuneSlot.KEYSTONE:
        updates["keystone_id"] = params["ks"]
    if "runes" in params:
        valid_minors: list[str] = []
        valid_objs: list[RuneDefinition] = []
        for raw_rid in params["runes"].split(","):
            rid = raw_rid.strip()
            if rid not in db.runes or len(valid_minors) >= 4:
                continue
            r_obj = db.runes[rid]
            if r_obj.slot == RuneSlot.KEYSTONE:
                continue
            try:
                validate_build_runes([*valid_objs, r_obj])
                valid_minors.append(rid)
                valid_objs.append(r_obj)
            except BuildValidationError:
                continue
        if valid_minors:
            updates["minor_rune_ids"] = valid_minors
    return updates


def run_practice_tool_benchmarks(db: GameDatabase, kits: dict[str, ChampionKit]) -> pd.DataFrame:
    """Execute Patch 7.3h Level 1-4 verification benchmarks and return a summary DataFrame."""
    from wr_damage_lab.validation import run_validation_laboratory

    report = run_validation_laboratory(db, kits)
    rows = [
        {
            "Benchmark": r.id,
            "Level": r.level,
            "Description": r.label,
            "Expected": r.expected,
            "Measured": r.predicted,
            "Relative Error (%)": r.relative_error_pct,
            "Status": r.status,
            "Source": r.verification_tier,
        }
        for r in report.results
    ]
    return pd.DataFrame(rows)


BULK_EXCLUDE_GROUPS: dict[str, str] = {
    "no_crit": "Crit Items",
    "no_lethality": "Lethality / Flat Armor Pen",
    "no_as_onhit": "Attack Speed / On-Hit",
    "no_stacking": "Stacking / Tear / Scaling (RoA, Manamune, Heartsteel, Mejai's)",
    "no_defense": "Defense / Tank Items",
    "no_support": "Support Utility Items",
    "no_physical": "All Physical Items",
    "no_magical": "All Magical / AP Items",
    "no_anti_heal": "Anti-Heal Items",
    "no_anti_shield": "Anti-Shield Items",
    "no_expensive": "High-Cost Items (> 3100g)",
}

_STACKING_ITEM_IDS = frozenset(
    {"manamune", "rod_of_ages", "mejais_soulstealer", "heartsteel", "hubris", "seraphs_embrace", "archangels_staff"}
)
_ONHIT_EXTRA_IDS = frozenset({"blade_of_the_ruined_king", "wits_end", "terminus", "nashors_tooth"})
_ANTI_HEAL_IDS = frozenset({"mortal_reminder", "morellonomicon", "chempunk_chainsword", "thornmail"})
_ANTI_SHIELD_IDS = frozenset({"serpents_fang", "oceanids_trident"})


def resolve_bulk_excluded_item_ids(
    items: Sequence[ItemDefinition],
    group_keys: Sequence[str],
    *,
    fixed_ids: set[str] | frozenset[str] = frozenset(),
) -> set[str]:
    """Return item IDs matching selected bulk-exclude filter groups (respecting Must-Include)."""
    keys = set(group_keys)
    if not keys:
        return set()
    excluded: set[str] = set()
    for item in items:
        if item.id in fixed_ids or item.is_enchantment:
            continue
        if "no_crit" in keys and (item.stats.crit_chance > 0.0 or item.id == "yun_tal_wildarrows"):
            excluded.add(item.id)
        if "no_lethality" in keys and item.stats.flat_armor_pen > 0.0:
            excluded.add(item.id)
        if "no_as_onhit" in keys and (item.stats.attack_speed > 0.0 or item.id in _ONHIT_EXTRA_IDS):
            excluded.add(item.id)
        if "no_stacking" in keys and item.id in _STACKING_ITEM_IDS:
            excluded.add(item.id)
        if "no_defense" in keys and item.category == "defense":
            excluded.add(item.id)
        if "no_support" in keys and item.category == "support":
            excluded.add(item.id)
        if "no_physical" in keys and item.category == "physical":
            excluded.add(item.id)
        if "no_magical" in keys and item.category == "magical":
            excluded.add(item.id)
        if "no_anti_heal" in keys and item.id in _ANTI_HEAL_IDS:
            excluded.add(item.id)
        if "no_anti_shield" in keys and item.id in _ANTI_SHIELD_IDS:
            excluded.add(item.id)
        if "no_expensive" in keys and not item.is_boots and item.cost > 3100:
            excluded.add(item.id)
    return excluded


def run_ui_monte_carlo(
    db: GameDatabase,
    kit: ChampionKit,
    *,
    level: int,
    item_ids: Sequence[str],
    rune_ids: Sequence[str],
    combo_text: str,
    ranks: SkillRanks,
    target: TargetProfile,
    options: SimulationOptions,
    trials: int = 150,
    seed: int = 42,
    fight_duration_seconds: float | None = None,
    include_e: bool = True,
    include_r: bool = True,
    champion_id: str | None = None,
) -> MonteCarloResult:
    """Execute N seeded Monte Carlo trials for any champion build from the UI."""
    resolved_id = champion_id or kit.champion_id
    steps = [] if fight_duration_seconds is not None else parse_combo_string(combo_text)
    return run_monte_carlo_simulation(
        champion=db.get_champion(resolved_id),
        kit=kit,
        steps=steps,
        trials=trials,
        seed=seed,
        level=level,
        items=db.get_items(list(item_ids)),
        runes=db.get_runes(list(rune_ids)),
        ranks=ranks,
        target=target,
        options=options,
        fight_duration_seconds=fight_duration_seconds,
        include_e=include_e,
        include_r=include_r,
    )


def run_ui_multi_scenario(
    db: GameDatabase,
    kit: ChampionKit,
    *,
    level: int,
    item_ids: Sequence[str],
    rune_ids: Sequence[str],
    combo_text: str,
    ranks: SkillRanks,
    options: SimulationOptions,
    fight_duration_seconds: float | None = None,
    include_e: bool = True,
    include_r: bool = True,
    champion_id: str | None = None,
) -> MultiScenarioResult:
    """Evaluate a build across Squishy, Bruiser, Tank, and Anti-Heal scenarios."""
    resolved_id = champion_id or kit.champion_id
    steps = [] if fight_duration_seconds is not None else parse_combo_string(combo_text)
    return evaluate_build_across_scenarios(
        champion=db.get_champion(resolved_id),
        kit=kit,
        steps=steps,
        level=level,
        items=db.get_items(list(item_ids)),
        runes=db.get_runes(list(rune_ids)),
        ranks=ranks,
        options=options,
        fight_duration_seconds=fight_duration_seconds,
        include_e=include_e,
        include_r=include_r,
    )


def multi_scenario_dataframe(ms_res: MultiScenarioResult, *, build_label: str | None = None) -> pd.DataFrame:
    """Convert MultiScenarioResult into a display/plot DataFrame."""
    rows = []
    for s in ms_res.scenarios:
        row: dict[str, object] = {
            "Scenario": s.scenario_name,
            "Total Damage": s.total_damage,
            "DPS": s.dps,
            "Healing Done": s.healing_done,
            "DoT Damage": s.dot_damage,
            "Killed": "Yes" if s.target_killed else "No",
            "TTK (s)": round(s.time_to_kill, 2) if s.time_to_kill is not None else None,
        }
        if build_label is not None:
            row["Build"] = build_label
        rows.append(row)
    return pd.DataFrame(rows)


def proc_attribution_dataframe(sim: ComboSimulationResult) -> pd.DataFrame:
    """Tabulate per-item / per-rune triggered proc damage on a simulation."""
    if not sim.proc_damage_by_source:
        return pd.DataFrame(columns=["Source", "Proc Damage", "Share (%)"])
    total_proc = max(1e-6, sum(sim.proc_damage_by_source.values()))
    rows = [
        {
            "Source": src.replace("_", " ").title(),
            "Proc Damage": round(val, 1),
            "Share (%)": round(val / total_proc * 100.0, 1),
        }
        for src, val in sorted(sim.proc_damage_by_source.items(), key=lambda kv: kv[1], reverse=True)
    ]
    return pd.DataFrame(rows)


def marginal_attribution_dataframe(report) -> pd.DataFrame:
    """Convert BuildAttributionReport leave-one-out contributions into a display DataFrame."""
    rows = [
        {
            "Item": c.item_name,
            "Cost": c.cost,
            "Damage Delta": c.damage_delta,
            "Damage (%)": c.damage_delta_pct,
            "1.5s Burst Delta": c.burst_delta,
            "DPS Delta": c.dps_delta,
            "EHP Delta": c.ehp_delta,
            "Score Delta": c.score_delta,
            "Dmg/1000g": c.damage_per_1000g_delta,
        }
        for c in report.contributions
    ]
    return pd.DataFrame(rows)


def pair_synergy_dataframe(report) -> pd.DataFrame:
    """Convert BuildAttributionReport pairwise synergies into a display DataFrame."""
    rows = [
        {
            "Item Pair": f"{p.item_a_name} + {p.item_b_name}",
            "Combined Gain": p.combined_damage_gain,
            "Solo A Gain": p.solo_a_damage_gain,
            "Solo B Gain": p.solo_b_damage_gain,
            "Interaction Synergy": p.interaction_synergy_damage,
        }
        for p in report.pair_synergies
    ]
    return pd.DataFrame(rows)


def combat_sequence_dataframe(seq_res) -> pd.DataFrame:
    """Convert CombatSequenceResult candidates into a ranked DataFrame."""
    all_evals = [seq_res.best_sequence, *seq_res.alternatives]
    rows = [
        {
            "Rank": idx,
            "Sequence": ev.sequence_name,
            "Rotation": ev.steps_notation,
            "Total Damage": ev.total_damage,
            "DPS": ev.dps,
            "Burst 1.5s": ev.burst_1_5s_damage,
            "Duration (s)": ev.duration_seconds,
            "TTK (s)": round(ev.time_to_kill, 2) if ev.time_to_kill is not None else None,
        }
        for idx, ev in enumerate(all_evals, start=1)
    ]
    return pd.DataFrame(rows)


def verification_matrix_dataframe(report) -> pd.DataFrame:
    """Convert SimulationVerificationReport into a display DataFrame."""
    from wr_damage_lab.validation import format_verification_rows

    return pd.DataFrame(format_verification_rows(report))


def run_ui_sequence_and_attribution(
    db: GameDatabase,
    kit: ChampionKit,
    *,
    champion_id: str,
    level: int,
    item_ids: Sequence[str],
    rune_ids: Sequence[str],
    ranks: SkillRanks,
    target: TargetProfile,
    options: SimulationOptions,
    objective: OptimizationObjective = OptimizationObjective.TOTAL_DAMAGE,
    fight_duration_seconds: float = 5.0,
    include_e: bool = True,
    include_r: bool = True,
):
    """Run both Combat Sequence Search and Marginal/Synergy Attribution for the active UI build."""
    from wr_damage_lab.optimizer import (
        OptimizerConfig,
        analyze_build_attribution,
        optimize_combat_sequence,
    )

    champ = db.get_champion(champion_id)
    items = db.get_items(list(item_ids))
    runes = db.get_runes(list(rune_ids))
    seq_res = optimize_combat_sequence(
        champ,
        kit,
        level=level,
        items=items,
        runes=runes,
        ranks=ranks,
        target=target,
        options=options,
        objective=objective,
        max_duration_seconds=fight_duration_seconds,
        include_e=include_e,
        include_r=include_r,
    )
    attr_res = analyze_build_attribution(
        champ,
        kit,
        items,
        steps=[],
        level=level,
        runes=runes,
        ranks=ranks,
        target=target,
        sim_options=options,
        config=OptimizerConfig(objective=objective, fight_duration_seconds=fight_duration_seconds),
    )
    return seq_res, attr_res


def item_alternatives_dataframe(explanation) -> pd.DataFrame:
    """Format head-to-head slot alternatives for an ItemSelectionExplanation into a DataFrame."""
    rows = [
        {
            "Alternative Item": alt.alternative_item_name,
            "Cost": alt.alternative_cost,
            "Cost Diff": f"{alt.cost_delta:+d}g",
            "Legal": "Yes" if alt.legal else "Blocked",
            "Score Diff": f"{alt.score_delta:+.1f}" if alt.legal or abs(alt.score_delta) > 1e-6 else "—",
            "Damage Diff": f"{alt.damage_delta:+.1f}" if alt.legal or abs(alt.damage_delta) > 1e-6 else "—",
            "DPS Diff": f"{alt.dps_delta:+.1f}" if alt.legal or abs(alt.dps_delta) > 1e-6 else "—",
            "EHP Diff": f"{alt.ehp_delta:+.0f}" if alt.legal or abs(alt.ehp_delta) > 1e-6 else "—",
            "Decision / Reason": alt.reason,
        }
        for alt in explanation.alternatives
    ]
    return pd.DataFrame(rows)


def run_ui_explain_item(
    db: GameDatabase,
    kit: ChampionKit,
    *,
    champion_id: str,
    level: int,
    item_ids: Sequence[str],
    target_item_id: str,
    rune_ids: Sequence[str],
    ranks: SkillRanks,
    target: TargetProfile,
    options: SimulationOptions,
    combo_text: str = "",
    objective: OptimizationObjective = OptimizationObjective.TOTAL_DAMAGE,
    fight_duration_seconds: float | None = 5.0,
    include_e: bool = True,
    include_r: bool = True,
    fixed_item_ids: Sequence[str] = (),
    excluded_item_ids: Sequence[str] = (),
    candidate_item_ids: Sequence[str] | None = None,
    max_gold: int | None = None,
    min_effective_crit_chance: float = 0.0,
    min_physical_ehp: float = 0.0,
    min_magical_ehp: float = 0.0,
    min_ability_haste: float = 0.0,
    survivability_weight: float = 0.0,
    physical_threat_share: float = 0.5,
    magical_threat_share: float = 0.5,
    enemy_heal_threat_count: int = 0,
    enemy_shield_threat_count: int = 0,
    custom_weights: CustomObjectiveWeights | None = None,
    target_weights: list[WeightedTarget] | None = None,
    champ_ctx=None,
):
    """Run deep per-item choice explanation against same-slot alternatives under exact UI constraints."""
    from wr_damage_lab.optimizer import OptimizerConfig, explain_item_choice

    steps = [] if fight_duration_seconds is not None else parse_combo_string(combo_text)
    cfg = OptimizerConfig(
        objective=objective,
        fixed_item_ids=list(fixed_item_ids),
        excluded_item_ids=list(excluded_item_ids),
        candidate_item_ids=list(candidate_item_ids) if candidate_item_ids is not None else None,
        max_gold=max_gold,
        min_effective_crit_chance=min_effective_crit_chance,
        min_physical_ehp=min_physical_ehp,
        min_magical_ehp=min_magical_ehp,
        min_ability_haste=min_ability_haste,
        survivability_weight=survivability_weight,
        physical_threat_share=physical_threat_share,
        magical_threat_share=magical_threat_share,
        enemy_heal_threat_count=enemy_heal_threat_count,
        enemy_shield_threat_count=enemy_shield_threat_count,
        custom_weights=custom_weights,
        target_weights=target_weights,
        fight_duration_seconds=fight_duration_seconds,
        include_e=include_e,
        include_r=include_r,
    )
    return explain_item_choice(
        champion=db.get_champion(champion_id),
        kit=kit,
        loadout=db.get_items(list(item_ids)),
        target_item_id=target_item_id,
        item_catalog=list(db.items.values()),
        steps=steps,
        level=level,
        runes=db.get_runes(list(rune_ids)),
        ranks=ranks,
        target=target,
        sim_options=options,
        config=cfg,
        champ_ctx=champ_ctx,
    )
