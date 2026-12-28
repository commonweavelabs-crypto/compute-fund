# OUTREACH RESEARCH DOSSIER — the reverse-engineered funnel mechanics of our competitor + outreach set (CF-S52)

2026-12-28 (the outreach wave, ordered by Gui 12/27 — the do-not-forget rule this row
exists for). Author: Hermes agent lane. Companion docs of record:
docs/SPECS/CREATOR-OUTREACH-PLAYBOOK.md (the demographic) and
docs/ops/OUTREACH-CREATORS-EMAILS.md (the send assets). This dossier is the
MECHANISM layer: it reverse-engineers how the funnel actually moves money and
attention on our three funding-platform competitors (Patreon / Ko-fi / Buy Me a
Coffee) and three real creator funnels from our case-study outreach lane, then
derives our angles and a ranked ship list.

Honesty labels (the CF-S37 convention): [VERIFIED] = read directly from an
official page this session or from a committed repo artifact with its capture;
[UNVERIFIED] = observed/secondary reading — handle accordingly.

## 1. METHOD (what "reverse-engineer the funnel" means here)

A funnel is reverse-engineered into four moves, every one readable from public
surfaces: (1) the FRONT DOOR — where discovery happens and what the surface
promises; (2) the RAIL — the payment path a click lands on and its true cost;
(3) the KEEP — the mechanics that turn a one-time payment into a returning
subscriber (what the platform bundles to prevent the tip-and-run); and (4) the
REVEAL — what the platform and creator show afterwards (records, walls, roles,
rewards) and what stays hidden. Fee numbers below were re-fetched 2026-12-28 —
they are point-in-time facts, never assumptions.

## 2. THE PLATFORM FUNNEL MECHANISM TABLES (the three incumbents)

### 2.1 Patreon — the content-access machine

Fee facts [VERIFIED, fetched 2026-12-28: patreon.com/PatreonforCreators price-change post +
support.patreon.com "Creator fees overview"]:
- Platform fee NEW creators (pages created after Aug 4, 2025): a single
  standard plan at 10% (the old Pro 8% and Premium 12% tiers were
  consolidated). Processing (Stripe/PayPal) separate.
- Front door: the creator's PLEDGE PAGE IS the product — tier ladders gated on
  exclusive content, sold as "join the community".
- Rail: monthly subscriptions; creators reprice on the platform's schedule.
- Keep mechanics [VERIFIED features; interpretation ours]: early access +
  member-only posts (the fear of missing out IS the retention), tier badges,
  Discord integration. Nothing about the membership promises a record of what
  the money did — the promise is ACCESS, not WORK.
- Reveal: a supporter sees their subscription history, not the receipts of
  what they funded. [VERIFIED absence: no receipt product on the pitch pages]

What moves numbers (the mechanism): CONTENT FREQUENCY — the funnel is a
content treadmill; if the creator misses weeks, the machine loses pressure.
Patreon's fee move proves the point: it prices retention, not conversion.

### 2.2 Ko-fi — the zero-margin tip rail (+ the paid upgrade)

