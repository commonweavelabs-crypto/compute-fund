#!/usr/bin/env python3
"""CF-S81 COMMUNITY GATE - verification harness (spec of record:
docs/SPECS/SELF-IMPROVING-LOOP.md sec 4 + sec 5; ledger row CF-S81).

The three doors + the honest-off kill-switch, verified against the REAL libs
on a throwaway DB (the S80/S83/S64 live-driver pattern - nothing is mocked):

  PART A (static): the gate lib exists and carries the named laws (flag
    threshold, kill-switch flag name); platform_flags is in the schema with
    the mark-never-delete column; the kill-switch is wired into BOTH
    agent-proposal paths (lib/proposals.ts authoring + the agent propose
    verb route); the admin set/clear door rides the CF-S15 gate; ONE SOURCE
    per door (the gate counts the CF-S29 comment spine, mints through the
    CF-S35 openDecision - it never writes a second implementation).

  PART B (live driver, npx tsx against the real libs on a throwaway
    CF_DB_PATH):
    - the kill-switch pause+resume cycle over the REAL authoring path
      (authorProposalFromCluster refuses with the law named while the flag
      stands, authors again once cleared - "set once, tested");
    - the flag door math (2 flags < threshold 3 = silent passage; 3 = human
      review required) read from the CF-S29 comment spine;
    - the review card: ensureReviewCard mints the CF-S35 platform-scope
      yesno decision at threshold, idempotent (never twice);
    - the vote door: reports the CF-S35 spine state + names the law (v1
      honest absence: no structural classifier yet - the CF-S63 pattern);
    - the funding door: quiet veto standing read-side (unclaimed + unfunded),
      claimed kills the standing; demo=2 (pending) is never revenue while
      demo=0 (webhook-confirmed) funds - the CF-S75 key-route law;
    - the verdict law of record (paused > human-review > quiet-veto >
      silent-passage) incl. paused-beats-everything;
    - platform_flags mark-never-delete (clearing stamps cleared_at, the row
      stays - the CF-S86 X-button precedent);
    - the tracked DB is stat-untouched (size+mtime identical).

Exit 0 = all checks pass. Prod (port 8873) is never touched."""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")

results = []


def check(n, ok, label):
    results.append((n, ok, label))
    print(f"[{'PASS' if ok else 'FAIL'}] {n}: {label}")


def git(*args):
    p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True)
    return p.returncode, p.stdout.decode("utf-8", "replace")


# ============ PART A: static checks =========================================
GATE = os.path.join(APP, "lib", "community-gate.ts")
check(0, os.path.exists(GATE) and os.path.getsize(GATE) > 6000,
      "app/lib/community-gate.ts exists and is substantive")
gate_txt = open(GATE, encoding="utf-8", errors="replace").read().replace("\r\n", "\n")

check(1, "export const FLAG_REVIEW_THRESHOLD = 3" in gate_txt,
      "the flag threshold is a NAMED constant of record (v1 default 3, the spec sets no number)")
check(2, 'export const KILL_SWITCH_FLAG = "agent-proposals-paused"' in gate_txt,
      "the kill-switch flag name is a named constant of record")

schema_txt = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8", errors="replace").read()
check(3, "CREATE TABLE IF NOT EXISTS platform_flags" in schema_txt and "cleared_at" in schema_txt,
      "platform_flags is in the schema with the mark-never-delete column (clearing stamps, the row stays)")

prop_txt = open(os.path.join(APP, "lib", "proposals.ts"), encoding="utf-8", errors="replace").read().replace("\r\n", "\n")
check(4, "agentProposalsPaused" in prop_txt
      and prop_txt.index("agentProposalsPaused()") < prop_txt.index("AGENT-AUTHOR STAMP LAW"),
      "the kill-switch is wired into the signal-pipe authoring path FIRST (before the stamp law, before any write)")

route_txt = open(os.path.join(APP, "app", "api", "agent", "propose", "route.ts"),
                 encoding="utf-8", errors="replace").read().replace("\r\n", "\n")
check(5, "agentProposalsPaused" in route_txt and "423" in route_txt,
      "the kill-switch is wired into the agent propose verb (423 Locked, the refusal names the law)")

admin_txt = open(os.path.join(APP, "app", "api", "admin", "platform-flags", "route.ts"),
                 encoding="utf-8", errors="replace").read().replace("\r\n", "\n")
check(6, "requireAdmin" in admin_txt and "KILL_SWITCH_FLAG" in admin_txt and '"clear"' in admin_txt,
      "the admin set/clear door rides the CF-S15 gate (ONE gate) and knows the kill-switch flag")

