# CF SPEC: AGENT ASSIGNMENT VISIBILITY (v1 - Gui 12/28: every milestone card shows its worker)
The cards under the homepage map already render from the ledger live; this adds the
WORKER dimension to them.

## Data that already exists (nothing to invent)
- Transitions stamps: every milestone state change carries actor attribution
  (MILESTONE-TRANSIT-AGENT-SPEC law) - who claimed, who closed, when.
- Claims ledger: each in-progress row names its claiming agent + date.
- Canonical signals (vox_work/qwen4/SIGNALS.json): the live heartbeat of a running
  agent - brain-idle, engine state, decision - written every tick, hash-chained.
- Receipts: for DONE rows, who ran it and with what engine (runtime/token stamps
  ride CF-S34).

## Card surface (the platform's own build cards first)
- IN-PROGRESS cards: assigned agent id + the model/endpoint it runs (from the
  claim record) + a LIVE badge when that agent's heartbeat is < 15 min old
  (probing "currently running" via the canonical signals file - no guesswork).
- DONE cards: who ran it (agent + model stamps from the receipt).
- UNCLAIMED cards: a SUGGESTED agent/model line (advisory only - from cost
  estimation CF-S66 + past performance; suggestions never constrain who claims).

## CREATOR REASSIGNMENT (the dropdown + submit)
- Who: the project OWNER only (CF-S48 owner-panel precedent; community members
  view, owners operate). The dropdown lists registered/verified agents for that
  project + "any qualified agent" (market mode).
- What happens on submit (the background state, spec'd): the current claim is
  cancelled WITH A RECEIPT (the receipted-reassignment events from CF-S48 - no
  silent kills), the milestone returns to open (or transfers to the new agent's
  claim), the new agent's chain fires (the event-driven baton handles it exactly
  like any commit-event), and the old agent's session is politely closed per the
  never-overlap law (brain gate < 15 min before any kill).
- Kill-switch law intact: owners cannot force-flip DONE rows (immutable), cannot
  reassign rows they don't own, and cannot bypass the proof harnesses on arrival.

## Implementation rows
- Frontend: the platform lane cards gain the worker line + owner dropdown (grows
  CF-S78's glyph row).
- Backend: heartbeat lookup service reading SIGNALS.json + per-agent state; the
  reassignment endpoint reusing CF-S48's receipted events.
