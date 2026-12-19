"""Phase 3: Yone's passive (Way of the Hunter) and ability damage calculations."""

from collections.abc import Sequence

from pydantic import BaseModel, Field

from wr_damage_lab.champions.yone_kit import YoneKitDefinition
from wr_damage_lab.engine import (
    CritConfig,
    CritMode,
    DamageComponentInput,
    DamageModifiers,
    DamageResult,
    DamageType,
    MixedDamageResult,
    PenetrationProfile,
    apply_critical_strike,
    calculate_damage,
    calculate_mixed_damage,
)
from wr_damage_lab.patching import mechanic_param
from wr_damage_lab.models import AggregatedStats, ItemDefinition, RuneDefinition


class TargetProfile(BaseModel):
    """Defensive profile of a target dummy or enemy champion."""

    max_hp: float = Field(default=2000.0, gt=0.0)
    current_hp: float | None = Field(default=None, ge=0.0)
    armor: float = Field(default=80.0)
    magic_resist: float = Field(default=50.0)
    bonus_hp: float = Field(default=0.0, ge=0.0)
    grievous_wounds: float = Field(default=0.0, ge=0.0, le=1.0)
    enemy_heal_per_sec: float = Field(default=0.0, ge=0.0)
    enemy_shield_amount: float = Field(default=0.0, ge=0.0)
    enemy_shield_cooldown: float = Field(default=10.0, gt=0.0)

    def resolved_current_hp(self) -> float:
        """Return explicit current HP or default to max_hp."""
        return self.max_hp if self.current_hp is None else min(self.max_hp, self.current_hp)

    def resistance_for(self, damage_type: DamageType) -> float:
        """Return target resistance corresponding to a damage type."""
        if damage_type == DamageType.PHYSICAL:
            return self.armor
        if damage_type == DamageType.MAGICAL:
            return self.magic_resist
        return 0.0


class YoneSkillRanks(BaseModel):
    """Ability ranks for Yone in Wild Rift (Q/W/E max rank 4, R max rank 3)."""

    q: int = Field(default=4, ge=1, le=4)
    w: int = Field(default=4, ge=1, le=4)
    e: int = Field(default=4, ge=1, le=4)
    r: int = Field(default=3, ge=1, le=3)


class YoneEffectiveStats(BaseModel):
    """Aggregated stats after applying Yone's Way of the Hunter passive."""

    base_stats: AggregatedStats
    raw_crit_chance: float
    effective_crit_chance: float
    excess_crit_chance: float
    bonus_ad_from_excess_crit: float
    effective_bonus_ad: float
    effective_total_ad: float
    crit_damage_modifier: float
    base_crit_multiplier: float
    q_bonus_as: float
    q_cooldown: float
    q_cast_time: float

    def crit_config(self, mode: CritMode = CritMode.EXPECTED) -> CritConfig:
        """Build Yone's CritConfig including Way of the Hunter's crit penalty."""
        return CritConfig(
            crit_chance=self.effective_crit_chance,
            base_crit_multiplier=self.base_crit_multiplier,
            bonus_crit_damage=self.base_stats.bonus_crit_damage,
            crit_damage_modifier=self.crit_damage_modifier,
            mode=mode,
        )


