"""Ability-level champion traits: hand-reviewed records over keyword-derived evidence (M4.2).

Two layers, resolved per ability and per trait family:

* **derived**: keyword matches in two official texts per ability, the Tencent 7.3 Chinese
  tooltip and the official Riot English description (``data/draft/champion_traits.json``,
  built by ``scripts/build_draft_data.py``).
* **reviewed**: ``data/draft/ability_reviews/*.json``. A review covers named trait families
  (its ``scope``). Inside that scope the review replaces the derived traits; every derived trait
  it does not keep must be listed under ``rejects`` with a reason, so disagreements stay visible
  (``AbilityRecord.discrepancies``). Families outside the scope keep their derived traits.

Statuses (``TraitStatus``):

* ``verified``: a presence trait (stun, dash, shield, ...) kept by a review that quotes official
  text stating it; the quote must occur verbatim in the official text (``validate_reviews``).
* ``assumed``: role judgements (engage, peel, disengage, ...) and every reliability qualifier.
  They interpret mechanics; text can support them but not prove them.
* ``derived``: keyword match only.
* ``unknown``: not assessed. "No trait found" by keywords is reported as derived, never as a
  verified absence; only a review of the family can establish an absence.

Champion summaries are computed from these records (``champion_ability_summary``); there is no
second champion-level trait table.
"""

from __future__ import annotations

from collections import Counter
from enum import Enum
from functools import lru_cache
import json
from pathlib import Path
import re
from typing import Literal

from pydantic import BaseModel, Field

from wr_damage_lab.draft.traits import default_draft_data_dir

SLOTS: tuple[str, ...] = ("passive", "q", "w", "e", "r")
ACTIVE_SLOTS: tuple[str, ...] = ("q", "w", "e", "r")

Family = Literal["hard_cc", "soft_cc", "mobility", "defense", "role"]


class TraitStatus(str, Enum):
    VERIFIED = "verified"
    DERIVED = "derived"
    ASSUMED = "assumed"
    UNKNOWN = "unknown"


class TraitSpec(BaseModel):
    family: Family
    label: str
    judgement: bool = False


def _spec(family: Family, label: str, judgement: bool = False) -> TraitSpec:
    return TraitSpec(family=family, label=label, judgement=judgement)


TRAITS: dict[str, TraitSpec] = {
    # hard crowd control: the target loses control of movement or actions
    "stun": _spec("hard_cc", "Stun"), "root": _spec("hard_cc", "Root"),
    "knockup": _spec("hard_cc", "Knock-up"), "knockback": _spec("hard_cc", "Knock-back"),
    "pull": _spec("hard_cc", "Pull (displaces the enemy)"), "suppression": _spec("hard_cc", "Suppression"),
    "charm": _spec("hard_cc", "Charm"), "fear": _spec("hard_cc", "Fear"), "taunt": _spec("hard_cc", "Taunt"),
    "silence": _spec("hard_cc", "Silence"), "sleep": _spec("hard_cc", "Sleep"),
    "polymorph": _spec("hard_cc", "Polymorph"),
    # soft crowd control
    "slow": _spec("soft_cc", "Slow"), "ground": _spec("soft_cc", "Ground"), "blind": _spec("soft_cc", "Blind"),
    # self mobility
    "dash": _spec("mobility", "Dash"), "blink": _spec("mobility", "Blink / teleport"),
    # defensive and utility effects
    "shield": _spec("defense", "Shield"), "heal": _spec("defense", "Heal"),
    "damage_reduction": _spec("defense", "Damage reduction"), "untargetable": _spec("defense", "Untargetable"),
    "invulnerable": _spec("defense", "Invulnerable / stasis"), "cc_immune": _spec("defense", "CC immunity"),
    "cleanse": _spec("defense", "Cleanse"), "stealth": _spec("defense", "Stealth / invisibility"),
    "speed_boost": _spec("defense", "Movement speed boost"),
    # role judgements: how the mechanics are used (always assumed)
    "engage": _spec("role", "Engage", True), "gap_closer": _spec("role", "Gap closer", True),
    "reposition": _spec("role", "Repositioning", True),
    "long_range_initiation": _spec("role", "Long-range initiation", True),
    "area_initiation": _spec("role", "Area initiation", True),
    # disengage: prevents, interrupts, reverses or creates distance from an enemy engagement (it may move
    #            only the enemies, e.g. a knock-back that protects allies).
    # self_escape: directly lets the caster avoid danger, break pursuit or leave a threatening position
    #            (the caster moves where it chooses, or becomes untargetable and relocates). Independent of
    #            disengage: an ability gets each only if it meets that definition on its own (D-024).
    "peel": _spec("role", "Peel", True), "disengage": _spec("role", "Disengage", True),
    "self_escape": _spec("role", "Self-escape", True),
    "ally_protection": _spec("role", "Ally protection", True),
}
HARD_CC: frozenset[str] = frozenset(k for k, v in TRAITS.items() if v.family == "hard_cc")
QUALIFIERS: dict[str, frozenset[str]] = {
    "hard_cc": frozenset({"reliable", "skillshot", "conditional"}),
    "soft_cc": frozenset({"reliable", "skillshot", "conditional"}),
    "mobility": frozenset({"free", "targeted", "conditional"}),
    "defense": frozenset({"self", "ally", "conditional"}),
    "role": frozenset({"reliable", "skillshot", "conditional"}),
}
REVIEW_SCOPES: frozenset[str] = frozenset({"hard_cc", "soft_cc", "mobility", "defense"})


