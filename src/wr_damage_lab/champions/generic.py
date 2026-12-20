"""Data-driven Wild Rift champion calculator supporting all imported champions."""

from collections.abc import Sequence

from pydantic import BaseModel, Field

from wr_damage_lab.champions.bespoke_mechanics import (
    compute_generic_stat_override,
    resolve_champion_stacks,
)
from wr_damage_lab.champions.generic_kit import (
    DamageComponentSpec,
    GenericAbilitySpec,
    GenericChampionKitDefinition,
)
from wr_damage_lab.champions.yone import TargetProfile
from wr_damage_lab.engine import (
    CritConfig,
    CritMode,
    DamageComponentInput,
    DamageModifiers,
    DamageType,
    MixedDamageResult,
    PenetrationProfile,
    calculate_mixed_damage,
)
from wr_damage_lab.patching import mechanic_param
from wr_damage_lab.models import AggregatedStats, ItemDefinition, RuneDefinition


class GenericSkillRanks(BaseModel):
    """Ability ranks (Q/W/E max rank 4, R max rank 3) shared across Wild Rift champions."""

    q: int = Field(default=4, ge=1, le=4)
    w: int = Field(default=4, ge=1, le=4)
    e: int = Field(default=4, ge=1, le=4)
    r: int = Field(default=3, ge=1, le=3)


class GenericEffectiveStats(BaseModel):
    """Aggregated stats after applying universal Wild Rift AD/AP conversions and haste cooldowns."""

    base_stats: AggregatedStats
    effective_bonus_ad: float
    effective_total_ad: float
    effective_ap: float
    q_cooldown: float
    w_cooldown: float
    e_cooldown: float
    r_cooldown: float
    effective_crit_chance: float = 0.0
    crit_damage_modifier: float = 1.0
    effective_attack_speed: float = 0.0
    frost_shot_efficiency: float = 0.0
    effective_lifesteal: float = 0.0
    champion_stacks_used: int = 0


def _pick_rank(values: Sequence[float], rank: int, *, level: int = 15, scale_by_level: bool = False) -> float:
    if not values:
        return 0.0
    if len(values) == 1:
        return values[0]
    if scale_by_level:
        return values[0] + ((values[-1] - values[0]) / 14.0) * (level - 1)
    idx = max(0, min(len(values) - 1, rank - 1))
    return values[idx]


def _apply_haste(base_cd: float, ability_haste: float) -> float:
    if base_cd <= 0.0:
        return 0.0
    return base_cd / (1.0 + max(0.0, ability_haste) / 100.0)


_DEFAULT_MODIFIERS = DamageModifiers()
_EMPTY_MIXED_RESULT = MixedDamageResult(
    physical_damage=0.0,
    magical_damage=0.0,
    true_damage=0.0,
    total_damage=0.0,
    components={},
)


