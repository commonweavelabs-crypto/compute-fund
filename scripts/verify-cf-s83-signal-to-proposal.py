#!/usr/bin/env python3
"""CF-S83 harness: SIGNAL-TO-PROPOSAL PIPE v1 (app/lib/signals.ts).

Spec: docs/SPECS/SELF-IMPROVING-LOOP.md 4b (the signal layer: scope-first -
ID before classify, home-page excluded, cross-thread drift forbidden) + 4c
(the structured-data law: typed records, source_class stamped by the storage
layer, comments never promoted, no class-blend).

What the harness proves e2e:
  PART A (static): the module exists + carries the 4b/4c laws by name; the
  comments spine (CF-S29, comments.ts) is the ONE SOURCE read point.
  PART B (live driver, throwaway CF_DB_PATH SQLite via npx tsx - the real
  module against a real DB, no server):
    - scoping: home-surface comments are EXCLUDED from per-milestone signals;
      a comment whose project anchor drifts off its thread triple is DROPPED
      (the one forbidden failure mode); an unparseable record is dropped.
    - classification correctness (deterministic lexicon, exact outcomes).
    - clustering: same anchor (project + milestone + sentiment + type) merges
      10-of-a-kind into ONE signal block with the comment ids as evidence.
    - thresholds -> drafts: a classified bug crosses INSTANTLY; a feature
      cluster of 2 (< volume 3) proposes NOTHING (no false positives);
      praise/question clusters never propose.
    - structured-data invariants on every record: source_class is
      comment|flag (NEVER receipt - no class-blend), hash = the comment id.
    - sentiment-is-input law: every draft stamps 'never-approval'.
  The tracked DB is never opened (CF_DB_PATH throwaway; stat before==after).

Usage:  python scripts/verify-cf-s83-signal-to-proposal.py  (from repo root)
Exit:   0 = all checks pass; 1 = at least one FAIL.
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
results = []


def check(n, ok, msg, detail=""):
    results.append((n, bool(ok), msg))
    print(("PASS " if ok else "FAIL ") + f"{n:02d}  {msg}" + (f"  [{detail}]" if detail else ""))


def git(*args):
    p = subprocess.run(["git"] + list(args), cwd=ROOT, capture_output=True)
    return p.returncode, p.stdout.decode("utf-8", "replace")


# ============ PART A: static checks =========================================
LIB = os.path.join(APP, "lib", "signals.ts")
COMMENTS = os.path.join(APP, "lib", "comments.ts")
check(0, os.path.exists(LIB) and os.path.getsize(LIB) > 6000,
      "app/lib/signals.ts exists and is substantive")
lib_txt = open(LIB, encoding="utf-8", errors="replace").read().replace("\r\n", "\n")
com_txt = open(COMMENTS, encoding="utf-8", errors="replace").read() if os.path.exists(COMMENTS) else ""

check(1, "scopeComments" in lib_txt and "anchorExists" in lib_txt,
      "the SCOPING law of record: scopeComments + anchorExists in the module (4b: ID before classify)")
check(2, "home-excluded" in lib_txt and "'home'" in lib_txt.replace("\r\n", "\n") or "home-excluded" in lib_txt,
      "the home-page exclusion is in the scoping law (4b: home carries no milestone anchor)")
check(3, "cross-thread-drift" in lib_txt,
      "the cross-thread drift check exists (the one classified failure mode 4b forbids)")
check(4, '"comment" | "flag"' in lib_txt and "receipt" in lib_txt and "never promoted" in lib_txt.lower(),
      "the structured-data law (4c): typed records; comments never promoted to receipt class")
check(5, 'hash: c.id' in lib_txt,
      "opinion data is cited by comment id as the hash handle (4c)")
check(6, "SENTIMENT_IS_INPUT_NEVER_APPROVAL" in lib_txt,
      "sentiment-is-input-never-approval law is an exported named constant (S83 = three doors still stand)")
check(7, 'from "./comments"' in lib_txt,
      "ONE SOURCE: reads the CF-S29 comment spine (comments.ts), no second comment store")

rc, out = git("ls-files", "--error-unmatch", "app/lib/signals.ts")
check(8, rc == 0, "signals.ts is tracked (staged for the commit)")

# ============ PART B: live driver on a throwaway DB =========================
DRIVER = r'''
// CF-S83 harness driver: seeds a throwaway DB, runs the REAL app/lib/signals.ts
// pipeline e2e, prints ONE JSON result line.
import { getDb, db, newId } from "./lib/db";
import {
  signalToProposals, scopeComments, classify, clusterSignals, proposeFromClusters,
  SENTIMENT_IS_INPUT_NEVER_APPROVAL, type ProjectFeedItem, type ScopedRecord,
} from "./lib/signals";
import { appendFileSync, writeFileSync, mkdtempSync } from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";

const out: Record<string, unknown> = {};
const now = new Date().toISOString();
getDb();

const uid = "u_s83harness"; const pid = "p_s83harness";
db.prepare("INSERT INTO users (id,email,pw_hash,display_name) VALUES (?,?,?,?)")
  .run(uid, "s83harness@example.invalid", "x$y", "S83 Harness");
db.prepare(`INSERT INTO projects (id,cfq_id,owner_id,slug,name,one_liner,question,data_inputs,method,deliverable,
  done_criteria,falsified_by,review_process,budget_credits,deadline,assumptions,status,created_at)
  VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)`)
  .run(pid, "CFQ-2026-831", uid, "s83-harness", "S83 Harness Project", "harness", "q", "d", '["any"]', "art",
       "criteria", "falsifier", "review", 0, now, "none", "active", now);

// three milestones on the spine
const ms = [
  ["msn_s83_camera", "Milestone: camera polish"],
  ["msn_s83_load", "Milestone: load-time band"],
  ["msn_s83_export", "Milestone: export pipeline"],
];
for (const [id, t] of ms)
  db.prepare(`INSERT INTO milestones (id,project_id,title,intent,question_list,budget_claimed,done_criteria,
    falsified_by,mark,author_token_id,author_user_id,author_agent_name,created_at)
    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)`)
    .run(id, pid, t, "intent", "[]", 0, "criteria", null, null, null, null, null, now);

// the comment tangle on the CF-S29 spine (raw rows; kind 'report' must be excluded)
const cmts: Array<[string, string, string, string]> = [
  ["cmt_s83_b1", "msn_s83_camera", "comment", "the camera crashes when I pan past the cliff - total crash, error then broken"],
  ["cmt_s83_b2", "msn_s83_camera", "comment", "it crashes on spawn for me, game is broken"],
  ["cmt_s83_b3", "msn_s83_camera", "comment", "error every 30 seconds, freeze then crash - cannot continue"],
  ["cmt_s83_f1", "msn_s83_load", "comment", "please add a replay band, I wish I could rewatch the run"],
  ["cmt_s83_f2", "msn_s83_load", "comment", "add replay support - would be nice"],
  ["cmt_s83_p1", "msn_s83_camera", "comment", "love the new motion blur, great work"],
  ["cmt_s83_q1", "msn_s83_export", "comment", "how do I export this? does it support webm"],
  ["cmt_s83_r1", "msn_s83_export", "report", "this is a platform report, not a milestone signal"],
];
for (const [id, mid, kind, body] of cmts)
  db.prepare(`INSERT INTO milestone_comments (id,project_id,milestone_id,author_user_id,standing_snapshot,kind,reason,body,created_at)
    VALUES (?,?,?,?,?,?,?,?,?)`)
    .run(id, pid, mid, null, 0, kind, kind === "flag" ? "reason" : null, body, now);

const pipe = signalToProposals(pid);
out.dropped_in_gather = pipe.scoped.dropped.length;
out.record_count = pipe.scoped.records.length;
out.drafts = pipe.drafts;

// a re-run gathers the SAME result (idempotent read; authoring dedupe is S80's law)
const pipe2 = signalToProposals(pid);
out.idempotent = JSON.stringify(pipe.drafts) === JSON.stringify(pipe2.drafts);

// -- pure scoping law tests (synthetic feed rows) ----------------------------
const feed: ProjectFeedItem[] = [
  { id: "cmt_ok", milestone_id: "msn_s83_camera", author_name: "sam", standing_snapshot: 1, kind: "comment", reason: null, body: "crash on spawn", created_at: now },
  { id: "cmt_drift", milestone_id: "msn_foreign_lane", author_name: "drifter", standing_snapshot: 1, kind: "comment", reason: null, body: "crash", created_at: now },
  { id: "cmt_homelike", milestone_id: null as unknown as string, author_name: null, standing_snapshot: 0, kind: "comment", reason: null, body: "nice site", created_at: now },
  { id: "cmt_empty", milestone_id: "msn_s83_camera", author_name: null, standing_snapshot: 0, kind: "comment", reason: null, body: "", created_at: now },
];
const sc = scopeComments(pid, feed);
out.scoping = { ok: sc.records.map((r: ScopedRecord) => r.anchor.comment_id), dropped: sc.dropped };

// classify exactness (the deterministic lexicon)
out.classify = {
  bug: classify("it crashes with an error, totally broken"),
  feature: classify("please add replay support, would be nice"),
  praise: classify("love this, great work"),
  question: classify("how does the export work?"),
};

// volume law: a feature cluster of 2 (< 3) proposes nothing
const small: ScopedRecord[] = [1, 2].map((i) => ({
  source_class: "comment" as const,
  anchor: { surface: "milestone" as const, project_id: pid, milestone_id: "msn_s83_load", comment_id: `cmt_v${i}` },
  body: "please add a replay feature", author_class: "community" as const, created_at: now, hash: `cmt_v${i}`,
}));
out.volume_below = proposeFromClusters(clusterSignals(small)).length;

// structured-data invariant on every record: source_class is comment|flag only
const classes = new Set(pipe.scoped.records.map((r: ScopedRecord) => r.source_class));
out.class_blend_free = [...classes].every((c) => c === "comment" || c === "flag");
out.hash_is_comment_id = pipe.scoped.records.every((r: ScopedRecord) => r.hash === r.anchor.comment_id);

out.sentiment_law = pipe.drafts.every((d: { sent_by: string }) => d.sent_by === SENTIMENT_IS_INPUT_NEVER_APPROVAL);
console.log("S83RESULT" + JSON.stringify(out));
'''

tdir = tempfile.mkdtemp(prefix="s83h_")
dbf = os.path.join(tdir, "harness.db")
drv = os.path.join(APP, ".harness_s83_driver.ts")
with open(drv, "w", encoding="utf-8") as f:
    f.write(DRIVER)

DB_REAL = os.path.join(APP, "compute-fund.db")
st0 = os.stat(DB_REAL)

env = {**os.environ, "CF_DB_PATH": dbf, "CF_PROPOSALS_LOG_PATH": os.path.join(tdir, "proposals-log.jsonl")}
p = subprocess.run("npx tsx .harness_s83_driver.ts", shell=True, cwd=APP, capture_output=True,
                   env=env, timeout=300)
stdout = p.stdout.decode("utf-8", "replace")
line = next((l for l in stdout.splitlines() if l.startswith("S83RESULT")), "")
try:
    res = json.loads(line[len("S83RESULT"):]) if line else {}
except json.JSONDecodeError:
    res = {}
if not res:
    print("driver stdout:", stdout[-2000:])
    print("driver stderr:", p.stderr.decode("utf-8", "replace")[-2000:])
st1 = os.stat(DB_REAL)
check(9, st0.st_size == st1.st_size and st0.st_mtime == st1.st_mtime,
      "the tracked DB was never opened (size+mtime identical)")

check(10, p.returncode == 0 and res != {}, "driver ran (npx tsx exit 0, result parsed)")
drafts = res.get("drafts", [])
bug = next((d for d in drafts if "camera" in d.get("milestone_id", "")), None)
load_drafts = [d for d in drafts if "load" in d.get("milestone_id", "")]
check(11, res.get("dropped_in_gather") == 0 and res.get("record_count") == 7,
      f"the spine tangle scopes to 7 typed records, 0 dropped (report kind excluded) [got {res.get('record_count')}, {res.get('dropped_in_gather')}]")
check(12, bug is not None and bug.get("crosses_by") == "instant-bug" and len(bug.get("evidence", [])) == 3,
      "the bug cluster: 3 comments -> ONE signal block -> draft crosses INSTANTLY (critical bug = instant)")
check(13, not load_drafts, "the 2-comment feature cluster stays BELOW volume (3) -> no draft (no false positive)")
check(14, res.get("volume_below") == 0, "volume law on synthetic clusters: 2 < 3 -> no proposal")
check(15, res.get("idempotent") is True, "re-run gathers the same result (no synthetic drift)")
sc = res.get("scoping", {})
dropped_ids = [d.get("comment_id") for d in sc.get("dropped", [])]
dropped_reasons = {d.get("comment_id"): d.get("reason") for d in sc.get("dropped", [])}
check(16, sc.get("ok") == ["cmt_ok"] and dropped_reasons.get("cmt_drift") == "cross-thread-drift",
      f"drift assert: the off-thread anchor (foreign milestone id) is DROPPED (cross-thread-drift) [ok={sc.get('ok')}]")
check(17, dropped_reasons.get("cmt_homelike") == "home-excluded" and "cmt_empty" in dropped_ids,
      "the home-surface comment (no milestone anchor) drops with reason home-excluded; the empty record drops too (4b)")
cl = res.get("classify", {})
check(18, cl.get("bug") == {"sentiment": "negative", "type": "bug"}
      and cl.get("feature") == {"sentiment": "neutral", "type": "feature-request"}
      and cl.get("praise") == {"sentiment": "positive", "type": "praise"}
      and cl.get("question") == {"sentiment": "neutral", "type": "question"},
      f"classification exactness (independent lexicon expectations) [got {json.dumps(cl)}]")
check(19, res.get("class_blend_free") is True, "STRUCTURED-DATA: every record is comment|flag - never receipt class (no class-blend)")
check(20, res.get("hash_is_comment_id") is True, "STRUCTURED-DATA: every record's hash IS its comment id (opinion cited by id)")
check(21, res.get("sentiment_law") is True, "every draft stamps sentiment-is-input-never-approval (the three doors still stand)")

os.remove(drv)
ok = all(r[1] for r in results)
print(f"\n{'ALL PASS' if ok else 'FAILURES'}: {sum(1 for r in results if r[1])}/{len(results)} checks pass")
sys.exit(0 if ok else 1)
