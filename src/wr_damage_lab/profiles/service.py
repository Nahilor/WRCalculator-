"""Champion Profile Service: one place to ask "what kind of champion is this?".

Consumers
---------
* Build optimizer: AP preference, combat style and crit-conversion flag
  (``optimizer.yone_optimizer``, ``optimizer.leaderboard``, ``optimizer.champion_context``).
* Draft & matchup analysis: enemy damage split, archetype, CC, healing/shielding threats
  (``optimizer.team_comp``). The M4 draft engine is meant to use the same ``ChampionProfile``.

What a profile contains
-----------------------
Every characteristic says where it came from (``ClassificationStatus``):

* manual classifications from ``data/profiles/champion_classifications.json``
  (``assumed`` or ``verified``, with rationale, source and evidence);
* values *derived* from kit data by a documented rule (damage profile, damage split, CC,
  archetype from the official API role, combat style when no manual assignment exists);
* ``unknown`` where nothing was assessed. Flag consumers treat unknown as ``False``,
  which is the pre-M3 behaviour; the status keeps it distinguishable from a checked "no".

Champion-specific *mechanics* (damage formulas, stacking, in-combat conversions) are not part of
a profile: they stay in ``champions/mechanic_plugins.py`` and the kit data. A profile only notes
whether such a plugin exists.

A champion that appears in a new patch gets a complete profile with no code change: all
derived values come from its kit, and every manual classification defaults to ``unknown``
(combat style falls back to the archetype rule).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from functools import lru_cache

from pydantic import BaseModel, Field

from wr_damage_lab.champions import (
    CombatStyle,
    KitDamageProfile,
    classify_combat_style,
    classify_kit_damage_profile,
    is_hwei_kit,
    is_yone_kit,
)
from wr_damage_lab.champions.combat_style import derived_combat_style
from wr_damage_lab.champions.damage_profile import AnyChampionKit
from wr_damage_lab.engine import DamageType
from wr_damage_lab.localization import default_localization
from wr_damage_lab.profiles.data import (
    ChampionClassificationData,
    ClassificationKind,
    ClassificationStatus,
    default_classification_data,
)

# Dedicated (hand-built) kits are not described by generic components; these splits were
# fixed in code before M3 and are kept unchanged (status: assumed).
_DEDICATED_DAMAGE_SPLIT: dict[str, tuple[float, float]] = {"yone": (0.65, 0.35), "hwei": (0.05, 0.95)}

# Healing / shielding words in the (Chinese) kit descriptions, for the derived "kit mentions" facts.
_HEAL_WORDS = ("治疗", "回复", "生命偷取", "吸血")
_SHIELD_WORDS = ("护盾",)


class ProfileValue(BaseModel):
    """A characteristic with its provenance."""

    value: bool | str | float | None
    status: ClassificationStatus
    rationale: str = ""
    source: str | None = None
    evidence: list[str] = Field(default_factory=list)


class ChampionProfile(BaseModel):
    """Everything consumers need to know about a champion's identity, with provenance."""

    champion_id: str
    patch_version: str
    display_name: str | None = Field(None, description="English display name from the localization layer (None if absent).")
    display_title: str | None = None
    archetype: ProfileValue
    combat_style: ProfileValue
    damage: KitDamageProfile
    physical_share: float
    magical_share: float
    has_cc: ProfileValue
    classifications: dict[str, ProfileValue] = Field(default_factory=dict)
    kit_mentions_healing: ProfileValue
    kit_mentions_shielding: ProfileValue
    has_mechanic_plugin: bool = False

    @property
    def style(self) -> CombatStyle:
        return CombatStyle(str(self.combat_style.value))

    @property
    def prefers_ap(self) -> bool:
        return self.damage.prefers_ap

    def flag(self, name: str) -> bool:
        """True only for an explicit manual ``True`` (unknown -> False)."""
        pv = self.classifications.get(name)
        return bool(pv is not None and pv.value is True)


