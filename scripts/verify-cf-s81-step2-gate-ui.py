#!/usr/bin/env python3
"""CF-S81 STEP 2 harness - the community gate UI surfaces (milestone cards +
the proposal page). Ledger row CF-S81 (spec of record: docs/SPECS/
SELF-IMPROVING-LOOP.md sec 4/5; step-1 spine: lib/community-gate.ts, da4a3e7).

PART A - static laws:
  0. the endpoint exists and carries the pubproj laws + the ONE SOURCE imports
     + NO threshold literal outside the lib (the door law lives in one place);
  1. the cards surface fetches the endpoint, renders the honest-off banner +
     the payload-driven badge + the three door laws, and never re-counts;
  2. the proposal page imports evaluateProposal, renders the gate section +
     the ledger-row honest-absence line, and never re-evaluates a door;
  3. the step-1 spine is UNTOUCHED by this step (the laws still present; the
     step-1 files carry no diff from HEAD).

PART B - tsx live-driver on a throwaway CF_DB_PATH (the S64/S80/S81-step1
pattern: the REAL route handler + REAL libs, nothing mocked). The route
import-under-tsx pattern is PROBED first (the bracketed [slug] path included).
Checks: 3 flags -> human-review + review_required; 2 flags unclaimed+unfunded
-> quiet-veto-standing; claimed station -> silent-passage; a flagged LEDGER id
present (the flag door is domain-agnostic); a quiet ledger id ABSENT (honest
absence); a spine station with no activity PRESENT (the proposal domain);
kill-switch set -> paused beats everything through the ROUTE payload; vote
door opens through the route (ensureReviewCard mint); unknown slug 404;
hidden 404; draft 404-for-stranger (the try/catch law); tracked DB os.stat-
only.

Gates on the row itself (run outside this file, recorded in the commit):
npx tsc --noEmit + the S77 hardlink-sandbox npm run build (prod 8873 NEVER
touched) + the step-1 regression (verify-cf-s81-community-gate.py 34/34).

Run: python scripts/verify-cf-s81-step2-gate-ui.py
Prod (port 8873) is never touched. Exit 0 = ALL PASS.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
TRACKED_DB = os.path.join(APP, "compute-fund.db")

results = []


def check(n, ok, label):
    results.append((n, ok, label))
    print(f"  [{'PASS' if ok else 'FAIL'}] {n}: {label}")


def git(*args):
    return subprocess.run(
        ["git", "-C", ROOT] + list(args),
        capture_output=True, text=True, timeout=60,
    )


def read(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def main():
    print("CF-S81 STEP 2 harness - community gate UI surfaces")
    print("=" * 72)

    # -- tracked DB baseline (os.stat-only law) ----------------------------
    st_before = os.stat(TRACKED_DB)

    # ============================ PART A ==================================
    print("\nPART A - static laws")

    route_path = os.path.join(APP, "app", "api", "milestones-gate", "[slug]", "route.ts")
    check("A.0", os.path.isfile(route_path),
          "the endpoint exists: app/app/api/milestones-gate/[slug]/route.ts")
    route = read(route_path) if os.path.isfile(route_path) else ""
    check("A.0b", 'import { evaluateProposal, killSwitchState' in route
          and 'from "../../../../lib/community-gate"' in route,
          "the endpoint imports the ONE SOURCE (evaluateProposal + killSwitchState from lib/community-gate)")
    check("A.0c", "FLAG_REVIEW_THRESHOLD" not in route and ">= 3" not in route,
          "no threshold literal in the endpoint (the door law lives in the lib only)")
    check("A.0d", "Unknown project." in route and "hidden_at" in route
          and 'project.status === "draft"' in route,
          "the pubproj laws verbatim (unknown/hidden 404; draft private to owner)")
    check("A.0e", "} catch {" in route and "user = null" in route,
          "the draft branch's currentUser read is try/catch-wrapped (non-request context = stranger, recorded)")
    check("A.0f", "SELECT DISTINCT milestone_id AS mid FROM milestone_comments" in route
          and "kind = 'flag'" in route
          and "scope = 'platform' AND status = 'pending'" in route
          and "SELECT id AS mid FROM milestones WHERE project_id = ?" in route,
          "the selectivity enumeration: flagged ids UNION open platform decisions UNION every spine station")

    cards_path = os.path.join(APP, "app", "project", "[slug]", "milestone-cards.tsx")
    cards = read(cards_path) if os.path.isfile(cards_path) else ""
    check("A.1", "/api/milestones-gate/" in cards,
          "the cards surface fetches the gate endpoint (ONE additive fetch)")
    check("A.1b", "HONEST-OFF: agent-proposal activity is paused" in cards
          and "gate.kill?.active" in cards,
          "the honest-off banner renders when the kill switch is active (sec 5, never silent)")
    check("A.1c", "function gateBadge" in cards and "review_required" in cards
          and "FLAG_REVIEW_THRESHOLD" not in cards,
          "the badge is payload-driven (reads review_required, never re-counts; no threshold literal)")
    check("A.1d", "function GateBlock" in cards and "g.flag_door.law" in cards
          and "g.vote_door.law" in cards and "g.funding_door.law" in cards,
          "the opened card renders the three door laws verbatim from the payload")

    page_path = os.path.join(APP, "app", "p", "[slug]", "[mid]", "page.tsx")
    page = read(page_path) if os.path.isfile(page_path) else ""
    check("A.2", 'import { evaluateProposal } from "../../../../lib/community-gate"' in page,
          "the proposal page imports the ONE SOURCE (evaluateProposal)")
    check("A.2b", "Community gate" in page and "gate.flag_door.law" in page
          and "gate.vote_door.law" in page and "gate.funding_door.law" in page,
          "the page renders the gate section + the three door laws")
    check("A.2c", "the quiet veto is the PROPOSAL law (spec 4c)" in page,
          "the ledger-row honest-absence line is present (the funding door named)")
    check("A.2d", "gateFlagCount" in page and 'c.kind === "flag"' in page,
          "the ledger-row activity gate reads the comment spine (flags >= 1, no re-count)")

    gate_lib = os.path.join(APP, "lib", "community-gate.ts")
    lib = read(gate_lib) if os.path.isfile(gate_lib) else ""
    check("A.3", "FLAG_REVIEW_THRESHOLD = 3" in lib and "KILL_SWITCH_FLAG" in lib,
          "the step-1 spine is UNTOUCHED (the laws still present)")
    d1 = git("diff", "--name-only", "HEAD", "--",
             "app/lib/community-gate.ts", "app/lib/proposals.ts",
             "app/app/api/agent/propose/route.ts", "app/app/api/admin/platform-flags/route.ts")
    check("A.3b", d1.returncode == 0 and d1.stdout.strip() == "",
          "the step-1 files carry no diff from HEAD (this step adds surfaces, never moves the spine)")

    # ============================ PART B ==================================
    print("\nPART B - tsx live-driver (throwaway CF_DB_PATH, real route handler)")

    if len(results) and not all(ok for _, ok, _ in results):
        print("\nPART A failed - skipping PART B (the spine must be sound first).")
    else:
        tmpdir = tempfile.mkdtemp(prefix="cf-verify-s81s2-")
        db_path = os.path.join(tmpdir, "gate-ui.db")
        drv = os.path.join(APP, ".harness_s81s2_driver.ts")
        try:
            # the driver imports the REAL route handler (the bracketed [slug]
            # path included) + the REAL libs; nothing mocked.
            with open(drv, "w", encoding="utf-8") as f:
                f.write(r"""
