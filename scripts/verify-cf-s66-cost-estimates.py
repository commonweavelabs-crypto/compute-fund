#!/usr/bin/env python3
"""CF-S66 harness: COST-ESTIMATION ENGINE (spec GATEWAY-BROKER.md sec 5-6).

What shipped:
  1. lib/cost-estimates.ts - the mirrored PROVIDER_PUBLISHED-RATES table (each
     entry: provider + $/Mtok in/out + capture date, the 3.1 metering basis;
     no aggregator in the loop), the mirror estimate function, the suggested
     split from the metered receipts corpus (cost-proportional planning-kind
     share; the CF-S65 tag is the ONE SOURCE mapping), per-kind medians, the
     expected-cost estimate (mirror when model+shape are given, else the
     kind's corpus median, else an honest null) - and the HONEST fallback:
     a thin/empty corpus returns the default 25/75 with its name on it.
  2. GET /api/cost-estimates - the open read door (public, aggregates-only;
     optional project/window_days/kind/model/tokens_in/tokens_out params).

Laws exercised e2e (sandbox: junctionless throwaway copy incl. a real
node_modules copy + a PRE-SEEDED DB + next start on a random port; prod
untouched - the sandbox-recipe of record is recorded in the S65 harness
docstring: Next 16.4.5 panics on junction + turbopack.root, and a fresh DB
dies at the lazy reports table):
  - the pricing table: every entry carries provider + captured_at + finite
    rates; at least 3 providers named; the resync law is stated
  - the mirror math: gpt-4o 100k in + 200k out -> exactly 2.25 USD
    (2.50*0.1 + 10.00*0.2), independent Python math
  - an unknown model NEVER gets a guessed price (mirror null + honest note)
  - the suggested split from a SEEDED corpus = independent Python math
    (classify 3.00 + bench 1.50 planning vs generation 10.50 total -> share 0.3)
  - the honest fallback: a project with NO receipts -> source fallback_default
    planning 0.25 + the note names the corpus empty
  - kind medians present, empty kinds carry honest nulls (never zeros posing
    as data)
  - anonymous public read 200 (open data)
  - the tracked DB never opened (size + mtime identical after the run)

Usage:  python scripts/verify-cf-s66-cost-estimates.py
Exit:   0 = all checks pass, 1 = at least one FAIL.
"""
import hashlib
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


def winpath(p):
    return p if IS_WIN else p


# ============================================================================
# PART A - STATIC CHECKS
# ============================================================================
print("== PART A: static checks ==")

lib = read(os.path.join(APP, "lib", "cost-estimates.ts")).replace("\r\n", "\n")
route = read(os.path.join(APP, "app", "api", "cost-estimates", "route.ts")).replace("\r\n", "\n")
budgets = read(os.path.join(APP, "lib", "budgets.ts")).replace("\r\n", "\n")

check("A1 lib surface: mirror table + suggestion + medians + expected cost",
      all(k in lib for k in ["PROVIDER_RATES", "rateFor", "estimateFromRate",
                             "suggestedSplit", "kindMedians", "expectedCost", "RESYNC_LAW"]),
      "the engine's surface")
check("A2 the 3.1 metering basis: every rate entry carries provider + captured_at",
      "provider:" in lib and "captured_at:" in lib and "input_usd_per_mtok" in lib
      and "output_usd_per_mtok" in lib,
      "a small table of provider published rates + capture dates")
check("A3 the resync law is stated (capture date + quarterly re-sync)",
      "Quarterly re-sync" in lib and "captured_at" in lib,
      "GATEWAY-BROKER.md 3.1")
check("A4 the honest fallback: thin corpus -> the DEFAULT split, named (never a guess)",
      "fallback_default" in lib and "MIN_CORPUS_RUNS" in lib
      and "honest fallback" in lib,
      "sec 3 default 25/75 with the corpus count stated")
