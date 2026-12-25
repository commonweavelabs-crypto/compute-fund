"""P2-09 FAILURE-ANALYSIS receipts scripted e2e (Quinn, 2026-12-22, sandbox branch quinn/run-2026-12-21).

POSITIONING-ACTIONS A3 applied as a build: a falsified milestone mints a PUBLIC
failure-analysis receipt (what was attempted, what the check found) — the
platform's answer to falsification is a published analysis, not a quiet
deletion. This script exercises the whole surface end to end:

  POST /api/failure-analysis  (mint: owner-or-admin law, CFQ no-hedging law on
                               `found`, falsified_by COPIED from the CFQ of
                               record — body can never overwrite it)
  GET  /api/pubproj/<slug>    (public exposure: failure_analyses + author_name)
  append-only law             (no PATCH/DELETE path; a repeat mint is a new row)

Runs against a THROWAWAY copy of compute-fund.db (server pointed at it via
CF_DB_PATH) on port 3116 — the tracked DB is never touched, and the copy
(+ any -shm/-wal sidecars) is deleted at the end. Idempotent: the seed deletes
previous e2e rows (fixed ids) before inserting.

Server mode (E2E_SERVER_MODE, default "dev"):
  dev   = `npm run dev` — fine when NO review instance is up; dev writes
          app/.next, which is what killed the 3115 review instance once
          (.next-conflict law, runlog 2026-12-22).
  start = `npx next start` — production mode is read-only on .next, so the
          e2e and the 3115 review instance coexist. Requires `npm run build`
          first (the script refuses without .next/BUILD_ID).

Auth: explicit cf_session cookie (HMAC-SHA256 over "userId.expiry", the exact
format lib/auth.ts mints) — NO cookie jar. The secret is read from
app/.env.local at runtime (same source the dev server reads; CF_AUTH_SECRET or
the dev default) and is never printed.

Checks:
  1  dev server up on :3116
  2  POST /api/failure-analysis, no auth          401
  3  POST valid, stranger                         403
  4  POST valid, owner (milestone + aftermath)    200 + fan_ id
  5  POST valid, admin (project-level)            200
  6  POST hedged `found` ("maybe ...")            422 + field "found" named
  7  POST missing `attempted`                     422 + field "attempted" named
  8  POST unknown slug                            404
  9  POST body fakes falsified_by                 200 + DB row quotes the CFQ
                                                  record of record (copy law)
  10 GET pubproj anon                             200 + 3 receipts verbatim +
                                                  author_name joined
  11 PATCH /api/failure-analysis                  405 (append-only: no update)
  12 DELETE /api/failure-analysis                 405 (append-only: no delete)
  13 repeat mint of check-4 body                  200 + DB count 4 (no dedupe)
  14 DB read-back: 4 rows, every field verbatim,
      author_id -> correct user, ts present
  15 GET /p/e2e-fa-project                        200 (page serves)
  16 GET /project/e2e-fa-project                  200 (page serves)

Usage: python scripts/e2e-p2-09-failure-analysis.py   (from anywhere; paths self-relative)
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
DB_COPY = os.path.join(APP, "cf-e2e-p209.db")
ENV_LOCAL = os.path.join(APP, ".env.local")
PORT = 3116
BASE_URL = f"http://127.0.0.1:{PORT}"
# "dev" (default) = npm run dev; "start" = npx next start (read-only on .next,
# safe while the 3115 review instance is up). See the docstring.
SERVER_MODE = os.environ.get("E2E_SERVER_MODE", "dev").strip().lower()

U_OWNER = "u_e2e_fa_owner"
U_OUTSIDER = "u_e2e_fa_outsider"
U_ADMIN = "u_e2e_fa_admin"
P_ID = "prj_e2e_fa_test"
P_SLUG = "e2e-fa-project"
# The CFQ field-7 observation of record — distinguishable from any body-supplied
# string, so check 9 proves the copy law (the body can never overwrite it).
CFQ_OF_RECORD = "the rerun bench scores below the archived baseline on any scenario"

RESULTS = []
MINTED = {}  # check-name -> returned receipt id (for the read-back)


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
    """Idempotent seed: clear previous e2e rows (fixed ids), insert users + project."""
    # The throwaway copy predates this feature's schema (the app's lazy
    # initializer creates tables on first open, and the server has not opened
    # the copy yet). Apply the repo's schema.sql first — exactly what the
    # server's lazy init does; CREATE TABLE IF NOT EXISTS is idempotent.
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("DELETE FROM failure_analyses WHERE project_id = ?", (P_ID,))
    db.execute("DELETE FROM projects WHERE id = ?", (P_ID,))
    db.execute("DELETE FROM users WHERE id IN (?, ?, ?)", (U_OWNER, U_OUTSIDER, U_ADMIN))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, role) VALUES (?, ?, ?, ?, ?)",
               (U_OWNER, "e2e-fa-owner@test.local", "x", "E2E FA Owner", "user"))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, role) VALUES (?, ?, ?, ?, ?)",
               (U_OUTSIDER, "e2e-fa-outsider@test.local", "x", "E2E FA Outsider", "user"))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, role) VALUES (?, ?, ?, ?, ?)",
               (U_ADMIN, "e2e-fa-admin@test.local", "x", "E2E FA Admin", "admin"))
    # projects: explicit values for the columns that matter; every OTHER
    # NOT NULL-no-default column gets a type-appropriate placeholder (read from
    # PRAGMA — type is index 2: INT/REAL -> 0, else placeholder string).
    explicit = {
        "id": P_ID, "cfq_id": "CFQ-2026-99901", "owner_id": U_OWNER, "slug": P_SLUG,
        "name": "E2E failure-analysis project",
        "one_liner": "e2e: falsified work gets published",
        "question": "Given the e2e corpus, does the mint path publish a failure analysis when the check falsifies the milestone?",
        "data_inputs": "e2e placeholder", "method": '["qwen3:8b"]',
        "deliverable": "a public failure-analysis receipt",
        "done_criteria": "receipt rows match minted values verbatim",
        "falsified_by": CFQ_OF_RECORD,
        "review_process": "e2e placeholder",
        "budget_credits": 100, "deadline": "2027-06-30", "assumptions": "e2e placeholder",
        "status": "active",
    }
    cols = db.execute("PRAGMA table_info(projects)").fetchall()
    values = dict(explicit)
    for cid, name, ctype, notnull, dflt, pk in cols:
        if name in values:
            continue
        if notnull and not dflt and not pk:
            values[name] = 0 if "INT" in ctype.upper() or "REAL" in ctype.upper() else "e2e placeholder"
    names = list(values)
    db.execute(
        f"INSERT INTO projects ({', '.join(names)}) VALUES ({', '.join('?' * len(names))})",
        tuple(values[n] for n in names),
    )
    db.commit()


def main():
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    secret = read_secret()
    tok_owner = token_for(U_OWNER, secret)
    tok_outsider = token_for(U_OUTSIDER, secret)
    tok_admin = token_for(U_ADMIN, secret)

    shutil.copyfile(DB_REAL, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    db.row_factory = sqlite3.Row
    seed(db)
    print(f"seeded {DB_COPY} (copy; tracked DB untouched)")

    if SERVER_MODE == "start" and not os.path.exists(os.path.join(APP, ".next", "BUILD_ID")):
        print("FATAL: E2E_SERVER_MODE=start needs a production build - run `npm run build` in app/ first")
        return 1
    server_cmd = (
        f"npm run dev -- -p {PORT}" if SERVER_MODE == "dev"
        else f"npx next start -H 127.0.0.1 -p {PORT}"
    )
    server = subprocess.Popen(
        server_cmd,
        shell=True, cwd=APP,
        env={**os.environ, "CF_DB_PATH": DB_COPY},
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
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
        check(f"1 server up on :{PORT} ({SERVER_MODE})", up, "" if up else "no answer within 180s")
        if not up:
            return 1

        valid_owner = {
            "slug": P_SLUG,
            "milestone": "M2 rerun bench",
            "attempted": "ported the router to the chunked summarizer and ran the rerun bench on the e2e corpus",
            "found": "the rerun bench scores below the archived baseline on 3 of 5 scenarios",
            "aftermath": "unspent credits return to the fund; the port is archived with this receipt",
        }

        # 2: minting requires identity
        s, _ = req("POST", "/api/failure-analysis", payload=valid_owner)
        check("2 POST no auth -> 401", s == 401, f"status={s}")

        # 3: a stranger may not mint on someone else's project
        s, _ = req("POST", "/api/failure-analysis", token=tok_outsider, payload=valid_owner)
        check("3 POST stranger -> 403", s == 403, f"status={s}")

        # 4: the owner mints (milestone-level, with aftermath)
        s, b = req("POST", "/api/failure-analysis", token=tok_owner, payload=valid_owner)
        d = js(b) or {}
        MINTED["owner"] = d.get("id", "")
        check("4 POST owner valid -> 200 + fan_ id", s == 200 and d.get("ok") is True and str(MINTED["owner"]).startswith("fan_"),
              f"status={s} id={MINTED['owner']}")

        # 5: a platform admin may mint on any project (project-level)
        admin_body = {k: v for k, v in valid_owner.items() if k != "milestone"}
        admin_body["attempted"] = "platform audit of the same milestone after community report"
        admin_body["found"] = "the archived baseline itself was mislabeled; the bench numbers stand"
        s, b = req("POST", "/api/failure-analysis", token=tok_admin, payload=admin_body)
        d = js(b) or {}
        MINTED["admin"] = d.get("id", "")
        check("5 POST admin project-level -> 200", s == 200 and d.get("ok") is True and str(MINTED["admin"]).startswith("fan_"),
              f"status={s} id={MINTED['admin']}")

        # 6: the CFQ no-hedging law applies to `found`
        hedged = {**valid_owner, "found": "maybe the bench probably failed"}
        s, b = req("POST", "/api/failure-analysis", token=tok_owner, payload=hedged)
        d = js(b) or {}
        fields = {e.get("field") for e in d.get("errors", []) if isinstance(e, dict)}
        check("6 POST hedged found -> 422 + field named", s == 422 and "found" in fields,
              f"status={s} fields={sorted(fields)}")

        # 7: the template requires `attempted`
        missing = {k: v for k, v in valid_owner.items() if k != "attempted"}
        s, b = req("POST", "/api/failure-analysis", token=tok_owner, payload=missing)
        d = js(b) or {}
        fields = {e.get("field") for e in d.get("errors", []) if isinstance(e, dict)}
        check("7 POST missing attempted -> 422 + field named", s == 422 and "attempted" in fields,
              f"status={s} fields={sorted(fields)}")

        # 8: unknown project -> 404
        s, _ = req("POST", "/api/failure-analysis", token=tok_owner, payload={**valid_owner, "slug": "e2e-no-such-project"})
        check("8 POST unknown slug -> 404", s == 404, f"status={s}")

        # 9: the falsified_by quote is the CFQ RECORD of record — the body can
        # never overwrite it (copy law).
        fake = {**valid_owner, "falsified_by": "OVERRIDE ATTEMPT — body cannot quote the record"}
        s, b = req("POST", "/api/failure-analysis", token=tok_owner, payload=fake)
        d = js(b) or {}
        MINTED["copylaw"] = d.get("id", "")
        row = db.execute("SELECT falsified_by FROM failure_analyses WHERE id = ?", (MINTED["copylaw"],)).fetchone()
        check("9 POST faked falsified_by -> row quotes CFQ record", s == 200 and row and row["falsified_by"] == CFQ_OF_RECORD,
              f"status={s} db={row['falsified_by'] if row else None!r}")

        # 10: public exposure — pubproj carries the receipts verbatim + author_name
        s, b = req("GET", f"/api/pubproj/{P_SLUG}")
        d = js(b) or {}
        fas = d.get("failure_analyses", [])
        by_id = {f.get("id"): f for f in fas}
        o = by_id.get(MINTED["owner"], {})
        a = by_id.get(MINTED["admin"], {})
        c = by_id.get(MINTED["copylaw"], {})
        ok10 = (
            s == 200 and len(fas) == 3
            and o.get("attempted") == valid_owner["attempted"]
            and o.get("found") == valid_owner["found"]
            and o.get("milestone") == "M2 rerun bench"
            and o.get("aftermath") == valid_owner["aftermath"]
            and o.get("falsified_by") == CFQ_OF_RECORD
            and o.get("author_name") == "E2E FA Owner"
            and a.get("milestone") is None and a.get("author_name") == "E2E FA Admin"
            and c.get("falsified_by") == CFQ_OF_RECORD
        )
        check("10 GET pubproj anon -> 3 receipts verbatim + author_name", ok10,
              f"status={s} n={len(fas)} owner_name={o.get('author_name')!r} admin_milestone={a.get('milestone')!r}")

        # 11-12: append-only law — no update, no delete path
        s, _ = req("PATCH", "/api/failure-analysis", token=tok_owner, payload={"id": MINTED["owner"], "found": "edited"})
        check("11 PATCH -> 405 (append-only)", s == 405, f"status={s}")
        s, _ = req("DELETE", "/api/failure-analysis", token=tok_owner, payload={"id": MINTED["owner"]})
        check("12 DELETE -> 405 (append-only)", s == 405, f"status={s}")

        # 13: a repeat mint is a NEW row — append-only, never deduped
        s, b = req("POST", "/api/failure-analysis", token=tok_owner, payload=valid_owner)
        d = js(b) or {}
        n_after = db.execute("SELECT COUNT(*) AS n FROM failure_analyses WHERE project_id = ?", (P_ID,)).fetchone()["n"]
        check("13 repeat mint -> 200 + DB count 4 (no dedupe)", s == 200 and n_after == 4,
              f"status={s} count={n_after}")

        # 14: DB read-back — every minted row, field by field BY NAME (catches
        # column-order transpositions static gates miss)
        rows = {r["id"]: r for r in db.execute(
            "SELECT id, project_id, cfq_id, milestone, attempted, found, falsified_by, aftermath, author_id, ts "
            "FROM failure_analyses WHERE project_id = ?", (P_ID,)).fetchall()}
        r_o, r_a, r_c = rows.get(MINTED["owner"]), rows.get(MINTED["admin"]), rows.get(MINTED["copylaw"])
        ok14 = (
            len(rows) == 4
            and r_o and r_o["project_id"] == P_ID and r_o["cfq_id"] == "CFQ-2026-99901"
            and r_o["milestone"] == "M2 rerun bench" and r_o["attempted"] == valid_owner["attempted"]
            and r_o["found"] == valid_owner["found"] and r_o["falsified_by"] == CFQ_OF_RECORD
            and r_o["aftermath"] == valid_owner["aftermath"] and r_o["author_id"] == U_OWNER and r_o["ts"]
            and r_a and r_a["milestone"] is None and r_a["author_id"] == U_ADMIN and r_a["ts"]
            and r_c and r_c["author_id"] == U_OWNER and r_c["falsified_by"] == CFQ_OF_RECORD and r_c["ts"]
        )
        check("14 DB read-back: 4 rows, fields verbatim by name", ok14,
              f"n={len(rows)} owner_ts={bool(r_o and r_o['ts'])}")

        # 15-16: both project surfaces serve the project (receipt render is client-side)
        s, _ = req("GET", f"/p/{P_SLUG}", timeout=120)
        check("15 GET /p/<slug> -> 200", s == 200, f"status={s}")
        s, _ = req("GET", f"/project/{P_SLUG}", timeout=120)
        check("16 GET /project/<slug> -> 200", s == 200, f"status={s}")

        db.close()
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], capture_output=True)
        for p in [DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal"]:
            try:
                os.remove(p)
            except OSError:
                pass
        print("cleanup: DB copy (+ sidecars) deleted; tracked DB never opened by the server (CF_DB_PATH)")

    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed" + (f" — FAILED: {failed}" if failed else " — ALL PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())