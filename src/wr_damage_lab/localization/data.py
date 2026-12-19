"""English localization layer for Wild Rift game data (``data/localization/en_us.json``).

The file is generated offline by ``scripts/build_localization.py`` from immutable raw
snapshots, so it can be rebuilt (and is test-checked) byte for byte. It never changes game
mechanics: kits, items and runes keep their stable ids and their own data. This layer only
answers "what is this called / how is it described in English, and how sure are we?".

Status of an entry (``LocStatus``):

* ``official``: English text from an official Riot Wild Rift source (wildrift.leagueoflegends.com).
* ``matched_unverified``: English text from the project's own hand-entered records, linked to
  an official Tencent id by a documented matching rule. Neither the link nor the English
  wording has been checked against the game.
* ``unverified``: English text from hand-entered records with no link to an official record.
* ``missing``: no English text could be sourced. The original Chinese is preserved and shown.

Display helpers return the English name when one exists, otherwise the original Chinese,
otherwise the caller's fallback. They never invent or machine-translate text.

This module must not import game-mechanics packages (champions, simulator, optimizer).
"""

from __future__ import annotations

from enum import Enum
from functools import lru_cache
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

EntryKind = Literal["champion", "ability", "item", "rune"]
ABILITY_SLOTS: tuple[str, ...] = ("passive", "q", "w", "e", "r")


def default_localization_path(locale: str = "en_us") -> Path:
    return Path(__file__).resolve().parents[3] / "data" / "localization" / f"{locale}.json"


class LocStatus(str, Enum):
    OFFICIAL = "official"
    MATCHED_UNVERIFIED = "matched_unverified"
    UNVERIFIED = "unverified"
    MISSING = "missing"


class LocalizedEntry(BaseModel):
    """English text for one game object, keyed by a stable internal identifier."""

    id: str
    kind: EntryKind
    internal_id: str | None = Field(None, description="Id used by game data (champion/item/rune id; ability = champion.slot).")
    tencent_id: str | None = None
    zh_name: str | None = None
    zh_title: str | None = None
    zh_description: str | None = None
    en_name: str | None = None
    en_title: str | None = None
    en_description: str | None = None
    en_description_outdated: bool = Field(
        False, description="Reviewed: the official English description no longer matches the game (kept, not displayed)."
    )
    status: LocStatus
    source: str
    source_version: str
    evidence: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistent(self) -> LocalizedEntry:
        if self.status == LocStatus.MISSING:
            if self.en_name:
                raise ValueError(f"{self.id}: a missing translation must not carry an English name")
            if not (self.zh_name or self.zh_description):
                raise ValueError(f"{self.id}: a missing translation must preserve the original Chinese")
        elif not self.en_name:
            raise ValueError(f"{self.id}: status {self.status.value} needs an English name")
        if self.status == LocStatus.MATCHED_UNVERIFIED and not (self.tencent_id and self.internal_id and self.evidence):
            raise ValueError(f"{self.id}: a match needs the Tencent id, the internal id and its evidence")
        if self.en_description_outdated and not (self.en_description and len(self.evidence) >= 2):
            raise ValueError(f"{self.id}: an outdated-description flag needs the description and reviewed evidence")
        if self.kind == "ability" and (self.internal_id or "").split(".")[-1] not in ABILITY_SLOTS:
            raise ValueError(f"{self.id}: ability internal_id must be '<champion>.<slot>'")
        return self

    def display_name(self) -> str | None:
        return self.en_name or self.zh_name


class LocalizationSource(BaseModel):
    description: str
    authority: Literal["official", "official_zh", "project_unverified", "pc_reference"]
    snapshot: str | None = None
    version: str


class LocalizationData(BaseModel):
    schema_version: int = 1
    locale: str
    patch_version: str
    sources: dict[str, LocalizationSource]
    champions: dict[str, LocalizedEntry]
    abilities: dict[str, LocalizedEntry]
    items: dict[str, LocalizedEntry]
    runes: dict[str, LocalizedEntry]

    @model_validator(mode="after")
    def _ids_match_keys(self) -> LocalizationData:
        for group, kind in (("champions", "champion"), ("abilities", "ability"), ("items", "item"), ("runes", "rune")):
            internal: set[str] = set()
            tencent: set[str] = set()
            for key, entry in getattr(self, group).items():
                if entry.id != key or entry.kind != kind:
                    raise ValueError(f"{group}.{key}: id/kind mismatch")
                if entry.internal_id:
                    if entry.internal_id in internal:
                        raise ValueError(f"{group}: internal id {entry.internal_id} mapped twice")
                    internal.add(entry.internal_id)
                if entry.tencent_id:
                    if entry.tencent_id in tencent:
                        raise ValueError(f"{group}: Tencent id {entry.tencent_id} mapped twice")
                    tencent.add(entry.tencent_id)
        return self

    # ---- lookups by stable internal id ---------------------------------------------------
    def _by_internal(self, group: str) -> dict[str, LocalizedEntry]:
        cache = self.__dict__.setdefault("_internal_index", {})
        if group not in cache:
            cache[group] = {e.internal_id: e for e in getattr(self, group).values() if e.internal_id}
        return cache[group]

    def champion(self, champion_id: str) -> LocalizedEntry | None:
        return self._by_internal("champions").get(champion_id)

    def ability(self, champion_id: str, slot: str) -> LocalizedEntry | None:
        return self._by_internal("abilities").get(f"{champion_id}.{slot}")

    def item(self, item_id: str) -> LocalizedEntry | None:
        return self._by_internal("items").get(item_id)

    def rune(self, rune_id: str) -> LocalizedEntry | None:
        return self._by_internal("runes").get(rune_id)


def load_localization(path: Path | None = None) -> LocalizationData:
    p = path or default_localization_path()
    return LocalizationData.model_validate(json.loads(p.read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def default_localization() -> LocalizationData | None:
    """Committed English localization, or None if the file is absent (callers then fall back)."""
    p = default_localization_path()
    return load_localization(p) if p.exists() else None


# ---- display helpers (never fabricate: English > original Chinese > caller fallback) -------


def _display(entry: LocalizedEntry | None, fallback: str) -> str:
    if entry is None:
        return fallback
    return entry.display_name() or fallback


def champion_display_name(champion_id: str, fallback: str) -> str:
    loc = default_localization()
    return _display(loc.champion(champion_id) if loc else None, fallback)


def champion_display_title(champion_id: str, fallback: str) -> str:
    loc = default_localization()
    entry = loc.champion(champion_id) if loc else None
    if entry is None:
        return fallback
    return entry.en_title or entry.zh_title or fallback


def ability_display_name(champion_id: str, slot: str, fallback: str) -> str:
    loc = default_localization()
    return _display(loc.ability(champion_id, slot) if loc else None, fallback)


def ability_display_description(champion_id: str, slot: str) -> str | None:
    """Official English description (no numbers) or None. The Chinese tooltip stays in the kit.

    Descriptions reviewed as outdated (``en_description_outdated``) are not shown.
    """
    loc = default_localization()
    entry = loc.ability(champion_id, slot) if loc else None
    if entry is None or entry.en_description_outdated:
        return None
    return entry.en_description


def item_display_name(item_id: str, fallback: str) -> str:
    loc = default_localization()
    return _display(loc.item(item_id) if loc else None, fallback)


def rune_display_name(rune_id: str, fallback: str) -> str:
    loc = default_localization()
    return _display(loc.rune(rune_id) if loc else None, fallback)
