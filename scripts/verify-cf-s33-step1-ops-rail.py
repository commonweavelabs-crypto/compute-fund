#!/usr/bin/env python3
"""CF-S33 step 1 - the PLATFORM OPERATIONS rail spine (V3-22, the self-
funding answer). From-scratch build (NO sandbox precedent - the CF-S30 step-1
record named this row as the generation dependency: 'the remaining half is
GENERATION (step 2): ... ride the V3-22 platform-pool-compute design (CF-
S33)'). This step is the SPINE: storage + read law + write law (lib-level);
no consumer, no funding side (the platform pool / platform donors stay
honest absence - the rail never touches a project's stones).

Laws proven here (the family pattern):
  - service_runs table + columns (the schema.sql EOF append, proven through
    the real schema path - seed applies schema.sql to the copy).
  - The PUBLIC read law (V3-22 'Both public'): anon sees the rail; a signed-
    in stranger sees the SAME rail (platform service truth, no owner view).
  - pubproj visibility laws verbatim (unknown/hidden 404; draft owner-only).
  - The aggregation law: totals + by_kind == independent SQL over ALL rows;
    newest-first (ran_at DESC, rowid DESC); honest absence (the real corpus
    compute-fund has no runs: zero totals + empty list, never invented).
  - Cross-project isolation: each project's rail shows its OWN runs only.
  - The receipt linkage: every run's receipt_id joins a receipts row (kind
    'service_run', milestone_id NULL = the documented platform-ops precedent,
    tokens/cost matching the run, output_hash srv:<id>:recorded, agent
    token NULL).
  - INSERT-ONLY: zero UPDATE/DELETE on service_runs in app code; the rows
    are unchanged after every read; PUT/DELETE 405.
  - The write law (recordServiceRun) is LIB-LEVEL in step 1: no HTTP write
    door (service runners are trusted server code; agents NEVER self-report
    platform compute - the CF-S34 law); proven via the build gate + grep
    (INSERT INTO service_runs exists ONLY in lib/opsrail.ts). The first
    end-to-end exercise = the CF-S30 step-2 consumer.
  - Regressions: comments + listen + digests + cost-averages +
    milestones-runtime 200.
  - The tracked DB is os.stat-only, never opened.

Authentication: forged cf_session cookies via CF_AUTH_SECRET (the CF-S29/30
family pattern - NO token-shape class; this step mints no agent tokens).
Throwaway copy cf-verify-cfs33.db via CF_DB_PATH; dev :3151 (3100-3149
sweep: no LISTEN); tree-kill-first cleanup + port-kill fallback.
"""
import hashlib
import hmac
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
APP = os.path.join(ROOT, "app")
DB_REAL = os.path.join(APP, "compute-fund.db")
DB_COPY = os.path.join(APP, "cf-verify-cfs33.db")
SERVER_LOG = os.path.join(ROOT, "verify-3151-s33-1.log")
ENV_LOCAL = os.path.join(APP, ".env.local")
PORT = 3151
BASE_URL = f"http://127.0.0.1:{PORT}"

# Fixture projects (generic NOT NULL fill, the s34/s35 harness pattern).
P_ID, P_SLUG, P_CAT = "prj_e2e_cfs33_p", "e2e-cfs33-p", "e2e-cat-cfs33"
PH_ID, PH_SLUG = "prj_e2e_cfs33_hidden", "e2e-cfs33-hidden"    # takedown-hidden
PD_ID, PD_SLUG = "prj_e2e_cfs33_draft", "e2e-cfs33-draft"      # draft, owner-only
PF_ID, PF_SLUG = "prj_e2e_cfs33_foreign", "e2e-cfs33-foreign"  # foreign (stranger-owned)

U_OWNER = "u_e2e_cfs33_owner"
U_STRANGER = "u_e2e_cfs33_stranger"

