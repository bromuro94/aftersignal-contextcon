# SUBMISSION DRAFT — ContextCon: Remember Everything
Status: DRAFT, not submitted. No accounts created, no credentials held.

## Facts (official HackerEarth page, checked 2026-12-10)
- Deadline **17 Jan 2027 23:59 PT**; judging 18–24 Jan; winners Feb 2027.
- Prizes $10,000: $4,000 / $2,500 / $1,500 / $1,000 best shared memory /
  $1,000 people's choice. Solo or team 1–4, worldwide 18+, free.
- **Meko mandatory** as context layer (any model / MCP client allowed).
- Submit: demo video **<5 min**, public GitHub repo with setup instructions,
  optional docs (architecture, Meko use, token/relevance metrics).
- Scoring: Use of Meko 30% · Impact 25% · Technical execution 20% ·
  Innovation 15% · Presentation 10%.
- Registration needs: name, email, company, LinkedIn, GitHub.

## Theme choice
**Primary: 07 Best Auditability — "Show Your Work"** ("anyone should answer
'why did the agent do that?' in 2 minutes": trace end-to-end, readable,
span several agents, replay and resume — all four are literally our demo).
Secondary narrative: 05 Financial Planning (Planner remembers the person,
plan across areas, explain the advice) + Best Use of Shared Memory award
(agents build on each other's learning, clear decision-trace story).

## Title / tagline
**AfterSignal — Guardian Agents That Remember**
*Proof-of-life succession where every agent shares one memory, and every
release decision can be replayed, evidence included.*

## Description (paste-ready, edit after live-Meko run)
AfterSignal is a proof-of-life succession system: if the owner stops
checking in, a vault releases to a chosen successor — but only after
reminders, a grace period, and 2-of-3 guardian confirmations. The hard
problem is not the timer; it is trust over years. Four guardian agents
share one Meko datapack: the Planner stores the owner's succession and
financial instructions as shared memory; the Watcher records check-ins and
escalations; the Verifier independently searches shared memory for recent
proof-of-life before any confirmation is accepted (it never trusts the
Watcher's claim); the Auditor hash-chains every decision with the exact
evidence memory IDs and stores the trace as a Meko artifact. Release is
authorised only by a deterministic state machine and triggered on-chain by
a Reactive Network callback used as the idempotency key. Anyone can replay
the trace and answer "why did the agents do that?" in under two minutes —
and tampering with any entry breaks the chain.

## How Meko is used (30% criterion — be specific in final)
- One datapack per owner; `memory_add` private → `memory_promote` shared
  knowledge for plan, check-ins, escalations, confirmations, release.
- `context_search` for Verifier silence review + Planner plan recall at
  release (agents act on facts they never observed).
- `conversation_create/add_message` per decision (reasoning + plan fields).
- `artifact_put` for the versioned decision-trace JSON.
- TODO before submit: re-run demo live, screenshot datapack, replace mock
  metrics with live token/relevance numbers, note free-tier quota usage.

## ⚠️ Actions only Ivan can do (not done by agent)
1. Create **HackerEarth** account + register for ContextCon
   (name/email/company/LinkedIn/GitHub) — https://www.hackerearth.com/lp/challenges/contextcon
2. Create **Meko** account (free), create datapack, generate API key in
   Settings > API Keys (`mko_tkn_…`), share via secure vault only — never chat.
3. Join ContextCon Discord (optional, for people's-choice visibility).
4. Approve public GitHub repo + final video before submission.
Then agent: live run, metrics, video <5min, fill submission form.

## Honest limitations to state
- Current metrics are from the offline mock (see README); live numbers TBD.
- Reactive callback integration is designed/interfaced here; live RSC vault
  exists in the earlier AfterSignal build, not wired into this repo yet.
- Demo uses simulated days and no real assets.
