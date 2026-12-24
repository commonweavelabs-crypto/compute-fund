#!/usr/bin/env python3
"""CF-S41 step 3 - THE CHECKOUT-SIDE SPONSOR PICKER (LiveProjectPanel).

The picker is a PURE CONSUMER of the step-1 doors (the modular law: never a
second implementation, ZERO new API surface). This harness proves:
  1. the dev server serves over a throwaway copy (corpus + fixtures);
  2. the panel's host page route serves (200);
  3. the PRODUCTION BUILD chunks carry the picker literals (the CF-S35
     step-2 / step-2-account-page precedent - the literals ship);
  4. honest absence: anon GET /api/sponsors 401 (the picker never renders)
     + anon POST /api/fund 401 (the sign-in law unchanged);
  5. the picker data: the holder's OWN rows only (verified_at drives the
     VERIFIED/UNVERIFIED marks; the stranger row absent);
  6. the picker happy path: fund WITH a pick (sponsor_id + attribution:true,
     the per-event override law) -> 200 attributed:true + the donation row
     carries sponsor_id;
  7. the byte-identical path: fund WITHOUT a pick -> attributed:false + the
     pre-existing keys (ok/demo/donationId) + the donation row sponsor_id
     NULL;
  8. the VERIFIED law through the picker's door: unverified pick -> 400
     NAMING the verified law (the client only prevents the known-dead pick;
     the server is the truth);
  9. the holder law: a stranger's verified sponsor -> 403 NAMING;
  10. the unknown law: bogus sponsor -> 404 NAMING;
  11. the money law: 2 demo funds = +5000 cents funded + 2 D5 fund events
      (the failed attribution attempts never spend - an invalid binding
      never spends);
  12. the tracked DB os.stat-only, never opened;
  13. the collision law (tracked mods == the expected file set; the
      untracked admin/takedown/map WIP is observed, never touched);
  14. the ledger claim row.

Scenario: A = the real corpus copy + fixtures (dev :3160). Throwaway copy via
CF_DB_PATH; tree-kill-first cleanup + port-kill fallback. Run AFTER the build
gate (npm run build) - the literal scan reads the production chunks.
"""
import hashlib
import hmac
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
DB_COPY = os.path.join(APP, "cf-verify-cfs41s3.db")
LEDGER = os.path.join(ROOT, "docs", "MILESTONES.md")
LOG_A = os.path.join(ROOT, "verify-3160-s41s3.log")
PORT_A = 3160
BASE_A = f"http://127.0.0.1:{PORT_A}"
SECRET = "***"

# Fixtures (the step-1 family shapes).
U_H3 = "u_e2e_cfs41s3_h"          # the sponsor account holder
U_S3 = "u_e2e_cfs41s3_s"          # a stranger (non-holder laws)
P_ID, P_SLUG = "prj_e2e_cfs41s3_p", "e2e-cfs41s3-p"
S_V3 = "spn_e2e_cfs41s3_v"        # verified, holder U_H3, default OFF (the
                                   # picker's explicit pick proves the
                                   # per-event override path)
S_U3 = "spn_e2e_cfs41s3_u"        # UNVERIFIED, holder U_H3 (400 lane)
S_S3 = "spn_e2e_cfs41s3_s"        # verified, holder U_S3 (403 lane)
S_V3_SLUG = "e2e-cfs41s3-verified"
S_U3_SLUG = "e2e-cfs41s3-unverified"
S_S3_SLUG = "e2e-cfs41s3-stranger"
HOST_SLUG = "compute-fund"        # a real corpus project for the page route

# The picker literals that must ship in the production chunks (ASCII-stable
# substrings of the panel source; em-dash text scanned by its ASCII part).
PICKER_LITERALS = [
    "cf-sponsor-pick",
    "Attribute this funding (optional)",
    "no attribution",
    "UNVERIFIED (verify at /account/sponsors to attribute)",
    "VERIFIED",
    "attributed to your verified sponsor",
    "the append-only donation event carries it",
]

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


CK_H = None    # set in main
CK_S = None


def copy_sql(query, params=()):
    con = sqlite3.connect(DB_COPY, timeout=15)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(query, params).fetchall()]
    finally:
        con.close()


