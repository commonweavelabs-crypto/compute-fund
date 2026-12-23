"""CF-S13 step 5 (second-project wiring, agent-side half) E2E harness
(Quinn, 2026-12-23, MAIN TREE port of the proven sandbox harness
compute-fund-quinn 57f0f6b; claim commit 39d0e54).

Spec of record docs/SPECS/MCP-SPEC-COMPUTE-FUND.md section 8 build order
step 5, clause 1: "Wire the second project end-to-end". The sandbox claim
(eff2c0e) records the split: clause 2 ("Gui dogfood with HIS agent token")
stays owner Gui; this harness proves clause 1 - the agent protocol wires a
REAL second project end-to-end, with zero Gui decision.

PORT ADAPTATIONS OF RECORD (the step-2/4 port class, all harness-side;
zero product code changes):
  1. Token shape: the main step-1 mint is cfa_ + 32 hex (agent-api bearer
     regex); the sandbox constant carried the full 64-hex digest -> [:32].
  2. Mint door: main mints via POST /api/agents {projectId, agentName,
     scopes} (the sandbox's /api/account/agents {slug, agent_name} does not
     exist on main). The main response carries token + scopes + note but NO
     id - the id is resolved from the copy DB by sha256(raw), the step-2
     e2e convention.
  3. Revoke door: main revokes via POST /api/agents/revoke {tokenId} (the
     sandbox's path-style /api/account/agents/{id}/revoke does not exist).
  4. The main log API has NO anomalies field - the sandbox burst detector
     (compute-fund-quinn 107710b, spec section 6 bullet 3) is a separate
     coordinator-scoped piece NOT named in this row's next-open-step and
     stays unported; check 12's no-anomaly assertion degrades honestly
     (field absent == nothing flagged) and the check is renamed to say so.
  5. Proof URLs cite MAIN commits (station A -> 7aa1053 the step-4 ledger
     DONE commit; stations B/C -> 39d0e54 this step's claim commit).

THE SECOND PROJECT is comfyui-video-ui (prj_64009d2af63e432a88ba) - the
only other REAL claimed project in the corpus (owner CommonWeave Labs
usr_daf4835db050445195dd - the same owner identity Gui dogfoods with;
CFQ-2026-026; falsified_by set on the real record; roadmap_source NULL so
the source-None law holds). Probed present in the MAIN tracked DB
read-only pre-port (claim 39d0e54). NO fixture projects are seeded: every
law is exercised on real corpus rows.

Laws exercised (the step-2/3/4 laws, re-proven on real second-project
data + the multi-project laws only real data can show):
  - real owner-only mint via the API (forged owner session per the
    established cookie pattern; store-at-mint verified by DB read-back)
  - full lifecycle propose->claim->close->note over REST (station A)
  - FAILURE close minting the public failure analysis with falsified_by
    copied from the comfyui-video-ui RECORD - a faked body value is
    ignored (station B)
  - the four MCP write tools on the second project, dual-transport
    identity: writes from BOTH transports in one agent log with receipt
    ids (station C)
  - one-project law on the REAL pair: the comfyui-video-ui token cannot
    write compute-fund (403, nothing stored)
  - owner-only propose on a claimed project: a stranger's token refuses
  - revoked-token law: mint -> revoke -> refusal, history intact
  - list_milestones serves the second project's spine stations (states,
    proof refs, note history) - the read side sees the wiring
  - ONE SOURCE regression: compute-fund ledger stations == an
    independent parse of docs/MILESTONES.md while the second project is
    wired (the step-6 shared-data laws hold on both projects at once)
  - the tracked DB is NEVER opened: throwaway copy via CF_DB_PATH,
    size+mtime law, mode=ro discipline per the step-6 lesson

Runs against a THROWAWAY copy of compute-fund.db (server pointed at it
via CF_DB_PATH); the copy (+ sidecars) and the server log are deleted at
the end (retry once per the step-5 harness note - Windows locks make the
first attempt silently fail). Dev server on :3117.

Usage: python scripts/e2e-cf-s13-step5-second-project.py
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
DB_COPY = os.path.join(APP, "cf-e2e-cfs13s5b.db")
ENV_LOCAL = os.path.join(APP, ".env.local")
SERVER_LOG = os.path.join(ROOT, "e2e-cfs13s5b-3117.log")
LEDGER_REAL = os.path.join(ROOT, "docs", "MILESTONES.md")
PORT = 3117
BASE_URL = f"http://127.0.0.1:{PORT}"

# The second project - a REAL corpus row, not a fixture:
CV_ID = "prj_64009d2af63e432a88ba"      # comfyui-video-ui
CV_SLUG = "comfyui-video-ui"
CV_CFQ = "CFQ-2026-026"
CV_OWNER = "usr_daf4835db050445195dd"   # CommonWeave Labs
CV_NAME = "ComfyUI Video UI"
CF_ID = "prj_ac5a064f8f644b5d"          # compute-fund (the first project)
CF_SLUG = "compute-fund"

# Fixture user for the stranger laws (seeded directly - the established
# pattern: the API mint is owner-only by law, so a stranger token cannot
# be minted through it):
U_OUTSIDER = "u_e2e_cfs13s5b_out"
ID_STRANGER = "agt_e2e_cfs13s5b_str"
# MAIN adaptation 1: the step-1 token shape is cfa_ + 32 hex (bearer
# regex); the sandbox constant carried the full 64-hex digest.
T_STRANGER = "cfa_" + hashlib.sha256(b"e2e-cfs13s5b-stranger").hexdigest()[:32]

MAIN_AGENT = "quinn-second-proj-e2e"
REVOKE_AGENT = "revoke-me-cfs13s5b"
ALL_SCOPES = ["propose", "claim", "close", "note"]

# Proof URLs cite MAIN commits (adaptation 5):
PROOF_A = "https://github.com/commonweavelabs-crypto/compute-fund/commit/7aa1053"
PROOF_BC = "https://github.com/commonweavelabs-crypto/compute-fund/commit/39d0e54"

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
            "clientInfo": {"name": "e2e-cf-s13-step5-second-project", "version": "0.0.0"},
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


def list_milestones(session, slug):
    s, d = tool_call(session, "list_milestones", {"slug": slug})
    if s != 200:
        return s, None
    is_err, payload = tool_payload(d)
    if is_err or not isinstance(payload, dict):
        return s, None
    data = payload.get("data")
    return s, data if isinstance(data, dict) else payload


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


def token_id_by_raw(raw):
    """MAIN adaptation 2: the mint response carries no id - resolve the
    agent_tokens row by its stored sha256 (the step-2 e2e convention)."""
    db = sqlite3.connect(f"file:{DB_COPY}?mode=ro", uri=True)
    row = db.execute("SELECT id FROM agent_tokens WHERE token_hash = ?",
                     (hashlib.sha256(raw.encode()).hexdigest(),)).fetchone()
    db.close()
    return str(row[0]) if row else ""


def seed(db):
    """Idempotent pre-server seed: schema.sql (CREATE IF NOT EXISTS - a
    no-op on the already-drifted copy) + the stranger user/token rows
    (fixed ids, deleted first). NO fixture projects: every law runs on
    real corpus rows. Receipts are NEVER seeded (all writes go through
    the API - the step-5 post-drift lesson does not apply here)."""
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("PRAGMA busy_timeout = 5000")
    db.execute("DELETE FROM agent_tokens WHERE id = ?", (ID_STRANGER,))
    db.execute("DELETE FROM users WHERE id = ?", (U_OUTSIDER,))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, role) VALUES (?, ?, ?, ?, ?)",
               (U_OUTSIDER, "e2e-cfs13s5b-out@test.local", "x", "E2E Step5b Outsider", "user"))
    db.execute(
        "INSERT INTO agent_tokens (id, token_hash, user_id, project_id, agent_name, scopes, created_at, revoked_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (ID_STRANGER, hashlib.sha256(T_STRANGER.encode()).hexdigest(), U_OUTSIDER, CV_ID,
         "stranger-cfs13s5b", json.dumps(ALL_SCOPES), now_iso(), None),
    )
    db.commit()


def main():
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    real_stat_before = os.stat(DB_REAL)
    secret = read_secret()
    tok_owner = token_for(CV_OWNER, secret)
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
        stdout=open(SERVER_LOG, "w"),
        stderr=subprocess.STDOUT,
    )
    T_MAIN = ID_MAIN = ""
    msn_a = msn_b = msn_c = ""
    try:
        # 1: server up (poll /api/mcp - the first hit compiles the route
        #    and runs the lazy DB init on the copy).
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

        # 2: the copy carries the agent spine schema (the laws' tables +
        #    the step-2 drift marks).
        db = sqlite3.connect(DB_COPY)
        db.row_factory = sqlite3.Row
        tabs = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        rcols = {c[1] for c in db.execute("PRAGMA table_info(receipts)")}
        ev_sql = db.execute("SELECT sql FROM sqlite_master WHERE name = 'events'").fetchone()["sql"] or ""
        db.close()
        check("2 copy schema: spine tables + receipts.agent_token_id + events CHECK 'milestone'",
              {"agent_tokens", "milestones", "milestone_transitions"} <= tabs
              and "agent_token_id" in rcols and "'milestone'" in ev_sql,
              "tables_ok=%s col=%s ev_check=%s" % (
                  {"agent_tokens", "milestones", "milestone_transitions"} <= tabs,
                  "agent_token_id" in rcols, "'milestone'" in ev_sql))

        # 3: the SECOND REAL PROJECT is in the copy - a corpus row, not a
        #    fixture. Grab the record's falsified_by (the failure-close law
        #    copies it; the body can never supply it).
        db = sqlite3.connect(f"file:{DB_COPY}?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        cv = db.execute("SELECT id, slug, name, cfq_id, owner_id, claimed, falsified_by "
                        "FROM projects WHERE slug = ?", (CV_SLUG,)).fetchone()
        db.close()
        cv_falsified_record = (cv["falsified_by"] or "") if cv else ""
        cv_name = (cv["name"] or "") if cv else ""
        check("3 second real project in the copy: comfyui-video-ui (claimed, CommonWeave Labs, CFQ-2026-026)",
              cv is not None and cv["id"] == CV_ID and cv["claimed"] == 1
              and cv["owner_id"] == CV_OWNER and cv["cfq_id"] == CV_CFQ,
              "" if cv else "row missing")

        s0, init0, sid = new_session()
        s4, d4 = tool_call(sid, "get_project", {"slug": CV_SLUG})
        is_err4, p4 = tool_payload(d4)
        # The read tool's result text IS the payload (no {ok,data} envelope:
        # the route stringifies outcome.data, and getProject's data field is
        # the pubproj payload itself).
        gp = p4 if isinstance(p4, dict) else None
        check("4 MCP session initialized + get_project(comfyui-video-ui) serves the real payload",
              sid is not None and not is_err4 and isinstance(gp, dict)
              and gp.get("name") == cv_name and gp.get("cfq_id") == CV_CFQ
              and gp.get("claimed") is True,
              "sid=%s is_err=%s p4_type=%s gp_type=%s name=%r want=%r cfq=%r claimed=%r raw=%r" % (
                  sid is not None, is_err4, type(p4).__name__, type(gp).__name__,
                  gp.get("name") if isinstance(gp, dict) else None, cv_name,
                  gp.get("cfq_id") if isinstance(gp, dict) else None,
                  gp.get("claimed") if isinstance(gp, dict) else None,
                  (p4 if isinstance(p4, str) else "")[:120]))

        # 5: the REAL owner-only mint through the API (MAIN adaptation 2:
        #    POST /api/agents {projectId, agentName, scopes}; the response
        #    carries token+scopes+note but NO id - resolved by sha256 from
        #    the copy DB). The cookie is the established owner-session
        #    forgery pattern - the same identity Gui dogfoods with.
        s, b, _ = req("POST", "/api/agents", cookie=tok_owner,
                      payload={"projectId": CV_ID, "agentName": MAIN_AGENT, "scopes": ALL_SCOPES})
        d = js(b) or {}
        T_MAIN = str(d.get("token", ""))
        ID_MAIN = token_id_by_raw(T_MAIN) if T_MAIN else ""
        hexpart = T_MAIN[4:] if T_MAIN.startswith("cfa_") else ""
        check("5 real owner-only mint via the API: 200 + cfa_ + 32-hex + agt_ id (by sha256) + once-note + scopes",
              s == 200 and T_MAIN.startswith("cfa_") and len(hexpart) == 32
              and re.fullmatch(r"[0-9a-f]{32}", hexpart) and ID_MAIN.startswith("agt_")
              and "never shown again" in str(d.get("note", "")) and d.get("scopes") == ALL_SCOPES,
              f"http {s}")

        # 6: store-at-mint on the real mint: the DB carries the sha256,
        #    the raw never lands anywhere, the binding is right.
        db = sqlite3.connect(f"file:{DB_COPY}?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        row = db.execute("SELECT * FROM agent_tokens WHERE id = ?", (ID_MAIN,)).fetchone()
        db.close()
        stored_hash = row["token_hash"] if row else ""
        raw_never = row is not None and T_MAIN not in [str(v) for v in tuple(row)]
        check("6 store-at-mint on the real mint: token_hash == sha256(raw), raw never stored, binding right",
              row is not None and stored_hash == hashlib.sha256(T_MAIN.encode()).hexdigest()
              and raw_never and row["user_id"] == CV_OWNER and row["project_id"] == CV_ID
              and json.loads(row["scopes"]) == ALL_SCOPES and row["revoked_at"] is None)

        # 7: stranger mint refuses (the owner-only law on the real project;
        #    MAIN adaptation 2: the same POST /api/agents door).
        s, b, _ = req("POST", "/api/agents", cookie=tok_outsider,
                      payload={"projectId": CV_ID, "agentName": "stranger-mint-cfs13s5b", "scopes": ALL_SCOPES})
        check("7 stranger mint on the real project: 403 owner-only law",
              s == 403 and "owner" in (js(b) or {}).get("error", "").lower(),
              f"http {s}")

        # 8: REST station A - the full lifecycle on the real claimed
        #    project: propose -> planned (+ proposal mark) -> claim ->
        #    close delivered (proof) -> note.
        s, b, _ = req("POST", "/api/agent/propose", bearer=T_MAIN, payload={
            "slug": CV_SLUG, "title": "second-project wiring: REST lifecycle station",
            "intent": "prove the agent protocol wires a real second project end-to-end (REST transport)",
            "done_criteria": "propose->claim->close->note land in the spine with receipts"})
        d = js(b) or {}
        msn_a = str(d.get("milestone_id", ""))
        s_a_propose_state = d.get("state")
        s, b, _ = req("POST", "/api/agent/claim", bearer=T_MAIN,
                      payload={"slug": CV_SLUG, "milestone_id": msn_a})
        s_close, _, _ = req("POST", "/api/agent/close", bearer=T_MAIN, payload={
            "slug": CV_SLUG, "milestone_id": msn_a,
            "proof_url": PROOF_A,
            "outcome": "delivered", "work_notes": "step-5 wiring: REST lifecycle close"})
        s, b, _ = req("POST", "/api/agent/note", bearer=T_MAIN, payload={
            "slug": CV_SLUG, "milestone_id": msn_a, "note": "step-5 wiring: REST note"})
        db = sqlite3.connect(f"file:{DB_COPY}?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        trans = [dict(r) for r in db.execute(
            "SELECT transition, from_state, to_state FROM milestone_transitions "
            "WHERE milestone_id = ? ORDER BY rowid", (msn_a,))]
        mrow = db.execute("SELECT * FROM milestones WHERE id = ?", (msn_a,)).fetchone()
        db.close()
        seq = [t["transition"] for t in trans]
        check("8 REST station A lifecycle: planned(+mark)->claimed->delivered(proof)->noted",
              s_a_propose_state == "planned" and s_close == 200 and seq == ["proposed", "claimed", "closed", "noted"]
              and trans[0]["to_state"] == "planned" and trans[-1]["to_state"] == "delivered"
              and mrow is not None and mrow["mark"] == "proposal"
              and mrow["author_agent_name"] == MAIN_AGENT and mrow["author_user_id"] == CV_OWNER)

        # 9: REST station B - FAILURE close on the real record: the public
        #    failure analysis mints with falsified_by COPIED from the
        #    comfyui-video-ui project record; the faked body value is
        #    ignored (the step-2 law on real data).
        FAKED = "FAKED BODY VALUE MUST NEVER LAND"
        s, b, _ = req("POST", "/api/agent/propose", bearer=T_MAIN, payload={
            "slug": CV_SLUG, "title": "second-project wiring: failure-close station",
            "intent": "prove the failure analysis copies falsified_by from the real record",
            "done_criteria": "the failure analysis carries the RECORD's falsified_by, not the body's"})
        msn_b = str((js(b) or {}).get("milestone_id", ""))
        req("POST", "/api/agent/claim", bearer=T_MAIN,
            payload={"slug": CV_SLUG, "milestone_id": msn_b})
        s_close_b, _, _ = req("POST", "/api/agent/close", bearer=T_MAIN, payload={
            "slug": CV_SLUG, "milestone_id": msn_b,
            "proof_url": PROOF_BC,
            "outcome": "failure", "work_notes": "step-5 wiring: failure close on the real record",
            "falsified_by": FAKED})
        db = sqlite3.connect(f"file:{DB_COPY}?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        fa = db.execute("SELECT * FROM failure_analyses WHERE project_id = ?", (CV_ID,)).fetchall()
        db.close()
        fa_ok = (len(fa) == 1 and fa[0]["falsified_by"] == cv_falsified_record
                 and FAKED not in [str(v) for v in tuple(fa[0])])
        db = sqlite3.connect(f"file:{DB_COPY}?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        state_b = db.execute("SELECT to_state FROM milestone_transitions WHERE milestone_id = ? "
                             "ORDER BY rowid DESC LIMIT 1", (msn_b,)).fetchone()["to_state"]
        db.close()
        check("9 REST station B failure close: failed state + failure analysis mints with the RECORD's falsified_by (faked body ignored)",
              s_close_b == 200 and state_b == "failed" and fa_ok,
              f"http {s_close_b}, fa_rows={len(fa)}")

        # 10: MCP station C - the four WRITE tools on the real second
        #     project (dual-transport identity; the bearer rides the MCP
        #     request and the tool frontends the same verb handlers).
        s1, d1 = tool_call(sid, "propose_milestone", {
            "slug": CV_SLUG, "title": "second-project wiring: MCP transport station",
            "intent": "prove the MCP write tools wire the second project (one source, two transports)",
            "done_criteria": "the MCP writes land in the spine stamped with the token"}, bearer=T_MAIN)
        e1, p1 = tool_payload(d1)
        msn_c = str((p1 or {}).get("milestone_id", "")) if isinstance(p1, dict) else ""
        s2, d2 = tool_call(sid, "claim_milestone", {"slug": CV_SLUG, "milestone_id": msn_c}, bearer=T_MAIN)
        e2, _ = tool_payload(d2)
        s3, d3 = tool_call(sid, "close_milestone", {
            "slug": CV_SLUG, "milestone_id": msn_c,
            "proof_url": PROOF_BC,
            "outcome": "delivered", "work_notes": "step-5 wiring: MCP close"}, bearer=T_MAIN)
        e3, _ = tool_payload(d3)
        s4, d4 = tool_call(sid, "append_note", {
            "slug": CV_SLUG, "milestone_id": msn_c, "note": "step-5 wiring: MCP note"}, bearer=T_MAIN)
        e4, _ = tool_payload(d4)
        db = sqlite3.connect(f"file:{DB_COPY}?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        trans_c = [dict(r) for r in db.execute(
            "SELECT transition, to_state, agent_token_id FROM milestone_transitions "
            "WHERE milestone_id = ? ORDER BY rowid", (msn_c,))]
        db.close()
        check("10 MCP station C: propose/claim/close/note via tools/call all land (spine stamped with the token)",
              not any([e1, e2, e3, e4]) and msn_c
              and [t["transition"] for t in trans_c] == ["proposed", "claimed", "closed", "noted"]
              and trans_c[-1]["to_state"] == "delivered"
              and all(t["agent_token_id"] == ID_MAIN for t in trans_c))

        # 11: the append-only spine laws on the second project: 3 stations,
        #     11 transitions (4+3+4), 11 receipts (kind milestone, stamped
        #     with the token, output_hash pattern per verb), 11 events.
        db = sqlite3.connect(f"file:{DB_COPY}?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        n_msn = db.execute("SELECT COUNT(*) FROM milestones WHERE project_id = ?", (CV_ID,)).fetchone()[0]
        n_tr = db.execute("SELECT COUNT(*) FROM milestone_transitions WHERE project_id = ?", (CV_ID,)).fetchone()[0]
        rc = db.execute("SELECT output_hash, agent_token_id FROM receipts "
                        "WHERE project_id = ? AND kind = 'milestone' AND agent_token_id = ?",
                        (CV_ID, ID_MAIN)).fetchall()
        n_ev = db.execute("SELECT COUNT(*) FROM events WHERE project_id = ? AND kind = 'milestone'",
                          (CV_ID,)).fetchone()[0]
        db.close()
        hashes = sorted(str(r["output_hash"]) for r in rc)
        want_hashes = sorted(
            [f"milestone:propose:{msn_a}", f"milestone:claim:{msn_a}",
             f"milestone:close:{msn_a}", f"milestone:note:{msn_a}",
             f"milestone:propose:{msn_b}", f"milestone:claim:{msn_b}",
             f"milestone:close:{msn_b}",
             f"milestone:propose:{msn_c}", f"milestone:claim:{msn_c}",
             f"milestone:close:{msn_c}", f"milestone:note:{msn_c}"])
        check("11 spine laws on the second project: 3 stations, 11 transitions, 11 stamped receipts (verb-pattern hashes), 11 events",
              n_msn == 3 and n_tr == 11 and len(rc) == 11 and hashes == want_hashes and n_ev == 11,
              f"msn={n_msn} tr={n_tr} rc={len(rc)} ev={n_ev}")

        # 12: the owner-only agent log (spec section 6) tells the truth
        #     about BOTH transports: 11 writes with receipt ids, the verb
        #     set complete; a stranger gets 404, never a confirmation.
        #     MAIN adaptation 4: the main log API carries NO anomalies
        #     field - the sandbox burst detector (107710b) is unported, so
        #     the no-anomaly assertion degrades honestly (absent ==
        #     nothing flagged) and the check says exactly that.
        s, b, _ = req("GET", f"/api/account/agents/{ID_MAIN}/log", cookie=tok_owner)
        logd = js(b) or {}
        writes = logd.get("writes") or []
        verbs = {w.get("verb") for w in writes}
        all_have_receipt = all(w.get("receipt_id") for w in writes)
        # (the revoke-me token's honest-empty log is asserted in check 15)
        s_str, b_str, _ = req("GET", f"/api/account/agents/{ID_MAIN}/log", cookie=tok_outsider)
        owner_log_ok = (len(writes) == 11 and verbs == {"propose", "claim", "close", "note"}
                        and all_have_receipt and not (logd.get("anomalies") or []))
        check("12 agent log (owner): 11 writes from BOTH transports with receipt ids, verbs complete, no anomalies field on main (burst detector sandbox-only 107710b), stranger 404",
              owner_log_ok and s_str == 404,
              "writes=%d stranger_http=%d" % (len(writes), s_str))

        # 13: the ONE-PROJECT law on the real pair: the comfyui-video-ui
        #     token cannot write compute-fund (403), and nothing is
        #     stored there.
        s, b, _ = req("POST", "/api/agent/propose", bearer=T_MAIN, payload={
            "slug": CF_SLUG, "title": "cross-project probe", "intent": "x", "done_criteria": "y"})
        db = sqlite3.connect(f"file:{DB_COPY}?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        n_cf = db.execute("SELECT COUNT(*) FROM milestones WHERE project_id = ?", (CF_ID,)).fetchone()[0]
        db.close()
        check("13 one-project law on the real pair: the second project's token cannot write compute-fund (403, nothing stored)",
              s == 403 and n_cf == 0, f"http {s}, cf_milestones={n_cf}")

        # 14: owner-only propose on a claimed project: the stranger's
        #     token (all scopes, different user) refuses.
        s, b, _ = req("POST", "/api/agent/propose", bearer=T_STRANGER, payload={
            "slug": CV_SLUG, "title": "stranger probe", "intent": "x", "done_criteria": "y"})
        check("14 owner-only propose on the claimed second project: stranger token 403",
              s == 403, f"http {s}")

        # 15: the revoked-token law: mint a throwaway through the API,
        #     revoke it (MAIN adaptation 3: POST /api/agents/revoke
        #     {tokenId}), then its write refuses 401 naming the rule; its
        #     log is the honest empty list.
        s, b, _ = req("POST", "/api/agents", cookie=tok_owner,
                      payload={"projectId": CV_ID, "agentName": REVOKE_AGENT, "scopes": ALL_SCOPES})
        d = js(b) or {}
        t_r = str(d.get("token", ""))
        id_r = token_id_by_raw(t_r) if t_r else ""
        s, b, _ = req("POST", "/api/agents/revoke", cookie=tok_owner, payload={"tokenId": id_r})
        revoke_ok = s == 200 and (js(b) or {}).get("ok") is True
        s, b, _ = req("POST", "/api/agent/note", bearer=t_r,
                      payload={"slug": CV_SLUG, "milestone_id": msn_a, "note": "post-revocation probe"})
        revoked_refused = s == 401 and "revoked" in (js(b) or {}).get("error", "").lower()
        db = sqlite3.connect(f"file:{DB_COPY}?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        rrow = db.execute("SELECT revoked_at FROM agent_tokens WHERE id = ?", (id_r,)).fetchone()
        db.close()
        s, b, _ = req("GET", f"/api/account/agents/{id_r}/log", cookie=tok_owner)
        empty_log = s == 200 and (js(b) or {}).get("writes") == []
        check("15 revoked-token law: mint -> revoke 200 (history intact) -> write 401 'Agent token revoked.' -> honest empty log",
              revoke_ok and revoked_refused and rrow is not None and rrow["revoked_at"] and empty_log,
              f"revoke={revoke_ok} refusal={revoked_refused}")

        # 16: list_milestones serves the second project's wiring: 3 spine
        #     stations (A delivered, B failed, C delivered), each carrying
        #     its close proof, note histories honest, author badge = the
        #     agent name.
        s, data = list_milestones(sid, CV_SLUG)
        stations = (data or {}).get("stations") or []
        by_id = {st.get("id"): st for st in stations}
        a, bb, c = by_id.get(msn_a), by_id.get(msn_b), by_id.get(msn_c)
        check("16 list_milestones(comfyui-video-ui): 3 spine stations - states/proofs/notes/author honest",
              s == 200 and len(stations) == 3 and (data or {}).get("source") is None
              and a and a["state"] == "delivered" and len(a.get("notes") or []) == 2
              and a.get("receipts") and a["receipts"][0]["ref"].endswith("7aa1053")
              and bb and bb["state"] == "failed" and len(bb.get("notes") or []) == 1
              and c and c["state"] == "delivered" and len(c.get("notes") or []) == 2
              and all(st.get("mark") == "proposal" and st.get("record", {}).get("source") == "agent-spine"
                      for st in stations))

        # 17: ONE SOURCE regression while the second project is wired:
        #     compute-fund's ledger stations == an independent parse of
        #     docs/MILESTONES.md (the step-6 shared-data laws hold on the
        #     first project at the same time).
        s, data_cf = list_milestones(sid, CF_SLUG)
        served_cf = (data_cf or {}).get("stations") or []
        expected_rows = py_parse_ledger(open(LEDGER_REAL, encoding="utf-8").read())
        check("17 ONE SOURCE (real corpus): compute-fund served stations == independent ledger parse while the second project is wired",
              s == 200 and len(served_cf) == len(expected_rows)
              and [st.get("id") for st in served_cf] == [r["id"] for r in expected_rows],
              f"served={len(served_cf)} parsed={len(expected_rows)}")

        # 18: the cards route regression on the second project.
        s, b, _ = req("GET", f"/api/milestones/{CV_SLUG}")
        check("18 /api/milestones/comfyui-video-ui regression: 200", s == 200, f"http {s}")

        # 19: the tracked DB was NEVER opened by this run (size+mtime law).
        real_stat_after = os.stat(DB_REAL)
        check("19 tracked DB untouched: size+mtime identical across the run",
              real_stat_after.st_size == real_stat_before.st_size
              and real_stat_after.st_mtime == real_stat_before.st_mtime,
              f"{real_stat_before.st_size}->{real_stat_after.st_size}")
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)],
                       capture_output=True)
        time.sleep(1.5)
        # Windows locks make the first delete attempt silently fail (the
        # step-5 harness note): retry once after a short sleep.
        for _attempt in range(2):
            for p in (DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal", SERVER_LOG):
                try:
                    os.remove(p)
                except OSError:
                    pass
            if not any(os.path.exists(p) for p in
                       (DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal", SERVER_LOG)):
                break
            time.sleep(1.5)

    # 20: no leftovers on disk (the cleanup law, stated as a check).
    leftovers = [p for p in (DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal", SERVER_LOG)
                 if os.path.exists(p)]
    check("20 no leftovers on disk: copy + sidecars + server log deleted", not leftovers,
          str(leftovers))

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"\n{passed}/{len(RESULTS)} checks passed - "
          + ("ALL PASS" if passed == len(RESULTS) else "FAILURES PRESENT"))
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