class AbilityTrait(BaseModel):
    trait: str
    family: Family
    status: TraitStatus
    qualifier: str | None = Field(None, description="reliability or target; an assumed grading")
    sources: list[str] = Field(default_factory=list, description="review, zh (Tencent tooltip), en (Riot site)")
    evidence: list[str] = Field(default_factory=list)


class Discrepancy(BaseModel):
    trait: str
    kind: Literal["rejected_derived", "review_only", "language_disagreement"]
    detail: str


REVIEWER_KINDS = ("ai", "human")


class ReviewMeta(BaseModel):
    batch: str
    patch_reviewed: str
    reviewed_on: str
    reviewer: str
    reviewer_kind: str = Field(description="'ai' or 'human' (batch header)")
    human_confirmation: dict[str, str] | None = Field(None, description="entry from ability_review_confirmations.json")

    @property
    def review_status(self) -> str:
        """Human-readable review level: AI-reviewed, human-reviewed or human-corrected."""
        if self.reviewer_kind == "human":
            return "human-reviewed"
        if self.human_confirmation:
            return "human-confirmed" if self.human_confirmation.get("result") == "confirmed" else "human-corrected"
        return "AI-reviewed"
    scope: list[str]
    rationale: str
    evidence: list[str]


class AbilityRecord(BaseModel):
    champion_id: str
    slot: str
    ability_id: str
    name: str
    traits: list[AbilityTrait]
    discrepancies: list[Discrepancy] = Field(default_factory=list)
    review: ReviewMeta | None = None

    def has(self, trait: str) -> bool:
        return any(t.trait == trait for t in self.traits)

    def get(self, trait: str) -> AbilityTrait | None:
        return next((t for t in self.traits if t.trait == trait), None)

    def reviewed(self, family: str) -> bool:
        return self.review is not None and family in self.review.scope

    @property
    def hard_cc(self) -> list[AbilityTrait]:
        return [t for t in self.traits if t.family == "hard_cc"]


# ---- loading ----------------------------------------------------------------------------------


def reviews_dir() -> Path:
    return default_draft_data_dir() / "ability_reviews"


@lru_cache(maxsize=1)
def _derived() -> dict[str, dict[str, object]]:
    raw = json.loads((default_draft_data_dir() / "champion_traits.json").read_text(encoding="utf-8"))
    return raw["champions"]  # type: ignore[no-any-return]


def load_reviews(directory: Path | None = None) -> dict[str, tuple[dict[str, object], dict[str, object]]]:
    """ability id -> (review record, batch header). Duplicate ability ids are an error."""
    out: dict[str, tuple[dict[str, object], dict[str, object]]] = {}
    for f in sorted((directory or reviews_dir()).glob("*.json")):
        batch = json.loads(f.read_text(encoding="utf-8"))
        header = {k: v for k, v in batch.items() if k != "reviews"}
        for aid, rec in batch["reviews"].items():
            if aid in out:
                raise ValueError(f"{aid} is reviewed twice ({f.name})")
            out[aid] = (rec, header)
    return out