check(7, "milestoneCommentsFor" in gate_txt and "openDecision" in gate_txt
      and "INSERT INTO milestone_decisions" not in gate_txt
      and "INSERT INTO milestone_comments" not in gate_txt,
      "ONE SOURCE per door: the gate counts the CF-S29 comment spine and mints through CF-S35 openDecision - never a second implementation")

rc, _ = git("ls-files", "--error-unmatch", "app/lib/community-gate.ts",
             "app/app/api/admin/platform-flags/route.ts")
check(8, rc == 0, "the new files are tracked (staged for the commit)")

# ============ PART B: live driver on a throwaway DB =========================
DRIVER = r'''
// CF-S81 harness driver: seeds a throwaway DB, exercises the REAL gate lib +
// the REAL authoring path. Nothing is mocked.
import { getDb, db, insertMilestoneTransition } from "./lib/db";
import {
  FLAG_REVIEW_THRESHOLD, KILL_SWITCH_FLAG, flagDoorFor, voteDoorFor, fundingDoorFor,
  ensureReviewCard, evaluateProposal, killSwitchState, agentProposalsPaused,
  setPlatformFlag, clearPlatformFlag,
} from "./lib/community-gate";
import { signalToProposals, clusterSignals } from "./lib/signals";
import { authorProposalFromCluster } from "./lib/proposals";

const out: Record<string, unknown> = {};
getDb();

const uid = "u_s81harness"; const pid = "p_s81harness";
db.prepare("INSERT INTO users (id,email,pw_hash,display_name) VALUES (?,?,?,?)")
  .run(uid, "s81harness@example.invalid", "x$y", "S81 Harness");
db.prepare(`INSERT INTO projects (id,cfq_id,owner_id,slug,name,one_liner,question,data_inputs,method,deliverable,
  done_criteria,falsified_by,review_process,budget_credits,deadline,assumptions,status,created_at)
  VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)`)
  .run(pid, "CFQ-2026-840", uid, "s81-harness", "S81 Harness Project", "harness", "q", "d", '["any"]', "art",
       "criteria", "falsifier", "review", 0, "2026-12-27T00:00:00.000Z", "none", "active", "2026-12-27T00:00:00.000Z");

// three stations: the signal source, the flag target, the claimed one
const mSignal = "msn_s81_signal"; const mFlagged = "msn_s81_flagged"; const mClaimed = "msn_s81_claimed";
for (const [id, title] of [[mSignal, "signal source"], [mFlagged, "flag target"], [mClaimed, "claimed station"]])
  db.prepare(`INSERT INTO milestones (id,project_id,title,intent,question_list,budget_claimed,done_criteria,
    falsified_by,mark,author_token_id,author_user_id,author_agent_name,created_at)
    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)`)
    .run(id, pid, "Milestone: " + title, "intent", "[]", 0, "criteria", null, "proposal", null, null, "Quinn (CF-S81 gate harness)", "2026-12-27T00:00:00.000Z");

// the claimed station carries a claimed transition (the spine truth; the
// ONE SOURCE helper stamps actor pairing + ts - never a raw INSERT)
insertMilestoneTransition({
  id: "mtr_s81_claimed", milestone_id: mClaimed, project_id: pid,
  transition: "claimed", from_state: "community-proposal", to_state: "claimed",
  agent_token_id: null, author_user_id: uid, author_agent_name: "Quinn (CF-S81 gate harness)",
});

// the community voice: 3 feature asks on the signal station (kind comment -
// the S80 pipe's own record class; flags come LATER so the cluster math stays clean)
const cmts = [
  ["cmt_s81_1", "wish I could rewatch the run - please add a replay feature"],
  ["cmt_s81_2", "add replay support, the streamer community keeps asking"],
  ["cmt_s81_3", "please add a replay band; i need it for clips"],
];
for (const [id, body] of cmts)
  db.prepare(`INSERT INTO milestone_comments (id,project_id,milestone_id,author_user_id,standing_snapshot,kind,reason,body,created_at)
    VALUES (?,?,?,?,?,?,?,?,?)`).run(id, pid, mSignal, null, 0, "comment", null, body, "2026-12-27T02:00:00.000Z");

// ---- THE KILL-SWITCH: pause + resume over the REAL authoring path ---------
out.kill_initial = killSwitchState(); // never set -> inactive, no row
const pipe = signalToProposals(pid);
const feat = clusterSignals(pipe.scoped.records).find((c) => c.type === "feature-request");
out.cluster = feat ? { count: feat.count, evidence: feat.evidence } : null;

setPlatformFlag({ name: KILL_SWITCH_FLAG, setBy: "admin-s81-harness", note: "harness test - set once, tested" });
out.kill_set = killSwitchState();
const pausedCheck = agentProposalsPaused();
out.paused_check = pausedCheck ? { refusal_names_law: pausedCheck.refusal.includes("HONEST-OFF") && pausedCheck.refusal.includes(KILL_SWITCH_FLAG) } : null;

let authorThrew = ""; let authorWhilePaused = "";
try {
  authorProposalFromCluster({ projectId: pid, cfqId: "CFQ-2026-840", cluster: feat!, agentName: "Quinn (CF-S81 gate harness)", agentTokenId: null, userId: uid });
} catch (e) { authorThrew = (e as Error).message; }
authorWhilePaused = authorThrew.includes("HONEST-OFF") && authorThrew.includes(KILL_SWITCH_FLAG);
out.author_while_paused = { threw: !!authorThrew, refusal_names_law: authorWhilePaused };

// the verdict law while paused: paused beats everything
out.verdict_paused = evaluateProposal(pid, mSignal).verdict;

clearPlatformFlag({ name: KILL_SWITCH_FLAG, clearedBy: "admin-s81-harness" });
out.kill_cleared = killSwitchState();
const rowAfterClear = db.prepare("SELECT active, cleared_at FROM platform_flags WHERE name = ?").get(KILL_SWITCH_FLAG) as { active: number; cleared_at: string | null };
out.mark_never_delete = { row_stays: !!rowAfterClear, active_zero: rowAfterClear.active === 0, cleared_stamped: !!rowAfterClear.cleared_at };

const authored = authorProposalFromCluster({ projectId: pid, cfqId: "CFQ-2026-840", cluster: feat!, agentName: "Quinn (CF-S81 gate harness)", agentTokenId: null, userId: uid });
out.author_after_clear = { proposal_id: authored.proposal_id, state: authored.state };

// ---- THE FLAG DOOR (CF-S29 spine is the ONE SOURCE) ----------------------
const flagInsert = db.prepare(`INSERT INTO milestone_comments (id,project_id,milestone_id,author_user_id,standing_snapshot,kind,reason,body,created_at)
  VALUES (?,?,?,?,?,?,?,?,?)`);
flagInsert.run("cmt_s81_flag1", pid, mFlagged, uid, 0, "flag", "procedural concern (harness)", "the proposal lacks a done criterion", "2026-12-27T03:00:00.000Z");
flagInsert.run("cmt_s81_flag2", pid, mFlagged, uid, 0, "flag", "procedural concern (harness)", "the budget claim looks off", "2026-12-27T03:10:00.000Z");
out.flag_door_below = flagDoorFor(pid, mFlagged); // 2 < 3 -> silent passage
flagInsert.run("cmt_s81_flag3", pid, mFlagged, uid, 0, "flag", "procedural concern (harness)", "this was not what the community asked for", "2026-12-27T03:20:00.000Z");
out.flag_door_at = flagDoorFor(pid, mFlagged); // 3 >= 3 -> human review required
out.threshold_constant = FLAG_REVIEW_THRESHOLD;

// ---- THE VOTE DOOR (before the mint: honest absence) ---------------------
out.vote_before = voteDoorFor(pid, mFlagged);

// ---- THE REVIEW CARD (the CF-S35 spine IS the card; idempotent) ----------
const mint1 = ensureReviewCard({ projectId: pid, milestoneId: mFlagged, openedByUserId: null });
const decisionRow = db.prepare("SELECT scope, kind, status, question FROM milestone_decisions WHERE id = ?").get(mint1.decision_id) as Record<string, unknown>;
const mint2 = ensureReviewCard({ projectId: pid, milestoneId: mFlagged, openedByUserId: null });
const decisionCount = db.prepare("SELECT COUNT(*) AS n FROM milestone_decisions WHERE milestone_id = ?").get(mFlagged) as { n: number };
out.review_card = {
  minted: mint1.minted, id: mint1.decision_id,
  scope: decisionRow.scope, kind: decisionRow.kind, status: decisionRow.status,
  question_names_title: String(decisionRow.question ?? "").includes("flag target"),
  idempotent: !mint2.minted && mint2.decision_id === mint1.decision_id,
  exactly_one: decisionCount.n === 1,
};
out.vote_after = voteDoorFor(pid, mFlagged); // the open platform decision IS the open vote

// ---- THE FUNDING DOOR (quiet veto, read-side) ----------------------------
out.funding_unclaimed = fundingDoorFor(pid, mFlagged); // unclaimed + unfunded -> standing
out.funding_claimed = fundingDoorFor(pid, mClaimed);   // claimed -> no standing
// the money boundary: demo=2 (pending) is NEVER revenue; demo=0 (webhook-
// confirmed) funds - the CF-S75 key-route law (demo != 2 = real money)
const donInsert = db.prepare(`INSERT INTO donations (id,user_id,project_id,amount_cents,tier,demo,stripe_ref,sponsor_id,created_at)
  VALUES (?,?,?,?,?,?,?,?,?)`);
donInsert.run("don_s81_pending", uid, pid, 2500, "25", 2, "demo_pending", null, "2026-12-27T04:00:00.000Z");
out.funding_after_pending = fundingDoorFor(pid, mFlagged); // still standing (pending != revenue)
donInsert.run("don_s81_real", uid, pid, 2500, "25", 0, "pi_real", null, "2026-12-27T04:10:00.000Z");
out.funding_after_real = fundingDoorFor(pid, mFlagged);   // funded -> no standing

// ---- THE VERDICT LAW OF RECORD (order: paused > review > veto > passage) -
out.verdict_review = evaluateProposal(pid, mFlagged).verdict;    // 3 flags -> human-review
out.verdict_passage = evaluateProposal(pid, mSignal).verdict;    // 0 flags + funded project + unclaimed...
// mSignal: unclaimed, but the project now HAS real money -> no quiet veto -> silent passage
setPlatformFlag({ name: KILL_SWITCH_FLAG, setBy: "admin-s81-harness", note: "harness re-test" });
out.verdict_paused_again = evaluateProposal(pid, mFlagged).verdict; // paused beats the review door
clearPlatformFlag({ name: KILL_SWITCH_FLAG, clearedBy: "admin-s81-harness" });

// quiet-veto standing verdict on a station with no flags + no funding yet:
// a fresh station on a SECOND project (no donations there). The CF-S22
// append-only trigger refuses milestone UPDATEs - so the station is INSERTED
// under pid2 directly (never moved).
const pid2 = "p_s81harness2";
db.prepare(`INSERT INTO projects (id,cfq_id,owner_id,slug,name,one_liner,question,data_inputs,method,deliverable,
  done_criteria,falsified_by,review_process,budget_credits,deadline,assumptions,status,created_at)
  VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)`)
  .run(pid2, "CFQ-2026-841", uid, "s81-harness-2", "S81 Harness Project 2", "harness", "q", "d", '["any"]', "art",
       "criteria", "falsifier", "review", 0, "2026-12-27T00:00:00.000Z", "none", "active", "2026-12-27T00:00:00.000Z");
const mQuiet = "msn_s81_quiet";
db.prepare(`INSERT INTO milestones (id,project_id,title,intent,question_list,budget_claimed,done_criteria,
  falsified_by,mark,author_token_id,author_user_id,author_agent_name,created_at)
  VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)`)
  .run(mQuiet, pid2, "Milestone: quiet", "intent", "[]", 0, "criteria", null, "proposal", null, null, "Quinn (CF-S81 gate harness)", "2026-12-27T05:00:00.000Z");
out.verdict_quiet = evaluateProposal(pid2, mQuiet).verdict;

console.log("S81RESULT" + JSON.stringify(out));
'''

