"""Cross-champion power ranking / Strongest Champion Finder across all Wild Rift champions."""

from collections.abc import Sequence
import time

from pydantic import BaseModel, Field

from wr_damage_lab.champions import (
    CombatStyle,
    TargetProfile,
    classify_combat_style,
    combat_style_label,
    is_hwei_kit,
    is_yone_kit,
)
from wr_damage_lab.data_loader import ChampionKit
from wr_damage_lab.models import ChampionDefinition, ItemDefinition, RuneDefinition
from wr_damage_lab.optimizer.models import (
    BuildRecommendation,
    OptimizationObjective,
    OptimizerConfig,
)
from wr_damage_lab.optimizer.yone_optimizer import optimize_champion_build
from wr_damage_lab.simulator import SimulationOptions


class ChampionLeaderboardEntry(BaseModel):
    """Single ranked champion row with its best build & performance metrics."""

    rank: int
    champion_id: str
    champion_name: str
    title: str
    archetype: str
    combat_style: str = ""
    verification_status: str
    data_confidence: str = ""  # from the kit data-quality audit: high | medium | low
    data_error_count: int = 0
    keystone_name: str
    total_damage: float
    dps: float
    time_to_kill: float | None
    target_killed: bool
    average_ehp: float
    total_gold_cost: int
    best_build: BuildRecommendation


class ChampionLeaderboardResult(BaseModel):
    """Full cross-champion ranking result sorted by TTK, Total Damage, or DPS."""

    objective: OptimizationObjective
    evaluated_champions: int
    evaluated_builds: int
    elapsed_ms: float
    rankings: list[ChampionLeaderboardEntry] = Field(default_factory=list)


def champion_archetype(kit: ChampionKit) -> str:
    """Return normalized champion archetype string."""
    if is_yone_kit(kit):
        return "fighter"
    if is_hwei_kit(kit):
        return "mage"
    return kit.archetype


def kit_prefers_ap(kit: ChampionKit) -> bool:
    """Return True when a champion kit scales primarily with Ability Power rather than AD."""
    if is_hwei_kit(kit):
        return True
    if is_yone_kit(kit):
        return False
    ap_sum = 0.0
    ad_sum = 0.0
    for ab in (kit.passive, kit.q, kit.w, kit.e, kit.r):
        for comp in ab.components:
            ap_sum += comp.ap_ratio
            ad_sum += comp.total_ad_ratio + comp.bonus_ad_ratio
    if ap_sum == 0.0 and ad_sum == 0.0:
        return kit.archetype in ("mage", "support")
    return ap_sum > ad_sum * 1.1


def _verification_label(kit: ChampionKit) -> str:
    if is_yone_kit(kit) or is_hwei_kit(kit):
        return "Hand-Verified (7.3h)"
    return "Official Import (v7.3)"


def _kit_data_confidence(kit: ChampionKit) -> tuple[str, int]:
    """Return (confidence level, error count) from the kit data-quality audit."""
    from wr_damage_lab.data_quality import cached_kit_audit

    audit = cached_kit_audit(kit)
    return audit.confidence.value, audit.error_count


def _archetype_defaults(
    archetype: str,
    prefers_ap: bool,
    style: CombatStyle,
    item_catalog: Sequence[ItemDefinition],
    rune_catalog: Sequence[RuneDefinition],
) -> tuple[list[str], list[RuneDefinition]]:
    rune_map = {r.id: r for r in rune_catalog}
    mage_boots = {
        "boots_of_mana",
        "ionian_boots_of_lucidity",
        "mercurys_treads",
        "plated_steelcaps",
    }
    physical_boots = {
        "berserkers_greaves",
        "gluttonous_greaves",
        "boots_of_dynamism",
        "plated_steelcaps",
        "mercurys_treads",
    }
    if prefers_ap or archetype in ("mage", "support"):
        cats = {"magical"}
        if style == CombatStyle.AUTO_DPS_CARRY:
            allowed_boots = {"berserkers_greaves", "boots_of_mana", "ionian_boots_of_lucidity"}
            ks_id = "lethal_tempo"
            minors = ["brutal", "legend_alacrity", "coup_de_grace"]
        else:
            allowed_boots = mage_boots
            ks_id = "conqueror" if archetype == "fighter" else "electrocute"
            minors = ["scorch", "transcendence", "coup_de_grace"]
    elif style == CombatStyle.ABILITY_ASSASSIN or archetype == "assassin":
        cats = {"physical"}
        allowed_boots = {"boots_of_dynamism", "ionian_boots_of_lucidity", "plated_steelcaps"}
        ks_id = "electrocute"
        minors = ["sudden_impact", "eyeball_collector", "coup_de_grace"]
    elif style == CombatStyle.AUTO_DPS_CARRY or archetype == "marksman":
        cats = {"physical"}
        allowed_boots = physical_boots
        ks_id = "lethal_tempo"
        minors = ["brutal", "legend_alacrity", "coup_de_grace"]
    elif style == CombatStyle.TANK_VANGUARD or archetype == "tank":
        cats = {"physical", "magical", "defense"}
        allowed_boots = {"plated_steelcaps", "mercurys_treads", "boots_of_mana"}
        ks_id = "conqueror"
        minors = ["brutal", "giant_slayer", "coup_de_grace"]
    else:  # ABILITY_FIGHTER
        cats = {"physical"}
        allowed_boots = {"plated_steelcaps", "mercurys_treads", "gluttonous_greaves", "boots_of_dynamism", "ionian_boots_of_lucidity"}
        ks_id = "conqueror"
        minors = ["brutal", "transcendence", "coup_de_grace"]

    cand_ids = [
        i.id
        for i in item_catalog
        if (i.is_boots and i.id in allowed_boots) or (not i.is_boots and i.category in cats)
    ]
    runes = [rune_map[rid] for rid in (ks_id, *minors) if rid in rune_map]
    return cand_ids, runes


