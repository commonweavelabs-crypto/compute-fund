"""D3 CREATE-PATH scripted e2e (Quinn, 2026-12-21, sandbox branch quinn/run-2026-12-21).

The D3-TEST precedent ("scripted integration tests for the whole create path",
ROADMAP) applied to the D3-CREATE-FLOW build: the /create creator workspace and
the APIs behind it, end to end — CFQ lint at intake, draft privacy, upload rail,
org creation under a user, PUBLISH -> public, transfer back to personal.

Runs against a THROWAWAY copy of compute-fund.db (server pointed at it via
CF_DB_PATH) on dev port 3112 — the tracked DB is never touched, and the copy
(+ any -shm/-wal sidecars) is deleted at the end. Idempotent: the seed deletes
previous e2e rows (fixed user ids + owned projects/orgs) before inserting, so
the script can be re-run as often as wanted.

Auth: explicit cf_session cookie (HMAC-SHA256 over "userId.expiry", the exact
format lib/auth.ts mints) — NO cookie jar, which dodges the 2026-12-19
urllib-jar 401 harness bug. The secret is read from app/.env.local at runtime
(same source the dev server reads; CF_AUTH_SECRET or the dev default) and is
never printed.

Checks:
  1  GET  /create (anon)                    200  (route exists; the workspace is
                                              client-side, same as /account)
  2  POST /api/project, no auth             401
  3  POST /api/project, bad CFQ             422 + every failing field named
  4  POST /api/project, valid, status=draft 200 + DB row draft + CFQ-<year>-NNN id
                                              (NNN = 3+ digits; the allocator pads to a
                                              floor of 3 and grows past 999)
  5  GET  /api/account (creator)            draft listed in the workspace
  6  GET  /api/pubproj/<draft> (anon)       404  (DRAFT is private)
  7  GET  /api/pubproj/<draft> (creator)    200  (owner sees their draft)
  8  POST /api/upload, valid 1x1 png        200 + file on disk under public/u/
  9  POST /api/upload, >2 MB                413
  10 POST /api/upload, wrong type           415
  11 POST /api/org                          200 + listed in GET /api/org
  12 POST /api/project #2 with org_slug     200 + owner_org_id set (DB)
  13 PATCH /api/project publish (creator)   200 + DB status active
  14 GET  /api/pubproj/<published> (anon)   200  (PUBLISH -> public page data)
  15 PATCH publish again                    409
  16 PATCH transfer org_slug=''             200 + owner_org_id NULL (DB)
  17 PATCH publish by a stranger            403
  18 PATCH publish anon                     401

Usage: python scripts/e2e-d3-create.py   (from anywhere; paths are self-relative)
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
DB_COPY = os.path.join(APP, "cf-e2e-d3create.db")
ENV_LOCAL = os.path.join(APP, ".env.local")
UPLOAD_DIR = os.path.join(APP, "public", "u")
PORT = 3112
BASE_URL = f"http://127.0.0.1:{PORT}"
U_CREATOR = "u_e2e_creator"
U_STRANGER = "u_e2e_stranger"

# 1x1 transparent PNG (valid image/png payload for the upload rail).
PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06"
    b"\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00"
    b"\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)

VALID_CFQ = {
    "name": "E2E create-path draft",
    "one_liner": "e2e: a question that lints clean",
    "question": "Given the corpus at https://example.com/n001, does applying chunked summarization produce a verified index?",
    "data_inputs": "corpus https://example.com/n001 (CC-BY), named and versioned",
    "method": '["qwen3:8b"]',
    "deliverable": "a downloadable index file",
    "done_criteria": "recall >= 0.9 on 500 held-out pairs",
    "falsified_by": "recall below 0.9 on the held-out set",
    "review_process": "maintainer checks the index against the held-out set",
    "budget_credits": 100,
    "deadline": "2027-06-30",
    "assumptions": "the corpus stays licensed and accessible",
}
BAD_CFQ = {
    "name": "E2E create-path bad",
    "question": "what do you think about stuff",            # no Given/does/produce frame
    "data_inputs": "we'll gather some data",                 # vague sourcing
    "method": "not json",                                    # not a JSON array
    "deliverable": "",                                       # missing
    "done_criteria": "no numbers here",                      # no quantified threshold
    "falsified_by": "maybe it probably breaks",              # hedged
    "review_process": "",                                    # missing
    "budget_credits": 0,                                     # not positive
    "deadline": "soon",                                      # not ISO
    "assumptions": "",                                       # missing
}
EXPECTED_LINT_FIELDS = {
    "question", "data_inputs", "method", "deliverable", "done_criteria",
    "falsified_by", "review_process", "budget_credits", "deadline", "assumptions",
}

RESULTS = []
UPLOADED = []  # public/u/ files created during this run (deleted in cleanup)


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


def req_multipart(path, token, filename, content, filetype):
    """POST a multipart/form-data upload (urllib has no built-in form encoder)."""
    boundary = "----e2ed3create"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {filetype}\r\n\r\n"
    ).encode() + content + f"\r\n--{boundary}\r\n".encode()
    # kind=logo is the second field (the route reads file + kind)
    body += f'Content-Disposition: form-data; name="kind"\r\n\r\nlogo\r\n'.encode()
    body += f"--{boundary}--\r\n".encode()
    r = urllib.request.Request(BASE_URL + path, data=body, method="POST")
    r.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    if token:
        r.add_header("Cookie", f"cf_session={token}")
    try:
        with urllib.request.urlopen(r, timeout=90) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def js(body):
    try:
        return json.loads(body)
    except ValueError:
        return None


def seed(db):
    """Idempotent seed: clear previous e2e rows (fixed ids), insert fresh users."""
    db.execute("DELETE FROM orgs WHERE owner_id IN (?, ?)", (U_CREATOR, U_STRANGER))
    db.execute("DELETE FROM projects WHERE owner_id IN (?, ?)", (U_CREATOR, U_STRANGER))
    db.execute("DELETE FROM users WHERE id IN (?, ?)", (U_CREATOR, U_STRANGER))
    db.execute(
        "INSERT INTO users (id, email, pw_hash, display_name, role) VALUES (?, ?, ?, ?, ?)",
        (U_CREATOR, "e2e-creator@test.local", "x", "E2E Creator", "user"),
    )
    db.execute(
        "INSERT INTO users (id, email, pw_hash, display_name, role) VALUES (?, ?, ?, ?, ?)",
        (U_STRANGER, "e2e-stranger@test.local", "x", "E2E Stranger", "user"),
    )
    db.commit()


def main():
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    secret = read_secret()
    tok_creator = token_for(U_CREATOR, secret)
    tok_stranger = token_for(U_STRANGER, secret)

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
            check(f"dev server up on :{PORT}", False, "no answer within 180s")
            return 1
        check(f"dev server up on :{PORT}", True)

        # 1: the /create route exists and renders (workspace content is client-side)
        s, b = req("GET", "/create")
        check("1 GET /create anon -> 200 (route exists)", s == 200 and "<" in b, f"status={s}")

        # 2: creation requires identity
        s, _ = req("POST", "/api/project", payload=VALID_CFQ)
        check("2 POST /api/project no auth -> 401", s == 401, f"status={s}")

        # 3: the Question Standard rejects bad answers, naming every failing field
        s, b = req("POST", "/api/project", token=tok_creator, payload=BAD_CFQ)
        d = js(b) or {}
        named = {e.get("field") for e in d.get("errors", []) if isinstance(e, dict)}
        check("3 POST bad CFQ -> 422 + all failing fields named", s == 422 and named == EXPECTED_LINT_FIELDS,
              f"status={s} named={sorted(named)}")

        # 4: a valid draft lands (private status, platform-assigned CFQ id)
        s, b = req("POST", "/api/project", token=tok_creator, payload={**VALID_CFQ, "status": "draft"})
        d = js(b) or {}
        slug = d.get("slug", "")
        row = db.execute("SELECT status, owner_id, cfq_id FROM projects WHERE slug = ?", (slug,)).fetchone() if slug else None
        year = str(time.gmtime().tm_year)
        # NNN is a floor, not a cap: lib/db.ts nextCfqId() pads to >=3 digits and grows past
        # that once the sequence exceeds 999 (the tracked DB is already at 2289 as of 2026-12-22).
        ok_id = bool(row and re.match(rf"^CFQ-{year}-\d{{3,}}$", str(row[2])))
        ok_row = bool(row and row[0] == "draft" and row[1] == U_CREATOR)
        check("4 POST valid draft -> 200 + DB draft + CFQ id", s == 200 and ok_row and ok_id,
              f"status={s} row={row} cfq_id={d.get('cfq_id')}")

        # 5: the workspace lists it
        s, b = req("GET", "/api/account", token=tok_creator)
        d = js(b) or {}
        listed = any(p.get("slug") == slug for p in d.get("projects", []))
        check("5 GET /api/account lists the draft", s == 200 and listed, f"status={s} listed={listed}")

        # 6-7: DRAFT privacy — strangers 404, the owner sees it
        s, _ = req("GET", f"/api/pubproj/{slug}")
        check("6 GET pubproj draft anon -> 404", s == 404, f"status={s}")
        s, b = req("GET", f"/api/pubproj/{slug}", token=tok_creator)
        d = js(b) or {}
        check("7 GET pubproj draft owner -> 200 status=draft", s == 200 and d.get("status") == "draft", f"status={s}")

        # 8: the static upload rail accepts an image and stores it locally
        s, b = req_multipart("/api/upload", tok_creator, "logo.png", PNG_1X1, "image/png")
        d = js(b) or {}
        upath = d.get("path", "")
        on_disk = bool(upath) and os.path.exists(os.path.join(APP, "public", upath.lstrip("/")))
        if on_disk:
            UPLOADED.append(os.path.join(APP, "public", upath.lstrip("/")))
        check("8 POST upload png -> 200 + file on disk", s == 200 and upath.startswith("/u/") and on_disk,
              f"status={s} path={upath}")

        # 9-10: the rail's limits
        s, _ = req_multipart("/api/upload", tok_creator, "big.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * (3 * 1024 * 1024), "image/png")
        check("9 POST upload 3 MB -> 413", s == 413, f"status={s}")
        s, _ = req_multipart("/api/upload", tok_creator, "doc.pdf", b"%PDF-1.4 fake", "application/pdf")
        check("10 POST upload wrong type -> 415", s == 415, f"status={s}")

        # 11: org/business account under the user
        s, b = req("POST", "/api/org", token=tok_creator, payload={"name": "E2E Test Studio"})
        d = js(b) or {}
        org_slug = d.get("slug", "")
        s2, b2 = req("GET", "/api/org", token=tok_creator)
        d2 = js(b2) or {}
        org_listed = any(o.get("slug") == org_slug for o in d2.get("orgs", []))
        check("11 POST /api/org -> 200 + listed", s == 200 and bool(org_slug) and org_listed,
              f"status={s} slug={org_slug} listed={org_listed}")

        # 12: a second project held by the org
        s, b = req("POST", "/api/project", token=tok_creator,
                   payload={**VALID_CFQ, "name": "E2E create-path org project", "status": "draft", "org_slug": org_slug})
        d = js(b) or {}
        slug2 = d.get("slug", "")
        own = db.execute(
            "SELECT p.owner_org_id, o.id FROM projects p LEFT JOIN orgs o ON o.slug = ? WHERE p.slug = ?",
            (org_slug, slug2)).fetchone() if slug2 else None
        check("12 POST project with org_slug -> owner_org_id set", s == 200 and own and own[0] == own[1],
              f"status={s} owner_org_id={own[0] if own else None}")

        # 13-14: PUBLISH -> public
        s, b = req("PATCH", "/api/project", token=tok_creator, payload={"slug": slug, "action": "publish"})
        d = js(b) or {}
        st = db.execute("SELECT status FROM projects WHERE slug = ?", (slug,)).fetchone()
        check("13 PATCH publish -> 200 + DB active", s == 200 and d.get("status") == "active" and st == ("active",),
              f"status={s} resp={d.get('status')} db={st}")
        s, b = req("GET", f"/api/pubproj/{slug}")
        d = js(b) or {}
        check("14 GET pubproj published anon -> 200", s == 200 and "question" in d, f"status={s}")

        # 15: publishing twice is rejected
        s, _ = req("PATCH", "/api/project", token=tok_creator, payload={"slug": slug, "action": "publish"})
        check("15 PATCH publish again -> 409", s == 409, f"status={s}")

        # 16: transfer back to the personal profile (TRANSFERABLE law)
        s, b = req("PATCH", "/api/project", token=tok_creator, payload={"slug": slug2, "action": "transfer", "org_slug": ""})
        own2 = db.execute("SELECT owner_org_id FROM projects WHERE slug = ?", (slug2,)).fetchone() if slug2 else None
        check("16 PATCH transfer org_slug='' -> 200 + personal", s == 200 and own2 == (None,),
              f"status={s} owner_org_id={own2[0] if own2 else None}")

        # 17-18: nobody else may publish someone else's draft
        s, _ = req("PATCH", "/api/project", token=tok_stranger, payload={"slug": slug2, "action": "publish"})
        check("17 PATCH publish stranger -> 403", s == 403, f"status={s}")
        s, _ = req("PATCH", "/api/project", payload={"slug": slug2, "action": "publish"})
        check("18 PATCH publish anon -> 401", s == 401, f"status={s}")

        db.close()
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], capture_output=True)
        for p in [DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal"]:
            try:
                os.remove(p)
            except OSError:
                pass
        for p in UPLOADED:
            try:
                os.remove(p)
            except OSError:
                pass
        print("cleanup: DB copy (+ sidecars) and uploaded test files deleted; tracked DB never opened by the server (CF_DB_PATH)")

    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed" + (f" — FAILED: {failed}" if failed else " — ALL PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())