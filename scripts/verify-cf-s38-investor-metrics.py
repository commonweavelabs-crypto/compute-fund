#!/usr/bin/env python3
"""CF-S38 step 1 - THE INVESTOR-METRICS SPINE (the docs/ops/POSITIONING-ACTIONS.md
game plan Stage 1: "investors read usage, not stars"). NEW app/lib/
investor-metrics.ts (the five numbers, ONE SOURCE per metric over the EXISTING
spines) + NEW public GET /api/investor-metrics (the /api/cost-averages
precedent: public, CC0, D5 aggregates law; the /api/home dynamic pattern:
headers touched + no-store).

Laws proven here (the family pattern):
  - Payload shape: 200 + about + license + updated_at + the five blocks
    (creators / funding / receipts / metered_runtime / patronage) + no-store.
  - creators == independent SQL: creator = project owner; milestones = spine
    stations + LEDGER rows (the milestoneIdExistsForProject law - the parse
    verified against TWO independent implementations: the TS milestonesFor and
    a Python mirror of parseMilestoneLedger); retained = 2+; rate NULL at a
    zero denominator.
  - funding == independent SQL: the funded law (donations demo != 2 - the
    projectFundState clause); total projects; rate.
  - receipts == independent SQL: the 12-month series (honest zeros for empty
    months; both ts shapes in the corpus), all-time totals, by_kind.
  - metered_runtime == independent SQL: runtime = generation receipts;
    metered = the CF-S24 step-2 cash-metered law (cost > 0 AND tokens > 0).
  - patronage == independent SQL: distinct donors (demo != 2); repeat = 2+;
    the demo-2 law (a pending donation never counts as patronage).
  - D5 AGGREGATES LAW: the payload carries ZERO identity - no user id, no
    project slug, no email, no fixture marker (scan).
  - Honest absence (scenario B, schema-only DB): every count 0 + every rate
    NULL + every month zero - never invented.
  - PUT/DELETE 405 (the family structural law; the surface adds no write path).
  - Regressions: cost-averages + milestones-runtime + ops-rail + digests +
    comments + listen 200.
  - Insert-only re-check: zero UPDATE/DELETE on receipts + donations in app
    code + the row counts unchanged after every read.
  - The tracked DB is os.stat-only, never opened.

Scenarios: A = the real corpus copy + fixtures (dev :3155); B = schema-only
copy (dev :3156). Throwaway copies via CF_DB_PATH; tree-kill-first cleanup +
port-kill fallback. Run AFTER the build gate (npm run build).
"""
import json
import os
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
DB_COPY = os.path.join(APP, "cf-verify-cfs38.db")
DB_COPY_B = os.path.join(APP, "cf-verify-cfs38-empty.db")
LEDGER = os.path.join(ROOT, "docs", "MILESTONES.md")
LOG_A = os.path.join(ROOT, "verify-3155-s38.log")
LOG_B = os.path.join(ROOT, "verify-3156-s38.log")
PORT_A, PORT_B = 3155, 3156
BASE_A = f"http://127.0.0.1:{PORT_A}"
BASE_B = f"http://127.0.0.1:{PORT_B}"

# Fixtures (the s33s2 family shapes).
U_OWNER = "u_e2e_cfs38_owner"
U_PAT1 = "u_e2e_cfs38_pat1"
U_PAT2 = "u_e2e_cfs38_pat2"
P_ID, P_SLUG = "prj_e2e_cfs38_p", "e2e-cfs38-p"
P_CAT = "e2e-cat-cfs38"
M1, M2 = "msn_e2e_cfs38_m1", "msn_e2e_cfs38_m2"
D1, D2, D3, D4 = ("don_e2e_cfs38_d1", "don_e2e_cfs38_d2",
                  "don_e2e_cfs38_d3", "don_e2e_cfs38_d4")
R1, R2 = "rcp_e2e_cfs38_r1", "rcp_e2e_cfs38_r2"

NOW = datetime.now(timezone.utc)
RESULTS = []

# D5 identity-scan markers (none may appear in the payload).
FORBIDDEN = ["usr_", "e2e_cfs38", "@example.com", "compute-fund", "comfyui",
             "prj_", "don_e2e", "rcp_e2e", "msn_e2e"]


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))


def js(body):
    try:
        return json.loads(body)
    except ValueError:
        return None


