# Compute Fund — Business Model Decision Doc (v1, 2026-10-07)

*Research-backed (sources in commit history) — education for a first-time founder, not legal advice.
Lawyer + nonprofit-savvy CPA review required before soliciting real money.*

## 1. The tour (how open-source platforms actually pay bills)

| Model | Example | Who pays | Outcome | Lesson for CF |
|---|---|---|---|---|
| Donation/foundation | Wikipedia, Blender Fdn | patrons/grants | thrived (tiny budgets, lean teams) | possible as mission, poor as salary plan |
| Sponsorship | Heartbeat.dev; Tidelift (died) | companies | mixed | Tidelift lesson: funding maintainers ≠ sellable product |
| Patreon patronage | Patreon itself | patrons, **8–12% fee** | thrived | recurring > one-off; fee is visible, charged openly |
| Kickstarter | Kickstarter | backers, **5%+fees** | thrived | prepayment-for-deliverable ≠ investment (our framing's ancestor) |
| Open-core | GitLab, Sentry | companies (convenience tiers) | thrived | crisp public line: $ buys ops/SLA, patronage buys public goods |
| Hosted OSS | Supabase, Cal.com, n8n | companies (hosting) | thrived | the classic "GitHub free, hosting paid" |
| Fiscal host | Open Collective | **~5-10% host fee, all visible** | alive | public per-transaction receipts ARE the trust product |
| VC+OSS | HashiCorp (license flip), Redis, MongoDB | — | relicensed, community fallout | cautionary: VC pressure broke the open promise |
| BSL/FSL license tiers | MariaDB, Sentry→FSL | vendors | mixed | not needed unless we have code worth protecting that way |

**Net lesson:** every survivor either (a) charges a visible fee for a service, (b) charges for hosting/convenience, or (c) runs tiny on donations. There is no example of a platform that stayed free of fees AND paid full-time people. "Fee" is not the enemy — HIDDEN fees are.

## 2. The fee question — resolved
- Kickstarter 5%+processing · Patreon 8–12% · OpenCollective ~5–10% · GoFundMe 0%+tips (the 0% is paid by tip pressure)
- **Gui's instinct is sound** with a refinement: fees on PATRONAGE feel like skimming charity and measurably reduce giving. Fees on COMPUTE-OUT are just... pricing.
- **Decision: zero platform fee on donations.** Processor passthrough only (~2.9%+30¢), visible. Optional tip-to-platform default-OFF (Open Collective pattern).
- **Decision: margin lives on compute-out.** Every credit redemption runs through platform metered compute at cost + a stated margin, **printed as one number on every receipt.** Like RHEL pricing / OpenRouter's spread. The platform's revenue line is public arithmetic, not a hidden cut.
- **Dogfood honesty rule:** Compute-Fund-donating-to-itself (LLM tokens) is a demo and bootstrap — **circular margin never counts as revenue in public accounting** until external patrons cover it. Labeled as such, always.
- Tokens-can't-pay-rent rule: token patronage proves the model; USD margin pays Vercel. Both rails exist by design.

## 3. Legal structure — decision
**NOW (pre-revenue):** nothing to file; keep clean books from day one, donation flows segregated from any margin.
**AT MONEY-IN (MVP):** single-member **LLC** owning the platform + margin. Patreon-style language: "patronage/support," not "donation" (no deductible-gift claims without status). Credits = prepaid utility/service credits, non-transferable, **zero cash redemption** (keeps Reg CF/Howey out).
**LATER (if deductible patronage is demanded):** fiscal sponsorship Model C under an established 501(c)(3) — deductibility without founding a nonprofit; clean spin-out path preserved.
**501(c)(3) direct:** deferred — mission-lock + no-margin rules fit a foundation, not a margin-funded platform. Mozilla is the exception that proves the cost.
**Co-op/PBC:** revisit at community-governance phase (Phase 5); PBC is the honest instrument if we ever raise outside capital while keeping the mission in the charter.
**Standing trip-wires (regulation triggers):** credits redeemable for cash → stored-value/MTO; cash passed through to beneficiaries → money transmitter; any expectation of return → securities; >$20k AND >200 txns to one recipient/yr → 1099-K; cross-beneficiary gift-tax edge → patron's Form 709. All walls documented in TOKEN-DISTRIBUTION.md.

## 4. Revenue stacks for the first 24 months (ranked)

**STACK 1 (recommended — "the printed margin"):**
1. MVP: donations pass through at cost (zero fee) + compute-out margin on every receipt (published %, starts ~5–8%)
2. Phase 2: recurring patronage tiers (Patreon-shaped) for the platform's own project — in USD, not only tokens
3. Phase 3: hosted/managed tier for creators (bigger compute pools, priority metering, dashboards — GitLab-line drawn publicly)
4. Phase 5: enterprise fund-tracking (per-investor funnels) if demands appear
- Pros: every dollar has public arithmetic; incentives clean (no taxing charity); scales with real usage. Cons: dies if compute consumption stays hypothetical — volume is the whole engine.

**STACK 2 (fallback — "the fiscal host"):** partner with a fiscal sponsor; host fee 5–10% on collectives; deductibility as the draw. More overhead, faster trust for nonprofits. Only if Stack 1 stalls AND nonprofit projects show up.

**STACK 3 (last resort — "the Patreon fork"):** pure donation/subscription platform, platform fee 5%. Abandons the compute-out identity; kept as the honest comparison, not the plan.

## 5. Standing education list (Gui, money as a strength)
- Read: The Heartbeat.dev "Sustain" essays; GitLab's pricing-page philosophy (public line between free/paid); Open Collective's fee transparency docs
- Do: 2h with a nonprofit-savvy CPA BEFORE first 501(c)(3)-adjacent dollar; lawyer re-verify prepaid-credit framing at nontrivial volume
- Discipline: publish fee schedule + margin % as repo docs; receipts > code as the trust product

---

## 6. THE ONE-PAGER (investor-facing — Stage 2, CF-S38 step 2, 2026-12-24)

*The revenue path on paper. Sections 1-5 above are the internal decision doc; this section is the investor-facing distillation of it. The pitch sells the PLATFORM (metrics + fee line), never donations-as-equity.*

### What this is

Compute Fund funds the scarce half of the AI economy — provenance, trust, and care — and proves it landed. Every milestone, every credit redemption, every platform service run leaves an append-only receipt. The receipts are the product; funding is the input.

### The numbers investors read (Stage 1 — live, not promised)

Five metrics, served at request time from the receipts/ledger spine (CF-S24 linkage), public + aggregates-only (D5 law), zero identity:

1. Retained creators (2+ milestones)
2. Funded projects
3. Receipts volume/month
4. Metered-runtime share
5. Patronage retention (repeat patrons)

**SURFACE NAMING:** the live Stage-1 surface IS the endpoint — `GET /api/investor-metrics` (public, CC0, no-store, served at request time; the data surface, not a rendered page). A rendered investor-facing page is a FUTURE wave — the CF-S15 platform-admin dashboard is a SEPARATE row (no pre-emption; named here so it is an honest absence, not an oversight). First honest read, dated 2026-12-24 (the endpoint is the live source — this snapshot is never frozen): retained creators 1/18; funded projects 12/1873; receipts 19; metered-runtime share 5/13; patronage retention 0/13 (first donations 2026-10).

### Usage → revenue (the decided model — sections 2 + 4 above)

- Donations pass through at cost: ZERO platform fee. Processor passthrough only (~2.9%+30¢), visible.
- The revenue line is the PRINTED MARGIN on compute-out: every credit redemption runs through platform metered compute at cost + a stated margin, printed as one number on every receipt (starts ~5-8%). Public arithmetic, not a hidden cut.
- Later stacks (ranked, section 4): recurring patronage tiers (USD), hosted/managed creator tier, enterprise fund-tracking.

**RECORDED TENSION (Gui-facing — NOT resolved here):** the game plan (docs/ops/POSITIONING-ACTIONS.md) frames the revenue line as "our 1-2% ops fee"; this decision doc decided zero fee on donations + the ~5-8% printed compute margin. BOTH numbers are recorded; which line the pitch leads with, and at what magnitude, is Gui's reconciliation call. The one-pager does not silently pick. Until reconciled, the decided model (printed margin) is what this page carries, with the 1-2% framing named as pending.

### The no-returns law (standing — trips the securities wall)

Patronage is NEVER presented as a security or an investment return. Credits = prepaid utility/service credits: non-transferable, ZERO cash redemption (keeps Reg CF/Howey out — section 3 trip-wires). Equity, if ever raised (Stage 4, deliberately last — CF-S40, parked until Stage 1-3 metrics exist), is equity in the PLATFORM company, never patronage stakes.

### Dogfood honesty (standing)

Compute-Fund-donating-to-itself (LLM tokens) is a demo and bootstrap: CIRCULAR MARGIN NEVER COUNTS AS REVENUE in public accounting until external patrons cover it. Labeled as such, always. Tokens-can't-pay-rent: token patronage proves the model; USD margin pays the bills. Both rails exist by design.

### Where this sits (the stage path)

- Stage 1 — metrics that matter: LIVE (CF-S38 step 1: the five metrics over the receipt/milestone spine).
- Stage 2 — revenue path on paper: THIS one-pager (CF-S38 step 2).
- Stage 3 — partner giveaways (Nvidia Inception / Microsoft for Startups / Google for Startups → sponsor patronage tokens, disclosed per-receipt): CF-S39 — requires a real company + live product + traction numbers (= Stage 1) and is a Gui-signature application.
- Stage 4 — the raise: CF-S40, deliberately LAST, parked until Stage 1-3 metrics exist; grants/sponsorships first (no dilution), equity last.

### Honesty law for the pitch

Never present patronage as investment returns (the no-returns law). Verification takes the time it takes — the deliberate slowness is the moat, not a weakness to hide (POSITIONING-ACTIONS.md core finding).