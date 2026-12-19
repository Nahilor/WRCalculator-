"""Structured champion classification data (``data/profiles/champion_classifications.json``).

This module only loads and validates data. It must not import ``wr_damage_lab.champions``:
the champion classifiers read from here, and the profile service builds on both.

Every manual assignment carries its own status, rationale and (where one exists) source,
so a reader can tell a checked fact from an inherited assumption:

* ``verified``: checked by a person against the game or an official source; who and when is
  stated in ``source``.
* ``assumed``: a manual judgement (e.g. "heavy" healing, a playstyle label). It may cite
  supporting evidence, but the judgement itself has not been verified.
* ``derived``: computed from kit data by a documented rule (never stored per champion here;
  the profile service computes it).
* ``unknown``: not assessed. For flag classifications, consumers treat it as ``False`` (the
  pre-M3 behaviour), but it does not mean "verified absent".
"""

from __future__ import annotations

import json
from enum import Enum
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field, model_validator


def default_profile_data_path() -> Path:
    return Path(__file__).resolve().parents[3] / "data" / "profiles" / "champion_classifications.json"


class ClassificationStatus(str, Enum):
    VERIFIED = "verified"
    ASSUMED = "assumed"
    DERIVED = "derived"
    UNKNOWN = "unknown"


class ClassificationKind(str, Enum):
    FLAG = "flag"  # bool
    ENUM = "enum"  # one of ``allowed_values``
    LABEL = "label"  # free display text


class ClassificationAssignment(BaseModel):
    """One manually assigned value for one champion."""

    value: bool | str
    status: ClassificationStatus
    rationale: str = Field(min_length=1)
    source: str | None = None
    evidence: list[str] = Field(default_factory=list)
    last_reviewed_patch: str

    @model_validator(mode="after")
    def _manual_statuses_only(self) -> ClassificationAssignment:
        if self.status in (ClassificationStatus.DERIVED, ClassificationStatus.UNKNOWN):
            raise ValueError("stored assignments are manual: use 'assumed' or 'verified'")
        if self.status == ClassificationStatus.VERIFIED and not self.source:
            raise ValueError("a 'verified' assignment must name its source (who checked what, when)")
        return self


class ClassificationSpec(BaseModel):
    """A named classification, its meaning, its consumers and its manual assignments."""

    kind: ClassificationKind
    description: str
    consumers: list[str] = Field(default_factory=list)
    allowed_values: list[str] = Field(default_factory=list)
    unassigned: str = Field(description="What a champion without an assignment gets, and its status.")
    group_rationales: dict[str, str] = Field(default_factory=dict)
    assignments: dict[str, ClassificationAssignment] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _values_match_kind(self) -> ClassificationSpec:
        for cid, a in self.assignments.items():
            if self.kind == ClassificationKind.FLAG and not isinstance(a.value, bool):
                raise ValueError(f"{cid}: flag classification needs a bool value")
            if self.kind == ClassificationKind.ENUM and a.value not in self.allowed_values:
                raise ValueError(f"{cid}: {a.value!r} not in {self.allowed_values}")
            if self.kind == ClassificationKind.LABEL and not isinstance(a.value, str):
                raise ValueError(f"{cid}: label classification needs a string value")
        return self


class ChampionClassificationData(BaseModel):
    schema_version: int = 1
    patch_version: str
    notes: list[str] = Field(default_factory=list)
    classifications: dict[str, ClassificationSpec]

    def spec(self, name: str) -> ClassificationSpec:
        try:
            return self.classifications[name]
        except KeyError as exc:
            raise KeyError(f"unknown classification {name!r}") from exc

    def assignment(self, name: str, champion_id: str) -> ClassificationAssignment | None:
        return self.spec(name).assignments.get(champion_id)

    def flag(self, name: str, champion_id: str) -> bool:
        """True only for an explicit ``True`` assignment (unassigned = unknown -> False)."""
        a = self.assignment(name, champion_id)
        return bool(a is not None and a.value is True)

    def value(self, name: str, champion_id: str) -> bool | str | None:
        a = self.assignment(name, champion_id)
        return None if a is None else a.value

    def members(self, name: str) -> frozenset[str]:
        return frozenset(cid for cid, a in self.spec(name).assignments.items() if a.value is True)


def load_classification_data(path: Path | None = None) -> ChampionClassificationData:
    p = path or default_profile_data_path()
    return ChampionClassificationData.model_validate(json.loads(p.read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def default_classification_data() -> ChampionClassificationData:
    """The committed classification data (cached; call ``.cache_clear()`` after editing the file)."""
    return load_classification_data()
