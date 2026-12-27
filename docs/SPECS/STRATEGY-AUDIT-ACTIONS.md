# STRATEGY-AUDIT ACTIONS — distribution-first + record numbers (CF-S45)

2026-12-28. Source docs of record: docs/ops/STRATEGY-AUDIT-2026-12-24.md
(the audit) + docs/ops/POSITIONING-ACTIONS.md (the Value Audit actionables
A1–A8 + venture path). This file = the concrete action list, ordered the
way the audit ordered it, with what is ALREADY SHIPPED named honestly so
the remaining open items are unambiguous.

## 0. THE AUDIT'S THREE REAL ACTIONS (CF-S45's own row text)

1. DISTRIBUTION BEFORE FEATURES — render the queued Leah scripts, publish
   spotlight episodes, fire 10-creator outreach BEFORE any new feature
   build. [VERIFIED: audit gap 1]
2. RECORD NUMBERS for the CF-S38 one-pager — receipts volume, retained
   creators, funded volume, from the CF-S24 spine. [VERIFIED: audit gap 2]
3. 10-CREATOR ACCEPTANCE TEST before scaling outreach. [VERIFIED: gap 3]

## 1. DISTRIBUTION-FIRST ACTION LIST (ordered)

D1. RENDER the queued Leah scripts (the 6 scripts the audit found queued
    behind the render pass; e.g. docs/video-scripts/ CF-STK01 STACK-BAR
    explainer is recorded with its naming/Leah script at 312 words ≈
    1.8 min — VO render done to .wav/.ogg, visual pass pending in the
    GPU-free window). Every finished render = one publishable episode.
    [VERIFIED: OPS-MANAGER.md line 148 + audit's "megaphone queued
    behind the render pass"]
D2. PUBLISH spotlight episodes through the shipped spotlight kit
    (CF-S43 step 1 shipped the kit: scripts/verify-cf-s43-step1-
    spotlight-kit asserts it) — the publish act is the open half.
D3. FIRE 10-creator outreach using the completed email assets
    (docs/ops/OUTREACH-CREATORS-EMAILS.md, drafts 1–3) via the L-03
    mailbox lane; log every send + response as a receipted event per
    the record law. Details of the demographic/mechanisms:
    docs/SPECS/CREATOR-OUTREACH-PLAYBOOK.md (CF-S37).
D4. STOP-LAW per the audit: NO new feature build until D1–D3 are in
    motion (audit gap 1: "distribution is the gap"; POSITIONING law A8:
    measure nothing without an artifact).
D5. THE 10-CREATOR ACCEPTANCE TEST: 10 real first-contact responses
    observed BEFORE scaling outreach counts; which email draft wins is
    measured, not picked. This test is the gate between D3 and D6.
D6. (after the test passes) scale the outreach lane + the render
    pipeline as a standing rail, not a one-off.

## 2. RECORD-NUMBERS ACTION LIST (feeds the CF-S38 one-pager)

The five investor metrics (POSITIONING-ACTIONS.md Stage 1) are DERIVABLE
from the receipts/ledger spine — the derivation spine is already SHIPPED
(CF-S24 milestone-led receipts DONE 70b7b7e + CF-S38 steps 1–2 DONE:
investor-metrics spine + GET /api/investor-metrics + BUSINESS-MODEL.md
§6 one-pager). The OPEN half is the record-keeping habit + the real
numbers, not the plumbing:

R1. SOURCE OF TRUTH: read the five numbers from GET /api/investor-metrics
    (retained creators, funded-projects count, receipts volume/month,
    metered-runtime share, patronage retention) — one source per metric,
    never recomputed by hand. [VERIFIED: CF-S38 record]
R2. RECORD the numbers on every one-pager/spotlight/PK update with a
    date stamp (the CF-S38 data comes from CF-S24; without them the
    pitch is a claim — the audit's fake-strategy trap 2). Current
    honest baseline from the 12/24 probe: 1,873 projects, 12 funded,
    19 receipts (13 generation / 4 ops / 2 corrections), 13 donors, 12
    funded projects, demo spine. [VERIFIED: probe record in CF-S38 row]
R3. PATRONAGE-RETENTION + runtime-share metrics stay honest-absence
    until real usage exists — label them "not yet" on the dashboards
    (the never-fake-present-tense law) instead of dropping them.
R4. FEE-number reconciliation in docs/BUSINESS-MODEL.md remains a
    Gui-gated call (CF-S38 remainder) — the one-pager shows both
    numbers named, never silently picks. [VERIFIED: the CF-S42 claim
    recorded this treatment as precedent]

## 3. POSITIONING ACTIONABLES A1–A8 (the standing action list)

From docs/ops/POSITIONING-ACTIONS.md verbatim-mapped — status per row:

- A1 landing hero copy swap + badge on cards — shipped by the wave's
  page merges; verify on prod before any investor/creator share.
  [UNVERIFIED prod state here — check live before quoting]
- A2 project-page trust surface (receipts panel, milestone timeline,
  follow, fork panel) — the receipt/timeline/follow spines shipped; the
  full revamp is the standing polish item. [VERIFIED spines; revamp open]
- A3 failure-analysis publishing on falsified milestones — mechanism in
  the rules; publishing remains a future activation. [open]
- A4 the audit work-order CTA ('Order an audit') — CF-007 rev4 flow
  specced; productize when creator traffic justifies it. [open, post-D]
- A5 slow-money manifesto page + Anti-Slop endorsement. [open, cheap]
- A6 messaging law — receipt first, loop second; "we fund open source"
  banned as a lead. [VERIFIED as law; applies to D1–D6 copy]
- A7 agency receipts pitch package (sell beyond the market). [open]
- A8 measure nothing without an artifact. [VERIFIED standing law]

## 4. ORDER OF OPERATIONS (one line)

R1/R2 instruments exist → execute D1–D3 first (distribution), gate
scaling on the D5 test, keep the record numbers stamped on everything
that ships through it.

## 5. HONEST LIMITS

- The 6 "queued Leah scripts" count comes from the audit's 12/24
  snapshot; the queue moves — re-read docs/video-scripts/ at execution
  rather than trusting this count.
- No send has fired as of this doc: D3 remains the first REAL
  distribution act (the row's own point). Everything else in section 1
  is asset/infrastructure that exists or is cheap to run.
- Prod-state verifications (A1) were not run from this lane; flagged
  where they matter.
