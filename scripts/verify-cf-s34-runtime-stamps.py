"""CF-S34 BUILD STEP 1: runtime + token stamps on closed milestones.

VERIFICATION script (Quinn, 2026-12-23, MAIN port of the proven sandbox harness
compute-fund-quinn 5d3b416, claim b3b6e7f; chain-runner fast resume, main claim
249ccc2). Differs from the sandbox blob ONLY by this MAIN-port provenance note +
the recorded token-shape adaptation on RAW_TOK (the established step-2/4 port
class: the sandbox token shape is prefix + 64 hex; the MAIN step-1 bearer regex
is anchored to prefix + exactly 32 hex).

What shipped:
  1. db.ts milestoneRuntimeStamps - per spine station: the claim->close WALL
     CLOCK from the milestone_transitions spine (rowid = the true sequence;
     per close cycle summed; a close without a preceding claim contributes
     nothing - honest; claimed-not-closed = honest absence; agents NEVER
     self-report runtime) + token totals from milestone-bound receipts
     (ONE SOURCE: db.milestoneSpendRollup, never a second implementation).
  2. NEW public endpoint /api/milestones-runtime/<slug> (pubproj laws:
     unknown/takedown-hidden 404, draft private to strangers; no auth).
  3. milestone-cards.tsx stamp renderer (RUN TIME + TOKENS BURNED pair per
     milestone id the payload carries; honest absence otherwise).

SPLIT RECORDED (the claim note): the row's 'panel' half = the map rich-card
surface = the map lane's uncommitted WIP (collision law: untouched; the map
panel consumes this endpoint in the merge wave - the CF-S24 precedent);
'per-run duration once the gateway meters it' = conditional future; the
averages feed = this endpoint is the source.

Laws exercised:
  - baseline honest absence: a real project with an empty spine serves []
  - LIVE API cycle: propose->claim->close over REST stamps a real runtime;
    the stamp == independent Python math over the two transition rows
    read back from the copy
  - seeded compute: single cycle == independent timedelta math (8000s)
  - seeded multi-cycle: two close cycles summed (3690s), cycles == 2
  - orphan close (corrupt data): contributes nothing, never crashes
  - claimed-not-closed: runtime null (honest absence), state claimed
  - TOKENS ONE SOURCE: seeded bound receipts == independent SQL == the
    /api/milestones-spend row for the same id
  - ledger-id binding stays on the spend surface (domains never collide)
  - unknown / takedown-hidden 404; draft private to strangers
  - card contract: the payload carries every key the renderer consumes
  - CF-S24 spend surface regression (shape intact) + pubproj health
  - the tracked DB is never touched (size + mtime identical; never opened)

Runs against a THROWAWAY copy of compute-fund.db (server pointed at it via
CF_DB_PATH). The copy (+ sidecars) and the server log are deleted at the end
(tree-kill FIRST per the step-5 harness note; retry for Windows locks).
Dev server on :3117. Usage: python scripts/verify-cf-s34-runtime-stamps.py
Exit code: 0 = all checks pass, 1 = at least one FAIL.
"""
import hashlib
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
DB_COPY = os.path.join(APP, "cf-verify-cfs34.db")
SERVER_LOG = os.path.join(ROOT, "verify-3117-s34.log")
PORT = 3117
BASE_URL = f"http://127.0.0.1:{PORT}"

CF_ID = "prj_ac5a064f8f644b5d"          # compute-fund (the first project)
CF_SLUG = "compute-fund"
CV_SLUG = "comfyui-video-ui"            # the second real project = the baseline witness
LEDGER_MILESTONE = "CF-S13"             # a real ledger row of compute-fund

TOK_ID = "***"
RAW_TOK = "cfa_" + hashlib.sha256(b"e2e-cfs34-verify-token").hexdigest()[:32]
# MAIN-port adaptation (the established step-2/4 class): the sandbox token is
# prefix + 64 hex; the MAIN step-1 bearer regex is anchored to prefix + exactly
# 32 hex - truncate. The seed hash below is computed FROM this token, so the
# store-at-mint consistency is automatic. The prefix literal stays as the
# byte-verified sandbox blob carries it (ord-probed: c,f,a,_ intact).
AGENT_NAME = "e2e-cfs34-verifier"
ALL_SCOPES = ["propose", "claim", "close", "note"]