tdir = tempfile.mkdtemp(prefix="s81h_")
dbf = os.path.join(tdir, "harness.db")
drv = os.path.join(APP, ".harness_s81_driver.ts")
with open(drv, "w", encoding="utf-8") as f:
    f.write(DRIVER)

DB_REAL = os.path.join(APP, "compute-fund.db")
st0 = os.stat(DB_REAL)

logf = os.path.join(tdir, "proposals-log.jsonl")
env = {**os.environ, "CF_DB_PATH": dbf, "CF_PROPOSALS_LOG_PATH": logf}
p = subprocess.run("npx tsx .harness_s81_driver.ts", shell=True, cwd=APP, capture_output=True,
                   env=env, timeout=300)
stdout = p.stdout.decode("utf-8", "replace")
line = next((l for l in stdout.splitlines() if l.startswith("S81RESULT")), "")
try:
    res = json.loads(line[len("S81RESULT"):]) if line else {}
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

check(11, res.get("kill_initial", {}).get("active") is False,
      "the kill-switch starts INACTIVE (no row - 'never needed so far' is the honest default)")
check(12, res.get("cluster", {}).get("count") == 3,
      "the real S83 pipe fed a volume-3 feature-request cluster to the authoring test")
ks = res.get("kill_set", {})
check(13, ks.get("active") is True and ks.get("set_by") == "admin-s81-harness",
      "the flag SETS through the lib (active, stamped with the admin identity)")