def kit_damage_split(kit: AnyChampionKit, *, classifications: ChampionClassificationData | None = None) -> tuple[float, float]:
    """Estimate (physical_share, magical_share) a champion deals, from its kit (derived).

    Moved unchanged from ``optimizer.team_comp._kit_damage_split`` in M3.
    """
    if is_yone_kit(kit):
        return _DEDICATED_DAMAGE_SPLIT["yone"]
    if is_hwei_kit(kit):
        return _DEDICATED_DAMAGE_SPLIT["hwei"]

    phys_weight = 0.0
    mag_weight = 0.0
    for ab in (kit.passive, kit.q, kit.w, kit.e, kit.r):
        for comp in ab.components:
            w = max(1.0, comp.ap_ratio * 2.0 + (comp.total_ad_ratio + comp.bonus_ad_ratio) * 2.0)
            if comp.damage_type == DamageType.PHYSICAL:
                phys_weight += w
            elif comp.damage_type == DamageType.MAGICAL:
                mag_weight += w

    style = classify_combat_style(kit, classifications=classifications)
    prefers_ap = classify_kit_damage_profile(kit, classifications=classifications).prefers_ap
    if style == CombatStyle.AUTO_DPS_CARRY:
        if prefers_ap:
            mag_weight += 1.5
            phys_weight += 0.5
        else:
            phys_weight += 2.0
    elif prefers_ap and phys_weight == 0.0 and mag_weight == 0.0:
        mag_weight += 1.0

    total = phys_weight + mag_weight
    if total <= 0.0:
        return (0.15, 0.85) if kit.archetype in ("mage", "support") else (0.85, 0.15)
    return round(phys_weight / total, 3), round(mag_weight / total, 3)


def _kit_archetype(kit: AnyChampionKit) -> str:
    if is_yone_kit(kit):
        return "fighter"
    if is_hwei_kit(kit):
        return "mage"
    return kit.archetype


def _kit_has_cc(kit: AnyChampionKit) -> bool:
    if is_yone_kit(kit) or is_hwei_kit(kit):
        return True
    return any(ab.applies_cc for ab in (kit.q, kit.w, kit.e, kit.r))


def _kit_text(kit: AnyChampionKit) -> str:
    parts: list[str] = []
    for slot in ("passive", "q", "w", "e", "r"):
        ab = getattr(kit, slot, None)
        parts.append(str(getattr(ab, "description", "") or ""))
    return " ".join(parts)


