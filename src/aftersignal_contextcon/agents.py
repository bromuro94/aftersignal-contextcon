"""Guardian agents sharing one Meko datapack.

Watcher   — tracks proof-of-life signals, writes private memories,
            promotes escalation-relevant facts to shared knowledge.
Verifier  — independently re-checks silence via context_search before
            any guardian confirmation (never trusts the Watcher's word).
Planner   — financial-planning memory: successor instructions, asset
            notes, preferences (Theme 05), recalled years later.
Auditor   — owns the hash-chained decision trace; stores it as a Meko
            artifact and can replay "why" in one screen.

Shared-memory point: the Verifier and Auditor act on facts they never
observed — they retrieve what the Watcher/Planner promoted.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from .audit import AuditLedger
from .escalation import Escalation, Policy, State
from .meko_client import MekoClient


def approx_tokens(text: str) -> int:
    return max(1, len(text) // 4)  # rough chars/4 heuristic, labelled as such


@dataclass
class Metrics:
    context_searches: int = 0
    memories_written: int = 0
    memories_promoted: int = 0
    retrieved_tokens_approx: int = 0
    stuffed_tokens_approx: int = 0  # if whole datapack text were stuffed in prompt

    @property
    def token_reduction_pct(self) -> float:
        if not self.stuffed_tokens_approx:
            return 0.0
        return 100.0 * (1 - self.retrieved_tokens_approx / self.stuffed_tokens_approx)


@dataclass
class GuardianTeam:
    client: MekoClient
    policy: Policy
    ledger: AuditLedger = field(default_factory=AuditLedger)
    metrics: Metrics = field(default_factory=Metrics)
    esc: Escalation = field(init=False)
    conversation_id: str = ""
    _all_memory_text: list[str] = field(default_factory=list)

    def __post_init__(self):
        self.esc = Escalation(self.policy)
        self.conversation_id = self.client.conversation_create(
            "auditor", session_id=f"aftersignal-{self.policy.owner}",
            title=f"AfterSignal succession for {self.policy.owner}")

    # -- memory helpers -------------------------------------------------
    def _remember(self, agent: str, text: str, promote: bool = False,
                  metadata: dict | None = None) -> str:
        m = self.client.memory_add(text, agent_id=agent, metadata=metadata or {})
        self.metrics.memories_written += 1
        self._all_memory_text.append(text)
        if promote and m.id:
            # Promotion = private -> shared knowledge (one-way in Meko;
            # only owner/maintainer may promote — the datapack owner here).
            self.client.memory_promote([m.id], agent_id=agent)
            self.metrics.memories_promoted += 1
        return m.id

    def _recall(self, agent: str, query: str, limit: int = 5) -> list[dict]:
        result = self.client.context_search(query, agent_id=agent, limit=limit)
        self.metrics.context_searches += 1
        hits = result.get("memory", []) if isinstance(result, dict) else []
        retrieved = " ".join(h.get("text", "") for h in hits)
        self.metrics.retrieved_tokens_approx += approx_tokens(retrieved) if retrieved else 0
        self.metrics.stuffed_tokens_approx += approx_tokens(" ".join(self._all_memory_text))
        return hits

    def _trace(self, day: float, agent: str, action: str, rationale: str,
               evidence: list[str] | None = None, before: str = "", after: str = ""):
        entry = self.ledger.append(agent, action, rationale, evidence or [],
                                   before, after, ts=day)
        self.client.conversation_add_message(
            self.conversation_id, agent_id=agent,
            user_input=f"day {day:g}: {action}", output=rationale,
            reasoning=f"trace #{entry.seq} hash {entry.hash[:16]}",
            plan=[f"{before or '-'} -> {after or '-'}"])
        return entry

    # -- workflow --------------------------------------------------------
    def setup_plan(self, day: float, successor_instructions: str, asset_notes: str):
        """Planner records the financial plan once; other agents recall it."""
        mid1 = self._remember("planner",
                              f"Succession plan owner {self.policy.owner} successor "
                              f"{self.policy.successor}: {successor_instructions}",
                              promote=True, metadata={"kind": "plan"})
        mid2 = self._remember("planner", f"Asset notes: {asset_notes}",
                              promote=True, metadata={"kind": "assets"})
        self._trace(day, "planner", "record succession plan",
                    "owner instructions stored as shared memory so every guardian "
                    "agent works from the same plan", [mid1, mid2], "", State.ACTIVE.value)

    def owner_checkin(self, day: float, channel: str = "app"):
        before = self.esc.state.value
        why = self.esc.check_in(day, self.policy.owner)
        mid = self._remember("watcher",
                             f"Proof of life check-in owner {self.policy.owner} "
                             f"day {day:g} via {channel}", promote=True,
                             metadata={"kind": "checkin", "day": day})
        self._trace(day, "watcher", "owner check-in", why, [mid], before, self.esc.state.value)
        return why

    def advance(self, day: float) -> str:
        before = self.esc.state.value
        why = self.esc.tick(day)
        if self.esc.state.value != before:
            mid = self._remember("watcher",
                                 f"Escalation {before} to {self.esc.state.value} day {day:g}: {why}",
                                 promote=True, metadata={"kind": "escalation", "day": day})
            self._trace(day, "watcher", "escalate", why, [mid], before, self.esc.state.value)
        return why

    def verifier_review(self, day: float) -> dict:
        """Verifier independently searches shared memory for any recent
        check-in the Watcher might have missed, before guardians confirm."""
        hits = self._recall("verifier",
                            f"proof of life check-in owner {self.policy.owner}")
        checkin_days = [h.get("metadata", {}).get("day") for h in hits
                        if h.get("metadata", {}).get("kind") == "checkin"]
        latest = max([d for d in checkin_days if d is not None], default=None)
        verdict = {
            "latest_checkin_day_in_shared_memory": latest,
            "silent_days": (day - latest) if latest is not None else None,
            "evidence_memory_ids": [h.get("id", "") for h in hits],
            "safe_to_confirm": latest is not None and day - latest >=
                self.policy.checkin_interval_days + self.policy.reminder_window_days,
        }
        self._trace(day, "verifier", "independent silence review",
                    f"searched shared memory (not Watcher's claim): latest check-in "
                    f"day {latest}, silent {verdict['silent_days']}d, "
                    f"safe_to_confirm={verdict['safe_to_confirm']}",
                    verdict["evidence_memory_ids"], self.esc.state.value, self.esc.state.value)
        return verdict

    def guardian_confirm(self, day: float, guardian: str, note: str = "") -> str:
        verdict = self.verifier_review(day)
        if not verdict["safe_to_confirm"]:
            msg = f"confirmation by {guardian} withheld: verifier found recent activity"
            self._trace(day, "verifier", "withhold confirmation", msg,
                        verdict["evidence_memory_ids"],
                        self.esc.state.value, self.esc.state.value)
            return msg
        before = self.esc.state.value
        msg = self.esc.guardian_confirm(day, guardian, note)
        mid = self._remember("verifier",
                             f"Guardian {guardian} confirmed silence day {day:g} {note}",
                             promote=True, metadata={"kind": "confirmation", "day": day})
        self._trace(day, "verifier", "guardian confirmation", msg, [mid],
                    before, self.esc.state.value)
        return msg

    def release(self, day: float, reactive_tx: str = "") -> dict:
        """Release only from READY_TO_RELEASE. reactive_tx = idempotency key
        from the Reactive Network callback that triggered execution."""
        key = reactive_tx or f"manual-day-{day:g}"
        before = self.esc.state.value
        why = self.esc.release(day, key)
        plan_hits = self._recall("planner",
                                 f"succession plan successor {self.policy.successor}")
        mid = self._remember("auditor",
                             f"Release executed day {day:g} to {self.policy.successor} "
                             f"trigger {key}: {why}", promote=True,
                             metadata={"kind": "release", "day": day})
        self._trace(day, "auditor", "release to successor", why,
                    [mid] + [h.get("id", "") for h in plan_hits],
                    before, self.esc.state.value)
        artifact = self.client.artifact_put(
            "decision-trace.json", self.ledger.to_json(), "application/json")
        return {"why": why, "trace_artifact": artifact,
                "plan_recalled": [h.get("text", "") for h in plan_hits]}

    def audit_report(self) -> str:
        return self.ledger.replay()

    def metrics_report(self) -> dict:
        m = self.metrics
        return {
            "client_mode": self.client.mode,
            "context_searches": m.context_searches,
            "memories_written": m.memories_written,
            "memories_promoted_to_shared": m.memories_promoted,
            "retrieved_tokens_approx_chars_div_4": m.retrieved_tokens_approx,
            "stuffed_baseline_tokens_approx_chars_div_4": m.stuffed_tokens_approx,
            "token_reduction_pct_vs_stuffing_local_mock": round(m.token_reduction_pct, 1),
            "note": "Local mock keyword retrieval; re-measure on live Meko before submitting.",
        }
