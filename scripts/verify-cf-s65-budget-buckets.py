#!/usr/bin/env python3
"""CF-S65 harness: BUDGET BUCKETS (spec GATEWAY-BROKER.md sec 3).

What shipped:
  1. lib/budgets.ts - the bucket model (default 25/75, creator-adjustable
     inside the 0.05..0.95 guardrails), guardrail validation, the derived cap
     state (open / warning at 80% / paused at cap, top-up needed), the read-
     side bucket tag over today's receipts kinds (ONE SOURCE - the gateway
     core CF-S64 writes native tags later), and the ONE SOURCE spend read
     (milestone-bound receipts, never a second spend table).
  2. lib/schema.sql - budget_buckets (EOF-appended, the CF-S77 convention;
     NOT a spine table; milestone_id no-FK + UNIQUE validated at the write).
  3. POST /api/budget (owner law + ONE SOURCE milestone existence law +
     guardrail 400s), GET /api/budget (the check door; honest 404 absence),
     POST /api/budget/topup (the one-click top-up: grows the total, the pause
     clears by construction).

Laws exercised e2e (sandbox: junctionless throwaway copy incl. node_modules
+ a PRE-SEEDED DB + next start on a random port; prod untouched):
  - anonymous: GET unknown 404 (nothing invented), POST 401 (sign-in law)
  - ownership: non-owner POST/topup 403; unknown project 404
  - the milestone law: a milestone in neither the spine nor the ledger 400
    (the X-CF-Milestone ONE SOURCE, never an invented milestone)
  - guardrails: no total 400, zero total 400, planning_share outside
    0.05..0.95 400 (both buckets must exist)
  - set + math: default split 25/75 (100 -> 25.00/75.00), re-set 40/60
  - check: spend read = independent Python math over the seeded receipts
    (planning kind classify=2.00 + bench=1.00; generation 5.00; a zero-cost
    self-hosted run counts as execution runs but adds nothing)
  - pause law: spent 5.00 vs execution cap 4.50 -> paused + top_up
    0.50; top-up +2.00 -> execution cap 6.00 -> warning (util 0.8333) with no
    top-up needed
  - top-up laws: non-positive 400, absent bucket 404, outsider 403
  - regression: GET after top-up carries the grown bucket
  - the tracked DB never opened (size + mtime identical after the run)

SANDBOX RECIPE of record (cf-verify-build-sandbox, adapted to the CURRENT
Next 16.4.5 - recorded in the harness because the recipe's older
junction+turbopack.root trick is dead in this version: turbopack now PANICS
with 'distDirRoot must stay inside the project root' for any root above the
project dir, and a junctioned node_modules resolves outside the inferred
workspace root):
  1. junctionless copytree of app/ (minus .next/.git/*.db/*.log), then a
     multithread robocopy of node_modules - a REAL copy, no link.
  2. the DB is PRE-SEEDED (schema.sql + the three db.ts-lazy tables
     policy_acks/privacy_acks/reports, which the schema.sql does not carry and
     the getDb() drift adds AFTER its reports addCol - on a truly fresh DB the
     init would die at 'no such table: reports'; a pre-seeded DB makes every
     build-time page-data collection a no-op, exactly like prod's DB) and is
     pointed at via CF_DB_PATH for BOTH the build and the server.
  3. npm run build (the gate) then npx next start on a 8891-8899 port.
  4. teardown: tree-kill FIRST (the s13-family law), then rmtree.

Usage:  python scripts/verify-cf-s65-budget-buckets.py
Exit:   0 = all checks pass, 1 = at least one FAIL.
"""
import hashlib
import hmac
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
IS_WIN = os.name == "nt"
DB_REAL = os.path.join(APP, "compute-fund.db")

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))


def read(p):
    with open(p, encoding="utf-8", errors="replace") as f:
        return f.read()


# ============================================================================
# PART A - STATIC CHECKS
# ============================================================================
print("== PART A: static checks ==")

lib = read(os.path.join(APP, "lib", "budgets.ts")).replace("\r\n", "\n")
schema = read(os.path.join(APP, "lib", "schema.sql")).replace("\r\n", "\n")
route = read(os.path.join(APP, "app", "api", "budget", "route.ts")).replace("\r\n", "\n")
topup = read(os.path.join(APP, "app", "api", "budget", "topup", "route.ts")).replace("\r\n", "\n")

