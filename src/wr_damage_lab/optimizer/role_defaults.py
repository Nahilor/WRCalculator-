"""Role-aware default goal and fight model for the Build Optimizer (D-026).

Before this, every champion was optimized for one 8-step burst combo's total damage, so tanks and
supports got damage builds. The defaults below follow each role's job; they do not encode any
item choice and were not tuned to a benchmark.
"""

from __future__ import annotations

from pydantic import BaseModel

from wr_damage_lab.data_loader import ChampionKit
from wr_damage_lab.optimizer.leaderboard import champion_archetype
from wr_damage_lab.optimizer.models import OptimizationObjective

FIGHT_SECONDS = 6.0
TANK_SURVIVABILITY_WEIGHT = 0.65  # Balanced Bruiser gives fighters 0.35; a tank's first job is to survive


class RoleDefaults(BaseModel):
    goal: OptimizationObjective
    combo: str | None  # one scripted combo, or None for a timed fight
    fight_seconds: float | None  # timed fight (attack speed and cooldown aware), or None
    survivability_weight: float = 0.0  # share of the score given to effective HP (OptimizerConfig)
    reason: str


_BY_ROLE: dict[str, tuple[OptimizationObjective, str]] = {
    # role: (goal, why). Every role is tested in a timed fight (attack speed, cooldowns and ability
    # haste all count); a scripted combo casts each step once, so attack speed was worth nothing (D-027).
    "marksman": (OptimizationObjective.DPS,
                 "Marksmen deal their damage over a fight: scored on damage per second in a 6-second fight."),
    "fighter": (OptimizationObjective.BALANCED_BRUISER,
                "Fighters must deal damage and survive: scored on damage plus effective HP in a 6-second fight."),
    "mage": (OptimizationObjective.BURST_TTK,
             "Mages burst: scored on how much of the target they kill, and how fast, in a 6-second fight."),
    "assassin": (OptimizationObjective.BURST_TTK,
                 "Assassins burst: scored on how much of the target they kill, and how fast, in a 6-second fight."),
    "tank": (OptimizationObjective.BALANCED_BRUISER,
             "Tanks must survive first: scored 65% on effective HP and 35% on damage in a 6-second fight."),
    "support": (OptimizationObjective.ENCHANTER_UTILITY,
                "Supports win fights through heals, shields and utility: scored on utility output in a 6-second fight."),
}


def role_defaults(kit: ChampionKit) -> RoleDefaults:
    """Default goal and fight model for this champion's role."""
    role = champion_archetype(kit)
    goal, why = _BY_ROLE.get(role, _BY_ROLE["fighter"])
    surv = TANK_SURVIVABILITY_WEIGHT if role == "tank" else 0.0
    return RoleDefaults(goal=goal, combo=None, fight_seconds=FIGHT_SECONDS, survivability_weight=surv, reason=why)
