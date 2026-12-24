#!/usr/bin/env python3
"""CF-S33 step 2 - the OPS-LINE CONSUMPTION SURFACE (V3-22, the rail rendered
on Compute Fund's own page - 'shown on the ops line'). The step-1 spine
(shipped 8f27dad) proved storage + read law + write law; THIS step is the
read-side consumer: NEW app/components/ops-rail.tsx (ONE SOURCE consumer of
the EXISTING /api/ops-rail/[slug] payload - zero new API routes, zero new
write paths) + the gated mount slug === 'compute-fund' on BOTH project-page
surfaces (the V3-22 scope law 'Compute Fund's own project page' + the
in-repo TransitMap gate precedent).

Laws proven here (the family pattern):
  - The component source ships: it consumes /api/ops-rail/ and carries ZERO
    write methods (the rail is read-only on the surface; the V3-22
    insert-only law lives server-side).
  - The mount source: both page files import OpsRail behind the
    slug === 'compute-fund' gate.
  - The SSR gate: /project/compute-fund serves the rail shell (the header +
    aria-label + the loading line are in the SSR HTML - the page renders
    synchronously from lib/data, so the gate is verifiable over plain HTTP);
    /project/jev-triage (a seed project) serves the SAME page shape with NO
    ops rail - the gate holds ('Compute Fund only').
  - The /p/[slug] surface: the page serves 200; its content renders
    client-side after the pubproj fetch (the established page shape: meta
    null -> 'loading...'), so the SSR-shell assertion applies to
    /project/[slug] only - recorded honestly; the /p mount is proven via
    the source gate + the built-chunk literals.
  - Honest absence (the surface's first-paint data state): the real-corpus
    compute-fund rail has NO runs (the rail goes live with the first
    consumer, CF-S30 step 2): zero totals + empty list, never invented.
  - The field-level data contract the component maps: the fixture rail
    (P) serves count 3 + field-level read-back + totals == independent SQL +
    newest-first + by_kind == independent SQL (the s33s1 laws re-proven
    through the consumer's endpoint).
  - Built-chunk literals ship (the s28s2/s31 precedent: the affordance is a
    client component).
  - The hide path: the API 404s an unknown slug (the component hides the
    section on !r.ok - the pubproj laws live server-side).
  - PUT/DELETE 405 + zero new API routes under /api/ops-rail +
    globals.css untouched (the map-lane law) + INSERT-ONLY re-check.
  - Regressions: comments + listen + ops-rail + digests + cost-averages +
    milestones-runtime 200.
  - The tracked DB is os.stat-only, never opened.

Authentication: none needed (the surface is read-only and public - V3-22
'Both public'); the fixture seeding reuses the s33s1 family shapes.
Throwaway copy cf-verify-cfs33s2.db via CF_DB_PATH; dev :3153 (3100-3152
sweep: no LISTEN); tree-kill-first cleanup + port-kill fallback.

Run AFTER the build gate (npm run build) - check 8 scans the built chunks.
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
DB_COPY = os.path.join(APP, "cf-verify-cfs33s2.db")
SERVER_LOG = os.path.join(ROOT, "verify-3153-s33-2.log")
PORT = 3153
BASE_URL = f"http://127.0.0.1:{PORT}"

# Fixture projects + runs (the s33s1 family shapes).
P_ID, P_SLUG = "prj_e2e_cfs33s2_p", "e2e-cfs33s2-p"
U_OWNER = "u_e2e_cfs33s2_owner"
U_STRANGER = "u_e2e_cfs33s2_stranger"
P_CAT = "e2e-cat-cfs33s2"

R1 = "srv_e2e_cfs33s2_r1"   # P digest   ago(3) 1200/800 0.0025
R2 = "srv_e2e_cfs33s2_r2"   # P digest   ago(2)  900/600 0.0015
R3 = "srv_e2e_cfs33s2_r3"   # P insight  ago(1)  400/300 0.0005

NOW = datetime.now(timezone.utc)
RESULTS = []

# Negative-gate seed slug (lib/data.ts: a non-compute-fund seed project whose
# /project/[slug] page renders fully at SSR from lib/data).
OTHER_SLUG = "jev-triage"


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def ago(hours=0):
    return iso(NOW - timedelta(hours=hours))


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


def req(method, path, timeout=90):
    return http_req(method, BASE_URL + path, timeout=timeout)


def copy_sql(query, params=()):
    con = sqlite3.connect(DB_COPY, timeout=15)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(query, params).fetchall()]
    finally:
        con.close()


def seed(db):
    """Schema + fixtures pre-start (the s33s1 family shapes). NO service runs
    for compute-fund - the real-corpus honest absence is the surface's
    first-paint data state."""
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("PRAGMA busy_timeout = 5000")
    for uid, name in [(U_OWNER, "E2E s33 step2 owner"), (U_STRANGER, "E2E s33 step2 stranger")]:
        db.execute("DELETE FROM users WHERE id = ?", (uid,))
        db.execute("INSERT INTO users (id, email, pw_hash, display_name) VALUES (?, ?, ?, ?)",
                   (uid, f"{uid}@example.com", "scrypt$placeholder", name))
    cols = {c[1] for c in db.execute("PRAGMA table_info(projects)").fetchall()}
    cf = db.execute("SELECT owner_id FROM projects WHERE slug = 'compute-fund'").fetchone()
    assert cf is not None, "compute-fund missing from the corpus"
    for pid, slug, name, status, hidden, cfq, owner in [
        (P_ID, P_SLUG, "E2E s33 step2 fixture", "active", None, "CFQ-2026-99981", U_OWNER),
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
    runs = [
        (R1, P_ID, "CFQ-2026-99981", "digest", "platform-digest", 1200, 800, 0.0025,
         "digest generation pass over M-01", ago(3)),
        (R2, P_ID, "CFQ-2026-99981", "digest", "platform-digest", 900, 600, 0.0015,
         "digest generation pass over M-02", ago(2)),
        (R3, P_ID, "CFQ-2026-99981", "insight", "platform-insight", 400, 300, 0.0005,
         "insight pass over the signals feed", ago(1)),
    ]
    for rid, pid, cfq, kind, model, tin, tout, cost, detail, ts in runs:
        rcpt = f"rcp_e2e_cfs33s2_{rid[-2:]}"
        db.execute("DELETE FROM receipts WHERE id = ?", (rcpt,))
        db.execute("INSERT INTO receipts (id, project_id, cfq_id, ts, model, kind, tokens_in, tokens_out, cost_usd, outcome, output_hash, api_key_id, agent_token_id, milestone_id)"
                   " VALUES (?, ?, ?, ?, ?, 'service_run', ?, ?, ?, 'success', ?, NULL, NULL, NULL)",
                   (rcpt, pid, cfq, ts, model, tin, tout, cost, f"srv:{rid}:recorded"))
        db.execute("DELETE FROM service_runs WHERE id = ?", (rid,))
        db.execute("INSERT INTO service_runs (id, project_id, kind, model, tokens_in, tokens_out, cost_usd, detail, ran_at, receipt_id)"
                   " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (rid, pid, kind, model, tin, tout, cost, detail, ts, rcpt))
    db.commit()


def main():
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    real_stat_before = os.stat(DB_REAL)   # stat ONLY - never open the tracked DB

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
        check("1 server up on :3153 (dev, CF_DB_PATH=copy)", up,
              "" if up else "no 200 from /api/ops-rail within 180s")
        if not up:
            return 1

        # 2: the component source ships: it consumes /api/ops-rail/ and
        # carries ZERO write methods (read-only surface; the V3-22
        # insert-only law lives server-side).
        comp_path = os.path.join(APP, "components", "ops-rail.tsx")
        comp = open(comp_path, encoding="utf-8").read() if os.path.exists(comp_path) else ""
        check("2 component source: consumes /api/ops-rail/ + zero write methods",
              bool(comp) and "/api/ops-rail/" in comp and "method:" not in comp,
              f"bytes={len(comp)}")

        # 3: the mount source: both project-page surfaces import OpsRail
        # behind the slug === 'compute-fund' gate.
        pv = open(os.path.join(APP, "app", "project", "[slug]", "project-view.tsx"),
                  encoding="utf-8").read()
        pc = open(os.path.join(APP, "app", "p", "[slug]", "project-client.tsx"),
                  encoding="utf-8").read()
        gate_pv = 'slug === "compute-fund" && <OpsRail' in pv
        gate_pc = 'slug === "compute-fund" && <OpsRail' in pc
        check("3 mount source: both surfaces import OpsRail behind the"
              " compute-fund gate",
              'import OpsRail from "../../../components/ops-rail"' in pv and gate_pv
              and 'import OpsRail from "../../../components/ops-rail"' in pc and gate_pc,
              f"project-view={gate_pv}, project-client={gate_pc}")

        # 4: the SSR gate - /project/compute-fund serves the rail shell (the
        # page renders synchronously from lib/data, so the gate is verifiable
        # over plain HTTP): header + aria-label + the loading line.
        s, html = req("GET", "/project/compute-fund")
        check("4 SSR gate: /project/compute-fund 200 + the rail shell in the"
              " SSR HTML (OPS RAIL + operations rail + loading line)",
              s == 200 and "OPS RAIL" in html and 'aria-label="operations rail"' in html
              and "loading the platform" in html,
              f"http {s}, OPS RAIL={'OPS RAIL' in html}, aria={'operations rail' in html}")

        # 5: the gate holds elsewhere - a seed project page (full SSR render
        # from lib/data) carries NO ops rail ('Compute Fund only').
        s2, html2 = req("GET", f"/project/{OTHER_SLUG}")
        check(f"5 gate holds: /project/{OTHER_SLUG} 200 + NO ops rail in the SSR HTML",
              s2 == 200 and "OPS RAIL" not in html2,
              f"http {s2}, OPS RAIL={'OPS RAIL' in html2}")

        # 6: honest absence - the REAL corpus compute-fund has no service
        # runs (the rail goes live with the first consumer, CF-S30 step 2):
        # zero totals + empty list, never invented.
        s6, b6 = req("GET", "/api/ops-rail/compute-fund")
        d6 = js(b6) or {}
        rail6 = d6.get("rail") or {}
        totals6 = rail6.get("totals") or {}
        check("6 honest absence: real-corpus compute-fund rail 200 + zero totals"
              " + empty list (the surface's first-paint data state)",
              s6 == 200 and d6.get("count") == 0 and rail6.get("runs") == []
              and totals6.get("runs") == 0 and totals6.get("tokens_in") == 0
              and totals6.get("tokens_out") == 0 and totals6.get("cost_usd") == 0,
              f"http {s6}, count={d6.get('count')}, totals={totals6}")

        # 7: the field-level data contract the component maps (the fixture
        # rail P): count 3 + R1 field-level + totals == independent SQL +
        # newest-first + by_kind == independent SQL.
        s7, b7 = req("GET", f"/api/ops-rail/{P_SLUG}")
        d7 = js(b7) or {}
        rail7 = d7.get("rail") or {}
        runs7 = rail7.get("runs") or []
        r1 = next((x for x in runs7 if x.get("id") == R1), {})
        t = copy_sql("SELECT COUNT(*) AS runs, COALESCE(SUM(tokens_in),0) AS tin,"
                     " COALESCE(SUM(tokens_out),0) AS tout, COALESCE(SUM(cost_usd),0) AS cost"
                     " FROM service_runs WHERE project_id = ?", (P_ID,))[0]
        totals7 = rail7.get("totals") or {}
        totals_ok = (totals7.get("runs") == t["runs"] == 3
                     and totals7.get("tokens_in") == t["tin"] == 2500
                     and totals7.get("tokens_out") == t["tout"] == 1700
                     and abs((totals7.get("cost_usd") or 0) - t["cost"]) < 1e-9)
        order_ok = [x.get("id") for x in runs7] == [R3, R2, R1]
        bk7 = rail7.get("by_kind") or []
        bk_sql = copy_sql("SELECT kind, COUNT(*) AS runs, COALESCE(SUM(tokens_in),0) AS tin,"
                          " COALESCE(SUM(tokens_out),0) AS tout, COALESCE(SUM(cost_usd),0) AS cost"
                          " FROM service_runs WHERE project_id = ? GROUP BY kind"
                          " ORDER BY runs DESC, kind", (P_ID,))
        bk_ok = (len(bk7) == len(bk_sql) == 2
                 and all(a["kind"] == b["kind"] and a["runs"] == b["runs"]
                         and a["tokens_in"] == b["tin"] and a["tokens_out"] == b["tout"]
                         and abs(a["cost_usd"] - b["cost"]) < 1e-9
                         for a, b in zip(bk7, bk_sql)))
        r1_ok = (r1.get("kind") == "digest" and r1.get("model") == "platform-digest"
                 and r1.get("tokens_in") == 1200 and r1.get("tokens_out") == 800
                 and abs((r1.get("cost_usd") or 0) - 0.0025) < 1e-9
                 and r1.get("detail") == "digest generation pass over M-01"
                 and r1.get("receipt_id") == f"rcp_e2e_cfs33s2_{R1[-2:]}")
        check("7 field-level data contract: count 3 + R1 read-back + totals =="
              " independent SQL + newest-first + by_kind == SQL",
              s7 == 200 and d7.get("count") == 3 and r1_ok and totals_ok
              and order_ok and bk_ok,
              f"http {s7}, count={d7.get('count')}, totals_ok={totals_ok}, order_ok={order_ok}, bk_ok={bk_ok}")

        # 8: built-chunk literals ship (the s28s2/s31 precedent: the
        # affordance is a client component). Run AFTER the build gate.
        chunks_dir = os.path.join(APP, ".next", "static", "chunks")
        literals = ["OPS RAIL", "V3-22", "operations rail", "No service runs recorded yet"]
        found = {lit: 0 for lit in literals}
        if os.path.isdir(chunks_dir):
            for dirpath, _dirs, files in os.walk(chunks_dir):
                for fn in files:
                    if not fn.endswith(".js"):
                        continue
                    try:
                        src = open(os.path.join(dirpath, fn), encoding="utf-8", errors="replace").read()
                    except OSError:
                        continue
                    for lit in literals:
                        if lit in src:
                            found[lit] += 1
        check("8 built-chunk literals ship (OPS RAIL / V3-22 / operations rail"
              " / the honest-absence line)",
              all(v >= 1 for v in found.values()), str(found))

        # 9: the /p/[slug] surface serves 200. Recorded limit: its content
        # renders client-side after the pubproj fetch (meta null ->
        # 'loading...'), so the SSR-shell assertion applies to /project/
        # [slug] only; the /p mount is proven via check 3 (source gate) +
        # check 8 (built-chunk literals).
        s9, _ = req("GET", "/p/compute-fund")
        check("9 /p/compute-fund surface 200 (client-rendered content - the"
              " established page shape; the mount proven via checks 3+8)",
              s9 == 200, f"http {s9}")

        # 10: the hide path - the API 404s an unknown slug (the component
        # hides the section on !r.ok; the pubproj laws live server-side).
        s10, _ = req("GET", "/api/ops-rail/e2e-cfs33s2-nope")
        check("10 hide path: unknown slug API 404 (the component hides on !r.ok)",
              s10 == 404, f"http {s10}")

        # 11: PUT/DELETE 405 (the family structural law; the surface adds no
        # write path).
        s_put, _ = req("PUT", f"/api/ops-rail/{P_SLUG}")
        s_del, _ = req("DELETE", f"/api/ops-rail/{P_SLUG}")
        check("11 PUT/DELETE 405 (the family structural law)",
              s_put == 405 and s_del == 405, f"{s_put}/{s_del}")

        # 12: zero new API routes under /api/ops-rail (only the step-1 [slug]
        # route exists - the surface is a pure consumer).
        rail_dir = os.path.join(APP, "app", "api", "ops-rail")
        routes = []
        for dirpath, _dirs, files in os.walk(rail_dir):
            for fn in files:
                if fn == "route.ts":
                    routes.append(os.path.relpath(os.path.join(dirpath, fn), rail_dir))
        check("12 zero new API routes: only the step-1 [slug]/route.ts exists",
              routes == [os.path.join("[slug]", "route.ts")], str(routes))

        # 13: globals.css untouched (the map-lane law).
        g = subprocess.run(["git", "-C", ROOT, "diff", "--quiet", "--", "app/app/globals.css"],
                           capture_output=True, timeout=30)
        check("13 globals.css untouched (the map-lane law)",
              g.returncode == 0, f"git_diff_exit={g.returncode}")

        # 14: regressions - the neighbouring surfaces stay green.
        s_c1, _ = req("GET", "/api/comments?project=compute-fund&milestone=M-01")
        s_c2, _ = req("GET", "/api/listen/compute-fund")
        s_c3, _ = req("GET", "/api/ops-rail/compute-fund")
        s_c4, _ = req("GET", "/api/cost-averages")
        s_c5, _ = req("GET", "/api/milestones-runtime/compute-fund")
        s_c6, _ = req("GET", "/api/digests/compute-fund")
        check("14 regressions: comments + listen + ops-rail + cost-averages"
              " + milestones-runtime + digests 200",
              s_c1 == 200 and s_c2 == 200 and s_c3 == 200 and s_c4 == 200
              and s_c5 == 200 and s_c6 == 200,
              f"{s_c1}/{s_c2}/{s_c3}/{s_c4}/{s_c5}/{s_c6}")

        # 15: INSERT-ONLY re-check - zero UPDATE/DELETE on service_runs in
        # app code + the rows are unchanged after every read above.
        upd = subprocess.run(
            ["grep", "-rn", "--include=*.ts", "--include=*.tsx", "-e", "UPDATE service_runs",
             "-e", "DELETE FROM service_runs", os.path.join(APP, "lib"),
             os.path.join(APP, "app")],
            capture_output=True, text=True, timeout=30)
        n_after = copy_sql("SELECT COUNT(*) AS n FROM service_runs")[0]["n"]
        check("15 insert-only re-check: zero UPDATE/DELETE on service_runs"
              " + row count unchanged after all reads",
              upd.returncode == 1 and n_after == 3,
              f"grep_exit={upd.returncode}, rows={n_after}")

        # 16: the tracked DB is untouched (size + mtime; never opened).
        real_stat_after = os.stat(DB_REAL)
        check("16 tracked DB untouched (size + mtime identical)",
              real_stat_before.st_size == real_stat_after.st_size
              and real_stat_before.st_mtime == real_stat_after.st_mtime,
              f"{real_stat_before.st_size}->{real_stat_after.st_size} bytes")
    finally:
        # tree-kill FIRST (the zombier npm children hold file handles on
        # Windows) + the port-kill fallback (the CF-S30 harness note).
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