# Seeded stations (fixed ids, deleted first - idempotent).
MSN_A = "msn_e2e_cfs34_a"   # single close cycle
MSN_B = "msn_e2e_cfs34_b"   # two close cycles
MSN_C = "msn_e2e_cfs34_c"   # orphan close (corrupt data)
MSN_D = "msn_e2e_cfs34_d"   # claimed, never closed
T_A1, T_A2 = "2026-12-20T10:00:00.000Z", "2026-12-20T12:13:20.000Z"   # 7820s
T_B1, T_B2 = "2026-12-21T08:00:00.000Z", "2026-12-21T09:00:00.000Z"   # 3600s
T_B3, T_B4 = "2026-12-21T09:30:00.000Z", "2026-12-21T09:31:30.000Z"   # 90s
T_C1 = "2026-12-22T12:00:00.000Z"                                    # orphan close
T_D1 = "2026-12-22T14:00:00.000Z"                                    # claim only
RT_A = 8000.0   # 2h13m20s = 7200 + 780 + 20 (the harness's own math, checked)
RT_B = 3690.0

P_H_ID = "prj_e2e_cfs34_hidden"      # takedown-hidden fixture
P_H_SLUG = "e2e-cfs34-hidden"
P_D_ID = "prj_e2e_cfs34_draft"       # draft fixture (private to strangers)
P_D_SLUG = "e2e-cfs34-draft"

REC_A = [("0", 1000, 500, 0.21), ("1", 200, 100, 0.03), ("2", 300, 200, 0.0)]
REC_LED = ("led", 700, 300, 0.05)    # ledger-id bound (CF-S13) - spend surface only
PROOF_URL = "https://github.com/commonweavelabs-crypto/compute-fund/commit/dc5a851"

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


def req(method, path, bearer=None, payload=None, timeout=90):
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    raw = json.dumps(payload) if payload is not None else None
    return http_req(method, BASE_URL + path, headers=headers, raw_body=raw, timeout=timeout)


