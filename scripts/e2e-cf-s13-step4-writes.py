"""CF-S13 step 4 (MCP write tools behind scopes) FULL E2E harness
(Quinn, 2026-12-23, sandbox quinn/run-2026-12-21).

The behavioral gate for the step-4 build (commit 4759ab8): the four MCP
WRITE tools front the step-2 REST verb code paths - ONE SOURCE OF TRUTH,
TWO TRANSPORTS (MCP spec of record docs/SPECS/MCP-SPEC-COMPUTE-FUND.md
section 5) - and the owner-only agent log (spec section 6) tells the truth
about every write from either transport.

The laws exercised here are the step-2 laws; this harness proves they ride
the MCP transport identically, AND that a write started on one transport
lands where the other transport sees it (cross-transport identity):
  - honeypot, auth (401/revoked/unknown), scope (403 text), ownership
    (403 text), one-project law, rate limit (429 text) - all through MCP
  - the state machine: propose -> claim -> close -> note, refusals naming
    the rule (isError, in MCP clothing)
  - the append-only spine: milestone + transition + receipt + event rows
  - per-project serialization: six parallel MCP notes store all six
  - failure close mints the public failure analysis with falsified_by
    copied from the project RECORD (the body cannot supply it)
  - the agent log: every write from BOTH transports with its receipt id;
    honest empty list for a token that never wrote; history survives
    revocation; owner-only (401/404 laws)

Runs against a THROWAWAY copy of compute-fund.db (server pointed at it via
CF_DB_PATH) - the tracked DB is never touched; the copy (+ any -shm/-wal
sidecars) is deleted at the end. Idempotent seed: previous e2e rows
(fixed ids) are deleted before inserting. Dev server on :3117.

Usage: python scripts/e2e-cf-s13-step4-writes.py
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
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
DB_REAL = os.path.join(APP, "compute-fund.db")
DB_COPY = os.path.join(APP, "cf-e2e-cfs13s4.db")
ENV_LOCAL = os.path.join(APP, ".env.local")
PORT = 3117
BASE_URL = f"http://127.0.0.1:{PORT}"

READ_TOOLS = ["get_project", "list_milestones", "search_open_data", "search_projects"]
WRITE_TOOLS = ["propose_milestone", "claim_milestone", "close_milestone", "append_note", "ask_decision"]  # CF-S35 step 3: ask_decision

U_OWNER = "u_e2e_ag4b_owner"
U_OUTSIDER = "u_e2e_ag4b_outsider"
P1_ID = "prj_e2e_ag4b_claimed"
P1_SLUG = "e2e-ag4b-claimed"
P2_ID = "prj_e2e_ag4b_open"
P2_SLUG = "e2e-ag4b-open"
P1_FALSIFIED = "the e2e record: a close row without proof rides along"
ALL_SCOPES = ["propose", "claim", "close", "note"]

# MAIN adaptation (the step-2 port's adaptation class): the main step-1 token
# shape is cfa_ + 32 hex (agent-api bearer regex); the sandbox constants
# carried the full 64-hex digest, which 401'd on the regex.
T_FULL = "cfa_" + hashlib.sha256(b"e2e-ag4b-full").hexdigest()[:32]
T_STRANGER = "cfa_" + hashlib.sha256(b"e2e-ag4b-stranger").hexdigest()[:32]
T_P2 = "cfa_" + hashlib.sha256(b"e2e-ag4b-p2").hexdigest()[:32]
T_RO = "cfa_" + hashlib.sha256(b"e2e-ag4b-ro").hexdigest()[:32]
T_RATE = "cfa_" + hashlib.sha256(b"e2e-ag4b-rate").hexdigest()[:32]
T_REVOKED = "cfa_" + hashlib.sha256(b"e2e-ag4b-revoked").hexdigest()[:32]

ID_FULL = "agt_e2e_ag4b_full"
ID_STRANGER = "agt_e2e_ag4b_stranger"
ID_P2 = "agt_e2e_ag4b_p2"
ID_RO = "agt_e2e_ag4b_ro"
ID_RATE = "agt_e2e_ag4b_rate"
ID_REVOKED = "agt_e2e_ag4b_revoked"

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))


def read_secret():
    """CF_AUTH_SECRET from app/.env.local if present, else the dev default.
    Never printed (the log API needs a session cookie; the secret stays out
    of every output)."""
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
    except ValueError:
        return None


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def http_req(method, url, headers=None, raw_body=None, timeout=180):
    data = raw_body.encode() if raw_body is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    for k, v in (headers or {}).items():
        r.add_header(k, v)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace"), dict(resp.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), dict(e.headers)


def req(method, path, cookie=None, bearer=None, payload=None, timeout=90):
    headers = {}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    if cookie:
        headers["Cookie"] = f"cf_session={cookie}"
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    raw = json.dumps(payload) if payload is not None else None
    return http_req(method, BASE_URL + path, headers=headers, raw_body=raw, timeout=timeout)


def mcp_post(message=None, session=None, bearer=None):
    headers = {"Content-Type": "application/json"}
    if session:
        headers["Mcp-Session-Id"] = session
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    if message is None:
        return http_req("POST", BASE_URL + "/api/mcp", headers=headers, raw_body="")
    return http_req("POST", BASE_URL + "/api/mcp", headers=headers, raw_body=json.dumps(message))


def new_session():
    s, b, h = mcp_post({
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {
            "protocolVersion": "2025-11-25", "capabilities": {},
            "clientInfo": {"name": "e2e-cf-s13-step4", "version": "0.0.0"},
        },
    })
    sid = None
    for k, v in h.items():
        if k.lower() == "mcp-session-id":
            sid = v
    return s, js(b) or {}, sid


def tool_call(session, name, arguments, bearer=None, req_id=2):
    s, b, _ = mcp_post(
        {"jsonrpc": "2.0", "id": req_id, "method": "tools/call",
         "params": {"name": name, "arguments": arguments}},
        session=session, bearer=bearer,
    )
    return s, js(b) or {}


def tool_payload(d):
    res = d.get("result") or {}
    content = res.get("content") or [{}]
    text = content[0].get("text", "") if content else ""
    if res.get("isError"):
        return True, text
    try:
        return False, json.loads(text)
    except ValueError:
        return False, text


def seed(db):
    """Idempotent seed: clear previous e2e rows (fixed ids), insert users +
    two projects + six directly-seeded tokens. schema.sql first - exactly
    what the server's lazy init does; CREATE TABLE IF NOT EXISTS is
    idempotent. Tokens carry only the sha256 (store-at-mint law)."""
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("PRAGMA busy_timeout = 5000")
    for t in ("milestone_transitions", "milestones"):
        db.execute(f"DELETE FROM {t} WHERE project_id IN (?, ?)", (P1_ID, P2_ID))
    db.execute("DELETE FROM failure_analyses WHERE project_id IN (?, ?)", (P1_ID, P2_ID))
    db.execute("DELETE FROM receipts WHERE project_id IN (?, ?)", (P1_ID, P2_ID))
    db.execute("DELETE FROM events WHERE project_id IN (?, ?)", (P1_ID, P2_ID))
    db.execute("DELETE FROM agent_tokens WHERE project_id IN (?, ?)", (P1_ID, P2_ID))
    db.execute("DELETE FROM projects WHERE id IN (?, ?)", (P1_ID, P2_ID))
    db.execute("DELETE FROM users WHERE id IN (?, ?)", (U_OWNER, U_OUTSIDER))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, role) VALUES (?, ?, ?, ?, ?)",
               (U_OWNER, "e2e-ag4b-owner@test.local", "x", "E2E Step4b Owner", "user"))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, role) VALUES (?, ?, ?, ?, ?)",
               (U_OUTSIDER, "e2e-ag4b-outsider@test.local", "x", "E2E Step4b Outsider", "user"))
    cols = {c[1] for c in db.execute("PRAGMA table_info(projects)").fetchall()}
    for pid, slug, claimed, name in (
        (P1_ID, P1_SLUG, 1, "E2E step-4 writes project (claimed)"),
        (P2_ID, P2_SLUG, 0, "E2E step-4 writes project (unclaimed)"),
    ):
        explicit = {
            "id": pid, "cfq_id": "CFQ-2026-99906" if claimed else "CFQ-2026-99907", "owner_id": U_OWNER,
            "slug": slug, "name": name,
            "one_liner": "e2e: MCP write tools behind scopes, cross-transport",
            "question": "Given the e2e corpus, does a write on one transport land on the other?",
            "data_inputs": "e2e placeholder", "method": '["qwen3:8b"]',
            "deliverable": "the step-4 write tools + the agent log",
            "done_criteria": "the e2e checks pass verbatim",
            "falsified_by": P1_FALSIFIED,
            "review_process": "e2e placeholder",
            "budget_credits": 100, "deadline": "2027-06-30", "assumptions": "e2e placeholder",
            "status": "active",
        }
        if "claimed" in cols:
            explicit["claimed"] = claimed
        values = dict(explicit)
        for cid, cname, ctype, notnull, dflt, pk in db.execute("PRAGMA table_info(projects)").fetchall():
            if cname in values:
                continue
            if notnull and not dflt and not pk:
                values[cname] = 0 if "INT" in ctype.upper() or "REAL" in ctype.upper() else "e2e placeholder"
        names = list(values)
        db.execute(
            f"INSERT INTO projects ({', '.join(names)}) VALUES ({', '.join('?' * len(names))})",
            tuple(values[n] for n in names),
        )
    fixtures = (
        (ID_FULL, U_OWNER, P1_ID, "alpha4b-e2e", ALL_SCOPES, None),
        (ID_STRANGER, U_OUTSIDER, P1_ID, "beta4b-e2e", ALL_SCOPES, None),
        (ID_P2, U_OWNER, P2_ID, "gamma4b-e2e", ALL_SCOPES, None),
        (ID_RO, U_OWNER, P1_ID, "delta4b-e2e", [], None),
        (ID_RATE, U_OWNER, P1_ID, "epsilon4b-e2e", ["note"], None),
        (ID_REVOKED, U_OWNER, P2_ID, "zeta4b-e2e", ALL_SCOPES, None),  # revoked mid-run
    )
    for tid, uid, prj, agent, scopes, revoked in fixtures:
        raw = {"agt_e2e_ag4b_full": T_FULL, "agt_e2e_ag4b_stranger": T_STRANGER,
               "agt_e2e_ag4b_p2": T_P2, "agt_e2e_ag4b_ro": T_RO,
               "agt_e2e_ag4b_rate": T_RATE, "agt_e2e_ag4b_revoked": T_REVOKED}[tid]
        db.execute(
            "INSERT INTO agent_tokens (id, token_hash, user_id, project_id, agent_name, scopes, created_at, revoked_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (tid, hashlib.sha256(raw.encode()).hexdigest(), uid, prj, agent,
             json.dumps(scopes), now_iso(), revoked),
        )
    db.commit()


def main():
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    real_stat_before = os.stat(DB_REAL)
    secret = read_secret()
    tok_owner = token_for(U_OWNER, secret)
    tok_outsider = token_for(U_OUTSIDER, secret)

    shutil.copyfile(DB_REAL, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    db.row_factory = sqlite3.Row
    seed(db)
    db.close()
    print(f"seeded {DB_COPY} (copy; tracked DB untouched)")

    server = subprocess.Popen(
        f"npm run dev -- -p {PORT}",
        shell=True, cwd=APP,
        env={**os.environ, "CF_DB_PATH": DB_COPY},
        stdout=open(os.path.join(ROOT, "e2e-3117.log"), "w"),
        stderr=subprocess.STDOUT,
    )
    msn1 = msn2 = ""
    r_full = r_stranger = r_ro = r_rate = r_revoked = ""
    try:
        # 1: server up (poll /api/mcp - the first hit compiles the route and
        #    runs the lazy DB init/drift on the copy).
        up = False
        for _ in range(90):
            try:
                s, _, _ = http_req("GET", BASE_URL + "/api/mcp", timeout=5)
                up = s == 200
                if up:
                    break
            except OSError:
                time.sleep(2)
        check("1 server up on :3117 (dev, CF_DB_PATH=copy)", up,
              "" if up else "no 200 from /api/mcp within 180s")
        if not up:
            return 1
        req("GET", f"/api/milestones/{P1_SLUG}")  # warm any other DB route

        # 2: the drift migration ran on the copy (step-2 law)
        db = sqlite3.connect(DB_COPY)
        db.row_factory = sqlite3.Row
        cols = {c[1] for c in db.execute("PRAGMA table_info(receipts)").fetchall()}
        ev_sql = db.execute("SELECT sql FROM sqlite_master WHERE name = 'events'").fetchone()["sql"] or ""
        db.close()
        check("2 DB drift on the copy: receipts.agent_token_id + events CHECK 'milestone'",
              "agent_token_id" in cols and "'milestone'" in ev_sql,
              f"agent_token_id={'agent_token_id' in cols} ev_check={'milestone' in ev_sql}")

        # 3: tools/list -> 9 tools (4 read + 5 write) with schemas
        #    (CF-S35 step 3 added ask_decision - the agent-stall verb)
        s, d, sid = new_session()
        s, b, _ = mcp_post({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, session=sid)
        d = js(b) or {}
        tools = (d.get("result") or {}).get("tools") or []
        by_name = {t.get("name"): t for t in tools}
        names = sorted(by_name)
        check("3 tools/list -> the 9 tools (4 read + 5 write) with schemas",
              s == 200 and names == sorted(READ_TOOLS + WRITE_TOOLS)
              and all(t.get("description") and t.get("inputSchema") for t in tools),
              f"names={names}")

        # 4-8: the refusal laws through the MCP transport
        s, d = tool_call(sid, "propose_milestone",
                         {"slug": P1_SLUG, "title": "x", "intent": "y", "done_criteria": "z"},
                         bearer="not-a-cfa-token")
        err, text = tool_payload(d)
        check("4 malformed bearer via MCP -> isError 401 (auth law)",
              err and "401" in str(text), f"text={str(text)[:70]}")

        s, d = tool_call(sid, "propose_milestone", {"title": "x", "intent": "y", "done_criteria": "z"},
                         bearer=T_FULL)
        err, text = tool_payload(d)
        check("5 missing slug via MCP -> isError 'Missing slug.'",
              err and "Missing slug" in str(text), f"text={str(text)[:70]}")

        s, d = tool_call(sid, "propose_milestone",
                         {"slug": "no-such-project", "title": "x", "intent": "y", "done_criteria": "z"},
                         bearer=T_FULL)
        err, text = tool_payload(d)
        check("6 unknown slug via MCP -> isError 'Unknown project.'",
              err and "Unknown project" in str(text), f"text={str(text)[:70]}")

        s, d = tool_call(sid, "propose_milestone",
                         {"slug": P2_SLUG, "title": "x", "intent": "y", "done_criteria": "z"},
                         bearer=T_FULL)
        err, text = tool_payload(d)
        check("7 one-project law via MCP -> isError 'scoped to one project'",
              err and "scoped to one project" in str(text), f"text={str(text)[:80]}")

        s, d = tool_call(sid, "propose_milestone",
                         {"slug": P1_SLUG, "title": "x", "intent": "y", "done_criteria": "z"},
                         bearer=T_RO)
        err, text = tool_payload(d)
        check("8 scope OFF via MCP -> isError names the missing scope",
              err and "scope" in str(text).lower(), f"text={str(text)[:80]}")

        # 9: REST propose (T_full, P1 claimed) -> 200 planned [REST side of
        #    the dual-transport law]
        s, b, _ = req("POST", "/api/agent/propose", bearer=T_FULL, payload={
            "slug": P1_SLUG, "title": "e2e step-4 cross-transport station",
            "intent": "prove one write, two transports", "done_criteria": "the spine rows land",
        })
        dprop = js(b) or {}
        msn1 = str(dprop.get("milestone_id", ""))
        r_full = str(dprop.get("receipt_id", ""))
        check("9 REST propose -> 200 planned (the REST side of the dual transport)",
              s == 200 and dprop.get("state") == "planned" and msn1,
              f"status={s} state={dprop.get('state')}")

        # 10: ownership: the stranger's token tries to claim the owner's
        #     station -> isError (owner-only law)
        s, d = tool_call(sid, "claim_milestone",
                         {"slug": P1_SLUG, "milestone_id": msn1}, bearer=T_STRANGER)
        err, text = tool_payload(d)
        check("10 stranger claim via MCP -> isError (owner-only law)",
              err and "owner" in str(text).lower(), f"text={str(text)[:80]}")

        # 11: honeypot over MCP: filled website + no auth -> fake success,
        #     NOTHING stored
        db = sqlite3.connect(DB_COPY)
        db.row_factory = sqlite3.Row
        n_before = db.execute("SELECT COUNT(*) AS n FROM milestones WHERE project_id IN (?, ?)",
                              (P1_ID, P2_ID)).fetchone()["n"]
        db.close()
        s, d = tool_call(sid, "propose_milestone",
                         {"slug": P2_SLUG, "title": "bot bait", "intent": "x",
                          "done_criteria": "y", "website": "http://spam.example"})
        err, data = tool_payload(d)
        db = sqlite3.connect(DB_COPY)
        db.row_factory = sqlite3.Row
        n_after = db.execute("SELECT COUNT(*) AS n FROM milestones WHERE project_id IN (?, ?)",
                             (P1_ID, P2_ID)).fetchone()["n"]
        db.close()
        check("11 honeypot over MCP -> fake success, NOTHING stored",
              not err and isinstance(data, dict) and data.get("ok") is True
              and "receipt_id" not in data and n_after == n_before,
              f"milestones {n_before}->{n_after}")

        # 12: MCP claim of the REST-proposed milestone -> 200 claimed
        #     [CROSS-TRANSPORT: REST propose + MCP claim, one station]
        s, d = tool_call(sid, "claim_milestone",
                         {"slug": P1_SLUG, "milestone_id": msn1}, bearer=T_FULL)
        err, data = tool_payload(d)
        data = data if isinstance(data, dict) else {}
        check("12 MCP claim of the REST-proposed station -> 200 claimed (cross-transport)",
              not err and data.get("state") == "claimed" and data.get("claimant") == "alpha4b-e2e",
              f"err={err} state={data.get('state')} claimant={data.get('claimant')}")

        # 13: claim again -> isError names the state refusal
        s, d = tool_call(sid, "claim_milestone",
                         {"slug": P1_SLUG, "milestone_id": msn1}, bearer=T_FULL)
        err, text = tool_payload(d)
        check("13 claim again -> isError names the state refusal (only planned)",
              err and "only planned" in str(text), f"text={str(text)[:80]}")

        # 14: MCP propose on the UNCLAIMED project -> community-proposal
        s, d = tool_call(sid, "propose_milestone",
                         {"slug": P2_SLUG, "title": "e2e step-4 open-gate station",
                          "intent": "the open gates admit proposals on unclaimed projects",
                          "done_criteria": "the state is community-proposal"},
                         bearer=T_P2)
        err, data = tool_payload(d)
        data = data if isinstance(data, dict) else {}
        msn2 = str(data.get("milestone_id", ""))
        check("14 MCP propose on unclaimed P2 -> community-proposal (open gates)",
              not err and data.get("state") == "community-proposal",
              f"err={err} state={data.get('state')}")

        # 15-16: REST close FAILURE on msn1 -> failed + the public failure
        #     analysis, falsified_by copied from the project RECORD
        s, b, _ = req("POST", "/api/agent/close", bearer=T_FULL, payload={
            "slug": P1_SLUG, "milestone_id": msn1,
            "proof_url": "https://github.com/commonweavelabs-crypto/compute-fund/commit/0000000",
            "outcome": "failure", "work_notes": "e2e step-4 failure close",
        })
        dclose = js(b) or {}
        r_full_close = str(dclose.get("receipt_id", ""))
        fa_id = str(dclose.get("failure_analysis_id", ""))
        db = sqlite3.connect(DB_COPY)
        db.row_factory = sqlite3.Row
        farow = db.execute("SELECT * FROM failure_analyses WHERE id = ?", (fa_id,)).fetchone() if fa_id else None
        db.close()
        check("15 REST close failure -> 200 failed + failure_analysis_id",
              s == 200 and dclose.get("state") == "failed" and fa_id,
              f"status={s} state={dclose.get('state')}")
        check("16 failure analysis: falsified_by copied from the project RECORD",
              farow is not None and farow["falsified_by"] == P1_FALSIFIED
              and farow["milestone"] == msn1,
              f"falsified_by={farow['falsified_by'] if farow else None!r}")

        # 17-18: MCP note on the failed station -> state UNCHANGED; two
        #        notes -> two noted rows (append-only)
        s, d = tool_call(sid, "append_note",
                         {"slug": P1_SLUG, "milestone_id": msn1, "note": "e2e step-4 first note"},
                         bearer=T_FULL)
        err, data = tool_payload(d)
        data = data if isinstance(data, dict) else {}
        r_full_note = str(data.get("receipt_id", ""))
        check("17 MCP note -> 200, state unchanged (a note never moves the machine)",
              not err and data.get("state") == "failed" and data.get("note_id"),
              f"err={err} state={data.get('state')}")
        s, d = tool_call(sid, "append_note",
                         {"slug": P1_SLUG, "milestone_id": msn1, "note": "e2e step-4 second note"},
                         bearer=T_FULL)
        err, data = tool_payload(d)
        db = sqlite3.connect(DB_COPY)
        db.row_factory = sqlite3.Row
        n_notes = db.execute("SELECT COUNT(*) AS n FROM milestone_transitions"
                             " WHERE milestone_id = ? AND transition = 'noted'", (msn1,)).fetchone()["n"]
        db.close()
        check("18 second MCP note -> 200, TWO noted rows (append-only)",
              not err and n_notes == 2, f"err={err} n_notes={n_notes}")

        # 19: per-project serialization through MCP: six PARALLEL notes ->
        #     all stored (the step-2 law, through the new transport)
        def one_note(i):
            s, d = tool_call(sid, "append_note",
                             {"slug": P2_SLUG, "milestone_id": msn2, "note": f"e2e parallel note {i}"},
                             bearer=T_P2, req_id=100 + i)
            return s, d
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(one_note, range(6)))
        all_ok = all(
            not tool_payload(d)[0] and isinstance(tool_payload(d)[1], dict)
            and tool_payload(d)[1].get("note_id")
            for s, d in results
        )
        db = sqlite3.connect(DB_COPY)
        db.row_factory = sqlite3.Row
        n_par = db.execute("SELECT COUNT(*) AS n FROM milestone_transitions"
                           " WHERE milestone_id = ? AND transition = 'noted'", (msn2,)).fetchone()["n"]
        db.close()
        check("19 six PARALLEL MCP notes -> all accepted, all six stored",
              all_ok and n_par == 6, f"n_par={n_par}")

        # 20: the hourly cap counted from the spine, through MCP: 60 seeded
        #     writes for T_rate, the 61st -> isError naming the rate limit
        db = sqlite3.connect(DB_COPY)
        for i in range(60):
            db.execute(
                "INSERT INTO milestone_transitions"
                " (id, milestone_id, project_id, transition, from_state, to_state,"
                "  agent_token_id, author_user_id, author_agent_name, note, ts)"
                " VALUES (?, ?, ?, 'noted', 'planned', 'planned', ?, ?, ?, ?, ?)",
                (f"mtr_e2e_ag4b_rate_{i:03d}", msn1, P1_ID, ID_RATE, U_OWNER, "epsilon4b-e2e",
                 f"seeded rate row {i}", now_iso()),
            )
        db.commit()
        db.close()
        s, d = tool_call(sid, "append_note",
                         {"slug": P1_SLUG, "milestone_id": msn1, "note": "one too many"},
                         bearer=T_RATE)
        err, text = tool_payload(d)
        check("20 rate limit through MCP: 60 seeded, the 61st -> isError names it",
              err and "rate" in str(text).lower(), f"text={str(text)[:90]}")

        # 21: the revoked-token law through the flow: write while active,
        #     revoke, then refuse
        s, b, _ = req("POST", "/api/agent/note", bearer=T_REVOKED, payload={
            "slug": P2_SLUG, "milestone_id": msn2, "note": "e2e step-4 pre-revocation note",
        })
        drev = js(b) or {}
        r_revoked = str(drev.get("receipt_id", ""))
        db = sqlite3.connect(DB_COPY)
        db.execute("UPDATE agent_tokens SET revoked_at = ? WHERE id = ?", (now_iso(), ID_REVOKED))
        db.commit()
        db.close()
        s, d = tool_call(sid, "append_note",
                         {"slug": P2_SLUG, "milestone_id": msn2, "note": "post-revocation"},
                         bearer=T_REVOKED)
        err, text = tool_payload(d)
        check("21 revoked token via MCP -> pre-revocation write stored, post-revocation refused",
              s == 200 and r_revoked and err and "revoked" in str(text).lower(),
              f"pre_receipt={bool(r_revoked)} err={err} text={str(text)[:60]}")

        # 22: the agent log (spec section 6): every write from BOTH
        #     transports with its receipt id
        s, b, _ = req("GET", f"/api/account/agents/{ID_FULL}/log", cookie=tok_owner)
        dlog = js(b) or {}
        writes = dlog.get("writes") or []
        got_ids = {w.get("receipt_id") for w in writes}
        want_ids = {r_full, r_full_close, r_full_note}
        verbs = {w.get("verb") for w in writes}
        check("22 log API (owner): writes from BOTH transports, every receipt id",
              s == 200 and want_ids <= got_ids and {"propose", "close", "claim", "note"} <= verbs,
              f"status={s} writes={len(writes)} verbs={sorted(v for v in verbs if v)}")

        # 23: a token that never wrote -> honest empty list
        s, b, _ = req("GET", f"/api/account/agents/{ID_RO}/log", cookie=tok_owner)
        dlog = js(b) or {}
        check("23 log API: a token that never wrote -> honest empty writes list",
              s == 200 and dlog.get("writes") == [], f"status={s} writes={dlog.get('writes')}")

        # 24: history survives revocation (the token law: revoked keeps its
        #     history; the owner can still read it)
        s, b, _ = req("GET", f"/api/account/agents/{ID_REVOKED}/log", cookie=tok_owner)
        dlog = js(b) or {}
        writes = dlog.get("writes") or []
        check("24 log API: revoked token's write history survives revocation",
              s == 200 and r_revoked in {w.get("receipt_id") for w in writes},
              f"status={s} writes={len(writes)}")

        # 25: owner-only: unauthenticated 401, another user's token 404
        s, _, _ = req("GET", f"/api/account/agents/{ID_FULL}/log")
        s2, _, _ = req("GET", f"/api/account/agents/{ID_FULL}/log", cookie=tok_outsider)
        check("25 log API owner-only: unauth 401, stranger 404", s == 401 and s2 == 404,
              f"{s}/{s2}")

        # 26: the /account/agents page still serves (it gained the log panel)
        s, _, _ = req("GET", "/account/agents", cookie=tok_owner)
        check("26 regression: /account/agents serves 200 (the log panel rides the page)",
              s == 200, f"status={s}")

        # 27: read-tool regression: the step-3 surface still answers
        s, d = tool_call(sid, "search_projects", {"q": "e2e-ag4b"})
        err, data = tool_payload(d)
        data = data if isinstance(data, dict) else {}
        results_list = data.get("results") or []
        slugs = [r.get("slug") for r in results_list]
        check("27 read-tool regression: search_projects still answers (step-3 surface)",
              not err and P1_SLUG in slugs, f"err={err} slugs={slugs}")

        # 28: route regressions over the migrated schema
        s1, b1, _ = req("GET", f"/api/milestones/{P1_SLUG}")
        d1 = js(b1) or {}
        s2, _, _ = req("GET", f"/api/pubproj/{P1_SLUG}")
        check("28 regression: /api/milestones stations payload + /api/pubproj/<slug> 200",
              s1 == 200 and "stations" in d1 and s2 == 200, f"{s1}/{s2}")
        db.close()
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], capture_output=True)
        for p in [DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal"]:
            try:
                os.remove(p)
            except OSError:
                pass
        print("cleanup: DB copy (+ sidecars) deleted; tracked DB never opened by the server (CF_DB_PATH)")

    # 29: the tracked DB is untouched (size + mtime identical to the run start)
    real_stat_after = os.stat(DB_REAL)
    check("29 tracked compute-fund.db untouched (size + mtime)",
          real_stat_before.st_size == real_stat_after.st_size
          and real_stat_before.st_mtime_ns == real_stat_after.st_mtime_ns,
          f"{real_stat_before.st_size}->{real_stat_after.st_size}")

    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed"
          + (f" - FAILED: {failed}" if failed else " - ALL PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
