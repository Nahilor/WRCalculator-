"""Discrete-event priority queue scheduler for Wild Rift chronological combat simulation."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import heapq


class EventKind(str, Enum):
    """Discrete simulation event categories scheduled along a combat timeline."""

    BUFF_EXPIRE = "buff_expire"
    PASSIVE_PROC = "passive_proc"
    PROJECTILE_IMPACT = "projectile_impact"
    DOT_TICK = "dot_tick"
    PASSIVE_TICK = "passive_tick"
    CC_DISRUPTION = "cc_disruption"
    ABILITY_CAST = "ability_cast"
    AUTO_ATTACK = "auto_attack"


_EVENT_PRIORITY: dict[EventKind, int] = {
    EventKind.BUFF_EXPIRE: 0,
    EventKind.PASSIVE_PROC: 1,
    EventKind.PROJECTILE_IMPACT: 2,
    EventKind.DOT_TICK: 3,
    EventKind.PASSIVE_TICK: 4,
    EventKind.CC_DISRUPTION: 5,
    EventKind.ABILITY_CAST: 6,
    EventKind.AUTO_ATTACK: 7,
}


@dataclass(order=True)
class ScheduledEvent:
    """Single future combat event ordered deterministically by timestamp, kind, and sequence."""

    timestamp: float
    priority: int
    sequence: int
    kind: EventKind = field(compare=False)
    slot: str = field(default="", compare=False)
    source_id: str = field(default="", compare=False)
    raw_damage: float = field(default=0.0, compare=False)
    damage_type: str = field(default="magical", compare=False)
    phys_damage: float = field(default=0.0, compare=False)
    mag_damage: float = field(default=0.0, compare=False)
    true_damage: float = field(default=0.0, compare=False)
    action_value: str = field(default="", compare=False)
    description: str = field(default="", compare=False)
    cancelled: bool = field(default=False, compare=False)


class CombatEventQueue:
    """Min-heap discrete event queue supporting scheduling, source cancellation, and range popping."""

    def __init__(self) -> None:
        self._heap: list[ScheduledEvent] = []
        self._seq: int = 0
        self._active_by_source: dict[str, list[ScheduledEvent]] = {}

    def schedule(
        self,
        timestamp: float,
        kind: EventKind,
        *,
        slot: str = "",
        source_id: str = "",
        raw_damage: float = 0.0,
        damage_type: str = "magical",
        phys_damage: float = 0.0,
        mag_damage: float = 0.0,
        true_damage: float = 0.0,
        action_value: str = "",
        description: str = "",
    ) -> ScheduledEvent:
        """Schedule a discrete event at ``timestamp`` (>= 0)."""
        ts = max(0.0, float(timestamp))
        ev = ScheduledEvent(
            timestamp=ts,
            priority=_EVENT_PRIORITY.get(kind, 9),
            sequence=self._seq,
            kind=kind,
            slot=slot,
            source_id=source_id,
            raw_damage=raw_damage,
            damage_type=damage_type,
            phys_damage=phys_damage,
            mag_damage=mag_damage,
            true_damage=true_damage,
            action_value=action_value,
            description=description,
        )
        self._seq += 1
        heapq.heappush(self._heap, ev)
        if source_id:
            self._active_by_source.setdefault(source_id, []).append(ev)
        return ev

    def cancel_source(self, source_id: str) -> int:
        """Mark all unconsumed events belonging to ``source_id`` cancelled; returns count cancelled."""
        events = self._active_by_source.pop(source_id, [])
        count = 0
        for ev in events:
            if not ev.cancelled:
                ev.cancelled = True
                count += 1
        return count

    def _discard_cancelled_top(self) -> None:
        while self._heap and self._heap[0].cancelled:
            heapq.heappop(self._heap)

    def empty(self) -> bool:
        """Return True when no uncancelled events remain in the queue."""
        self._discard_cancelled_top()
        return not self._heap

    def peek_time(self) -> float | None:
        """Return timestamp of the next uncancelled event, or None if empty."""
        self._discard_cancelled_top()
        return self._heap[0].timestamp if self._heap else None

    def pop_next(self) -> ScheduledEvent | None:
        """Pop and return the earliest uncancelled event, or None if empty."""
        self._discard_cancelled_top()
        if not self._heap:
            return None
        ev = heapq.heappop(self._heap)
        if ev.source_id and ev.source_id in self._active_by_source:
            bucket = self._active_by_source[ev.source_id]
            if ev in bucket:
                bucket.remove(ev)
            if not bucket:
                self._active_by_source.pop(ev.source_id, None)
        return ev

    def pop_ready(self, up_to_time: float) -> list[ScheduledEvent]:
        """Pop all uncancelled events with ``timestamp <= up_to_time`` in chronological order."""
        ready: list[ScheduledEvent] = []
        while True:
            self._discard_cancelled_top()
            if not self._heap or self._heap[0].timestamp > up_to_time + 1e-9:
                break
            ev = self.pop_next()
            if ev is not None:
                ready.append(ev)
        return ready

    def __len__(self) -> int:
        return sum(1 for ev in self._heap if not ev.cancelled)