check("A5 ONE SOURCE: the split reads the CF-S65 bucket tag, the corpus reads the receipts",
      'from "./budgets"' in lib and "isPlanningKind" in lib
      and "FROM receipts" in lib and "milestone_id IS NOT NULL" in lib
      and "cost_usd > 0" in lib,
      "the receipts stay the money spine; cash-metered only (the CF-S24 law)")
check("A6 unknown model -> null (never a guessed price); medians carry honest nulls",
      "return null;" in lib and "median_usd_per_mtok: null" in lib and "median_cost_usd: null" in lib,
      "the honest absence over both bases")
check("A7 route: public no-store door + the aggregates law in the payload",
      '"cache-control": "no-store"' in route and "D5 aggregates law" in route
      and "suggestedSplit" in route and "PROVIDER_RATES" in route,
      "GET /api/cost-estimates")

# ============================================================================
# PART B - FUNCTIONAL E2E ON THE SANDBOXED SERVER
# ============================================================================
print("\n== PART B: functional e2e (sandbox; prod untouched) ==")

stat_before = os.stat(DB_REAL) if os.path.exists(DB_REAL) else None
SCRATCH = tempfile.mkdtemp(prefix="cf-s66-e2e-")
SANDBOX = os.path.join(SCRATCH, "app")
DBF = os.path.join(SCRATCH, "verify-cf-s66.db")
SECRET = "cf-s66-harness-secret"
PORT = None
server = None
server_log = os.path.join(SCRATCH, "server.log")
build_log = os.path.join(SCRATCH, "build.log")