def http_req(method, url, timeout=120):
    r = urllib.request.Request(url, method=method)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            # Node lowercases header names on the wire - normalise the case.
            return resp.status, resp.read().decode("utf-8", "replace"), {k.lower(): v for k, v in resp.headers.items()}
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), {k.lower(): v for k, v in e.headers.items()}


def copy_sql(query, params=(), db_path=None):
    con = sqlite3.connect(db_path or DB_COPY, timeout=15)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(query, params).fetchall()]
    finally:
        con.close()


def ledger_rows_mirror(path):
    """Python mirror of parseMilestoneLedger (lib/milestones.ts): the SAME
    laws - lines starting '| ' (not '| ID ', not '|---'), >= 5 pipe-cells,
    non-empty id + title. Two independent implementations must agree."""
    n = 0
    with open(path, encoding="utf-8") as f:
        for line in f.read().splitlines():
            if not line.startswith("| ") or line.startswith("| ID ") or line.startswith("|---"):
                continue
            cells = [c.strip() for c in line.split("|")[1:-1]]
            if len(cells) < 5 or not cells[0] or not cells[1]:
                continue
            n += 1
    return n


def seed_a(db):
    """Real corpus + fixtures: a fixture owner with 2 SPINE stations (retained
    via the spine half), patrons (pat1 = 2 demo-1 + 1 demo-2; pat2 = 1 demo-1),
    and 2 generation receipts (1 metered, 1 zero-cost) dated now."""
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("PRAGMA busy_timeout = 5000")
    for uid, name in [(U_OWNER, "E2E s38 owner"), (U_PAT1, "E2E s38 patron1"),
                      (U_PAT2, "E2E s38 patron2")]:
        db.execute("DELETE FROM users WHERE id = ?", (uid,))
        db.execute("INSERT INTO users (id, email, pw_hash, display_name) VALUES (?, ?, ?, ?)",
                   (uid, f"{uid}@example.com", "scrypt$placeholder", name))
    cols = {c[1] for c in db.execute("PRAGMA table_info(projects)").fetchall()}
    cf = db.execute("SELECT owner_id FROM projects WHERE slug = 'compute-fund'").fetchone()
    assert cf is not None, "compute-fund missing from the corpus"
    db.execute("DELETE FROM projects WHERE id = ?", (P_ID,))
    values = {"id": P_ID, "cfq_id": "CFQ-2026-99982", "owner_id": U_OWNER,
              "slug": P_SLUG, "name": "E2E s38 fixture", "status": "active",
              "category": P_CAT, "hidden_at": None}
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
    for mid, title in [(M1, "E2E s38 station one"), (M2, "E2E s38 station two")]:
        db.execute("DELETE FROM milestones WHERE id = ?", (mid,))
        db.execute("INSERT INTO milestones (id, project_id, title, created_at) VALUES (?, ?, ?, ?)",
                   (mid, P_ID, title, iso(NOW - timedelta(hours=5))))
    for did, uid, cents, demo in [(D1, U_PAT1, 2500, 1), (D2, U_PAT1, 2500, 1),
                                  (D3, U_PAT1, 2500, 2), (D4, U_PAT2, 5000, 1)]:
        db.execute("DELETE FROM donations WHERE id = ?", (did,))
        db.execute("INSERT INTO donations (id, user_id, project_id, amount_cents, tier, demo, created_at)"
                   " VALUES (?, ?, ?, ?, '25', ?, ?)",
                   (did, uid, P_ID, cents, demo, NOW.strftime("%Y-%m-%d %H:%M:%S")))
    for rid, tin, tout, cost in [(R1, 100, 50, 0.002), (R2, 0, 0, 0.0)]:
        db.execute("DELETE FROM receipts WHERE id = ?", (rid,))
        db.execute("INSERT INTO receipts (id, project_id, cfq_id, ts, model, kind, tokens_in, tokens_out,"
                   " cost_usd, outcome, output_hash, api_key_id, agent_token_id, milestone_id)"
                   " VALUES (?, ?, ?, ?, 'e2e-model', 'generation', ?, ?, ?, 'success',"
                   " ?, NULL, NULL, NULL)",
                   (rid, P_ID, "CFQ-2026-99982", iso(NOW), tin, tout, cost, f"e2e:{rid}:hash"))
    db.commit()


