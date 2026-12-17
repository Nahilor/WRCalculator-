"""Critical strike multiplier and expected-value calculations for Wild Rift."""

from wr_damage_lab.engine.types import CritConfig, CritMode


def effective_crit_multiplier(config: CritConfig) -> float:
    """Calculate the full critical strike damage multiplier when a strike crits.

    Formula:
        (base_crit_multiplier + bonus_crit_damage) * crit_damage_modifier

    In Wild Rift Patch 7.3+, base_crit_multiplier is 2.0 (200%), and
    Infinity Edge grants +0.30 bonus_crit_damage (230%).
    """
    return (config.base_crit_multiplier + config.bonus_crit_damage) * config.crit_damage_modifier


def expected_crit_multiplier(config: CritConfig) -> float:
    """Return the crit multiplier according to the selected CritMode."""
    if config.mode == CritMode.NONE:
        return 1.0

    crit_mult = effective_crit_multiplier(config)
    if config.mode == CritMode.GUARANTEED:
        return crit_mult

    clamped_chance = min(1.0, max(0.0, config.crit_chance))
    return (1.0 - clamped_chance) + clamped_chance * crit_mult


def apply_critical_strike(raw_damage: float, config: CritConfig | None = None) -> tuple[float, float]:
    """Apply critical strike scaling to raw damage.

    Returns:
        (scaled_damage, multiplier_used)
    """
    if raw_damage < 0.0:
        raise ValueError(f"raw_damage must be non-negative, got {raw_damage}")
    if config is None:
        return raw_damage, 1.0

    multiplier = expected_crit_multiplier(config)
    return raw_damage * multiplier, multiplier
