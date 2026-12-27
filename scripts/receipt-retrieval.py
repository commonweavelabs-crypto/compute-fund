#!/usr/bin/env python3
"""receipt-retrieval.py — CF-S79 receipt-distillation pipe v1.

Retrieval over PUBLIC receipts only (SELF-IMPROVING-LOOP.md sec 3/3b/4c):
  - privacy law: only receipts whose project is NOT hidden ever enter a set;
    receipts of hidden/taken-down projects are never readable here.
  - structured-data law: every record is a typed RECORD with source_class,
    anchor ids and the hash-stamped fields — verbatim from the spine, no
    model-retold bodies. source_class is stamped by the STORAGE layer (this
    reader), never argued by a model.
  - selection law (3b): the result is a SELECTION, not the archive — keyword
    retrieval (stdlib BM25) when a query is given; a balanced selection
    (recent frontier + representative failures kept deliberately) when not.

Read-only by construction: sqlite file:...?mode=ro; emits JSON to stdout.
Every emitted artifact carries a provenance block: corpus snapshot sha256 +
per-record receipt id + output_hash, so any distilled artifact can name and
hash-check the receipts that taught it.
"""
import argparse
import hashlib
import json
import math
import re
import sqlite3
import sys
from collections import Counter

SOURCE_CLASS = "receipt"  # storage-layer stamp: receipts are canonical, comments are opinion (never mixed)


def load_public(db_path: str):
    """PUBLIC receipts only — the privacy law is enforced HERE, in the read."""
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        """
        SELECT r.id AS receipt_id, r.project_id, r.cfq_id, r.ts, r.model,
               r.kind, r.tokens_in, r.tokens_out, r.cost_usd, r.outcome,
               r.output_hash, r.milestone_id
        FROM receipts r
        JOIN projects p ON p.id = r.project_id
        WHERE p.hidden_at IS NULL
        ORDER BY r.ts DESC
        """).fetchall()
    con.close()
    return [dict(r) for r in rows]


def to_record(r: dict) -> dict:
    """Typed record per the structured-data law (4c). Body = the receipt's own
    hashed/verbatim fields (task-ish context is the milestone binding when
    present); a quote of this record must hash-match, never be a retelling."""
    return {
        "source_class": SOURCE_CLASS,
        "anchor": {
            "project_id": r["project_id"],
            "receipt_id": r["receipt_id"],
            "milestone_id": r["milestone_id"],
        },
        "ts": r["ts"],
        "model": r["model"],
        "kind": r["kind"],
        "verdict": r["outcome"],          # success | failure (the spine's own verdict)
        "outcome": r["outcome"],
        "tokens_in": r["tokens_in"],
        "tokens_out": r["tokens_out"],
        "cost_usd": r["cost_usd"],
        "output_hash": r["output_hash"],
        "cfq_id": r["cfq_id"],
    }


def _toks(text: str):
    return re.findall(r"[a-z0-9]+", text.lower())


def corpus_text(rec: dict) -> str:
    return " ".join([
        rec["source_class"], rec["kind"], rec["model"], rec["verdict"],
        rec["anchor"]["project_id"], rec["anchor"]["receipt_id"] if rec["anchor"]["receipt_id"] else "",
    ])


def bm25(recs, query, k=8, k1=1.5, b=0.75):
    q = _toks(query)
    docs = [_toks(corpus_text(r)) for r in recs]
    n = len(docs)
    if n == 0 or not q:
        return []
    avgdl = sum(len(d) for d in docs) / n
    df = Counter(t for d in docs for t in set(d))
    out = []
    for i, (rec, d) in enumerate(zip(recs, docs)):
        tf = Counter(d)
        score = 0.0
        for t in q:
            if t not in df:
                continue
            idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            score += idf * (tf[t] * (k1 + 1)) / (tf[t] + k1 * (1 - b + b * len(d) / avgdl))
        out.append((score, i))
    out.sort(key=lambda x: (-x[0], x[1]))
    return [recs[i] for s, i in out[:k] if s > 0]


def balanced(recs, k=12, recent=8, failures=4):
    """Selection law 3b for the no-query lane: recent frontier in full +
    representative failures kept deliberately (cautionary set)."""
    seen, out = set(), []
    for r in recs[:recent]:                      # recs arrive newest-first
        seen.add(r["anchor"]["receipt_id"]); out.append(r)
    failure_total = sum(1 for x in recs if x["verdict"] == "failure")
    for r in recs:
        if len([x for x in out if x["verdict"] == "failure"]) >= min(failures, failure_total):
            break
        if r["verdict"] == "failure" and r["anchor"]["receipt_id"] not in seen:
            seen.add(r["anchor"]["receipt_id"]); out.append(r)
    return out[:k]


def main(argv=None):
    ap = argparse.ArgumentParser(description="CF-S79 receipt retrieval (public-only, provenance-stamped)")
    ap.add_argument("--db", required=True, help="path to the SQLite spine (opened READ-ONLY)")
    ap.add_argument("--query", default="", help="task text selecting receipts by relevance")
    ap.add_argument("--k", type=int, default=8, help="selection size")
    ap.add_argument("--mode", choices=["retrieval", "balanced"], default="retrieval",
                    help="balanced = 3b frontier+failure selection when no query is given")
    args = ap.parse_args(argv)

    recs = [to_record(r) for r in load_public(args.db)]
    snapshot = hashlib.sha256(
        json.dumps(recs, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    if args.query.strip():
        selected = bm25(recs, args.query, k=args.k)
        mode = "retrieval"
    else:
        selected = balanced(recs, k=args.k)
        mode = "balanced"

    artifacts = []
    for r in selected:
        body = json.dumps(r, sort_keys=True, separators=(",", ":"))
        artifacts.append({
            **r,
            "provenance": {
                "artifact_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
                "receipt_id": r["anchor"]["receipt_id"],
                "receipt_output_hash": r["output_hash"],
                "corpus_snapshot_sha256": snapshot,
                "verbatim_law": "body is verbatim-from-spine; quotes must hash-match",
            },
        })

    doc = {
        "law": "CF-S79 v1 — PUBLIC receipts only (SELF-IMPROVING-LOOP.md sec 3/3b/4c)",
        "source_class": SOURCE_CLASS,
        "mode": mode,
        "public_receipt_count": len(recs),
        "selected_count": len(artifacts),
        "corpus_snapshot_sha256": snapshot,
        "artifacts": artifacts,
    }
    json.dump(doc, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