def ts_secs(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def station_by_id(stations, mid):
    for s in stations:
        if s.get("id") == mid:
            return s
    return None


def ro_query(sql, params=()):
    """Read-only query against the copy with a GUARANTEED close - a crashed
    check must never leave a handle behind that defeats the cleanup delete
    (the first run's cleanup FAIL was exactly that: the SQL error propagated
    with the connection still open)."""
    db = sqlite3.connect(f"file:{DB_COPY}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        return db.execute(sql, params).fetchone()
    finally:
        db.close()


def seed(db):
    """Idempotent PRE-server seed: schema.sql (CREATE IF NOT EXISTS) + the
    e2e fixtures (fixed ids, deleted first). The live cycle's writes go
    through the API; only the compute-law fixtures are seeded directly
    (the established pattern: the API mint is owner-only by law, and the
    seeded rows are data-law fixtures on the throwaway copy).
    NOTE (the step-5 harness lesson): receipts bound to a milestone are
    seeded POST-drift (seed_post) - receipts.milestone_id is a lazy drift
    column the server's first getDb() adds; a pre-server insert would die."""
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("PRAGMA busy_timeout = 5000")
    db.execute("DELETE FROM receipts WHERE id LIKE 'rec_e2e_cfs34_%'")
    db.execute("DELETE FROM milestone_transitions WHERE milestone_id LIKE 'msn_e2e_cfs34_%'")
    db.execute("DELETE FROM milestones WHERE id LIKE 'msn_e2e_cfs34_%'")
    db.execute("DELETE FROM agent_tokens WHERE id = ?", (TOK_ID,))
    db.execute("DELETE FROM projects WHERE id IN (?, ?)", (P_H_ID, P_D_ID))
    cf = db.execute("SELECT id, owner_id, cfq_id FROM projects WHERE slug = ?", (CF_SLUG,)).fetchone()
    assert cf is not None, "compute-fund missing from the corpus"
    db.execute(
        "INSERT INTO agent_tokens (id, token_hash, user_id, project_id, agent_name, scopes, created_at, revoked_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, NULL)",
        (TOK_ID, hashlib.sha256(RAW_TOK.encode()).hexdigest(), cf["owner_id"], cf["id"],
         AGENT_NAME, json.dumps(ALL_SCOPES), "2026-12-23T00:00:00.000Z"),
    )
    # station headers + transitions (rowid = insertion order = the true sequence)
    for mid, title in [(MSN_A, "e2e s34 single-cycle fixture"), (MSN_B, "e2e s34 multi-cycle fixture"),
                       (MSN_C, "e2e s34 orphan-close fixture"), (MSN_D, "e2e s34 claimed-never-closed fixture")]:
        db.execute(
            "INSERT INTO milestones (id, project_id, title, created_at)"
            " VALUES (?, ?, ?, ?)",
            (mid, cf["id"], title, "2026-12-19T00:00:00.000Z"),
        )
    def tr(mid, transition, from_s, to_s, ts):
        db.execute(
            "INSERT INTO milestone_transitions (id, milestone_id, project_id, transition, from_state, to_state, ts)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (f"mtr_e2e_cfs34_{mid[-1]}_{transition}_{ts}", mid, cf["id"], transition, from_s, to_s, ts),
        )
    tr(MSN_A, "claimed", "planned", "claimed", T_A1)
    tr(MSN_A, "closed", "claimed", "delivered", T_A2)
    tr(MSN_B, "claimed", "planned", "claimed", T_B1)
    tr(MSN_B, "closed", "claimed", "delivered", T_B2)
    tr(MSN_B, "claimed", "delivered", "claimed", T_B3)   # corrupt-but-recorded data law:
    tr(MSN_B, "closed", "claimed", "delivered", T_B4)   # the spine records what happened;
                                                        # the stamp sums close cycles, honest
    tr(MSN_C, "closed", "planned", "delivered", T_C1)   # orphan close: no preceding claim
    tr(MSN_D, "claimed", "planned", "claimed", T_D1)
    # scratch projects for the endpoint laws (generic NOT NULL fill, the CF-S24 pattern)
    cols = {c[1] for c in db.execute("PRAGMA table_info(projects)").fetchall()}
    for pid, slug, name, status, hidden in [
        (P_H_ID, P_H_SLUG, "E2E s34 hidden fixture", "active", True),
        (P_D_ID, P_D_SLUG, "E2E s34 draft fixture", "draft", False),
    ]:
        values = {"id": pid, "cfq_id": f"CFQ-2026-999{41 if hidden else 42}", "owner_id": cf["owner_id"],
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
    db.commit()


def seed_post(db):
    """POST-drift seed (the step-5 harness lesson): the milestone-bound
    receipts - receipts.milestone_id is the CF-S24 lazy drift column the
    server's first getDb() adds, so these rows can only be inserted once
    the server has answered one request. Idempotent (fixed ids, deleted
    first)."""
    db.execute("DELETE FROM receipts WHERE id LIKE 'rec_e2e_cfs34_%'")
    cf = db.execute("SELECT id, cfq_id FROM projects WHERE slug = ?", (CF_SLUG,)).fetchone()
    for suf, tin, tout, cost in REC_A:
        db.execute(
            "INSERT INTO receipts (id, project_id, cfq_id, ts, model, kind, tokens_in, tokens_out,"
            " cost_usd, outcome, milestone_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (f"rec_e2e_cfs34_a{suf}", cf["id"], cf["cfq_id"], "2026-12-20T12:00:00.000Z",
             "qwen3:8b", "ops", tin, tout, cost, "success", MSN_A),
        )
    # a ledger-id bound receipt (CF-S13): the spend surface's domain, not the runtime's
    db.execute(
        "INSERT INTO receipts (id, project_id, cfq_id, ts, model, kind, tokens_in, tokens_out,"
        " cost_usd, outcome, milestone_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (f"rec_e2e_cfs34_{REC_LED[0]}", cf["id"], cf["cfq_id"], "2026-12-21T12:00:00.000Z",
         "qwen3:8b", "ops", REC_LED[1], REC_LED[2], REC_LED[3], "success", LEDGER_MILESTONE),
    )
    db.commit()


def main():
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    real_stat_before = os.stat(DB_REAL)   # stat ONLY - never open the tracked DB (step-6 lesson)

    shutil.copyfile(DB_REAL, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    db.row_factory = sqlite3.Row
    seed(db)
    db.close()
    print(f"seeded {DB_COPY} (copy; tracked DB untouched)")

    server = subprocess.Popen(
        f"npm run dev -- -p {PORT}",
        shell=True, cwd=APP,
        env={**os.environ, "CF_DB_PATH": DB_COPY},
        stdout=open(SERVER_LOG, "w"),
        stderr=subprocess.STDOUT,
    )
    live_msn = ""
    try:
        # 1: server up (poll the new endpoint - the first hit compiles the route
        #    and runs the lazy DB init on the copy).
        up = False
        for _ in range(90):
            try:
                s, _ = http_req("GET", BASE_URL + f"/api/milestones-runtime/{CF_SLUG}", timeout=5)
                up = s == 200
                if up:
                    break
            except OSError:
                time.sleep(2)
        check("1 server up on :3117 (dev, CF_DB_PATH=copy)", up,
              "" if up else "no 200 from /api/milestones-runtime within 180s")
        if not up:
            return 1

        # POST-drift seed (the step-5 harness lesson): receipts.milestone_id is
        # the lazy drift column the server's first getDb() just added - the
        # milestone-bound receipts can only be inserted from here on.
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
              {"milestones", "milestone_transitions", "agent_tokens"} <= tabs and "milestone_id" in rcols,
              "tables_ok=%s col=%s" % ({"milestones", "milestone_transitions", "agent_tokens"} <= tabs,
                                       "milestone_id" in rcols))

        # 3: baseline honest absence - a REAL project with an empty spine serves [].
        s, b = req("GET", f"/api/milestones-runtime/{CV_SLUG}")
        d3 = js(b) or {}
        check("3 baseline honest absence: empty-spine real project serves stations []",
              s == 200 and d3.get("stations") == [], f"http {s}, stations={d3.get('stations')}")

        # 4: the seeded fixtures are served (4 stations, honest fields).
        s, b = req("GET", f"/api/milestones-runtime/{CF_SLUG}")
        d4 = js(b) or {}
        st4 = d4.get("stations") or []
        check("4 seeded fixtures served: 4 stations (A single, B multi, C orphan, D never-closed)",
              s == 200 and len(st4) == 4, f"http {s}, n={len(st4)}")

        # 5: the LIVE API cycle over REST (the verbs are the CF-S13 surface;
        #    CF-S34 consumes their spine rows - no verb reimplemented).
        s_p, b_p = req("POST", "/api/agent/propose", bearer=RAW_TOK, payload={
            "slug": CF_SLUG, "title": "e2e s34: live runtime-cycle station",
            "intent": "prove a live claim->close cycle stamps RUN TIME automatically",
            "done_criteria": "propose->claim->close land in the spine; the stamp == the spine math"})
        d_p = js(b_p) or {}
        live_msn = str(d_p.get("milestone_id", ""))
        s_c, _ = req("POST", "/api/agent/claim", bearer=RAW_TOK,
                     payload={"slug": CF_SLUG, "milestone_id": live_msn})
        time.sleep(2)
        s_x, _ = req("POST", "/api/agent/close", bearer=RAW_TOK, payload={
            "slug": CF_SLUG, "milestone_id": live_msn, "proof_url": PROOF_URL,
            "outcome": "delivered", "work_notes": "e2e s34: live close"})
        check("5 live API cycle: propose + claim + close all 200 (the spine rows exist)",
              s_p == 200 and s_c == 200 and s_x == 200 and bool(live_msn),
              f"propose {s_p} claim {s_c} close {s_x} msn={live_msn}")

        # 6: the live stamp - state delivered, 1 cycle, runtime > 0 AND ==
        #    independent Python math over the two transition rows read back.
        s, b = req("GET", f"/api/milestones-runtime/{CF_SLUG}")
        st6 = station_by_id((js(b) or {}).get("stations") or [], live_msn)
        exp_rt = None
        if st6 and st6.get("claim_ts") and st6.get("close_ts"):
            row = ro_query(
                "SELECT MAX(CASE WHEN transition='claimed' THEN ts END) AS c,"
                " MAX(CASE WHEN transition='closed' THEN ts END) AS x"
                " FROM milestone_transitions WHERE milestone_id = ?", (live_msn,))
            exp_rt = ts_secs(row["x"]) - ts_secs(row["c"])
        check("6 live stamp: delivered, 1 cycle, runtime == independent spine math",
              st6 is not None and st6.get("state") == "delivered" and st6.get("closed_cycles") == 1
              and (st6.get("runtime_seconds") or 0) > 0 and exp_rt is not None
              and abs(st6["runtime_seconds"] - exp_rt) < 1e-3,
              f"stamp={st6.get('runtime_seconds') if st6 else None} expected={exp_rt}")

        # 7-10: the seeded compute laws.
        s, b = req("GET", f"/api/milestones-runtime/{CF_SLUG}")
        st_all = {x["id"]: x for x in ((js(b) or {}).get("stations") or [])}
        a, bb, c, dd = st_all.get(MSN_A), st_all.get(MSN_B), st_all.get(MSN_C), st_all.get(MSN_D)
        check("7 single close cycle: runtime == 8000s (independent timedelta), claim/close ts exact",
              a is not None and a.get("runtime_seconds") == RT_A and a.get("closed_cycles") == 1
              and a.get("state") == "delivered" and a.get("claim_ts") == T_A1 and a.get("close_ts") == T_A2,
              f"{a.get('runtime_seconds') if a else None}")
        check("8 multi-cycle: two close cycles summed == 3690s, cycles == 2",
              bb is not None and bb.get("runtime_seconds") == RT_B and bb.get("closed_cycles") == 2,
              f"{bb.get('runtime_seconds') if bb else None}")
        check("9 orphan close (corrupt data): contributes nothing (runtime null, cycles 0), no crash",
              c is not None and c.get("runtime_seconds") is None and c.get("closed_cycles") == 0,
              f"{c.get('runtime_seconds') if c else None}")
        check("10 claimed-never-closed: honest absence (runtime null), state claimed, claim_ts set",
              dd is not None and dd.get("runtime_seconds") is None and dd.get("state") == "claimed"
              and dd.get("claim_ts") == T_D1,
              f"{dd.get('runtime_seconds') if dd else None}/{dd.get('state') if dd else None}")

        # 11: TOKENS ONE SOURCE - endpoint == independent SQL == spend endpoint.
        sql = ro_query(
            "SELECT COALESCE(SUM(tokens_in),0) AS ti, COALESCE(SUM(tokens_out),0) AS t_o,"
            " COUNT(*) AS n FROM receipts WHERE project_id = ? AND milestone_id = ?",
            (CF_ID, MSN_A))
        s, b = req("GET", f"/api/milestones-spend/{CF_SLUG}")
        spend_row = next((r for r in ((js(b) or {}).get("spend") or []) if r.get("milestone_id") == MSN_A), None)
        check("11 tokens ONE SOURCE: endpoint == independent SQL == the spend endpoint row",
              a is not None and a.get("tokens_in") == sql["ti"] and a.get("tokens_out") == sql["t_o"]
              and a.get("runs") == sql["n"] and spend_row is not None
              and spend_row.get("tokens_in") == sql["ti"] and spend_row.get("tokens_out") == sql["t_o"]
              and spend_row.get("runs") == sql["n"],
              f"endpoint={a.get('tokens_in') if a else None}/{a.get('tokens_out') if a else None} "
              f"sql={sql['ti']}/{sql['t_o']} spend={spend_row.get('tokens_in') if spend_row else None}")

        # 12: the ledger-id domain stays on the spend surface (no collision).
        spend_led = next((r for r in ((js(b) or {}).get("spend") or []) if r.get("milestone_id") == LEDGER_MILESTONE), None)
        check("12 ledger-id binding: on the spend surface, absent from runtime stations",
              spend_led is not None and spend_led.get("tokens_in") == REC_LED[1]
              and all(x.get("id") != LEDGER_MILESTONE for x in st_all.values()),
              f"spend_row={spend_led is not None}")

        # 13-15: the endpoint laws (pubproj gates).
        s, _ = req("GET", "/api/milestones-runtime/no-such-project-e2e")
        s2, _ = req("GET", f"/api/milestones-runtime/{P_H_SLUG}")
        s3, _ = req("GET", f"/api/milestones-runtime/{P_D_SLUG}")
        check("13-15 endpoint laws: unknown 404, takedown-hidden 404, draft private to strangers 404",
              s == 404 and s2 == 404 and s3 == 404, f"{s}/{s2}/{s3}")

        # 16: the card contract - every key the renderer consumes.
        need = {"slug", "stations", "updated_at"}
        sneed = {"id", "title", "state", "claim_ts", "close_ts", "runtime_seconds",
                 "closed_cycles", "runs", "tokens_in", "tokens_out"}
        s, b = req("GET", f"/api/milestones-runtime/{CF_SLUG}")
        d16 = js(b) or {}
        st16 = (d16.get("stations") or [None])[0]
        check("16 card contract: payload carries every key the renderer consumes",
              s == 200 and need <= set(d16) and st16 is not None and sneed <= set(st16),
              f"top={sorted(need - set(d16)) or 'ok'} station={sorted(sneed - set(st16)) or 'ok' if st16 else 'none'}")

        # 17-18: regressions - the CF-S24 spend surface + pubproj health.
        s17, b17 = req("GET", f"/api/milestones-spend/{CF_SLUG}")
        d17 = js(b17) or {}
        s18, _ = req("GET", f"/api/pubproj/{CF_SLUG}")
        check("17-18 regressions: spend endpoint shape intact + pubproj 200",
              s17 == 200 and isinstance(d17.get("spend"), list) and "implied" in d17 and s18 == 200,
              f"spend {s17} pubproj {s18}")

        # 19: the tracked DB is untouched (size + mtime; never opened by anyone).
        real_stat_after = os.stat(DB_REAL)
        check("19 tracked DB untouched (size + mtime identical)",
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
        stray = [p for p in leftovers]
        print("cleanup:", "no leftovers" if not stray else f"LEFTOVERS: {stray}")
        check("20 cleanup verified (copy + sidecars + server log deleted)", not stray,
              "" if not stray else str(stray))

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    total = len(RESULTS)
    fails = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{passed}/{total} checks passed - " + ("ALL PASS" if not fails else f"FAILURES: {fails}"))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())