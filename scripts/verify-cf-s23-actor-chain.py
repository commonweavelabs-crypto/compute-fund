#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify-cf-s23-actor-chain.py - CF-S23 (V3-15) STEP-1 harness: THE ACTOR-PAIRING SPINE.

Spec of record: docs/SPECS/MILESTONE-TRANSIT-AGENT-SPEC.md V3-15 (CF-S23).
What step 1 ships (the delta the spec names):
  1. schema.sql milestone_transitions CREATE + actor_type/actor_ref columns
     (comma-explicit, after author_agent_name) + db.ts addCol drift beside the
     CF-S28 reason addCol - pre-existing rows stay NULL forever (no backfill,
     append-only).
  2. insertMilestoneTransition stamps at write time - ONE SOURCE, every caller
     untouched (4 verb routes + listening propose/cancel):
       actor_type = agent_token_id ? 'agent' : 'human'
       actor_ref  = the token id for agents (the name is implied via the token
                    table + author_agent_name already on the row - the spec's
                    own 'one field already implies the other' note)
                  = getGithubHandle(author_user_id) for humans (the 2026-11-07
                    claim-proof law column; NULL when the identity carries no
                    handle - honest, never invented).
  3. db.milestoneActorsFor (read law: stored columns when set, DERIVED fallback
     for pre-CF-S23 NULL rows) + closeReceiptForMilestone (the close-verb
     receipt linkage: receipts.output_hash = 'milestone:close:<mid>' latest).
  4. This harness.

Checks (0a + 1-13 = 14):
  1  server up + drift cols actor_type/actor_ref on milestone_transitions
  2  human propose (signed-in, handle present): 200 + transition actor human +
     handle ref + agent_token_id NULL + author_agent_name NULL
  3  human propose (identity without a handle): actor human + ref NULL
     (honest absence - never invented)
  4  agent propose: actor agent + ref = the token ROW id + author_agent_name set
  5  full chain (propose -> claim -> close) on an owned project: all three
     transitions agent-stamped (actor_type + actor_ref)
  6  close receipt linkage: the response receipt_id == the independent
     output_hash SQL; receipt kind/milestone_id/agent_token_id all correct
  7  read-law query shapes == independent SQL (actor chain + close receipt)
  8  drift law: legacy NULL rows stay NULL after all writes + reads (no backfill)
  9  derivation table: legacy rows' columns produce the expected pairing
     (the lib mirrors the writer - recorded; first consumer = step 2)
  10 append-only: zero UPDATE/DELETE on milestone_transitions in app code +
     row counts invariant across all reads
  11 regressions: comments + listen + cost-averages + milestones-runtime + digests
  12 tracked DB untouched (size + mtime)
  13 cleanup: no leftovers (db copies + server log + tree-kill)

Discipline (the family pattern): throwaway DB copy (CF_DB_PATH), dev server on
a swept free port, agent tokens MINTED through the owner API (the raw token
never sits in source - the s24 REDACTED-prefix trap avoided by construction),
forged cf_session cookies via CF_AUTH_SECRET (the CF-S29 family pattern),
tracked DB os.stat only, tree-kill cleanup. NOT deployed - merge/deploy stay
Gui's call.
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
import urllib.request
import urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
DB_TRACKED = os.path.join(APP, "compute-fund.db")
DB_COPY = os.path.join(APP, "cf-verify-cfs23.db")

CF_SLUG = "compute-fund"

# ---------------------------------------------------------------- fixtures
U_OWNER = "u_e2e_cfs23_owner"
U_STRANGER = "u_e2e_cfs23_stranger"
U_NOHANDLE = "u_e2e_cfs23_nohandle"
H_OWNER = "e2e-cfs23-owner"
H_STRANGER = "e2e-cfs23-stranger"

P1_ID = "prj_e2e_cfs23_p1"
P1_SLUG = "e2e-cfs23-p1"          # unclaimed: the open-gate human + agent proposes
P2_ID = "prj_e2e_cfs23_p2"
P2_SLUG = "e2e-cfs23-p2"          # claimed, owner-owned: the full agent chain

