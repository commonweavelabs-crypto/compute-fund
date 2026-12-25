"""CF-S13 step 6 (spec section 8 step 6, shared-verification half)
VERIFICATION script (Quinn, 2026-12-23, sandbox quinn/run-2026-12-21).

The verification artifact the step-6 claim (fec64cd) ships: it pins the
shared-data laws the CF-S12 map consumption rides on, over BOTH canonical
station sources of list_milestones (spec section 3: ledger rows through the
same single state table the transit map uses + the step-2 agent-spine
stations):

  (1) ONE SOURCE - list_milestones ledger stations derive at REQUEST time
      from the project roadmap_source ledger (dynamic law, no regeneration
      step) and carry the same rows as the /api/milestones cards payload
      (same parser, same count, same order);
  (2) ONE TRANSLATION - every station state/mark follows the EXPORTED
      LEDGER_STATE_MAP (the single citation mcp-tools.ts exports "so the
      merge wave can point the route here - one table, one citation");
      unknown status parks at planned with no mark - rows are never
      invented;
  (3) ADDITIVE SPINE - served stations = ledger stations in row order +
      agent-spine stations in transition order, no duplicates, ledger
      stations carry no spine extras (intent/notes);
  (4) the table is the five-status translation the transit spec names
      (done / in progress / open / unverified / on hold).

Scope law (from the claim): the map-side consumption half of step 6 is the
coordinator's active map-lane WIP (uncommitted transit files; map-law
commits land on the main tree) and stays UNTOUCHED - this script only READS
the route source for the one-table check; it never writes product code.

Harness: the established pattern (step-3/4/5). Dev server on :3117,
CF_DB_PATH = THROWAWAY copy of compute-fund.db - the tracked DB is never
opened by the server (size + mtime checked). Fixture: a throwaway ledger
file at the repo root (the same path shape roadmap_source uses) + a
fixture project + directly-seeded spine stations (post-drift, the step-2/5
precedent - the spine tables exist in the tracked DB, seeding stays
post-startup so lazy drift ordering can never bite). The dynamic-law check
appends a row to the throwaway ledger at runtime and restores it - proof
stations are derived at request time with no regeneration step and no
restart. Cleanup deletes the copy (+ sidecars), the throwaway ledger and
the server log, with one retry after a short sleep (the step-5 harness
note: Windows locks make the first delete attempt silently fail).

Usage: python scripts/verify-cf-s13-step6-shared.py
Exit code: 0 = all checks pass, 1 = at least one FAIL.
"""
import json
import os
import re
import shutil
import socket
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
DB_COPY = os.path.join(APP, "cf-verify-cfs13s6.db")
LEDGER_TMP = os.path.join(ROOT, "cf-verify-cfs13s6-ledger.md")
SERVER_LOG = os.path.join(ROOT, "verify-3117-s6.log")
PORT = 3117
BASE_URL = f"http://127.0.0.1:{PORT}"

# The five-status translation the transit spec names (transit spec HALF ONE,
# cited by MCP spec section 3). The script re-derives this independently and
# checks the served stations against it AND against the exported table.
SPEC_TABLE = {
    "done": ("delivered", None),
    "in progress": ("claimed", None),
    "open": ("planned", None),
    "unverified": ("planned", "unverified"),
    "on hold": ("abandoned", None),
}

U_OWNER = "u_e2e_ag6_owner"
P_ID = "prj_e2e_ag6_fix"
P_SLUG = "e2e-ag6-shared"
P_CFQ = "CFQ-2026-99906"
LEDGER_NAME = "cf-verify-cfs13s6-ledger.md"  # repo-root-relative roadmap_source

MSN_A = "msn_e2e_ag6_a"  # proposed -> claimed -> closed delivered -> noted
MSN_B = "msn_e2e_ag6_b"  # proposed only (planned)

# The throwaway ledger: one row per spec status + one UNKNOWN status (the
# park-at-planned law). The parser lowercases status; rows keep file order.
LEDGER_ROWS = [
    ("S6-01", "done row", "done", "the delivered station", "[commit x](<https://example.invalid/x>)"),
    ("S6-02", "in progress row", "in progress", "the claimed station", "-"),
    ("S6-03", "open row", "open", "-", "-"),
    ("S6-04", "unverified row", "unverified", "parks planned + mark", "-"),
    ("S6-05", "on hold row", "on hold", "Owner: e2e", "-"),
    ("S6-06", "unknown row", "shipped", "unknown parks planned, no mark", "-"),
]
APPEND_ROW = ("S6-07", "appended row", "done", "appended at runtime", "-")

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


