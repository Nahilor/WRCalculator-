"""Phase 3 (Champion #2): Hwei's abilities, passive, and AP item conversions."""

from collections.abc import Sequence

from pydantic import BaseModel, Field

from wr_damage_lab.champions.hwei_kit import HweiKitDefinition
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


class HweiSkillRanks(BaseModel):
    """Ability ranks for Hwei in Wild Rift (Q/W/E max rank 4, R max rank 3)."""

    q: int = Field(default=4, ge=1, le=4)
    w: int = Field(default=4, ge=1, le=4)
    e: int = Field(default=4, ge=1, le=4)
    r: int = Field(default=3, ge=1, le=3)


class HweiEffectiveStats(BaseModel):
    """Aggregated stats after applying AP item conversions and Haste cooldowns."""

    base_stats: AggregatedStats
    effective_ap: float
    ap_from_items_passive: float
    q_cooldown: float
    w_cooldown: float
    e_cooldown: float
    r_cooldown: float


def _apply_haste(base_cd: float, ability_haste: float) -> float:
    return base_cd / (1.0 + max(0.0, ability_haste) / 100.0)


def apply_hwei_stats(
    stats: AggregatedStats,
    kit: HweiKitDefinition,
    *,
    ranks: HweiSkillRanks | None = None,
    item_ids: set[str] | None = None,
    bonus_ap: float = 0.0,
) -> HweiEffectiveStats:
    """Compute effective AP (including Seraph's / Riftmaker / Rabadon's) and spell cooldowns."""
    r = ranks or HweiSkillRanks()
    equipped = item_ids or set()

    converted_ap = 0.0
    if "seraphs_embrace" in equipped:
        # Wild Rift Awe: +3% of maximum mana as Ability Power.
        converted_ap += 0.03 * stats.total_mana
    if "riftmaker" in equipped:
        # Wild Rift Riftmaker: Gain AP equal to 2% of bonus Health.
        converted_ap += 0.02 * stats.bonus_health

    raw_ap = stats.ability_power + converted_ap + bonus_ap
    if "rabadons_deathcap" in equipped:
        effective_ap = raw_ap * 1.30
    else:
        effective_ap = raw_ap

    ap_from_items_passive = effective_ap - (stats.ability_power + bonus_ap)
    q_base_cd = kit.q.cooldown[r.q - 1]
    w_base_cd = kit.w.cooldown[r.w - 1]
    e_base_cd = kit.e.cooldown[r.e - 1]
    r_base_cd = kit.r.cooldown[r.r - 1]

    ah = stats.ability_haste
    ult_ah = stats.ability_haste + stats.ultimate_haste
    return HweiEffectiveStats(
        base_stats=stats,
        effective_ap=effective_ap,
        ap_from_items_passive=ap_from_items_passive,
        q_cooldown=_apply_haste(q_base_cd, ah),
        w_cooldown=_apply_haste(w_base_cd, ah),
        e_cooldown=_apply_haste(e_base_cd, ah),
        r_cooldown=_apply_haste(r_base_cd, ult_ah),
    )


