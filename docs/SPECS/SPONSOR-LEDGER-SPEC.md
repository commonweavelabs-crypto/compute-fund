# SPONSOR LEDGER — the business layer of the engine (Gui 2026-12-23 order)

Purpose: make the engine ATTRACT funding (donors, institutions, model
providers, cloud vendors) instead of chasing it - by making sponsorship a
first-class, receipted, decayable mechanic inside Compute Fund. Compatible
with every settled law (checked below); no patronage-as-securities anywhere.

## 1. THE STAMPS (Gui's core idea, two families)
1.1 MILESTONE STAMPS: a sponsor's name/logo renders ON the milestone record it
    powered - 'Milestone closed by <agent/model> under <owner>; compute
    sponsored by <Sponsor badge>'. Sponsors open a VERIFIED SPONSOR ACCOUNT
    (identity-verified org: logo, legal name, contact, terms accepted),
    fund like any patron, and opt into public attribution at funding time.
    Attribution per-event, opt-in, revocable for FUTURE events (past receipts
    are immutable history - never rewritten).
1.2 MODEL STAMPS: every receipt already names the model; project pages gain a
    MODEL SHARE panel - '% of this project's work ran with <model>' per model
    (e.g. 'Qwen4 46% · Opus 31% · ...'), derived ONLY from receipts. Models get
    visibility; projects get transparency; nobody edits it. Same panel shows
    DONOR SHARE: 'this project's work funded by <sponsor badges> to date'
    - decaying naturally as new funding arrives (see 3).

## 2. THE DECAY LAW - NO FOREVER CROWNS (Gui: 'donations keep piling up so
    nobody holds the crown forever')
- No permanence: a sponsor's displayed share on a project is computed over a
  ROLLING WINDOW (default: trailing 12 months of receipts), not lifetime.
  Old glory stays on old receipts; fresh sponsors can always become 'current
  major patron'. Nothing expires in hidden ways - the window is displayed.
- The standing/patronage rules already govern trust; sponsor VISIBILITY share
  is display-only and never buys governance, moderation, or takedown power
  (anti-capture).

## 3. ANTI-CAPTURE LAW (no buying the garden)
- No entity may fund >40% of a project's rolling fund volume while holding
  more than one badge slot on its panels? NO - simpler and stronger: any
  sponsor may fund freely, but governance/roadmap authority ALWAYS stays with
  the creator + community (proposal law unchanged). Sponsors get
  STAMPS, not steering. A sponsor cannot gate a milestone's content, alter
  receipts, or acquire a project. Their receipts are as append-only as
  everyone's.
- Community decisions are unaffected: voting weight comes from standing, not
  sponsor budgets.
- Platform decisions (ops rail) disclose sponsor support on the OPS page.

## 4. THE MECHANISM (what gets coded)
4.1 SPONSOR ACCOUNTS: org-class accounts with verification flow (legal name,
    domain-proof or registry check, logo upload, one contact); a verified
    badge renders next to their name everywhere. Self-declared 'Microsoft'
    without verification renders UNVERIFIED - law: unverified org names render
    without logo/badge and without attribution styling.
4.2 ATTRIBUTION EVENTS: every sponsor patronage event optionally carries
    attribution {sponsor_id, logo} - receipted like everything (append-only).
4.3 SHARE PANELS: project page computes (a) donor-share badges over the
    rolling window, (b) model-share percentages over the rolling window -
    both from receipts alone, cached, public.
4.4 SPONSOR SPOTLIGHT (ops rail): sponsor-gifted credits to the platform
    (NVIDIA/Microsoft programs) render on the operations rail with the same
    badges - Gui: 'their name stamped all over, compatibly'.

## 5. PARTNERSHIP MOTION (how it plays out; no lawyer required yet)
- Phase 1: build 4.1-4.4 + metrics (CF-S38) - the garden.
- Phase 2: Partner Kit PDF/one-pager: what sponsors see (badges, share
  panels, ops-rail spotlights), what it costs them (patronage + usage),
  what they DON'T get (steering, ownership) - sent with the CF-S38 metrics.
- Phase 3: applications (NVIDIA Inception, Microsoft for Startups, Google for
  Startups) - credits arrive as sponsor-gifts on the ops rail.
- Documents to have ready (drafted, not signed): partner one-pager, sponsor
  terms page (plain-language, on our site, legally reviewed when real money
  appears), and the metrics dashboard. No patent - not one: business models
  of this type are weakly patentable and the real moat is the public record
  (first-mover receipts). Document everything instead (this file).
- No conflicts found: verification = identity law; decay = trust ladder;
  model stamps = receipts metering; sponsor governance = anti-capture aligns
  with the donor-contract laws (donations buy work, not control).

## 6. MILESTONES (added in the same commit)
- CF-S41 verified sponsor accounts + attribution events.
- CF-S42 model-share + donor-share panel on project pages.
- CF-S43 sponsor spotlight rail + partner kit document.
- (CF-S38/39/40 already carry metrics/partnerships/the raise.)
