"""Per-champion draft traits with evidence status.

Sources:
* ``data/draft/champion_traits.json`` (built by ``scripts/build_draft_data.py`` from the raw
  Tencent snapshot): official positions and 1-3 design ratings; keyword-derived ability control.
* The Champion Profile Service over effective (patch-overlaid) kits: damage split (derived) and
  combat style (assumed classification).
"""

from __future__ import annotations

from enum import Enum
from functools import lru_cache
import json
from pathlib import Path

from pydantic import BaseModel

POSITIONS: tuple[str, ...] = ("baron", "jungle", "mid", "dragon", "support")


class Evidence(str, Enum):
    OFFICIAL = "official"  # copied from an official source
    DERIVED = "derived"  # computed from official data by a documented rule
    ASSUMED = "assumed"  # project judgement (classification or heuristic weight)
    UNKNOWN = "unknown"


def default_draft_data_dir() -> Path:
    return Path(__file__).resolve().parents[3] / "data" / "draft"


class ChampionDraftTraits(BaseModel):
    champion_id: str
    display_name: str
    positions: list[str]
    damage_rating: int
    durability_rating: int
    utility_rating: int
    hard_cc_abilities: int
    slow_abilities: int
    engage_tools: int
    hard_cc_evidence: dict[str, list[str]]
    hard_cc_types: dict[str, list[str]] = {}
    magical_share: float
    physical_share: float
    combat_style: str
    combat_style_status: str

    def plays(self, position: str) -> bool:
        return position in self.positions


@lru_cache(maxsize=1)
def load_draft_traits() -> dict[str, ChampionDraftTraits]:
    """Traits for every champion, from effective 7.3h kits and the committed trait data."""
    from wr_damage_lab.data_loader import load_all_kits, load_game_database
    from wr_damage_lab.localization import champion_display_name
    from wr_damage_lab.profiles import default_profile_service

    raw = json.loads((default_draft_data_dir() / "champion_traits.json").read_text(encoding="utf-8"))["champions"]
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    svc = default_profile_service()
    out: dict[str, ChampionDraftTraits] = {}
    for cid, t in raw.items():
        prof = svc.profile(kits[cid], patch_version=db.metadata.patch_version)
        abilities = t["abilities"]
        out[cid] = ChampionDraftTraits(
            champion_id=cid,
            display_name=champion_display_name(cid, db.champions[cid].name if cid in db.champions else cid),
            positions=t["positions"],
            damage_rating=t["ratings"]["damage"],
            durability_rating=t["ratings"]["durability"],
            utility_rating=t["ratings"]["utility"],
            hard_cc_abilities=sum(bool(a["hard_cc"]) for a in abilities.values()),
            slow_abilities=sum(bool(a["slow"]) for a in abilities.values()),
            engage_tools=sum(bool(a["hard_cc"]) and a["mobility"] for a in abilities.values()),
            hard_cc_evidence={s: a["evidence"] for s, a in abilities.items() if a["hard_cc"]},
            hard_cc_types={s: a["hard_cc"] for s, a in abilities.items() if a["hard_cc"]},
            magical_share=prof.magical_share,
            physical_share=prof.physical_share,
            combat_style=str(prof.combat_style.value),
            combat_style_status=prof.combat_style.status.value,
        )
    return out


class DraftDataProvenance(BaseModel):
    """Where the draft traits came from (header of ``data/draft/champion_traits.json``)."""

    source: str
    source_patch: str
    statuses: dict[str, str]
    effective_combat_patch: str
    champions: int


@lru_cache(maxsize=1)
def draft_data_provenance() -> DraftDataProvenance:
    from wr_damage_lab.data_loader import load_game_database

    raw = json.loads((default_draft_data_dir() / "champion_traits.json").read_text(encoding="utf-8"))
    return DraftDataProvenance(
        source=raw["source"], source_patch=raw["source_patch"], statuses=raw["statuses"],
        effective_combat_patch=load_game_database().metadata.patch_version, champions=len(raw["champions"]),
    )
