"""Attack windup, recovery, projectile travel, and Realistic vs. Theoretical mode helpers."""

from __future__ import annotations

from dataclasses import dataclass
import random

from wr_damage_lab.models.stats import AttackRangeType
from wr_damage_lab.simulator.models import CombatMode, RealisticModeProfile


@dataclass(frozen=True)
class AttackTiming:
    """Animation decomposition of a single basic attack cycle."""

    period: float
    windup: float
    recovery: float
    projectile_travel: float

    @property
    def impact_offset(self) -> float:
        """Elapsed offset from AA start until damage lands on the target."""
        return self.windup + self.projectile_travel


@dataclass(frozen=True)
class AbilityTiming:
    """Animation and projectile timing of an ability cast."""

    cast_time: float
    projectile_travel: float

    @property
    def impact_offset(self) -> float:
        """Elapsed offset from ability start until projectile/spell hits."""
        return self.cast_time + self.projectile_travel


def compute_attack_timing(
    effective_attack_speed: float,
    *,
    range_type: AttackRangeType,
    windup_ratio: float | None = None,
    projectile_speed: float = 1800.0,
    attack_distance: float = 500.0,
) -> AttackTiming:
    """Compute attack period, windup lock, recovery, and ranged projectile travel delay."""
    period = 1.0 / max(0.2, effective_attack_speed)
    default_ratio = 0.22 if range_type == AttackRangeType.RANGED else 0.28
    ratio = default_ratio if windup_ratio is None else min(0.45, max(0.12, windup_ratio))
    windup = period * ratio
    recovery = max(0.0, period - windup)
    if range_type == AttackRangeType.RANGED and projectile_speed > 0.0:
        travel = max(0.0, attack_distance - 150.0) / projectile_speed
    else:
        travel = 0.0
    return AttackTiming(
        period=period,
        windup=windup,
        recovery=recovery,
        projectile_travel=travel,
    )


def compute_ability_timing(
    cast_time: float,
    *,
    is_ranged_projectile: bool = False,
    projectile_speed: float = 1400.0,
    travel_distance: float = 650.0,
) -> AbilityTiming:
    """Compute spell cast lock and optional projectile flight delay."""
    ct = max(0.0, float(cast_time))
    travel = (travel_distance / projectile_speed) if (is_ranged_projectile and projectile_speed > 0.0) else 0.0
    return AbilityTiming(cast_time=ct, projectile_travel=travel)


def ability_is_skillshot(ab: object) -> bool:
    """Infer whether a champion ability can be dodged in Realistic combat mode."""
    explicit = getattr(ab, "is_skillshot", None)
    if explicit is not None:
        return bool(explicit)
    slot = getattr(ab, "slot", "")
    if slot == "passive":
        return False
    # Self-steroids and empowered next-AA resets cannot miss unless they also have standalone spell hits.
    has_buff = bool(getattr(ab, "buff_attack_speed", []) or getattr(ab, "buff_ad_pct", []) or getattr(ab, "buff_ap_pct", []))
    aa_reset = bool(getattr(ab, "aa_reset", False))
    components = getattr(ab, "components", [])
    if (has_buff or aa_reset) and len(components) == 0:
        return False
    if aa_reset and len(components) <= 1 and all(getattr(c, "applies_on_hit", False) for c in components):
        return False
    return bool(components or getattr(ab, "applies_cc", False))


