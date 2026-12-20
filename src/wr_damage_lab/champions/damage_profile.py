"""Authoritative Wild Rift champion damage-type and scaling profile classifier."""

from typing import Literal

from pydantic import BaseModel

from wr_damage_lab.champions.combat_style import CombatStyle, classify_combat_style
from wr_damage_lab.champions.generic_kit import GenericChampionKitDefinition
from wr_damage_lab.champions.hwei_kit import HweiKitDefinition
from wr_damage_lab.champions.kit_types import is_hwei_kit, is_yone_kit
from wr_damage_lab.champions.yone_kit import YoneKitDefinition
from wr_damage_lab.profiles.data import ChampionClassificationData, default_classification_data

AnyChampionKit = GenericChampionKitDefinition | HweiKitDefinition | YoneKitDefinition

# Champion-specific exceptions to the rules below are classification data
# (data/profiles/champion_classifications.json): "ap_auto_attacker", "ad_itemized_tank",
# "magic_spells_ad_itemized" and "scaling_summary_label", each with status and rationale.


class KitDamageProfile(BaseModel):
    """Structured damage-output and stat-scaling summary derived from a champion kit."""

    damage_output: Literal["Magic", "Physical", "Mixed"]
    scaling_summary: str
    prefers_ap: bool
    prefers_defense_pool: bool = False
    physical_components: int = 0
    magical_components: int = 0
    true_components: int = 0
    ap_ratio_sum: float = 0.0
    ad_ratio_sum: float = 0.0
    tank_ratio_sum: float = 0.0


