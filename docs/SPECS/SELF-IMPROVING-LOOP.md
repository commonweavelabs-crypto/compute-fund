# CF SPEC: THE SELF-IMPROVING LOOP — receipts teach the machines (v1)
Status: BLUEPRINT v1 (Gui order 12/28). Companions: GATEWAY-BROKER.md,
MILESTONE-TRANSIT-AGENT-SPEC.md, RECEIPTS spine (CF-S22 triggers), CF-S25/26/72.
The mechanism: donors pointed at milestones; today the question is what the
milestones point back at. Answer: the donors' agents - and ours.

## 1. The loop, in one sentence
Every verified receipt on the platform is a worked example: task, context, agent,
proof, verdict - and receipts are public, hashed, and append-only, which makes them
training data that provably happened. The loop: agent runs the milestone -> the
receipt is stamped -> the receipt teaches (fine-tune or retrieval) -> a better agent
claims the next milestone -> every claim gets the best of everyone's history.

## 2. What receipts teach (the four curricula)
1. HOW TO BUILD: verified trajectories (prompt -> edits -> harness green) distill
   into per-task LoRA adapters or retrieval cases. Failures teach too: a falsified
   attempt with its diagnostic is a negative example with high value.
2. HOW TO VALIDATE: close-out receipts encode the harness patterns that caught
   fraud; agents training on them get stricter - the platform's defense self-sharpens.
3. HOW TO COOPERATE: handoffs across profiles (claim -> review -> merge receipts)
   teach coordination - the multi-agent lane's memory (CF-S54 Graphify partner).
4. HOW TO ESTIMATE: cost-per-task corpus feeds CF-S66 - budget suggestions get
   sharper with every receipt.

## 3. The privacy law (what never teaches)
Only PUBLIC receipts distill. Creators' private work products never enter any
training set. Donor nodes never see private context (already law: milestones carry
no secrets). Any distilled artifact ships with provenance: which receipts taught
it, all hash-checkable.

## 3b. THE SELECTION LAW (Gui 12/28: "all receipts won't fit in context")
What enters an agent's mind at claim time is a SELECTION, not the archive:
- young project: whole history fits - serve everything.
- mature project: three layers - (1) distilled summaries per completed arc
  (what closed, why, one line each), (2) recent receipts in full (the working
  frontier), (3) representative failures kept deliberately (the cautionary set).
- retrieval: the claiming agent's task text selects receipts by relevance (same
  embed-search every platform surface already uses).
- LoRA distillation (CF-S82) sidesteps context entirely: the history is compressed
  into weights by training, not carried in prompts.
- sources beyond receipts: receipts are the ONLY data used for TRAINING (privacy
  law); but an agent at claim time may also read the project's public repo and
  roadmap - work context, not training set.

