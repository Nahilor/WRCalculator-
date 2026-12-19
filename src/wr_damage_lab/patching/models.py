"""Schemas for versioned game-data patch overlays (``data/patches/``).

A *baseline* is a source of game data whose effective game patch is known (for example the
Tencent snapshot labelled "7.3", which reflects global balance 7.3f). An *overlay* lists the
changes one official patch made, entry by entry, with provenance. The engine
(``wr_damage_lab.patching.engine``) walks the patch sequence from each record's baseline to
the target patch and applies (or, going back in time, reverts) the listed changes.

Every value-changing entry records both the value before and the value after the patch, so an
overlay is auditable (old -> new with a source), reproducible (deterministic replay) and
reversible (historical patches can be reconstructed from a later baseline).
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

EntityType = Literal["champion", "kit", "item", "rune", "mechanic", "system"]
ENTITY_TYPES: tuple[str, ...] = ("champion", "kit", "item", "rune", "mechanic", "system")
# "system" covers game systems the project does not model (summoner spells, gold); such entries
# can only be documented (not_represented / unresolved), never applied.


class OverlayAction(str, Enum):
    SET = "set"  # value-changing entry, applied by the engine
    NOT_REPRESENTED = "not_represented"  # documented change with no corresponding data field
    UNRESOLVED = "unresolved"  # documented change that cannot be applied reliably (e.g. unit unknown)


class EntryStatus(str, Enum):
    OFFICIAL_EXPLICIT = "official_explicit"  # value stated verbatim in the official source
    OFFICIAL_CONVERTED = "official_converted"  # official value converted to the data's unit/representation
    DOCUMENTED_ONLY = "documented_only"  # change recorded for completeness; nothing applied


class BaselineSpec(BaseModel):
    """A data source with a known effective game patch."""

    id: str
    description: str
    effective_patch: str
    effective_patch_evidence: list[str] = Field(min_length=1)
    source_release: str | None = None
    source_generated: str | None = None
    collected_utc: str | None = None
    snapshot: str | None = None
    snapshot_manifest_sha256: str | None = None


class PatchManifest(BaseModel):
    """``data/patches/manifest.json``: patch order, baselines and the overlay files."""

    schema_version: int = 1
    target_patch: str
    patch_sequence: list[str] = Field(min_length=1)
    trusted_source_prefixes: list[str] = Field(min_length=1)
    baselines: dict[str, BaselineSpec]
    # entity type -> {"default": baseline id, "<entity id>": baseline id, ...}
    baseline_assignment: dict[EntityType, dict[str, str]]
    overlays: list[str]

    @model_validator(mode="after")
    def _consistent(self) -> PatchManifest:
        if len(set(self.patch_sequence)) != len(self.patch_sequence):
            raise ValueError("patch_sequence contains duplicates")
        if self.target_patch not in self.patch_sequence:
            raise ValueError(f"target patch {self.target_patch} is not in patch_sequence")
        for bid, b in self.baselines.items():
            if b.id != bid:
                raise ValueError(f"baseline key {bid} != id {b.id}")
            if b.effective_patch not in self.patch_sequence:
                raise ValueError(f"baseline {bid}: effective patch {b.effective_patch} is not in patch_sequence")
        for etype, mapping in self.baseline_assignment.items():
            if "default" not in mapping:
                raise ValueError(f"baseline_assignment.{etype} needs a 'default'")
            for bid in mapping.values():
                if bid not in self.baselines:
                    raise ValueError(f"baseline_assignment.{etype}: unknown baseline {bid}")
        return self

    def order(self, patch: str) -> int:
        try:
            return self.patch_sequence.index(patch)
        except ValueError:
            raise ValueError(f"unknown patch {patch!r}; not in patch_sequence") from None

    def baseline_for(self, entity_type: str, entity_id: str) -> BaselineSpec:
        mapping = self.baseline_assignment.get(entity_type)  # type: ignore[call-overload]
        if mapping is None:
            raise ValueError(f"no baseline assignment for entity type {entity_type}")
        return self.baselines[mapping.get(entity_id, mapping["default"])]


class OverlayEntry(BaseModel):
    """One documented change of one patch to one field of one entity."""

    entity_type: EntityType
    entity_id: str
    field: str | None = Field(None, description="Dotted path; list items by label: 'q.components[label=q_primary].base_damage'.")
    action: OverlayAction = OverlayAction.SET
    previous: Any = None
    value: Any = None
    notes_text: str = Field(min_length=3, description="Verbatim change line from the official source.")
    notes_previous: Any = Field(None, description="The 'before' value as the source states it, when it differs from `previous`.")
    status: EntryStatus
    explanation: str | None = None
    source_url: str | None = Field(None, description="Overrides the overlay's source_url.")

    @model_validator(mode="after")
    def _consistent(self) -> OverlayEntry:
        tag = f"{self.entity_type}:{self.entity_id}:{self.field}"
        if self.action == OverlayAction.SET:
            if self.entity_type == "system":
                raise ValueError(f"{tag}: system entries cannot be applied (nothing models them)")
            if not self.field:
                raise ValueError(f"{tag}: a set entry needs a field")
            if self.previous is None or self.value is None:
                raise ValueError(f"{tag}: a set entry needs both previous and value (reversibility)")
            if self.previous == self.value:
                raise ValueError(f"{tag}: previous == value")
            if self.status == EntryStatus.DOCUMENTED_ONLY:
                raise ValueError(f"{tag}: a set entry must be official_explicit or official_converted")
            if self.status == EntryStatus.OFFICIAL_CONVERTED and not self.explanation:
                raise ValueError(f"{tag}: a converted value needs an explanation")
            if self.notes_previous is not None and self.notes_previous != self.previous and not self.explanation:
                raise ValueError(f"{tag}: baseline value differs from the source's 'before' value; explain why")
        else:
            if self.status != EntryStatus.DOCUMENTED_ONLY:
                raise ValueError(f"{tag}: {self.action.value} entries have status documented_only")
            if not self.explanation:
                raise ValueError(f"{tag}: {self.action.value} entries need an explanation")
        return self

    @property
    def key(self) -> tuple[str, str, str | None]:
        return (self.entity_type, self.entity_id, self.field)


class PatchOverlay(BaseModel):
    """``data/patches/<patch>.json``: every reviewed change of one official patch."""

    patch: str
    previous_patch: str
    published: str
    source_url: str
    scope: str = Field(min_length=10, description="What was reviewed and what is out of scope.")
    entries: list[OverlayEntry]

    @model_validator(mode="after")
    def _no_duplicate_fields(self) -> PatchOverlay:
        seen: set[tuple[str, str, str | None]] = set()
        for e in self.entries:
            if e.action != OverlayAction.SET:
                continue
            if e.key in seen:
                raise ValueError(f"{self.patch}: {e.key} is set twice in one patch")
            seen.add(e.key)
        return self


class FieldChange(BaseModel):
    """Field-level provenance of an applied (or reverted) overlay entry."""

    field: str
    patch: str
    direction: Literal["forward", "reverse"]
    before: Any
    after: Any
    status: EntryStatus
    source_url: str
    notes_text: str


class EntityProvenance(BaseModel):
    """How an effective record was produced from its baseline."""

    entity_type: str
    entity_id: str
    baseline: str
    baseline_patch: str
    effective_patch: str
    target_patch: str
    applied_overlays: list[str] = Field(default_factory=list)
    changes: list[FieldChange] = Field(default_factory=list)
    unapplied: list[OverlayEntry] = Field(
        default_factory=list, description="Documented changes in the applied range that are not represented or unresolved."
    )

    @property
    def reached_target(self) -> bool:
        return self.effective_patch == self.target_patch

    @property
    def unverified_note(self) -> str | None:
        """Fields not listed in `changes` are carried from the baseline patch."""
        if self.baseline_patch == self.effective_patch:
            return None
        return (
            f"fields without a listed change are carried forward from {self.baseline_patch}; "
            f"the official notes for {', '.join(self.applied_overlays)} list no change to them"
        )