def classify_kit_damage_profile(
    kit: AnyChampionKit,
    *,
    classifications: ChampionClassificationData | None = None,
) -> KitDamageProfile:
    """Classify a Wild Rift champion's true damage output type and primary scaling stat.

    Combines ability damage types (`physical` vs `magical` vs `true`), gold-normalized AP-vs-AD
    ratio weighting (~1.65x AP budget equivalence in Wild Rift), and implicit basic-attack
    physical pressure from ``CombatStyle`` so pure Magic-damage champions with secondary AD
    ratios (e.g. Mordekaiser, Akali, Katarina, Kayle) and Magic-damage tanks (e.g. Leona) are
    never misclassified as AD/Physical, while AD marksmen/fighters with utility AP ratios (e.g.
    Tristana, Kog'Maw, Irelia, Jax, Gnar, Sion) remain AD/Mixed.
    """
    if is_yone_kit(kit):
        return KitDamageProfile(
            damage_output="Mixed",
            scaling_summary="AD / Crit",
            prefers_ap=False,
            prefers_defense_pool=False,
            physical_components=4,
            magical_components=2,
            true_components=1,
            ap_ratio_sum=0.0,
            ad_ratio_sum=5.2,
        )
    if is_hwei_kit(kit):
        return KitDamageProfile(
            damage_output="Magic",
            scaling_summary="AP",
            prefers_ap=True,
            prefers_defense_pool=False,
            physical_components=0,
            magical_components=9,
            true_components=0,
            ap_ratio_sum=6.4,
            ad_ratio_sum=0.0,
        )

    assert isinstance(kit, GenericChampionKitDefinition)
    cid = kit.champion_id
    data = classifications or default_classification_data()
    style = classify_combat_style(kit, classifications=data)
    is_ad_itemized_tank = data.flag("ad_itemized_tank", cid)
    comps = [c for ab in (kit.passive, kit.q, kit.w, kit.e, kit.r) for c in ab.components]

    p_cnt = sum(1 for c in comps if c.damage_type.value == "physical")
    m_cnt = sum(1 for c in comps if c.damage_type.value == "magical")
    t_cnt = sum(1 for c in comps if c.damage_type.value == "true")

    ap_sum = sum(c.ap_ratio for c in comps)
    ad_sum = sum(c.total_ad_ratio + c.bonus_ad_ratio for c in comps)
    tank_sum = sum(c.bonus_hp_ratio + c.max_hp_ratio + c.armor_ratio + c.magic_resist_ratio for c in comps)

    base_p = sum(max(c.base_damage) if c.base_damage else 0.0 for c in comps if c.damage_type.value == "physical")
    base_m = sum(max(c.base_damage) if c.base_damage else 0.0 for c in comps if c.damage_type.value == "magical")

    pure_mag_spells = p_cnt == 0 and m_cnt >= 1
    is_aa_ap_carry = data.flag("ap_auto_attacker", cid)

    # Account for implicit physical basic attacks that GenericAbilitySpec components don't list.
    aa_ad_equiv = 0.0
    aa_phys_equiv = 0.0
    if style == CombatStyle.AUTO_DPS_CARRY and not is_aa_ap_carry:
        aa_ad_equiv = 3.0
        aa_phys_equiv = 450.0
    elif style == CombatStyle.ABILITY_FIGHTER and kit.archetype == "marksman":
        aa_ad_equiv = 1.6
        aa_phys_equiv = 250.0
    elif style in (CombatStyle.ABILITY_FIGHTER, CombatStyle.ABILITY_ASSASSIN) and p_cnt > 0:
        aa_ad_equiv = 1.1
        aa_phys_equiv = 180.0
    elif style == CombatStyle.TANK_VANGUARD and (p_cnt > 0 or is_ad_itemized_tank):
        aa_ad_equiv = 1.1
        aa_phys_equiv = 150.0

    # Gold/slot budget normalization in Wild Rift (~520 AP vs ~220 AD) gives AP ~1.65x stat volume.
    ap_power = ap_sum * 1.65
    ad_power = ad_sum + aa_ad_equiv

    if (
        pure_mag_spells
        and not (style == CombatStyle.AUTO_DPS_CARRY and not is_aa_ap_carry and kit.archetype == "marksman")
        and not is_ad_itemized_tank
        and not data.flag("magic_spells_ad_itemized", cid)
    ):
        prefers_ap = True
    elif ap_sum == 0.0 and ad_sum == 0.0:
        prefers_ap = (m_cnt > p_cnt and kit.archetype in ("mage", "support", "tank")) or (
            kit.archetype in ("mage", "support")
        )
    elif is_ad_itemized_tank:
        prefers_ap = False
    else:
        prefers_ap = ap_power > ad_power * 1.05

    phys_share = base_p + ad_sum * 120.0 + aa_phys_equiv
    mag_share = base_m + ap_sum * 220.0 + (350.0 if is_aa_ap_carry else 0.0)

    if pure_mag_spells and aa_phys_equiv <= 150.0 and not (style == CombatStyle.AUTO_DPS_CARRY and not is_aa_ap_carry):
        damage_output: Literal["Magic", "Physical", "Mixed"] = "Magic"
    elif m_cnt == 0 and p_cnt >= 1 and t_cnt == 0:
        damage_output = "Physical"
    elif phys_share >= mag_share * 2.3:
        damage_output = "Physical"
    elif mag_share >= phys_share * 2.3:
        damage_output = "Magic"
    else:
        damage_output = "Mixed"

    label_override = data.value("scaling_summary_label", cid)
    if isinstance(label_override, str):
        scaling_summary = label_override
    elif prefers_ap and ad_sum >= 1.2:
        scaling_summary = "AP (Hybrid Ratios)"
    elif prefers_ap and kit.archetype == "tank":
        scaling_summary = "Tank / AP"
    elif prefers_ap:
        scaling_summary = "AP"
    elif kit.archetype == "tank":
        scaling_summary = "Tank / Defense" if tank_sum >= ad_sum or ad_sum < 1.0 else "AD / Tank"
    elif style == CombatStyle.AUTO_DPS_CARRY:
        scaling_summary = "AD / Crit"
    elif ap_sum >= 0.9:
        scaling_summary = "AD (Hybrid Ratios)"
    else:
        scaling_summary = "AD"

    prefers_defense = kit.archetype == "tank" or (prefers_ap and kit.archetype == "fighter")
    return KitDamageProfile(
        damage_output=damage_output,
        scaling_summary=scaling_summary,
        prefers_ap=prefers_ap,
        prefers_defense_pool=prefers_defense,
        physical_components=p_cnt,
        magical_components=m_cnt,
        true_components=t_cnt,
        ap_ratio_sum=round(ap_sum, 3),
        ad_ratio_sum=round(ad_sum, 3),
        tank_ratio_sum=round(tank_sum, 3),
    )


def kit_prefers_ap(kit: AnyChampionKit, *, classifications: ChampionClassificationData | None = None) -> bool:
    """Return True when a champion's spells and combat scaling prefer Ability Power over AD."""
    return classify_kit_damage_profile(kit, classifications=classifications).prefers_ap
