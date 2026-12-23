"""CF-S13 step 3 (MCP server + read tools) scripted e2e
(Quinn, 2026-12-22, ported to the MAIN tree from sandbox quinn/run-2026-12-21,
harness commit 2f81ac3; the sandbox harness passed 28/28 first run there).

MCP spec of record: docs/SPECS/MCP-SPEC-COMPUTE-FUND.md sections 3/5 +
section 8 build order step 3: MCP server app/app/api/mcp/route.ts +
lib/mcp-tools.ts - Streamable HTTP JSON-RPC + the four READ tools live
first (search_projects / get_project / list_milestones / search_open_data).
Protocol laws verified against modelcontextprotocol.io 2026-12-22
(revision 2025-11-25 current).

Runs against a THROWAWAY copy of compute-fund.db (server pointed at it via
CF_DB_PATH) on port 3117 - the tracked DB is never touched by the server,
and the copy (+ any -shm/-wal sidecars) is deleted at the end. Idempotent:
the seed deletes previous e2e rows (fixed ids) before inserting.

Server mode (E2E_SERVER_MODE, default "dev"): same contract as the P2-09 /
step-1 / step-2 harness - "start" (npx next start) is read-only on .next,
so the e2e coexists with the 3115 review instance (the .next-conflict law).

Fixtures:
  P1 e2e-ag3-main    - CLAIMED, roadmap_source=docs/MILESTONES.md, category
                       gaming/recomp ports, tags [simulation, retro]
  P2 e2e-ag3-hidden  - takedown-hidden (hidden_at set) -> get_project 404 law
  P3 e2e-ag3-spine   - UNCLAIMED, no ledger; two agent-spine stations seeded
                       directly (community-proposal birth; claimed->closed
                       ->noted history with proof + work notes)
  search_queries: two hot rows (same q, hits aggregate to 2) + one zero row.

READ tools are public by law - NO auth is used anywhere in this harness.

Checks (29 numbered laws in 28 check entries - 18/19 share one entry):
  1  server up on :3117
  2  warmup: GET /api/milestones/<P1> 200 (lazy DB init + drift on the copy)
  3  GET /api/mcp -> 200 server metadata (name, versions, tools capability)
  4  initialize (2025-11-25) -> 200, version echoed, Mcp-Session-Id assigned
  5  initialize with an unsupported version -> falls back to ours (law)
  6  notifications/initialized with session -> 202, empty body
  7  tools/list -> the 4 read tools present, schemas + required fields
     (step 4 added 4 WRITE tools - the 8-tool law lives in the step-4 harness)
  8  tools/list WITHOUT session header        -> 400 (session law)
  9  tools/list with an unknown session id    -> 404 (terminated-session law)
 10  MCP-Protocol-Version unsupported header  -> 400 (version-header law)
 11  search_projects happy path (no auth)     -> P1 found, ranked first
 12  category-signal law: real cat filters; fake cat refused (named)
 13  subcategory law: fake sub refused; real sub passes
 14  tag filter: matching tag keeps the row; absent tag = honest empty
 15  limit law: 51 refused (names 50); limit 1 applied
 16  search_projects without q                -> refused (names q)
 17  get_project full payload (story/roadmap/receipts/cfr/claimed/links)
 18  get_project on the hidden row            -> 'Unknown project.' (404 law)
 19  get_project unknown slug                 -> 'Unknown project.'
 20  list_milestones ledger stations == the parsed ledger row count
     (dynamic law: served from canonical data at request time)
 21  list_milestones spine stations: community-proposal + delivered with
     the close proof ref and the note history
 22  list_milestones unknown slug             -> honest empty payload
 23  search_open_data hot/zero feeds + q substring filter
 24  search_open_data bad kind                -> refused (names hot/zero)
 25  tools/call unknown tool                  -> JSON-RPC error -32602
 26  parse error -32700; batch array -32600; unknown method -32601
 27  DELETE terminates the session; the dead session then 404s
 28  regression: /api/milestones + /api/pubproj still 200 (both surfaces)
 29  tracked compute-fund.db untouched (size + mtime identical)

Usage: E2E_SERVER_MODE=start python scripts/e2e-cf-s13-step3-mcp.py
Exit code: 0 = all checks pass, 1 = at least one FAIL.
"""
import json
import os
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
DB_COPY = os.path.join(APP, "cf-e2e-cfs13s3.db")
PORT = 3117
BASE_URL = f"http://127.0.0.1:{PORT}"
SERVER_MODE = os.environ.get("E2E_SERVER_MODE", "dev").strip().lower()

