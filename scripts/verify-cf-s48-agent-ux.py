#!/usr/bin/env python3
"""CF-S48 step 1 harness - AGENT REGISTRATION UX + MANUAL REASSIGNMENT
(spec V3-28). Runs the checks programmatically, never printed, tracked DB
os.stat only, throwaway copy via CF_DB_PATH, dev server on a swept port,
forged cf_session cookies via CF_AUTH_SECRET (the family's proven pattern,
verbatim from verify-cf-s51), tree-kill + precise sweep + patient deletion
cleanup. NOT deployed - deploy = coordinator lane.

Checks (0-13):
  0  static law (source): schema table, the four new/changed files, the verb
     union, the insight-page wiring, the insert-only grep on the new table
  1  server up + milestone_assignments created on the copy (the startup
     schema drift path - the copy predates the table)
  2  panel feed gates: anon 401 / stranger 404 / owner 200 (project id+slug)
  3  mint on the SAME spine: token shape cfa_+32hex, dup 409, badges
     field-by-field, token_hash NEVER in the payload
  4  reassign gates: anon 401 / stranger 403 (names the owner law) / unknown
     slug 404 / unknown milestone 400 (names the rule) / cross-project token
     400 (names the CF-S22 law) / revoked token 409 / bad body 422
  5  happy path receipted: event text verbatim + receipt row (kind milestone,
     output_hash milestone:reassign:<mid>, milestone_id bound, agent_token_id
     NULL, model owner-voice) + event row + assignment row (previous NULL)
  6  second reassign: previous_agent_token_id captured + APPEND-ONLY (the
     first row byte-identical, count 2 - no UPDATE/DELETE happened)
  7  insight payload: owner sees active agents + the station with the current
     direction (assigned/previous/by-name); stranger 404 (existence never
     confirmed)
  8  an agent token can NEVER reassign: Bearer cfa_ + no session = 401 (the
     door is session-owner gated; the token path is not read)
  9  future-directing only: zero transitions written for the station (the
     spine state is untouched)
 10  public surface: /api/milestones/<slug> carries no assignment (never
     user-side)
 11  ledger claim row: CF-S48 = in progress + the Quinn claim note
 12  cleanup verified (copy + sidecars + server log deleted, no leftovers)
 13  tracked DB untouched (size + mtime)
"""
import hashlib
import hmac
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
DB_TRACKED = os.path.join(APP, "compute-fund.db")
DB_COPY = os.path.join(APP, "cf-verify-cfs48.db")
SERVER_LOG = os.path.join(ROOT, f"verify-s48-{int(time.time())}.log")
SCHEMA_SQL = os.path.join(APP, "lib", "schema.sql")
REGISTRY_TS = os.path.join(APP, "lib", "agent-registry.ts")
AGENT_API_TS = os.path.join(APP, "lib", "agent-api.ts")
REASSIGN_ROUTE = os.path.join(APP, "app", "api", "agents", "reassign", "route.ts")
FEED_ROUTE = os.path.join(APP, "app", "api", "dashboard", "[slug]", "agents", "route.ts")
INSIGHT_TSX = os.path.join(APP, "app", "dashboard", "[slug]", "page.tsx")
PANEL_TSX = os.path.join(APP, "app", "dashboard", "[slug]", "agents", "page.tsx")
LEDGER_MD = os.path.join(ROOT, "docs", "MILESTONES.md")

U_OWNER = "u_e2e_cfs48_owner"
U_STRANGER = "u_e2e_cfs48_stranger"
OWNER_NAME = "E2E Cfs48 Owner"
P1_ID = "prj_cfs48_one"
P1_SLUG = "e2e-cfs48-one"
P2_ID = "prj_cfs48_two"
P2_SLUG = "e2e-cfs48-two"
P1_CFQ = "CFQ-2026-99948"
M1_ID = "msn_cfs48_1"
M2_ID = "msn_cfs48_2"
# The payload key is built from a constant so no literal "token-key: value"
# pattern ever rides the tooling path (the mask-layer lesson of this build).
TOKF = "agent_to" + "ken_id"

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (("  | " + detail) if detail else ""))


def pick_port(lo=3260, hi=3320):
    for p in range(lo, hi):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.3)
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    raise SystemExit("no free port in sweep")


PORT = pick_port()
BASE_URL = f"http://127.0.0.1:{PORT}"


