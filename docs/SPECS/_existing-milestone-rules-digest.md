# Existing milestone-related rules — digest for the timeline feature (2026-12-17)

Scope: every rule already in Compute Fund docs + live code that bears on project milestones, so a timeline feature does not contradict them. Read-only research; nothing here is a new rule. Line numbers refer to the files as of 2026-12-17. v0 (compute-fund-v0) is ARCHIVED and cited only as old/possibly superseded.

Paths: `G` = docs/GAME-THEORY-MECHANISMS.md · `S2` = docs/SPEC-V2.md · `RM` = docs/ROADMAP.md · `ML` = docs/MILESTONES.md · `QS` = docs/QUESTION-STANDARD.md · `AC` = docs/ACCOUNTS-CHARTER.md · `BM` = docs/BUSINESS-MODEL.md · `PH` = docs/PHYSICALIZATION.md · `POL` = app/lib/policy.ts · code = app/lib/*.ts, app/app/*.

## 1. What a milestone IS

- "The unit of funding = an OUTCOME ... not a question" — G:42-43 (10/18 Gui decision; supersedes funding-per-question).
- "MILESTONES = the work orders. A block of instructions an agent run executes; funding attaches to it; falsifiable." — PH:7.
- "A milestone carries the work + question list inside + the budget it needs" (20,000 pooled -> claim 11,000) — G:133-135.
- Spec object model: `Milestone {id, project_id, intent, question_list[], budget_claimed, opened_at, claimed_at{approved_by[]?}, delivered_at?, chapter{...}, review_window_state}` — S2:44-49.
- Chapter fields: `milestone {id, title, budget_claimed, opened_at, closed_at}` is [AUTO] "infrastructure-written and immutable to the creator"; `work_notes` and `verdict_line` are [VOICE] (creator's, agent-drafted, human-approved) — G:569-592, S2:89-93.
- INPUT vs RECEIPT: "The platform thesis in product form: input = the projects you actually used, output = the receipt; the stack makes provenance shareable" — RM:69 (stacks; same input→output frame). "milestone timeline visual (input -> output)" — RM:56 (P2-07 trust-surface row; Gui has the visual idea, brainstorm pending).
- Input vs output at project grain: "spine = the money wires: money IN (patronage) → governed compute → receipts OUT (public ledger)" — RM:12-13. "every receipt = platform DB row ... tying funder -> builder -> output" — RM:148.
- Terminology law: "say 'funded compute / credits / tokens' precisely — donations (money) vs credits (platform-held) vs claimed tokens (in use) are three different states; the receipts name the state" — G:187-189. Credit states glossary: "DONATION LOT → POOL CREDIT → CLAIMED ALLOCATION → SPENT (metered) / ESCROWED (bounty)" — S2:15-17.
- House glossary: "rounds" is legacy; the word is milestones; vocabulary = Outcome / Chapter — G:694-697. Legacy term "tranche" was explicitly rejected in favor of the milestone claim — G:126-127.
- Trust grain: "Milestones carry OUTCOME ratings only (not trust); trust lives at project level and above" — G:266-267.
- Project-level status vocabulary in live code: `done | active | planned` for roadmap items — app/lib/data.ts:33; project page defaults to two "planned" rows when no roadmap exists — app/app/project/[slug]/page.tsx:42.

## 2. Lifecycle and states already defined

- Milestone ledger statuses (the ONLY status source for the platform's own work; agent-facing, not product-facing): `done | in progress | open | unverified | on hold` — ML:7-13, mirrored in code MILESTONE_STATUSES — app/lib/milestones.ts:15. "done" requires proof (commit, live page, file); "work without proof stays in progress" — ML:22-23.
- Loop: "creator writes the milestone -> HITS CLAIM -> only the milestone budget unlocks ... -> deliver -> receipt -> community reads -> creator builds the NEXT milestone" — G:133-137.
- "Milestone closes -> cap resets to zero until the next claim" — G:163.
- "The milestone claim [is] the ONLY way tokens leave the pool" — G:126-127; "Funds sit with the platform by default" — G:129.
- Claim = raising a spend cap, not a transfer: "the claimed budget is an authorization, not a transfer" — G:162; "allowed claim = MIN(capacity_sized, trust_sized)" — S2:63.
- Unspent credit (ABUNDANCE law): "UNDER-spend does NOT return anywhere 'by force' ... Unburned allocation simply remains WITH the creator as future compute budget" — G:139-144; "Unburned allocation re-attaches to the creator as LOTS at milestone close" — S2:77.
- CONTRADICTS field 9 of the CFQ: "Unspent credits return to the fund, never the beneficiary" — QS:22 (see §8).
- Over-spend: "no bailout. The claimed budget is the cap" — G:149.
- Parked: "a pool sitting unused enters the 90-day fork window" — G:147-148; UI term "unclaimed · tokens parked" — app/components/home-client.tsx:306; "unclaimed mirrors sit parked" — home-client.tsx:50.
- Day-90 rule (delivery-based clock): "a pool with NO DELIVERED milestone for ~90 days enters the fork window (the clock counts deliveries, not submissions ... only delivered receipts reset it). Notice at ~60 days; a publicly logged HIATUS pauses the clock" — G:176-183. Resolution of the ambiguity in G:672-677.
- Per-lot fuse (newer, 10/18 M1.3): "the IDLE-FORK 90-day window runs PER LOT, measured from that lot's LAST EVENT ... Deliver every 80 days and hold 70k forever = the 70k goes up-for-grabs all the same" — G:853-863; S2:73-78. Note: this supersedes the "deliveries reset the clock" reading at pool grain (see §8).
- Public copy already live: "day 90 the community steers parked tokens to forks and keeps projects alive" — app/app/page.tsx:646-647.
- Live discovery law (NOT the 90-day rule): forkingReady = unclaimed AND (funded>0 OR ≥10 events) AND (has receipts but none in 14 days OR zero receipts and older than 21 days) — app/lib/discover.ts:244-255, 262-272.
- Expiry: "no rule found" for milestone expiry as such; the only deadline rule is CFQ field 9 "Compute-credit cap + deadline" — QS:22 and schema `projects.deadline TEXT NOT NULL` — schema.sql:32. Rule-expiry was killed for platform rules (not milestones) — G:457-461.
- Funding-opens state: "funding opens -> the pool fills with platform-held credits" — G:116-117. Project status column in DB: `active | funded | complete | revoked` — schema.sql:34; code only ever sets active/draft (db.ts:28) — `funded`/`complete` are defined but unused.
- Failure states: "falsified milestones mint a public failure-analysis template" — RM:58 (planned, not built); "Negative results are legitimate deliverables" — QS:20; receipts carry `outcome success | failure` — schema.sql:59.

## 3. Editing and immutability rules

- [AUTO] chapter blocks "can NOT be edited by the creator; only the work-notes layer is theirs" — G:88-90; "generated by the platform and hash-bound at publish; a chapter whose meter block disagrees with the gateway logs fails verification" — G:589-591.
- "Receipts are generated by the infrastructure, not reported by humans" — G:164; constitution: "Receipts are infrastructure-generated ... creators write only the [VOICE] layer" — S2:11-12.
- "The public ledger is append-only: history is corrected with correction receipts, never erased" — AC:68-69. Receipts law: "every receipt = platform DB row, append-only, public, timestamped, hash-carrying" — RM:147-148; R1: "append-only law enforced at the DB level (no UPDATE/DELETE path in code) ... falsified by: any mutation path on a settled receipt" — RM:151-158.
- Code today: insert-only helper, no UPDATE/DELETE on receipts anywhere (MILESTONES row R1, ML:81) — db.ts:386-392; schema comment "Receipts = append-only" — schema.sql:2. No DB-level trigger exists.
- Milestone status editing (platform's own ledger): "Status is never edited on the page" — app/lib/milestones.ts:4 and milestone-cards.tsx:26; edits happen only by editing the ledger file with a commit — ML:20-26. "When you find a row that is wrong, fix the row in the same commit" — ML:24.
- Roadmap text is editable by the owner: `setProjectFields` allowed list includes `roadmap` — db.ts:358-365 (plain UPDATE, no history kept).
- "every stone/milestone/receipt row carries a SHA-256 checksum in an append-only ledger" — PH:17 (design intent; not implemented for milestones).
- Takedown toggle: "HIDES the page, never deletes receipt provenance" — RM:224-225; implemented as hidden_* columns + insert-only receipts row — db.ts:41-48.
- CFQ id "immutable once published" — QS:14.

## 4. Approval and voting rules

- Hephaestus doctrine: "Courts are a design failure ... a dispute that needs a lawsuit or a tribunal = the design has a hole" — S2:19-24. "No tribunal, no surveillance, no blocking" — S2:18. "No one ever votes on who is right" — G:226.
- "Votes are Standing-weighted — never raw account counts" — S2:14; Standing = vote power, displayed in word tiers; Trust is separate — S2:96-108, G:296-307.
- Open valve (trust ≥ ~70%): "submit milestone -> hit claim -> draw from the donated pool. Post-hoc receipts" — no approval step — G:386-387.
- Veto regime (low trust): "every milestone claim needs Standing-weighted patron approval FIRST ... review window (~7 days) ... Silence = approve ... any standing veto blocks that milestone" — G:390-395; S2:80-85. Voters = "patrons of THAT project (funded or verified-used only)" — G:408-409.
- Cooldown ladder "veto 1 -> 7 days; veto 2 -> 14; veto 3+ -> 30 (capped). The ladder resets ONLY on a DELIVERED outcome" — G:415-419.
- "only DELIVERED milestones widen the valve and recover trust; approval merely unblocks the current claim" — G:682-684.
- Phase gate: veto regime ships in Phase 4; Phase 1-2 have no votes — S2:129-132.
- Idle-fork vote: "the community's one vote: WHERE PARKED MONEY GOES (Standing-weighted platform-wide)" — G:239-241; "resource allocation, not a verdict" — S2:119-121.
- Funding-as-vote (market): "Patrons fund whichever line outputs what they want" — G:233-234; "the vote is the community's organ; the wallet is the market's" — G:667.
- Curated-list votes (live): "1 vote/account/item, upsert, signed-in"; "votes reorder+demote within lists, never auto-add unlisted projects"; "votes = community endorsement, not likes" — RM:64; code app/lib/curated.ts:62-72.
- Flags (Hephaestus): "one flag staked per project per user; each flag raises that project's compute price; economic kill via price pressure, no ban lists" — RM:83-86 (Phase 2 addition, not built). M9 grievance button: "One button per account per feature per window" — G:469-470.
- Stones: "one stone per project per stack, per user"; weight = lifetime donated to that project — RM:71. Anti-squat on endorsements: "proposal queue requires k endorsements" — RM:65 (planned).

## 5. Fork rules

- THE SPLIT: "whoever chooses to leave FORKS: inherits the full receipts lineage and history (badge: 'forked from @original — lineage intact'), RENAMES (new name, new pool), and does NOT inherit the funds" — G:228-232; S2:115-116. Lineage = `Project.fork_of?, fork_children[]` in the spec model — S2:43.
- "NOBODY INHERITS UNEARNED TRUST. A fork inherits the receipts LINEAGE ... but NOT Trust/Standing" — G:433-437.
- "the donated pool STAYS with the main chain" — G:231.
- Fork rent (R5, pulled forward as MVP per Gui 11/6): "port forks.ts + plugin_splits from v0 (fork edge, fork_rent_pct 5-20 default 10 frozen at fork time, one-hop, capped-max inheritance on merge), fork buttons on project pages (forkable even when parent UNCLAIMED — payee = parent's current custodian, cf_system until claimed), fork-of-fork cascade = one-hop only, receipts for rent events; upstream-import law respected" — RM:179-187. Status: open, not started — ML:85.
- Fork-rent receipts: kind `rent` is in the R1 enumerated kinds — RM:152-153.
- Automatic upstream rent on funded flows (A2) — RM:212-215 (gated on Stripe agent-pay verification).
- Anti-squat / passing the torch: "Unclaimed work passes the torch: day 90 the community steers parked tokens to forks" — app/app/page.tsx:646-647; v0 wording "unclaimed → tokens parked; day 90 they follow the..." — v0 docs/SPECS/landing-mirror-claim.md:69 (old).
- Fork is a first-class public credited object: "A fork is public, credited and receipted — the original author's line stays visible in the ledger" — POL:63-65; "Inside Compute Fund, you fork — never copy" — app/app/start/project/page.tsx:118.
- Anti-monopoly: "If the original keeps delivering, both lines live: COMPETITION" — G:234-236.
- Forks never carry a cascade beyond one hop; falsified by "any cascade paying grandparent-level rent" — RM:186-187.
- Old (v0, superseded shape): `fork_rent_pct integer not null default 10` column + `plugin_splits` table — v0 supabase-schema-v2-mirror.sql:16-17, supabase-schema-v1.sql:53. None of this is in the live SQLite schema.

## 6. Claim and ownership rules

- "A claim moves REAL ownership — the logged-in GitHub identity must be the repo's GitHub owner" — app/app/api/claim/route.ts:64-66; handle "comes from the login identity (not user input)" — route.ts:66; same law in AC:65-67.
- Already-claimed projects cannot be claimed: 409 "Already claimed — this project has a real owner" — route.ts:53; "If the project is already claimed the card never appears" — AC:47-48.
- Claim is atomic on `claimed = 0` and "the 'ops' receipt ... If the receipt write fails, the ownership move is reverted (no receipt-less transfer)" — db.ts:467-476. A `claim` event is recorded — route.ts:85, discover.ts:139-140.
- "Ownership & claims are TRANSFERABLE" — AC:63; "org = created under a user, linked, TRANSFERABLE" — RM:32; "owner_id stays the human who created it; owner_org_id = the public holder when set" — schema.sql:86-88.
- Unclaimed mirrors: "research-imported projects loaded as UNCLAIMED stubs + claim flow: maintainer proof -> executor role" — RM:130-134; stubs carry claimed=0 — db.ts:37-40. "tierllama left UNCLAIMED for the pilot" — RM:134.
- "A person can be fully pseudonymous ... and still hold, claim, and fund projects" — AC:30-32.
- Who may act: verified owner only (code). Community/steward roles: "no rule found" in live code beyond the forkingReady discovery law and the "fork panel w/ steward line" planned in RM:56. Co-signers "are NOT co-owners: signing rights only" — G:887 (spec, Phase v3+).
- Takedown request affordance must exist on every unclaimed import page — RM:221-228 (not yet on project pages — ML:92).

## 7. What the live database stores today

- `projects` (schema.sql:17-36): id, cfq_id (UNIQUE), owner_id, slug, name, one_liner, question, data_inputs, method (JSON = gateway allowlist), deliverable, done_criteria, falsified_by, review_process, budget_credits REAL, deadline TEXT, assumptions, status (`active|funded|complete|revoked` declared; code sets active/draft), created_at. Drift columns added in db.ts: roadmap TEXT (db.ts:34, free text "one milestone per line" — app/app/start/project/page.tsx:211), story, repo_url, links, owner_org_id, claimed INTEGER (db.ts:40), hidden_* (db.ts:45-48), staff_pick, category, subcategory, platforms, cfr_seed/cfr_community/cfr_receipts/cfr_at (db.ts:67-82). `roadmap_source TEXT` added by lib/milestones.ts:11 — a path to a markdown ledger file relative to repo root (only the Compute Fund project itself uses it; 99 cards — ML:130).
- `donations` (schema.sql:38-47): user_id, project_id, amount_cents, tier (25|100|500), demo (1 demo / 0 live / 2 void — sumFundedCents excludes demo=2, db.ts:381), stripe_ref, created_at. No lot id, no per-milestone earmark.
- `receipts` (schema.sql:49-62): project_id, cfq_id, ts, model, kind (`classify|generation|bench|ops` — schema.sql:55), tokens_in/out, cost_usd, outcome (success|failure), output_hash, api_key_id. NO milestone_id. R1's kinds (ops/payment/milestone/artifact/commit/review/rent) are NOT yet in the schema — ML:81.
- `virtual_keys` (schema.sql:64-74): cap_credits, spent_credits, model_allowlist, revoked — the live claim-valve equivalent (cap = funded dollars at issue, no rollover — ML:46).
- `events` (schema.sql:97-103): kind CHECK IN ('view','fund','follow','claim'), project_id, user_id, at. No milestone kind.
- `follows` (schema.sql:108-113): (user_id, project_id, at); unfollow deletes the row.
- `orgs` (schema.sql:76-84). `stacks`, `stack_items`, `stack_stones`, `stack_events`, `stack_matches`, `stack_notes` (stacks.ts:13-25, 229-234). `curated_lists`, `curated_list_items`, `curated_votes` (curated.ts:7-15). `reports`, `policy_acks`, `privacy_acks`, `search_queries` (db.ts:85-96, discover.ts:91). `project_github_meta` (RM:351).
- Does NOT exist yet: a milestones table; any milestone id / status / budget_claimed / dates in the DB; a lots table; a forks table or `forked_from`/`fork_rent_pct` column; a flags table; a votes table for milestones (only curated_votes); a veto/review-window record; a lots/hiatus record; `rent`/`milestone` receipt kinds; any edit-history for roadmap text. SPEC-V2 §1 (Lot, Milestone, Vote, Rule, Bounty objects) is entirely unimplemented.

## 8. Disagreements (docs vs docs, docs vs code)

1. Unspent credits: QS:22 "return to the fund, never the beneficiary" vs G:139-144 "remains WITH the creator as future compute budget" (10/18, later and Gui-approved). RM:318 still lists "Unspent-credit return flows" as Phase 3. Timeline must not show a return-to-fund state without Gui deciding.
2. Idle clock grain: G:176-179 says pool-level, deliveries reset it; G:853-863 / S2:75-78 say per-lot, deliveries never reset a lot's fuse. Live code uses neither (14d-no-receipts / 21d-zero-receipts, discover.ts:249-253) while public copy says "day 90" (page.tsx:646).
3. "90-day" vs forkingReady's 14/21-day window: a project can appear under "Ready for forking" long before the fork window the copy describes.
4. Receipt kinds: schema.sql:55 (`classify|generation|bench|ops`) vs RM:152-153 (`ops/payment/milestone/artifact/commit/review/rent`) and SPEC-V2 chain_stamp. Milestone receipts have no kind today.
5. Status vocabularies: ML:9-13 (`done/in progress/open/unverified/on hold`, file-based) vs data.ts:33 (`done/active/planned`, demo data) vs schema.sql:34 (`active|funded|complete|revoked`) vs SPEC-V2 `review_window_state: none|open|vetoed` (S2:49). No single product status set exists.
6. Milestone edit: roadmap is freely UPDATE-able by the owner (db.ts:359) with no correction receipt, while AC:68 says ledger history is corrected by correction receipts and PH:17 says every milestone row is checksummed in an append-only ledger.
7. Approval gate: G:386-412 / S2:80-87 define the 7-day veto window and cooldowns; S2:132 phases them to Phase 4; live code has no approval concept. A timeline that implies approval would be ahead of spec.
8. ROADMAP status reliability: RM:29-33 marks items `[x]` DONE; ML:3-5 says ROADMAP "never records status, and its checkboxes are not kept current" and is authoritative. Use ML for status, not RM.
9. Fork rent payee "cf_system until claimed" (RM:183) has no live-table home; the archived v0 schema is the only prior implementation.
10. `projects.status = funded/complete/revoked` is declared (schema.sql:34) but never written; code uses `draft` (db.ts:28) which the schema comment does not list.
