"""Declarative functional effect engine for Wild Rift items, runes, and triggered mechanics."""

from __future__ import annotations

from collections.abc import Iterable
from enum import Enum

from pydantic import BaseModel, Field

from wr_damage_lab.engine.damage import calculate_damage
from wr_damage_lab.engine.sustain import calculate_heal_amount, calculate_shield_amount
from wr_damage_lab.engine.types import DamageModifiers, DamageType, PenetrationProfile


class EffectTrigger(str, Enum):
    """Combat event trigger classes strictly gating which effects can fire."""

    BASIC_ATTACK = "basic_attack"
    ABILITY = "ability"
    ULTIMATE = "ultimate"
    DOT_TICK = "dot_tick"
    CC = "cc"
    DASH = "dash"
    ANY_HIT = "any_hit"


class EffectSourceKind(str, Enum):
    """Origin category for damage attribution and verification reporting."""

    ITEM = "item"
    RUNE = "rune"
    PASSIVE = "passive"
    ENCHANTMENT = "enchantment"


class EffectSpec(BaseModel):
    """Declarative specification for a triggered Wild Rift item or rune passive."""

    id: str
    name: str
    source_kind: EffectSourceKind
    triggers: tuple[EffectTrigger, ...]
    excluded_triggers: tuple[EffectTrigger, ...] = (EffectTrigger.DOT_TICK,)
    cooldown_seconds: float = 0.0
    cooldown_level_start: float | None = None
    cooldown_level_end: float | None = None
    once_per_fight: bool = False
    hits_required: int = 1
    hit_window_seconds: float | None = None
    max_elapsed_seconds: float | None = None
    target_hp_below_pct: float | None = None

    damage_type: DamageType | None = None
    adaptive_damage_type: bool = False
    base_min: float = 0.0
    base_max: float = 0.0
    bonus_ad_ratio: float = 0.0
    ap_ratio: float = 0.0
    target_max_hp_ratio: float = 0.0
    attacker_total_hp_ratio: float = 0.0
    attacker_bonus_hp_ratio: float = 0.0
    amp_pct_of_hit: float = 0.0
    ranged_effectiveness: float = 1.0

    heal_base_min: float = 0.0
    heal_base_max: float = 0.0
    heal_total_hp_ratio: float = 0.0

    shield_base_min: float = 0.0
    shield_base_max: float = 0.0
    shield_ap_ratio: float = 0.0
    shield_total_hp_ratio: float = 0.0
    shield_bonus_hp_ratio: float = 0.0


class ProcHitResult(BaseModel):
    """Mitigated damage, healing, shielding, and per-source attribution from one hit."""

    physical_damage: float = 0.0
    magical_damage: float = 0.0
    true_damage: float = 0.0
    healing_done: float = 0.0
    shielding_done: float = 0.0
    damage_by_source: dict[str, float] = Field(default_factory=dict)


def _lvl_scale(start: float, end: float, level: int) -> float:
    clamped = max(1, min(15, level))
    return start + ((end - start) / 14.0) * (clamped - 1)