def seed_a(db):
    """Real corpus + fixtures: two users, one fixture project (s38-style
    generic fill), three sponsor rows (verified default-OFF holder /
    UNVERIFIED holder / verified stranger)."""
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("PRAGMA busy_timeout = 5000")
    for uid, name in [(U_H3, "E2E s41s3 holder"), (U_S3, "E2E s41s3 stranger")]:
        db.execute("DELETE FROM users WHERE id = ?", (uid,))
        db.execute("INSERT INTO users (id, email, pw_hash, display_name) VALUES (?, ?, ?, ?)",
                   (uid, f"{uid}@example.com", "scrypt$placeholder", name))
    cols = {c[1] for c in db.execute("PRAGMA table_info(projects)").fetchall()}
    values = {"id": P_ID, "cfq_id": "CFQ-2026-99998", "owner_id": U_H3,
              "slug": P_SLUG, "name": "E2E s41s3 fixture", "status": "active"}
    for row in db.execute("PRAGMA table_info(projects)").fetchall():
        cname, ctype, notnull, dflt, pk = row[1], row[2], row[3], row[4], row[5]
        if cname in values or cname not in cols:
            continue
        if notnull and not dflt and not pk:
            values[cname] = 0 if "INT" in ctype.upper() or "REAL" in ctype.upper() else "e2e placeholder"
    if "claimed" in cols:
        values["claimed"] = 1
    names = list(values)
    db.execute("DELETE FROM projects WHERE id = ?", (P_ID,))
    db.execute(f"INSERT INTO projects ({', '.join(names)}) VALUES ({', '.join('?' for _ in names)})",
               [values[n] for n in names])
    created = iso(NOW - timedelta(days=2))
    verified = iso(NOW - timedelta(days=1))
    sponsors = [
        (S_V3, U_H3, S_V3_SLUG, "E2E CFS41S3 Verified Holder", "vh3@example.com",
         "vh3-e2e.example", "tok00000000000000000000000000s31", verified, "domain-txt",
         "/u/e2e-logo.png", 0),
        (S_U3, U_H3, S_U3_SLUG, "E2E CFS41S3 Unverified Holder", "uh3@example.com",
         "uh3-e2e.example", "tok00000000000000000000000000s32", None, None,
         None, 1),
        (S_S3, U_S3, S_S3_SLUG, "E2E CFS41S3 Stranger Co", "ss3@example.com",
         "ss3-e2e.example", "tok00000000000000000000000000s33", verified, "domain-txt",
         None, 1),
    ]
    for (sid, uid, slug, legal, contact, domain, token, v_at, p_method, logo, a_def) in sponsors:
        db.execute("DELETE FROM sponsors WHERE id = ?", (sid,))
        db.execute(
            "INSERT INTO sponsors (id, user_id, slug, legal_name, contact, domain, proof_token,"
            " verified_at, proof_method, logo_path, attribution_default, terms_accepted_at, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (sid, uid, slug, legal, contact, domain, token, v_at, p_method, logo, a_def, created, created))
    db.commit()


def start_server(port, db_path, log):
    env = {**os.environ, "CF_DB_PATH": db_path, "CF_AUTH_SECRET": SECRET}
    # Deterministic demo mode (the step-1 @next/env law): the app dir may
    # carry an .env with a real STRIPE_SECRET_KEY; an EMPTY STRING in the
    # initial process env blocks the file value.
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
            if f":{port}" in line and "LISTENING" in line:
                pid = line.strip().split()[-1]
                subprocess.run(["taskkill", "/F", "/T", "/PID", pid], capture_output=True)
    except Exception:
        pass


def wait_up(base, timeout_s=240):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            s, _, _ = http_req("GET", base + f"/p/{HOST_SLUG}", timeout=8)
            if s == 200:
                return True
        except OSError:
            time.sleep(2)
    return False


def main():
    global CK_H, CK_S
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

    CK_H = cookie_for(U_H3)
    CK_S = cookie_for(U_S3)

    shutil.copyfile(DB_REAL, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    seed_a(db)
    db.close()
    print(f"seeded {DB_COPY} (corpus + fixtures; tracked DB untouched)")

    server_a = start_server(PORT_A, DB_COPY, LOG_A)
    try:
        up = wait_up(BASE_A)
        check(f"1 server A up on :{PORT_A} (dev, CF_DB_PATH=corpus+fixtures copy)", up,
              "" if up else f"no 200 from /p/{HOST_SLUG} within 240s")
        if not up:
            return 1

        # -- 2: the panel's host page serves ----------------------------------
        s_page, b_page, _ = http_req("GET", BASE_A + f"/p/{HOST_SLUG}")
        check("2 the panel's host page serves: GET /p/compute-fund 200 (the shell)",
              s_page == 200 and len(b_page) > 0, f"http {s_page}, {len(b_page)} bytes")

        # -- 3: the production build chunks carry the picker literals ---------
        chunks_dir = os.path.join(APP, ".next", "static", "chunks")
        blob = ""
        n_chunks = 0
        for dirpath, dirnames, filenames in os.walk(chunks_dir):
            for fn in filenames:
                if fn.endswith(".js"):
                    n_chunks += 1
                    blob += open(os.path.join(dirpath, fn), encoding="utf-8", errors="replace").read()
        missing = [lit for lit in PICKER_LITERALS if lit not in blob]
        check("3 built chunks carry the picker literals (the CF-S35 step-2 precedent)",
              not missing and n_chunks > 0, f"{n_chunks} chunks scanned, missing={missing}")

        # -- 4: honest absence (the picker never renders for anon) ------------
        s1, _, _ = http_req("GET", BASE_A + "/api/sponsors")
        s2, b2, _ = http_req("POST", BASE_A + "/api/fund", {"projectId": P_ID, "tier": "25"})
        check("4 honest absence: anon GET /api/sponsors 401 (the picker never renders) + anon POST /api/fund 401 (the sign-in law unchanged)",
              s1 == 401 and s2 == 401 and "Sign in" in b2, f"{s1}/{s2}")

        # -- 5: the picker data (the holder's own rows) -----------------------
        s, b, _ = http_req("GET", BASE_A + "/api/sponsors", cookie=CK_H)
        mine = (js(b) or {}).get("sponsors") or []
        slugs = {r["slug"]: r for r in mine}
        by_id = {r["id"]: r for r in mine}
        data_ok = (s == 200
                   and S_V3_SLUG in slugs and S_U3_SLUG in slugs
                   and S_S3_SLUG not in slugs
                   and by_id.get(S_V3, {}).get("verified_at")
                   and not by_id.get(S_U3, {}).get("verified_at"))
        check("5 the picker data: OWN rows only (the verified + unverified holder rows; the stranger row absent) + verified_at drives the VERIFIED/UNVERIFIED marks",
              data_ok, f"http {s}, slugs={sorted(slugs)}")

        # -- 6: the picker happy path (fund WITH a pick) ----------------------
        funded_before = copy_sql("SELECT COALESCE(SUM(amount_cents),0) AS t FROM donations WHERE project_id = ? AND demo != 2", (P_ID,))[0]["t"]
        events_before = copy_sql("SELECT COUNT(*) AS n FROM events WHERE kind = 'fund' AND project_id = ?", (P_ID,))[0]["n"]
        s, b, _ = http_req("POST", BASE_A + "/api/fund",
                           {"projectId": P_ID, "tier": "25", "sponsor_id": S_V3, "attribution": True},
                           cookie=CK_H)
        d6 = js(b) or {}
        don6 = d6.get("donationId") or ""
        row6 = copy_sql("SELECT sponsor_id FROM donations WHERE id = ?", (don6,))
        pick_ok = (s == 200 and d6.get("attributed") is True and d6.get("demo") is True
                   and row6 and row6[0]["sponsor_id"] == S_V3)
        check("6 the picker happy path: fund WITH a verified pick (sponsor_id + attribution:true - the per-event override; default OFF proves the explicit path) -> 200 attributed:true + the donation row carries sponsor_id",
              pick_ok, f"http {s}, attributed={d6.get('attributed')}, row_sponsor={row6[0]['sponsor_id'] if row6 else None}")

        # -- 7: the byte-identical path (fund WITHOUT a pick) -----------------
        s, b, _ = http_req("POST", BASE_A + "/api/fund",
                           {"projectId": P_ID, "tier": "25"}, cookie=CK_H)
        d7 = js(b) or {}
        don7 = d7.get("donationId") or ""
        row7 = copy_sql("SELECT sponsor_id FROM donations WHERE id = ?", (don7,))
        plain_ok = (s == 200 and d7.get("attributed") is False
                    and {"ok", "demo", "donationId"} <= set(d7.keys())
                    and row7 and row7[0]["sponsor_id"] is None)
        check("7 the byte-identical path: fund WITHOUT a pick -> attributed:false + the pre-existing keys (ok/demo/donationId) + the donation row sponsor_id NULL",
              plain_ok, f"http {s}, attributed={d7.get('attributed')}, keys={sorted(d7.keys())}")

        # -- 8/9/10: the server laws through the picker's door ----------------
        s, b, _ = http_req("POST", BASE_A + "/api/fund",
                           {"projectId": P_ID, "tier": "25", "sponsor_id": S_U3, "attribution": True},
                           cookie=CK_H)
        e8 = (js(b) or {}).get("error", "")
        law8 = s == 400 and "VERIFIED" in e8
        s, b, _ = http_req("POST", BASE_A + "/api/fund",
                           {"projectId": P_ID, "tier": "25", "sponsor_id": S_V3, "attribution": True},
                           cookie=CK_S)
        e9 = (js(b) or {}).get("error", "")
        law9 = s == 403 and "holder" in e9.lower()
        s, b, _ = http_req("POST", BASE_A + "/api/fund",
                           {"projectId": P_ID, "tier": "25", "sponsor_id": "spn_e2e_cfs41s3_nope", "attribution": True},
                           cookie=CK_H)
        e10 = (js(b) or {}).get("error", "")
        law10 = s == 404 and "Unknown sponsor account." in e10
        check("8-10 the server laws through the picker's door: unverified 400 NAMING the VERIFIED law / a stranger attributing to ANOTHER holder's verified sponsor 403 NAMING the holder law / bogus 404 NAMING (the client only prevents the known-dead pick; the server is the truth)",
              law8 and law9 and law10, f"{law8}/{law9}/{law10}")

        # -- 11: the money law (an invalid binding never spends) ---------------
        funded_after = copy_sql("SELECT COALESCE(SUM(amount_cents),0) AS t FROM donations WHERE project_id = ? AND demo != 2", (P_ID,))[0]["t"]
        events_after = copy_sql("SELECT COUNT(*) AS n FROM events WHERE kind = 'fund' AND project_id = ?", (P_ID,))[0]["n"]
        money_ok = (funded_after - funded_before == 2 * 2500
                    and events_after - events_before == 2)
        check("11 the money law: the 2 successful demo funds = +5000 cents funded + 2 D5 fund events; the 3 failed attribution attempts never spend (an invalid binding never spends)",
              money_ok, f"(delta {funded_after - funded_before}, events {events_after - events_before})")

        # -- 12: tracked DB os.stat-only --------------------------------------
        real_stat_after = os.stat(DB_REAL)
        check("12 tracked DB os.stat-only untouched (size + mtime identical)",
              (real_stat_after.st_size, real_stat_after.st_mtime) == (real_stat_before.st_size, real_stat_before.st_mtime),
              f"{real_stat_before.st_size}/{real_stat_before.st_mtime} -> {real_stat_after.st_size}/{real_stat_after.st_mtime}")

        # -- 13: collision law --------------------------------------------------
        gs = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, cwd=ROOT).stdout
        tracked_mods = sorted({ln[3:].strip() for ln in gs.splitlines() if ln[:2].strip() and not ln.startswith("??")})
        expected = {"app/components/LiveProjectPanel.tsx",
                    "scripts/make-milestones.py", "docs/MILESTONES.md",
                    "scripts/verify-cf-s41-step3-checkout-picker.py"}
        unexpected = [p for p in tracked_mods if p not in expected]
        wip = [p for p in ("app/app/admin", "app/app/api/admin", "app/app/api/takedown-request")
               if not os.path.exists(os.path.join(APP, p.replace("app/", "", 1)))]
        check("13 collision law: tracked mods within the expected set; untracked admin/takedown WIP present (observed, untouched)",
              not unexpected and not wip,
              f"mods={tracked_mods}, unexpected={unexpected}, wip_missing={wip}")

        # -- 14: ledger claim row ----------------------------------------------
        led = open(LEDGER, encoding="utf-8").read()
        check("14 ledger: the CF-S41 row carries BUILD STEP 3 CLAIMED 2026-12-24",
              "BUILD STEP 3 CLAIMED 2026-12-24 by Quinn" in led and "CF-S41" in led)
    finally:
        kill_server(server_a, PORT_A)
        time.sleep(2)
        try:
            os.remove(DB_COPY)
        except OSError:
            pass
        for suffix in ("-wal", "-shm"):
            try:
                os.remove(DB_COPY + suffix)
            except OSError:
                pass
        try:
            os.remove(LOG_A)
        except OSError:
            pass

    npass = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"\n{npass}/{len(RESULTS)} checks passed" + (" - ALL PASS" if npass == len(RESULTS) else " - FAILURES PRESENT"))
    return 0 if npass == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())