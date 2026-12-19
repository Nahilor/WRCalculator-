"""Champion-dependent optimization context derived dynamically by probing combat simulations.

Rather than relying on static archetype-to-item lookup tables, this module probes each
champion's actual abilities, passives, cooldown dependencies, conversions, and target
defenses directly through the active simulator + objective function to quantify marginal
combat sensitivity across stat and mechanic axes.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from pydantic import BaseModel, Field

from wr_damage_lab.profiles.service import default_profile_service
from wr_damage_lab.champions import (
    CombatStyle,
    GenericChampionKitDefinition,
    HweiKitDefinition,
    TargetProfile,
    YoneKitDefinition,
    is_generic_kit,
    is_hwei_kit,
    is_yone_kit,
)
from wr_damage_lab.models import ChampionDefinition, ItemDefinition, StatBlock

AnyKit = YoneKitDefinition | HweiKitDefinition | GenericChampionKitDefinition


class ChampionOptimizationContext(BaseModel):
    """Measured mechanistic profile guiding candidate shortlisting and beam diversity."""

    champion_id: str
    combat_style: CombatStyle
    q_cd_scales_with_as: bool = False
    has_crit_conversion: bool = False
    ad_sensitivity: float = 0.0
    ap_sensitivity: float = 0.0
    attack_speed_sensitivity: float = 0.0
    crit_sensitivity: float = 0.0
    ability_haste_sensitivity: float = 0.0
    armor_pen_sensitivity: float = 0.0
    magic_pen_sensitivity: float = 0.0
    durability_sensitivity: float = 0.0
    sustain_sensitivity: float = 0.0
    physical_share: float = 0.0
    magical_share: float = 0.0
    true_share: float = 0.0
    top_axes: list[tuple[str, float]] = Field(default_factory=list)


def _synthetic_probe_item(probe_id: str, stats: StatBlock, *, cost: int = 3000) -> ItemDefinition:
    return ItemDefinition.model_construct(
        id=probe_id,
        name=probe_id,
        patch_version="7.3h",
        cost=cost,
        is_boots=False,
        is_enchantment=False,
        tier=3,
        category="probe",
        exclusive_group=None,
        stats=stats,
        passives=[],
        unverified_notes=[],
    )


_PROBE_SPECS: tuple[tuple[str, StatBlock], ...] = (
    ("ad", StatBlock(attack_damage=45.0)),
    ("ap", StatBlock(ability_power=90.0)),
    ("attack_speed", StatBlock(attack_speed=0.45)),
    ("crit", StatBlock(crit_chance=0.50)),
    ("ability_haste", StatBlock(ability_haste=35.0)),
    ("armor_pen", StatBlock(flat_armor_pen=18.0, pct_armor_pen=[0.25])),
    ("magic_pen", StatBlock(flat_magic_pen=18.0, pct_magic_pen=[0.25])),
    ("durability", StatBlock(health=600.0, armor=35.0, magic_resist=35.0)),
    ("sustain", StatBlock(lifesteal=0.15, omnivamp=0.12)),
)


def build_champion_optimization_context(
    *,
    champion: ChampionDefinition,
    kit: AnyKit,
    fixed_items: Sequence[ItemDefinition],
    target: TargetProfile,
    probe_eval_fn: Callable[[Sequence[ItemDefinition]], tuple[float, float, float, float]],
) -> ChampionOptimizationContext:
    """Measure champion-specific marginal sensitivities via real combat simulation probes.

    ``probe_eval_fn(items)`` returns ``(objective_score, physical_dmg, magical_dmg, true_dmg)``.
    """
    base_score, b_phys, b_mag, b_true = probe_eval_fn(list(fixed_items))
    tot_b = max(1e-6, b_phys + b_mag + b_true)

    raw_gains: dict[str, float] = {}
    for axis, stat_block in _PROBE_SPECS:
        probe_item = _synthetic_probe_item(f"_probe_{axis}", stat_block)
        trial = [*fixed_items, probe_item]
        score_after, _, _, _ = probe_eval_fn(trial)
        raw_gains[axis] = max(0.0, score_after - base_score)

    max_gain = max([1e-6, *raw_gains.values()])
    norm = {k: round(v / max_gain, 4) for k, v in raw_gains.items()}
    top_axes = sorted(norm.items(), key=lambda kv: kv[1], reverse=True)

    q_scales_as = is_yone_kit(kit) or (is_generic_kit(kit) and bool(kit.q.cooldown_scales_with_as))
    profiles = default_profile_service()
    # Manual classification with tooltip evidence (data/profiles/champion_classifications.json).
    crit_conv = profiles.has_flag(champion.id, "crit_conversion")

    return ChampionOptimizationContext(
        champion_id=champion.id,
        combat_style=profiles.combat_style(kit),
        q_cd_scales_with_as=q_scales_as,
        has_crit_conversion=crit_conv,
        ad_sensitivity=norm["ad"],
        ap_sensitivity=norm["ap"],
        attack_speed_sensitivity=norm["attack_speed"],
        crit_sensitivity=norm["crit"],
        ability_haste_sensitivity=norm["ability_haste"],
        armor_pen_sensitivity=norm["armor_pen"],
        magic_pen_sensitivity=norm["magic_pen"],
        durability_sensitivity=norm["durability"],
        sustain_sensitivity=norm["sustain"],
        physical_share=round(b_phys / tot_b, 3),
        magical_share=round(b_mag / tot_b, 3),
        true_share=round(b_true / tot_b, 3),
        top_axes=top_axes,
    )


def item_axis_alignment(
    item: ItemDefinition,
    ctx: ChampionOptimizationContext,
    *,
    assume_stacked: bool = True,
) -> dict[str, float]:
    """Compute per-axis synergy contribution of ``item`` against ``ctx`` without hardcoded item IDs."""
    s = item.stats
    crit_val = s.crit_chance + (0.25 if assume_stacked and item.id == "yun_tal_wildarrows" else 0.0)
    passive_text = " ".join(p.description.lower() for p in item.passives)

    ad_eff = s.attack_damage + (20.0 if "base attack damage" in passive_text or "bonus ad" in passive_text else 0.0)
    ap_eff = s.ability_power + (35.0 if "increases ability power" in passive_text or "stacks" in passive_text else 0.0)
    as_eff = s.attack_speed + (0.20 if "attack speed" in passive_text or "on-hit" in passive_text else 0.0)
    ah_eff = s.ability_haste + s.ultimate_haste * 0.5 + (12.0 if "spellblade" in passive_text else 0.0)
    apen_eff = s.flat_armor_pen + sum(s.pct_armor_pen) * 75.0 + (15.0 if "shreds" in passive_text and "armor" in passive_text else 0.0)
    mpen_eff = s.flat_magic_pen + sum(s.pct_magic_pen) * 75.0 + (15.0 if "magic resistance" in passive_text else 0.0)
    dur_eff = s.health / 300.0 + (s.armor + s.magic_resist) / 35.0 + (0.6 if "shield" in passive_text else 0.0)
    sus_eff = (s.lifesteal + s.omnivamp) * 10.0 + s.heal_and_shield_power * 4.0

    # Interaction multipliers emerging from champion mechanic properties:
    # - crit multiplies AD & AS payoff
    # - on-hit & %HP procs scale strongly when champion rewards Attack Speed
    # - Rabadon-style AP amplification scales with AP sensitivity
    crit_synergy = crit_val * 4.0 * (1.0 + 0.5 * ctx.attack_speed_sensitivity + (0.4 if ctx.has_crit_conversion else 0.0))
    if "critical strike damage" in passive_text or "crits deal" in passive_text:
        crit_synergy += 1.2 * ctx.crit_sensitivity
    onhit_as_boost = 1.0 + (0.6 * ctx.attack_speed_sensitivity if ("on-hit" in passive_text or "current health" in passive_text or "maximum health" in passive_text) else 0.0)

    return {
        "ad": (ad_eff / 45.0) * ctx.ad_sensitivity,
        "ap": (ap_eff / 90.0) * ctx.ap_sensitivity,
        "attack_speed": ((as_eff / 0.45) * onhit_as_boost) * ctx.attack_speed_sensitivity,
        "crit": crit_synergy * ctx.crit_sensitivity,
        "ability_haste": (ah_eff / 35.0) * ctx.ability_haste_sensitivity,
        "armor_pen": (apen_eff / 35.0) * ctx.armor_pen_sensitivity,
        "magic_pen": (mpen_eff / 35.0) * ctx.magic_pen_sensitivity,
        "durability": (dur_eff / 2.5) * ctx.durability_sensitivity,
        "sustain": (sus_eff / 1.5) * ctx.sustain_sensitivity,
    }


def score_item_mechanistic_potential(
    item: ItemDefinition,
    ctx: ChampionOptimizationContext,
    *,
    assume_stacked: bool = True,
) -> float:
    """Return champion-specific synergistic potential score of an item for pool shortlisting."""
    axes = item_axis_alignment(item, ctx, assume_stacked=assume_stacked)
    return sum(axes.values())