EFFECT_CATALOG: dict[str, EffectSpec] = {
    "duskblade_of_draktharr": EffectSpec(
        id="duskblade_of_draktharr",
        name="Nightstalker",
        source_kind=EffectSourceKind.ITEM,
        triggers=(EffectTrigger.BASIC_ATTACK,),
        once_per_fight=True,
        damage_type=DamageType.PHYSICAL,
        base_min=60.0,
        base_max=160.0,
    ),
    "eclipse": EffectSpec(
        id="eclipse",
        name="Ever Rising Moon",
        source_kind=EffectSourceKind.ITEM,
        triggers=(EffectTrigger.ANY_HIT,),
        once_per_fight=True,
        hits_required=2,
        damage_type=DamageType.PHYSICAL,
        target_max_hp_ratio=0.07,
    ),
    "ludens_echo": EffectSpec(
        id="ludens_echo",
        name="Echo",
        source_kind=EffectSourceKind.ITEM,
        triggers=(EffectTrigger.ABILITY,),
        cooldown_seconds=9.0,
        damage_type=DamageType.MAGICAL,
        base_min=80.0,
        base_max=80.0,
        ap_ratio=0.09,
    ),
    "liandrys_torment": EffectSpec(
        id="liandrys_torment",
        name="Torment Burn",
        source_kind=EffectSourceKind.ITEM,
        triggers=(EffectTrigger.ABILITY,),
        damage_type=DamageType.MAGICAL,
        target_max_hp_ratio=0.02,
    ),
    "arcane_comet": EffectSpec(
        id="arcane_comet",
        name="Arcane Comet",
        source_kind=EffectSourceKind.RUNE,
        triggers=(EffectTrigger.ABILITY,),
        cooldown_level_start=16.0,
        cooldown_level_end=8.0,
        adaptive_damage_type=True,
        base_min=15.0,
        base_max=100.0,
        bonus_ad_ratio=0.10,
        ap_ratio=0.05,
    ),
    "electrocute": EffectSpec(
        id="electrocute",
        name="Electrocute",
        source_kind=EffectSourceKind.RUNE,
        triggers=(EffectTrigger.ANY_HIT,),
        cooldown_level_start=20.0,
        cooldown_level_end=13.0,
        hits_required=3,
        hit_window_seconds=3.0,
        adaptive_damage_type=True,
        base_min=40.0,
        base_max=194.0,
        bonus_ad_ratio=0.35,
        ap_ratio=0.20,
    ),
    "dark_harvest": EffectSpec(
        id="dark_harvest",
        name="Dark Harvest",
        source_kind=EffectSourceKind.RUNE,
        triggers=(EffectTrigger.ANY_HIT,),
        cooldown_seconds=20.0,
        target_hp_below_pct=0.50,
        adaptive_damage_type=True,
        base_min=35.0,
        base_max=35.0,
        bonus_ad_ratio=0.10,
        ap_ratio=0.05,
    ),
    "scorch": EffectSpec(
        id="scorch",
        name="Scorch",
        source_kind=EffectSourceKind.RUNE,
        triggers=(EffectTrigger.ABILITY,),
        cooldown_seconds=10.0,
        damage_type=DamageType.MAGICAL,
        base_min=17.0,
        base_max=38.0,
    ),
    "cheap_shot": EffectSpec(
        id="cheap_shot",
        name="Cheap Shot",
        source_kind=EffectSourceKind.RUNE,
        triggers=(EffectTrigger.CC,),
        cooldown_seconds=5.0,
        damage_type=DamageType.TRUE,
        base_min=10.0,
        base_max=45.0,
    ),
    "sudden_impact": EffectSpec(
        id="sudden_impact",
        name="Sudden Impact",
        source_kind=EffectSourceKind.RUNE,
        triggers=(EffectTrigger.DASH,),
        cooldown_seconds=4.0,
        damage_type=DamageType.TRUE,
        base_min=15.0,
        base_max=65.0,
    ),
    "summon_aery": EffectSpec(
        id="summon_aery",
        name="Summon Aery",
        source_kind=EffectSourceKind.RUNE,
        triggers=(EffectTrigger.ANY_HIT,),
        cooldown_seconds=2.5,
        adaptive_damage_type=True,
        base_min=14.0,
        base_max=46.0,
        bonus_ad_ratio=0.15,
        ap_ratio=0.10,
    ),
    "ice_overlord": EffectSpec(
        id="ice_overlord",
        name="Ice Overlord",
        source_kind=EffectSourceKind.RUNE,
        triggers=(EffectTrigger.CC, EffectTrigger.ABILITY),
        cooldown_seconds=12.0,
        damage_type=DamageType.MAGICAL,
        base_min=25.0,
        base_max=125.0,
        attacker_bonus_hp_ratio=0.05,
    ),
    "empowered_attack": EffectSpec(
        id="empowered_attack",
        name="Empowered Attack",
        source_kind=EffectSourceKind.RUNE,
        triggers=(EffectTrigger.BASIC_ATTACK,),
        cooldown_seconds=8.0,
        adaptive_damage_type=True,
        base_min=35.0,
        base_max=50.0,
        ranged_effectiveness=0.80,
    ),
    "tyrant": EffectSpec(
        id="tyrant",
        name="Tyrant",
        source_kind=EffectSourceKind.RUNE,
        triggers=(EffectTrigger.ANY_HIT,),
        cooldown_seconds=10.0,
        target_hp_below_pct=0.50,
        adaptive_damage_type=True,
        base_min=20.0,
        base_max=70.0,
        bonus_ad_ratio=0.06,
        ap_ratio=0.03,
    ),
    "grasp_of_the_undying": EffectSpec(
        id="grasp_of_the_undying",
        name="Grasp of the Undying",
        source_kind=EffectSourceKind.RUNE,
        triggers=(EffectTrigger.BASIC_ATTACK,),
        cooldown_seconds=4.0,
        damage_type=DamageType.MAGICAL,
        attacker_total_hp_ratio=0.03,
        ranged_effectiveness=0.60,
        heal_total_hp_ratio=0.025,
    ),
    "guardian": EffectSpec(
        id="guardian",
        name="Guardian",
        source_kind=EffectSourceKind.RUNE,
        triggers=(EffectTrigger.ANY_HIT,),
        cooldown_seconds=35.0,
        shield_base_min=70.0,
        shield_base_max=160.0,
        shield_ap_ratio=0.25,
        shield_bonus_hp_ratio=0.12,
    ),
    "courage_of_the_colossus": EffectSpec(
        id="courage_of_the_colossus",
        name="Courage of the Colossus",
        source_kind=EffectSourceKind.RUNE,
        triggers=(EffectTrigger.CC,),
        cooldown_seconds=18.0,
        shield_base_min=25.0,
        shield_base_max=45.0,
        shield_total_hp_ratio=0.01,
    ),
    "first_strike": EffectSpec(
        id="first_strike",
        name="First Strike",
        source_kind=EffectSourceKind.RUNE,
        triggers=(EffectTrigger.ANY_HIT,),
        max_elapsed_seconds=3.0,
        damage_type=DamageType.TRUE,
        amp_pct_of_hit=0.07,
    ),
}


