#!/usr/bin/env python3
"""CF-S68 harness: CREATOR DASHBOARD v1 (the money-lane page).

Spec of record: docs/SPECS/GATEWAY-BROKER.md secs 5/7 - "buckets, metering,
burn-vs-proof, top-ups, key management - the smooth-feel page" + the Gui test
loop (claim -> budget -> key in .env -> work -> close -> receipt -> payout).
The payout law (sec 5): usage is COST; receipts are VALUE; funding releases on
receipts, never on metered usage - the card renders both and names them.

Part A: STATIC - lib/creator-finance.ts (the aggregator: ONE SOURCE per number
- budgets + gateway metering + receipts rollup + key metadata + CF-S84 agent
rows; the store-at-mint key law; no new write path), the route (owner law),
the card (the top-up rides the SHIPPED /api/budget/topup door), the mount.

Part B: FUNCTIONAL e2e on the served app - the S77/S84 hardlink-sandbox
recipe. Seeded: a funded project (demo!=2 donations), a claimed + a delivered
spine station, a budget bucket (10.00, 25/75), milestone-bound receipts, a
scoped key + metering rows (one priced, one unpriced). The harness exercises
the route:
  - the BURN numbers (metered cost exactly the mirror sum + the honest
    unpriced count) vs the PROOF numbers (receipts value + delivered)
  - the bucket payload (25/75 of 10 = 2.50/7.50) + the derived cap state
  - a cap-breach receipt -> PAUSED (no silent burn) -> POST /api/budget/topup
    (the REAL route) -> the state re-reads OPEN with the grown total
  - the agent id per row (CF-S84) + the keys metadata (hashes never ride)
Tracked DB is never opened (stat before==after).

Exit: 0 = ALL PASS, 1 = any FAIL.
"""
import hashlib
import hmac
import json
import os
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

PASS, FAIL, RESULTS = [], [], []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    (PASS if ok else FAIL).append(name)
    print(("PASS  " if ok else "FAIL  ") + name + (("  [" + detail + "]") if detail else ""))


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


# ============================================================================
# PART A - STATIC CHECKS
# ============================================================================
print("== PART A: static checks ==")

cf = read(os.path.join(APP, "lib", "creator-finance.ts"))
check("A1 the aggregator exists and names the payout law",
      os.path.getsize(os.path.join(APP, "lib", "creator-finance.ts")) > 7000
      and "Payout releases on receipt-close" in cf and "funding follows value" in cf.lower(),
      "usage is COST; receipts are VALUE - the card's both-columns law")
check("A2 ONE SOURCE per number (imports, never re-implementations)",
      'from "./budgets"' in cf and 'from "./agent-visibility"' in cf
      and 'projectFundState' in cf and 'milestoneSpendRollup' in cf
      and "gateway_metering" in cf and "budget_buckets" in cf,
      "buckets + metering + receipts + keys + agent rows all read, never computed twice")
check("A3 no new write path: the top-up stays the shipped CF-S65 door",
      "insertReceipt" not in cf and "UPDATE" not in cf.replace("UPDATE, no DELETE", "")
      and 'endpoint: "/api/budget/topup"' in cf,
      "a read-side + surface build - no mutation helper minted here")
check("A4 the key law on the read side: metadata only, hashes never ride the payload",
      "gateway_scoped_keys" in cf and "key_hash" not in cf
      and "only hashes live in the DB" in cf,
      "the raw key was seen ONCE at mint; the dashboard shows label + models")

fr = read(os.path.join(APP, "app", "api", "dashboard", "[slug]", "finance", "route.ts"))
check("A5 the finance route: owner law (401 anon; 404 unknown OR stranger; existence never confirmed)",
      "financeFor(user.id, slug)" in fr and "401" in fr and "404" in fr
      and "Unknown project." in fr,
      "/api/dashboard/[slug]/finance (lib/creator-finance; no number computed in the route)")

card = read(os.path.join(APP, "app", "dashboard", "[slug]", "dashboard-finance-card.tsx"))
check("A6 the card: BURN + PROOF columns labeled, the cap states, TOP UP via the payload door",
      "BURN" in card and "PROOF" in card and "NEAR CAP" in card and "PAUSED AT CAP" in card
      and "TOP UP" in card and "top_up.endpoint" in card and "/api/budget/topup" in card
      and "AGENT" not in card.split("// CF-S68")[0],
      "the top-up button posts where the server payload says, never hardcoded beyond the default")