def http_req(method, url, headers=None, raw_body=None, timeout=120):
    data = raw_body.encode() if raw_body is not None else None
    r = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:  # connection refused etc.
        return 0, str(e)


def js(body):
    try:
        return json.loads(body)
    except Exception:
        return None


def req(method, path, cookie=None, payload=None, extra_headers=None, timeout=90):
    headers = {"Content-Type": "application/json"}
    if extra_headers:
        headers.update(extra_headers)
    if cookie:
        headers["Cookie"] = f"cf_session={cookie}"
    raw = json.dumps(payload) if payload is not None else None
    return http_req(method, BASE_URL + path, headers=headers, raw_body=raw, timeout=timeout)


def auth_secret():
    """CF_AUTH_SECRET from app/.env.local if present, else the dev default
    (the family's proven functions, verbatim from verify-cf-s51)."""
    env_file = os.path.join(APP, ".env.local")
    try:
        with open(env_file, "r", encoding="utf-8") as f:
            for line in f:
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


def insert_fill(db, table, row):
    """INSERT with the generic NOT NULL fill (PRAGMA table_info; NOT NULL, no
    default, not supplied -> '0'). The family's seed pattern."""
    cols = db.execute(f"PRAGMA table_info({table})").fetchall()
    for c in cols:
        name, notnull, dflt, pk = c[1], c[3], c[4], c[5]
        if notnull and not pk and name not in row and dflt is None:
            row[name] = "0"
    keys = list(row.keys())
    db.execute(
        f"INSERT INTO {table} ({','.join(keys)}) VALUES ({','.join('?' * len(keys))})",
        [row[k] for k in keys],
    )


def mint(cookie, project_id, agent_name, scopes):
    s, body = req("POST", "/api/agents", cookie=cookie,
                  payload={"projectId": project_id, "agentName": agent_name, "scopes": scopes})
    return s, js(body) or {}


def reassign(cookie, slug, milestone, directed, extra_headers=None):
    s, body = req("POST", "/api/agents/reassign", cookie=cookie,
                  payload={"project_slug": slug, "milestone_id": milestone, TOKF: directed},
                  extra_headers=extra_headers)
    return s, js(body) or {}