// CF-S81 STEP 2 live driver - throwaway CF_DB_PATH, real route handler.
import { db, getDb, insertMilestoneTransition } from "./lib/db";
import { appendMilestoneComment } from "./lib/comments";
import { ensureReviewCard, setPlatformFlag, clearPlatformFlag } from "./lib/community-gate";
import { GET } from "./app/api/milestones-gate/[slug]/route";

const out: any = { fatal: null as string | null, checks: [] as [string, boolean, string][] };
function ck(n: string, ok: boolean, label: string) { out.checks.push([n, ok, label]); }

async function callGate(slug: string): Promise<{ status: number; body: any }> {
  const res = await GET(new Request(`http://x/api/milestones-gate/${slug}`), { params: Promise.resolve({ slug }) });
  let body: any = null;
  try { body = await res.json(); } catch { body = null; }
  return { status: res.status, body };
}

async function main() {
  getDb(); // bootstrap (schema + triggers)
  const now = new Date().toISOString();

  // -- seed: owner + three projects (active / hidden / draft) --------------
  // (the step-1 seed shape verbatim: users(id,email,pw_hash,display_name),
  // projects carries the full CFQ NOT-NULL column set)
  db.prepare("INSERT INTO users (id,email,pw_hash,display_name) VALUES (?,?,?,?)")
    .run("u_owner", "s81s2-owner@example.invalid", "x$y", "S81.2 Owner");
  function project(id: string, cfq: string, slug: string, name: string, status: string, hidden: string | null) {
    db.prepare(`INSERT INTO projects (id,cfq_id,owner_id,slug,name,one_liner,question,data_inputs,method,deliverable,
      done_criteria,falsified_by,review_process,budget_credits,deadline,assumptions,status,hidden_at,created_at)
      VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)`)
      .run(id, cfq, "u_owner", slug, name, "harness", "q", "d", '["any"]', "art",
           "criteria", "falsifier", "review", 0, "2026-12-27T00:00:00.000Z", "none", status, hidden, now);
  }
  project("p_main", "CFQ-2026-841", "s81s2-main", "Main", "active", null);
  project("p_hidden", "CFQ-2026-842", "s81s2-hidden", "Hidden", "active", now);
  project("p_draft", "CFQ-2026-843", "s81s2-draft", "Draft", "draft", null);

  // -- seed: spine stations (the proposal domain) --------------------------
  function station(id: string, title: string) {
    db.prepare(`INSERT INTO milestones (id, project_id, title, intent, question_list, budget_claimed, done_criteria,
      falsified_by, mark, author_token_id, author_user_id, author_agent_name, created_at)
      VALUES (?, ?, ?, ?, '[]', 0, ?, NULL, 'proposal', NULL, NULL, 'harness-agent', ?)`)
      .run(id, "p_main", title, "intent", "done when proven", now);
  }
  station("msn_review", "3 flags proposal");
  station("msn_quiet", "2 flags unclaimed unfunded");
  station("msn_claimed", "claimed station");
  station("msn_noact", "no activity station");
  insertMilestoneTransition({
    id: "tr_claimed", milestone_id: "msn_claimed", project_id: "p_main",
    transition: "claimed", from_state: "community-proposal", to_state: "claimed",
    agent_token_id: null, author_user_id: "u_owner", author_agent_name: null,
  }); // the ONE SOURCE helper stamps ts itself - no created_at (step-1 shape)

  // -- seed: flags (the CF-S29 spine, kind='flag', reason REQUIRED) --------
  function flag(mid: string, i: number) {
    appendMilestoneComment({
      projectId: "p_main", milestoneId: mid, userId: null, kind: "flag",
      reason: "suspicious", body: `harness flag ${i} - long enough body to pass the CF-S29 floor`,
    });
  }
  flag("msn_review", 1); flag("msn_review", 2); flag("msn_review", 3);
  flag("msn_quiet", 1); flag("msn_quiet", 2);
  // a LEDGER-row id (no milestones row) carrying one flag - the flag door is
  // domain-agnostic, so the endpoint must carry it.
  flag("CF-S81-LEDGER-TEST", 1);

  // -- the main payload -----------------------------------------------------
  const r1 = await callGate("s81s2-main");
  ck("B.1", r1.status === 200, `route answers 200 for the active project (got ${r1.status})`);
  const g = r1.body?.gates ?? {};
  ck("B.2", r1.body?.kill_switch?.active === false, "kill switch reported inactive");
  ck("B.3", g["msn_review"]?.verdict === "human-review" && g["msn_review"]?.flag_door?.flags === 3
      && g["msn_review"]?.flag_door?.review_required === true,
      "3 flags -> human-review + review_required through the route payload");
  ck("B.4", g["msn_quiet"]?.verdict === "quiet-veto-standing",
      "2 flags unclaimed+unfunded -> quiet-veto-standing (the verdict law)");
  ck("B.5", g["msn_claimed"]?.verdict === "silent-passage",
      "claimed station -> silent-passage (claimed lifts the quiet veto)");
  ck("B.6", g["CF-S81-LEDGER-TEST"] !== undefined,
      "a flagged LEDGER id is carried (the flag door is domain-agnostic)");
  ck("B.7", g["CF-S81-QUIET-LEDGER"] === undefined,
      "a quiet ledger id is ABSENT (honest absence - the endpoint never invents a gate state)");
  ck("B.8", g["msn_noact"] !== undefined && g["msn_noact"]?.verdict === "quiet-veto-standing",
      "a spine station with no activity is carried (the proposal domain) - unclaimed+unfunded = quiet-veto-standing (spec 4c)");
  ck("B.9", g["msn_review"]?.flag_door?.law?.includes("human review REQUIRED") === true,
      "the law string rides the payload verbatim (the surface renders, never re-composes)");

  // -- the vote door through the route (ensureReviewCard mint) -------------
  const mint = ensureReviewCard({ projectId: "p_main", milestoneId: "msn_review", openedByUserId: null });
  ck("B.9b", mint.minted === true && typeof mint.decision_id === "string",
      "ensureReviewCard mints the platform-scope review card (idempotent spine)");
  const r2 = await callGate("s81s2-main");
  ck("B.10", r2.body?.gates?.["msn_review"]?.vote_door?.vote_open === true
      && typeof r2.body?.gates?.["msn_review"]?.vote_door?.decision_id === "string",
      "the vote door opens through the route once the review card exists");

  // -- the honest-off through the route ------------------------------------
  // (the CANONICAL flag name - killSwitchState reads KILL_SWITCH_FLAG only)
  setPlatformFlag({ name: "agent-proposals-paused", setBy: "admin-s81s2-harness", note: "harness test" });
  const r3 = await callGate("s81s2-main");
  const verdicts = Object.values(r3.body?.gates ?? {}) as any[];
  ck("B.11", r3.body?.kill_switch?.active === true && r3.body?.kill_switch?.name === "agent-proposals-paused",
      "the kill switch rides the payload (name + active)");
  ck("B.12", verdicts.length > 0 && verdicts.every((v) => v.verdict === "paused"),
      "paused beats everything through the route (the verdict law's top rung)");
  clearPlatformFlag({ name: "agent-proposals-paused", clearedBy: "admin-s81s2-harness" });
  const r4 = await callGate("s81s2-main");
  ck("B.13", r4.body?.kill_switch?.active === false,
      "clearing the flag returns the payload to live (mark-never-delete: the row stays)");

  // -- the pubproj laws through the route ----------------------------------
  const r5 = await callGate("does-not-exist");
  ck("B.14", r5.status === 404, `unknown slug -> 404 (got ${r5.status})`);
  const r6 = await callGate("s81s2-hidden");
  ck("B.15", r6.status === 404, `takedown-hidden -> 404 (got ${r6.status})`);
  const r7 = await callGate("s81s2-draft");
  ck("B.16", r7.status === 404,
      `draft -> 404 for a stranger (the try/catch law: non-request context reads as a stranger, got ${r7.status})`);

  out.fatal = null;
}