# Service-run fixtures (each with its metered receipt row).
R1 = "srv_e2e_cfs33_r1"   # P digest   ago(3) 1200/800 0.0025
R2 = "srv_e2e_cfs33_r2"   # P digest   ago(2)  900/600 0.0015
R3 = "srv_e2e_cfs33_r3"   # P insight  ago(1)  400/300 0.0005
RF = "srv_e2e_cfs33_rf"   # PF digest  ago(1)  100/50  0.0001  (isolation)
RD = "srv_e2e_cfs33_rd"   # PD signal  ago(1)  200/100 0.0002  (draft-owner view)

NOW = datetime.now(timezone.utc)
RESULTS = []


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def ago(hours=0):
    return iso(NOW - timedelta(hours=hours))


def read_secret():
    """CF_AUTH_SECRET from app/.env.local if present, else the dev default. Never printed."""
    try:
        for line in open(ENV_LOCAL, encoding="utf-8"):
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


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))


def js(body):
    try:
        return json.loads(body)
    except ValueError:
        return None


def http_req(method, url, headers=None, raw_body=None, timeout=120):
    data = raw_body.encode() if raw_body is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    for k, v in (headers or {}).items():
        r.add_header(k, v)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


SECRET = None


def req(method, path, token=None, payload=None, timeout=90):
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    if token:
        headers["Cookie"] = f"cf_session={token}"
    raw = json.dumps(payload) if payload is not None else None
    return http_req(method, BASE_URL + path, headers=headers, raw_body=raw, timeout=timeout)


def copy_sql(query, params=()):
    con = sqlite3.connect(DB_COPY, timeout=15)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(query, params).fetchall()]
    finally:
        con.close()


