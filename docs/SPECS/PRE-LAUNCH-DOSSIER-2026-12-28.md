# PRE-LAUNCH DOSSIER — 2026-12-28
The synthesis brief for the CF-S85 go-live premium review. Prepared by Oni's synthesis sweep
(Oni = writer; Quinn's standalone mechanical-sweep runlog was not yet visible in the repo at
write time, so this dossier runs the mechanical sweep itself — section 2). **Everything below is
grounded: file paths, exit codes, grep results — nothing asserted from memory.**

---

## 1. Current state of the platform (grounded counts + surfaces)

- **Ledger of record**: `docs/MILESTONES.md` — 167 generated milestone rows (rows CF-S01 through
  CF-S85 + the legacy P/H/R/A rows). It is the single status source; this dossier invents none.
- **Code surface**: 136 `.ts/.tsx` files under `app/app/` (find, 2026-12-28); 85 API route
  handlers (`app/app/api/**/route.ts`); 40 lib modules under `app/lib/` (budgets, cost-estimates,
  notifications, safe-links, doc-library, agent-scopes, oembed, page-edit, admin, dashboard,
  listening, comments, discover, investor-metrics, mcp-tools, milestones…).
- **Schema**: 23 `CREATE TABLE` blocks in `app/lib/schema.sql` (receipts + milestones +
  milestone_transitions spines are append-only, DB-trigger enforced with 6 RAISE-ABORT triggers).
- **Specs**: 27 `.md` specs in `docs/SPECS/` (26 pre-engagement specs + the CF-S85 spec
  `GO-LIVE-PREMIUM-REVIEW.md` itself; plus the `_existing-milestone-rules-digest.md` +
  `timeline-map`/`transit-map-refs` dirs).
- **Money path as committed**: Stripe webhook (test-rails proven, live payments UNVERIFIED per
  ledger row Stripe-money-in), the gateway broker route (`CF_GATEWAY_UPSTREAM` proxy chain),
  metering via `receipts` (milestone-bound, cash-metered receipts), CF-S65 budget buckets
  (`app/lib/budgets.ts` + `/api/budget` + `/api/budget/topup`), CF-S66 cost-estimation mirror
  (`app/lib/cost-estimates.ts` + `/api/cost-estimates`). Crypto rails DECIDED (Gate 2/5:
  NOWPayments) but NOT built (CF-S26 row: open/buildable).
- **Admin path**: `/admin` + `/api/admin/*` (S15 one-gate `requireAdmin`, 404-camouflage, noindex
  by `app/proxy.ts` matcher covering `/admin*` AND `/api/admin*` — verified in-tree line 16),
  admin doc library (CF-S44, exclusion-list deny laws), agent tokens (`cfa_`, SHA-256-only).
- **Harnesses**: 60+ `scripts/verify-cf-*` harness scripts; consolidation pass gates re-run clean
  (tsc 0, sandbox build 0, S22 forgery harness 13/13).

## 2. Mechanical sweep results (run 2026-12-28, this dossier, exit codes verbatim)

**Per-row harness re-runs** — the five newest `verify-cf-*` scripts, full documented
invocation, tracked DB untouched:

| Harness | Result | Exit |
|---|---|---|
| `verify-cf-s77-notifications.py` | 31/31 ALL PASS | 0 |
| `verify-cf-s66-cost-estimates.py` | 19/19 ALL PASS | 0 |
| `verify-cf-s65-budget-buckets.py` | 29/29 ALL PASS | 0 |
| `verify-cf-s63-driver-profile.py` | 0 failures | 0 |
| `verify-cf-s62-mcp-driver.py` | 0 failures | 0 |

**Cross-module consistency greps** (the five consolidation-pass 12/27 fix classes, re-checked on
HEAD):
1. **Scope list single-sourced** — `update_page` literal now only in `app/lib/agent-scopes.ts`
   (AGENT_SCOPES); the four former mirror sites carry comments/re-exports only. FIXED.
