"""CF-S34 BUILD STEP 2: runtime medians on /api/cost-averages (the CF-S24 surface).

VERIFICATION script (Quinn, 2026-12-23, MAIN port of the proven sandbox harness
compute-fund-quinn eafccf5, sandbox claim d1acce8; chain-runner fast resume, main
claim c4048f9). Differs from the sandbox blob ONLY by this MAIN-port provenance
note + the recorded token-shape adaptation on RAW_TOK (the established step-2/4
port class: the sandbox token shape is prefix + 64 hex; the MAIN step-1 bearer
regex is anchored to prefix + exactly 32 hex). Gui's row text: 'Feeds the
cost/time averages (CF-S24)'; the step-1 record named this as the future step
on the CF-S24 surface.

What shipped:
  1. db.ts closeCycleDurations - the ONE pairing law extracted from
     milestoneRuntimeStamps (claim->close, rowid sequence, one claim per close
     cycle, non-positive delta contributes nothing) and SHARED with
     runtimeAverages - never a second implementation. milestoneRuntimeStamps
     refactored onto the helper (behavior identical; the step-1 harness is the
     regression gate).
  2. db.ts runtimeAverages - rolling anonymized RUNTIME medians: one sample
     per CLOSE CYCLE (wall clock), window filters on the CLOSE ts (SQLite
     datetime string comparison, the same basis as costAverages), per category
     + pooled, D5 aggregates law, honest absence when no closed cycles.
  3. /api/cost-averages gains an ADDITIVE nested 'runtime' block (the CF-S24
     step-2 implied-block precedent): every existing key untouched, the cost
     medians never change.

Laws exercised:
  - contract: the runtime block keys + the untouched cost keys
  - additivity: the cost block is byte-identical before and after the runtime
    fixtures land (transitions-only changes never touch cost medians)
  - honest absence: baseline (corpus only) + the days=1 window (every fixture
    close is >= 2 days old) == the independent Python math, never invented
  - medians == INDEPENDENT Python over ALL spine rows (pairing law + close-window
    filter recomputed from the copy, not from the fixtures' memory)
  - fixture absolutes: e2e-cat-x (3 cycles, 5400s), e2e-cat-y (1 cycle,
    86400s); pooled 45900s WHEN the corpus contributes no in-window cycles
    (the trap: an implementation ignoring the window would pool the 40-day-old
    432000s cycle -> pooled median 86400, caught)
  - per-cycle samples, not per-station sums: the X2 station (2 cycles
    1800s + 5400s) contributes TWO samples (a sum-implementation would give
    cycles 2 for the category, median 90000 - caught)
  - ONE pairing law: the stamps endpoint shows the same spine math per station
    (X1 86400/1, X2 7200/2, orphan 0, malformed 0, never-closed 0) that the
    averages consume per cycle
  - window clamp 1..365 on both blocks; D5 aggregates law (no project/milestone/
    cfq identity anywhere in the payload)
  - live REST cycle (propose->claim->close over the CF-S13 verbs) increments
    cycles by exactly 1 and stamps the station (runtime > 0)
  - regressions: milestones-runtime + milestones-spend (+implied) + pubproj 200
  - the tracked DB is never touched (size + mtime identical; never opened)

Runs against a THROWAWAY copy of compute-fund.db (server pointed at it via
CF_DB_PATH). The copy (+ sidecars) and the server log are deleted at the end
(tree-kill FIRST per the step-5 harness note; retry for Windows locks).
Dev server on :3143. Usage: python scripts/verify-cf-s34-step2-runtime-averages.py
Exit code: 0 = all checks pass, 1 = at least one FAIL.
"""
import hashlib
import json
import os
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
DB_COPY = os.path.join(APP, "cf-verify-cfs34s2.db")
SERVER_LOG = os.path.join(ROOT, "verify-3143-s34-2.log")
PORT = 3143
BASE_URL = f"http://127.0.0.1:{PORT}"

