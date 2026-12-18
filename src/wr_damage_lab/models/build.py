"""Build validation and champion + item + rune stat aggregation."""

from collections.abc import Sequence

from pydantic import BaseModel, Field

from wr_damage_lab.engine import effective_move_speed
from wr_damage_lab.engine.types import CritConfig, CritMode, DamageType, PenetrationProfile
from wr_damage_lab.models.champion import ChampionDefinition, champion_base_stats_at_level
from wr_damage_lab.models.item import ItemDefinition
from wr_damage_lab.models.rune import RuneDefinition, RuneSlot
from wr_damage_lab.models.stats import StatBlock

MAX_TOTAL_ITEMS = 6
MAX_BOOTS_ITEMS = 1
MAX_NON_BOOTS_ITEMS = 5
MAX_ENCHANTMENT_ITEMS = 1
MAX_KEYSTONE_RUNES = 1
MAX_MINOR_RUNES = 4
MAX_TOTAL_RUNES = 5
MAX_PRIMARY_MINOR_RUNES = 3
MAX_SECONDARY_MINOR_RUNES = 1


class BuildValidationError(ValueError):
    """Raised when an item or rune loadout violates Wild Rift build rules."""


def validate_build_items(items: Sequence[ItemDefinition]) -> None:
    """Enforce Wild Rift item slot, enchantment, uniqueness, and exclusive-group constraints."""
    boots = [item for item in items if item.is_boots]
    enchants = [item for item in items if item.is_enchantment]
    non_boots = [item for item in items if not item.is_boots and not item.is_enchantment]

    if len(boots) + len(non_boots) > MAX_TOTAL_ITEMS:
        raise BuildValidationError(
            f"A Wild Rift build can have at most {MAX_TOTAL_ITEMS} base items (plus 1 boot enchantment), got {len(boots) + len(non_boots)}."
        )

    if len(boots) > MAX_BOOTS_ITEMS:
        raise BuildValidationError(
            f"A build can include at most {MAX_BOOTS_ITEMS} boots item, got {[b.id for b in boots]}."
        )

    if len(enchants) > MAX_ENCHANTMENT_ITEMS:
        raise BuildValidationError(
            f"A build can include at most {MAX_ENCHANTMENT_ITEMS} boot enchantment, got {[e.id for e in enchants]}."
        )

    if enchants and not boots:
        raise BuildValidationError(
            f"Boot enchantment {[e.id for e in enchants]} requires equipped boots."
        )

    if len(non_boots) > MAX_NON_BOOTS_ITEMS:
        raise BuildValidationError(
            f"A build can include at most {MAX_NON_BOOTS_ITEMS} non-boots items, got {len(non_boots)}."
        )

    seen_ids: set[str] = set()
    seen_groups: dict[str, str] = {}
    for item in items:
        if item.id in seen_ids:
            raise BuildValidationError(f"Duplicate item '{item.id}' is not allowed in Wild Rift.")
        seen_ids.add(item.id)

        if item.exclusive_group:
            if item.exclusive_group in seen_groups:
                other = seen_groups[item.exclusive_group]
                raise BuildValidationError(
                    f"Items '{other}' and '{item.id}' share exclusive group '{item.exclusive_group}'."
                )
            seen_groups[item.exclusive_group] = item.id


