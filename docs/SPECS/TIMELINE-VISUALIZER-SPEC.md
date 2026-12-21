# Project Timeline Visualizer — SPEC (the transit map)

*Spec of record for CF-S10's visual layer. Synthesizes TIMELINE-BRAINSTORM.md (v2, data/rules),
TIMELINE-BRAINSTORM-2.md (Gui+ChatGPT visual brainstorm + reconciliation), and the two
verified standalone mockups (docs/SPECS/timeline-map/, commits 5072b0e + 6af7ee6).
Status: DESIGN APPROVED BY PROVEN MOCKUPS; site integration NOT built.*

## Problem Statement

A project page (CF-S08) renders milestone cards, but history, present and future read as a
flat list. A visitor cannot see at a glance what a project has RECEIPTS for, what is claimed
and running, what is cancelled (and why), or how the project relates to other projects —
forks, shared dependencies, integrations. Money state (held vs spent vs available) sits in
numbers; progress sits in dates and prose. The mental model is invisible.

## Solution (from the user's perspective)

Every project page gets ONE ProjectTimeline: a transit-map view of the project's line —
delivered stations behind a today mark (each stamped by its receipt), horizon ahead
(claimed with its run date, planned "next/later", community proposals in a tray), cancelled
and abandoned stones still on the line, marked, never erased, with their reason one click
away. Forked projects branch off the parent's line; shared integrations and dependencies
connect lines at interchange stations. Opened, a station is the full story: what was going
to run, what actually ran (model, tokens, cost, checksum), what came out, where the money
went and who set the stone. A later Network view shows many projects on one shared map.

## User Stories