@lru_cache(maxsize=1)
def official_texts() -> dict[str, dict[str, str]]:
    """ability id -> {"zh": all ranks + description, "en": site description, "name": English name}."""
    root = default_draft_data_dir().parent
    loc = json.loads((root / "localization" / "en_us.json").read_text(encoding="utf-8"))
    out: dict[str, dict[str, str]] = {}
    for cid, entry in loc["champions"].items():
        spells = json.loads((root / "raw" / "tencent_lrlib" / "7.3" / "hero" / f"{entry['tencent_id']}.js")
                            .read_text(encoding="utf-8"))["spells"]
        for i, slot in enumerate(SLOTS):
            sp = spells[i] if i < len(spells) else {}
            ab = loc["abilities"].get(f"{cid}.{slot}") or {}
            out[f"{cid}.{slot}"] = {
                "zh": " ".join([*(sp.get("detail") or []), sp.get("description") or ""]),
                "en": str(ab.get("en_description") or ""),
                "name": str(ab.get("en_name") or ab.get("zh_name") or slot.upper()),
            }
    return out


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _excerpt_found(excerpt: str, texts: dict[str, str]) -> bool:
    e = _norm(excerpt)
    return bool(e) and (e in _norm(texts["zh"]) or e in _norm(texts["en"]))


def confirmations_path() -> Path:
    return default_draft_data_dir() / "ability_review_confirmations.json"


@lru_cache(maxsize=1)
def load_confirmations(path: Path | None = None) -> dict[str, dict[str, str]]:
    """Human spot-check confirmations, ability id -> entry. Empty until a person checks records."""
    p = path or confirmations_path()
    if not p.exists():
        return {}
    return dict(json.loads(p.read_text(encoding="utf-8")).get("confirmations") or {})


def validate_confirmations(entries: dict[str, dict[str, str]], reviewed: set[str]) -> list[str]:
    problems = []
    for aid, e in entries.items():
        if aid not in reviewed:
            problems.append(f"confirmation {aid}: no AI review to confirm")
        for f in ("reviewer", "checked_on", "method", "result"):
            if not str(e.get(f) or "").strip():
                problems.append(f"confirmation {aid}: missing {f}")
        if "ai " in f"{e.get('reviewer', '')} ".lower() or "claude" in str(e.get("reviewer", "")).lower():
            problems.append(f"confirmation {aid}: the reviewer must be a person, not an AI")
        if e.get("result") not in ("confirmed", "corrected"):
            problems.append(f"confirmation {aid}: result must be 'confirmed' or 'corrected'")
        if e.get("result") == "corrected" and not str(e.get("notes") or "").strip():
            problems.append(f"confirmation {aid}: a correction needs notes")
    return problems


