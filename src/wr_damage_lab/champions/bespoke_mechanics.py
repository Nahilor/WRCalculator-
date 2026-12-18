"""Data-driven bespoke Wild Rift passive & kit mechanics for notable champions.

Wild Rift Patch 7.3h has 144 champions: Yone and Hwei use dedicated kit modules,
while the remaining 142 champions share the data-driven GenericChampionCalculator
and generic_simulator. This module layers champion-specific passive rules (crit
doubling, AS-to-AD conversion, infinite stack scalers, and multi-hit / bleed
detonations) cleanly onto generic evaluation without duplicating core engine logic.
"""

from __future__ import annotations

from dataclasses import dataclass

from wr_damage_lab.models import AggregatedStats


@dataclass(frozen=True)
class GenericStatOverride:
    """Champion-specific stat transformations applied in ``apply_generic_stats``."""

    extra_ad: float = 0.0
    extra_ap: float = 0.0
    extra_health: float = 0.0
    ad_pct_mult: float = 0.0
    extra_crit_chance: float = 0.0
    crit_chance_multiplier: float = 1.0
    crit_damage_modifier: float = 1.0
    override_total_attack_speed: float | None = None
    override_lifesteal_bonus: float = 0.0
    excess_crit_ad_per_pct: float = 0.0
    frost_shot_efficiency: float = 0.0


_DEFAULT_STACK_RATES: dict[str, float] = {
    "veigar": 10.0,       # ~140 Phenomenal Evil AP at L15
    "nasus": 22.0,        # ~308 Siphoning Strike Q stacks at L15
    "senna": 6.0,         # ~84 Absolution Mist stacks at L15
    "smolder": 11.0,      # ~154 Dragon Practice stacks at L15
    "aurelion_sol": 12.0, # ~168 Stardust at L15
    "kindred": 0.45,      # ~6 Marks at L15
}


def resolve_champion_stacks(
    champion_id: str,
    *,
    level: int,
    override_stacks: int | None = None,
    assume_stacked: bool = True,
) -> int:
    """Resolve effective stack count for infinite-scaling champions."""
    if override_stacks is not None:
        return max(0, override_stacks)
    if not assume_stacked:
        return 0
    rate = _DEFAULT_STACK_RATES.get(champion_id)
    if rate is None:
        return 0
    return max(0, int(round(rate * max(0, level - 1))))


def compute_generic_stat_override(
    champion_id: str,
    stats: AggregatedStats,
    *,
    champion_stacks: int | None = None,
    assume_stacked: bool = True,
) -> GenericStatOverride:
    """Compute Patch 7.3h passive stat overrides for special-case champions."""
    lvl = stats.level
    stacks = resolve_champion_stacks(
        champion_id,
        level=lvl,
        override_stacks=champion_stacks,
        assume_stacked=assume_stacked,
    )

    if champion_id == "yasuo":
        # Way of the Wanderer (WR tooltip): crit chance doubled, crits deal 95% crit damage.
        return GenericStatOverride(
            crit_chance_multiplier=2.0,
            crit_damage_modifier=0.95,
            excess_crit_ad_per_pct=0.40,
        )

    if champion_id == "tryndamere":
        # Battle Fury grants up to ~40%-50% crit chance with full Fury in combat.
        fury_crit = min(0.50, 0.30 + 0.014 * max(0, lvl - 1)) if assume_stacked else 0.0
        return GenericStatOverride(extra_crit_chance=fury_crit)

    if champion_id == "jhin":
        # Whisper (WR tooltip): fixed AS cadence, bonus AS & crit convert into %AD, crits deal 85% dmg.
        fixed_as = min(stats.attack_speed_cap, stats.base_attack_speed * (1.0 + 0.03 * max(0, lvl - 1)))
        bonus_as_pct = max(0.0, stats.bonus_attack_speed_pct - stats.champion_base_bonus_as)
        crit = min(1.0, stats.crit_chance)
        ad_pct = 0.04 + 0.025 * max(0, lvl - 1) + 0.30 * crit + 0.25 * bonus_as_pct
        return GenericStatOverride(
            ad_pct_mult=ad_pct,
            crit_damage_modifier=0.85,
            override_total_attack_speed=fixed_as,
        )

    if champion_id == "zeri":
        # Living Battery (WR tooltip): AA AS capped at 1.5/s; excess AS converts at 60% into bonus AD.
        capped_as = min(stats.attack_speed_cap, 1.50, stats.uncapped_attack_speed)
        excess_as = max(0.0, stats.uncapped_attack_speed - 1.50)
        return GenericStatOverride(
            extra_ad=excess_as * 60.0,
            override_total_attack_speed=capped_as,
        )

    if champion_id == "senna":
        # Absolution (WR tooltip): +0.9 AD per Mist, +10% crit per 20 stacks, 80% crit dmg, excess->35% LS.
        mist_ad = 0.90 * stacks
        mist_crit = 0.10 * (stacks // 20)
        total_crit = stats.crit_chance + mist_crit
        excess_crit = max(0.0, total_crit - 1.0)
        return GenericStatOverride(
            extra_ad=mist_ad,
            extra_crit_chance=mist_crit,
            crit_damage_modifier=0.80,
            override_lifesteal_bonus=excess_crit * 0.35,
        )

    if champion_id == "ashe":
        # Frost Shot (WR tooltip): basic attacks replace crit spikes with deterministic Frost Shot amp (95% eff).
        return GenericStatOverride(frost_shot_efficiency=0.95)

    if champion_id == "veigar":
        return GenericStatOverride(extra_ap=float(stacks))

    if champion_id == "vladimir":
        # Crimson Pact (Patch 7.3h WR): +5% bonus HP as AP and +150% AP as bonus HP (non-recursive).
        return GenericStatOverride(
            extra_ap=0.05 * stats.bonus_health,
            extra_health=1.50 * stats.ability_power,
        )

    if champion_id == "kindred":
        # Mark of the Kindred grants 5% bonus AS per mark above initial base.
        return GenericStatOverride(extra_ad=0.0)

    return GenericStatOverride()