def apply_generic_stats(
    stats: AggregatedStats,
    kit: GenericChampionKitDefinition,
    *,
    ranks: GenericSkillRanks | None = None,
    item_ids: set[str] | None = None,
    ad_pct_buff: float = 0.0,
    ap_pct_buff: float = 0.0,
    champion_stacks: int | None = None,
    assume_stacked: bool = True,
    extra_bonus_ad: float = 0.0,
) -> GenericEffectiveStats:
    """Apply universal Wild Rift item AD/AP conversions and champion passive overrides."""
    r = ranks or GenericSkillRanks()
    equipped = item_ids or set()
    override = compute_generic_stat_override(
        kit.champion_id,
        stats,
        champion_stacks=champion_stacks,
        assume_stacked=assume_stacked,
    )
    stacks_used = resolve_champion_stacks(
        kit.champion_id,
        level=stats.level,
        override_stacks=champion_stacks,
        assume_stacked=assume_stacked,
    )

    raw_crit = (stats.crit_chance + override.extra_crit_chance) * override.crit_chance_multiplier
    eff_crit = min(1.0, max(0.0, raw_crit))
    excess_crit_ad = max(0.0, raw_crit - 1.0) * 100.0 * override.excess_crit_ad_per_pct

    extra_ad = override.extra_ad + excess_crit_ad + extra_bonus_ad
    if "steraks_gage" in equipped:
        extra_ad += stats.base_ad * 0.50
    if "overlords_bloodmail" in equipped:
        extra_ad += stats.bonus_health * 0.025
    if "manamune" in equipped:
        extra_ad += stats.bonus_mana * 0.02

    extra_ap = override.extra_ap
    if override.extra_health > 0.0:
        stats = stats.model_copy(
            update={
                "bonus_health": stats.bonus_health + override.extra_health,
                "total_health": stats.total_health + override.extra_health,
            }
        )
    if "seraphs_embrace" in equipped:
        extra_ap += 0.03 * stats.total_mana
    if "riftmaker" in equipped:
        extra_ap += 0.02 * stats.bonus_health

    raw_total_ad = (stats.base_ad + stats.bonus_ad + extra_ad) * (1.0 + ad_pct_buff + override.ad_pct_mult)
    eff_bonus_ad = max(0.0, raw_total_ad - stats.base_ad)

    raw_ap = (stats.ability_power + extra_ap) * (1.0 + ap_pct_buff)
    eff_ap = raw_ap * 1.30 if "rabadons_deathcap" in equipped else raw_ap

    eff_as = (
        override.override_total_attack_speed
        if override.override_total_attack_speed is not None
        else stats.total_attack_speed
    )

    ah = stats.ability_haste
    ult_ah = stats.ability_haste + stats.ultimate_haste

    q_base_cd = _pick_rank(kit.q.cooldown, r.q)
    if kit.q.cooldown_scales_with_as:
        bonus_as = max(0.0, stats.bonus_attack_speed_pct - stats.champion_base_bonus_as)
        q_cd = max(1.33, q_base_cd * max(0.33, 1.0 - 0.60 * bonus_as)) if q_base_cd > 0.0 else 0.0
    else:
        q_cd = _apply_haste(q_base_cd, ah)

    w_cd = _apply_haste(_pick_rank(kit.w.cooldown, r.w), ah)
    e_cd = _apply_haste(_pick_rank(kit.e.cooldown, r.e), ah)
    r_cd = _apply_haste(_pick_rank(kit.r.cooldown, r.r), ult_ah)

    return GenericEffectiveStats.model_construct(
        base_stats=stats,
        effective_bonus_ad=eff_bonus_ad,
        effective_total_ad=raw_total_ad,
        effective_ap=eff_ap,
        q_cooldown=q_cd,
        w_cooldown=w_cd,
        e_cooldown=e_cd,
        r_cooldown=r_cd,
        effective_crit_chance=eff_crit,
        crit_damage_modifier=override.crit_damage_modifier,
        effective_attack_speed=eff_as,
        frost_shot_efficiency=override.frost_shot_efficiency,
        effective_lifesteal=stats.lifesteal + override.override_lifesteal_bonus,
        champion_stacks_used=stacks_used,
    )


