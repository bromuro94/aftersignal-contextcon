"""Demo: python -m aftersignal_contextcon.demo
Simulated 60-day timeline (no real waiting, no real assets, no chain tx).
With MEKO_API_KEY set it runs against live Meko MCP; otherwise local mock.
"""
from __future__ import annotations

import json

from .agents import GuardianTeam
from .escalation import Policy
from .meko_client import make_client


def run() -> GuardianTeam:
    client = make_client()
    print(f"Context layer: {client.mode}")
    policy = Policy(owner="Ivan", successor="successor-wallet",
                    guardians=["guardian-ana", "guardian-ben", "guardian-cleo"],
                    quorum=2, checkin_interval_days=30,
                    reminder_window_days=7, grace_days=14)
    team = GuardianTeam(client, policy)

    team.setup_plan(day=0,
                    successor_instructions="release vault to successor after "
                    "51 days silence, 2-of-3 guardian confirmation; notify family first",
                    asset_notes="vault holds tokenised stocks and stablecoins; "
                    "successor prefers staged release over 3 tranches")
    print("day 0   plan recorded by Planner, promoted to shared memory")
    print("day 10  ", team.owner_checkin(10, channel="mobile app"))
    print("day 39  ", team.advance(39))          # 29d silent: still ACTIVE
    print("day 40  ", team.advance(40))          # 30d: REMINDED
    print("day 47  ", team.advance(47))          # 37d: GRACE
    print("day 50  ", team.guardian_confirm(50, "guardian-ana",
                                            "called twice, no answer"))
    print("day 55  ", team.advance(55))          # grace not elapsed yet
    print("day 61  ", team.guardian_confirm(61, "guardian-ben",
                                            "visited, house empty, mail piling up"))
    print("day 61  state:", team.esc.state.value)  # READY_TO_RELEASE
    result = team.release(61, reactive_tx="reactive-callback-demo-key-001")
    print("day 61  ", result["why"])
    print("plan recalled by Planner at release:", result["plan_recalled"][:1])
    print("trace artifact:", result["trace_artifact"])
    print()
    print(team.audit_report())
    print()
    print("METRICS", json.dumps(team.metrics_report(), indent=2))
    return team


if __name__ == "__main__":
    run()
