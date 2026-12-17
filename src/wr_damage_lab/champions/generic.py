"""Data-driven Wild Rift champion calculator supporting all imported champions."""

from collections.abc import Sequence

from pydantic import BaseModel, Field

from wr_damage_lab.champions.generic_kit import (
    DamageComponentSpec,
    GenericAbilitySpec,
    GenericChampionKitDefinition,
)
from wr_damage_lab.champions.yone import TargetProfile
from wr_damage_lab.engine import (
    CritMode,
    DamageComponentInput,
    DamageModifiers,
    DamageType,
    MixedDamageResult,
    PenetrationProfile,
    calculate_mixed_damage,
)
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
) -> GenericEffectiveStats:
    """Apply universal Wild Rift item AD/AP conversions and cooldown reductions."""
    r = ranks or GenericSkillRanks()
    equipped = item_ids or set()

    extra_ad = 0.0
    if "steraks_gage" in equipped:
        extra_ad += stats.base_ad * 0.50
    if "overlords_bloodmail" in equipped:
        extra_ad += stats.bonus_health * 0.025
    if "manamune" in equipped:
        extra_ad += stats.bonus_mana * 0.02

    extra_ap = 0.0
    if "seraphs_embrace" in equipped:
        extra_ap += 0.03 * stats.total_mana
    if "riftmaker" in equipped:
        extra_ap += 0.02 * stats.bonus_health

    raw_total_ad = (stats.base_ad + stats.bonus_ad + extra_ad) * (1.0 + ad_pct_buff)
    eff_bonus_ad = max(0.0, raw_total_ad - stats.base_ad)

    raw_ap = (stats.ability_power + extra_ap) * (1.0 + ap_pct_buff)
    eff_ap = raw_ap * 1.30 if "rabadons_deathcap" in equipped else raw_ap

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
            # Wild Rift BotRK: 9% melee / 6% ranged current HP physical damage
            is_ranged = s.move_speed < 340 or self.kit.archetype in ("marksman", "mage", "support")
            pct = 0.06 if is_ranged else 0.09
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
            brutal_raw = 6.0 + 0.08 * self.effective_stats.effective_bonus_ad
            comps.append(
                DamageComponentInput.model_construct(
                    label="onhit_rune_brutal",
                    raw_damage=brutal_raw,
                    damage_type=DamageType.PHYSICAL,
                    target_resistance=target.armor,
                    penetration=s.to_penetration_profile(DamageType.PHYSICAL),
                    crit=None,
                    modifiers=mods,
                )
            )
        return comps

    def basic_attack(
        self,
        target: TargetProfile,
        *,
        crit_mode: CritMode = CritMode.EXPECTED,
        modifiers: DamageModifiers | None = None,
    ) -> MixedDamageResult:
        """Compute basic attack damage including crit and deterministic on-hits."""
        mods = modifiers if modifiers is not None else _DEFAULT_MODIFIERS
        s = self.effective_stats.base_stats
        crit_cfg = s.to_crit_config(base_crit_multiplier=self.base_crit_multiplier, mode=crit_mode)
        components = [
            DamageComponentInput.model_construct(
                label="basic_attack",
                raw_damage=self.effective_stats.effective_total_ad,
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

        raw = (
            base
            + spec.total_ad_ratio * self.effective_stats.effective_total_ad
            + spec.bonus_ad_ratio * self.effective_stats.effective_bonus_ad
            + spec.ap_ratio * self.effective_stats.effective_ap
            + hp_pct * target.max_hp
            + spec.target_current_hp_ratio * cur_hp
            + spec.target_missing_hp_ratio * missing_hp
            + spec.bonus_hp_ratio * s.bonus_health
            + spec.armor_ratio * s.total_armor
            + spec.magic_resist_ratio * s.total_magic_resist
            + spec.mana_ratio * s.total_mana
        )
        if spec.max_missing_hp_multiplier > 1.0:
            raw *= 1.0 + (spec.max_missing_hp_multiplier - 1.0) * missing_pct

        crit_cfg = (
            s.to_crit_config(base_crit_multiplier=self.base_crit_multiplier, mode=crit_mode)
            if spec.can_crit
            else None
        )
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
        if apply_on_hit:
            comps.extend(self._on_hit_components(target, mods))
        if not comps:
            return _EMPTY_MIXED_RESULT
        return calculate_mixed_damage(comps)