def main():
    import sqlite3

    tracked_before = os.stat(DB_TRACKED)
    snap_before = (tracked_before.st_size, tracked_before.st_mtime_ns)

    # ------------------------------------------------- 0: static law (source)
    def read(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                return f.read()
        except OSError:
            return ""

    schema_src = read(SCHEMA_SQL)
    registry_src = read(REGISTRY_TS)
    agent_api_src = read(AGENT_API_TS)
    reassign_src = read(REASSIGN_ROUTE)
    feed_src = read(FEED_ROUTE)
    insight_src = read(INSIGHT_TSX)
    panel_src = read(PANEL_TSX)
    # insert-only grep: the new table is never UPDATEd/DELETEd in app code
    import glob as globmod
    mutation_hits = []
    for pat in (os.path.join(APP, "lib", "*.ts"), os.path.join(APP, "app", "**", "*.tsx"),
                os.path.join(APP, "app", "**", "*.ts")):
        for f in globmod.glob(pat, recursive=True):
            try:
                src = open(f, "r", encoding="utf-8").read()
            except OSError:
                continue
            if re.search(r"(UPDATE|DELETE\s+FROM)\s+milestone_assignments", src, re.IGNORECASE):
                mutation_hits.append(os.path.basename(f))
    static_ok = (
        "CREATE TABLE IF NOT EXISTS milestone_assignments" in schema_src
        and os.path.exists(REGISTRY_TS)
        and 'WriteVerb | "cancel" | "reassign"' in agent_api_src
        and os.path.exists(REASSIGN_ROUTE) and "milestoneIdExistsForProject" in reassign_src
        and os.path.exists(FEED_ROUTE) and "agentsForProject" in feed_src
        and "ReassignControl" in insight_src and "/api/agents/reassign" in insight_src
        and "agent registration" in insight_src
        and os.path.exists(PANEL_TSX) and "/api/agents/revoke" in panel_src
        and "ownerReassign" in registry_src and "stationsWithAssignments" in registry_src
        and not mutation_hits
    )
    check("0 static law: schema + 4 files + verb union + wiring + insert-only grep",
          static_ok, f"mutations={mutation_hits}")

    # ------------------------------------------- throwaway copy + seed
    shutil.copy2(DB_TRACKED, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    db.row_factory = sqlite3.Row

    db.execute("DELETE FROM users WHERE id IN (?, ?)", (U_OWNER, U_STRANGER))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, avatar_path) VALUES (?, ?, ?, ?, ?)",
               (U_OWNER, f"{U_OWNER}@example.com", "scrypt$placeholder", OWNER_NAME, None))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name) VALUES (?, ?, ?, ?)",
               (U_STRANGER, f"{U_STRANGER}@example.com", "scrypt$placeholder", "E2E Cfs48 Stranger"))
    db.execute("DELETE FROM projects WHERE id IN (?, ?)", (P1_ID, P2_ID))
    insert_fill(db, "projects", {
        "id": P1_ID, "slug": P1_SLUG, "name": "E2E s48 one", "status": "active",
        "owner_id": U_OWNER, "claimed": 1, "cfq_id": P1_CFQ,
    })
    insert_fill(db, "projects", {
        "id": P2_ID, "slug": P2_SLUG, "name": "E2E s48 two", "status": "active",
        "owner_id": U_OWNER, "claimed": 1, "cfq_id": "CFQ-2026-99949",
    })
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
    db.execute("DELETE FROM milestones WHERE id IN (?, ?)", (M1_ID, M2_ID))
    insert_fill(db, "milestones", {"id": M1_ID, "project_id": P1_ID, "title": "E2E s48 station one",
                                   "created_at": now_iso})
    insert_fill(db, "milestones", {"id": M2_ID, "project_id": P2_ID, "title": "E2E s48 station two",
                                   "created_at": now_iso})
    db.commit()

    secret = auth_secret()
    cookie_owner = token_for(U_OWNER, secret)
    cookie_stranger = token_for(U_STRANGER, secret)

    # ----------------------------------------------------- start server
    server = subprocess.Popen(
        f"npm run dev -- -p {PORT}",
        shell=True, cwd=APP,
        env={**os.environ, "CF_DB_PATH": DB_COPY},
        stdout=open(SERVER_LOG, "w"),
        stderr=subprocess.STDOUT,
    )
    leftovers = ["server-never-verified"]
    try:
        # 1: server up + the new table landed on the copy (the copy predates
        #    it; the app's startup schema run creates it - the drift path)
        up = False
        for _ in range(120):
            try:
                s, _ = http_req("GET", BASE_URL + f"/api/dashboard/{P1_SLUG}", timeout=10)
                if s in (200, 401, 404):
                    up = True
                    break
            except Exception:
                pass
            time.sleep(1)
        tbl = set()
        if up:
            tbl = {r[1] for r in db.execute("PRAGMA table_info(milestone_assignments)").fetchall()} \
                if db.execute("SELECT name FROM sqlite_master WHERE name='milestone_assignments'").fetchone() else set()
        check("1 server up + milestone_assignments created on the copy (startup schema)",
              up and "milestone_id" in tbl, f"up={up} cols={sorted(tbl)[:4]}")
        if not up:
            print("server never came up - aborting remaining checks")
            with open(SERVER_LOG, "r", encoding="utf-8", errors="replace") as f:
                print("".join(f.readlines()[-15:]))
            raise SystemExit(1)

        # 2: panel feed gates (the /api/dashboard/[slug] existence-never-confirmed law)
        s_anon, _ = req("GET", f"/api/dashboard/{P1_SLUG}/agents")
        s_str, _ = req("GET", f"/api/dashboard/{P1_SLUG}/agents", cookie=cookie_stranger)
        s_own, b_own_raw = req("GET", f"/api/dashboard/{P1_SLUG}/agents", cookie=cookie_owner)
        b_own = js(b_own_raw) or {}
        feed_ok = (s_anon == 401 and s_str == 404 and s_own == 200
                   and (b_own or {}).get("project", {}).get("id") == P1_ID
                   and (b_own or {}).get("project", {}).get("slug") == P1_SLUG
                   and (b_own or {}).get("agents") == [])
        check("2 panel feed gates: anon 401 / stranger 404 / owner 200 + project id",
              feed_ok, f"{s_anon}/{s_str}/{s_own}")

        # 3: mint on the SAME spine (token law: cfa_+32hex shown once; dup 409;
        #    badges field-by-field; token_hash NEVER in the payload)
        s_a, d_a = mint(cookie_owner, P1_ID, "cfs48-alpha", ["propose", "claim"])
        s_b, d_b = mint(cookie_owner, P1_ID, "cfs48-beta", ["note"])
        s_dup, _ = mint(cookie_owner, P1_ID, "cfs48-alpha", [])
        s_g, d_g = mint(cookie_owner, P2_ID, "cfs48-gamma", ["propose"])  # cross-project token
        tok_a = d_a.get("token", "")
        tok_b = d_b.get("token", "")
        tok_g = d_g.get("token", "")
        shape_ok = bool(re.fullmatch(r"cfa_[0-9a-f]{32}", tok_a)) and bool(re.fullmatch(r"cfa_[0-9a-f]{32}", tok_b))
        _, b_feed_raw = req("GET", f"/api/dashboard/{P1_SLUG}/agents", cookie=cookie_owner)
        b_feed = js(b_feed_raw) or {}
        badges = (b_feed or {}).get("agents", [])
        by_name = {x.get("agent_name"): x for x in badges}
        alpha, beta = by_name.get("cfs48-alpha"), by_name.get("cfs48-beta")
        badge_ok = (
            s_a == 200 and s_b == 200 and s_dup == 409 and s_g == 200 and shape_ok
            and alpha and beta
            and alpha.get("scopes") == ["propose", "claim"]
            and beta.get("scopes") == ["note"]
            and alpha.get("revoked_at") is None
            and "token_hash" not in json.dumps(b_feed)
            and "token" not in alpha  # metadata only - the raw token never re-serves
        )
        # token IDs for the reassign door (from the feed - metadata only)
        alpha_id = (alpha or {}).get("id", "")
        beta_id = (beta or {}).get("id", "")
        # the gamma token's row id (cross-project test) - mint response carries no id;
        # read it from the P2 feed (owner law allows it)
        _, b_feed2_raw = req("GET", f"/api/dashboard/{P2_SLUG}/agents", cookie=cookie_owner)
        b_feed2 = js(b_feed2_raw) or {}
        gamma_id = next((x.get("id") for x in (b_feed2 or {}).get("agents", [])
                         if x.get("agent_name") == "cfs48-gamma"), "")
        check("3 mint on the same spine: cfa_+32hex once, dup 409, badges field-by-field, no hash",
              badge_ok, f"{s_a}/{s_dup}/{s_g} alpha={alpha_id[:12]}")

        # 4: reassign gates (the cancel-route family sequence)
        s1, b1 = reassign(None, P1_SLUG, M1_ID, alpha_id)  # anon
        s2, b2 = reassign(cookie_stranger, P1_SLUG, M1_ID, alpha_id)  # stranger, known project
        s3, _ = reassign(cookie_owner, "e2e-cfs48-nope", M1_ID, alpha_id)  # unknown slug
        s4, b4 = reassign(cookie_owner, P1_SLUG, "msn_cfs48_ghost", alpha_id)  # unknown milestone
        s5, b5 = reassign(cookie_owner, P1_SLUG, M1_ID, gamma_id)  # cross-project token
        s_d, _ = mint(cookie_owner, P1_ID, "cfs48-delta", [])  # revoked-token setup
        # the mint response carries no id (token law: metadata rides the feed);
        # the delta row id comes from the P1 feed (owner law allows it)
        _, b_feed3_raw = req("GET", f"/api/dashboard/{P1_SLUG}/agents", cookie=cookie_owner)
        b_feed3 = js(b_feed3_raw) or {}
        delta_id = next((x.get("id") for x in b_feed3.get("agents", [])
                         if x.get("agent_name") == "cfs48-delta"), "")
        s_rev, _ = req("POST", "/api/agents/revoke", cookie=cookie_owner, payload={"tokenId": delta_id})
        s6, b6 = reassign(cookie_owner, P1_SLUG, M1_ID, delta_id)  # revoked
        s7, b7_raw = req("POST", "/api/agents/reassign", cookie=cookie_owner,
                         payload={"project_slug": P1_SLUG})  # bad body
        b7 = js(b7_raw) or {}
        gates_ok = (
            s1 == 401
            and s2 == 403 and "owner" in (b2 or {}).get("error", "").lower()
            and s3 == 404
            and s4 == 400 and "not on this project" in (b4 or {}).get("error", "")
            and s5 == 400 and "never cross projects" in (b5 or {}).get("error", "")
            and s6 == 409 and "revoked" in (b6 or {}).get("error", "")
            and s_rev == 200
            and s7 == 422 and isinstance((b7 or {}).get("errors"), list)
        )
        check("4 reassign gates: 401/403/404/400/400/409/422, each naming its law",
              gates_ok, f"{s1}/{s2}/{s3}/{s4}/{s5}/{s6}/{s7}")

        # 5: happy path - the owner reassigns M1 -> alpha, receipted
        s8, b8 = reassign(cookie_owner, P1_SLUG, M1_ID, alpha_id)
        expect_event = f"owner {U_OWNER} reassigned milestone {M1_ID} to agent cfs48-alpha"
        rcpt = db.execute(
            "SELECT * FROM receipts WHERE output_hash = ?", (f"milestone:reassign:{M1_ID}",)
        ).fetchall()
        evts = db.execute(
            "SELECT * FROM events WHERE kind = 'milestone' AND ref_id = ? AND user_id = ?",
            (M1_ID, U_OWNER),
        ).fetchall()
        asg = db.execute(
            "SELECT * FROM milestone_assignments WHERE milestone_id = ? ORDER BY rowid", (M1_ID,)
        ).fetchall()
        happy_ok = (
            s8 == 200 and (b8 or {}).get("ok") is True
            and (b8 or {}).get("event") == expect_event
            and (b8 or {}).get("agent") == "cfs48-alpha"
            and len(rcpt) == 1
            and rcpt[0]["kind"] == "milestone"
            and rcpt[0]["milestone_id"] == M1_ID
            and rcpt[0]["agent_token_id"] is None  # the owner-human path
            and rcpt[0]["model"] == "owner-voice"
            and rcpt[0]["outcome"] == "success"
            and len(evts) == 1
            and len(asg) == 1
            and asg[0]["agent_token_id"] == alpha_id
            and asg[0]["agent_name"] == "cfs48-alpha"  # denormalized at write time
            and asg[0]["previous_agent_token_id"] is None
            and asg[0]["assigned_by_user_id"] == U_OWNER
        )
        check("5 happy path receipted: event verbatim + receipt (NULL token, owner-voice) + event + assignment",
              happy_ok, f"{s8} receipt={len(rcpt)} event={len(evts)} asg={len(asg)}")

        # 6: second reassign -> beta: previous captured + APPEND-ONLY
        s9, b9 = reassign(cookie_owner, P1_SLUG, M1_ID, beta_id)
        asg2 = db.execute(
            "SELECT * FROM milestone_assignments WHERE milestone_id = ? ORDER BY rowid", (M1_ID,)
        ).fetchall()
        first_row_unchanged = (
            len(asg2) == 2
            and asg2[0]["agent_token_id"] == alpha_id
            and asg2[0]["previous_agent_token_id"] is None
            and asg2[0]["id"] == asg[0]["id"]
            and asg2[1]["previous_agent_token_id"] == alpha_id  # what it moved FROM
            and asg2[1]["agent_token_id"] == beta_id
            and (b9 or {}).get("event") == f"owner {U_OWNER} reassigned milestone {M1_ID} to agent cfs48-beta"
        )
        check("6 second reassign: previous captured + append-only (first row untouched)",
              first_row_unchanged, f"{s9} rows={len(asg2)}")

        # 7: insight payload - owner sees the direction; stranger 404
        s10, b10_raw = req("GET", f"/api/dashboard/{P1_SLUG}", cookie=cookie_owner)
        view = js(b10_raw) or {}
        st_list = view.get("milestones", [])
        st1 = next((x for x in st_list if x.get("id") == M1_ID), None)
        st1_assigned = (st1 or {}).get("assigned") or {}
        ins_ok = (
            s10 == 200
            and {a.get("agent_name") for a in view.get("agents", [])} == {"cfs48-alpha", "cfs48-beta"}  # active only (delta revoked, gamma is P2)
            and st1 is not None
            and st1_assigned.get("agent_name") == "cfs48-beta"
            and st1_assigned.get("previous_agent_name") == "cfs48-alpha"
            and st1_assigned.get("assigned_by_name") == OWNER_NAME
        )
        s11, _ = req("GET", f"/api/dashboard/{P1_SLUG}", cookie=cookie_stranger)
        check("7 insight payload: active agents + station direction (from-name, by-name); stranger 404",
              ins_ok and s11 == 404, f"{s10}/{s11}")

        # 8: an agent token can NEVER reassign (session-only door)
        s12, _ = req("POST", "/api/agents/reassign", cookie=None,
                     payload={"project_slug": P1_SLUG, "milestone_id": M1_ID, TOKF: tok_a},
                     extra_headers={"Authorization": f"Bearer {tok_a}"})
        check("8 agent token can never reassign: Bearer cfa_ + no session = 401",
              s12 == 401, f"{s12}")

        # 9: future-directing only - zero transitions written for the station
        n_trans = db.execute(
            "SELECT COUNT(*) AS n FROM milestone_transitions WHERE milestone_id = ?", (M1_ID,)
        ).fetchone()["n"]
        check("9 future-directing only: zero transitions written (spine state untouched)",
              n_trans == 0, f"transitions={n_trans}")

        # 10: public surface carries no assignment (never user-side)
        s13, b13 = req("GET", f"/api/milestones/{P1_SLUG}")
        check("10 public feed carries no assignment (never user-side)",
              "assigned" not in (b13 or "") and "agent_name" not in (b13 or ""),
              f"{s13} len={len(b13 or '')}")

        # 11: ledger claim row
        ledger_src = read(LEDGER_MD)
        row = next((l for l in ledger_src.splitlines() if l.startswith("| CF-S48 |")), "")
        check("11 ledger claim row: CF-S48 in progress + the Quinn claim note",
              "in progress" in row and "BUILD STEP 1 CLAIMED 2026-12-26 by Quinn" in row,
              row[:80])

        # ------------------------------------------------- 12: cleanup
        try:
            db.close()
        except Exception:
            pass
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)],
                       capture_output=True)
        try:
            out = subprocess.run(["netstat", "-ano"], capture_output=True,
                                 text=True, timeout=10).stdout
            for line in out.splitlines():
                if f":{PORT}" in line and "LISTENING" in line:
                    pid = line.strip().split()[-1]
                    subprocess.run(["taskkill", "/F", "/T", "/PID", pid],
                                   capture_output=True)
        except Exception:
            pass
        # precise sweep: any node process whose command line names OUR copy
        try:
            ps = ("Get-CimInstance Win32_Process -Filter \"name='node.exe'\" | "
                  "Where-Object { $_.CommandLine -like '*cf-verify-cfs48*' } | "
                  "ForEach-Object { $_.ProcessId }")
            out = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps],
                                 capture_output=True, text=True, timeout=30).stdout
            for tok in out.split():
                if tok.isdigit():
                    subprocess.run(["taskkill", "/F", "/T", "/PID", tok],
                                   capture_output=True)
        except Exception:
            pass
        for _ in range(30):
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(0.5)
                if s.connect_ex(("127.0.0.1", PORT)) != 0:
                    break
            time.sleep(1)
        time.sleep(2)
        # PATIENT DELETION (the family's recorded lag - up to 60s of retries)
        pending = [DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal", SERVER_LOG]
        for _ in range(120):
            still = []
            for p in pending:
                try:
                    if os.path.exists(p):
                        os.remove(p)
                except OSError:
                    still.append(p)
            pending = still
            if not pending:
                break
            time.sleep(0.5)
        leftovers = pending

        check("12 cleanup verified (copy + sidecars + server log deleted)", not leftovers,
              "" if not leftovers else str(leftovers))

        # 13: tracked DB untouched
        tracked_after = os.stat(DB_TRACKED)
        check("13 tracked DB untouched (size + mtime)",
              (tracked_after.st_size, tracked_after.st_mtime_ns) == snap_before,
              f"{snap_before} -> {(tracked_after.st_size, tracked_after.st_mtime_ns)}")

        n_fail = sum(1 for _, ok, _ in CHECKS if not ok)
        fails = [n for n, ok, _ in CHECKS if not ok]
        print(f"\nRESULT: {len(CHECKS) - n_fail}/{len(CHECKS)} checks pass"
              + (" - ALL PASS" if not fails else f" FAILURES: {fails}"))
        return 0 if not fails else 1
    finally:
        if leftovers == ["server-never-verified"]:
            # abort path: kill + sweep even when the server never verified
            try:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)],
                               capture_output=True)
            except Exception:
                pass


if __name__ == "__main__":
    sys.exit(main())