Fee facts [VERIFIED, ko-fi.com/pricing fetched live 2026-12-28]:
- Ko-fi free: 0% service fee on ONE-TIME TIPS ("keep every tip you receive");
  5% service fee on memberships, shop sales and commissions; Standard
  (default for new creators) puts 5% on ALL payment types; Gold ($12/month)
  removes the 5% service fee on everything; processor fees separate on every
  surface ("no buyer fees, payout fees, marketing fees or any other
  surprises").
- Front door: "get paid how you want, on your own terms" — the page itself
  markets on fees ("0-5% fees" vs "other services with 10-50%"). The fee is
  the headline; the funnel converts on friction, not content.
- Rail: one-time tips with a fixed "coffee" amount; supporters can pay once
  and never return.
- Keep mechanics [VERIFIED features]: memberships (5%), shop/commissions
  (5%), supporter walls, discount codes, Gold tools. The upsell IS the
  mechanism: free tips convert creators, then monetization features pull them
  onto the 5% rails or the $12 Gold plan.
- Reveal: supporter walls are RECOGNITION, not record — a thank-you, not a
  receipt of work funded.

What moves numbers: FRICTION — every additional click loses tips; Ko-fi
competes by making the click cheapest (its own words: "Get paid directly").

### 2.3 Buy Me a Coffee — the flat 5% everything-store

Fee facts [VERIFIED, help.buymeacoffee.com FAQ fetched 2026-12-28]:
- No monthly fee, all features free; a 5% transaction fee — "creators keep
  95% of the money"; instant payouts; processor separate.
- Front door: "publish free and exclusive content ... make it members-only to
  drive more memberships" — content-gating again, but packaged as a simple
  storefront.
- Rail: one-time coffees + fixed memberships + storefront (shop) — one
  account, three rails, one flat fee.
- Keep mechanics [VERIFIED features]: supporter walls, email lists to fans
  (BMC sells direct mailing), audio posts, members-only content.
- Reveal: the wall + email list are belonging mechanics; no record layer.

What moves numbers: SIMPLICITY + the mailing list's directness — the platform
positions the creator's own channel (email) as the retention engine, which is
why the 5% is a fixed one-time cut rather than a tier system.

### 2.4 The meta-playbook (what all three actually run)

| Mechanism | Patreon | Ko-fi | BMC |
|---|---|---|---|
| One-time support | shop/purchases | 0% tips (free tier) | 5% |
| Recurring | 10% (new creators, standard plan) | 5% (or 0% on Gold $12/mo) | 5% |
| Front door promise | exclusive content access | friction (fees) | simple storefront + email fans |
| Keep mechanics | tiers + early access + Discord | wall + memberships + shop | wall + mailing list + members-only |
| Record of what money did | none | none | none |
| Creator pays before earning? | no | Gold yes ($12/mo) | no |

[VERIFIED rows where the platforms' own pages state them; the "record = none"
row is the verified absence + our reading — the door nobody runs.]

## 3. THE CREATOR FUNNELS (three real cases from the outreach lane)

Each case = the observed rail + the break, as recorded by this repo's own
research artifacts and re-read this session.

1. THE ARCHETYPE — the RE5-DLSS5 mod-showcase short (YouTube kubLbppwEaE;
   recorded in the link archive, case-study
   yt-kublbppweae-re5-dlss5, and the CF-S37 email assets header) [VERIFIED
   record]: ~44K views on a big short; funding rail = a personal PayPal tip
   jar; the membership/join door absent. Funnel mechanics: YouTube
   recommendation surface does discovery; the rail captures maybe-never
   (one-way tip); the audience of 44K has no recurring offer, no goal, no
   record — the KEEP move is missing entirely. This is the single largest
   structural break in our lane: big attention, no machine.
2. THE DEV-EDUCATION CHANNEL — Code With Stein (agent-cost video, captured in
   the CF-S27 YouTube pass, 237 views, 2026-12-21) [VERIFIED capture]:
   discovery = tutorial/education content; the observed funnel sells COURSES
   (the classic dev-ed ladder: free video -> paid course). The rail that
   exists is course sales, not community funding — viewers who want to back
   the WORK rather than buy a product have no door. Break: the
   audience-loves-it-but-has-nothing-to-click gap.
3. THE COMPUTE-COST CHANNEL — BearMarketMiner (the $10K/3-months GPU-rental
   test video, transcript captured in the CF-S27 lane: $10,000/3 months,
   $4,000 5090 build, $5/day rentals; Salad named ~20 times) [VERIFIED
   transcript]: discovery = cost-transparency content (a live category per
   the CF-S27 read); the rail is PLATFORM REFERRAL (compute-monetize machines
   via Salad) rather than creator support. The funnel monetizes the CREATOR'S
   hardware, not the WORK — the audience cannot fund the next build, only
   sign up to earn alongside. Break: demand and supply both exist; no venue
   attaches one to milestones.

Pattern across all three (labeled read): every funnel is strong at the FRONT
DOOR (attention) and weak at the KEEP (no recurring offer, no record) — while
the three platform incumbents are structurally strong at the KEEP for CONTENT
(access/tiers/walls) and structurally empty on the RECORD. The unbuilt door is
the same one from two directions.

## 4. OUR ANGLES (the mechanics we serve that nobody runs)

1. ATTACH SUPPORT TO WORK, not to content access: milestones are the funnel's
   KEEP move — a backer funds the next stone and gets the record of it
   closing. The incumbents cannot copy this without adding a record layer they
   do not sell. [our shipped law: receipts on closed milestones]
2. DO NOT out-tip Ko-fi's 0% rail: never race fees; the pitch is that the tip
   becomes evidence ("your $5 closed M-42") — a different product, not a
   cheaper one.
3. THE ROADMAP IS THE PITCH PAGE: for the 44K-view-no-door archetype, joining
   Compute Fund means the roadmap they would write anyway becomes the funding
   surface — zero new copy required (this is email draft 1's exact line).
4. COMPUTE-COST TRANSPARENCY is a wedge audience, not a demographic: the
   BearMarketMiner lane proves viewers already accept cost-transparency
   content; the same honesty language is our receipts law (CF-S24 stamps on
   cards). [our angle, mechanism mapped]
5. THE DEV-ED LADDER: where the incumbent rail is a paid course, we offer the
   free parallel — the project page + milestone engine as the community-funding
   front door the course funnel lacks.
6. THE GOAL MECHANIC we run differently: goals are not thermometers, they are
   BUDGETS with receipts (the CFQ budget lanes + CF-S65 buckets) — funding
   releases on receipts, never on promises.

## 5. RANKED "SHIP THIS WEEK" LIST (highest-mechanism-ROI first)

1. RENDER the 10-creator batch against email drafts 1–3 (assets DONE, the
   L-03 relay rail now LIVE via CF-S09 scripts/report-relay.py — mode=ro
   dry-run by default, --send after Gui's one-flag look): the send is the
   only move that converts research into data. Blocks on nothing else.
2. SHIP the archetype one-pager for creators: a single project page showing
   roadmap -> milestone -> receipts for a real project (dogfood compute-fund's
   own ledger) — the pitch page email draft 2 links to.
3. CUT the 60-second receipts-showcase video (CF009/CF010 companion assets):
   front-door content that demonstrates the KEEP move we own.
4. WRITE the compute-cost angle as its own asset (email draft 3 already
   carries it) for the BearMarketMiner-shaped channels: "show what the run
   cost, get funded for the next one".
5. THE 10-CREATOR ACCEPTANCE TEST runs against #1 before ANY further scaling
   (the CF-S45 audit law — measured, never picked).

## 6. HONEST LIMITS

- Fee numbers are point-in-time (fetched 2026-12-28); re-check before quoting
  in outreach copy. Patreon's fetched fee change post is dated 2025 (the
  consolidation); the help-center overview pages are the canonical surface.
- The three creator cases are recorded repo artifacts + this session's
  re-reads of those artifacts, not fresh channel crawls; the CF-S27 scored
  target list is the lane that refreshes them.
- "What moves numbers" is a labeled mechanism read from public surfaces, not
  an internal-metrics leak — nothing invented.
- The 2-3 creator funnels are the case-study lane we vetted, not a census.
