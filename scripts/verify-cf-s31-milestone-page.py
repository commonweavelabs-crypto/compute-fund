"""CF-S31 BUILD STEP 1: the milestone full page (/p/<project>/<mid>).

VERIFICATION script (Quinn, 2026-12-23, sandbox quinn/run-2026-12-21, chain-runner
fast resume, claim c8c6dab).

What shipped:
  1. db.ts receiptsForMilestone + milestoneHistoryFor - two read-only helpers
     over the EXISTING spines (modular law: the page is a consumer, never a
     second implementation). The receipt chain joins the agent name; the
     history is the rowid-ordered transition spine.
  2. NEW page /p/[slug]/[mid] (app/app/p/[slug]/[mid]/page.tsx + not-found.tsx):
     the milestone full page - station/ledger facts, RUN TIME + TOKENS stamps
     (CF-S34 ONE SOURCE), the receipt chain (CF-S24), the state history (the
     transitions spine), recorded outputs (R3 honest slot), the comment stack
     (CF-S29 spine, read-only; composer = CF-S28, digest = CF-S30 honest slots).
     Ids resolve against BOTH canonical domains (spine station OR ledger row);
     pubproj laws (unknown/hidden 404, draft private to strangers); the 404
     boundary NAMES the rule. cacheComponents law: instant=false +
     headers()/connection() = served at request time, never prerendered.
  3. milestone-cards.tsx: the OPEN FULL PAGE link per card (encodeURIComponent -
     ledger ids can carry spaces and slashes).

Laws exercised:
  - spine station page: facts + stamps == independent Python math + the receipt
    chain == independent SQL (ONE SOURCE) + the history spine + outputs
  - ledger row page: the ledger record renders + the honest absence of spine
    history is NAMED + a ledger-id-bound receipt renders on the page
  - never-closed station: honest absence (no RUN TIME), state claimed
  - dynamic law: an anonymous comment POST shows on the NEXT page request,
    no restart (the page is served at request time)
  - pubproj laws: unknown project 404, takedown-hidden 404, draft stranger
    404, draft owner 200 (forged cf_session, the CF-S29 pattern)
  - unknown milestone: 404 + the rule NAMED on the boundary ("rows are never
    invented")
  - card contract: the OPEN FULL PAGE literal ships in the built chunks
    (DOM rendering = browser lane, recorded in the runlog)
  - regressions: /api/milestones + /api/pubproj + /api/milestones-runtime +
    /api/milestones-spend shape intact
  - the tracked DB is never touched (size + mtime identical; never opened)

Runs against a THROWAWAY copy of compute-fund.db (server pointed at it via
CF_DB_PATH). The copy (+ sidecars) and the server log are deleted at the end
(tree-kill FIRST per the step-5 harness note; retry for Windows locks).
Dev server on :3125. Usage: python scripts/verify-cf-s31-milestone-page.py
Exit code: 0 = all checks pass, 1 = at least one FAIL.

MAIN-port provenance (CF-S31 BUILD STEP 1 port, claim ea2ab8a): byte-identical
copy of the sandbox 8fd8c06 blob (sha256[:16] 7f6b2741f8b3d072, git blob
56d37a8ed8) - FIRST RUN on main 18/18 ALL PASS exit 0, ZERO environment
divergence, no hunks; this note is the only edit and the note-edited file
RE-RUNS (the final-rerun law). Product-side record: page.tsx landed in the
sandbox ee8a46d shape (the 8fd8c06 step-1 blob + the one recorded CF-S28
step-2 deferred composer-slot hunk - claim 9add973, trigger fired with this
landing); the recorded CF-S28 step-2 VIEW COMMENTS retarget fired here
(/listen/<slug>#<mid> -> /p/<slug>/<mid>); the s28s2 literals survive (no
href assertion there - harness-read verified).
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
DB_COPY = os.path.join(APP, "cf-verify-cfs31.db")
SERVER_LOG = os.path.join(ROOT, "verify-3125-s31.log")
ENV_LOCAL = os.path.join(APP, ".env.local")
PORT = 3125
BASE_URL = f"http://127.0.0.1:{PORT}"

CF_ID = "prj_ac5a064f8f644b5d"          # compute-fund (the first project)
CF_SLUG = "compute-fund"
CV_SLUG = "comfyui-video-ui"            # the second real project (pubproj witness)
LEDGER_MILESTONE = "CF-S13"             # a real ledger row of compute-fund
LEDGER_NOTE_FRAG = "Gui CONFIRMED MCP-first"   # stable text inside the CF-S13 note
LEDGER_PROOF_FRAG = "MCP-SPEC-COMPUTE-FUND.md" # the CF-S13 row's proof link

TOK_ID = "***"
RAW_TOK = "cfa_" + hashlib.sha256(b"e2e-cfs31-verify-token").hexdigest()
AGENT_NAME = "e2e-cfs31-verifier"
ALL_SCOPES = ["propose", "claim", "close", "note"]

# Seeded stations (fixed ids, deleted first - idempotent).
MSN_A = "msn_e2e_cfs31_a"    # full lifecycle: proposed -> claimed -> closed
MSN_D = "msn_e2e_cfs31_d"    # claimed, never closed (honest absence)
MSN_DR = "msn_e2e_cfs31_dr"  # a station on the DRAFT project (owner-200 half)
INTENT_A = "e2e s31: prove the milestone full page renders the spine"
DONE_A = "the page shows facts + stamps + receipts + history + comments"
WORK_NOTES_A = "e2e s31: the fixture work-notes body"
OUTPUT_REF = "https://example.org/e2e-cfs31-output-1"
T_A0 = "2026-12-20T09:00:00.000Z"   # proposed (birth)
T_A1 = "2026-12-21T10:00:00.000Z"   # claimed
T_A2 = "2026-12-21T10:45:00.000Z"   # closed (delivered) -> 2700s cycle
T_D1 = "2026-12-22T14:00:00.000Z"   # claim only (MSN_D)

P_H_ID = "prj_e2e_cfs31_hidden"      # takedown-hidden fixture
P_H_SLUG = "e2e-cfs31-hidden"
P_D_ID = "prj_e2e_cfs31_draft"       # draft fixture (private to strangers)
P_D_SLUG = "e2e-cfs31-draft"

REC_A = [("0", 1000, 500, 0.21), ("1", 200, 100, 0.03), ("2", 300, 200, 0.0)]
REC_LED = ("led", 700, 300, 0.05)    # ledger-id bound (CF-S13)
PROOF_URL = "https://github.com/commonweavelabs-crypto/compute-fund/commit/dc5a851"
CMT_ANON_BODY = "e2e s31: an anonymous witness body"
CMT_OWNER_BODY = "e2e s31: the owner named comment body"
DYN_BODY = "e2e s31 dynamic-law witness body"

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))


def js(body):
    try:
        return json.loads(body)
    except ValueError:
        return None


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


def req(method, path, cookie=None, payload=None, timeout=90):
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    if cookie:
        headers["Cookie"] = f"cf_session={cookie}"
    raw = json.dumps(payload) if payload is not None else None
    return http_req(method, BASE_URL + path, headers=headers, raw_body=raw, timeout=timeout)


def page(path, cookie=None, timeout=90):
    """GET an HTML page (the milestone full page lane). React SSR splits
    adjacent text nodes with <!-- --> markers (React 18/19 streaming), so
    substring assertions run on the comment-stripped HTML (norm)."""
    headers = {"Cookie": f"cf_session={cookie}"} if cookie else {}
    status, body = http_req("GET", BASE_URL + path, headers=headers, timeout=timeout)
    return status, re.sub(r"<!--.*?-->", "", body, flags=re.S)


def ts_secs(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def ro_query(sql, params=()):
    """Read-only query against the copy with a GUARANTEED close - a crashed
    check must never leave a handle behind that defeats the cleanup delete
    (the CF-S34 first-run lesson)."""
    db = sqlite3.connect(f"file:{DB_COPY}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        return db.execute(sql, params).fetchone()
    finally:
        db.close()


def read_secret():
    """CF_AUTH_SECRET from app/.env.local if present, else the dev default.
    Never printed (the CF-S29 harness discipline)."""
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
    """The forged cf_session (lib/auth.ts shape: userId.expiry.hmac, payload
    '<userId>.<expiry>', key = the secret). The CF-S29 pattern verbatim."""
    expiry = int(time.time() * 1000) + 30 * 86400 * 1000
    payload = f"{uid}.{expiry}"
    sig = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def seed(db):
    """Idempotent PRE-server seed: schema.sql (CREATE IF NOT EXISTS) + the
    e2e fixtures (fixed ids, deleted first). NOTE (the step-5 harness
    lesson): receipts bound to a milestone are seeded POST-drift (seed_post) -
    receipts.milestone_id is a lazy drift column the server's first getDb()
    adds; a pre-server insert would die."""
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("PRAGMA busy_timeout = 5000")
    db.execute("DELETE FROM receipts WHERE id LIKE 'rec_e2e_cfs31_%'")
    db.execute("DELETE FROM milestone_comments WHERE id LIKE 'cmt_e2e_cfs31_%'")
    db.execute("DELETE FROM milestone_transitions WHERE milestone_id LIKE 'msn_e2e_cfs31_%'")
    db.execute("DELETE FROM milestones WHERE id LIKE 'msn_e2e_cfs31_%'")
    db.execute("DELETE FROM agent_tokens WHERE id = ?", (TOK_ID,))
    db.execute("DELETE FROM projects WHERE id IN (?, ?)", (P_H_ID, P_D_ID))
    cf = db.execute("SELECT id, owner_id, cfq_id FROM projects WHERE slug = ?", (CF_SLUG,)).fetchone()
    assert cf is not None, "compute-fund missing from the corpus"
    owner_name = db.execute("SELECT display_name FROM users WHERE id = ?", (cf["owner_id"],)).fetchone()
    assert owner_name is not None, "compute-fund owner missing from the corpus"
    # scratch projects FIRST (the FK order): the draft fixture carries a station
    # (MSN_DR), and milestones.project_id REFERENCES projects(id).
    cols = {c[1] for c in db.execute("PRAGMA table_info(projects)").fetchall()}
    for pid, slug, name, status, hidden in [
        (P_H_ID, P_H_SLUG, "E2E s31 hidden fixture", "active", True),
        (P_D_ID, P_D_SLUG, "E2E s31 draft fixture", "draft", False),
    ]:
        values = {"id": pid, "cfq_id": f"CFQ-2026-999{43 if hidden else 44}", "owner_id": cf["owner_id"],
                  "slug": slug, "name": name, "status": status}
        for cid, cname, ctype, notnull, dflt, pk in db.execute("PRAGMA table_info(projects)").fetchall():
            if cname in values or cname not in cols:
                continue
            if notnull and not dflt and not pk:
                values[cname] = 0 if "INT" in ctype.upper() or "REAL" in ctype.upper() else "e2e placeholder"
        if hidden and "hidden_at" in cols:
            values["hidden_at"] = "2026-12-23T00:00:00.000Z"
        if "claimed" in cols:
            values["claimed"] = 1
        names = list(values)
        db.execute(
            f"INSERT INTO projects ({', '.join(names)}) VALUES ({', '.join('?' for _ in names)})",
            [values[n] for n in names],
        )
    db.execute(
        "INSERT INTO agent_tokens (id, token_hash, user_id, project_id, agent_name, scopes, created_at, revoked_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, NULL)",
        (TOK_ID, hashlib.sha256(RAW_TOK.encode()).hexdigest(), cf["owner_id"], cf["id"],
         AGENT_NAME, json.dumps(ALL_SCOPES), "2026-12-23T00:00:00.000Z"),
    )
    # station headers (rich fields - the page renders them) + transitions.
    db.execute(
        "INSERT INTO milestones (id, project_id, title, intent, question_list, budget_claimed,"
        " done_criteria, falsified_by, mark, author_token_id, author_user_id, author_agent_name, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, NULL, 'proposal', ?, NULL, ?, ?)",
        (MSN_A, cf["id"], "e2e s31 full-lifecycle fixture", INTENT_A,
         json.dumps(["Did the page render the station?", "Did the stamps match?"]), 12.0,
         DONE_A, TOK_ID, AGENT_NAME, "2026-12-19T00:00:00.000Z"),
    )
    db.execute(
        "INSERT INTO milestones (id, project_id, title, intent, question_list, budget_claimed,"
        " done_criteria, falsified_by, mark, author_token_id, author_user_id, author_agent_name, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, NULL, NULL, ?)",
        (MSN_D, cf["id"], "e2e s31 claimed-never-closed fixture", "e2e s31: honest-absence witness",
         "[]", 0.0, "", TOK_ID, "2026-12-19T00:00:00.000Z"),
    )
    db.execute(
        "INSERT INTO milestones (id, project_id, title, intent, question_list, budget_claimed,"
        " done_criteria, falsified_by, mark, author_token_id, author_user_id, author_agent_name, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL, NULL, NULL, ?)",
        (MSN_DR, P_D_ID, "e2e s31 draft-project station", "e2e s31: the draft-owner half",
         "[]", 0.0, "", "2026-12-19T00:00:00.000Z"),
    )

    def tr(mid, transition, from_s, to_s, ts, agent=None, proof=None, work=None,
           outputs=None, outcome=None):
        db.execute(
            "INSERT INTO milestone_transitions (id, milestone_id, project_id, transition, from_state,"
            " to_state, agent_token_id, author_user_id, author_agent_name, proof_url, work_notes,"
            " outputs, note, outcome, ts)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, NULL, ?, ?)",
            (f"mtr_e2e_cfs31_{mid[-1]}_{transition}", mid,
             cf["id"] if mid != MSN_DR else P_D_ID, transition, from_s, to_s,
             TOK_ID if agent else None, agent, proof, work, outputs, outcome, ts),
        )
    tr(MSN_A, "proposed", None, "planned", T_A0, agent=AGENT_NAME)
    tr(MSN_A, "claimed", "planned", "claimed", T_A1, agent=AGENT_NAME)
    tr(MSN_A, "closed", "claimed", "delivered", T_A2, agent=AGENT_NAME,
       proof=PROOF_URL, work=WORK_NOTES_A,
       outputs=json.dumps([OUTPUT_REF]), outcome="delivered")
    tr(MSN_D, "claimed", "planned", "claimed", T_D1)
    tr(MSN_DR, "proposed", None, "planned", T_D1)
    # the comment stack (milestone_comments is in schema.sql's CREATE - pre-server OK).
    db.execute(
        "INSERT INTO milestone_comments (id, project_id, milestone_id, author_user_id,"
        " standing_snapshot, kind, reason, body, created_at)"
        " VALUES (?, ?, ?, NULL, 0, 'comment', NULL, ?, ?)",
        ("cmt_e2e_cfs31_anon", cf["id"], MSN_A, CMT_ANON_BODY, "2026-12-22T08:00:00.000Z"),
    )
    db.execute(
        "INSERT INTO milestone_comments (id, project_id, milestone_id, author_user_id,"
        " standing_snapshot, kind, reason, body, created_at)"
        " VALUES (?, ?, ?, ?, 7, 'comment', NULL, ?, ?)",
        ("cmt_e2e_cfs31_owner", cf["id"], MSN_A, cf["owner_id"], CMT_OWNER_BODY, "2026-12-22T09:00:00.000Z"),
    )
    db.commit()
    return owner_name["display_name"]


def seed_post(db):
    """POST-drift seed (the step-5 harness lesson): the milestone-bound
    receipts - receipts.milestone_id is the CF-S24 lazy drift column the
    server's first getDb() adds. Idempotent (fixed ids, deleted first)."""
    db.execute("DELETE FROM receipts WHERE id LIKE 'rec_e2e_cfs31_%'")
    cf = db.execute("SELECT id, cfq_id FROM projects WHERE slug = ?", (CF_SLUG,)).fetchone()
    for suf, tin, tout, cost in REC_A:
        db.execute(
            "INSERT INTO receipts (id, project_id, cfq_id, ts, model, kind, tokens_in, tokens_out,"
            " cost_usd, outcome, output_hash, agent_token_id, milestone_id)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (f"rec_e2e_cfs31_a{suf}", cf["id"], cf["cfq_id"], "2026-12-21T11:00:00.000Z",
             "qwen3:8b", "ops", tin, tout, cost, "success",
             f"e2e-cfs31-output-hash-{suf}", TOK_ID, MSN_A),
        )
    # a ledger-id bound receipt (CF-S13): the page's receipt chain works across
    # BOTH canonical domains (the CF-S24 binding law).
    db.execute(
        "INSERT INTO receipts (id, project_id, cfq_id, ts, model, kind, tokens_in, tokens_out,"
        " cost_usd, outcome, output_hash, agent_token_id, milestone_id)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?)",
        (f"rec_e2e_cfs31_{REC_LED[0]}", cf["id"], cf["cfq_id"], "2026-12-21T12:00:00.000Z",
         "qwen3:8b", "ops", REC_LED[1], REC_LED[2], REC_LED[3], "success",
         "e2e-cfs31-ledger-hash", LEDGER_MILESTONE),
    )
    db.commit()