check(14, (res.get("paused_check") or {}).get("refusal_names_law") is True,
      "the pause refusal NAMES the law + the flag (the honest-off is never silent)")
check(15, (res.get("author_while_paused") or {}).get("threw") is True
      and (res.get("author_while_paused") or {}).get("refusal_names_law") is True,
      "THE SIGNAL-PIPE PATH is paused: authorProposalFromCluster refuses while the flag stands, naming the law")
check(16, res.get("verdict_paused") == "paused",
      "the verdict law: paused beats everything (the honest-off is the top door)")
kc = res.get("kill_cleared", {})
check(17, kc.get("active") is False and kc.get("cleared_at"),
      "clearing stamps cleared_at (mark-never-delete)")
mnd = res.get("mark_never_delete", {})
check(18, mnd.get("row_stays") is True and mnd.get("active_zero") is True and mnd.get("cleared_stamped") is True,
      "the platform_flags row STAYS after clearing (the CF-S86 X-button precedent - history, not deletion)")
check(19, (res.get("author_after_clear") or {}).get("state") == "proposals"
      and (res.get("author_after_clear") or {}).get("proposal_id"),
      "RESUME: the same cluster authors again once the flag is cleared (pause+resume over the REAL path)")

fb = res.get("flag_door_below", {})
fa = res.get("flag_door_at", {})
check(20, fb.get("flags") == 2 and fb.get("review_required") is False and fb.get("silent_passage") is True
      and fa.get("flags") == 3 and fa.get("review_required") is True and fa.get("silent_passage") is False,
      "the flag door math: 2 flags < threshold 3 = silent passage; 3 = human review REQUIRED (spec 4a)")