def rank_strongest_champions(
    champions: dict[str, ChampionDefinition],
    kits: dict[str, ChampionKit],
    item_catalog: Sequence[ItemDefinition],
    rune_catalog: Sequence[RuneDefinition],
    *,
    objective: OptimizationObjective = OptimizationObjective.TOTAL_DAMAGE,
    archetype_filter: str | None = None,
    level: int = 15,
    fight_duration_seconds: float = 5.0,
    num_core_items: int = 5,
    include_boots: bool = True,
    survivability_weight: float = 0.0,
    target: TargetProfile | None = None,
    sim_options: SimulationOptions | None = None,
    beam_width: int = 2,
    beam_shortlist_core: int = 10,
    beam_shortlist_boots: int = 2,
    top_n: int = 20,
    champion_ids: Sequence[str] | None = None,
) -> ChampionLeaderboardResult:
    """Optimize every champion's best build and rank champions by TTK, Total Damage, or DPS."""
    started = time.perf_counter()
    target_profile = target or TargetProfile(max_hp=2500.0, armor=100.0, magic_resist=60.0, bonus_hp=500.0)
    opts = sim_options or SimulationOptions()

    pool_cache: dict[tuple[str, bool, CombatStyle], tuple[list[str], list[RuneDefinition]]] = {}
    entries: list[ChampionLeaderboardEntry] = []
    total_builds_evaluated = 0

    selected_ids = list(champion_ids) if champion_ids is not None else sorted(kits.keys())
    for cid in selected_ids:
        if cid not in champions or cid not in kits:
            continue
        champ = champions[cid]
        kit = kits[cid]
        arch = champion_archetype(kit)
        if archetype_filter and arch != archetype_filter:
            continue

        prefers_ap = kit_prefers_ap(kit)
        style = classify_combat_style(kit)
        cache_key = (arch, prefers_ap, style)
        if cache_key not in pool_cache:
            pool_cache[cache_key] = _archetype_defaults(arch, prefers_ap, style, item_catalog, rune_catalog)
        cand_ids, default_runes = pool_cache[cache_key]

        res = optimize_champion_build(
            champion=champ,
            kit=kit,
            item_catalog=item_catalog,
            steps=[],
            level=level,
            runes=default_runes,
            target=target_profile,
            sim_options=opts,
            rune_catalog=rune_catalog,
            config=OptimizerConfig(
                objective=objective,
                num_core_items=num_core_items,
                include_boots=include_boots,
                candidate_item_ids=cand_ids,
                survivability_weight=survivability_weight,
                fight_duration_seconds=fight_duration_seconds,
                refine_by_1_swap=False,
                beam_width=beam_width,
                beam_shortlist_core=beam_shortlist_core,
                beam_shortlist_boots=beam_shortlist_boots,
                top_k=1,
            ),
        )
        total_builds_evaluated += res.evaluated_builds
        if not res.recommendations:
            continue

        best = res.recommendations[0]
        sim = best.simulation
        data_conf, data_errors = _kit_data_confidence(kit)
        entries.append(
            ChampionLeaderboardEntry(
                rank=0,
                champion_id=cid,
                champion_name=champ.name,
                title=champ.title,
                archetype=arch,
                combat_style=combat_style_label(style),
                verification_status=_verification_label(kit),
                data_confidence=data_conf,
                data_error_count=data_errors,
                keystone_name=best.keystone_name or "-",
                total_damage=round(sim.totals.total, 1),
                dps=round(sim.dps, 1),
                time_to_kill=round(sim.time_to_kill, 3) if sim.time_to_kill is not None else None,
                target_killed=sim.target_killed,
                average_ehp=round(best.average_ehp, 0),
                total_gold_cost=best.total_gold_cost,
                best_build=best,
            )
        )

    if objective == OptimizationObjective.BURST_TTK:
        entries.sort(
            key=lambda e: (
                0 if e.target_killed and e.time_to_kill is not None else 1,
                e.time_to_kill if e.time_to_kill is not None else 1e9,
                -e.total_damage,
            )
        )
    elif objective == OptimizationObjective.DPS:
        entries.sort(key=lambda e: (e.dps, e.total_damage), reverse=True)
    elif objective == OptimizationObjective.GOLD_EFFICIENCY:
        entries.sort(
            key=lambda e: (e.total_damage / e.total_gold_cost) if e.total_gold_cost > 0 else 0.0,
            reverse=True,
        )
    else:
        entries.sort(key=lambda e: (e.total_damage, e.dps), reverse=True)

    ranked = [
        entry.model_copy(update={"rank": idx})
        for idx, entry in enumerate(entries[:top_n], start=1)
    ]
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    return ChampionLeaderboardResult(
        objective=objective,
        evaluated_champions=len(entries),
        evaluated_builds=total_builds_evaluated,
        elapsed_ms=round(elapsed_ms, 2),
        rankings=ranked,
    )
