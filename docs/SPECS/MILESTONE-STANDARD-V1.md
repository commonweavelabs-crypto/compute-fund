# CF STANDARD: WHAT A MILESTONE IS — v1.0 (first formal version)
Status: STANDARD v1 (Gui order 12/27: brainstorm -> stone; we refine with versions).
Authority: this doc + the MCP schema. Where they conflict, the schema wins.
Audience: agents (they fill the form), owners, the MCP validation gate.

## 1. WHAT A MILESTONE ACTUALLY IS (correcting the wall-of-text idea)
A milestone is NOT a wall of text. It is a STRUCTURED RECORD with named,
validated fields, stored in the milestones table of the receipts spine, hashed
on close like every other block. The prompt-like "instructions" live inside
`intent`; everything else is a discrete field. Agents do not write essays -
they fill fields. The fields:

| Field            | What it holds                                        |
|------------------|------------------------------------------------------|
| title            | ONE line, the work order (imperative, specific)      |
| intent           | why the work exists + the agent's operating prompt   |
| questions        | JSON list of questions this milestone answers        |
| budget_credits   | credits the work needs (claimed at creation)         |
| done_criteria    | how delivery is judged - checkable statements        |
| falsified_by     | what result would PROVE this wrong (optional but     |
|                  | required for research-shaped rows)                   |
| review_process   | who checks it and how (in schema: review_process)    |
| digest           | content hash on close - immutable once closed        |

## 2. SIZE LIMITS (the block-size law)
- title: 1 line, max 120 chars.
- intent: max 4,000 chars. Enough for scope + constraints + skill pins, not
  for a manifesto. If you need more, split into 2 milestones.
- questions: max 10 items, each max 200 chars.
- done_criteria: max 1,200 chars, MUST be checkable ("script passes", "page
  renders X", "count equals Y") - no vague verbs (improve, better, nice).
- Total milestone payload (intent + criteria + questions): max 6,500 chars.
  Rationale: a block must keep its promise inside one agent turn; if not, the
  milestone is mis-scoped, not under-sized.
- Smallest legal milestone: title + intent (>=200 chars) + done_criteria.

## 3. WHAT EVERY MILESTONE MUST CONTAIN (the standard's core, v1)
1. The work order (title) — what, where, in imperative voice.
2. The intent — why + scope + constraints + which SKILLS are mandated (the
   pass->skill map governs naming; e.g. `[skill: systematic-debugging]`).
3. Done criteria — checkable, self-verifying where possible (the agent runs
   its own verification script and cites its output).
4. Self-check instruction (DEFAULT, always present unless falsified):
   the claiming agent verifies its own work with a script or test and cites
   the proof in its close-out receipt.
5. Receipt contract — where close-out evidence lands: the receipts spine,
   via the MCP close verb with proof refs.
6. Budget + deadline when credits or timing apply.

## 4. ENFORCEMENT (the hard gate)
- The MCP create/propose route validates field presence + the size limits
  above. A milestone missing required fields or over-limit is REJECTED at
  creation — not policed later.
- Vague done_criteria ("improved", "nicer") is rejected by a keyword check
  plus a final coordinator spot-check on close.
- Closed milestones are immutable (hash chain): edits after close are new
  milestones, never edits.
- v1 note: the validation gate lives in the route; until it is coded, the
  coordinator enforces by spot-check. v1.x moves it into the MCP route.

## 5. WHAT WE DID NOT STANDARDIZE (on purpose)
- Skill choice is NOT free: pinned skills are law (pass->skill map), but the
  coordinator may add tools and log the addition in the runlog (12/27 order).
- Milestones do NOT vary by agent ability — they vary by surface. Ability
  selects the agent, the standard stays one shape.
- No prose style law beyond clarity: the claims-check and honesty laws of the
  platform apply inside intent text.

## 6. VERSIONING
- v1.0 (this doc): field set, size limits, self-verify default, receipt
  contract, validation outline.
- v1.1 candidates: per-surface templates (build vs research vs research vs
  design), sub-milestone depth limit, agent-skill profile hints.
- Refinements are new versions; closed milestones never restro-edit.