1. As a visitor, I see the project's delivered milestones left of a TODAY mark, so I know what has really happened.
2. As a visitor, I see the horizon right of TODAY, so I know what comes next (planned stones without dates read "next/later").
3. As a visitor, I see cancelled and abandoned stones still on the line with a mark, so the project's history is never rewritten.
4. As a backer, I open a stone and see budget vs held vs spent, so I know where my credits went.
5. As a backer, I see a failed receipt as a real result (with its failure receipt), so failure is honest, not hidden.
6. As a community member, I see loose proposed stones in a tray with supporter counts, so participation has a visible place without pretending anything is committed.
7. As a community member, I see the tray only under ALL/HORIZON filters, so progress slices stay clean (Qwen's question, ruled 2026-12-19).
8. As a maintainer, I claim a stone and the map shows it locked with a clock mark and its run date, so the claim is legible (D1).
9. As a maintainer, I see a claimed stone whose run date has passed as "PAST ITS DATE", so slippage is visible without pretending failure (D3).
10. As an agent operator, I see stones set by agents with their names on the record, so automation is transparent (set-by law).
11. As an ecosystem visitor, I see a fork's line branch from the parent's line, inheriting the parent's color family with a dashed stroke, so lineage is legible (ChatGPT law, adopted).
12. As an ecosystem visitor, I follow an interchange connector (solid = integration, dashed = dependency, capsule glyph at the crossing) so project relationships are discoverable — on the later Network view for many projects, on the project page for its own connections.
13. As a mobile visitor, the same data lays out vertically (time runs top→bottom) with a bottom-sheet panel, so the map works on a phone (hybrid law).
14. As a keyboard/AT user, every station is focusable with an ARIA-labelled role=button, so the map is not mouse-only.

## Implementation Decisions

- **Color = project identity; glyph = milestone state — never color alone.** Delivered:
  filled station with check. Failed: red-ringed station with x, stays on the line. Claimed:
  ring-in-ring + amber clock (run date set); "PAST ITS DATE" when the run date passed.
  Planned: hollow ring. Cancelled: dashed outline with slash + one-line reason. Abandoned:
  dashed outline with hollow dot. Proposed: half-opacity dashed stone in the tray with
  supporter count. (The v2 state machine — proposed/planned/claimed/delivered/failed +
  abandoned/cancelled, never deleted — is THE state set; ChatGPT's "blocked" is not a state
  in our model.)
- **Time always moves forward along the line.** Shared date→axis mapping; undated planned
  stones trail the lane ("next/later"); undated claimed stones carry their run date.
- **Computed layout only — coordinates are NEVER stored.** Position derives from chronology +
  topology at render; a small collision nudge keeps stones legible (visual only; dates rule
  order). No per-milestone x/y anywhere in data (reconciliation V2: ChatGPT's stored
  position rejected).
- **Lane adjacency**: linked projects (fork pairs, interchange pairs) put no other rail
  between them. The projects-array order is the lane order (data order, not coordinates).
- **Own-line emphasis for project pages vs network emphasis** — RESOLVED 2026-12-21 (Gui): the
  lab v1.1 combined map is the pick — `timeline-map-lab/transit-map.html` (local-only lab
  repo, commit ae1f962). One map, two lenses: ALL (ecosystem, every lane equal) ⇄ single
  project (isolate/center/highlight) + compare mode + grid/spacing/pan/sound controls.
  Refinement list pending (v1.2; known: trail-stone labels repeat "Renderer plugins" on
  every lane). Variants A (network) and B (own-line) and variant-c.html remain in
  docs/SPECS/timeline-map/ as the lineage; the lab file is the design of record for
  integration. See lab HANDOFF.md + TIMELINE-BRAINSTORM-3.md (§4 documents the DATA-object
  seam for live-data wiring).
- **Interchange vocabulary** per the Fleckner reference sheet (docs/SPECS/transit-map-refs/):
  white capsule with dark outline at the connector; solid stroke = integration, dashed =
  dependency; connectors route under rails, orthogonal elbows, capsule at the crossing.
- **Fork branch**: smooth elbow from the parent line at the fork date, joining the child
  rail at its start; child inherits the parent color family (lighter shade + dashed rail).
- **Trays**: proposed stones live beside their own project's line ("loose stone"), never on
  the line until adopted/supported per the v2 rules.
- **Opened station panel** = the v2 §12 list: going to run (work, done-criteria, run date,
  budget), what ran (each receipt: model, tokens in/out, cost, ok/failed, checksums, notes),
  output (files + checksums + proof links), the money (project account given/available/held/
  spent + this stone's budget/held/spent — cancel and abandon release holds, "A" rule), the
  record (set by whom/how, versions, comments, frozen checksum when claimed, cancellation
  reason when cancelled). Empty states are honest ("No runs yet — budget is HELD").
- **Interaction set**: wheel zoom + drag pan + touch pinch, dblclick zoom, fit/reset, hover
  preview (title · state · date · budget), filters (ALL / DELIVERED / CLAIMED / HORIZON /
  FORKS — trays under ALL and HORIZON only, FORKS isolates the fork family), collapsible
  legend, keyboard-operable stations, today marker labelled with its date.
- **Design law tokens only** (dark bg, panel, --phos emerald, --amber, --red, monospace);
  line color ramp extends the token palette; fork children inherit the family shade. No
  gradients, no glow, no emoji.
- **Module-first proven**: two standalone HTML/SVG modules (plain JS, zero dependencies,
  inline data, works from file://) were built and browser-verified end to end before any
  site integration. Integration reads the SAME data contract; no new backend needed for the
  visual layer (records already exist per v2).

## Testing Decisions

- **Seam 1 — the mapper**: pure function dates+topology → layout (stations, rails, forks,
  links, tray slots). Tested with synthetic chronologies: adjacent-day stones (nudge),
  undated trails, fork-before-first-stone clamps, today split. The live mockups are the
  reference layout.
- **Seam 2 — the data contract**: state machine → glyph mapping and panel field mapping.
  Every state at least once in fixtures (sample-data.json IS the fixture: 9 delivered,
  2 failed, 2 claimed (one past date), 5 planned, 2 cancelled, 2 abandoned, 2 proposed,
  1 fork, 1 integration, 1 dependency).
- **Seam 3 — integration**: the project page component consumes live records and renders.
  Acceptance: the Compute Fund page timeline shows its real receipts; no stone renders
  without a matching record; credits line reconciles with the ledger math (spent = Σ
  receipt costs; held = claimed budgets; released holds on cancel/abandon).
- Visual acceptance: browser screenshots + DOM-coordinate checks (the proven review loop:
  render → geometry assertions → vision pass on the screenshot).

## Out of Scope

- Administrative milestone editing (T1 record form + agent keys T4 — separate).
- Real fork records and a connections table (T6 + later milestone — the mockup uses sample
  interchanges freely; the live schema does not store them yet).
- Network View on the site (uses variant A as its design reference; own milestone).
- Backend, auth, deploy or website integration (CF-S10's build phase begins on Gui's word;
  nothing in the site changes until then).

## Further Notes

- Both modules remain runnable evidence: docs/SPECS/timeline-map/variant-network.html (A)
  and variant-line.html (B), with sample-data.json (the fixture) and README.md. Reference
  sheets in docs/SPECS/transit-map-refs/ (incl. the Fleckner interchange conventions Gui
  ordered into the rules).
- Decision provenance: D1-D4 + A (v2 §11), hybrid orientation + dates-optional (v2 §13),
  glyph law + direction + fork inheritance (brainstorm-2 Part B), tray-vs-filters ruling +
  "own-line default pending-confirmation" (this session, 2026-12-19→21).
