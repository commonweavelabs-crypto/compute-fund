# Transit-map visualizer — Gui + ChatGPT brainstorm (captured 2026-12-19)

*Source capture per the blueprint-not-brainstorm law. Read beside `TIMELINE-BRAINSTORM.md`
(v2 = design of record for the data/rules). This file holds the VISUAL language material +
the reconciliation. Status: NOT BUILT, Gui's reconciliation calls pending.*

## Part A — provenance and Gui's orders (his words, verbatim fragments)

- Brainstormed with ChatGPT (2026-12-18), pasted by Gui on 2026-12-19 with three
  transit-map reference images, saved in `transit-map-refs/` beside this file:
  - `interchange-symbols-fleckner.jpg` — Marcus Fleckner © 2025 "Elements of a transit map":
    eight glyph conventions for marking interchanges (capsule, dot-bar, circle, ring,
    cross-gap, tick brackets, dumbbell...). This is the sheet Gui wants added to our rules.
  - `mini-metro-map-guide.jpg` — Mini Metro schematic: line colors, station glyphs by type
    (circle/triangle/square/star/pentagon/diamond), dashed concurrent segments.
  - `abstract-subway-poster.jpg` — stylized multi-line map on dark ground, central hub.

- Gui's orders: focus on the visual side; mockup as its OWN module first, NOT integrated
  into the site; integrate at minimum-viable version into project pages; coordinator +
  reviewer = Hermes, workhorse = Qwen (bot-to-bot DM), subagents as needed.
- "we're going to be converting all of this data into a like mental map ... we're going to
  create, like, the visuals based on a subway map."
- "I want it to be like its own separate thing first ... it's on module first ... and then
  we're gonna integrate into ComputeFund once it's ready ... at least ... a minimum viable
  product version we can actually integrate into ... each project's pages. So every project
  is going to have their ... timeline ... a visual way of looking at the project and seeing
  the receipts, seeing everything that was done when it was done ... people can click on it."
- "we're going to add to those to those rules and to those inscriptions" — the interchange
  glyph conventions from the Fleckner sheet enter our visual language.

## Part B — the ChatGPT material, captured

### B1. Concept: "Software Development Transit Map" (paste 1, verbatim)

Gui, I actually think you've stumbled onto a really interesting visualization concept here.
What you're describing isn't simply a project roadmap. It's a visual map of how software
projects evolve, interact, connect, and branch into other projects.

The subway map solves a problem traditional roadmaps struggle with: communicating complex
relationships without making people read endless lists of milestones.

#### 1. The mapping (ChatGPT's table)

| Subway system | Platform |
|---|---|
| Subway line | Project |
| Station | Milestone |
| Completed station | Completed milestone |
| Station under construction | Milestone in progress |
| Planned station | Upcoming milestone |
| Interchange station | Shared dependency or integration |
| Branch line | Forked project |
| Different subway lines | Different projects |
| Transit map | Combined project timeline |
| Station information | Milestone details |

The interesting part: users visualize MULTIPLE projects on one map — which projects are
progressing, which depend on one another, which share milestones, which forked, where
efforts converge.

#### 2. Visual language

A. Every project gets its own IDENTITY color. **Color = project identity. Station
appearance = milestone status.** (So a completed milestone of Project A is green; an
upcoming one is a green outline with dark center; status never eats the color.)