def chunks_contain(needle):
    """The built-chunk grep (the CF-S18 precedent: a client-component literal
    ships in the served chunks; DOM rendering itself = browser lane)."""
    hits = 0
    static_dir = os.path.join(APP, ".next", "static")
    for dirpath, _dirs, files in os.walk(static_dir):
        for f in files:
            p = os.path.join(dirpath, f)
            try:
                with open(p, "rb") as fh:
                    if needle.encode() in fh.read():
                        hits += 1
            except OSError:
                continue
    return hits


def main():
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    real_stat_before = os.stat(DB_REAL)   # stat ONLY - never open the tracked DB (step-6 lesson)

    # 16 FIRST (before the dev server can rewrite .next): the card link literal
    # in the build output that just ran (the gates ran before this harness).
    hits = chunks_contain("OPEN FULL PAGE")
    check("16 card contract: OPEN FULL PAGE literal ships in the built chunks",
          hits > 0, f"{hits} chunk file(s)")

    shutil.copyfile(DB_REAL, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    db.row_factory = sqlite3.Row
    owner_name = seed(db)
    db.close()
    print(f"seeded {DB_COPY} (copy; tracked DB untouched)")

    server = subprocess.Popen(
        f"npm run dev -- -p {PORT}",
        shell=True, cwd=APP,
        env={**os.environ, "CF_DB_PATH": DB_COPY},
        stdout=open(SERVER_LOG, "w"),
        stderr=subprocess.STDOUT,
    )
    try:
        # 1: server up (poll the runtime endpoint - the first hit compiles the
        #    route and runs the lazy DB init on the copy).
        up = False
        for _ in range(90):
            try:
                s, _ = http_req("GET", BASE_URL + f"/api/milestones-runtime/{CF_SLUG}", timeout=5)
                up = s == 200
                if up:
                    break
            except OSError:
                time.sleep(2)
        check("1 server up on :3125 (dev, CF_DB_PATH=copy)", up,
              "" if up else "no 200 from /api/milestones-runtime within 180s")
        if not up:
            return 1

        # POST-drift seed (the step-5 harness lesson): receipts.milestone_id.
        db = sqlite3.connect(DB_COPY)
        db.row_factory = sqlite3.Row
        seed_post(db)
        db.close()

        # 2: the copy carries the spine schema + the CF-S24 drift mark.
        db = sqlite3.connect(DB_COPY)
        db.row_factory = sqlite3.Row
        tabs = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        rcols = {c[1] for c in db.execute("PRAGMA table_info(receipts)")}
        db.close()
        check("2 copy schema: spine tables + receipts.milestone_id",
              {"milestones", "milestone_transitions", "agent_tokens", "milestone_comments"} <= tabs
              and "milestone_id" in rcols,
              "tables_ok=%s col=%s" % ({"milestones", "milestone_transitions", "agent_tokens", "milestone_comments"} <= tabs,
                                       "milestone_id" in rcols))

        # warm-up: the first hit compiles the NEW route (dev-mode compile can
        # be slow; the build output exists but dev recompiles on demand).
        page(f"/p/{CF_SLUG}/{MSN_A}", timeout=150)

        # 3: the spine station page - facts render.
        s, html = page(f"/p/{CF_SLUG}/{MSN_A}")
        check("3 station page 200: title + intent + done_criteria + state + badges",
              s == 200 and "e2e s31 full-lifecycle fixture" in html and INTENT_A in html
              and DONE_A in html and "delivered" in html and "community proposal" in html
              and f"agent: {AGENT_NAME}" in html and "$12.00" in html,
              f"http {s}")

        # 4: the stamps - RUN TIME == independent timedelta, TOKENS == independent SQL.
        exp_secs = ts_secs(T_A2) - ts_secs(T_A1)   # 2700.0
        exp_h = f"{int(exp_secs // 60)}m {int(exp_secs % 60)}s"   # the page's format
        sql4 = ro_query(
            "SELECT COALESCE(SUM(tokens_in),0) AS ti, COALESCE(SUM(tokens_out),0) AS t_o,"
            " COUNT(*) AS n FROM receipts WHERE project_id = ? AND milestone_id = ?",
            (CF_ID, MSN_A))
        check("4 station stamps: RUN TIME == independent math, TOKENS == independent SQL",
              s == 200 and exp_h in html and f"({int(exp_secs)}s claim" in html
              and f"TOKENS BURNED {sql4['ti']}→{sql4['t_o']}" in html
              and f"{sql4['n']} runs on record" in html,
              f"expected {exp_h} / {int(exp_secs)}s / {sql4['ti']}→{sql4['t_o']} / {sql4['n']} runs")

        # 5: the receipt chain - the three bound receipts render (agent joined).
        check("5 receipt chain: 3 bound receipts render (tokens + model + cost + agent name)",
              s == 200 and "1000→500" in html and "200→100" in html and "300→200" in html
              and "qwen3:8b" in html and "$0.21" in html and f"by {AGENT_NAME}" in html,
              f"http {s}")

        # 6: the state history - the transitions spine renders oldest-first.
        check("6 state history: proposed/claimed/closed + proof + work notes + actor",
              s == 200 and "proposed · (birth) → planned" in html
              and "claimed · planned → claimed" in html
              and "closed · claimed → delivered" in html
              and PROOF_URL in html and WORK_NOTES_A in html
              and f"by {AGENT_NAME}" in html,
              f"http {s}")

        # 7: outputs - the recorded ref renders + the R3 honest slot is named.
        check("7 outputs: recorded ref renders + the R3 honest-absence slot named",
              s == 200 and OUTPUT_REF in html and "R3 artifact rail" in html,
              f"http {s}")

        # 8: the comment stack - anonymous + owner named + standing + honest slots.
        check("8 comment stack: anon + owner named + standing + CF-S28/CF-S30 slots named",
              s == 200 and "anonymous" in html and CMT_ANON_BODY in html
              and owner_name in html and CMT_OWNER_BODY in html and "standing 7" in html
              and "CF-S28" in html and "CF-S30" in html,
              f"http {s}")

        # 9: the DYNAMIC law - an anonymous comment POST shows on the NEXT
        #    page request, no restart (the page is served at request time).
        s_post, b_post = req("POST", "/api/comments", payload={
            "project_slug": CF_SLUG, "milestone_id": MSN_A, "kind": "comment", "body": DYN_BODY})
        s_after, html_after = page(f"/p/{CF_SLUG}/{MSN_A}")
        check("9 dynamic law: comment POST -> next page request shows it (no restart)",
              s_post == 200 and s_after == 200 and DYN_BODY in html_after,
              f"post {s_post} page {s_after}")

        # 10: the ledger row page - the ledger record renders + the honest
        #     absence of spine history is NAMED + the ledger-bound receipt shows.
        s10, h10 = page(f"/p/{CF_SLUG}/{LEDGER_MILESTONE}")
        check("10 ledger row page: record + proof + honest absence named + bound receipt",
              s10 == 200 and LEDGER_NOTE_FRAG in h10 and LEDGER_PROOF_FRAG in h10
              and "the protocol spine carries no transitions" in h10
              and "700→300" in h10,
              f"http {s10}")

        # 11: the never-closed station - honest absence, state claimed.
        s11, h11 = page(f"/p/{CF_SLUG}/{MSN_D}")
        check("11 never-closed station: honest absence (no RUN TIME), state claimed",
              s11 == 200 and "claimed" in h11 and "no RUN TIME yet" in h11,
              f"http {s11}")

        # 12-13: the draft law, both halves (stranger 404 / owner 200).
        s12, _ = page(f"/p/{P_D_SLUG}/{MSN_DR}")
        cookie = token_for(
            ro_query("SELECT owner_id FROM projects WHERE slug = ?", (CF_SLUG,))["owner_id"],
            read_secret())
        s13, h13 = page(f"/p/{P_D_SLUG}/{MSN_DR}", cookie=cookie)
        check("12-13 draft law: stranger 404 / owner 200 (forged cf_session)",
              s12 == 404 and s13 == 200 and "e2e s31 draft-project station" in h13,
              f"stranger {s12} owner {s13}")

        # 14: the unknown milestone - 404 + the rule NAMED on the boundary.
        s14, h14 = page(f"/p/{CF_SLUG}/msn_no_such_e2e")
        check("14 unknown milestone: 404 + the rule named (rows are never invented)",
              s14 == 404 and "rows are never invented" in h14,
              f"http {s14}")

        # 15: unknown project + takedown-hidden project -> 404.
        s15a, _ = page("/p/no-such-project-e2e/whatever")
        s15b, _ = page(f"/p/{P_H_SLUG}/whatever")
        check("15 page laws: unknown project 404, takedown-hidden 404",
              s15a == 404 and s15b == 404, f"{s15a}/{s15b}")

        # 17: regressions - the consumed surfaces stay healthy.
        s17a, b17a = req("GET", f"/api/milestones/{CF_SLUG}")
        d17a = js(b17a) or {}
        s17b, _ = req("GET", f"/api/pubproj/{CV_SLUG}")
        s17c, b17c = req("GET", f"/api/milestones-runtime/{CF_SLUG}")
        s17d, b17d = req("GET", f"/api/milestones-spend/{CF_SLUG}")
        d17d = js(b17d) or {}
        check("17 regressions: milestones + pubproj + runtime + spend shape intact",
              s17a == 200 and isinstance(d17a.get("rows"), list) and s17b == 200
              and s17c == 200 and isinstance((js(b17c) or {}).get("stations"), list)
              and s17d == 200 and isinstance(d17d.get("spend"), list),
              f"{s17a}/{s17b}/{s17c}/{s17d}")

        # 18: the tracked DB is untouched (size + mtime; never opened by anyone).
        real_stat_after = os.stat(DB_REAL)
        check("18 tracked DB untouched (size + mtime identical)",
              real_stat_before.st_size == real_stat_after.st_size
              and real_stat_before.st_mtime == real_stat_after.st_mtime,
              f"{real_stat_before.st_size}->{real_stat_after.st_size} bytes")
    finally:
        # tree-kill FIRST (the step-5 harness note: zombie npm children hold
        # file handles on Windows and defeat the delete retry otherwise).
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
        check("19 cleanup verified (copy + sidecars + server log deleted)", not leftovers,
              "" if not leftovers else str(leftovers))

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    total = len(RESULTS)
    fails = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{passed}/{total} checks passed - " + ("ALL PASS" if not fails else f"FAILURES: {fails}"))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())