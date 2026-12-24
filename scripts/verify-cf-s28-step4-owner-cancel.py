#!/usr/bin/env python3
"""
scripts/verify-cf-s28-step4-owner-cancel.py
CF-S28 step 4 - the OWNER-CANCEL mechanic (spec V3-17 + V3-11 glossary +
cancel-never-delete). The chain-runner's verification loop for this step.

The row's law (MILESTONE-TRANSIT-AGENT-SPEC.md):
  - V3-17: "flags are per-milestone signals to the owner + platform admins,
    never automatic cancellations (only owners cancel)".
  - V3-11 glossary: "cancelled/abandoned = owner ended it, with a reason
    (stone stays on the line)".
  - cancel-never-delete: the station and its history are INSERT-only - a
    cancel is a NEW transition ('cancelled' + the reason as DATA on the row).

Gates (recorded on the ledger row):
  1. server up (dev :3137);
  2. anon cancel -> 401 (sign-in law: the owner action carries attribution)
     + nothing stored;
  3. stranger cancel -> 403 NAMING the owner law (flags never cancel) +
     nothing stored;
  4. owner cancel of a review-lane draft -> 200 + FIELD-LEVEL readback:
     transition (cancelled/cancelled, from_state, author = the owner, token
     NULL, reason exact, no transposition), receipt (kind 'milestone',
     model 'owner-voice', output_hash milestone:cancel:<id>, token NULL,
     cost 0), event (kind 'milestone', user = the owner, ref = the station);
  5. cancel-never-delete: the station row SURVIVES + stays in the tray with
     state 'cancelled' + the reason + the digest cancelled_count;
  6. second cancel -> 409 NAMING cancel-never-delete + nothing new stored;
  7. the 'planned' review-lane state is cancellable too -> 200;
  8. left-the-lane (claimed station) -> 400 NAMING the rule (the claim law /
     the close verb end it, never this door) + nothing stored;
  9. non-draft (mark NULL) -> 400 NAMING the tray law;
 10. foreign station + unknown id -> 400 NAMING (rows are never invented);
 11. reason law: missing -> 422 field named; 3-char -> 400 (the flag-reason
     min-4 mirror);
 12. honeypot (email with http) -> 400 'Bad submission.' + nothing stored;
 13. THE V3-17 TRAP: a flag with a big reason on a live draft does NOT
     cancel it (flags are signals - the state is untouched);
 14. is_owner payload: owner true / stranger false / anon false;
 15. digest: a cancelled draft leaves top_drafts even with endorsement
     energy (a decided draft is not a promotion candidate) - the endorse
     surface itself is untouched (endorse on a cancelled draft still counts
     as history, 200);
 16. rate limit: 20/hour per user counted FROM THE SPINE - the 21st cancel
     429s and stores nothing;
 17. regressions: /api/listen + /listen + /p pages + spend 200;
 18. built-chunk literals (the CANCEL control + the cancelled rendering);
 19. the tracked DB is UNTOUCHED (os.stat only - the harness never opens it).

Run:  python scripts/verify-cf-s28-step4-owner-cancel.py
Exit 0 = all pass; exit 1 = a failed check (each printed).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"
TRACKED_DB = APP / "compute-fund.db"
SCRATCH = Path(os.environ.get("SCRATCH", Path.home() / "AppData" / "Local" / "hermes" / "profiles" / "qwen" / "cache" / "scratch"))
WORK = SCRATCH / ("cf-s28s4-" + str(os.getpid()))
DB_COPY = WORK / "compute-fund.db"
ENV_LOCAL = APP / ".env.local"
PORT = 3137
BASE = f"http://127.0.0.1:{PORT}"
DEV_LOG = WORK / "dev.log"
PASS = 0
FAIL = []


def log(msg: str) -> None:
    print(msg, flush=True)


def check(name: str, ok: bool, detail: str = "") -> None:
    global PASS
    if ok:
        PASS += 1
        log(f"  [ok]   {name}")
    else:
        FAIL.append(name)
        log(f"  [FAIL] {name}  {detail}")


def http_json(method: str, path: str, body: dict | None = None, cookie: str | None = None,
              timeout: int = 120):
    url = BASE + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if cookie:
        req.add_header("Cookie", cookie)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
            try:
                return r.status, json.loads(raw)
            except Exception:
                return r.status, {"__raw__": raw}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, {"__raw__": raw}


def exec_copy(query: str, params: tuple = ()) -> None:
    con = sqlite3.connect(DB_COPY, timeout=15)
    try:
        con.execute(query, params)
        con.commit()
    finally:
        con.close()


def notnull_placeholders(table: str, values: dict):
    """Fill every NOT NULL column the caller did not supply (the step-3 pragma
    rule: INT/REAL -> 0, else a placeholder string). Returns (cols, params)."""
    con = sqlite3.connect(DB_COPY, timeout=15)
    try:
        pragma = con.execute(f"PRAGMA table_info({table})").fetchall()
    finally:
        con.close()
    vals = dict(values)
    for row in pragma:
        name, typ, notnull, dflt = row[1], row[2], row[3], row[4]
        if notnull and name not in vals and not dflt:
            vals[name] = 0 if (typ or "").upper() in ("INTEGER", "REAL", "NUMERIC") else f"seed-{name}"
    cols = list(vals)
    return cols, [vals[c] for c in cols]


def seed_row(table: str, values: dict) -> None:
    """Idempotent DELETE-then-INSERT by primary key 'id' (step-3 pattern)."""
    exec_copy(f"DELETE FROM {table} WHERE id = ?", (values.get("id"),))
    cols, params = notnull_placeholders(table, values)
    sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})"
    exec_copy(sql, params)


def session_cookie(user_id: str) -> str:
    # the step-3 forgery law EXACTLY: CF_AUTH_SECRET from .env.local (else
    # the dev default), expiry in MILLISECONDS, payload "{uid}.{expiry}",
    # sha256-HMAC signature. The route verifies the same shape.
    secret = "dev-only-rotate-me"
    if ENV_LOCAL.exists():
        for line in ENV_LOCAL.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"^CF_AUTH_SECRET=(.*)$", line.strip())
            if m:
                v = m.group(1).strip().strip('"').strip("'")
                if v:
                    secret = v
                    break
    exp = int(time.time() * 1000) + 30 * 86400 * 1000
    payload = f"{user_id}.{exp}"
    sig = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"cf_session={payload}.{sig}"


def wait_server(deadline_s: int = 240) -> bool:
    # the step-3 warmup law: ANY HTTP response from the spend endpoint = the
    # server is up (the first request triggers getDb -> schema drift; the
    # bare /api/listen index does not exist - the tray lives at /[slug]).
    end = time.time() + deadline_s
    while time.time() < end:
        try:
            with socket.create_connection(("127.0.0.1", PORT), timeout=1):
                pass
            code, _ = http_json("GET", "/api/milestones-spend/compute-fund", timeout=10)
            if code in (200, 404, 400):
                return True
        except Exception:
            pass
        time.sleep(2)
    return False


def kill_port_process() -> None:
    """tree-kill-first cleanup (the watchdog law): whatever holds :3137 dies."""
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             f"(Get-NetTCPConnection -LocalPort {PORT} -State Listen -ErrorAction SilentlyContinue).OwningProcess"],
            capture_output=True, text=True, timeout=30,
        ).stdout
        for pid in {p.strip() for p in out.split() if p.strip().isdigit()}:
            subprocess.run(["taskkill", "/PID", pid, "/T", "/F"],
                           capture_output=True, timeout=30)
    except Exception:
        pass


def main() -> int:
    log("CF-S28 step 4 - owner-cancel verification (dev :%d)" % PORT)
    WORK.mkdir(parents=True, exist_ok=True)

    # -- 19. tracked DB: os.stat BEFORE (never opened by this harness) -----
    stat_before = TRACKED_DB.stat()

    # -- throwaway copy + fixtures -----------------------------------------
    shutil.copy2(TRACKED_DB, DB_COPY)
    U_OWNER = "usr_cfs28s4_owner"
    U_STRANGER = "usr_cfs28s4_stranger"
    U_ENDORSER = "usr_cfs28s4_endorser"
    P_MAIN = "prj_cfs28s4_main"
    P_OTHER = "prj_cfs28s4_other"
    P_DRAFT = "prj_cfs28s4_draft"
    P_HIDDEN = "prj_cfs28s4_hidden"
    S_MAIN = "cfs28s4-main"
    M_D1 = "msn_cfs28s4_d1"
    M_D2 = "msn_cfs28s4_d2"
    M_PLANNED = "msn_cfs28s4_planned"
    M_LEFT = "msn_cfs28s4_left"
    M_NONDRAFT = "msn_cfs28s4_nondraft"
    M_FOREIGN = "msn_cfs28s4_foreign"
    M_RATE = "msn_cfs28s4_rate"
    REASON_1 = "the community already settled this one - noise, not a stone (rate fixture)"
    REASON_2 = "superseded by a better draft - the owner decided (planned lane)"

    import sqlite3 as _sq  # (already imported at top; kept for the conn below)
    conn = sqlite3.connect(DB_COPY)
    try:
        now = datetime.now(timezone.utc).isoformat()
        for uid in (U_OWNER, U_STRANGER, U_ENDORSER):
            seed_row("users", {"id": uid, "email": f"{uid}@cfs28s4.test",
                               "display_name": uid, "created_at": now})
        for pid, slug, status, hidden in (
            (P_MAIN, S_MAIN, "active", None),
            (P_OTHER, "cfs28s4-other", "active", None),
            (P_DRAFT, "cfs28s4-draft", "draft", None),
            (P_HIDDEN, "cfs28s4-hidden", "active", now),
        ):
            prow = {"id": pid, "cfq_id": f"CFQ-2027-{pid[-4:]}", "owner_id": U_OWNER,
                    "slug": slug, "name": f"CF-S28s4 {slug}", "one_liner": "fixture",
                    "question": "q", "data_inputs": "[]", "method": "[]",
                    "deliverable": "d", "done_criteria": "dc", "falsified_by": "fb",
                    "review_process": "rp", "budget_credits": 100,
                    "deadline": "2027-01-01", "assumptions": "a", "status": status,
                    "created_at": now}
            if hidden:
                prow["hidden_at"] = hidden
            seed_row("projects", prow)
        # stations + birth transitions (the step-2 read law: rowid is the
        # sequence; seeded births keep the tray chronological).
        def station(mid: str, pid: str, mark: str | None, title: str, state: str | None,
                     transition: str | None = None):
            mvals = {"id": mid, "project_id": pid, "title": title, "created_at": now}
            if mark is not None:
                mvals["mark"] = mark
                mvals["author_user_id"] = U_STRANGER
            seed_row("milestones", mvals)
            if state is not None and transition is not None:
                seed_row("milestone_transitions", {
                    "id": f"mtr_{mid}", "milestone_id": mid, "project_id": pid,
                    "transition": transition, "from_state": None, "to_state": state,
                    "author_user_id": U_STRANGER if mark else None, "ts": now,
                })
        station(M_D1, P_MAIN, "proposal", "draft-one (cancel target)", "community-proposal", "proposed")
        station(M_D2, P_MAIN, "proposal", "draft-two (flag trap + rate probe)", "community-proposal", "proposed")
        station(M_PLANNED, P_MAIN, "proposal", "draft-planned (planned lane)", "planned", "claimed")
        station(M_LEFT, P_MAIN, "proposal", "draft-left-the-lane (claimed)", "claimed", "claimed")
        station(M_NONDRAFT, P_MAIN, None, "a real station (mark NULL)", None)
        station(M_FOREIGN, P_OTHER, "proposal", "foreign draft", "community-proposal", "proposed")
        station(M_RATE, P_MAIN, "proposal", "rate fixture station", "community-proposal", "proposed")

        # -- 2. anon 401 (sign-in law) + nothing stored --------------------
        code, j = http_json("POST", "/api/listen/cancel",
                            {"project_slug": S_MAIN, "milestone_id": M_D1, "reason": REASON_1})
        check("anon cancel -> 401 (sign-in law: the owner action carries attribution)",
              code == 401, f"got {code}: {str(j)[:120]}")
        n = conn.execute("SELECT COUNT(*) FROM milestone_transitions WHERE transition='cancelled'").fetchone()[0]
        check("anon attempt stored nothing", n == 0, f"cancelled transitions: {n}")

        # -- 3. stranger 403 NAMING the owner law + nothing stored ---------
        code, j = http_json("POST", "/api/listen/cancel",
                            {"project_slug": S_MAIN, "milestone_id": M_D1, "reason": REASON_1},
                            cookie=session_cookie(U_STRANGER))
        check("stranger cancel -> 403 NAMING the owner law (flags never cancel)",
              code == 403 and "owner" in str(j.get("error", "")).lower(),
              f"got {code}: {str(j)[:160]}")
        n = conn.execute("SELECT COUNT(*) FROM milestone_transitions WHERE transition='cancelled'").fetchone()[0]
        check("stranger attempt stored nothing", n == 0, f"cancelled transitions: {n}")

        # -- 4. owner cancel -> 200 + FIELD-LEVEL readback -----------------
        code, j = http_json("POST", "/api/listen/cancel",
                            {"project_slug": S_MAIN, "milestone_id": M_D1, "reason": REASON_1},
                            cookie=session_cookie(U_OWNER))
        check("owner cancel -> 200 {ok, state, receipt_id}",
              code == 200 and j.get("ok") is True and j.get("state") == "cancelled"
              and str(j.get("receipt_id", "")).startswith("rcp_"),
              f"got {code}: {str(j)[:160]}")
        rid = j.get("receipt_id", "")
        t = conn.execute(
            "SELECT transition, from_state, to_state, author_user_id, agent_token_id, "
            "author_agent_name, reason FROM milestone_transitions "
            "WHERE milestone_id=? AND transition='cancelled' ORDER BY rowid DESC LIMIT 1",
            (M_D1,)).fetchone()
        check("transition field-level: cancelled/cancelled + from_state + author = the owner "
              "+ token NULL + reason exact (no transposition)",
              t == ("cancelled", "community-proposal", "cancelled", U_OWNER, None, None, REASON_1),
              f"got {t}")
        rc = conn.execute(
            "SELECT kind, model, output_hash, milestone_id, agent_token_id, tokens_in, "
            "tokens_out, cost_usd FROM receipts WHERE id=?", (rid,)).fetchone()
        check("receipt: kind 'milestone' + model 'owner-voice' + hash milestone:cancel:<id> "
              "+ token NULL + cost 0 (the human/system path)",
              rc == ("milestone", "owner-voice", f"milestone:cancel:{M_D1}", M_D1, None, 0, 0, 0.0),
              f"got {rc}")
        ev = conn.execute(
            "SELECT kind, user_id, ref_id, project_id FROM events "
            "WHERE id=(SELECT id FROM events WHERE ref_id=? ORDER BY rowid DESC LIMIT 1)",
            (M_D1,)).fetchone()
        check("event: kind 'milestone' + user = the owner + ref = the station",
              ev == ("milestone", U_OWNER, M_D1, P_MAIN), f"got {ev}")

        # -- 5. cancel-never-delete: the stone stays on the line -----------
        mrow = conn.execute("SELECT COUNT(*) FROM milestones WHERE id=?", (M_D1,)).fetchone()[0]
        check("cancel-never-delete: the station row SURVIVES (no DELETE)", mrow == 1, f"rows: {mrow}")
        code, j = http_json("GET", f"/api/listen/{S_MAIN}")
        tray = j.get("tray", []) if isinstance(j, dict) else []
        d1 = next((d for d in tray if d.get("id") == M_D1), None)
        check("the tray KEEPS the cancelled stone with state + the reason",
              d1 is not None and d1.get("state") == "cancelled" and d1.get("reason") == REASON_1,
              f"tray entry: {str(d1)[:160]}")
        check("digest cancelled_count == 1",
              isinstance(j, dict) and j.get("digest", {}).get("cancelled_count") == 1,
              f"got {str(j.get('digest', {}).get('cancelled_count')) if isinstance(j, dict) else j}")

        # -- 6. second cancel -> 409 NAMING cancel-never-delete ------------
        code, j = http_json("POST", "/api/listen/cancel",
                            {"project_slug": S_MAIN, "milestone_id": M_D1, "reason": "second attempt"},
                            cookie=session_cookie(U_OWNER))
        check("second cancel -> 409 NAMING cancel-never-delete (the decision is made)",
              code == 409 and "cancel-never-delete" in str(j.get("error", "")),
              f"got {code}: {str(j)[:160]}")
        n = conn.execute("SELECT COUNT(*) FROM milestone_transitions WHERE transition='cancelled' "
                         "AND milestone_id=?", (M_D1,)).fetchone()[0]
        check("the refused second cancel stored nothing", n == 1, f"cancelled rows for M_D1: {n}")

        # -- 7. the 'planned' review-lane state is cancellable -------------
        code, j = http_json("POST", "/api/listen/cancel",
                            {"project_slug": S_MAIN, "milestone_id": M_PLANNED, "reason": REASON_2},
                            cookie=session_cookie(U_OWNER))
        check("owner cancel of a 'planned' review-lane draft -> 200",
              code == 200 and j.get("state") == "cancelled", f"got {code}: {str(j)[:120]}")

        # -- 8. left-the-lane (claimed) -> 400 NAMING + nothing stored -----
        code, j = http_json("POST", "/api/listen/cancel",
                            {"project_slug": S_MAIN, "milestone_id": M_LEFT, "reason": "trying to cancel a claimed station"},
                            cookie=session_cookie(U_OWNER))
        check("left-the-lane (claimed) cancel -> 400 NAMING the rule (claim law / close verb)",
              code == 400 and "close verb" in str(j.get("error", "")),
              f"got {code}: {str(j)[:160]}")
        n = conn.execute("SELECT COUNT(*) FROM milestone_transitions WHERE transition='cancelled' "
                         "AND milestone_id=?", (M_LEFT,)).fetchone()[0]
        check("the left-the-lane attempt stored nothing", n == 0, f"cancelled rows: {n}")

        # -- 9. non-draft (mark NULL) -> 400 NAMING the tray law -----------
        code, j = http_json("POST", "/api/listen/cancel",
                            {"project_slug": S_MAIN, "milestone_id": M_NONDRAFT, "reason": "not a draft at all"},
                            cookie=session_cookie(U_OWNER))
        check("non-draft cancel -> 400 NAMING the tray law (mark 'proposal')",
              code == 400 and "PROPOSED" in str(j.get("error", "")),
              f"got {code}: {str(j)[:160]}")

        # -- 10. foreign + unknown -> 400 NAMING ---------------------------
        code, j = http_json("POST", "/api/listen/cancel",
                            {"project_slug": S_MAIN, "milestone_id": M_FOREIGN, "reason": "foreign station probe"},
                            cookie=session_cookie(U_OWNER))
        check("foreign station -> 400 NAMING (rows are never invented)",
              code == 400 and "not on this project" in str(j.get("error", "")),
              f"got {code}: {str(j)[:160]}")
        code, j = http_json("POST", "/api/listen/cancel",
                            {"project_slug": S_MAIN, "milestone_id": "msn_nope", "reason": "unknown id probe"},
                            cookie=session_cookie(U_OWNER))
        check("unknown id -> 400 NAMING", code == 400, f"got {code}")

        # -- 11. reason law -------------------------------------------------
        code, j = http_json("POST", "/api/listen/cancel",
                            {"project_slug": S_MAIN, "milestone_id": M_D2},
                            cookie=session_cookie(U_OWNER))
        check("missing reason -> 422 field named",
              code == 422 and any(e.get("field") == "reason" for e in j.get("errors", [])),
              f"got {code}: {str(j)[:120]}")
        code, j = http_json("POST", "/api/listen/cancel",
                            {"project_slug": S_MAIN, "milestone_id": M_D2, "reason": "abc"},
                            cookie=session_cookie(U_OWNER))
        check("3-char reason -> 400 (the flag-reason min-4 mirror)",
              code == 400 and "at least 4" in str(j.get("error", "")),
              f"got {code}: {str(j)[:120]}")

        # -- 12. honeypot --------------------------------------------------
        code, j = http_json("POST", "/api/listen/cancel",
                            {"project_slug": S_MAIN, "milestone_id": M_D2,
                             "reason": REASON_1, "email": "bot@example.com/http://spam"},
                            cookie=session_cookie(U_OWNER))
        check("honeypot (email with http) -> 400 'Bad submission.'",
              code == 400 and j.get("error") == "Bad submission.", f"got {code}: {str(j)[:120]}")
        n = conn.execute("SELECT COUNT(*) FROM milestone_transitions WHERE transition='cancelled' "
                         "AND milestone_id=?", (M_D2,)).fetchone()[0]
        check("the honeypot attempt stored nothing on M_D2", n == 0, f"cancelled rows: {n}")

        # -- 13. THE V3-17 TRAP: flags never cancel ------------------------
        code, j = http_json("POST", "/api/comments",
                            {"project_slug": S_MAIN, "milestone_id": M_D2, "kind": "flag",
                             "reason": "this draft is noise and should be cancelled right now (big reason)"},
                            cookie=session_cookie(U_STRANGER))
        st = conn.execute("SELECT t.to_state FROM milestone_transitions t WHERE t.milestone_id=? "
                          "ORDER BY t.rowid DESC LIMIT 1", (M_D2,)).fetchone()
        n = conn.execute("SELECT COUNT(*) FROM milestone_transitions WHERE transition='cancelled' "
                         "AND milestone_id=?", (M_D2,)).fetchone()[0]
        check("V3-17 TRAP: a flag with a big reason does NOT cancel (flags are signals)",
              st and st[0] == "community-proposal" and n == 0,
              f"state: {st}, cancelled rows: {n}, flag post: {code}")

        # -- 14. is_owner payload ------------------------------------------
        code, j = http_json("GET", f"/api/listen/{S_MAIN}", cookie=session_cookie(U_OWNER))
        owner_flag = j.get("is_owner") if isinstance(j, dict) else None
        code2, j2 = http_json("GET", f"/api/listen/{S_MAIN}", cookie=session_cookie(U_STRANGER))
        stranger_flag = j2.get("is_owner") if isinstance(j2, dict) else None
        code3, j3 = http_json("GET", f"/api/listen/{S_MAIN}")
        anon_flag = j3.get("is_owner") if isinstance(j3, dict) else None
        check("is_owner: owner true / stranger false / anon false",
              owner_flag is True and stranger_flag is False and anon_flag is False,
              f"owner={owner_flag} stranger={stranger_flag} anon={anon_flag}")

        # -- 15. digest: cancelled leaves top_drafts; endorse surface intact -
        code, j = http_json("POST", "/api/listen/endorse",
                            {"project_slug": S_MAIN, "milestone_id": M_D1},
                            cookie=session_cookie(U_ENDORSER))
        check("endorse on a cancelled draft still counts as history (the surface is untouched)",
              code == 200, f"got {code}: {str(j)[:120]}")
        code, j = http_json("POST", "/api/listen/endorse",
                            {"project_slug": S_MAIN, "milestone_id": M_D2},
                            cookie=session_cookie(U_ENDORSER))
        check("endorse on the open draft -> 200", code == 200, f"got {code}: {str(j)[:120]}")
        code, j = http_json("GET", f"/api/listen/{S_MAIN}")
        tops = j.get("digest", {}).get("top_drafts", []) if isinstance(j, dict) else []
        top_ids = [d.get("id") for d in tops]
        check("a cancelled draft leaves top_drafts even WITH endorsement energy "
              "(a decided draft is not a promotion candidate)",
              M_D1 not in top_ids and M_D2 in top_ids, f"top ids: {top_ids}")
        check("digest cancelled_count == 2 (M_D1 + M_PLANNED)",
              j.get("digest", {}).get("cancelled_count") == 2,
              f"got {j.get('digest', {}).get('cancelled_count')}")

        # -- 16. rate limit: 20/hour counted FROM THE SPINE -----------------
        # U_OWNER already cancelled twice (checks 4 + 7); seed 18 more within
        # the hour -> the next POST 429s and stores nothing.
        for i in range(18):
            seed_row("milestone_transitions", {
                "id": f"mtr_rate_{i}", "milestone_id": M_RATE, "project_id": P_MAIN,
                "transition": "cancelled", "from_state": "community-proposal",
                "to_state": "cancelled", "author_user_id": U_OWNER, "ts": now,
            })
        code, j = http_json("POST", "/api/listen/cancel",
                            {"project_slug": S_MAIN, "milestone_id": M_D2, "reason": REASON_1},
                            cookie=session_cookie(U_OWNER))
        check("21st cancel in the hour -> 429 (counted FROM THE SPINE, no counter table)",
              code == 429, f"got {code}: {str(j)[:120]}")
        n = conn.execute("SELECT COUNT(*) FROM milestone_transitions WHERE transition='cancelled' "
                         "AND milestone_id=?", (M_D2,)).fetchone()[0]
        st = conn.execute("SELECT t.to_state FROM milestone_transitions t WHERE t.milestone_id=? "
                          "ORDER BY t.rowid DESC LIMIT 1", (M_D2,)).fetchone()
        check("the rate-limited cancel stored nothing (M_D2 still in the review lane)",
              n == 0 and st and st[0] == "community-proposal", f"rows: {n}, state: {st}")

        # -- 17. regressions -------------------------------------------------
        for p in (f"/listen/{S_MAIN}", "/p/compute-fund", "/api/listen/cfs28s4-main"):
            try:
                with urllib.request.urlopen(BASE + p, timeout=60) as r:
                    rc_ = r.status
            except urllib.error.HTTPError as e:
                rc_ = e.code
            check(f"regression: {p} 200", rc_ == 200, f"got {rc_}")
        code, _ = http_json("GET", "/api/milestones-spend/compute-fund")
        check("regression: /api/milestones-spend/compute-fund 200 (step-1 spine read)", code == 200, f"got {code}")

        # -- 18. built-chunk literals ---------------------------------------
        # the literal may land in ANY built chunk (this Next config puts the
        # page code in numbered shared chunks, not under chunks/app/) - scan
        # every built js file once.
        blob = ""
        scanned = 0
        for f in (APP / ".next" / "static" / "chunks").rglob("*.js"):
            scanned += 1
            try:
                blob += f.read_text(encoding="utf-8", errors="replace")
            except OSError:
                pass
        log(f"  (scanned {scanned} built chunks for the literals)")
        for lit in ("CANCEL - reason required", "CANCELLED - reason:", "cancelled: ",
                    "the stone stays on the line"):
            check(f"built chunk literal {lit!r}", lit in blob, "not found in the built chunks")
    finally:
        conn.close()

    # -- 19. tracked DB untouched ------------------------------------------
    stat_after = TRACKED_DB.stat()
    check("tracked DB untouched (os.stat only - size + mtime identical)",
          (stat_before.st_size, stat_before.st_mtime) == (stat_after.st_size, stat_after.st_mtime),
          f"before {stat_before.st_size}/{stat_before.st_mtime} after {stat_after.st_size}/{stat_after.st_mtime}")

    log("")
    log(f"RESULT: {PASS} pass, {len(FAIL)} fail" + (f" -> {FAIL}" if FAIL else "  ALL PASS"))
    return 1 if FAIL else 0


if __name__ == "__main__":
    kill_port_process()
    time.sleep(1)
    WORK.mkdir(parents=True, exist_ok=True)
    shutil.copy2(TRACKED_DB, DB_COPY)
    env = dict(os.environ)
    env["CF_DB_PATH"] = str(DB_COPY)
    logf = open(DEV_LOG, "w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(
        ["cmd", "/c", "npm", "run", "dev", "--", "-p", str(PORT)],
        cwd=str(APP), env=env, stdout=logf, stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x08),
    )
    rc = 1
    try:
        if wait_server():
            rc = main()
        else:
            log("SERVER NEVER CAME UP - dev log tail:")
            try:
                log(DEV_LOG.read_text(encoding="utf-8", errors="replace")[-2000:])
            except Exception:
                pass
    finally:
        try:
            proc.send_signal(signal.CTRL_BREAK_EVENT)
        except Exception:
            proc.kill()
        try:
            proc.wait(timeout=30)
        except Exception:
            pass
        kill_port_process()
        time.sleep(2)
        logf.close()
        for p in WORK.glob("*"):
            try:
                if p.is_file():
                    p.unlink()
                else:
                    shutil.rmtree(p)
            except Exception:
                pass
        try:
            WORK.rmdir()
        except Exception:
            pass
    sys.exit(rc)