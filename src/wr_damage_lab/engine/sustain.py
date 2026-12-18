"""Pure mathematical sustain, healing/shielding, tenacity, and movement soft-cap formulas."""

from __future__ import annotations

from collections.abc import Sequence


def calculate_heal_amount(
    base_heal: float,
    *,
    heal_power: float = 0.0,
    grievous_wounds: float = 0.0,
) -> float:
    """Compute final healing after Heal & Shield Power amplification and Grievous Wounds.

    Formula:
        heal = max(0.0, base_heal) * (1 + max(0.0, heal_power)) * (1 - clamp(grievous_wounds, 0, 1))
    """
    if base_heal < 0.0:
        raise ValueError(f"base_heal must be non-negative, got {base_heal}")
    if not 0.0 <= grievous_wounds <= 1.0:
        raise ValueError(f"grievous_wounds must lie in [0.0, 1.0], got {grievous_wounds}")
    return base_heal * (1.0 + max(0.0, heal_power)) * (1.0 - grievous_wounds)


def calculate_shield_amount(
    base_shield: float,
    *,
    shield_power: float = 0.0,
    anti_shield_reduction: float = 0.0,
) -> float:
    """Compute final shield value after Shield Power and Serpent's Fang / Oceanid's reduction."""
    if base_shield < 0.0:
        raise ValueError(f"base_shield must be non-negative, got {base_shield}")
    if not 0.0 <= anti_shield_reduction <= 1.0:
        raise ValueError(f"anti_shield_reduction must lie in [0.0, 1.0], got {anti_shield_reduction}")
    return base_shield * (1.0 + max(0.0, shield_power)) * (1.0 - anti_shield_reduction)


def calculate_vamp_healing(
    *,
    physical_damage: float = 0.0,
    magical_damage: float = 0.0,
    true_damage: float = 0.0,
    lifesteal: float = 0.0,
    omnivamp: float = 0.0,
    physical_vamp: float = 0.0,
    magic_vamp: float = 0.0,
    heal_power: float = 0.0,
    grievous_wounds: float = 0.0,
    is_basic_attack: bool = True,
    aoe_effectiveness: float = 1.0,
) -> float:
    """Compute post-mitigation healing gained from Lifesteal, Omnivamp, Physical Vamp, and Magic Vamp.

    Lifesteal applies to basic attacks (+ on-hit physical); Omnivamp applies to all damage types
    (scaled by `aoe_effectiveness` when AoE); Physical/Magic Vamp apply to their respective types.
    """
    if not 0.0 <= aoe_effectiveness <= 1.0:
        raise ValueError(f"aoe_effectiveness must lie in [0.0, 1.0], got {aoe_effectiveness}")
    ls_part = (max(0.0, physical_damage) * max(0.0, lifesteal)) if is_basic_attack else 0.0
    pv_part = max(0.0, physical_damage) * max(0.0, physical_vamp) * aoe_effectiveness
    mv_part = max(0.0, magical_damage) * max(0.0, magic_vamp) * aoe_effectiveness
    total_dmg = max(0.0, physical_damage) + max(0.0, magical_damage) + max(0.0, true_damage)
    omni_part = total_dmg * max(0.0, omnivamp) * aoe_effectiveness
    return calculate_heal_amount(
        ls_part + pv_part + mv_part + omni_part,
        heal_power=heal_power,
        grievous_wounds=grievous_wounds,
    )


def combine_tenacity(values: Sequence[float]) -> float:
    """Stack tenacity sources multiplicatively: ``1 - prod(1 - clamp(t_i, 0, 1))``."""
    remaining_cc = 1.0
    for val in values:
        if val < 0.0 or val > 1.0:
            raise ValueError(f"Tenacity values must lie in [0.0, 1.0], got {val}")
        remaining_cc *= 1.0 - val
    return float(1.0 - remaining_cc)


def effective_move_speed(raw_move_speed: float) -> float:
    """Apply soft-cap diminishing returns above 415 and 490 movement speed.

    Formula (standard Riot MS soft-caps; exact Wild Rift thresholds marked approximate):
        <= 415: raw
        415..490: 415 + (raw - 415) * 0.80
        > 490:    475 + (raw - 490) * 0.50
    """
    if raw_move_speed <= 0.0:
        return 0.0
    if raw_move_speed <= 415.0:
        return raw_move_speed
    if raw_move_speed <= 490.0:
        return 415.0 + (raw_move_speed - 415.0) * 0.80
    return 475.0 + (raw_move_speed - 490.0) * 0.50


def applied_grievous_wounds(
    item_ids: set[str],
    *,
    has_physical: bool = True,
    has_magical: bool = True,
) -> float:
    """Return Wild Rift Grievous Wounds strength (0.0 to 0.50) applied by attacker items."""
    if has_physical and ("mortal_reminder" in item_ids or "chempunk_chainsword" in item_ids):
        return 0.50
    if has_magical and "morellonomicon" in item_ids:
        return 0.50
    if "thornmail" in item_ids:
        return 0.50
    if (has_physical and "executioners_calling" in item_ids) or (has_magical and "oblivion_orb" in item_ids) or ("bramble_vest" in item_ids):
        return 0.40
    return 0.0


