#!/usr/bin/env python3
"""
scripts/verify-cf-s28-step5-dashboard-drafts.py
CF-S28 step 5 - THE CF-S32 ENDORSED-DRAFTS SLOT CONSUMPTION (spec V3-21
insight view; the CF-S32 row's own record: 'the dashboard consumes it when
it lands'). The chain-runner's verification loop for this step.

The laws this step serves (all pre-existing - the step consumes, never
reimplements):
  - step-3 ranking law: top_drafts ranks by endorsement ENERGY first
    (SUM of standing snapshots), author standing at query time the
    tie-break, created desc the third tie-break, slice 10.
  - step-4 cancelled law: a cancelled draft leaves the ranking (a decided
    draft is not a promotion candidate) but stays counted (cancelled_count)
    and in draft_count (the whole tray).
  - owner law (CF-S32): anon 401; stranger/other-owner/unknown 404 -
    existence is never confirmed to a non-owner.
  - ONE SOURCE: the dashboard lib only aggregates; the ranking law lives
    in lib/listening.ts (trayForProject + ownerSignalsFor).
  - fund ONE SOURCE (CF-S24): given == independent donations SQL.
  - the digest slot STAYS null (CF-S30 - honest absence, never invented).

Gates (recorded on the ledger row):
  1. anon dashboard -> 401 (owner law unchanged);
  2. stranger (signed-in non-owner) -> 404; other-owner project -> 404;
     unknown slug -> 404;
  3. owner -> 200; endorsed_drafts is the tray payload dict
     {drafts, draft_count, cancelled_count};
  4. THE RANKING TRAP: M_A (energy 20, author standing 5) ranks ABOVE
     M_B (energy 0, author standing 60) - energy first, the step-3 law
     served through the dashboard;
  5. field-level read-back per draft (title/state/author_name/standing ==
     independent donations SQL/endorsements/energy == independent SUM SQL/
     via 'community' - no transposition);
  6. the cancelled law: M_C (energy 50, cancelled) is OUT of drafts,
     cancelled_count == 1, draft_count == 3 (the whole tray);
  7. the digest slot stays null (CF-S30 honest absence);
  8. empty-tray project -> honest empty payload (drafts [], 0, 0);
  9. fund ONE SOURCE regression: given == round(independent SQL, 2);
 10. regressions: /api/listen tray 200 (the tray law untouched, the
     cancelled stone keeps its reason there), /dashboard + /dashboard/[slug]
     pages 200, /api/dashboard cards 200;
 11. built-chunk literals (the section heading + the room link + the
     honest empty state);
 12. the tracked DB is UNTOUCHED (os.stat only - the harness never opens it).

Run:  python scripts/verify-cf-s28-step5-dashboard-drafts.py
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
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"
TRACKED_DB = APP / "compute-fund.db"
SCRATCH = Path(os.environ.get("SCRATCH", Path.home() / "AppData" / "Local" / "hermes" / "profiles" / "qwen" / "cache" / "scratch"))
WORK = SCRATCH / ("cf-s28s5-" + str(os.getpid()))
DB_COPY = WORK / "compute-fund.db"
ENV_LOCAL = APP / ".env.local"
PORT = 3139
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


def page_status(path: str, timeout: int = 90) -> int:
    try:
        with urllib.request.urlopen(BASE + path, timeout=timeout) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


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
    # the step-3/4 forgery law EXACTLY: CF_AUTH_SECRET from .env.local (else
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
    """tree-kill-first cleanup (the watchdog law): whatever holds :3139 dies."""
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
    log("CF-S28 step 5 - dashboard endorsed-drafts consumption (dev :%d)" % PORT)
    WORK.mkdir(parents=True, exist_ok=True)

    # -- 12. tracked DB: os.stat BEFORE (never opened by this harness) -----
    stat_before = TRACKED_DB.stat()

    # -- throwaway copy + fixtures -----------------------------------------
    shutil.copy2(TRACKED_DB, DB_COPY)
    U_OWNER = "usr_cfs28s5_owner"
    U_STRANGER = "usr_cfs28s5_stranger"
    U_LOW = "usr_cfs28s5_low"
    U_HIGH = "usr_cfs28s5_high"
    U_END1 = "usr_cfs28s5_end1"
    U_END2 = "usr_cfs28s5_end2"
    U_ENDC = "usr_cfs28s5_endc"
    P_MAIN = "prj_cfs28s5_main"
    P_OTHER = "prj_cfs28s5_other"
    P_EMPTY = "prj_cfs28s5_empty"
    S_MAIN = "cfs28s5-main"
    S_OTHER = "cfs28s5-other"
    S_EMPTY = "cfs28s5-empty"
    M_A = "msn_cfs28s5_a"
    M_B = "msn_cfs28s5_b"
    M_C = "msn_cfs28s5_c"
    REASON_C = "owner decided - superseded by a better draft"

    conn = sqlite3.connect(DB_COPY)
    try:
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()
        t_c = (now_dt - timedelta(hours=3)).isoformat()
        t_a = (now_dt - timedelta(hours=2)).isoformat()
        t_b = (now_dt - timedelta(hours=1)).isoformat()
        for uid in (U_OWNER, U_STRANGER, U_LOW, U_HIGH, U_END1, U_END2, U_ENDC):
            seed_row("users", {"id": uid, "email": f"{uid}@cfs28s5.test",
                               "display_name": uid, "created_at": now})
        for pid, slug, owner in ((P_MAIN, S_MAIN, U_OWNER),
                                 (P_OTHER, S_OTHER, U_STRANGER),
                                 (P_EMPTY, S_EMPTY, U_OWNER)):
            seed_row("projects", {
                "id": pid, "cfq_id": f"CFQ-2027-{pid[-4:]}", "owner_id": owner,
                "slug": slug, "name": f"CF-S28s5 {slug}", "one_liner": "fixture",
                "question": "q", "data_inputs": "[]", "method": "[]",
                "deliverable": "d", "done_criteria": "dc", "falsified_by": "fb",
                "review_process": "rp", "budget_credits": 100,
                "deadline": "2027-01-01", "assumptions": "a", "status": "active",
                "created_at": now})
        # donations = the stoneWeight trust-ladder law (dollars funded on the
        # project, demo != 2): U_LOW 500c -> standing 5, U_HIGH 6000c -> 60.
        for did, uid, pid, cents in (("don_cfs28s5_low", U_LOW, P_MAIN, 500),
                                     ("don_cfs28s5_high", U_HIGH, P_MAIN, 6000)):
            seed_row("donations", {"id": did, "user_id": uid, "project_id": pid,
                                   "amount_cents": cents, "demo": 1, "created_at": now})

        # stations: mark 'proposal' + birth transitions (rowid = the sequence;
        # the tray stays chronological). M_C gets the cancel transition after.
        def station(mid: str, author: str, title: str, created: str):
            seed_row("milestones", {"id": mid, "project_id": P_MAIN,
                                    "title": title, "mark": "proposal",
                                    "author_user_id": author, "created_at": created})
            seed_row("milestone_transitions", {
                "id": f"mtr_{mid}", "milestone_id": mid, "project_id": P_MAIN,
                "transition": "proposed", "from_state": None,
                "to_state": "community-proposal", "author_user_id": author,
                "ts": created})
        station(M_C, U_LOW, "decided-draft (the cancel fixture)", t_c)
        station(M_A, U_LOW, "energy-wins draft", t_a)
        station(M_B, U_HIGH, "standing-wins-zero-energy draft", t_b)
        # the cancel (the step-4 law's datum: the stone stays on the line).
        seed_row("milestone_transitions", {
            "id": "mtr_cfs28s5_cancel", "milestone_id": M_C, "project_id": P_MAIN,
            "transition": "cancelled", "from_state": "community-proposal",
            "to_state": "cancelled", "author_user_id": U_OWNER,
            "reason": REASON_C, "ts": (now_dt - timedelta(minutes=5)).isoformat()})
        # endorsements: M_A two snapshots of 10 (energy 20), M_C one of 50
        # (energy 50 but CANCELLED - out of the ranking, counted).
        for eid, mid, uid, snap in (("end_cfs28s5_1", M_A, U_END1, 10.0),
                                    ("end_cfs28s5_2", M_A, U_END2, 10.0),
                                    ("end_cfs28s5_c", M_C, U_ENDC, 50.0)):
            seed_row("draft_endorsements", {"id": eid, "project_id": P_MAIN,
                                            "milestone_id": mid, "user_id": uid,
                                            "standing_snapshot": snap, "created_at": now})

        # -- 1. anon -> 401 (owner law unchanged) ---------------------------
        code, j = http_json("GET", f"/api/dashboard/{S_MAIN}")
        check("anon dashboard -> 401 (owner law unchanged)", code == 401, f"got {code}")

        # -- 2. owner laws: stranger / other-owner / unknown -> 404 ---------
        code, _ = http_json("GET", f"/api/dashboard/{S_MAIN}", cookie=session_cookie(U_STRANGER))
        check("stranger (signed-in non-owner) -> 404 (existence never confirmed)",
              code == 404, f"got {code}")
        code, _ = http_json("GET", f"/api/dashboard/{S_OTHER}", cookie=session_cookie(U_OWNER))
        check("other-owner project -> 404", code == 404, f"got {code}")
        code, _ = http_json("GET", "/api/dashboard/cfs28s5-nope", cookie=session_cookie(U_OWNER))
        check("unknown slug -> 404", code == 404, f"got {code}")

        # -- 3. owner -> 200; the slot is the tray payload ------------------
        code, j = http_json("GET", f"/api/dashboard/{S_MAIN}", cookie=session_cookie(U_OWNER))
        ed = j.get("endorsed_drafts") if isinstance(j, dict) else None
        check("owner -> 200; endorsed_drafts is the tray payload dict "
              "{drafts, draft_count, cancelled_count}",
              code == 200 and isinstance(ed, dict)
              and set(ed.keys()) == {"drafts", "draft_count", "cancelled_count"}
              and isinstance(ed.get("drafts"), list),
              f"got {code}: {str(ed)[:160]}")
        drafts = ed.get("drafts", []) if isinstance(ed, dict) else []

        # -- 4. THE RANKING TRAP: energy first, above author standing -------
        top_ids = [d.get("id") for d in drafts]
        check("THE TRAP: M_A (energy 20, standing 5) ranks ABOVE M_B "
              "(energy 0, standing 60) - the step-3 law served",
              top_ids == [M_A, M_B], f"top ids: {top_ids}")

        # -- 5. field-level read-back (no transposition) --------------------
        a = next((d for d in drafts if d.get("id") == M_A), None)
        b = next((d for d in drafts if d.get("id") == M_B), None)
        sql_low = conn.execute(
            "SELECT COALESCE(SUM(amount_cents), 0) FROM donations d "
            "JOIN projects p ON p.id = d.project_id "
            "WHERE d.user_id = ? AND p.slug = ? AND d.demo != 2", (U_LOW, S_MAIN)
        ).fetchone()[0]
        sql_high = conn.execute(
            "SELECT COALESCE(SUM(amount_cents), 0) FROM donations d "
            "JOIN projects p ON p.id = d.project_id "
            "WHERE d.user_id = ? AND p.slug = ? AND d.demo != 2", (U_HIGH, S_MAIN)
        ).fetchone()[0]
        sql_energy_a = conn.execute(
            "SELECT COALESCE(SUM(standing_snapshot), 0) FROM draft_endorsements "
            "WHERE milestone_id = ?", (M_A,)).fetchone()[0]
        check("M_A field-level: title + state community-proposal + author + "
              "standing 5 == independent donations SQL + 2 endorsements + "
              "energy 20 == independent SUM SQL + via community (no transposition)",
              a and a.get("title") == "energy-wins draft"
              and a.get("state") == "community-proposal"
              and a.get("author_name") == U_LOW
              and a.get("author_standing") == round(sql_low / 100.0) == 5
              and a.get("endorsements") == 2
              and a.get("endorsement_energy") == sql_energy_a == 20
              and a.get("via") == "community",
              f"got {str(a)[:220]}")
        check("M_B field-level: author standing 60 == independent SQL + "
              "0 endorsements + energy 0",
              b and b.get("author_name") == U_HIGH
              and b.get("author_standing") == round(sql_high / 100.0) == 60
              and b.get("endorsements") == 0
              and b.get("endorsement_energy") == 0,
              f"got {str(b)[:220]}")

        # -- 6. the cancelled law -------------------------------------------
        check("M_C (cancelled, energy 50) is OUT of the drafts (a decided "
              "draft is not a promotion candidate)",
              M_C not in top_ids, f"top ids: {top_ids}")
        check("cancelled_count == 1 + draft_count == 3 (the whole tray)",
              ed.get("cancelled_count") == 1 and ed.get("draft_count") == 3,
              f"got {ed.get('cancelled_count')}/{ed.get('draft_count')}")

        # -- 7. the digest slot stays null (CF-S30 honest absence) ----------
        check("digest slot stays null (CF-S30 - honest absence, never invented)",
              j.get("digest") is None, f"got {j.get('digest')}")

        # -- 8. empty-tray project: honest empty payload --------------------
        code, j2 = http_json("GET", f"/api/dashboard/{S_EMPTY}", cookie=session_cookie(U_OWNER))
        ed2 = j2.get("endorsed_drafts") if isinstance(j2, dict) else None
        check("empty-tray project -> 200 + honest empty payload "
              "(drafts [], draft_count 0, cancelled_count 0)",
              code == 200 and isinstance(ed2, dict)
              and ed2.get("drafts") == []
              and ed2.get("draft_count") == 0
              and ed2.get("cancelled_count") == 0,
              f"got {code}: {str(ed2)[:160]}")

        # -- 9. fund ONE SOURCE regression (CF-S24) -------------------------
        sql_given = conn.execute(
            "SELECT COALESCE(SUM(amount_cents), 0) FROM donations "
            "WHERE project_id = ? AND demo != 2", (P_MAIN,)).fetchone()[0]
        given = (j.get("project") or {}).get("fund", {}).get("given")
        check("fund ONE SOURCE: given == round(independent donations SQL, 2) == 65.00",
              given == round(sql_given / 100.0, 2) == 65.0,
              f"given={given}, sql={sql_given}")

        # -- 10. regressions -------------------------------------------------
        code, j3 = http_json("GET", f"/api/listen/{S_MAIN}")
        tray = j3.get("tray", []) if isinstance(j3, dict) else []
        tray_ids = sorted(d.get("id") for d in tray)
        c_tray = next((d for d in tray if d.get("id") == M_C), None)
        check("regression: /api/listen tray 200 + the tray law untouched "
              "(3 drafts, the cancelled stone keeps state + reason there)",
              code == 200 and tray_ids == sorted([M_A, M_B, M_C])
              and c_tray and c_tray.get("state") == "cancelled"
              and c_tray.get("reason") == REASON_C,
              f"code {code}, tray {tray_ids}, C {str(c_tray)[:120]}")
        check("regression: /api/dashboard cards 200 (the visit law untouched)",
              http_json("GET", "/api/dashboard", cookie=session_cookie(U_OWNER))[0] == 200,
              "")
        check("regression: /dashboard page 200", page_status("/dashboard") == 200, "")
        check("regression: /dashboard/[slug] page 200",
              page_status(f"/dashboard/{S_MAIN}") == 200, "")

        # -- 11. built-chunk literals ---------------------------------------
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
        for lit in ("Endorsed drafts (real energy first)", "review in the room",
                    "No drafts proposed on this project yet"):
            check(f"built chunk literal {lit!r}", lit in blob, "not found in the built chunks")
    finally:
        conn.close()

    # -- 12. tracked DB untouched ------------------------------------------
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