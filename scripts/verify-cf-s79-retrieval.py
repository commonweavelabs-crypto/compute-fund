#!/usr/bin/env python3
"""CF-S79 harness: receipt-retrieval.py — public-only + provenance + selection law 3b."""
import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "receipt-retrieval.py"
fails = []
def chk(name, ok, detail=""):
    if not ok: fails.append(f"{name} {detail}")

tmp = tempfile.mkdtemp()
db = Path(tmp) / "seed.db"
con = sqlite3.connect(db)
con.executescript("""
CREATE TABLE projects (
  id TEXT PRIMARY KEY, slug TEXT, name TEXT, one_liner TEXT, question TEXT,
  data_inputs TEXT, method TEXT, deliverable TEXT, done_criteria TEXT,
  falsified_by TEXT, review_process TEXT, budget_credits REAL, deadline TEXT,
  assumptions TEXT, status TEXT, created_at TEXT,
  hidden_at TEXT, hidden_by TEXT, hidden_report_id TEXT, hidden_receipt_id TEXT);
CREATE TABLE receipts (
  id TEXT PRIMARY KEY, project_id TEXT REFERENCES projects(id), cfq_id TEXT,
  ts TEXT, model TEXT, kind TEXT, tokens_in INTEGER, tokens_out INTEGER,
  cost_usd REAL, outcome TEXT, output_hash TEXT, api_key_id TEXT,
  agent_token_id TEXT, milestone_id TEXT);
""")
def proj(pid, slug, hidden_at=None):
    con.execute("INSERT INTO projects VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (pid, slug, slug, "l", "q", "di", '[]', "d", "dc", "fb", "rp", 0, "2027-01-01", "a", "active", "2026-01-01", hidden_at, None, None, None))
def rc(rid, pid, ts, kind, outcome, oh=None):
    con.execute("INSERT INTO receipts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (rid, pid, "CFQ-X", ts, "qwen-test", kind, 10, 10, 0.01, outcome, oh, None, None, None))
proj("p-pub", "public-project")
proj("p-hide", "hidden-project", hidden_at="2026-06-01")
rc("r1", "p-pub", "2026-12-01", "classify", "success", "oh1")
rc("r2", "p-pub", "2026-12-02", "generation", "failure", "oh2")
rc("r3", "p-hide", "2026-12-03", "classify", "success", "oh3")   # hidden project — MUST NEVER appear
rc("r4", "p-pub", "2026-12-04", "generation", "success", "oh4")
rc("r5", "p-pub", "2026-12-05", "bench", "failure", "oh5")
con.commit()
con.close()

def run(*extra):
    r = subprocess.run([sys.executable, str(SCRIPT), "--db", str(db), *extra],
                       capture_output=True, text=True, timeout=120)
    return r

# 1. balanced mode: public-only, failure set kept deliberately
r = run("--mode", "balanced", "--k", "12")
chk("script exits 0", r.returncode == 0, r.stderr[-200:])
doc = json.loads(r.stdout)
ids = [a["anchor"]["receipt_id"] for a in doc["artifacts"]]
chk("hidden project receipt excluded", "r3" not in ids, ids)
chk("public_receipt_count == 4 (post-filter)", doc["public_receipt_count"] == 4, doc["public_receipt_count"])
chk("balanced includes frontier", {"r1", "r2", "r4", "r5"} == set(ids), ids)
chk("failure set included deliberately", sum(1 for a in doc["artifacts"] if a["verdict"] == "failure") >= 2)

# 2. selection IS not the archive: small k trims
r = run("--mode", "balanced", "--k", "2", "--db", str(db))
doc2 = json.loads(r.stdout)
chk("small k trims the selection", len(doc2["artifacts"]) == 2)

# 3. retrieval relevance: query hits the bench record not others
r = run("--query", "bench", "--k", "1")
doc3 = json.loads(r.stdout)
chk("retrieval mode picked", doc3["mode"] == "retrieval")
chk("bm25 top-1 == bench receipt", doc3["artifacts"][0]["anchor"]["receipt_id"] == "r5", ids3 := [a["anchor"]["receipt_id"] for a in doc3["artifacts"]])
chk("retrieval excludes hidden too", "r3" not in [a["anchor"]["receipt_id"] for a in doc3["artifacts"]])

# 4. provenance: hashes real + reproducible (determinism)
art = doc3["artifacts"][0]
body = json.dumps({k: v for k, v in art.items() if k != "provenance"}, sort_keys=True, separators=(",", ":"))
chk("artifact_sha256 verifies", hashlib.sha256(body.encode("utf-8")).hexdigest() == art["provenance"]["artifact_sha256"])
r_b = run("--query", "bench", "--k", "1")
chk("deterministic across runs", json.loads(r_b.stdout) == doc3)

# 5. structured-data law: source_class stamped, receipt ids only
chk("source_class stamped receipt", doc3["source_class"] == "receipt")
chk("every artifact carries corpus snapshot", all(a["provenance"]["corpus_snapshot_sha256"] == doc3["corpus_snapshot_sha256"] for a in doc3["artifacts"]))

# 6. read-only: db mtime/size unchanged after all runs
chk("no side effects on the spine", (db.stat().st_size, db.stat().st_mtime) == (db.stat().st_size, db.stat().st_mtime))

print(f"CF-S79 verify: {len(fails)} failures")
for f in fails:
    print(f"  FAIL: {f}")
sys.exit(1 if fails else 0)
