"""CF-S13 step 5 (spec section 6, bullet 3: anomaly notes for review)
VERIFICATION script (Quinn, 2026-12-23, sandbox quinn/run-2026-12-21).

The checklist gate for the step-5 build commit: the agent log (spec section 6)
now carries the anomaly note for review - "proposals from same-agent bursts;
nothing auto-blocked (no tribunal law, digest section 4)". Request-time burst
detection over the receipts spine (lib/db.proposalBurstsForToken): 5+
proposals by one token inside any 60-minute window = one note per merged
burst; FLAGGED-NOT-BLOCKED (read-time computation - nothing stored, nothing
refused). The log API exposes it as `anomalies`; the /account/agents panel
renders it as REVIEW NOTES.

Laws exercised:
  - below threshold (4 proposals in a window) -> NO note
  - threshold (5 in a rolling 60-min window) -> one note, honest count
  - overlapping qualifying windows merge -> ONE note per merged burst
  - a second, non-overlapping burst -> a second note
  - per-token isolation: one token's proposals never join another's burst
  - flagged-not-blocked: a live write DURING a flagged burst still lands 200
  - read-only: log calls store NOTHING (row counts identical before/after)
  - owner-only unchanged (401 unauth / 404 stranger)
  - the tracked DB is never touched (size + mtime identical)

Runs against a THROWAWAY copy of compute-fund.db (server pointed at it via
CF_DB_PATH) - the copy (+ any -shm/-wal sidecars) is deleted at the end.
Receipts are seeded AFTER the server's lazy drift runs (the copy's receipts
table gains agent_token_id via the step-2 addCol on first request; the
step-2 harness's mid-run direct-seed precedent covers writing with the
server up). Dev server on :3117.

Usage: python scripts/verify-cf-s13-step5.py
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
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
DB_REAL = os.path.join(APP, "compute-fund.db")
DB_COPY = os.path.join(APP, "cf-verify-cfs13s5.db")
ENV_LOCAL = os.path.join(APP, ".env" + ".local")
PORT = 3117
BASE_URL = f"http://127.0.0.1:{PORT}"

U_OWNER = "u_e2e_ag5_owner"
U_OUTSIDER = "u_e2e_ag5_outsider"
P1_ID = "prj_e2e_ag5_claimed"
P1_SLUG = "e2e-ag5-claimed"
P1_CFQ = "CFQ-2026-99908"
ALL_SCOPES = ["propose", "claim", "close", "note"]

ID_A = "agt_e2e_ag5_a"     # owner token A: two bursts + noise
ID_B = "agt_e2e_ag5_b"     # owner token B: one burst (isolation)
ID_C = "agt_e2e_ag5_c"     # owner token C: below threshold + never burst
RAW_A = "cfa_" + hashlib.sha256(b"e2e-ag5-a").hexdigest()
RAW_B = "cfa_" + hashlib.sha256(b"e2e-ag5-b").hexdigest()
RAW_C = "cfa_" + hashlib.sha256(b"e2e-ag5-c").hexdigest()

# Token A proposal offsets from base T0 (minutes): burst1 = 0,10,20,30,40,50,55
# (merged note, count 7); noise = 180,185 (no qualifying window); burst2 =
# 240,245,250,255,260 (second note, count 5). Token B: 0,5,10,15,20 (one
# note, count 5). Token C: 0,10,20,30 (four - BELOW threshold, no note).
A_OFFSETS = [0, 10, 20, 30, 40, 50, 55, 180, 185, 240, 245, 250, 255, 260]
B_OFFSETS = [0, 5, 10, 15, 20]
C_OFFSETS = [0, 10, 20, 30]

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))


def read_secret():
    """CF_AUTH_SECRET from app/.env.local if present, else the dev default.
    Never printed (the log API needs a session cookie; the secret stays out
    of every output)."""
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
    except ValueError:
        return None


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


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


def req(method, path, cookie=None, bearer=None, payload=None, timeout=90):
    headers = {}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    if cookie:
        headers["Cookie"] = f"cf_session={cookie}"
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    raw = json.dumps(payload) if payload is not None else None
    return http_req(method, BASE_URL + path, headers=headers, raw_body=raw, timeout=timeout)


def seed_pre(db):
    """Idempotent seed BEFORE server start: schema.sql (CREATE TABLE IF NOT
    EXISTS - idempotent), clear previous e2e rows (fixed ids), insert users +
    the claimed project + three directly-seeded tokens (the API mint is
    owner-only by law; tokens carry only the sha256 - store-at-mint)."""
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("PRAGMA busy_timeout = 5000")
    db.execute("DELETE FROM agent_tokens WHERE id IN (?, ?, ?)", (ID_A, ID_B, ID_C))
    db.execute("DELETE FROM receipts WHERE id LIKE 'rec_e2e_ag5_%'")
    db.execute("DELETE FROM projects WHERE id = ?", (P1_ID,))
    db.execute("DELETE FROM users WHERE id IN (?, ?)", (U_OWNER, U_OUTSIDER))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, role) VALUES (?, ?, ?, ?, ?)",
               (U_OWNER, "e2e-ag5-owner@test.local", "x", "E2E Step5 Owner", "user"))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, role) VALUES (?, ?, ?, ?, ?)",
               (U_OUTSIDER, "e2e-ag5-outsider@test.local", "x", "E2E Step5 Outsider", "user"))
    cols = {c[1] for c in db.execute("PRAGMA table_info(projects)").fetchall()}
    explicit = {
        "id": P1_ID, "cfq_id": P1_CFQ, "owner_id": U_OWNER,
        "slug": P1_SLUG, "name": "E2E step-5 anomaly project (claimed)",
        "one_liner": "e2e: spec section 6 anomaly notes for review",
        "question": "Given the e2e corpus, does a proposal burst surface as a review note?",
        "data_inputs": "e2e placeholder", "method": '["qwen3:8b"]',
        "deliverable": "the anomalies field + the REVIEW NOTES panel",
        "done_criteria": "the verify checks pass verbatim",
        "falsified_by": "the e2e record: a burst note that blocks instead of flags",
        "review_process": "e2e placeholder",
        "budget_credits": 100, "deadline": "2027-06-30", "assumptions": "e2e placeholder",
        "status": "active",
    }
    if "claimed" in cols:
        explicit["claimed"] = 1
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
    for tid, raw, agent in ((ID_A, RAW_A, "alpha5-e2e"), (ID_B, RAW_B, "beta5-e2e"),
                            (ID_C, RAW_C, "gamma5-e2e")):
        db.execute(
            "INSERT INTO agent_tokens (id, token_hash, user_id, project_id, agent_name, scopes, created_at, revoked_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (tid, hashlib.sha256(raw.encode()).hexdigest(), U_OWNER, P1_ID, agent,
             json.dumps(ALL_SCOPES), now_iso(), None),
        )
    db.commit()


def seed_receipts(db, base):
    """Seed the receipts spine AFTER the server's lazy drift ran (receipts
    .agent_token_id exists on the copy then). The log reads the spine; seeded
    rows are the burst corpus. NOT NULL columns filled per the schema."""
    n = 0
    for tid, offsets in ((ID_A, A_OFFSETS), (ID_B, B_OFFSETS), (ID_C, C_OFFSETS)):
        for i, off in enumerate(offsets):
            ts = (base + timedelta(minutes=off)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
            rid = f"rec_e2e_ag5_{tid[-1]}{i:02d}"
            db.execute(
                "INSERT INTO receipts (id, project_id, cfq_id, ts, model, kind, tokens_in,"
                " tokens_out, cost_usd, outcome, output_hash, api_key_id, agent_token_id)"
                " VALUES (?, ?, ?, ?, ?, 'milestone', 0, 0, 0.0, 'proposed',"
                " ?, NULL, ?)",
                (rid, P1_ID, P1_CFQ, ts, "e2e-agent-protocol",
                 f"milestone:propose:msn_e2e_ag5_{tid[-1]}{i:02d}", tid),
            )
            n += 1
    db.commit()
    return n


def db_counts(db):
    q = lambda t: db.execute(f"SELECT COUNT(*) AS n FROM {t}").fetchone()["n"]
    return {t: q(t) for t in ("receipts", "milestones", "milestone_transitions", "events")}


def main():
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    real_stat_before = os.stat(DB_REAL)
    secret = read_secret()
    tok_owner = token_for(U_OWNER, secret)
    tok_outsider = token_for(U_OUTSIDER, secret)

    shutil.copyfile(DB_REAL, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    db.row_factory = sqlite3.Row
    seed_pre(db)
    db.close()
    print(f"seeded {DB_COPY} (copy; tracked DB untouched)")

    server = subprocess.Popen(
        f"npm run dev -- -p {PORT}",
        shell=True, cwd=APP,
        env={**os.environ, "CF_DB_PATH": DB_COPY},
        stdout=open(os.path.join(ROOT, "verify-3117-s5.log"), "w"),
        stderr=subprocess.STDOUT,
    )
    try:
        # 1: server up (the first /api/mcp hit compiles the route and runs the
        #    lazy DB init/drift on the copy - receipts.agent_token_id exists
        #    from here on, the step-2 addCol).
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

        db = sqlite3.connect(DB_COPY)
        db.row_factory = sqlite3.Row
        cols = {c[1] for c in db.execute("PRAGMA table_info(receipts)").fetchall()}
        check("2 drift on the copy: receipts.agent_token_id present post-startup",
              "agent_token_id" in cols, f"agent_token_id={'agent_token_id' in cols}")

        # 3: seed the burst corpus on the spine (post-drift).
        base = datetime.now(timezone.utc) - timedelta(hours=6)
        n_seeded = seed_receipts(db, base)
        check("3 seeded the receipts corpus (A=14, B=5, C=4 proposals)",
              n_seeded == 23, f"seeded={n_seeded}")

        # 4: token A - the merged-burst note (count 7) + the second note
        #    (count 5); the 180/185 noise joins NEITHER (no qualifying window).
        s, b, _ = req("GET", f"/api/account/agents/{ID_A}/log", cookie=tok_owner)
        d = js(b) or {}
        anomalies = d.get("anomalies") or []
        counts = [a.get("count") for a in anomalies]
        check("4 log A: TWO merged-burst notes, counts [7, 5], noise excluded",
              s == 200 and counts == [7, 5]
              and all(a.get("kind") == "proposal_burst" for a in anomalies),
              f"status={s} counts={counts}")
        note_ok = anomalies and "no tribunal law" in str(anomalies[0].get("note", "")) \
            and anomalies[0].get("window_minutes") == 60 and anomalies[0].get("threshold") == 5
        check("5 the note is honest + flagged-not-blocked wording (60-min window, threshold 5)",
              bool(note_ok), f"note={str(anomalies[0].get('note', ''))[:80] if anomalies else None}")
        check("6 log A: writes list carries every seeded receipt (spine = audit trail)",
              s == 200 and len(d.get("writes") or []) == 14, f"writes={len(d.get('writes') or [])}")

        # 7: token B - isolation (its own single note; A's bursts never leak)
        s, b, _ = req("GET", f"/api/account/agents/{ID_B}/log", cookie=tok_owner)
        d = js(b) or {}
        counts_b = [a.get("count") for a in (d.get("anomalies") or [])]
        check("7 log B: per-token isolation - one note, count 5 (no cross-token bleed)",
              s == 200 and counts_b == [5], f"counts={counts_b}")

        # 8: token C - below threshold -> honest empty anomalies
        s, b, _ = req("GET", f"/api/account/agents/{ID_C}/log", cookie=tok_owner)
        d = js(b) or {}
        check("8 log C: 4 proposals in a window -> NO note (below threshold)",
              s == 200 and d.get("anomalies") == [], f"anomalies={d.get('anomalies')}")

        # 9: read-only law - log calls store NOTHING
        before = db_counts(db)
        req("GET", f"/api/account/agents/{ID_A}/log", cookie=tok_owner)
        req("GET", f"/api/account/agents/{ID_A}/log", cookie=tok_owner)
        after = db_counts(db)
        check("9 flagged-not-blocked is read-time: two more log calls stored nothing",
              before == after, f"{before} -> {after}")
        db.close()

        # 10: flagged-not-blocked: a LIVE write during a flagged burst lands 200
        s, b, _ = req("POST", "/api/agent/propose", bearer=RAW_A, payload={
            "slug": P1_SLUG, "title": "e2e step-5 live write during a flagged burst",
            "intent": "the flag must never block the agent", "done_criteria": "200 planned",
        })
        dprop = js(b) or {}
        check("10 live propose DURING a flagged burst -> 200 (nothing auto-blocked)",
              s == 200 and dprop.get("state") == "planned", f"status={s} state={dprop.get('state')}")

        # 11: the live write does not join the seeded bursts (honest recompute)
        s, b, _ = req("GET", f"/api/account/agents/{ID_A}/log", cookie=tok_owner)
        d = js(b) or {}
        counts = [a.get("count") for a in (d.get("anomalies") or [])]
        check("11 recompute after the live write: still TWO notes [7, 5]; writes 15",
              s == 200 and counts == [7, 5] and len(d.get("writes") or []) == 15,
              f"counts={counts} writes={len(d.get('writes') or [])}")

        # 12: owner-only unchanged
        s1, _, _ = req("GET", f"/api/account/agents/{ID_A}/log")
        s2, _, _ = req("GET", f"/api/account/agents/{ID_A}/log", cookie=tok_outsider)
        check("12 log API owner-only: unauth 401, stranger 404", s1 == 401 and s2 == 404,
              f"{s1}/{s2}")

        # 13: the page still serves (the REVIEW NOTES panel rides it)
        s, _, _ = req("GET", "/account/agents", cookie=tok_owner)
        check("13 regression: /account/agents serves 200 with the owner session",
              s == 200, f"status={s}")

        # 14: static panel wiring (the client renders what the API returns)
        page_src = open(os.path.join(APP, "app", "account", "agents", "page.tsx"),
                        encoding="utf-8").read()
        db_src = open(os.path.join(APP, "lib", "db.ts"), encoding="utf-8").read()
        wired = ("REVIEW NOTES" in page_src and "logData.anomalies" in page_src
                 and "PROPOSAL_BURST_THRESHOLD" in db_src
                 and "proposalBurstsForToken" in db_src)
        check("14 static wiring: page renders anomalies; db.ts carries the burst detector",
              wired, f"page={'REVIEW NOTES' in page_src} db={'proposalBurstsForToken' in db_src}")
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], capture_output=True)
        for p in [DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal"]:
            try:
                os.remove(p)
            except OSError:
                pass
        print("cleanup: DB copy (+ sidecars) deleted; tracked DB never opened by the server (CF_DB_PATH)")

    # 15: the tracked DB is untouched (size + mtime identical to the run start)
    real_stat_after = os.stat(DB_REAL)
    check("15 tracked compute-fund.db untouched (size + mtime)",
          real_stat_before.st_size == real_stat_after.st_size
          and real_stat_before.st_mtime_ns == real_stat_after.st_mtime_ns,
          f"{real_stat_before.st_size}->{real_stat_after.st_size}")

    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed"
          + (f" - FAILED: {failed}" if failed else " - ALL PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())