#!/usr/bin/env python3
"""CF-S53 v2 harness - STATE UI ON THE MAP (Gui 12/25 order, v2 port of the
coordinator ledger-view widgets into the platform map component). Runs the
checks programmatically, never printed, tracked DB os.stat only, throwaway
copy via CF_DB_PATH, dev server on a swept port, forged cf_session cookies via
CF_AUTH_SECRET (the family's proven pattern, verbatim from verify-cf-s48/s51),
tree-kill + precise sweep + patient deletion cleanup. NOT deployed - deploy =
coordinator lane.

The widget itself is a client component (browser lane off - standing rule):
the API contract (the feeds + the vote door the widget consumes) + the build
gate + the built-chunk literals carry the proof.

Checks (0-12):
  0  static law (source): the widget markers in transit-map.tsx + the CSS in
     globals.css; the decisions route + lib/decisions.ts UNTOUCHED by this
     build (the consumer law); the route carries the sign-in law
  1  server up + the copy has the decisions spines + the compute-fund project
     + the owner user (the fixture identity)
  2  milestones feed data contract: stations > 100, counts sum == stations,
     the CF-S53 station carries a non-empty note (the WHY source) + ledger
     status (the filter source)
  3  decisions gates: no project 400 (names the rule), unknown slug 404
  4  seed: 5 decisions on CF-S53 (yesno/choice/text community pending, owner
     pending, resolved community) - seeded BEFORE server start
  5  anon feed: owner-scope hidden (count 4 of 5), the resolved decision
     visible (audit history), per-milestone feed, unknown milestone 400
     (names the law)
  6  vote door: anon 401 (sign-in law verbatim), stranger yes 200, duplicate
     409 (UNIQUE law), off-list choice 400, 501-char answer 400 (the answer
     law), 7-char answer 200, owner-scope vote 400 (scope law), resolved
     vote 400 (not pending)
  7  voted flags + tally: the stranger's votes read back voted=true; D1
     tally voters=1 quorum short; D2 voted=false
  8  owner view: the owner feed carries the owner-scope decision (count 5) -
     the two-view law (per CF-S50), server-side visibility only
  9  ledger claim row: CF-S53 = in progress + the Quinn BUILD STEP 2 claim
 10  built-chunk literals: AWAITING-REVIEW + cft-decision-badge + window
     closes in present in the built chunks (the CF-S49 pattern)
 11  cleanup verified (copy + sidecars + server log deleted, no leftovers)
 12  tracked DB untouched (size + mtime before==after)
"""
import hashlib
import hmac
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
DB_TRACKED = os.path.join(APP, "compute-fund.db")
DB_COPY = os.path.join(APP, "cf-verify-cfs53.db")
SERVER_LOG = os.path.join(ROOT, f"verify-s53-{int(time.time())}.log")
TRANSIT_TSX = os.path.join(APP, "app", "components", "transit-map.tsx")
GLOBALS_CSS = os.path.join(APP, "app", "globals.css")
DECISIONS_ROUTE = os.path.join(APP, "app", "api", "decisions", "route.ts")
DECISIONS_LIB = os.path.join(APP, "lib", "decisions.ts")
LEDGER_MD = os.path.join(ROOT, "docs", "MILESTONES.md")
CHUNKS_DIR = os.path.join(APP, ".next", "static")

U_STRANGER = "u_e2e_cfs53_stranger"
PRJ_ID = "prj_ac5a064f8f644b5d"          # compute-fund (probed on the tracked DB)
PRJ_SLUG = "compute-fund"
OWNER_UID = "usr_daf4835db050445195dd"   # the compute-fund project owner
MID = "CF-S53"                            # a REAL ledger row (the WHY source)
D1, D2, D3, D4, D5 = ("dec_cfs53_1", "dec_cfs53_2", "dec_cfs53_3",
                      "dec_cfs53_4", "dec_cfs53_5")
SIGN_IN_LAW = ("Sign in to vote - a vote carries your attribution and your "
               "standing weight.")

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (("  | " + detail) if detail else ""))


