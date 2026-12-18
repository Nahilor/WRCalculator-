"""Champion data models and linear Wild Rift level scaling (Levels 1-15)."""

from pydantic import BaseModel, Field

from wr_damage_lab.models.provenance import ConfidenceLevel, VerificationStatus
from wr_damage_lab.models.stats import AttackRangeType

WILD_RIFT_MAX_LEVEL = 15


class LevelOneStats(BaseModel):
    """Champion starting statistics at Level 1."""

    health: float = Field(gt=0.0)
    mana: float = Field(default=0.0, ge=0.0)
    attack_damage: float = Field(gt=0.0)
    armor: float = Field(ge=0.0)
    magic_resist: float = Field(ge=0.0)
    move_speed: float = Field(gt=0.0)
    base_attack_speed: float = Field(gt=0.0)
    attack_speed_ratio: float = Field(gt=0.0)
    base_bonus_attack_speed: float = Field(default=0.0, ge=0.0)


class PerLevelGrowth(BaseModel):
    """Linear per-level stat growth values applied for `(level - 1)` level-ups."""

    health: float = Field(default=0.0, ge=0.0)
    mana: float = Field(default=0.0, ge=0.0)
    attack_damage: float = Field(default=0.0, ge=0.0)
    armor: float = Field(default=0.0, ge=0.0)
    magic_resist: float = Field(default=0.0, ge=0.0)
    attack_speed: float = Field(default=0.0, ge=0.0)


class ChampionBaseStats(BaseModel):
    """Level 1 baseline and per-level growth curves for a Wild Rift champion."""

    level_1: LevelOneStats
    per_level: PerLevelGrowth


class ChampionDefinition(BaseModel):
    """Pure data definition loaded from JSON for a Wild Rift champion."""

    id: str
    name: str
    title: str = ""
    patch_version: str
    range_type: AttackRangeType
    resource_type: str = "mana"
    base_stats: ChampionBaseStats
    sources: list[str] = Field(default_factory=list)
    unverified_notes: list[str] = Field(default_factory=list)
    verification_status: VerificationStatus = VerificationStatus.IMPLEMENTED_UNVERIFIED
    confidence_level: ConfidenceLevel = ConfidenceLevel.MEDIUM
    last_verified_date: str | None = None


class ChampionLevelStats(BaseModel):
    """Base champion stats evaluated at a specific level (1-15) before items/runes."""

    level: int
    health: float
    mana: float = 0.0
    attack_damage: float
    armor: float
    magic_resist: float
    move_speed: float
    base_attack_speed: float
    attack_speed_ratio: float
    bonus_attack_speed_from_champion: float


def champion_base_stats_at_level(
    champion: ChampionDefinition,
    level: int,
) -> ChampionLevelStats:
    """Compute Wild Rift champion base stats at `level` (1..15) using linear growth.

    Formula:
        Stat(L) = Stat(1) + Growth * (L - 1)
    """
    if not 1 <= level <= WILD_RIFT_MAX_LEVEL:
        raise ValueError(
            f"Wild Rift champion level must be between 1 and {WILD_RIFT_MAX_LEVEL}, got {level}"
        )

    steps = level - 1
    l1 = champion.base_stats.level_1
    growth = champion.base_stats.per_level

    return ChampionLevelStats(
        level=level,
        health=l1.health + growth.health * steps,
        mana=l1.mana + growth.mana * steps,
        attack_damage=l1.attack_damage + growth.attack_damage * steps,
        armor=l1.armor + growth.armor * steps,
        magic_resist=l1.magic_resist + growth.magic_resist * steps,
        move_speed=l1.move_speed,
        base_attack_speed=l1.base_attack_speed,
        attack_speed_ratio=l1.attack_speed_ratio,
        bonus_attack_speed_from_champion=l1.base_bonus_attack_speed + growth.attack_speed * steps,
    )