2. **Hardcoded hexes in CF-S51 components** — `project-gallery.tsx` / `video-embeds.tsx` /
   `creator-strip.tsx`: zero raw hex matches. FIXED (CF-S69).
3. **Emoji glyph** — `dashboard/[slug]/page.tsx`: zero `💬` matches. FIXED.
4. **`docById` one-source** — the admin docs view route imports lib's `docById`; no inline
   re-implementation remains. FIXED (CF-S70 B.1).
5. **Stale `/engine` copy + narrating copy** — zero matches for the stale CF-S44 sentence and
   the "raw token is shown exactly once" sentence. FIXED (CF-S69 I-6).
6. **Serve-time links re-filter** — `app/lib/safe-links.ts` consumed by
   `app/app/api/pubproj/[slug]/route.ts` + `app/lib/mcp-tools.ts`. LIVE (CF-S71 C.6) — note for
   the reviewer: the `/p/<slug>` project-client render surface was the pass's original finding
   site; coverage is via pubproj, the data door both render paths consume.

## 3. Open risks (ranked; every one grounded)

1. **R1 — CF-S77 notifications system committed late, gates not re-proven on the committed
   tree.** (Recorded while the work was uncommitted drift on 9d00bdf; landed as commit 69dde05
   "CF-S77 NOTIFICATION SYSTEM - app code" within the hour, before this dossier's own commit.)
   The 31/31 harness pass in §2 ran on the drifted tree, not the committed one: re-run
   `verify-cf-s77-notifications.py` + tsc/sandbox gates on the committed tree before the CF-S85
   gate fires. The underlying lesson stands: the work existed in the tree without its
   one-commit-on-main landing for hours, and any "last row closed" gate statement must check
   BOTH committed-state and tree-drift.
2. **R2 — Ledger-state drift on the gateway rows.** `docs/MILESTONES.md` rows CF-S64, CF-S65,
   CF-S66 still read `open` while their code + harnesses are committed on main (CF-S65: commit
   8c04097, harness 29/29 PASS this sweep; CF-S66: work db20a74, 19/19 PASS this sweep). The
   claims-ledger flip recorded in the 8dd1261 commit message is not reflected in the generated
   rows — regen reconciliation owed before any "last agent-buildable row closes" gate statement.
3. **R3 — Live-money rails unverified.** Ledger Stripe-money-in row: test rails proven end to
   end 2026-11-04, live payments never verified by the ledger. CF-S26 crypto converters are
   decided (NOWPayments) but unbuilt — an honest absence to name in the verdict, not a blocker.
4. **R4 — Gates waiting on Gui.** Gate 3/5 (donated-compute trust) reads "FINAL DECISION
   WAITING ON CF-S72 trust spec landing" — CF-S72 is now done (harness 15/15, commit e920f3e),
   so the decision itself is Gui's to close. CF-S30 digest generation step 2 stays gated.
   DOC-RELOCATE-ON-LAUNCH rides the GO-LIVE gate itself.
5. **R5 — Recurring hygiene classes** (all previously recorded in
   `docs/ops/CONSOLIDATION-PASS-2026-12-27.md`): the regen pipeline vs hand-edited verify-state
   rows (S71's preserve-pass is the fix — verify it holds at each regen), wave residue (WAL/DB
   drift in the working tree during waves), and harness-vs-ledger point-in-time assertions.
   CF-S46 consolidation v2 (P5 re-review) remains open before the CF-S85 gate fires.

## 4. What the premium engagement should focus on

1. **Adversarial chain-hunt first** (job 1, ~half the budget): money path (Stripe webhook
   signature/skip logic, gateway key caps + 402-at-cap, top-up re-arm path, metering basis
   mirror table in `cost-estimates.ts`, receipts append-only spine) and admin path (`/admin`
   404-camouflage vs a leak, agent-token scoping + mint/revoke owner law, takedown/report
   doors). Multi-step chains, not single bugs; the S22 forgery harness (13/13) already covers
   single-step forgery — extend past it.
2. **Architecture at 10x** (job 2): the gateway as the single metering door; receipts as the one
   append-only spine (23 tables hang off it); the ONE-SOURCE law (`agent-scopes.ts`,
   `safe-links.ts`, `docById`, `oembed`) as the drift-prevention mechanism; whether the
   `lib/*.ts` lazy-drift-ALTER pattern survives 10x scale.
3. **Go/no-go judgment** (job 3): with R1 (committed-tree integrity) and R2 (ledger truth)
   resolved first, judge the honest-absence patterns (CF-S26 unbuilt crypto, live Stripe
   unverified, CF-S09 manual email) as go-with-list items.

## 5. The reading list (exact; give the model this list, in this order)

Core state:
1. `docs/MILESTONES.md` — the one status source (167 rows; read the CF-S6x rows + all `done`
   rows with proofs).
2. `docs/ops/CONSOLIDATION-PASS-2026-12-27.md` — the last integration/security/unslop pass,
   findings + gate exit codes.
3. `docs/SPECS/GATE-DECISIONS-LOG.md` — the five gates of record (metering basis,_NOWPayments,
   trust, growth posture, raise) + the event-gate revisit mechanism.

Money + admin (job 1):
4. `docs/SPECS/GATEWAY-BROKER.md` (secs 3 + 5-6: budget buckets, metering basis, cost mirror) +
   `app/lib/budgets.ts`, `app/lib/cost-estimates.ts`, `app/app/api/webhook/stripe/route.ts`
   (UNCOMMITTED working-tree version — R1), `app/app/api/gateway/**`, `app/lib/db.ts`
   (receiptedWrite spine), `app/lib/schema.sql`.
5. `docs/SPECS/DEV-SPACE-AND-ADMIN-DASHBOARD-SPEC.md`, `app/lib/admin.ts`, `app/proxy.ts`,
   `app/app/admin/**`, `docs/SPECS/MCP-SPEC-COMPUTE-FUND.md` (agent tokens, verbs, forge-laws) +
   `app/app/api/agent/*`, `app/lib/agent-scopes.ts`, `scripts/verify-cf-s22-adversarial.py` (the
   forgery harness — what has already been proven).

Architecture (job 2):
6. `docs/SPECS/SELF-IMPROVING-LOOP.md` + `docs/SPECS/RECEIPT-RETRIEVAL-SPEC.md` +
   `docs/SPECS/DONATED-COMPUTE-TRUST-SPEC.md` (the loop + trust foundations).
7. The ONE-SOURCE modules: `app/lib/agent-scopes.ts`, `app/lib/safe-links.ts`,
   `app/lib/doc-library.ts`, `app/lib/oembed.ts`, `app/lib/page-edit.ts`, `app/lib/milestones.ts`
   (x8 consumers), `app/lib/notifications.ts` (the five ONE-SOURCE write points — R1:
   uncommitted).

Judgment (job 3):
8. `docs/SPECS/MILESTONE-TRANSIT-AGENT-SPEC.md` (V3-24.2; the rules of record) +
   `docs/SPECS/MILESTONE-STANDARD-V1.md` + `docs/SPECS/COMMIT-TO-MILESTONE-TRANSLATION.md`.
9. Honesty-label law surfaces: `app/app/policy/content/page.tsx`, `app/components/chrome.tsx`
   (footer: investors:none, ToS stack), `app/app/page.tsx` hero copy, `docs/BUSINESS-MODEL.md`.
10. This dossier + the mechanical sweep results (section 2) as the model's ground truth.
    Protocol per the CF-S85 spec: read-only + sandbox, findings land as proposal ledger rows,
    no direct commits.

---
*Verification chain: harness exit codes in §2 ran 2026-12-28 on HEAD 9d00bdf with tracked DB
untouched; greps in §2 are direct results, quoted verbatim in the sweep log; risks in §3 cite
file paths, commit hashes, and ledger rows.*