def apply_way_of_the_hunter(
    stats: AggregatedStats,
    kit: YoneKitDefinition,
    *,
    base_crit_multiplier: float = 2.0,
    item_ids: set[str] | None = None,
) -> YoneEffectiveStats:
    """Apply Yone's Way of the Hunter passive (plus item AD conversions) to aggregated stats.

    Mechanics (Wild Rift Patch 7.3+):
        - Doubles critical strike chance (`2.0x`).
        - Converts each 1% critical strike chance above 100% into 0.5 bonus AD.
        - Reduces critical strike damage on basic attacks and Q to 90%.
        - Q cooldown and cast time scale down with bonus attack speed
          (excluding Yone's Level-1 base bonus AS offset so Level 1 Q starts at 4.0s).
    """
    equipped = item_ids or set()
    converted_ad = 0.0
    if "steraks_gage" in equipped:
        converted_ad += stats.base_ad * 0.50
    if "overlords_bloodmail" in equipped:
        converted_ad += stats.bonus_health * 0.025
    if "manamune" in equipped:
        converted_ad += stats.bonus_mana * 0.02

    doubled_crit = stats.crit_chance * kit.passive.crit_chance_multiplier
    effective_crit = min(1.0, doubled_crit)
    excess_crit = max(0.0, doubled_crit - 1.0)
    excess_crit_ad = (excess_crit * 100.0) * kit.passive.excess_crit_to_ad_ratio

    effective_bonus_ad = stats.bonus_ad + converted_ad + excess_crit_ad
    effective_total_ad = stats.base_ad + effective_bonus_ad

    q_bonus_as = max(0.0, stats.bonus_attack_speed_pct - stats.champion_base_bonus_as)
    q_scale = 1.0 - kit.q.cooldown_reduction_per_bonus_as * q_bonus_as
    q_cooldown = max(kit.q.min_cooldown, kit.q.base_cooldown * q_scale)
    q_cast_time = max(kit.q.min_cast_time, kit.q.base_cast_time * q_scale)

    return YoneEffectiveStats(
        base_stats=stats,
        raw_crit_chance=stats.crit_chance,
        effective_crit_chance=effective_crit,
        excess_crit_chance=excess_crit,
        bonus_ad_from_excess_crit=excess_crit_ad,
        effective_bonus_ad=effective_bonus_ad,
        effective_total_ad=effective_total_ad,
        crit_damage_modifier=kit.passive.crit_damage_modifier,
        base_crit_multiplier=base_crit_multiplier,
        q_bonus_as=q_bonus_as,
        q_cooldown=q_cooldown,
        q_cast_time=q_cast_time,
    )