class HweiCalculator:
    """Calculates Hwei's basic attacks, Signature passive, 3 spellbooks, and Spiraling Despair."""

    def __init__(
        self,
        kit: HweiKitDefinition,
        stats: AggregatedStats,
        *,
        items: Sequence[ItemDefinition] = (),
        runes: Sequence[RuneDefinition] = (),
        ranks: HweiSkillRanks | None = None,
        base_crit_multiplier: float = 2.0,
        bonus_ap: float = 0.0,
    ) -> None:
        self.kit = kit
        self.ranks = ranks or HweiSkillRanks()
        self.item_ids = {item.id for item in items}
        self.rune_ids = {rune.id for rune in runes}
        self.base_crit_multiplier = base_crit_multiplier
        self.effective_stats = apply_hwei_stats(
            stats,
            kit,
            ranks=self.ranks,
            item_ids=self.item_ids,
            bonus_ap=bonus_ap,
        )

    def _penetration_for(self, damage_type: DamageType) -> PenetrationProfile:
        return self.effective_stats.base_stats.to_penetration_profile(damage_type)

    def _component(
        self,
        label: str,
        raw_damage: float,
        damage_type: DamageType,
        target: TargetProfile,
        modifiers: DamageModifiers | None = None,
    ) -> DamageComponentInput:
        return DamageComponentInput(
            label=label,
            raw_damage=raw_damage,
            damage_type=damage_type,
            target_resistance=target.resistance_for(damage_type),
            penetration=self._penetration_for(damage_type),
            modifiers=modifiers or DamageModifiers(),
        )

    def _magic_spell(
        self,
        label: str,
        raw_damage: float,
        target: TargetProfile,
        *,
        modifiers: DamageModifiers | None = None,
    ) -> MixedDamageResult:
        comp = self._component(label, raw_damage, DamageType.MAGICAL, target, modifiers=modifiers)
        return calculate_mixed_damage([comp])

    def basic_attack(
        self,
        target: TargetProfile,
        *,
        crit_mode: CritMode = CritMode.EXPECTED,
        modifiers: DamageModifiers | None = None,
    ) -> MixedDamageResult:
        """Compute Hwei basic attack plus any equipped magic on-hits (e.g., Nashor's)."""
        mods = modifiers or DamageModifiers()
        s = self.effective_stats.base_stats
        crit_cfg = s.to_crit_config(
            base_crit_multiplier=self.base_crit_multiplier,
            mode=crit_mode,
        )
        components = [
            DamageComponentInput(
                label="hwei_basic_attack",
                raw_damage=s.total_ad,
                damage_type=DamageType.PHYSICAL,
                target_resistance=target.resistance_for(DamageType.PHYSICAL),
                penetration=self._penetration_for(DamageType.PHYSICAL),
                crit=crit_cfg,
                modifiers=mods,
            )
        ]
        if "nashors_tooth" in self.item_ids:
            gnaw = 15.0 + 0.20 * self.effective_stats.effective_ap
            components.append(self._component("onhit_nashors_tooth", gnaw, DamageType.MAGICAL, target, mods))
        if "brutal" in self.rune_ids:
            brutal_raw = 6.0 + 0.08 * s.bonus_ad
            components.append(self._component("onhit_rune_brutal", brutal_raw, DamageType.PHYSICAL, target, mods))
        return calculate_mixed_damage(components)

    def passive_signature(
        self,
        target: TargetProfile,
        *,
        modifiers: DamageModifiers | None = None,
    ) -> MixedDamageResult:
        """Passive (Signature of the Visionary): level-scaled base + 30% AP magic burst."""
        lvl = self.effective_stats.base_stats.level
        p = self.kit.passive
        base = p.min_base_damage + ((p.max_base_damage - p.min_base_damage) / 14.0) * (lvl - 1)
        raw = base + p.ap_ratio * self.effective_stats.effective_ap
        return self._magic_spell("hwei_passive_signature", raw, target, modifiers=modifiers)

    def qq_devastating_fire(
        self,
        target: TargetProfile,
        *,
        modifiers: DamageModifiers | None = None,
    ) -> MixedDamageResult:
        """QQ (Devastating Fire): base + 70% AP + 4/5/6/7% target Max HP magic damage."""
        qq = self.kit.q.qq
        idx = self.ranks.q - 1
        raw = (
            qq.base_damage[idx]
            + qq.ap_ratio * self.effective_stats.effective_ap
            + qq.target_max_hp_ratio[idx] * target.max_hp
        )
        return self._magic_spell("hwei_qq_devastating_fire", raw, target, modifiers=modifiers)

    def qw_severing_bolt(
        self,
        target: TargetProfile,
        *,
        is_isolated_or_cc: bool = True,
        modifiers: DamageModifiers | None = None,
    ) -> MixedDamageResult:
        """QW (Severing Bolt): base + 30% AP, amplified by missing HP when isolated/immobilized."""
        qw = self.kit.q.qw
        idx = self.ranks.q - 1
        base = qw.base_damage[idx]
        ap = self.effective_stats.effective_ap
        if is_isolated_or_cc:
            missing_pct = max(0.0, 1.0 - (target.resolved_current_hp() / target.max_hp))
            scaled_base = base * (1.0 + qw.missing_hp_amp[idx] * missing_pct)
            scaled_ap_ratio = qw.ap_ratio + (qw.max_ap_ratio - qw.ap_ratio) * missing_pct
            raw = scaled_base + scaled_ap_ratio * ap
        else:
            raw = base + qw.ap_ratio * ap
        return self._magic_spell("hwei_qw_severing_bolt", raw, target, modifiers=modifiers)

    def qe_molten_fissure(
        self,
        target: TargetProfile,
        *,
        lava_seconds: float | None = None,
        include_eruption: bool = True,
        modifiers: DamageModifiers | None = None,
    ) -> MixedDamageResult:
        """QE (Molten Fissure): initial eruption + lingering lava DoT."""
        qe = self.kit.q.qe
        idx = self.ranks.q - 1
        ap = self.effective_stats.effective_ap
        dur = qe.lava_duration_seconds if lava_seconds is None else max(0.0, min(qe.lava_duration_seconds, lava_seconds))
        raw = 0.0
        if include_eruption:
            raw += qe.eruption_base_damage[idx] + qe.eruption_ap_ratio * ap
        raw += (qe.lava_dps_base[idx] + qe.lava_dps_ap_ratio * ap) * dur
        return self._magic_spell("hwei_qe_molten_fissure", raw, target, modifiers=modifiers)

    def we_stirring_lights_hit(
        self,
        target: TargetProfile,
        *,
        modifiers: DamageModifiers | None = None,
    ) -> MixedDamageResult:
        """WE (Stirring Lights): single bonus magic proc on attack/ability."""
        we = self.kit.w.we
        idx = self.ranks.w - 1
        raw = we.base_damage[idx] + we.ap_ratio * self.effective_stats.effective_ap
        return self._magic_spell("hwei_we_stirring_lights", raw, target, modifiers=modifiers)

    def eq_grim_visage(
        self,
        target: TargetProfile,
        *,
        modifiers: DamageModifiers | None = None,
    ) -> MixedDamageResult:
        """EQ (Grim Visage): base + 70% AP magic damage + Fear."""
        eq = self.kit.e.eq
        idx = self.ranks.e - 1
        raw = eq.base_damage[idx] + eq.ap_ratio * self.effective_stats.effective_ap
        return self._magic_spell("hwei_eq_grim_visage", raw, target, modifiers=modifiers)

    def ew_gaze_of_abyss(
        self,
        target: TargetProfile,
        *,
        modifiers: DamageModifiers | None = None,
    ) -> MixedDamageResult:
        """EW (Gaze of the Abyss): base + 70% AP magic damage + Root."""
        ew = self.kit.e.ew
        idx = self.ranks.e - 1
        raw = ew.base_damage[idx] + ew.ap_ratio * self.effective_stats.effective_ap
        return self._magic_spell("hwei_ew_gaze_of_abyss", raw, target, modifiers=modifiers)

    def ee_crushing_maw(
        self,
        target: TargetProfile,
        *,
        modifiers: DamageModifiers | None = None,
    ) -> MixedDamageResult:
        """EE (Crushing Maw): base + 60% AP magic damage + Pull/Slow."""
        ee = self.kit.e.ee
        idx = self.ranks.e - 1
        raw = ee.base_damage[idx] + ee.ap_ratio * self.effective_stats.effective_ap
        return self._magic_spell("hwei_ee_crushing_maw", raw, target, modifiers=modifiers)

    def r_spiraling_despair(
        self,
        target: TargetProfile,
        *,
        hit_seconds: float | None = None,
        modifiers: DamageModifiers | None = None,
    ) -> MixedDamageResult:
        """R (Spiraling Despair): detonation explosion + aura DoT if verified."""
        r = self.kit.r
        idx = self.ranks.r - 1
        ap = self.effective_stats.effective_ap
        dur = r.duration_seconds if hit_seconds is None else max(0.0, min(r.duration_seconds, hit_seconds))
        raw = r.explosion_base_damage[idx] + r.explosion_ap_ratio * ap
        raw += (r.zone_dot_dps_base[idx] + r.zone_dot_ap_ratio * ap) * dur
        return self._magic_spell("hwei_r_spiraling_despair", raw, target, modifiers=modifiers)
