"""Proof-of-life escalation logic. Deterministic, no LLM in the loop:
agents advise and remember; only this state machine can authorise release.

ACTIVE --(missed check-in window)--> REMINDED --(reminder window)-->
GRACE --(grace elapsed AND guardian quorum)--> READY_TO_RELEASE
--(release executed, idempotency key)--> RELEASED
Any owner check-in before RELEASED resets to ACTIVE. RELEASED is final.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class State(str, Enum):
    ACTIVE = "ACTIVE"
    REMINDED = "REMINDED"
    GRACE = "GRACE"
    READY_TO_RELEASE = "READY_TO_RELEASE"
    RELEASED = "RELEASED"


@dataclass
class Policy:
    owner: str
    successor: str
    guardians: list[str]
    quorum: int = 2
    checkin_interval_days: float = 30.0
    reminder_window_days: float = 7.0
    grace_days: float = 14.0

    def __post_init__(self):
        if not (1 <= self.quorum <= len(self.guardians)):
            raise ValueError("quorum must be between 1 and len(guardians)")
        if self.successor in self.guardians:
            raise ValueError("successor cannot also be a guardian (conflict of interest)")


@dataclass
class Escalation:
    policy: Policy
    state: State = State.ACTIVE
    last_checkin_day: float = 0.0
    state_since_day: float = 0.0
    confirmations: set[str] = field(default_factory=set)
    released_key: str | None = None
    history: list[tuple[float, str, str]] = field(default_factory=list)

    def _move(self, day: float, new: State, why: str) -> str:
        old = self.state
        self.state, self.state_since_day = new, day
        self.history.append((day, f"{old.value}->{new.value}", why))
        return why

    def check_in(self, day: float, actor: str) -> str:
        if actor != self.policy.owner:
            raise PermissionError("only the owner can check in")
        if self.state is State.RELEASED:
            return "already released; check-in recorded but cannot undo release"
        self.last_checkin_day = day
        self.confirmations.clear()
        return self._move(day, State.ACTIVE, f"owner check-in on day {day:g}; escalation reset")

    def tick(self, day: float) -> str:
        """Advance time. Returns explanation (also when nothing changes)."""
        p = self.policy
        silent = day - self.last_checkin_day
        reasons = []
        if self.state is State.ACTIVE and silent >= p.checkin_interval_days:
            reasons.append(self._move(day, State.REMINDED,
                           f"no check-in for {silent:g}d >= {p.checkin_interval_days:g}d interval"))
        if self.state is State.REMINDED and silent >= p.checkin_interval_days + p.reminder_window_days:
            reasons.append(self._move(day, State.GRACE,
                           f"reminder window elapsed ({silent:g}d silent); guardians notified"))
        if reasons and self.state is not State.GRACE:
            return "; ".join(reasons)
        if self.state is State.GRACE:
            grace_done = silent >= p.checkin_interval_days + p.reminder_window_days + p.grace_days
            if grace_done and len(self.confirmations) >= p.quorum:
                reasons.append(self._move(day, State.READY_TO_RELEASE,
                               f"grace elapsed and quorum {len(self.confirmations)}/{p.quorum} met"))
                return "; ".join(reasons)
            missing = []
            if not grace_done:
                missing.append("grace period not elapsed")
            if len(self.confirmations) < p.quorum:
                missing.append(f"quorum {len(self.confirmations)}/{p.quorum}")
            prefix = "; ".join(reasons)
            status = f"in GRACE: {'; '.join(missing)}"
            return f"{prefix}; {status}" if prefix else f"stays {status}"
        return f"stays {self.state.value}: {silent:g}d since check-in"

    def guardian_confirm(self, day: float, guardian: str, note: str = "") -> str:
        if guardian not in self.policy.guardians:
            raise PermissionError(f"{guardian} is not a guardian")
        if self.state not in (State.GRACE, State.READY_TO_RELEASE):
            return f"confirmation ignored in state {self.state.value} (too early)"
        self.confirmations.add(guardian)
        msg = f"guardian {guardian} confirmed ({len(self.confirmations)}/{self.policy.quorum})"
        if note:
            msg += f": {note}"
        self.history.append((day, "confirm", msg))
        self.tick(day)
        return msg

    def release(self, day: float, idempotency_key: str) -> str:
        if self.state is State.RELEASED:
            if idempotency_key == self.released_key:
                return "already released with same idempotency key (no-op)"
            raise RuntimeError("already released under a different key")
        if self.state is not State.READY_TO_RELEASE:
            raise RuntimeError(f"cannot release from {self.state.value}")
        self.released_key = idempotency_key
        return self._move(day, State.RELEASED,
                          f"released to successor {self.policy.successor} key={idempotency_key}")
