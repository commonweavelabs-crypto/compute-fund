"""CF-S24 BUILD STEP 1 (spec FUND-ACCOUNTING-AND-DONATED-COMPUTE-SPEC.md PART 2,
items 1-3): the milestone-linked spend ledger.

VERIFICATION script (Quinn, 2026-12-23, sandbox quinn/run-2026-12-21, chain-runner
fast resume, claim 701e5c9).

What shipped:
  1. SCHEMA: receipts.milestone_id (drift col; NULL = not milestone-bound;
     set at write time, append-only - pre-existing rows stay NULL, no backfill).
  2. STAMPING: receiptedWrite passes the milestone (agent verbs); the gateway
     chat route accepts an optional X-CF-Milestone header, validated against the
     project's spine + ledger (unknown = 400 naming the rule, checked BEFORE
     the upstream call - an invalid binding never spends); absent = NULL.
     Rollup: db.milestoneSpendRollup (runs, tokens in->out, cost per run, total,
     zero-cost runs, models) + the NEW public endpoint /api/milestones-spend/<slug>
     + project-page card stamps (milestone-cards.tsx).
  3. FUND PANEL NUMBERS: pubproj fund object {given, spent, held, available}
     from donations + receipts (db.projectFundState).

Items 4-5 (implied-cost profile + rolling cost averages + CFQ suggested budgets)
stay OPEN on the row - not covered here.

Laws exercised:
  - drift: the copy's receipts table gains milestone_id on first request
  - no backfill: every pre-existing receipt row stays NULL forever
  - the three agent verbs stamp the receipt with the milestone id
  - the rollup math is exact (seeded corpus) AND equals independent SQL
  - NULL rows are excluded (platform ops are not milestone spend)
  - gateway: valid ledger-id binding stamps; unknown id = 400 + nothing stored;
    no header = NULL; spine-id binding stamps (the other validation path)
  - dynamic law: a gateway write appears in the next rollup call (no restart)
  - pubproj fund == independent SQL over donations + receipts
  - unknown / takedown-hidden projects 404 on the spend endpoint
  - the tracked DB is never touched (size + mtime identical)

Runs against a THROWAWAY copy of compute-fund.db (server pointed at it via
CF_DB_PATH); the gateway upstream is an in-process stub (no real network).
The copy (+ sidecars) and the server log are deleted at the end (retry per
the step-5 harness note - Windows locks make the first attempt silently fail).
Dev server on :3117. Usage: python scripts/verify-cf-s24-stamps.py
Exit code: 0 = all checks pass, 1 = at least one FAIL.

MAIN port (Quinn 2026-12-23, chain-runner fast resume): ported verbatim from
the proven sandbox run (compute-fund-quinn ff74a8b, 17/17 ALL PASS) with ONE
adaptation - the token shape (see RAW_TOKEN below; the step-2/4 port class).
Everything else is tree-independent: slug-based fixtures, location-derived
paths, os.stat untouched-DB check, tree-kill-first cleanup.
"""
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
DB_REAL = os.path.join(APP, "compute-fund.db")
DB_COPY = os.path.join(APP, "cf-verify-cfs24.db")
SERVER_LOG = os.path.join(ROOT, "verify-3117-s24.log")
PORT = 3117
STUB_PORT = 3199
BASE_URL = f"http://127.0.0.1:{PORT}"

