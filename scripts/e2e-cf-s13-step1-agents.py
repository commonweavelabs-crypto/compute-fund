"""CF-S13 step 1 (agent tokens) scripted e2e (Quinn, 2026-12-22, sandbox quinn/run-2026-12-21).

MCP spec of record: docs/SPECS/MCP-SPEC-COMPUTE-FUND.md section 4 (token law) +
section 8 build order step 1: agent_tokens table + mint/revoke routes +
/account/agents page. This script exercises the whole surface end to end:

  GET  /api/account/agents              (owner list + owned projects; 401 anon)
  POST /api/account/agents              (mint: owner-only law, store-at-mint law,
                                         scopes default OFF, one active token
                                         per project+agent, 422 field naming)
  POST /api/account/agents/<id>/revoke  (ownership 404, already-revoked 409,
                                         revocation = history row, pair freed)

Runs against a THROWAWAY copy of compute-fund.db (server pointed at it via
CF_DB_PATH) on port 3117 — the tracked DB is never touched, and the copy
(+ any -shm/-wal sidecars) is deleted at the end. Idempotent: the seed deletes
previous e2e rows (fixed ids) before inserting.

Server mode (E2E_SERVER_MODE, default "dev"): same contract as the P2-09
harness — "start" (npx next start) is read-only on .next, so the e2e coexists
with the 3115 review instance (the .next-conflict law).

Checks:
  1  server up on :3117
  2  GET  /api/account/agents, no auth        401
  3  POST mint, no auth                       401
  4  POST mint, missing slug                  400
  5  POST mint, unknown slug                  404
  6  POST mint, stranger on owner's project   403 (owner-only law)
  7  POST mint, missing agent_name            422 + field named
  8  POST mint, unknown scope                 422 + field named
  9  POST mint, valid (scopes [propose])      200 + cfa_ + 64 hex + agt_ id
 10  DB read-back: token_hash == sha256(raw), scopes '["propose"]',
     revoked_at NULL, last_used_at NULL (store-at-mint + default laws)
 11  POST mint, same pair while active        409 (one active token law)
 12  POST mint, no scopes field               200 + DB scopes '[]' (default OFF)
 13  revoke token A by owner                  200 + DB revoked_at set, hash intact
 14  re-mint the same pair after revoke       200 + pair row count 2 (history)
 15  revoke A by outsider                     404 (ownership) ; owner again 409
 16  GET list: names+slug+fingerprint, raw token NEVER in the body;
     /account/agents page serves 200

Usage: python scripts/e2e-cf-s13-step1-agents.py   (from anywhere; paths self-relative)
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
DB_COPY = os.path.join(APP, "cf-e2e-cfs13.db")
ENV_LOCAL = os.path.join(APP, ".env.local")
PORT = 3117
BASE_URL = f"http://127.0.0.1:{PORT}"
SERVER_MODE = os.environ.get("E2E_SERVER_MODE", "dev").strip().lower()

U_OWNER = "u_e2e_ag_owner"
U_OUTSIDER = "u_e2e_ag_outsider"
P_ID = "prj_e2e_ag_test"
P_SLUG = "e2e-agents-project"
AGENT_A = "alpha-e2e"
AGENT_B = "beta-e2e"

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
    """Idempotent seed: clear previous e2e rows (fixed ids), insert users + project.
    schema.sql is applied first — exactly what the server's lazy init does;
    CREATE TABLE IF NOT EXISTS is idempotent (the copy predates agent_tokens)."""
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("DELETE FROM agent_tokens WHERE project_id = ?", (P_ID,))
    db.execute("DELETE FROM projects WHERE id = ?", (P_ID,))
    db.execute("DELETE FROM users WHERE id IN (?, ?)", (U_OWNER, U_OUTSIDER))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, role) VALUES (?, ?, ?, ?, ?)",
               (U_OWNER, "e2e-ag-owner@test.local", "x", "E2E Agents Owner", "user"))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, role) VALUES (?, ?, ?, ?, ?)",
               (U_OUTSIDER, "e2e-ag-outsider@test.local", "x", "E2E Agents Outsider", "user"))
    explicit = {
        "id": P_ID, "cfq_id": "CFQ-2026-99902", "owner_id": U_OWNER, "slug": P_SLUG,
        "name": "E2E agent-tokens project",
        "one_liner": "e2e: agent badges minted, shown once, revoked as history",
        "question": "Given the e2e corpus, does the token surface enforce the section-4 token law?",
        "data_inputs": "e2e placeholder", "method": '["qwen3:8b"]',
        "deliverable": "an owner-only token surface",
        "done_criteria": "mint/revoke/list checks pass verbatim",
        "falsified_by": "any token row carrying a raw token value",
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
    raw_a = ""
    id_a = ""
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

        # 2-3: the surface is identity-gated
        s, _ = req("GET", "/api/account/agents")
        check("2 GET list no auth -> 401", s == 401, f"status={s}")
        s, _ = req("POST", "/api/account/agents", payload={"slug": P_SLUG, "agent_name": AGENT_A})
        check("3 POST mint no auth -> 401", s == 401, f"status={s}")

        # 4-6: input + ownership laws
        s, _ = req("POST", "/api/account/agents", token=tok_owner, payload={})
        check("4 POST missing slug -> 400", s == 400, f"status={s}")
        s, _ = req("POST", "/api/account/agents", token=tok_owner, payload={"slug": "e2e-no-such-project", "agent_name": AGENT_A})
        check("5 POST unknown slug -> 404", s == 404, f"status={s}")
        s, _ = req("POST", "/api/account/agents", token=tok_outsider, payload={"slug": P_SLUG, "agent_name": AGENT_A})
        check("6 POST stranger -> 403 (owner-only)", s == 403, f"status={s}")

        # 7-8: field naming on bad input
        s, b = req("POST", "/api/account/agents", token=tok_owner, payload={"slug": P_SLUG})
        d = js(b) or {}
        fields = {e.get("field") for e in d.get("errors", []) if isinstance(e, dict)}
        check("7 POST missing agent_name -> 422 + field named", s == 422 and "agent_name" in fields,
              f"status={s} fields={sorted(fields)}")
        s, b = req("POST", "/api/account/agents", token=tok_owner, payload={"slug": P_SLUG, "agent_name": AGENT_A, "scopes": ["launch"]})
        d = js(b) or {}
        fields = {e.get("field") for e in d.get("errors", []) if isinstance(e, dict)}
        check("8 POST unknown scope -> 422 + field named", s == 422 and "scopes" in fields,
              f"status={s} fields={sorted(fields)}")

        # 9: a valid mint — token shape + once-shown law
        s, b = req("POST", "/api/account/agents", token=tok_owner,
                   payload={"slug": P_SLUG, "agent_name": AGENT_A, "scopes": ["propose"]})
        d = js(b) or {}
        raw_a = d.get("token", "")
        id_a = d.get("id", "")
        ok9 = (s == 200 and d.get("ok") is True
               and re.fullmatch(r"cfa_[0-9a-f]{64}", raw_a) is not None
               and str(id_a).startswith("agt_")
               and d.get("scopes") == ["propose"]
               and "not shown again" in d.get("note", ""))
        check("9 POST mint valid -> 200 + cfa_ 64-hex + agt_ id + once-note", ok9,
              f"status={s} token={raw_a[:8]}... id={id_a}")

        # 10: store-at-mint law — DB carries the sha256, never the raw
        row = db.execute("SELECT token_hash, scopes, revoked_at, last_used_at, user_id, project_id, agent_name "
                         "FROM agent_tokens WHERE id = ?", (id_a,)).fetchone()
        ok10 = (row is not None
                and row["token_hash"] == hashlib.sha256(raw_a.encode()).hexdigest()
                and row["scopes"] == '["propose"]'
                and row["revoked_at"] is None and row["last_used_at"] is None
                and row["user_id"] == U_OWNER and row["project_id"] == P_ID
                and row["agent_name"] == AGENT_A)
        check("10 DB read-back: sha256 stored, scopes verbatim, timestamps null", ok10,
              f"hash_ok={row and row['token_hash'] == hashlib.sha256(raw_a.encode()).hexdigest()}")

        # 11: one ACTIVE token per (project, agent)
        s, b = req("POST", "/api/account/agents", token=tok_owner,
                   payload={"slug": P_SLUG, "agent_name": AGENT_A, "scopes": ["propose"]})
        check("11 POST same pair while active -> 409", s == 409, f"status={s}")

        # 12: scopes default OFF (omitted field = read-only agent)
        s, b = req("POST", "/api/account/agents", token=tok_owner,
                   payload={"slug": P_SLUG, "agent_name": AGENT_B})
        d = js(b) or {}
        row = db.execute("SELECT scopes, token_hash FROM agent_tokens WHERE id = ?", (d.get("id", ""),)).fetchone()
        ok12 = s == 200 and d.get("scopes") == [] and row and row["scopes"] == "[]"
        check("12 POST mint without scopes -> 200 + DB scopes '[]' (default OFF)", ok12, f"status={s}")

        # 13: revocation — owner revokes; history row, hash untouched
        s, b = req("POST", f"/api/account/agents/{id_a}/revoke", token=tok_owner)
        row = db.execute("SELECT revoked_at, token_hash FROM agent_tokens WHERE id = ?", (id_a,)).fetchone()
        ok13 = (s == 200 and js(b or "").get("ok") is True and row
                and row["revoked_at"] is not None
                and row["token_hash"] == hashlib.sha256(raw_a.encode()).hexdigest())
        check("13 revoke by owner -> 200 + revoked_at set + hash intact", ok13, f"status={s}")

        # 14: a revoked token frees the pair — re-mint is a NEW row (history)
        s, b = req("POST", "/api/account/agents", token=tok_owner,
                   payload={"slug": P_SLUG, "agent_name": AGENT_A, "scopes": ["claim"]})
        d = js(b) or {}
        n_pair = db.execute("SELECT COUNT(*) AS n FROM agent_tokens WHERE project_id = ? AND agent_name = ?",
                            (P_ID, AGENT_A)).fetchone()["n"]
        check("14 re-mint after revoke -> 200 + pair rows 2 (history)", s == 200 and n_pair == 2,
              f"status={s} pair_rows={n_pair}")

        # 15: revoke ownership + honesty on repeat
        s, _ = req("POST", f"/api/account/agents/{id_a}/revoke", token=tok_outsider)
        check("15a revoke A by outsider -> 404 (not theirs)", s == 404, f"status={s}")
        s, _ = req("POST", f"/api/account/agents/{id_a}/revoke", token=tok_owner)
        check("15b revoke A by owner again -> 409 (already revoked)", s == 409, f"status={s}")

        # 16: the list never re-exposes a raw token; the page serves
        s, b = req("GET", "/api/account/agents", token=tok_owner)
        d = js(b) or {}
        toks = d.get("tokens", [])
        names = {t.get("agent_name") for t in toks}
        body_has_raw = bool(raw_a) and raw_a in b
        fp_ok = all(len(t.get("hash_fp", "")) == 8 for t in toks)
        proj_ok = any(t.get("project_slug") == P_SLUG for t in toks)
        s2, _ = req("GET", "/account/agents", timeout=120)
        check("16 GET list: names+slug+fingerprint, raw NEVER in body; page 200",
              s == 200 and AGENT_A in names and AGENT_B in names and not body_has_raw and fp_ok and proj_ok and s2 == 200,
              f"status={s} page={s2} raw_leak={body_has_raw} n={len(toks)}")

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