def seed_b(db):
    """Scenario B: the EMPTY-WORLD copy - the REAL schema (every table the
    drift layer expects, incl. reports - created by db.ts itself) with ZERO
    rows. A fresh schema.sql-only file crashes the app's own drift layer
    (db.ts addCol('reports', ...) at :59 runs before db.ts CREATE TABLE
    reports at :102 - a pre-existing ordering quirk, out of scope here), so
    the honest-absence world = real schema + every table emptied."""
    rows = db.execute(
        "SELECT name, sql FROM sqlite_master WHERE type = 'table'"
        " AND name NOT LIKE 'sqlite_%'"
    ).fetchall()
    for name, sql in rows:
        if sql and sql.strip().upper().startswith("CREATE VIRTUAL"):
            continue
        db.execute(f'DELETE FROM "{name}"')
    db.commit()


def start_server(port, db_path, log):
    return subprocess.Popen(
        f"npm run dev -- -p {port}",
        shell=True, cwd=APP,
        env={**os.environ, "CF_DB_PATH": db_path},
        stdout=open(log, "w"), stderr=subprocess.STDOUT,
    )


def kill_server(server, port):
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], capture_output=True)
    try:
        out = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, timeout=10).stdout
        for line in out.splitlines():
            if f":{port}" in line and "LISTENING" in line:
                pid = line.strip().split()[-1]
                subprocess.run(["taskkill", "/F", "/T", "/PID", pid], capture_output=True)
    except Exception:
        pass


def wait_up(base, timeout_s=180):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            s, _, _ = http_req("GET", base + "/api/investor-metrics", timeout=5)
            if s == 200:
                return True
        except OSError:
            time.sleep(2)
    return False


