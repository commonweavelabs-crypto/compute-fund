"""CF-S13 step 2 (agent verb routes + milestone spine) scripted e2e
(Quinn, 2026-12-22, sandbox quinn/run-2026-12-21; PORTED to the main tree
2026-12-23 by Quinn - chain-runner fast resume).

MAIN-REPO PORT ADAPTATIONS (recorded, product laws unchanged):
- Mint fixture calls target the MAIN step-1 API: POST /api/agents
  {projectId (id or slug), agentName, scopes[]} - the sandbox used
  /api/account/agents {slug, agent_name}. The main mint response carries no
  row id, so the token ids are resolved from the copy DB by sha256(raw).
- The DB copy includes WAL/SHM sidecars when present (step-1 harness
  convention), and a tracked-DB sha256 before/after check joins the laws
  (check 28 - the step-1 verify script's convention).
- Everything else is the proven sandbox harness verbatim: same 27 laws, same
  fixtures, same throwaway-copy discipline.

MCP spec of record: docs/SPECS/MCP-SPEC-COMPUTE-FUND.md sections 3/4/5 +
section 8 build order step 2: REST verbs app/app/api/agent/{propose,claim,
close,note} + append-only milestone spine (receipts + events per write) +
ownership gate (section 4 claim law) + rate limits (hourly per token +
per-project write serialization) + honeypot fake-success.

Runs against a THROWAWAY copy of compute-fund.db (server pointed at it via
CF_DB_PATH) on port 3117 - the tracked DB is never touched by the server, and
the copy (+ any -shm/-wal sidecars) is deleted at the end. Idempotent: the
seed deletes previous e2e rows (fixed ids) before inserting.

Server mode (E2E_SERVER_MODE, default "dev"): same contract as the P2-09 /
step-1 harness - "start" (npx next start) is read-only on .next, so the e2e
coexists with the 3115 review instance (the .next-conflict law).

Fixtures:
  P1 e2e-ag2-claimed  - CLAIMED project, owner U_OWNER, roadmap_source set
  P2 e2e-ag2-open     - UNCLAIMED project, owner U_OWNER (open gates)
  Tokens minted via the step-1 API (owner): T_full (all 4 scopes, P1),
  T_prop (propose only, P2), T_rate (note only, P1 - rate-limit victim).
  Two tokens seeded DIRECTLY in the copy DB (the API mint is owner-only by
  law, so these fixtures cannot come through it): T_stranger (outsider user,
  P1, all scopes) and T_revoked (owner, P2, revoked_at set).

Checks (30 = the 27 laws below + 2 fixture-mint checks 7a/7b + check 28, the
main-repo port addition: tracked-DB sha256 before == after):
  1  server up on :3117
  2  DB drift migration ran on the copy: events CHECK includes 'milestone',
     receipts carries agent_token_id (db.ts lazy-init rebuild + addCol)
  3  honeypot: filled `website` + NO auth -> fake 200 {ok:true}, no
     receipt_id/milestone_id, NOTHING stored (milestone count unchanged)
  4  no auth on all four verbs                     -> 401 x4
  5  malformed bearer / unknown cfa_ token         -> 401 x2
  6  revoked token                                 -> 401
  7  missing slug                                  -> 400
  8  unknown slug                                  -> 404
  9  token scoped to P1 aims at P2                 -> 403 (one-project law)
 10  scope OFF: T_prop (propose) tries claim      -> 403 (scope named)
 11  ownership on a claimed project: T_stranger propose AND claim -> 403 x2
 12  propose missing title/intent/done_criteria   -> 422 + fields named
 13  propose happy path on P1                     -> 200 state 'planned';
     DB: milestone header (mark proposal, author badge) + 'proposed'
     transition NULL->planned + receipts row (kind milestone, token id,
     output_hash milestone:propose:<msn>) + events row (kind milestone,
     ref_id msn) + last_used_at stamped
 14  propose on UNCLAIMED P2 (open gate)          -> 200 state
     'community-proposal'
 15  claim planned -> 200 state 'claimed', claimant = agent name;
     transition claimed planned->claimed
 16  claim again (not planned)                    -> 409
 17  claim unknown milestone id                   -> 404
 18  claim ANOTHER project's milestone            -> 404 (ownership-safe)
 19  close without proof_url                      -> 422 + rule NAMES proof
 20  close delivered (with proof)                 -> 200 state 'delivered';
     transition closed claimed->delivered, proof + outcome stored
 21  close outcome=failure                        -> 200 state 'failed' +
     failure_analysis_id; the failure analysis copies falsified_by from the
     PROJECT RECORD - a body-supplied falsified_by NEVER rides along
 22  note on a delivered milestone                -> 200, state UNCHANGED
     (a note never moves the machine); noted row from=to=delivered
 23  second note                                  -> append-only: 2 noted
     rows for the station
 24  note unknown milestone                       -> 404
 25  per-project serialization: 6 PARALLEL notes  -> all 200, all 6 stored
 26  rate limit: 60 seeded writes for T_rate, the 61st -> 429 + Retry-After
 27  regression: GET /api/milestones/<slug> (Hermes transit route) still
    200 with the stations payload over the migrated schema
 28  tracked compute-fund.db untouched (sha256 before == after) - the
    main-repo port addition (step-1 verify convention)

Usage: E2E_SERVER_MODE=start python scripts/e2e-cf-s13-step2-verbs.py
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
DB_COPY = os.path.join(APP, "cf-e2e-cfs13s2.db")
ENV_LOCAL = os.path.join(APP, ".env.local")
PORT = 3117
BASE_URL = f"http://127.0.0.1:{PORT}"
SERVER_MODE = os.environ.get("E2E_SERVER_MODE", "dev").strip().lower()

U_OWNER = "u_e2e_ag2_owner"
U_OUTSIDER = "u_e2e_ag2_outsider"
P1_ID = "prj_e2e_ag2_claimed"
P1_SLUG = "e2e-ag2-claimed"
P2_ID = "prj_e2e_ag2_open"
P2_SLUG = "e2e-ag2-open"
P1_FALSIFIED = "the e2e record: a close row without proof rides along"
AGENT_FULL = "alpha2-e2e"
AGENT_PROP = "beta2-e2e"
AGENT_RATE = "delta2-e2e"
AGENT_STRANGER = "gamma2-e2e"
AGENT_REVOKED = "epsilon2-e2e"
ALL_SCOPES = ["propose", "claim", "close", "note"]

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


def req(method, path, token=None, bearer=None, payload=None, timeout=90):
    """Returns (status, body_text, headers). `token` = cf_session cookie,
    `bearer` = Authorization header (the agent verbs' credential)."""
    url = BASE_URL + path
    data = json.dumps(payload).encode() if payload is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        r.add_header("Content-Type", "application/json")
    if token:
        r.add_header("Cookie", f"cf_session={token}")
    if bearer:
        r.add_header("Authorization", f"Bearer {bearer}")
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace"), dict(resp.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), dict(e.headers)


def js(body):
    try:
        return json.loads(body)
    except ValueError:
        return None


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def seed(db):
    """Idempotent seed: clear previous e2e rows (fixed ids), insert users +
    two projects + two directly-seeded tokens. schema.sql is applied first -
    exactly what the server's lazy init does; CREATE TABLE IF NOT EXISTS is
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
               (U_OWNER, "e2e-ag2-owner@test.local", "x", "E2E Verbs Owner", "user"))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, role) VALUES (?, ?, ?, ?, ?)",
               (U_OUTSIDER, "e2e-ag2-outsider@test.local", "x", "E2E Verbs Outsider", "user"))
    cols = {c[1] for c in db.execute("PRAGMA table_info(projects)").fetchall()}
    for pid, slug, claimed, name in (
        (P1_ID, P1_SLUG, 1, "E2E verbs project (claimed)"),
        (P2_ID, P2_SLUG, 0, "E2E verbs project (unclaimed)"),
    ):
        explicit = {
            "id": pid, "cfq_id": "CFQ-2026-99902" if claimed else "CFQ-2026-99903", "owner_id": U_OWNER,
            "slug": slug, "name": name,
            "one_liner": "e2e: agent verb spine - propose/claim/close/note",
            "question": "Given the e2e corpus, do the step-2 verbs enforce sections 3/4/5?",
            "data_inputs": "e2e placeholder", "method": '["qwen3:8b"]',
            "deliverable": "four REST verbs on one append-only spine",
            "done_criteria": "27 scripted checks pass verbatim",
            "falsified_by": P1_FALSIFIED,
            "review_process": "e2e placeholder",
            "budget_credits": 100, "deadline": "2027-06-30", "assumptions": "e2e placeholder",
            "status": "active",
        }
        if "roadmap_source" in cols:
            explicit["roadmap_source"] = "docs/MILESTONES.md"  # Hermes transit route regression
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
    # Directly-seeded tokens (the API mint is owner-only by law - these two
    # fixtures cannot come through it). Raw values are deterministic; the DB
    # carries only the sha256 (store-at-mint law holds for seeds too).
    # MAIN-REPO PORT: raw tokens carry the MAIN shape (cfa_ + 32 hex, the
    # step-1 mint) - the sandbox seeded full sha256 hex (64), which made the
    # verb's shape gate answer 401 where these fixtures must exercise the
    # hash-hit branches (stranger -> ownership 403, revoked -> 401).
    raw_stranger = "cfa_" + hashlib.sha256(b"e2e-step2-stranger").hexdigest()[:32]
    raw_revoked = "cfa_" + hashlib.sha256(b"e2e-step2-revoked").hexdigest()[:32]
    db.execute(
        "INSERT INTO agent_tokens (id, token_hash, user_id, project_id, agent_name, scopes, created_at, revoked_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, NULL)",
        ("agt_e2e_ag2_stranger", hashlib.sha256(raw_stranger.encode()).hexdigest(),
         U_OUTSIDER, P1_ID, AGENT_STRANGER, json.dumps(ALL_SCOPES), now_iso()),
    )
    db.execute(
        "INSERT INTO agent_tokens (id, token_hash, user_id, project_id, agent_name, scopes, created_at, revoked_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ("agt_e2e_ag2_revoked", hashlib.sha256(raw_revoked.encode()).hexdigest(),
         U_OWNER, P2_ID, AGENT_REVOKED, json.dumps(ALL_SCOPES), now_iso(), now_iso()),
    )
    db.commit()
    return raw_stranger, raw_revoked


def main():
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    secret = read_secret()
    tok_owner = token_for(U_OWNER, secret)
    tok_outsider = token_for(U_OUTSIDER, secret)

    shutil.copyfile(DB_REAL, DB_COPY)
    # Step-1 harness convention: copy the WAL/SHM sidecars too when present,
    # so the copy sees every committed frame.
    for suffix in ("-wal", "-shm"):
        src = DB_REAL + suffix
        if os.path.exists(src):
            shutil.copyfile(src, DB_COPY + suffix)
    real_hash_before = sha256_file(DB_REAL)
    db = sqlite3.connect(DB_COPY)
    db.row_factory = sqlite3.Row
    raw_stranger, raw_revoked = seed(db)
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
    t_full = ""   # raw tokens, filled from the mint responses
    t_prop = ""
    t_rate = ""
    id_full = ""
    id_rate = ""
    msn1 = msn2 = msn3 = msn4 = ""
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

        # Warm the server's lazy DB init first: the homepage may be served
        # from prerendered static HTML and never call getDb(), so the drift
        # migration (receipts.agent_token_id + the events rebuild) has not
        # run yet. Any DB-touching route forces it.
        req("GET", f"/api/milestones/{P1_SLUG}")

        # 2: the schema drift ran on the copy (server lazy init)
        rcpt_cols = {c[1] for c in db.execute("PRAGMA table_info(receipts)").fetchall()}
        ev_sql = (db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='events'")
                  .fetchone()["sql"] or "")
        check("2 DB drift on copy: receipts.agent_token_id + events CHECK 'milestone'",
              "agent_token_id" in rcpt_cols and "'milestone'" in ev_sql,
              f"cols={sorted(rcpt_cols)[:4]}... ev_has_milestone={'milestone' in ev_sql}")

        # 3: honeypot - fake success, nothing stored, checked BEFORE auth
        n_before = db.execute("SELECT COUNT(*) AS n FROM milestones WHERE project_id IN (?, ?)",
                              (P1_ID, P2_ID)).fetchone()["n"]
        s, b, _ = req("POST", "/api/agent/propose",
                      payload={"slug": P2_SLUG, "title": "bot bait", "website": "http://spam.example"})
        d = js(b) or {}
        n_after = db.execute("SELECT COUNT(*) AS n FROM milestones WHERE project_id IN (?, ?)",
                             (P1_ID, P2_ID)).fetchone()["n"]
        check("3 honeypot: filled website + no auth -> fake 200, NOTHING stored",
              s == 200 and d.get("ok") is True and "receipt_id" not in d
              and "milestone_id" not in d and n_after == n_before,
              f"status={s} milestones {n_before}->{n_after}")

        # 4: the surface is identity-gated, all four verbs
        ok4 = True
        for verb in ("propose", "claim", "close", "note"):
            s, _, _ = req("POST", f"/api/agent/{verb}", payload={"slug": P1_SLUG})
            ok4 = ok4 and s == 401
        check("4 no auth on all four verbs -> 401 x4", ok4)

        # 5: malformed / unknown tokens. MAIN-REPO PORT: the unknown-token
        # fixture carries the MAIN token shape (cfa_ + 32 hex, the step-1 mint)
        # so it exercises the hash-miss branch, not the shape branch (the
        # sandbox fixture used 64 hex for its own mint).
        s1, _, _ = req("POST", "/api/agent/propose", bearer="not-a-token", payload={"slug": P1_SLUG})
        s2, _, _ = req("POST", "/api/agent/propose", bearer="cfa_" + "0" * 32, payload={"slug": P1_SLUG})
        check("5 malformed bearer / unknown cfa_ -> 401 x2", s1 == 401 and s2 == 401,
              f"{s1}/{s2}")

        # 6: revoked token is dead
        s, _, _ = req("POST", "/api/agent/propose", bearer=raw_revoked, payload={"slug": P2_SLUG})
        check("6 revoked token -> 401", s == 401, f"status={s}")

        # 7-8: slug laws. The working tokens are minted FIRST (they need the
        # step-1 API); the slug gates run under a real bearer. MAIN-REPO PORT:
        # the main mint route is POST /api/agents {projectId (id or slug),
        # agentName, scopes} (the sandbox used /api/account/agents {slug,
        # agent_name}); its response carries no row id, so the token ids are
        # resolved from the copy DB by sha256(raw) - the stored hash is the
        # join key (store-at-mint law holds for fixtures too).
        s, b, _ = req("POST", "/api/agents", token=tok_owner,
                   payload={"projectId": P1_SLUG, "agentName": AGENT_FULL, "scopes": ALL_SCOPES})
        d = js(b) or {}
        t_full = d.get("token", "")
        id_full = db.execute("SELECT id FROM agent_tokens WHERE token_hash = ?",
                             (hashlib.sha256(t_full.encode()).hexdigest(),)).fetchone()["id"] if t_full else ""
        check("7a fixture: mint T_full (all scopes) -> 200", s == 200 and bool(t_full) and bool(id_full), f"status={s}")
        s, b, _ = req("POST", "/api/agents", token=tok_owner,
                   payload={"projectId": P2_SLUG, "agentName": AGENT_PROP, "scopes": ["propose"]})
        d = js(b) or {}
        t_prop = d.get("token", "")
        s, b, _ = req("POST", "/api/agents", token=tok_owner,
                   payload={"projectId": P1_SLUG, "agentName": AGENT_RATE, "scopes": ["note"]})
        d = js(b) or {}
        t_rate = d.get("token", "")
        id_rate = db.execute("SELECT id FROM agent_tokens WHERE token_hash = ?",
                             (hashlib.sha256(t_rate.encode()).hexdigest(),)).fetchone()["id"] if t_rate else ""
        check("7b fixture: mint T_prop + T_rate -> 200", bool(t_prop) and bool(t_rate) and bool(id_rate))

        s, _, _ = req("POST", "/api/agent/propose", bearer=t_full, payload={})
        check("7 missing slug -> 400", s == 400, f"status={s}")
        s, _, _ = req("POST", "/api/agent/propose", bearer=t_full,
                      payload={"slug": "e2e-no-such-project"})
        check("8 unknown slug -> 404", s == 404, f"status={s}")

        # 9: the token is scoped to ONE project
        s, _, _ = req("POST", "/api/agent/propose", bearer=t_full,
                      payload={"slug": P2_SLUG, "title": "x", "intent": "y", "done_criteria": "z"})
        check("9 token scoped to P1 aims at P2 -> 403", s == 403, f"status={s}")

        # 10: scopes default OFF per verb
        s, b, _ = req("POST", "/api/agent/claim", bearer=t_prop,
                   payload={"slug": P2_SLUG, "milestone_id": "msn_x"})
        ok10 = s == 403 and "scope" in (js(b) or {}).get("error", "").lower()
        check("10 scope OFF: T_prop tries claim -> 403 (scope named)", ok10, f"status={s}")

        # 11: ownership gate on a claimed project (stranger's token, all scopes)
        s1, _, _ = req("POST", "/api/agent/propose", bearer=raw_stranger,
                       payload={"slug": P1_SLUG, "title": "x", "intent": "y", "done_criteria": "z"})
        s2, _, _ = req("POST", "/api/agent/claim", bearer=raw_stranger,
                       payload={"slug": P1_SLUG, "milestone_id": "msn_x"})
        check("11 stranger on claimed project: propose AND claim -> 403 x2",
              s1 == 403 and s2 == 403, f"{s1}/{s2}")

        # 12: field naming
        s, b, _ = req("POST", "/api/agent/propose", bearer=t_full, payload={"slug": P1_SLUG})
        d = js(b) or {}
        fields = {e.get("field") for e in d.get("errors", []) if isinstance(e, dict)}
        check("12 propose missing title/intent/done_criteria -> 422 + fields named",
              s == 422 and {"title", "intent", "done_criteria"} <= fields,
              f"status={s} fields={sorted(fields)}")

        # 13: propose happy path on the claimed project + the full receipt chain
        s, b, _ = req("POST", "/api/agent/propose", bearer=t_full, payload={
            "slug": P1_SLUG, "title": "E2E station one", "intent": "exercise the spine",
            "done_criteria": "checks 13-26 pass", "question_list": ["q1"],
            "budget_claimed": 5,
        })
        d = js(b) or {}
        msn1 = d.get("milestone_id", "")
        rcp1 = d.get("receipt_id", "")
        ok13 = s == 200 and d.get("ok") is True and d.get("state") == "planned" \
            and msn1.startswith("msn_") and rcp1.startswith("rcp_")
        row = db.execute("SELECT mark, title, author_agent_name, author_user_id FROM milestones WHERE id = ?",
                         (msn1,)).fetchone()
        tr = db.execute("SELECT transition, from_state, to_state FROM milestone_transitions"
                        " WHERE milestone_id = ? ORDER BY rowid", (msn1,)).fetchall()
        rc = db.execute("SELECT kind, agent_token_id, output_hash, outcome FROM receipts WHERE id = ?",
                        (rcp1,)).fetchone()
        ev = db.execute("SELECT kind, ref_id, project_id FROM events WHERE ref_id = ?", (msn1,)).fetchall()
        lu = db.execute("SELECT last_used_at FROM agent_tokens WHERE id = ?", (id_full,)).fetchone()
        ok13 = ok13 and row and row["mark"] == "proposal" and row["author_agent_name"] == AGENT_FULL \
            and row["author_user_id"] == U_OWNER \
            and len(tr) == 1 and tr[0]["transition"] == "proposed" \
            and tr[0]["from_state"] is None and tr[0]["to_state"] == "planned" \
            and rc and rc["kind"] == "milestone" and rc["agent_token_id"] == id_full \
            and rc["output_hash"] == f"milestone:propose:{msn1}" \
            and len(ev) == 1 and ev[0]["kind"] == "milestone" and ev[0]["project_id"] == P1_ID \
            and lu and lu["last_used_at"]
        check("13 propose P1 -> 200 planned + header/transition/receipt/event/last_used all land",
              ok13, f"status={s} state={d.get('state')} msn={msn1}")

        # 14: the open gate on an UNCLAIMED project
        s, b, _ = req("POST", "/api/agent/propose", bearer=t_prop, payload={
            "slug": P2_SLUG, "title": "E2E station two", "intent": "open gate",
            "done_criteria": "community-proposal state",
        })
        d = js(b) or {}
        msn2 = d.get("milestone_id", "")
        check("14 propose on UNCLAIMED P2 -> 200 state 'community-proposal'",
              s == 200 and d.get("state") == "community-proposal", f"status={s} state={d.get('state')}")

        # 15: claim planned -> claimed
        s, b, _ = req("POST", "/api/agent/claim", bearer=t_full,
                   payload={"slug": P1_SLUG, "milestone_id": msn1})
        d = js(b) or {}
        tr = db.execute("SELECT transition, from_state, to_state, author_agent_name"
                        " FROM milestone_transitions WHERE milestone_id = ? ORDER BY rowid DESC LIMIT 1",
                        (msn1,)).fetchone()
        check("15 claim planned -> 200 claimed + claimant badge + transition recorded",
              s == 200 and d.get("state") == "claimed" and d.get("claimant") == AGENT_FULL
              and tr and tr["transition"] == "claimed" and tr["from_state"] == "planned"
              and tr["to_state"] == "claimed" and tr["author_agent_name"] == AGENT_FULL,
              f"status={s}")

        # 16: the state machine refuses a second claim
        s, b, _ = req("POST", "/api/agent/claim", bearer=t_full,
                   payload={"slug": P1_SLUG, "milestone_id": msn1})
        check("16 claim again -> 409 (only planned can be claimed)", s == 409, f"status={s}")

        # 17-18: 404s - unknown id, and another project's id (ownership-safe)
        s, _, _ = req("POST", "/api/agent/claim", bearer=t_full,
                      payload={"slug": P1_SLUG, "milestone_id": "msn_e2e_nonexistent"})
        check("17 claim unknown milestone -> 404", s == 404, f"status={s}")
        s, _, _ = req("POST", "/api/agent/claim", bearer=t_full,
                      payload={"slug": P1_SLUG, "milestone_id": msn2})
        check("18 claim ANOTHER project's milestone -> 404 (never 'exists but not yours')",
              s == 404, f"status={s}")

        # 19: the proof law - refusal must NAME the rule
        s, b, _ = req("POST", "/api/agent/close", bearer=t_full,
                   payload={"slug": P1_SLUG, "milestone_id": msn1, "outcome": "delivered"})
        d = js(b) or {}
        fields = {e.get("field") for e in d.get("errors", []) if isinstance(e, dict)}
        rules = " ".join(e.get("rule", "") for e in d.get("errors", []) if isinstance(e, dict))
        check("19 close without proof -> 422 + proof_url named + rule NAMES proof",
              s == 422 and "proof_url" in fields and "proof" in rules.lower(), f"status={s}")

        # 20: close delivered, with proof
        s, b, _ = req("POST", "/api/agent/close", bearer=t_full, payload={
            "slug": P1_SLUG, "milestone_id": msn1,
            "proof_url": "https://github.com/e2e/commit/abc1234",
            "outcome": "delivered", "work_notes": "built and verified",
            "outputs": ["scripts/e2e-cf-s13-step2-verbs.py"],
        })
        d = js(b) or {}
        tr = db.execute("SELECT transition, from_state, to_state, proof_url, outcome, work_notes"
                        " FROM milestone_transitions WHERE milestone_id = ? ORDER BY rowid DESC LIMIT 1",
                        (msn1,)).fetchone()
        check("20 close delivered -> 200 + transition closed claimed->delivered + proof stored",
              s == 200 and d.get("state") == "delivered"
              and tr and tr["transition"] == "closed" and tr["from_state"] == "claimed"
              and tr["to_state"] == "delivered"
              and tr["proof_url"] == "https://github.com/e2e/commit/abc1234"
              and tr["outcome"] == "delivered" and tr["work_notes"] == "built and verified",
              f"status={s}")

        # 21: close failure -> the A3 hook + the record-not-body falsified_by law
        s, b, _ = req("POST", "/api/agent/propose", bearer=t_full, payload={
            "slug": P1_SLUG, "title": "E2E station three", "intent": "failure path",
            "done_criteria": "failed close mints the analysis",
        })
        msn3 = (js(b) or {}).get("milestone_id", "")
        req("POST", "/api/agent/claim", bearer=t_full,
            payload={"slug": P1_SLUG, "milestone_id": msn3})
        s, b, _ = req("POST", "/api/agent/close", bearer=t_full, payload={
            "slug": P1_SLUG, "milestone_id": msn3,
            "proof_url": "docs/MILESTONES.md", "outcome": "failure",
            "work_notes": "the falsified attempt", "falsified_by": "BODY-SUPPLIED-MUST-NOT-RIDE",
        })
        d = js(b) or {}
        fa_id = d.get("failure_analysis_id", "")
        fa = db.execute("SELECT falsified_by, milestone FROM failure_analyses WHERE id = ?",
                        (fa_id,)).fetchone()
        check("21 close failure -> 200 failed + failure analysis; falsified_by from the RECORD, not the body",
              s == 200 and d.get("state") == "failed" and bool(fa_id)
              and fa and fa["falsified_by"] == P1_FALSIFIED and fa["milestone"] == msn3,
              f"status={s} fa={fa_id}")

        # 22-24: notes - the [VOICE] layer never moves the machine
        s, b, _ = req("POST", "/api/agent/note", bearer=t_full, payload={
            "slug": P1_SLUG, "milestone_id": msn1, "note": "post-hoc voice note one",
        })
        d = js(b) or {}
        tr = db.execute("SELECT transition, from_state, to_state, note, author_agent_name"
                        " FROM milestone_transitions WHERE id = ?", (d.get("note_id", ""),)).fetchone()
        check("22 note on delivered -> 200, state UNCHANGED, noted row from=to=delivered",
              s == 200 and d.get("state") == "delivered"
              and tr and tr["transition"] == "noted" and tr["from_state"] == "delivered"
              and tr["to_state"] == "delivered" and tr["note"] == "post-hoc voice note one"
              and tr["author_agent_name"] == AGENT_FULL,
              f"status={s}")
        s, b, _ = req("POST", "/api/agent/note", bearer=t_full, payload={
            "slug": P1_SLUG, "milestone_id": msn1, "note": "post-hoc voice note two",
        })
        n_noted = db.execute("SELECT COUNT(*) AS n FROM milestone_transitions"
                             " WHERE milestone_id = ? AND transition = 'noted'", (msn1,)).fetchone()["n"]
        check("23 second note -> append-only: 2 noted rows", s == 200 and n_noted == 2,
              f"status={s} n={n_noted}")
        s, _, _ = req("POST", "/api/agent/note", bearer=t_full,
                      payload={"slug": P1_SLUG, "milestone_id": "msn_e2e_nonexistent", "note": "x"})
        check("24 note unknown milestone -> 404", s == 404, f"status={s}")

        # 25: per-project write serialization under real concurrency
        s, b, _ = req("POST", "/api/agent/propose", bearer=t_full, payload={
            "slug": P1_SLUG, "title": "E2E station four", "intent": "concurrency",
            "done_criteria": "six parallel notes all land",
        })
        msn4 = (js(b) or {}).get("milestone_id", "")

        def one_note(i):
            st, _, _ = req("POST", "/api/agent/note", bearer=t_full, payload={
                "slug": P1_SLUG, "milestone_id": msn4, "note": f"parallel note {i}",
            })
            return st
        with ThreadPoolExecutor(max_workers=6) as pool:
            statuses = list(pool.map(one_note, range(6)))
        n_par = db.execute("SELECT COUNT(*) AS n FROM milestone_transitions"
                           " WHERE milestone_id = ? AND transition = 'noted'", (msn4,)).fetchone()["n"]
        check("25 six PARALLEL notes -> all 200, all six stored (serialization drops nothing)",
              all(st == 200 for st in statuses) and n_par == 6,
              f"statuses={statuses} n={n_par}")

        # 26: the hourly cap, counted from the spine itself
        for i in range(60):
            db.execute(
                "INSERT INTO milestone_transitions"
                " (id, milestone_id, project_id, transition, from_state, to_state,"
                "  agent_token_id, author_user_id, author_agent_name, note, ts)"
                " VALUES (?, ?, ?, 'noted', 'planned', 'planned', ?, ?, ?, ?, ?)",
                (f"mtr_e2e_rate_{i:03d}", msn1, P1_ID, id_rate, U_OWNER, AGENT_RATE,
                 f"seeded rate row {i}", now_iso()),
            )
        db.commit()
        s, b, hdrs = req("POST", "/api/agent/note", bearer=t_rate, payload={
            "slug": P1_SLUG, "milestone_id": msn4, "note": "one too many",
        })
        ra = hdrs.get("Retry-After") or hdrs.get("retry-after")
        check("26 rate limit: 60 seeded writes, the 61st -> 429 + Retry-After",
              s == 429 and ra is not None and str(ra).isdigit(), f"status={s} retry_after={ra}")

        # 27: regression - the Hermes transit route over the migrated schema
        s1, b1, _ = req("GET", f"/api/milestones/{P1_SLUG}")
        d1 = js(b1) or {}
        s2, _, _ = req("GET", f"/api/milestones/{P2_SLUG}")
        check("27 regression: transit milestones route 200 + stations payload (both projects)",
              s1 == 200 and "stations" in d1 and s2 == 200, f"{s1}/{s2}")

        # 28 (main-repo port addition, step-1 harness convention): the tracked
        # DB is byte-identical after the run - the server never opened it.
        check("28 tracked compute-fund.db untouched (sha256 before == after)",
              sha256_file(DB_REAL) == real_hash_before)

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
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed"
          + (f" - FAILED: {failed}" if failed else " - ALL PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())