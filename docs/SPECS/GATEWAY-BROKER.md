# CF SPEC: GATEWAY BROKER — v1 (the metered compute engine at the heart of the platform)
Status: BLUEPRINT v1 (Gui order 12/27). Companion: BRAINSTORM-HARNESS-RECORD-LAYER.md
(raw-key trap), MILESTONE-STANDARD-V1.md, MILESTONE-GATE-RING.md.

## 1. What it is, in one sentence
Compute Fund brokers model compute: creators receive scoped keys that work only
through our gateway, budgets are enforced per bucket at request time, models are
metered per request, and funding releases only on self-verified receipts — so
every token the community funds is traceable from claim to proof.

## 2. Why a gateway (the raw-key trap, restated)
A provider key in a creator's local .env works for ANYTHING. There is no software
that controls a local key. So CF issues its own scoped keys:
- key -> gateway -> chosen provider. The provider never sees the creator.
- The gateway enforces budget buckets, model allowlists, and metering at the
  request boundary — the only place real enforcement is possible.
- Funding NEVER releases on usage: it releases on self-verified receipts tied to
  claimed milestones. Usage without proof earns nothing — the economics police
  it, transparently on the dashboard.

## 3. THE TWO-BUCKET BUDGET (Gui insight: fund the journey, not just the result)
Every funded milestone carries a budget split chosen by the creator at claim
time, with defaults driven by cost data:
- PLANNING BUCKET (default 25%, flexible): chats, drafts, dead ends, research,
  back-and-forth with any model in the gateway. This is the margin — a creator
  cannot write a real milestone without thinking out loud. Loose rules, metered,
  receipt-tagged as planning (does not earn proof, but IS funded).
- EXECUTION BUCKET (default 75%, strict): gated to the claimed milestone surface.
  Metered per request, capped hard; overruns pause the key at cap (no silent
  burn), with a one-click top-up by the creator (own credits) or the funder.
- The SPLIT IS THE CREATOR'S: they may spend 40/60 on planning if planning needs
  the big brain. The system suggests splits from cost data (estimations from
  provider pricing + our own receipts corpus over time), never forces.
- Pushback answered: the strict bucket is strict because community money rides
  it; the loose bucket is loose because thinking is where quality is born. The
  community sees both buckets on the receipt — so waste is honest, not hidden.
  Planning that produced nothing visible is still FINE — every real project
  has a graveyard; receipts just make the graveyard countable.

## 3.1 DECIDED (Gui 12/28): pricing basis = MIRROR PROVIDER PUBLISHED RATES
Gui's ruling: transparent accounting, provider price competition, creator freedom
(premium models spend credits their budget allows). No aggregator in the loop.
Rate stamp: each metered request records the provider's published rate + capture
date; quarterly review re-syncs rates. CF-S60/66 implement accordingly.

## 4. Model policy per bucket
- Planning: any model the budget covers (creator choice; premium models allowed).
- Execution: gateway allowlist per claim tier; premium models allowed for
  creators whose receipts history earns trust (trust score grows with verified
  work) — premium access is EARNED with proven receipts, not bought outright.
- CF is a broker, not a lab: we aggregate providers (one invoice, many models),
  pass through their pricing with a transparent platform fee per request.

## 5. Metering + receipts (the data flywheel)
- Every gateway request: model, tokens in/out, cost, bucket, milestone id,
  creator key id -> metering ledger (append-only, hashed on close like receipts).
- Cost-per-task corpus: real data accumulates per model, per milestone type ->
  drives future budget SUGGESTIONS (the estimate engine Gui asked for).
- Payout law: release on receipt-close tied to the claimed milestone, never on
  metered usage. Usage is cost; receipts are value; funding follows value.

## 6. Build order (rows queued: CF-S64..S68)
- CF-S64: gateway core (scoped keys, provider adapters OpenAI/Anthropic/ollama,
  request routing + metering ledger)
- CF-S65: budget buckets (planning/execution split at claim, caps, pause+top-up)
- CF-S66: cost-estimation engine (pricing tables + receipts corpus -> suggested
  splits + expected cost per milestone type)
- CF-S67: trust-score tiers (premium model access earned by verified receipts)
- CF-S68: creator dashboard page (buckets, metering, burn vs proof, top-ups)
Sequenced AFTER the money lane decision (CF-S26) since it needs the funding
mechanism; design is final, build rides on a quiet machine.

## 7. The feel (Gui's test: "smooth to work with")
The creator experience: claim a milestone -> system suggests a budget split and
estimated cost -> accept/edit -> gateway key drops into their harness .env ->
work happens with the margin they set -> close -> receipt -> payout. One loop,
no forms police, no surprise pauses (caps pause only with a visible notice and
a one-click top-up). The strictness lives in the default numbers, not in the
doors: every door is open to the creator, with the community watching the receipt.

## 8. DECIDED (Gui 12/28): crypto rails = NOWPayments first
Hosted, 350+ coins (ADA/BTC/ETH day one), 1% / 1.5% w/ conversion, no keys on
our machines. Stripe stays the CARD lane (stablecoins later as complement).
Gate 2/5 closed; converter row CF-S26 is buildable.
