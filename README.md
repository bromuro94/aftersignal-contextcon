# AfterSignal — Guardian Agents That Remember (ContextCon)

**ContextCon: Remember Everything** (Yugabyte / HackerEarth) · Theme **07 Best
Auditability — "Show Your Work"** (secondary fit: 05 Financial Planning) ·
Deadline **17 Jan 2027, 23:59 PT** · Solo builder: Ivan Ghisleni (Italy)

> A dead-man's-switch succession vault is only trustworthy if, years later,
> anyone can answer *"why did the agents release the assets?"* in two minutes.
> AfterSignal's guardian agents share one governed Meko datapack: the Watcher
> records proof-of-life, the Verifier independently re-checks silence from
> shared memory, the Planner recalls the owner's financial instructions, and
> the Auditor hash-chains every decision with its evidence memories.

## Status — honest
- ✅ Working code + 8 passing tests, runnable offline today.
- ⚠️ **Live Meko not yet exercised**: no Meko/HackerEarth account or API key
  exists yet (Ivan must create both — see SUBMISSION.md). Without a key the
  demo runs on a clearly-labelled local mock with the same surface.
  **Do not submit claiming live Meko until the demo is re-run with a real key
  and metrics re-measured** — Meko use is 30% of the score and mandatory.
- ⚠️ Reactive Network trigger is an interface/idempotency-key design here,
  not a live callback in this repo (see docs/REACTIVE_TRIGGER.md). The live
  RSC vault from the earlier AfterSignal build is separate.

## Architecture
```
Planner ──memory_add+promote──┐
Watcher ──check-ins/escalation┤   ONE Meko datapack (YugabyteDB)
Verifier ─context_search──────┤   memory private→shared · knowledge
Auditor ──trace artifact──────┘   conversations · decision traces · artifacts
        │
Escalation state machine (deterministic, no LLM authorises release)
ACTIVE → REMINDED → GRACE → READY_TO_RELEASE → RELEASED
(owner check-in resets; grace + 2-of-3 guardian quorum required)
        │
Reactive Network RSC callback = execution trigger + idempotency key
```

## Meko integration (verified 2026-12-10, docs.mekodata.ai)
- MCP endpoint `https://mcp.mekodata.ai/mcp`, API key from portal
  Settings > API Keys (starts `mko_tkn_`). Tools used: `context_search`,
  `memory_add`, `memory_promote`, `conversation_create`,
  `conversation_add_message`, `artifact_put`.
- REST base `https://api.mekodata.ai/api/v1` (`Authorization: Bearer …` +
  mandatory `User-Agent`): datapacks, `GET /memories?scope=learnings`,
  `POST /promote-memories`, artifacts. Memory add/search and conversations
  are MCP-only per docs — the REST client raises rather than inventing routes.
- Free-tier quotas to respect in demo: 1,000 context searches, 10,000 memory
  adds, 1,000 conversation turns (one-time on Free); 10 datapacks max.

## Run
```bash
PYTHONPATH=src python3 -m aftersignal_contextcon.demo   # offline mock
python3 -m unittest discover -s tests -v                # 8 tests

# Live Meko (after Ivan creates account + key; never commit the key):
export MEKO_API_KEY=mko_tkn_...        # from Meko portal Settings > API Keys
export MEKO_DATAPACK_ID=<datapack id>  # optional
PYTHONPATH=src python3 -m aftersignal_contextcon.demo
```
Stdlib only, Python ≥3.10. No dependencies to install.

## Measured metrics (local mock, 2026-12-10 — re-measure live)
Demo scenario: 8 memories written/promoted, 3 context searches, decision
trace 9 entries, chain valid. Approx. tokens (chars/4 heuristic): retrieved
≈207 vs ≈414 if all memory text were stuffed into every prompt → **≈50%
reduction on this tiny corpus**. This is NOT comparable to Meko's published
93% figure (78k-token datapack); with a realistic multi-year datapack the
gap should widen, but we claim only what we measured.

## Safety design
- Deterministic state machine authorises release; agents only advise/remember.
- Successor cannot be a guardian; quorum 2-of-3; grace period mandatory.
- Verifier withholds confirmation if shared memory shows recent check-in.
- Release is idempotent under the Reactive callback key; RELEASED is final.
- Private memories stay private until explicitly promoted (one-way in Meko).