check("A7 the card renders the agent id per row (CF-S84) + the key management slot",
      "AGENT" in card and "suggested (advisory)" in card.replace("` · suggested (advisory): ", "suggested (advisory) ")
      and "api/gateway/key" in card,
      "rows carry agent + model + LIVE; keys show label + allowlist")
page = read(os.path.join(APP, "app", "dashboard", "[slug]", "page.tsx")).replace("\r\n", "\n")
check("A8 the card is MOUNTED on the creator dashboard page",
      'import { DashboardFinanceCard } from "./dashboard-finance-card"' in page
      and "<DashboardFinanceCard slug={view.project.slug} />" in page,
      "Money lane between milestones and engagement - the smooth-feel placement")

# ============================================================================
# PART B - FUNCTIONAL E2E ON THE SERVED APP
# ============================================================================
print("\n== PART B: functional e2e (junction sandbox; prod untouched) ==")

DB_REAL = os.path.join(APP, "compute-fund.db")
stat_before = os.stat(DB_REAL)

SCRATCH = tempfile.mkdtemp(prefix="cf-s68-e2e-")
SANDBOX = os.path.join(SCRATCH, "app")
DBF = os.path.join(SCRATCH, "verify-cf-s68.db")
SECRET = "***" + "harness-secret"
PORT, server = None, None

