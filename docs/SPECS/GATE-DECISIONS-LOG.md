# GATE DECISIONS LOG (the gates Gui unlocked, 12/28, one-at-a-time law)
Format: gate -> context -> decision -> recommendation-ratio. Each decision recorded:
spec note + ledger row + this log. Source: the one-at-a-time unlock session.

## Gate 1/5 - the metering basis (GATEWAY-BROKER)
Context: platform meters model compute per request; needs one accounting rate.
Decided: MIRROR PROVIDER PUBLISHED RATES. Gui's rationale: provider price
competition, creator freedom to spend credits on premium models, transparency
(the receipts must match what providers themselves charge). Recorded in
GATEWAY-BROKER.md 3.1 + CF-S26 note. Rates carry a capture date; re-sync quarterly.

## Gate 2/5 - the crypto rails (CF-S26 converter)
Context: instant crypto->credits conversion without holding coins; the processor
decides chains day one, fees, compliance burden.
Decided: NOWPAYMENTS hosted first (350+ coins incl ADA/BTC/ETH day one, ~1% /
1.5% w/ conversion, custody-or-wallet mode, no keys on our machines). Stripe stays
the CARD lane (stablecoins only, 1.5% - complement, not the crypto lane). Coinbase
Business = USDC-centric alternative; BitPay pricier at our volume; BTCPay self-host
= later cost-optimizer. CF-S26 = buildable.

## Gate 3/5 - donated compute trust (CF-S25 epic) - OPEN pending CF-S72
Gui's position recorded (leaning open-to-all-registered):
- Gate = a registered, vetted account (email + GitHub-style identity) - NOT invitation-only;
  invites = organic-growth tool, never a lock.
- Reward = platform credits, voting weights, perks - NOT cash (no legal-tender
  positioning; same ledger spine as cash receipts, honestly labeled - CF-S74).
- Model gate: approved-models list only (official, starred: qwen4-family floor, kimi-k3,
  glm-5, deepseek, devstral, llama-3.3, qwen3-vl...). Hardware gate: capability benchmark
  at claim time via serve-time token metering; coordinator floor rec ~10-15 honest
  tok/s steady on an approved model (Gui floated 50; CF-S72 research finalizes).
- Privacy thesis (VERIFIED CORRECT): model nodes process, they do not store -
  sessions/memories live on the agent side; node-visible data is public by law
  (milestone text + pushed code). Caveats handled by law: no secrets in milestones
  (deny-laws + verified pre-claim); model-quality fraud caught by benchmark
  fingerprinting at claim + double-run receipt verification.
- Malicious-behavior taxonomy: receipt forgery, milestone-content tampering,
  model-quality fraud, claim squatting, credit farming, exfil attempts -> flag ->
  review -> ban-with-appeal; reputation (weights/perks) is the economic lock -
  long history is worth more than any single theft.
- Perks: CF-S73 researches Kickstarter/Patreon/Ko-fi/IndieGoGo mechanics -> spec.
FINAL DECISION WAITING ON: CF-S72 trust spec landing (next wave).

## Rows queued this session (nothing silently forgotten)
CF-S69 unslop polish / CF-S70 integration hardening / CF-S71 security hardening
(+regen reconciliation = load-bearing) / CF-S72 trust spec / CF-S73 perks research /
CF-S74 reward accounting.

## DEPLOY (Gui go-ahead 12/28)
Wave build live: build exit 0, prod 200, CF cache purged. The entire wave's
platform work is public.

## Gate 4/5 - growth posture (12/28)
Decided: ORGANIC-FIRST, no paid acquisition. Every funded project completion is a
shareable public artifact - the receipt page as its own press release. The SEO/AEO
audit rides NOW (AI assistants cite sources; receipts are citation gold). Paid ads
only if a specific pilot creator's campaign justifies them.
Queued as: CF-S75 RECEIPT-SHARE ARTEFACTS (og/canonical/share cards + press-release framing of closed milestones for the creators' pages) + the SEO audit row CF-S20 already rides in the active wave.

## Gate 5/5 - the raise (12/28)
Decided: SMALL ANGEL ROUND FIRST (friends/founder-class, private, our terms) -
crowdfunding rails built FIRST so funding-ourselves-in-public stays real; approach
no one until the platform's first real revenue (valuation story compounds with
every receipt). CF-S40 remains deliberately last.

## THE REVISIT MECHANISM (Gui 12/28 - the gates worked; institutionalize them)
Gui's ruling: the five-gate review format WORKS (forced decisions, forgotten
nothing) - so real-life outcomes become EVENT GATES that reopen the same questions:
- 1,000 registered users -> revisit + paid-ads posture (gate 4)
- 10,000 users -> platform strategy review (org growth, invites)
- first $1,000 revenue -> pricing/fee revisit (gate 1 quarterly sync pairs here)
- first $10,000 revenue -> PAID CAMPAIGNS unlock + raise posture revisit (gate 5)
- quarterly cadence: rates re-sync + gates-light review (one session)
Implemented as CF-S76 EVENT-GATE MILESTONES: platform metrics spine counts users +
revenue; when a threshold fires, the gated row uncloaks + the coordinator gets the
one-at-a-time decision session (the same law that runs these gates).
