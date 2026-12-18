"""Item data models for Wild Rift."""

from pydantic import BaseModel, Field

from wr_damage_lab.models.provenance import ConfidenceLevel, VerificationStatus
from wr_damage_lab.models.stats import StatBlock


class PassiveEffect(BaseModel):
    """Declarative representation of an item or rune passive effect."""

    id: str
    name: str
    description: str
    max_stacks: int = Field(default=0, ge=0)
    stats_per_stack: StatBlock | None = None


class ItemDefinition(BaseModel):
    """Pure data schema for a Wild Rift item loaded from JSON."""

    id: str
    name: str
    patch_version: str
    cost: int = Field(ge=0)
    is_boots: bool = False
    is_enchantment: bool = False
    tier: int = Field(default=2, ge=1, le=3)
    category: str = "physical"
    exclusive_group: str | None = None
    stats: StatBlock = Field(default_factory=StatBlock)
    passives: list[PassiveEffect] = Field(default_factory=list)
    unverified_notes: list[str] = Field(default_factory=list)
    verification_status: VerificationStatus = VerificationStatus.IMPLEMENTED_UNVERIFIED
    confidence_level: ConfidenceLevel = ConfidenceLevel.MEDIUM
    last_verified_date: str | None = None


class ItemCatalog(BaseModel):
    """Top-level JSON schema for `data/items/items.json`."""

    patch_version: str
    items: list[ItemDefinition]
