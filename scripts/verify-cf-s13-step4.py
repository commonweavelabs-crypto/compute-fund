"""CF-S13 step 4 (MCP write tools behind scopes + agent log) VERIFICATION
script (Quinn, 2026-12-23, sandbox quinn/run-2026-12-21).

The checklist gate for the step-4 build commit: hit /api/mcp on the DEV
server (port 3117), assert the registry now serves EIGHT tools (the four
read tools + the four write tools behind scopes - MCP spec of record
docs/SPECS/MCP-SPEC-COMPUTE-FUND.md sections 3/5, section 8 build order
step 4), then exercise the WRITE tools end to end over MCP with a bearer
token: honeypot, auth, scope, ownership, the state machine (propose ->
claim -> close -> note), the append-only spine rows, and the owner-only
agent log (spec section 6) with its receipt ids.

The FULL behavioral gate is scripts/e2e-cf-s13-step4-writes.py; this
script is the compact verification the build commit ships with.

Runs against a THROWAWAY copy of compute-fund.db (server pointed at it via
CF_DB_PATH) - the tracked DB is never touched, and the copy (+ any
-shm/-wal sidecars) is deleted at the end. Idempotent seed: previous e2e
rows (fixed ids) are deleted before inserting.

Usage: python scripts/verify-cf-s13-step4.py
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
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
DB_REAL = os.path.join(APP, "compute-fund.db")
DB_COPY = os.path.join(APP, "cf-verify-cfs13s4.db")
ENV_LOCAL = os.path.join(APP, ".env" + ".local")
PORT = 3117
BASE_URL = f"http://127.0.0.1:{PORT}"

READ_TOOLS = ["get_project", "list_milestones", "search_open_data", "search_projects"]
WRITE_TOOLS = ["append_note", "ask_decision", "claim_milestone", "close_milestone", "propose_milestone"]  # CF-S35 step 3: ask_decision (the agent-stall verb)

U_OWNER = "u_e2e_ag4_owner"
U_OUTSIDER = "u_e2e_ag4_outsider"
P1_ID = "prj_e2e_ag4_claimed"
P1_SLUG = "e2e-ag4-claimed"
P2_ID = "prj_e2e_ag4_open"
P2_SLUG = "e2e-ag4-open"
P1_FALSIFIED = "the e2e record: a close row without proof rides along"
AGENT_FULL = "alpha4-e2e"       # owner, P1, all scopes
AGENT_STRANGER = "beta4-e2e"    # outsider user, P1, all scopes
AGENT_OPEN = "gamma4-e2e"       # owner, P2, all scopes
AGENT_RO = "delta4-e2e"         # owner, P1, NO write scopes
ALL_SCOPES = ["propose", "claim", "close", "note"]

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))


def read_secret():
    """CF_AUTH_SECRET from app/.env.local if present, else the dev default.
    Never printed (store-at-mint spirit applies to the session key too)."""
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


def hdr(headers, name):
    nl = name.lower()
    for k, v in headers.items():
        if k.lower() == nl:
            return v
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


def req(method, path, cookie=None, payload=None, timeout=90):
    url = BASE_URL + path
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if cookie:
        headers["Cookie"] = f"cf_session={cookie}"
    return http_req(method, url, headers=headers, raw_body=json.dumps(payload) if payload is not None else None)


def mcp_post(message=None, session=None, bearer=None, raw_body=None):
    headers = {"Content-Type": "application/json"}
    if session:
        headers["Mcp-Session-Id"] = session
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    if raw_body is not None:
        return http_req("POST", BASE_URL + "/api/mcp", headers=headers, raw_body=raw_body)
    return http_req("POST", BASE_URL + "/api/mcp", headers=headers,
                    raw_body=json.dumps(message) if message is not None else "")


def new_session():
    s, b, h = mcp_post({
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {
            "protocolVersion": "2025-11-25", "capabilities": {},
            "clientInfo": {"name": "verify-cf-s13-step4", "version": "0.0.0"},
        },
    })
    return s, js(b) or {}, hdr(h, "mcp-session-id")


def tool_call(session, name, arguments, bearer=None, req_id=2):
    s, b, _ = mcp_post(
        {"jsonrpc": "2.0", "id": req_id, "method": "tools/call",
         "params": {"name": name, "arguments": arguments}},
        session=session, bearer=bearer,
    )
    return s, js(b) or {}


def tool_payload(d):
    """Unwrap a tools/call envelope: (isError, parsed_data_or_text)."""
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
    two projects + four directly-seeded tokens. schema.sql first - exactly
    what the server's lazy init does; CREATE TABLE IF NOT EXISTS is
    idempotent (the copy may predate the step-2 spine tables)."""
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
               (U_OWNER, "e2e-ag4-owner@test.local", "x", "E2E Step4 Owner", "user"))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, role) VALUES (?, ?, ?, ?, ?)",
               (U_OUTSIDER, "e2e-ag4-outsider@test.local", "x", "E2E Step4 Outsider", "user"))
    cols = {c[1] for c in db.execute("PRAGMA table_info(projects)").fetchall()}
    for pid, slug, claimed, name in (
        (P1_ID, P1_SLUG, 1, "E2E step-4 project (claimed)"),
        (P2_ID, P2_SLUG, 0, "E2E step-4 project (unclaimed)"),
    ):
        explicit = {
            "id": pid, "cfq_id": "CFQ-2026-99904" if claimed else "CFQ-2026-99905", "owner_id": U_OWNER,
            "slug": slug, "name": name,
            "one_liner": "e2e: MCP write tools behind scopes",
            "question": "Given the e2e corpus, do the step-4 write tools front the step-2 verbs?",
            "data_inputs": "e2e placeholder", "method": '["qwen3:8b"]',
            "deliverable": "four MCP write tools + the owner-only agent log",
            "done_criteria": "the verify checks pass verbatim",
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
    # Directly-seeded tokens (the API mint is owner-only by law - these
    # fixtures cannot come through it). Raw values deterministic; the DB
    # carries only the sha256 (store-at-mint law holds for seeds too).
    raws = {}
    fixtures = (
        ("agt_e2e_ag4_full", U_OWNER, P1_ID, AGENT_FULL, ALL_SCOPES, None),
        ("agt_e2e_ag4_stranger", U_OUTSIDER, P1_ID, AGENT_STRANGER, ALL_SCOPES, None),
        ("agt_e2e_ag4_open", U_OWNER, P2_ID, AGENT_OPEN, ALL_SCOPES, None),
        ("agt_e2e_ag4_ro", U_OWNER, P1_ID, AGENT_RO, [], None),
    )
    # MAIN adaptation (the step-2 port's adaptation class): the main step-1
    # token shape is cfa_ + 32 hex (agent-api bearer regex); the sandbox
    # seeds carried the full 64-hex digest, which 401'd on the regex.
    for tid, uid, prj, agent, scopes, revoked in fixtures:
        raw = "cfa_" + hashlib.sha256(tid.encode()).hexdigest()[:32]
        raws[tid] = raw
        db.execute(
            "INSERT INTO agent_tokens (id, token_hash, user_id, project_id, agent_name, scopes, created_at, revoked_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (tid, hashlib.sha256(raw.encode()).hexdigest(), uid, prj, agent,
             json.dumps(scopes), now_iso(), revoked),
        )
    db.commit()
    return raws


