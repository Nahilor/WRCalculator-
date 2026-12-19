"""Extensible champion-mechanic plugin registry inspired by wildrift_optimizer.

Allows champions to register modular combat lifecycle hooks (``on_combat_start``,
``before_attack``, ``after_attack``, ``before_ability``, ``after_ability``,
``modify_damage``, ``on_damage_dealt``, ``on_tick``) without modifying core engine
or simulator loops.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class MechanicContext:
    """Mutable state passed cleanly to registered champion mechanic hooks."""

    time: float
    champion_id: str
    raw_damage: float = 0.0
    damage_type: str = "physical"
    action_kind: str = ""
    ability_slot: str | None = None
    level: int = 15
    ability_ranks: tuple[int, int, int, int] = (4, 4, 4, 3)
    effective_ap: float = 0.0
    effective_total_ad: float = 0.0
    effective_bonus_ad: float = 0.0
    effective_crit_chance: float = 0.0
    target_max_hp: float = 2000.0
    target_current_hp: float = 2000.0
    damage_multiplier: float = 1.0
    bonus_raw_physical: float = 0.0
    bonus_raw_magical: float = 0.0
    bonus_raw_true: float = 0.0
    extra_bonus_ad: float = 0.0
    bonus_attack_speed: float = 0.0
    bonus_target_armor_shred: float = 0.0
    bonus_target_magic_shred: float = 0.0
    force_guaranteed_crit: bool = False
    # Mitigated damage of the current hit before this plugin's own bonus, set by the simulator
    # just before ``after_attack`` / ``after_ability`` (0 elsewhere).
    hit_physical: float = 0.0
    hit_magical: float = 0.0
    hit_true: float = 0.0
    healing_done: float = 0.0
    shielding_done: float = 0.0
    notes: list[str] = field(default_factory=list)
    counters: dict[str, int] = field(default_factory=dict)
    floats: dict[str, float] = field(default_factory=dict)

    def reset_step_outputs(self) -> None:
        """Reset per-action bonus damage/multiplier fields while preserving counters & buffs."""
        self.damage_multiplier = 1.0
        self.bonus_raw_physical = 0.0
        self.bonus_raw_magical = 0.0
        self.bonus_raw_true = 0.0
        self.force_guaranteed_crit = False
        self.hit_physical = 0.0
        self.hit_magical = 0.0
        self.hit_true = 0.0
        self.healing_done = 0.0
        self.shielding_done = 0.0


class ChampionMechanic:
    """Base plugin class for champion-specific passive and combat hooks."""

    champion_id: str = ""
    # Slots whose damage *scaling* this plugin models in code because the kit schema cannot express
    # it (e.g. Sett W scales with Grit). The kit audit does not flag `no_scaling_ratio` for them.
    kit_scaling_slots: frozenset[str] = frozenset()
    # Damage types this plugin deals *in code* for a slot (e.g. Camille Q2's true damage). The kit
    # audit counts them as modelled. Declare only what the plugin's hooks really add.
    kit_damage_types: dict[str, frozenset[str]] = {}

    def on_combat_start(self, ctx: MechanicContext) -> None:
        """Called once when simulation begins."""

    def before_attack(self, ctx: MechanicContext) -> None:
        """Called immediately before basic-attack damage calculation."""

    def after_attack(self, ctx: MechanicContext) -> None:
        """Called immediately after a basic attack resolves."""

    def before_ability(self, ctx: MechanicContext) -> None:
        """Called immediately before ability damage calculation."""

    def after_ability(self, ctx: MechanicContext) -> None:
        """Called immediately after an ability cast resolves."""

    def modify_damage(self, ctx: MechanicContext) -> float:
        """Transform raw pre-mitigation damage; returns modified raw damage."""
        return ctx.raw_damage

    def on_damage_dealt(self, ctx: MechanicContext, final_damage: float) -> None:
        """Called after mitigated damage is applied to the target."""

    def on_tick(self, ctx: MechanicContext) -> None:
        """Called on periodic simulation ticks."""

    def provides_utility_cast(self, slot: str) -> bool:
        """Return True if a zero-damage slot (shield/heal/heat/dash) should be cast in timed rotations."""
        return False


class NoSpecialMechanic(ChampionMechanic):
    """Default no-op mechanic plugin for standard champions."""


MECHANICS: dict[str, type[ChampionMechanic]] = {}


def register_champion_mechanic(champion_id: str):
    """Decorator registering a ``ChampionMechanic`` subclass for a champion ID."""

    def _decorator(cls: type[ChampionMechanic]) -> type[ChampionMechanic]:
        cls.champion_id = champion_id
        MECHANICS[champion_id] = cls
        return cls

    return _decorator


def mechanic_for_champion(champion_id: str) -> ChampionMechanic:
    """Instantiate the registered ``ChampionMechanic`` plugin or ``NoSpecialMechanic``."""
    cls = MECHANICS.get(champion_id, NoSpecialMechanic)
    return cls()
