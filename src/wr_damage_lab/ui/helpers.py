"""Pure data-formatting, icon resolution, and bridge helpers for the Streamlit UI layer."""

import base64
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from wr_damage_lab.champions import (
    HweiEffectiveStats,
    HweiKitDefinition,
    HweiSkillRanks,
    TargetProfile,
    YoneEffectiveStats,
    YoneKitDefinition,
    YoneSkillRanks,
    apply_hwei_stats,
    apply_way_of_the_hunter,
)
from wr_damage_lab.data_loader import GameDatabase
from wr_damage_lab.engine import CritMode, DamageType, damage_curve_over_resistance
from wr_damage_lab.models import (
    ChampionDefinition,
    ItemDefinition,
    RuneDefinition,
    StatBlock,
    aggregate_champion_stats,
)
from wr_damage_lab.optimizer import (
    BuildProgressionResult,
    OptimizationObjective,
    OptimizationResult,
    OptimizerConfig,
    WeightedTarget,
    compute_build_ehp,
    optimize_champion_build,
    optimize_champion_build_progression,
)
from wr_damage_lab.simulator import (
    ComboSimulationResult,
    SimulationOptions,
    parse_combo_string,
    prestacked_item_bonus_stats,
    simulate_hwei_combo,
    simulate_timed_hwei_fight,
    simulate_timed_yone_fight,
    simulate_yone_combo,
)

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
        "minor_rune_ids": ["brutal", "legend_alacrity", "coup_de_grace"],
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
        "minor_rune_ids": ["scorch", "transcendence", "coup_de_grace"],
        "combo_tokens": ["WE", "EE", "QQ", "R", "QW", "AA"],
    },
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
    kit: YoneKitDefinition | HweiKitDefinition,
    *,
    level: int,
    items: Sequence[ItemDefinition],
    runes: Sequence[RuneDefinition],
    attack_speed_cap: float,
    base_crit_multiplier: float,
    assume_stacked_items: bool = True,
    ranks: YoneSkillRanks | HweiSkillRanks | None = None,
) -> YoneEffectiveStats | HweiEffectiveStats:
    """Aggregate stats and apply champion passives/item conversions for display cards."""
    item_ids = {item.id for item in items}
    agg = aggregate_champion_stats(
        champion=champion,
        level=level,
        items=items,
        runes=runes,
        extra_stats=prestacked_item_bonus_stats(item_ids, assume_stacked_items=assume_stacked_items),
        attack_speed_cap=attack_speed_cap,
    )
    if isinstance(kit, HweiKitDefinition):
        h_ranks = HweiSkillRanks(q=ranks.q, w=ranks.w, e=ranks.e, r=ranks.r) if ranks else HweiSkillRanks()
        return apply_hwei_stats(
            agg,
            kit,
            ranks=h_ranks,
            item_ids=item_ids,
        )
    return apply_way_of_the_hunter(
        agg,
        kit,
        base_crit_multiplier=base_crit_multiplier,
        item_ids=item_ids,
    )


def compute_ehp_snapshot(
    eff_stats: YoneEffectiveStats | HweiEffectiveStats,
    item_ids: Sequence[str],
    level: int,
) -> tuple[float, float]:
    """Return (physical_ehp, magical_ehp) for an effective stat snapshot."""
    return compute_build_ehp(eff_stats.base_stats, set(item_ids), level)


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
    is_hwei = bool(
        opt_result.recommendations and opt_result.recommendations[0].simulation.champion_id == "hwei"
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
        if is_hwei:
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


def pareto_dataframe(opt_result: OptimizationResult) -> pd.DataFrame:
    """Convert Pareto points into a DataFrame for Damage vs. Survivability scatter chart."""
    rows = [
        {
            "Build": pt.label,
            "Average EHP": pt.average_ehp,
            "Total Damage": pt.total_damage,
            "Gold": pt.total_gold_cost,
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
    eff_stats: YoneEffectiveStats | HweiEffectiveStats,
    *,
    crit_mode: CritMode = CritMode.EXPECTED,
    max_resistance: int = 350,
    step: int = 25,
) -> pd.DataFrame:
    """Generate a resistance curve DataFrame comparing Physical, Magical, and True hit scaling."""
    resistances = np.arange(0, max_resistance + 1, step, dtype=np.float64)
    if isinstance(eff_stats, HweiEffectiveStats):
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
                "QQ Magic Damage (Base+AP)": np.round(mag_qq, 1),
                "EQ/EW Magic Damage": np.round(mag_eq, 1),
                "Unmitigated QQ Reference": np.round(true_pass, 1),
            }
        ).set_index("Resistance")

    raw = eff_stats.effective_total_ad
    crit_cfg = eff_stats.crit_config(crit_mode)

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
            "Physical (Yone Crit)": np.round(phys, 1),
            "Magical (Yone Crit)": np.round(mag, 1),
            "True (Unmitigated Base)": np.round(true_dmg, 1),
        }
    ).set_index("Resistance")


def run_ui_simulation(
    db: GameDatabase,
    kit: YoneKitDefinition | HweiKitDefinition,
    *,
    level: int,
    item_ids: Sequence[str],
    rune_ids: Sequence[str],
    combo_text: str,
    ranks: YoneSkillRanks | HweiSkillRanks,
    target: TargetProfile,
    options: SimulationOptions,
    fight_duration_seconds: float | None = None,
    include_e: bool = True,
    include_r: bool = True,
    champion_id: str | None = None,
) -> tuple[YoneEffectiveStats | HweiEffectiveStats, ComboSimulationResult]:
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
    )
    if isinstance(kit, HweiKitDefinition):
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


def run_ui_optimization(
    db: GameDatabase,
    kit: YoneKitDefinition | HweiKitDefinition,
    *,
    level: int,
    rune_ids: Sequence[str],
    combo_text: str,
    ranks: YoneSkillRanks | HweiSkillRanks,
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
    survivability_weight: float = 0.0,
    fight_duration_seconds: float | None = None,
    include_e: bool = True,
    include_r: bool = True,
    target_weights: list[WeightedTarget] | None = None,
    optimize_keystones: bool = False,
    top_k: int = 5,
    beam_width: int | None = 10,
    champion_id: str | None = None,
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
            survivability_weight=survivability_weight,
            fight_duration_seconds=fight_duration_seconds,
            include_e=include_e,
            include_r=include_r,
            target_weights=target_weights,
            optimize_keystones=optimize_keystones,
            top_k=top_k,
            beam_width=beam_width,
        ),
    )


def run_ui_progression(
    db: GameDatabase,
    kit: YoneKitDefinition | HweiKitDefinition,
    *,
    rune_ids: Sequence[str],
    combo_text: str,
    ranks: YoneSkillRanks | HweiSkillRanks,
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
        ),
    )