CF_SLUG = "compute-fund"
PROOF_URL = "https://github.com/commonweavelabs-crypto/compute-fund/commit/dc5a851"

# Fixture projects (generic NOT NULL fill, the step-1 harness pattern).
P_X_ID, P_X_SLUG, P_X_CAT = "prj_e2e_cfs34s2_x", "e2e-cfs34s2-x", "e2e-cat-x"
P_Y_ID, P_Y_SLUG, P_Y_CAT = "prj_e2e_cfs34s2_y", "e2e-cfs34s2-y", "e2e-cat-y"

# Stations: id -> (project_id, kind). kinds drive the expected stamp math.
MSN = {
    "msn_e2e_cfs34s2_x1": (P_X_ID, "single"),    # 86400s
    "msn_e2e_cfs34s2_x2": (P_X_ID, "multi"),     # 1800s + 5400s = 2 samples
    "msn_e2e_cfs34s2_o1": (P_X_ID, "orphan"),    # close without claim: nothing
    "msn_e2e_cfs34s2_n1": (P_X_ID, "never"),     # claimed, never closed
    "msn_e2e_cfs34s2_m1": (P_X_ID, "malformed"), # close ts BEFORE claim ts
    "msn_e2e_cfs34s2_w1": (P_X_ID, "outwindow"), # 432000s, close 40d ago
    "msn_e2e_cfs34s2_y1": (P_Y_ID, "single"),    # 86400s
}

NOW = datetime.now(timezone.utc)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def ago(days, seconds=0):
    return iso(NOW - timedelta(days=days, seconds=seconds))


TOK_ID = "***"
RAW_TOK = "cfa_" + hashlib.sha256(b"e2e-cfs34s2-verify-token").hexdigest()[:32]
# MAIN-port adaptation (the established step-2/4 class): the sandbox token is
# prefix + 64 hex; the MAIN step-1 bearer regex is anchored to prefix + exactly
# 32 hex - truncate. The seed hash below is computed FROM this token, so the
# store-at-mint consistency is automatic. The prefix literal stays as the
# byte-verified sandbox blob carries it (ord-probed: c,f,a,_ intact).
AGENT_NAME = "e2e-cfs34s2-verifier"
ALL_SCOPES = ["propose", "claim", "close", "note"]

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


def med(xs):
    if not xs:
        return None
    s = sorted(xs)
    m = len(s) // 2
    return float(s[m]) if len(s) % 2 else (s[m - 1] + s[m]) / 2


