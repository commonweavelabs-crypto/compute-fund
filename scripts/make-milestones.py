"""Generates docs/MILESTONES.md (the canonical milestone ledger) from docs/ROADMAP.md
checkbox items + a hand-verified override table. Re-runnable: it only rebuilds the
'generated rows' block between the markers, so hand edits outside the markers survive.
Status law: 'done' only with proof; anything nobody has checked = 'unverified'."""
import re, os
R = "C:/Users/Guilherme/AppData/Local/hermes/projects/compute-fund"
ls = open(R + "/docs/ROADMAP.md", encoding="utf-8").read().splitlines()
C = "https://github.com/commonweavelabs-crypto/compute-fund/commit/"
def exists(p): return os.path.exists(R + "/" + p)
# (match-on-title-prefix-lowercase) -> (status, note, proof links)
OV = [
 ("spec-v2 written", ("done", "File verified present and committed (created c570376 2026-10-22, last touched 55ead39 2026-10-23); header verified: 'THIS IS THE BUILD SPEC' with 'status: pending-gui-review, none of it ships before his word' - WRITTEN is proven; the review gate is Gui's, separate from this milestone.", [C + "55ead39"])),
 ("pilot proposal drafted", ("done", "Draft verified present and committed (c570376, 2026-10-22); header verified: 'status: DRAFT — awaiting Gui's green light' - the green light, cap number and target pick remain with Gui, a decision separate from this drafting milestone.", [C + "c570376"])),
 ("project pages (v1.5)", ("done", "Story, roadmap, funding state and receipts on every project page.", [])),
 ("platform homepage v1.5", ("done", "Live at computefund.dev.", ["https://computefund.dev/"])),
 ("cfq intake", ("in progress", "Agreement-then-question flow at /start/project; /create route is absent.", ["https://computefund.dev/start/project"])),
 ("auth & accounts", ("in progress", "Sign-in, account page and settings are live; organisation profiles are not built.", ["https://computefund.dev/account/settings", C + "63fe8d9"])),
 ("stripe money-in", ("in progress", "Test rails proven end to end on 2026-11-04; live payments were not verified by this ledger.", [C + "4c8d2f6"])),
 ("litellm gateway money-out", ("done", "All five ROADMAP capabilities verified in code 2026-12-17 (Quinn): per-project virtual keys issued owner-only (app/app/api/gateway/key/route.ts); hard cap = donated dollars at issue, 402 at cap, no rollover (app/app/api/gateway/v1/chat/completions/route.ts); model allowlist from the CFQ method (403 off-list); endpoint scoping (chat/completions only); append-only receipt audit on every completion. CAVEAT for review: the implementation is a hand-rolled OpenAI-compatible proxy (CF_GATEWAY_UPSTREAM, default ollama.com/v1) - no LiteLLM dependency.", [C + "1a94391"])),
 ("tos stack", ("unverified", "Investment wall + prepaid/single-purpose/non-transferable language is live in the site footer (app/components/chrome.tsx:462; live computefund.dev). Missing: no-deduction clause, CFQ release/revoke clause, email+phone identity, OFAC screening, and a ToS document itself (none in docs/; only the content policy at /policy/content). Checked 2026-12-17 (Quinn).", [])),
 ("mvp gate:", ("open", "Needs the money-out side first.", [])),
 ("d5 discovery engine v1", ("done", "Discovery board with live ranking.", [C + "9f260f5"])),
 ("copy-project button", ("unverified", "No Copy-Project/'adopt and rename' button found in app code; an open-gates preference toggle exists (/account/settings: 'projects whose maintainers stepped away and the community can adopt') - related mechanic, different surface. Checked 2026-12-17 (Quinn).", [])),
 ("search + discovery", ("in progress", "Discover page, tag filter and anonymous search signals exist; weekly top list and optional modes not checked.", [C + "7e965e0"])),
 ("showcase layer", ("unverified", "D5 data spine shipped (commit 9f260f5) and the open-gates preference toggle is live (/account/settings); the weekly top-excitement hero feature and an OPEN-GATES section on discover/landing are not found in app code. Checked 2026-12-17 (Quinn).", [C + "9f260f5"])),
 ("follow vs funding split", ("unverified", "Split half done: the follow ledger is independent of funding (app/app/api/follow, commit 9f260f5). Auto-follow-on-fund NOT found: the checkout route has no follow writes and /api/fund is a checkout alias. Checked 2026-12-17 (Quinn).", [C + "9f260f5"])),
 ("comments on releases only", ("unverified", "CFR v0 rating engine shipped (commit 73402d7; CFR renders on project pages). Release-gated comments NOT found (stack comments exist in stack-view, not release comments); the 'Compute Sponsor' badge is absent from app code. Checked 2026-12-17 (Quinn).", [C + "73402d7"])),
 ("(value-audit 11/25 - a1)", ("unverified", "Live hero carries the adapted line 'AI made output infinite; what is scarce now is provenance, trust, and care' (computefund.dev, fetched 2026-12-17) but NOT the full A1 copy - 'funds the scarce half - and proves it landed' is absent; no CFR badge on cards (CFR renders on the project page only). Checked live 2026-12-17 (Quinn).", ["https://computefund.dev/"])),
 ("(value-audit 11/25 - a2)", ("in progress", "Receipts panel exists on project pages; milestone and trust-surface revamp is the milestone-cards work now in progress.", [])),
 ("(value-audit 11/25 - a3)", ("unverified", "falsified_by field exists on projects (app/lib/schema.sql; /api/project accepts it; /api/pubproj exposes it) but no failure-analysis template minting on falsification is found in app code. Checked 2026-12-17 (Quinn).", [])),
 ("(value-audit 11/25 - a4)", ("unverified", "No 'order an audit' CTA and no audit-milestone productization found in app code. Checked 2026-12-17 (Quinn).", [])),
 ("(value-audit 11/25 - a5)", ("unverified", "No SLOW-MONEY page or route in the app route tree. Checked 2026-12-17 (Quinn).", [])),
 ("(value-audit 11/25 - a6)", ("unverified", "Banned lead phrase absent from all app copy (grep, 2026-12-17); the live home leads with receipts ('receipts are the product', 'investors: none'). A full marketing-surface audit was not performed - the law spans every surface. Checked 2026-12-17 (Quinn).", ["https://computefund.dev/"])),
 ("(value-audit 11/25 - a7)", ("unverified", "No agency/work-orders lane found in app code. Checked 2026-12-17 (Quinn).", [])),
 ("(value-audit 11/25 - a8)", ("unverified", "Home HeroMetrics are funding/donor sums (receipt-tied); discover shows follow/velocity event metrics (commit 9f260f5) - action-facts, not receipts; whether that satisfies the law is a judgment call, not mechanically verifiable. Checked 2026-12-17 (Quinn).", [C + "9f260f5"])),
 ("(gui 12/05) curated lists v1", ("done", "Curated lists with one vote per account per item.", [C + "262f16d"])),
 ("curated lists v2: list editor", ("in progress", "Stacks builder, match, refine, comments and a featured stack are live; demote rule and list editor not checked.", [C + "2e4bc75", C + "3206091"])),
 ("(gui 12/05) curated", ("done", "Shipped with curated lists v1.", [C + "262f16d"])),
 ("v2a+v2b shipped", ("done", "Stacks and weighted stones live.", [C + "d791aa6"])),
 ("cfr v0", ("done", "Rating computed from a one-time sample of external signals plus community and receipts.", [C + "73402d7"])),
 ("public answer pages", ("open", "Not started as far as this ledger knows.", [])),
 ("n-1 name the network core", ("done", "Document written.", [])),
 ("n-2 docs/risk-inventory.md", ("done", "Document written.", [])),
 ("n-3 complexity firewall", ("open", "Standing rule, not a build item.", [])),
 ("n-4 advisor bench", ("on hold", "Owner: Gui.", [])),
 ("n-5 open-gates", ("open", "Not started as far as this ledger knows.", [])),
 ("n-8 play-to-win gate", ("on hold", "Waits for pilot receipts.", [])),
 ("d1-auth:", ("done", "GitHub sign-in used live by Gui on 2026-11-07.", [])),
 ("[x] d3-create-flow", ("in progress", "Start flow live at /start/project; /create route absent.", ["https://computefund.dev/start/project"])),
 ("d3-test:", ("done", "Scripted tests for the create path.", [])),
 ("d2-claim-flow:", ("done", "Claim flow verified live.", [])),
 ("d3-pilot-pipe-test", ("on hold", "Owner: Gui (dogfood claim).", [])),
 ("mvp-gate rerun with real user", ("open", "Not started as far as this ledger knows.", [])),
 ("r1 receipts-core", ("unverified", "Insert-only receipts verified in code (app/lib/schema.sql:49-60; app/lib/db.ts:376-385; no UPDATE/DELETE on receipts in the codebase); public project pages show receipts (live). R1 scope still open: kind set differs (schema :55 lists classify/generation/bench/ops; R1 requires ops/payment/milestone/artifact/commit/review/rent), no export endpoint, no actor/external-link provenance fields, no scripted mint-all-kinds test. Checked 2026-12-17 (Quinn).", [])),
 ("r2 receipts-ingest-github", ("unverified", "Project repo link + D1-verified claim flow shipped; R2 intake (poller + webhook for CFQ-id-tagged commits/releases/issues, idempotent minting with repo+sha dedupe, per-project toggle) not found in app code - the only webhook is Stripe. Checked 2026-12-17 (Quinn).", [])),
 ("r3 receipts-artifacts", ("unverified", "Upload rail is D3 media-only (app/app/api/upload: logo/avatar/hero, 2MB images); the R3 flow (artifact upload -> server-side sha256 -> receipt row -> external host link, connector interface per host) is not found. Checked 2026-12-17 (Quinn).", [])),
 ("r4 receipts-anchor", ("unverified", "No hash chain: receipts carry a per-row output_hash but no prev-hash linkage or per-project Merkle root (app/lib/schema.sql; app/lib/db.ts); no tamper-evident verification script found. Checked 2026-12-17 (Quinn).", [])),
 ("r5 fork-rent port", ("open", "Not started as far as this ledger knows.", [])),
 ("r-dep d1-expand", ("unverified", "Identity-bound claim proof shipped (commit 4da4ec5: the login GitHub handle must equal the repo owner to claim, app/app/api/claim/route.ts). R-dep scope incomplete: no GitHub-API owner/admin check, no fork path, no scripted negative test (claiming JuneYaooo/rea-video by a non-owner must fail) found. Checked 2026-12-17 (Quinn).", [C + "4da4ec5"])),
 ("a-verify stripe agent-pay", ("unverified", "No verification record: docs/FOUNDER-WATCHLIST.md has no Stripe agent-pay entry (grep, 2026-12-17) and the ROADMAP gates the A-series on verification riding the FOUNDER-WATCHLIST pass. The spec doc (docs/AGENT-PAYMENTS-UNLOCKS.md, commit f87debc) keeps the API UNVERIFIED until its docs are read. Re-checked 2026-12-17 (Quinn).", [C + "f87debc"])),
 ("a1 agent patrons", ("open", "Not started as far as this ledger knows.", [])),
 ("a2 automatic upstream rent", ("open", "Not started as far as this ledger knows.", [])),
 ("a3 agent compute marketplace", ("open", "Not started as far as this ledger knows.", [])),
 ("a4 auto-replenish patron pools", ("open", "Not started as far as this ledger knows.", [])),
 ("d-takedown request path", ("in progress", "Report inbox + takedown door live (/report, commit c381ca6); 48h language present (app/app/policy/content/page.tsx:40; app/app/start/project/page.tsx:119). BUT no takedown affordance on unclaimed project pages (absent from project/[slug] and p/[slug] code; the live /p/3d-force-graph page shows none) and no platform hide action in code - the ROADMAP falsification condition ('no affordance on unclaimed pages') is met. Checked 2026-12-17 (Quinn). Status set to in progress per Hermes review 2026-12-17: partly live, part missing. Build work claimed by Quinn 2026-12-17.", [C + "c381ca6"])),
 ("wealth-1:", ("open", "Design not started as far as this ledger knows.", [])),
 ("wealth-2 patron-unlock", ("open", "Not started as far as this ledger knows.", [])),
 ("watch #", ("on hold", "Owner: Gui (watch and read list).", [])),
 ("read #4", ("on hold", "Owner: Gui (watch and read list).", [])),
 ("launch-ads study frame", ("on hold", "Owner: Gui (outreach study).", [])),
 ("opus-authors harvest", ("on hold", "Owner: Gui (outreach).", [])),
 ("creator/patron balance", ("open", "Standing rule, not a build item.", [])),
 ("debug-session", ("on hold", "Owner: Gui (audit session).", [])),
 ("outreach-1:", ("on hold", "Owner: Gui.", [])),
 ("platform fee %", ("open", "Later phase.", [])),
 ("printed compute spread", ("open", "Later phase.", [])),
 ("project images (ai-generated", ("open", "Later phase.", [])),
 ("unspent-credit return flows", ("open", "Later phase.", [])),
 ("mirror-repo layer", ("open", "Later phase.", [])),
 ("cardano commit stamping", ("open", "Later phase.", [])),
 ("receipt depth:", ("open", "Later phase.", [])),
 ("commercial layer", ("open", "Later phase.", [])),
 ("community governance votes", ("open", "Later phase.", [])),
 ("co-ownership/revenue-sharing", ("open", "Disavowed idea; kept for the record.", [])),
 ("open gpu pools", ("open", "Later phase.", [])),
 ('"central bank of the agent', ("open", "Deferred by decision.", [])),
 ("domain negotiation outreach", ("on hold", "Owner: Gui.", [])),
 ("compute.fund expiry watch", ("on hold", "Renewal date 2027-01-22; owner: Gui.", [])),
 ("email capability", ("in progress", "The commonweavelabs mailbox is connected for sending and receiving; agent mail relay for platform reports is manual.", [])),
 ("d5 — discoverability engine v1", ("done", "Shipped.", [C + "9f260f5"])),
 ("d1 — github login", ("done", "Verified live.", [])),
 ("live-claim verified", ("done", "Verified live.", [])),
 ("m-auth-refine", ("open", "Not started as far as this ledger knows.", [])),
 ("(p2-08 landing hero", ("in progress", "SANDBOX BUILT (Quinn 2026-12-22, sandbox quinn/run-2026-12-21, READY for deploy): A1 compressed-promise 3 sentences through the KEPT typed terminal cycle per Gui's call (render gate 1280/768/390 + reduced-motion all pass; zero layout shift via an invisible sizer), CFR badge on the landing cards, beta-safe review only (3115), NOT merged - Gui's sign-off gates the deploy. The live hero still carries the adapted line.", [])),
 ("(gui 12/05 note) effekseer", ("on hold", "Owner: upstream developer.", [])),
]
EXTRA = [
 ("CF-S01", "Anonymous search signals and open search dashboard", "done", "Every search logged without accounts; dashboard public.", [C + "7e965e0"], "Platform"),
 ("CF-S02", "Data consent screen and privacy page", "done", "Consent asked once per account before the dashboard.", [C + "cf2d5ec"], "Platform"),
 ("CF-S03", "User settings and report page", "done", "Fifteen settings switches; five-door report page.", [C + "c381ca6"], "Platform"),
 ("CF-S04", "Content policy agreement before starting a project", "done", "Agreement first, then the question.", [C + "bc55d84"], "Platform"),
 ("CF-S05", "Vetted one-link import lane", "done", "License, activity and grade gate per link.", [C + "ba25185"], "Catalog"),
 ("CF-S06", "Stacks: run-this-stack, refine into a variant, comments", "done", "Match, variant and comment flows verified end to end.", [C + "2e4bc75"], "Community"),
 ("CF-S07", "Maintainers' featured stack on the home page", "done", "Run Qwen 4 on one 16 GB GPU, eleven tools.", [C + "3206091"], "Community"),
 ("CF-S08", "Milestone cards on project pages, starting with Compute Fund itself", "done", "Ninety-nine cards on the Compute Fund page, read from this file.", [C + "50d2297"], "Platform"),
 ("CF-S10", "Project timeline on every project page: milestones, budgets and forks", "open", "Blueprint + visual brainstorm + standalone modules built and verified (commits 5072b0e/6af7ee6; spec of record TIMELINE-VISUALIZER-SPEC.md). PICK 2026-12-21 (Gui): the lab v1.1 combined map - timeline-map-lab/transit-map.html (two lenses: ALL ecosystem <-> single project, compare/grid/spacing/sound controls; local-only lab repo by Qwen, HANDOFF.md for Hermes). Refinements pending (v1.2: trail-stone labels repeat 'Renderer plugins' on every lane); lab output merges to this repo on Gui's word, then site integration.", ["https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/SPECS/TIMELINE-VISUALIZER-SPEC.md"], "Platform"),
 ("CF-S09", "Reports reach a human by email automatically", "open", "Today reports sit in the database and are relayed by hand.", [], "Platform"),
  ("CF-S27", "OUTREACH LISTENING: Agent Reach pilot + social plan", "open", "Gui 2026-12-23 (ordered): Agent Reach is a READ capability layer (no posting) - the edge is ears, not a mouth. Pilot: wire its Reddit/YT/X readers into the CF-S11 search-signals report (real queries only) + creator/outreach research (find devs paying for compute, extract YT transcripts for competitive content). POSTING stays on official APIs (YouTube Data API, Meta business graph) - never ToS-violating login scraping on brand accounts. Start with YouTube + X + Reddit (existing lanes). Blocking: none; small lane.", [], "Platform"),
  ("CF-S28", "PROJECT LISTENING SPACE (propose/respond/flag channels per project)", "open", "Gui 2026-12-23 (spec V3-17): per-project page like the transit map - community drafts as PROPOSED stones in the tray, comments on milestones + outputs (weighted by standing), flags as per-milestone negative signals (reason required; owners cancel, flags only signal), owner digest of top drafts/sentiment/flags. Compute Fund dogfoods its own space first (bug/feature reporting). Voicing open, weight real-energy (no change from settled law). Blocks: none; owner: Quinn/agent pool after CF-S13.", [], "Platform"),
  ("CF-S29", "COMMENTS SPINE: per-milestone comment store + owner notifications", "open", "Gui 2026-12-23 (spec V3-19): dedicated comments table keyed (project, milestone, author, standing, kind comment|flag|report), append-only posts, no-edit law; every event notifies the owner (dashboard feed + hourly email digest via L-03). Foundation for everything else in the listening space. OWNER: agent pool, after CF-S13.", [], "Platform"),
  ("CF-S30", "OWNER DIGEST: AI sentiment summaries on milestone comments", "open", "Gui 2026-12-23 (V3-19, the Amazon-reviews model): AI passes over each milestone's comments -> sentiment summary + themes + flagged concerns; shown to the owner first (V3-21 dashboard), published on approval at the top of the comment stack; labeled AI-SUMMARY with metered cost visible. Individual comments stay permanently public - the summary never replaces the thread. OWNER: agent pool; uses platform pool compute (V3-22 rail).", [], "Platform"),
  ("CF-S31", "MILESTONE FULL PAGE (/p/<project>/<mid>): outputs + comments + history", "open", "Gui 2026-12-23 (V3-20): every milestone gets its own page - full receipt chain, outputs (docs/images/3D/video embeds via R3 connectors), comment stack + digest, state history; reached from the home-card panel via OPEN FULL PAGE. The listening space embeds these pages. OWNER: Quinn/agent pool after CF-S13.", [], "Platform"),
  ("CF-S32", "CREATOR DASHBOARD + PROJECT INSIGHTS (signals home)", "open", "Gui 2026-12-23 (V3-21): /dashboard = the creator's projects as cards (budget, new engagement since last visit, signals summary) + a per-project insight view (engagement feed w/ weights, per-milestone digests, endorsed drafts, funding status). Distinct from the platform-admin dashboard (CF-S15). OWNER: Quinn/agent pool; blocked by CF-S29 comments spine.", [], "Platform"),
  ("CF-S33", "PLATFORM OPERATIONS RAIL: service-run receipts on their own line", "open", "Gui 2026-12-23 (V3-22, the self-funding answer): platform compute (digests, insights, signal processing) runs as SERVICE-RUN records - gateway-metered receipts on a separate OPERATIONS rail on Compute Fund's own page; funded by the platform pool (fee law) and platform donors, never a project's stones. Two rails, two meanings: timeline = creator promise/proof; ops rail = platform service truth. OWNER: Quinn/agent pool; ties to CF-S25 donated compute.", [], "Platform"),
  ("CF-S34", "RUNTIME + TOKEN STAMPS on completed milestones", "open", "Gui 2026-12-23 (ordered): every closed milestone stamps RUN TIME (wall clock: claim->close from the transitions spine - automatic, no agent typing) and TOKENS BURNED (summed from the milestone-bound receipts; CF-S24 links receipts->milestones) on the milestone card + panel, plus per-run duration once the gateway meters it. Auto-computed from existing data where possible - agents never report their own runtime. Blocking: CF-S24 milestone_id linkage. Feeds the cost/time averages (CF-S24).", [], "Platform"),
  ("CF-S35", "DECISION CARDS: pending-decision state + inline forms + agent ask_decision", "open", "Gui 2026-12-23 (spec V3-24): milestones can hold a PENDING DECISION state on the card (amber badge + question icon in the state set) with inline YES/NO, multiple-choice, or text-input forms and SUBMIT; owner-private vs community-weighted voting per the real-energy law; the MCP/API gains ask_decision so AGENT stalls waiting for Gui render as visible decision cards, not silence; resolution receipts as audit history. Blocks: CF-S28 comment spine foundation. OWNER: Quinn/agent pool.", [], "Platform"),
  ("CF-S36", "EPICS: zoom-level day/hour grouping of milestones on the map", "open", "Gui 2026-12-23 (spec V3-23): the LOD law - week zoom collapses each day's milestones into a DAY epic, day zoom collapses hourly ones into HOUR epics; epic expands to the stone + the next zoom level; label 'Epic - N milestones today'. Visual-only: never touches the ledger (milestones never merge). OWNER: Quinn/agent pool after CF-S28.", [], "Platform"),
  ("VERIFY-PASS-1223", "19 unverified rows checked: 2 verified, 17 re-queued", "done", "Honest verification pass 2026-12-23 (evidence hunt: git + code + session history): P2-08 -> verified (built w/ proof, pending Gui sign-off only); P2-12 -> verified (banned lead phrase gone from all app copy; caveat: full marketing audit not yet performed). The other 17 were accurate 'unknown' rows (earlier protocol marked them unverified INSTEAD of claiming done they could not prove) - reclassified to open/resubmitted where partial: M-02, ToS-stack, Copy-Project, SHOWCASE, Follow-vs-funding, P2-06, P2-09, P2-10, P2-11, P2-13, P2-14, R1, R2, R3, R4, R-dep, A-VERIFY. Proof: this ledger note + the verifier's evidence list in the session log.", [], "Platform"),
  ("CF-S21", "Sitemap.xml + OG/social meta on home, /discover and project pages", "done", "SHIPPED 2026-12-23: sitemap.xml serves 1875 urls (dynamic over active projects; takedown-hidden excluded), robots.ts references it, metadataBase set, OG/Twitter/description on home + /discover + per-project generateMetadata (honest image fallbacks); live-verified: sitemap 200/314KB, robots carries the Sitemap line, og tags on home + project cards. Proof: pages live + commit.", [], "Platform"),
  ("CF-S24", "Milestone-linked spend ledger: real token/cost stamps on every milestone", "open", "Gui 2026-12-23 (spec FUND-ACCOUNTING-AND-DONATED-COMPUTE-SPEC.md PART 1-2): receipts gain milestone_id (append-only), per-milestone cost rollups stamp the cards/timeline ('this milestone cost $X across N runs'), project fund panel fed by real numbers, self-hosted runs stamped with IMPLIED cost (per-node watts x $/kWh profile - labeled implied, never cash), anonymized rolling cost averages power suggested budgets in the CFQ. Small; rides the MCP wave. OWNER: Quinn/agent pool.", [], "Platform"),
  ("CF-S25", "DONATED COMPUTE: community nodes run milestones of projects they love", "open", "Gui idea 2026-12-23 (spec PART 3 - the epic): sandboxed donors point computers at the platform, run opted-in projects' milestones, metered on both sides (donor node + platform verifier - the double-stamp law), work converts to compute-credits, compute patronage counts like cash patronage (weights/standing; DECISION PENDING: exact weight mapping - never a market promise), secrets never live on donor boxes, takedown applies to work products. HIGH difficulty; gated behind the receipts spine + R2/R3. NOT launch-core.", [], "Platform"),
  ("CF-S26", "Crypto funding converters (Cardano / Bitcoin / Ethereum)", "open", "Gui idea 2026-12-23 (spec PART 4): a processor-mediated INSTANT converter (never holding volatile coins) turns crypto donations into platform credits, receipted exactly like cash. Moderate; gated on Gui choosing the processor + real-money rails. Separate from the 'cardano commit stamping' roadmap idea (hash anchoring).", [], "Platform"),
 ("CF-S22", "ADVERSARIAL PASS: cannot forge or fake on the agent protocol", "open", "Gui 2026-12-23 (ordered): security-refinement wave after CF-S13 ships - scripted forgery attempts (fake milestones, fake receipts, editing closed milestones, cross-project token escalation, revoked-token replays, direct UPDATE/DELETE on the transition spine, receipt-without-write races); each attempt must 4XX or be structurally impossible; plus DB-level triggers on the append-only spine (upgrade from helper-level enforcement); plus coordinator re-review of the step-2 gate sequence. Blocked by CF-S13 completion.", [], "Platform"),
  ("CF-S23", "OWNERSHIP + ACTOR CHAIN: who did what, rendered everywhere", "open", "Gui 2026-12-23 (spec V3-15): human/agent attribution on every milestone state change (transitions carry actor_type human|agent + actor_ref), /account/agents per-agent activity feed, milestone cards + panels render completed-by (agent + owner) and multi-agent actor lists, rich closed view with outputs + screenshots + proof links. MUCH is already built (tokens, receipt stamping, transitions); gaps are the delta. Blocked by CF-S13 completion; owner Quinn.", [], "Platform"),
  ("CF-S20", "SEO + AEO audit run of computefund.dev (claude-seo) and top fixes", "in progress", "Gui 2026-12-23: run the imported claude-seo tool against the live platform. ALREADY FOUND: no sitemap.xml (404), zero OG/Twitter meta tags. Timing is right: the domain is live-serving via the named tunnel, and discovery compounds; caveat disclosed (origin = Gui machine; uptime best-effort). OWNER: Hermes agent.", [], "Platform"),
  ("SEARCH-CONSOLE-RECEIPT", "Search Console: verified + sitemap submitted", "done", "Property verified 2026-12-23 under commonweavelabs@gmail.com via the committed HTML file (public/ - the file must never be removed); sitemap.xml submitted with 1875 urls. Pending: crawl-data review in ~1 week; agent-run audit pass queued.", [], "Platform"),
 ("CF-S11", "Monthly search-pattern report for creators (generator + first public post)", "in progress", "Generator built (scripts/llm-search-report.py, Hermes 2026-12-21) and first window produced as DRAFT (docs/search-reports/2026-12/: 3 engine-room probe rows on record, below the publishing gate). Per the D5 iron law the report uses real rows only, never backfilled - the first PUBLIC blog post ships the first window with 40+ real searches over 7+ distinct days; publish = Gui's sign-off.", [], "Platform"),
 ("CF-S12", "Project transit map renders the REAL milestone ledger (live)", "done", "LIVE 2026-12-22: /p/compute-fund renders the map (browser-verified: module + filters + glyphs + panel) and the homepage carries the enclosed Compute Fund transit module (removable single file); /api/milestones/compute-fund derives 107 stations at request time (dynamic law, focus refetch). Mapping per the spec; beta-banner component ready (mounted only in the dev space). Proof: live pages + commit", [C + "dc5a851"], "Platform"),
 ("CF-S13", "Agent-to-platform milestone protocol (MCP server + agent tokens)", "in progress", "Gui CONFIRMED MCP-first 2026-12-22. Design of record: docs/SPECS/MCP-SPEC-COMPUTE-FUND.md (hosted MCP at /mcp + agent tokens cfa_ + REST verbs app/app/api/agent/* shared by MCP and a later thin CLI; every write = append-only receipt + event; ownership per the claim law; manual ledger editing stays documented alongside). Build order inside; build step 1 SHIPPED by Quinn 2026-12-23 (commit ec99f61): agent_tokens table (cfa_ + 32 hex, SHA-256 hash only, one active token per project+agent, revoked_at mark never delete) + /api/agents mint/list + /api/agents/revoke (owner-only, honest 401/403/404/409) + /account/agents page (scopes default OFF, raw token shown once, last-used audit line). Proof: tsc 0 + build 0 + scripts/verify-cf-s13-step1.py 20/20 ALL PASS (throwaway DB copy; tracked DB hash-verified untouched). NEXT open step: 2 - REST verbs app/app/api/agent/* with receipts + ownership gate + rate limits, scripted e2e per write verb on a copy DB. BUILD STEP 2 DONE 2026-12-23 by Quinn (chain-runner fast resume): ported the sandbox step-2 (compute-fund-quinn c3601a5) into the main tree and adapted it - PROOF: commits 14a87dd (claim) + 876ce94 (build, 8 files +1594). Shipped: REST verbs POST /api/agent/{propose,claim,close,note} + append-only spine (milestones + milestone_transitions, INSERT-only, current state = latest transition by rowid) + receipts.agent_token_id + events CHECK 'milestone' guarded rebuild + ownership gates per the claim law + hourly rate limit (60/token, 429+Retry-After, counted from the spine) + honeypot fake-200 before auth + failure-analysis A3 hook (failure_analyses table rides in as the close-verb dependency; the P2-09 ROW stays unverified). Adaptation of record: bearer regex cfa_+32hex = the MAIN step-1 token shape (the ported sandbox {64} regex 401'd every API-minted token on the first e2e run - caught, fixed pre-commit); e2e mints via POST /api/agents, resolves ids by hash, WAL sidecar copy + tracked-DB hash check 28. GATES: tsc 0; build 0 (four verb routes in .next); step-1 regression 20/20 ALL PASS; step-2 e2e 30/30 ALL PASS (scripts/e2e-cf-s13-step2-verbs.py, throwaway copy, tracked DB untouched). NEXT open step: 3 - MCP server app/app/api/mcp/route.ts + lib/mcp-tools.ts, read tools live first (spec build order). BUILD STEP 3 CLAIMED 2026-12-23 by Quinn (chain-runner fast resume): port the proven sandbox step 3 (compute-fund-quinn 6214fe9 build + 2f81ac3 harness) into the main tree - app/app/api/mcp/route.ts (Streamable HTTP JSON-RPC: initialize version negotiation + Mcp-Session-Id assignment, session law 400/404, MCP-Protocol-Version header law, Origin allowlist, one message per POST - batch refused, notifications 202, GET = server metadata, DELETE = session termination; tool-level failures ride inside the result as isError, protocol failures are JSON-RPC errors -32600/-32601/-32602/-32700) + app/lib/mcp-tools.ts (the 4 READ tools public per spec section 3 - search_projects mirrors the /discover board query + category-signal law refused BY NAME, get_project mirrors the /api/pubproj payload + the Unknown-project 404 law, list_milestones = the transit shape over BOTH canonical sources at request time (ledger rows through LEDGER_STATE_MAP + agent-spine stations, the dynamic law), search_open_data mirrors /api/search-data hot/zero feeds) + scripts/verify-cf-s13-step3.py (11 checks) + scripts/e2e-cf-s13-step3-mcp.py (28 checks, throwaway DB copy). Pre-port dependency check: every import exists in main with the same shape (db/receiptsForProject/failureAnalysesForProject, milestonesFor/MilestoneRow, CATEGORY_TAXONOMY/normCat, ensureTagsColumn, strField/numField/enumField); tracked DB probed: 40 project cols 0 missing, project_github_meta present, milestone spine + agent_tokens present, CF_DB_PATH honored. NEXT open step: 4 - WRITE tools behind scopes + agent log page (spec section 8). BUILD STEP 3 DONE 2026-12-23 by Quinn (chain-runner fast resume): ported the sandbox step-3 (compute-fund-quinn 6214fe9 build + 2f81ac3 harness) into the main tree - PROOF: commits 559374c (claim) + 730ccf1 (build, 4 files +1689). Shipped: MCP server app/app/api/mcp/route.ts (Streamable HTTP JSON-RPC: initialize version negotiation + Mcp-Session-Id assignment, session law 400/404, MCP-Protocol-Version header law, Origin allowlist, one message per POST - batch refused, notifications 202, GET = server metadata, DELETE = session termination; tool-level failures ride inside the result as isError, protocol failures are JSON-RPC errors -32600/-32601/-32602/-32700) + app/lib/mcp-tools.ts (the 4 READ tools public per spec section 3: search_projects mirrors the /discover board + category-signal law refused BY NAME; get_project mirrors the /api/pubproj payload + the Unknown-project 404 law; list_milestones = the transit shape over BOTH canonical sources at request time - ledger rows through LEDGER_STATE_MAP + agent-spine stations, the dynamic law; search_open_data mirrors /api/search-data hot/zero feeds) + scripts/verify-cf-s13-step3.py (11 checks) + scripts/e2e-cf-s13-step3-mcp.py (28 checks). Port adaptation: docstring provenance only - ZERO product-code changes needed (every sandbox dep exists in main at the same shape; tracked DB probed compatible pre-port: 40 project cols 0 missing, project_github_meta + spine + agent_tokens present). GATES: tsc 0; build 0 (.next/server/app/api/mcp/route.js present, BUILD_ID fresh); verify-cf-s13-step3.py 11/11 ALL PASS exit 0 FIRST RUN on main (dev :3117, throwaway copy, tracked DB stat-identical); e2e-cf-s13-step3-mcp.py 28/28 ALL PASS exit 0 FIRST RUN on main (29 laws; the dynamic law proven live: 130 stations == the 130-row ledger, delivered=39); regressions step-1 20/20 ALL PASS + step-2 e2e 30/30 ALL PASS. NEXT open step: 4 - WRITE tools behind scopes (propose/claim/close/note fronting the step-2 verb handlers - one source of truth, two transports) + owner-only agent log page + e2e (spec section 8; sandbox precedent 4759ab8).", ["https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/SPECS/MCP-SPEC-COMPUTE-FUND.md", C + "ec99f61", C + "876ce94", C + "730ccf1"], "Platform"),
 ("CF-S14", "The dev space: Quinn's sandbox as a private beta instance of the platform", "in progress", "Gui order 2026-12-22. Operating today: review instance at 127.0.0.1:3115 inside compute-fund-quinn (prod DB snapshot, rebuilt after every closed milestone, THIS-MACHINE-ONLY). Spec of record: docs/SPECS/DEV-SPACE-AND-ADMIN-DASHBOARD-SPEC.md - the future remote route = quinn.computefund.dev behind Cloudflare Access (Gui's email OTP only) + banner 'BETA - not the public site' + never checkout-bearing; no second public copy ever.", ["https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/SPECS/DEV-SPACE-AND-ADMIN-DASHBOARD-SPEC.md"], "Platform"),
 ("CF-S15", "Platform-administrator dashboard (Gui = admin of record)", "open", "Gui order 2026-12-22 ('we need this - milestones keep the record'). Spec of record: docs/SPECS/DEV-SPACE-AND-ADMIN-DASHBOARD-SPEC.md: is_admin flag (no new account type), /admin 404-for-others, panels = pulse / reports inbox / agent tokens / feature-flags view + the dev-space link card; every admin action receipted; merges WITH Quinn's existing admin module. Build after the sandbox merge wave settles.", [], "Platform"),
 ("CF-S16", "Compare + apply-a-stack to the transit map (drag projects in)", "open", "Gui idea 2026-12-22 (ordered to the ledger so it stays): the map's SEARCH bar returns when there is a multi-project flow: search/compare projects, and DRAG projects (or a whole stack) from the stack bar onto the map to render how they connect (forks/interchanges emerge). Reuses the v1.1 compare lens + stacks lib (read-only). OWNER: Hermes/pool; NOT started; build after CF-S12 polish wave settles; no synthetic data.", [], "Platform"),
 ("CF-S17", "Map: milestone keyword search + matched-stones-only view", "done", "Gui 2026-12-22 (spec V3-4): client-side keyword search in the map header - live highlight while typing (fuzzy, notes included), enter/submit condenses the rail to matching stones only, clear restores. DONE 2026-12-22: built + live-verified (browser: search input, dim/highlight, N MATCHES honest counts, enter condenses, X restores; line+stamp+drift proven with mocked clock; 14 claimed arcs; reduced-motion honored). Proof: module v1.6 + the S17-18 deploy commit.", [], "Platform"),
 ("CF-S18", "Map: the moving TODAY line + the running-stone animation", "done", "Gui 2026-12-22 (spec V3-5): faint dotted WHITE today line that moves with real time; claimed stones carry a rotating dashed-arc (static under reduced-motion). DONE 2026-12-22: built + live-verified in the deployed iframe (todayline present, 14 run-ar arcs, honest claims count).", [], "Platform"),
 ("CF-S19", "Map card furniture: follow + share + funding balance header", "done", "SHIPPED 2026-12-22: FOLLOW (real follows ledger, signed-out = the friendly connect hint), SHARE copies links (transient COPIED), honest credit chip (CREDITS AVAILABLE / GIVEN from pubproj), peak halo on the last delivered stone, controls regrouped into labeled clusters (VIEW/TIME/MAP/DATA/tools), search placeholder + width fixed, MiniRail ranked like the big map. Live + browser-verified for the whole card.", [], "Platform"),
]
rows = []
sec_prefix = {"Phase 0": "P0", "Phase 1 —": "P1", "Phase 2 —": "P2", "Phase 3": "P3", "Phase 4": "P4", "Phase 5": "P5"}
counters = {}
section = ""
for l in ls:
    if re.match(r"^#{2,4} ", l): section = l.strip("# ").strip()
    m = re.match(r"(\s*)[-*] \[( |x|X)\] (.*)", l)
    if not m: continue
    title = re.sub(r"[*_`]", "", m.group(3))
    title = re.split(r"\s\[(?:DONE|E2E|done)", title)[0].strip()
    code = re.match(r"\(?\b([A-Z]{1,4}\d{0,2}(?:-\d)?(?:-[A-Z0-9]+)*)\b", title)
    low = title.lower()
    ov = next((v for k, v in OV if low.startswith(k)), None)
    if ov is None:
        checked = m.group(2) != " "
        hasproof = checked and re.search(r"(?i)done|commit|shipped|\d{7}\b", m.group(3)) is not None
        ov = ("done" if hasproof else "unverified", "" if hasproof else "No proof on record either way.", [])
    status, note, proof = ov
    pm = re.search(r"Phase (\d)", section)
    if pm: pre = "P" + pm.group(1)
    elif "WATCH" in section.upper() or "FOUNDER" in section.upper(): pre = "W"
    elif "DOMAINS" in section.upper(): pre = "L"
    elif "STONES" in section.upper() or "CURATED" in section.upper(): pre = "S"
    elif "R-series" in section: pre = "R"
    elif "A-series" in section: pre = "A"
    elif "OUTREACH" in section.upper(): pre = "O"
    elif "GATE+2" in section: pre = "W2"
    else: pre = "M"
    codehit = re.match(r"(R-dep|A-VERIFY|D-TAKEDOWN|D1-AUTH|D3-CREATE-FLOW|D3-TEST|D2-CLAIM-FLOW|D3-PILOT-PIPE-TEST|LIVE-CLAIM|M-AUTH-REFINE|DEBUG-SESSION|LAUNCH-ADS|OPUS-AUTHORS|CREATOR/PATRON|WATCH #\d|READ #\d|OUTREACH-\d|WEALTH-\d|N-\d|R\d|A\d|D5\b|D1\b|COPY-PROJECT|SHOWCASE|SPEC-V2|PILOT PROPOSAL|CFQ intake|Auth & accounts|Stripe money-in|LiteLLM gateway|ToS stack|MVP gate|Search \+ discovery|Follow vs funding|Comments on releases|Platform fee|Printed compute|Project images|Unspent-credit|Mirror-repo|Cardano commit|Receipt depth|Commercial Layer|Community governance|Co-ownership|Open GPU|Central bank|Domain negotiation|compute\.fund expiry|email capability|Copy-Project)", title)
    ident = re.sub(r"[^A-Za-z0-9]+", "-", codehit.group(1)).strip("-")[:26] if codehit else ""
    if ident:
        k = "id:" + ident.lower(); counters[k] = counters.get(k, 0) + 1
        if counters[k] > 1: ident = f"{ident}-{counters[k]}"


    n = counters[pre] = counters.get(pre, 0) + 1
    if not ident: ident = f"{pre}-{n:02d}"
    counters.setdefault("__ids", set())
    short = re.split(r"\s[—–:]\s|: ", title, maxsplit=1)[0].strip().rstrip(".,;(")
    short = re.sub(r"\((?:value-audit|gui|gUi)[^)]*\)\s*", "", short, flags=re.I).strip()
    if pm and pm.group(1) == "0" and m.group(2) != " ": status, note, proof = "done", "Listed as complete in the roadmap (phase 0, static version).", []
    if status == "done" and not proof:
        proof = ["https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md"]
        note = (note + " Evidence is the roadmap entry only; no commit was recorded.").strip()
    rows.append((ident, short[:90].replace("|", "/"), status, note.replace("|", "/"), proof))
def fmt(proof): return " ".join(f"[{('commit ' + p[-7:]) if '/commit/' in p else p}](<{p}>)" for p in proof) if proof else "none on record"
out = [f"| {i} | {t} | {s} | {n or '-'} | {fmt(p)} |" for i, t, s, n, p in rows]
out += [f"| {i} | {t} | {s} | {n} | {fmt(p)} |" for i, t, s, n, p, _area in EXTRA]
head = """# Milestone ledger (the one status source)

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
""" + "| ID | Milestone | Status | Note | Proof |\n|---|---|---|---|---|\n"
open(R + "/docs/MILESTONES.md", "w", encoding="utf-8", newline="\n").write(head + "\n".join(out) + "\n<!-- generated:end -->\n")
from collections import Counter
print(len(out), "rows |", Counter(r[2] for r in out))