def validate_build_runes(
    runes: Sequence[RuneDefinition],
    *,
    require_complete: bool = False,
) -> None:
    """Enforce Wild Rift rune uniqueness, keystone limit, and 3-primary + 1-secondary tree rules."""
    if len(runes) > MAX_TOTAL_RUNES:
        raise BuildValidationError(
            f"A Wild Rift rune page can have at most {MAX_TOTAL_RUNES} runes, got {len(runes)}."
        )

    seen_ids: set[str] = set()
    keystones: list[str] = []
    minors: list[RuneDefinition] = []
    tree_counts: dict[RuneSlot, int] = {}
    for rune in runes:
        if rune.id in seen_ids:
            raise BuildValidationError(f"Duplicate rune '{rune.id}' is not allowed.")
        seen_ids.add(rune.id)
        if rune.slot == RuneSlot.KEYSTONE:
            keystones.append(rune.id)
        else:
            minors.append(rune)
            tree_counts[rune.slot] = tree_counts.get(rune.slot, 0) + 1

    if len(keystones) > MAX_KEYSTONE_RUNES:
        raise BuildValidationError(
            f"At most {MAX_KEYSTONE_RUNES} keystone rune is allowed, got {keystones}."
        )

    if len(minors) > MAX_MINOR_RUNES:
        raise BuildValidationError(
            f"At most {MAX_MINOR_RUNES} minor runes are allowed (3 primary + 1 secondary), got {len(minors)}."
        )

    if len(tree_counts) > 2:
        trees_str = [slot.value for slot in tree_counts]
        raise BuildValidationError(
            f"Minor runes can use at most 2 trees (3 primary + 1 secondary), got {trees_str}."
        )
    if tree_counts:
        counts = sorted(tree_counts.values(), reverse=True)
        if counts[0] > MAX_PRIMARY_MINOR_RUNES:
            raise BuildValidationError(
                f"At most {MAX_PRIMARY_MINOR_RUNES} minor runes are allowed in the primary tree."
            )
        if len(counts) > 1 and counts[1] > MAX_SECONDARY_MINOR_RUNES:
            raise BuildValidationError(
                f"At most {MAX_SECONDARY_MINOR_RUNES} minor rune is allowed in the secondary tree (3+1 rule)."
            )

    if require_complete:
        if len(keystones) != MAX_KEYSTONE_RUNES:
            raise BuildValidationError("A complete Wild Rift rune page requires exactly 1 keystone rune.")
        if len(minors) != MAX_MINOR_RUNES or len(tree_counts) != 2 or sorted(tree_counts.values(), reverse=True) != [3, 1]:
            raise BuildValidationError(
                "A complete Wild Rift rune page requires 3 minor runes from 1 primary characteristic and 1 minor rune from a different characteristic."
            )


def classify_rune_page_slots(runes: Sequence[RuneDefinition]) -> dict[str, object]:
    """Group equipped runes into keystone, primary tree (up to 3), and secondary tree (1 from another tree)."""
    keystone = next((r for r in runes if r.slot == RuneSlot.KEYSTONE), None)
    minors = [r for r in runes if r.slot != RuneSlot.KEYSTONE]
    tree_order: list[RuneSlot] = []
    by_tree: dict[RuneSlot, list[RuneDefinition]] = {}
    for r in minors:
        if r.slot not in by_tree:
            tree_order.append(r.slot)
            by_tree[r.slot] = []
        by_tree[r.slot].append(r)

    primary_tree: RuneSlot | None = None
    secondary_tree: RuneSlot | None = None
    if by_tree:
        primary_tree = max(tree_order, key=lambda sl: (len(by_tree[sl]), -tree_order.index(sl)))
        other_trees = [sl for sl in tree_order if sl != primary_tree]
        if other_trees:
            secondary_tree = other_trees[0]

    primary_runes = by_tree.get(primary_tree, []) if primary_tree is not None else []
    secondary_runes = by_tree.get(secondary_tree, []) if secondary_tree is not None else []
    is_complete = (
        keystone is not None
        and primary_tree is not None
        and secondary_tree is not None
        and secondary_tree != primary_tree
        and len(primary_runes) == MAX_PRIMARY_MINOR_RUNES
        and len(secondary_runes) == MAX_SECONDARY_MINOR_RUNES
        and len(minors) == MAX_MINOR_RUNES
    )
    return {
        "keystone": keystone,
        "primary_tree": primary_tree,
        "secondary_tree": secondary_tree,
        "primary_runes": primary_runes,
        "secondary_runes": secondary_runes,
        "is_complete": is_complete,
    }


