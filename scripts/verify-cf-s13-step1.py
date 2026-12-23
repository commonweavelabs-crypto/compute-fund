#!/usr/bin/env python3
"""CF-S13 build step 1 verification: agent_tokens + mint/revoke + /account/agents.

Harness pattern (per the 2026-12-21 runlog): dev server on a private port,
CF_DB_PATH pointed at a THROWAWAY copy of the tracked DB (the real one must stay
untouched - verified by hash before/after), idempotent seed + cleanup, explicit
cf_session cookie computed with the same secret source the server reads (never
printed), no cookie jar.

Run:  python scripts/verify-cf-s13-step1.py
Exit: 0 = ALL PASS, 1 = at least one check failed.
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

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
APP = os.path.join(ROOT, "app")
SCRATCH = os.path.join(APP, ".verify-cf-s13")
DB_REAL = os.path.join(APP, "compute-fund.db")
DB_COPY = os.path.join(SCRATCH, "compute-fund-verify.db")
PORT = 3113
BASE = f"http://127.0.0.1:{PORT}"

PASS = 0
FAIL = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global PASS, FAIL
    if ok:
        PASS += 1
        print(f"  ok   {name}")
    else:
        FAIL += 1
        print(f"  FAIL {name} {detail}")


def read_secret() -> str:
    # Same source the server reads: app/.env.local CF_AUTH_SECRET, else the
    # dev default in lib/auth.ts. Never printed.
    env_file = os.path.join(APP, ".env.local")
    if os.path.exists(env_file):
        for line in open(env_file, encoding="utf-8", errors="replace"):
            line = line.strip()
            if line.startswith("CF_AUTH_SECRET="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return "dev-only-rotate-me"


def session_cookie(user_id: str) -> str:
    expiry = int(time.time() * 1000) + 3600_000
    payload = f"{user_id}.{expiry}"
    sig = hmac.new(read_secret().encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"cf_session={payload}.{sig}"


def req(method: str, path: str, cookie: str | None = None, body: dict | None = None, timeout: int = 150):
    url = BASE + path
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    r.add_header("Content-Type", "application/json")
    if cookie:
        r.add_header("Cookie", cookie)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def seed(db_path: str) -> tuple[str, str, str, str]:
    """Idempotent seed: schema first (the server would apply it at first open;
    we need the tables to exist BEFORE seeding), then delete-then-insert fixed ids."""
    con = sqlite3.connect(db_path)
    con.executescript(open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read())
    con.executescript("""
      DELETE FROM agent_tokens WHERE user_id IN ('usr_verify_owner','usr_verify_intruder');
      DELETE FROM projects WHERE slug LIKE 'verify-cfs13-%';
      DELETE FROM users WHERE id IN ('usr_verify_owner','usr_verify_intruder');
    """)
    con.executescript("""
      INSERT INTO users (id, email, pw_hash, display_name)
        VALUES ('usr_verify_owner','verify-owner@example.test','oauth-no-local-password','Verify Owner'),
               ('usr_verify_intruder','verify-intruder@example.test','oauth-no-local-password','Verify Intruder');
      INSERT INTO projects (id, cfq_id, owner_id, slug, name, one_liner, question, data_inputs,
                            method, deliverable, done_criteria, falsified_by, review_process,
                            budget_credits, deadline, assumptions, status)
        VALUES ('prj_verify_cfs13','CFQ-VERIFY-001','usr_verify_owner','verify-cfs13-alpha','Verify Alpha',
                'verification fixture','q','d','[]','x','y','z','r',0,'2030-01-01','a','active');
    """)
    con.commit()
    con.close()
    return "usr_verify_owner", "usr_verify_intruder", "prj_verify_cfs13", "CFQ-VERIFY-001"


def main() -> int:
    if not os.path.exists(DB_REAL):
        print(f"tracked DB not found: {DB_REAL}")
        return 1
    os.makedirs(SCRATCH, exist_ok=True)
    for suffix in ("", "-wal", "-shm"):
        src = DB_REAL + suffix
        if os.path.exists(src):
            shutil.copyfile(src, DB_COPY + suffix)
    real_hash_before = sha256_file(DB_REAL)

    owner, intruder, project_id, cfq_id = seed(DB_COPY)
    cookie_owner = session_cookie(owner)
    cookie_intruder = session_cookie(intruder)

    env = dict(os.environ)
    env["CF_DB_PATH"] = DB_COPY
    npm = shutil.which("npm") or shutil.which("npm.cmd") or "npm.cmd"
    proc = subprocess.Popen(
        [npm, "run", "dev", "--", "-p", str(PORT)],
        cwd=APP, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        # wait for the dev server to come up (first Next compile can be slow)
        deadline = time.time() + 180
        up = False
        while time.time() < deadline:
            try:
                urllib.request.urlopen(BASE + "/", timeout=5)
                up = True
                break
            except Exception:
                time.sleep(2)
        if not up:
            print("dev server never came up")
            return 1

        print("== CF-S13 step 1 verification ==")
        # 1. unauthenticated list -> 401
        code, _ = req("GET", "/api/agents")
        check("1 GET /api/agents unauthenticated -> 401", code == 401, f"got {code}")

        # 2. mint without ownership -> 403
        code, body = req("POST", "/api/agents", cookie_intruder,
                         {"projectId": project_id, "agentName": "sneaky"})
        check("2 mint by non-owner -> 403", code == 403, f"got {code} {body[:80]}")

        # 3. mint by owner -> 200, token shape cfa_ + 32 hex
        code, body = req("POST", "/api/agents", cookie_owner,
                         {"projectId": project_id, "agentName": "runner-one", "scopes": ["propose", "note"]})
        d = json.loads(body) if code == 200 else {}
        tok = d.get("token", "")
        check("3 mint by owner -> 200", code == 200, f"got {code} {body[:120]}")
        check("3b token shape cfa_+32hex", bool(re.fullmatch(r"cfa_[0-9a-f]{32}", tok)), tok[:12] + "...")

        # 4. DB law: only the SHA-256 hash is stored; the raw token appears nowhere
        con = sqlite3.connect(DB_COPY)
        row = con.execute("SELECT token_hash, scopes, last_used_at, revoked_at FROM agent_tokens WHERE project_id=? AND agent_name=?",
                          (project_id, "runner-one")).fetchone()
        check("4a stored hash == sha256(raw)", row is not None and row[0] == hashlib.sha256(tok.encode()).hexdigest())
        check("4b scopes stored as granted JSON", row is not None and json.loads(row[1]) == ["propose", "note"])
        check("4c last_used_at starts NULL", row is not None and row[2] is None)
        leaked = False
        # pragmatic leak scan: the raw token must not appear in any column value
        for (tbl,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
            for c in [x[1] for x in con.execute(f"PRAGMA table_info({tbl})")]:
                try:
                    n = con.execute(f"SELECT COUNT(*) FROM {tbl} WHERE CAST({c} AS TEXT) LIKE ?", (f"%{tok}%",)).fetchone()[0]
                except Exception:
                    n = 0
                if n:
                    leaked = True
        check("4d raw token stored nowhere in the DB", not leaked)
        con.close()

        # 5. duplicate active mint -> 409
        code, _ = req("POST", "/api/agents", cookie_owner,
                      {"projectId": project_id, "agentName": "runner-one", "scopes": []})
        check("5 duplicate active (project, agent) -> 409", code == 409, f"got {code}")

        # 6. unknown scope -> 400 (honest refusal, not a silent drop)
        code, _ = req("POST", "/api/agents", cookie_owner,
                      {"projectId": project_id, "agentName": "bad-scope", "scopes": ["destroy-everything"]})
        check("6 unknown scope -> 400", code == 400, f"got {code}")

        # 7. owner list: token visible, hash + raw never in the response
        code, body = req("GET", "/api/agents", cookie_owner)
        d7 = json.loads(body) if code == 200 else {}
        toks = d7.get("tokens", [])
        mine = [t for t in toks if t.get("agent_name") == "runner-one"]
        check("7a owner list -> 200, token listed", code == 200 and len(mine) == 1, f"got {code}")
        check("7b list leaks no hash/raw", "token_hash" not in body and tok not in body)

        # 8. intruder list: empty (tokens are per-signer)
        code, body = req("GET", "/api/agents", cookie_intruder)
        check("8 intruder list -> 200, empty", code == 200 and json.loads(body).get("tokens") == [])

        # 9. revoke by non-owner -> 403; by owner -> 200; double revoke -> 409
        tid = mine[0]["id"] if mine else ""
        code, _ = req("POST", "/api/agents/revoke", cookie_intruder, {"tokenId": tid})
        check("9a revoke by non-owner -> 403", code == 403, f"got {code}")
        code, _ = req("POST", "/api/agents/revoke", cookie_owner, {"tokenId": tid})
        check("9b revoke by owner -> 200", code == 200, f"got {code}")
        code, _ = req("POST", "/api/agents/revoke", cookie_owner, {"tokenId": tid})
        check("9c double revoke -> 409", code == 409, f"got {code}")

        # 10. revoked row stays (never deleted) + re-mint after revoke succeeds
        con = sqlite3.connect(DB_COPY)
        row = con.execute("SELECT revoked_at FROM agent_tokens WHERE id=?", (tid,)).fetchone()
        con.close()
        check("10a revoked row kept with revoked_at set", row is not None and row[0] is not None)
        code, body = req("POST", "/api/agents", cookie_owner,
                         {"projectId": project_id, "agentName": "runner-one", "scopes": []})
        check("10b re-mint after revoke -> 200 (partial unique index)", code == 200, f"got {code}")

        # 11. the page renders
        code, body = req("GET", "/account/agents")
        check("11 /account/agents renders 200 with title", code == 200 and "Agents" in body, f"got {code}")

        # 12. the tracked DB is untouched
        check("12 tracked compute-fund.db untouched", sha256_file(DB_REAL) == real_hash_before)
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       capture_output=True)
        shutil.rmtree(SCRATCH, ignore_errors=True)

    print(f"\n{PASS}/{PASS + FAIL} checks passed" + (" — ALL PASS" if FAIL == 0 else f" — {FAIL} FAILED"))
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
