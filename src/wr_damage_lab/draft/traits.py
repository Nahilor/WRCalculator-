"""Per-champion draft traits with evidence status.

Sources:
* ``data/draft/champion_traits.json`` (built by ``scripts/build_draft_data.py`` from the raw
  Tencent snapshot): official positions and 1-3 design ratings.
* Ability-level records (``wr_damage_lab.draft.abilities``): reviewed crowd control, mobility and
  role judgements over keyword-derived evidence. Every count below is computed from them.
* The Champion Profile Service over effective (patch-overlaid) kits: damage split (derived) and
  combat style (assumed classification).
* Melee/ranged category from the game database (``range_type``). It comes from Riot Data Dragon
  (PC) attack range in the importer, so it is labelled assumed; no numeric range is used.
"""

from __future__ import annotations

from enum import Enum
from functools import lru_cache
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

POSITIONS: tuple[str, ...] = ("baron", "jungle", "mid", "dragon", "support")


class Evidence(str, Enum):
    OFFICIAL = "official"  # copied from an official source
    VERIFIED = "verified"  # reviewed against quoted official text (data/draft/ability_reviews)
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
    hard_cc_evidence: dict[str, list[str]] = Field(description="slot -> official excerpts (reviewed) or matched keywords (derived)")
    hard_cc_types: dict[str, list[str]] = {}
    hard_cc_detail: dict[str, list[str]] = Field(default_factory=dict, description="slot -> 'trait (qualifier)'")
    hard_cc_weighted: float = 0.0
    hard_cc_status: str = "derived"
    engage_weighted: float = 0.0
    engage_status: str = "derived"
    peel_tools: float = 0.0
    disengage_tools: float = 0.0
    gap_closers: int = 0
    mobility_abilities: int = 0
    has_shield: bool = False
    has_heal: bool = False
    cc_reviewed_slots: int = 0
    reliable_hard_cc: int = Field(0, description="abilities with reliable (point-click / unavoidable) hard CC (assumed grade)")
    skillshot_hard_cc: int = Field(0, description="abilities whose hard CC is a skillshot (assumed grade)")
    escape_tools: float = Field(0.0, description="reliability-weighted reviewed self-escape abilities (assumed role; D-024)")
    kill_threat: float = Field(0.0, description="kill-enabling credit, each ability counted once (D-024)")
    heavy_healing: bool | None = Field(None, description="Profile Service flag; None = unknown (never counted)")
    heavy_shielding: bool | None = Field(None, description="Profile Service flag; None = unknown (never counted)")
    range_type: str = "unknown"
    magical_share: float
    physical_share: float
    combat_style: str
    combat_style_status: str

    def plays(self, position: str) -> bool:
        return position in self.positions


def _flag(svc: Any, cid: str, name: str) -> bool | None:
    """Explicit classification value, or None when the Profile Service marks it unknown."""
    pv = svc.classification(cid, name)
    return None if pv.status.value == "unknown" else bool(pv.value)


@lru_cache(maxsize=1)
def load_draft_traits() -> dict[str, ChampionDraftTraits]:
    """Traits for every champion, from effective 7.3h kits and the committed trait data."""
    from wr_damage_lab.data_loader import load_all_kits, load_game_database
    from wr_damage_lab.localization import champion_display_name
    from wr_damage_lab.profiles import default_profile_service

    from wr_damage_lab.draft.abilities import champion_ability_summary, load_ability_records

    raw = json.loads((default_draft_data_dir() / "champion_traits.json").read_text(encoding="utf-8"))["champions"]
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    svc = default_profile_service()
    records = load_ability_records()
    out: dict[str, ChampionDraftTraits] = {}
    for cid, t in raw.items():
        prof = svc.profile(kits[cid], patch_version=db.metadata.patch_version)
        recs = records[cid]
        summ = champion_ability_summary(recs)
        cc = {s: r for s, r in recs.items() if r.hard_cc}
        out[cid] = ChampionDraftTraits(
            champion_id=cid,
            display_name=champion_display_name(cid, db.champions[cid].name if cid in db.champions else cid),
            positions=t["positions"],
            damage_rating=t["ratings"]["damage"],
            durability_rating=t["ratings"]["durability"],
            utility_rating=t["ratings"]["utility"],
            hard_cc_abilities=summ.hard_cc_abilities,
            slow_abilities=sum(r.has("slow") for r in recs.values()),
            engage_tools=summ.engage_tools,
            hard_cc_evidence={s: (r.review.evidence if r.reviewed("hard_cc") and r.review else
                                  sorted({e for x in r.hard_cc for e in x.evidence})) for s, r in cc.items()},
            hard_cc_types={s: sorted(x.trait for x in r.hard_cc) for s, r in cc.items()},
            hard_cc_detail={s: [f"{x.trait} ({x.qualifier or x.status.value})" for x in r.hard_cc] for s, r in cc.items()},
            hard_cc_weighted=summ.hard_cc_weighted,
            hard_cc_status=summ.hard_cc_status.value,
            engage_weighted=summ.engage_weighted,
            engage_status=summ.engage_status.value,
            peel_tools=summ.peel_tools,
            disengage_tools=summ.disengage_tools,
            gap_closers=summ.gap_closers,
            mobility_abilities=summ.mobility_abilities,
            has_shield=summ.has_shield,
            has_heal=summ.has_heal,
            cc_reviewed_slots=len(summ.reviewed_slots["hard_cc"]),
            reliable_hard_cc=sum(any(x.qualifier == "reliable" for x in r.hard_cc) for r in recs.values()),
            skillshot_hard_cc=sum(bool(r.hard_cc) and all(x.qualifier == "skillshot" for x in r.hard_cc)
                                  for r in recs.values()),
            escape_tools=summ.self_escape_tools,
            kill_threat=summ.kill_threat,
            heavy_healing=_flag(svc, cid, "heavy_healing"),
            heavy_shielding=_flag(svc, cid, "heavy_shielding"),
            range_type=str(db.champions[cid].range_type.value) if cid in db.champions else "unknown",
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