def main():
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    real_stat_before = os.stat(DB_REAL)  # final-check baseline
    secret = read_secret()
    tok_owner = token_for(U_OWNER, secret)
    tok_outsider = token_for(U_OUTSIDER, secret)

    shutil.copyfile(DB_REAL, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    db.row_factory = sqlite3.Row
    raws = seed(db)
    db.close()
    print(f"seeded {DB_COPY} (copy; tracked DB untouched)")

    server = subprocess.Popen(
        f"npm run dev -- -p {PORT}",
        shell=True, cwd=APP,
        env={**os.environ, "CF_DB_PATH": DB_COPY},
        stdout=open(os.path.join(ROOT, "verify-3117.log"), "w"),
        stderr=subprocess.STDOUT,
    )
    receipt_ids = {}  # verb -> receipt id, for the log-API check
    msn1 = msn2 = ""
    try:
        # 1: server up (dev compiles /api/mcp on first hit - poll it directly,
        #    which also warms the route + the lazy DB init).
        up = False
        for _ in range(90):
            try:
                s, _, _ = http_req("GET", BASE_URL + "/api/mcp", timeout=5)
                up = s == 200
                if up:
                    break
            except OSError:
                time.sleep(2)
        check(f"1 server up on :{PORT} (dev, CF_DB_PATH=copy)", up,
              "" if up else "no 200 from /api/mcp within 180s")
        if not up:
            return 1
        # Warm any other DB-touching route the drift migration needs (the
        # step-2 harness lesson: a prerendered page never calls getDb).
        req("GET", f"/api/milestones/{P1_SLUG}")

        # 2: GET metadata -> EIGHT tools (4 read + 4 write)
        s, b, _ = http_req("GET", BASE_URL + "/api/mcp")
        meta = js(b) or {}
        check("2 GET /api/mcp -> metadata carries 9 tools (4 read + 5 write)",
              s == 200 and meta.get("name") == "computefund-mcp"
              and set(meta.get("tools") or []) == set(READ_TOOLS) | set(WRITE_TOOLS),
              f"status={s} tools={meta.get('tools')}")

        # 3: initialize -> session assigned
        s, d, sid = new_session()
        check("3 initialize -> 200 + Mcp-Session-Id assigned",
              s == 200 and bool(sid), f"status={s}")
        if not sid:
            print("FATAL: no session id - the rest cannot run")
            return 1

        # 4: tools/list -> exactly the 9 tools (CF-S35 step 3 added
        #    ask_decision - the agent-stall verb); write schemas name required
        s, b, _ = mcp_post({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, session=sid)
        d = js(b) or {}
        tools = (d.get("result") or {}).get("tools") or []
        by_name = {t.get("name"): t for t in tools}
        names = sorted(by_name)
        req_ok = (
            (by_name.get("propose_milestone", {}).get("inputSchema", {}).get("required")
             == ["slug", "title", "intent", "done_criteria"])
            and (by_name.get("claim_milestone", {}).get("inputSchema", {}).get("required")
                 == ["slug", "milestone_id"])
            and (by_name.get("close_milestone", {}).get("inputSchema", {}).get("required")
                 == ["slug", "milestone_id", "proof_url", "outcome"])
            and (by_name.get("append_note", {}).get("inputSchema", {}).get("required")
                 == ["slug", "milestone_id", "note"])
            and (by_name.get("ask_decision", {}).get("inputSchema", {}).get("required")
                 == ["slug", "milestone_id", "question", "kind"])
        )
        check("4 tools/list -> the 9 tools, write schemas name the required fields",
              s == 200 and names == sorted(READ_TOOLS + WRITE_TOOLS) and req_ok,
              f"names={names}")

        # 5: write tool with NO bearer -> isError naming the token rule
        s, d = tool_call(sid, "propose_milestone", {"slug": P1_SLUG, "title": "x", "intent": "y", "done_criteria": "z"})
        err, text = tool_payload(d)
        check("5 propose_milestone WITHOUT bearer -> isError names the token rule",
              err and "Agent token required" in str(text), f"err={err} text={str(text)[:80]}")

        # 6: unknown cfa_ token -> isError (dead credential)
        s, d = tool_call(sid, "propose_milestone",
                         {"slug": P1_SLUG, "title": "x", "intent": "y", "done_criteria": "z"},
                         bearer="cfa_" + "0" * 32)
        err, text = tool_payload(d)
        check("6 unknown cfa_ token -> isError 'Unknown agent token.'",
              err and "Unknown agent token" in str(text), f"text={str(text)[:80]}")

        # 7: honeypot over MCP: filled website + no auth -> fake success,
        #    NOTHING stored (the step-2 law, through the MCP transport)
        db2 = sqlite3.connect(DB_COPY)
        db2.row_factory = sqlite3.Row
        n_before = db2.execute("SELECT COUNT(*) AS n FROM milestones WHERE project_id IN (?, ?)",
                               (P1_ID, P2_ID)).fetchone()["n"]
        db2.close()
        s, d = tool_call(sid, "propose_milestone",
                         {"slug": P2_SLUG, "title": "bot bait", "intent": "x",
                          "done_criteria": "y", "website": "http://spam.example"})
        err, data = tool_payload(d)
        db2 = sqlite3.connect(DB_COPY)
        db2.row_factory = sqlite3.Row
        n_after = db2.execute("SELECT COUNT(*) AS n FROM milestones WHERE project_id IN (?, ?)",
                              (P1_ID, P2_ID)).fetchone()["n"]
        db2.close()
        check("7 honeypot over MCP -> fake success, NOTHING stored",
              not err and isinstance(data, dict) and data.get("ok") is True
              and "receipt_id" not in data and n_after == n_before,
              f"milestones {n_before}->{n_after}")

        # 8: propose over MCP (owner token, P1 claimed) -> planned + the
        #    full append-only spine in the DB
        s, d = tool_call(sid, "propose_milestone",
                         {"slug": P1_SLUG, "title": "e2e step-4 first station",
                          "intent": "prove the MCP write tool fronts the step-2 verb",
                          "done_criteria": "the spine rows land verbatim"},
                         bearer=raws["agt_e2e_ag4_full"])
        err, data = tool_payload(d)
        data = data if isinstance(data, dict) else {}
        msn1 = str(data.get("milestone_id", ""))
        receipt_ids["propose"] = str(data.get("receipt_id", ""))
        db2 = sqlite3.connect(DB_COPY)
        db2.row_factory = sqlite3.Row
        mrow = db2.execute("SELECT * FROM milestones WHERE id = ?", (msn1,)).fetchone()
        trow = db2.execute("SELECT * FROM milestone_transitions WHERE milestone_id = ? AND transition = 'proposed'",
                           (msn1,)).fetchone()
        rrow = db2.execute("SELECT * FROM receipts WHERE id = ?", (receipt_ids["propose"],)).fetchone()
        erow = db2.execute("SELECT * FROM events WHERE ref_id = ? AND kind = 'milestone'", (msn1,)).fetchone()
        tokrow = db2.execute("SELECT last_used_at FROM agent_tokens WHERE id = 'agt_e2e_ag4_full'").fetchone()
        db2.close()
        check("8 propose over MCP -> planned + spine rows (milestone/transition/receipt/event) + last_used",
              not err and data.get("state") == "planned" and msn1
              and mrow is not None and mrow["mark"] == "proposal" and mrow["author_agent_name"] == AGENT_FULL
              and trow is not None and trow["from_state"] is None and trow["to_state"] == "planned"
              and rrow is not None and rrow["kind"] == "milestone"
              and rrow["agent_token_id"] == "agt_e2e_ag4_full"
              and rrow["output_hash"] == f"milestone:propose:{msn1}"
              and erow is not None and tokrow is not None and tokrow["last_used_at"],
              f"err={err} state={data.get('state')}")

        # 9: propose over MCP on the UNCLAIMED project -> community-proposal
        s, d = tool_call(sid, "propose_milestone",
                         {"slug": P2_SLUG, "title": "e2e step-4 open-gate station",
                          "intent": "the open gates admit proposals on unclaimed projects",
                          "done_criteria": "the state is community-proposal"},
                         bearer=raws["agt_e2e_ag4_open"])
        err, data = tool_payload(d)
        data = data if isinstance(data, dict) else {}
        msn2 = str(data.get("milestone_id", ""))
        check("9 propose over MCP on unclaimed P2 -> community-proposal (open gates)",
              not err and data.get("state") == "community-proposal",
              f"err={err} state={data.get('state')}")

        # 10: claim over MCP: planned -> claimed, claimant = agent name
        s, d = tool_call(sid, "claim_milestone",
                         {"slug": P1_SLUG, "milestone_id": msn1},
                         bearer=raws["agt_e2e_ag4_full"])
        err, data = tool_payload(d)
        data = data if isinstance(data, dict) else {}
        receipt_ids["claim"] = str(data.get("receipt_id", ""))
        db2 = sqlite3.connect(DB_COPY)
        db2.row_factory = sqlite3.Row
        trow = db2.execute("SELECT * FROM milestone_transitions WHERE milestone_id = ? AND transition = 'claimed'",
                           (msn1,)).fetchone()
        db2.close()
        check("10 claim over MCP -> claimed + claimant badge + transition row",
              not err and data.get("state") == "claimed" and data.get("claimant") == AGENT_FULL
              and trow is not None and trow["from_state"] == "planned" and trow["to_state"] == "claimed",
              f"err={err} claimant={data.get('claimant')}")

        # 11: claim again -> 409 text through isError (state machine refusal)
        s, d = tool_call(sid, "claim_milestone",
                         {"slug": P1_SLUG, "milestone_id": msn1},
                         bearer=raws["agt_e2e_ag4_full"])
        err, text = tool_payload(d)
        check("11 claim again -> isError names the state refusal (only planned)",
              err and "only planned" in str(text), f"text={str(text)[:90]}")

        # 12: close WITHOUT proof -> 422 text naming the ledger's rule
        s, d = tool_call(sid, "close_milestone",
                         {"slug": P1_SLUG, "milestone_id": msn1, "outcome": "delivered"},
                         bearer=raws["agt_e2e_ag4_full"])
        err, text = tool_payload(d)
        check("12 close without proof_url -> isError NAMES the proof rule",
              err and "proof required" in str(text), f"text={str(text)[:90]}")

        # 13: close delivered WITH proof -> delivered + proof stored
        s, d = tool_call(sid, "close_milestone",
                         {"slug": P1_SLUG, "milestone_id": msn1,
                          "proof_url": "https://github.com/commonweavelabs-crypto/compute-fund/commit/0000000",
                          "outcome": "delivered", "work_notes": "e2e step-4 close"},
                         bearer=raws["agt_e2e_ag4_full"])
        err, data = tool_payload(d)
        data = data if isinstance(data, dict) else {}
        receipt_ids["close"] = str(data.get("receipt_id", ""))
        db2 = sqlite3.connect(DB_COPY)
        db2.row_factory = sqlite3.Row
        trow = db2.execute("SELECT * FROM milestone_transitions WHERE milestone_id = ? AND transition = 'closed'",
                           (msn1,)).fetchone()
        db2.close()
        check("13 close delivered with proof -> delivered + proof row",
              not err and data.get("state") == "delivered"
              and trow is not None and trow["proof_url"] and trow["outcome"] == "delivered",
              f"err={err} state={data.get('state')}")

        # 14: note over MCP -> state UNCHANGED (a note never moves the machine)
        s, d = tool_call(sid, "append_note",
                         {"slug": P1_SLUG, "milestone_id": msn1, "note": "e2e step-4 post-hoc note"},
                         bearer=raws["agt_e2e_ag4_full"])
        err, data = tool_payload(d)
        data = data if isinstance(data, dict) else {}
        receipt_ids["note"] = str(data.get("receipt_id", ""))
        check("14 note over MCP -> state unchanged (delivered) + noted row",
              not err and data.get("state") == "delivered" and data.get("note_id"),
              f"err={err} state={data.get('state')}")

        # 15: scope OFF: the read-only token tries claim -> isError names scope
        s, d = tool_call(sid, "claim_milestone",
                         {"slug": P1_SLUG, "milestone_id": msn2},
                         bearer=raws["agt_e2e_ag4_ro"])
        err, text = tool_payload(d)
        check("15 scope OFF token -> isError names the missing scope",
              err and "scope" in str(text).lower(), f"text={str(text)[:90]}")

        # 16: ownership: the stranger's token proposes on the CLAIMED P1 ->
        #     isError (endorsement queue, not a free-for-all)
        s, d = tool_call(sid, "propose_milestone",
                         {"slug": P1_SLUG, "title": "stranger station", "intent": "x", "done_criteria": "y"},
                         bearer=raws["agt_e2e_ag4_stranger"])
        err, text = tool_payload(d)
        check("16 stranger on claimed project -> isError (owner-only law)",
              err and "owner" in str(text).lower(), f"text={str(text)[:90]}")

        # 17: the agent log (spec section 6): owner-only, every write with
        #     its receipt id; unauthenticated 401; another user's token 404.
        s, b, _ = req("GET", "/api/account/agents/agt_e2e_ag4_full/log", cookie=tok_owner)
        dlog = js(b) or {}
        writes = dlog.get("writes") or []
        got_ids = {w.get("receipt_id") for w in writes}
        want_ids = {v for v in receipt_ids.values() if v}
        check("17a log API (owner) -> 200 + every write carries its receipt id",
              s == 200 and want_ids <= got_ids and len(writes) >= 4
              and all(w.get("verb") and w.get("milestone_title") for w in writes),
              f"status={s} writes={len(writes)} want={sorted(want_ids)}")
        s, _, _ = req("GET", "/api/account/agents/agt_e2e_ag4_full/log")
        check("17b log API unauthenticated -> 401", s == 401, f"status={s}")
        s, _, _ = req("GET", "/api/account/agents/agt_e2e_ag4_full/log", cookie=tok_outsider)
        check("17c log API another user's token -> 404 (never a confirmation)", s == 404, f"status={s}")

        # 18: read tools still answer (the step-3 surface is untouched)
        s, d = tool_call(sid, "list_milestones", {"slug": P1_SLUG})
        err, data = tool_payload(d)
        data = data if isinstance(data, dict) else {}
        spine = [st for st in (data.get("stations") or []) if str(st.get("id")) == msn1]
        check("18 list_milestones regression -> the MCP-written station renders",
              not err and spine and spine[0].get("state") == "delivered",
              f"err={err} stations={len(data.get('stations') or [])}")
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], capture_output=True)
        for p in [DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal"]:
            try:
                os.remove(p)
            except OSError:
                pass
        print("cleanup: DB copy (+ sidecars) deleted; tracked DB never opened by the server (CF_DB_PATH)")

    # 19: the tracked DB is untouched (size + mtime identical to the run start)
    real_stat_after = os.stat(DB_REAL)
    check("19 tracked compute-fund.db untouched (size + mtime)",
          real_stat_before.st_size == real_stat_after.st_size
          and real_stat_before.st_mtime_ns == real_stat_after.st_mtime_ns,
          f"{real_stat_before.st_size}->{real_stat_after.st_size}")

    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed"
          + (f" - FAILED: {failed}" if failed else " - ALL PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
