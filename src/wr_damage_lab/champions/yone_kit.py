"""Pydantic models for Yone's JSON kit definition."""

from pydantic import BaseModel, Field


class YonePassiveData(BaseModel):
    """Way of the Hunter passive data."""

    id: str
    name: str
    crit_chance_multiplier: float = Field(gt=0.0)
    excess_crit_to_ad_ratio: float = Field(ge=0.0)
    crit_damage_modifier: float = Field(gt=0.0)
    second_attack_magic_share: float = Field(ge=0.0, le=1.0)
    notes: str = ""


class MortalSteelData(BaseModel):
    """Q (Mortal Steel) ability data."""

    id: str
    name: str
    max_rank: int = 4
    base_damage: list[float]
    total_ad_ratio: float
    base_damage_crits: bool = False
    applies_crit_penalty: bool = True
    applies_on_hit_first_target: bool = True
    base_cooldown: float
    min_cooldown: float
    cooldown_reduction_per_bonus_as: float
    base_cast_time: float
    min_cast_time: float


class SpiritCleaveData(BaseModel):
    """W (Spirit Cleave) ability data."""

    id: str
    name: str
    max_rank: int = 4
    base_damage: list[float]
    target_max_hp_ratio: list[float]
    physical_share: float
    magical_share: float
    base_cooldown: float
    base_shield: list[float]
    shield_bonus_ad_ratio: float
    notes: str = ""


class SoulUnboundData(BaseModel):
    """E (Soul Unbound) ability data."""

    id: str
    name: str
    max_rank: int = 4
    duration_seconds: float
    echo_true_damage_ratio: list[float]
    cooldown: list[float]
    stores_post_mitigation: bool = True
    stores_item_and_rune_damage: bool = True


class FateSealedData(BaseModel):
    """R (Fate Sealed) ultimate ability data."""

    id: str
    name: str
    max_rank: int = 3
    base_damage: list[float]
    total_ad_ratio: float
    physical_share: float
    magical_share: float
    cooldown: list[float]


class YoneKitDefinition(BaseModel):
    """Top-level schema for `data/champions/yone_kit.json`."""

    champion_id: str
    patch_version: str
    passive: YonePassiveData
    q: MortalSteelData
    w: SpiritCleaveData
    e: SoulUnboundData
    r: FateSealedData
    sources: list[str] = Field(default_factory=list)
    unverified_notes: list[str] = Field(default_factory=list)