check("A1 lib exists: bucket model + validation + cap state + ONE SOURCE spend",
      all(k in lib for k in ["DEFAULT_PLANNING_SHARE", "validateBudget", "capState",
                             "bucketSpendFor", "isPlanningKind", "topUpBudgetBucket",
                             "budgetSummary"]),
      "the lib surface")
check("A2 defaults + guardrails (the creator's split, both buckets must exist)",
      "0.25" in lib and "MIN_PLANNING_SHARE = 0.05" in lib and "MAX_PLANNING_SHARE = 0.95" in lib,
      "default 25/75 inside 0.05..0.95")
check("A3 pause-at-cap derived, never stored (no paused column in the table;"
      " capState computes it from spent >= cap)",
      'state = "paused"' in lib
      and "paused" not in schema.split("CREATE TABLE IF NOT EXISTS budget_buckets", 1)[1],
      "capState derives pause from spent >= cap")
check("A4 ONE SOURCE spend: milestone-bound receipts, zero-cost runs count but add nothing",
      "FROM receipts WHERE project_id = ? AND milestone_id = ?" in lib
      and "isPlanningKind(r.kind)" in lib,
      "no second spend table; the receipt stays the money spine")
check("A5 schema: budget_buckets table (no-FK milestone, UNIQUE one-set-per-milestone)",
      "CREATE TABLE IF NOT EXISTS budget_buckets" in schema
      and "milestone_id   TEXT NOT NULL UNIQUE" in schema
      and "NO\n-- FK clause" in schema.split("budget_buckets")[0].split("-- CF-S65")[-1],
      "schema.sql (the CF-S77 EOF convention)")
check("A6 routes: set/check + top-up doors, owner law + milestone ONE SOURCE + no-store",
      "milestoneIdExistsForProject" in route and "currentUser()" in route
      and '"cache-control": "no-store"' in route
      and "currentUser()" in topup and '"cache-control": "no-store"' in topup
      and "topUpBudgetBucket" in topup,
      "POST/GET /api/budget + POST /api/budget/topup")

# ============================================================================
# PART B - FUNCTIONAL E2E ON THE SANDBOXED SERVER
# ============================================================================
print("\n== PART B: functional e2e (sandbox; prod untouched) ==")

stat_before = os.stat(DB_REAL) if os.path.exists(DB_REAL) else None
SCRATCH = tempfile.mkdtemp(prefix="cf-s65-e2e-")
SANDBOX = os.path.join(SCRATCH, "app")
DBF = os.path.join(SCRATCH, "verify-cf-s65.db")
SECRET = "cf-s65-harness-secret"
PORT = None
server = None
server_log = os.path.join(SCRATCH, "server.log")
build_log = os.path.join(SCRATCH, "build.log")

