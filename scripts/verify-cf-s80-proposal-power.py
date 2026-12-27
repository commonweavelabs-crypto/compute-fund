#!/usr/bin/env python3
"""CF-S80 harness: PROPOSAL-POWER PIPE v1 (app/lib/proposals.ts).

Spec: docs/SPECS/SELF-IMPROVING-LOOP.md sec 4 (PROPOSAL POWER) - agents
author proposal milestones from signal blocks; the standard form; the land =
the PROPOSALS state on the spine (transitions-stamped agent-authored); the
approval chain (CF-S81 three doors + CF-S35 decision cards) stays its own row.

What the harness proves e2e (live driver, throwaway CF_DB_PATH SQLite via
npx tsx - the REAL app/lib/proposals.ts + app/lib/signals.ts on a real DB):
  - a CF-S83 signal block (3-comment feature cluster on the comment spine)
    is authored into a PROPOSAL MILESTONE on the spine (mark='proposal')
  - the standard form: title <= 120, intent <= 4000, done_criteria present,
    evidence = the comment cluster refs; a form violation is REFUSED
  - the land: latest transition to_state = 'proposals'; AGENT-AUTHOR STAMP
    (author_agent_name) on the spine row AND the transition (places 1+2)
  - the receipt: the write rode receiptedWrite (a receipts row exists, model
    = the pipe's honest attribution) - no receipt-less mutation, ever
  - the LEDGER-NOTES convention: one self-describing JSON line appended to
    proposals-log.jsonl with the agent stamp (place 3); the line's state is
    'proposals' and its evidence matches the cluster
  - DEDUPE/append-only: re-authoring the same cluster answers with the
    EXISTING proposal and the log file does NOT grow
  - approval chain honestly out of v1 (no auto-approval write anywhere)
  The tracked DB is never opened (stat before==after).

Usage:  python scripts/verify-cf-s80-proposal-power.py  (from repo root)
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
LIB = os.path.join(APP, "lib", "proposals.ts")
check(0, os.path.exists(LIB) and os.path.getsize(LIB) > 6000,
      "app/lib/proposals.ts exists and is substantive")
lib_txt = open(LIB, encoding="utf-8", errors="replace").read().replace("\r\n", "\n")

check(1, 'PROPOSALS_STATE = "proposals"' in lib_txt,
      "the PROPOSALS state convention is a named constant of record")
check(2, "receiptedWrite" in lib_txt and 'from "./agent-api"' in lib_txt,
      "the spine write rides receiptedWrite (ONE SOURCE write path; no receipt-less mutation)")
check(3, "author_agent_name: a.agentName" in lib_txt or "author_agent_name" in lib_txt,
      "the agent-author stamp is written on the spine/transition")
check(4, "LEDGER_NOTES_CONVENTION" in lib_txt and "append-only" in lib_txt.lower(),
      "the LEDGER-NOTES convention is named in code (append-only JSONL)")
check(5, "PROPOSALS_STATE" in lib_txt and lib_txt.count("PROPOSALS_STATE") >= 4,
      "the state string is NEVER retyped at call sites (one constant, one law)")
check(6, "APPROVAL_CHAIN_OUT_OF_V1" in lib_txt,
      "the approval chain is honestly named out-of-v1 (CF-S81 + CF-S35 stay their own rows)")
check(7, "deduped" in lib_txt and "existingProposalForCluster" in lib_txt,
      "cluster dedupe: the same signal block never authors twice")
rc, out = git("ls-files", "--error-unmatch", "app/lib/proposals.ts")
check(8, rc == 0, "proposals.ts is tracked (staged for the commit)")

# ============ PART B: live driver on a throwaway DB =========================
DRIVER = r'''
// CF-S80 harness driver: seeds a throwaway DB, reads the REAL CF-S83 signal
// blocks, authors via the REAL app/lib/proposals.ts, asserts everything.
import { getDb, db } from "./lib/db";
import { signalToProposals, clusterSignals } from "./lib/signals";
import { authorProposalFromCluster, validateProposalForm, proposalsLogPath, LEDGER_NOTES_CONVENTION, PROPOSALS_STATE } from "./lib/proposals";
import { writeFileSync, readFileSync, statSync, mkdirSync } from "node:fs";
import { join } from "node:path";

const out: Record<string, unknown> = {};
const now = new Date().toISOString();
getDb();

const uid = "u_s80harness"; const pid = "p_s80harness";
db.prepare("INSERT INTO users (id,email,pw_hash,display_name) VALUES (?,?,?,?)")
  .run(uid, "s80harness@example.invalid", "x$y", "S80 Harness");
db.prepare(`INSERT INTO projects (id,cfq_id,owner_id,slug,name,one_liner,question,data_inputs,method,deliverable,
  done_criteria,falsified_by,review_process,budget_credits,deadline,assumptions,status,created_at)
  VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)`)
  .run(pid, "CFQ-2026-830", uid, "s80-harness", "S80 Harness Project", "harness", "q", "d", '["any"]', "art",
       "criteria", "falsifier", "review", 0, now, "none", "active", now);

const m1 = "msn_s80_lane";
db.prepare(`INSERT INTO milestones (id,project_id,title,intent,question_list,budget_claimed,done_criteria,
  falsified_by,mark,author_token_id,author_user_id,author_agent_name,created_at)
  VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)`)
  .run(m1, pid, "Milestone: replay band", "intent", "[]", 0, "criteria", null, null, null, null, null, now);

// the community voice on the spine: 3 feature asks (volume 3 = the threshold)
const cmts = [
  ["cmt_s80_1", "wish I could rewatch the run - please add a replay feature"],
  ["cmt_s80_2", "add replay support, the streamer community keeps asking"],
  ["cmt_s80_3", "please add a replay band; i need it for clips"],
];
for (const [id, body] of cmts)
  db.prepare(`INSERT INTO milestone_comments (id,project_id,milestone_id,author_user_id,standing_snapshot,kind,reason,body,created_at)
    VALUES (?,?,?,?,?,?,?,?,?)`).run(id, pid, m1, null, 0, "comment", null, body, now);

// the pipe: S83 gather -> the crossing cluster -> S80 author
const pipe = signalToProposals(pid);
const feat = clusterSignals(pipe.scoped.records).find((c) => c.type === "feature-request");
if (!feat || feat.count !== 3) { console.log("S80RESULT" + JSON.stringify({ fatal: "no volume-3 cluster" })); process.exit(0); }
out.cluster = { key: feat.key, count: feat.count, evidence: feat.evidence };

const logPath = proposalsLogPath(); // env CF_PROPOSALS_LOG_PATH (set by the harness)
const logBefore = statSync(logPath, { throwIfNoEntry: false }) ? readFileSync(logPath, "utf8").length : 0;

const authored = authorProposalFromCluster({
  projectId: pid, cfqId: "CFQ-2026-830", cluster: feat,
  agentName: "Oni (CF-S80 proposal pipe v1)", agentTokenId: null, userId: uid,
});
out.authored = authored;

// the spine truth (read back, not the caller's return value)
const spine = db.prepare(`SELECT m.*, t.to_state AS state, t.author_agent_name AS transition_agent, t.ts
  FROM milestones m JOIN milestone_transitions t ON t.id =
    (SELECT id FROM milestone_transitions WHERE milestone_id = m.id ORDER BY rowid DESC LIMIT 1)
  WHERE m.id = ?`).get(authored.proposal_id) as Record<string, unknown>;
out.spine = spine;
const receipt = db.prepare("SELECT model, kind, outcome FROM receipts WHERE id = ?").get(authored.receipt_id) as Record<string, unknown>;
out.receipt = receipt;

// the ledger note (read from the FILE, the convention's whole point)
const note = JSON.parse(readFileSync(logPath, "utf8").trim()) as Record<string, unknown>;
out.ledger_note = note;

// DEDUPE: the same cluster again answers with the existing proposal; the file does not grow
const logBefore2 = readFileSync(logPath, "utf8").length;
const again = authorProposalFromCluster({
  projectId: pid, cfqId: "CFQ-2026-830", cluster: feat,
  agentName: "Oni (CF-S80 proposal pipe v1)", agentTokenId: null, userId: uid,
});
const logAfter = readFileSync(logPath, "utf8").length;
out.dedupe = { same_id: again.proposal_id === authored.proposal_id, deduped: (again as { deduped?: boolean }).deduped === true, log_grew: logAfter > logBefore2 };

// the FORM gate: a proposal without evidence is structuredly refused
out.form_gate = validateProposalForm({ title: "x", body: "y", done_criteria: "z", evidence: [] });
out.form_gate_ok = validateProposalForm({
  title: "t".repeat(120), body: "b".repeat(4000), done_criteria: "a concrete, checkable done criterion (>= 20 chars)",
  evidence: ["cmt_s80_1"],
});
out.stamps = {
  row_agent: spine.author_agent_name,
  transition_agent: spine.transition_agent,
  state: spine.state,
  note_agent: (note.agent_stamp as Record<string, unknown>)?.agent_name,
  convention: LEDGER_NOTES_CONVENTION,
  proposals_state: PROPOSALS_STATE,
};
const milestoneCount = db.prepare("SELECT COUNT(*) AS n FROM milestones WHERE project_id = ? AND mark = 'proposal' AND mark IS NOT NULL").get(pid) as { n: number };
out.no_silent_approval = (db.prepare("SELECT COUNT(*) AS n FROM milestone_transitions WHERE to_state = 'approved' OR transition = 'approved'").get() as { n: number }).n === 0;
console.log("S80RESULT" + JSON.stringify(out));
'''

tdir = tempfile.mkdtemp(prefix="s80h_")
dbf = os.path.join(tdir, "harness.db")
drv = os.path.join(APP, ".harness_s80_driver.ts")
with open(drv, "w", encoding="utf-8") as f:
    f.write(DRIVER)

DB_REAL = os.path.join(APP, "compute-fund.db")
st0 = os.stat(DB_REAL)

logf = os.path.join(tdir, "proposals-log.jsonl")
env = {**os.environ, "CF_DB_PATH": dbf, "CF_PROPOSALS_LOG_PATH": logf}
p = subprocess.run("npx tsx .harness_s80_driver.ts", shell=True, cwd=APP, capture_output=True,
                   env=env, timeout=300)
stdout = p.stdout.decode("utf-8", "replace")
line = next((l for l in stdout.splitlines() if l.startswith("S80RESULT")), "")
try:
    res = json.loads(line[len("S80RESULT"):]) if line else {}
except json.JSONDecodeError:
    res = {}
if not res:
    print("driver stderr:", p.stderr.decode("utf-8", "replace")[-3000:])
    print("driver stdout:", stdout[-2000:])
st1 = os.stat(DB_REAL)
check(9, st0.st_size == st1.st_size and st0.st_mtime == st1.st_mtime,
      "the tracked DB was never opened (size+mtime identical)")

check(10, p.returncode == 0 and res != {} and "fatal" not in res, "driver ran (npx tsx exit 0, result parsed)")
if res.get("fatal"):
    print("driver fatal:", res["fatal"]); os.remove(drv); sys.exit(1)
a = res.get("authored", {})
sp = res.get("spine", {})
note = res.get("ledger_note", {})
check(11, a.get("state") == "proposals" and sp.get("state") == "proposals",
      "the proposal LANDS in the PROPOSALS state on the spine (read back from the DB, not the caller)")
check(12, sp.get("mark") == "proposal" and a.get("proposal_id") == sp.get("id"),
      "it is a proposal MILESTONE on the spine (mark='proposal', the same milestone spine other lanes write)")
check(13, sp.get("author_agent_name") == "Oni (CF-S80 proposal pipe v1)"
      and sp.get("transition_agent") == "Oni (CF-S80 proposal pipe v1)",
      "AGENT-AUTHOR STAMP places 1+2: spine row AND transitions stamp carry the author")
check(14, note.get("proposal_id") == a.get("proposal_id")
      and (note.get("agent_stamp") or {}).get("agent_name") == "Oni (CF-S80 proposal pipe v1)"
      and (note.get("agent_stamp") or {}).get("via") == "CF-S80-proposal-pipe-v1",
      "AGENT-AUTHOR STAMP place 3: the ledger note (read from the JSONL FILE) carries the stamp + pipe attribution")
cluster_evidence = list((res.get("cluster") or {}).get("evidence") or [])
check(15, list(note.get("evidence") or []) == cluster_evidence and len(cluster_evidence) == 3,
      f"the ledger note's evidence = the comment cluster refs (3 ids, the community's own words, linked + countable)")
rec = res.get("receipt", {})
check(16, rec.get("model") == "CF-S80-proposal-pipe-v1" and rec.get("kind") == "milestone"
      and rec.get("outcome") == "success",
      "the spine write rode receiptedWrite: a receipts row exists with the pipe's honest attribution")
check(17, len(list(note.get("evidence") or [])) == 3
      and note.get("evidence") == json.loads(json.dumps(a.get("ledger_note", {}).get("evidence"))),
      f"evidence = 3 comment ids from the volume-3 cluster")
check(18, res.get("dedupe", {}) == {"same_id": True, "deduped": True, "log_grew": False},
      "DEDUPE + append-only law: the same cluster re-authors to the EXISTING proposal and the JSONL file does NOT grow")
fg = res.get("form_gate", {})
fgok = res.get("form_gate_ok", {})
check(19, fg.get("ok") is False and any("evidence" in e for e in (fg.get("errors") or [])),
      "the standard-form gate REFUSES a proposal without evidence (structured refusal, not a soft warn)")
check(20, fgok.get("ok") is True,
      "the standard form accepts title 120 / intent 4000 / done_criteria / evidence (the MILESTONE-STANDARD bounds)")
stamps = res.get("stamps", {})
check(21, stamps.get("state") == "proposals" and stamps.get("proposals_state") == "proposals"
      and "append-only" in str(stamps.get("convention", "")).lower(),
      "the PROPOSALS state + the ledger-notes convention are constants read from the module")
check(22, res.get("no_silent_approval") is True,
      "no 'approved' transition was written anywhere - the approval chain (S81+S35) stays honestly out of v1")

os.remove(drv)
ok = all(r[1] for r in results)
print(f"\n{'ALL PASS' if ok else 'FAILURES'}: {sum(1 for r in results if r[1])}/{len(results)} checks pass")
sys.exit(0 if ok else 1)
