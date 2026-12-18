"""Data models for chronological combo simulation and damage breakdowns."""

from enum import Enum

from pydantic import BaseModel, Field


class ComboActionType(str, Enum):
    """Chronological actions supported in champion combo timelines."""

    E_START = "e_start"
    AA = "aa"
    Q = "q"
    W = "w"
    R = "r"
    E_RECAST = "e_recast"
    WAIT = "wait"

    # Hwei spellbook subjects
    QQ = "qq"
    QW = "qw"
    QE = "qe"
    WQ = "wq"
    WW = "ww"
    WE = "we"
    EQ = "eq"
    EW = "ew"
    EE = "ee"
    PASSIVE = "passive"
    DOT_TICK = "dot_tick"


class ComboStep(BaseModel):
    """Single action step in a requested combo sequence."""

    action: ComboActionType
    delay_seconds: float = Field(default=0.0, ge=0.0)
    is_first_target: bool = True
    champions_hit: int = Field(default=1, ge=1)


class DamageBreakdownTotals(BaseModel):
    """Aggregated physical, magical, true, and total damage."""

    physical: float = 0.0
    magical: float = 0.0
    true: float = 0.0
    total: float = 0.0
    count: int = 0


class DamageEvent(BaseModel):
    """A single chronological event emitted during a combo simulation."""

    step_index: int
    timestamp: float
    action: ComboActionType
    description: str
    physical_damage: float = 0.0
    magical_damage: float = 0.0
    true_damage: float = 0.0
    total_damage: float = 0.0
    target_hp_before: float
    target_hp_after: float
    e_active: bool = False
    e_stored_damage: float = 0.0


class ComboSimulationResult(BaseModel):
    """Full output of a chronological combo simulation."""

    champion_id: str
    level: int
    total_gold_cost: int
    duration_seconds: float
    dps: float
    target_initial_hp: float
    target_remaining_hp: float
    target_killed: bool
    time_to_kill: float | None
    totals: DamageBreakdownTotals
    damage_type_shares: dict[str, float]
    breakdown_by_action: dict[str, DamageBreakdownTotals]
    events: list[DamageEvent]
    healing_done: float = 0.0
    shielding_done: float = 0.0
    dot_damage: float = 0.0
    mana_spent: float = 0.0
    mana_remaining: float = 0.0