U_OWNER = "u_e2e_ag3_owner"
P1_ID = "prj_e2e_ag3_main"
P1_SLUG = "e2e-ag3-main"
P2_ID = "prj_e2e_ag3_hidden"
P2_SLUG = "e2e-ag3-hidden"
P3_ID = "prj_e2e_ag3_spine"
P3_SLUG = "e2e-ag3-spine"
MSN1 = "msn_e2e_ag3_proposed"
MSN2 = "msn_e2e_ag3_delivered"
PROOF_URL = "https://github.com/commonweavelabs-crypto/compute-fund/commit/e2e000000000000000000000000000000000000"
P1_STORY = "e2e step-3 story: the MCP read tools mirror the public surfaces."
P1_ROADMAP = "e2e step-3 roadmap: claim, then close."

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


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


def http_req(method, url, headers=None, raw_body=None, timeout=60):
    data = raw_body.encode() if raw_body is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    for k, v in (headers or {}).items():
        r.add_header(k, v)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace"), dict(resp.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), dict(e.headers)


def mcp_post(message=None, session=None, extra_headers=None, raw_body=None):
    """POST one JSON-RPC message to /api/mcp (or a raw body)."""
    headers = {"Content-Type": "application/json"}
    if session:
        headers["Mcp-Session-Id"] = session
    if extra_headers:
        headers.update(extra_headers)
    if raw_body is not None:
        return http_req("POST", BASE_URL + "/api/mcp", headers=headers, raw_body=raw_body)
    return http_req("POST", BASE_URL + "/api/mcp", headers=headers,
                    raw_body=json.dumps(message) if message is not None else "")


def mcp_delete(session):
    headers = {"Mcp-Session-Id": session} if session else {}
    return http_req("DELETE", BASE_URL + "/api/mcp", headers=headers)


def new_session(protocol_version="2025-11-25"):
    s, b, h = mcp_post({
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {
            "protocolVersion": protocol_version, "capabilities": {},
            "clientInfo": {"name": "e2e-cf-s13-step3", "version": "0.0.0"},
        },
    })
    return s, js(b) or {}, hdr(h, "mcp-session-id")