try:
    # -- B0: the junctionless sandbox (real copy of app/ AND node_modules) -----
    shutil.copytree(
        APP, SANDBOX,
        ignore=shutil.ignore_patterns("node_modules", ".next", ".git", "*.db", "*.db-wal", "*.db-shm", "*.log"),
    )
    rc = subprocess.run(["robocopy", os.path.join(APP, "node_modules"),
                         os.path.join(SANDBOX, "node_modules"),
                         "/E", "/MT:32", "/NFL", "/NDL", "/NJH"],
                        capture_output=True, text=True)
    copy_ok = os.path.isfile(os.path.join(SANDBOX, "node_modules", "next", "package.json"))
    check("B0 junctionless sandbox built (app copy + real node_modules copy)", copy_ok,
          "" if copy_ok else f"robocopy rc={rc.returncode}")
    if not copy_ok:
        print("FATAL: no sandbox - aborting Part B")
        sys.exit(1)

    # -- B0pre: PRE-SEED the throwaway DB (before the build: page-data
    #    collection opens the DB - a complete DB makes every init a no-op,
    #    exactly like prod's DB; a fresh one dies at the lazy tables) ---------
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + \
        f"{datetime.now(timezone.utc).microsecond // 1000:03d}Z"
    db = sqlite3.connect(DBF)
    db.executescript(read(os.path.join(APP, "lib", "schema.sql")))
    # the three getDb()-lazy tables (db.ts creates them AFTER the reports
    # addCol, so a schema.sql-only seed would die at 'no such table: reports')
    db.executescript("""
      CREATE TABLE IF NOT EXISTS policy_acks (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL, version TEXT NOT NULL,
        at TEXT NOT NULL DEFAULT (datetime('now')));
      CREATE TABLE IF NOT EXISTS privacy_acks (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL, version TEXT NOT NULL,
        at TEXT NOT NULL DEFAULT (datetime('now')));
      CREATE TABLE IF NOT EXISTS reports (
        id TEXT PRIMARY KEY, kind TEXT NOT NULL, subject TEXT NOT NULL,
        body TEXT NOT NULL, email TEXT, user_id TEXT, url TEXT,
        status TEXT NOT NULL DEFAULT 'new', at TEXT NOT NULL DEFAULT (datetime('now')));
    """)
    # Activate the lib MODULE-LEVEL DRIFT (parsed from the sources, applied
    # here): on a prod-age DB every lazy CREATE/ALTER no-ops, so build workers
    # never race on concurrent DDL (a DB freshly seeded from schema.sql still
    # triggers them, and two build workers race -> 'SQL logic error'). The
    # seed MUST look like the real DB. The seed stubs EVERY
    # 'CREATE TABLE IF NOT EXISTS' table found in lib code (stacks, curated,
    # reports, ... - the exact column shapes do not matter for these checks;
    # the referenced drift columns are added as TEXT) and applies every
    # 'ALTER TABLE ... ADD COLUMN' pattern as a TEXT column. (The S65 harness
    # docstring carries the sandbox recipe of record.)
    lib_dir = os.path.join(APP, "lib")
    known = {n for n in re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", read(os.path.join(APP, "lib", "schema.sql")))}
    srcs = [read(os.path.join(lib_dir, f)) for f in sorted(os.listdir(lib_dir)) if f.endswith(".ts")]
    stubs = []
    for src in srcs:
        stubs += re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", src)
    db.executescript("".join(
        f"CREATE TABLE IF NOT EXISTS {t} (id TEXT);\n" for t in sorted(set(stubs)) if t not in known))
    # drift columns (db.ts addCol shape + plain 'ALTER TABLE' literals)
    for src in srcs:
        for m in re.finditer(r'addCol\("(\w+)", "(\w+)", "([^"]+)"\)', src):
            try:
                db.execute(f"ALTER TABLE {m.group(1)} ADD COLUMN {m.group(3)}")
            except sqlite3.OperationalError:
                pass  # already present
        for m in re.finditer(r'ALTER TABLE (\w+) ADD COLUMN (\w+)[^"\n]*', src):
            try:
                db.execute(f"ALTER TABLE {m.group(1)} ADD COLUMN {m.group(2)} TEXT")
            except sqlite3.OperationalError:
                pass  # already present
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, role, created_at)"
               " VALUES ('u_s65_owner', 'o@cf-s65.test', 'x$y', 'Owner S65', 'user', ?)", (now,))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, role, created_at)"
               " VALUES ('u_s65_out', 'x@cf-s65.test', 'x$y', 'Outsider S65', 'user', ?)", (now,))
    db.execute(
        "INSERT INTO projects (id, cfq_id, owner_id, slug, name, one_liner, question,"
        " data_inputs, method, deliverable, done_criteria, falsified_by, review_process,"
        " budget_credits, deadline, assumptions, status, created_at)"
        " VALUES ('p_s65', 'CFQ-2026-965', 'u_s65_owner', 'cf-s65-test', 'CF-S65 Test Project',"
        " 'test', 'q', '[]', '[]', 'd', 'dc', 'fb', 'rp', 0.0, '2030-01-01T00:00:00Z', 'as',"
        " 'active', ?)", (now,))
    db.execute(
        "INSERT INTO milestones (id, project_id, title, intent, question_list, budget_claimed,"
        " done_criteria, falsified_by, mark, author_token_id, author_user_id,"
        " author_agent_name, created_at)"
        " VALUES ('msn_s65_1', 'p_s65', 'S65 seeded station', 'intent', '[]', 0, 'dc', '',"
        " 'proposal', NULL, NULL, NULL, ?)", (now,))
    # Milestone-bound receipts: planning kind classify 2.00 + bench 1.00,
    # execution generation 5.00, plus one zero-cost self-hosted run (execution
    # runs +1, cost +0). cfq_id is NOT NULL - the receipts schema requires it.
    for rid, kind, cost in [("rec_s65_p01", "classify", 2.0), ("rec_s65_p02", "bench", 1.0),
                            ("rec_s65_e01", "generation", 5.0), ("rec_s65_e02z", "generation", 0.0)]:
        db.execute("INSERT INTO receipts (id, project_id, cfq_id, ts, model, kind, tokens_in,"
                   " tokens_out, cost_usd, outcome, milestone_id) VALUES (?, 'p_s65',"
                   " 'CFQ-2026-965', ?, 'test-model', ?, 100, 50, ?, 'success', 'msn_s65_1')",
                   (rid, now, kind, cost))
    db.commit()
    print(f"seeded {DBF} (throwaway; tracked DB never opened)")

    # -- B0b: the sandbox build gate ------------------------------------------
    env_build = {**os.environ, "NEXT_TELEMETRY_DISABLED": "1", "CF_DB_PATH": DBF}
    try:
        br = subprocess.run("npm run build", shell=True, cwd=SANDBOX, env=env_build,
                            capture_output=True, text=True, timeout=900)
        build_ok = br.returncode == 0
        build_out = (br.stdout or "") + (br.stderr or "")
    except subprocess.TimeoutExpired:
        build_ok, build_out = False, "TIMEOUT after 900s"
    with open(build_log, "w", encoding="utf-8", errors="replace") as f:
        f.write(build_out)
    if not build_ok:
        # persist the log OUTSIDE the scratch (deleted below) for any post-run read
        keep = os.path.join(os.environ.get("TMPDIR", os.path.dirname(SCRATCH)), "cf-s65-build-keep.log")
        shutil.copyfile(build_log, keep)
        print(f"B0b build FAILED - full log kept at {keep}")
    cause = ""
    ci = build_out.find("[cause]")
    if ci != -1:
        cause = build_out[ci:ci + 260].replace("\n", " ")
    check("B0b sandbox build EXIT=0 (the gate; prod untouched)", build_ok,
          "" if build_ok else cause[:240])
    if not build_ok:
        raise SystemExit(1)

    for p in range(8891, 8900):
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", p))
            PORT = p
            break
        except OSError:
            continue
        finally:
            s.close()
    if PORT is None:
        raise SystemExit("FATAL: no free port in 8891-8899")
    BASE_URL = f"http://127.0.0.1:{PORT}"

    env_srv = {**os.environ, "CF_DB_PATH": DBF, "CF_AUTH_SECRET": SECRET, "NEXT_TELEMETRY_DISABLED": "1"}
    with open(server_log, "w", encoding="utf-8") as lf:
        server = subprocess.Popen(f"npx next start -H 127.0.0.1 -p {PORT}", shell=True, cwd=SANDBOX,
                                  env=env_srv, stdout=lf, stderr=subprocess.STDOUT)
    up = False
    for _ in range(90):
        try:
            urllib.request.urlopen(BASE_URL + "/", timeout=3)
            up = True
            break
        except urllib.error.HTTPError:
            up = True
            break
        except OSError:
            time.sleep(2)
    check("B1 server up on 127.0.0.1:%d (next start, sandbox .next)" % PORT, up,
          "" if up else "no answer within 180s - see " + server_log)
    if not up:
        raise SystemExit(1)

    # warm the lazy DB init
    try:
        urllib.request.urlopen(BASE_URL + "/api/budget?project=p_s65&milestone=msn_s65_1", timeout=15)
    except Exception:
        pass

    def req(method, path, sess, body=None):
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(BASE_URL + path, data=data, method=method)
        r.add_header("content-type", "application/json")
        if sess:
            r.add_header("cookie", sess)
        try:
            with urllib.request.urlopen(r, timeout=30) as resp:
                raw = resp.read().decode()
                return resp.status, (json.loads(raw) if raw else None)
        except urllib.error.HTTPError as e:
            raw = e.read().decode()
            try:
                j = json.loads(raw) if raw else None
            except Exception:
                j = None
            return e.code, j

    def cookie_for(uid):
        expiry = int(time.time() * 1000) + 86_400_000
        payload = f"{uid}.{expiry}"
        sig = hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
        return f"cf_session={payload}.{sig}"

    C_O = cookie_for("u_s65_owner")
    C_X = cookie_for("u_s65_out")

    # -- the honest absences ---------------------------------------------------
    s, j = req("GET", "/api/budget?project=p_s65&milestone=never_a_real_id", None)
    check("B2 anonymous GET unknown milestone 404 (nothing invented)", s == 404, f"{s} {str(j)[:80]}")
    s, _ = req("POST", "/api/budget", None, {"projectId": "p_s65", "milestoneId": "msn_s65_1",
                                             "total_usd": 100})
    check("B3 anonymous POST 401 (sign-in law)", s == 401, f"{s}")

    # -- ownership + milestone laws -------------------------------------------
    s, j = req("POST", "/api/budget", C_X, {"projectId": "p_s65", "milestoneId": "msn_s65_1",
                                            "total_usd": 100})
    check("B4 non-owner POST 403 (only the creator sets its milestones' budgets)",
          s == 403, f"{s} {str(j)[:80]}")
    s, j = req("POST", "/api/budget", C_O, {"projectId": "p_nope", "milestoneId": "msn_s65_1",
                                            "total_usd": 100})
    check("B5 unknown project 404", s == 404, f"{s}")
    s, j = req("POST", "/api/budget", C_O, {"projectId": "p_s65", "milestoneId": "not-in-spine",
                                            "total_usd": 100})
    check("B6 milestone in neither spine nor ledger 400 (the ONE SOURCE binding)",
          s == 400, f"{s} {str(j)[:90]}")

    # -- guardrails ------------------------------------------------------------
    s, j = req("POST", "/api/budget", C_O, {"projectId": "p_s65", "milestoneId": "msn_s65_1"})
    check("B7 no total 400", s == 400, f"{s} {str(j)[:90]}")
    s, j = req("POST", "/api/budget", C_O, {"projectId": "p_s65", "milestoneId": "msn_s65_1",
                                            "total_usd": 0})
    check("B8 zero total 400", s == 400, f"{s}")
    s, j = req("POST", "/api/budget", C_O, {"projectId": "p_s65", "milestoneId": "msn_s65_1",
                                            "total_usd": 100, "planning_share": 1.5})
    check("B9 planning_share outside 0.05..0.95 400 (both buckets must exist)", s == 400, f"{s}")

    # -- set + the split math --------------------------------------------------
    s, j = req("POST", "/api/budget", C_O, {"projectId": "p_s65", "milestoneId": "msn_s65_1",
                                            "total_usd": 100})
    b = (j or {}).get("buckets") or {}
    sp = (b or {}).get("split") or {}
    check("B10 set with the default split: 100 -> planning 25.00 / execution 75.00 (25%/75%)",
          s == 200 and b.get("planning_usd") == 25.0 and b.get("execution_usd") == 75.0
          and sp.get("planning_share") == 0.25 and sp.get("execution_share") == 0.75,
          f"{s} buckets={b} split={sp}")
    s, j = req("POST", "/api/budget", C_O, {"projectId": "p_s65", "milestoneId": "msn_s65_1",
                                            "total_usd": 100, "planning_share": 0.4})
    b = (j or {}).get("buckets") or {}
    check("B11 the split is the creator's: re-set 0.4 -> planning 40.00 / execution 60.00",
          s == 200 and b.get("planning_usd") == 40.0 and b.get("execution_usd") == 60.0,
          f"{s} buckets={b}")

    # -- the check door: spend + cap state -------------------------------------
    s, j = req("GET", "/api/budget?project=p_s65&milestone=msn_s65_1", None)
    spend = (j or {}).get("spend") or {}
    cap = (j or {}).get("cap") or {}
    # independent Python math over the seeded receipts
    check("B12 check: spend read = independent math (planning 3.00 / execution 5.00,"
          " 1 zero-cost run counts in execution runs, never cost)",
          s == 200 and spend.get("planning_usd") == 3.0 and spend.get("execution_usd") == 5.0
          and spend.get("planning_runs") == 2 and spend.get("execution_runs") == 2
          and spend.get("runs") == 4,
          f"{s} spend={spend}")
    check("B13 check: cap state open at util 0.0833 (5.00 of execution cap 60.00),"
          " no top-up needed",
          s == 200 and cap.get("state") == "open" and cap.get("cap_usd") == 60.0
          and cap.get("spent_usd") == 5.0 and cap.get("top_up_needed_usd") == 0
          and abs((cap.get("utilisation") or 0) - 0.0833) < 0.001,
          f"{s} cap={cap}")

    # -- pause-at-cap + one-click top-up ---------------------------------------
    s, j = req("POST", "/api/budget", C_O, {"projectId": "p_s65", "milestoneId": "msn_s65_1",
                                            "total_usd": 6.0, "planning_share": 0.25})
    cap = (j or {}).get("cap") or {}
    check("B14 execution cap 4.50 < spent 5.00 -> PAUSED with top_up 0.50 (no silent burn)",
          s == 200 and cap.get("state") == "paused" and cap.get("cap_usd") == 4.5
          and cap.get("top_up_needed_usd") == 0.5,
          f"{s} cap={cap}")
    s, j = req("POST", "/api/budget/topup", None, {"projectId": "p_s65", "milestoneId": "msn_s65_1",
                                                   "add_usd": 2.0})
    check("B15 anonymous top-up 401", s == 401, f"{s}")
    s, j = req("POST", "/api/budget/topup", C_X, {"projectId": "p_s65", "milestoneId": "msn_s65_1",
                                                  "add_usd": 2.0})
    check("B16 outsider top-up 403", s == 403, f"{s}")
    s, j = req("POST", "/api/budget/topup", C_O, {"projectId": "p_s65", "milestoneId": "no-bucket",
                                                  "add_usd": 2.0})
    check("B17 top-up on absent bucket 404", s == 404, f"{s}")
    s, j = req("POST", "/api/budget/topup", C_O, {"projectId": "p_s65", "milestoneId": "msn_s65_1",
                                                  "add_usd": 0})
    check("B18 non-positive top-up 400", s == 400, f"{s}")
    s, j = req("POST", "/api/budget/topup", C_O, {"projectId": "p_s65", "milestoneId": "msn_s65_1",
                                                  "add_usd": 2.0})
    cap = (j or {}).get("cap") or {}
    b = (j or {}).get("buckets") or {}
    check("B19 top-up +2.00 clears the pause BY CONSTRUCTION: total 8 -> execution cap 6.00,"
          " util 0.8333 -> warning, top_up_needed 0",
          s == 200 and b.get("total_usd") == 8.0 and b.get("execution_usd") == 6.0
          and cap.get("state") == "warning" and cap.get("cap_usd") == 6.0
          and cap.get("top_up_needed_usd") == 0
          and abs((cap.get("utilisation") or 0) - 0.8333) < 0.001,
          f"{s} buckets={b} cap={cap}")

    # -- regression: the check door after the top-up ----------------------------
    s, j = req("GET", "/api/budget?project=p_s65&milestone=msn_s65_1", None)
    b = (j or {}).get("buckets") or {}
    check("B20 regression: GET after the top-up carries the grown bucket (8.00)"
          " + the default split in the payload",
          s == 200 and b.get("total_usd") == 8.0
          and ((j or {}).get("default_split") or {}).get("planning_share") == 0.25,
          f"{s} buckets={b}")

    db.close()
    st = os.stat(DB_REAL)
    check("B21 tracked compute-fund.db untouched (size + mtime identical)"
          if stat_before is not None else "B21 tracked compute-fund.db absent (nothing to touch)",
          stat_before is None or (st.st_size == stat_before.st_size and st.st_mtime == stat_before.st_mtime),
          f"{stat_before.st_size}->{st.st_size}" if stat_before else "no tracked DB file")

finally:
    # tree-kill-first teardown (the s13-family law)
    if server is not None:
        if IS_WIN:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], capture_output=True)
        else:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
    time.sleep(2)
    shutil.rmtree(SCRATCH, ignore_errors=True)
    print("cleanup: server tree-killed; scratch removed")

failed = [n for n, ok, _ in RESULTS if not ok]
print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed"
      + (f" - FAILED: {failed}" if failed else " - ALL PASS"))
sys.exit(1 if failed else 0)
