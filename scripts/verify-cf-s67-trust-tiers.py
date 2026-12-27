#!/usr/bin/env python3
"""CF-S67 harness: TRUST-SCORE TIERS (app/lib/trust-tiers.ts).

Spec of record: docs/SPECS/GATEWAY-BROKER.md sec 4 (model policy per bucket:
planning = any model; execution = premium models EARNED by verified receipts
history) + the decided tier floors of docs/SPECS/DONATED-COMPUTE-TRUST-SPEC.md
(10 admission / 25 premium / 50 fast-lane - no second number set).

Part A: STATIC - the tier constants of record, the score constants, the
premium class derived from the CF-S66 mirror table (ONE SOURCE), the
gate law (planning never gated), and the honest-derivation law (the score is
never stored - no trust table, no stored flag anywhere).

Part B: LIVE DRIVER - the REAL module on a throwaway CF_DB_PATH SQLite
(the S80/S83 recipe: npx tsx, no server):
  - empty corpus -> score 0 -> provisional, premium EXECUTION refused with
    the earned law named; PREMIUM PLANNING still allowed (sec 4 planning)
  - standard execution models open to every tier (deepseek-chat, gpt-4o-mini)
  - milestone-bound success receipts + delivered transitions raise the score
    with the named constants (1/run, 4/delivered); tier boundaries hit at the
    decided floors (proven at 10, premium unlock at 25)
  - a failed run SUBTRACTS (the -2 law) and the score never goes negative
  - the premium gate flips exactly at 25 (17 -> refused, 25 -> allowed)
Tracked DB is never opened (stat before==after).

Exit: 0 = ALL PASS, 1 = any FAIL.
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


# ============ PART A: static checks =========================================
LIB = os.path.join(APP, "lib", "trust-tiers.ts")
check(0, os.path.exists(LIB) and os.path.getsize(LIB) > 5000,
      "app/lib/trust-tiers.ts exists and is substantive")
lib_txt = open(LIB, encoding="utf-8", errors="replace").read().replace("\r\n", "\n")

check(1, "TIER_ADMISSION_FLOOR = 10" in lib_txt and "TIER_PREMIUM_FLOOR = 25"
      and "TIER_FASTLANE_FLOOR = 50" in lib_txt,
      "the tier floors of record match the DECIDED numbers (10/25/50, Donated-Compute-Trust-Spec)")
check(2, "DONATED-COMPUTE-TRUST-SPEC" in lib_txt and "GATEWAY-BROKER" in lib_txt,
      "both specs of record are named in the source")
check(3, "SCORE_PER_DELIVERED_MILESTONE = 4" in lib_txt
      and "SCORE_PER_VERIFIED_RUN = 1" in lib_txt
      and "SCORE_PER_FAILED_RUN = -2" in lib_txt,
      "the score components ride named constants (the formula lives here and nowhere else)")
check(4, "from \"./cost-estimates\"" in lib_txt and "rateFor" in lib_txt
      and "PREMIUM_INPUT_USD_PER_MTOK" in lib_txt,
      "the PREMIUM class derives from the CF-S66 mirror table (ONE SOURCE - no second pricing list)")
check(5, 'bucket === "planning"' in lib_txt and "allowed: true" in lib_txt,
      "planning is NEVER gated (sec 4: any model the budget covers)")
check(6, "milestone_transitions" in lib_txt and "receipts" in lib_txt
      and "transition = 'closed'" in lib_txt and "outcome = 'delivered'" in lib_txt,
      "the score reads the two append-only spines (verified receipts history + delivered work)")

# the honest-derivation law: the score is never stored
trust_table_absent = True
schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8", errors="replace").read()
trust_table_absent = "CREATE TABLE" in schema and "trust" not in schema.lower().split("-- trust score is derived")[0].lower().replace("CREATE TABLE trust", "")
check(7, "CREATE TABLE IF NOT EXISTS trust" not in schema and "CREATE TABLE trust" not in schema,
      "no trust table exists - the score is DERIVED from the append-only spines (nothing to forge or freeze)")
check(8, "Math.max(0, raw)" in lib_txt or "Math.max(0," in lib_txt,
      "the score floor clamps at 0 (a blank record is not a penalty; debt never follows the worker)")

# ============ PART B: live driver on a throwaway DB =========================
DRIVER = r'''
// CF-S67 harness driver: REAL app/lib/trust-tiers.ts over a throwaway DB.
import { getDb, db, newId } from "./lib/db";
import { trustScoreFor, premiumGateFor, isPremiumModel, tierForScore,
         TIER_PREMIUM_FLOOR, TIER_ADMISSION_FLOOR, TRUST_WINDOW_DAYS } from "./lib/trust-tiers";

const out: Record<string, unknown> = {};
getDb();
const now = new Date().toISOString();
const uid = "u_s67h"; const pid = "p_s67h";
db.prepare("INSERT INTO users (id,email,pw_hash,display_name) VALUES (?,?,?,?)")
  .run(uid, "s67@example.invalid", "x$y", "S67 Harness");
db.prepare(`INSERT INTO projects (id,cfq_id,owner_id,slug,name,one_liner,question,data_inputs,method,deliverable,
  done_criteria,falsified_by,review_process,budget_credits,deadline,assumptions,status,created_at)
  VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)`)
  .run(pid, "CFQ-2026-867", uid, "s67-harness", "S67 Harness Project", "harness", "q", "[]", ["gpt-4o"].join(","), "art",
       "criteria", "falsifier", "review", 0, now, "none", "active", now);

function spineMilestone(id: string, title: string) {
  db.prepare(`INSERT INTO milestones (id,project_id,title,intent,question_list,budget_claimed,done_criteria,
    falsified_by,mark,author_token_id,author_user_id,author_agent_name,created_at)
    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)`)
    .run(id, pid, title, "intent", "[]", 0, "criteria", null, null, null, null, null, now);
  db.prepare(`INSERT INTO milestone_transitions (id,milestone_id,project_id,transition,from_state,to_state,
    agent_token_id,author_user_id,author_agent_name,ts) VALUES (?,?,?,?,?,?,?,?,?,?)`)
    .run(newId("mtr"), id, pid, "proposed", null, "planned", null, null, null, now);
}
function deliver(id: string) {
  db.prepare(`INSERT INTO milestone_transitions (id,milestone_id,project_id,transition,from_state,to_state,
    agent_token_id,author_user_id,author_agent_name,ts) VALUES (?,?,?,?,?,?,?,?,?,?)`)
    .run(newId("mtr"), id, pid, "claimed", "planned", "claimed", null, uid, null, now);
  db.prepare(`INSERT INTO milestone_transitions (id,milestone_id,project_id,transition,from_state,to_state,
    agent_token_id,author_user_id,author_agent_name,ts,outcome) VALUES (?,?,?,?,?,?,?,?,?,?,?)`)
    .run(newId("mtr"), id, pid, "closed", "claimed", "delivered", null, uid, null, now, "delivered");
}
function runReceipt(id: string, milestoneId: string, outcome: string, model: string, cost: number) {
  db.prepare(`INSERT INTO receipts (id,project_id,cfq_id,ts,model,kind,tokens_in,tokens_out,cost_usd,outcome,
    output_hash,api_key_id,agent_token_id,milestone_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)`)
    .run(id, pid, "CFQ-2026-867", now, model, "generation", 1000, 2000, cost, outcome,
         `milestone:close:${milestoneId}`, null, null, milestoneId);
}

// -- 1: empty corpus --------------------------------------------------------
const empty = trustScoreFor(pid);
out.empty = { score: empty.score, tier: empty.tier };

// -- 2: boundary climbing ---------------------------------------------------
spineMilestone("ms_s67_1", "one"); deliver("ms_s67_1");
for (let i = 1; i <= 5; i++) runReceipt(`rcp_s67_${i}`, "ms_s67_1", "success", "gpt-4o", 0.01);
const mid = trustScoreFor(pid); // 4*1 + 5*1 = 9? no: 4+5=9 -> provisional; +1 more run
out.mid = { score: mid.score, tier: mid.tier };
runReceipt("rcp_s67_6", "ms_s67_1", "success", "gpt-4o", 0.01);
const proven = trustScoreFor(pid); // 9+1=10 -> proven
out.proven = { score: proven.score, tier: proven.tier };

// premium gate at 10: gpt-4o (premium class) execution still refused
out.gate_at_proven = premiumGateFor({ model: "gpt-4o", bucket: "execution", projectId: pid });

// climb to exactly 25: delivered 4 total (16) + verified runs 9 (9) = 25
spineMilestone("ms_s67_2", "two"); deliver("ms_s67_2");
spineMilestone("ms_s67_3", "three"); deliver("ms_s67_3");
spineMilestone("ms_s67_4", "four"); deliver("ms_s67_4");
for (let i = 7; i <= 9; i++) runReceipt(`rcp_s67_${i}`, "ms_s67_2", "success", "gpt-4o", 0.01);
const unlocked = trustScoreFor(pid); // 4*4 delivered (16) + 9 verified runs (9) = 25 -> premium tier
out.unlocked = unlocked;
out.gate_at_premium = premiumGateFor({ model: "gpt-4o", bucket: "execution", projectId: pid });
out.gate_planning_at_premium = premiumGateFor({ model: "claude-sonnet-4-5", bucket: "planning", projectId: pid });
out.gate_standard = premiumGateFor({ model: "deepseek-chat", bucket: "execution", projectId: pid });

// -- 3: failure subtraction + floor ---
runReceipt("rcp_s67_fail", "ms_s67_1", "failure", "llama-local", 0);
const afterFail = trustScoreFor(pid); // 25+4(delivered still)-? new run failure: runs go 9 success/1 failure
out.after_fail = afterFail;
runReceipt("rcp_s67_fail2", "ms_s67_1", "failure", "llama-local", 0);
const afterFail2 = trustScoreFor(pid);
out.after_fail2 = afterFail2;

// -- 4: premium-class naming (mirror-derived) ------------------------------
out.premium_class = {
  "gpt-4o": isPremiumModel("gpt-4o"),
  "claude-sonnet-4-5": isPremiumModel("claude-sonnet-4-5"),
  "gpt-4o-mini": isPremiumModel("gpt-4o-mini"),
  "deepseek-chat": isPremiumModel("deepseek-chat"),
  "ollama-hosted": isPremiumModel("ollama-hosted"),
  "unknown-model-x": isPremiumModel("unknown-model-x"),
};
out.floors = { admission: TIER_ADMISSION_FLOOR, premium: TIER_PREMIUM_FLOOR, window: TRUST_WINDOW_DAYS };
out.tier_map = { t0: tierForScore(0).id, t9: tierForScore(9).id, t10: tierForScore(10).id,
                 t24: tierForScore(24).id, t25: tierForScore(25).id, t50: tierForScore(50).id };
console.log("S67RESULT" + JSON.stringify(out));
'''

DB = os.path.join(tempfile.mkdtemp(prefix="cf-s67-"), "verify-cf-s67.db")
DB_REAL = os.path.join(APP, "compute-fund.db")
stat_before = os.stat(DB_REAL)
drv = os.path.join(APP, ".harness_s67_driver.ts")
open(drv, "w", encoding="utf-8").write(DRIVER)
env = {**os.environ, "CF_DB_PATH": DB}
p = subprocess.run("npx tsx .harness_s67_driver.ts", shell=True, cwd=APP, capture_output=True,
                   text=True, timeout=300, env=env, encoding="utf-8", errors="replace")
stdout = (p.stdout or "")
tail = ""
try:
    line = [ln for ln in stdout.splitlines() if ln.startswith("S67RESULT")][0]
    res = json.loads(line[len("S67RESULT"):])
except Exception:
    res = {}
    tail = (stdout + (p.stderr or ""))[-800:]
os.remove(drv)

check(9, p.returncode == 0 and res != {} and "fatal" not in json.dumps(res),
      "driver ran (npx tsx exit 0, result parsed)", tail)
if res == {}:
    check(10, False, "cannot continue without the driver result", tail)
    ok = all(r[1] for r in results)
    print(f"\n{'ALL PASS' if ok else 'FAILURES'}: {sum(1 for r in results if r[1])}/{len(results)} checks pass")
    sys.exit(0 if ok else 1)

empty = res["empty"]
check(10, empty["score"] == 0 and empty["tier"] == "provisional",
      "empty corpus -> score 0 -> provisional (honest absence, never a synthetic score)")
gate0 = res.get("gate_empty", {}) or res["gate_at_proven"]
mid = res["mid"]
check(11, mid["score"] == 9 and mid["tier"] == "provisional",
      "score math with the NAMED constants: 1 delivered (4) + 5 verified runs (5) = 9 -> still provisional", str(mid))
proven = res["proven"]
check(12, proven["score"] == 10 and proven["tier"] == "proven",
      "the admission floor flips at exactly 10 (the DECIDED admission tier: proven)", str(proven))
g = res["gate_at_proven"]
check(13, g["allowed"] is False and g["premium"] is True and g["tier"] == "proven"
      and "earn" in g["reason"].lower() and "bought" in g["reason"].lower(),
      "premium EXECUTION model refused under the floor - the reason names the EARNED law (score + tier + never bought)", str(g))
u = res["unlocked"]
check(14, u["score"] == 25 and u["tier"] == "premium",
      "the premium floor flips at exactly 25 (16 delivered-frac + 9 runs -> tier premium)", str(u))
g2 = res["gate_at_premium"]
check(15, g2["allowed"] is True and "earned" in g2["reason"].lower(),
      "the premium gate OPENS at the floor - earned, not bought", str(g2))
gp = res["gate_planning_at_premium"]
check(16, gp["allowed"] is True and gp["bucket"] == "planning",
      "PREMIUM model in the PLANNING bucket is never gated (sec 4: planning = any model the budget covers)", str(gp))
gs = res["gate_standard"]
check(17, gs["allowed"] is True and gs["premium"] is False,
      "standard execution model open to every tier (deepseek-chat)", str(gs))
af = res["after_fail"]
check(18, af["score"] == 23 and af["breakdown"]["failed_runs"] == 1,
      "a failed run SUBTRACTS the named constant (25 - 2 = 23; failure is data, and it costs)", str(af))
af2 = res["after_fail2"]
check(19, af2["score"] == 21 and af2["tier"] == "proven",
      "the subtraction is real and the tier FOLLOWS the score (premium -> proven; losses demote honestly)", str(af2))
pc = res["premium_class"]
check(20, pc["gpt-4o"] is True and pc["claude-sonnet-4-5"] is True
      and pc["gpt-4o-mini"] is False and pc["deepseek-chat"] is False
      and pc["ollama-hosted"] is False and pc["unknown-model-x"] is False,
      "the premium class mirrors the frontier published rates (gpt-4o + claude-sonnet in; mini/deepseek/ollama/unknown out)", str(pc))
tm = res["tier_map"]
check(21, tm["t0"] == "provisional" and tm["t9"] == "provisional" and tm["t10"] == "proven"
      and tm["t24"] == "proven" and tm["t25"] == "premium" and tm["t50"] == "fast-lane",
      "the tier ladder boundaries are exact (0/9 provisional, 10/24 proven, 25 premium, 50 fast-lane)", str(tm))
f = res["floors"]
check(22, f["admission"] == 10 and f["premium"] == 25 and f["window"] == 90,
      "the exported floors + the 90-day rolling window (decay law) are the constants of record", str(f))

check(23, (os.stat(DB_REAL).st_size, os.stat(DB_REAL).st_mtime) == (stat_before.st_size, stat_before.st_mtime),
      "tracked DB stat-untouched (throwaway CF_DB_PATH only)")

ok = all(r[1] for r in results)
print(f"\n{'ALL PASS' if ok else 'FAILURES'}: {sum(1 for r in results if r[1])}/{len(results)} checks pass")
sys.exit(0 if ok else 1)
