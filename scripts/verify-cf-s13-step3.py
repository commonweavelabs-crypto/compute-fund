"""CF-S13 step 3 (MCP server + read tools) VERIFICATION script
(Quinn, 2026-12-23, ported to the MAIN tree from sandbox quinn/run-2026-12-21,
build commit 6214fe9; the sandbox harness passed 11/11 first run there).

The checklist gate for the step-3 build commit: hit /api/mcp on the DEV
server (port 3117) with the JSON-RPC initialize + tools/list handshake,
assert the FOUR READ tools are served (search_projects / get_project /
list_milestones / search_open_data - MCP spec of record
docs/SPECS/MCP-SPEC-COMPUTE-FUND.md section 3), smoke-call each one
(public, no token - read tools are public by law), and prove the tracked
DB was never opened. (Step 4 added the four WRITE tools - the read tools'
law is unchanged; the full 8-tool law lives in the step-4 harness.)

The FULL 29-check behavioral gate is scripts/e2e-cf-s13-step3-mcp.py;
this script is the compact verification the build commit ships with.

Runs against a THROWAWAY copy of compute-fund.db (server pointed at it via
CF_DB_PATH) - the tracked DB is never touched, and the copy (+ any
-shm/-wal sidecars) is deleted at the end. No seeding: the read tools are
exercised against the copied real corpus (fixtures are chosen from it at
runtime).

Usage: python scripts/verify-cf-s13-step3.py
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

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
DB_REAL = os.path.join(APP, "compute-fund.db")
DB_COPY = os.path.join(APP, "cf-verify-cfs13s3.db")
PORT = 3117
BASE_URL = f"http://127.0.0.1:{PORT}"
READ_TOOLS = ["get_project", "list_milestones", "search_open_data", "search_projects"]

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))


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


def mcp_post(message=None, session=None, raw_body=None):
    headers = {"Content-Type": "application/json"}
    if session:
        headers["Mcp-Session-Id"] = session
    if raw_body is not None:
        return http_req("POST", BASE_URL + "/api/mcp", headers=headers, raw_body=raw_body)
    return http_req("POST", BASE_URL + "/api/mcp", headers=headers,
                    raw_body=json.dumps(message) if message is not None else "")


def new_session(protocol_version="2025-11-25"):
    s, b, h = mcp_post({
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {
            "protocolVersion": protocol_version, "capabilities": {},
            "clientInfo": {"name": "verify-cf-s13-step3", "version": "0.0.0"},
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


def pick_fixture(db):
    """A real corpus row to exercise the tools against: prefer one with a
    roadmap_source (list_milestones then serves ledger stations), else any
    active, non-hidden, non-e2e project."""
    q = ("SELECT slug, name FROM projects WHERE status = 'active' "
         "AND (hidden_at IS NULL OR hidden_at = '') AND slug NOT LIKE 'e2e-%' "
         "AND roadmap_source IS NOT NULL ORDER BY created_at DESC LIMIT 1")
    row = db.execute(q).fetchone()
    if row is None:
        q = ("SELECT slug, name FROM projects WHERE status = 'active' "
             "AND (hidden_at IS NULL OR hidden_at = '') AND slug NOT LIKE 'e2e-%' "
             "ORDER BY created_at DESC LIMIT 1")
        row = db.execute(q).fetchone()
    return (row["slug"], row["name"]) if row else (None, None)


def main():
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    real_stat_before = os.stat(DB_REAL)  # final-check baseline

    shutil.copyfile(DB_REAL, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    db.row_factory = sqlite3.Row
    fixture_slug, fixture_name = pick_fixture(db)
    db.close()
    if not fixture_slug:
        print("FATAL: no active corpus row found in the DB copy to exercise the tools")
        os.remove(DB_COPY)
        return 1
    # A guaranteed-hit query token: the project's own name (the tool's q max
    # is 80 characters; the name-hit outranks every other rank).
    q_token = str(fixture_name)[:60]
    print(f"fixture: {fixture_slug} ({fixture_name!r}); query token: {q_token!r}")

    server = subprocess.Popen(
        f"npm run dev -- -p {PORT}",
        shell=True, cwd=APP,
        env={**os.environ, "CF_DB_PATH": DB_COPY},
        stdout=open(os.path.join(ROOT, "verify-3117.log"), "w"),
        stderr=subprocess.STDOUT,
    )
    try:
        # 1: server up (dev compiles /api/mcp on first hit - poll it directly,
        #    which also warms the route).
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

        # 2: GET = server metadata carrying the four tool names (step 4 added
        # the four WRITE tools - the read tools' names must still be there;
        # the full 8-tool law lives in the step-4 harness)
        s, b, _ = http_req("GET", BASE_URL + "/api/mcp")
        meta = js(b) or {}
        check("2 GET /api/mcp -> server metadata (name, transport, read tools present)",
              s == 200 and meta.get("name") == "computefund-mcp"
              and meta.get("transport") == "streamable-http"
              and set(READ_TOOLS) <= set(meta.get("tools") or []),
              f"status={s} tools={meta.get('tools')}")

        # 3: initialize -> version echoed + session assigned
        s, d, sid = new_session("2025-11-25")
        res = d.get("result") or {}
        check("3 initialize -> 200, protocolVersion echoed, Mcp-Session-Id assigned",
              s == 200 and res.get("protocolVersion") == "2025-11-25"
              and (res.get("serverInfo") or {}).get("name") == "computefund-mcp"
              and bool(sid),
              f"status={s} sid={'yes' if sid else 'no'}")
        if not sid:
            print("FATAL: no session id - the rest cannot run")
            return 1

        # 4: unsupported requested version -> the server's own (negotiation law)
        s2, d2, _ = new_session("2020-01-01")
        check("4 initialize unsupported version -> falls back to the server's latest",
              s2 == 200 and (d2.get("result") or {}).get("protocolVersion") == "2025-11-25",
              f"status={s2}")

        # 5: tools/list -> the four read tools present, schemas + required
        # fields (step 4 added 4 WRITE tools - presence, not exclusion)
        s, b, _ = mcp_post({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, session=sid)
        d = js(b) or {}
        tools = (d.get("result") or {}).get("tools") or []
        names = sorted(t.get("name", "") for t in tools)
        by_name = {t.get("name"): t for t in tools}
        sp = (by_name.get("search_projects") or {}).get("inputSchema") or {}
        od = (by_name.get("search_open_data") or {}).get("inputSchema") or {}
        check("5 tools/list -> the 4 read tools present with schemas + required fields (step 4: 8 total)",
              s == 200 and all(n in names for n in READ_TOOLS)
              and all(t.get("description") and t.get("inputSchema") for t in tools)
              and sp.get("required") == ["q"]
              and ((od.get("properties") or {}).get("kind") or {}).get("enum") == ["hot", "zero"],
              f"status={s} names={names}")

        # 6: session law - tools/list without the header is refused
        s, _, _ = mcp_post({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
        check("6 tools/list WITHOUT session header -> 400 (session law)", s == 400, f"status={s}")

        # 7-10: one smoke call per read tool (public, no auth anywhere)
        s, d = tool_call(sid, "search_projects", {"q": q_token})
        err, data = tool_payload(d)
        results = (data or {}).get("results") or []
        slugs = [r.get("slug") for r in results]
        check("7 search_projects (public) -> fixture found, ranked first (name hit)",
              not err and fixture_slug in slugs and (slugs[0] == fixture_slug if slugs else False),
              f"err={err} first={slugs[0] if slugs else None}")

        s, d = tool_call(sid, "get_project", {"slug": fixture_slug})
        err, data = tool_payload(d)
        data = data or {}
        check("8 get_project (public) -> full payload (name, receipts list, cfr dict)",
              not err and data.get("name") and isinstance(data.get("receipts"), list)
              and isinstance(data.get("cfr"), dict),
              f"err={err} name={data.get('name')!r}")

        s, d = tool_call(sid, "list_milestones", {"slug": fixture_slug})
        err, data = tool_payload(d)
        data = data or {}
        check("9 list_milestones (public) -> stations list + counts dict (dynamic law)",
              not err and isinstance(data.get("stations"), list)
              and isinstance(data.get("counts"), dict),
              f"err={err} stations={len(data.get('stations') or [])}")

        s, d = tool_call(sid, "search_open_data", {"kind": "hot"})
        err, data = tool_payload(d)
        check("10 search_open_data (public) -> hot feed answers (rows list)",
              not err and isinstance((data or {}).get("rows"), list),
              f"err={err}")

        db.close()
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], capture_output=True)
        for p in [DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal"]:
            try:
                os.remove(p)
            except OSError:
                pass
        print("cleanup: DB copy (+ sidecars) deleted; tracked DB never opened by the server (CF_DB_PATH)")

    # 11: the tracked DB is untouched (size + mtime identical to the run start)
    real_stat_after = os.stat(DB_REAL)
    check("11 tracked compute-fund.db untouched (size + mtime)",
          real_stat_before.st_size == real_stat_after.st_size
          and real_stat_before.st_mtime_ns == real_stat_after.st_mtime_ns,
          f"{real_stat_before.st_size}->{real_stat_after.st_size}")

    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed"
          + (f" - FAILED: {failed}" if failed else " - ALL PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())