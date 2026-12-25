# SPEC: milestone transit map with LIVE real data + the agent protocol (2026-12-21)

Status: plan written on Gui's order (voice, 2026-12-21): "plan first with every detail,
then execute." NOTHING here is built until Gui's go. Both halves below become ledger
rows CF-S12 / CF-S13 in the same commit as this spec.

## PLACEMENT LAW (Gui, voice 2026-12-21, supersedes the earlier question)
- The map is PER-PROJECT and lives INSIDE that project's own page (the card
  click-through). It is NOT a sitewide surface — "every individual project has its
  own map."
- Exception, COMPUTE FUND ONLY: an enclosed modular card on the home page — the map
  in its own windowed card, the Compute Fund logo + name under the map, showing ONLY
  Compute Fund's milestones. MODULAR LAW: built as a removable module; removing it =
  deleting the module, nothing else changes.
- DYNAMIC LAW: the map always reads the project's canonical data at request time —
  a creator (or agent) adding a milestone, a fork, or closing a row updates the map
  with NO manual regeneration step. Compute Fund's map obeys the same law (the
  ledger IS its canonical data; the page re-reads on focus + stale marker).

Sources of law (read before building):
- docs/SPECS/_existing-milestone-rules-digest.md (the ChatGPT rules digest — every
  mapping decision below cites it; §8 disagreements are resolved at the end).
- docs/SPECS/TIMELINE-BRAINSTORM.md (v2 state machine: delivered / failed /
  cancelled-with-reason / claimed / planned / abandoned / community-proposal; NO
  'blocked' state exists) and TIMELINE-BRAINSTORM-2.md (visual laws: color = project
  identity, shape = state glyph, time moves forward, computed layout).
- docs/SPECS/transit-map-refs/ (interchange-glyph sheet = the rule source Gui ordered).
- docs/SPECS/TIMELINE-VISUALIZER-SPEC.md + PICK (2026-12-21, Gui): lab v1.1 combined map
  (two lenses ALL <=> single project) is the chosen design; refinements (v1.2) pending;
  lab merges to this repo on Gui's word.

## HALF ONE (CF-S12): the transit map renders REAL milestones on project pages

Goal: /p/compute-fund (and later every project with milestones) shows the lab v1.1
combined transit map fed by the REAL ledger — Gui watches milestones get checked off
in real time as agents complete them.

Data flow (the bridge, in build order):
1. `scripts/ledger-to-transit.py` (Python, stdlib, CPU-light — runs in the agent's own
   turn or on request): parses `docs/MILESTONES.md` rows (the generated table) +
   `app/lib/milestone-cards` fields and emits the transit-map DATA SHAPE from
   `docs/SPECS/timeline-map/sample-data.json` (station fields exactly: id, title,
   state, budget_claimed, opened_at, delivered_at, receipts[], credits{}, record{}).
   Output: `app/lib/transit-data/compute-fund.json` (committed; regenerable).
2. Mapping table (the ONLY state translation; cites the digest):
   - led `done` (with proof) -> `delivered` (receipt line = the proof commit/link;
     hash = the commit sha; "delivered_at" = the ledger regeneration date).
   - `in progress` -> `claimed` (work_notes = the row's Note; run window = claimed
     date from the Note's claim line if present).
   - `open` -> `planned` (no budget shown until the milestone carries one).
   - `unverified` -> `planned` + a small `unverified` mark (digest §1: agent-facing
     statuses are not product words; the mark is honest, not a fake state).
   - `on hold` -> `abandoned` with reason = the row's Note (law: cancel-never-delete,
     the stone stays on the line).
   - Falsified milestones (when they exist) -> `failed` + public failure-analysis link
     (digest §2; A3). No fabricated failures: the map never invents one.
3. Serve: extend the EXISTING `/api/milestones/[slug]` (CF-S08) to emit the transit
   shape alongside the card payload; page component `TransitMap` (ported from the lab
   module, v1.1 design + v1.2 fixes) renders it for any project whose
   `roadmap_source` is set (compute-fund first). One data file drives BOTH the
   desktop horizontal and mobile vertical layouts (computed layout, no stored coords;
   keyboard-focusable stations; filters ALL/DELIVERED/CLAIMED/HORIZON; proposals rule
   survives).
   PLACEMENT (Gui 2026-12-21, above): per-project inside the project page only; the
   ONLY home-page map is the Compute Fund module card (logo + name under the map,
   removable module). DYNAMIC: the map re-reads canonical data (on request + focus);
   adding a milestone or closing one updates it with no manual step.
4. Real-time-ness: the page re-fetches on focus (the map updates when agents commit;
   a "updated <time> ago" line says how fresh). No polling loops, no websockets in v1.
5. QA: browser E2E on the live map (station opens its panel, filters work, mobile
   breakpoint vertical, keyboard walk) + the count of stations == the ledger row count.
6. Scope guard: this is a RENDER of ledger status. It does NOT create a milestones
   DB table, doesn't move money, and does not contradict SPEC-V2 (the real
   Milestone object with budgets/lots/veto stays R-series work).

## HALF TWO (CF-S13): the agent-to-platform milestone protocol