def req(method, path, timeout=90):
    return http_req(method, BASE_URL + path, timeout=timeout)


def mcp_post(message=None, session=None):
    headers = {"Content-Type": "application/json"}
    if session:
        headers["Mcp-Session-Id"] = session
    return http_req("POST", BASE_URL + "/api/mcp", headers=headers,
                    raw_body=json.dumps(message) if message is not None else "")


def new_session():
    s, b, h = mcp_post({
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {
            "protocolVersion": "2025-11-25", "capabilities": {},
            "clientInfo": {"name": "verify-cf-s13-step6", "version": "0.0.0"},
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


def list_milestones(session, slug):
    s, d = tool_call(session, "list_milestones", {"slug": slug})
    if s != 200:
        return s, None
    is_err, payload = tool_payload(d)
    if is_err or not isinstance(payload, dict):
        return s, None
    return s, payload


# --- independent mirrors of the product parsers (the laws, re-derived) ------

def py_parse_ledger(text):
    """Mirror of lib/milestones.ts parseMilestoneLedger: lines starting '| ',
    skip the header/separator, >= 5 cells, id+title required, proof links
    [label](<url>)."""
    rows = []
    for line in text.splitlines():
        if not line.startswith("| ") or line.startswith("| ID ") or line.startswith("|---"):
            continue
        cells = [c.strip() for c in line.split("|")[1:-1]]
        if len(cells) < 5:
            continue
        rid, title, status, note, proof = cells[:5]
        if not rid or not title:
            continue
        links = [{"label": m[0], "url": m[1]}
                 for m in re.findall(r"\[([^\]]+)\]\(<([^>]+)>\)", proof)]
        rows.append({"id": rid, "title": title, "status": status.lower(),
                     "note": "" if note == "-" else note, "proof": links})
    return rows


def write_ledger(rows):
    lines = ["| ID | Milestone | Status | Note | Proof |",
             "|---|---|---|---|---|"]
    for rid, title, status, note, proof in rows:
        lines.append(f"| {rid} | {title} | {status} | {note} | {proof} |")
    with open(LEDGER_TMP, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def parse_ts_state_map(src, const_name):
    """Extract a Record<string, {state, mark?}> literal by name."""
    m = re.search(re.escape(const_name) + r"[^=]*=\s*\{(.*?)\};", src, re.DOTALL)
    if not m:
        return None
    out = {}
    for em in re.finditer(
        r'"([^"]+)":\s*\{\s*state:\s*"([^"]+)"(?:,\s*mark:\s*"([^"]+)")?\s*\}',
        m.group(1),
    ):
        out[em.group(1)] = (em.group(2), em.group(3))
    return out


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def seed_pre(db):
    """Idempotent seed BEFORE server start: schema.sql (CREATE IF NOT
    EXISTS), clear previous e2e rows (fixed ids), insert the owner + the
    fixture project (roadmap_source = the throwaway ledger at the repo
    root - the same path shape lib/milestones.ts joins against cwd/..)."""
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("PRAGMA busy_timeout = 5000")
    db.execute("DELETE FROM milestone_transitions WHERE project_id = ?", (P_ID,))
    db.execute("DELETE FROM milestones WHERE project_id = ?", (P_ID,))
    db.execute("DELETE FROM projects WHERE id = ?", (P_ID,))
    db.execute("DELETE FROM users WHERE id = ?", (U_OWNER,))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, role) VALUES (?, ?, ?, ?, ?)",
               (U_OWNER, "e2e-ag6-owner@test.local", "x", "E2E Step6 Owner", "user"))
    cols = {c[1] for c in db.execute("PRAGMA table_info(projects)").fetchall()}
    assert "roadmap_source" in cols, "projects.roadmap_source missing - the tracked DB drifted"
    explicit = {
        "id": P_ID, "cfq_id": P_CFQ, "owner_id": U_OWNER,
        "slug": P_SLUG, "name": "E2E step-6 shared-data project",
        "one_liner": "e2e: the shared-data laws the map consumption rides on",
        "question": "Given the throwaway ledger + a seeded spine, do both surfaces serve one translation?",
        "data_inputs": "e2e placeholder", 'method': '["qwen3:8b"]',
        "deliverable": "the step-6 verification artifact",
        "done_criteria": "the verify checks pass verbatim",
        "falsified_by": "the e2e record: a station invented, dropped, or mis-translated",
        "review_process": "e2e placeholder",
        "budget_credits": 100, "deadline": "2027-06-30", "assumptions": "e2e placeholder",
        "status": "active",
        "roadmap_source": LEDGER_NAME,
    }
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
    db.commit()


def seed_spine(db, t0):
    """Seed the agent-spine stations AFTER the server's lazy drift ran (the
    step-2/5 precedent). MSN_A: proposed -> claimed -> closed(delivered,
    proof + work notes) -> noted; MSN_B: proposed only. Spine order is
    created_at, id (the spine query's own ORDER BY)."""
    db.execute("PRAGMA busy_timeout = 5000")
    db.execute("DELETE FROM milestone_transitions WHERE milestone_id IN (?, ?)", (MSN_A, MSN_B))
    db.execute("DELETE FROM milestones WHERE id IN (?, ?)", (MSN_A, MSN_B))
    db.execute(
        "INSERT INTO milestones (id, project_id, title, intent, question_list, budget_claimed,"
        " done_criteria, falsified_by, mark, author_token_id, author_user_id, author_agent_name, created_at)"
        " VALUES (?, ?, ?, ?, '[]', 0, ?, NULL, 'proposal', NULL, ?, ?, ?)",
        (MSN_A, P_ID, "e2e step-6 delivered spine station", "the additive-spine law",
         "the verify checks pass", U_OWNER, "alpha6-e2e",
         (t0 - timedelta(hours=3)).isoformat()),
    )
    db.execute(
        "INSERT INTO milestones (id, project_id, title, intent, question_list, budget_claimed,"
        " done_criteria, falsified_by, mark, author_token_id, author_user_id, author_agent_name, created_at)"
        " VALUES (?, ?, ?, ?, '[]', 0, ?, NULL, 'proposal', NULL, ?, ?, ?)",
        (MSN_B, P_ID, "e2e step-6 planned spine station", "the additive-spine law",
         "the verify checks pass", U_OWNER, "beta6-e2e",
         (t0 - timedelta(hours=2)).isoformat()),
    )

    def stamp(**kw):
        return (t0 + timedelta(**kw)).isoformat(timespec="milliseconds").replace("+00:00", "Z")

    # (id, milestone, agent, transition, from, to, proof, work_notes, note, outcome, ts)
    rows = [
        ("mtr_e2e_ag6_a1", MSN_A, "alpha6-e2e", "proposed", None, "planned",
         None, None, None, None, stamp(hours=-3)),
        ("mtr_e2e_ag6_a2", MSN_A, "alpha6-e2e", "claimed", "planned", "claimed",
         None, None, None, None, stamp(hours=-2, minutes=-30)),
        ("mtr_e2e_ag6_a3", MSN_A, "alpha6-e2e", "closed", "claimed", "delivered",
         "https://example.invalid/proof", "shipped for the e2e", None, "delivered", stamp(hours=-2)),
        ("mtr_e2e_ag6_a4", MSN_A, "alpha6-e2e", "noted", "delivered", "delivered",
         None, None, "a note never moves the state machine", None, stamp(hours=-1)),
        ("mtr_e2e_ag6_b1", MSN_B, "beta6-e2e", "proposed", None, "planned",
         None, None, None, None, stamp(hours=-2, minutes=-15)),
    ]
    for rid, mid, agent, trans, frm, to, proof, work, note, outcome, ts_val in rows:
        db.execute(
            "INSERT INTO milestone_transitions (id, milestone_id, project_id, transition, from_state,"
            " to_state, agent_token_id, author_user_id, author_agent_name, proof_url, work_notes,"
            " outputs, note, outcome, ts) VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, NULL, ?, ?, ?)",
            (rid, mid, P_ID, trans, frm, to, U_OWNER, agent, proof, work, note, outcome, ts_val),
        )
    db.commit()


def delete_with_retry(paths):
    """The step-5 harness note: Windows locks make the first delete attempt
    silently fail - retry once after a short sleep."""
    for attempt in (1, 2):
        remaining = []
        for p in paths:
            try:
                os.remove(p)
            except OSError:
                remaining.append(p)
        if not remaining:
            return True
        if attempt == 1:
            time.sleep(1.5)
    return False


def main():
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    # Port hygiene: if something is ALREADY listening on :3117 we would test
    # the wrong server - fail loudly instead (the runlog zombie precedent).
    probe = socket.socket()
    probe.settimeout(1)
    try:
        probe.connect(("127.0.0.1", PORT))
        print(f"FATAL: port {PORT} is already in use - kill the stale server first")
        return 1
    except OSError:
        pass
    finally:
        probe.close()

    real_stat_before = os.stat(DB_REAL)
    write_ledger(LEDGER_ROWS)
    shutil.copyfile(DB_REAL, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    db.row_factory = sqlite3.Row
    seed_pre(db)
    db.close()
    print(f"seeded {DB_COPY} (copy; tracked DB untouched) + throwaway ledger {LEDGER_NAME}")

    server = subprocess.Popen(
        f"npm run dev -- -p {PORT}",
        shell=True, cwd=APP,
        env={**os.environ, "CF_DB_PATH": DB_COPY},
        stdout=open(SERVER_LOG, "w"),
        stderr=subprocess.STDOUT,
    )
    try:
        # 1: server up (the first /api/mcp hit compiles the route and runs
        #    the lazy DB init/drift on the copy).
        up = False
        for _ in range(90):
            try:
                s, _, _ = http_req("GET", BASE_URL + "/api/mcp", timeout=5)
                up = s == 200
                if up:
                    break
            except OSError:
                time.sleep(2)
        check("1 server up on :3117 (dev, CF_DB_PATH=copy; lazy drift ran)", up,
              "" if up else "no 200 from /api/mcp within 180s")
        if not up:
            return 1

        s_init, d_init, sid = new_session()
        if not sid:
            print("FATAL: no Mcp-Session-Id - the rest cannot run")
            return 1

        # Seed the spine POST-drift (the step-2/5 precedent).
        db = sqlite3.connect(DB_COPY)
        db.row_factory = sqlite3.Row
        t0 = datetime.now(timezone.utc)
        seed_spine(db, t0)
        db.close()

        # 2: ONE SOURCE on the fixture - MCP ledger stations == an
        #    independent parse of the throwaway ledger (count + order), and
        #    the proof links map to receipts.
        s, payload = list_milestones(sid, P_SLUG)
        if s != 200 or not isinstance(payload, dict):
            check("2 fixture list_milestones served", False, f"status={s}")
            return 1
        stations = payload.get("stations") or []
        ledger_st = [st for st in stations
                     if (st.get("record") or {}).get("source") == LEDGER_NAME]
        spine_st = [st for st in stations
                    if (st.get("record") or {}).get("source") == "agent-spine"]
        expected_rows = py_parse_ledger(open(LEDGER_TMP, encoding="utf-8").read())
        ids_mcp = [st["id"] for st in ledger_st]
        ids_parse = [r["id"] for r in expected_rows]
        check("2 ONE SOURCE (fixture): MCP ledger stations == independent ledger parse (count + order)",
              payload.get("source") == LEDGER_NAME and ids_mcp == ids_parse,
              f"source={payload.get('source')} mcp={ids_mcp} parse={ids_parse}")
        rec_ok = all(
            st["receipts"] == [{"label": p["label"], "ref": p["url"]}
                               for p in r["proof"]]
            for st, r in zip(ledger_st, expected_rows))
        check("2b proof links map to receipts on every ledger station", rec_ok,
              "" if rec_ok else "receipts/proof mismatch")

        # 3: ONE SOURCE across surfaces - the /api/milestones cards payload
        #    carries the SAME rows (same parser, same count, same order).
        s, b, _ = req("GET", f"/api/milestones/{P_SLUG}")
        d_route = js(b) or {}
        rows_route = d_route.get("rows") or []
        check("3 ONE SOURCE (route): /api/milestones rows == MCP ledger stations (count + order + fields)",
              s == 200 and d_route.get("source") == LEDGER_NAME
              and [r["id"] for r in rows_route] == ids_mcp
              and all(r["title"] == st["title"] and r["status"] == (st.get("record") or {}).get("ledger_status", "").lower()
                      for r, st in zip(rows_route, ledger_st)),
              f"status={s} route_ids={[r['id'] for r in rows_route]}")

        # 4: ONE TRANSLATION - the five statuses, exactly the spec table
        #    (unknown statuses are the park law - check 5).
        by_id = {st["id"]: st for st in ledger_st}
        trans_ok = True
        detail = []
        for r in expected_rows:
            st = by_id.get(r["id"])
            if st is None:
                trans_ok = False
                detail.append(f"{r['id']}: missing")
                continue
            if r["status"] not in SPEC_TABLE:
                continue
            want = SPEC_TABLE[r["status"]]
            got = (st.get("state"), st.get("mark"))
            if got != want:
                trans_ok = False
                detail.append(f"{r['id']}: got {got} want {want}")
        check("4 ONE TRANSLATION: the five statuses translate exactly per the spec table",
              trans_ok, "; ".join(detail) if detail else
              "done->delivered, in progress->claimed, open->planned, unverified->planned+mark, on hold->abandoned")

        # 5: unknown status parks at planned with NO mark - the row is still
        #    served (rows are never invented, never dropped).
        st6 = by_id.get("S6-06")
        check("5 unknown status ('shipped') parks at planned, no mark, row still served",
              st6 is not None and st6.get("state") == "planned" and st6.get("mark") is None,
              f"station={ {k: st6.get(k) for k in ('id', 'state', 'mark')} if st6 else None}")

        # 6: the single citation - the EXPORTED LEDGER_STATE_MAP is exactly
        #    the five-status table, and the route's translation (literal or
        #    post-merge import) equals it.
        tools_src = open(os.path.join(APP, "lib", "mcp-tools.ts"), encoding="utf-8").read()
        exported = parse_ts_state_map(tools_src, "LEDGER_STATE_MAP")
        exported_ok = exported is not None and "export const LEDGER_STATE_MAP" in tools_src \
            and exported == SPEC_TABLE
        route_src = open(os.path.join(APP, "app", "api", "milestones", "[slug]", "route.ts"),
                         encoding="utf-8").read()
        route_map = parse_ts_state_map(route_src, "STATE_MAP")
        if route_map is not None:
            route_ok = route_map == SPEC_TABLE
            route_detail = "literal table equals the exported one"
        elif "LEDGER_STATE_MAP" in route_src:
            route_ok = True
            route_detail = "route imports the single citation (merge wave state)"
        else:
            route_ok = False
            route_detail = "no STATE_MAP literal and no LEDGER_STATE_MAP import found"
        check("6 ONE TRANSLATION (citation): exported LEDGER_STATE_MAP == spec table; route table equals it",
              exported_ok and route_ok,
              f"exported={'ok' if exported_ok else exported} route={route_detail}")

        # 7: ADDITIVE SPINE - seed order check happens in check 8; here the
        #    served payload carries the spine stations (2 seeded).
        check("7 spine seeded post-drift: 2 spine stations served (delivered + planned)",
              len(spine_st) == 2 and {st["id"] for st in spine_st} == {MSN_A, MSN_B}
              and all(st.get("state") == ("delivered" if st["id"] == MSN_A else "planned")
                      for st in spine_st),
              f"spine={[(st['id'], st.get('state')) for st in spine_st]}")

        # 8: ADDITIVE SPINE order - ledger stations in row order FIRST, then
        #    spine stations in transition order; no duplicates; counts are
        #    the union tally.
        ids_all = [st["id"] for st in stations]
        spine_order = [MSN_A, MSN_B]  # created_at, id (the spine query's ORDER BY)
        expected_order = ids_parse + spine_order
        counts = payload.get("counts") or {}
        tally = {}
        for st in stations:
            tally[st["state"]] = tally.get(st["state"], 0) + 1
        check("8 ADDITIVE SPINE: served = ledger (row order) + spine (transition order), no duplicates",
              ids_all == expected_order and len(ids_all) == len(set(ids_all)),
              f"ids={ids_all}")
        check("8b counts == the union tally of served stations",
              counts == tally, f"counts={counts} tally={tally}")

        # 9: ledger stations carry NO spine extras; spine stations DO.
        ledger_clean = all("intent" not in st and "notes" not in st for st in ledger_st)
        spine_carry = all("intent" in st and "notes" in st for st in spine_st)
        check("9 ledger stations carry no spine extras (intent/notes); spine stations do",
              ledger_clean and spine_carry,
              f"ledger_clean={ledger_clean} spine_carry={spine_carry}")

        # 10: the DYNAMIC law - append a row to the throwaway ledger at
        #     runtime; the NEXT call serves it (no restart, no regeneration
        #     step). Then restore the file.
        with open(LEDGER_TMP, "a", encoding="utf-8", newline="\n") as f:
            f.write(f"| {APPEND_ROW[0]} | {APPEND_ROW[1]} | {APPEND_ROW[2]} | {APPEND_ROW[3]} | {APPEND_ROW[4]} |\n")
        s, payload2 = list_milestones(sid, P_SLUG)
        stations2 = (payload2 or {}).get("stations") or []
        ids2 = [st["id"] for st in stations2]
        dynamic_ok = s == 200 and "S6-07" in ids2 \
            and ids2.index("S6-07") == len(ids_parse)  # last ledger slot, before the spine
        write_ledger(LEDGER_ROWS)  # restore
        s3, payload3 = list_milestones(sid, P_SLUG)
        restored = s3 == 200 and "S6-07" not in [st["id"] for st in (payload3 or {}).get("stations") or []]
        check("10 dynamic law: a runtime ledger append is served on the next call (no restart/regeneration); restore clean",
              dynamic_ok and restored, f"appended_ids_tail={ids2[-4:]} restored={restored}")

        # 11: ONE SOURCE on the REAL corpus - compute-fund: MCP ledger
        #     stations == /api/milestones rows == an independent parse of
        #     docs/MILESTONES.md (count + order + status).
        s, b, _ = req("GET", "/api/milestones/compute-fund")
        d_real = js(b) or {}
        rows_real = d_real.get("rows") or []
        s, payload_real = list_milestones(sid, "compute-fund")
        st_real = [st for st in (payload_real or {}).get("stations") or []
                   if (st.get("record") or {}).get("source") == "docs/MILESTONES.md"]
        parse_real = py_parse_ledger(
            open(os.path.join(ROOT, "docs", "MILESTONES.md"), encoding="utf-8").read())
        ids_real_mcp = [st["id"] for st in st_real]
        check("11 ONE SOURCE (real corpus): compute-fund MCP == route rows == independent ledger parse",
              s == 200 and d_real.get("source") == "docs/MILESTONES.md"
              and ids_real_mcp == [r["id"] for r in rows_real]
              and ids_real_mcp == [r["id"] for r in parse_real]
              and len(ids_real_mcp) > 50,
              f"mcp={len(ids_real_mcp)} route={len(rows_real)} parse={len(parse_real)}")

        # 12: ONE TRANSLATION on the real corpus - every served compute-fund
        #     station follows the spec table (or parks).
        real_ok = True
        bad = []
        for st, r in zip(st_real, parse_real):
            want_state, want_mark = SPEC_TABLE.get(r["status"], ("planned", None))
            got = (st.get("state"), st.get("mark"))
            if r["status"] in SPEC_TABLE and got != (want_state, want_mark):
                real_ok = False
                bad.append(f"{r['id']}: {got} != {(want_state, want_mark)}")
            elif r["status"] not in SPEC_TABLE and (got != ("planned", None)):
                real_ok = False
                bad.append(f"{r['id']}: unknown status did not park: {got}")
        check("12 ONE TRANSLATION (real corpus): every compute-fund station follows the table or parks",
              real_ok, f"{len(st_real)} stations checked" + (f"; bad={bad[:3]}" if bad else ""))

        # 13: regression - the cards payload law (CF-S08) is untouched.
        check("13 regression: /api/milestones/compute-fund serves 200 with source + rows (cards payload)",
              d_real.get("source") == "docs/MILESTONES.md" and isinstance(rows_real, list) and len(rows_real) > 50,
              f"status via check 11; rows={len(rows_real)}")
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], capture_output=True)
        deleted = delete_with_retry([DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal",
                                     LEDGER_TMP, SERVER_LOG])
        print("cleanup: DB copy (+ sidecars) + throwaway ledger + server log deleted:",
              "verified" if deleted else "RETRY EXHAUSTED - check for leftovers")

    # 14: the tracked DB is untouched (size + mtime identical to the run start)
    real_stat_after = os.stat(DB_REAL)
    check("14 tracked compute-fund.db untouched (size + mtime)",
          real_stat_before.st_size == real_stat_after.st_size
          and real_stat_before.st_mtime_ns == real_stat_after.st_mtime_ns,
          f"{real_stat_before.st_size}->{real_stat_after.st_size}")

    # 15: no leftovers on disk (the cleanup check, stated as a law)
    leftovers = [p for p in (DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal", LEDGER_TMP, SERVER_LOG)
                 if os.path.exists(p)]
    check("15 no leftover artifacts (copy + sidecars + ledger + log all gone)",
          not leftovers, f"leftovers={leftovers}")

    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed"
          + (f" - FAILED: {failed}" if failed else " - ALL PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())