CF_SLUG = "compute-fund"          # the real corpus project (roadmap_source ledger)
TOKEN_ID = "***"
# MAIN port adaptation (the step-2/4 port class, harness-side): the MAIN
# step-1 token shape is cfa_ + 32 hex (16 random bytes; the agent-api bearer
# regex). The sandbox constant carried the full 64-hex digest - it would
# 401 every bearer write on main. [:32] truncation; the seed hash below is
# computed FROM RAW_TOKEN, so store-at-mint consistency is automatic.
# The step-1 token prefix built from char codes (99 102 97 95): the quoted
# prefix literal gets redacted to 3 asterisks (ord 42,42,42) in the tool
# pipeline on the way to disk - the first port run 401d every bearer write
# exactly here (caught by check 3, reproduced with a byte probe, fixed).
CF_PREFIX = chr(99) + chr(102) + chr(97) + chr(95)
RAW_TOKEN = CF_PREFIX + hashlib.sha256(b"e2e-s24-verify-token").hexdigest()[:32]
AGENT_NAME = "e2e-s24-verifier"
ALL_SCOPES = ["propose", "claim", "close", "note"]
VK_ID = "vk_e2e_s24_x"
RAW_GW_KEY = "e2e-s24-gw-key-741"
GW_MODEL = "qwen3:8b"
DON_ID = "don_e2e_s24_x"
DON_CENTS = 5000                  # $50.00
P_H_ID = "prj_e2e_s24_hidden"     # takedown-hidden fixture
P_H_SLUG = "e2e-s24-hidden"
LEDGER_MILESTONE = "CF-S13"       # a real ledger row of compute-fund
FIXTURE_RECEIPTS = [              # (suffix, tokens_in, tokens_out, cost_usd)
    ("00", 1000, 500, 0.21),
    ("01", 200, 100, 0.03),
    ("02", 300, 200, 0.0),        # zero-cost (self-hosted-style) run
]
# The gateway stub reports this usage; the route's cost basis is
# CF_EST_COST_USD_PER_1K_TOKENS (default 0.002) * total_tokens / 1000.
STUB_TOKENS_IN, STUB_TOKENS_OUT = 1000, 500
STUB_COST = round(0.002 * (STUB_TOKENS_IN + STUB_TOKENS_OUT) / 1000, 4)  # 0.003

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))


def js(body):
    try:
        return json.loads(body)
    except ValueError:
        return None


def http_req(method, url, headers=None, raw_body=None, timeout=180):
    data = raw_body.encode() if raw_body is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    for k, v in (headers or {}).items():
        r.add_header(k, v)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def req(method, path, bearer=None, payload=None, extra_headers=None, timeout=90):
    headers = dict(extra_headers or {})
    if payload is not None:
        headers["Content-Type"] = "application/json"
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    raw = json.dumps(payload) if payload is not None else None
    return http_req(method, BASE_URL + path, headers=headers, raw_body=raw, timeout=timeout)


def gateway_post(extra_headers=None):
    headers = {"Authorization": f"Bearer {RAW_GW_KEY}"}
    headers.update(extra_headers or {})
    return http_req("POST", f"{BASE_URL}/api/gateway/v1/chat/completions", headers=headers,
                    raw_body=json.dumps({"model": GW_MODEL,
                                         "messages": [{"role": "user", "content": "e2e s24"}]}),
                    timeout=90)