def pick_port(lo=3340, hi=3400):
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
    except Exception as e:
        return 0, str(e)


def js(body):
    try:
        return json.loads(body)
    except Exception:
        return None


def req(method, path, cookie=None, payload=None, timeout=90):
    headers = {"Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = f"cf_session={cookie}"
    raw = json.dumps(payload) if payload is not None else None
    return http_req(method, BASE_URL + path, headers=headers, raw_body=raw, timeout=timeout)


def auth_secret():
    """CF_AUTH_SECRET from app/.env.local if present, else the dev default
    (the family's proven functions, verbatim from verify-cf-s48/s51)."""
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


def grep_files(pattern, dirs):
    hits = []
    rx = re.compile(pattern)
    for d in dirs:
        for base, _dirs, files in os.walk(d):
            for fn in files:
                p = os.path.join(base, fn)
                try:
                    with open(p, "r", encoding="utf-8", errors="replace") as f:
                        t = f.read()
                except OSError:
                    continue
                if rx.search(t):
                    hits.append(os.path.basename(p))
    return hits


def main():
    stat_before = os.stat(DB_TRACKED)
    before = (stat_before.st_size, stat_before.st_mtime_ns)

    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    closes_iso = (now + timedelta(hours=72)).isoformat()
    made_iso = (now - timedelta(hours=6)).isoformat()

    # ----------------------------------------------------- check 0: static law
    tsx = open(TRANSIT_TSX, "r", encoding="utf-8").read()
    css = open(GLOBALS_CSS, "r", encoding="utf-8").read()
    route_src = open(DECISIONS_ROUTE, "r", encoding="utf-8").read()
    lib_src = open(DECISIONS_LIB, "r", encoding="utf-8").read()
    markers_tsx = [
        "AWAITING-REVIEW", "STATE_CHIPS", "whySnippet", "DecisionBlock",
        "/api/decisions?project=", "cft-decision-badge", "cft-why",
        "your vote is recorded", "standing-weighted, never dollar-for-dollar",
    ]
    missing = [m for m in markers_tsx if m not in tsx]
    markers_css = [".cft-why", ".cft-decision-badge", ".cft-dec-btn", ".cft-dec-form"]
    missing += [m for m in markers_css if m not in css]
    # the consumer law: this build touches the component + the CSS only
    st = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                        capture_output=True, text=True).stdout
    untouched = ("app/api/decisions" not in st and "lib/decisions.ts" not in st)
    check("0 static law: widget markers in source + CSS; decisions route+lib untouched; sign-in law in the route",
          not missing and untouched and SIGN_IN_LAW in route_src and
          "MAX_VOTES_PER_HOUR = 20" in route_src and "castVote" in lib_src,
          f"missing={missing} untouched={untouched}")

    # ------------------------------------------- seed the throwaway copy FIRST
    shutil.copy2(DB_TRACKED, DB_COPY)
    for side in ("-wal", "-shm"):
        if os.path.exists(DB_TRACKED + side):
            shutil.copy2(DB_TRACKED + side, DB_COPY + side)
    db = sqlite3.connect(DB_COPY)
    insert_fill(db, "users", {"id": U_STRANGER, "email": "e2e-cfs53-stranger@example.com",
                              "display_name": "E2E Cfs53 Stranger", "created_at": now_iso})
    owner_exists = db.execute("SELECT 1 FROM users WHERE id = ?", (OWNER_UID,)).fetchone()
    if not owner_exists:
        insert_fill(db, "users", {"id": OWNER_UID, "email": "e2e-cfs53-owner@example.com",
                                  "display_name": "E2E Cfs53 Owner", "created_at": now_iso})
    insert_fill(db, "milestone_decisions", {
        "id": D1, "project_id": PRJ_ID, "milestone_id": MID, "scope": "community",
        "question": "Should the map state-UI widgets ship with the standing vote law?",
        "kind": "yesno", "status": "pending", "window_closes_at": closes_iso,
        "created_at": made_iso})
    insert_fill(db, "milestone_decisions", {
        "id": D2, "project_id": PRJ_ID, "milestone_id": MID, "scope": "community",
        "question": "Which filter set should the map carry?",
        "kind": "choice", "options": json.dumps(["plain words", "state vocabulary"]),
        "status": "pending", "window_closes_at": closes_iso, "created_at": made_iso})
    insert_fill(db, "milestone_decisions", {
        "id": D3, "project_id": PRJ_ID, "milestone_id": MID, "scope": "community",
        "question": "One line: what would make the map clearer?",
        "kind": "text", "status": "pending", "window_closes_at": closes_iso,
        "created_at": made_iso})
    insert_fill(db, "milestone_decisions", {
        "id": D4, "project_id": PRJ_ID, "milestone_id": MID, "scope": "owner",
        "question": "Owner-private: ship the badge amber or phosphor?",
        "kind": "yesno", "status": "pending", "window_closes_at": closes_iso,
        "created_at": made_iso})
    insert_fill(db, "milestone_decisions", {
        "id": D5, "project_id": PRJ_ID, "milestone_id": MID, "scope": "community",
        "question": "Did the v1 ledger-view widgets answer Gui's order?",
        "kind": "yesno", "status": "resolved", "resolution": "yes",
        "window_closes_at": closes_iso, "created_at": (now - timedelta(days=2)).isoformat(),
        "resolved_at": (now - timedelta(days=1)).isoformat()})
    db.commit()

    secret = auth_secret()
    cookie_stranger = token_for(U_STRANGER, secret)
    cookie_owner = token_for(OWNER_UID, secret)

    # ----------------------------------------------------- start server
    server = subprocess.Popen(
        f"npm run dev -- -p {PORT}",
        shell=True, cwd=APP,
        env={**os.environ, "CF_DB_PATH": DB_COPY},
        stdout=open(SERVER_LOG, "w"),
        stderr=subprocess.STDOUT,
    )
    try:
        up = False
        for _ in range(150):
            try:
                s, _ = http_req("GET", BASE_URL + f"/api/milestones/{PRJ_SLUG}", timeout=10)
                if s == 200:
                    up = True
                    break
            except Exception:
                pass
            time.sleep(1)
        tbl = set()
        if up:
            tbl = {r[1] for r in db.execute("PRAGMA table_info(milestone_decisions)").fetchall()}
        check("1 server up + decisions spines on the copy + fixture identity",
              up and "milestone_id" in tbl and bool(owner_exists),
              f"up={up} owner_row_preexisting={bool(owner_exists)}")
        if not up:
            print("server never came up - aborting remaining checks")
            with open(SERVER_LOG, "r", encoding="utf-8", errors="replace") as f:
                print("".join(f.readlines()[-15:]))
            raise SystemExit(1)

        # 2: the milestones feed data contract (the widget's WHY + filter source)
        s, b = req("GET", f"/api/milestones/{PRJ_SLUG}")
        d = js(b) or {}
        stations = d.get("stations", [])
        counts = d.get("counts", {})
        cf = next((x for x in stations if x.get("id") == MID), None)
        why_ok = bool(cf) and isinstance(cf.get("note"), str) and len(cf["note"]) > 0
        check("2 milestones feed: stations > 100, counts sum == stations, CF-S53 carries note + ledger_status",
              s == 200 and len(stations) > 100 and sum(counts.values()) == len(stations)
              and why_ok and cf.get("record", {}).get("ledger_status") == "in progress",
              f"stations={len(stations)} counts_sum={sum(counts.values())} note_len={len(cf.get('note','')) if cf else 0}")

        # 3: decisions gates
        s1, b1 = req("GET", "/api/decisions")
        s2, b2 = req("GET", "/api/decisions?project=no-such-project")
        j1, j2 = js(b1) or {}, js(b2) or {}
        check("3 decisions gates: no project 400 (names the rule), unknown slug 404",
              s1 == 400 and j1.get("error") == "project is required."
              and s2 == 404 and j2.get("error") == "Unknown project.",
              f"{s1}/{s2}")

        # 5: anon feed - the visibility law
        s, b = req("GET", f"/api/decisions?project={PRJ_SLUG}")
        d = js(b) or {}
        ids_anon = sorted(x["id"] for x in d.get("decisions", []))
        s2, b2 = req("GET", f"/api/decisions?project={PRJ_SLUG}&milestone={MID}")
        d2 = js(b2) or {}
        ids_mid = sorted(x["id"] for x in d2.get("decisions", []))
        s3, b3 = req("GET", f"/api/decisions?project={PRJ_SLUG}&milestone=CF-S999")
        j3 = js(b3) or {}
        resolved_visible = any(x["id"] == D5 and x.get("status") == "resolved"
                               for x in d.get("decisions", []))
        check("5 anon feed: owner-scope hidden (4 of 5), resolved visible, per-milestone equal, unknown milestone 400 (names the law)",
              s == 200 and ids_anon == sorted([D1, D2, D3, D5])
              and ids_mid == ids_anon and s3 == 400
              and "not on this project" in (j3.get("error") or "")
              and resolved_visible,
              f"anon={ids_anon} mid={ids_mid} unknown={s3}")

        # 6: the vote door
        s, b = req("POST", "/api/decisions", payload={
            "project_slug": PRJ_SLUG, "decision_id": D1, "vote": "yes"})
        j = js(b) or {}
        anon_401 = s == 401 and j.get("error") == SIGN_IN_LAW
        s, b = req("POST", "/api/decisions", cookie=cookie_stranger, payload={
            "project_slug": PRJ_SLUG, "decision_id": D1, "vote": "yes"})
        yes_200 = s == 200 and (js(b) or {}).get("ok") is True
        s, b = req("POST", "/api/decisions", cookie=cookie_stranger, payload={
            "project_slug": PRJ_SLUG, "decision_id": D1, "vote": "no"})
        j = js(b) or {}
        dup_409 = s == 409 and "UNIQUE law" in (j.get("error") or "")
        s, b = req("POST", "/api/decisions", cookie=cookie_stranger, payload={
            "project_slug": PRJ_SLUG, "decision_id": D2, "vote": "gamma"})
        j = js(b) or {}
        offlist_400 = s == 400 and j.get("error") == "Pick one of the options."
        s, b = req("POST", "/api/decisions", cookie=cookie_stranger, payload={
            "project_slug": PRJ_SLUG, "decision_id": D3, "vote": "x" * 501})
        j = js(b) or {}
        long_400 = s == 400 and "one-line answer" in (j.get("error") or "")
        s, b = req("POST", "/api/decisions", cookie=cookie_stranger, payload={
            "project_slug": PRJ_SLUG, "decision_id": D3, "vote": "ship it"})
        text_200 = s == 200 and (js(b) or {}).get("ok") is True
        s, b = req("POST", "/api/decisions", cookie=cookie_stranger, payload={
            "project_slug": PRJ_SLUG, "decision_id": D4, "vote": "yes"})
        j = js(b) or {}
        scope_400 = s == 400 and "owner-credentialed" in (j.get("error") or "")
        s, b = req("POST", "/api/decisions", cookie=cookie_stranger, payload={
            "project_slug": PRJ_SLUG, "decision_id": D5, "vote": "yes"})
        j = js(b) or {}
        np_400 = s == 400 and "no longer pending" in (j.get("error") or "")
        check("6 vote door: anon 401 (law verbatim) / yes 200 / dup 409 (UNIQUE) / off-list 400 / 501-char 400 / text 200 / owner-scope 400 / resolved 400",
              anon_401 and yes_200 and dup_409 and offlist_400 and long_400
              and text_200 and scope_400 and np_400,
              f"anon401={anon_401} yes={yes_200} dup={dup_409} offlist={offlist_400} long={long_400} text={text_200} scope={scope_400} np={np_400}")

        # 7: voted flags + tally (the viewer-relative state the card renders)
        s, b = req("GET", f"/api/decisions?project={PRJ_SLUG}", cookie=cookie_stranger)
        d = js(b) or {}
        by_id = {x["id"]: x for x in d.get("decisions", [])}
        t1 = (by_id.get(D1) or {}).get("tally") or {}
        check("7 voted flags + tally: D1+D3 voted, D2 not; D1 tally voters=1 quorum short",
              by_id.get(D1, {}).get("voted") is True
              and by_id.get(D3, {}).get("voted") is True
              and by_id.get(D2, {}).get("voted") is False
              and t1.get("voters") == 1 and t1.get("quorum_met") is False,
              f"voted D1={by_id.get(D1, {}).get('voted')} D2={by_id.get(D2, {}).get('voted')} D3={by_id.get(D3, {}).get('voted')} tally={t1.get('voters')}/{t1.get('quorum_met')}")

        # 8: owner view - the two-view law (server-side visibility only)
        s, b = req("GET", f"/api/decisions?project={PRJ_SLUG}", cookie=cookie_owner)
        d = js(b) or {}
        ids_owner = sorted(x["id"] for x in d.get("decisions", []))
        check("8 owner view: the owner feed carries the owner-scope decision (5 of 5)",
              s == 200 and ids_owner == sorted([D1, D2, D3, D4, D5]),
              f"owner={ids_owner}")

        # 9: the ledger claim row
        ledger = open(LEDGER_MD, "r", encoding="utf-8", errors="replace").read()
        row = next((l for l in ledger.splitlines() if l.startswith("| CF-S53 |")), "")
        check("9 ledger claim row: CF-S53 in progress + the Quinn BUILD STEP 2 claim",
              "| in progress |" in row and "BUILD STEP 2 CLAIMED" in row and "Quinn" in row,
              f"row_len={len(row)}")

        # 10: built-chunk literals (the CF-S49 pattern)
        hits_review = grep_files("AWAITING-REVIEW", [CHUNKS_DIR])
        hits_badge = grep_files("cft-decision-badge", [CHUNKS_DIR])
        hits_window = grep_files("window closes in", [CHUNKS_DIR])
        check("10 built-chunk literals: AWAITING-REVIEW + cft-decision-badge + window closes in",
              bool(hits_review) and bool(hits_badge) and bool(hits_window),
              f"review={len(hits_review)} badge={len(hits_badge)} window={len(hits_window)}")
    finally:
        # ----------------------------------------------------- cleanup (11/12)
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)],
                           capture_output=True, timeout=30)
        except Exception:
            pass
        time.sleep(2)
        # precise sweep: any process still listening on the swept port
        try:
            out = subprocess.run(["netstat", "-ano", "-p", "TCP"],
                                 capture_output=True, text=True, timeout=30).stdout
            pids = set()
            for line in out.splitlines():
                if f"127.0.0.1:{PORT}" in line and "LISTENING" in line:
                    pids.add(line.split()[-1])
            for pid in pids:
                subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True, timeout=30)
        except Exception:
            pass
        time.sleep(2)
        db.close()
        deleted = True
        leftovers = []
        for p in [DB_COPY, DB_COPY + "-wal", DB_COPY + "-shm", SERVER_LOG]:
            for attempt in range(10):
                try:
                    if os.path.exists(p):
                        os.remove(p)
                    break
                except OSError:
                    time.sleep(1)
            else:
                deleted = False
                leftovers.append(os.path.basename(p))
        port_free = True
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.5)
            port_free = s.connect_ex(("127.0.0.1", PORT)) != 0
        check("11 cleanup verified (copy + sidecars + server log deleted, port free)",
              deleted and port_free and not leftovers, f"leftovers={leftovers} port_free={port_free}")

    stat_after = os.stat(DB_TRACKED)
    after = (stat_after.st_size, stat_after.st_mtime_ns)
    check("12 tracked DB untouched (size + mtime before==after)", before == after,
          f"{before[0]}/{before[1]} -> {after[0]}/{after[1]}")

    passed = sum(1 for _n, ok, _d in CHECKS if ok)
    print(f"\n{passed}/{len(CHECKS)} ALL PASS" if passed == len(CHECKS)
          else f"\n{passed}/{len(CHECKS)} - FAILURES PRESENT")
    sys.exit(0 if passed == len(CHECKS) else 1)


if __name__ == "__main__":
    main()