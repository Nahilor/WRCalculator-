"""Verification status and confidence reporting schemas for Wild Rift game data and simulations."""

from __future__ import annotations

from collections.abc import Sequence
from enum import Enum

from pydantic import BaseModel, Field


class VerificationStatus(str, Enum):
    """Data or mechanics verification classification."""

    VERIFIED = "verified"
    CALIBRATED_PLUGIN = "calibrated_plugin"
    IMPLEMENTED_UNVERIFIED = "implemented_unverified"
    ESTIMATED = "estimated"
    MISSING = "missing"


class ConfidenceLevel(str, Enum):
    """Confidence tier communicating uncertainty rather than false precision."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ComponentConfidence(BaseModel):
    """Verification status for one simulation subsystem or data source."""

    component: str
    status: VerificationStatus
    confidence: ConfidenceLevel
    details: str = ""


class SimulationVerificationReport(BaseModel):
    """Structured transparency report explaining verified vs unverified simulation inputs."""

    champion_id: str
    patch_version: str
    overall_confidence: ConfidenceLevel
    components: list[ComponentConfidence] = Field(default_factory=list)
    unverified_warnings: list[str] = Field(default_factory=list)


def assess_simulation_verification(
    champion: object,
    kit: object,
    items: Sequence[object] = (),
    runes: Sequence[object] = (),
    *,
    has_bespoke_plugin: bool = False,
    is_dedicated_kit: bool = False,
    combat_mode: str = "theoretical",
) -> SimulationVerificationReport:
    """Assess data and mechanics verification status for a champion/item/rune evaluation."""
    patch = getattr(champion, "patch_version", "7.3h")
    cid = getattr(champion, "id", "unknown")
    components: list[ComponentConfidence] = []
    warnings: list[str] = []

    champ_notes = list(getattr(champion, "unverified_notes", []) or [])
    champ_status = getattr(champion, "verification_status", None)
    if champ_status == VerificationStatus.VERIFIED:
        components.append(
            ComponentConfidence(
                component="Champion base stats",
                status=VerificationStatus.VERIFIED,
                confidence=ConfidenceLevel.HIGH,
                details="Patch-tracked Level 1-15 linear growth.",
            )
        )
    else:
        components.append(
            ComponentConfidence(
                component="Champion base stats",
                status=VerificationStatus.VERIFIED if not champ_notes else VerificationStatus.ESTIMATED,
                confidence=ConfidenceLevel.HIGH if not champ_notes else ConfidenceLevel.MEDIUM,
                details="Linear Level 1-15 growth loaded from patch catalog.",
            )
        )

    kit_notes = list(getattr(kit, "unverified_notes", []) or [])
    if is_dedicated_kit:
        components.append(
            ComponentConfidence(
                component="Passive & ability mechanics",
                status=VerificationStatus.VERIFIED,
                confidence=ConfidenceLevel.HIGH,
                details="Dedicated Patch 7.3h champion calculator and chronological combo executor.",
            )
        )
    elif has_bespoke_plugin:
        components.append(
            ComponentConfidence(
                component="Passive & ability mechanics",
                status=VerificationStatus.CALIBRATED_PLUGIN,
                confidence=ConfidenceLevel.HIGH if not kit_notes else ConfidenceLevel.MEDIUM,
                details="Registered ChampionMechanic lifecycle plugin + generic kit scaling.",
            )
        )
    else:
        components.append(
            ComponentConfidence(
                component="Passive & ability mechanics",
                status=VerificationStatus.IMPLEMENTED_UNVERIFIED,
                confidence=ConfidenceLevel.MEDIUM,
                details="Data-driven JSON kit formulas (no bespoke multi-hit/transform plugin).",
            )
        )

    # Kit data-quality audit (lazy import avoids a models <-> data_quality cycle).
    from wr_damage_lab.data_quality.kit_audit import IssueSeverity, cached_kit_audit

    audit = cached_kit_audit(kit, champion, has_mechanic_plugin=has_bespoke_plugin)
    if audit.kit_kind == "dedicated":
        kit_quality_details = "Hand-built kit; not derived from the automated tooltip importer."
    else:
        kit_quality_details = (
            f"{audit.error_count} error(s), {audit.warning_count} warning(s) from the automated kit audit."
        )
    components.append(
        ComponentConfidence(
            component="Ability kit data quality",
            status=VerificationStatus.VERIFIED
            if audit.kit_kind == "dedicated"
            else (VerificationStatus.ESTIMATED if audit.error_count else VerificationStatus.IMPLEMENTED_UNVERIFIED),
            confidence=audit.confidence,
            details=kit_quality_details,
        )
    )
    kit_quality_warnings = [
        f"Kit data ({i.slot.upper()}): {i.message}"
        for i in audit.issues
        if i.severity in (IssueSeverity.ERROR, IssueSeverity.WARNING)
    ]

    item_notes: list[str] = []
    for item in items:
        notes = getattr(item, "unverified_notes", []) or []
        for n in notes:
            item_notes.append(f"{getattr(item, 'name', getattr(item, 'id', 'item'))}: {n}")
    components.append(
        ComponentConfidence(
            component="Item statistics & procs",
            status=VerificationStatus.IMPLEMENTED_UNVERIFIED if item_notes else VerificationStatus.VERIFIED,
            confidence=ConfidenceLevel.MEDIUM if item_notes else ConfidenceLevel.HIGH,
            details=(
                f"{len(item_notes)} item edge-case note(s) flagged."
                if item_notes
                else "All equipped item stats and procs modeled cleanly."
            ),
        )
    )

    rune_notes: list[str] = []
    for rune in runes:
        notes = getattr(rune, "unverified_notes", []) or []
        for n in notes:
            rune_notes.append(f"{getattr(rune, 'name', getattr(rune, 'id', 'rune'))}: {n}")
    components.append(
        ComponentConfidence(
            component="Rune effects",
            status=VerificationStatus.IMPLEMENTED_UNVERIFIED if rune_notes else VerificationStatus.VERIFIED,
            confidence=ConfidenceLevel.MEDIUM if rune_notes else ConfidenceLevel.HIGH,
            details=(
                f"{len(rune_notes)} rune edge-case note(s) flagged."
                if rune_notes
                else "Rune stats, cooldowns, and tree rules active."
            ),
        )
    )

    components.append(
        ComponentConfidence(
            component="Combat mode assumptions",
            status=VerificationStatus.ESTIMATED if combat_mode == "realistic" else VerificationStatus.VERIFIED,
            confidence=ConfidenceLevel.MEDIUM if combat_mode == "realistic" else ConfidenceLevel.HIGH,
            details=(
                "Realistic mode applies user-configured hit-rate and combat uptime penalties."
                if combat_mode == "realistic"
                else "Theoretical mode assumes 100% hit-rate and uninterrupted casts."
            ),
        )
    )

    warnings.extend(champ_notes)
    warnings.extend(kit_notes)
    warnings.extend(kit_quality_warnings[:5])
    warnings.extend(item_notes[:5])
    warnings.extend(rune_notes[:5])

    has_low = any(c.confidence == ConfidenceLevel.LOW for c in components)
    has_med = any(c.confidence == ConfidenceLevel.MEDIUM for c in components)
    overall = ConfidenceLevel.LOW if has_low else (ConfidenceLevel.MEDIUM if has_med else ConfidenceLevel.HIGH)

    return SimulationVerificationReport(
        champion_id=cid,
        patch_version=patch,
        overall_confidence=overall,
        components=components,
        unverified_warnings=warnings,
    )
