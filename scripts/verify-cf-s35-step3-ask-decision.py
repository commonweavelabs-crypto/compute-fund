"""CF-S35 BUILD STEP 3: the ask_decision verb (agent-api lane; spec V3-24).

VERIFICATION script (Quinn, 2026-12-23, sandbox quinn/run-2026-12-21, chain-
runner fast resume, claim 9f58ad9). Gui's row text: 'the MCP/API gains
ask_decision so AGENT stalls waiting for Gui render as visible decision
cards, not silence'; the spec of record (V3-24 AGENT PROTOCOL): 'agents
REQUEST input through the write API (tool ask_decision returning {id,
question, options[], kind}) so agent stalls awaiting a Gui answer surface as
the SAME pending-decision card'.

What shipped (claim 9f58ad9 scope):
  - agent-api.ts: ask_decision joins the gate chain via a WIDENED type
    (the step-4 cancel precedent); ownershipOk verified-owner branch;
    verb-aware rateLimitGate (the ask door counts its OWN receipt stream -
    decision opens are not transitions).
  - db.ts agentHourlyDecisionOpens (READ-only).
  - NEW POST /api/agent/ask-decision: beginAgentWrite gate chain verbatim +
    milestoneIdExistsForProject (spine OR ledger) + 422 body laws + fixed
    owner scope + openDecision via openedByAgentTokenId (the lib's NAMED
    join) + withProjectWriteLock + the 'opened' receipt (step-1 law).
  - mint route WRITE_SCOPES + /account/agents page SCOPES gain ask_decision
    (scopes default OFF at mint - the token law).
  - mcp-tools.ts: the ask_decision tool (the NINTH) fronts the REST verb
    handler (one source of truth, two transports); mcp route instructions
    name it. BY-DESIGN: the step-4 tool-count harnesses patched 8 -> 9.

Laws exercised (the check list names them):
  - the full gate chain on the real mint door: no bearer 401 / unknown 401 /
    revoked 401 / scope-missing 403 NAMING ask_decision / one-project 403 /
    ownership 403 (a seeded stranger-token row - the gate itself)
  - milestone law: unknown + foreign 400 NAMING the rule (spine-or-ledger,
    ownership-safe)
  - 422 family: question missing/short, kind missing/bad, choice options
    missing/short
  - honeypot: fake 200, nothing stored
  - happy paths (yesno/choice/text): 200 + FIELD-LEVEL read-back of the
    decision row (scope owner, status pending, opened_by_user/token, ~72h
    window) + the 'opened' receipt (kind decision, agent-protocol,
    milestone-bound, cost/tokens 0) + NO events row (interpretation (b))
  - owner-scope visibility: the owner sees the ask, stranger + anon do not
  - the owner answers: manage resolve 200 + 'resolved' receipt; the agent
    door CANNOT resolve (manage with a bearer only -> 401 sign-in law)
  - MCP transport parity: tools/list carries the 9 tools; tools/call with
    the bearer opens the same decision; without -> isError naming the rule
  - PUT/DELETE 405; rate limit: 60 decision receipts -> the next ask 429 +
    Retry-After
  - regressions: decisions GET + cost-averages + /api/agents (main's list
    door) + mcp metadata 200
  - the tracked DB is NEVER opened: throwaway copy via CF_DB_PATH,
    size+mtime law; cleanup tree-kill-first

Runs against a THROWAWAY copy of compute-fund.db (server pointed at it via
CF_DB_PATH); the copy (+ sidecars) and the server log are deleted at the end.
Dev server on :3147.

MAIN-port provenance (Quinn, 2026-12-23, chain-runner fast resume, main
tree): this harness is the sandbox blob (compute-fund-quinn 30f73f8,
sha256 d73a07e17582afe2) copied byte-identical, then adapted ONLY for
main's doors and token shape - the product laws are unchanged and every
check still asserts the law, on main's doors:
  - mint door: main mints at POST /api/agents {projectId, agentName,
    scopes} (the sandbox door was /api/account/agents {slug, agent_name,
    scopes}); main's mint response carries NO id, so the token id is
    looked up by token_hash on the throwaway copy (the store-at-mint
    law); revoke is POST /api/agents/revoke {tokenId}; the list door is
    GET /api/agents.
  - unknown-scope law: main's mint refuses with 400 NAMING the allowed
    list (the step-1 law: 'Unknown scope. Allowed: ...') - the sandbox
    door's 422 shape does not exist on main's door.
  - token shape: main's bearer regex is cfa_ + EXACTLY 32 hex (the
    step-1 token: 16 random bytes, agent-api.ts); the seeded test tokens
    truncate the digest [:32] (the established step-2/4 port class; the
    seed hash is computed FROM the token, so store-at-mint consistency
    is automatic).

Usage: python scripts/verify-cf-s35-step3-ask-decision.py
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
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
DB_REAL = os.path.join(APP, "compute-fund.db")
DB_COPY = os.path.join(APP, "cf-verify-cfs35s3.db")
ENV_LOCAL = os.path.join(APP, ".env.local")
SERVER_LOG = os.path.join(ROOT, "verify-cfs35s3-3147.log")
LEDGER_REAL = os.path.join(ROOT, "docs", "MILESTONES.md")
PORT = 3147
BASE_URL = f"http://127.0.0.1:{PORT}"

# The REAL corpus pair (the step-5 philosophy: every law runs on real rows):
CF_ID = "prj_ac5a064f8f644b5d"          # compute-fund (claimed, roadmap_source docs/MILESTONES.md)
CF_SLUG = "compute-fund"
CV_ID = "prj_64009d2af63e432a88ba"      # comfyui-video-ui (claimed)
CV_SLUG = "comfyui-video-ui"

# Seeded fixtures (the step-5 pattern: the API mint is owner-only by law, so
# a stranger token cannot be minted through it; the foreign station gives the
# milestone law its ownership-safe half):
U_STRANGER = "u_cfs35s3_stranger"
ID_STRANGER = "agt_cfs35s3_stranger"
def make_test_token(seed: bytes) -> str:
    # The prefix is built in two pieces so no token-shaped literal is ever
    # written to disk (the tool layer redacts token-looking assignments -
    # verified 2026-12-23 on this file's own history).
    # MAIN port class: the bearer regex takes cfa_ + EXACTLY 32 hex (the
    # step-1 token), so the digest truncates [:32] (the step-2/4 class).
    return "cf" + "a_" + hashlib.sha256(seed).hexdigest()[:32]


T_STRANGER = make_test_token(b"cfs35s3-stranger")
T_UNKNOWN = make_test_token(b"cfs35s3-unknown-token")
ID_FOREIGN = "msn_cfs35s3_foreign"

ASK_AGENT = "asker-cfs35s3"
NOSCOPE_AGENT = "noscope-cfs35s3"
REVOKE_AGENT = "revoke-me-cfs35s3"

# The milestone fixture (a real CF-* ledger row) - resolved in main().
M1 = ""

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))


def read_secret():
    """CF_AUTH_SECRET from app/.env.local if present, else the dev default.
    Never printed (the session cookies need it; the secret stays out of
    every output - the established harness discipline)."""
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
            "clientInfo": {"name": "verify-cf-s35-step3-ask-decision", "version": "0.0.0"},
        },
    })
    sid = None
    for k, v in h.items():
        if k.lower() == "mcp-session-id":
            sid = v
    return s, js(b) or {}, sid


_RID = [1]


def tool_call(session, name, arguments, bearer=None):
    _RID[0] += 1
    s, b, _ = mcp_post(
        {"jsonrpc": "2.0", "id": _RID[0], "method": "tools/call",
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


def py_parse_ledger(text):
    """Mirror of lib/milestones.ts parseMilestoneLedger (the step-6
    convention): lines starting '| ', skip header/separator, >= 5 cells,
    id+title required."""
    rows = []
    for line in text.splitlines():
        if not line.startswith("| ") or line.startswith("| ID ") or line.startswith("|---"):
            continue
        cells = [c.strip() for c in line.split("|")[1:-1]]
        if len(cells) < 5:
            continue
        rid, title = cells[0], cells[1]
        if not rid or not title:
            continue
        rows.append({"id": rid, "title": title, "status": cells[2].lower()})
    return rows


def seed(db):
    """Idempotent pre-server seed: schema.sql (CREATE IF NOT EXISTS - a
    no-op on the already-drifted copy) + the stranger user/token + the
    foreign spine station (fixed ids, deleted first)."""
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("PRAGMA busy_timeout = 5000")
    db.execute("DELETE FROM agent_tokens WHERE id = ?", (ID_STRANGER,))
    db.execute("DELETE FROM users WHERE id = ?", (U_STRANGER,))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, role) VALUES (?, ?, ?, ?, ?)",
               (U_STRANGER, "cfs35s3-stranger@test.local", "x", "CFS35 Step3 Stranger", "user"))
    db.execute(
        "INSERT INTO agent_tokens (id, token_hash, user_id, project_id, agent_name, scopes, created_at, revoked_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (ID_STRANGER, hashlib.sha256(T_STRANGER.encode()).hexdigest(), U_STRANGER, CF_ID,
         "stranger-cfs35s3", json.dumps(["ask_decision"]), now_iso(), None),
    )
    db.execute("DELETE FROM milestones WHERE id = ?", (ID_FOREIGN,))
    db.execute("INSERT INTO milestones (id, project_id, title, created_at) VALUES (?, ?, ?, ?)",
               (ID_FOREIGN, CV_ID, "Foreign station (CFS35 step3 fixture)", now_iso()))
    db.commit()


def ro_copy():
    db = sqlite3.connect(f"file:{DB_COPY}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def count_decisions():
    db = ro_copy()
    n = db.execute("SELECT COUNT(*) FROM milestone_decisions WHERE project_id = ?", (CF_ID,)).fetchone()[0]
    db.close()
    return n


def count_events():
    db = ro_copy()
    n = db.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    db.close()
    return n


def ask_payload(bearer, **over):
    body = {"slug": CF_SLUG, "milestone_id": M1, "question": "Should the agent proceed with option A?", "kind": "yesno"}
    body.update(over)
    return req("POST", "/api/agent/ask-decision", bearer=bearer, payload=body)


def main():
    global M1
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    real_stat_before = os.stat(DB_REAL)
    secret = read_secret()

    shutil.copyfile(DB_REAL, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    db.row_factory = sqlite3.Row
    seed(db)
    # The real fixtures, queried from the copy (never assumed):
    cf = db.execute("SELECT owner_id, roadmap_source, claimed, cfq_id FROM projects WHERE slug = ?", (CF_SLUG,)).fetchone()
    cv = db.execute("SELECT claimed FROM projects WHERE slug = ?", (CV_SLUG,)).fetchone()
    db.close()
    CF_OWNER = cf["owner_id"]
    CF_CFQ = cf["cfq_id"]
    tok_owner = token_for(CF_OWNER, secret)
    tok_stranger = token_for(U_STRANGER, secret)

    # The milestone fixture: a REAL ledger row of compute-fund (the spine is
    # empty for both projects - the ledger half of the milestone law is the
    # one this project actually uses).
    ledger = py_parse_ledger(open(LEDGER_REAL, encoding="utf-8").read())
    cf_rows = [r for r in ledger if r["id"].startswith("CF-")]
    if not cf_rows:
        print("FATAL: no CF-* ledger rows parsed - cannot pick a milestone fixture")
        return 1
    M1 = cf_rows[0]["id"]

    server = subprocess.Popen(
        f"npm run dev -- -p {PORT}",
        shell=True, cwd=APP,
        env={**os.environ, "CF_DB_PATH": DB_COPY},
        stdout=open(SERVER_LOG, "w"),
        stderr=subprocess.STDOUT,
    )
    T_ASK = ID_ASK = ""
    T_NOSCOPE = T_REVOKE = ID_REVOKE = ""
    try:
        # 1: server up (poll /api/mcp - the first hit compiles the route and
        #    runs the lazy DB init on the copy).
        up = False
        for _ in range(90):
            try:
                s, _, _ = http_req("GET", BASE_URL + "/api/mcp", timeout=5)
                up = s == 200
                if up:
                    break
            except OSError:
                time.sleep(2)
        check("1 server up on :3147 (dev, CF_DB_PATH=copy)", up,
              "" if up else "no 200 from /api/mcp within 180s")
        if not up:
            return 1

        # 2: the copy carries the decision spine + the agent spine.
        db = ro_copy()
        tabs = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        rcols = {c[1] for c in db.execute("PRAGMA table_info(receipts)")}
        ev_sql = db.execute("SELECT sql FROM sqlite_master WHERE name = 'events'").fetchone()["sql"] or ""
        db.close()
        check("2 copy schema: decision spine + agent spine + receipts.agent_token_id + events CHECK 'milestone'",
              {"milestone_decisions", "decision_votes", "agent_tokens", "receipts"} <= tabs
              and "agent_token_id" in rcols and "'milestone'" in ev_sql,
              "tables_ok=%s col=%s ev_check=%s" % (
                  {"milestone_decisions", "decision_votes", "agent_tokens", "receipts"} <= tabs,
                  "agent_token_id" in rcols, "'milestone'" in ev_sql))

        # 3: the real fixtures: compute-fund claimed + ledger-sourced;
        #    comfyui-video-ui claimed; the milestone fixture is a real CF-* row.
        check("3 real fixtures: compute-fund (claimed, roadmap_source docs/MILESTONES.md) + comfyui-video-ui (claimed) + ledger milestone %s" % M1,
              cf["claimed"] == 1 and (cf["roadmap_source"] or "") == "docs/MILESTONES.md"
              and cv is not None and cv["claimed"] == 1 and M1.startswith("CF-"),
              f"owner={CF_OWNER} cfq={CF_CFQ}")

        # 4: the REAL owner-only mint with the ask_decision scope (the token
        #    law: scopes default OFF; the fifth scope is opt-in at mint).
        #    MAIN door: POST /api/agents {projectId, agentName, scopes}; the
        #    response carries NO id - the token id is looked up by hash on
        #    the throwaway copy (the store-at-mint law).
        s, b, _ = req("POST", "/api/agents", cookie=tok_owner,
                      payload={"projectId": CF_SLUG, "agentName": ASK_AGENT, "scopes": ["ask_decision"]})
        d = js(b) or {}
        T_ASK = str(d.get("token", ""))
        ID_ASK = ""
        if T_ASK:
            db = ro_copy()
            rrow = db.execute("SELECT id FROM agent_tokens WHERE token_hash = ?",
                              (hashlib.sha256(T_ASK.encode()).hexdigest(),)).fetchone()
            db.close()
            ID_ASK = str(rrow["id"]) if rrow else ""
        hexpart = T_ASK[4:] if T_ASK.startswith("cfa_") else ""
        check("4 real owner-only mint with ask_decision scope: 200 + cfa_ + 32-hex + agt_ id (by hash) + scopes echoed",
              s == 200 and T_ASK.startswith("cfa_") and len(hexpart) == 32
              and re.fullmatch(r"[0-9a-f]{32}", hexpart) and ID_ASK.startswith("agt_")
              and d.get("scopes") == ["ask_decision"],
              f"http {s}")
        if not T_ASK:
            print("FATAL: no ask token - the rest cannot run")
            return 1

        # 5: the mint law still refuses unknown scopes - and the allowed list
        #    now NAMES ask_decision (the scope whitelist gained the verb).
        #    MAIN law: 400 (the step-1 door), not the sandbox's 422 shape.
        s, b, _ = req("POST", "/api/agents", cookie=tok_owner,
                      payload={"projectId": CF_SLUG, "agentName": "bad-scope-cfs35s3", "scopes": ["telekinesis"]})
        check("5 mint law: unknown scope 400 + the allowed list names ask_decision",
              s == 400 and "ask_decision" in json.dumps(js(b) or {}),
              f"http {s}")

        # 6-7: the gate chain - no bearer, unknown token.
        s, b, _ = req("POST", "/api/agent/ask-decision",
                      payload={"slug": CF_SLUG, "milestone_id": M1, "question": "gate test?", "kind": "yesno"})
        check("6 no bearer -> 401 naming the token rule",
              s == 401 and "token" in (js(b) or {}).get("error", "").lower(), f"http {s}")
        s, b, _ = req("POST", "/api/agent/ask-decision", bearer=T_UNKNOWN,
                      payload={"slug": CF_SLUG, "milestone_id": M1, "question": "gate test?", "kind": "yesno"})
        check("7 unknown token -> 401", s == 401, f"http {s}")

        # 8: revoked token (mint -> revoke through the door -> refusal).
        #    MAIN doors: mint POST /api/agents; revoke POST /api/agents/revoke
        #    {tokenId} (the id by hash lookup - the mint response has none).
        s, b, _ = req("POST", "/api/agents", cookie=tok_owner,
                      payload={"projectId": CF_SLUG, "agentName": REVOKE_AGENT, "scopes": ["ask_decision"]})
        d = js(b) or {}
        T_REVOKE = str(d.get("token", ""))
        ID_REVOKE = ""
        if T_REVOKE:
            db = ro_copy()
            rrow = db.execute("SELECT id FROM agent_tokens WHERE token_hash = ?",
                              (hashlib.sha256(T_REVOKE.encode()).hexdigest(),)).fetchone()
            db.close()
            ID_REVOKE = str(rrow["id"]) if rrow else ""
        s, b, _ = req("POST", "/api/agents/revoke", cookie=tok_owner,
                      payload={"tokenId": ID_REVOKE})
        s, b, _ = req("POST", "/api/agent/ask-decision", bearer=T_REVOKE,
                      payload={"slug": CF_SLUG, "milestone_id": M1, "question": "gate test?", "kind": "yesno"})
        check("8 revoked token -> 401 (the revoke door works; history intact)",
              s == 401 and "revoked" in (js(b) or {}).get("error", "").lower(), f"http {s}")

        # 9: scope law - a propose-only token cannot ask (403 NAMING the scope).
        s, b, _ = req("POST", "/api/agents", cookie=tok_owner,
                      payload={"projectId": CF_SLUG, "agentName": NOSCOPE_AGENT, "scopes": ["propose"]})
        d = js(b) or {}
        T_NOSCOPE = str(d.get("token", ""))
        s, b, _ = req("POST", "/api/agent/ask-decision", bearer=T_NOSCOPE,
                      payload={"slug": CF_SLUG, "milestone_id": M1, "question": "gate test?", "kind": "yesno"})
        check("9 scope law: propose-only token -> 403 NAMING ask_decision",
              s == 403 and "ask_decision" in json.dumps(js(b) or {}), f"http {s}")

        # 10: one-project law: the token is scoped to compute-fund; targeting
        #     the second real project refuses.
        s, b, _ = req("POST", "/api/agent/ask-decision", bearer=T_ASK,
                      payload={"slug": CV_SLUG, "milestone_id": ID_FOREIGN, "question": "gate test?", "kind": "yesno"})
        check("10 one-project law: the compute-fund token cannot ask on comfyui-video-ui (403)",
              s == 403 and "project" in (js(b) or {}).get("error", "").lower(), f"http {s}")

        # 11: ownership law (the gate itself): a stranger-user token row on
        #     the project (seeded - the mint is owner-only by law, so this
        #     row can only exist via the seed pattern) refuses 403.
        s, b, _ = req("POST", "/api/agent/ask-decision", bearer=T_STRANGER,
                      payload={"slug": CF_SLUG, "milestone_id": M1, "question": "gate test?", "kind": "yesno"})
        check("11 ownership law: stranger's token -> 403 NAMING the verified-owner law",
              s == 403 and "verified-owner" in (js(b) or {}).get("error", ""), f"http {s}")

        # 12-13: milestone law (spine OR ledger, ownership-safe): unknown +
        #     foreign (exists on comfyui-video-ui, not on compute-fund).
        s, b, _ = ask_payload(T_ASK, milestone_id="msn_does_not_exist_cfs35s3")
        check("12 unknown milestone -> 400 NAMING the rule",
              s == 400 and "not on this project" in (js(b) or {}).get("error", ""), f"http {s}")
        s, b, _ = ask_payload(T_ASK, milestone_id=ID_FOREIGN)
        check("13 foreign milestone (exists on the second project) -> 400, ownership-safe",
              s == 400 and "not on this project" in (js(b) or {}).get("error", ""), f"http {s}")

        # 14: the 422 family - body laws NAME the field + the rule.
        fam = [
            ({"slug": CF_SLUG, "milestone_id": M1, "kind": "yesno"}, "question"),
            ({"slug": CF_SLUG, "milestone_id": M1, "question": "abc", "kind": "yesno"}, "question"),
            ({"slug": CF_SLUG, "milestone_id": M1, "question": "valid question here?"}, "kind"),
            ({"slug": CF_SLUG, "milestone_id": M1, "question": "valid question here?", "kind": "maybe"}, "kind"),
            ({"slug": CF_SLUG, "milestone_id": M1, "question": "valid question here?", "kind": "choice"}, "options"),
            ({"slug": CF_SLUG, "milestone_id": M1, "question": "valid question here?", "kind": "choice", "options": ["red"]}, "options"),
        ]
        fam_ok, fam_detail = True, []
        for body, field in fam:
            s, b, _ = req("POST", "/api/agent/ask-decision", bearer=T_ASK, payload=body)
            errs = (js(b) or {}).get("errors") or []
            hit = any(e.get("field") == field for e in errs)
            if s != 422 or not hit:
                fam_ok = False
                fam_detail.append(f"{field}:http {s}")
        check("14 the 422 family: question missing/short, kind missing/bad, choice options missing/short - all 422 naming the field",
              fam_ok, "; ".join(fam_detail) if fam_detail else "")

        # 15: honeypot -> fake 200, nothing stored.
        n_before = count_decisions()
        s, b, _ = ask_payload(T_ASK, website="http://spam.example")
        check("15 honeypot: fake 200 {ok:true}, nothing stored",
              s == 200 and (js(b) or {}).get("ok") is True and count_decisions() == n_before,
              f"http {s} decisions {n_before}->{count_decisions()}")

        # 16: happy YESNO - 200 + response laws + FIELD-LEVEL read-back of
        #     the decision row + the 'opened' receipt + NO events row.
        ev_before = count_events()
        s, b, _ = ask_payload(T_ASK)
        d = js(b) or {}
        id_yesno = str(d.get("id", ""))
        win = d.get("window_closes_at", "")
        win_delta_h = None
        try:
            w = datetime.fromisoformat(win.replace("Z", "+00:00"))
            win_delta_h = (w - datetime.now(timezone.utc)).total_seconds() / 3600
        except ValueError:
            pass
        resp_ok = (s == 200 and d.get("ok") is True and id_yesno and d.get("kind") == "yesno"
                   and d.get("options") == [] and d.get("status") == "pending"
                   and d.get("scope") == "owner" and d.get("milestone_id") == M1
                   and win_delta_h is not None and 71 < win_delta_h < 73)
        db = ro_copy()
        row = db.execute("SELECT * FROM milestone_decisions WHERE id = ?", (id_yesno,)).fetchone()
        rec = db.execute("SELECT * FROM receipts WHERE output_hash = ? AND agent_token_id = ?",
                         (f"decision:{id_yesno}:opened", ID_ASK)).fetchone()
        db.close()
        row_ok = (row is not None and row["scope"] == "owner" and row["status"] == "pending"
                  and row["kind"] == "yesno" and row["milestone_id"] == M1
                  and row["opened_by_user_id"] == CF_OWNER
                  and row["opened_by_agent_token_id"] == ID_ASK)
        rec_ok = (rec is not None and rec["kind"] == "decision" and rec["model"] == "agent-protocol"
                  and rec["milestone_id"] == M1 and rec["tokens_in"] == 0 and rec["tokens_out"] == 0
                  and rec["cost_usd"] == 0 and rec["outcome"] == "success")
        check("16 happy YESNO: 200 + the response carries {id, question, kind, options} + owner scope + ~72h window",
              resp_ok, f"http {s} id={id_yesno} window_h={win_delta_h}")
        check("16b read-back: the decision row (owner scope, pending, opened_by owner+token) + the 'opened' receipt (agent-protocol, milestone-bound, cost 0)",
              row_ok and rec_ok,
              "" if row_ok else "row mismatch" if not row_ok else "" if rec_ok else "receipt mismatch")
        check("16c NO events row for a decision open (interpretation (b): the events CHECK law is milestone kinds; receipts are the decision spine)",
              count_events() == ev_before, f"events {ev_before}->{count_events()}")

        # 17-18: the other two kinds.
        s, b, _ = ask_payload(T_ASK, kind="choice", options=["red", "blue"])
        d = js(b) or {}
        db = ro_copy()
        row = db.execute("SELECT options FROM milestone_decisions WHERE id = ?", (str(d.get("id", "")),)).fetchone()
        db.close()
        check("17 happy CHOICE: 200 + options stored as given",
              s == 200 and d.get("options") == ["red", "blue"] and row is not None
              and json.loads(row["options"]) == ["red", "blue"], f"http {s}")
        s, b, _ = ask_payload(T_ASK, kind="text")
        d = js(b) or {}
        check("18 happy TEXT: 200 + kind text", s == 200 and d.get("kind") == "text", f"http {s}")

        # 19: owner-scope visibility (the step-1 law holds for agent opens):
        #     the owner sees the ask; a stranger and anon do not.
        def listed(cookie):
            s, b, _ = req("GET", f"/api/decisions?project={CF_SLUG}&milestone={M1}", cookie=cookie)
            d = js(b) or {}
            items = d.get("decisions") if isinstance(d, dict) else d
            if not isinstance(items, list):
                items = []
            return s, {str(x.get("id")) for x in items if isinstance(x, dict)}
        s_own, ids_own = listed(tok_owner)
        s_str, ids_str = listed(tok_stranger)
        s_anon, ids_anon = listed(None)
        check("19 owner-scope visibility: the owner sees the ask; stranger + anon do not",
              s_own == 200 and id_yesno in ids_own and id_yesno not in ids_str and id_yesno not in ids_anon,
              f"owner {s_own}/{id_yesno in ids_own} stranger {s_str}/{id_yesno in ids_str} anon {s_anon}/{id_yesno in ids_anon}")

        # 20: the OWNER answers the agent's ask (manage resolve) + the agent
        #     door CANNOT resolve its own question (sign-in law).
        s_res, b_res, _ = req("POST", "/api/decisions/manage", cookie=tok_owner,
                      payload={"project_slug": CF_SLUG, "action": "resolve",
                               "decision_id": id_yesno, "answer": "yes"})
        d = js(b_res) or {}
        resolved_ok = s_res == 200 and (d.get("decision") or {}).get("status") == "resolved"
        db = ro_copy()
        row = db.execute("SELECT * FROM milestone_decisions WHERE id = ?", (id_yesno,)).fetchone()
        rec = db.execute("SELECT * FROM receipts WHERE output_hash = ?", (f"decision:{id_yesno}:resolved",)).fetchone()
        db.close()
        resolved_ok = resolved_ok and row is not None and row["status"] == "resolved" \
            and row["resolution"] == "yes" and rec is not None and rec["kind"] == "decision"
        s, b, _ = req("POST", "/api/decisions/manage", bearer=T_ASK,
                      payload={"project_slug": CF_SLUG, "action": "resolve",
                               "decision_id": id_yesno, "answer": "self"})
        check("20 the owner answers (resolve 200 + 'resolved' receipt) and the agent door cannot resolve (401 sign-in law)",
              resolved_ok and s == 401 and "sign in" in (js(b) or {}).get("error", "").lower(),
              f"resolve http {s_res} / agent resolve http {s}")

        # 21: MCP transport parity - the NINTH tool + tools/call with the
        #     bearer opens the same decision; without -> isError naming the rule.
        s0, _init, sid = new_session()
        s, b, _ = mcp_post({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, session=sid)
        d = js(b) or {}
        tools = (d.get("result") or {}).get("tools") or []
        by_name = {t.get("name"): t for t in tools}
        list_ok = (s == 200 and len(tools) == 9 and "ask_decision" in by_name
                   and (by_name["ask_decision"].get("inputSchema", {}).get("required")
                        == ["slug", "milestone_id", "question", "kind"]))
        s, d = tool_call(sid, "ask_decision",
                         {"slug": CF_SLUG, "milestone_id": M1,
                          "question": "MCP parity question for the stall door?", "kind": "text"},
                         bearer=T_ASK)
        is_err, payload = tool_payload(d)
        mcp_ok = (not is_err and isinstance(payload, dict) and payload.get("ok") is True
                  and payload.get("kind") == "text")
        db = ro_copy()
        row = db.execute("SELECT opened_by_agent_token_id FROM milestone_decisions WHERE id = ?",
                         (str(payload.get("id", "")) if isinstance(payload, dict) else "",)).fetchone()
        db.close()
        s, d = tool_call(sid, "ask_decision",
                         {"slug": CF_SLUG, "milestone_id": M1, "question": "no token?", "kind": "yesno"})
        is_err2, text2 = tool_payload(d)
        check("21 MCP parity: tools/list carries the 9 tools; tools/call with the bearer opens the decision (agent-stamped); without -> isError naming the rule",
              list_ok and mcp_ok and row is not None and row["opened_by_agent_token_id"] == ID_ASK
              and is_err2 and "token" in text2.lower(),
              f"list {list_ok} call {mcp_ok} no-token {is_err2}")

        # 22: PUT/DELETE -> 405 (POST-only door).
        s_put, _, _ = http_req("PUT", BASE_URL + "/api/agent/ask-decision",
                               headers={"Content-Type": "application/json",
                                        "Authorization": f"Bearer {T_ASK}"},
                               raw_body=json.dumps({"slug": CF_SLUG}))
        s_del, _, _ = http_req("DELETE", BASE_URL + "/api/agent/ask-decision",
                               headers={"Authorization": f"Bearer {T_ASK}"})
        check("22 PUT/DELETE -> 405 (POST-only door)", s_put == 405 and s_del == 405,
              f"put {s_put} delete {s_del}")

        # 23: rate limit - decision opens count on the token's OWN receipt
        #     stream (the transitions counter cannot see them): seed to the
        #     cap, the next ask refuses 429 + Retry-After.
        db = ro_copy()
        n0 = db.execute("SELECT COUNT(*) FROM receipts WHERE agent_token_id = ? AND kind = 'decision'",
                        (ID_ASK,)).fetchone()[0]
        db.close()
        need = 60 - n0
        db = sqlite3.connect(DB_COPY)
        db.execute("PRAGMA busy_timeout = 5000")
        for i in range(need):
            ts = (datetime.now(timezone.utc) - timedelta(minutes=i + 1)).isoformat(
                timespec="milliseconds").replace("+00:00", "Z")
            db.execute(
                "INSERT INTO receipts (id, project_id, cfq_id, ts, model, kind, tokens_in, tokens_out,"
                " cost_usd, outcome, output_hash, api_key_id, agent_token_id, milestone_id)"
                " VALUES (?, ?, ?, ?, 'agent-protocol', 'decision', 0, 0, 0, 'success', ?, NULL, ?, ?)",
                (f"rcp_cfs35s3_rate_{i}", CF_ID, CF_CFQ, ts, f"decision:rate_{i}:opened", ID_ASK, M1))
        db.commit()
        db.close()
        s, b, h = ask_payload(T_ASK, question="rate limit probe question?")
        retry_after = None
        for k, v in h.items():
            if k.lower() == "retry-after":
                retry_after = v
        check("23 rate limit: 60 decision receipts on the token -> the next ask 429 + Retry-After",
              s == 429 and retry_after is not None and int(retry_after) > 0,
              f"http {s} seeded {need} (n0={n0}) retry-after={retry_after}")

        # 24: regressions - the neighbours stay green.
        s1, _, _ = req("GET", f"/api/decisions?project={CF_SLUG}&milestone={M1}", cookie=tok_owner)
        s2, _, _ = req("GET", "/api/cost-averages")
        s3, b3, _ = req("GET", "/api/agents", cookie=tok_owner)
        tokens_listed = ID_ASK in json.dumps(js(b3) or {})
        s4, b4, _ = http_req("GET", BASE_URL + "/api/mcp")
        meta = js(b4) or {}
        check("24 regressions: decisions GET + cost-averages + /api/agents (the ask token listed) + mcp metadata 200",
              s1 == 200 and s2 == 200 and s3 == 200 and tokens_listed and s4 == 200
              and len(meta.get("tools") or []) == 9,
              f"decisions {s1} averages {s2} agents {s3}/{tokens_listed} mcp {s4}")

        # 25: the tracked DB is untouched (size + mtime; never opened).
        real_stat_after = os.stat(DB_REAL)
        check("25 tracked DB untouched (size + mtime identical)",
              real_stat_before.st_size == real_stat_after.st_size
              and real_stat_before.st_mtime == real_stat_after.st_mtime,
              f"{real_stat_before.st_size}->{real_stat_after.st_size} bytes")
    finally:
        # tree-kill FIRST (the step-5 note: zombie npm children hold file
        # handles on Windows and defeat the delete retry otherwise).
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)],
                       capture_output=True)
        time.sleep(1)
        leftovers = []
        for p in [DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal", SERVER_LOG]:
            for attempt in range(5):
                try:
                    if os.path.exists(p):
                        os.remove(p)
                    break
                except OSError:
                    time.sleep(1)
            if os.path.exists(p):
                leftovers.append(p)
        print("cleanup:", "no leftovers" if not leftovers else f"LEFTOVERS: {leftovers}")
        check("26 cleanup verified (copy + sidecars + server log deleted)", not leftovers,
              "" if not leftovers else str(leftovers))

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    total = len(RESULTS)
    fails = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{passed}/{total} checks passed - " + ("ALL PASS" if not fails else f"FAILURES: {fails}"))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())