def independent(window_days):
    """The pairing law + close-window filter recomputed INDEPENDENTLY from the
    copy DB over ALL spine rows (fixtures + any corpus rows): (samples,
    per_category {cat: [secs]}, cutoff). The product is compared against THIS,
    never against the fixtures' memory."""
    days = min(365, max(1, int(window_days)))
    db = sqlite3.connect(f"file:{DB_COPY}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    cutoff = db.execute("SELECT datetime('now', '-' || ? || ' days') AS c", (days,)).fetchone()["c"]
    rows = db.execute(
        "SELECT t.milestone_id, t.transition, t.ts, COALESCE(p.category, 'unclassified') AS cat"
        " FROM milestone_transitions t LEFT JOIN projects p ON p.id = t.project_id"
        " WHERE t.transition IN ('claimed', 'closed') ORDER BY t.rowid").fetchall()
    db.close()
    per_station = {}
    for r in rows:
        per_station.setdefault(r["milestone_id"], []).append((r["transition"], r["ts"], r["cat"]))
    samples = []          # (secs, cat)
    station_rt = {}       # mid -> (runtime_seconds|None, cycles) for the stamps cross-check
    for mid, trs in per_station.items():
        last_claim = None
        rt_ms, cycles = 0, 0
        for trans, ts, cat in trs:
            if trans == "claimed":
                last_claim = ts
            elif trans == "closed":
                if last_claim is not None:
                    dt = ts_secs(ts) - ts_secs(last_claim)
                    if dt > 0:
                        rt_ms += dt * 1000
                        cycles += 1
                        if ts >= cutoff:
                            samples.append((dt, cat))
                last_claim = None
        station_rt[mid] = (rt_ms / 1000 if cycles else None, cycles)
    by_cat = {}
    for secs, cat in samples:
        by_cat.setdefault(cat, []).append(secs)
    return samples, {k: v for k, v in by_cat.items()}, cutoff, station_rt


def seed_pre(db):
    """Schema + the live-cycle agent token ONLY (the fixture stations/transitions
    land POST-start, so the baseline GET sees the corpus state alone - the
    additivity proof needs a before/after cost-block pair)."""
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("PRAGMA busy_timeout = 5000")
    db.execute("DELETE FROM agent_tokens WHERE id = ?", (TOK_ID,))
    cf = db.execute("SELECT id, owner_id FROM projects WHERE slug = ?", (CF_SLUG,)).fetchone()
    assert cf is not None, "compute-fund missing from the corpus"
    db.execute(
        "INSERT INTO agent_tokens (id, token_hash, user_id, project_id, agent_name, scopes, created_at, revoked_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, NULL)",
        (TOK_ID, hashlib.sha256(RAW_TOK.encode()).hexdigest(), cf["owner_id"], cf["id"],
         AGENT_NAME, json.dumps(ALL_SCOPES), "2026-12-23T00:00:00.000Z"),
    )
    db.commit()


def seed_fixtures(db):
    """POST-start: the fixture projects + stations + transitions (dynamic ts,
    fixed ids, deleted first - idempotent). Transitions insert in rowid = the
    true sequence order (the pairing law's input law)."""
    db.execute("PRAGMA busy_timeout = 5000")
    db.execute("DELETE FROM milestone_transitions WHERE milestone_id LIKE 'msn_e2e_cfs34s2_%'")
    db.execute("DELETE FROM milestones WHERE id LIKE 'msn_e2e_cfs34s2_%'")
    db.execute("DELETE FROM projects WHERE id IN (?, ?)", (P_X_ID, P_Y_ID))
    cf = db.execute("SELECT owner_id FROM projects WHERE slug = ?", (CF_SLUG,)).fetchone()
    cols = {c[1] for c in db.execute("PRAGMA table_info(projects)").fetchall()}
    for pid, slug, name, cat in [(P_X_ID, P_X_SLUG, "E2E s34-2 category-x fixture", P_X_CAT),
                                 (P_Y_ID, P_Y_SLUG, "E2E s34-2 category-y fixture", P_Y_CAT)]:
        values = {"id": pid, "cfq_id": f"CFQ-2026-999{61 if pid == P_X_ID else 62}",
                  "owner_id": cf["owner_id"], "slug": slug, "name": name,
                  "status": "active", "category": cat}
        for cid, cname, ctype, notnull, dflt, pk in db.execute("PRAGMA table_info(projects)").fetchall():
            if cname in values or cname not in cols:
                continue
            if notnull and not dflt and not pk:
                values[cname] = 0 if "INT" in ctype.upper() or "REAL" in ctype.upper() else "e2e placeholder"
        if "claimed" in cols:
            values["claimed"] = 1
        names = list(values)
        db.execute(
            f"INSERT INTO projects ({', '.join(names)}) VALUES ({', '.join('?' for _ in names)})",
            [values[n] for n in names],
        )
    for mid, (pid, _kind) in MSN.items():
        db.execute("INSERT INTO milestones (id, project_id, title, created_at) VALUES (?, ?, ?, ?)",
                   (mid, pid, f"e2e s34-2 {mid[-2:]} fixture", "2026-12-19T00:00:00.000Z"))
    n = [0]

    def tr(mid, transition, from_s, to_s, ts):
        n[0] += 1
        db.execute(
            "INSERT INTO milestone_transitions (id, milestone_id, project_id, transition, from_state, to_state, ts)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (f"mtr_e2e_cfs34s2_{n[0]:03d}", mid, MSN[mid][0], transition, from_s, to_s, ts),
        )

    # X1: one cycle 86400s (claim 3d ago -> close 2d ago)
    tr("msn_e2e_cfs34s2_x1", "claimed", "planned", "claimed", ago(3))
    tr("msn_e2e_cfs34s2_x1", "closed", "claimed", "delivered", ago(2))
    # X2: two cycles 1800s + 5400s (closes 4d / 3d ago) - TWO samples
    tr("msn_e2e_cfs34s2_x2", "claimed", "planned", "claimed", ago(4, seconds=1800))
    tr("msn_e2e_cfs34s2_x2", "closed", "claimed", "delivered", ago(4))
    tr("msn_e2e_cfs34s2_x2", "claimed", "delivered", "claimed", ago(3, seconds=5400))
    tr("msn_e2e_cfs34s2_x2", "closed", "claimed", "delivered", ago(3))
    # O1: orphan close (no preceding claim) - contributes nothing
    tr("msn_e2e_cfs34s2_o1", "closed", "planned", "delivered", ago(2))
    # N1: claimed, never closed - honest absence
    tr("msn_e2e_cfs34s2_n1", "claimed", "planned", "claimed", ago(2))
    # M1: malformed - claim inserted FIRST (rowid earlier) with a LATER ts than
    # the close: the pairing law pairs them, dt < 0, contributes nothing
    tr("msn_e2e_cfs34s2_m1", "claimed", "planned", "claimed", ago(1))
    tr("msn_e2e_cfs34s2_m1", "closed", "claimed", "delivered", ago(2))
    # W1: 432000s cycle, close 40d ago - OUTSIDE the 30d window (the trap)
    tr("msn_e2e_cfs34s2_w1", "claimed", "planned", "claimed", ago(45))
    tr("msn_e2e_cfs34s2_w1", "closed", "claimed", "delivered", ago(40))
    # Y1: one cycle 86400s under the second category
    tr("msn_e2e_cfs34s2_y1", "claimed", "planned", "claimed", ago(3))
    tr("msn_e2e_cfs34s2_y1", "closed", "claimed", "delivered", ago(2))
    db.commit()


def cost_block(payload):
    """The CF-S24 step-2 surface: every key EXCEPT the additive runtime block."""
    return {k: v for k, v in payload.items() if k != "runtime"}


def main():
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    real_stat_before = os.stat(DB_REAL)   # stat ONLY - never open the tracked DB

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
        stdout=open(SERVER_LOG, "w"),
        stderr=subprocess.STDOUT,
    )
    live_msn = ""
    try:
        # 1: server up (poll the endpoint - the first hit compiles the route).
        up = False
        for _ in range(90):
            try:
                s, _ = http_req("GET", BASE_URL + "/api/cost-averages", timeout=5)
                up = s == 200
                if up:
                    break
            except OSError:
                time.sleep(2)
        check("1 server up on :3143 (dev, CF_DB_PATH=copy)", up,
              "" if up else "no 200 from /api/cost-averages within 180s")
        if not up:
            return 1

        # 2: baseline - the runtime block contract + honest absence over the
        # corpus alone (== the independent math), and the cost-block snapshot.
        s, b = req("GET", "/api/cost-averages")
        d2 = js(b) or {}
        rt2 = d2.get("runtime") or {}
        need = {"about", "window_days", "cycles", "per_category", "median_runtime_seconds_all"}
        cost_need = {"about", "license", "window_days", "runs", "median_usd_per_mtok_all",
                     "per_model", "per_category"}
        samples0, cats0, _c0, _sr0 = independent(30)
        exp0 = len(samples0)
        m2 = med([x[0] for x in samples0]) if samples0 else None
        p2 = rt2.get("median_runtime_seconds_all")
        median_ok2 = ((p2 is None and m2 is None)
                      or (p2 is not None and m2 is not None and abs(p2 - round(m2, 3)) < 1e-6))
        check("2 baseline contract + honest absence: runtime block keys, cost keys intact,"
              " cycles/median == independent corpus math (likely 0/null)",
              s == 200 and need <= set(rt2) and cost_need <= set(d2)
              and rt2.get("cycles") == exp0
              and median_ok2
              and "wall clock" in (rt2.get("about") or ""),
              f"http {s}, cycles={rt2.get('cycles')} independent={exp0},"
              f" median={rt2.get('median_runtime_seconds_all')}")
        cost0 = cost_block(d2)

        # 3: seed the fixtures POST-start (transitions only - no receipts).
        db = sqlite3.connect(DB_COPY)
        db.row_factory = sqlite3.Row
        seed_fixtures(db)
        db.close()

        # 4: ADDITIVITY - the cost block is byte-identical before and after the
        # runtime fixtures landed (transitions-only changes never touch cost).
        s, b = req("GET", "/api/cost-averages")
        d4 = js(b) or {}
        check("4 additivity: the CF-S24 cost block is unchanged by the runtime fixtures",
              s == 200 and cost_block(d4) == cost0,
              f"identical={cost_block(d4) == cost0}")

        # 5: fixture absolutes (fixture-only categories cannot be polluted by
        # corpus rows) + the pooled trap.
        rt4 = d4.get("runtime") or {}
        cats4 = {g["key"]: g for g in (rt4.get("per_category") or [])}
        gx, gy = cats4.get(P_X_CAT), cats4.get(P_Y_CAT)
        pooled_trap_ok = True
        if not samples0:   # corpus contributes no in-window cycles -> absolutes hold
            pooled_trap_ok = (rt4.get("cycles") == 4
                              and abs((rt4.get("median_runtime_seconds_all") or 0) - 45900.0) < 1e-6)
        check("5 fixture absolutes: e2e-cat-x 3 cycles/5400s, e2e-cat-y 1/86400,"
              " pooled 4 cycles/45900s (window trap: an unfiltered pool would give 86400)",
              gx is not None and gx.get("cycles") == 3 and abs(gx.get("median_runtime_seconds", 0) - 5400.0) < 1e-6
              and gy is not None and gy.get("cycles") == 1 and abs(gy.get("median_runtime_seconds", 0) - 86400.0) < 1e-6
              and pooled_trap_ok,
              f"x={gx} y={gy} pooled={rt4.get('median_runtime_seconds_all')} corpus_empty={not samples0}")

        # 6: INDEPENDENT math over ALL spine rows == payload (cycles, per-cat,
        # pooled) - the product is never compared against the fixtures' memory.
        samples, cats, _c, _sr = independent(30)
        per_cat_payload = {g["key"]: (g["cycles"], g["median_runtime_seconds"]) for g in (rt4.get("per_category") or [])}
        exp_cats = {k: (len(v), round(med(v), 3)) for k, v in cats.items()}
        ok6 = (rt4.get("cycles") == len(samples)
               and set(per_cat_payload) == set(exp_cats)
               and all(abs(per_cat_payload[k][1] - exp_cats[k][1]) < 1e-6 and per_cat_payload[k][0] == exp_cats[k][0]
                       for k in exp_cats)
               and (rt4.get("median_runtime_seconds_all") is None
                    if not samples else
                    abs(rt4["median_runtime_seconds_all"] - round(med([x[0] for x in samples]), 3)) < 1e-6))
        check("6 medians == independent Python over ALL spine rows (pairing + close-window)",
              ok6, f"payload={per_cat_payload} independent={exp_cats} pooled={rt4.get('median_runtime_seconds_all')}")

        # 7: ONE pairing law - the stamps endpoint shows the same spine math per
        # station that the averages consume per cycle (X2 = 7200s/2 cycles =
        # samples 1800+5400; orphan/malformed/never-closed contribute nothing).
        s, b = req("GET", f"/api/milestones-runtime/{P_X_SLUG}")
        st7 = {x["id"]: x for x in ((js(b) or {}).get("stations") or [])}
        x1, x2 = st7.get("msn_e2e_cfs34s2_x1"), st7.get("msn_e2e_cfs34s2_x2")
        o1, n1, m1, w1 = (st7.get("msn_e2e_cfs34s2_o1"), st7.get("msn_e2e_cfs34s2_n1"),
                          st7.get("msn_e2e_cfs34s2_m1"), st7.get("msn_e2e_cfs34s2_w1"))
        check("7 ONE pairing law (stamps): X1 86400/1, X2 7200/2, orphan 0, malformed 0,"
              " never-closed 0 (state claimed), W1 432000/1 (stamps never window-filter)",
              s == 200
              and x1 is not None and x1.get("runtime_seconds") == 86400.0 and x1.get("closed_cycles") == 1
              and x2 is not None and x2.get("runtime_seconds") == 7200.0 and x2.get("closed_cycles") == 2
              and o1 is not None and o1.get("runtime_seconds") is None and o1.get("closed_cycles") == 0
              and m1 is not None and m1.get("runtime_seconds") is None and m1.get("closed_cycles") == 0
              and n1 is not None and n1.get("runtime_seconds") is None and n1.get("closed_cycles") == 0
              and n1.get("state") == "claimed"
              and w1 is not None and w1.get("runtime_seconds") == 432000.0 and w1.get("closed_cycles") == 1,
              f"x1={x1.get('runtime_seconds') if x1 else None} x2={x2.get('runtime_seconds') if x2 else None}"
              f" o={o1.get('runtime_seconds') if o1 else None} m={m1.get('runtime_seconds') if m1 else None}"
              f" n={n1.get('runtime_seconds') if n1 else None}/{n1.get('state') if n1 else None}"
              f" w={w1.get('runtime_seconds') if w1 else None}")

        # 8: per-cycle samples, not per-station sums (the X category carries 3
        # cycles: X1 1 + X2 2; a sum-implementation would report 2).
        check("8 per-cycle samples (not per-station sums): X category cycles == 3",
              gx is not None and gx.get("cycles") == 3, f"{gx.get('cycles') if gx else None}")

        # 9: window clamp 1..365 on BOTH blocks.
        s9a, b9a = req("GET", "/api/cost-averages?days=0")
        s9b, b9b = req("GET", "/api/cost-averages?days=999")
        da, db2 = js(b9a) or {}, js(b9b) or {}
        check("9 window clamp: days=0 -> 1, days=999 -> 365 (cost + runtime blocks)",
              s9a == 200 and s9b == 200
              and da.get("window_days") == 1 and (da.get("runtime") or {}).get("window_days") == 1
              and db2.get("window_days") == 365 and (db2.get("runtime") or {}).get("window_days") == 365,
              f"{da.get('window_days')}/{(da.get('runtime') or {}).get('window_days')}"
              f" {db2.get('window_days')}/{(db2.get('runtime') or {}).get('window_days')}")

        # 10: honest absence at days=1 (every fixture close is >= 2d old) ==
        # independent math; when the corpus contributes nothing: 0/null/[].
        s, b = req("GET", "/api/cost-averages?days=1")
        rt10 = (js(b) or {}).get("runtime") or {}
        samples10, _c10, _x, _y = independent(1)
        exp10 = len(samples10)
        check("10 honest absence at days=1: == independent math (fixtures all excluded;"
              " absent never invented)",
              s == 200 and rt10.get("cycles") == exp10
              and (rt10.get("median_runtime_seconds_all") is None if exp10 == 0 else True)
              and ((rt10.get("per_category") == []) if exp10 == 0 else True),
              f"cycles={rt10.get('cycles')} independent={exp10} median={rt10.get('median_runtime_seconds_all')}")

        # 11: D5 aggregates law - no project/milestone/cfq identity in payload.
        cfq_cf = None
        dbq = sqlite3.connect(f"file:{DB_COPY}?mode=ro", uri=True)
        dbq.row_factory = sqlite3.Row
        cfq_cf = dbq.execute("SELECT cfq_id FROM projects WHERE slug = ?", (CF_SLUG,)).fetchone()["cfq_id"]
        dbq.close()
        banned = [P_X_SLUG, P_Y_SLUG, "prj_e2e_cfs34s2", "msn_e2e_cfs34s2", "CFQ-2026-999", CF_SLUG, cfq_cf]
        s, b = req("GET", "/api/cost-averages")
        hit = [t for t in banned if t and t in (b or "")]
        check("11 D5 aggregates law: no project/milestone/cfq identity anywhere in the payload",
              s == 200 and not hit, f"hits={hit}")

        # 12: LIVE REST cycle - the CF-S13 verbs feed the same averages:
        # cycles +1 exactly, the station stamps (runtime > 0, 1 cycle), and the
        # final independent recomputation (now incl. the live row) == payload.
        s1, b1 = req("GET", "/api/cost-averages")
        before = ((js(b1) or {}).get("runtime") or {}).get("cycles")
        s_p, b_p = req("POST", "/api/agent/propose", bearer=RAW_TOK, payload={
            "slug": CF_SLUG, "title": "e2e s34-2: live runtime-average cycle",
            "intent": "prove a live claim->close cycle joins the runtime averages",
            "done_criteria": "propose->claim->close land in the spine; cycles +1"})
        d_p = js(b_p) or {}
        live_msn = str(d_p.get("milestone_id", ""))
        s_c, _ = req("POST", "/api/agent/claim", bearer=RAW_TOK,
                     payload={"slug": CF_SLUG, "milestone_id": live_msn})
        time.sleep(2)
        s_x, _ = req("POST", "/api/agent/close", bearer=RAW_TOK, payload={
            "slug": CF_SLUG, "milestone_id": live_msn, "proof_url": PROOF_URL,
            "outcome": "delivered", "work_notes": "e2e s34-2: live close"})
        s, b = req("GET", "/api/cost-averages")
        rt12 = (js(b) or {}).get("runtime") or {}
        samples12, _c12, _d12, sr12 = independent(30)
        live_rt = sr12.get(live_msn, (None, 0))
        check("12 live REST cycle: cycles +1 exactly, live station runtime > 0/1 cycle,"
              " final independent recomputation == payload",
              s_p == 200 and s_c == 200 and s_x == 200 and bool(live_msn)
              and rt12.get("cycles") == before + 1
              and live_rt[0] is not None and live_rt[0] > 0 and live_rt[1] == 1
              and rt12.get("cycles") == len(samples12),
              f"before={before} after={rt12.get('cycles')} independent={len(samples12)}"
              f" live_rt={live_rt}")

        # 13: regressions - the runtime + spend surfaces + pubproj health.
        s13a, _ = req("GET", f"/api/milestones-runtime/{CF_SLUG}")
        s13b, b13b = req("GET", f"/api/milestones-spend/{CF_SLUG}")
        d13b = js(b13b) or {}
        s13c, _ = req("GET", f"/api/pubproj/{CF_SLUG}")
        check("13 regressions: milestones-runtime 200 + spend 200 (+implied) + pubproj 200",
              s13a == 200 and s13b == 200 and isinstance(d13b.get("spend"), list)
              and "implied" in d13b and s13c == 200,
              f"{s13a}/{s13b}/{s13c}")

        # 14: the tracked DB is untouched (size + mtime; never opened).
        real_stat_after = os.stat(DB_REAL)
        check("14 tracked DB untouched (size + mtime identical)",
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
        check("15 cleanup verified (copy + sidecars + server log deleted)", not leftovers,
              "" if not leftovers else str(leftovers))

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    total = len(RESULTS)
    fails = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{passed}/{total} checks passed - " + ("ALL PASS" if not fails else f"FAILURES: {fails}"))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