def tool_call(session, name, arguments, req_id=2):
    s, b, _ = mcp_post(
        {"jsonrpc": "2.0", "id": req_id, "method": "tools/call",
         "params": {"name": name, "arguments": arguments}},
        session=session,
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


def ledger_row_count():
    """The SAME parse rules lib/milestones.ts parseMilestoneLedger uses."""
    n = 0
    with open(os.path.join(ROOT, "docs", "MILESTONES.md"), encoding="utf-8") as f:
        for line in f.read().split("\n"):
            line = line.rstrip("\r")
            if not line.startswith("| ") or line.startswith("| ID ") or line.startswith("|---"):
                continue
            cells = [c.strip() for c in line.split("|")[1:-1]]
            if len(cells) < 5:
                continue
            if not cells[0] or not cells[1]:
                continue
            n += 1
    return n


def free_cfq_ids(db, start=99910, n=3):
    """Deterministic-enough fixture ids: scan up from `start` past any
    cfq_id already in the copied DB (the tracked corpus is 1800+ rows deep;
    a fixed guess collided - caught by the first run, recorded in the runlog)."""
    used = {r[0] for r in db.execute("SELECT cfq_id FROM projects WHERE cfq_id LIKE 'CFQ-2026-999%'").fetchall()}
    out = []
    i = start
    while len(out) < n:
        cand = f"CFQ-2026-{i}"
        if cand not in used:
            out.append(cand)
        i += 1
    return out


def seed(db):
    """Idempotent seed: clear previous e2e rows (fixed ids), insert the
    fixtures. schema.sql is applied first - exactly what the server's lazy
    init does; CREATE TABLE IF NOT EXISTS is idempotent."""
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("PRAGMA busy_timeout = 5000")
    cfq1, cfq2, cfq3 = free_cfq_ids(db)
    # search_queries is created lazily by lib/discover.ts on the first
    # logged search; the seed creates it the same way (idempotent).
    db.execute("CREATE TABLE IF NOT EXISTS search_queries (at TEXT NOT NULL, q TEXT NOT NULL, n_results INTEGER NOT NULL)")
    for t in ("milestone_transitions", "milestones"):
        db.execute(f"DELETE FROM {t} WHERE project_id IN (?, ?, ?)", (P1_ID, P2_ID, P3_ID))
    db.execute("DELETE FROM receipts WHERE project_id IN (?, ?, ?)", (P1_ID, P2_ID, P3_ID))
    db.execute("DELETE FROM events WHERE project_id IN (?, ?, ?)", (P1_ID, P2_ID, P3_ID))
    db.execute("DELETE FROM agent_tokens WHERE project_id IN (?, ?, ?)", (P1_ID, P2_ID, P3_ID))
    db.execute("DELETE FROM projects WHERE id IN (?, ?, ?)", (P1_ID, P2_ID, P3_ID))
    db.execute("DELETE FROM users WHERE id = ?", (U_OWNER,))
    db.execute("DELETE FROM search_queries WHERE q LIKE 'e2e mcp %'")
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, role) VALUES (?, ?, ?, ?, ?)",
               (U_OWNER, "e2e-ag3-owner@test.local", "x", "E2E MCP Owner", "user"))
    cols = {c[1] for c in db.execute("PRAGMA table_info(projects)").fetchall()}
    fixtures = (
        (P1_ID, P1_SLUG, 1, "E2E MCP main project",
         "e2e step 3: MCP read tools - main board project",
         {"category": "gaming", "subcategory": "recomp ports",
          "tags": '["simulation","retro"]', "story": P1_STORY, "roadmap": P1_ROADMAP,
          "roadmap_source": "docs/MILESTONES.md"}),
        (P2_ID, P2_SLUG, 0, "E2E MCP hidden project",
         "e2e: takedown-hidden row", {"category": "commons", "tags": '["hidden"]'}),
        (P3_ID, P3_SLUG, 0, "E2E MCP spine project",
         "e2e: agent-spine stations", {"category": "tools", "tags": '["testing"]'}),
    )
    for pid, slug, claimed, name, one_liner, extra in fixtures:
        values = {
            "id": pid, "cfq_id": {P1_ID: cfq1, P2_ID: cfq2, P3_ID: cfq3}[pid],
            "owner_id": U_OWNER, "slug": slug, "name": name, "one_liner": one_liner,
            "question": "Given the e2e corpus, do the step-3 read tools mirror the public surfaces?",
            "data_inputs": "e2e placeholder", "method": '["qwen3:8b"]',
            "deliverable": "four MCP read tools on one Streamable HTTP endpoint",
            "done_criteria": "29 scripted checks pass verbatim",
            "review_process": "e2e placeholder", "budget_credits": 100,
            "deadline": "2027-06-30", "assumptions": "e2e placeholder",
            "status": "active",
        }
        values.update(extra)
        if "claimed" in cols:
            values["claimed"] = claimed
        if pid == P2_ID:
            values["hidden_at"] = now_iso()  # the takedown-hidden fixture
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
    # The agent-spine stations (P3): seeded directly - they are READ fixtures
    # for list_milestones, and the step-2 write API needs live tokens this
    # read-only harness deliberately does not use.
    ts0 = now_iso()
    db.execute(
        "INSERT INTO milestones (id, project_id, title, intent, question_list, budget_claimed,"
        " done_criteria, falsified_by, mark, author_token_id, author_user_id, author_agent_name, created_at)"
        " VALUES (?, ?, ?, ?, '[]', 0, ?, NULL, 'proposal', NULL, ?, 'e2e-reader', ?)",
        (MSN1, P3_ID, "e2e: community-proposed station", "e2e: the open-gates state",
         "e2e: the station answers community-proposal", U_OWNER, ts0),
    )
    db.execute(
        "INSERT INTO milestone_transitions (id, milestone_id, project_id, transition, from_state,"
        " to_state, agent_token_id, author_user_id, author_agent_name, ts)"
        " VALUES (?, ?, ?, 'proposed', NULL, 'community-proposal', NULL, ?, 'e2e-reader', ?)",
        ("mtr_e2e_ag3_1", MSN1, P3_ID, U_OWNER, ts0),
    )
    db.execute(
        "INSERT INTO milestones (id, project_id, title, intent, question_list, budget_claimed,"
        " done_criteria, falsified_by, mark, author_token_id, author_user_id, author_agent_name, created_at)"
        " VALUES (?, ?, ?, ?, '[]', 5, ?, NULL, NULL, NULL, ?, 'e2e-worker', ?)",
        (MSN2, P3_ID, "e2e: delivered station", "e2e: the closed-with-proof state",
         "e2e: the station answers delivered with its proof ref", U_OWNER, ts0),
    )
    db.execute(
        "INSERT INTO milestone_transitions (id, milestone_id, project_id, transition, from_state,"
        " to_state, agent_token_id, author_user_id, author_agent_name, ts)"
        " VALUES (?, ?, ?, 'claimed', 'planned', 'claimed', NULL, ?, 'e2e-worker', ?)",
        ("mtr_e2e_ag3_2", MSN2, P3_ID, U_OWNER, ts0),
    )
    db.execute(
        "INSERT INTO milestone_transitions (id, milestone_id, project_id, transition, from_state,"
        " to_state, agent_token_id, author_user_id, author_agent_name, proof_url, work_notes, note,"
        " outcome, ts)"
        " VALUES (?, ?, ?, 'closed', 'claimed', 'delivered', NULL, ?, 'e2e-worker', ?, 'e2e work notes',"
        " NULL, 'delivered', ?)",
        ("mtr_e2e_ag3_3", MSN2, P3_ID, U_OWNER, PROOF_URL, ts0),
    )
    db.execute(
        "INSERT INTO milestone_transitions (id, milestone_id, project_id, transition, from_state,"
        " to_state, agent_token_id, author_user_id, author_agent_name, note, ts)"
        " VALUES (?, ?, ?, 'noted', 'delivered', 'delivered', NULL, ?, 'e2e-writer', 'e2e note row', ?)",
        ("mtr_e2e_ag3_4", MSN2, P3_ID, U_OWNER, ts0),
    )
    # Open-data signals: two hot rows sharing one q (GROUP BY aggregates them
    # to hits=2) + one zero-result row.
    ts_now = now_iso()
    db.execute("INSERT INTO search_queries (at, q, n_results) VALUES (?, 'e2e mcp hot query', 5)", (ts_now,))
    db.execute("INSERT INTO search_queries (at, q, n_results) VALUES (?, 'e2e mcp hot query', 3)", (ts_now,))
    db.execute("INSERT INTO search_queries (at, q, n_results) VALUES (?, 'e2e mcp zero query', 0)", (ts_now,))
    db.commit()