def validate_reviews(directory: Path | None = None) -> list[str]:
    """Every problem in the review files; an empty list means they are consistent."""
    problems: list[str] = []
    try:
        reviews = load_reviews(directory)
    except ValueError as exc:
        return [str(exc)]
    texts = official_texts()
    derived = _derived()
    for aid, (rec, header) in reviews.items():
        if aid not in texts:
            problems.append(f"{aid}: unknown ability id")
            continue
        cid, slot = aid.split(".")
        scope = list(rec.get("scope") or header.get("scope") or [])  # type: ignore[call-overload]
        if not scope or not set(scope) <= REVIEW_SCOPES:
            problems.append(f"{aid}: scope {scope} must be a non-empty subset of {sorted(REVIEW_SCOPES)}")
        for field in ("patch_reviewed", "reviewer", "reviewed_on", "reviewer_kind"):
            if not header.get(field):
                problems.append(f"{aid}: batch header lacks {field}")
        kind = header.get("reviewer_kind")
        if kind and kind not in REVIEWER_KINDS:
            problems.append(f"{aid}: reviewer_kind {kind!r} must be one of {REVIEWER_KINDS}")
        if kind == "human" and "ai " in f"{header.get('reviewer', '')} ".lower():
            problems.append(f"{aid}: a human batch names an AI reviewer")
        if kind == "ai" and "ai" not in str(header.get("reviewer", "")).lower():
            problems.append(f"{aid}: an AI batch must say so in reviewer")
        traits: dict[str, str] = rec.get("traits") or {}  # type: ignore[assignment]
        rejects: dict[str, str] = rec.get("rejects") or {}  # type: ignore[assignment]
        evidence: list[str] = rec.get("evidence") or []  # type: ignore[assignment]
        if not str(rec.get("rationale") or "").strip():
            problems.append(f"{aid}: missing rationale")
        for t, q in traits.items():
            spec = TRAITS.get(t)
            if spec is None:
                problems.append(f"{aid}: unknown trait {t!r}")
                continue
            if q not in QUALIFIERS[spec.family]:
                problems.append(f"{aid}: qualifier {q!r} not allowed for {t} ({sorted(QUALIFIERS[spec.family])})")
            if spec.family != "role" and spec.family not in scope:
                problems.append(f"{aid}: {t} is outside the review scope {scope}")
        if any(not TRAITS[t].judgement for t in traits if t in TRAITS) and not evidence:
            problems.append(f"{aid}: presence traits need at least one official excerpt")
        for e in evidence:
            if not _excerpt_found(e, texts[aid]):
                problems.append(f"{aid}: excerpt not found in the official texts: {e!r}")
        abil = derived[cid]["abilities"][slot]  # type: ignore[index]
        found = set(abil["derived_zh"]) | set(abil["derived_en"])  # type: ignore[index]
        for t in found:
            if TRAITS[t].family in scope and t not in traits and t not in rejects:
                problems.append(f"{aid}: derived {t} is in scope but neither kept nor rejected")
        for t, why in rejects.items():
            if t not in found:
                problems.append(f"{aid}: rejects {t}, which no keyword derived")
            if t in traits:
                problems.append(f"{aid}: {t} is both kept and rejected")
            if not str(why).strip():
                problems.append(f"{aid}: reject of {t} needs a reason")
    if directory is None:
        problems.extend(validate_confirmations(load_confirmations(), set(reviews)))
    return problems


# ---- resolution -------------------------------------------------------------------------------


def _resolve(aid: str, derived_abil: dict[str, object], review: tuple[dict[str, object], dict[str, object]] | None,
             name: str) -> AbilityRecord:
    cid, slot = aid.split(".")
    zh: dict[str, str] = derived_abil["derived_zh"]  # type: ignore[assignment]
    en: dict[str, str] = derived_abil["derived_en"]  # type: ignore[assignment]
    scope: list[str] = []
    traits: list[AbilityTrait] = []
    disc: list[Discrepancy] = []
    meta = None
    if review is not None:
        rec, header = review
        scope = list(rec.get("scope") or header["scope"])  # type: ignore[call-overload]
        meta = ReviewMeta(batch=str(header["batch"]), patch_reviewed=str(header["patch_reviewed"]),
                          reviewed_on=str(header["reviewed_on"]), reviewer=str(header["reviewer"]),
                          reviewer_kind=str(header.get("reviewer_kind") or "ai"),
                          human_confirmation=load_confirmations().get(aid), scope=scope,
                          rationale=str(rec.get("rationale") or ""), evidence=list(rec.get("evidence") or []))  # type: ignore[call-overload]
        for t, q in (rec.get("traits") or {}).items():  # type: ignore[union-attr]
            spec = TRAITS[t]
            srcs = ["review", *(["zh"] if t in zh else []), *(["en"] if t in en else [])]
            traits.append(AbilityTrait(trait=t, family=spec.family,
                                       status=TraitStatus.ASSUMED if spec.judgement else TraitStatus.VERIFIED,
                                       qualifier=q, sources=srcs, evidence=meta.evidence))
            if not spec.judgement and t not in zh and t not in en:
                disc.append(Discrepancy(trait=t, kind="review_only", detail="Keyword rules missed it; added by review."))
        for t, why in (rec.get("rejects") or {}).items():  # type: ignore[union-attr]
            langs = "+".join(x for x, d in (("zh", zh), ("en", en)) if t in d)
            disc.append(Discrepancy(trait=t, kind="rejected_derived", detail=f"Derived from {langs}; rejected: {why}"))
    for t in sorted(set(zh) | set(en)):
        spec = TRAITS[t]
        if spec.family in scope:
            continue
        srcs = [x for x, d in (("zh", zh), ("en", en)) if t in d]
        words = [f"{x}: {d[t]}" for x, d in (("zh", zh), ("en", en)) if t in d]
        traits.append(AbilityTrait(trait=t, family=spec.family, status=TraitStatus.DERIVED, sources=srcs, evidence=words))
        if len(srcs) == 1 and spec.family in ("hard_cc", "mobility"):
            other = "en" if srcs[0] == "zh" else "zh"
            disc.append(Discrepancy(trait=t, kind="language_disagreement",
                                    detail=f"Matched in {srcs[0]} only; the {other} text has no keyword for it."))
    # derived engage (v1 rule) for abilities whose CC and mobility are both unreviewed
    if "hard_cc" not in scope and "mobility" not in scope:
        hard = [t for t in traits if t.family == "hard_cc"]
        mob = [t for t in traits if t.family == "mobility"]
        if hard and mob:
            traits.append(AbilityTrait(trait="engage", family="role", status=TraitStatus.DERIVED,
                                       sources=sorted({s for t in hard + mob for s in t.sources}),
                                       evidence=["rule: hard CC and self-mobility keywords on one ability"]))
    traits.sort(key=lambda t: (list(TRAITS).index(t.trait), t.trait))
    return AbilityRecord(champion_id=cid, slot=slot, ability_id=aid, name=name, traits=traits, discrepancies=disc,
                         review=meta)