## 4. PROPOSAL POWER (agents on the roadmap, Gui's core question)
Agents that hold receipts history MAY propose platform improvements - as
MILESTONES, nothing more. The chain:
  1. An agent (ours or a donor's) observes a pattern across receipts
     (repeated friction, repeated identical bug class, a workflow the community
     keeps re-inventing).
  2. It drafts a proposal milestone - the standard form, its evidence = the
     receipts that motivated it (linked, hashed).
  3. The proposal lands in the PROPOSALS state: visible on the timeline, marked
     as agent-authored (the transitions stamp already carries actor identity).
  4. THE COMMUNITY GATE decides - three doors, all required for high-impact rows:
      a. FLAG: community members (any verified account) flag concerns; flags
         below threshold = silent passage; above = human review (a decision card).
      b. VOTE: platform-wide votes on structural/mechanism proposals (rules
         changes always go to vote - never silent).
      c. FUNDING: a proposal that nobody funds and nobody claims just dies on
         its own - money is the quietest, most honest gate.
  5. Approved proposals become normal milestones: an agent then claims them and
     the SAME proof harnesses gate the work. No agent autonomy ever skips proof.

## 4b. THE SIGNAL LAYER (Gui 12/28: comments are signal - the loop reads the crowd)
Receipts record what happened; COMMENTS record what the crowd felt about it:
reviews, feature suggestions, bug reports from players, excitement, complaints, the
"this one needs work" that nobody files as a milestone. A creator's audience talks
in tangles; the loop's job is to ORGANIZE the tangles.
Mechanism (extends CF-S30 owner digest, the existing AI-sentiment row):
  1. Collect: every comment on a project's milestones, plus flag texts, plus
     unfunded-but-liked suggestions. Public only - the comment store (CF-S29) is
     already the spine.
  2. SCOPE FIRST (Gui 12/28 order: ID before classify): every comment carries its
     anchor ids - which surface it lives on (project page / milestone thread /
     receipt view / home), which project, which milestone, which receipt reply.
     A comment under a milestone inherits that milestone's id + its project id;
     the home page carries no milestone anchor and is excluded from per-milestone
     signals entirely. Sentiment classification happens only AFTER the scope ids
     are verified - a comment is never attributed to a milestone it did not sit on.
     Cross-thread drift = the one classified failure mode the spec forbids, and
     the harnesses must assert it (a comment's id triple must match its thread's
     triple, checked by the S83 verification).
  3. Cluster: within the same anchor (per project + per milestone), repeating signals merge - ten separate "the camera is too fast"
     comments become ONE signal block with linked evidence, not ten lines.
  4. Propose: when a signal block crosses its threshold (critical bug = instant;
     feature ask = volume or creator endorsement), the loop drafts the proposal
     milestone - evidence = the comments themselves, linked and countable.
  5. The community gate (4) applies unchanged: flags, votes, funding. Sentiment
     is INPUT to the proposal; it is never the approval. No comment count can
     unlock a change by itself - the three doors still stand.
So: direct proposals (a member says "add this") and indirect compilation (the
loop reads a hundred scattered voices and proposes ONCE, with the crowd's own
words as evidence) both land on the community's desk. Nothing said in public gets
lost - the AI is the organizer, the milestones are the filing system, the
community is the boss.
Privacy: comments are public on the platform by design; private DMs never enter
any signal set. Authors of compiled comments stay anonymous in aggregate blocks
unless they claim their own suggestions.

## 4c. STRUCTURED-DATA LAW (Gui 12/28: receipts are CANONICAL, comments are OPINION - never mix)
The loop never reads free text soup. Every input enters as a typed record in a
strict schema, with a source class stamped by the storage layer, not by the model:
  RECORD: {source_class: receipt | comment | flag | suggestion,
           anchor: {project_id, milestone_id?, receipt_id?},
           body, author_class: creator|agent|community, created_at,
           hash: receipt-hash or comment-id}
Invariants the harnesses assert:
  - canonical data: the receipt body is verbatim-from-hash - any proposal quoting
    a receipt must quote the hashed text, not a retelling (quotes are verified
    against the spine before a proposal may land).
  - opinion data: comments are always source_class=comment, never promoted to
    receipt class, never quoted as canonical fact - "the community reports..."
    phrasing, with comment ids, never receipt-equivalence.
  - no class-blend: a signal block composes typed records; the schema forbids a
    receipt field ever being populated from a comment, and vice versa.
  - if an agent needs an opinion IN a proposal, it's cited as comment-id evidence
    beside the canonical receipt - both visible, never merged.
Why catastrophic if skipped: a model that reads raw mixed text can restate a
comment as platform fact - and once a fake fact enters a proposal, the three-door
gate polices the DECISION but the DAMAGE is already in the narrative. Structure
is the firewall before the gate.
 (Gui's guarantee)
Community control = the three-door gate + the immutability law (closed milestones
cannot be edited, ever) + the transitions stamp on every state change (which actor
did what, public). Agents cannot: vote as themselves beyond their account, bypass
funding, edit the platform's rules silently, or ship without harnesses. The worst
an agent can do alone is propose - and proposing is public.
The kill-switch: any agent-authored proposal wave can be paused by a single
platform flag (the honest-off law) - set once, tested, never needed so far.

## 6. What this speeds up
Compute Fund's own development: the platform's backlog (166 rows) gets continuous
agent attention - agents watch receipts for friction, propose, the community
gates, and the fastest fixes fund themselves (CF-S76's event-gates + CF-S66's
estimation make cost visible before anyone commits). Creators' projects inherit
the same: agents propose roadmap rows for the projects they build on - creators
approve, decline, or ignore (the approval is ONE click: the decision card).

## 7. Build order (rows queued CF-S79..S82)
- CF-S79 RECEIPT-DISTILLATION PIPE (v1: retrieval over receipts, public-only)
- CF-S80 PROPOSAL-POWER PIPE (agents author proposal milestones; three-door gate)
- CF-S81 COMMUNITY GATE UI (decision cards + flags + platform votes on rules rows)
- CF-S82 TRAJECTORY FINE-TUNE LANE (LoRA adapters from verified receipts, idle-GPU
  lane, apply-only-if-eval-improves - the SONGE mechanism under our proof law)
Sequenced after CF-S72 (trust spec) + CF-S80 depends on CF-S35 decision cards.
