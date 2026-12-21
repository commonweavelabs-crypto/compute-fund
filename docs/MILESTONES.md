# Milestone ledger (the one status source)

Every agent working on Compute Fund reads this file before choosing work. It is the only
place where milestone status is recorded. `ROADMAP.md` holds the vision and the long
specs; it never records status, and its checkboxes are not kept current.

## Status words

- `done` - finished, with proof in the Proof column (a commit, a live page, or a file).
- `in progress` - somebody has started; the Note says what exists and what is missing.
- `open` - not started, as far as this ledger knows.
- `unverified` - nobody has checked. It may be done, partly done, or not started. Check first.
- `on hold` - waiting on a person or an event, not on an agent.

## Rules for every agent (Hermes, Ornith, Qwen, or any other)

1. Before choosing work, read this file and pick a row that is `open`, `in progress`, or
   `unverified`. Never take status from any other document. The old prototype's milestone
   files (NEXT-STEP-QUEUE.yaml, MILESTONE-STATE.yaml, August 2026) are archived and wrong.
2. To avoid two agents doing the same thing: change the row to `in progress` and add your
   name and the date to its Note before you start, and commit that change first.
3. When finished, change the row to `done` and add proof: a commit in this repository, a
   live page address, or a file path. Work without proof stays `in progress`.
4. When you find a row that is wrong, fix the row in the same commit as your work. Never
   mark another agent's row `done` without proof you checked yourself.
5. New work gets a new row here, in the same commit that ships it.

## Rows