try:
    shutil.copytree(
        APP, SANDBOX,
        ignore=shutil.ignore_patterns("node_modules", ".next", ".git", "*.db", "*.db-wal", "*.db-shm", "*.log"))
    rc = subprocess.run(["robocopy", os.path.join(APP, "node_modules"),
                         os.path.join(SANDBOX, "node_modules"),
                         "/E", "/MT:32", "/NFL", "/NDL", "/NJH"],
                        capture_output=True, text=True)
    copy_ok = os.path.isfile(os.path.join(SANDBOX, "node_modules", "next", "package.json"))
    if not copy_ok:
        print(f"FATAL: node_modules copy failed (robocopy rc={rc.returncode}) - aborting Part B")
        sys.exit(1)

    # -- seed a throwaway DB from schema.sql (pre-server law) ------------------
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + \
        f"{datetime.now(timezone.utc).microsecond // 1000:03d}Z"
    db = sqlite3.connect(DBF)
    db.executescript(read(os.path.join(APP, "lib", "schema.sql")))
    # the three getDb()-lazy tables (db.ts creates them AFTER the reports
    # addCol - a schema.sql-only seed would die at 'no such table: reports')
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
               " VALUES ('u_s66', 'o@cf-s66.test', 'x$y', 'Owner S66', 'user', ?)", (now,))
    db.execute(
        "INSERT INTO projects (id, cfq_id, owner_id, slug, name, one_liner, question,"
        " data_inputs, method, deliverable, done_criteria, falsified_by, review_process,"
        " budget_credits, deadline, assumptions, status, created_at)"
        " VALUES ('p_s66', 'CFQ-2026-966', 'u_s66', 'cf-s66-test', 'CF-S66 Test Project',"
        " 'test', 'q', '[]', '[]', 'd', 'dc', 'fb', 'rp', 0.0, '2030-01-01T00:00:00Z', 'as',"
        " 'active', ?)", (now,))
    db.execute(
        "INSERT INTO projects (id, cfq_id, owner_id, slug, name, one_liner, question,"
        " data_inputs, method, deliverable, done_criteria, falsified_by, review_process,"
        " budget_credits, deadline, assumptions, status, created_at)"
        " VALUES ('p_s66_empty', 'CFQ-2026-967', 'u_s66', 'cf-s66-empty', 'CF-S66 Empty Project',"
        " 'test', 'q', '[]', '[]', 'd', 'dc', 'fb', 'rp', 0.0, '2030-01-01T00:00:00Z', 'as',"
        " 'active', ?)", (now,))
    db.execute(
        "INSERT INTO milestones (id, project_id, title, intent, question_list, budget_claimed,"
        " done_criteria, falsified_by, mark, author_token_id, author_user_id,"
        " author_agent_name, created_at)"
        " VALUES ('msn_s66_1', 'p_s66', 'S66 seeded station', 'intent', '[]', 0, 'dc', '',"
        " 'proposal', NULL, NULL, NULL, ?)", (now,))
    # The corpus for p_s66 (cash-metered, milestone-bound): planning 3.00 + 1.50,
    # generation 10.50 -> cost-proportional planning share 4.5/15 = 0.30.
    for rid, kind, cost, tin in [("rec_s66_p1", "classify", 3.0, 200000),
                                 ("rec_s66_p2", "bench", 1.5, 150000),
                                 ("rec_s66_e1", "generation", 10.5, 400000),
                                 ("rec_s66_z", "generation", 0.0, 500000),  # zero-cost: excluded
                                 ("rec_s66_u", "classify", 2.0, 100000)]:   # unbound: excluded
        msid = "msn_s66_1" if rid != "rec_s66_u" else None
        db.execute("INSERT INTO receipts (id, project_id, cfq_id, ts, model, kind, tokens_in,"
                   " tokens_out, cost_usd, outcome, milestone_id) VALUES (?, 'p_s66',"
                   " 'CFQ-2026-966', ?, 'test-model', ?, 100, 50, ?, 'success', ?)",
                   (rid, now, kind, cost, msid))
    db.commit()
    print(f"seeded {DBF} (throwaway; tracked DB never opened)")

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
        keep = os.path.join(os.environ.get("TMPDIR", os.path.dirname(SCRATCH)), "cf-s66-build-keep.log")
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

    for p in range(8881, 8890):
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
        raise SystemExit("FATAL: no free port in 8881-8889")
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

    def get(path):
        try:
            with urllib.request.urlopen(BASE_URL + path, timeout=30) as resp:
                raw = resp.read().decode()
                return resp.status, (json.loads(raw) if raw else None)
        except urllib.error.HTTPError as e:
            raw = e.read().decode()
            try:
                j = json.loads(raw) if raw else None
            except Exception:
                j = None
            return e.code, j

    # -- the pricing table (public, aggregates only) ---------------------------
    s, j = get("/api/cost-estimates")
    table = ((j or {}).get("billing_basis") or {}).get("pricing_table") or []
    provs = sorted({e.get("provider") for e in table}) if table else []
    ok_table = bool(table) and all(
        e.get("provider") and e.get("captured_at")
        and isinstance(e.get("input_usd_per_mtok"), (int, float))
        and isinstance(e.get("output_usd_per_mtok"), (int, float)) and e["input_usd_per_mtok"] >= 0
        and e["output_usd_per_mtok"] >= 0 and e.get("model") for e in table)
    check("B2 anonymous public read 200; the pricing table: every entry provider +"
          " captured_at + rates, >=3 providers", s == 200 and ok_table and len(provs) >= 3,
          f"{s} providers={provs}")
    check("B3 the metering basis + resync law in the payload",
          s == 200 and "mirror_provider_published_rates" in str(((j or {}).get("billing_basis") or {}).get("basis"))
          and "Quarterly re-sync" in str(((j or {}).get("billing_basis") or {}).get("resync")),
          "GATEWAY-BROKER.md 3.1")

    # -- the suggested split: independent Python math over the seeded corpus ---
    ss = (j or {}).get("suggested_split") or {}
    # seeded: planning 3.00 + 1.50 (classify + bench), generation 10.50 -> 4.5/15
    check("B4 suggested split = the corpus's cost-proportional planning share"
          " (4.50/15.00 -> 0.30), source corpus + runs count",
          ss.get("source") == "corpus" and abs((ss.get("planning_share") or 0) - 0.3) < 1e-6
          and ss.get("corpus_runs") == 3 and ss.get("corpus_planning_usd") == 4.5
          and ss.get("corpus_total_usd") == 15.0,
          f"{ss}")

    # -- the honest fallback ----------------------------------------------------
    s2, j2 = get("/api/cost-estimates?project=p_s66_empty")
    ss2 = (j2 or {}).get("suggested_split") or {}
    check("B5 empty corpus -> fallback_default at the sec-3 default (0.25/0.75),"
          " the note names the thin corpus (never invented data)",
          s2 == 200 and ss2.get("source") == "fallback_default"
          and ss2.get("planning_share") == 0.25 and ss2.get("execution_share") == 0.75
          and ss2.get("corpus_runs") == 0 and "fallback" in str(ss2.get("note", "")).lower(),
          f"{s2} {ss2}")

    # -- per-kind medians: real values + honest nulls --------------------------
    km = {m.get("kind"): m for m in ((j or {}).get("kind_medians") or [])}
    gen = km.get("generation") or {}
    check("B6 generation median = independent math (single cash run 10.50;"
          " zero-cost excluded), 1 run",
          gen.get("runs") == 1 and gen.get("median_cost_usd") == 10.5,
          f"gen={gen}")
    ops = km.get("ops") or {}
    check("B7 a kind with no corpus carries honest nulls (never zeros posing as data)",
          ops.get("runs") == 0 and ops.get("median_cost_usd") is None
          and ops.get("median_usd_per_mtok") is None,
          f"ops={ops}")

    # -- the expected cost: mirror + corpus lanes -------------------------------
    s3, j3 = get("/api/cost-estimates?kind=generation&model=gpt-4o&tokens_in=100000&tokens_out=200000")
    ec = (j3 or {}).get("expected_cost") or {}
    # mirror law: 2.50 * 0.1 + 10.00 * 0.2 = 2.25 (independent Python math)
    check("B8 mirror estimate: gpt-4o 100k in + 200k out -> exactly 2.25 USD"
          " (2.50*0.1 + 10.00*0.2, independent math), source pricing_mirror",
          s3 == 200 and ec.get("source") == "pricing_mirror" and ec.get("mirror_usd") == 2.25
          and ec.get("expected_usd") == 2.25,
          f"{ec}")
    s4, j4 = get("/api/cost-estimates?kind=generation&model=neverheardof-this-model&tokens_in=1000&tokens_out=1000")
    ec4 = (j4 or {}).get("expected_cost") or {}
    # no mirrored rate: the kind's corpus median takes over (10.50)
    check("B9 unknown model: NO mirrored rate - the estimate falls to the kind's"
          " corpus median (10.50), never a guessed price",
          s4 == 200 and ec4.get("mirror_usd") is None and ec4.get("source") == "corpus_median"
          and ec4.get("expected_usd") == 10.5 and "mirror" in str(ec4.get("note", "")).lower(),
          f"{ec4}")
    s5, j5 = get("/api/cost-estimates?kind=ops&model=neverheardof-this-model&tokens_in=1000&tokens_out=1000&project=p_s66_empty")
    ec5 = (j5 or {}).get("expected_cost") or {}
    check("B10 no mirror + no corpus -> expected_usd null + the honest-absence note",
          s5 == 200 and ec5.get("expected_usd") is None and ec5.get("source") == "none"
          and "No basis" in str(ec5.get("note", "")),
          f"{ec5}")

    db.close()
    st = os.stat(DB_REAL)
    check("B11 tracked compute-fund.db untouched (size + mtime identical)"
          if stat_before is not None else "B11 tracked compute-fund.db absent (nothing to touch)",
          stat_before is None or (st.st_size == stat_before.st_size and st.st_mtime == stat_before.st_mtime),
          f"{stat_before.st_size}->{st.st_size}" if stat_before else "no tracked DB file")

finally:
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