try:
    shutil.copytree(APP, SANDBOX,
                    ignore=shutil.ignore_patterns("node_modules", ".next", ".git", "*.db", "*.db-wal", "*.db-shm", "*.log"))
    junc, real_nm = os.path.join(SANDBOX, "node_modules"), os.path.join(APP, "node_modules")

    def _link_copy(src, dst):
        try:
            os.link(src, dst)
        except OSError:
            shutil.copy2(src, dst)

    try:
        shutil.copytree(real_nm, junc, ignore=shutil.ignore_patterns(".cache"), copy_function=_link_copy, symlinks=True)
        check("B0 sandbox built (source copy + hardlinked node_modules)", True)
    except OSError as e:
        check("B0 sandbox built (source copy + hardlinked node_modules)", False, str(e)[:200])
        raise SystemExit(1)

    try:
        br = subprocess.run("npm run build", shell=True, cwd=SANDBOX,
                            env={**os.environ, "NEXT_TELEMETRY_DISABLED": "1"},
                            capture_output=True, text=True, timeout=900)
        build_ok, build_out = br.returncode == 0, (br.stdout or "") + (br.stderr or "")
    except subprocess.TimeoutExpired:
        build_ok, build_out = False, "TIMEOUT after 900s"
    with open(os.path.join(SCRATCH, "build.log"), "w", encoding="utf-8", errors="replace") as f:
        f.write(build_out)
    check("B0b sandbox build EXIT=0 (the gate; prod 8873 untouched)", build_ok, "" if build_ok else build_out.strip()[-500:])
    if not build_ok:
        raise SystemExit(1)

    for p in range(8875, 8890):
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
        raise SystemExit("FATAL: no free port in 8875-8889")
    BASE_URL = f"http://127.0.0.1:{PORT}"

    # -- seed ------------------------------------------------------------------
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{datetime.now(timezone.utc).microsecond // 1000:03d}Z"
    db = sqlite3.connect(DBF)
    db.executescript(read(os.path.join(APP, "lib", "schema.sql")))
    db.execute("INSERT INTO users (id,email,pw_hash,display_name,role,created_at) VALUES (?,?,?,?, 'user', ?)",
               ("u_s68_owner", "o@cf-s68.test", "x$y", "Owner", now))
    db.execute("INSERT INTO users (id,email,pw_hash,display_name,role,created_at) VALUES (?,?,?,?, 'user', ?)",
               ("u_s68_str", "s@cf-s68.test", "x$y", "Stranger", now))
    db.execute("INSERT INTO projects (id,cfq_id,owner_id,slug,name,one_liner,question,data_inputs,method,deliverable,"
               "done_criteria,falsified_by,review_process,budget_credits,deadline,assumptions,status,created_at)"
               " VALUES ('p_s68','CFQ-2026-968','u_s68_owner','cf-s68-test','S68 Test','t','q','[]','gpt-4o','d','dc','fb','rp',0,'2030-01-01T00:00:00Z','as','active',?)", (now,))
    # REAL money in (demo != 2): $20 given
    db.execute("INSERT INTO donations (id,project_id,user_id,amount_cents,tier,demo,stripe_ref,created_at) VALUES ('don_s68','p_s68','u_s68_owner',2000,'100',1,'cs_s68',?)", (now,))
    # the spine: a claimed (budgeted) station + a delivered one + an open one
    for mid, title in [("ms_s68_claimed", "claimed station"), ("ms_s68_deliv", "delivered station"), ("ms_s68_open", "open station")]:
        db.execute("INSERT INTO milestones (id,project_id,title,intent,question_list,budget_claimed,done_criteria,"
                   "falsified_by,mark,author_token_id,author_user_id,author_agent_name,created_at)"
                   " VALUES (?,?,?,?,0,'dc','','',NULL,NULL,NULL,NULL,?)", (mid, "p_s68", title, "intent", now))
        db.execute("INSERT INTO milestone_transitions (id,milestone_id,project_id,transition,from_state,to_state,"
                   "agent_token_id,author_user_id,author_agent_name,ts)"
                   " VALUES (?,?,?,'proposed',NULL,'planned',NULL,NULL,NULL,?)", (f"mtr_{mid}_0", mid, "p_s68", now))
    db.execute("INSERT INTO milestone_transitions (id,milestone_id,project_id,transition,from_state,to_state,"
               "author_user_id,author_agent_name,ts) VALUES ('mtr_s68_c1','ms_s68_claimed','p_s68','claimed','planned','claimed','u_s68_owner','Qwen-4',?)", (now,))
    db.execute("INSERT INTO milestone_transitions (id,milestone_id,project_id,transition,from_state,to_state,"
               "author_user_id,author_agent_name,ts,outcome) VALUES ('mtr_s68_d1','ms_s68_deliv','p_s68','claimed','planned','claimed','u_s68_owner','Qwen-4',?,NULL)", (now,))
    db.execute("INSERT INTO milestone_transitions (id,milestone_id,project_id,transition,from_state,to_state,"
               "author_user_id,author_agent_name,ts,outcome) VALUES ('mtr_s68_d2','ms_s68_deliv','p_s68','closed','claimed','delivered','u_s68_owner','Qwen-4',?,'delivered')", (now,))
    # the claim receipts: 2.50 milestone-bound success value on the delivered station
    db.execute("INSERT INTO receipts (id,project_id,cfq_id,ts,model,kind,tokens_in,tokens_out,cost_usd,outcome,output_hash,"
               "api_key_id,agent_token_id,milestone_id) VALUES ('rcp_s68_1','p_s68','CFQ-2026-968',?,'gpt-4o','generation',1000,2000,2.5,'success',"
               "'milestone:close:ms_s68_deliv',NULL,NULL,'ms_s68_deliv')", (now,))
    # the gateway tables lib/gateway.ts lazily creates at import - seeded here
    # pre-server with the module's own DDL (IF NOT EXISTS; the runtime shape is
    # re-asserted by the lib the moment the server boots).
    db.executescript("""
CREATE TABLE IF NOT EXISTS gateway_scoped_keys (
  id            TEXT PRIMARY KEY,
  project_id    TEXT,
  key_hash      TEXT NOT NULL UNIQUE,
  models        TEXT NOT NULL DEFAULT '[]',
  label         TEXT,
  created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS gateway_metering (
  id            TEXT PRIMARY KEY,
  key_id        TEXT NOT NULL,
  model         TEXT NOT NULL,
  provider      TEXT NOT NULL,
  tokens_in     INTEGER NOT NULL,
  tokens_out    INTEGER NOT NULL,
  rate_input_usd_per_mtok REAL,
  rate_output_usd_per_mtok REAL,
  rate_captured_at TEXT,
  cost_usd      REAL,
  bucket        TEXT NOT NULL,
  milestone_id  TEXT,
  prev_hash     TEXT,
  row_hash      TEXT NOT NULL,
  created_at    TEXT NOT NULL
);
""")
    # a scoped gateway key + metering rows: one priced (1.25 via the mirror row), one unpriced (NULL = honest)
    db.execute("INSERT INTO gateway_scoped_keys (id,project_id,key_hash,models,label,created_at)"
               " VALUES ('gsk_s68','p_s68',?,'[\"gpt-4o\",\"mistral-local\"]','work key',?)", ("cd" * 32, now))
    db.execute("INSERT INTO gateway_metering (id,key_id,model,provider,tokens_in,tokens_out,rate_input_usd_per_mtok,"
               "rate_output_usd_per_mtok,rate_captured_at,cost_usd,bucket,milestone_id,prev_hash,row_hash,created_at)"
               " VALUES ('gwm_s68_a','gsk_s68','gpt-4o','openai',1000,2000,2.5,10.0,'2026-12-27',1.25,'execution','ms_s68_claimed',NULL,'h1',?)", (now,))
    db.execute("INSERT INTO gateway_metering (id,key_id,model,provider,tokens_in,tokens_out,rate_input_usd_per_mtok,"
               "rate_output_usd_per_mtok,rate_captured_at,cost_usd,bucket,milestone_id,prev_hash,row_hash,created_at)"
               " VALUES ('gwm_s68_b','gsk_s68','mistral-local','ollama',100,100,NULL,NULL,NULL,NULL,'planning','ms_s68_claimed','h1','h2',?)", (now,))
    # the BUDGET BUCKET (CF-S65 shape): total 10.00, planning 25% -> exec cap 7.50
    db.execute("INSERT INTO budget_buckets (id,project_id,milestone_id,total_usd,planning_share,created_at,updated_at)"
               " VALUES ('bud_s68','p_s68','ms_s68_claimed',10.0,0.25,?,NULL)", (now,))
    db.commit()
    print(f"seeded {DBF}")

    env_srv = {**os.environ, "CF_DB_PATH": DBF, "CF_AUTH_SECRET": SECRET, "NEXT_TELEMETRY_DISABLED": "1", "STRIPE_SECRET_KEY": ""}
    server_log = os.path.join(SCRATCH, "server.log")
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
    check(f"B1 server up on 127.0.0.1:{PORT} (prod untouched)", up)
    if not up:
        raise SystemExit(1)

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
        return f"cf_session={payload}." + hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()

    C_O, C_S = cookie_for("u_s68_owner"), cookie_for("u_s68_str")
    FIN = "/api/dashboard/cf-s68-test/finance"

    # -- B2: the owner law -------------------------------------------------------
    s, j = req("GET", FIN, None)
    s2, j2 = req("GET", FIN, C_S)
    s3, j3 = req("GET", "/api/dashboard/nope/finance", C_O)
    check("B2 anonymous 401 + stranger 404 + unknown 404 (existence never confirmed to a non-owner)",
          s == 401 and s2 == 404 and s3 == 404, f"{s}/{s2}/{s3}")

    # -- B3: the burn-vs-proof numbers -------------------------------------------
    s, j = req("GET", FIN, C_O)
    b = (j or {}).get("burn") or {}
    pr = (j or {}).get("proof") or {}
    check("B3a the BURN column: metered = 1.25 (the priced row only) + 2 runs with the unpriced counted honestly; the receipts basis 2.50",
          s == 200 and abs(b.get("metered_cost_usd", -1) - 1.25) < 1e-9 and b.get("metered_runs") == 2
          and b.get("unpriced_runs") == 1 and abs(b.get("receipts_cost_usd", -1) - 2.5) < 1e-6,
          json.dumps(b))
    check("B3b the PROOF column: receipts value 2.50 / 1 run / 1 delivered milestone (release rides THIS)",
          abs(pr.get("receipts_value_usd", -1) - 2.5) < 1e-6 and pr.get("receipts_runs") == 1
          and pr.get("delivered_milestones") == 1,
          json.dumps(pr))
    fund = (j or {}).get("fund") or {}
    check("B3c the fund: real money in (given 20.00, demo!=2) - never a market promise",
          abs(fund.get("given", -1) - 20.0) < 1e-6 and fund.get("available", 0) <= fund.get("given", 0),
          json.dumps(fund))
    keys = (j or {}).get("keys") or []
    check("B3d key management read: the scoped key's label + allowlist ride, the hash never does",
          len(keys) == 1 and keys[0].get("label") == "work key" and keys[0].get("models") == ["gpt-4o", "mistral-local"]
          and "key_hash" not in json.dumps(keys),
          json.dumps(keys))

    # -- B4: the bucket payload + the derived cap state ---------------------------
    rows = {r["id"]: r for r in (j or {}).get("rows", [])}
    row = rows.get("ms_s68_claimed") or {}
    bkt = row.get("budget") or {}
    cap = bkt.get("cap") or {}
    check("B4a the bucket: 25/75 of 10.00 (planning 2.50 / exec cap 7.50) with the spend + cap state in ONE payload; the bucket spend reads the RECEIPTS basis (no metering mix-in)",
          abs((bkt.get("buckets") or {}).get("planning_usd", -1) - 2.5) < 1e-6
          and abs((bkt.get("buckets") or {}).get("execution_usd", -1) - 7.5) < 1e-6
          and abs((bkt.get("spend") or {}).get("execution_usd", -1)) < 1e-9
          and cap.get("state") == "open" and abs(cap.get("cap_usd", -1) - 7.5) < 1e-6,
          json.dumps(cap))
    check("B4b the agent id per row (CF-S84 ONE SOURCE): the claimed row carries AGENT Qwen-4; the unbudgeted row stays honest",
          (row.get("worker") or {}).get("agent_name") == "Qwen-4"
          and (rows.get("ms_s68_open") or {}).get("budget") is None,
          json.dumps(rows.get("ms_s68_claimed", {}).get("worker")))
    check("B4c the top-up door is named, not hardcoded drift",
          (j or {}).get("top_up", {}).get("endpoint") == "/api/budget/topup",
          json.dumps((j or {}).get("top_up", {}).get("endpoint")))

    # -- B5: the cap breach -> PAUSED -> the top-up clears it ----------------------
    # Push the exec bucket over its 7.50 cap with a milestone-bound receipt.
    c = sqlite3.connect(DBF)
    c.execute("INSERT INTO receipts (id,project_id,cfq_id,ts,model,kind,tokens_in,tokens_out,cost_usd,outcome,output_hash,"
              "api_key_id,agent_token_id,milestone_id) VALUES ('rcp_s68_breach','p_s68','CFQ-2026-968',?,'gpt-4o','generation',5000,6000,7.5,'success',"
              "'milestone:note:ms_s68_claimed',NULL,NULL,'ms_s68_claimed')", (now,))
    c.commit()
    c.close()
    s, j = req("GET", FIN, C_O)
    rows = {r["id"]: r for r in (j or {}).get("rows", [])}
    cap2 = ((rows.get("ms_s68_claimed") or {}).get("budget") or {}).get("cap") or {}
    check("B5a the cap is DERIVED, never stored: spend >= cap reads PAUSED (the no-silent-burn law)",
          cap2.get("state") == "paused" and abs(cap2.get("spent_usd", -1) - 7.5) < 1e-6
          and "top up" in (cap2.get("note") or "").lower(),
          json.dumps(cap2))
    s, j = req("POST", "/api/budget/topup", C_O,
               body={"projectId": "p_s68", "milestoneId": "ms_s68_claimed", "add_usd": 3.0})
    check("B5b the top-up door (the SHIPPED CF-S65 route): 200, the total grows to 13.00",
          s == 200 and (j or {}).get("ok") is True
          and abs(((j or {}).get("buckets") or {}).get("total_usd", -1) - 13.0) < 1e-6,
          f"{s} " + json.dumps((j or {}).get("buckets")))
    s, j = req("GET", FIN, C_O)
    rows = {r["id"]: r for r in (j or {}).get("rows", [])}
    cap3 = ((rows.get("ms_s68_claimed") or {}).get("budget") or {}).get("cap") or {}
    check("B5c the pause CLEARS on the top-up (derived state re-read; remaining > 0 again)",
          cap3.get("state") == "open" and abs(cap3.get("cap_usd", -1) - 9.75) < 1e-6
          and abs(cap3.get("remaining_usd", -1) - 2.25) < 1e-6
          and abs(cap3.get("spent_usd", -1) - 7.5) < 1e-6,
          json.dumps(cap3))
    s, j = req("POST", "/api/budget/topup", C_S, body={"projectId": "p_s68", "milestoneId": "ms_s68_claimed", "add_usd": 1.0})
    check("B5d the top-up is owner-gated (a stranger's coin never moves a bucket)",
          s == 403, str(s))

except SystemExit:
    raise
except Exception as e:
    check("B harness body", False, repr(e)[:300])
finally:
    if server is not None:
        try:
            subprocess.run(f"taskkill /PID {server.pid} /T /F", shell=True, capture_output=True)
        except Exception:
            pass
        time.sleep(1)
    shutil.rmtree(SCRATCH, ignore_errors=True)

check("B6 tracked DB stat-untouched (size+mtime)",
      (os.stat(DB_REAL).st_size, os.stat(DB_REAL).st_mtime) == (stat_before.st_size, stat_before.st_mtime))

ok = all(r[1] for r in RESULTS)
print(f"\n{'ALL PASS' if ok else 'FAILURES'}: {len(PASS)}/{len(RESULTS)} checks pass")
sys.exit(0 if ok else 1)