<!-- generated:start -->
| ID | Milestone | Status | Note | Proof |
|---|---|---|---|---|
| M-01 | STACKS v3.1 + THE STACK BAR SHIPPED (12/18) | done | Evidence is the roadmap entry only; no commit was recorded. | [https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md](<https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md>) |
| M-02 | STACKS follow-ons | unverified | No proof on record either way. | none on record |
| P0-01 | One-page grid | done | Listed as complete in the roadmap (phase 0, static version). Evidence is the roadmap entry only; no commit was recorded. | [https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md](<https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md>) |
| P0-02 | Dual themes (Terminal Commons dark / Carbon Ledger light, one skeleton) | done | Listed as complete in the roadmap (phase 0, static version). Evidence is the roadmap entry only; no commit was recorded. | [https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md](<https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md>) |
| P0-03 | Demo receipts schema = production schema (typed, migration-cheap) | done | Listed as complete in the roadmap (phase 0, static version). Evidence is the roadmap entry only; no commit was recorded. | [https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md](<https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md>) |
| P0-04 | CommonWeave footer + socials + investors:none badge | done | Listed as complete in the roadmap (phase 0, static version). Evidence is the roadmap entry only; no commit was recorded. | [https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md](<https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md>) |
| P0-05 | ORIGIN.md + attribution layer (tierllama, jev-triage, compute-fund) | done | Listed as complete in the roadmap (phase 0, static version). Evidence is the roadmap entry only; no commit was recorded. | [https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md](<https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md>) |
| P0-06 | Spec, Question Standard v0, Token Distribution arch, legacy consolidation | done | Listed as complete in the roadmap (phase 0, static version). Evidence is the roadmap entry only; no commit was recorded. | [https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md](<https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md>) |
| SPEC-V2 | SPEC-V2 WRITTEN (docs/SPEC-V2.md) | done | File verified present and committed (created c570376 2026-10-22, last touched 55ead39 2026-10-23); header verified: 'THIS IS THE BUILD SPEC' with 'status: pending-gui-review, none of it ships before his word' - WRITTEN is proven; the review gate is Gui's, separate from this milestone. | [commit 55ead39](<https://github.com/commonweavelabs-crypto/compute-fund/commit/55ead39>) |
| PILOT-PROPOSAL | PILOT PROPOSAL DRAFTED (docs/PILOT-PROPOSAL.md) | done | Draft verified present and committed (c570376, 2026-10-22); header verified: 'status: DRAFT — awaiting Gui's green light' - the green light, cap number and target pick remain with Gui, a decision separate from this drafting milestone. | [commit c570376](<https://github.com/commonweavelabs-crypto/compute-fund/commit/c570376>) |
| P1-03 | Project pages (v1.5) | done | Story, roadmap, funding state and receipts on every project page. Evidence is the roadmap entry only; no commit was recorded. | [https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md](<https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md>) |
| P1-04 | Platform homepage v1.5 (KS-arrangement, our skin) | done | Live at computefund.dev. | [https://computefund.dev/](<https://computefund.dev/>) |
| CFQ-intake | CFQ intake | in progress | Agreement-then-question flow at /start/project; /create route is absent. | [https://computefund.dev/start/project](<https://computefund.dev/start/project>) |
| Auth-accounts | Auth & accounts | in progress | Sign-in, account page and settings are live; organisation profiles are not built. | [https://computefund.dev/account/settings](<https://computefund.dev/account/settings>) [commit 63fe8d9](<https://github.com/commonweavelabs-crypto/compute-fund/commit/63fe8d9>) |
| Stripe-money-in | Stripe money-in | in progress | Test rails proven end to end on 2026-11-04; live payments were not verified by this ledger. | [commit 4c8d2f6](<https://github.com/commonweavelabs-crypto/compute-fund/commit/4c8d2f6>) |
| LiteLLM-gateway | LiteLLM gateway money-out | done | All five ROADMAP capabilities verified in code 2026-12-17 (Quinn): per-project virtual keys issued owner-only (app/app/api/gateway/key/route.ts); hard cap = donated dollars at issue, 402 at cap, no rollover (app/app/api/gateway/v1/chat/completions/route.ts); model allowlist from the CFQ method (403 off-list); endpoint scoping (chat/completions only); append-only receipt audit on every completion. CAVEAT for review: the implementation is a hand-rolled OpenAI-compatible proxy (CF_GATEWAY_UPSTREAM, default ollama.com/v1) - no LiteLLM dependency. | [commit 1a94391](<https://github.com/commonweavelabs-crypto/compute-fund/commit/1a94391>) |
| ToS-stack | ToS stack | unverified | Investment wall + prepaid/single-purpose/non-transferable language is live in the site footer (app/components/chrome.tsx:462; live computefund.dev). Missing: no-deduction clause, CFQ release/revoke clause, email+phone identity, OFAC screening, and a ToS document itself (none in docs/; only the content policy at /policy/content). Checked 2026-12-17 (Quinn). | none on record |
| MVP-gate | MVP gate | open | Needs the money-out side first. | none on record |
| D5 | D5 discovery engine v1 (BUILT 2026-11-06, dev-verified) | done | Discovery board with live ranking. | [commit 9f260f5](<https://github.com/commonweavelabs-crypto/compute-fund/commit/9f260f5>) |
| Copy-Project | Copy-Project button ("adopt and rename" | unverified | No Copy-Project/'adopt and rename' button found in app code; an open-gates preference toggle exists (/account/settings: 'projects whose maintainers stepped away and the community can adopt') - related mechanic, different surface. Checked 2026-12-17 (Quinn). | none on record |
| Search-discovery | Search + discovery (deliberately non-addictive | in progress | Discover page, tag filter and anonymous search signals exist; weekly top list and optional modes not checked. | [commit 7e965e0](<https://github.com/commonweavelabs-crypto/compute-fund/commit/7e965e0>) |
| SHOWCASE | SHOWCASE LAYER | unverified | D5 data spine shipped (commit 9f260f5) and the open-gates preference toggle is live (/account/settings); the weekly top-excitement hero feature and an OPEN-GATES section on discover/landing are not found in app code. Checked 2026-12-17 (Quinn). | [commit 9f260f5](<https://github.com/commonweavelabs-crypto/compute-fund/commit/9f260f5>) |
| Follow-vs-funding | Follow vs funding split; auto-follow on fund (David-era pattern) | unverified | Split half done: the follow ledger is independent of funding (app/app/api/follow, commit 9f260f5). Auto-follow-on-fund NOT found: the checkout route has no follow writes and /api/fund is a checkout alias. Checked 2026-12-17 (Quinn). | [commit 9f260f5](<https://github.com/commonweavelabs-crypto/compute-fund/commit/9f260f5>) |
| P2-06 | Comments ON RELEASES only; ratings; community badges ("Compute Sponsor") | unverified | CFR v0 rating engine shipped (commit 73402d7; CFR renders on project pages). Release-gated comments NOT found (stack comments exist in stack-view, not release comments); the 'Compute Sponsor' badge is absent from app code. Checked 2026-12-17 (Quinn). | [commit 73402d7](<https://github.com/commonweavelabs-crypto/compute-fund/commit/73402d7>) |
| P2-07 | PROJECT PAGE 'TRUST SURFACE' revamp | in progress | Receipts panel exists on project pages; milestone and trust-surface revamp is the milestone-cards work now in progress. | none on record |
| P2-08 | LANDING HERO copy | unverified | Live hero carries the adapted line 'AI made output infinite; what is scarce now is provenance, trust, and care' (computefund.dev, fetched 2026-12-17) but NOT the full A1 copy - 'funds the scarce half - and proves it landed' is absent; no CFR badge on cards (CFR renders on the project page only). Checked live 2026-12-17 (Quinn). | [https://computefund.dev/](<https://computefund.dev/>) |
| P2-09 | FAILURE-ANALYSIS receipts | unverified | falsified_by field exists on projects (app/lib/schema.sql; /api/project accepts it; /api/pubproj exposes it) but no failure-analysis template minting on falsification is found in app code. Checked 2026-12-17 (Quinn). | none on record |
| P2-10 | 'Order an audit' CTA | unverified | No 'order an audit' CTA and no audit-milestone productization found in app code. Checked 2026-12-17 (Quinn). | none on record |
| P2-11 | SLOW-MONEY page | unverified | No SLOW-MONEY page or route in the app route tree. Checked 2026-12-17 (Quinn). | none on record |
| P2-12 | MESSAGING LAW | unverified | Banned lead phrase absent from all app copy (grep, 2026-12-17); the live home leads with receipts ('receipts are the product', 'investors: none'). A full marketing-surface audit was not performed - the law spans every surface. Checked 2026-12-17 (Quinn). | [https://computefund.dev/](<https://computefund.dev/>) |
| P2-13 | AGENCY RECEIPTS package | unverified | No agency/work-orders lane found in app code. Checked 2026-12-17 (Quinn). | none on record |
| P2-14 | METRIC LAW | unverified | Home HeroMetrics are funding/donor sums (receipt-tied); discover shows follow/velocity event metrics (commit 9f260f5) - action-facts, not receipts; whether that satisfies the law is a judgment call, not mechanically verifiable. Checked 2026-12-17 (Quinn). | [commit 9f260f5](<https://github.com/commonweavelabs-crypto/compute-fund/commit/9f260f5>) |
| P2-15 | CURATED LISTS v1 SHIPPED | done | Curated lists with one vote per account per item. | [commit 262f16d](<https://github.com/commonweavelabs-crypto/compute-fund/commit/262f16d>) |
| P2-16 | CURATED LISTS v2 | in progress | Stacks builder, match, refine, comments and a featured stack are live; demote rule and list editor not checked. | [commit 2e4bc75](<https://github.com/commonweavelabs-crypto/compute-fund/commit/2e4bc75>) [commit 3206091](<https://github.com/commonweavelabs-crypto/compute-fund/commit/3206091>) |
| P2-17 | Effekseer held | on hold | Owner: upstream developer. | none on record |
| S-01 | v2a+v2b SHIPPED (12/05) | done | Stacks and weighted stones live. | [commit d791aa6](<https://github.com/commonweavelabs-crypto/compute-fund/commit/d791aa6>) |
| S-02 | CFR v0 | done | Rating computed from a one-time sample of external signals plus community and receipts. | [commit 73402d7](<https://github.com/commonweavelabs-crypto/compute-fund/commit/73402d7>) |
| S-03 | Public answer pages | open | Not started as far as this ledger knows. | none on record |
| N-1 | N-1 Name the network core | done | Document written. Evidence is the roadmap entry only; no commit was recorded. | [https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md](<https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md>) |
| N-2 | N-2 docs/RISK-INVENTORY.md | done | Document written. Evidence is the roadmap entry only; no commit was recorded. | [https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md](<https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md>) |
| N-3 | N-3 COMPLEXITY FIREWALL (standing law) | open | Standing rule, not a build item. | none on record |
| N-4 | N-4 advisor bench | on hold | Owner: Gui. | none on record |
| N-5 | N-5 Open-Gates = the red-ocean scanner (demand-proven, delivery-starved = | open | Not started as far as this ledger knows. | none on record |
| N-8 | N-8 play-to-win gate | on hold | Waits for pilot receipts. | none on record |
| D1-AUTH | D1-AUTH | done | GitHub sign-in used live by Gui on 2026-11-07. Evidence is the roadmap entry only; no commit was recorded. | [https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md](<https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md>) |
| P1-12 | [x] D3-CREATE-FLOW | in progress | Start flow live at /start/project; /create route absent. | [https://computefund.dev/start/project](<https://computefund.dev/start/project>) |
| D3-TEST | D3-TEST | done | Scripted tests for the create path. Evidence is the roadmap entry only; no commit was recorded. | [https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md](<https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md>) |
| D2-CLAIM-FLOW | D2-CLAIM-FLOW | done | Claim flow verified live. Evidence is the roadmap entry only; no commit was recorded. | [https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md](<https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md>) |
| D3-PILOT-PIPE-TEST | D3-PILOT-PIPE-TEST (Stage 0 of PILOT-PROPOSAL) | on hold | Owner: Gui (dogfood claim). | none on record |
| P1-16 | MVP-GATE rerun with REAL USER | open | Not started as far as this ledger knows. | none on record |
| R1 | R1 RECEIPTS-CORE (solidify the spine) | unverified | Insert-only receipts verified in code (app/lib/schema.sql:49-60; app/lib/db.ts:376-385; no UPDATE/DELETE on receipts in the codebase); public project pages show receipts (live). R1 scope still open: kind set differs (schema :55 lists classify/generation/bench/ops; R1 requires ops/payment/milestone/artifact/commit/review/rent), no export endpoint, no actor/external-link provenance fields, no scripted mint-all-kinds test. Checked 2026-12-17 (Quinn). | none on record |
| R2 | R2 RECEIPTS-INGEST-GITHUB | unverified | Project repo link + D1-verified claim flow shipped; R2 intake (poller + webhook for CFQ-id-tagged commits/releases/issues, idempotent minting with repo+sha dedupe, per-project toggle) not found in app code - the only webhook is Stripe. Checked 2026-12-17 (Quinn). | none on record |
| R3 | R3 RECEIPTS-ARTIFACTS (non-git outputs) | unverified | Upload rail is D3 media-only (app/app/api/upload: logo/avatar/hero, 2MB images); the R3 flow (artifact upload -> server-side sha256 -> receipt row -> external host link, connector interface per host) is not found. Checked 2026-12-17 (Quinn). | none on record |
| R4 | R4 RECEIPTS-ANCHOR (toggle-aware design) | unverified | No hash chain: receipts carry a per-row output_hash but no prev-hash linkage or per-project Merkle root (app/lib/schema.sql; app/lib/db.ts); no tamper-evident verification script found. Checked 2026-12-17 (Quinn). | none on record |
| R5 | R5 FORK-RENT PORT (from compute-fund-v0; the D-port item, pulled forward as | open | Not started as far as this ledger knows. | none on record |
| R-dep | R-dep D1-EXPAND CLAIM OWNERSHIP CHECK (expands existing D1-AUTH) | unverified | Identity-bound claim proof shipped (commit 4da4ec5: the login GitHub handle must equal the repo owner to claim, app/app/api/claim/route.ts). R-dep scope incomplete: no GitHub-API owner/admin check, no fork path, no scripted negative test (claiming JuneYaooo/rea-video by a non-owner must fail) found. Checked 2026-12-17 (Quinn). | [commit 4da4ec5](<https://github.com/commonweavelabs-crypto/compute-fund/commit/4da4ec5>) |
| A-VERIFY | A-VERIFY STRIPE AGENT-PAY | unverified | No verification record: docs/FOUNDER-WATCHLIST.md has no Stripe agent-pay entry (grep, 2026-12-17) and the ROADMAP gates the A-series on verification riding the FOUNDER-WATCHLIST pass. The spec doc (docs/AGENT-PAYMENTS-UNLOCKS.md, commit f87debc) keeps the API UNVERIFIED until its docs are read. Re-checked 2026-12-17 (Quinn). | [commit f87debc](<https://github.com/commonweavelabs-crypto/compute-fund/commit/f87debc>) |
| A1 | A1 AGENT PATRONS | open | Not started as far as this ledger knows. | none on record |
| A2 | A2 AUTOMATIC UPSTREAM RENT | open | Not started as far as this ledger knows. | none on record |
| A3 | A3 AGENT COMPUTE MARKETPLACE | open | Not started as far as this ledger knows. | none on record |
| A4 | A4 AUTO-REPLENISH PATRON POOLS | open | Not started as far as this ledger knows. | none on record |
| D-TAKEDOWN | D-TAKEDOWN REQUEST PATH | in progress | Report inbox + takedown door live (/report, commit c381ca6); 48h language present (app/app/policy/content/page.tsx:40; app/app/start/project/page.tsx:119). BUT no takedown affordance on unclaimed project pages (absent from project/[slug] and p/[slug] code; the live /p/3d-force-graph page shows none) and no platform hide action in code - the ROADMAP falsification condition ('no affordance on unclaimed pages') is met. Checked 2026-12-17 (Quinn). Status set to in progress per Hermes review 2026-12-17: partly live, part missing. Build work claimed by Quinn 2026-12-17. | [commit c381ca6](<https://github.com/commonweavelabs-crypto/compute-fund/commit/c381ca6>) |
| WEALTH-1 | WEALTH-1 | open | Design not started as far as this ledger knows. | none on record |
| WEALTH-2 | WEALTH-2 PATRON-UNLOCK (10/23) | open | Not started as far as this ledger knows. | none on record |
| WATCH-1 | WATCH #1 | on hold | Owner: Gui (watch and read list). | none on record |
| WATCH-2 | WATCH #2 | on hold | Owner: Gui (watch and read list). | none on record |
| WATCH-3 | WATCH #3 | on hold | Owner: Gui (watch and read list). | none on record |
| READ-4 | READ #4 | on hold | Owner: Gui (watch and read list). | none on record |
| LAUNCH-ADS | LAUNCH-ADS study frame | on hold | Owner: Gui (outreach study). | none on record |
| OPUS-AUTHORS | OPUS-AUTHORS HARVEST | on hold | Owner: Gui (outreach). | none on record |
| CREATOR-PATRON | CREATOR/PATRON BALANCE (the standing law) | open | Standing rule, not a build item. | none on record |
| DEBUG-SESSION | DEBUG-SESSION (Wed) | on hold | Owner: Gui (audit session). | none on record |
| OUTREACH-1 | OUTREACH-1 | on hold | Owner: Gui. | none on record |
| Platform-fee | Platform fee % | open | Later phase. | none on record |
| Printed-compute | Printed compute spread on token dispensing (published %, receipts show it) | open | Later phase. | none on record |
| Project-images | Project images (AI-generated welcome), creator storefronts | open | Later phase. | none on record |
| Unspent-credit | Unspent-credit return flows + treasury display | open | Later phase. | none on record |
| Mirror-repo | Mirror-repo layer | open | Later phase. | none on record |
| Cardano-commit | Cardano commit stamping | open | Later phase. | none on record |
| Receipt-depth | Receipt depth | open | Later phase. | none on record |
| Commercial-Layer | Commercial Layer (revenue projects pay compute forward) + Reserve Layer (emergency compute | open | Later phase. | none on record |
| Community-governance | Community governance votes (fee %, feature priority, allocations) | open | Later phase. | none on record |
| Co-ownership | Co-ownership/revenue-sharing ideas from the legacy manifesto are DISAVOWED (conflict with  | open | Disavowed idea; kept for the record. | none on record |
| Open-GPU | Open GPU pools / democratic allocation (only if community carries it) | open | Later phase. | none on record |
| P5-04 | "Central bank of the agent economy" currency framing | open | Deferred by decision. | none on record |
| Domain-negotiation | Domain negotiation outreach (send-when-Gmail-connected) | on hold | Owner: Gui. | none on record |
| compute-fund-expiry | compute.fund expiry watch | on hold | Renewal date 2027-01-22; owner: Gui. | none on record |
| L-03 | EMAIL CAPABILITY (must - Gui 2026-11-04) | in progress | The commonweavelabs mailbox is connected for sending and receiving; agent mail relay for platform reports is manual. | none on record |
| D5-2 | D5 | done | Shipped. | [commit 9f260f5](<https://github.com/commonweavelabs-crypto/compute-fund/commit/9f260f5>) |
| D1 | D1 | done | Verified live. Evidence is the roadmap entry only; no commit was recorded. | [https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md](<https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md>) |
| LIVE-CLAIM | LIVE-CLAIM verified — | done | Verified live. Evidence is the roadmap entry only; no commit was recorded. | [https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md](<https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md>) |
| M-AUTH-REFINE | M-AUTH-REFINE | open | Not started as far as this ledger knows. | none on record |
| CF-S01 | Anonymous search signals and open search dashboard | done | Every search logged without accounts; dashboard public. | [commit 7e965e0](<https://github.com/commonweavelabs-crypto/compute-fund/commit/7e965e0>) |
| CF-S02 | Data consent screen and privacy page | done | Consent asked once per account before the dashboard. | [commit cf2d5ec](<https://github.com/commonweavelabs-crypto/compute-fund/commit/cf2d5ec>) |
| CF-S03 | User settings and report page | done | Fifteen settings switches; five-door report page. | [commit c381ca6](<https://github.com/commonweavelabs-crypto/compute-fund/commit/c381ca6>) |
| CF-S04 | Content policy agreement before starting a project | done | Agreement first, then the question. | [commit bc55d84](<https://github.com/commonweavelabs-crypto/compute-fund/commit/bc55d84>) |
| CF-S05 | Vetted one-link import lane | done | License, activity and grade gate per link. | [commit ba25185](<https://github.com/commonweavelabs-crypto/compute-fund/commit/ba25185>) |
| CF-S06 | Stacks: run-this-stack, refine into a variant, comments | done | Match, variant and comment flows verified end to end. | [commit 2e4bc75](<https://github.com/commonweavelabs-crypto/compute-fund/commit/2e4bc75>) |
| CF-S07 | Maintainers' featured stack on the home page | done | Run Qwen 4 on one 16 GB GPU, eleven tools. | [commit 3206091](<https://github.com/commonweavelabs-crypto/compute-fund/commit/3206091>) |
| CF-S08 | Milestone cards on project pages, starting with Compute Fund itself | done | Ninety-nine cards on the Compute Fund page, read from this file. | [commit 50d2297](<https://github.com/commonweavelabs-crypto/compute-fund/commit/50d2297>) |
| CF-S10 | Project timeline on every project page: milestones, budgets and forks | open | Blueprint + visual brainstorm + standalone modules built and verified (commits 5072b0e/6af7ee6; spec of record TIMELINE-VISUALIZER-SPEC.md). PICK 2026-12-21 (Gui): the lab v1.1 combined map - timeline-map-lab/transit-map.html (two lenses: ALL ecosystem <-> single project, compare/grid/spacing/sound controls; local-only lab repo by Qwen, HANDOFF.md for Hermes). Refinements pending (v1.2: trail-stone labels repeat 'Renderer plugins' on every lane); lab output merges to this repo on Gui's word, then site integration. | [https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/SPECS/TIMELINE-VISUALIZER-SPEC.md](<https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/SPECS/TIMELINE-VISUALIZER-SPEC.md>) |
| CF-S09 | Reports reach a human by email automatically | open | Today reports sit in the database and are relayed by hand. | none on record |
| CF-S11 | Monthly search-pattern report for creators (generator + first public post) | in progress | Generator built (scripts/llm-search-report.py, Hermes 2026-12-21) and first window produced as DRAFT (docs/search-reports/2026-12/: 3 engine-room probe rows on record, below the publishing gate). Per the D5 iron law the report uses real rows only, never backfilled - the first PUBLIC blog post ships the first window with 40+ real searches over 7+ distinct days; publish = Gui's sign-off. | none on record |
| CF-S12 | Project transit map renders the REAL milestone ledger (live) | in progress | Gui order 2026-12-21: plan first, execute on his go. Spec of record: docs/SPECS/MILESTONE-TRANSIT-AGENT-SPEC.md (bridge scripts/ledger-to-transit.py + transit data on /api/milestones + lab v1.1 map ported onto /p/compute-fund; mapping cites the rules digest). Build blocked only on Gui's go. | [https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/SPECS/MILESTONE-TRANSIT-AGENT-SPEC.md](<https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/SPECS/MILESTONE-TRANSIT-AGENT-SPEC.md>) |
| CF-S13 | Agent-to-platform milestone protocol (MCP server + agent tokens) | open | Gui order 2026-12-21 (same spec, HALF TWO): hosted MCP at /mcp (read tools public: search/get/list/search-open-data; write tools: propose/claim/close/note, proof-required close under the ledger law), project-scoped agent tokens minted at /account/agents, every write = append-only receipt + event, ownership per the claim law. Build order + 4 open decisions in the spec; NOT started until Gui's go. | [https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/SPECS/MILESTONE-TRANSIT-AGENT-SPEC.md](<https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/SPECS/MILESTONE-TRANSIT-AGENT-SPEC.md>) |
<!-- generated:end -->