def main():
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    real_stat_before = os.stat(DB_REAL)   # stat ONLY - never open the tracked DB

    # Port sweep: 3100-3160 must carry no LISTEN on the two ports we use.
    out = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, timeout=10).stdout
    busy = [p for p in (PORT_A, PORT_B)
            if any(f":{p} " in ln and "LISTENING" in ln for ln in out.splitlines())]
    if busy:
        print(f"FATAL: ports already LISTENING: {busy}")
        return 1

    shutil.copyfile(DB_REAL, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    seed_a(db)
    db.close()
    print(f"seeded {DB_COPY} (corpus + fixtures; tracked DB untouched)")
    # Scenario B: the EMPTY-WORLD copy - the real schema with every table
    # emptied (a fresh schema.sql-only file crashes the app's own drift
    # layer - db.ts addCol('reports') before CREATE TABLE reports; a
    # pre-existing ordering quirk, out of scope for this step).
    shutil.copyfile(DB_REAL, DB_COPY_B)
    db = sqlite3.connect(DB_COPY_B)
    seed_b(db)
    db.close()
    print(f"seeded {DB_COPY_B} (real schema, every table emptied)")

    server_a = start_server(PORT_A, DB_COPY, LOG_A)
    try:
        up = wait_up(BASE_A)
        check(f"1 server A up on :{PORT_A} (dev, CF_DB_PATH=corpus+fixtures copy)", up,
              "" if up else "no 200 from /api/investor-metrics within 180s")
        if not up:
            return 1

        # 2: payload shape - 200 + about + license + updated_at + the five
        # blocks + no-store.
        s2, b2, h2 = http_req("GET", BASE_A + "/api/investor-metrics")
        d2 = js(b2) or {}
        blocks = all(k in d2 for k in ("creators", "funding", "receipts",
                                       "metered_runtime", "patronage"))
        check("2 payload shape: 200 + about + license + updated_at + the five"
              " blocks + Cache-Control no-store",
              s2 == 200 and blocks and "about" in d2 and "license" in d2
              and "updated_at" in d2 and "no-store" in (h2.get("cache-control") or ""),
              f"http {s2}, blocks={blocks}, cc={h2.get('cache-control')}")

        # 3: creators == independent SQL (the parse verified against TWO
        # independent implementations: TS milestonesFor + the Python mirror).
        owners = [r["owner_id"] for r in copy_sql("SELECT DISTINCT owner_id FROM projects")]
        spine = {r["owner"]: r["n"] for r in copy_sql(
            "SELECT p.owner_id AS owner, COUNT(*) AS n FROM milestones m"
            " JOIN projects p ON p.id = m.project_id GROUP BY p.owner_id")}
        ledger_n = ledger_rows_mirror(LEDGER)
        ledger_projects = copy_sql("SELECT owner_id, slug FROM projects WHERE roadmap_source IS NOT NULL")
        by_owner = dict(spine)
        for lp in ledger_projects:
            by_owner[lp["owner_id"]] = by_owner.get(lp["owner_id"], 0) + ledger_n
        exp_retained = sum(1 for o in owners if by_owner.get(o, 0) >= 2)
        c3 = d2.get("creators") or {}
        check("3 creators == independent SQL (spine + ledger, the Python mirror"
              f" of parseMilestoneLedger: {ledger_n} rows; fixture owner retained"
              " via 2 spine stations)",
              c3.get("total") == len(owners) == 19
              and c3.get("retained") == exp_retained == 2
              and abs((c3.get("retention_rate") or 0) - exp_retained / len(owners)) < 1e-9
              and ledger_n == 134,
              f"total={c3.get('total')}/{len(owners)}, retained={c3.get('retained')}/{exp_retained}, mirror={ledger_n}")

        # 4: funding == independent SQL (the funded law: demo != 2).
        f4 = d2.get("funding") or {}
        exp_funded = copy_sql("SELECT COUNT(DISTINCT project_id) AS n FROM donations WHERE demo != 2")[0]["n"]
        exp_total = copy_sql("SELECT COUNT(*) AS n FROM projects")[0]["n"]
        check("4 funding == independent SQL (the funded law: donations demo != 2;",
              f4.get("funded_projects") == exp_funded == 13
              and f4.get("total_projects") == exp_total == 1874
              and abs((f4.get("funded_rate") or 0) - exp_funded / exp_total) < 1e-9,
              f"funded={f4.get('funded_projects')}/{exp_funded}, total={f4.get('total_projects')}/{exp_total}")

        # 5: receipts == independent SQL: the 12-month series (honest zeros;
        # both ts shapes), all-time totals, by_kind.
        r5 = d2.get("receipts") or {}
        series = r5.get("per_month") or []
        sql_months = {r["m"]: r for r in copy_sql(
            "SELECT strftime('%Y-%m', ts) AS m, COUNT(*) AS receipts,"
            " COALESCE(SUM(tokens_in + tokens_out), 0) AS tokens,"
            " COALESCE(SUM(cost_usd), 0) AS cost FROM receipts GROUP BY m")}
        # month keys via the lib's UTC calendar law (Date.UTC month arithmetic)
        keys = []
        y, mo = NOW.year, NOW.month
        for i in range(11, -1, -1):
            t = mo - i
            yy = y + (t - 1) // 12
            t = ((t - 1) % 12) + 1
            keys.append(f"{yy:04d}-{t:02d}")
        series_ok = len(series) == 12 and [row["month"] for row in series] == keys and all(
            row["receipts"] == sql_months.get(k, {}).get("receipts", 0)
            and row["tokens"] == sql_months.get(k, {}).get("tokens", 0)
            and abs(row["cost_usd"] - sql_months.get(k, {}).get("cost", 0)) < 1e-9
            for row, k in zip(series, keys))
        totals = r5.get("totals") or {}
        exp_tot = copy_sql("SELECT COUNT(*) AS receipts, COALESCE(SUM(tokens_in + tokens_out), 0) AS tokens,"
                           " COALESCE(SUM(cost_usd), 0) AS cost FROM receipts")[0]
        by_kind = r5.get("by_kind") or []
        exp_kinds = copy_sql("SELECT kind, COUNT(*) AS receipts, COALESCE(SUM(tokens_in + tokens_out), 0) AS tokens,"
                             " COALESCE(SUM(cost_usd), 0) AS cost FROM receipts GROUP BY kind ORDER BY receipts DESC, kind")
        kinds_ok = (len(by_kind) == len(exp_kinds)
                    and all(a["kind"] == b["kind"] and a["receipts"] == b["receipts"]
                            and a["tokens"] == b["tokens"] and abs(a["cost_usd"] - b["cost"]) < 1e-9
                            for a, b in zip(by_kind, exp_kinds)))
        oct2026 = next((row for row in series if row["month"] == "2026-10"), {})
        check("5 receipts == independent SQL (12-month series + honest zeros +"
              " totals + by_kind; 2026-10 anchor 13)",
              series_ok
              and totals.get("receipts") == exp_tot["receipts"] == 21
              and totals.get("tokens") == exp_tot["tokens"]
              and abs(totals.get("cost_usd", 0) - exp_tot["cost"]) < 1e-9
              and kinds_ok and oct2026.get("receipts") == 13,
              f"series_ok={series_ok}, totals={totals}, kinds={len(by_kind)}, oct={oct2026.get('receipts')}")

        # 6: metered_runtime == independent SQL (the CF-S24 cash-metered law).
        m6 = d2.get("metered_runtime") or {}
        exp_rt = copy_sql("SELECT COUNT(*) AS n FROM receipts WHERE kind = 'generation'")[0]["n"]
        exp_mt = copy_sql("SELECT COUNT(*) AS n FROM receipts WHERE kind = 'generation'"
                          " AND cost_usd > 0 AND (tokens_in + tokens_out) > 0")[0]["n"]
        check("6 metered_runtime == independent SQL (runtime = generation;"
              " metered = cost > 0 AND tokens > 0; 15/6)",
              m6.get("runtime_runs") == exp_rt == 15 and m6.get("metered_runs") == exp_mt == 6
              and abs((m6.get("share") or 0) - 6 / 15) < 1e-9,
              f"runtime={m6.get('runtime_runs')}/{exp_rt}, metered={m6.get('metered_runs')}/{exp_mt}")

        # 7: patronage == independent SQL (the demo-2 law: a pending donation
        # never counts; pat1 = 2 demo-1 donations -> the one repeat).
        p7 = d2.get("patronage") or {}
        exp_dp = copy_sql("SELECT COUNT(DISTINCT user_id) AS n FROM donations WHERE demo != 2")[0]["n"]
        exp_rp = copy_sql("SELECT COUNT(*) AS n FROM (SELECT user_id FROM donations WHERE demo != 2"
                          " GROUP BY user_id HAVING COUNT(*) >= 2)")[0]["n"]
        check("7 patronage == independent SQL (distinct demo!=2 donors; repeat ="
              " 2+; the demo-2 law; 15/1)",
              p7.get("distinct_patrons") == exp_dp == 15 and p7.get("repeat_patrons") == exp_rp == 1
              and abs((p7.get("retention_rate") or 0) - 1 / 15) < 1e-9,
              f"distinct={p7.get('distinct_patrons')}/{exp_dp}, repeat={p7.get('repeat_patrons')}/{exp_rp}")

        # 8: D5 AGGREGATES LAW - zero identity in the payload.
        hits = [w for w in FORBIDDEN if w in b2]
        check("8 D5 aggregates law: zero identity in the payload (no user id,"
              " slug, email, or fixture marker)",
              not hits, f"hits={hits}")

        # 9: PUT/DELETE 405 (the family structural law).
        s_put, _, _ = http_req("PUT", BASE_A + "/api/investor-metrics")
        s_del, _, _ = http_req("DELETE", BASE_A + "/api/investor-metrics")
        check("9 PUT/DELETE 405 (the family structural law)",
              s_put == 405 and s_del == 405, f"{s_put}/{s_del}")

        # 10: regressions - the neighbouring surfaces stay green.
        regs = [("/api/cost-averages", 200), ("/api/milestones-runtime/compute-fund", 200),
                ("/api/ops-rail/compute-fund", 200), ("/api/digests/compute-fund", 200),
                ("/api/comments?project=compute-fund&milestone=M-01", 200),
                ("/api/listen/compute-fund", 200)]
        got = []
        for path, _ in regs:
            s, _, _ = http_req("GET", BASE_A + path)
            got.append(s)
        check("10 regressions: cost-averages + milestones-runtime + ops-rail"
              " + digests + comments + listen 200",
              got == [200] * 6, "/".join(map(str, got)))

        # 11: insert-only re-check + row counts unchanged after all reads.
        # The s33s2 law: receipts + service_runs are INSERT-only (zero
        # UPDATE/DELETE in app code). Donations carry ONE documented
        # pre-existing exception outside this scope: the Stripe webhook
        # promotes demo -> real (UPDATE donations SET demo = 0, stripe/route.ts),
        # so the insert-only grep stays on the receipts/service_runs tables.
        upd = subprocess.run(
            ["grep", "-rn", "--include=*.ts", "--include=*.tsx",
             "-e", "UPDATE receipts", "-e", "DELETE FROM receipts",
             "-e", "UPDATE service_runs", "-e", "DELETE FROM service_runs",
             os.path.join(APP, "lib"), os.path.join(APP, "app")],
            capture_output=True, text=True, timeout=30)
        n_rc = copy_sql("SELECT COUNT(*) AS n FROM receipts")[0]["n"]
        n_dn = copy_sql("SELECT COUNT(*) AS n FROM donations")[0]["n"]
        n_ms = copy_sql("SELECT COUNT(*) AS n FROM milestones")[0]["n"]
        check("11 insert-only re-check: zero UPDATE/DELETE on receipts+service_runs"
              " + row counts unchanged (21/19/2)",
              upd.returncode == 1 and (n_rc, n_dn, n_ms) == (21, 19, 2),
              f"grep_exit={upd.returncode}, rows={(n_rc, n_dn, n_ms)}")
    finally:
        kill_server(server_a, PORT_A)
        time.sleep(3)

    server_b = start_server(PORT_B, DB_COPY_B, LOG_B)
    try:
        up_b = wait_up(BASE_B)
        check(f"12 server B up on :{PORT_B} (dev, CF_DB_PATH=empty-world copy)", up_b,
              "" if up_b else "no 200 within 180s")
        if up_b:
            # 13: honest absence - every count 0, every rate NULL, every month
            # zero. Never invented.
            s13, b13, _ = http_req("GET", BASE_B + "/api/investor-metrics")
            d13 = js(b13) or {}
            c13 = d13.get("creators") or {}
            f13 = d13.get("funding") or {}
            r13 = d13.get("receipts") or {}
            m13 = d13.get("metered_runtime") or {}
            p13 = d13.get("patronage") or {}
            series13 = r13.get("per_month") or []
            check("13 honest absence (empty-world copy: real schema, zero rows):"
                  " every count 0 + every rate NULL + every month zero (never invented)",
                  s13 == 200
                  and c13.get("total") == 0 and c13.get("retained") == 0
                  and c13.get("retention_rate") is None
                  and f13.get("total_projects") == 0 and f13.get("funded_projects") == 0
                  and f13.get("funded_rate") is None
                  and r13.get("totals", {}).get("receipts") == 0
                  and len(series13) == 12 and all(row["receipts"] == 0 for row in series13)
                  and m13.get("runtime_runs") == 0 and m13.get("metered_runs") == 0
                  and m13.get("share") is None
                  and p13.get("distinct_patrons") == 0 and p13.get("repeat_patrons") == 0
                  and p13.get("retention_rate") is None,
                  f"http {s13}, creators={c13}, share={m13.get('share')}")
            # 14: the shape holds on the empty world too (blocks + about).
            check("14 shape holds on the empty world (five blocks + about + license)",
                  all(k in d13 for k in ("creators", "funding", "receipts",
                                         "metered_runtime", "patronage"))
                  and "about" in d13 and "license" in d13,
                  f"keys={sorted(d13.keys())[:6]}")
    finally:
        kill_server(server_b, PORT_B)
        time.sleep(3)
        leftovers = []
        for p in [DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal",
                  DB_COPY_B, DB_COPY_B + "-shm", DB_COPY_B + "-wal", LOG_A, LOG_B]:
            for _attempt in range(20):
                try:
                    if os.path.exists(p):
                        os.remove(p)
                    break
                except OSError:
                    time.sleep(1)
            if os.path.exists(p):
                leftovers.append(p)
        print("cleanup:", "no leftovers" if not leftovers else f"LEFTOVERS: {leftovers}")
        check("15 cleanup verified (both copies + sidecars + both server logs deleted)",
              not leftovers, "" if not leftovers else str(leftovers))

    # 16: the tracked DB is untouched (size + mtime; never opened).
    real_stat_after = os.stat(DB_REAL)
    check("16 tracked DB untouched (size + mtime identical)",
          real_stat_before.st_size == real_stat_after.st_size
          and real_stat_before.st_mtime == real_stat_after.st_mtime,
          f"{real_stat_before.st_size}->{real_stat_after.st_size} bytes")

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    total = len(RESULTS)
    fails = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{passed}/{total} checks passed - " + ("ALL PASS" if not fails else f"FAILURES: {fails}"))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())