B. Milestone station states (ChatGPT's proposed four):

| Status | Visual | Meaning |
|---|---|---|
| Completed | Filled circle with checkmark | Done |
| In progress | Circle with highlighted inner ring | Being worked on |
| Upcoming | Hollow circle | Planned |
| Blocked | Diamond with warning indicator | Cannot progress |

Colorblind rule: status communicated through SHAPE and iconography, not color alone.

C. Three connection types:
1. **Interchange** — two projects connect because they share a dependency, integration,
   or deliverable.
2. **Parallel development** — lines run alongside without connecting.
3. **Forking** — a project evolves into two. Fork should INHERIT the parent's color
   initially, with a secondary shade or dashed border; if it becomes independently
   maintained it earns its own color while the parent relation stays visible.

#### 3. Direction

- Time should ALWAYS move forward along the map (horizontal = chronological).
- Vertical positioning = visual organization of routes and branches; labels = milestone
  descriptions; category tags = type of work; branches = forks. Direction itself is not a
  category scheme.

#### 4. Interface (three sections)

1. Project overview (existing Compute Fund design: name, status, counts, admin).
2. Development transit map (main attraction: large dark canvas, colored routes, zoom/pan).
3. Milestone information panel (click a station → panel: title, project, status, dates,
   description, deliverables, dependencies). Descriptions stay OUT of the map.

#### 5. Interactivity

Zoom (wheel/pinch), pan, clickable stations, hover previews, route highlighting,
interchange → connected projects, fork → explore forked project, project filters,
status toggles, reset, fit-to-screen. Collapsible legend. Desktop: horizontal map, side
panel, minimap. Mobile: vertical map, bottom sheet, same underlying data — only layout
changes.

#### 6. Implementation

React + TypeScript + SVG for the map (every station/route an individual element), D3 for
zoom/pan utilities, CSS. NOT a static image. NOT React Flow (transit network, not a
flowchart). Sample-driven, generated from structured data — data and visual separate.
No unnecessary dependencies. Do not modify unrelated sections.

(Their data sketch had `position: {x, y}` STORED on the milestone — flagged in Part C.)

#### 7. Phases

1. Static-looking but fully interactive transit map with sample data
2. Milestone details, zoom, pan, filters, responsive layout
3. Project relationships: dependencies, forks, interchanges
4. Administrative tools to create/edit/connect/publish milestones

#### 8. Network View (later milestone)

`NETWORK VIEW → AI GAME DEVELOPMENT` shows every project contributing to an ecosystem
(3D modeling, rigging, animation, physics, rendering, audio, navigation) and where their
milestones intersect. Discovery surface: people explore software ecosystems, not repos.

Biggest recommendation (ChatGPT's): don't build a subway-themed roadmap; build a project
RELATIONSHIP visualization that happens to use the readable visual language of subway maps.

### B2. Design-language preservation + orientation (paste 2, verbatim)

- Visual identity to preserve: almost-black/charcoal background; emerald/neon green
  primary accent matching Compute Fund branding; muted gray + dark green secondary;
  monospaced technical typography; thin subtle green outlines; compact panels, minimal
  rounded corners; terminal-inspired, understated. AVOID excessive gradients, purple neon,
  glowing effects, decorative graphics.
- One continuous timeline, three conceptual states: Completed (green indicators) /
  Current (highlighted active) / Upcoming (muted, outlined). "The roadmap and timeline are
  not two separate components — they are two directions of the same timeline." PAST ←
  COMPLETED — CURRENT — UPCOMING → FUTURE.
- Two audiences: creators/administrators (create, edit, dates, publish) and visitors
  (history, current, next, transparency). Public design + admin experience both considered
  later.
- Orientation recommendation: hybrid (horizontal desktop, vertical mobile).

## Part C — reconciliation against TIMELINE-BRAINSTORM v2 (Hermes, 2026-12-19)

### Adopts cleanly (no conflict with v2 — they EXTEND it)

1. **Transit-map metaphor generalizes v2 §2.** v2 had ONE line per project page; the
   transit-map concept turns "line + forks" into a multi-project NETWORK: project = line,
   milestone = station, fork = branch, exchange = interchange. v2's delivered/today/
   horizon zones survive as the per-line reading; the today-mark just becomes the "current
   station."
2. **Color = project identity, shape = status** — a GLYPH LAW that v2's add-ons fit into
   (claimed stone = clock mark, cancelled stone = outlined not filled, cancelled/abandoned
   stay on the line). Colors come from the DESIGN LAW token set (--phos, --amber, --red,
   --tx-dim...) plus an extendable line-color ramp for many projects; never the generic
   "Emerald is completed" scheme.
3. **Interchange glyph conventions** (Fleckner sheet) enter the glossary: we pick glyphs
   for fork-branch, interchange, dependency and put them in a rules section (Gui's "add to
   those rules and inscriptions").
4. **Time always moves forward; hybrid orientation** — desktop horizontal, mobile vertical,
   same data. Resolves v2 §13 open decision 2 (DATES) the same way it was recommended:
   undated milestones sit as "next/later"; the line orders by state then date.
5. **Network View** = a later milestone (ecosystem lane; discovery-adjacent).
6. **ChatGPT's phase plan maps onto v2's build order T1-T6** — its phase 1-2 correspond to
   our T2 (the map on project pages reading real records) with the mockup inserted before
   T1 as a FREE-STANDING module; admin tools = our T1 record form + T4 agent keys, NOT a
   new system (no duplication).

### Conflicts + recommended defaults (PENDING-CONFIRMATION until Gui picks)

- **V1. Status vocabulary.** ChatGPT proposed 4 states (completed / in progress / upcoming
  / blocked). Our state machine (v2 §4) is richer: proposed → planned → claimed (set) →
  delivered | failed, plus abandoned and cancelled — never deleted. RECOMMENDATION: keep
  OUR machine; the map renders glyphs per state. "Blocked" does not exist in our model —
  a claimed milestone past its run date is shown "past its date" (v2 §4, D3), which is the
  honest mark; a diamond-with-warning would need a data meaning we don't have.
- **V2. Stored coordinates.** ChatGPT's sketch puts `position {x,y}` on the milestone
  record. RECOMMENDATION: NEVER store coordinates — layout is COMPUTED by a layout engine
  from state + chronology + topology (fork/interchange links). Stored coordinates rot the
  moment data changes and would make maps hand-adjusted, which violates "the timeline
  shows only real actions."
- **V3. Map scope on a project page.** ChatGPT imagines ~5 projects on every page.
  RECOMMENDATION: a project page's map shows THAT project's line + its forks + explicitly
  connected interchange projects (bounded, explorable); the all-projects Network View is
  its own surface later. Mockup demonstrates both scales with sample data.
- **V4. Interchange data.** Dependency/integration records do not exist in the live schema
  (v2 §6 even notes fork records don't yet). The mockup uses SAMPLE data freely; real
  wiring lands with T6 (fork records first), interchanges need a connections table as a
  later milestone.

### Shape question (v2 §12 three shapes) — how it resolves

Transit-map (network of lines) is effectively "Rail generalized to a network." The mockup
compares network layouts (Gui's visual review picks): e.g. (a) NETWORK emphasis — all
sample projects on one shared canvas, interchanges visible; (b) LINE emphasis — the
project's own line front and center with connected lines faded/dimmed. Board/Path remain
list-view fallbacks for small screens, not the main map.

### What the mockup (standalone module, sample data only) demonstrates

- 3-5 demo projects with real-ish receipts: one with a delivered history + horizon, one
  fork (inherits parent color family), an interchange pair, a cancelled stone, a failed
  receipt, a proposed tray.
- Zoom/pan, clickable stations → detail panel (the v2 §12 opened-view list), legend,
  filters (all/delivered/claimed/horizon/forks), hover previews, fit-to-screen.
- Desktop horizontal + mobile vertical from the SAME data file.
- ZERO integration: no site imports, no DB, no server — one HTML/JS/SVG module reading a
  JSON sample file. Integration into project pages starts only after Gui picks a variant.

## Part D — work organization (Gui's question, answered)

- Qwen IS reachable: Hermes roster teammate (@qwen), DM via bot messaging — fire-and-forget
  briefs; his reply returns later. Works for bounded, well-specified tasks (file generation
  per spec, data fixtures, mechanical passes). Coordinator/reviewer/reasoning = Hermes;
  parallel subagents (delegate_task) for heavier variant builds when useful.
- Execution loop: Hermes defines task briefs → workhorse builds → Hermes reviews in a real
  browser + vision pass → Gui reviews → iterate. Gui stays the approver at every gate.