def main():
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    real_stat_before = os.stat(DB_REAL)  # check 29 baseline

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

        # Warm the server's lazy DB init: the homepage may be prerendered and
        # never call getDb(), so the drift migrations have not run yet.
        s_warm, _, _ = http_req("GET", BASE_URL + f"/api/milestones/{P1_SLUG}")
        check("2 warmup: GET /api/milestones (lazy init + drift on the copy)", s_warm == 200, f"status={s_warm}")

        # 3: GET = server metadata (the design of record; step 4 added the
        # four WRITE tools - the read tools must still be listed; the full
        # 8-tool law lives in scripts/e2e-cf-s13-step4-writes.py)
        s, b, _ = http_req("GET", BASE_URL + "/api/mcp")
        meta = js(b) or {}
        check("3 GET /api/mcp -> server metadata (name, versions, tools capability; read tools present)",
              s == 200 and meta.get("name") == "computefund-mcp"
              and "2025-11-25" in (meta.get("supportedProtocolVersions") or [])
              and (meta.get("capabilities") or {}).get("tools") is not None
              and meta.get("transport") == "streamable-http"
              and {"search_projects", "get_project", "list_milestones", "search_open_data"} <= set(meta.get("tools") or []),
              f"status={s} name={meta.get('name')}")

        # 4: initialize negotiates + assigns a session
        s, d, sid = new_session("2025-11-25")
        res = d.get("result") or {}
        check("4 initialize -> version echoed + Mcp-Session-Id assigned",
              s == 200 and res.get("protocolVersion") == "2025-11-25"
              and (res.get("serverInfo") or {}).get("name") == "computefund-mcp"
              and bool(sid),
              f"status={s} sid={'yes' if sid else 'no'}")
        if not sid:
            print("FATAL: no session id - the rest of the harness cannot run")
            return 1

        # 5: unsupported requested version -> the server's own (negotiation law)
        s2, d2, _ = new_session("2020-01-01")
        check("5 initialize unsupported version -> falls back to the server's latest",
              s2 == 200 and (d2.get("result") or {}).get("protocolVersion") == "2025-11-25",
              f"status={s2}")

        # 6: notification -> 202, empty body
        s, b, _ = mcp_post({"jsonrpc": "2.0", "method": "notifications/initialized"}, session=sid)
        check("6 notifications/initialized -> 202 empty body", s == 202 and b.strip() == "", f"status={s}")

        # 7: tools/list -> the four read tools present (step 4 added the four
        # WRITE tools - the 8-tool law is scripts/e2e-cf-s13-step4-writes.py's;
        # this harness's law: the READ tools are still served with schemas)
        s, b, _ = mcp_post({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, session=sid)
        d = js(b) or {}
        tools = (d.get("result") or {}).get("tools") or []
        names = sorted(t.get("name", "") for t in tools)
        by_name = {t.get("name"): t for t in tools}
        sp_schema = (by_name.get("search_projects") or {}).get("inputSchema") or {}
        od_schema = (by_name.get("search_open_data") or {}).get("inputSchema") or {}
        check("7 tools/list -> the 4 read tools present with schemas + required fields (step 4: 8 total)",
              s == 200
              and all(n in names for n in ["get_project", "list_milestones", "search_open_data", "search_projects"])
              and all(t.get("description") and t.get("inputSchema") for t in tools)
              and sp_schema.get("required") == ["q"]
              and ((od_schema.get("properties") or {}).get("kind") or {}).get("enum") == ["hot", "zero"],
              f"status={s} names={names}")

        # 8/9/10: session + version-header laws
        s, _, _ = mcp_post({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
        check("8 tools/list WITHOUT session header -> 400", s == 400, f"status={s}")
        s, _, _ = mcp_post({"jsonrpc": "2.0", "id": 3, "method": "tools/list"}, session="mcp_e2e_no_such_session")
        check("9 tools/list with an unknown session id -> 404", s == 404, f"status={s}")
        s, _, _ = mcp_post({"jsonrpc": "2.0", "id": 3, "method": "tools/list"}, session=sid,
                           extra_headers={"MCP-Protocol-Version": "2020-01-01"})
        check("10 unsupported MCP-Protocol-Version header -> 400", s == 400, f"status={s}")

        # 11: search_projects happy path - PUBLIC (no auth anywhere)
        s, d = tool_call(sid, "search_projects", {"q": "e2e mcp main"})
        err, data = tool_payload(d)
        results = (data or {}).get("results") or []
        slugs = [r.get("slug") for r in results]
        check("11 search_projects (no auth) -> P1 found, ranked first (name hit)",
              s == 200 and not err and P1_SLUG in slugs and (slugs[0] == P1_SLUG if slugs else False),
              f"status={s} err={err} first={slugs[0] if slugs else None}")

        # 12: category-signal law
        s, d = tool_call(sid, "search_projects", {"q": "e2e", "category": "gaming"})
        err, data = tool_payload(d)
        cats = [r.get("category") for r in ((data or {}).get("results") or [])]
        s2, d2 = tool_call(sid, "search_projects", {"q": "e2e", "category": "nope-not-real"})
        err2, text2 = tool_payload(d2)
        check("12 category law: real cat filters; fake cat refused (named)",
              not err and cats and all(c == "gaming" for c in cats)
              and err2 and "category" in text2 and "nope-not-real" in text2,
              f"cats={cats} refused={'category' in text2}")

        # 13: subcategory law
        s, d = tool_call(sid, "search_projects", {"q": "e2e", "category": "gaming", "subcategory": "not-a-sub"})
        err, text = tool_payload(d)
        s2, d2 = tool_call(sid, "search_projects", {"q": "e2e", "category": "gaming", "subcategory": "recomp ports"})
        err2, data2 = tool_payload(d2)
        slugs2 = [r.get("slug") for r in ((data2 or {}).get("results") or [])]
        check("13 subcategory law: fake sub refused; real sub passes",
              err and "subcategory" in text and not err2 and P1_SLUG in slugs2,
              f"refused={'subcategory' in text} passed={P1_SLUG in slugs2}")

        # 14: tag filter
        s, d = tool_call(sid, "search_projects", {"q": "e2e", "tag": "simulation"})
        _, data = tool_payload(d)
        slugs_m = [r.get("slug") for r in ((data or {}).get("results") or [])]
        s, d = tool_call(sid, "search_projects", {"q": "e2e", "tag": "no-such-tag-e2e"})
        _, data = tool_payload(d)
        slugs_z = [r.get("slug") for r in ((data or {}).get("results") or [])]
        check("14 tag filter: matching tag keeps the row; absent tag = honest empty",
              P1_SLUG in slugs_m and slugs_z == [],
              f"match={P1_SLUG in slugs_m} empty={slugs_z == []}")

        # 15: limit law
        s, d = tool_call(sid, "search_projects", {"q": "e2e", "limit": 51})
        err, text = tool_payload(d)
        s, d = tool_call(sid, "search_projects", {"q": "e2e", "limit": 1})
        _, data = tool_payload(d)
        n1 = len((data or {}).get("results") or [])
        check("15 limit law: 51 refused (names 50); limit 1 applied",
              err and "limit" in text and "50" in text and n1 <= 1,
              f"refused={'limit' in text} n1={n1}")

        # 16: q required
        s, d = tool_call(sid, "search_projects", {"category": "gaming"})
        err, text = tool_payload(d)
        check("16 search_projects without q -> refused (names q)", err and "q:" in text, f"text={text[:60]}")

        # 17: get_project full payload
        s, d = tool_call(sid, "get_project", {"slug": P1_SLUG})
        err, data = tool_payload(d)
        data = data or {}
        check("17 get_project -> full payload (story, roadmap, receipts, cfr, claimed, links)",
              not err and data.get("name") == "E2E MCP main project"
              and data.get("story") == P1_STORY and data.get("roadmap") == P1_ROADMAP
              and isinstance(data.get("receipts"), list)
              and isinstance(data.get("cfr"), dict) and isinstance(data.get("cfr", {}).get("seed"), (int, float))
              and data.get("claimed") is True and isinstance(data.get("links"), list),
              f"status={s} err={err}")

        # 18/19: the 404 law
        s, d = tool_call(sid, "get_project", {"slug": P2_SLUG})
        err18, text18 = tool_payload(d)
        s, d = tool_call(sid, "get_project", {"slug": "e2e-ag3-does-not-exist"})
        err19, text19 = tool_payload(d)
        check("18/19 get_project hidden + unknown -> 'Unknown project.' (404 law)",
              err18 and text18 == "Unknown project." and err19 and text19 == "Unknown project.",
              f"hidden={text18!r} unknown={text19!r}")

        # 20: list_milestones - the dynamic law
        expected = ledger_row_count()
        s, d = tool_call(sid, "list_milestones", {"slug": P1_SLUG})
        err, data = tool_payload(d)
        data = data or {}
        stations = data.get("stations") or []
        counts = data.get("counts") or {}
        check("20 list_milestones ledger stations == parsed ledger rows (dynamic law)",
              not err and data.get("source") == "docs/MILESTONES.md"
              and len(stations) == expected and counts.get("delivered", 0) >= 1,
              f"stations={len(stations)} expected={expected} delivered={counts.get('delivered')}")

        # 21: list_milestones - the agent-spine stations
        s, d = tool_call(sid, "list_milestones", {"slug": P3_SLUG})
        err, data = tool_payload(d)
        stations = {st.get("id"): st for st in ((data or {}).get("stations") or [])}
        m1 = stations.get(MSN1) or {}
        m2 = stations.get(MSN2) or {}
        check("21 list_milestones spine: community-proposal + delivered (proof ref + notes)",
              not err and m1.get("state") == "community-proposal" and m1.get("mark") == "proposal"
              and m2.get("state") == "delivered"
              and (m2.get("receipts") or [{}])[0].get("ref") == PROOF_URL
              and len(m2.get("notes") or []) >= 1
              and (m2.get("record") or {}).get("source") == "agent-spine",
              f"m1={m1.get('state')} m2={m2.get('state')} proofs={len(m2.get('receipts') or [])} notes={len(m2.get('notes') or [])}")

        # 22: honest empty for an unknown slug
        s, d = tool_call(sid, "list_milestones", {"slug": "e2e-ag3-nope"})
        err, data = tool_payload(d)
        check("22 list_milestones unknown slug -> honest empty payload",
              not err and (data or {}).get("stations") == [] and (data or {}).get("source") is None,
              f"status={s} err={err}")

        # 23: open-data feeds
        s, d = tool_call(sid, "search_open_data", {"kind": "hot"})
        _, data = tool_payload(d)
        hot_rows = {r.get("q"): r.get("hits") for r in ((data or {}).get("rows") or [])}
        s, d = tool_call(sid, "search_open_data", {"kind": "zero"})
        _, data = tool_payload(d)
        zero_rows = {r.get("q"): r.get("hits") for r in ((data or {}).get("rows") or [])}
        s, d = tool_call(sid, "search_open_data", {"kind": "hot", "q": "hot"})
        _, data = tool_payload(d)
        filt = [r.get("q") for r in ((data or {}).get("rows") or [])]
        check("23 search_open_data hot/zero feeds + q filter",
              hot_rows.get("e2e mcp hot query", 0) >= 2
              and "e2e mcp zero query" in zero_rows
              and all("hot" in q.lower() for q in filt) and "e2e mcp hot query" in filt,
              f"hot={hot_rows.get('e2e mcp hot query')} zero={'e2e mcp zero query' in zero_rows} filt={filt}")

        # 24: bad kind refused
        s, d = tool_call(sid, "search_open_data", {"kind": "warm"})
        err, text = tool_payload(d)
        check("24 search_open_data bad kind -> refused (names hot/zero)",
              err and "hot" in text and "zero" in text, f"text={text[:60]}")

        # 25: unknown tool -> JSON-RPC error
        s, d = tool_call(sid, "no_such_tool", {})
        check("25 tools/call unknown tool -> JSON-RPC error -32602",
              s == 200 and (d.get("error") or {}).get("code") == -32602,
              f"status={s} code={(d.get('error') or {}).get('code')}")

        # 26: parse error, batch, unknown method
        s, b, _ = mcp_post(raw_body="{not json")
        d_parse = js(b) or {}
        s2, b2, _ = mcp_post(raw_body=json.dumps([{"jsonrpc": "2.0", "id": 1, "method": "ping"}]))
        d_batch = js(b2) or {}
        s3, b3, _ = mcp_post({"jsonrpc": "2.0", "id": 9, "method": "bogus/method"}, session=sid)
        d_method = js(b3) or {}
        check("26 parse -32700; batch -32600; unknown method -32601",
              (d_parse.get("error") or {}).get("code") == -32700
              and (d_batch.get("error") or {}).get("code") == -32600
              and (d_method.get("error") or {}).get("code") == -32601,
              f"parse={(d_parse.get('error') or {}).get('code')} batch={(d_batch.get('error') or {}).get('code')} method={(d_method.get('error') or {}).get('code')}")

        # 27: DELETE terminates the session; the dead session 404s
        s_del, _, _ = mcp_delete(sid)
        s_after, _, _ = mcp_post({"jsonrpc": "2.0", "id": 4, "method": "tools/list"}, session=sid)
        check("27 DELETE terminates the session; the dead session 404s",
              s_del == 200 and s_after == 404, f"delete={s_del} after={s_after}")

        # 28: regression - the existing surfaces over the migrated schema
        s1, _, _ = http_req("GET", BASE_URL + f"/api/milestones/{P1_SLUG}")
        s2, _, _ = http_req("GET", BASE_URL + f"/api/pubproj/{P1_SLUG}")
        check("28 regression: /api/milestones + /api/pubproj still 200", s1 == 200 and s2 == 200,
              f"{s1}/{s2}")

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