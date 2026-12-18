"""Rune data models for Wild Rift."""

from enum import Enum

from pydantic import BaseModel, Field

from wr_damage_lab.models.item import PassiveEffect
from wr_damage_lab.models.provenance import ConfidenceLevel, VerificationStatus
from wr_damage_lab.models.stats import StatBlock


class RuneSlot(str, Enum):
    """Wild Rift rune slots."""

    KEYSTONE = "keystone"
    DOMINATION = "domination"
    PRECISION = "precision"
    RESOLVE = "resolve"
    INSPIRATION = "inspiration"
    SORCERY = "sorcery"


class RuneDefinition(BaseModel):
    """Pure data schema for a Wild Rift rune loaded from JSON."""

    id: str
    name: str
    slot: RuneSlot
    patch_version: str
    stats: StatBlock = Field(default_factory=StatBlock)
    passives: list[PassiveEffect] = Field(default_factory=list)
    unverified_notes: list[str] = Field(default_factory=list)
    verification_status: VerificationStatus = VerificationStatus.IMPLEMENTED_UNVERIFIED
    confidence_level: ConfidenceLevel = ConfidenceLevel.MEDIUM
    last_verified_date: str | None = None


class RuneCatalog(BaseModel):
    """Top-level JSON schema for `data/runes/runes.json`."""

    patch_version: str
    runes: list[RuneDefinition]
