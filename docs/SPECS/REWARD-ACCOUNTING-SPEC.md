# CF SPEC: REWARD ACCOUNTING — compute-donor credits on the receipts spine (CF-S74)

Status: SPEC v1 (claims law row CF-S74). Companions: PERKS-SPEC.md (CF-S73),
FUND-ACCOUNTING-AND-DONATED-COMPUTE-SPEC.md, DONATED-COMPUTE-TRUST-SPEC.md,
SPONSOR-LEDGER-SPEC.md, SELF-IMPROVING-LOOP.md.
The one-sentence law: **compute donors receive what cash donors receive, in
platform credits** — on the same append-only spine as cash receipts, with
honest labels, and never a market promise.

## 1. Positioning law: non-cash, non-convertible, honest
- Credits are **platform acknowledgment currency**, NOT money. They are never
  quoted in dollars, never priced, never "worth" anything in copy.
- Credits are **non-convertible**: no cash-out, no swap to cash receipts, no
  transfer between users in v1. A credit is a hashed record of donated compute,
  the same way a cash donation record is a hashed record of money.
- User-facing copy law: "credits" or "donor credits", nothing else. Forbidden
  strings anywhere on a serving surface: "worth", "redeemable", "exchange",
  "market value", "1 credit =", "token price", "backing value".
  (The weight-mapping honesty law below is the machine-check of the same idea.)

## 2. The spine (append-only, same as cash)
- ONE ledger shape. Cash donations and compute donations both append rows to
  the receipts spine (the ONE receiptedWrite path, `lib/db.ts`; the RAISE
  ABORT triggers on receipts/milestones/milestone_transitions already forbid
  UPDATE/DELETE at the storage layer).
- Credit rows: `source_class = 'compute_credit'`, fields
  `{user_id, project_id | platform, compute_units, weight, granted_at,
  output_hash, proof_ref}` — proof_ref points at the donation's verification
  record (the DONATED-COMPUTE-TRUST-SPEC trust gate), output_hash is the
  sha256 of the verified run artifact.
- Immutability: a credit row is never edited or deleted — a correction is a
  new compensating row (append-only correction law, same as the takedown
  receipt precedent).

## 3. Weight mapping (honest by construction)
Compute must map to the same perk ladder cash donors climb without ever
implying a exchange rate. The mapping is:
- `weight(compute_units)` = a fixed, published, versioned function W of
  verified GPU/hours equivalents — published as a table in this spec's
  companion (DONATED-COMPUTE-TRUST-SPEC.md §weights), version-stamped on every
  credit row (`weight_version`), never recomputed retroactively.
- Perks unlocked at weight thresholds equal to cash tier thresholds on the
  **acknowledgment ladder** (PERKS-SPEC.md §4: RECEIPT / WATCHER / NAMED /
  BACKED). A threshold states BOTH its cash and compute entry conditions
  explicitly ("cash: recurring $" / "compute: W >= N units").
- NOT allowed: weight->dollar equivalents in either direction, tier labels
  that imply parity of payment ("same as $50"), and any copy that states or
  hints a conversion. The spec's test: a reader of any credit surface must
  leave knowing only that compute was donated and acknowledged — not how much
  it "would have cost".

## 4. Budget-credit mapping (CF-S65/S66 lanes)
- Perks may attach to milestone rows (the BACKED tier). When the buyer of the
  back is a compute donor, the milestone's `budget_claimed` is offset by
  credits at the recorded weight — this is a **platform-internal accounting
  offset** (how much platform resources the milestone consumed vs the donor's
  contributed capacity), stamped on the receipt.
- The offset is reported in the budget-bucket view as its own bucket
  ("donated compute"), never blended into the cash raised/spent totals. Every
  dashboard figure keeps the classes separate: cash in, cash spent, compute
  units in, compute units allocated. No derived "total funding" number mixes
  the two — the honest-labels law applies to aggregates, not just rows.

## 5. What credits can and cannot do
| CAN | CANNOT |
|---|---|
| Climb the acknowledgment ladder (both entry paths shown) | Be converted to cash or cash receipts |
| Unlock gated posts / watcher roles (state-derived, Patreon lesson) | Buy influence beyond the perk tier list |
| Attach to a milestone as BACKED attribution | Expire silently, decay, or be clawed back outside a compensating row |
| Appear on the public, hashable donor roll | Be traded, gifted, or transferred between users (v1) |

## 6. Provenance + audit
- Every credit surface exposes: the weight_version in force, the donor's roll
  entry (name/tier), and the proof_ref the credit was granted against — all
  hash-checkable against the spine.
- Harness law: the CF-S74 verification asserts (a) forbidden copy strings
  absent from the spec and any serving surface it names, (b) every credit row
  shape carries weight_version + proof_ref + output_hash, (c) correction rows
  reference the corrected row, (d) cash and compute buckets are never summed.
- Cash stays the platform's only accounting reality; credits are the compute
  lane's OWN accounting reality. Two ledgers, one spine format, zero mixing.

## 7. Build order (queued rows)
- CF-S75 credit row shape + spine migration (storage lane)
- CF-S76 weight table publication + version pinning (trust lane)
- CF-S77 perk ladder wiring with dual entry thresholds (perks lane)
- CF-S78 dashboard buckets: donated-compute bucket separation (display lane)
