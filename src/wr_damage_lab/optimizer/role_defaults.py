"""Role-aware default goal and fight model for the Build Optimizer (D-026).

Before this, every champion was optimized for one 8-step burst combo's total damage, so tanks and
supports got damage builds. The defaults below follow each role's job; they do not encode any
item choice and were not tuned to a benchmark.
"""

from __future__ import annotations

from pydantic import BaseModel

from wr_damage_lab.champions.kit_types import is_hwei_kit, is_yone_kit
from wr_damage_lab.data_loader import ChampionKit
from wr_damage_lab.optimizer.leaderboard import champion_archetype
from wr_damage_lab.optimizer.models import OptimizationObjective

ONE_ROTATION = "Q, W, E, R, AA"
FIGHT_SECONDS = 6.0
TANK_SURVIVABILITY_WEIGHT = 0.65  # Balanced Bruiser gives fighters 0.35; a tank's first job is to survive
YONE_COMBO = "E, AA, Q, AA, W, R, AA, Q, AA, E2"
HWEI_COMBO = "WE, EE, QQ, R, QW, AA"


class RoleDefaults(BaseModel):
    goal: OptimizationObjective
    combo: str | None  # one scripted combo, or None for a timed fight
    fight_seconds: float | None  # timed fight (attack speed and cooldown aware), or None
    survivability_weight: float = 0.0  # share of the score given to effective HP (OptimizerConfig)
    reason: str


_BY_ROLE: dict[str, tuple[OptimizationObjective, bool, str]] = {
    # role: (goal, timed fight?, why)
    "marksman": (OptimizationObjective.DPS, True,
                 "Marksmen deal their damage over a fight: scored on damage per second in a 6-second fight."),
    "fighter": (OptimizationObjective.BALANCED_BRUISER, True,
                "Fighters must deal damage and survive: scored on damage plus effective HP in a 6-second fight."),
    "mage": (OptimizationObjective.BURST_TTK, False,
             "Mages burst with a rotation: scored on how fast one rotation kills the target."),
    "assassin": (OptimizationObjective.BURST_TTK, False,
                 "Assassins burst with a rotation: scored on how fast one rotation kills the target."),
    "tank": (OptimizationObjective.BALANCED_BRUISER, True,
             "Tanks must survive first: scored 65% on effective HP and 35% on damage in a 6-second fight."),
    "support": (OptimizationObjective.ENCHANTER_UTILITY, True,
                "Supports win fights through heals, shields and utility: scored on utility output."),
}


def role_defaults(kit: ChampionKit) -> RoleDefaults:
    """Default goal and fight model for this champion's role."""
    role = champion_archetype(kit)
    goal, timed, why = _BY_ROLE.get(role, _BY_ROLE["fighter"])
    surv = TANK_SURVIVABILITY_WEIGHT if role == "tank" else 0.0
    if is_yone_kit(kit):
        return RoleDefaults(goal=goal, combo=YONE_COMBO, fight_seconds=None, survivability_weight=surv, reason=why + " (Yone's own all-in combo.)")
    if is_hwei_kit(kit):
        return RoleDefaults(goal=goal, combo=HWEI_COMBO, fight_seconds=None, survivability_weight=surv, reason=why + " (Hwei's own combo.)")
    if timed:
        return RoleDefaults(goal=goal, combo=None, fight_seconds=FIGHT_SECONDS, survivability_weight=surv, reason=why)
    return RoleDefaults(goal=goal, combo=ONE_ROTATION, fight_seconds=None, survivability_weight=surv, reason=why)
