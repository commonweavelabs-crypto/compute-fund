#!/usr/bin/env python3
"""CF-S15 step 1/2 - THE PLATFORM-ADMIN DASHBOARD (spec of record:
docs/SPECS/DEV-SPACE-AND-ADMIN-DASHBOARD-SPEC.md, CF-S15 section).

Laws proven here (the family pattern):
  - Identity: the admin mechanism of record = the BUILT users.role='admin'
    flag (no new account type - the Accounts Charter law; a parallel
    is_admin column would be a second source of truth for the same fact).
  - The door: the /admin page is SERVER-gated - anon 404 / signed-in
    non-admin 404 (the spec law: an admin route 404s for non-admins, not
    403-blur; the old client-side denied state is dead).
  - The gate ONE SOURCE (app/lib/admin.ts): anon 401 NAMING + non-admin 404
    on EVERY admin route, re-checked server-side per request.
  - PULSE: row counts (projects/users/receipts/events/reports) == the
    independent SQL on the copy; platform version (package.json) + the
    build marker (.next/BUILD_ID + mtime - proves freshness; honest
    absence when unreadable).
  - REPORTS INBOX: unresolved (status 'new') only - 'honored' rows never
    ride; the relay state is the honest absence (CF-S09 absent, manual
    relay today).
  - AGENT TOKENS OVERVIEW: metadata only - token hashes NEVER leave (the
    CF-S13 law; deep leak scan), owner emails never ride (display names);
    active/revoked/total counts == independent SQL.
  - The ADMIN revoke door: 401 anon / 404 non-admin / 404 unknown NAMING /
    409 already-revoked NAMING / 400 missing-tokenId NAMING / 200 happy
    path stamps revoked_at (the mark, never delete) + mints the audit
    receipt on the append-only spine (kind admin_revoke, the actor id in
    output_hash, project + cfq ride).
  - The OWNER door (/api/agents/revoke, CF-S13) stays UNTOUCHED: stranger
    403 NAMING, owner 200 - and mints NO receipt (the owner door is not
    an admin action).
  - The EXISTING takedown door keeps its proven 401/403 NAMING behavior
    (e2e-d-takedown.py check 6b asserts 403 - the recorded drift from the
    spec 404 law; changing a proven merged door is out of this row).
  - Insert-only: zero UPDATE/DELETE on receipts in the new routes; the
    agent_tokens mutation == the revoked_at stamp only.
  - The tracked DB is os.stat-only, never opened.

Scenario: A = the real corpus copy + fixtures (dev :3162). Throwaway copy
via CF_DB_PATH; tree-kill-first cleanup + port-kill fallback.
Run AFTER the build gate (npm run build).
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
DB_COPY = os.path.join(APP, "cf-verify-cfs15.db")
LEDGER = os.path.join(ROOT, "docs", "MILESTONES.md")
LOG_A = os.path.join(ROOT, "verify-3162-s15.log")
PORT_A = 3162
BASE_A = f"http://127.0.0.1:{PORT_A}"
SECRET = "***"

# Fixtures (the s41 family shapes).
U_ADMIN = "u_e2e_cfs15_admin"
U_USER = "u_e2e_cfs15_user"
P_ID, P_SLUG, P_CFQ = "prj_e2e_cfs15_p", "e2e-cfs15-p", "CFQ-2026-99915"
T_A = "atk_e2e_cfs15_a"     # active, owned by U_ADMIN (the revoke target)
T_S = "atk_e2e_cfs15_s"     # active, owned by U_USER (the owner-door test)
T_R = "atk_e2e_cfs15_r"     # already revoked (the 409 test)
H_A = "e2e" + "a" * 29
H_S = "e2e" + "b" * 29
H_R = "e2e" + "c" * 29
R_1, R_2, R_3 = "rpt_e2e_cfs15_1", "rpt_e2e_cfs15_2", "rpt_e2e_cfs15_3"
EMAIL_USER = f"{U_USER}@example.com"

NOW = datetime.now(timezone.utc)
RESULTS = []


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


def http_req(method, url, body=None, cookie=None, timeout=120):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        r.add_header("Content-Type", "application/json")
    if cookie:
        r.add_header("Cookie", cookie)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace"), {k.lower(): v for k, v in resp.headers.items()}
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), {k.lower(): v for k, v in e.headers.items()}


def cookie_for(user_id):
    expiry = int((datetime.now(timezone.utc) + timedelta(days=1)).timestamp() * 1000)
    payload = f"{user_id}.{expiry}"
    sig = hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"cf_session={payload}.{sig}"


CK_ADMIN = None   # set in main
CK_USER = None


def copy_sql(query, params=()):
    con = sqlite3.connect(DB_COPY, timeout=15)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(query, params).fetchall()]
    finally:
        con.close()


def deep_keys(obj, out):
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.append(k)
            deep_keys(v, out)
    elif isinstance(obj, list):
        for v in obj:
            deep_keys(v, out)


def seed_a(db):
    """Real corpus + fixtures: an admin user, a regular user, one fixture
    project (s41-style generic fill), three agent tokens (active admin-owned
    / active user-owned / already revoked), three reports (two unresolved,
    one honored)."""
    created = iso(NOW - timedelta(days=2))
    used = iso(NOW - timedelta(days=1))
    revoked = iso(NOW - timedelta(hours=5))
    db.execute("DELETE FROM users WHERE id IN (?, ?)", (U_ADMIN, U_USER))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, role) VALUES (?, ?, ?, ?, 'admin')",
               (U_ADMIN, f"{U_ADMIN}@example.com", "scrypt$placeholder", "E2E s15 admin"))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name) VALUES (?, ?, ?, ?)",
               (U_USER, EMAIL_USER, "scrypt$placeholder", "E2E s15 user"))
    cols = {c[1] for c in db.execute("PRAGMA table_info(projects)").fetchall()}
    values = {"id": P_ID, "cfq_id": P_CFQ, "owner_id": U_ADMIN,
              "slug": P_SLUG, "name": "E2E s15 fixture", "status": "active"}
    for row in db.execute("PRAGMA table_info(projects)").fetchall():
        cname, ctype, notnull, dflt, pk = row[1], row[2], row[3], row[4], row[5]
        if cname in values or cname not in cols:
            continue
        if notnull and not dflt and not pk:
            values[cname] = 0 if "INT" in ctype.upper() or "REAL" in ctype.upper() else "e2e placeholder"
    if "claimed" in cols:
        values["claimed"] = 0
    names = list(values)
    db.execute("DELETE FROM projects WHERE id = ?", (P_ID,))
    db.execute(f"INSERT INTO projects ({', '.join(names)}) VALUES ({', '.join('?' for _ in names)})",
               [values[n] for n in names])
    db.execute("DELETE FROM agent_tokens WHERE id IN (?, ?, ?)", (T_A, T_S, T_R))
    for tid, hash_, uid, agent, scopes, last_used, rev in [
            (T_A, H_A, U_ADMIN, "e2e-s15-alpha", '["propose","note"]', used, None),
            (T_S, H_S, U_USER, "e2e-s15-sierra", "[]", None, None),
            (T_R, H_R, U_USER, "e2e-s15-romeo", '["claim"]', None, revoked)]:
        db.execute("INSERT INTO agent_tokens (id, token_hash, user_id, project_id, agent_name, scopes, created_at, last_used_at, revoked_at)"
                   " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (tid, hash_, uid, P_ID, agent, scopes, created, last_used, rev))
    db.execute("DELETE FROM reports WHERE id IN (?, ?, ?)", (R_1, R_2, R_3))
    db.execute("INSERT INTO reports (id, kind, subject, body, email, user_id, url, status, at)"
               " VALUES (?, 'bug', ?, ?, ?, ?, NULL, 'new', ?)",
               (R_1, "E2E s15 inbox one", "fixture body one", EMAIL_USER, U_USER, iso(NOW - timedelta(hours=3))))
    db.execute("INSERT INTO reports (id, kind, subject, body, email, user_id, url, status, at)"
               " VALUES (?, 'contact', ?, ?, NULL, NULL, ?, 'new', ?)",
               (R_2, "E2E s15 inbox two", "fixture body two", "https://example.com/x", iso(NOW - timedelta(hours=2))))
    db.execute("INSERT INTO reports (id, kind, subject, body, email, user_id, url, status, at)"
               " VALUES (?, 'takedown', ?, ?, NULL, NULL, NULL, 'honored', ?)",
               (R_3, "E2E s15 honored one", "fixture body three", iso(NOW - timedelta(hours=1))))
    db.commit()


def start_server(port, db_path, log):
    env = {**os.environ, "CF_DB_PATH": db_path, "CF_AUTH_SECRET": SECRET}
    # @next/env law: an EMPTY STRING blocks a .env file value (the s41
    # precedent - demo mode, no real stripe key in a test run).
    env["STRIPE_SECRET_KEY"] = ""
    return subprocess.Popen(
        f"npm run dev -- -p {port}",
        shell=True, cwd=APP, env=env,
        stdout=open(log, "w"), stderr=subprocess.STDOUT,
    )


def kill_server(server, port):
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], capture_output=True)
    try:
        out = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, timeout=10).stdout
        for line in out.splitlines():
            if f":{port} " in line and "LISTENING" in line:
                pid = line.strip().split()[-1]
                subprocess.run(["taskkill", "/F", "/T", "/PID", pid], capture_output=True)
    except Exception:
        pass


def wait_up(base, timeout_s=240):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            s, _, _ = http_req("GET", base + "/", timeout=5)
            if s == 200:
                return True
        except OSError:
            pass
        time.sleep(2)
    return False


def main():
    global CK_ADMIN, CK_USER
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    real_stat_before = os.stat(DB_REAL)   # stat ONLY - never open the tracked DB

    out = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, timeout=10).stdout
    busy = [p for p in (PORT_A,)
            if any(f":{p} " in ln and "LISTENING" in ln for ln in out.splitlines())]
    if busy:
        print(f"FATAL: ports already LISTENING: {busy}")
        return 1

    CK_ADMIN = cookie_for(U_ADMIN)
    CK_USER = cookie_for(U_USER)

    shutil.copyfile(DB_REAL, DB_COPY)
    db = sqlite3.connect(DB_COPY, timeout=15)
    seed_a(db)
    db.close()
    print(f"seeded {DB_COPY} (corpus + fixtures; tracked DB untouched)")

    server_a = start_server(PORT_A, DB_COPY, LOG_A)
    try:
        up = wait_up(BASE_A)
        check(f"1 server A up on :{PORT_A} (dev, CF_DB_PATH=corpus+fixtures copy)", up,
              "" if up else "no 200 from / within 240s")
        if not up:
            return 1

        # -- 2: the /admin page door (the spec law: 404 for non-admins) -----
        s, b, _ = http_req("GET", BASE_A + "/admin", cookie=CK_ADMIN)
        literals = ["Platform admin", "PULSE", "REPORTS INBOX", "AGENT TOKENS", "FEATURE FLAGS", "DEV SPACE"]
        missing = [l for l in literals if l not in b]
        check("2 /admin admin 200 + the panel literals SSR (DOM-level unverified by rule - browser lane off)",
              s == 200 and not missing, f"status {s} missing {missing}" if missing else "")
        s_anon, b_anon, _ = http_req("GET", BASE_A + "/admin")
        s_user, b_user, _ = http_req("GET", BASE_A + "/admin", cookie=CK_USER)
        check("3 /admin anon 404 + non-admin 404 (server-side; the 403-blur is dead - no admin copy in either body)",
              s_anon == 404 and s_user == 404
              and "Platform admin" not in b_anon and "Platform admin" not in b_user,
              f"anon {s_anon} user {s_user}")

        # -- 4: the overview read door (the gate + the pulse math) ----------
        s, b, _ = http_req("GET", BASE_A + "/api/admin/overview", cookie=CK_ADMIN)
        d = js(b) or {}
        pulse = d.get("pulse") or {}
        sql_counts = {t: copy_sql(f"SELECT COUNT(*) AS n FROM {t}")[0]["n"]
                      for t in ("projects", "users", "receipts", "events", "reports")}
        counts_ok = all(pulse.get(k) == v for k, v in sql_counts.items())
        ver_ok = pulse.get("platformVersion") == "0.1.0"
        build_ok = isinstance(pulse.get("buildId"), str) and len(pulse.get("buildId") or "") > 0
        check("4 overview admin 200: pulse counts == independent SQL (5 tables) + platform version 0.1.0 + build marker present",
              s == 200 and counts_ok and ver_ok and build_ok,
              f"status {s} counts {pulse} ver {pulse.get('platformVersion')} buildId {pulse.get('buildId')}")

        # -- 5: the reports inbox (unresolved only) -------------------------
        rep_ids = sorted(r.get("id") for r in d.get("reports") or [])
        sql_unresolved = sorted(r["id"] for r in copy_sql("SELECT id FROM reports WHERE status = 'new'")
                                if r["id"] in (R_1, R_2, R_3))
        check("5 reports inbox == the unresolved fixture set (honored rows never ride) + the relay honest absence",
              rep_ids == sql_unresolved and "CF-S09" in (d.get("relayNote") or ""),
              f"payload {rep_ids} sql {sql_unresolved}")

        # -- 6: the tokens overview (metadata only - the leak law) ----------
        toks = d.get("tokens") or []
        tc = d.get("tokenCounts") or {}
        sql_active = copy_sql("SELECT COUNT(*) AS n FROM agent_tokens WHERE revoked_at IS NULL")[0]["n"]
        sql_total = copy_sql("SELECT COUNT(*) AS n FROM agent_tokens")[0]["n"]
        keys = []
        deep_keys(d, keys)
        leak_hash = "token_hash" in keys or H_A in b or H_S in b or H_R in b
        # The leak law scopes to the TOKENS block: report contact emails ride
        # the inbox BY DESIGN (the relay surface - the takedown console shows
        # p.email, the proven D-TAKEDOWN behavior); the owner-email law is
        # about the tokens panel (display names only).
        leak_email = EMAIL_USER in json.dumps(d.get("tokens") or [])
        fixture_rows = {t.get("id"): t for t in toks}
        fields_ok = bool(fixture_rows.get(T_A, {}).get("agent_name") == "e2e-s15-alpha"
                     and fixture_rows.get(T_A, {}).get("owner_name") == "E2E s15 admin"
                     and fixture_rows.get(T_A, {}).get("project_slug") == P_SLUG
                     and fixture_rows.get(T_A, {}).get("scopes") == ["propose", "note"]
                     and fixture_rows.get(T_R, {}).get("revoked_at"))
        check("6 tokens overview: metadata only (NO token_hash key + NO hash/email leak - deep scan) + counts == SQL + fixture fields",
              tc.get("active") == sql_active and tc.get("total") == sql_total
              and not leak_hash and not leak_email and fields_ok,
              f"counts {tc} vs sql {sql_active}/{sql_total} leak_hash {leak_hash} leak_email {leak_email} fields {fields_ok}")

        # -- 7: the gate on every door (per-request server-side law) --------
        s_a, b_a, _ = http_req("GET", BASE_A + "/api/admin/overview")
        s_u, b_u, _ = http_req("GET", BASE_A + "/api/admin/overview", cookie=CK_USER)
        check("7 overview gate: anon 401 NAMING + non-admin 404 (the spec law on the API door)",
              s_a == 401 and "Sign in" in b_a and s_u == 404, f"anon {s_a} user {s_u}")
        s_p, _, _ = http_req("POST", BASE_A + "/api/admin/overview", {})
        check("8 overview PUT/DELETE-class methods 405 (read-only door)", s_p == 405, f"status {s_p}")

        # -- 9: the owner-door regression (CF-S13 untouched) ----------------
        s, b, _ = http_req("POST", BASE_A + "/api/agents/revoke", {"tokenId": T_A}, cookie=CK_USER)
        check("9 owner door (CF-S13) untouched: stranger 403 NAMING (the owner-only law)",
              s == 403 and "Only the signer" in b, f"status {s} body {b[:80]}")

        # -- 10: the ADMIN revoke door --------------------------------------
        rc_before = copy_sql("SELECT COUNT(*) AS n FROM receipts")[0]["n"]
        s, b, _ = http_req("POST", BASE_A + "/api/admin/tokens/revoke", {"tokenId": T_A}, cookie=CK_ADMIN)
        d = js(b) or {}
        rid = d.get("receipt_id") or ""
        row = copy_sql("SELECT revoked_at FROM agent_tokens WHERE id = ?", (T_A,))[0]
        rec = copy_sql("SELECT kind, model, output_hash, project_id, cfq_id, outcome FROM receipts WHERE id = ?", (rid,))
        rec_ok = (rec and rec[0]["kind"] == "admin_revoke" and rec[0]["model"] == "platform"
                  and rec[0]["output_hash"] == f"admin-revoke:{T_A}:{U_ADMIN}"
                  and rec[0]["project_id"] == P_ID and rec[0]["cfq_id"] == P_CFQ
                  and rec[0]["outcome"] == "success")
        rc_after = copy_sql("SELECT COUNT(*) AS n FROM receipts")[0]["n"]
        check("10 admin revoke happy path: 200 + revoked_at stamped (the mark) + the audit receipt minted (kind/model/actor/project/cfq)",
              s == 200 and d.get("ok") is True and row["revoked_at"] and rec_ok and rc_after == rc_before + 1,
              f"status {s} row {row} receipt {rec} receipts {rc_before}->{rc_after}")

        s_anon, _, _ = http_req("POST", BASE_A + "/api/admin/tokens/revoke", {"tokenId": T_S})
        s_user, _, _ = http_req("POST", BASE_A + "/api/admin/tokens/revoke", {"tokenId": T_S}, cookie=CK_USER)
        s_unknown, b_unknown, _ = http_req("POST", BASE_A + "/api/admin/tokens/revoke",
                                           {"tokenId": "atk_e2e_cfs15_nope"}, cookie=CK_ADMIN)
        s_again, b_again, _ = http_req("POST", BASE_A + "/api/admin/tokens/revoke", {"tokenId": T_R}, cookie=CK_ADMIN)
        s_missing, b_missing, _ = http_req("POST", BASE_A + "/api/admin/tokens/revoke", {}, cookie=CK_ADMIN)
        check("11 revoke gates NAMING each law: anon 401 / non-admin 404 / unknown 404 / already-revoked 409 / missing 400",
              s_anon == 401 and s_user == 404 and s_unknown == 404 and "Unknown token." in b_unknown
              and s_again == 409 and "Already revoked." in b_again
              and s_missing == 400 and "tokenId is required." in b_missing,
              f"{s_anon}/{s_user}/{s_unknown}/{s_again}/{s_missing}")

        # -- 12: the owner door still works (and mints NO receipt) ----------
        rc_pre = copy_sql("SELECT COUNT(*) AS n FROM receipts")[0]["n"]
        s, _, _ = http_req("POST", BASE_A + "/api/agents/revoke", {"tokenId": T_S}, cookie=CK_USER)
        rc_post = copy_sql("SELECT COUNT(*) AS n FROM receipts")[0]["n"]
        check("12 owner door revokes its OWN token 200 + mints NO receipt (the owner door is not an admin action)",
              s == 200 and rc_post == rc_pre, f"status {s} receipts {rc_pre}->{rc_post}")

        # -- 13: the takedown door regression (the proven D-TAKEDOWN law) ---
        s1, _, _ = http_req("GET", BASE_A + "/api/admin/takedown")
        s2, b2, _ = http_req("GET", BASE_A + "/api/admin/takedown", cookie=CK_USER)
        s3, b3, _ = http_req("GET", BASE_A + "/api/admin/takedown", cookie=CK_ADMIN)
        d3 = js(b3) or {}
        check("13 takedown door regression: 401 anon / 403 user / 200 admin (the proven behavior preserved - the recorded drift)",
              s1 == 401 and s2 == 403 and "Admin only." in b2 and s3 == 200
              and isinstance(d3.get("pending"), list) and isinstance(d3.get("hidden"), list),
              f"{s1}/{s2}/{s3}")

        # -- 14: insert-only + mutation-scope greps --------------------------
        revoke_src = open(os.path.join(APP, "app", "api", "admin", "tokens", "revoke", "route.ts"), encoding="utf-8").read()
        overview_src = open(os.path.join(APP, "app", "api", "admin", "overview", "route.ts"), encoding="utf-8").read()
        bad_receipt = re.search(r"UPDATE receipts|DELETE FROM receipts", revoke_src + overview_src)
        bad_delete = "DELETE FROM agent_tokens" in revoke_src
        stamps = re.findall(r"UPDATE agent_tokens SET ([a-z_]+)", revoke_src)
        check("14 insert-only: zero receipt mutation in the new routes + the agent_tokens mutation == the revoked_at stamp only",
              not bad_receipt and not bad_delete and all(s == "revoked_at" for s in stamps) and len(stamps) == 2,
              f"bad_receipt {bool(bad_receipt)} bad_delete {bad_delete} stamps {stamps}")

        # -- 15: the ledger claim row ---------------------------------------
        # CF-S71 (c): DELTA-BASED assert (the S22 check-10 pattern): the
        # status cell is parsed exactly - 'in progress' at build time, 'done'
        # after the flip - so the check survives the DONE flip and the next
        # step's regression run never inherits a fresh point-in-time drift
        # (the s53/D-TAKEDOWN lesson). The claim markers (Quinn + the claim
        # date) stay in the note after the flip, so they are still asserted.
        led = open(LEDGER, encoding="utf-8").read()
        row15 = [l for l in led.splitlines() if l.startswith("| CF-S15 ")]
        cells15 = [c.strip() for c in row15[0].split("|")[1:-1]] if row15 else []
        status15 = cells15[2] if len(cells15) >= 3 else "?"
        check("15 ledger claim row: CF-S15 carries the Quinn claim (status cell parsed: in progress|done)",
              len(row15) == 1 and status15 in ("in progress", "done") and "Quinn" in row15[0] and "2026-12-26" in row15[0],
              f"status={status15} " + ("" if row15 else "row missing"))

        # -- 16: collision law (tracked mods subset) -------------------------
        st = subprocess.run(["git", "status", "--short"], capture_output=True, text=True, cwd=ROOT).stdout
        mods = [l[3:].strip() for l in st.splitlines() if l[:2].strip() in ("M", "A") and l.strip()]
        expected = {"app/lib/admin.ts", "app/app/admin/page.tsx", "app/app/admin/admin-dashboard.tsx",
                    "app/app/api/admin/overview/route.ts", "app/app/api/admin/tokens/revoke/route.ts",
                    "scripts/verify-cf-s15-admin-dashboard.py", "scripts/make-milestones.py", "docs/MILESTONES.md",
                    # the CF-S49 regen-hook timestamp-only artifact (copied_at +
                    # last_refresh.at, drift [] - the CF-S50 ride-the-work-commit
                    # precedent; probed timestamp-only this session).
                    "app/public/engine/manifest.json"}
        extra = [m for m in mods if m not in expected and m != "app/compute-fund.db"]
        check("16 collision law: tracked mods subset of the step's file set (the import lane's DB excluded per the CF-S50 record)",
              not extra, f"extra {extra} all {mods}")

        # -- 17: the tracked DB stat-untouched -------------------------------
        real_stat_after = os.stat(DB_REAL)
        check("17 tracked DB os.stat-only untouched (size + mtime identical)",
              real_stat_before.st_size == real_stat_after.st_size
              and real_stat_before.st_mtime == real_stat_after.st_mtime,
              f"{real_stat_before.st_size}/{real_stat_before.st_mtime} -> {real_stat_after.st_size}/{real_stat_after.st_mtime}")
    finally:
        kill_server(server_a, PORT_A)
        time.sleep(1)
        try:
            if os.path.exists(DB_COPY):
                os.remove(DB_COPY)
        except OSError:
            pass
        for side in ("-wal", "-shm"):
            try:
                if os.path.exists(DB_COPY + side):
                    os.remove(DB_COPY + side)
            except OSError:
                pass
        try:
            if os.path.exists(LOG_A):
                os.remove(LOG_A)
        except OSError:
            pass

    fails = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed" + (f" - FAILURES: {[f[0] for f in fails]}" if fails else " - ALL PASS"))
    leftover = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, timeout=10).stdout
    listen = any(f":{PORT_A} " in ln and "LISTENING" in ln for ln in leftover.splitlines())
    copy_gone = not os.path.exists(DB_COPY)
    print(f"cleanup: port {PORT_A} {'STILL LISTENING' if listen else 'free'}; copy {'gone' if copy_gone else 'STILL PRESENT'}")
    return 1 if (fails or listen or not copy_gone) else 0


if __name__ == "__main__":
    sys.exit(main())