class ProcEffectTracker:
    """Evaluates declarative item/rune procs with trigger gating, cooldowns, and attribution."""

    def __init__(self, active_effect_ids: Iterable[str]) -> None:
        self.active_ids = [eid for eid in active_effect_ids if eid in EFFECT_CATALOG]
        self.ready_at: dict[str, float] = {"grasp_of_the_undying": 2.0}
        self.used_once: set[str] = set()
        self.hit_timestamps: dict[str, list[float]] = {}
        self.damage_by_source: dict[str, float] = {}
        self.healing_by_source: dict[str, float] = {}
        self.shielding_by_source: dict[str, float] = {}

    def evaluate_hit(
        self,
        *,
        elapsed: float,
        level: int,
        event_triggers: set[EffectTrigger],
        is_ranged: bool,
        is_ap_champ: bool,
        bonus_ad: float,
        ap: float,
        attacker_total_hp: float,
        attacker_bonus_hp: float,
        heal_and_shield_power: float,
        target_grievous_wounds: float,
        target_max_hp: float,
        target_current_hp: float,
        target_armor: float,
        target_mr: float,
        phys_pen: PenetrationProfile,
        mag_pen: PenetrationProfile,
        modifiers: DamageModifiers,
        pre_proc_hit_damage: float = 0.0,
    ) -> ProcHitResult:
        """Evaluate all active declarative effects matching `event_triggers` at `elapsed`."""
        phys = 0.0
        mag = 0.0
        true_d = 0.0
        healed = 0.0
        shielded = 0.0
        by_src: dict[str, float] = {}

        hp_frac = target_current_hp / max(1.0, target_max_hp)
        for eid in self.active_ids:
            spec = EFFECT_CATALOG[eid]
            if any(ex in event_triggers for ex in spec.excluded_triggers):
                continue
            if not any(tr in event_triggers for tr in spec.triggers):
                continue
            if spec.once_per_fight and eid in self.used_once:
                continue
            if spec.max_elapsed_seconds is not None and elapsed > spec.max_elapsed_seconds:
                continue
            if spec.target_hp_below_pct is not None and hp_frac >= spec.target_hp_below_pct:
                continue
            if elapsed < self.ready_at.get(eid, 0.0):
                continue

            if spec.hits_required > 1:
                bucket = self.hit_timestamps.setdefault(eid, [])
                if spec.hit_window_seconds is not None:
                    bucket = [t for t in bucket if (elapsed - t) <= spec.hit_window_seconds]
                bucket.append(elapsed)
                if len(bucket) < spec.hits_required:
                    self.hit_timestamps[eid] = bucket
                    continue
                bucket.clear()
                self.hit_timestamps[eid] = bucket

            # Effect triggers: mark cooldown / once flag
            if spec.once_per_fight:
                self.used_once.add(eid)
            cd = spec.cooldown_seconds
            if spec.cooldown_level_start is not None and spec.cooldown_level_end is not None:
                cd = _lvl_scale(spec.cooldown_level_start, spec.cooldown_level_end, level)
            if cd > 0.0:
                self.ready_at[eid] = elapsed + cd

            r_mult = spec.ranged_effectiveness if is_ranged else 1.0
            raw = (
                _lvl_scale(spec.base_min, spec.base_max, level)
                + spec.bonus_ad_ratio * bonus_ad
                + spec.ap_ratio * ap
                + spec.target_max_hp_ratio * target_max_hp
                + spec.attacker_total_hp_ratio * attacker_total_hp
                + spec.attacker_bonus_hp_ratio * max(0.0, attacker_bonus_hp)
            ) * r_mult

            if spec.amp_pct_of_hit > 0.0:
                raw += spec.amp_pct_of_hit * (pre_proc_hit_damage + phys + mag)

            if raw > 0.0:
                if spec.adaptive_damage_type:
                    d_type = DamageType.MAGICAL if is_ap_champ else DamageType.PHYSICAL
                else:
                    d_type = spec.damage_type or DamageType.MAGICAL
                if d_type == DamageType.TRUE:
                    dealt = raw
                    true_d += dealt
                elif d_type == DamageType.PHYSICAL:
                    dealt = calculate_damage(
                        raw_damage=raw,
                        damage_type=DamageType.PHYSICAL,
                        target_resistance=target_armor,
                        penetration=phys_pen,
                        modifiers=modifiers,
                    ).final_damage
                    phys += dealt
                else:
                    dealt = calculate_damage(
                        raw_damage=raw,
                        damage_type=DamageType.MAGICAL,
                        target_resistance=target_mr,
                        penetration=mag_pen,
                        modifiers=modifiers,
                    ).final_damage
                    mag += dealt
                by_src[eid] = by_src.get(eid, 0.0) + dealt
                self.damage_by_source[eid] = self.damage_by_source.get(eid, 0.0) + dealt

            raw_heal = (
                _lvl_scale(spec.heal_base_min, spec.heal_base_max, level)
                + spec.heal_total_hp_ratio * attacker_total_hp
            ) * r_mult
            if raw_heal > 0.0:
                h_amt = calculate_heal_amount(
                    raw_heal,
                    heal_power=heal_and_shield_power,
                    grievous_wounds=target_grievous_wounds,
                )
                healed += h_amt
                self.healing_by_source[eid] = self.healing_by_source.get(eid, 0.0) + h_amt

            raw_shield = (
                _lvl_scale(spec.shield_base_min, spec.shield_base_max, level)
                + spec.shield_ap_ratio * ap
                + spec.shield_total_hp_ratio * attacker_total_hp
                + spec.shield_bonus_hp_ratio * max(0.0, attacker_bonus_hp)
            )
            if raw_shield > 0.0:
                s_amt = calculate_shield_amount(raw_shield, shield_power=heal_and_shield_power)
                shielded += s_amt
                self.shielding_by_source[eid] = self.shielding_by_source.get(eid, 0.0) + s_amt

        return ProcHitResult(
            physical_damage=phys,
            magical_damage=mag,
            true_damage=true_d,
            healing_done=healed,
            shielding_done=shielded,
            damage_by_source=by_src,
        )