check(21, res.get("threshold_constant") == 3,
      "the threshold is the named constant of record (3)")

vb = res.get("vote_before", {})
check(22, vb.get("vote_open") is False and "honest absence" in str(vb.get("note", ""))
      and "never silent" in str(vb.get("law", "")),
      "the vote door reports honest absence (no structural classifier yet) + names the law (the CF-S63 pattern)")

rcd = res.get("review_card", {})
check(23, rcd.get("minted") is True and rcd.get("scope") == "platform" and rcd.get("kind") == "yesno"
      and rcd.get("status") == "pending" and rcd.get("question_names_title") is True,
      "the review card IS the CF-S35 platform-scope yesno decision, minted at threshold, naming the proposal")
check(24, rcd.get("idempotent") is True and rcd.get("exactly_one") is True,
      "ensureReviewCard is idempotent (never mints twice - the dedupe precedent)")
va = res.get("vote_after", {})
check(25, va.get("vote_open") is True and va.get("decision_id") == rcd.get("id"),
      "the vote door reads the SAME CF-S35 spine (the open review card IS the open platform vote)")

fu = res.get("funding_unclaimed", {})
fc = res.get("funding_claimed", {})
check(26, fu.get("quiet_veto_standing") is True and fu.get("claimed") is False and fu.get("funded_since") is False,
      "the quiet veto STANDS for an unclaimed unfunded proposal (spec 4c: it dies on its own)")
check(27, fc.get("claimed") is True and fc.get("quiet_veto_standing") is False,
      "a claimed station kills the quiet veto (someone is moving it)")
check(28, (res.get("funding_after_pending") or {}).get("quiet_veto_standing") is True,
      "demo=2 (pending) is NEVER revenue - the quiet veto still stands (the CF-S75 law)")
check(29, (res.get("funding_after_real") or {}).get("funded_since") is True
      and (res.get("funding_after_real") or {}).get("quiet_veto_standing") is False,
      "demo=0 (webhook-confirmed) funds - the quiet veto falls (demo != 2 = real money)")

check(30, res.get("verdict_review") == "human-review",
      "verdict law: flags at threshold -> human-review (beats the funding door)")
check(31, res.get("verdict_passage") == "silent-passage",
      "verdict law: 0 flags + funded project -> silent passage")
check(32, res.get("verdict_paused_again") == "paused",
      "verdict law: paused beats the review door (re-tested after resume)")
check(33, res.get("verdict_quiet") == "quiet-veto-standing",
      "verdict law: unclaimed unfunded station with no flags -> quiet-veto-standing")

os.remove(drv)
ok = all(r[1] for r in results)
print(f"\n{'ALL PASS' if ok else 'FAILURES'}: {sum(1 for r in results if r[1])}/{len(results)} checks pass")
sys.exit(0 if ok else 1)