class GenericChampionCalculator:
    """Calculates basic attacks, passive, Q, W, E, and R for any data-driven Wild Rift kit."""

    def __init__(
        self,
        kit: GenericChampionKitDefinition,
        stats: AggregatedStats,
        *,
        items: Sequence[ItemDefinition] = (),
        runes: Sequence[RuneDefinition] = (),
        ranks: GenericSkillRanks | None = None,
        base_crit_multiplier: float = 2.0,
        ad_pct_buff: float = 0.0,
        ap_pct_buff: float = 0.0,
        champion_stacks: int | None = None,
        assume_stacked: bool = True,
        extra_bonus_ad: float = 0.0,
    ) -> None:
        self.kit = kit
        self.ranks = ranks or GenericSkillRanks()
        self.item_ids = {item.id for item in items}
        self.rune_ids = {rune.id for rune in runes}
        self.base_crit_multiplier = base_crit_multiplier
        self.effective_stats = apply_generic_stats(
            stats,
            kit,
            ranks=self.ranks,
            item_ids=self.item_ids,
            ad_pct_buff=ad_pct_buff,
            ap_pct_buff=ap_pct_buff,
            champion_stacks=champion_stacks,
            assume_stacked=assume_stacked,
            extra_bonus_ad=extra_bonus_ad,
        )

    def _on_hit_components(
        self,
        target: TargetProfile,
        modifiers: DamageModifiers | None = None,
    ) -> list[DamageComponentInput]:
        mods = modifiers or DamageModifiers()
        s = self.effective_stats.base_stats
        comps: list[DamageComponentInput] = []

        if "blade_of_the_ruined_king" in self.item_ids:
            # Wild Rift BotRK current-HP physical damage, melee / ranged (data/mechanics/parameters.json)
            is_ranged = s.move_speed < 340 or self.kit.archetype in ("marksman", "mage", "support")
            pct = float(mechanic_param(
                "blade_of_the_ruined_king",
                "ruined_strike_ranged_current_hp" if is_ranged else "ruined_strike_melee_current_hp",
            ))
            botrk_raw = max(15.0, pct * target.resolved_current_hp())
            comps.append(
                DamageComponentInput.model_construct(
                    label="onhit_blade_of_the_ruined_king",
                    raw_damage=botrk_raw,
                    damage_type=DamageType.PHYSICAL,
                    target_resistance=target.armor,
                    penetration=s.to_penetration_profile(DamageType.PHYSICAL),
                    crit=None,
                    modifiers=mods,
                )
            )

        if "wits_end" in self.item_ids:
            comps.append(
                DamageComponentInput.model_construct(
                    label="onhit_wits_end",
                    raw_damage=40.0,
                    damage_type=DamageType.MAGICAL,
                    target_resistance=target.magic_resist,
                    penetration=s.to_penetration_profile(DamageType.MAGICAL),
                    crit=None,
                    modifiers=mods,
                )
            )

        if "terminus" in self.item_ids:
            comps.append(
                DamageComponentInput.model_construct(
                    label="onhit_terminus",
                    raw_damage=30.0,
                    damage_type=DamageType.MAGICAL,
                    target_resistance=target.magic_resist,
                    penetration=s.to_penetration_profile(DamageType.MAGICAL),
                    crit=None,
                    modifiers=mods,
                )
            )

        if "nashors_tooth" in self.item_ids:
            gnaw = 15.0 + 0.20 * self.effective_stats.effective_ap
            comps.append(
                DamageComponentInput.model_construct(
                    label="onhit_nashors_tooth",
                    raw_damage=gnaw,
                    damage_type=DamageType.MAGICAL,
                    target_resistance=target.magic_resist,
                    penetration=s.to_penetration_profile(DamageType.MAGICAL),
                    crit=None,
                    modifiers=mods,
                )
            )

        if "brutal" in self.rune_ids:
            use_ap = self.effective_stats.effective_ap > self.effective_stats.effective_bonus_ad * 1.4
            brutal_type = DamageType.MAGICAL if use_ap else DamageType.PHYSICAL
            brutal_raw = (
                6.0 + 0.04 * self.effective_stats.effective_ap
                if use_ap
                else 6.0 + 0.08 * self.effective_stats.effective_bonus_ad
            )
            comps.append(
                DamageComponentInput.model_construct(
                    label="onhit_rune_brutal",
                    raw_damage=brutal_raw,
                    damage_type=brutal_type,
                    target_resistance=target.resistance_for(brutal_type),
                    penetration=s.to_penetration_profile(brutal_type),
                    crit=None,
                    modifiers=mods,
                )
            )

        if self.kit.champion_id == "kindred" and self.effective_stats.champion_stacks_used > 0:
            kindred_pct = 0.01 * min(15, self.effective_stats.champion_stacks_used)
            comps.append(
                DamageComponentInput.model_construct(
                    label="onhit_mark_of_the_kindred",
                    raw_damage=kindred_pct * target.resolved_current_hp(),
                    damage_type=DamageType.PHYSICAL,
                    target_resistance=target.armor,
                    penetration=s.to_penetration_profile(DamageType.PHYSICAL),
                    crit=None,
                    modifiers=mods,
                )
            )
        return comps

    def _effective_crit_config(self, mode: CritMode) -> CritConfig:
        s = self.effective_stats.base_stats
        return CritConfig.model_construct(
            crit_chance=self.effective_stats.effective_crit_chance,
            base_crit_multiplier=self.base_crit_multiplier,
            bonus_crit_damage=s.bonus_crit_damage,
            crit_damage_modifier=self.effective_stats.crit_damage_modifier,
            mode=mode,
        )

    def basic_attack(
        self,
        target: TargetProfile,
        *,
        crit_mode: CritMode = CritMode.EXPECTED,
        modifiers: DamageModifiers | None = None,
    ) -> MixedDamageResult:
        """Compute basic attack damage including crit, champion overrides, and on-hits."""
        mods = modifiers if modifiers is not None else _DEFAULT_MODIFIERS
        s = self.effective_stats.base_stats
        eff = self.effective_stats
        raw_aa = eff.effective_total_ad
        if eff.frost_shot_efficiency > 0.0:
            if crit_mode != CritMode.NONE:
                bonus_crit_ratio = max(0.0, self.base_crit_multiplier + s.bonus_crit_damage - 1.0)
                raw_aa *= 1.0 + eff.frost_shot_efficiency * eff.effective_crit_chance * bonus_crit_ratio
            crit_cfg = self._effective_crit_config(CritMode.NONE)
        else:
            crit_cfg = self._effective_crit_config(crit_mode)
        components = [
            DamageComponentInput.model_construct(
                label="basic_attack",
                raw_damage=raw_aa,
                damage_type=DamageType.PHYSICAL,
                target_resistance=target.armor,
                penetration=s.to_penetration_profile(DamageType.PHYSICAL),
                crit=crit_cfg,
                modifiers=mods,
            ),
            *self._on_hit_components(target, mods),
        ]
        return calculate_mixed_damage(components)

    def _eval_component(
        self,
        spec: DamageComponentSpec,
        target: TargetProfile,
        *,
        rank: int,
        scale_by_level: bool,
        crit_mode: CritMode,
        modifiers: DamageModifiers,
    ) -> DamageComponentInput:
        s = self.effective_stats.base_stats
        base = _pick_rank(spec.base_damage, rank, level=s.level, scale_by_level=scale_by_level)
        hp_pct = _pick_rank(spec.target_max_hp_ratio, rank, level=s.level, scale_by_level=scale_by_level)
        cur_hp = target.resolved_current_hp()
        missing_hp = max(0.0, target.max_hp - cur_hp)
        missing_pct = missing_hp / target.max_hp if target.max_hp > 0.0 else 0.0

        r = spec.ratio_at  # per-rank ratios where the tooltip gives them (D-025)
        raw = (
            base
            + r("total_ad_ratio", rank) * self.effective_stats.effective_total_ad
            + r("bonus_ad_ratio", rank) * self.effective_stats.effective_bonus_ad
            + r("ap_ratio", rank) * self.effective_stats.effective_ap
            + hp_pct * target.max_hp
            + spec.target_current_hp_ratio * cur_hp
            + spec.target_missing_hp_ratio * missing_hp
            + r("bonus_hp_ratio", rank) * s.bonus_health
            + r("max_hp_ratio", rank) * s.total_health
            + r("armor_ratio", rank) * s.total_armor
            + r("magic_resist_ratio", rank) * s.total_magic_resist
            + r("mana_ratio", rank) * s.total_mana
        )
        if spec.max_missing_hp_multiplier > 1.0:
            raw *= 1.0 + (spec.max_missing_hp_multiplier - 1.0) * missing_pct

        crit_cfg = self._effective_crit_config(crit_mode) if spec.can_crit else None
        return DamageComponentInput.model_construct(
            label=spec.label or "ability",
            raw_damage=max(0.0, raw),
            damage_type=spec.damage_type,
            target_resistance=target.resistance_for(spec.damage_type),
            penetration=s.to_penetration_profile(spec.damage_type),
            crit=crit_cfg,
            modifiers=modifiers,
        )

    def cast_ability(
        self,
        ability: GenericAbilitySpec,
        target: TargetProfile,
        *,
        rank: int,
        crit_mode: CritMode = CritMode.EXPECTED,
        modifiers: DamageModifiers | None = None,
    ) -> MixedDamageResult:
        """Compute full post-mitigation damage for a parsed ability spec."""
        mods = modifiers if modifiers is not None else _DEFAULT_MODIFIERS
        scale_by_lvl = ability.slot == "passive"
        comps: list[DamageComponentInput] = []
        apply_on_hit = False
        for spec in ability.components:
            comps.append(
                self._eval_component(
                    spec,
                    target,
                    rank=rank,
                    scale_by_level=scale_by_lvl,
                    crit_mode=crit_mode,
                    modifiers=mods,
                )
            )
            if spec.applies_on_hit:
                apply_on_hit = True
        stacks = self.effective_stats.champion_stacks_used
        if stacks > 0:
            if self.kit.champion_id == "nasus" and ability.slot == "q":
                comps.append(
                    DamageComponentInput.model_construct(
                        label="siphoning_strike_stacks",
                        raw_damage=float(stacks),
                        damage_type=DamageType.PHYSICAL,
                        target_resistance=target.armor,
                        penetration=self.effective_stats.base_stats.to_penetration_profile(DamageType.PHYSICAL),
                        crit=None,
                        modifiers=mods,
                    )
                )
            elif self.kit.champion_id == "smolder" and ability.slot == "q":
                comps.append(
                    DamageComponentInput.model_construct(
                        label="dragon_practice_q",
                        raw_damage=0.40 * stacks,
                        damage_type=DamageType.MAGICAL,
                        target_resistance=target.magic_resist,
                        penetration=self.effective_stats.base_stats.to_penetration_profile(DamageType.MAGICAL),
                        crit=None,
                        modifiers=mods,
                    )
                )
            elif self.kit.champion_id == "aurelion_sol" and ability.slot == "r":
                comps.append(
                    DamageComponentInput.model_construct(
                        label="stardust_r_scaling",
                        raw_damage=0.50 * stacks,
                        damage_type=DamageType.MAGICAL,
                        target_resistance=target.magic_resist,
                        penetration=self.effective_stats.base_stats.to_penetration_profile(DamageType.MAGICAL),
                        crit=None,
                        modifiers=mods,
                    )
                )
        if apply_on_hit:
            comps.extend(self._on_hit_components(target, mods))
        if not comps:
            return _EMPTY_MIXED_RESULT
        return calculate_mixed_damage(comps)