class ChampionProfileService:
    """Builds and caches ``ChampionProfile`` objects from kits plus classification data."""

    def __init__(self, classifications: ChampionClassificationData | None = None) -> None:
        self.data = classifications or default_classification_data()
        self._cache: dict[tuple[str, int], ChampionProfile] = {}

    # ---- single characteristics (cheap; used on hot optimizer paths) -----------------------
    def combat_style(self, kit: AnyChampionKit) -> CombatStyle:
        return classify_combat_style(kit, classifications=self.data)

    def damage_profile(self, kit: AnyChampionKit) -> KitDamageProfile:
        return classify_kit_damage_profile(kit, classifications=self.data)

    def prefers_ap(self, kit: AnyChampionKit) -> bool:
        return self.damage_profile(kit).prefers_ap

    def damage_split(self, kit: AnyChampionKit) -> tuple[float, float]:
        return kit_damage_split(kit, classifications=self.data)

    def has_flag(self, champion_id: str, name: str) -> bool:
        """Manual flag classification; unknown counts as False (see module docstring)."""
        return self.data.flag(name, champion_id)

    def champions_with(self, name: str) -> frozenset[str]:
        return self.data.members(name)

    def classification(self, champion_id: str, name: str) -> ProfileValue:
        spec = self.data.spec(name)
        a = spec.assignments.get(champion_id)
        if a is None:
            default: bool | str | None = False if spec.kind == ClassificationKind.FLAG else None
            return ProfileValue(value=default, status=ClassificationStatus.UNKNOWN, rationale=spec.unassigned)
        return ProfileValue(
            value=a.value, status=a.status, rationale=a.rationale, source=a.source, evidence=list(a.evidence)
        )

    # ---- full profile ----------------------------------------------------------------------
    def profile(self, kit: AnyChampionKit, *, patch_version: str | None = None) -> ChampionProfile:
        cid = str(getattr(kit, "champion_id", "") or ("yone" if is_yone_kit(kit) else "hwei"))
        key = (cid, id(kit))
        hit = self._cache.get(key)
        if hit is not None:
            return hit
        hit = self._build(cid, kit, patch_version=patch_version or self.data.patch_version)
        if len(self._cache) > 1024:
            self._cache.clear()
        self._cache[key] = hit
        return hit

    def team(self, kits: Sequence[AnyChampionKit]) -> list[ChampionProfile]:
        return [self.profile(k) for k in kits]

    def _build(self, cid: str, kit: AnyChampionKit, *, patch_version: str) -> ChampionProfile:
        from wr_damage_lab.champions.mechanic_registry import MECHANICS

        import wr_damage_lab.champions.mechanic_plugins  # noqa: F401  (registers plugins)

        dedicated = is_yone_kit(kit) or is_hwei_kit(kit)
        style_pv = self.classification(cid, "combat_style")
        if dedicated:
            style_pv = ProfileValue(
                value=self.combat_style(kit).value,
                status=ClassificationStatus.ASSUMED,
                rationale="Dedicated hand-built kit; style fixed in classify_combat_style.",
            )
        elif style_pv.status == ClassificationStatus.UNKNOWN:
            style_pv = ProfileValue(
                value=derived_combat_style(kit).value,
                status=ClassificationStatus.DERIVED,
                rationale="No manual assignment: archetype + attack-speed-steroid rule (classify_combat_style).",
            )

        split = self.damage_split(kit)
        text = _kit_text(kit)
        derived_text_rule = "Keyword match in the kit's imported (Chinese) ability descriptions."
        classifications = {
            name: self.classification(cid, name)
            for name, spec in self.data.classifications.items()
            if name != "combat_style"
        }
        loc = default_localization()
        loc_entry = loc.champion(cid) if loc else None
        return ChampionProfile(
            champion_id=cid,
            patch_version=patch_version,
            display_name=loc_entry.display_name() if loc_entry else None,
            display_title=(loc_entry.en_title or loc_entry.zh_title) if loc_entry else None,
            archetype=ProfileValue(
                value=_kit_archetype(kit),
                status=ClassificationStatus.ASSUMED if dedicated else ClassificationStatus.DERIVED,
                rationale=(
                    "Dedicated kit archetype."
                    if dedicated
                    else "First official API role (hero roles) mapped by the importer's ROLE_MAP."
                ),
            ),
            combat_style=style_pv,
            damage=self.damage_profile(kit),
            physical_share=split[0],
            magical_share=split[1],
            has_cc=ProfileValue(
                value=_kit_has_cc(kit),
                status=ClassificationStatus.ASSUMED if dedicated else ClassificationStatus.DERIVED,
                rationale="Any active ability with applies_cc in the kit data.",
            ),
            classifications=classifications,
            kit_mentions_healing=ProfileValue(
                value=any(w in text for w in _HEAL_WORDS),
                status=ClassificationStatus.DERIVED if text.strip() else ClassificationStatus.UNKNOWN,
                rationale=derived_text_rule + " Informational: not used by consumers.",
            ),
            kit_mentions_shielding=ProfileValue(
                value=any(w in text for w in _SHIELD_WORDS),
                status=ClassificationStatus.DERIVED if text.strip() else ClassificationStatus.UNKNOWN,
                rationale=derived_text_rule + " Informational: not used by consumers.",
            ),
            has_mechanic_plugin=cid in MECHANICS,
        )


@lru_cache(maxsize=1)
def default_profile_service() -> ChampionProfileService:
    """Process-wide service over the committed classification data."""
    return ChampionProfileService()


def profiles_for(kits: Iterable[AnyChampionKit]) -> list[ChampionProfile]:
    svc = default_profile_service()
    return [svc.profile(k) for k in kits]
