#!/usr/bin/env python3
"""CF-S42 step 1 - THE SHARE-PANELS SPINE + SURFACE.

The panels are PURE CONSUMERS of the public endpoint (the modular law: the
shares are computed in lib/share-panels.ts - ONE SOURCE; the route fronts it;
the component renders it; ZERO second implementation). This harness proves:
  1. the dev server serves over a throwaway copy (corpus + fixtures);
  2. the endpoint laws: unknown 404 NAMING / takedown-hidden 404 / PUT 405 /
     DELETE 405 (the sponsors/[slug] family precedent);
  3. the draft law: anon 404 + owner 200 (the pubproj draft law verbatim);
  4. the public 200 shape: keys + window_days == 365 (the DECAY LAW default);
  5. the MODEL SHARE math == independent SQL over receipts + shares sum 100;
  6. the WINDOW TRAP: the 400-day-old receipt is EXCLUDED + ?days=1 honest
     absence (the CF-S34 window-trap precedent - an unfiltered window would
     give the old model a share, caught);
  7. the clamp: ?days=9999 -> 365 / ?days=0 -> 1 / ?days=abc -> 365 (the
     cost-averages clamp precedent);
  8. the DONOR SHARE math == independent SQL (attributed rows + the
     aggregate other line + totals; the dangling-sponsor row folds into the
     aggregate - no phantom badge);
  9. the BADGE LAW through the payload: verified = badge data + logo;
     UNVERIFIED = name WITHOUT logo (suppression proven: the row CARRIES a
     logo_path and the payload still renders it null - §4.1);
 10. the privacy law: ZERO donor identities in the payload (no user ids, no
     emails, no ghost sponsor id - the count-only convention);
 11. the panel host page serves (GET /p/<fixture> 200);
 12. the PRODUCTION BUILD chunks carry the panel literals (the CF-S35
     step-2 precedent - the literals ship);
 13. the no-mutation law: donations + receipts counts/sums identical before
     and after every GET + the source grep (no INSERT INTO / DELETE FROM /
     UPDATE in the lib or the route - read-only by construction);
 14. the tracked DB os.stat-only, never opened;
 15. the ledger claim row;
 16. the collision law (tracked mods subset of the expected set; the
     untracked admin/takedown/map WIP observed, never touched);
 17. cleanup verified (no cf-verify leftovers, no LISTEN on :3161).

Scenario: A = the real corpus copy + fixtures (dev :3161). Throwaway copy via
CF_DB_PATH; tree-kill-first cleanup + port-kill fallback. Run AFTER the build
gate (npm run build) - the literal scan reads the production chunks.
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
DB_COPY = os.path.join(APP, "cf-verify-cfs42s1.db")
LEDGER = os.path.join(ROOT, "docs", "MILESTONES.md")
LOG_A = os.path.join(ROOT, "verify-3161-s42s1.log")
PORT_A = 3161
BASE_A = f"http://127.0.0.1:{PORT_A}"
SECRET = "***"

# Fixtures (the s41 family shapes).
U_H4 = "u_e2e_cfs42s1_h"          # sponsor holder + draft-project owner
U_D4 = "u_e2e_cfs42s1_d"          # an ordinary donor user (the privacy law)
P_ID, P_SLUG = "prj_e2e_cfs42s1_p", "e2e-cfs42s1-p"          # active
P_D_ID, P_D_SLUG = "prj_e2e_cfs42s1_dr", "e2e-cfs42s1-draft"  # draft
P_H_ID, P_H_SLUG = "prj_e2e_cfs42s1_hd", "e2e-cfs42s1-hidden"  # takedown-hidden
S_V4 = "spn_e2e_cfs42s1_v"        # VERIFIED, holder U_H4, logo set
S_U4 = "spn_e2e_cfs42s1_u"        # UNVERIFIED, holder U_H4, logo set (the
                                   # suppression proof: the row carries a
                                   # logo and the payload must still null it)
S_GHOST = "spn_e2e_cfs42s1_ghost"  # a dangling sponsor_id (no row - folds
                                    # into the aggregate, no phantom badge)
HOST_SLUG = "compute-fund"        # a real corpus project for the page route

# The panel literals that must ship in the production chunks (ASCII-stable
# substrings of the component source).
PANEL_LITERALS = [
    "MODEL SHARE",
    "DONOR SHARE",
    "Other patrons",
    "stamps, never steering",
    "No metered work in the window yet.",
    "(VERIFIED)",
    "(UNVERIFIED)",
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


CK_H = None  # set in main


def copy_sql(query, params=()):
    con = sqlite3.connect(DB_COPY, timeout=15)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(query, params).fetchall()]
    finally:
        con.close()


def seed_project(db, pid, slug, owner, status, cfq, hidden_at=None):
    db.execute("DELETE FROM projects WHERE id = ?", (pid,))
    cols = {c[1] for c in db.execute("PRAGMA table_info(projects)").fetchall()}
    values = {"id": pid, "cfq_id": cfq, "owner_id": owner,
              "slug": slug, "name": f"E2E s42s1 {status}", "status": status}
    if hidden_at:
        values["hidden_at"] = hidden_at
    for row in db.execute("PRAGMA table_info(projects)").fetchall():
        cname, ctype, notnull, dflt, pk = row[1], row[2], row[3], row[4], row[5]
        if cname in values or cname not in cols:
            continue
        if notnull and not dflt and not pk:
            values[cname] = 0 if "INT" in ctype.upper() or "REAL" in ctype.upper() else "e2e placeholder"
    if "claimed" in cols:
        values["claimed"] = 1
    names = list(values)
    db.execute(f"INSERT INTO projects ({', '.join(names)}) VALUES ({', '.join('?' for _ in names)})",
               [values[n] for n in names])


def seed_a(db):
    """Real corpus + fixtures: two users, three projects (active/draft/
    hidden), two sponsors (verified / unverified-both-carry-logos), five
    receipts (four in-window + one 400-day-old trap), seven donations
    (six in-window incl one dangling-sponsor row + one 400-day-old trap)."""
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("PRAGMA busy_timeout = 5000")
    # Mirror the app's OWN CF-S41 drift migration (db.ts addCol) on the copy:
    # the corpus's donations table predates the sponsor_id column, and
    # schema.sql's CREATE TABLE IF NOT EXISTS skips an existing table - the
    # column materializes at app db-init. Same statement, same shape.
    dcols = {c[1] for c in db.execute("PRAGMA table_info(donations)").fetchall()}
    if "sponsor_id" not in dcols:
        db.execute("ALTER TABLE donations ADD COLUMN sponsor_id TEXT")
    for uid, name in [(U_H4, "E2E s42s1 holder"), (U_D4, "E2E s42s1 donor")]:
        db.execute("DELETE FROM users WHERE id = ?", (uid,))
        db.execute("INSERT INTO users (id, email, pw_hash, display_name) VALUES (?, ?, ?, ?)",
                   (uid, f"{uid}@example.com", "scrypt$placeholder", name))
    seed_project(db, P_ID, P_SLUG, U_H4, "active", "CFQ-2026-99997")
    seed_project(db, P_D_ID, P_D_SLUG, U_H4, "draft", "CFQ-2026-99996")
    seed_project(db, P_H_ID, P_H_SLUG, U_H4, "active", "CFQ-2026-99995",
                 hidden_at=iso(NOW - timedelta(days=1)))
    created = iso(NOW - timedelta(days=2))
    verified = iso(NOW - timedelta(days=1))
    sponsors = [
        (S_V4, U_H4, "e2e-cfs42s1-verified", "E2E CFS42S1 Verified Co", "vh4@example.com",
         "vh4-e2e.example", "tok00000000000000000000000000s41", verified, "domain-txt",
         "/u/e2e-s42-logo.png", 0),
        (S_U4, U_H4, "e2e-cfs42s1-unverified", "E2E CFS42S1 Unverified Co", "uh4@example.com",
         "uh4-e2e.example", "tok00000000000000000000000000s42", None, None,
         "/u/e2e-s42-logo2.png", 0),  # the suppression proof: logo set, unverified
    ]
    for (sid, uid, slug, legal, contact, domain, token, v_at, p_method, logo, a_def) in sponsors:
        db.execute("DELETE FROM sponsors WHERE id = ?", (sid,))
        db.execute(
            "INSERT INTO sponsors (id, user_id, slug, legal_name, contact, domain, proof_token,"
            " verified_at, proof_method, logo_path, attribution_default, terms_accepted_at, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (sid, uid, slug, legal, contact, domain, token, v_at, p_method, logo, a_def, created, created))
    # receipts: 4 in-window (model-a x3, model-b x1) + 1 OLD trap (model-old,
    # 400 days - excluded by the default window AND by ?days=1).
    receipts = [
        ("rcp_e2e_cfs42s1_1", "e2e-model-a", 2, 100, 200, 0.01),
        ("rcp_e2e_cfs42s1_2", "e2e-model-a", 3, 100, 200, 0.02),
        ("rcp_e2e_cfs42s1_3", "e2e-model-a", 5, 100, 200, 0.03),
        ("rcp_e2e_cfs42s1_4", "e2e-model-b", 2, 50, 60, 0.04),
        ("rcp_e2e_cfs42s1_5", "e2e-model-old", 400, 999, 999, 9.99),
    ]
    for (rid, model, age_d, tin, tout, cost) in receipts:
        db.execute("DELETE FROM receipts WHERE id = ?", (rid,))
        db.execute(
            "INSERT INTO receipts (id, project_id, cfq_id, ts, model, kind, tokens_in,"
            " tokens_out, cost_usd, outcome) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (rid, P_ID, "CFQ-2026-99997", iso(NOW - timedelta(days=age_d)), model,
             "generation", tin, tout, cost, "success"))
    # donations: attributed (S_V4 x2 / S_U4 x1), one dangling ghost row,
    # two plain, + 1 OLD trap (400 days, 9999 cents - excluded).
    donations = [
        ("don_e2e_cfs42s1_1", U_H4, 2500, S_V4, 2),
        ("don_e2e_cfs42s1_2", U_H4, 2500, S_V4, 3),
        ("don_e2e_cfs42s1_3", U_H4, 1000, S_U4, 2),
        ("don_e2e_cfs42s1_4", U_D4, 700, S_GHOST, 2),   # dangling -> aggregate
        ("don_e2e_cfs42s1_5", U_D4, 500, None, 2),
        ("don_e2e_cfs42s1_6", U_D4, 500, None, 4),
        ("don_e2e_cfs42s1_7", U_D4, 9999, S_V4, 400),   # OLD trap -> excluded
    ]
    for (did, uid, cents, sponsor, age_d) in donations:
        db.execute("DELETE FROM donations WHERE id = ?", (did,))
        db.execute(
            "INSERT INTO donations (id, user_id, project_id, amount_cents, tier, demo,"
            " stripe_ref, sponsor_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (did, uid, P_ID, cents, "25", 1, None, sponsor, iso(NOW - timedelta(days=age_d))))
    db.commit()


def start_server(port, db_path, log):
    env = {**os.environ, "CF_DB_PATH": db_path, "CF_AUTH_SECRET": SECRET}
    # Deterministic demo mode (the step-1 @next/env law): an EMPTY STRING in
    # the initial process env blocks the app dir's .env value.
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


def pct_mirror(part, whole):
    if whole <= 0:
        return 0
    return round((part / whole) * 1000) / 10


def main():
    global CK_H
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

    CK_H = cookie_for(U_H4)

    shutil.copyfile(DB_REAL, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    seed_a(db)
    db.close()
    print(f"seeded {DB_COPY} (corpus + fixtures; tracked DB untouched)")

    # The no-mutation baseline (check 13): counts + sums BEFORE any request.
    don_base = copy_sql("SELECT COUNT(*) AS n, COALESCE(SUM(amount_cents),0) AS c"
                        " FROM donations WHERE project_id = ?", (P_ID,))[0]
    rec_base = copy_sql("SELECT COUNT(*) AS n, COALESCE(SUM(tokens_in + tokens_out),0) AS t"
                        " FROM receipts WHERE project_id = ?", (P_ID,))[0]

    server_a = start_server(PORT_A, DB_COPY, LOG_A)
    try:
        up = wait_up(BASE_A)
        check(f"1 server A up on :{PORT_A} (dev, CF_DB_PATH=corpus+fixtures copy)", up,
              "" if up else f"no 200 from /p/{HOST_SLUG} within 240s")
        if not up:
            return 1

        # -- 2: the endpoint laws ---------------------------------------------
        s, b, _ = http_req("GET", BASE_A + "/api/project-shares/no-such-slug-xyz")
        e2 = (js(b) or {}).get("error", "")
        s_h, _, _ = http_req("GET", BASE_A + f"/api/project-shares/{P_H_SLUG}")
        s_p, _, _ = http_req("PUT", BASE_A + f"/api/project-shares/{P_SLUG}")
        s_d, _, _ = http_req("DELETE", BASE_A + f"/api/project-shares/{P_SLUG}")
        check("2 the endpoint laws: unknown 404 NAMING + takedown-hidden 404 + PUT 405 + DELETE 405",
              s == 404 and e2 == "Unknown project." and s_h == 404 and s_p == 405 and s_d == 405,
              f"{s}/{s_h}/{s_p}/{s_d}")

        # -- 3: the draft law (pubproj verbatim) --------------------------------
        s_anon, _, _ = http_req("GET", BASE_A + f"/api/project-shares/{P_D_SLUG}")
        s_own, _, _ = http_req("GET", BASE_A + f"/api/project-shares/{P_D_SLUG}", cookie=CK_H)
        check("3 the draft law: anon 404 (private to strangers) + owner 200",
              s_anon == 404 and s_own == 200, f"{s_anon}/{s_own}")

        # -- 4: the public 200 shape --------------------------------------------
        s, b, _ = http_req("GET", BASE_A + f"/api/project-shares/{P_SLUG}")
        d = js(b) or {}
        shape_ok = (s == 200 and d.get("slug") == P_SLUG
                    and {"window_days", "model_share", "donor_share", "updated_at"} <= set(d.keys())
                    and d.get("window_days") == 365 and "error" not in d)
        check("4 the public 200 shape: slug + window_days 365 (the DECAY LAW default) + the four blocks",
              shape_ok, f"http {s}, keys={sorted(d.keys())}")

        # -- 5: the MODEL SHARE math == independent SQL --------------------------
        mirror = copy_sql(
            "SELECT model, COUNT(*) AS runs, SUM(tokens_in) AS ti, SUM(tokens_out) AS to_,"
            " SUM(cost_usd) AS cost FROM receipts WHERE project_id = ?"
            " AND ts >= datetime('now', '-' || 365 || ' days')"
            " GROUP BY model ORDER BY runs DESC, model ASC", (P_ID,))
        rows = (d.get("model_share") or {}).get("rows") or []
        runs_total = (d.get("model_share") or {}).get("runs_total")
        math_ok = runs_total == sum(m["runs"] for m in mirror) == 4 and len(rows) == len(mirror)
        for got, want in zip(rows, mirror):
            if not (got.get("model") == want["model"] and got.get("runs") == want["runs"]
                    and got.get("tokens_in") == want["ti"] and got.get("tokens_out") == want["to_"]
                    and abs(got.get("cost_usd", 0) - want["cost"]) < 1e-9):
                math_ok = False
        shares_sum = round(sum(m.get("share_pct", 0) for m in rows), 1)
        check("5 the MODEL SHARE math == independent SQL (order + values) + runs_total 4 + shares sum 100.0",
              math_ok and shares_sum == 100.0, f"runs_total={runs_total}, sum={shares_sum}")

        # -- 6: the WINDOW TRAP ---------------------------------------------------
        old_absent = all(m.get("model") != "e2e-model-old" for m in rows)
        s1, b1, _ = http_req("GET", BASE_A + f"/api/project-shares/{P_SLUG}?days=1")
        d1 = js(b1) or {}
        m1 = d1.get("model_share") or {}
        dn1 = d1.get("donor_share") or {}
        absence_ok = (m1.get("runs_total") == 0 and (m1.get("rows") or []) == []
                      and dn1.get("cents_total") == 0 and (dn1.get("rows") or []) == []
                      and dn1.get("other") is None)
        check("6 the WINDOW TRAP: the 400-day-old receipt EXCLUDED from the default window"
              " + ?days=1 honest absence (never invented)",
              old_absent and absence_ok, f"old_absent={old_absent}, days1={m1.get('runs_total')}/{dn1.get('cents_total')}")

        # -- 7: the clamp ----------------------------------------------------------
        s9, b9, _ = http_req("GET", BASE_A + f"/api/project-shares/{P_SLUG}?days=9999")
        s0, b0, _ = http_req("GET", BASE_A + f"/api/project-shares/{P_SLUG}?days=0")
        sabc, babc, _ = http_req("GET", BASE_A + f"/api/project-shares/{P_SLUG}?days=abc")
        clamp_ok = ((js(b9) or {}).get("window_days") == 365
                    and (js(b0) or {}).get("window_days") == 1
                    and (js(babc) or {}).get("window_days") == 365)
        check("7 the clamp: ?days=9999 -> 365 / ?days=0 -> 1 / ?days=abc -> 365 (the cost-averages precedent)",
              clamp_ok, f"{(js(b9) or {}).get('window_days')}/{(js(b0) or {}).get('window_days')}/{(js(babc) or {}).get('window_days')}")

        # -- 8: the DONOR SHARE math == independent SQL ----------------------------
        dmirror = copy_sql(
            "SELECT sponsor_id, COUNT(*) AS n, SUM(amount_cents) AS c FROM donations"
            " WHERE project_id = ? AND created_at >= datetime('now', '-' || 365 || ' days')"
            " GROUP BY sponsor_id", (P_ID,))
        want_cents = sum(r["c"] for r in dmirror)
        want_don = sum(r["n"] for r in dmirror)
        want_sv4 = next((r["c"] for r in dmirror if r["sponsor_id"] == S_V4), 0)
        want_su4 = next((r["c"] for r in dmirror if r["sponsor_id"] == S_U4), 0)
        want_other = sum(r["c"] for r in dmirror
                         if r["sponsor_id"] is None or r["sponsor_id"] == S_GHOST)
        want_other_n = sum(r["n"] for r in dmirror
                           if r["sponsor_id"] is None or r["sponsor_id"] == S_GHOST)
        ds = d.get("donor_share") or {}
        drows = ds.get("rows") or []
        other = ds.get("other")
        donor_ok = (ds.get("cents_total") == want_cents == 7700
                    and ds.get("donations_total") == want_don == 6
                    and len(drows) == 2
                    and drows[0].get("sponsor", {}).get("slug") == "e2e-cfs42s1-verified"
                    and drows[0].get("cents") == want_sv4 == 5000
                    and drows[0].get("share_pct") == pct_mirror(5000, 7700) == 64.9
                    and drows[1].get("cents") == want_su4 == 1000
                    and drows[1].get("share_pct") == pct_mirror(1000, 7700) == 13.0
                    and other is not None and other.get("cents") == want_other == 1700
                    and other.get("donations") == want_other_n == 3
                    and other.get("share_pct") == pct_mirror(1700, 7700) == 22.1)
        check("8 the DONOR SHARE math == independent SQL (attributed rows + the aggregate other line"
              " incl the dangling-sponsor fold + totals 7700/6)",
              donor_ok, f"cents={ds.get('cents_total')}, rows={[(r.get('cents'), r.get('share_pct')) for r in drows]}, other={other}")

        # -- 9: the BADGE LAW through the payload ----------------------------------
        sv = drows[0].get("sponsor", {}) if len(drows) > 0 else {}
        su = drows[1].get("sponsor", {}) if len(drows) > 1 else {}
        badge_ok = (sv.get("verified") is True and sv.get("logo_path") == "/u/e2e-s42-logo.png"
                    and su.get("verified") is False and su.get("logo_path") is None
                    and "contact" not in json.dumps(d) and "proof_token" not in json.dumps(d)
                    and "domain" not in json.dumps(d))
        check("9 the BADGE LAW through the payload: verified = badge + logo; UNVERIFIED = name"
              " WITHOUT logo (suppression: the row CARRIES a logo_path, the payload still nulls it)"
              " + no contact/proof_token/domain leak",
              badge_ok, f"sv={sv.get('verified')}/{sv.get('logo_path')}, su={su.get('verified')}/{su.get('logo_path')}")

        # -- 10: the privacy law (ZERO donor identities) -----------------------------
        blob10 = json.dumps(d)
        priv_ok = (U_H4 not in blob10 and U_D4 not in blob10
                   and "@example.com" not in blob10 and S_GHOST not in blob10
                   and "E2E s42s1 donor" not in blob10)
        check("10 the privacy law: ZERO donor identities in the payload (no user ids, no emails,"
              " no ghost sponsor id, no display names - the count-only convention)",
              priv_ok, "" if priv_ok else "identity leak found")

        # -- 11: the panel host page serves ------------------------------------------
        s_page, b_page, _ = http_req("GET", BASE_A + f"/p/{P_SLUG}")
        check("11 the panel host page serves: GET /p/e2e-cfs42s1-p 200 (the shell)",
              s_page == 200 and len(b_page) > 0, f"http {s_page}, {len(b_page)} bytes")

        # -- 12: the production build chunks carry the panel literals ------------------
        chunks_dir = os.path.join(APP, ".next", "static", "chunks")
        blob = ""
        n_chunks = 0
        for dirpath, dirnames, filenames in os.walk(chunks_dir):
            for fn in filenames:
                if fn.endswith(".js"):
                    n_chunks += 1
                    blob += open(os.path.join(dirpath, fn), encoding="utf-8", errors="replace").read()
        missing = [lit for lit in PANEL_LITERALS if lit not in blob]
        check("12 built chunks carry the panel literals (the CF-S35 step-2 precedent)",
              not missing and n_chunks > 0, f"{n_chunks} chunks scanned, missing={missing}")

        # -- 13: the no-mutation law ---------------------------------------------------
        don_after = copy_sql("SELECT COUNT(*) AS n, COALESCE(SUM(amount_cents),0) AS c"
                             " FROM donations WHERE project_id = ?", (P_ID,))[0]
        rec_after = copy_sql("SELECT COUNT(*) AS n, COALESCE(SUM(tokens_in + tokens_out),0) AS t"
                             " FROM receipts WHERE project_id = ?", (P_ID,))[0]
        src_lib = open(os.path.join(APP, "lib", "share-panels.ts"), encoding="utf-8").read()
        src_route = open(os.path.join(APP, "app", "api", "project-shares", "[slug]", "route.ts"),
                        encoding="utf-8").read()
        grep_ok = not any(re.search(pat, src_lib + src_route)
                          for pat in (r"INSERT INTO", r"DELETE FROM", r"UPDATE "))
        check("13 the no-mutation law: donations + receipts counts/sums identical across every GET"
              " + the source grep (no INSERT INTO / DELETE FROM / UPDATE - read-only by construction)",
              don_after == don_base and rec_after == rec_base and grep_ok,
              f"donations {don_base}=={don_after}, receipts {rec_base}=={rec_after}, grep_clean={grep_ok}")
    finally:
        kill_server(server_a, PORT_A)

    # -- 14: the tracked DB os.stat-only ---------------------------------------------
    real_stat_after = os.stat(DB_REAL)
    check("14 the tracked DB os.stat-only: size + mtime identical (never opened)",
          (real_stat_before.st_size, real_stat_before.st_mtime)
          == (real_stat_after.st_size, real_stat_after.st_mtime),
          f"{real_stat_before.st_size}/{real_stat_before.st_mtime} -> {real_stat_after.st_size}/{real_stat_after.st_mtime}")

    # -- 15: the ledger claim row --------------------------------------------------------
    ledger_txt = open(LEDGER, encoding="utf-8").read()
    s42_row = next((ln for ln in ledger_txt.splitlines() if ln.startswith("| CF-S42 ")), "")
    check("15 the ledger claim row: CF-S42 carries 'BUILD STEP 1 CLAIMED 2026-12-24 by Quinn'",
          "BUILD STEP 1 CLAIMED 2026-12-24 by Quinn" in s42_row, f"row len {len(s42_row)}")

    # -- 16: the collision law ------------------------------------------------------------
    st = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True,
                        cwd=ROOT, timeout=15).stdout
    tracked_mods = {ln[3:].strip() for ln in st.splitlines()
                    if ln[:2].strip() and not ln.startswith("??")}
    expected = {"app/app/p/[slug]/project-client.tsx"}
    check("16 the collision law: tracked mods subset of the expected set (the claim committed;"
          " the untracked admin/takedown/map WIP observed, never touched)",
          tracked_mods <= expected, f"tracked={sorted(tracked_mods)}")

    # -- 17: cleanup verified ---------------------------------------------------------------
    for suffix in ("", "-shm", "-wal"):
        p = DB_COPY + suffix
        if os.path.exists(p):
            os.remove(p)
    if os.path.exists(LOG_A):
        os.remove(LOG_A)
    leftovers = [f for f in os.listdir(APP) if f.startswith("cf-verify")]
    out2 = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, timeout=10).stdout
    listening = any(f":{PORT_A} " in ln and "LISTENING" in ln for ln in out2.splitlines())
    check("17 cleanup verified: no cf-verify leftovers, no LISTEN on :3161",
          not leftovers and not listening, f"leftovers={leftovers}, listening={listening}")

    n_pass = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"\nRESULT: {n_pass}/{len(RESULTS)} pass, {len(RESULTS) - n_pass} fail")
    return 0 if n_pass == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