@lru_cache(maxsize=1)
def load_ability_records() -> dict[str, dict[str, AbilityRecord]]:
    """champion id -> slot -> resolved record, for all champions and slots (passive, Q, W, E, R)."""
    reviews = load_reviews()
    texts = official_texts()
    out: dict[str, dict[str, AbilityRecord]] = {}
    for cid, champ in sorted(_derived().items()):
        out[cid] = {}
        for slot in SLOTS:
            aid = f"{cid}.{slot}"
            out[cid][slot] = _resolve(aid, champ["abilities"][slot], reviews.get(aid), texts[aid]["name"])  # type: ignore[index]
    return out


# ---- champion summaries -----------------------------------------------------------------------

# Reliability weight for counting crowd control and engage tools (assumed grading, D-019).
RELIABILITY_WEIGHT: dict[str | None, float] = {"reliable": 1.0, "targeted": 1.0, "free": 1.0, "skillshot": 0.75,
                                               "conditional": 0.5, None: 0.75}


class ChampionAbilitySummary(BaseModel):
    """Champion-level view computed from the ability records (no separate table)."""

    champion_id: str
    hard_cc_abilities: int
    hard_cc_weighted: float
    hard_cc_types: dict[str, list[str]]
    hard_cc_status: TraitStatus
    engage_tools: int
    engage_weighted: float
    engage_status: TraitStatus
    peel_tools: float
    disengage_tools: float
    self_escape_tools: float = Field(description="reliability-weighted reviewed self-escape abilities")
    kill_threat: float = Field(description="sum over abilities of kill_threat_credit (each ability counted once)")
    mobility_abilities: int
    gap_closers: int
    has_shield: bool
    has_heal: bool
    defensive_tools: int
    reviewed_slots: dict[str, list[str]] = Field(description="family -> slots reviewed for it")
    discrepancies: int


def kill_threat_credit(record: AbilityRecord) -> tuple[float, str | None]:
    """One ability's kill-enabling credit, counted once (D-024).

    The best of: its hard CC (reliability weight), its engage role (reliability weight) and half of its
    gap-closer weight (reaching a target without locking it down). An ability that is CC, engage and gap
    closer at once is one kill-enabling tool, so the credits are not summed; separate abilities add up.
    Conditional activation is already in the weights (conditional 0.5).
    """
    w = RELIABILITY_WEIGHT
    options = [
        (max((w.get(t.qualifier, 0.75) for t in record.hard_cc), default=0.0), "hard_cc"),
        (max((w.get(t.qualifier, 0.75) for t in record.traits if t.trait == "engage"), default=0.0), "engage"),
        (0.5 * max((w.get(t.qualifier, 0.75) for t in record.traits if t.trait == "gap_closer"), default=0.0), "gap_closer"),
    ]
    best, why = max(options, key=lambda o: o[0])
    return (best, why) if best > 0 else (0.0, None)