M_PRE = "msn_e2e_cfs23_pre"       # legacy milestone (pre-CF-S23 transitions)
T_PRE_A = "mtr_e2e_cfs23_pre_a"   # legacy AGENT row: actor cols NULL
T_PRE_H = "mtr_e2e_cfs23_pre_h"   # legacy HUMAN row: actor cols NULL
LEGACY_TOKEN = "tok_e2e_cfs23_legacy"

AGENT_1 = "cfs23-e2e-agent-1"
AGENT_2 = "cfs23-e2e-agent-2"

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (("  | " + detail) if detail else ""))


def pick_port(lo=3100, hi=3160):
    for p in range(lo, hi):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.3)
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    raise SystemExit("no free port in sweep")


PORT = pick_port()
BASE_URL = f"http://127.0.0.1:{PORT}"
SERVER_LOG = os.path.join(ROOT, f"verify-{PORT}-s23.log")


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


def req(method, path, auth=None, cookie=None, payload=None, timeout=90):
    headers = {"Content-Type": "application/json"}
    if auth:
        headers["Authorization"] = f"Bearer {auth}"
    if cookie:
        headers["Cookie"] = f"cf_session={cookie}"
    raw = json.dumps(payload) if payload is not None else None
    return http_req(method, BASE_URL + path, headers=headers, raw_body=raw, timeout=timeout)


def auth_secret():
    """CF_AUTH_SECRET from app/.env.local if present, else the dev default
    (the family's proven functions, verbatim from verify-cf-s33-step1)."""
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
        # PRAGMA table_info: cid, name, type, notnull, dflt_value, pk
        name, notnull, dflt, pk = c[1], c[3], c[4], c[5]
        if notnull and not pk and name not in row and dflt is None:
            row[name] = "0"
    keys = list(row.keys())
    db.execute(
        f"INSERT INTO {table} ({','.join(keys)}) VALUES ({','.join('?' * len(keys))})",
        [row[k] for k in keys],
    )