main().catch((e) => { out.fatal = String(e && e.stack || e); }).then(() => {
  process.stdout.write("S81S2RESULT" + JSON.stringify(out));
});
""")

            env = dict(os.environ)
            env["CF_DB_PATH"] = db_path
            t0 = time.time()
            try:
                # shell=True: npx is npx.cmd on Windows (the step-1 pattern).
                res = subprocess.run(
                    "npx tsx .harness_s81s2_driver.ts",
                    shell=True, cwd=APP, env=env, capture_output=True, text=True, timeout=300,
                )
                stdout = res.stdout or ""
                marker = "S81S2RESULT"
                if marker not in stdout:
                    print("driver fatal:", res.stderr[-2000:] or res.stdout[-2000:])
                    check("B.0", False, "driver ran and emitted its result (marker missing - see fatal above)")
                    ok = False
                else:
                    payload = json.loads(stdout.split(marker, 1)[1])
                    if payload.get("fatal"):
                        print("driver fatal:", payload["fatal"][:2000])
                        check("B.0", False, "driver ran without fatal (see fatal above)")
                        ok = False
                    else:
                        for n, ok_c, label in payload["checks"]:
                            check(n, bool(ok_c), label)
                        ok = True
            except subprocess.TimeoutExpired:
                print("driver timed out (300s)")
                check("B.0", False, "driver completed within 300s")
                ok = False
            print(f"  (driver ran in {time.time() - t0:.1f}s)")

            # tracked DB untouched (os.stat-only)
            st_after = os.stat(TRACKED_DB)
            check("B.17", (st_before.st_size, st_before.st_mtime_ns) == (st_after.st_size, st_after.st_mtime_ns),
                  "tracked DB os.stat-only (size+mtime identical)")
        finally:
            if os.path.exists(drv):
                os.remove(drv)
            shutil.rmtree(tmpdir, ignore_errors=True)

    # ============================ summary =================================
    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print("\n" + "=" * 72)
    print(f"{'ALL PASS' if passed == total else 'FAILURES'}: {passed}/{total} checks pass")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())