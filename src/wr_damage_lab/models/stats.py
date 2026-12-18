"""Shared stat block models and aggregation helpers for Wild Rift."""

from collections.abc import Sequence
from enum import Enum

from pydantic import BaseModel, Field, field_validator


class AttackRangeType(str, Enum):
    """Champion attack range classification (affects melee/ranged item & rune scaling)."""

    MELEE = "melee"
    RANGED = "ranged"


def _validate_fraction_list(values: list[float]) -> list[float]:
    for value in values:
        if not 0.0 <= value <= 1.0:
            raise ValueError(f"Percentage fraction must be in [0.0, 1.0], got {value}")
    return values


class StatBlock(BaseModel):
    """Additive stat block used by items, runes, buffs, and conditional passives."""

    health: float = Field(default=0.0, ge=0.0)
    mana: float = Field(default=0.0, ge=0.0)
    attack_damage: float = Field(default=0.0, ge=0.0)
    ability_power: float = Field(default=0.0, ge=0.0)
    attack_speed: float = Field(default=0.0, ge=0.0)
    crit_chance: float = Field(default=0.0, ge=0.0)
    bonus_crit_damage: float = Field(default=0.0, ge=0.0)
    armor: float = Field(default=0.0, ge=0.0)
    magic_resist: float = Field(default=0.0, ge=0.0)
    ability_haste: float = Field(default=0.0, ge=0.0)
    ultimate_haste: float = Field(default=0.0, ge=0.0)
    flat_armor_pen: float = Field(default=0.0, ge=0.0)
    pct_armor_pen: list[float] = Field(default_factory=list)
    flat_magic_pen: float = Field(default=0.0, ge=0.0)
    pct_magic_pen: list[float] = Field(default_factory=list)
    flat_armor_reduction: float = Field(default=0.0, ge=0.0)
    pct_armor_reduction: list[float] = Field(default_factory=list)
    flat_magic_reduction: float = Field(default=0.0, ge=0.0)
    pct_magic_reduction: list[float] = Field(default_factory=list)
    lifesteal: float = Field(default=0.0, ge=0.0)
    omnivamp: float = Field(default=0.0, ge=0.0)
    heal_and_shield_power: float = Field(default=0.0, ge=0.0)
    mana_regen_pct: float = Field(default=0.0, ge=0.0)
    health_regen_pct: float = Field(default=0.0, ge=0.0)
    move_speed_flat: float = Field(default=0.0, ge=0.0)
    move_speed_pct: float = Field(default=0.0, ge=0.0)
    tenacity: float = Field(default=0.0, ge=0.0)

    @field_validator(
        "pct_armor_pen",
        "pct_magic_pen",
        "pct_armor_reduction",
        "pct_magic_reduction",
    )
    @classmethod
    def check_percentage_lists(cls, values: list[float]) -> list[float]:
        """Ensure every percentage source lies within [0.0, 1.0]."""
        return _validate_fraction_list(values)

    def scaled(self, factor: float) -> "StatBlock":
        """Return a copy with every stat multiplied by `factor` (except list entries repeated if integer)."""
        if factor < 0.0:
            raise ValueError(f"Scale factor must be non-negative, got {factor}")
        repeats = int(round(factor))
        if repeats != factor and (
            self.pct_armor_pen
            or self.pct_magic_pen
            or self.pct_armor_reduction
            or self.pct_magic_reduction
        ):
            raise ValueError("Fractional scaling is unsupported for percentage pen/reduction lists.")

        return StatBlock(
            health=self.health * factor,
            mana=self.mana * factor,
            attack_damage=self.attack_damage * factor,
            ability_power=self.ability_power * factor,
            attack_speed=self.attack_speed * factor,
            crit_chance=self.crit_chance * factor,
            bonus_crit_damage=self.bonus_crit_damage * factor,
            armor=self.armor * factor,
            magic_resist=self.magic_resist * factor,
            ability_haste=self.ability_haste * factor,
            ultimate_haste=self.ultimate_haste * factor,
            flat_armor_pen=self.flat_armor_pen * factor,
            pct_armor_pen=self.pct_armor_pen * repeats,
            flat_magic_pen=self.flat_magic_pen * factor,
            pct_magic_pen=self.pct_magic_pen * repeats,
            flat_armor_reduction=self.flat_armor_reduction * factor,
            pct_armor_reduction=self.pct_armor_reduction * repeats,
            flat_magic_reduction=self.flat_magic_reduction * factor,
            pct_magic_reduction=self.pct_magic_reduction * repeats,
            lifesteal=self.lifesteal * factor,
            omnivamp=self.omnivamp * factor,
            heal_and_shield_power=self.heal_and_shield_power * factor,
            mana_regen_pct=self.mana_regen_pct * factor,
            health_regen_pct=self.health_regen_pct * factor,
            move_speed_flat=self.move_speed_flat * factor,
            move_speed_pct=self.move_speed_pct * factor,
            tenacity=self.tenacity * factor,
        )

    @classmethod
    def combine(cls, blocks: Sequence["StatBlock"]) -> "StatBlock":
        """Aggregate multiple StatBlocks into one combined StatBlock."""
        if not blocks:
            return cls()
        if len(blocks) == 1:
            return blocks[0]

        health = 0.0
        mana = 0.0
        attack_damage = 0.0
        ability_power = 0.0
        attack_speed = 0.0
        crit_chance = 0.0
        bonus_crit_damage = 0.0
        armor = 0.0
        magic_resist = 0.0
        ability_haste = 0.0
        ultimate_haste = 0.0
        flat_armor_pen = 0.0
        flat_magic_pen = 0.0
        flat_armor_reduction = 0.0
        flat_magic_reduction = 0.0
        lifesteal = 0.0
        omnivamp = 0.0
        heal_and_shield_power = 0.0
        mana_regen_pct = 0.0
        health_regen_pct = 0.0
        move_speed_flat = 0.0
        move_speed_pct = 0.0
        remaining_cc = 1.0
        pct_armor_pen: list[float] = []
        pct_magic_pen: list[float] = []
        pct_armor_reduction: list[float] = []
        pct_magic_reduction: list[float] = []

        for b in blocks:
            health += b.health
            mana += b.mana
            attack_damage += b.attack_damage
            ability_power += b.ability_power
            attack_speed += b.attack_speed
            crit_chance += b.crit_chance
            bonus_crit_damage += b.bonus_crit_damage
            armor += b.armor
            magic_resist += b.magic_resist
            ability_haste += b.ability_haste
            ultimate_haste += b.ultimate_haste
            flat_armor_pen += b.flat_armor_pen
            flat_magic_pen += b.flat_magic_pen
            flat_armor_reduction += b.flat_armor_reduction
            flat_magic_reduction += b.flat_magic_reduction
            lifesteal += b.lifesteal
            omnivamp += b.omnivamp
            heal_and_shield_power += b.heal_and_shield_power
            mana_regen_pct += b.mana_regen_pct
            health_regen_pct += b.health_regen_pct
            move_speed_flat += b.move_speed_flat
            move_speed_pct += b.move_speed_pct
            if b.tenacity > 0.0:
                remaining_cc *= 1.0 - min(1.0, b.tenacity)
            if b.pct_armor_pen:
                pct_armor_pen.extend(b.pct_armor_pen)
            if b.pct_magic_pen:
                pct_magic_pen.extend(b.pct_magic_pen)
            if b.pct_armor_reduction:
                pct_armor_reduction.extend(b.pct_armor_reduction)
            if b.pct_magic_reduction:
                pct_magic_reduction.extend(b.pct_magic_reduction)
        tenacity = 1.0 - remaining_cc

        return cls.model_construct(
            health=health,
            mana=mana,
            attack_damage=attack_damage,
            ability_power=ability_power,
            attack_speed=attack_speed,
            crit_chance=crit_chance,
            bonus_crit_damage=bonus_crit_damage,
            armor=armor,
            magic_resist=magic_resist,
            ability_haste=ability_haste,
            ultimate_haste=ultimate_haste,
            flat_armor_pen=flat_armor_pen,
            pct_armor_pen=pct_armor_pen,
            flat_magic_pen=flat_magic_pen,
            pct_magic_pen=pct_magic_pen,
            flat_armor_reduction=flat_armor_reduction,
            pct_armor_reduction=pct_armor_reduction,
            flat_magic_reduction=flat_magic_reduction,
            pct_magic_reduction=pct_magic_reduction,
            lifesteal=lifesteal,
            omnivamp=omnivamp,
            heal_and_shield_power=heal_and_shield_power,
            mana_regen_pct=mana_regen_pct,
            health_regen_pct=health_regen_pct,
            move_speed_flat=move_speed_flat,
            move_speed_pct=move_speed_pct,
            tenacity=tenacity,
        )

    def __add__(self, other: "StatBlock") -> "StatBlock":
        return StatBlock.combine([self, other])
