# CF SPEC: RECEIPT-DISTILLATION PIPE v1 — retrieval over public receipts (CF-S79)

Status: SPEC v1 (claims law row CF-S79). Companions: SELF-IMPROVING-LOOP.md
(esp. 3b THE SELECTION LAW and 4c THE STRUCTURED-DATA LAW), CF-S80/81/82 queued.
Deliverable code: `scripts/receipt-retrieval.py` (read-only; JSON out).

## 1. Scope (v1)
v1 is the RETRIEVAL lane only: a claiming agent's task text selects receipts
by relevance (the loop's embed-search analog, stdlib BM25 in v1 — swap the
scorer, keep the law). The fine-tune lane (LoRA from verified trajectories) is
CF-S82 and is explicitly OUT of scope here.

## 2. THE SELECTION LAW (SELF-IMPROVING-LOOP.md 3b — the row's governing law)
What enters an agent's mind at claim time is a SELECTION, not the archive. The
reader implements it faithfully:
- **young project**: whole history fits — `--k` larger than the receipt count
  serves everything public.
- **mature project**: three layers, three flags:
  1. distilled summaries per completed arc (CF-S80+ lane; NOT in v1 — the
     summary writer is a later row; v1 never invents a summary),
  2. recent receipts in full (the working frontier) → `--mode balanced`,
     `recent` prefix of the newest-first public receipts,
  3. representative failures kept deliberately (the cautionary set) → the
     `--mode balanced` failure quota is ALWAYS applied on top of the frontier,
     even if the frontier itself is failure-free.
- **retrieval on query**: `--query "…"` selects by relevance (BM25 over the
  typed record fields); zero-score matches are discarded rather than padded,
  so a selection never stretches beyond genuine relevance.
- **training-set boundary**: receipts are the ONLY data used for training
  (privacy law). The agent at claim time may additionally read the project's
  public repo and roadmap — work context, never a training set — and this
  reader never touches those (out of scope for the distillation pipe).

## 3. The structured-data law (4c) — receipts are canonical
- Every emitted record is typed: `source_class: receipt`, anchor triple
  (project_id, receipt_id, milestone_id), body = verbatim spine fields.
- `source_class` is stamped by the READER (storage-side), never inferred by a
  model. Receipts are never quoted as retellings: the artifact carries
  `artifact_sha256` + `receipt_output_hash` + `corpus_snapshot_sha256`, and any
  downstream proposal quoting a receipt must hash-match it against the spine
  (the loop's no-fake-fact firewall, before the community gate ever runs).
- Comments/flags/suggestions are OPINION and a different lane (CF-S80/S81);
  this pipe emits source_class=receipt only — no class-blend by construction
  (the reader's SELECT touches only the receipts table).

## 4. The privacy law (sec 3) — public only, enforced at the read
- The single SELECT joins projects and filters `hidden_at IS NULL` — receipts
  of hidden/taken-down projects never enter any selection, and the count label
  `public_receipt_count` is the honest post-filter number.
- Creators' private work product never enters a set: the reader exposes only
  spine-stamped receipt fields (no code contents, no secrets — receipts were
  never allowed to carry secrets).

## 5. Provenance (sec 3: "any distilled artifact ships with provenance")
Every artifact records: receipt_id, receipt_output_hash,
corpus_snapshot_sha256 (sha256 of the full public-record set as read, so a
later re-run can prove the selection came from the same corpus), and
artifact_sha256. The failure classes included deliberately are visible in the
selection itself (verdict=failure records are part of the artifact list, not a
hidden layer).

## 6. Harness law
`scripts/verify-cf-s79-retrieval.py` builds a seeded temp spine (public +
hidden project, success + failure receipts) and asserts: hidden excluded at
any selection size, retrieval relevance ordering, balanced frontier+failure
quota, provenance hashes reproducible and verifiable, read-only no side
effects, and stdout pure JSON.