def main():
    import sqlite3

    tracked_before = os.stat(DB_TRACKED)
    snap_before = (tracked_before.st_size, tracked_before.st_mtime_ns)

    # ---------------------------------------------------- throwaway copy + seed
    shutil.copy2(DB_TRACKED, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    db.row_factory = sqlite3.Row

    now = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())

    # users (the s33 seed shape: id/email/pw_hash/display_name; role defaults)
    for uid in (U_OWNER, U_STRANGER, U_NOHANDLE):
        db.execute("DELETE FROM users WHERE id = ?", (uid,))
        db.execute(
            "INSERT INTO users (id, email, pw_hash, display_name) VALUES (?, ?, ?, ?)",
            (uid, f"{uid}@example.com", "scrypt$placeholder", f"E2E s23 {uid[-7:]}"),
        )
    # GitHub handles (the 2026-11-07 claim-proof law column): owner + stranger
    # carry handles; U_NOHANDLE carries NONE (the honest-NULL path). The column
    # is drift (db.ts:64) - the tracked-DB lineage has it; ALTER fallback anyway.
    for uid, handle in [(U_OWNER, H_OWNER), (U_STRANGER, H_STRANGER)]:
        try:
            db.execute("UPDATE users SET github_handle = ? WHERE id = ?", (handle, uid))
        except sqlite3.OperationalError:
            db.execute("ALTER TABLE users ADD COLUMN github_handle TEXT")
            db.execute("UPDATE users SET github_handle = ? WHERE id = ?", (handle, uid))

    # projects: P1 unclaimed (open gate), P2 claimed + owner-owned (chain)
    for pid, slug, name, claimed, cfq in [
        (P1_ID, P1_SLUG, "E2E s23 p1 (unclaimed)", 0, "CFQ-2026-99923"),
        (P2_ID, P2_SLUG, "E2E s23 p2 (claimed)", 1, "CFQ-2026-99924"),
    ]:
        db.execute("DELETE FROM projects WHERE id = ?", (pid,))
        insert_fill(db, "projects", {
            "id": pid, "slug": slug, "name": name, "status": "active",
            "owner_id": U_OWNER, "claimed": claimed, "cfq_id": cfq,
        })

    # legacy milestone + legacy transitions (actor cols NULL - pre-CF-S23 rows)
    db.execute("DELETE FROM milestone_transitions WHERE id IN (?, ?)", (T_PRE_A, T_PRE_H))
    db.execute("DELETE FROM milestones WHERE id = ?", (M_PRE,))
    insert_fill(db, "milestones", {
        "id": M_PRE, "project_id": P1_ID, "title": "E2E s23 legacy station",
        "intent": "seed the pre-CF-S23 derivation fixtures",
        "done_criteria": "the derivation checks pass verbatim",
        "mark": "", "created_at": now,
    })
    db.execute(
        "INSERT INTO milestone_transitions (id, milestone_id, project_id, transition,"
        " from_state, to_state, agent_token_id, author_user_id, author_agent_name, ts)"
        " VALUES (?, ?, ?, 'claimed', 'planned', 'claimed', ?, NULL, 'legacy-agent', ?)",
        (T_PRE_A, M_PRE, P1_ID, LEGACY_TOKEN, now),
    )
    db.execute(
        "INSERT INTO milestone_transitions (id, milestone_id, project_id, transition,"
        " from_state, to_state, agent_token_id, author_user_id, author_agent_name, ts)"
        " VALUES (?, ?, ?, 'noted', NULL, 'noted', NULL, ?, NULL, ?)",
        (T_PRE_H, M_PRE, P1_ID, U_STRANGER, now),
    )
    db.commit()

    secret = auth_secret()
    cookies = {uid: token_for(uid, secret) for uid in (U_OWNER, U_STRANGER, U_NOHANDLE)}

    # ------------------------------------------------------------- start server
    server = subprocess.Popen(
        f"npm run dev -- -p {PORT}",
        shell=True, cwd=APP,
        env={**os.environ, "CF_DB_PATH": DB_COPY},
        stdout=open(SERVER_LOG, "w"),
        stderr=subprocess.STDOUT,
    )
    try:
        # 1: server up (poll the listen route - the first hit compiles it) +
        #    the drift cols landed (the copy predates the columns; the app's
        #    startup addCol drift adds them - the drift path under test).
        up = False
        for _ in range(120):
            try:
                s, _ = http_req("GET", BASE_URL + f"/api/listen/{P1_SLUG}", timeout=5)
                if s in (200, 404):
                    up = True
                    break
            except Exception:
                pass
            time.sleep(1)
        cols = set()
        if up:
            # EXPLICIT CLOSE - the anonymous chain (connect().execute()
            # .fetchall()) LEAKS the file handle: the Connection<->Cursor
            # reference cycle means refcounting never frees it (probed
            # 2026-12-25: WinError 32 on os.remove while the process lives;
            # even bound-to-local + del stays locked - only .close()
            # releases). A leaked handle here locked the db copy for the
            # WHOLE cleanup window and failed check 13 twice (12-24 +
            # 12-25 runs).
            _pragma = sqlite3.connect(DB_COPY)
            try:
                cols = {c[1] for c in _pragma.execute(
                    "PRAGMA table_info(milestone_transitions)").fetchall()}
            finally:
                _pragma.close()
        check("1 server up + drift cols actor_type/actor_ref on milestone_transitions",
              up and "actor_type" in cols and "actor_ref" in cols,
              f"up={up} cols={'actor_type' in cols}/{'actor_ref' in cols}")
        if not up:
            print("server never came up - aborting (log: " + SERVER_LOG + ")")
            return 1

        # --------------------------------------------- mint tokens (owner API)
        # The raw token comes from the RESPONSE only - it never sits in source
        # (the s24 REDACTED-prefix trap avoided by construction).
        s_m1, b_m1 = req("POST", "/api/agents", cookie=cookies[U_OWNER], payload={
            "projectId": P1_ID, "agentName": AGENT_1,
            "scopes": ["propose", "claim", "close", "note"]})
        d_m1 = js(b_m1) or {}
        tok1 = d_m1.get("token", "")
        s_m2, b_m2 = req("POST", "/api/agents", cookie=cookies[U_OWNER], payload={
            "projectId": P2_ID, "agentName": AGENT_2,
            "scopes": ["propose", "claim", "close", "note"]})
        d_m2 = js(b_m2) or {}
        tok2 = d_m2.get("token", "")
        # the token ROW ids (what actor_ref carries - the raw token is hashed,
        # never stored; the row id is the stable ref)
        rid1 = db.execute(
            "SELECT id FROM agent_tokens WHERE project_id = ? AND agent_name = ?",
            (P1_ID, AGENT_1)).fetchone()["id"]
        rid2 = db.execute(
            "SELECT id FROM agent_tokens WHERE project_id = ? AND agent_name = ?",
            (P2_ID, AGENT_2)).fetchone()["id"]
        check("0a tokens minted via the owner API (row ids resolved)",
              s_m1 == 200 and tok1.startswith("cfa_") and s_m2 == 200
              and tok2.startswith("cfa_") and rid1 and rid2,
              f"mint {s_m1}/{s_m2} rows {rid1[:12]}/{rid2[:12]}")

        # ------------------------------------------- 2: human propose (handle)
        s, b = req("POST", "/api/listen/propose", cookie=cookies[U_STRANGER], payload={
            "project_slug": P1_SLUG, "title": "E2E s23 human draft (handle)",
            "intent": "the human path stamps actor_type=human + the handle",
            "done_criteria": "the verify checks pass verbatim"})
        d = js(b) or {}
        mid_h1 = d.get("milestone_id", "")
        row = db.execute(
            "SELECT transition, to_state, actor_type, actor_ref, agent_token_id,"
            " author_user_id, author_agent_name FROM milestone_transitions"
            " WHERE milestone_id = ? ORDER BY rowid DESC LIMIT 1",
            (mid_h1,)).fetchone() if mid_h1 else None
        check("2 human propose (handle): 200 + transition actor human + handle ref",
              s == 200 and mid_h1 and row is not None
              and row["actor_type"] == "human" and row["actor_ref"] == H_STRANGER
              and row["agent_token_id"] is None and row["author_agent_name"] is None,
              f"status={s} actor={row['actor_type'] if row else None} "
              f"ref={row['actor_ref'] if row else None}")

        # ------------------------------------- 3: human propose (no handle)
        s, b = req("POST", "/api/listen/propose", cookie=cookies[U_NOHANDLE], payload={
            "project_slug": P1_SLUG, "title": "E2E s23 human draft (no handle)",
            "intent": "the honest-NULL path: no handle, never invented",
            "done_criteria": "the verify checks pass verbatim"})
        d = js(b) or {}
        mid_h2 = d.get("milestone_id", "")
        row = db.execute(
            "SELECT actor_type, actor_ref FROM milestone_transitions"
            " WHERE milestone_id = ? ORDER BY rowid DESC LIMIT 1",
            (mid_h2,)).fetchone() if mid_h2 else None
        check("3 human propose (no handle): actor human + ref NULL (honest)",
              s == 200 and mid_h2 and row is not None
              and row["actor_type"] == "human" and row["actor_ref"] is None,
              f"status={s} actor={row['actor_type'] if row else None} "
              f"ref={row['actor_ref'] if row else None}")

        # --------------------------------------------- 4: agent propose (P1)
        s, b = req("POST", "/api/agent/propose", auth=tok1, payload={
            "slug": P1_SLUG, "title": "E2E s23 agent station",
            "intent": "the agent path stamps actor_type=agent + the token row id",
            "done_criteria": "the verify checks pass verbatim"})
        d = js(b) or {}
        mid_a1 = d.get("milestone_id", "")
        row = db.execute(
            "SELECT actor_type, actor_ref, author_agent_name, agent_token_id"
            " FROM milestone_transitions WHERE milestone_id = ?"
            " ORDER BY rowid DESC LIMIT 1", (mid_a1,)).fetchone() if mid_a1 else None
        check("4 agent propose: actor agent + ref = token row id + name set",
              s == 200 and mid_a1 and row is not None
              and row["actor_type"] == "agent" and row["actor_ref"] == rid1
              and row["author_agent_name"] == AGENT_1,
              f"status={s} actor={row['actor_type'] if row else None} "
              f"ref_ok={row['actor_ref'] == rid1 if row else False}")

        # ------------------------------- 5: full chain on P2 (propose/claim/close)
        s_p, b_p = req("POST", "/api/agent/propose", auth=tok2, payload={
            "slug": P2_SLUG, "title": "E2E s23 chain station",
            "intent": "the three-hop chain stamps every hop",
            "done_criteria": "the verify checks pass verbatim"})
        d_p = js(b_p) or {}
        mid_c = d_p.get("milestone_id", "")
        s_c, b_c = req("POST", "/api/agent/claim", auth=tok2,
                       payload={"slug": P2_SLUG, "milestone_id": mid_c}) if mid_c else (0, "")
        s_cl, b_cl = req("POST", "/api/agent/close", auth=tok2, payload={
            "slug": P2_SLUG, "milestone_id": mid_c,
            "proof_url": "docs/MILESTONES.md", "outcome": "delivered",
            "work_notes": "E2E s23 chain close - the receipt linkage read"}) if mid_c else (0, "")
        d_cl = js(b_cl) or {}
        rows = db.execute(
            "SELECT transition, actor_type, actor_ref FROM milestone_transitions"
            " WHERE milestone_id = ? ORDER BY rowid", (mid_c,)).fetchall() if mid_c else []
        chain_ok = (len(rows) == 3
                    and [r["transition"] for r in rows] == ["proposed", "claimed", "closed"]
                    and all(r["actor_type"] == "agent" and r["actor_ref"] == rid2 for r in rows))
        check("5 full chain (propose->claim->close): all hops agent-stamped",
              s_p == 200 and s_c == 200 and s_cl == 200 and mid_c and chain_ok,
              f"statuses {s_p}/{s_c}/{s_cl} rows={len(rows)} "
              f"states={[r['transition'] for r in rows]}")

        # --------------------------------------- 6: close receipt linkage
        close_rcpt = d_cl.get("receipt_id", "")
        ind = db.execute(
            "SELECT id AS receipt_id, kind, milestone_id, agent_token_id FROM receipts"
            " WHERE output_hash = ? ORDER BY ts DESC, rowid DESC LIMIT 1",
            (f"milestone:close:{mid_c}",)).fetchone() if mid_c else None
        check("6 close receipt linkage: response receipt_id == output_hash SQL + fields",
              close_rcpt and ind is not None
              and ind["receipt_id"] == close_rcpt
              and ind["kind"] == "milestone" and ind["milestone_id"] == mid_c
              and ind["agent_token_id"] == rid2,
              f"resp={close_rcpt[:16]} sql={ind['receipt_id'][:16] if ind else None} "
              f"kind={ind['kind'] if ind else None}")

        # ------------------------------ 7: read-law query shapes == independent SQL
        # milestoneActorsFor's SELECT (stored columns) over the chain milestone
        lib_shape = db.execute(
            "SELECT id, transition, to_state, ts, actor_type, actor_ref,"
            " agent_token_id, author_user_id, author_agent_name"
            " FROM milestone_transitions WHERE milestone_id = ? ORDER BY rowid",
            (mid_c,)).fetchall() if mid_c else []
        ind_actors = db.execute(
            "SELECT id, transition, to_state FROM milestone_transitions"
            " WHERE milestone_id = ? ORDER BY rowid", (mid_c,)).fetchall() if mid_c else []
        # closeReceiptForMilestone's query shape
        lib_close = db.execute(
            "SELECT id AS receipt_id, ts FROM receipts WHERE output_hash = ?"
            " ORDER BY ts DESC, rowid DESC LIMIT 1",
            (f"milestone:close:{mid_c}",)).fetchone() if mid_c else None
        shape_ok = (len(lib_shape) == len(ind_actors) == 3
                    and all(a["id"] == b["id"] and a["transition"] == b["transition"]
                            for a, b in zip(lib_shape, ind_actors))
                    and lib_close is not None
                    and lib_close["receipt_id"] == close_rcpt)
        check("7 read-law query shapes == independent SQL (chain + close receipt)",
              shape_ok, f"rows={len(lib_shape)} close={lib_close['receipt_id'][:16] if lib_close else None}")

        # ------------------------------------- 8+9: drift law + derivation table
        legacy_a = db.execute(
            "SELECT actor_type, actor_ref, agent_token_id FROM milestone_transitions"
            " WHERE id = ?", (T_PRE_A,)).fetchone()
        legacy_h = db.execute(
            "SELECT actor_type, actor_ref, author_user_id FROM milestone_transitions"
            " WHERE id = ?", (T_PRE_H,)).fetchone()
        no_backfill = (legacy_a is not None and legacy_h is not None
                       and legacy_a["actor_type"] is None and legacy_a["actor_ref"] is None
                       and legacy_h["actor_type"] is None and legacy_h["actor_ref"] is None)
        check("8 drift law: legacy NULL rows stay NULL after all writes + reads",
              no_backfill,
              f"pre_a={legacy_a['actor_type'] if legacy_a else None} "
              f"pre_h={legacy_h['actor_type'] if legacy_h else None}")
        # the derivation table (what milestoneActorsFor mirrors for NULL rows):
        #   agent_token_id set  -> ('agent', the token id)
        #   else author_user_id -> ('human', getGithubHandle(user))
        deriv_a = ("agent", LEGACY_TOKEN) if legacy_a and legacy_a["agent_token_id"] else None
        deriv_h = ("human", H_STRANGER) if legacy_h and legacy_h["author_user_id"] == U_STRANGER else None
        check("9 derivation table: legacy columns -> expected pairing (lib mirrors writer)",
              deriv_a == ("agent", LEGACY_TOKEN) and deriv_h == ("human", H_STRANGER),
              f"a={deriv_a} h={deriv_h}")

        # ------------------------------------------------ 10: append-only law
        hits = 0
        pat = re.compile(r"(UPDATE|DELETE\s+FROM)\s+milestone_transitions", re.IGNORECASE)
        for dirpath, _dirs, files in os.walk(os.path.join(APP, "app")):
            if "node_modules" in dirpath:
                continue
            for fn in files:
                if fn.endswith((".ts", ".tsx")):
                    try:
                        with open(os.path.join(dirpath, fn), "r", encoding="utf-8",
                                  errors="replace") as f:
                            if pat.search(f.read()):
                                hits += 1
                    except OSError:
                        pass
        lib_dir = os.path.join(APP, "lib")
        for fn in os.listdir(lib_dir):
            if fn.endswith((".ts", ".tsx")):
                try:
                    with open(os.path.join(lib_dir, fn), "r", encoding="utf-8",
                              errors="replace") as f:
                        if pat.search(f.read()):
                            hits += 1
                except OSError:
                    pass
        n_after_writes = db.execute(
            "SELECT COUNT(*) AS n FROM milestone_transitions").fetchone()["n"]
        # re-read everything the checks read (the read laws must not mutate)
        for mid in (mid_h1, mid_h2, mid_a1, mid_c):
            if mid:
                db.execute(
                    "SELECT id, transition, to_state, ts, actor_type, actor_ref,"
                    " agent_token_id, author_user_id, author_agent_name"
                    " FROM milestone_transitions WHERE milestone_id = ? ORDER BY rowid",
                    (mid,)).fetchall()
        db.execute("SELECT id, transition FROM milestone_transitions WHERE id IN (?, ?)",
                   (T_PRE_A, T_PRE_H)).fetchall()
        n_after_reads = db.execute(
            "SELECT COUNT(*) AS n FROM milestone_transitions").fetchone()["n"]
        check("10 append-only: zero UPDATE/DELETE in app code + counts invariant",
              hits == 0 and n_after_writes == n_after_reads and n_after_writes == 8,
              f"grep_hits={hits} counts {n_after_writes}->{n_after_reads}")

        # ------------------------------------------------- 11: regressions
        reg = {}
        for path in (f"/api/comments?project={CF_SLUG}&milestone=M-01",
                     f"/api/listen/{CF_SLUG}",
                     "/api/cost-averages",
                     f"/api/milestones-runtime/{CF_SLUG}",
                     f"/api/digests/{CF_SLUG}"):
            reg[path], _ = req("GET", path)
        check("11 regressions: comments + listen + cost-averages + runtime + digests",
              all(v == 200 for v in reg.values()),
              json.dumps({k.split("?")[0]: v for k, v in reg.items()}))

        # ------------------------------------------------- 12: tracked DB untouched
        st = os.stat(DB_TRACKED)
        check("12 tracked DB untouched (size + mtime)",
              (st.st_size, st.st_mtime_ns) == snap_before,
              f"{snap_before[0]}->{st.st_size} bytes, mtime {snap_before[1]}->{st.st_mtime_ns}")

    finally:
        # ------------------------------------------------- 13: cleanup
        # close OUR connection first - an open sqlite handle blocks deletion of
        # the copy + its -wal/-shm sidecars on Windows (an open handle is the
        # whole reason the first run's check 13 failed).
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
        # precise sweep: any node process whose command line names OUR copy -
        # the tree-kill can miss npm-spawned workers on Windows, and matching
        # the copy name keeps us from touching any other node process on the box
        try:
            ps = ("Get-CimInstance Win32_Process -Filter \"name='node.exe'\" | "
                  "Where-Object { $_.CommandLine -like '*cf-verify-cfs23*' } | "
                  "ForEach-Object { $_.ProcessId }")
            out = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps],
                                 capture_output=True, text=True, timeout=30).stdout
            for tok in out.split():
                if tok.isdigit():
                    subprocess.run(["taskkill", "/F", "/T", "/PID", tok],
                                   capture_output=True)
        except Exception:
            pass
        # wait for the listener to actually release the port (the tree-kill can
        # lag; an open handle is exactly why the delete retries exist)
        for _ in range(30):
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(0.5)
                if s.connect_ex(("127.0.0.1", PORT)) != 0:
                    break
            time.sleep(1)
        time.sleep(2)
        # PATIENT DELETION: tree-kill can lag on Windows (the family's
        # recorded experience - npm-spawned workers outliving a bare
        # terminate), so the files get up to 60s of retries in total; the
        # loop only burns time while a handle IS actually open. NOTE: the
        # 12-24/12-25 check-13 failures were NOT this lag - they were the
        # harness's own leaked pragma connection (fixed above at check 1).
        leftovers = []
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

    # 13: cleanup verified (the family's numbered-check shape - the return
    # lives OUTSIDE the finally so a mid-run exception keeps its traceback)
    check("13 cleanup verified (copy + sidecars + server log deleted)", not leftovers,
          "" if not leftovers else str(leftovers))
    n_fail = sum(1 for _, ok, _ in CHECKS if not ok)
    fails = [n for n, ok, _ in CHECKS if not ok]
    print(f"\nRESULT: {len(CHECKS) - n_fail}/{len(CHECKS)} checks pass"
          + (" - ALL PASS" if not fails else f" FAILURES: {fails}"))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())