class YoneCalculator:
    """Calculates Yone's basic attack, on-hit, ability, and E echo damage."""

    def __init__(
        self,
        kit: YoneKitDefinition,
        stats: AggregatedStats,
        *,
        items: Sequence[ItemDefinition] = (),
        runes: Sequence[RuneDefinition] = (),
        ranks: YoneSkillRanks | None = None,
        base_crit_multiplier: float = 2.0,
    ) -> None:
        self.kit = kit
        self.ranks = ranks or YoneSkillRanks()
        self.item_ids = {item.id for item in items}
        self.rune_ids = {rune.id for rune in runes}
        self.effective_stats = apply_way_of_the_hunter(
            stats,
            kit,
            base_crit_multiplier=base_crit_multiplier,
            item_ids=self.item_ids,
        )

    def _penetration_for(self, damage_type: DamageType) -> PenetrationProfile:
        return self.effective_stats.base_stats.to_penetration_profile(damage_type)

    def _component(
        self,
        label: str,
        raw_damage: float,
        damage_type: DamageType,
        target: TargetProfile,
        crit: CritConfig | None = None,
        modifiers: DamageModifiers | None = None,
    ) -> DamageComponentInput:
        return DamageComponentInput(
            label=label,
            raw_damage=raw_damage,
            damage_type=damage_type,
            target_resistance=target.resistance_for(damage_type),
            penetration=self._penetration_for(damage_type),
            crit=crit,
            modifiers=modifiers or DamageModifiers(),
        )

    def _on_hit_components(
        self,
        target: TargetProfile,
        modifiers: DamageModifiers | None = None,
    ) -> list[DamageComponentInput]:
        """Build deterministic equipped item and rune on-hit components."""
        components: list[DamageComponentInput] = []
        mods = modifiers or DamageModifiers()

        if "blade_of_the_ruined_king" in self.item_ids:
            melee_pct = float(mechanic_param("blade_of_the_ruined_king", "ruined_strike_melee_current_hp"))
            botrk_raw = max(15.0, melee_pct * target.resolved_current_hp())
            components.append(
                self._component(
                    "onhit_blade_of_the_ruined_king",
                    botrk_raw,
                    DamageType.PHYSICAL,
                    target,
                    modifiers=mods,
                )
            )

        if "wits_end" in self.item_ids:
            components.append(
                self._component(
                    "onhit_wits_end",
                    40.0,
                    DamageType.MAGICAL,
                    target,
                    modifiers=mods,
                )
            )

        if "terminus" in self.item_ids:
            components.append(
                self._component(
                    "onhit_terminus",
                    30.0,
                    DamageType.MAGICAL,
                    target,
                    modifiers=mods,
                )
            )

        if "nashors_tooth" in self.item_ids:
            gnaw_raw = 15.0 + 0.20 * self.effective_stats.base_stats.ability_power
            components.append(
                self._component(
                    "onhit_nashors_tooth",
                    gnaw_raw,
                    DamageType.MAGICAL,
                    target,
                    modifiers=mods,
                )
            )

        if "brutal" in self.rune_ids:
            brutal_raw = 6.0 + 0.08 * self.effective_stats.effective_bonus_ad
            components.append(
                self._component(
                    "onhit_brutal",
                    brutal_raw,
                    DamageType.PHYSICAL,
                    target,
                    modifiers=mods,
                )
            )

        return components

    def basic_attack(
        self,
        target: TargetProfile,
        *,
        is_second_strike: bool = False,
        crit_mode: CritMode = CritMode.EXPECTED,
        include_on_hit: bool = True,
        modifiers: DamageModifiers | None = None,
    ) -> MixedDamageResult:
        """Compute basic attack damage (Steel sword or Azakana 50/50 split) plus on-hit procs."""
        total_ad = self.effective_stats.effective_total_ad
        crit_cfg = self.effective_stats.crit_config(crit_mode)
        mods = modifiers or DamageModifiers()
        components: list[DamageComponentInput] = []

        if is_second_strike:
            magic_share = self.kit.passive.second_attack_magic_share
            phys_share = 1.0 - magic_share
            components.append(
                self._component(
                    "aa_physical",
                    total_ad * phys_share,
                    DamageType.PHYSICAL,
                    target,
                    crit=crit_cfg,
                    modifiers=mods,
                )
            )
            components.append(
                self._component(
                    "aa_magical",
                    total_ad * magic_share,
                    DamageType.MAGICAL,
                    target,
                    crit=crit_cfg,
                    modifiers=mods,
                )
            )
        else:
            components.append(
                self._component(
                    "aa_physical",
                    total_ad,
                    DamageType.PHYSICAL,
                    target,
                    crit=crit_cfg,
                    modifiers=mods,
                )
            )

        if include_on_hit:
            components.extend(self._on_hit_components(target, modifiers=mods))

        return calculate_mixed_damage(components)

    def mortal_steel(
        self,
        target: TargetProfile,
        *,
        rank: int | None = None,
        crit_mode: CritMode = CritMode.EXPECTED,
        is_first_target: bool = True,
        modifiers: DamageModifiers | None = None,
    ) -> MixedDamageResult:
        """Compute Q (Mortal Steel) damage.

        Only the AD-scaling portion critically strikes; base damage (30/50/70/90)
        does not crit. Applies on-hit effects when `is_first_target=True`.
        """
        q_rank = self.ranks.q if rank is None else rank
        if not 1 <= q_rank <= self.kit.q.max_rank:
            raise ValueError(f"Q rank must be in [1, {self.kit.q.max_rank}], got {q_rank}")

        q = self.kit.q
        base_dmg = q.base_damage[q_rank - 1]
        ad_portion = self.effective_stats.effective_total_ad * q.total_ad_ratio

        crit_cfg = (
            self.effective_stats.crit_config(crit_mode)
            if q.applies_crit_penalty
            else CritConfig(
                crit_chance=self.effective_stats.effective_crit_chance,
                base_crit_multiplier=self.effective_stats.base_crit_multiplier,
                bonus_crit_damage=self.effective_stats.base_stats.bonus_crit_damage,
                mode=crit_mode,
            )
        )
        crit_scaled_ad, _ = apply_critical_strike(ad_portion, crit_cfg)
        q_raw_damage = base_dmg + crit_scaled_ad

        mods = modifiers or DamageModifiers()
        components = [
            self._component(
                "q_mortal_steel",
                q_raw_damage,
                DamageType.PHYSICAL,
                target,
                crit=None,
                modifiers=mods,
            )
        ]

        if is_first_target and q.applies_on_hit_first_target:
            components.extend(self._on_hit_components(target, modifiers=mods))

        return calculate_mixed_damage(components)

    def spirit_cleave(
        self,
        target: TargetProfile,
        *,
        rank: int | None = None,
        modifiers: DamageModifiers | None = None,
    ) -> MixedDamageResult:
        """Compute W (Spirit Cleave) 50/50 physical + magic damage (base + % target max HP)."""
        w_rank = self.ranks.w if rank is None else rank
        if not 1 <= w_rank <= self.kit.w.max_rank:
            raise ValueError(f"W rank must be in [1, {self.kit.w.max_rank}], got {w_rank}")

        w = self.kit.w
        total_raw = w.base_damage[w_rank - 1] + target.max_hp * w.target_max_hp_ratio[w_rank - 1]
        mods = modifiers or DamageModifiers()

        return calculate_mixed_damage(
            [
                self._component(
                    "w_physical",
                    total_raw * w.physical_share,
                    DamageType.PHYSICAL,
                    target,
                    modifiers=mods,
                ),
                self._component(
                    "w_magical",
                    total_raw * w.magical_share,
                    DamageType.MAGICAL,
                    target,
                    modifiers=mods,
                ),
            ]
        )

    def spirit_cleave_shield(
        self,
        *,
        champions_hit: int = 1,
        rank: int | None = None,
    ) -> float:
        """Compute W shield strength (baseline values flagged in unverified_notes)."""
        w_rank = self.ranks.w if rank is None else rank
        if not 1 <= w_rank <= self.kit.w.max_rank:
            raise ValueError(f"W rank must be in [1, {self.kit.w.max_rank}], got {w_rank}")
        if champions_hit <= 0:
            return 0.0

        w = self.kit.w
        base_shield = w.base_shield[w_rank - 1] + (
            w.shield_bonus_ad_ratio * self.effective_stats.effective_bonus_ad
        )
        # In Wild Rift / LoL, W shield increases by 100% for the first champion hit
        # and +25% for each subsequent champion hit.
        champion_multiplier = 2.0 + 0.25 * max(0, champions_hit - 1)
        return base_shield * champion_multiplier

    def fate_sealed(
        self,
        target: TargetProfile,
        *,
        rank: int | None = None,
        modifiers: DamageModifiers | None = None,
    ) -> MixedDamageResult:
        """Compute R (Fate Sealed) 50/50 physical + magic damage."""
        r_rank = self.ranks.r if rank is None else rank
        if not 1 <= r_rank <= self.kit.r.max_rank:
            raise ValueError(f"R rank must be in [1, {self.kit.r.max_rank}], got {r_rank}")

        r = self.kit.r
        total_raw = r.base_damage[r_rank - 1] + (
            self.effective_stats.effective_total_ad * r.total_ad_ratio
        )
        mods = modifiers or DamageModifiers()

        return calculate_mixed_damage(
            [
                self._component(
                    "r_physical",
                    total_raw * r.physical_share,
                    DamageType.PHYSICAL,
                    target,
                    modifiers=mods,
                ),
                self._component(
                    "r_magical",
                    total_raw * r.magical_share,
                    DamageType.MAGICAL,
                    target,
                    modifiers=mods,
                ),
            ]
        )

    def soul_unbound_detonation(
        self,
        post_mitigation_attack_and_ability_damage: float,
        *,
        post_mitigation_item_and_rune_damage: float = 0.0,
        rank: int | None = None,
        include_item_and_rune_damage: bool | None = None,
    ) -> DamageResult:
        """Compute E (Soul Unbound) true-damage detonation from stored post-mitigation damage."""
        e_rank = self.ranks.e if rank is None else rank
        if not 1 <= e_rank <= self.kit.e.max_rank:
            raise ValueError(f"E rank must be in [1, {self.kit.e.max_rank}], got {e_rank}")
        if post_mitigation_attack_and_ability_damage < 0.0 or post_mitigation_item_and_rune_damage < 0.0:
            raise ValueError("Stored post-mitigation damage must be non-negative.")

        include_procs = (
            self.kit.e.stores_item_and_rune_damage
            if include_item_and_rune_damage is None
            else include_item_and_rune_damage
        )
        tracked_damage = post_mitigation_attack_and_ability_damage + (
            post_mitigation_item_and_rune_damage if include_procs else 0.0
        )
        ratio = self.kit.e.echo_true_damage_ratio[e_rank - 1]
        return calculate_damage(
            raw_damage=tracked_damage * ratio,
            damage_type=DamageType.TRUE,
        )