Goal: any agent (Quinn, Hermes, Ornith, a creator's own agent) connects to Compute
Fund and manages a project's milestones — read, propose, claim, close-with-proof —
and what it does lands on the public map automatically.

Decision (recommendation, Gui confirms): MCP server, HTTP-streamable, hosted at
https://computefund.dev/mcp. Why MCP: it is the connection standard agents already
speak (Hermes, Claude, Cursor), one URL — no local install, no per-agent fork of a
CLI; the thin CLI (`npx compute-fund-cli` or a small `cf` script in the repo) wraps
the same REST verbs for agents without MCP. CLI ships only if a real agent needs it
— it is 30 lines over the same routes.

Tool set (MCP tools = REST routes behind them):
- READ (public, no auth, cache-friendly):
  - `search_projects(q, category?, limit?)` -> /api/pubproj search equivalents
  - `get_project(slug)` -> full pubproj payload (incl. roadmap + CFR)
  - `list_milestones(slug)` -> the transit data shape (CF-S12)
  - `search_open_data(...)` -> /api/search-data (CC0 signals)
- WRITE (auth required):
  - `propose_milestone(slug, {title, intent, question_list, budget_claimed,
    done_criteria, falsified_by})` -> appends to the project's roadmap source as
    `unverified` + a `milestone-proposed` receipt (drafted [VOICE], per the digest's
    input-output law: the agent writes the work order, humans approve on the
    [VOICE] layer review).
  - `claim_milestone(slug, milestone_id)` -> sets `in progress` + claimant + date;
    the milestone budget claim rides the claim-valve laws when money is real
    (Phase 4 regimes; today = a ledger event + receipt, zero money movement).
  - `close_milestone(slug, milestone_id, {proof_url, work_notes})` -> requires
    proof (commit/live page/file path); without proof the tool REFUSES (the ledger's
    own rule); a correction closes append-only.
  - `append_note(slug, milestone_id, note)`.
- Every write = an append-only receipt row + an event row (no UPDATE/DELETE law,
  digest §3). Status transitions are RECORDED, never overwritten (correction receipts).

Auth shape (agents, not browsers):
- `/account/agents` page (D1 identity): after GitHub login the user mints a
  project-scoped AGENT TOKEN (`cfa_...`, one per project per agent, show-once,
  revocable, rate-limited). The token names: project slug, agent name, scopes
  (read always; write bits enabled by the user). MCP write tools carry it as a
  bearer header; MCP read tools need nothing.
- The server resolves the token -> user -> ownership check (the claim-ownership law,
  digest §6: only a verified owner's agent claims/closes their project's
  milestones; everyone may propose on UNCLAIMED projects per the open gates).
- Honeypot + hourly rate limits ride the same POST rules as the report page.

Order of build (one milestone row per commit, claim-first, Quinn-pattern):
1. ledger-to-transit.py + the JSON + commit (map data on record).
2. /api/milestones extension + TransitMap component on /p/compute-fund + E2E.
3. Agent tokens: schema (agent_tokens), /account/agents page + mint/revoke routes.
4. MCP read tools (public) at /mcp + CLI shim.
5. Write tools (propose/claim/close/note) + receipts + ownership gate.
6. Second project wiring it end to end (a sandbox CFQ stub), then Gui's dogfood.

Open decisions for Gui (numbered, answer when ready — none block this planning):
1. Map placement: replace the milestone-cards widget with the transit map on
   /p/compute-fund, or show BOTH (map + cards) at first?
2. MCP-first agreed? (alternative: API + CLI only, MCP later.)
3. Should PROPOSALS from public agents (not owners) surface on the map as
   community-proposal stations, or hold in a review inbox until the owner waves?
4. The digest's §8-1 unspent-credit contradiction: the map never shows a
   return-to-fund state until he picks a side.

## What this is NOT
- No video, no GPU, no model runs (resource law while Quinn builds).
- No merge of Quinn's sandbox; his rows keep their lanes; the map reads the main
  ledger only.
- Nothing ships to the public site without Gui's sign-off law.

## MODULE OWNERSHIP + merge tracking (Gui 2026-12-22)
- The reusable transit-map module lives in THIS repo at
  `app/public/transit-lab/index.html` (+ transit-lab-embed.tsx): the design
  source is Quinn's lab (`~hermes/projects/timeline-map-lab/transit-map.html`,
  v1.1); edits to the LIVE module happen HERE (the template for every page).
- Quinn's sandbox carries his own features; the two are tracked separately and
  merged ONE COMMIT PER MILESTONE by the coordinator (never whole-site
  migration). The merged-vs-unmerged list lives in
  `compute-fund-QUINN-RUNLOG-*.md`.
- CF-S16 (compare + drag-a-stack onto the map) is specced in the ledger row;
  build after the polish wave settles.

## MAP BRAINSTORM v3 — state colors, axis lock, zoom LOD (Gui 2026-12-22)