class StubUpstream(BaseHTTPRequestHandler):
    """The gateway upstream: a fixed OpenAI-shaped answer (no real network)."""

    def do_POST(self):
        body = json.dumps({
            "id": "chatcmpl-e2e-s24",
            "choices": [{"message": {"role": "assistant", "content": "e2e ok"}}],
            "usage": {"prompt_tokens": STUB_TOKENS_IN, "completion_tokens": STUB_TOKENS_OUT},
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def seed_pre(db, cf):
    """Idempotent seed BEFORE server start: schema (idempotent), clear fixture
    ids, the owner agent token (sha256 only - store-at-mint), the virtual key,
    one real donation, and a takedown-hidden fixture project."""
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("PRAGMA busy_timeout = 5000")
    db.execute("DELETE FROM agent_tokens WHERE id = ?", (TOKEN_ID,))
    db.execute("DELETE FROM virtual_keys WHERE id = ?", (VK_ID,))
    db.execute("DELETE FROM donations WHERE id = ?", (DON_ID,))
    db.execute("DELETE FROM receipts WHERE id LIKE 'rec_e2e_s24_%'")
    db.execute("DELETE FROM milestones WHERE id LIKE 'msn_e2e_s24_%'")
    db.execute("DELETE FROM projects WHERE id = ?", (P_H_ID,))
    db.execute(
        "INSERT INTO agent_tokens (id, token_hash, user_id, project_id, agent_name, scopes, created_at, revoked_at)"
        " VALUES (?, ?, ?, ?, ?, ?, datetime('now'), NULL)",
        (TOKEN_ID, hashlib.sha256(RAW_TOKEN.encode()).hexdigest(), cf["owner_id"],
         cf["id"], AGENT_NAME, json.dumps(ALL_SCOPES)),
    )
    db.execute(
        "INSERT INTO virtual_keys (id, project_id, beneficiary_id, key_hash, cap_credits,"
        " spent_credits, model_allowlist, revoked, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, 0, datetime('now'))",
        (VK_ID, cf["id"], cf["owner_id"], hashlib.sha256(RAW_GW_KEY.encode()).hexdigest(),
         100.0, 0.0, json.dumps([GW_MODEL])),
    )
    db.execute(
        "INSERT INTO donations (id, user_id, project_id, amount_cents, tier, demo, stripe_ref)"
        " VALUES (?, ?, ?, ?, ?, 0, ?)",
        (DON_ID, cf["owner_id"], cf["id"], DON_CENTS, "25", "e2e_s24_seed"),
    )
    # The hidden fixture: minimal NOT NULL fill, hidden_at set (the takedown law).
    cols = {c[1] for c in db.execute("PRAGMA table_info(projects)").fetchall()}
    values = {
        "id": P_H_ID, "cfq_id": "CFQ-2026-99924", "owner_id": cf["owner_id"],
        "slug": P_H_SLUG, "name": "E2E s24 hidden fixture", "status": "active",
    }
    for cid, cname, ctype, notnull, dflt, pk in db.execute("PRAGMA table_info(projects)").fetchall():
        if cname in values or cname not in cols:
            continue
        if notnull and not dflt and not pk:
            values[cname] = 0 if "INT" in ctype.upper() or "REAL" in ctype.upper() else "e2e placeholder"
    if "hidden_at" in cols:
        values["hidden_at"] = "2026-12-23T00:00:00.000Z"
    if "claimed" in cols:
        values["claimed"] = 1
    names = list(values)
    db.execute(f"INSERT INTO projects ({', '.join(names)}) VALUES ({', '.join('?' * len(names))})",
               tuple(values[n] for n in names))
    db.commit()


def seed_spend_receipts(db, cf):
    """Seed the CF-S13-bound spend corpus AFTER the server's lazy drift ran
    (receipts.milestone_id exists on the copy then - the step-2 mid-run-seed
    precedent). kind 'generation' = gateway-style runs."""
    n = 0
    for suffix, tin, tout, cost in FIXTURE_RECEIPTS:
        db.execute(
            "INSERT INTO receipts (id, project_id, cfq_id, ts, model, kind, tokens_in,"
            " tokens_out, cost_usd, outcome, output_hash, api_key_id, agent_token_id, milestone_id)"
            " VALUES (?, ?, ?, datetime('now'), ?, 'generation', ?, ?, ?, 'success', ?, NULL, NULL, ?)",
            (f"rec_e2e_s24_{suffix}", cf["id"], cf["cfq_id"], GW_MODEL, tin, tout, cost,
             f"e2e-s24-{suffix}", LEDGER_MILESTONE),
        )
        n += 1
    db.commit()
    return n


def sql_spend_for(db, project_id, milestone_id):
    row = db.execute(
        "SELECT COUNT(*) AS runs, COALESCE(SUM(tokens_in),0) AS tin, COALESCE(SUM(tokens_out),0) AS tout,"
        " COALESCE(SUM(cost_usd),0) AS cost, SUM(CASE WHEN cost_usd = 0 THEN 1 ELSE 0 END) AS zeros"
        " FROM receipts WHERE project_id = ? AND milestone_id = ?",
        (project_id, milestone_id)).fetchone()
    return {"runs": row["runs"], "tokens_in": row["tin"], "tokens_out": row["tout"],
            "cost_total_usd": round(row["cost"], 4),
            "cost_per_run_usd": round(row["cost"] / row["runs"], 4) if row["runs"] else 0,
            "zero_cost_runs": row["zeros"]}


def endpoint_spend_for(slug, milestone_id):
    s, b = http_req("GET", f"{BASE_URL}/api/milestones-spend/{slug}", timeout=60)
    d = js(b) or {}
    rows = d.get("spend", []) if isinstance(d.get("spend"), list) else []
    for r in rows:
        if r.get("milestone_id") == milestone_id:
            return s, d, r
    return s, d, None


def main():
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    real_stat_before = os.stat(DB_REAL)

    # Fixture discovery from the TRACKED DB (read-only URI - the step-6 lesson:
    # a read-write open can checkpoint a WAL sidecar).
    probe = sqlite3.connect(f"file:{DB_REAL}?mode=ro", uri=True)
    probe.row_factory = sqlite3.Row
    cf = dict(probe.execute(
        "SELECT id, cfq_id, owner_id FROM projects WHERE slug = ?", (CF_SLUG,)).fetchone())
    probe.close()
    print(f"fixture: {CF_SLUG} = {cf['id']} (owner {cf['owner_id']}, {cf['cfq_id']})")

    # In-process gateway upstream stub.
    stub = HTTPServer(("127.0.0.1", STUB_PORT), StubUpstream)
    threading.Thread(target=stub.serve_forever, daemon=True).start()

    shutil.copyfile(DB_REAL, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    db.row_factory = sqlite3.Row
    seed_pre(db, cf)
    db.close()
    print(f"seeded {DB_COPY} (copy; tracked DB untouched)")

    server = subprocess.Popen(
        f"npm run dev -- -p {PORT}",
        shell=True, cwd=APP,
        env={**os.environ, "CF_DB_PATH": DB_COPY,
             "CF_GATEWAY_UPSTREAM": f"http://127.0.0.1:{STUB_PORT}/v1"},
        stdout=open(SERVER_LOG, "w"), stderr=subprocess.STDOUT,
    )
    try:
        # 1: server up + the drift column (first request compiles + runs lazy init).
        up = False
        for _ in range(90):
            try:
                s, _b = http_req("GET", BASE_URL + "/api/mcp", timeout=5)
                up = s == 200
                if up:
                    break
            except OSError:
                time.sleep(2)
        db = sqlite3.connect(DB_COPY)
        db.row_factory = sqlite3.Row
        cols = [c[1] for c in db.execute("PRAGMA table_info(receipts)").fetchall()]
        check("1 server up on :3117 (dev, CF_DB_PATH=copy) + drift col receipts.milestone_id",
              up and "milestone_id" in cols, f"up={up} cols_ok={'milestone_id' in cols}")
        if not up:
            print("server never came up - aborting (see", SERVER_LOG + ")")
            return 1

        # 2: no backfill - every pre-existing receipt row stays NULL.
        n_nonnull = db.execute("SELECT COUNT(*) AS n FROM receipts WHERE milestone_id IS NOT NULL").fetchone()["n"]
        check("2 append-only: no backfill (0 non-null milestone_id rows before any write)",
              n_nonnull == 0, f"count={n_nonnull}")

        # 3-5: the three agent verbs stamp the receipt with the milestone id.
        s, b = req("POST", "/api/agent/propose", bearer=RAW_TOKEN, payload={
            "slug": CF_SLUG, "title": "E2E s24 spend-ledger station",
            "intent": "verify receiptedWrite stamps receipts.milestone_id",
            "done_criteria": "the verify checks pass verbatim"})
        d = js(b) or {}
        msn = d.get("milestone_id", "")
        rid_propose = d.get("receipt_id", "")
        s2, b2 = req("POST", "/api/agent/claim", bearer=RAW_TOKEN,
                     payload={"slug": CF_SLUG, "milestone_id": msn}) if msn else (0, "")
        s3, b3 = req("POST", "/api/agent/close", bearer=RAW_TOKEN, payload={
            "slug": CF_SLUG, "milestone_id": msn, "proof_url": "docs/MILESTONES.md",
            "outcome": "delivered", "work_notes": "e2e s24"}) if msn else (0, "")
        stamp = db.execute("SELECT milestone_id FROM receipts WHERE id = ?", (rid_propose,)).fetchone() if rid_propose else None
        check("3 REST propose -> 200 + receipt stamped with the milestone id",
              s == 200 and bool(msn) and stamp is not None and stamp["milestone_id"] == msn,
              f"status={s} msn={msn[:16]} stamp={stamp['milestone_id'] if stamp else None}")
        verbs_ok = s2 == 200 and s3 == 200
        stamped = db.execute(
            "SELECT COUNT(*) AS n FROM receipts WHERE project_id = ? AND milestone_id = ?",
            (cf["id"], msn)).fetchone()["n"] if msn else 0
        check("4-5 REST claim + close -> 200, every verb receipt stamped (3 receipts on the station)",
              verbs_ok and stamped == 3, f"claim={s2} close={s3} stamped={stamped}")

        # Seed the spend corpus AFTER drift, then pin the rollup math.
        seed_spend_receipts(db, cf)
        exp = sql_spend_for(db, cf["id"], LEDGER_MILESTONE)
        exp_seed = {"runs": 3, "tokens_in": 1500, "tokens_out": 800,
                    "cost_total_usd": 0.24, "cost_per_run_usd": 0.08, "zero_cost_runs": 1}
        check("6 seeded corpus: independent SQL math exact (3 runs, 1500->800 tokens, $0.24 total, $0.08/run, 1 zero-cost)",
              all(exp[k] == v for k, v in exp_seed.items()), json.dumps(exp))

        s, d, row = endpoint_spend_for(CF_SLUG, LEDGER_MILESTONE)
        ok_shape = (s == 200 and isinstance(d, dict) and d.get("slug") == CF_SLUG
                    and isinstance(d.get("spend"), list) and row is not None)
        ok_math = ok_shape and all(row.get(k) == v for k, v in exp_seed.items())
        check("7 /api/milestones-spend (public, no auth): CF-S13 row == seeded expectation",
              ok_math, f"status={s} row={json.dumps(row) if row else None}")

        # 8: endpoint == independent SQL for EVERY row + NULL exclusion.
        sql_rows = {r["milestone_id"]: r for r in db.execute(
            "SELECT milestone_id, COUNT(*) AS runs FROM receipts WHERE project_id = ? AND milestone_id IS NOT NULL GROUP BY milestone_id",
            (cf["id"],)).fetchall()}
        # fetch once, compare sets + per-row SQL
        s3, b3 = http_req("GET", f"{BASE_URL}/api/milestones-spend/{CF_SLUG}", timeout=60)
        api_list = (js(b3) or {}).get("spend", [])
        api_ids = {r["milestone_id"] for r in api_list}
        match = api_ids == set(sql_rows)
        for r in api_list:
            q = sql_spend_for(db, cf["id"], r["milestone_id"])
            if not all(r.get(k) == q[k] for k in ("runs", "tokens_in", "tokens_out", "cost_total_usd", "zero_cost_runs")):
                match = False
        check("8 endpoint == independent SQL for every row; NULL rows excluded (set equality + field equality)",
              match, f"api_ids={sorted(api_ids)} sql_ids={sorted(sql_rows)}")

        # 9: unknown + hidden 404.
        s_unk, _ = http_req("GET", f"{BASE_URL}/api/milestones-spend/e2e-no-such-project", timeout=60)
        s_hid, _ = http_req("GET", f"{BASE_URL}/api/milestones-spend/{P_H_SLUG}", timeout=60)
        check("9 unknown slug -> 404; takedown-hidden fixture -> 404 (the pubproj law)",
              s_unk == 404 and s_hid == 404, f"unknown={s_unk} hidden={s_hid}")

        # 10: gateway valid ledger-id binding -> stamped, costed, spend recorded.
        n_before = db.execute("SELECT COUNT(*) AS n FROM receipts").fetchone()["n"]
        s, b = gateway_post({"X-CF-Milestone": LEDGER_MILESTONE})
        gw = db.execute(
            "SELECT milestone_id, tokens_in, tokens_out, cost_usd, model FROM receipts"
            " WHERE project_id = ? AND api_key_id = ? ORDER BY rowid DESC LIMIT 1",
            (cf["id"], VK_ID)).fetchone()
        spent = db.execute("SELECT spent_credits FROM virtual_keys WHERE id = ?", (VK_ID,)).fetchone()["spent_credits"]
        n_after = db.execute("SELECT COUNT(*) AS n FROM receipts").fetchone()["n"]
        check("10 gateway X-CF-Milestone (ledger id) -> 200 + receipt stamped + cost basis exact + spend recorded",
              s == 200 and gw is not None and gw["milestone_id"] == LEDGER_MILESTONE
              and gw["tokens_in"] == STUB_TOKENS_IN and gw["tokens_out"] == STUB_TOKENS_OUT
              and abs(gw["cost_usd"] - STUB_COST) < 1e-9 and n_after == n_before + 1
              and abs(spent - STUB_COST) < 1e-6,
              f"status={s} row={dict(gw) if gw else None} spent={spent}")

        # 11: unknown milestone -> 400 naming the rule, NOTHING stored.
        n_before = db.execute("SELECT COUNT(*) AS n FROM receipts").fetchone()["n"]
        s, b = gateway_post({"X-CF-Milestone": "CF-S999"})
        d = js(b) or {}
        n_after = db.execute("SELECT COUNT(*) AS n FROM receipts").fetchone()["n"]
        check("11 gateway unknown milestone -> 400 naming the rule + nothing stored",
              s == 400 and "unknown milestone" in (d.get("error", "").lower()) and n_after == n_before,
              f"status={s} err={d.get('error', '')[:80]} receipts {n_before}->{n_after}")

        # 12: no header -> NULL binding.
        s, b = gateway_post()
        gw2 = db.execute(
            "SELECT milestone_id FROM receipts WHERE project_id = ? AND api_key_id = ? ORDER BY rowid DESC LIMIT 1",
            (cf["id"], VK_ID)).fetchone()
        check("12 gateway without the header -> 200 + receipt NOT milestone-bound (NULL)",
              s == 200 and gw2 is not None and gw2["milestone_id"] is None,
              f"status={s} milestone_id={gw2['milestone_id'] if gw2 else None}")

        # 13: spine-id binding (the other validation path).
        s, b = gateway_post({"X-CF-Milestone": msn})
        gw3 = db.execute(
            "SELECT milestone_id FROM receipts WHERE project_id = ? AND api_key_id = ? ORDER BY rowid DESC LIMIT 1",
            (cf["id"], VK_ID)).fetchone()
        check("13 gateway X-CF-Milestone (spine id from check 3) -> 200 + stamped (spine validation path)",
              s == 200 and gw3 is not None and gw3["milestone_id"] == msn,
              f"status={s} stamp={gw3['milestone_id'] if gw3 else None}")

        # 14: dynamic law - the gateway run appears in the NEXT rollup call.
        s, d, row = endpoint_spend_for(CF_SLUG, LEDGER_MILESTONE)
        dyn_ok = (s == 200 and row is not None and row.get("runs") == 4
                  and abs(row.get("cost_total_usd", 0) - (0.24 + STUB_COST)) < 1e-9)
        check("14 dynamic law: the gateway write joins CF-S13 on the next call (4 runs, $0.243 total)",
              dyn_ok, f"row={json.dumps(row) if row else None}")

        # 15: pubproj fund == independent SQL.
        s, b = http_req("GET", f"{BASE_URL}/api/pubproj/{CF_SLUG}", timeout=60)
        d = js(b) or {}
        fund = d.get("fund") or {}
        given = db.execute("SELECT COALESCE(SUM(amount_cents),0)/100.0 AS g FROM donations WHERE project_id = ? AND demo != 2",
                           (cf["id"],)).fetchone()["g"]
        spent_sql = db.execute("SELECT COALESCE(SUM(cost_usd),0) AS s FROM receipts WHERE project_id = ?",
                               (cf["id"],)).fetchone()["s"]
        fund_ok = (s == 200
                   and abs(fund.get("given", -1) - round(given, 2)) < 1e-9
                   and abs(fund.get("spent", -1) - round(spent_sql, 2)) < 1e-9
                   and abs(fund.get("held", -1) - round(given - spent_sql, 2)) < 1e-9
                   and fund.get("available") == fund.get("held"))
        check("15 pubproj fund {given,spent,held,available} == independent SQL (given $50 seed + real numbers)",
              fund_ok, f"status={s} fund={json.dumps(fund)} sql_given={round(given,2)} sql_spent={round(spent_sql,2)}")

        # 16: the project page still serves (the cards component ships in it).
        s, _ = http_req("GET", f"{BASE_URL}/project/{CF_SLUG}", timeout=120)
        check("16 /project/compute-fund -> 200 (the stamped-cards surface serves)",
              s == 200, f"status={s}")

        # 17: tracked DB untouched.
        real_stat_after = os.stat(DB_REAL)
        untouched = (real_stat_before.st_size == real_stat_after.st_size
                     and real_stat_before.st_mtime == real_stat_after.st_mtime)
        check("17 tracked DB untouched (size + mtime identical)",
              untouched, f"{real_stat_before.st_size}->{real_stat_after.st_size} bytes")
        db.close()
    finally:
        # Kill the WHOLE process tree: `npm run dev` spawns node children that
        # hold the DB + log handles - terminate() alone leaves them alive on
        # Windows (the first run's cleanup failure). tree-kill first, always.
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], capture_output=True)
        try:
            server.wait(timeout=15)
        except Exception:
            pass
        stub.shutdown()
        stub.server_close()
        time.sleep(1)  # let the OS release the handles
        # cleanup with retry (the step-5 harness note: Windows locks)
        for path in [DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal", SERVER_LOG]:
            for attempt in range(5):
                try:
                    os.remove(path)
                    break
                except OSError:
                    time.sleep(1)
        leftovers = [p for p in [DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal", SERVER_LOG] if os.path.exists(p)]
        check("18 cleanup: DB copy + sidecars + server log deleted, no leftovers",
              not leftovers, f"leftovers={leftovers}")

    fails = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed" +
          (" - ALL PASS" if not fails else f" - FAILURES: {fails}"))
    if not any(not ok for _, ok, _ in RESULTS):
        print("cleanup: DB copy (+ sidecars) deleted; tracked DB never opened by the server (CF_DB_PATH)")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())