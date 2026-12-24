#!/usr/bin/env python3
"""CF-S32 step 1 verification: the creator dashboard (spec V3-21, main tree).

Laws pinned on a THROWAWAY COPY of the tracked DB (CF_DB_PATH):
  - 401 anon on both dashboard endpoints (signed-in law);
  - owner scoping: the dashboard lists ONLY the caller's projects;
  - fund == independent SQL == db.projectFundState ONE SOURCE (CF-S24);
  - first-visit law: null last_seen stamp -> everything unseen;
  - visit law: compute-then-stamp; a second visit counts nothing newer;
  - since-floor law: resetting the stamp to an old date re-counts only
    comments at-or-after it (independent SQL proves the floor);
  - signals summary: by-kind counts + standing total == independent SQL
    (words free, weight earned - anonymous standing 0);
  - insight view: owner-only (stranger/unknown 404 - existence never
    confirmed), engagement newest-first with author names + weights +
    flag reasons, slot laws (CF-S28 step 5: endorsed drafts = the CF-S28 tray
    payload; digest CF-S30 honest absence);
  - last_seen_at drift column lands via the lib-level lazy ALTER;
  - regressions: /api/milestones-spend (CF-S24) + /api/comments (CF-S29);
  - tracked DB NEVER opened (os.stat size+mtime only - step-6 lesson);
  - cleanup: tree-kill FIRST (step-5 harness note), no leftovers.

Harness: dev server :3129, throwaway copy cf-verify-cfs32.db via CF_DB_PATH.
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
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
DB_REAL = os.path.join(APP, "compute-fund.db")
DB_COPY = os.path.join(APP, "cf-verify-cfs32.db")
ENV_LOCAL = os.path.join(APP, ".env.local")
SERVER_LOG = os.path.join(ROOT, "verify-cfs32-3129.log")
PORT = 3129
BASE_URL = f"http://127.0.0.1:{PORT}"

CF_ID = "prj_ac5a064f8f644b5d"          # compute-fund (real corpus row)
CF_SLUG = "compute-fund"
U_OWNER = "usr_v_cfs32_owner"
U_STRANGER = "usr_v_cfs32_stranger"
P_OWN = "prj_v_cfs32_own"
P_OWN_SLUG = "verify-cfs32-own"
P_OTHER = "prj_v_cfs32_oth"
P_OTHER_SLUG = "verify-cfs32-oth"

OLD_TS = "2026-12-01T00:00:00.000Z"
NEW_TS = "2026-12-21T00:00:00.000Z"
FLAG_TS = "2026-12-21T12:00:00.000Z"
RESET_TS = "2026-12-20T00:00:00.000Z"

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))


def read_secret():
    """CF_AUTH_SECRET from app/.env.local if present, else the dev default.
    Never printed (established harness discipline)."""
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


def js(body):
    try:
        return json.loads(body)
    except Exception:
        return None


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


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
    except (urllib.error.URLError, OSError) as e:
        return 0, str(e)


def req(method, path, cookie=None, payload=None, timeout=90):
    headers = {}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    if cookie:
        headers["Cookie"] = f"cf_session={cookie}"
    raw = json.dumps(payload) if payload is not None else None
    return http_req(method, BASE_URL + path, headers=headers, raw_body=raw, timeout=timeout)


def copy_sql(query, params=()):
    con = sqlite3.connect(DB_COPY, timeout=15)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(query, params).fetchall()]
    finally:
        con.close()


def exec_copy(query, params=()):
    con = sqlite3.connect(DB_COPY, timeout=15)
    try:
        con.execute(query, params)
        con.commit()
    finally:
        con.close()


def notnull_placeholders(table, values):
    """Fill every NOT NULL column the caller did not supply (the pragma rule:
    INT/REAL -> 0, else a placeholder string). Returns (cols, params)."""
    pragma = copy_sql(f"PRAGMA table_info({table})")
    cols, params = [], []
    for row in pragma:
        name = row["name"]
        if row["notnull"] and name not in values and not row["dflt_value"]:
            values[name] = 0 if row["type"].upper() in ("INTEGER", "REAL", "NUMERIC") else f"seed-{name}"
    for name in values:
        cols.append(name)
        params.append(values[name])
    return cols, params


def seed_row(table, values):
    """Idempotent DELETE-then-INSERT by primary key 'id'."""
    exec_copy(f"DELETE FROM {table} WHERE id = ?", (values.get("id"),))
    cols, params = notnull_placeholders(table, dict(values))
    sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})"
    exec_copy(sql, params)


def main():
    secret = read_secret()
    cookies = {u: token_for(u, secret) for u in (U_OWNER, U_STRANGER)}

    # -- tracked DB baseline: os.stat ONLY (never opened - step-6 lesson) ----
    st0 = os.stat(DB_REAL)
    before = (st0.st_size, int(st0.st_mtime))

    # -- throwaway copy (db + sidecars if present) ---------------------------
    shutil.copyfile(DB_REAL, DB_COPY)
    for suf in ("-wal", "-shm"):
        src = DB_REAL + suf
        if os.path.exists(src):
            shutil.copyfile(src, DB_COPY + suf)

    server = subprocess.Popen(
        f"npm run dev -- -p {PORT}",
        shell=True, cwd=APP,
        stdout=open(SERVER_LOG, "w", encoding="utf-8", errors="replace"),
        stderr=subprocess.STDOUT,
        env={**os.environ, "CF_DB_PATH": DB_COPY},
    )
    try:
        # -- warmup: first request triggers getDb -> schema.sql drift --------
        up = False
        deadline = time.time() + 180
        while time.time() < deadline:
            s, _ = http_req("GET", BASE_URL + f"/api/milestones-spend/{CF_SLUG}", timeout=8)
            if s in (200, 404, 400):
                up = True
                break
            if server.poll() is not None:
                break
            time.sleep(2)
        check("1 server up on :3129 (dev, CF_DB_PATH=copy)", up, f"poll_exit={server.poll()}")
        if not up:
            return finish()

        # -- fixtures (seeded POST-drift: receipts drift cols exist) ---------
        seed_row("users", {"id": U_OWNER, "email": "cfs32-owner@verify.test", "pw_hash": "x$y", "display_name": "CF-S32 Owner"})
        seed_row("users", {"id": U_STRANGER, "email": "cfs32-stranger@verify.test", "pw_hash": "x$y", "display_name": "CF-S32 Stranger"})
        seed_row("projects", {
            "id": P_OWN, "cfq_id": "CFQ-2027-9001", "owner_id": U_OWNER, "slug": P_OWN_SLUG,
            "name": "CF-S32 Verify Own", "one_liner": "fixture", "question": "q", "data_inputs": "[]",
            "method": "[]", "deliverable": "d", "done_criteria": "dc", "falsified_by": "fb",
            "review_process": "rp", "budget_credits": 500, "deadline": "2027-01-01",
            "assumptions": "a", "status": "active",
        })
        seed_row("projects", {
            "id": P_OTHER, "cfq_id": "CFQ-2027-9002", "owner_id": U_STRANGER, "slug": P_OTHER_SLUG,
            "name": "CF-S32 Verify Other", "one_liner": "fixture", "question": "q", "data_inputs": "[]",
            "method": "[]", "deliverable": "d", "done_criteria": "dc", "falsified_by": "fb",
            "review_process": "rp", "budget_credits": 100, "deadline": "2027-01-01",
            "assumptions": "a", "status": "active",
        })
        seed_row("donations", {"id": "don_v_cfs32_1", "user_id": U_STRANGER, "project_id": P_OWN,
                               "amount_cents": 5000, "tier": "100", "demo": 1})
        seed_row("receipts", {"id": "rec_v_cfs32_1", "project_id": P_OWN, "cfq_id": "CFQ-2027-9001",
                              "ts": now_iso(), "model": "qwen3:8b", "kind": "ops",
                              "tokens_in": 1000, "tokens_out": 500, "cost_usd": 0.25,
                              "outcome": "success"})
        seed_row("milestone_comments", {"id": "cmt_v_cfs32_old", "project_id": P_OWN, "milestone_id": "M-01",
                                        "author_user_id": None, "standing_snapshot": 0, "kind": "comment",
                                        "reason": None, "body": "old comment (before any stamp)", "created_at": OLD_TS})
        seed_row("milestone_comments", {"id": "cmt_v_cfs32_new", "project_id": P_OWN, "milestone_id": "M-01",
                                        "author_user_id": U_STRANGER, "standing_snapshot": 12, "kind": "comment",
                                        "reason": None, "body": "new comment (after the reset floor)", "created_at": NEW_TS})
        seed_row("milestone_comments", {"id": "cmt_v_cfs32_flag", "project_id": P_OWN, "milestone_id": "msn_v_cfs32_x",
                                        "author_user_id": None, "standing_snapshot": 0, "kind": "flag",
                                        "reason": "quality concern", "body": "flag body", "created_at": FLAG_TS})
        seed_row("milestone_comments", {"id": "cmt_v_cfs32_rep", "project_id": P_OTHER, "milestone_id": "M-01",
                                        "author_user_id": None, "standing_snapshot": 0, "kind": "report",
                                        "reason": None, "body": "report on the stranger's project", "created_at": now_iso()})

        # -- independent SQL baselines (the math the endpoints must match) ---
        given_sql = copy_sql("SELECT COALESCE(SUM(amount_cents),0)/100.0 AS g FROM donations WHERE project_id=? AND demo != 2", (P_OWN,))[0]["g"]
        spent_sql = copy_sql("SELECT COALESCE(SUM(cost_usd),0) AS s FROM receipts WHERE project_id=?", (P_OWN,))[0]["s"]
        standing_sql = copy_sql("SELECT COALESCE(SUM(standing_snapshot),0) AS st FROM milestone_comments WHERE project_id=?", (P_OWN,))[0]["st"]
        kinds_sql = {r["kind"]: r["n"] for r in copy_sql(
            "SELECT kind, COUNT(*) AS n FROM milestone_comments WHERE project_id=? GROUP BY kind", (P_OWN,))}

        # 3: owner dashboard, FIRST visit (null stamp -> everything unseen)
        s, b = req("GET", "/api/dashboard", cookie=cookies[U_OWNER])
        j = js(b) or {}
        projs = j.get("projects") or []
        check("3 owner GET /api/dashboard -> 200, own project only",
              s == 200 and len(projs) == 1 and projs[0]["slug"] == P_OWN_SLUG,
              f"status={s}, slugs={[p.get('slug') for p in projs]}")
        check("3b first-visit law: last_visit null, new = everything (comments 2, flags 1, reports 0)",
              j.get("last_visit") is None and bool(projs)
              and projs[0].get("new") == {"comments": 2, "flags": 1, "reports": 0},
              f"last_visit={j.get('last_visit')}, new={projs[0].get('new') if projs else None}")
        fund = (projs[0].get("fund") if projs else {}) or {}
        check("4 fund == independent SQL (given/spent/held/available)",
              abs(fund.get("given", -1) - round(given_sql, 2)) < 1e-9
              and abs(fund.get("spent", -1) - round(spent_sql, 2)) < 1e-9
              and abs(fund.get("held", -1) - round(given_sql - spent_sql, 2)) < 1e-9
              and fund.get("available") == fund.get("held"),
              f"fund={fund}, sql given={given_sql} spent={spent_sql}")
        sig = (projs[0].get("signals") if projs else {}) or {}
        bk = sig.get("by_kind") or {}
        check("5 signals summary == independent SQL (by-kind + standing total)",
              bk.get("comments") == kinds_sql.get("comment", 0)
              and bk.get("flags") == kinds_sql.get("flag", 0)
              and bk.get("reports") == kinds_sql.get("report", 0)
              and sig.get("standing_total") == standing_sql,
              f"signals={sig}, sql kinds={kinds_sql} standing={standing_sql}")
        check("5b card fields honest (budget 500, status active)",
              projs and projs[0].get("budget_credits") == 500 and projs[0].get("status") == "active",
              f"card={ {k: projs[0].get(k) for k in ('budget_credits', 'status')} if projs else None }")
        check("6 visit law: stamp written (last_seen_at set on the copy)",
              copy_sql("SELECT last_seen_at FROM users WHERE id=?", (U_OWNER,))[0]["last_seen_at"] is not None)

        # 7: second visit -> nothing newer than the stamp
        s, b = req("GET", "/api/dashboard", cookie=cookies[U_OWNER])
        j2 = js(b) or {}
        p2 = (j2.get("projects") or [{}])[0]
        check("7 second visit: new = 0/0/0 (compute-then-stamp, nothing double-counted)",
              s == 200 and p2.get("new") == {"comments": 0, "flags": 0, "reports": 0},
              f"status={s}, new={p2.get('new')}")

        # 8: reset the stamp to an old date -> since-floor re-counts only newer
        exec_copy("UPDATE users SET last_seen_at=? WHERE id=?", (RESET_TS, U_OWNER))
        s, b = req("GET", "/api/dashboard", cookie=cookies[U_OWNER])
        j3 = js(b) or {}
        p3 = (j3.get("projects") or [{}])[0]
        floor_comments = copy_sql(
            "SELECT COUNT(*) AS n FROM milestone_comments WHERE project_id=? AND created_at >= ? AND kind='comment'",
            (P_OWN, RESET_TS))[0]["n"]
        floor_all = copy_sql(
            "SELECT COUNT(*) AS n FROM milestone_comments WHERE project_id=? AND created_at >= ?",
            (P_OWN, RESET_TS))[0]["n"]
        check("8 since-floor law: stamp reset -> only comments at/after it count",
              s == 200 and p3.get("new") == {"comments": floor_comments, "flags": 1, "reports": 0}
              and floor_comments + 1 == floor_all,
              f"new={p3.get('new')}, sql floor comments={floor_comments} all={floor_all}")

        # 9: insight view (owner) - shape, order, weights, reasons, honest slots
        s, b = req("GET", f"/api/dashboard/{P_OWN_SLUG}", cookie=cookies[U_OWNER])
        j = js(b) or {}
        eng = j.get("engagement") or {}
        items = eng.get("items") or []
        times = [it.get("created_at") for it in items]
        check("9 insight view owner 200: count 3, newest first, fund + budget carried",
              s == 200 and eng.get("count") == 3 and times == sorted(times, reverse=True)
              and (j.get("project") or {}).get("fund", {}).get("given") == round(given_sql, 2)
              and (j.get("project") or {}).get("budget_credits") == 500,
              f"status={s}, count={eng.get('count')}, times={times}")
        names = {it.get("id"): it.get("author_name") for it in items}
        flag_it = next((it for it in items if it.get("kind") == "flag"), None)
        new_it = next((it for it in items if it.get("id") == "cmt_v_cfs32_new"), None)
        check("9b author names joined + flag reason + standing weights served",
              names.get("cmt_v_cfs32_new") == "CF-S32 Stranger" and names.get("cmt_v_cfs32_old") is None
              and flag_it and flag_it.get("reason") == "quality concern"
              and new_it and new_it.get("standing_snapshot") == 12,
              f"names={names}, flag_reason={flag_it.get('reason') if flag_it else None}")
        # 9c PATCHED BY DESIGN (CF-S28 step 5): the endorsed-drafts slot is no
        # longer an honest absence - it is the CF-S28 tray payload (ONE SOURCE
        # lib/listening.ts: {drafts, draft_count, cancelled_count}). The digest
        # slot STAYS null (CF-S30 not built). The step-3/4 'patched BY DESIGN'
        # precedent: the harness law changes WITH the product law.
        ed = j.get("endorsed_drafts")
        check("9c slot laws (CF-S28 step 5): digest null (CF-S30 honest absence); "
              "endorsed_drafts = the tray payload {drafts, draft_count, cancelled_count}",
              j.get("digest") is None
              and isinstance(ed, dict)
              and isinstance(ed.get("drafts"), list)
              and isinstance(ed.get("draft_count"), int)
              and isinstance(ed.get("cancelled_count"), int),
              f"digest={j.get('digest')}, drafts={str(ed)[:120]}")

        # 10: owner laws - stranger/unknown 404, existence never confirmed
        s1, _ = req("GET", f"/api/dashboard/{P_OWN_SLUG}", cookie=cookies[U_STRANGER])
        s2, _ = req("GET", f"/api/dashboard/{P_OTHER_SLUG}", cookie=cookies[U_OWNER])
        s3, _ = req("GET", "/api/dashboard/verify-cfs32-nope", cookie=cookies[U_OWNER])
        check("10 owner law: stranger 404, other-owner 404, unknown 404",
              s1 == 404 and s2 == 404 and s3 == 404, f"statuses={s1}/{s2}/{s3}")

        # 11: the stranger's own dashboard is scoped to THEIR project
        s, b = req("GET", "/api/dashboard", cookie=cookies[U_STRANGER])
        j = js(b) or {}
        sp = j.get("projects") or []
        check("11 stranger dashboard: own project only, first-visit report counted",
              s == 200 and len(sp) == 1 and sp[0]["slug"] == P_OTHER_SLUG
              and sp[0].get("new") == {"comments": 0, "flags": 0, "reports": 1},
              f"status={s}, slugs={[p.get('slug') for p in sp]}, new={sp[0].get('new') if sp else None}")

        # 12: anon 401 on both endpoints
        s1, _ = req("GET", "/api/dashboard")
        s2, _ = req("GET", f"/api/dashboard/{P_OWN_SLUG}")
        check("12 anon 401 on both dashboard endpoints", s1 == 401 and s2 == 401, f"{s1}/{s2}")

        # 13: the pages serve (client-rendered shells; DOM is browser-lane)
        s1, _ = req("GET", "/dashboard")
        s2, _ = req("GET", f"/dashboard/{P_OWN_SLUG}")
        check("13 /dashboard + /dashboard/<slug> serve 200 (shells)", s1 == 200 and s2 == 200, f"{s1}/{s2}")

        # 14: regressions - the ONE SOURCE surfaces still serve
        # (the comments GET contract takes the project SLUG, not the id)
        s1, _ = req("GET", f"/api/milestones-spend/{CF_SLUG}")
        s2, _ = req("GET", f"/api/comments?project={CF_SLUG}&milestone=M-01")
        check("14 regressions: milestones-spend (CF-S24) + comments (CF-S29) 200", s1 == 200 and s2 == 200, f"{s1}/{s2}")

        # 15: tracked DB untouched (os.stat only - never opened)
        st1 = os.stat(DB_REAL)
        after = (st1.st_size, int(st1.st_mtime))
        check("15 tracked DB untouched (size+mtime identical; never opened)", before == after,
              f"{before} -> {after}")
    finally:
        # tree-kill FIRST (step-5 harness note: zombie npm children hold handles)
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)],
                       capture_output=True, timeout=60)
        time.sleep(2)
        leftovers = []
        for p in [DB_COPY, DB_COPY + "-wal", DB_COPY + "-shm", SERVER_LOG]:
            for attempt in range(5):
                try:
                    if os.path.exists(p):
                        os.remove(p)
                except OSError:
                    time.sleep(1)
            if os.path.exists(p):
                leftovers.append(os.path.basename(p))
        print("PASS  16 cleanup: no leftovers" if not leftovers else f"FAIL  16 cleanup leftovers: {leftovers}")
        RESULTS.append(("cleanup: no leftovers", not leftovers, str(leftovers)))

    return finish()


def finish():
    npass = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"\n{npass}/{len(RESULTS)} checks passed - {'ALL PASS' if npass == len(RESULTS) else 'FAILURES PRESENT'}")
    return 0 if npass == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())