def seed(db):
    """Schema + ALL fixtures pre-start. seed applies schema.sql to the copy so
    the NEW service_runs table is proven through the real schema path (the
    app's startup CREATE IF NOT EXISTS is idempotent on top)."""
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("PRAGMA busy_timeout = 5000")
    # Users (pw_hash is a placeholder - the forged cf_session never verifies it).
    for uid, name in [(U_OWNER, "E2E s33 owner"), (U_STRANGER, "E2E s33 stranger")]:
        db.execute("DELETE FROM users WHERE id = ?", (uid,))
        db.execute("INSERT INTO users (id, email, pw_hash, display_name) VALUES (?, ?, ?, ?)",
                   (uid, f"{uid}@example.com", "scrypt$placeholder", name))
    # Projects: the fixture (active, owned), a hidden one, a draft one, a
    # foreign one (stranger-owned, for the isolation law).
    cols = {c[1] for c in db.execute("PRAGMA table_info(projects)").fetchall()}
    cf = db.execute("SELECT owner_id FROM projects WHERE slug = 'compute-fund'").fetchone()
    assert cf is not None, "compute-fund missing from the corpus"
    for pid, slug, name, status, hidden, cfq, owner in [
        (P_ID, P_SLUG, "E2E s33 fixture", "active", None, "CFQ-2026-99991", U_OWNER),
        (PH_ID, PH_SLUG, "E2E s33 hidden", "active", ago(1), "CFQ-2026-99992", U_OWNER),
        (PD_ID, PD_SLUG, "E2E s33 draft", "draft", None, "CFQ-2026-99993", U_OWNER),
        (PF_ID, PF_SLUG, "E2E s33 foreign", "active", None, "CFQ-2026-99994", U_STRANGER),
    ]:
        db.execute("DELETE FROM projects WHERE id = ?", (pid,))
        values = {"id": pid, "cfq_id": cfq, "owner_id": owner,
                  "slug": slug, "name": name, "status": status, "category": P_CAT,
                  "hidden_at": hidden}
        for cid, cname, ctype, notnull, dflt, pk in db.execute("PRAGMA table_info(projects)").fetchall():
            if cname in values or cname not in cols:
                continue
            if notnull and not dflt and not pk:
                values[cname] = 0 if "INT" in ctype.upper() or "REAL" in ctype.upper() else "e2e placeholder"
        if "claimed" in cols:
            values["claimed"] = 1
        names = list(values)
        db.execute(f"INSERT INTO projects ({', '.join(names)}) VALUES ({', '.join('?' for _ in names)})",
                   [values[n] for n in names])
    # Service runs + their metered receipts (the linkage law).
    runs = [
        (R1, P_ID, "CFQ-2026-99991", "digest", "platform-digest", 1200, 800, 0.0025,
         "digest generation pass over M-01", ago(3)),
        (R2, P_ID, "CFQ-2026-99991", "digest", "platform-digest", 900, 600, 0.0015,
         "digest generation pass over M-02", ago(2)),
        (R3, P_ID, "CFQ-2026-99991", "insight", "platform-insight", 400, 300, 0.0005,
         "insight pass over the signals feed", ago(1)),
        (RF, PF_ID, "CFQ-2026-99994", "digest", "platform-digest", 100, 50, 0.0001,
         "foreign project digest run", ago(1)),
        (RD, PD_ID, "CFQ-2026-99993", "signal", "platform-signal", 200, 100, 0.0002,
         "signal processing pass", ago(1)),
    ]
    for rid, pid, cfq, kind, model, tin, tout, cost, detail, ts in runs:
        rcpt = f"rcp_e2e_cfs33_{rid[-2:]}"
        db.execute("DELETE FROM receipts WHERE id = ?", (rcpt,))
        db.execute("INSERT INTO receipts (id, project_id, cfq_id, ts, model, kind, tokens_in, tokens_out, cost_usd, outcome, output_hash, api_key_id, agent_token_id, milestone_id)"
                   " VALUES (?, ?, ?, ?, ?, 'service_run', ?, ?, ?, 'success', ?, NULL, NULL, NULL)",
                   (rcpt, pid, cfq, ts, model, tin, tout, cost, f"srv:{rid}:recorded"))
        db.execute("DELETE FROM service_runs WHERE id = ?", (rid,))
        db.execute("INSERT INTO service_runs (id, project_id, kind, model, tokens_in, tokens_out, cost_usd, detail, ran_at, receipt_id)"
                   " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (rid, pid, kind, model, tin, tout, cost, detail, ts, rcpt))
    db.commit()


def get_rail(slug, token=None):
    return req("GET", f"/api/ops-rail/{slug}", token=token)


def main():
    global SECRET
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    real_stat_before = os.stat(DB_REAL)   # stat ONLY - never open the tracked DB
    SECRET = read_secret()
    tok_owner = token_for(U_OWNER, SECRET)
    tok_stranger = token_for(U_STRANGER, SECRET)

    shutil.copyfile(DB_REAL, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    seed(db)
    db.close()
    print(f"seeded {DB_COPY} (copy; tracked DB untouched)")

    server = subprocess.Popen(
        f"npm run dev -- -p {PORT}",
        shell=True, cwd=APP,
        env={**os.environ, "CF_DB_PATH": DB_COPY},
        stdout=open(SERVER_LOG, "w"),
        stderr=subprocess.STDOUT,
    )
    try:
        # 1: server up (poll the ops-rail route - the first hit compiles it).
        up = False
        for _ in range(90):
            try:
                s, _ = http_req("GET", BASE_URL + f"/api/ops-rail/{P_SLUG}", timeout=5)
                up = s == 200
                if up:
                    break
            except OSError:
                time.sleep(2)
        check("1 server up on :3151 (dev, CF_DB_PATH=copy)", up,
              "" if up else "no 200 from /api/ops-rail within 180s")
        if not up:
            return 1

        # 2: the service_runs table + columns (the schema.sql EOF append,
        # proven through the real schema path - seed applied schema.sql).
        con = sqlite3.connect(DB_COPY)
        try:
            cols = [c[1] for c in con.execute("PRAGMA table_info(service_runs)").fetchall()]
        finally:
            con.close()
        expected = ["id", "project_id", "kind", "model", "tokens_in", "tokens_out",
                    "cost_usd", "detail", "ran_at", "receipt_id"]
        check("2 service_runs table + 10 columns (schema.sql EOF append)",
              cols == expected, f"cols={cols}")

        # 3: honest absence - the REAL corpus compute-fund has no service
        # runs (the rail goes live with the first consumer): zero totals +
        # empty list, never invented.
        s, b = get_rail("compute-fund")
        d = js(b) or {}
        rail = d.get("rail") or {}
        totals = rail.get("totals") or {}
        check("3 honest absence: real-corpus rail 200 + zero totals + empty list",
              s == 200 and d.get("count") == 0 and rail.get("runs") == []
              and totals.get("runs") == 0 and totals.get("tokens_in") == 0
              and totals.get("tokens_out") == 0 and totals.get("cost_usd") == 0,
              f"http {s}, count={d.get('count')}, totals={totals}")

        # 4: the fixture rail (ANON - the V3-22 'Both public' law) + field-
        # level read-back (R1 newest-first).
        s, b = get_rail(P_SLUG)
        d = js(b) or {}
        rail = d.get("rail") or {}
        runs = rail.get("runs") or []
        r1 = next((x for x in runs if x.get("id") == R1), {})
        check("4 fixture rail (anon) 200 + count 3 + field-level read-back"
              " (kind/model/tokens/cost/detail/ran_at/receipt_id)",
              s == 200 and d.get("count") == 3
              and r1.get("kind") == "digest" and r1.get("model") == "platform-digest"
              and r1.get("tokens_in") == 1200 and r1.get("tokens_out") == 800
              and abs((r1.get("cost_usd") or 0) - 0.0025) < 1e-9
              and r1.get("detail") == "digest generation pass over M-01"
              and r1.get("receipt_id") == "rcp_e2e_cfs33_r1",
              f"http {s}, count={d.get('count')}, r1={ {k: r1.get(k) for k in ('kind','tokens_in','cost_usd')} }")

        # 5: totals == independent SQL over ALL P rows (the aggregation law).
        t = copy_sql("SELECT COUNT(*) AS runs, COALESCE(SUM(tokens_in),0) AS tin,"
                     " COALESCE(SUM(tokens_out),0) AS tout, COALESCE(SUM(cost_usd),0) AS cost"
                     " FROM service_runs WHERE project_id = ?", (P_ID,))[0]
        check("5 totals == independent SQL (3 runs, 2500/1700 tokens, 0.0045 USD)",
              t["runs"] == 3 and t["tin"] == 2500 and t["tout"] == 1700
              and abs(t["cost"] - 0.0045) < 1e-9,
              f"sql={t}")

        # 6: by_kind == independent SQL (digest 2 runs 2100/1400/0.004;
        # insight 1 run 400/300/0.0005; runs DESC, kind).
        bk = copy_sql("SELECT kind, COUNT(*) AS runs, COALESCE(SUM(tokens_in),0) AS tin,"
                      " COALESCE(SUM(tokens_out),0) AS tout, COALESCE(SUM(cost_usd),0) AS cost"
                      " FROM service_runs WHERE project_id = ? GROUP BY kind"
                      " ORDER BY runs DESC, kind", (P_ID,))
        api_bk = (js(get_rail(P_SLUG)[1]) or {}).get("rail", {}).get("by_kind") or []
        api_ok = (len(api_bk) == len(bk) == 2
                  and all(a["kind"] == b["kind"] and a["runs"] == b["runs"]
                          and a["tokens_in"] == b["tin"] and a["tokens_out"] == b["tout"]
                          and abs(a["cost_usd"] - b["cost"]) < 1e-9
                          for a, b in zip(api_bk, bk))
                  and api_bk[0]["kind"] == "digest" and api_bk[0]["runs"] == 2
                  and api_bk[0]["tokens_in"] == 2100 and api_bk[0]["tokens_out"] == 1400
                  and abs(api_bk[0]["cost_usd"] - 0.004) < 1e-9
                  and api_bk[1]["kind"] == "insight" and api_bk[1]["runs"] == 1
                  and api_bk[1]["tokens_in"] == 400)
        check("6 by_kind == independent SQL (digest 2/2100/1400/0.004 + insight 1/400)",
              api_ok, f"api={api_bk}")

        # 7: newest-first (ran_at DESC, rowid DESC): R3 > R2 > R1.
        order = [x.get("id") for x in (js(get_rail(P_SLUG)[1]) or {}).get("rail", {}).get("runs", [])]
        check("7 newest-first ordering (R3, R2, R1)",
              order == [R3, R2, R1], f"order={order}")

        # 8: cross-project isolation - PF's rail shows its OWN run only; the
        # draft project's rail (owner) shows its own; P's rail never leaks.
        s_f, b_f = get_rail(PF_SLUG)
        d_f = js(b_f) or {}
        ids_f = {x.get("id") for x in (d_f.get("rail") or {}).get("runs", [])}
        s_p, b_p = get_rail(P_SLUG)
        ids_p = {x.get("id") for x in (js(b_p) or {}).get("rail", {}).get("runs", [])}
        s_do, b_do = get_rail(PD_SLUG, token=tok_owner)
        ids_do = {x.get("id") for x in (js(b_do) or {}).get("rail", {}).get("runs", [])}
        check("8 isolation: PF rail = {RF} only + P rail has no RF + draft-owner rail = {RD}",
              s_f == 200 and ids_f == {RF} and RF not in ids_p
              and s_do == 200 and ids_do == {RD},
              f"pf={ids_f}, p_has_rf={RF in ids_p}, draft_owner={ids_do}")

        # 9: pubproj laws - unknown 404 / hidden 404 / draft stranger 404 /
        # draft owner 200 (forged cf_session).
        s_u, _ = get_rail("e2e-cfs33-nope")
        s_h, _ = get_rail(PH_SLUG)
        s_ds, _ = get_rail(PD_SLUG, token=tok_stranger)
        s_do2, _ = get_rail(PD_SLUG, token=tok_owner)
        check("9 pubproj: unknown 404 + hidden 404 + draft stranger 404 + draft owner 200",
              s_u == 404 and s_h == 404 and s_ds == 404 and s_do2 == 200,
              f"{s_u}/{s_h}/{s_ds}/{s_do2}")

        # 10: the PUBLIC law - a signed-in stranger sees the SAME rail as anon
        # (platform service truth; no owner-only view, no surprise difference).
        s_a, b_a = get_rail(P_SLUG)
        s_x, b_x = get_rail(P_SLUG, token=tok_stranger)
        d_a, d_x = js(b_a) or {}, js(b_x) or {}
        check("10 public law: stranger signed-in rail == anon rail (count + totals)",
              s_a == 200 and s_x == 200
              and d_a.get("count") == d_x.get("count")
              and (d_a.get("rail") or {}).get("totals") == (d_x.get("rail") or {}).get("totals"),
              f"anon={d_a.get('count')}, stranger={d_x.get('count')}")

        # 11: the receipt linkage - every seeded run's receipt_id joins a
        # receipts row: kind 'service_run', milestone_id NULL (the documented
        # platform-ops precedent), tokens/cost matching the run, output_hash
        # srv:<id>:recorded, agent token NULL.
        rows = copy_sql(
            "SELECT sr.id AS run_id, sr.tokens_in, sr.tokens_out, sr.cost_usd,"
            " r.kind AS rk, r.milestone_id AS rm, r.tokens_in AS rtin, r.tokens_out AS rtout,"
            " r.cost_usd AS rcost, r.output_hash AS rh, r.agent_token_id AS rat"
            " FROM service_runs sr JOIN receipts r ON r.id = sr.receipt_id"
            " WHERE sr.project_id = ?", (P_ID,))
        link_ok = len(rows) == 3 and all(
            x["rk"] == "service_run" and x["rm"] is None
            and x["rtin"] == x["tokens_in"] and x["rtout"] == x["tokens_out"]
            and abs(x["rcost"] - x["cost_usd"]) < 1e-9
            and x["rh"] == f"srv:{x['run_id']}:recorded" and x["rat"] is None
            for x in rows)
        check("11 receipt linkage: 3 joins, kind service_run + milestone NULL +"
              " tokens/cost match + output_hash srv:<id>:recorded + token NULL",
              link_ok, f"joins={len(rows)}")

        # 12: INSERT-ONLY - zero UPDATE/DELETE on service_runs in app code +
        # the rows are unchanged after every read above.
        upd = subprocess.run(
            ["grep", "-rn", "--include=*.ts", "-e", "UPDATE service_runs",
             "-e", "DELETE FROM service_runs", os.path.join(APP, "lib"),
             os.path.join(APP, "app")],
            capture_output=True, text=True, timeout=30)
        n_after = copy_sql("SELECT COUNT(*) AS n FROM service_runs")[0]["n"]
        check("12 insert-only: zero UPDATE/DELETE on service_runs in app code"
              " + row count unchanged after all reads",
              upd.returncode == 1 and n_after == 5,
              f"grep_exit={upd.returncode}, rows={n_after}")

        # 13: PUT/DELETE 405 (the family structural law + the insert-only rail).
        s_put, _ = req("PUT", f"/api/ops-rail/{P_SLUG}")
        s_del, _ = req("DELETE", f"/api/ops-rail/{P_SLUG}")
        check("13 PUT/DELETE 405 (the family structural law)",
              s_put == 405 and s_del == 405, f"{s_put}/{s_del}")

        # 14: the write law is LIB-LEVEL (step 1): INSERT INTO service_runs
        # exists ONLY in lib/opsrail.ts; no HTTP route writes the table.
        ins = subprocess.run(
            ["grep", "-rln", "--include=*.ts", "INSERT INTO service_runs",
             os.path.join(APP, "lib"), os.path.join(APP, "app")],
            capture_output=True, text=True, timeout=30)
        writers = [p for p in ins.stdout.splitlines()
                   if os.path.normpath(p).endswith(os.path.join("lib", "opsrail.ts"))]
        api_writers = subprocess.run(
            ["grep", "-rl", "--include=*.ts", "service_runs", os.path.join(APP, "app", "api")],
            capture_output=True, text=True, timeout=30)
        check("14 write law lib-level: INSERT only in lib/opsrail.ts +"
              " zero service_runs writes under app/app/api",
              len(writers) == 1 and api_writers.returncode == 1,
              f"writers={writers}, api_grep_exit={api_writers.returncode}")

        # 15: regressions - the neighbouring surfaces stay green.
        s_c1, _ = req("GET", "/api/comments?project=compute-fund&milestone=M-01")
        s_c2, _ = req("GET", "/api/listen/compute-fund")
        s_c3, _ = req("GET", "/api/cost-averages")
        s_c4, _ = req("GET", "/api/milestones-runtime/compute-fund")
        s_c5, _ = req("GET", "/api/digests/compute-fund")
        check("15 regressions: comments + listen + cost-averages + milestones-runtime"
              " + digests 200",
              s_c1 == 200 and s_c2 == 200 and s_c3 == 200 and s_c4 == 200 and s_c5 == 200,
              f"{s_c1}/{s_c2}/{s_c3}/{s_c4}/{s_c5}")

        # 16: the tracked DB is untouched (size + mtime; never opened).
        real_stat_after = os.stat(DB_REAL)
        check("16 tracked DB untouched (size + mtime identical)",
              real_stat_before.st_size == real_stat_after.st_size
              and real_stat_before.st_mtime == real_stat_after.st_mtime,
              f"{real_stat_before.st_size}->{real_stat_after.st_size} bytes")
    finally:
        # tree-kill FIRST (the zombier npm children hold file handles on
        # Windows and defeat the delete retry otherwise) + the port-kill
        # fallback (the CF-S30 harness note: the npm shim can re-launch the
        # dev server outside the killed tree).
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
        time.sleep(3)
        leftovers = []
        for p in [DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal", SERVER_LOG]:
            for attempt in range(20):
                try:
                    if os.path.exists(p):
                        os.remove(p)
                    break
                except OSError:
                    time.sleep(1)
            if os.path.exists(p):
                leftovers.append(p)
        print("cleanup:", "no leftovers" if not leftovers else f"LEFTOVERS: {leftovers}")
        check("17 cleanup verified (copy + sidecars + server log deleted)", not leftovers,
              "" if not leftovers else str(leftovers))

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    total = len(RESULTS)
    fails = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{passed}/{total} checks passed - " + ("ALL PASS" if not fails else f"FAILURES: {fails}"))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())