"""Pydantic models for Hwei's JSON kit definition."""

from pydantic import BaseModel, Field


class HweiPassiveData(BaseModel):
    """Signature of the Visionary passive data."""

    id: str
    name: str
    min_base_damage: float
    max_base_damage: float
    ap_ratio: float
    mark_duration_seconds: float = 4.0
    detonation_delay_seconds: float = 0.85
    notes: str = ""


class DevastatingFireData(BaseModel):
    """QQ (Devastating Fire) ability data."""

    id: str
    name: str
    base_damage: list[float]
    ap_ratio: float
    target_max_hp_ratio: list[float]


class SeveringBoltData(BaseModel):
    """QW (Severing Bolt) ability data."""

    id: str
    name: str
    base_damage: list[float]
    ap_ratio: float
    max_ap_ratio: float
    missing_hp_amp: list[float]


class MoltenFissureData(BaseModel):
    """QE (Molten Fissure) ability data."""

    id: str
    name: str
    eruption_base_damage: list[float]
    eruption_ap_ratio: float
    lava_dps_base: list[float]
    lava_dps_ap_ratio: float
    lava_duration_seconds: float = 2.5


class HweiQData(BaseModel):
    """Subject: Disaster (Q) spellbook."""

    id: str
    name: str
    max_rank: int = 4
    cooldown: list[float]
    qq: DevastatingFireData
    qw: SeveringBoltData
    qe: MoltenFissureData


class StirringLightsData(BaseModel):
    """WE (Stirring Lights) ability data."""

    id: str
    name: str
    charges: int = 3
    base_damage: list[float]
    ap_ratio: float
    mana_restore: list[float]


class PoolOfReflectionData(BaseModel):
    """WW (Pool of Reflection) shield data."""

    id: str
    name: str
    min_shield: list[float]
    min_shield_ap_ratio: float
    max_shield: list[float]
    max_shield_ap_ratio: float


class HweiWData(BaseModel):
    """Subject: Serenity (W) spellbook."""

    id: str
    name: str
    max_rank: int = 4
    cooldown: list[float]
    we: StirringLightsData
    ww: PoolOfReflectionData


class TormentSpellData(BaseModel):
    """EQ / EW / EE spell data inside Subject: Torment."""

    id: str
    name: str
    base_damage: list[float]
    ap_ratio: float
    applies_immobilize: bool = True


class HweiEData(BaseModel):
    """Subject: Torment (E) spellbook."""

    id: str
    name: str
    max_rank: int = 4
    cooldown: list[float]
    eq: TormentSpellData
    ew: TormentSpellData
    ee: TormentSpellData


class SpiralingDespairData(BaseModel):
    """R (Spiraling Despair) ultimate ability data."""

    id: str
    name: str
    max_rank: int = 3
    explosion_base_damage: list[float]
    explosion_ap_ratio: float
    zone_dot_dps_base: list[float]
    zone_dot_ap_ratio: float
    duration_seconds: float = 3.0
    cooldown: list[float]


class HweiKitDefinition(BaseModel):
    """Top-level schema for `data/kits/hwei.json`."""

    champion_id: str
    patch_version: str
    passive: HweiPassiveData
    q: HweiQData
    w: HweiWData
    e: HweiEData
    r: SpiralingDespairData
    sources: list[str] = Field(default_factory=list)
    unverified_notes: list[str] = Field(default_factory=list)
