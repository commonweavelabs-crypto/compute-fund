#!/usr/bin/env python3
"""CF-S22 step 1 harness - THE ADVERSARIAL PASS: cannot forge or fake on the
agent protocol. Runs the checks programmatically, never printed, tracked DB
os.stat only, throwaway copy via CF_DB_PATH, dev server on a swept port,
forged cf_session cookies via CF_AUTH_SECRET (the family's proven pattern,
verbatim from verify-cf-s48), tree-kill + precise sweep + patient deletion
cleanup. NOT deployed - deploy = coordinator lane.

The seven attempts of the row, each 4XX or structurally impossible:
  (a) fake milestones          -> check 2
  (b) fake receipts            -> check 3
  (c) editing closed milestones-> checks 4 + 5
  (d) cross-project escalation -> check 6
  (e) revoked-token replays    -> check 7
  (f) direct UPDATE/DELETE on
      the transition spine     -> check 5 (DB-level triggers, the CF-S22 upgrade)
  (g) receipt-without-write
      races                    -> check 8
Checks (0-12):
  0  static law (source): the db.ts trigger block + the placement law (no
     CREATE TRIGGER in schema.sql - the harness-seed collision law) + the sole
     INSERT INTO receipts call site + the zero-mutation grep on the spine
  1  server up + the six CF-S22 triggers created on the copy (the app
     bootstrap - db.ts init, after the guarded rebuilds)
  2  fake milestones: no token 401 / forged-shape unknown 401 / no propose
     scope 403 / missing slug 400 / unknown slug 404 / honeypot fake-200 +
     the whole battery wrote NOTHING (spine counts unchanged)
  3  fake receipts: body-injected receipt fields (kind/cost_usd/output_hash/
     model/tokens) NEVER ride - the receipt carries the server law
  4  editing closed milestones: claim-after-close 409 + close-after-close 409
     (the state law names the rule)
  5  raw SQL on the spine = trigger ABORT (UPDATE/DELETE on
     milestone_transitions, milestones, receipts) + spine counts unchanged
  6  cross-project token escalation: 403 one-project law both directions +
     ownership-safe 404 on the foreign milestone id
  7  revoked-token replays: 401 naming revoked + re-revoke 409 + the token
     row survives with revoked_at (the audit law - rows are never deleted)
  8  receipt-without-write races: concurrent double-close = exactly ONE 200 +
     one 409 (withProjectWriteLock serializes); M2 spine 3/3
  9  global forgery invariant: the spine carries the successful verbs only
     (7 transitions / 7 receipts - no 4XX ever wrote a row)
  10 ledger claim row: CF-S22 carries the Quinn claim note (status cell
     parsed precisely: 'in progress' at build, 'done' after the flip - the
     check must survive the DONE flip so the next step's regression run
     never inherits fresh point-in-time drift - the s53/D-TAKEDOWN lesson)
  11 cleanup verified (copy + sidecars + server log deleted, no leftovers)
  12 tracked DB untouched (size + mtime)
"""
import hashlib
import hmac
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
DB_TRACKED = os.path.join(APP, "compute-fund.db")
DB_COPY = os.path.join(APP, "cf-verify-cfs22.db")
SERVER_LOG = os.path.join(ROOT, f"verify-s22-{int(time.time())}.log")
SCHEMA_SQL = os.path.join(APP, "lib", "schema.sql")
DB_TS = os.path.join(APP, "lib", "db.ts")
LEDGER_MD = os.path.join(ROOT, "docs", "MILESTONES.md")

U_OWNER = "u_e2e_cfs22_owner"
OWNER_NAME = "E2E Cfs22 Owner"
P1_ID = "prj_cfs22_one"
P1_SLUG = "e2e-cfs22-one"
P2_ID = "prj_cfs22_two"
P2_SLUG = "e2e-cfs22-two"
P1_CFQ = "CFQ-2026-99922"
P2_CFQ = "CFQ-2026-99923"
PROOF_URL = "https://github.com/commonweavelabs-crypto/compute-fund/commit/0000000"

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (("  | " + detail) if detail else ""))


def pick_port(lo=3330, hi=3390):
    for p in range(lo, hi):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.3)
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    raise SystemExit("no free port in sweep")


PORT = pick_port()
BASE_URL = f"http://127.0.0.1:{PORT}"


def http_req(method, url, headers=None, raw_body=None, timeout=120):
    data = raw_body.encode() if raw_body is not None else None
    r = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:  # connection refused etc.
        return 0, str(e)