class RealisticCombatTracker:
    """Shared controller enforcing Realistic vs. Theoretical accuracy, downtime, CC, and escape."""

    def __init__(
        self,
        *,
        combat_mode: CombatMode,
        profile: RealisticModeProfile | None = None,
        is_melee: bool = True,
        sample_rng: random.Random | None = None,
    ) -> None:
        self.combat_mode = combat_mode
        self.profile = profile or RealisticModeProfile()
        self.is_melee = is_melee
        self.is_realistic = combat_mode == CombatMode.REALISTIC
        seed = self.profile.rng_seed
        self._rng = sample_rng or (
            random.Random(seed) if (self.is_realistic and self.profile.sample_skillshots) else None
        )
        self.missed_actions: int = 0
        self.downtime_seconds: float = 0.0
        self._gapclose_applied: bool = False
        self._cc_applied: bool = False

    def initial_engagement_delay(self) -> float:
        """One-time melee approach delay when initiating combat in Realistic mode."""
        if not self.is_realistic or self._gapclose_applied:
            return 0.0
        self._gapclose_applied = True
        if not self.is_melee or self.profile.melee_gapclose_delay <= 0.0:
            return 0.0
        delay = float(self.profile.melee_gapclose_delay)
        self.downtime_seconds += delay
        return delay

    def cadence_multiplier(self) -> float:
        """Action interval expansion accounting for kiting / repositioning downtime."""
        if not self.is_realistic:
            return 1.0
        return 1.0 + float(self.profile.kiting_downtime_ratio)

    def record_downtime_delta(self, base_dt: float) -> float:
        """Apply kiting downtime multiplier to ``base_dt`` and accumulate tracked downtime."""
        if not self.is_realistic or base_dt <= 0.0 or self.profile.kiting_downtime_ratio <= 0.0:
            return base_dt
        extra = base_dt * float(self.profile.kiting_downtime_ratio)
        self.downtime_seconds += extra
        return base_dt + extra

    def pending_cc_time(self, elapsed: float, limit: float) -> float | None:
        """Return pending CC disruption timestamp when it falls before ``limit``."""
        if not self.is_realistic or self._cc_applied or self.profile.cc_disruption_seconds <= 0.0:
            return None
        trig = float(self.profile.cc_trigger_time)
        if elapsed + 1e-9 < trig < limit:
            return trig
        return None

    def check_cc_disruption(self, elapsed: float) -> float:
        """Apply one realistic enemy CC disruption pause once elapsed passes ``cc_trigger_time``."""
        if not self.is_realistic or self._cc_applied:
            return 0.0
        if self.profile.cc_disruption_seconds <= 0.0 or elapsed < self.profile.cc_trigger_time - 1e-9:
            return 0.0
        self._cc_applied = True
        dur = float(self.profile.cc_disruption_seconds)
        self.downtime_seconds += dur
        return dur

    def target_has_escaped(self, elapsed: float) -> bool:
        """Return True when target disengagement cutoff has been reached."""
        if not self.is_realistic:
            return False
        escape_at = self.profile.target_escape_after_seconds
        return escape_at is not None and elapsed >= escape_at - 1e-9

    def resolve_hit_multiplier(self, *, is_skillshot: bool) -> tuple[float, bool]:
        """Return ``(damage_multiplier, did_hit)`` for an attack or skillshot under active mode."""
        if not self.is_realistic or not is_skillshot:
            return 1.0, True
        prob = float(self.profile.skillshot_hit_probability)
        if self.profile.sample_skillshots and self._rng is not None:
            if prob > 0.0 and self._rng.random() < prob:
                return 1.0, True
            self.missed_actions += 1
            return 0.0, False
        if prob <= 0.0:
            self.missed_actions += 1
            return 0.0, False
        return prob, True

    def assumptions(self) -> list[str]:
        """Human-readable assumptions recorded onto ``ComboSimulationResult.mode_assumptions``."""
        if not self.is_realistic:
            return [
                "Theoretical mode: 100% skillshot accuracy, 0% repositioning downtime, no enemy CC interruptions."
            ]
        items = [
            f"Realistic mode: {self.profile.skillshot_hit_probability * 100:.0f}% skillshot accuracy "
            f"({'sampled' if self.profile.sample_skillshots else 'expected value'}).",
            f"Repositioning / kiting downtime overhead: +{self.profile.kiting_downtime_ratio * 100:.0f}% action interval.",
        ]
        if self.profile.cc_disruption_seconds > 0.0:
            items.append(
                f"Enemy CC disruption: {self.profile.cc_disruption_seconds:.2f}s lockout at t={self.profile.cc_trigger_time:.2f}s."
            )
        if self.is_melee and self.profile.melee_gapclose_delay > 0.0:
            items.append(f"Melee engage gap-close delay: {self.profile.melee_gapclose_delay:.2f}s.")
        if self.profile.target_escape_after_seconds is not None:
            items.append(f"Target disengages at t={self.profile.target_escape_after_seconds:.2f}s.")
        return items