def applied_anti_shield_reduction(item_ids: set[str], *, is_ranged: bool = False) -> float:
    """Return Wild Rift anti-shield reduction (Serpent's Fang / Oceanid's Trident)."""
    has_fang = "serpents_fang" in item_ids
    has_trident = "oceanids_trident" in item_ids
    if not (has_fang or has_trident):
        return 0.0
    # Wild Rift Shield Reaver: 50% melee / 35% ranged shield reduction (capped at 50%)
    return 0.35 if is_ranged else 0.50


class EnemyDefenseTracker:
    """Tracks enemy healing-per-second and periodic shields across chronological combat events."""

    def __init__(
        self,
        *,
        initial_hp: float,
        enemy_heal_per_sec: float = 0.0,
        enemy_shield_amount: float = 0.0,
        enemy_shield_cooldown: float = 10.0,
    ) -> None:
        self.initial_hp = initial_hp
        self.current_hp = initial_hp
        self.time_to_kill: float | None = None
        self.enemy_heal_per_sec = max(0.0, enemy_heal_per_sec)
        self.enemy_shield_amount = max(0.0, enemy_shield_amount)
        self.enemy_shield_cooldown = max(1.0, enemy_shield_cooldown)
        self._active = self.enemy_heal_per_sec > 0.0 or self.enemy_shield_amount > 0.0
        self.current_shield = 0.0
        self.next_shield_at = 0.0
        self.last_sync_at = 0.0
        self.gw_until = -1.0
        self.gw_strength = 0.0
        self.shield_cut_until = -1.0
        self.shield_cut_strength = 0.0
        self.has_taken_damage = False

    def apply_hit(
        self,
        timestamp: float,
        phys: float,
        mag: float,
        true_dmg: float,
        *,
        item_ids: set[str],
        is_ranged: bool = False,
    ) -> tuple[float, float]:
        """Advance enemy sustain/shields up to `timestamp`, absorb hit, and return `(hp_before, hp_after)`."""
        total = phys + mag + true_dmg
        if not self._active:
            hp_before = self.current_hp
            hp_after = max(0.0, hp_before - total)
            if hp_before > 0.0 and hp_after == 0.0 and self.time_to_kill is None:
                self.time_to_kill = timestamp
            self.current_hp = hp_after
            return hp_before, hp_after

        if self.current_hp > 0.0 and timestamp > self.last_sync_at and self.has_taken_damage and self.enemy_heal_per_sec > 0.0:
            dt = timestamp - self.last_sync_at
            active_gw = self.gw_strength if timestamp <= self.gw_until else 0.0
            healed = dt * self.enemy_heal_per_sec * (1.0 - active_gw)
            self.current_hp = min(self.initial_hp, self.current_hp + healed)
        self.last_sync_at = max(self.last_sync_at, timestamp)

        # Apply / refresh anti-heal and shield-reave debuffs from this hit
        new_gw = applied_grievous_wounds(
            item_ids,
            has_physical=(phys > 0.0),
            has_magical=(mag > 0.0),
        )
        if new_gw > 0.0:
            self.gw_strength = max(self.gw_strength if timestamp <= self.gw_until else 0.0, new_gw)
            self.gw_until = timestamp + 3.0

        new_cut = applied_anti_shield_reduction(item_ids, is_ranged=is_ranged)
        if (phys > 0.0 or mag > 0.0) and new_cut > 0.0:
            if timestamp > self.shield_cut_until:
                self.current_shield *= 1.0 - new_cut
            self.shield_cut_strength = max(self.shield_cut_strength if timestamp <= self.shield_cut_until else 0.0, new_cut)
            self.shield_cut_until = timestamp + 3.0

        # Refresh periodic enemy shield when off cooldown while target is alive
        if self.current_hp > 0.0 and self.enemy_shield_amount > 0.0 and timestamp >= self.next_shield_at:
            active_cut = self.shield_cut_strength if timestamp <= self.shield_cut_until else 0.0
            self.current_shield = self.enemy_shield_amount * (1.0 - active_cut)
            self.next_shield_at = timestamp + self.enemy_shield_cooldown

        self.has_taken_damage = self.has_taken_damage or (total > 0.0)
        hp_before = self.current_hp
        if self.current_shield > 0.0:
            absorbed = min(self.current_shield, total)
            self.current_shield -= absorbed
            hp_dmg = total - absorbed
        else:
            hp_dmg = total

        hp_after = max(0.0, hp_before - hp_dmg)
        self.current_hp = hp_after
        if hp_before > 0.0 and hp_after == 0.0 and self.time_to_kill is None:
            self.time_to_kill = timestamp
        return hp_before, hp_after
