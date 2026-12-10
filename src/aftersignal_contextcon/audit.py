"""Hash-chained decision-trace ledger (Theme 07: Show Your Work).

Every agent decision appends an entry: who, what, why, which shared
memories it relied on, and the previous entry's hash. Anyone can replay
the chain and answer "why did the agent do that?" — and tampering with
any earlier entry breaks every later hash.
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import asdict, dataclass, field


@dataclass
class TraceEntry:
    seq: int
    ts: float
    agent_id: str
    action: str
    rationale: str
    evidence_memory_ids: list[str] = field(default_factory=list)
    state_before: str = ""
    state_after: str = ""
    prev_hash: str = "GENESIS"
    hash: str = ""

    def compute_hash(self) -> str:
        payload = {k: v for k, v in asdict(self).items() if k != "hash"}
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


class AuditLedger:
    def __init__(self):
        self.entries: list[TraceEntry] = []

    def append(self, agent_id: str, action: str, rationale: str,
               evidence_memory_ids: list[str] | None = None,
               state_before: str = "", state_after: str = "",
               ts: float | None = None) -> TraceEntry:
        e = TraceEntry(seq=len(self.entries), ts=ts if ts is not None else time.time(),
                       agent_id=agent_id, action=action, rationale=rationale,
                       evidence_memory_ids=evidence_memory_ids or [],
                       state_before=state_before, state_after=state_after,
                       prev_hash=self.entries[-1].hash if self.entries else "GENESIS")
        e.hash = e.compute_hash()
        self.entries.append(e)
        return e

    def verify(self) -> bool:
        prev = "GENESIS"
        for e in self.entries:
            if e.prev_hash != prev or e.hash != e.compute_hash():
                return False
            prev = e.hash
        return True

    def replay(self) -> str:
        lines = ["DECISION TRACE REPLAY — why did the agents do that?"]
        for e in self.entries:
            lines.append(f"#{e.seq} [{e.agent_id}] {e.action} "
                         f"({e.state_before or '-'} -> {e.state_after or '-'})")
            lines.append(f"    why: {e.rationale}")
            if e.evidence_memory_ids:
                lines.append(f"    evidence memories: {', '.join(e.evidence_memory_ids)}")
            lines.append(f"    hash {e.hash[:16]}… prev {e.prev_hash[:16]}…")
        lines.append(f"chain valid: {self.verify()}")
        return "\n".join(lines)

    def to_json(self) -> bytes:
        return json.dumps([asdict(e) for e in self.entries], indent=2).encode()
