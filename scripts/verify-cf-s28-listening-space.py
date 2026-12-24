#!/usr/bin/env python3
"""CF-S28 step 1 verification: the listening space data path (spec V3-17 +
V3-11, MILESTONE-TRANSIT-AGENT-SPEC.md main tree).

MAIN port of the proven sandbox blob (compute-fund-quinn f25584e, sandbox
claim ce5bfc5; chain-runner fast resume, main claim 46e3589): copied
BYTE-IDENTICAL (sha256[:16] 2b8a7a6b366dc439 both sides) and it passed
25/25 on its FIRST run on main - zero environment divergence, no further
hunks needed; this provenance note was added after the green first run and
the note-edited file was re-run green (the final-rerun law).

Laws pinned on a THROWAWAY COPY of the tracked DB (CF_DB_PATH):
  - sign-in law: anon propose 401 (the draft carries attribution);
  - the community draft lands on the SAME spine the agent protocol writes:
    mark 'proposal', author_user_id set, author_token_id NULL, state
    'community-proposal' - FIELD-LEVEL read-back (the transposition rule);
  - the receipt rides the ONE write path: kind 'milestone', model
    'community-voice' (honest attribution), agent_token_id NULL (the
    human/system receipts law), output_hash 'milestone:propose:<id>',
    milestone binding set; the events row joins;
  - honeypot 400 + nothing stored (the CF-S29 precedent);
  - field bounds 422 with the field NAMED (agent-api validators REUSED);
  - pubproj laws: unknown 404, hidden 404, draft stranger 404 / owner 200;
  - rate limit: 11th community proposal in the hour -> 429 (10/hour, this
    build's choice);
  - the tray (PROPOSE channel) == independent SQL; author standing ==
    stoneWeight law == independent SQL (real energy, D5 query-time);
  - RESPOND/FLAG channels: CF-S29 spine grouped per milestone (ONE SOURCE),
    thread order oldest-first, flag reason served, spine + ledger title
    resolution (M-01 resolves via the ledger; unknown ids = honest null);
  - the owner digest: flagged milestones + standing-weighted sentiment ==
    independent SQL (mechanical counts; the AI summary is CF-S30);
  - append-only structure: PUT 405 + zero UPDATE/DELETE in the new lib;
  - regressions: /api/comments (CF-S29) + /api/milestones-spend (CF-S24);
  - tracked DB NEVER opened (os.stat size+mtime only);
  - cleanup: tree-kill FIRST (step-5 harness note), no leftovers.

Harness: dev server :3131, throwaway copy cf-verify-cfs28.db via CF_DB_PATH.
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
DB_COPY = os.path.join(APP, "cf-verify-cfs28.db")
ENV_LOCAL = os.path.join(APP, ".env.local")
SERVER_LOG = os.path.join(ROOT, "verify-cfs28-3131.log")
PORT = 3131
BASE_URL = f"http://127.0.0.1:{PORT}"

CF_ID = "prj_ac5a064f8f644b5d"          # compute-fund (real corpus row)
CF_SLUG = "compute-fund"
U_PROPOSER = "usr_v_cfs28_prop"
U_STRANGER = "usr_v_cfs28_str"
U_LIMIT = "usr_v_cfs28_lim"
P_FIX = "prj_v_cfs28_fix"
P_FIX_SLUG = "verify-cfs28-fix"
P_DRAFT = "prj_v_cfs28_draft"
P_DRAFT_SLUG = "verify-cfs28-draft"
P_HIDDEN = "prj_v_cfs28_hidden"
P_HIDDEN_SLUG = "verify-cfs28-hidden"
P_LIMIT = "prj_v_cfs28_limit"
P_LIMIT_SLUG = "verify-cfs28-limit"

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))


def read_secret():
    """CF_AUTH_SECRET from app/.env.local if present, else the dev default.
    Never printed (established harness discipline)."""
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
    except Exception:
        return None


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def http_req(method, url, headers=None, raw_body=None, timeout=120):
    data = raw_body.encode() if raw_body is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    for k, v in (headers or {}).items():
        r.add_header(k, v)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as e:
        return 0, str(e)


def req(method, path, cookie=None, payload=None, timeout=90):
    headers = {}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    if cookie:
        headers["Cookie"] = f"cf_session={cookie}"
    raw = json.dumps(payload) if payload is not None else None
    return http_req(method, BASE_URL + path, headers=headers, raw_body=raw, timeout=timeout)


def copy_sql(query, params=()):
    con = sqlite3.connect(DB_COPY, timeout=15)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(query, params).fetchall()]
    finally:
        con.close()


def exec_copy(query, params=()):
    con = sqlite3.connect(DB_COPY, timeout=15)
    try:
        con.execute(query, params)
        con.commit()
    finally:
        con.close()


def notnull_placeholders(table, values):
    """Fill every NOT NULL column the caller did not supply (the pragma rule:
    INT/REAL -> 0, else a placeholder string). Returns (cols, params)."""
    pragma = copy_sql(f"PRAGMA table_info({table})")
    cols, params = [], []
    for row in pragma:
        name = row["name"]
        if row["notnull"] and name not in values and not row["dflt_value"]:
            values[name] = 0 if row["type"].upper() in ("INTEGER", "REAL", "NUMERIC") else f"seed-{name}"
    for name in values:
        cols.append(name)
        params.append(values[name])
    return cols, params


def seed_row(table, values):
    """Idempotent DELETE-then-INSERT by primary key 'id'."""
    exec_copy(f"DELETE FROM {table} WHERE id = ?", (values.get("id"),))
    cols, params = notnull_placeholders(table, dict(values))
    sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})"
    exec_copy(sql, params)


def project_fixture(pid, slug, owner, status="active", hidden=None, cfq=None):
    values = {
        "id": pid, "cfq_id": cfq or f"CFQ-2027-{pid[-4:]}", "owner_id": owner, "slug": slug,
        "name": f"CF-S28 {slug}", "one_liner": "fixture", "question": "q", "data_inputs": "[]",
        "method": "[]", "deliverable": "d", "done_criteria": "dc", "falsified_by": "fb",
        "review_process": "rp", "budget_credits": 100, "deadline": "2027-01-01",
        "assumptions": "a", "status": status,
    }
    if hidden:
        values["hidden_at"] = hidden
    seed_row("projects", values)


def main():
    secret = read_secret()
    cookies = {u: token_for(u, secret) for u in (U_PROPOSER, U_STRANGER, U_LIMIT)}

    # -- tracked DB baseline: os.stat ONLY (never opened - step-6 lesson) ----
    st0 = os.stat(DB_REAL)
    before = (st0.st_size, int(st0.st_mtime))

    # -- throwaway copy (db + sidecars if present) ---------------------------
    shutil.copyfile(DB_REAL, DB_COPY)
    for suf in ("-wal", "-shm"):
        src = DB_REAL + suf
        if os.path.exists(src):
            shutil.copyfile(src, DB_COPY + suf)

    server = subprocess.Popen(
        f"npm run dev -- -p {PORT}",
        shell=True, cwd=APP,
        stdout=open(SERVER_LOG, "w", encoding="utf-8", errors="replace"),
        stderr=subprocess.STDOUT,
        env={**os.environ, "CF_DB_PATH": DB_COPY},
    )
    try:
        # -- warmup: first request triggers getDb -> schema.sql drift --------
        up = False
        deadline = time.time() + 180
        while time.time() < deadline:
            s, _ = http_req("GET", BASE_URL + f"/api/milestones-spend/{CF_SLUG}", timeout=8)
            if s in (200, 404, 400):
                up = True
                break
            if server.poll() is not None:
                break
            time.sleep(2)
        check("1 server up on :3131 (dev, CF_DB_PATH=copy)", up, f"poll_exit={server.poll()}")
        if not up:
            return finish()

        # -- fixtures (seeded POST-drift) ------------------------------------
        seed_row("users", {"id": U_PROPOSER, "email": "cfs28-prop@verify.test", "pw_hash": "x$y", "display_name": "CF-S28 Proposer"})
        seed_row("users", {"id": U_STRANGER, "email": "cfs28-str@verify.test", "pw_hash": "x$y", "display_name": "CF-S28 Stranger"})
        seed_row("users", {"id": U_LIMIT, "email": "cfs28-lim@verify.test", "pw_hash": "x$y", "display_name": "CF-S28 Limit"})
        project_fixture(P_FIX, P_FIX_SLUG, U_PROPOSER)
        project_fixture(P_DRAFT, P_DRAFT_SLUG, U_STRANGER, status="draft")
        project_fixture(P_HIDDEN, P_HIDDEN_SLUG, U_STRANGER, hidden="2026-12-01T00:00:00.000Z")
        project_fixture(P_LIMIT, P_LIMIT_SLUG, U_LIMIT)
        # real energy (the stoneWeight law: dollars funded, demo != 2)
        seed_row("donations", {"id": "don_v_cfs28_prop", "user_id": U_PROPOSER, "project_id": P_FIX,
                               "amount_cents": 5000, "tier": "50", "demo": 1})
        seed_row("donations", {"id": "don_v_cfs28_str", "user_id": U_STRANGER, "project_id": P_FIX,
                               "amount_cents": 1200, "tier": "12", "demo": 1})

        # 2: sign-in law - anon propose 401
        s, b = req("POST", "/api/listen/propose", payload={
            "project_slug": P_FIX_SLUG, "title": "anon draft", "intent": "i", "done_criteria": "dc"})
        check("2 sign-in law: anon propose 401", s == 401, f"status={s}")

        # 3: the community draft lands (valid propose, signed-in)
        draft = {
            "project_slug": P_FIX_SLUG,
            "title": "A community draft for the tray",
            "intent": "Prove the PROPOSE channel files a station on the protocol spine.",
            "done_criteria": "The draft appears in the tray with attribution.",
            "question_list": ["does the tray carry it?"],
            "budget_claimed": 25.5,
            "falsified_by": "Nothing in the tray moves without the owner.",
        }
        s, b = req("POST", "/api/listen/propose", cookie=cookies[U_PROPOSER], payload=draft)
        j = js(b) or {}
        mid, rcp = j.get("milestone_id"), j.get("receipt_id")
        check("3 signed-in propose -> 200 {ok, receipt_id, milestone_id, state=community-proposal}",
              s == 200 and j.get("ok") is True and mid and rcp and j.get("state") == "community-proposal",
              f"status={s}, state={j.get('state')}")

        # 4: FIELD-LEVEL read-back of the milestone row (transposition rule)
        mrow = copy_sql("SELECT * FROM milestones WHERE id = ?", (mid,))
        mrow = mrow[0] if mrow else {}
        check("4 milestone row field-level (mark proposal, author set, token NULL, agent name NULL)",
              mrow.get("project_id") == P_FIX and mrow.get("title") == draft["title"]
              and mrow.get("intent") == draft["intent"] and mrow.get("done_criteria") == draft["done_criteria"]
              and mrow.get("budget_claimed") == 25.5 and mrow.get("mark") == "proposal"
              and mrow.get("author_user_id") == U_PROPOSER and mrow.get("author_token_id") is None
              and mrow.get("author_agent_name") is None,
              f"mark={mrow.get('mark')}, budget={mrow.get('budget_claimed')}, token={mrow.get('author_token_id')}")
        check("4b question_list JSON round-trips",
              js(mrow.get("question_list") or "null") == draft["question_list"],
              f"ql={mrow.get('question_list')}")

        # 5: the transition row (birth of the station)
        trow = copy_sql("SELECT * FROM milestone_transitions WHERE milestone_id = ?", (mid,))
        trow = trow[0] if trow else {}
        check("5 transition row: proposed -> community-proposal, author set, token NULL",
              trow.get("transition") == "proposed" and trow.get("from_state") is None
              and trow.get("to_state") == "community-proposal" and trow.get("project_id") == P_FIX
              and trow.get("author_user_id") == U_PROPOSER and trow.get("agent_token_id") is None
              and trow.get("author_agent_name") is None,
              f"to={trow.get('to_state')}, from={trow.get('from_state')}")

        # 6: the receipt (ONE write path - no receipt-less mutation, ever)
        rrow = copy_sql("SELECT * FROM receipts WHERE id = ?", (rcp,))
        rrow = rrow[0] if rrow else {}
        check("6 receipt row: kind milestone, model community-voice, token NULL, hash + binding set",
              rrow.get("kind") == "milestone" and rrow.get("model") == "community-voice"
              and rrow.get("agent_token_id") is None and rrow.get("milestone_id") == mid
              and rrow.get("output_hash") == f"milestone:propose:{mid}"
              and rrow.get("project_id") == P_FIX and rrow.get("outcome") == "success"
              and rrow.get("tokens_in") == 0 and rrow.get("tokens_out") == 0
              and rrow.get("cost_usd") == 0,
              f"model={rrow.get('model')}, hash={rrow.get('output_hash')}, token={rrow.get('agent_token_id')}")

        # 7: the events row joins (spec section 5: receipt + event)
        erow = copy_sql("SELECT * FROM events WHERE ref_id = ? AND kind = 'milestone'", (mid,))
        check("7 events row: kind milestone, user + ref joined",
              len(erow) == 1 and erow[0].get("user_id") == U_PROPOSER and erow[0].get("project_id") == P_FIX,
              f"events={len(erow)}")

        # 8: honeypot (the CF-S29 precedent: bots fill the email field)
        n_before = copy_sql("SELECT COUNT(*) AS n FROM milestones WHERE project_id = ?", (P_FIX,))[0]["n"]
        s, b = req("POST", "/api/listen/propose", cookie=cookies[U_PROPOSER],
                   payload={**draft, "title": "bot draft", "email": "bot@x.com http://evil.example"})
        n_after = copy_sql("SELECT COUNT(*) AS n FROM milestones WHERE project_id = ?", (P_FIX,))[0]["n"]
        check("8 honeypot -> 400 'Bad submission.' + nothing stored",
              s == 400 and n_before == n_after, f"status={s}, rows {n_before}->{n_after}")

        # 9: field bounds (agent-api validators REUSED - same rules)
        s1, b1 = req("POST", "/api/listen/propose", cookie=cookies[U_PROPOSER],
                     payload={**draft, "title": "x" * 201})
        s2, b2 = req("POST", "/api/listen/propose", cookie=cookies[U_PROPOSER],
                     payload={"project_slug": P_FIX_SLUG, "title": "t", "intent": "i"})
        e1 = (js(b1) or {}).get("errors") or []
        e2 = (js(b2) or {}).get("errors") or []
        check("9 bounds 422 with the field NAMED (title>200; done_criteria missing)",
              s1 == 422 and any(e.get("field") == "title" for e in e1)
              and s2 == 422 and any(e.get("field") == "done_criteria" for e in e2),
              f"{s1}/{s2}, fields={[e.get('field') for e in e1 + e2]}")

        # 10: pubproj laws + missing slug
        s0, _ = req("POST", "/api/listen/propose", cookie=cookies[U_PROPOSER], payload={"title": "t", "intent": "i", "done_criteria": "d"})
        s1, _ = req("POST", "/api/listen/propose", cookie=cookies[U_PROPOSER], payload={**draft, "project_slug": "verify-cfs28-nope"})
        s2, _ = req("POST", "/api/listen/propose", cookie=cookies[U_PROPOSER], payload={**draft, "project_slug": P_HIDDEN_SLUG})
        s3, _ = req("POST", "/api/listen/propose", cookie=cookies[U_PROPOSER], payload={**draft, "project_slug": P_DRAFT_SLUG})
        s4, _ = req("POST", "/api/listen/propose", cookie=cookies[U_STRANGER], payload={**draft, "project_slug": P_DRAFT_SLUG})
        check("10 laws: missing slug 400, unknown 404, hidden 404, draft stranger 404 / owner 200",
              s0 == 400 and s1 == 404 and s2 == 404 and s3 == 404 and s4 == 200,
              f"{s0}/{s1}/{s2}/{s3}/{s4}")

        # 11: rate limit - 10 seeded community proposals -> the 11th 429s
        ts = now_iso()
        for i in range(10):
            seed_row("milestones", {
                "id": f"msn_v_cfs28_lim_{i}", "project_id": P_LIMIT, "title": f"limit seed {i}",
                "intent": "i", "question_list": "[]", "budget_claimed": 0, "done_criteria": "d",
                "falsified_by": None, "mark": "proposal", "author_token_id": None,
                "author_user_id": U_LIMIT, "author_agent_name": None, "created_at": ts,
            })
        s, b = req("POST", "/api/listen/propose", cookie=cookies[U_LIMIT],
                   payload={**draft, "project_slug": P_LIMIT_SLUG})
        check("11 rate limit: 11th community proposal in the hour -> 429", s == 429, f"status={s}")

        # 12/13/14: the tray (PROPOSE channel) == independent SQL
        s, b = req("GET", f"/api/listen/{P_FIX_SLUG}")
        j = js(b) or {}
        tray = j.get("tray") or []
        d0 = next((d for d in tray if d.get("id") == mid), None)
        check("12 tray carries the draft: author + standing + via=community + state",
              s == 200 and d0 and d0.get("author_name") == "CF-S28 Proposer"
              and d0.get("author_standing") == 50 and d0.get("via") == "community"
              and d0.get("state") == "community-proposal" and d0.get("title") == draft["title"],
              f"status={s}, draft={ {k: d0.get(k) for k in ('via', 'state', 'author_standing')} if d0 else None }")
        tray_sql = copy_sql("SELECT COUNT(*) AS n FROM milestones WHERE project_id = ? AND mark = 'proposal'", (P_FIX,))[0]["n"]
        check("13 tray count == independent SQL (ONE SOURCE)",
              len(tray) == tray_sql, f"payload={len(tray)}, sql={tray_sql}")
        standing_sql = copy_sql(
            "SELECT COALESCE(SUM(d.amount_cents),0)/100 AS w FROM donations d JOIN projects p ON p.id = d.project_id "
            "WHERE d.user_id = ? AND p.slug = ? AND d.demo != 2", (U_PROPOSER, P_FIX_SLUG))[0]["w"]
        check("14 author standing == stoneWeight law == independent SQL (real energy)",
              d0 and abs(d0.get("author_standing", -1) - standing_sql) < 1e-9,
              f"standing={d0.get('author_standing') if d0 else None}, sql={standing_sql}")

        # 15: RESPOND/FLAG writes ride the CF-S29 spine (regression + fixture)
        s1, _ = req("POST", "/api/comments", cookie=cookies[U_STRANGER], payload={
            "project_slug": P_FIX_SLUG, "milestone_id": mid, "kind": "comment", "body": "First voice on the draft."})
        s2, _ = req("POST", "/api/comments", cookie=cookies[U_STRANGER], payload={
            "project_slug": P_FIX_SLUG, "milestone_id": mid, "kind": "flag",
            "reason": "scope creep", "body": "This draft reaches past the tray."})
        s3, _ = req("POST", "/api/comments", cookie=cookies[U_STRANGER], payload={
            "project_slug": P_FIX_SLUG, "milestone_id": "M-NOPE", "kind": "comment", "body": "ghost"})
        s4, _ = req("POST", "/api/comments", cookie=cookies[U_STRANGER], payload={
            "project_slug": P_FIX_SLUG, "milestone_id": mid, "kind": "comment", "body": "Second voice, newer."})
        check("15 comments POST law intact: comment+flag 200, unknown milestone 400 named",
              s1 == 200 and s2 == 200 and s3 == 400 and s4 == 200, f"{s1}/{s2}/{s3}/{s4}")

        # 16: channels grouped per milestone, thread order oldest-first, reasons served
        s, b = req("GET", f"/api/listen/{P_FIX_SLUG}")
        j = js(b) or {}
        threads = (j.get("channels") or {}).get("threads") or []
        th = next((t for t in threads if t.get("milestone_id") == mid), None)
        check("16 channels: spine title resolved, 2 comments oldest-first, flag reason + standing 12",
              s == 200 and th and th.get("title") == draft["title"]
              and [c.get("body") for c in th.get("comments", [])] == ["First voice on the draft.", "Second voice, newer."]
              and len(th.get("flags", [])) == 1 and th["flags"][0].get("reason") == "scope creep"
              and th["comments"][0].get("standing_snapshot") == 12
              and th["comments"][0].get("author_name") == "CF-S28 Stranger",
              f"thread_found={bool(th)}, comments={[c.get('body') for c in (th or {}).get('comments', [])]}")

        # 17: ledger title resolution (M-01 on the real corpus project)
        s, _ = req("POST", "/api/comments", payload={
            "project_slug": CF_SLUG, "milestone_id": "M-01", "kind": "comment",
            "body": "ledger-id voice for the title-resolution law"})
        s2, b2 = req("GET", f"/api/listen/{CF_SLUG}")
        j2 = js(b2) or {}
        m01 = next((t for t in ((j2.get("channels") or {}).get("threads") or []) if t.get("milestone_id") == "M-01"), None)
        check("17 ledger milestone id resolves its title via milestones.ts (M-01)",
              s == 200 and m01 and m01.get("title") == "STACKS v3.1 + THE STACK BAR SHIPPED (12/18)",
              f"post={s}, title={ (m01 or {}).get('title') }")

        # 18/19/20: the owner digest == independent SQL
        s, b = req("GET", f"/api/listen/{P_FIX_SLUG}")
        j = js(b) or {}
        digest = j.get("digest") or {}
        flagged = digest.get("flagged_milestones") or []
        f_sql = copy_sql(
            "SELECT COUNT(*) AS n, COALESCE(SUM(standing_snapshot),0) AS st FROM milestone_comments "
            "WHERE project_id = ? AND kind = 'flag' AND milestone_id = ?", (P_FIX, mid))[0]
        check("18 digest flagged milestones == independent SQL (count + standing)",
              len(flagged) == 1 and flagged[0].get("milestone_id") == mid
              and flagged[0].get("flags") == f_sql["n"] and flagged[0].get("standing_total") == f_sql["st"]
              and flagged[0].get("title") == draft["title"],
              f"flagged={flagged}, sql={f_sql}")
        kind_sql = {r["kind"]: (r["n"], r["st"]) for r in copy_sql(
            "SELECT kind, COUNT(*) AS n, COALESCE(SUM(standing_snapshot),0) AS st "
            "FROM milestone_comments WHERE project_id = ? GROUP BY kind", (P_FIX,))}
        sent = digest.get("sentiment") or {}
        check("19 digest sentiment == independent SQL (mechanical standing-weighted counts)",
              sent.get("comments", {}).get("n") == kind_sql.get("comment", (0, 0))[0]
              and sent.get("comments", {}).get("standing") == kind_sql.get("comment", (0, 0))[1]
              and sent.get("flags", {}).get("n") == kind_sql.get("flag", (0, 0))[0]
              and sent.get("flags", {}).get("standing") == kind_sql.get("flag", (0, 0))[1]
              and sent.get("reports", {}).get("n") == kind_sql.get("report", (0, 0))[0],
              f"sentiment={sent}, sql={kind_sql}")
        top = digest.get("top_drafts") or []
        check("20 top drafts ranked by real energy + draft_count honest",
              len(top) == 1 and top[0].get("id") == mid and top[0].get("author_standing") == 50
              and digest.get("draft_count") == len(tray),
              f"top={len(top)}, draft_count={digest.get('draft_count')}")

        # 21: structural laws + regressions
        s_put, _ = req("PUT", "/api/listen/propose", cookie=cookies[U_PROPOSER], payload={})
        lib_src = open(os.path.join(APP, "lib", "listening.ts"), encoding="utf-8").read()
        no_mutation = not re.search(r"\b(UPDATE|DELETE)\b", lib_src)
        s_comments, _ = req("GET", f"/api/comments?project={P_FIX_SLUG}&milestone={mid}")
        s_spend, _ = req("GET", f"/api/milestones-spend/{CF_SLUG}")
        check("21 structure + regressions: PUT 405, zero UPDATE/DELETE in the lib, comments + spend 200",
              s_put == 405 and no_mutation and s_comments == 200 and s_spend == 200,
              f"put={s_put}, mutation_free={no_mutation}, comments={s_comments}, spend={s_spend}")

        # 22: the page serves (client-rendered shell; DOM is browser-lane)
        s_page, _ = req("GET", f"/listen/{P_FIX_SLUG}")
        check("22 /listen/<slug> serves 200 (shell)", s_page == 200, f"status={s_page}")

        # 23: tracked DB untouched (os.stat only - never opened)
        st1 = os.stat(DB_REAL)
        after = (st1.st_size, int(st1.st_mtime))
        check("23 tracked DB untouched (size+mtime identical; never opened)", before == after,
              f"{before} -> {after}")
    finally:
        # tree-kill FIRST (step-5 harness note: zombie npm children hold handles)
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)],
                       capture_output=True, timeout=60)
        time.sleep(2)
        leftovers = []
        for p in [DB_COPY, DB_COPY + "-wal", DB_COPY + "-shm", SERVER_LOG]:
            for attempt in range(5):
                try:
                    if os.path.exists(p):
                        os.remove(p)
                except OSError:
                    time.sleep(1)
            if os.path.exists(p):
                leftovers.append(os.path.basename(p))
        print("PASS  24 cleanup: no leftovers" if not leftovers else f"FAIL  24 cleanup leftovers: {leftovers}")
        RESULTS.append(("cleanup: no leftovers", not leftovers, str(leftovers)))

    return finish()


def finish():
    npass = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"\n{npass}/{len(RESULTS)} checks passed - {'ALL PASS' if npass == len(RESULTS) else 'FAILURES PRESENT'}")
    return 0 if npass == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())