def js(body):
    try:
        return json.loads(body)
    except Exception:
        return None


def req(method, path, cookie=None, payload=None, extra_headers=None, timeout=90):
    headers = {"Content-Type": "application/json"}
    if extra_headers:
        headers.update(extra_headers)
    if cookie:
        headers["Cookie"] = f"cf_session={cookie}"
    raw = json.dumps(payload) if payload is not None else None
    return http_req(method, BASE_URL + path, headers=headers, raw_body=raw, timeout=timeout)


def bearer(tok):
    return {"Authorization": f"Bearer {tok}"}


def auth_secret():
    """CF_AUTH_SECRET from app/.env.local if present, else the dev default
    (the family's proven functions, verbatim from verify-cf-s48/s51)."""
    env_file = os.path.join(APP, ".env.local")
    try:
        with open(env_file, "r", encoding="utf-8") as f:
            for line in f:
                m = re.match(r"^CF_AUTH_SECRET=(.*)$", line.strip())
                if m:
                    v = m.group(1).strip().strip('"').strip("'")
                    if v:
                        return v
    except OSError:
        pass
    return "dev-only-rotate-me"


def token_for(uid, secret):
    expiry = int(time.time() * 1000) + 30 * 86400 * 1000
    payload = f"{uid}.{expiry}"
    sig = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def insert_fill(db, table, row):
    """INSERT with the generic NOT NULL fill (PRAGMA table_info; NOT NULL, no
    default, not supplied -> '0'). The family's seed pattern."""
    cols = db.execute(f"PRAGMA table_info({table})").fetchall()
    for c in cols:
        name, notnull, dflt, pk = c[1], c[3], c[4], c[5]
        if notnull and not pk and name not in row and dflt is None:
            row[name] = "0"
    keys = list(row.keys())
    db.execute(
        f"INSERT INTO {table} ({','.join(keys)}) VALUES ({','.join('?' * len(keys))})",
        [row[k] for k in keys],
    )


def mint(cookie, project_id, agent_name, scopes):
    s, body = req("POST", "/api/agents", cookie=cookie,
                  payload={"projectId": project_id, "agentName": agent_name, "scopes": scopes})
    return s, js(body) or {}


def propose(tok, slug, title, extra=None):
    payload = {"slug": slug, "title": title, "intent": "E2E s22 adversarial fixture station",
               "done_criteria": "the harness proves the law"}
    if extra:
        payload.update(extra)
    return req("POST", "/api/agent/propose", extra_headers=bearer(tok), payload=payload)


def claim(tok, slug, mid):
    return req("POST", "/api/agent/claim", extra_headers=bearer(tok),
               payload={"slug": slug, "milestone_id": mid})


def close(tok, slug, mid, proof=PROOF_URL, outcome="delivered", extra=None):
    payload = {"slug": slug, "milestone_id": mid, "proof_url": proof,
               "outcome": outcome, "work_notes": "E2E s22 adversarial close"}
    if extra:
        payload.update(extra)
    return req("POST", "/api/agent/close", extra_headers=bearer(tok), payload=payload)


def spine_counts(db):
    """(transitions, receipts, milestones) over the fixture projects."""
    t = db.execute("SELECT COUNT(*) FROM milestone_transitions WHERE project_id IN (?, ?)",
                   (P1_ID, P2_ID)).fetchone()[0]
    r = db.execute("SELECT COUNT(*) FROM receipts WHERE project_id IN (?, ?)",
                   (P1_ID, P2_ID)).fetchone()[0]
    m = db.execute("SELECT COUNT(*) FROM milestones WHERE project_id IN (?, ?)",
                   (P1_ID, P2_ID)).fetchone()[0]
    return t, r, m