def self_escape_credit(record: AbilityRecord) -> tuple[float, str | None]:
    """One ability's self-escape credit (D-024): its reviewed self_escape reliability weight, else 0.

    Never inferred from disengage, from a dash or blink alone (an engage dash toward the enemy is not an
    escape) or from a keyword-derived untargetable/stealth effect: each of the 149 mobility and 31
    untargetable/invulnerable/stealth abilities was reviewed against the definition instead."""
    t = record.get("self_escape")
    if t is not None:
        return RELIABILITY_WEIGHT.get(t.qualifier, 0.75), "self_escape"
    return 0.0, None


def _best(statuses: list[TraitStatus]) -> TraitStatus:
    for s in (TraitStatus.VERIFIED, TraitStatus.ASSUMED, TraitStatus.DERIVED):
        if s in statuses:
            return s
    return TraitStatus.UNKNOWN


def _absence_status(records: dict[str, AbilityRecord], family: str) -> TraitStatus:
    """Status of 'none found': verified only if every slot was reviewed for the family."""
    return TraitStatus.VERIFIED if all(r.reviewed(family) for r in records.values()) else TraitStatus.DERIVED


def champion_ability_summary(records: dict[str, AbilityRecord]) -> ChampionAbilitySummary:
    cid = next(iter(records.values())).champion_id
    cc_abilities = {s: r for s, r in records.items() if r.hard_cc}
    weighted = sum(max(RELIABILITY_WEIGHT.get(t.qualifier, 0.75) for t in r.hard_cc) for r in cc_abilities.values())
    engage = {s: r.get("engage") for s, r in records.items() if r.has("engage")}
    eng_w = sum(RELIABILITY_WEIGHT.get(t.qualifier, 0.75) for t in engage.values() if t)

    def role(trait: str) -> float:
        return sum(RELIABILITY_WEIGHT.get(t.qualifier, 0.75) for r in records.values() if (t := r.get(trait)))

    reviewed: dict[str, list[str]] = {}
    for fam in sorted(REVIEW_SCOPES):
        reviewed[fam] = [s for s, r in records.items() if r.reviewed(fam)]
    cc_status = (_best([t.status for r in cc_abilities.values() for t in r.hard_cc]) if cc_abilities
                 else _absence_status(records, "hard_cc"))
    eng_status = _best([t.status for t in engage.values() if t]) if engage else _absence_status(records, "hard_cc")
    defensive = {"shield", "heal", "damage_reduction", "untargetable", "invulnerable", "cc_immune", "cleanse"}
    return ChampionAbilitySummary(
        champion_id=cid,
        hard_cc_abilities=len(cc_abilities),
        hard_cc_weighted=round(weighted, 3),
        hard_cc_types={s: sorted(t.trait for t in r.hard_cc) for s, r in cc_abilities.items()},
        hard_cc_status=cc_status,
        engage_tools=len(engage),
        engage_weighted=round(eng_w, 3),
        engage_status=eng_status,
        peel_tools=round(role("peel"), 3),
        disengage_tools=round(role("disengage"), 3),
        self_escape_tools=round(role("self_escape"), 3),
        kill_threat=round(sum(kill_threat_credit(r)[0] for r in records.values()), 3),
        mobility_abilities=sum(any(t.family == "mobility" for t in r.traits) for r in records.values()),
        gap_closers=sum(r.has("gap_closer") for r in records.values()),
        has_shield=any(r.has("shield") for r in records.values()),
        has_heal=any(r.has("heal") for r in records.values()),
        defensive_tools=sum(any(t.trait in defensive for t in r.traits) for r in records.values()),
        reviewed_slots=reviewed,
        discrepancies=sum(len(r.discrepancies) for r in records.values()),
    )


def status_counts(records: dict[str, dict[str, AbilityRecord]]) -> Counter[str]:
    return Counter(t.status.value for champ in records.values() for r in champ.values() for t in r.traits)
