"""D-TAKEDOWN scripted e2e (Quinn, 2026-12-21, sandbox branch quinn/run-2026-12-21).

Runs the full takedown loop against a THROWAWAY copy of compute-fund.db
(server pointed at it via CF_DB_PATH) on dev port 3111 — the tracked DB is
never touched, and the copy is deleted at the end. Idempotent: seeds are
deleted + re-inserted by slug prefix 'e2e-takedown-' and fixed user ids, so
the script can be re-run as often as wanted.

Auth: explicit cf_session cookie (HMAC-SHA256 over "userId.expiry", the exact
format lib/auth.ts mints) — NO cookie jar, which dodges the 2026-12-19
urllib-jar 401 harness bug. The secret is read from app/.env.local at runtime
(same source the dev server reads; CF_AUTH_SECRET or the dev default) and is
never printed.

Checks:
  1  GET  /api/pubproj/<unclaimed>          200, claimed=false  (API exposes claimed)
  2  GET  /api/pubproj/<claimed>            200, claimed=true
  3  POST /api/takedown-request, no auth    401  (identity-protected door)
  4  POST /api/takedown-request, claimed    409  (owner first)
  5  POST /api/takedown-request, unclaimed  200  + reports row (kind=takedown, user_id set)
  6  GET  /api/admin/takedown               401 anon / 403 user / 200 admin (pending has the id)
  7  POST hide (admin, report_id)           200  + hidden_at set + takedown receipt + report honored
  8  GET  /api/pubproj/<unclaimed>          hidden:true, receipt visible, content NOT served
  9  POST hide again (admin)                409  already hidden
 10  POST unhide (admin)                    200  + hidden_at NULL + ops receipt
 11  GET  /api/pubproj/<unclaimed>          content restored
 12  GET  /p/<unclaimed> and /project/<unclaimed>   200  (pages render; the affordance itself is
       client-side — DOM assertions need the browser lane, which is off by rule;
       the API contract above + the build gate cover the wiring)
 13  rate limit: 6th identity-protected request in the hour   429

Usage: python scripts/e2e-d-takedown.py   (from anywhere; paths are self-relative)
Exit code: 0 = all checks pass, 1 = at least one FAIL.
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

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
DB_REAL = os.path.join(APP, "compute-fund.db")
DB_COPY = os.path.join(APP, "cf-e2e-test.db")
ENV_LOCAL = os.path.join(APP, ".env.local")
PORT = 3111
BASE_URL = f"http://127.0.0.1:{PORT}"
SLUG_UNCLAIMED = "e2e-takedown-unclaimed"
SLUG_CLAIMED = "e2e-takedown-claimed"
P_ID_UNCLAIMED = "p_e2e_unclaimed"
P_ID_CLAIMED = "p_e2e_claimed"
U_USER = "u_e2e_user"
U_ADMIN = "u_e2e_admin"

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))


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


def req(method, path, token=None, payload=None, timeout=90):
    url = BASE_URL + path
    data = json.dumps(payload).encode() if payload is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        r.add_header("Content-Type", "application/json")
    if token:
        r.add_header("Cookie", f"cf_session={token}")
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def js(body):
    try:
        return json.loads(body)
    except ValueError:
        return None


def seed(db):
    """Idempotent seed: clear previous e2e rows, insert fresh ones."""
    ph = "e2e-takedown-%"
    db.execute("DELETE FROM reports WHERE project_id IN (SELECT id FROM projects WHERE slug LIKE ?)", (ph,))
    db.execute("DELETE FROM receipts WHERE project_id IN (SELECT id FROM projects WHERE slug LIKE ?)", (ph,))
    db.execute("DELETE FROM projects WHERE slug LIKE ?", (ph,))
    db.execute("DELETE FROM users WHERE id IN (?, ?)", (U_USER, U_ADMIN))
    db.execute(
        "INSERT INTO users (id, email, pw_hash, display_name, role) VALUES (?, ?, ?, ?, ?)",
        (U_USER, "e2e-user@test.local", "x", "E2E User", "user"),
    )
    db.execute(
        "INSERT INTO users (id, email, pw_hash, display_name, role) VALUES (?, ?, ?, ?, ?)",
        (U_ADMIN, "e2e-admin@test.local", "x", "E2E Admin", "admin"),
    )
    proj_cols = (
        "id, cfq_id, owner_id, slug, name, one_liner, question, data_inputs, method, deliverable,"
        " done_criteria, falsified_by, review_process, budget_credits, deadline, assumptions, status, claimed"
    )
    proj_vals = (
        "?, ?, ?, ?, ?, 'e2e', 'e2e?', '', 'e2e', 'e2e', 'e2e', 'e2e', 'e2e', 0, '2027-01-01', '', 'active', ?"
    )
    db.execute(
        f"INSERT INTO projects ({proj_cols}) VALUES ({proj_vals})",
        (P_ID_UNCLAIMED, "CFQ-E2E-1", "", SLUG_UNCLAIMED, "E2E unclaimed import", 0),
    )
    db.execute(
        f"INSERT INTO projects ({proj_cols}) VALUES ({proj_vals})",
        (P_ID_CLAIMED, "CFQ-E2E-2", "", SLUG_CLAIMED, "E2E claimed control", 1),
    )
    db.commit()


def main():
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    secret = read_secret()
    tok_user = token_for(U_USER, secret)
    tok_admin = token_for(U_ADMIN, secret)

    shutil.copyfile(DB_REAL, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    seed(db)
    print(f"seeded {DB_COPY} (copy; tracked DB untouched)")

    server = subprocess.Popen(
        f"npm run dev -- -p {PORT}",
        shell=True, cwd=APP,
        env={**os.environ, "CF_DB_PATH": DB_COPY},
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        # wait for the dev server to answer
        up = False
        for _ in range(90):
            try:
                urllib.request.urlopen(BASE_URL + "/", timeout=3)
                up = True
                break
            except urllib.error.HTTPError:
                up = True  # any HTTP answer = server up
                break
            except OSError:
                time.sleep(2)
        if not up:
            check("dev server up on :3111", False, "no answer within 180s")
            return 1
        check("dev server up on :3111", True)

        # 1-2: pubproj exposes claimed
        s, b = req("GET", f"/api/pubproj/{SLUG_UNCLAIMED}")
        d = js(b) or {}
        check("1 GET pubproj unclaimed -> 200 claimed=false", s == 200 and d.get("claimed") is False, f"status={s} claimed={d.get('claimed')}")
        s, b = req("GET", f"/api/pubproj/{SLUG_CLAIMED}")
        d = js(b) or {}
        check("2 GET pubproj claimed -> 200 claimed=true", s == 200 and d.get("claimed") is True, f"status={s} claimed={d.get('claimed')}")

        # 3: identity-protected door
        s, b = req("POST", "/api/takedown-request", payload={"slug": SLUG_UNCLAIMED, "body": "anon probe"})
        check("3 POST takedown-request no auth -> 401", s == 401, f"status={s}")

        # 4: claimed project -> owner first
        s, b = req("POST", "/api/takedown-request", token=tok_user, payload={"slug": SLUG_CLAIMED, "body": "probe"})
        check("4 POST takedown-request on claimed -> 409", s == 409, f"status={s}")

        # 5: unclaimed -> request lands in the inbox
        s, b = req("POST", "/api/takedown-request", token=tok_user, payload={"slug": SLUG_UNCLAIMED, "body": "e2e: license problem probe"})
        d = js(b) or {}
        rid = d.get("id", "")
        row = db.execute("SELECT kind, user_id, status FROM reports WHERE id = ?", (rid,)).fetchone() if rid else None
        check("5 POST takedown-request unclaimed -> 200 + reports row", s == 200 and row == ("takedown", U_USER, "new"), f"status={s} row={row}")

        # 6: admin door ACLs
        s, _ = req("GET", "/api/admin/takedown")
        check("6a GET admin inbox anon -> 401", s == 401, f"status={s}")
        s, _ = req("GET", "/api/admin/takedown", token=tok_user)
        check("6b GET admin inbox user -> 403", s == 403, f"status={s}")
        s, b = req("GET", "/api/admin/takedown", token=tok_admin)
        d = js(b) or {}
        pending_ids = [p.get("id") for p in d.get("pending", [])]
        check("6c GET admin inbox admin -> 200, pending has the request", s == 200 and rid in pending_ids, f"status={s} pending={pending_ids}")

        # 7: hide (admin) -> hidden_at + takedown receipt + report honored
        s, b = req("POST", "/api/admin/takedown", token=tok_admin, payload={"slug": SLUG_UNCLAIMED, "action": "hide", "report_id": rid})
        d = js(b) or {}
        hid = db.execute("SELECT hidden_at, hidden_receipt_id FROM projects WHERE id = ?", (P_ID_UNCLAIMED,)).fetchone()
        rep = db.execute("SELECT status FROM reports WHERE id = ?", (rid,)).fetchone()
        rct = db.execute("SELECT kind FROM receipts WHERE id = ?", (hid[1],)).fetchone() if hid and hid[1] else None
        check("7 POST hide -> 200 + hidden_at + takedown receipt + honored", s == 200 and hid and hid[0] and rct == ("takedown",) and rep == ("honored",), f"status={s} hidden={hid} receipt={rct} report={rep}")

        # 8: hidden page serves ONLY the notice + receipt
        s, b = req("GET", f"/api/pubproj/{SLUG_UNCLAIMED}")
        d = js(b) or {}
        check("8 GET pubproj hidden -> hidden:true + receipt, no content", s == 200 and d.get("hidden") is True and bool(d.get("receipt")) and "question" not in d, f"status={s} keys={sorted(d.keys())}")

        # 9: hide again -> 409
        s, _ = req("POST", "/api/admin/takedown", token=tok_admin, payload={"slug": SLUG_UNCLAIMED, "action": "hide"})
        check("9 POST hide again -> 409", s == 409, f"status={s}")

        # 10: unhide -> restored + ops receipt (the project's hidden_receipt_id is
        # cleared by design — the ops receipt is referenced by the API response)
        s, b = req("POST", "/api/admin/takedown", token=tok_admin, payload={"slug": SLUG_UNCLAIMED, "action": "unhide"})
        d = js(b) or {}
        ops_id = d.get("receipt_id", "")
        hid2 = db.execute("SELECT hidden_at FROM projects WHERE id = ?", (P_ID_UNCLAIMED,)).fetchone()
        rct2 = db.execute("SELECT kind FROM receipts WHERE id = ?", (ops_id,)).fetchone() if ops_id else None
        check("10 POST unhide -> 200 + hidden_at NULL + ops receipt", s == 200 and hid2 and hid2[0] is None and rct2 == ("ops",), f"status={s} hidden={hid2} ops_receipt={rct2}")

        # 11: content restored
        s, b = req("GET", f"/api/pubproj/{SLUG_UNCLAIMED}")
        d = js(b) or {}
        check("11 GET pubproj restored -> full content", s == 200 and d.get("hidden") is not True and "question" in d, f"status={s}")

        # 12: pages render (server HTML; affordance is client-side)
        s1, b1 = req("GET", f"/p/{SLUG_UNCLAIMED}")
        s2, b2 = req("GET", f"/project/{SLUG_UNCLAIMED}")
        check("12 pages render -> 200", s1 == 200 and "<" in b1 and s2 == 200 and "<" in b2, f"/p={s1} /project={s2}")

        # 13: rate limit (5/h/user): row #5 exists from check 5; add 4 more, 6th must 429
        codes = []
        for i in range(4):
            s, _ = req("POST", "/api/takedown-request", token=tok_user, payload={"slug": SLUG_UNCLAIMED, "body": f"rate probe {i}"})
            codes.append(s)
        s6, _ = req("POST", "/api/takedown-request", token=tok_user, payload={"slug": SLUG_UNCLAIMED, "body": "rate probe 6"})
        check("13 rate limit -> 4x200 then 429", codes == [200] * 4 and s6 == 429, f"codes={codes} sixth={s6}")

        db.close()
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], capture_output=True)
        try:
            os.remove(DB_COPY)
            print("cleanup: DB copy deleted; tracked DB never opened by the server (CF_DB_PATH)")
        except OSError as e:
            print("cleanup WARNING:", e)

    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed" + (f" — FAILED: {failed}" if failed else " — ALL PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())