### V3-1 · COLOR SCHEMA (pending Gui pick — the ONE decision)
The original v1.1 law is COLOR = PROJECT · SHAPE = STATE (the legend's own line).
Gui proposes, for the single-project view, COLOR = STATE instead (icons neutral,
red reserved for endings):
- LINE: project green (stays).
- DELIVERED: green solid + check. (the only "done" green)
- CLAIMED: neutral white/ink ring-in-ring + amber clock (the clock IS the
  state cue).
- PLANNED: neutral hollow, white/ink ring; PROPOSED: yellow dashed half-opacity
  ("queued, not yet a goal").
- FAILED / CANCELLED / ABANDONED: red family (failed = solid red + x,
  cancelled dashed red, abandoned dashed red hollow dot).
- TODAY: amber dashed marker (unchanged).
RECOMMENDATION: two-layer law — single-project lens uses the STATE-color schema
above; the ecosystem lens (many lines/projects, v2) keeps v1.1's COLOR =
PROJECT, since a green line + neutral stones can only work when ONE project is
on screen. Gui's exact words kept: "delivered can be green, cancelled should be
red, failed red, everything else neutral."

### V3-2 · LOCK = LOCK TO THE AXIS (pending build)
LOCKED mode means: the map may only MOVE/SCROLL horizontally; vertical is
fixed (the rail holds its vertical position); zoom is CENTER-anchored while
locked (already built) and the rail stays dead-center vertically (built).
Free mode keeps the cursor-anchored zoom + two-axis pan.

### V3-3 · ZOOM LINKED GRID + LEVELS OF DETAIL (pending build, the big one)
Like a trading chart (Gui's analogy): the grid measures TIME and follows zoom:
- Grid unit auto-selects from zoom depth (dropdown can override):
  years -> months -> weeks -> days -> HOURS -> MINUTES (the ledger already has
  20-minute granularity, so hour/minute rows are real).
- Spacing between stations reflects the ledger's timestamp gaps once real
  dates land (today the ledger is ordinal; the grid then shows ordinal
  "steps" — labeled honestly — until timestamps exist).
- CROWDING CLUSTERS: at deep zoom-out, adjacent same-state stones merge into a
  cluster stone (a grouped glyph with a +count badge); clicking a cluster
  expands the timeline to the next LOD level around that point (and
  decompresses it). The engine stays computed-layout — clusters vanish
  automatically as you zoom in.
- DEFAULT LOD: auto per project — pick the unit so the whole timeline fills the
  view without crowding (an auto-fit heuristic), user choice overrides and
  persists per session.
- UI REFERENCE (Gui, screenshot 2026-12-22: the Google Finance BTC chart): the
  LOD control renders as the trading-terminal RANGE TABS the screenshot shows
  (1D · 5D · 1M · 6M · YTD · custom), not a bare dropdown — green line on a
  dark panel, one marked peak, axis ticks in the chosen unit. The map's tab
  set becomes the ledger-time equivalents (ALL · DAYS · HOURS · ... per
  project), with the auto-default highlighted. Gui added 2026-12-22: the GRID
  LINE LABELS ride the axis tick itself — "12 AM · 6 AM · 12 PM" style text ON
  the grid line, reading the unit of the current zoom level (months → weeks →
  days → hours → minutes); grid lines stay FAINT (he liked the faint lattice);
  drop any irrelevant trading features (price axes, tabs like YTD that don't
  map to milestone time). ### V3-4 · MILESTONE SEARCH + FILTERED VIEW (pending Gui pick above was YES → build)
- A SEARCH MILESTONES field inside the map header (single-project mode too):
  typing HIGHLIGHTS live matching stones (fuzzy, note text included — the
  ledger's notes carry the work descriptions); no results = honest empty.
- Pressing enter / the search button CONDENSES the map to the matching stones
  only (a filtered rail); a clear button restores the full rail. The search
  operates client-side over the fetched payload (already in the iframe);
  nothing queries the server per keystroke.
### V3-5 · THE MOVING TODAY LINE (pending build)
- The TODAY marker returns as a FAINT dotted WHITE line (Gui reconsidered the
  amber) that MOVES with real time — its position is the clock, not a static
  tick. When the line reaches a claimed stone's run window, that stone is
  "running".
- RUNNING animation: claimed stones whose window contains today carry a moving
  dashed arc around the circle (a rotating arc, not a recycling symbol) — the
  "something is being worked on right now" cue; reduced-motion renders a static
  arc. The line's motion itself stays slow and honest (sub-pixel per minute —
  it is a clock, not a ticker).
### V3-7 · DEFAULT VIEW + LOCKED WHEEL + ZOOM BADGE (Gui 2026-12-22, APPROVED → build now)
- FULL MAP default (every open): LOCKED on, the today line drawn full-height
  top-to-bottom and positioned at ~10% OF THE FRAME WIDTH from the left (Gui's
  reference screenshot, 2026-12-22), with the delivered cluster filling the
  right ~90% of the frame at a readable ~13px stone spacing; planned stones
  continue on the dashed horizon further right. Zoomed FOR READABILITY — never
  the whole rail at a glance.
- LOCKED wheel = HORIZONTAL SCROLL (the timeline slides under the cursor; the
  line holds at ~10% of the frame), NOT zoom. Zoom in
  locked mode stays available only through fit/pinch/reset controls; unlock
  returns wheel-zoom (cursor-anchored) + free pan.
- A zoom readout (e.g. "ZOOM 140%") sits with the map controls.
- Every re-open re-lands on the locked today view (the default is persistent, not
  last-leftover) + shows the live date-stamp on the line.
### V3-8 · ZOOM-LINKED GRID + CLUSTERS (the LOD build, now in progress)
- With NO dates (the live ledger): the axis is ordinal; the grid draws faint
  lines every N stones where N FOLLOWS zoom (crowded: every 25; mid: every 10;
  deep: every 5 / every 1), tick labels on the grid lines read "STONES 0-24"
  style step ranges; the unit dropdown (years..minutes) stays visible + disabled
  with its tooltip UNTIL real dates exist, then it auto-selects by zoom and
  labels switch to true dates/hours/minutes with the SAME code path.
- CLUSTERS: when the on-screen stone spacing drops below a threshold, adjacent
  same-state stones merge into one cluster glyph (single circle + "+N" badge,
  colored per state); clicking a cluster expands the zoom to the next LOD around
  it (decompresses); clusters dissolve automatically as zoom increases.
- The today-line default/lock behavior of V3-7 applies on every open.
### V3-9 · THE TODAY LINE IS THE RUN CLOCK (Gui Q&A 2026-12-23, RESOLVES the reading-direction question)
Gui's words distilled: "the today line indicates what is running currently."
Settled law for the map (no chart ambiguity left):
- The TODAY line is the EXECUTION CLOCK, not an origin. Work runs WHEN THE LINE
  REACHES IT - a milestone scheduled for tomorrow stays to the right until its
  run window actually arrives; nothing runs before its line-crossing (claimed
  stones are the in-flight exception: they straddle the line while running).
- What is LEFT of the line = already ran (delivered/ended); the receipt (the
  stamped proof) is why a stone can sit left even if its schedule said later -
  the receipt is reality, the schedule was the promise, and the map shows reality.
- Therefore: PAST reads LEFT of the line, FUTURE reads RIGHT (the chart-style
  law stands); the reference-screenshot confusion came from a non-chronological
  render, not from real time-travel.
- Simplification accepted: no work "executed in the future" can ever exist; the
  line never lies.
### V3-10 · EARLY RUNS + DATE SNAP (Gui 2026-12-23, approved reasoning -> law)
- A claimed milestone may run EARLY whenever the compute and the agent are
  available - the open-valve trust law already permits it (G:386-387); no
  approval gate is added.
- Timeline positioning: the STONE SNAPS TO THE DELIVERY DATE (the date it
  actually ran), because "the important thing is when it was delivered."
  With no dates (today's ordinal axis) this is the ranked order it already
  follows; with real dates the snap is the __t mapping - the schedule slot is
  then a ghost position: shown faint in the detail panel only ("scheduled
  <date> - ran <date> (early)"), never a ghost stone on the map.
- The RECORD keeps both: the scheduled date stays in the receipt/panel provenance;
  the delivery timestamp is authoritative for the map and the ledger.
- Honest-labeling guard: a snap never rewrites history - a correction receipt
  carries the schedule->delivery note where dates exist (append-only law).
- FOLLOW button (wired to the platform's existing follows ledger — the real
  signal, D5 law: one follow event on create) and a SHARE button (copies the
  project page link; no tracking).
- The header's big number (screenshot has market cap) = THE PROJECT'S FUNDING
  BALANCE: given / held / available credits from the platform's own ledger,
  labeled exactly ("credits available: X") — never a market-cap-style vanity
  number while none exists.
- Dropdowns: none beyond compare (CF-S16); avoid duplicate controls.
- A "marked peak"-style highlight on the map: the LAST DELIVERED stone gets a
  subtle halo = the project's newest receipt moment (the chart's price-peak
  dot analog).
STATUS: V3-4/5/6 spec'd; build order: V3-5 first (today line is the clock everything
positions against), then V3-4 (search), then V3-6 furniture.

### V3-11 - THE UNFUNDED-TAIL SCENARIO + STATE GLOSSARY (Gui Q&A 2026-12-23, distilled -> law)
Scenario (30 written, funds cover 25 claims): WHAT EXISTS TODAY under the digest's rules - nothing new is needed:
- PLANNED = the creator's own roadmap, on the public line, NOT funded/claimed. That is the showcase state Gui wants (people see the future). Budget unclaimed.
- PROPOSED = NOT the creator's authorship lane: community/agent drafts for the OWNER'S review, living in the proposal tray, needing endorsements (k rule) before becoming project rows. The creator's 30 are PLANNED, not proposed.
- The 25 get CLAIMED one at a time (the claim is the only way a budget leaves the pool; claim size = MIN(capacity, trust) - the pool cannot be overdrawn, so the scenario self-caps at the funded count).
- The remaining 5: THEY STAY PLANNED on the horizon. Never canceled, never failed (failure = a run that produced a negative result - unfunded work never ran), never abandoned (that requires an owner's decision with a reason). No postponement mechanic needed - the horizon IS the queue, and every patron sees which stones are waiting for funding.
- The pressure law already exists: idle pool credits tick the per-lot 90-day idle-fork fuse (M1.3) - unclaimed remainder money can't sit forever; if the project stops claiming/delivering, the community steers those lots to forks.
- MAP/legend wording upgrade (small build): planned stones that exceed the current pool show an "unfunded" chip on click (honest: planned + "waiting for funding"); planned stones covered by an unclaimed remainder do not.
STATE GLOSSARY (the map's stone states, plain words):
planned = creator wrote it, waiting for funds | claimed = funded + running
delivered = ran, receipt in hand | failed = ran, negative result
cancelled/abandoned = owner ended it, with a reason (stone stays on the line)
proposed = community draft awaiting the owner + endorsements.

### V3-12 · DUE DATES ON PLANNED STONES (Gui Q&A 2026-12-23, brainstorm -> recommendation)
Question: does the creator add a due/completion date at PLANNING time (urgency for
funders) or only at CLAIM time (when funds exist)? DECISION (my recommendation):
- PLANNING: dates are OPTIONAL. A creator MAY write a "target window" on a
  planned stone (shown as 'target: ~Q1' on its panel) - a statement of intent,
  never a commitment; missing targets require nothing and reset nothing.
- CLAIM: the run window becomes REAL (the claim is when compute exists to
  deliver); the V3-10 snap already handles ran-early.
- WHY NOT required-by-planning (game theory): forced deadlines on unfunded
  stones create (a) churn - creators editing/resetting failed targets, (b) fake
  urgency + trust damage (a pattern the platform's honesty laws reject), (c)
  gaming - everyone writes far-future dates, which defeats the urgency the rule
  was chasing. Idle money ALREADY has a real forcing function: the 90-day
  idle-fork fuse (it doesn't need a date; the money itself is the clock).
- The platform already carries an OPTIONAL deadline field (projects.deadline,
  CFQ field 9): no schema change needed - planned stones simply may carry one.

### V3-13 · PLANNED STONES THE CLOCK PASSES (Gui Q&A 2026-12-23; the visual wrinkles, on the record)
- A planned milestone whose target passes WITHOUT funding DOES NOT MOVE and is
  not deleted: it stays exactly where its intent put it, now past today,
  labeled honestly 'OVERDUE - awaiting funding' on click (and a faded overdue
  ring color in the map once real timestamps arrive).
- When it later gets claimed, funded and run, it SNAPS to its run position
  (V3-10); its panel carries three dates forever: written, target, ran.
- NO STONE IS EVER DROPPED: the timeline queue guarantees every milestone
  eventually runs or is consciously ended; there is no 'fell behind and
  disappeared' state. Funded-but-unrun milestones are visible debt the creator
  owes (own-panel listing), and the idle-lot fuse applies to idle funding, not
  to dropping the work.
### V3-14 · ENDING INVITATION LAW (Gui 2026-12-23)
 Leah videos end with the same invitation block directing viewers to
 computefund.dev to discover projects and their timelines.

### V3-15 · OWNERSHIP + ACTOR CHAIN ON EVERY MILESTONE (Gui 2026-12-23, ordered -> specced)
Gui's requirement, distilled: every state change on the timeline is ATTRIBUTED -
"added by X", "claimed by agent Y under owner Z", "closed by agent Y" - across
human actors and any number of agents, visible in the map, the cards and the
dashboard. WHAT ALREADY EXISTS (built in Quinn's step 1-2, verified):
- agent_tokens: one token per (project, agent) under the OWNER'S account -
  agent_name + user_id + scopes; a person with 15 agents has 15 named badges.
- receipts.agent_token_id: every write is stamped with the token that wrote it.
- milestone_transitions (append-only): every state change is a row - planned ->
  claimed -> delivered/failed with WHO at each hop; completed milestones carry
  the claim/close actors in their latest transitions (the map panel already
  reads this chain).
- ownership on creation: proposed/planned stones carry set_by; org ownership
  exists at project level (owner_org_id, transferable).
GAPS -> SPEC (build after CF-S13 completes; owner Quinn):
- ACTOR type pairing: transitions store actor_type human|agent + actor_ref
  (GitHub handle for humans, token id + agent name for agents), one field
  already implies the other via the token table.
- DASHBOARD agent view: /account/agents extends to per-agent activity feed
  (token's writes, receipt ids, last used), plus mint/revoke (already built).
- MILESTONE CARD RENDER: the closed view shows 'completed by <agent name>
  under <owner> - verified by receipt #<id>' whenever agents acted; multi-agent
  milestones render the actor list (claim vs close can be different agents).
- RICH PANEL: outputs + screenshots on the closed view: receipt outputs[] carry
  file + checksum + proof URL (built); visual/3D outputs link out to the hosted
  artifact (R3 artifact-connectors law) with inline thumbnails when the file
  is an image hosted on the platform.
- HIGH-SECURITY BAR (the rules): every attribution row is append-only, hash
  per row (R4), never editable by agents; agent tokens cannot change actor
  history; the CF-S22 adversarial pass covers impersonation + mis-attribution
  attempts.
### CF-S23 ledger row (added below in the same commit): the build itself.

### V3-16 · THE AUTO-LEDGER TRANSITION (Gui 2026-12-23, "everything automatic" goal -> the path)
End state: agents do the work; the platform records, checks and renders it with
NO manual bookkeeping (the agent only supplies proof links/notes in its close
call). THE PATH:
- NOW (dual bookkeeping): our own milestones move via ledger-file commits
  (the manual protocol) while the MCP/agent mechanism is built in the sandbox
  (steps 1-3 DONE of 6: tokens, verbs, MCP server).
- FLIP POINT (after steps 4-6 + the CF-S22 adversarial pass + Gui's merge
  sign-off): Compute Fund's own milestones are proposed/claimed/closed THROUGH
  the MCP tools by us and Quinn - the map updates instantly, zero manual
  ledger edits; the file ledger remains the human fallback door.
- AGENT-SIDE RUNNER (after flip): our build routines end each work unit by
  calling close(slug, milestone, proof_url, notes) automatically - the
  'self-checking, self-replenishing' loop Gui described; agent-side code, one
  function.
- AUTOFILL: close auto-attaches the receipt outputs the gateway already meters
  (tokens/cost) + any platform-hosted artifacts (R3 connectors); the agent only
  narrates what cannot be measured (notes).
STATUS: ~70% of the mechanism built in sandbox; flip is gated on CF-S13 steps
4-6 + the security pass + Gui's merge word.
- FOLLOW-UP (Gui 2026-12-23): when steps 4-6 + the CF-S22 adversarial pass land,
  the coordinator reports the flip readiness here and asks for the merge word -
  the V3-16 flip never happens silently.

### V3-17 · THE PROJECT LISTENING SPACE (Gui 2026-12-23, ordered; consolidates the patron-voice brainstorm)
- PER-PROJECT PAGE (every project, like the transit map is per-project): one
  'Listening' space with three channels: (1) PROPOSE - community drafts become
  PROPOSED stones in the project's tray (V3-11 law unchanged: drafts fade in
  the tray, endorsements = real energy per the trust ladder, the OWNER decides
  promotion; nothing auto-builds from noise). (2) RESPOND - comments on
  milestones and their outputs, visible to everyone, weigh by the commenter's
  standing; (3) FLAGS - negative signal on a milestone (the 'vote down' Gui
  described) with a reason; flags are per-milestone signals to the owner +
  platform admins, never automatic cancellations (only owners cancel).
- PLATFORM LISTENING: Compute Fund itself is a project - its listening space
  ships first (dogfood: bug reports, feature suggestions) so the platform has
  what it asks of its creators.
- VOICING RULE (Gui's question, answered by the existing law): anyone may
  write into a listening space (a bug report, a comment, a flag), but INFLUENCE
  is real-energy only: standing + patronage scale the weight of comments,
  endorsements and flags, exactly as the trust ladder already does. Words are
  free; weight is earned. (No change from settled rules - Gui re-derived them.)
- SIGNALS FOR OWNERS: the space exposes a per-project digest: top endorsed
  drafts, weighted sentiment, flagged milestones - so creators receive
  the community's voice as signal, not as noise.
- BUILD: CF-S28 (ledger). No conflict with P2-06 (release comments) which this
  supersedes for milestone-level commenting.

### V3-18 · CONDENSED-PANEL CARD (Gui 2026-12-23: "I can click a milestone on the home card")
The home card's milestone panel carries: BUDGET (when claimed), COST + RAN BY
(honest '-' until CF-S24 spend rollups + CF-S23 actor stamps land), the note,
PROOF links, and VIEW COMMENTS / COMMENT buttons that tell the truth today
(rooms open with CF-S28). Follow/share furniture stays card-level. No fake
dates, no invented numbers.

### V3-19 · COMMENTS DATA PATH + THE OWNER DIGEST (Gui 2026-12-23, "Amazon reviews for milestones")
- STORAGE: comments live in THEIR OWN table, each row keyed to (project,
  milestone_id, author, standing_snapshot, created_at, body, kind [comment |
  flag | report]) - never embedded in the milestone row; append-only reads, no
  edits after post (edit = delete+repost). This is the CF-S28 build.
- NOTIFICATION: every comment/flag/report emits an owner event: in-dashboard
  notification feed + email digest via the existing mailbox law (L-03). Batched
  (hourly digest, not per-event spam).
- THE OWNER DIGEST (Gui's Amazon analogy, on the record): an AI pass over each
  milestone's comments produces (1) a SENTIMENT SUMMARY (what the community is
  saying, main points), (2) top themes/asks, (3) flagged concerns - shown to
  the OWNER first (dashboard) and, once the owner has read it, published at the
  top of the milestone's comment stack for everyone (creator-approved
  transparency, no surprise-leak). The AI summary is generated by platform
  compute, receipted, and labeled AI-SUMMARY with its cost visible.
- INDIVIDUAL COMMENTS remain permanently readable by everyone (owner + public)
  - the summary never replaces the thread.
### V3-20 · THE MILESTONE PAGE (full-page detail, not just the panel)
Decision (Gui asks 'deserves its own page?'): YES - the home-card panel stays
lightweight (V3-18); every milestone gains a FULL PAGE at /p/<project>/<mid>
housing: full receipt chain + outputs (documents, images, 3D previews, video
embeds - R3 artifact connectors), the comment stack + summaries (V3-19), and
the state history timeline. Reached by an 'OPEN FULL PAGE' button on the panel.
The per-project listening space embeds these pages in its channels.
### V3-21 · CREATOR DASHBOARD + INSIGHTS (the 'where do signals live' answer)
- THE /dashboard PAGE (creator home): the user's projects as cards, each
  showing budget, open engagement (new comments/flags since last visit), and
  signals summary; click = the project's insight view.
- PROJECT INSIGHT VIEW: engagement feed (comments/flags/reports with weights),
  the V3-19 digests per milestone, top endorsed drafts (proposed tray), and
  funding status. DIFFERENT from the existing platform-admin dashboard (CF-S15,
  Gui-as-admin): this is every-creator surface, no admin powers.
### V3-22 · PLATFORM SERVICES RAIL (self-funding answer: 'where does the burnt
compute show up')
- The platform's own recurring compute (digest generation, insights, signal
  processing) is NOT donor work and does NOT ride the milestone timeline -
  inventing 'milestones' for platform ops would blur the donor contract.
- INSTEAD: a separate OPERATIONS rail on Compute Fund's own project page (and
  later, project pages running platform services): every service run is a
  SERVICE-RUN record = metered receipt (tokens/cost, gateway-generated) shown
  on the ops line, aggregated as the platform's burn; funded by the platform
  pool (the fee law), never by a project's stones. Community donors to the
  PLATFORM (not a project) fund exactly this rail; donated-compute (CF-S25)
  feeds the same ledger.
- LAW: two rails, two meanings - the milestone timeline is creator work
  promise/proof; the operations rail is platform service truth. Both public.

### V3-23 · EPICS - LOD GROUPING (Gui 2026-12-23, the zoom law the map was missing)
- 'EPIC' = a GROUP of milestones shown as ONE icon at a coarse zoom-level. A
  milestone stays a milestone; an epic is only a named LOD cluster: at week
  zoom, the milestones of each DAY collapse into a day-epic; at day zoom, the
  milestones of each HOUR collapse into an hour-epic; click an epic -> it
  EXPANDS (the milestone card) and the next zoom level in shows the individual
  stones on their real time positions.
- VISUAL-ONLY LAW: epics exist in the rendering layer, NEVER in the ledger -
  milestones never merge into one another (one commit, one stone), so no data
  path changes and nothing is lost.
- LABEL: 'Epic' with the count baked in ('Epic - 6 milestones today'), keeping
  the word distinct from the single-stone vocabulary; single stones never
  carry the word.
### V3-24 · THE DECISION CARD (Gui 2026-12-23: milestones ask, the interface answers)
- A milestone (or its owning AGENT) can open a DECISION: the stone gains a
  'PENDING DECISION' state on the card - warm amber badge + a small question
  icon in the state set - and an inline form: YES/NO buttons, a multiple-choice
  pick, or a one-line text input with SUBMIT. The question text + options come
  from whoever opened it (owner or agent), rendered as 'easy to answer' by law.
- SCOPES (the conflict check against settled law): an OWNER decision is
  owner-private (dashboard + the card for the owner); a COMMUNITY decision is
  public voting with weights = standing (the real-energy law); the owner
  decides which scope the decision opens as. Platform decisions surface on the
  Compute Fund stone itself.
- RESOLUTION closes the state and stamps the answer as a receipted event -
  the decision itself is audit history like everything else.
- AGENT PROTOCOL: agents REQUEST input through the write API (tool
  `ask_decision` returning {id, question, options[], kind}) so agent stalls
  awaiting a Gui answer surface as the SAME pending-decision card - the 'is
  Quinn blocked?' signal becomes visible work state instead of silence.

### V3-24.1 · REVIEW-DECISION RICHNESS + THE VOTE (Gui clarifications 2026-12-23)
- SIGN-OFF DECISIONS carry the review content IN the card/page: the receipt of
  exactly what was done, a LINK to the thing being reviewed (the isolated
  preview when the feature isolates - else the whole page), and a screenshot
  preview embedded when hosting allows; code stays out of the card (a link to
  the diff/repo lives on the milestone page instead). Everything is clickable
  from the card: review the content, then press the decision button right
  there. This is the organic-interface law: the card is where work, receipts,
  and decisions meet.
- SCOPE (confirmed): project-manager decisions are owner-credentialed ONLY
  (owner or co-owners of record) - the community never sees an owner-private
  decision. Community decisions are public voting.
- COMMUNITY VOTE LAW (Gui's question answered): approval = MORE THAN 50% of
  STANDING-WEIGHTED votes (a strict majority, not 50%-tie), WITH A QUORUM:
  minimum 5 distinct voters or 10% of the project's followers, whichever is
  LARGER, so two donors can't pass a big decision quietly. Below quorum, the
  decision window extends; no quorum ever -> resolved as 'not passed' after the
  window (the owner can re-open). Weights are the standing/patronage ladder -
  never dollar-for-dollar rule.
- STATUS: the decision card itself is CF-S35 - NOT YET BUILT (Quinn is on
  CF-S34 runtime stamps; CF-S35 is next in the chain). Until CF-S35 ships, the
  hero and every sign-off gate stays a pending note in the ledger; nothing
  was lost.

### V3-25 · EVENT-GATED MILESTONES (the gate mechanism; Gui 2026-12-23 goodnight order)
Some milestones must not run until an EXTERNAL EVENT fires (e.g. GO-LIVE =
site served off Gui's machine onto external hosting). Law:
- Ledger status carries the gate INLINE: `gated:GO-LIVE` (any gate name);
  the chain-runner + watchdog only ever resume/claim rows that are not
  gated - a gated row is invisible to the queue until its gate fires.
- A gate FIRES when the coordinator (or an admin action) records the event in
  the runlog/ledger (e.g. 'GO-LIVE committed 2027-xx-xx: hosting off-machine');
  at that moment the row flips from `gated:X` to `open` in a single commit.
- Why not a timer: the event is real-world, not clock-based; timers imply a
  date we don't control. Gated rows are NOT skipped forever - they are parked
  pending a named, verifiable event.
- The world already has this pattern: CI 'manual gates'/'deployment approvals'
  - ours is the same idea, applied to a milestone queue.
- GO-LIVE definition (recorded): first deploy serving the platform from
  EXTERNAL hosting (off the founder's machine). Until then, the platform is
  in public beta on local hosting - which is exactly what the ledger says.

### V3-26 · DEPENDENCIES & ADD-ONS (Gui 2026-12-24, answered with a pushback toward simplicity)
- DEPENDENCY-ORDERED milestones: EXIST implicitly by the ledger's claim-first
  order (rows run in queue order), so a full dependency GRAPH is OVERKILL by
  default (Gui's instinct: keep it simple - confirmed). When a row truly must
  wait for another specific row, the DEPENDENCY IS A NOTE in its ledger line:
  'Depends: <ID>' - and the claim law extends: claiming a row whose Depends
  target is not closed is REFUSED (naming the dependency); no new state, no
  graph rendering, no new milestones type. The legend/map stay untouched.
- ADJACENT/ADD-ON work: NO new stacked-milestone type. If extra work belongs
  with a claimed milestone, it goes in the queue as its OWN milestone (the
  ledger is the sequence) - stacking two stones into one unit would break the
  one-commit-one-stone law, hide attribution, and complicate receipts for
  zero benefit. Add-ons ride as follow-on rows (the CF-S13 step pattern is
  the existing proof this scales).
- GATED (V3-25) is the only new milestone-family type: external real-world
  event, unclaimable until the gate fires; now VISIBLE on the map + legend
  (v1.9: amber gate icon row).

### V3-27 · ASSIGNED MILESTONES (owner-locked rows; Gui 2026-12-24 order)
- A ledger row may carry 'Owner: <agent>' (or 'Owner: coordinator' / 'Owner: Gui').
  CLAIM LAW EXTENDED: a row with an Owner attribute is claimable ONLY by that
  agent/human - any OTHER agent's claim attempt is REFUSED, printing the named
  owner. Quinn's resume prompts instruct skipping Owner-assigned rows.
- Stamp law unchanged: the completing agent gets its stamp; assignment only
  decides WHO MAY CLAIM, never who gets credit for done work.
- Use: coordinator-owned passes (the consolidation pass, CF-S46), Gui-owned
  decisions-in-waiting (already the on-hold rows), project-owner rows on
  third-party projects.
- Conflicts: none - the existing in-progress claim lock now generalizes
  across agents. The consolidation pass execution plan lives in
  docs/ops/CONSOLIDATION-PASS.md.

### V3-28 · AGENT REGISTRATION UX + MANUAL ASSIGNMENT (Gui 2026-12-24 order)
Already BUILT: the registration spine - owners mint per-project, per-agent
tokens on /account/agents (legal-name, scopes, revoke), agent-log shows every
write; claim/auto-assign exists (the claiming agent stamps the milestone
inherently, CF-S18 receipts).
TO BUILD (Gui's UX):
1. REGISTRATION PANEL ON THE PROJECT DASHBOARD (/dashboard/<project>/agents):
   lists the registered agent badges w/ IDs, names, scopes, last_used - the
   owner sees who IS registered - with mint + revoke controls (same spine).
2. AUTO-ASSIGN (default behavior, built): the agent who CLAIMS a milestone
   becomes its assigned actor by the claim receipt - no manual step needed.
3. MANUAL REASSIGNMENT (the dropdown): on the OWNER-SIDE milestone card
   (project dashboard only; never user-side), a dropdown of the project's
   registered agent badges + an APPLY button; the change is a RECEIPTED
   EVENT: 'owner <id> reassigned milestone <mid> to agent <name>' - stamped
   with the actor who made the change (owner credential), per the attribution
   chain. Reassignment does NOT retro-edit past receipts - it directs FUTURE
   claims/assignments only.
4. HONESTY: reassignment is the owner's prerogative (V3-27 owner law); agents
   cannot re-assign other agents' milestones; community votes untouched.
Specs: milestone CF-S47.