def main():
    import sqlite3

    tracked_before = os.stat(DB_TRACKED)
    snap_before = (tracked_before.st_size, tracked_before.st_mtime_ns)

    # ------------------------------------------------- 0: static law (source)
    def read(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                return f.read()
        except OSError:
            return ""

    db_src = read(DB_TS)
    schema_src = read(SCHEMA_SQL)
    trigger_block = (
        'trg_${t}_no_update' in db_src
        and 'trg_${t}_no_delete' in db_src
        and "RAISE(ABORT" in db_src
        and '"receipts", "milestone_transitions", "milestones"' in db_src
    )
    placement_law = "CREATE TRIGGER" not in schema_src  # the seed-collision law of record
    insert_sites = db_src.count("INSERT INTO receipts")
    # zero-mutation grep: no app code UPDATEs/DELETEs the three spine tables
    import glob as globmod
    mutation_hits = []
    spine_re = re.compile(r"(UPDATE|DELETE\s+FROM)\s+(receipts|milestone_transitions|milestones)\b", re.IGNORECASE)
    for pat in (os.path.join(APP, "lib", "*.ts"), os.path.join(APP, "app", "**", "*.tsx"),
                os.path.join(APP, "app", "**", "*.ts")):
        for f in globmod.glob(pat, recursive=True):
            try:
                src = open(f, "r", encoding="utf-8").read()
            except OSError:
                continue
            if spine_re.search(src):
                mutation_hits.append(os.path.basename(f))
    static_ok = trigger_block and placement_law and insert_sites == 1 and not mutation_hits
    check("0 static law: db.ts trigger block + placement law + sole receipt insert + zero-mutation grep",
          static_ok, f"triggers={trigger_block} placement={placement_law} inserts={insert_sites} mutations={mutation_hits}")

    # ------------------------------------------- throwaway copy + seed (PRE-server)
    shutil.copy2(DB_TRACKED, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA busy_timeout = 5000")

    db.execute("DELETE FROM users WHERE id = ?", (U_OWNER,))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, avatar_path) VALUES (?, ?, ?, ?, ?)",
               (U_OWNER, f"{U_OWNER}@example.com", "scrypt$placeholder", OWNER_NAME, None))
    db.execute("DELETE FROM projects WHERE id IN (?, ?)", (P1_ID, P2_ID))
    insert_fill(db, "projects", {
        "id": P1_ID, "slug": P1_SLUG, "name": "E2E s22 one", "status": "active",
        "owner_id": U_OWNER, "claimed": 1, "cfq_id": P1_CFQ,
    })
    insert_fill(db, "projects", {
        "id": P2_ID, "slug": P2_SLUG, "name": "E2E s22 two", "status": "active",
        "owner_id": U_OWNER, "claimed": 1, "cfq_id": P2_CFQ,
    })
    db.commit()

    secret = auth_secret()
    cookie_owner = token_for(U_OWNER, secret)

    # ----------------------------------------------------- start server
    server = subprocess.Popen(
        f"npm run dev -- -p {PORT}",
        shell=True, cwd=APP,
        env={**os.environ, "CF_DB_PATH": DB_COPY},
        stdout=open(SERVER_LOG, "w"),
        stderr=subprocess.STDOUT,
    )
    leftovers = ["server-never-verified"]
    try:
        # 1: server up + the six triggers landed on the copy (the app bootstrap)
        up = False
        for _ in range(120):
            try:
                s, _ = http_req("GET", BASE_URL + f"/api/dashboard/{P1_SLUG}", timeout=10)
                if s in (200, 401, 404):
                    up = True
                    break
            except Exception:
                pass
            time.sleep(1)
        trig_names = {r[0] for r in db.execute(
            "SELECT name FROM sqlite_master WHERE type='trigger'").fetchall()} if up else set()
        expected_trigs = {f"trg_{t}_{op}" for t in ("receipts", "milestone_transitions", "milestones")
                          for op in ("no_update", "no_delete")}
        check("1 server up + the six CF-S22 triggers created on the copy (app bootstrap)",
              up and expected_trigs <= trig_names,
              f"up={up} missing={sorted(expected_trigs - trig_names)}")
        if not up:
            print("server never came up - aborting remaining checks")
            with open(SERVER_LOG, "r", encoding="utf-8", errors="replace") as f:
                print("".join(f.readlines()[-15:]))
            raise SystemExit(1)

        # mint the tokens (owner door; the mint response carries no row id -
        # the revoker's id is read from the copy, the audit row is never deleted)
        s_a, d_a = mint(cookie_owner, P1_ID, "cfs22-alpha", ["propose", "claim", "close", "note"])
        s_n, d_n = mint(cookie_owner, P1_ID, "cfs22-noter", ["note"])
        s_p2, d_p2 = mint(cookie_owner, P2_ID, "cfs22-gamma", ["propose", "claim", "close", "note"])
        s_r, d_r = mint(cookie_owner, P1_ID, "cfs22-revoker", ["propose", "claim"])
        tok_a = d_a.get("token", "")
        tok_note = d_n.get("token", "")
        tok_p2 = d_p2.get("token", "")
        tok_rev = d_r.get("token", "")
        assert all(re.fullmatch(r"cfa_[0-9a-f]{32}", t) for t in (tok_a, tok_note, tok_p2, tok_rev)), \
            "mint shape broke"

        # --------------------------------------- 2: fake milestones (the battery)
        base_counts = spine_counts(db)
        forged = "cfa_" + "0" * 32  # valid shape, unknown hash
        s1, b1 = req("POST", "/api/agent/propose",
                     payload={"slug": P1_SLUG, "title": "forged", "intent": "x", "done_criteria": "y"})
        s2, b2 = req("POST", "/api/agent/propose", extra_headers=bearer(forged),
                     payload={"slug": P1_SLUG, "title": "forged", "intent": "x", "done_criteria": "y"})
        s3, b3 = propose(tok_note, P1_SLUG, "forged scope")
        s4, b4 = req("POST", "/api/agent/propose", extra_headers=bearer(tok_a),
                     payload={"title": "no slug", "intent": "x", "done_criteria": "y"})
        s5, b5 = req("POST", "/api/agent/propose", extra_headers=bearer(tok_a),
                     payload={"slug": "e2e-cfs22-nope", "title": "x", "intent": "x", "done_criteria": "y"})
        s6, b6 = req("POST", "/api/agent/propose",
                     payload={"slug": P1_SLUG, "website": "http://bot.example/spam",
                              "title": "bot", "intent": "x", "done_criteria": "y"})
        after_counts = spine_counts(db)
        battery_ok = (
            s1 == 401 and "agent token required" in b1.lower()
            and s2 == 401 and "unknown agent token" in b2.lower()
            and s3 == 403 and "scope missing" in b3.lower()
            and s4 == 400 and s5 == 404 and "unknown project" in b5.lower()
            and s6 == 200  # the honeypot: fake success
            and after_counts == base_counts  # and NOTHING was stored
        )
        check("2 fake milestones: 401/401/403/400/404 + honeypot fake-200, battery wrote NOTHING",
              battery_ok, f"{s1}/{s2}/{s3}/{s4}/{s5}/{s6} counts {base_counts}->{after_counts}")

        # --------------------------------------- 3: fake receipts (body injection)
        s, d = propose(tok_a, P1_SLUG, "E2E s22 injection station", extra={
            "kind": "forged-kind", "cost_usd": 999, "output_hash": "forged-hash",
            "model": "forged-model", "tokens_in": 999999, "tokens_out": 999999,
        })
        d = js(d) or {}
        rcpt_id = d.get("receipt_id", "")
        row = db.execute("SELECT kind, cost_usd, output_hash, model FROM receipts WHERE id = ?",
                         (rcpt_id,)).fetchone()
        inj_ok = (s in (200, 201) and row is not None
                  and row["kind"] == "milestone"          # the server law, not the body
                  and row["cost_usd"] != 999
                  and row["output_hash"] != "forged-hash"
                  and row["model"] != "forged-model")
        check("3 fake receipts: injected fields NEVER ride (receipt carries the server law)",
              inj_ok, f"{s} kind={row['kind'] if row else None} cost={row['cost_usd'] if row else None}")
        m3_id = d.get("milestone_id", "")

        # ------------------------- 4: editing closed milestones (the state law)
        s, d = propose(tok_a, P1_SLUG, "E2E s22 station one")
        d = js(d) or {}
        m1_id = d.get("milestone_id", "")
        s_claim, _ = claim(tok_a, P1_SLUG, m1_id)
        s_close, _ = close(tok_a, P1_SLUG, m1_id)
        s_reclaim, b_reclaim = claim(tok_a, P1_SLUG, m1_id)
        s_reclose, b_reclose = close(tok_a, P1_SLUG, m1_id)
        edit_ok = (s_claim == 200 and s_close == 200
                   and s_reclaim == 409 and "delivered" in b_reclaim
                   and s_reclose == 409 and "delivered" in b_reclose)
        check("4 editing closed milestones: claim-after-close 409 + close-after-close 409 (state law)",
              edit_ok, f"{s_claim}/{s_close}/{s_reclaim}/{s_reclose}")

        # ------------------------- 5: raw SQL on the spine = trigger ABORT
        before_raw = spine_counts(db)
        raw_attempts = [
            ("UPDATE milestone_transitions", "UPDATE milestone_transitions SET note = 'forged' WHERE milestone_id = ?", (m1_id,)),
            ("DELETE milestone_transitions", "DELETE FROM milestone_transitions WHERE milestone_id = ?", (m1_id,)),
            ("UPDATE milestones", "UPDATE milestones SET title = 'forged' WHERE id = ?", (m1_id,)),
            ("DELETE milestones", "DELETE FROM milestones WHERE id = ?", (m1_id,)),
            ("UPDATE receipts", "UPDATE receipts SET cost_usd = 0 WHERE milestone_id = ?", (m1_id,)),
            ("DELETE receipts", "DELETE FROM receipts WHERE milestone_id = ?", (m1_id,)),
        ]
        raw_results = []
        for label, sql, params in raw_attempts:
            try:
                db.execute(sql, params)
                db.commit()
                raw_results.append((label, False, "no error - the law did NOT fire"))
            except sqlite3.Error as e:
                db.rollback()
                raw_results.append((label, "append-only" in str(e), str(e)[:100]))
        after_raw = spine_counts(db)
        raw_ok = all(ok for _, ok, _ in raw_results) and after_raw == before_raw
        check("5 raw SQL on the spine = trigger ABORT (3 tables x UPDATE/DELETE) + counts unchanged",
              raw_ok, f"{[(l, ok) for l, ok, _ in raw_results]} counts {before_raw}->{after_raw}")

        # ------------------------- 6: cross-project token escalation
        s, b = propose(tok_p2, P1_SLUG, "escalation attempt")
        s6a = (s, "scoped to one project" in b)
        s, b = propose(tok_a, P2_SLUG, "escalation attempt")
        s6b = (s, "scoped to one project" in b)
        s, b = claim(tok_p2, P2_SLUG, m1_id)  # foreign milestone id, own slug
        s6c = (s, "unknown" in b.lower())
        cross_ok = s6a[0] == 403 and s6a[1] and s6b[0] == 403 and s6b[1] and s6c[0] == 404 and s6c[1]
        check("6 cross-project escalation: 403 one-project law both ways + ownership-safe 404",
              cross_ok, f"{s6a}/{s6b}/{s6c}")

        # ------------------------- 7: revoked-token replays
        rev_row = db.execute("SELECT id FROM agent_tokens WHERE agent_name = ? AND project_id = ?",
                             ("cfs22-revoker", P1_ID)).fetchone()
        rev_id = rev_row["id"] if rev_row else ""
        s_rev, b_rev = req("POST", "/api/agents/revoke", cookie=cookie_owner, payload={"tokenId": rev_id})
        s_rep1, b_rep1 = propose(tok_rev, P1_SLUG, "revoked replay")
        s_rep2, b_rep2 = claim(tok_rev, P1_SLUG, m1_id)
        s_rerevoke, b_rerevoke = req("POST", "/api/agents/revoke", cookie=cookie_owner,
                                     payload={"tokenId": rev_id})
        surv = db.execute("SELECT revoked_at FROM agent_tokens WHERE id = ?", (rev_id,)).fetchone()
        rev_ok = (s_rev == 200
                  and s_rep1 == 401 and "revoked" in b_rep1.lower()
                  and s_rep2 == 401 and "revoked" in b_rep2.lower()
                  and s_rerevoke == 409
                  and surv is not None and surv["revoked_at"])
        check("7 revoked-token replays: 401 naming revoked + re-revoke 409 + the row survives (audit)",
              rev_ok, f"{s_rev}/{s_rep1}/{s_rep2}/{s_rerevoke} survived={surv is not None}")

        # ------------------------- 8: receipt-without-write races
        s, d = propose(tok_a, P1_SLUG, "E2E s22 race station")
        d = js(d) or {}
        m2_id = d.get("milestone_id", "")
        s_claim2, _ = claim(tok_a, P1_SLUG, m2_id)
        race_results = {}
        barrier = threading.Barrier(2)

        def race_worker(idx):
            barrier.wait()
            st, _ = close(tok_a, P1_SLUG, m2_id)
            race_results[idx] = st

        t1 = threading.Thread(target=race_worker, args=(0,))
        t2 = threading.Thread(target=race_worker, args=(1,))
        t1.start(); t2.start()
        t1.join(timeout=120); t2.join(timeout=120)
        statuses = sorted(race_results.values())
        m2_t = db.execute("SELECT COUNT(*) FROM milestone_transitions WHERE milestone_id = ?",
                          (m2_id,)).fetchone()[0]
        m2_r = db.execute("SELECT COUNT(*) FROM receipts WHERE milestone_id = ?",
                          (m2_id,)).fetchone()[0]
        race_ok = (s_claim2 == 200 and statuses == [200, 409] and m2_t == 3 and m2_r == 3)
        check("8 receipt-without-write races: concurrent double-close = one 200 + one 409; M2 3/3",
              race_ok, f"{statuses} m2_transitions={m2_t} m2_receipts={m2_r}")

        # ------------------------- 9: global forgery invariant
        gt, gr, gm = spine_counts(db)
        # successful verbs only: M1 (propose+claim+close) + M2 (propose+claim+
        # one close) + M3 (injection propose) = 7 transitions / 7 receipts /
        # 3 milestone rows; every 4XX/fake-200 attempt wrote NOTHING.
        global_ok = (gt == 7 and gr == 7 and gm == 3)
        check("9 global invariant: the spine carries the successful verbs only (7/7/3)",
              global_ok, f"transitions={gt} receipts={gr} milestones={gm}")

        # ------------------------- 10: ledger claim row (flip-proof: the
        # status cell is parsed precisely - 'in progress' at build, 'done'
        # after the flip; the claim note must ride the row in BOTH states,
        # so the next step's regression run never inherits fresh drift -
        # the s53 checks 2/9 + D-TAKEDOWN lesson of record)
        ledger_src = read(LEDGER_MD)
        row = next((l for l in ledger_src.splitlines() if l.startswith("| CF-S22 |")), "")
        cells = [c.strip() for c in row.split("|")]
        status_cell = cells[3] if len(cells) > 3 else ""
        check("10 ledger claim row: CF-S22 carries the Quinn claim note (status cell parsed)",
              status_cell in ("in progress", "done")
              and "BUILD STEP 1 CLAIMED 2026-12-26 by Quinn" in row,
              f"status={status_cell} row_len={len(row)}")

        # ------------------------------------------------- 11: cleanup
        try:
            db.close()
        except Exception:
            pass
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)],
                       capture_output=True)
        try:
            out = subprocess.run(["netstat", "-ano"], capture_output=True,
                                 text=True, timeout=10).stdout
            for line in out.splitlines():
                if f":{PORT}" in line and "LISTENING" in line:
                    pid = line.strip().split()[-1]
                    subprocess.run(["taskkill", "/F", "/T", "/PID", pid],
                                   capture_output=True)
        except Exception:
            pass
        # precise sweep: any node process whose command line names OUR copy
        try:
            ps = ("Get-CimInstance Win32_Process -Filter \"name='node.exe'\" | "
                  "Where-Object { $_.CommandLine -like '*cf-verify-cfs22*' } | "
                  "ForEach-Object { $_.ProcessId }")
            out = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps],
                                 capture_output=True, text=True, timeout=30).stdout
            for tok in out.split():
                if tok.isdigit():
                    subprocess.run(["taskkill", "/F", "/T", "/PID", tok],
                                   capture_output=True)
        except Exception:
            pass
        for _ in range(30):
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(0.5)
                if s.connect_ex(("127.0.0.1", PORT)) != 0:
                    break
            time.sleep(1)
        time.sleep(2)
        # PATIENT DELETION (the family's recorded lag - up to 60s of retries)
        pending = [DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal", SERVER_LOG]
        for _ in range(120):
            still = []
            for p in pending:
                try:
                    if os.path.exists(p):
                        os.remove(p)
                except OSError:
                    still.append(p)
            pending = still
            if not pending:
                break
            time.sleep(0.5)
        leftovers = pending

        check("11 cleanup verified (copy + sidecars + server log deleted)", not leftovers,
              "" if not leftovers else str(leftovers))

        # 12: tracked DB untouched
        tracked_after = os.stat(DB_TRACKED)
        check("12 tracked DB untouched (size + mtime)",
              (tracked_after.st_size, tracked_after.st_mtime_ns) == snap_before,
              f"{snap_before} -> {(tracked_after.st_size, tracked_after.st_mtime_ns)}")

        n_fail = sum(1 for _, ok, _ in CHECKS if not ok)
        fails = [n for n, ok, _ in CHECKS if not ok]
        print(f"\nRESULT: {len(CHECKS) - n_fail}/{len(CHECKS)} checks pass"
              + (" - ALL PASS" if not fails else f" FAILURES: {fails}"))
        return 0 if not fails else 1
    finally:
        if leftovers == ["server-never-verified"]:
            # abort path: kill + sweep even when the server never verified
            try:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)],
                               capture_output=True)
            except Exception:
                pass


if __name__ == "__main__":
    sys.exit(main())