def can_add_rune(
    current_runes: Sequence[RuneDefinition],
    candidate: RuneDefinition,
) -> tuple[bool, str | None]:
    """Return whether `candidate` can legally be added to `current_runes` (swapping keystones is allowed)."""
    if any(r.id == candidate.id for r in current_runes):
        return False, "Selected"
    if candidate.slot == RuneSlot.KEYSTONE:
        return True, None

    current_minors = [r for r in current_runes if r.slot != RuneSlot.KEYSTONE]
    if len(current_minors) >= MAX_MINOR_RUNES:
        return False, "Page Full (3+1)"

    try:
        validate_build_runes([*current_minors, candidate])
        return True, None
    except BuildValidationError:
        tree_counts: dict[RuneSlot, int] = {}
        for r in current_minors:
            tree_counts[r.slot] = tree_counts.get(r.slot, 0) + 1
        new_counts = dict(tree_counts)
        new_counts[candidate.slot] = new_counts.get(candidate.slot, 0) + 1
        if len(new_counts) > 2:
            return False, "Max 2 Characteristics"
        counts_sorted = sorted(new_counts.values(), reverse=True)
        if counts_sorted[0] > MAX_PRIMARY_MINOR_RUNES:
            return False, "Primary Full (3/3)"
        if len(counts_sorted) > 1 and counts_sorted[1] > MAX_SECONDARY_MINOR_RUNES:
            return False, "Secondary Full (1/1)"
        return False, "Invalid 3+1"


class AggregatedStats(BaseModel):
    """Complete aggregated stats for a champion, level, items, runes, and active stacks."""

    champion_id: str
    level: int
    total_gold_cost: int

    base_health: float
    bonus_health: float
    total_health: float
    base_mana: float = 0.0
    bonus_mana: float = 0.0
    total_mana: float = 0.0

    base_ad: float
    bonus_ad: float
    total_ad: float
    ability_power: float

    base_armor: float
    bonus_armor: float
    total_armor: float

    base_magic_resist: float
    bonus_magic_resist: float
    total_magic_resist: float

    base_attack_speed: float
    attack_speed_ratio: float
    champion_base_bonus_as: float = 0.0
    bonus_attack_speed_pct: float
    uncapped_attack_speed: float
    total_attack_speed: float
    attack_speed_cap: float

    crit_chance: float
    bonus_crit_damage: float
    ability_haste: float
    ultimate_haste: float = 0.0
    cooldown_reduction_pct: float

    flat_armor_pen: float
    pct_armor_pen: list[float] = Field(default_factory=list)
    flat_magic_pen: float
    pct_magic_pen: list[float] = Field(default_factory=list)
    flat_armor_reduction: float = 0.0
    pct_armor_reduction: list[float] = Field(default_factory=list)
    flat_magic_reduction: float = 0.0
    pct_magic_reduction: list[float] = Field(default_factory=list)

    lifesteal: float
    omnivamp: float
    heal_and_shield_power: float = 0.0
    move_speed: float
    effective_move_speed_capped: float = 0.0
    tenacity: float

    def to_penetration_profile(self, damage_type: DamageType) -> PenetrationProfile:
        """Build a Phase 1 PenetrationProfile for physical or magical damage."""
        if damage_type == DamageType.PHYSICAL:
            return PenetrationProfile.model_construct(
                flat_reduction=self.flat_armor_reduction,
                pct_reduction=list(self.pct_armor_reduction),
                pct_penetration=list(self.pct_armor_pen),
                flat_penetration=self.flat_armor_pen,
            )
        if damage_type == DamageType.MAGICAL:
            return PenetrationProfile.model_construct(
                flat_reduction=self.flat_magic_reduction,
                pct_reduction=list(self.pct_magic_reduction),
                pct_penetration=list(self.pct_magic_pen),
                flat_penetration=self.flat_magic_pen,
            )
        return _EMPTY_PENETRATION

    def to_crit_config(
        self,
        *,
        base_crit_multiplier: float = 2.0,
        crit_damage_modifier: float = 1.0,
        crit_chance_multiplier: float = 1.0,
        mode: CritMode = CritMode.EXPECTED,
    ) -> CritConfig:
        """Build a Phase 1 CritConfig from aggregated crit stats."""
        return CritConfig.model_construct(
            crit_chance=max(0.0, self.crit_chance * crit_chance_multiplier),
            base_crit_multiplier=base_crit_multiplier,
            bonus_crit_damage=self.bonus_crit_damage,
            crit_damage_modifier=crit_damage_modifier,
            mode=mode,
        )


_EMPTY_PENETRATION = PenetrationProfile()


def aggregate_champion_stats(
    champion: ChampionDefinition,
    level: int,
    items: Sequence[ItemDefinition] = (),
    runes: Sequence[RuneDefinition] = (),
    extra_stats: StatBlock | None = None,
    attack_speed_cap: float = 3.0,
    validate_loadout: bool = True,
) -> AggregatedStats:
    """Aggregate champion level stats with items, runes, and optional dynamic stack buffs.

    Attack speed formula (Wild Rift Patch 7.3+):
        Total AS = min(cap, BaseAS + ASRatio * BonusAS_total)
    Ability haste conversion:
        CDR = AH / (100 + AH)
    Move speed formula (before soft-caps, unverified soft-cap thresholds):
        MoveSpeed = (BaseMS + FlatMS) * (1 + PctMS)
    """
    if validate_loadout:
        validate_build_items(items)
        validate_build_runes(runes)

    base = champion_base_stats_at_level(champion, level)
    blocks: list[StatBlock] = [item.stats for item in items] + [rune.stats for rune in runes]
    if extra_stats is not None:
        blocks.append(extra_stats)

    bonus = StatBlock.combine(blocks)

    total_bonus_as = base.bonus_attack_speed_from_champion + bonus.attack_speed
    uncapped_as = base.base_attack_speed + (base.attack_speed_ratio * total_bonus_as)
    total_as = min(attack_speed_cap, uncapped_as)

    cdr_pct = bonus.ability_haste / (100.0 + bonus.ability_haste) if bonus.ability_haste > 0 else 0.0
    move_speed = (base.move_speed + bonus.move_speed_flat) * (1.0 + bonus.move_speed_pct)

    return AggregatedStats.model_construct(
        champion_id=champion.id,
        level=level,
        total_gold_cost=sum(item.cost for item in items),
        base_health=base.health,
        bonus_health=bonus.health,
        total_health=base.health + bonus.health,
        base_mana=base.mana,
        bonus_mana=bonus.mana,
        total_mana=base.mana + bonus.mana,
        base_ad=base.attack_damage,
        bonus_ad=bonus.attack_damage,
        total_ad=base.attack_damage + bonus.attack_damage,
        ability_power=bonus.ability_power,
        base_armor=base.armor,
        bonus_armor=bonus.armor,
        total_armor=base.armor + bonus.armor,
        base_magic_resist=base.magic_resist,
        bonus_magic_resist=bonus.magic_resist,
        total_magic_resist=base.magic_resist + bonus.magic_resist,
        base_attack_speed=base.base_attack_speed,
        attack_speed_ratio=base.attack_speed_ratio,
        champion_base_bonus_as=champion.base_stats.level_1.base_bonus_attack_speed,
        bonus_attack_speed_pct=total_bonus_as,
        uncapped_attack_speed=uncapped_as,
        total_attack_speed=total_as,
        attack_speed_cap=attack_speed_cap,
        crit_chance=bonus.crit_chance,
        bonus_crit_damage=bonus.bonus_crit_damage,
        ability_haste=bonus.ability_haste,
        ultimate_haste=bonus.ultimate_haste,
        cooldown_reduction_pct=cdr_pct,
        flat_armor_pen=bonus.flat_armor_pen,
        pct_armor_pen=list(bonus.pct_armor_pen),
        flat_magic_pen=bonus.flat_magic_pen,
        pct_magic_pen=list(bonus.pct_magic_pen),
        flat_armor_reduction=bonus.flat_armor_reduction,
        pct_armor_reduction=list(bonus.pct_armor_reduction),
        flat_magic_reduction=bonus.flat_magic_reduction,
        pct_magic_reduction=list(bonus.pct_magic_reduction),
        lifesteal=bonus.lifesteal,
        omnivamp=bonus.omnivamp,
        heal_and_shield_power=bonus.heal_and_shield_power,
        move_speed=move_speed,
        effective_move_speed_capped=effective_move_speed(move_speed),
        tenacity=bonus.tenacity,
    )
