"""CF-S24 BUILD STEP 2 (spec FUND-ACCOUNTING-AND-DONATED-COMPUTE-SPEC.md PART 2,
items 4-5): implied-cost profile + rolling anonymized cost averages + CFQ hints.

VERIFICATION script (Quinn, 2026-12-23, sandbox quinn/run-2026-12-21, chain-runner
fast resume, claim 2932e41).

What shipped:
  ITEM 4: lib/node-cost.ts - the per-node cost profile (app/node-cost-profile.json,
    gitignored, env-path override CF_NODE_COST_PROFILE_FILE; absent/invalid = no
    profile, honest) -> IMPLIED $/Mtok for zero-cost self-hosted runs, stamped
    'self-hosted @ implied $0.00xx / Mtok' on the cards; the spend endpoint gains
    an additive 'implied' block (step-1 shape untouched); implied is NEVER cash
    and never enters the fund 'spent' number.
  ITEM 5: db.costAverages - rolling anonymized medians of milestone cost/token
    (per model + per category; cash-metered runs only) served CC0 at the NEW
    public /api/cost-averages (D5 aggregates law: no project identity in the
    payload) + SUGGESTED BUDGETS in the CFQ (/start/project) as labeled
    estimates, never mandated.

Laws exercised:
  - no profile => implied.available false (honest absence; cards keep step-1 wording)
  - valid profile => implied rate == independent math; per-milestone implied ==
    independent math (500K-token run; zero-token run = 0)
  - INVALID profile (tokens/sec 0) => no profile (validation law: never guess)
  - profile deleted mid-run => absence returns (read-time, dynamic)
  - env-path override (CF_NODE_COST_PROFILE_FILE) proven on server A
  - DEFAULT path (app/node-cost-profile.json) proven on server B
  - cost averages: window excludes old rows; cost=0 rows excluded (self-hosted
    ride a different basis); 0-token rows excluded; NULL-milestone rows excluded;
    medians == independent Python medians over the full qualifying corpus;
    pooled median == independent; days clamped 1..365
  - D5 aggregates law: no project slug / id / cfq id anywhere in the payload
  - full self-hosted chain on server B (CF_EST_COST_USD_PER_1K_TOKENS=0):
    gateway run -> zero-cost receipt with real tokens -> implied joins the next
    spend call (dynamic law)
  - unknown project 404; /start/project 200; tracked DB untouched

Runs against a THROWAWAY copy of compute-fund.db (server pointed at it via
CF_DB_PATH); the gateway upstream is an in-process stub (no real network).
Two dev servers: A (:3121, env-override profile) then B (:3121 again after A
dies, zero-cost basis + default profile path). The copy (+ sidecars), both
server logs, the scratch profile and app/node-cost-profile.json are deleted at
the end (tree-kill FIRST in finally, per the step-5/step-1 harness notes).
Usage: python scripts/verify-cf-s24-step2.py
Exit code: 0 = all checks pass, 1 = at least one FAIL.

MAIN port (Quinn 2026-12-23, chain-runner fast resume): ported verbatim from the
proven sandbox run (compute-fund-quinn 1e0732c, 22/22 ALL PASS exit 0). ZERO
adaptations were needed - this harness is TOKEN-FREE (seeded receipts + gateway
stub only), so the step-2/4 token-shape adaptation class does not apply here.
The SCRATCH constant is this tree's qwen profile scratch dir (the same path the
sandbox harness carried). Pre-port probe (tracked DB, mode=ro; verbatim values
in the ledger row): receipts 19 / milestone_id non-null 0 / CF-S13-bound 0 -
the check-20 baseline (rate * 0.0015 = 0.000469 after 6dp) is clean.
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
DB_COPY = os.path.join(APP, "cf-verify-cfs24s2.db")
SERVER_LOG = os.path.join(ROOT, "verify-3121-s24s2.log")
SERVER_LOG_B = os.path.join(ROOT, "verify-3121-s24s2b.log")
PORT = 3121
STUB_PORT = 3201
BASE_URL = f"http://127.0.0.1:{PORT}"
SCRATCH = r"C:/Users/Guilherme/AppData/Local/hermes/profiles/qwen/cache/scratch"
SCRATCH_PROFILE = os.path.join(SCRATCH, "profile-s24s2.json")
DEFAULT_PROFILE = os.path.join(APP, "node-cost-profile.json")

CF_SLUG = "compute-fund"            # the real corpus project
P_B_ID = "prj_e2e_s24s2_b"          # fixture project (category split)
P_B_SLUG = "e2e-s24s2-b"
P_B_CAT = "e2e-cat-b"
VK_ID = "***"
RAW_GW_KEY = "e2e-s24s2-gw-key-88"
GW_MODEL = "qwen3:8b"
# The profile under test: 300 W x $0.15/kWh x 40 tok/s.
P_WATTS, P_KWH, P_TPS = 300.0, 0.15, 40.0
# Independent implied math: seconds/Mtok = 1e6/40 = 25000; kWh = 0.3 * 25000/3600;
# $/Mtok = kWh * 0.15 = 0.3125.
IMPL_PER_MTOK = (P_WATTS / 1000.0) * (1_000_000 / P_TPS / 3600.0) * P_KWH  # 0.3125

# Seeded receipts: (id_suffix, project, milestone_id, model, tin, tout, cost, ts_expr)
SEED_RECEIPTS = [
    ("01", "cf", "CF-S24", GW_MODEL, 1000, 500, 0.21, "now"),        # metered
    ("02", "cf", "CF-S24", "llama3:8b", 200, 100, 0.03, "now"),      # metered
    ("03", "cf", "CF-S24", GW_MODEL, 300000, 200000, 0.0, "now"),    # self-hosted 500K tok
    ("04", "cf", "CF-S13", "agent-protocol", 0, 0, 0.0, "now"),      # zero-token run
    ("05", "cf", "CF-S24", "old-model", 1000, 0, 0.99, "-60 days"),  # OUT of window
    ("06", "cf", "CF-S24", GW_MODEL, 0, 0, 0.5, "now"),              # 0 tokens -> excluded
    ("07", "cf", None, GW_MODEL, 1000, 0, 0.3, "now"),               # NULL milestone -> excluded
    ("08", "pb", "E2E-S24S2-B", GW_MODEL, 1000, 1000, 0.40, "now"),  # metered, category B
]
# The gateway stub reports this usage (server B: cost basis 0 => zero-cost run).
STUB_TOKENS_IN, STUB_TOKENS_OUT = 1000, 500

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
                                         "messages": [{"role": "user", "content": "e2e s24 step 2"}]}),
                    timeout=90)


def spend_get(slug):
    s, b = http_req("GET", f"{BASE_URL}/api/milestones-spend/{slug}", timeout=60)
    return s, js(b) or {}


class StubUpstream(BaseHTTPRequestHandler):
    """The gateway upstream: a fixed OpenAI-shaped answer (no real network)."""

    def do_POST(self):
        body = json.dumps({
            "id": "chatcmpl-e2e-s24s2",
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


def write_profile(path, valid=True):
    prof = {"watts_under_load": P_WATTS, "kwh_price_usd": P_KWH,
            "tokens_per_sec": P_TPS if valid else 0}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(prof, f)


def remove_profile(path):
    for _ in range(5):
        try:
            os.remove(path)
            return True
        except OSError:
            time.sleep(1)
    return False


def start_server(log_path, env_extra):
    env = {**os.environ, "CF_DB_PATH": DB_COPY,
           "CF_GATEWAY_UPSTREAM": f"http://127.0.0.1:{STUB_PORT}/v1"}
    env.update(env_extra)
    return subprocess.Popen(
        f"npm run dev -- -p {PORT}", shell=True, cwd=APP, env=env,
        stdout=open(log_path, "w"), stderr=subprocess.STDOUT,
    )


def wait_up(proc, seconds=180):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if proc.poll() is not None:
            return False
        try:
            s, _b = http_req("GET", BASE_URL + "/api/mcp", timeout=5)
            if s == 200:
                return True
        except OSError:
            time.sleep(2)
    return False


def kill_tree(proc):
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    try:
        proc.wait(timeout=15)
    except Exception:
        pass


def median(xs):
    if not xs:
        return None
    s = sorted(xs)
    m = len(s) // 2
    return s[m] if len(s) % 2 else (s[m - 1] + s[m]) / 2


def seed_pre(db, cf):
    """Idempotent seed BEFORE server start: schema, fixture project B, virtual key."""
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("PRAGMA busy_timeout = 5000")
    db.execute("DELETE FROM virtual_keys WHERE id = ?", (VK_ID,))
    db.execute("DELETE FROM receipts WHERE id LIKE 'rec_e2e_s24s2_%'")
    db.execute("DELETE FROM projects WHERE id = ?", (P_B_ID,))
    db.execute(
        "INSERT INTO virtual_keys (id, project_id, beneficiary_id, key_hash, cap_credits,"
        " spent_credits, model_allowlist, revoked, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, 0, datetime('now'))",
        (VK_ID, cf["id"], cf["owner_id"], hashlib.sha256(RAW_GW_KEY.encode()).hexdigest(),
         100.0, 0.0, json.dumps([GW_MODEL])),
    )
    # Fixture project B: minimal NOT NULL fill + the category the medians split on.
    cols = {c[1] for c in db.execute("PRAGMA table_info(projects)").fetchall()}
    values = {
        "id": P_B_ID, "cfq_id": "CFQ-2026-99925", "owner_id": cf["owner_id"],
        "slug": P_B_SLUG, "name": "E2E s24 step2 fixture", "status": "active",
        "category": P_B_CAT,
    }
    for cid, cname, ctype, notnull, dflt, pk in db.execute("PRAGMA table_info(projects)").fetchall():
        if cname in values or cname not in cols:
            continue
        if notnull and not dflt and not pk:
            values[cname] = 0 if "INT" in ctype.upper() or "REAL" in ctype.upper() else "e2e placeholder"
    names = list(values)
    db.execute(f"INSERT INTO projects ({', '.join(names)}) VALUES ({', '.join('?' * len(names))})",
               tuple(values[n] for n in names))
    db.commit()


def seed_receipts(db, cf):
    """Seed the spend corpus AFTER the server's lazy drift ran (the step-1
    mid-run-seed precedent): receipts.milestone_id exists on the copy then."""
    n = 0
    for suffix, proj, msn, model, tin, tout, cost, ts in SEED_RECEIPTS:
        pid = cf["id"] if proj == "cf" else P_B_ID
        cfq = cf["cfq_id"] if proj == "cf" else "CFQ-2026-99925"
        ts_sql = "datetime('now')" if ts == "now" else "datetime('now','-60 days')"
        db.execute(
            f"INSERT INTO receipts (id, project_id, cfq_id, ts, model, kind, tokens_in,"
            f" tokens_out, cost_usd, outcome, output_hash, api_key_id, agent_token_id, milestone_id)"
            f" VALUES (?, ?, ?, {ts_sql}, ?, 'generation', ?, ?, ?, 'success', ?, NULL, NULL, ?)",
            (f"rec_e2e_s24s2_{suffix}", pid, cfq, model, tin, tout, cost,
             f"e2e-s24s2-{suffix}", msn),
        )
        n += 1
    db.commit()
    return n


def qualifying_rows(db, cf_category):
    """The corpus the endpoint must aggregate: milestone-bound, cash-metered,
    real tokens, inside the 30-day window. Independent Python medians come from
    the SAME rows (the harness recomputes, it never trusts the endpoint)."""
    rows = db.execute(
        "SELECT r.model, COALESCE(p.category, 'unclassified') AS category, r.cost_usd,"
        " (r.tokens_in + r.tokens_out) AS tokens"
        " FROM receipts r LEFT JOIN projects p ON p.id = r.project_id"
        " WHERE r.milestone_id IS NOT NULL AND r.cost_usd > 0"
        " AND (r.tokens_in + r.tokens_out) > 0 AND r.ts >= datetime('now','-30 days')"
    ).fetchall()
    return [{"model": r["model"], "category": r["category"], "cost_usd": r["cost_usd"],
             "tokens": r["tokens"], "per_mtok": r["cost_usd"] / (r["tokens"] / 1_000_000)}
            for r in rows]


def main():
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    real_stat_before = os.stat(DB_REAL)

    # Fixture discovery from the TRACKED DB (read-only URI - the step-6 lesson).
    probe = sqlite3.connect(f"file:{DB_REAL}?mode=ro", uri=True)
    probe.row_factory = sqlite3.Row
    cf = dict(probe.execute("SELECT id, cfq_id, owner_id, category FROM projects WHERE slug = ?",
                            (CF_SLUG,)).fetchone())
    probe.close()
    cf_category = cf.get("category") or "unclassified"
    print(f"fixture: {CF_SLUG} = {cf['id']} (category {cf_category!r}); fixture B = {P_B_SLUG}")

    stub = HTTPServer(("127.0.0.1", STUB_PORT), StubUpstream)
    threading.Thread(target=stub.serve_forever, daemon=True).start()

    shutil.copyfile(DB_REAL, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    db.row_factory = sqlite3.Row
    seed_pre(db, cf)
    db.close()
    print(f"seeded {DB_COPY} (copy; tracked DB untouched)")

    server = start_server(SERVER_LOG, {"CF_NODE_COST_PROFILE_FILE": SCRATCH_PROFILE})
    try:
        # 1: server up + the drift column.
        up = wait_up(server)
        db = sqlite3.connect(DB_COPY)
        db.row_factory = sqlite3.Row
        cols = [c[1] for c in db.execute("PRAGMA table_info(receipts)").fetchall()]
        check("1 server A up on :3121 (dev, CF_DB_PATH=copy) + drift col receipts.milestone_id",
              up and "milestone_id" in cols, f"up={up} cols_ok={'milestone_id' in cols}")
        if not up:
            print("server never came up - aborting (see", SERVER_LOG + ")")
            return 1

        # Baseline (post-drift, informational): non-null milestone_id rows in
        # the corpus BEFORE seeding - must be 0 on the current tracked state;
        # if it ever grows, expected values are recomputed from the DB, never
        # hardcoded (see qualifying_rows).
        baseline = db.execute(
            "SELECT COUNT(*) AS n FROM receipts WHERE milestone_id IS NOT NULL"
        ).fetchone()["n"]
        print(f"baseline non-null milestone_id receipts in corpus: {baseline}")

        # 2: no profile => implied.available false, step-1 spend shape intact.
        s, d = spend_get(CF_SLUG)
        imp = d.get("implied") or {}
        spend_keys_ok = isinstance(d.get("spend"), list)
        check("2 no profile => implied.available false + step-1 spend shape intact",
              s == 200 and imp.get("available") is False and spend_keys_ok,
              f"status={s} available={imp.get('available')}")

        # 3: unknown project 404 (the pubproj law, still additive-safe).
        s, _ = http_req("GET", f"{BASE_URL}/api/milestones-spend/e2e-s24s2-nope", timeout=60)
        check("3 unknown project -> 404", s == 404, f"status={s}")

        # 4 (setup): seed the corpus AFTER drift; field-level read-back of one
        # row (the standing rule: multi-column inserts get read back).
        n_seeded = seed_receipts(db, cf)
        rb = db.execute("SELECT id, project_id, cfq_id, model, tokens_in, tokens_out, cost_usd,"
                        " milestone_id FROM receipts WHERE id = ?",
                        ("rec_e2e_s24s2_03",)).fetchone()
        rb_ok = (rb is not None and rb["id"] == "rec_e2e_s24s2_03" and rb["project_id"] == cf["id"]
                 and rb["cfq_id"] == cf["cfq_id"] and rb["model"] == GW_MODEL
                 and rb["tokens_in"] == 300000 and rb["tokens_out"] == 200000
                 and rb["cost_usd"] == 0.0 and rb["milestone_id"] == "CF-S24")
        check("4 seed: 8 fixture receipts in + field-level read-back (no column transposition)",
              n_seeded == 8 and rb_ok, f"seeded={n_seeded} readback={dict(rb) if rb else None}")

        # 5: valid profile (env-override path) => implied rate == independent math.
        write_profile(SCRATCH_PROFILE, valid=True)
        s, d = spend_get(CF_SLUG)
        imp = d.get("implied") or {}
        rate_ok = imp.get("available") is True and abs((imp.get("usd_per_mtok") or 0) - IMPL_PER_MTOK) < 1e-9
        check("5 env-override profile => implied.available + usd_per_mtok == independent math",
              s == 200 and rate_ok,
              f"status={s} rate={imp.get('usd_per_mtok')} expected={IMPL_PER_MTOK}")

        # 6: per-milestone implied == independent math (500K run; zero-token run).
        pm = imp.get("per_milestone") or {}
        exp_03 = IMPL_PER_MTOK * (500000 / 1_000_000)   # 0.15625
        ok6 = (abs(pm.get("CF-S24", -1) - exp_03) < 1e-6 and pm.get("CF-S13") == 0.0)
        check("6 implied per milestone: 500K-token run == rate*0.5; zero-token run == 0",
              ok6, f"CF-S24={pm.get('CF-S24')} expected={exp_03} CF-S13={pm.get('CF-S13')}")

        # 7: INVALID profile (tokens/sec 0) => no profile (never guess a rate).
        write_profile(SCRATCH_PROFILE, valid=False)
        s, d = spend_get(CF_SLUG)
        check("7 invalid profile (tokens/sec 0) => implied.available false (validation law)",
              s == 200 and (d.get("implied") or {}).get("available") is False,
              f"status={s} available={(d.get('implied') or {}).get('available')}")

        # 8: profile deleted mid-run => absence returns (read-time, dynamic).
        remove_profile(SCRATCH_PROFILE)
        s, d = spend_get(CF_SLUG)
        check("8 profile deleted mid-run => available false again (read-time dynamics)",
              s == 200 and (d.get("implied") or {}).get("available") is False,
              f"status={s}")

        # 9-13: the cost-averages data product.
        write_profile(SCRATCH_PROFILE, valid=True)  # keep A's profile for the rest
        s, b = http_req("GET", f"{BASE_URL}/api/cost-averages", timeout=60)
        d = js(b) or {}
        lic_ok = str(d.get("license", "")).startswith("CC0")
        about_ok = "Aggregates only" in str(d.get("about", ""))
        check("9 /api/cost-averages 200 public no auth + CC0 license + aggregates-law about",
              s == 200 and lic_ok and about_ok, f"status={s} license={d.get('license')!r}")

        rows = qualifying_rows(db, cf_category)
        exp_runs = len(rows)
        by_model = {}
        by_cat = {}
        for r in rows:
            by_model.setdefault(r["model"], []).append(r["per_mtok"])
            by_cat.setdefault(r["category"], []).append(r["per_mtok"])
        exp_model = {k: {"runs": len(v), "median": median(v)} for k, v in by_model.items()}
        exp_cat = {k: {"runs": len(v), "median": median(v)} for k, v in by_cat.items()}
        exp_all = median([r["per_mtok"] for r in rows])

        check("10 runs == independent qualifying count (window + cost>0 + tokens>0 + milestone filters)",
              d.get("runs") == exp_runs, f"runs={d.get('runs')} expected={exp_runs}")

        got_model = {g["key"]: g for g in d.get("per_model", [])}
        ok11 = all(k in got_model and got_model[k]["runs"] == v["runs"]
                   and abs(got_model[k]["median_usd_per_mtok"] - v["median"]) < 1e-6
                   for k, v in exp_model.items()) and "old-model" not in got_model
        check("11 per-model medians == independent Python medians (old-model out of window)",
              ok11, f"got={json.dumps({k: got_model[k] for k in got_model})} expected={exp_model}")

        got_cat = {g["key"]: g for g in d.get("per_category", [])}
        ok12 = all(k in got_cat and got_cat[k]["runs"] == v["runs"]
                   and abs(got_cat[k]["median_usd_per_mtok"] - v["median"]) < 1e-6
                   for k, v in exp_cat.items())
        check("12 per-category medians == independent Python medians (unclassified honest)",
              ok12, f"got={json.dumps({k: got_cat[k] for k in got_cat})} expected={exp_cat}")

        check("13 pooled median_usd_per_mtok_all == independent median",
              exp_all is None or abs((d.get("median_usd_per_mtok_all") or -1) - exp_all) < 1e-6,
              f"got={d.get('median_usd_per_mtok_all')} expected={exp_all}")

        # 14: D5 aggregates law - no project identity anywhere in the payload.
        leaked = [t for t in ["compute-fund", P_B_SLUG, "prj_e2e", "CFQ-"] if t in b]
        check("14 D5 aggregates law: no project slug / id / cfq id in the payload",
              not leaked, f"leaked={leaked}")

        # 15: days clamping.
        s1, b1 = http_req("GET", f"{BASE_URL}/api/cost-averages?days=0", timeout=60)
        s2, b2 = http_req("GET", f"{BASE_URL}/api/cost-averages?days=99999", timeout=60)
        w1 = (js(b1) or {}).get("window_days")
        w2 = (js(b2) or {}).get("window_days")
        check("15 days clamped 1..365 (days=0 -> 1; days=99999 -> 365)",
              s1 == 200 and s2 == 200 and w1 == 1 and w2 == 365, f"w1={w1} w2={w2}")

        # 16: the CFQ surface serves (the hint is client-rendered - the API
        # contract above is the proof; DOM-level rendering is browser-lane).
        s, _ = http_req("GET", f"{BASE_URL}/start/project", timeout=120)
        check("16 /start/project -> 200 (CFQ surface serves; hint is client-rendered)",
              s == 200, f"status={s}")

        # 17: tracked DB untouched (server A never opened it).
        real_stat_mid = os.stat(DB_REAL)
        check("17a tracked DB untouched by server A (size + mtime identical)",
              real_stat_before.st_size == real_stat_mid.st_size
              and real_stat_before.st_mtime == real_stat_mid.st_mtime,
              f"{real_stat_before.st_size}->{real_stat_mid.st_size}")
        db.close()
    finally:
        kill_tree(server)
        time.sleep(1)
        # NOTE: the upstream stub stays alive for server B (its gateway calls);
        # it is shut down in the final cleanup block.

    # -- Server B: the FULL self-hosted chain on the zero-cost basis ----------
    # CF_EST_COST_USD_PER_1K_TOKENS=0 => gateway runs cost $0 with real tokens;
    # the DEFAULT profile path (app/node-cost-profile.json) is proven here.
    server_b = None
    try:
        write_profile(DEFAULT_PROFILE, valid=True)
        server_b = start_server(SERVER_LOG_B, {"CF_EST_COST_USD_PER_1K_TOKENS": "0"})
        up_b = wait_up(server_b)
        check("18 server B up (zero-cost basis, DEFAULT profile path)", up_b, f"up={up_b}")
        if not up_b:
            print("server B never came up - aborting (see", SERVER_LOG_B + ")")
            return 1
        s, b = gateway_post({"X-CF-Milestone": "CF-S13"})
        db = sqlite3.connect(DB_COPY)
        db.row_factory = sqlite3.Row
        gw = db.execute("SELECT cost_usd, tokens_in, tokens_out, milestone_id FROM receipts"
                        " WHERE project_id = ? AND api_key_id = ? ORDER BY rowid DESC LIMIT 1",
                        (cf["id"], VK_ID)).fetchone()
        db.close()
        gw_ok = (s == 200 and gw is not None and gw["cost_usd"] == 0.0
                 and (gw["tokens_in"] + gw["tokens_out"]) == STUB_TOKENS_IN + STUB_TOKENS_OUT
                 and gw["milestone_id"] == "CF-S13")
        check("19 gateway self-hosted run: 200 + zero-cost receipt with real tokens (CF-S13)",
              gw_ok, f"status={s} receipt={dict(gw) if gw else None}")
        # dynamic law: the run joins the IMPLIED block on the next spend call.
        s, d = spend_get(CF_SLUG)
        imp = d.get("implied") or {}
        pm = imp.get("per_milestone") or {}
        # CF-S13 now: 0 tokens (fixture 04) + 1500 (gateway) => rate * 0.0015.
        exp_s13 = IMPL_PER_MTOK * (1500 / 1_000_000)  # 0.00046875 -> '0.000469'
        ok20 = (s == 200 and imp.get("available") is True
                and abs(pm.get("CF-S13", -1) - exp_s13) < 5e-7)
        check("20 default-path profile + dynamic law: gateway run joins implied next call",
              ok20, f"CF-S13={pm.get('CF-S13')} expected~={exp_s13} (0.000469 after 6dp)")
    finally:
        if server_b is not None:
            kill_tree(server_b)
        stub.shutdown()
        stub.server_close()
        time.sleep(1)
        # cleanup with retry (the step-5 harness note: Windows locks)
        for path in [DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal", SERVER_LOG, SERVER_LOG_B,
                     SCRATCH_PROFILE, DEFAULT_PROFILE]:
            for _ in range(5):
                try:
                    os.remove(path)
                    break
                except OSError:
                    time.sleep(1)
        leftovers = [p for p in [DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal", SERVER_LOG,
                                 SERVER_LOG_B, SCRATCH_PROFILE, DEFAULT_PROFILE] if os.path.exists(p)]
        check("21 cleanup: DB copy + sidecars + logs + profiles deleted, no leftovers",
              not leftovers, f"leftovers={leftovers}")
        real_stat_after = os.stat(DB_REAL)
        check("22 tracked DB untouched overall (size + mtime identical)",
              real_stat_before.st_size == real_stat_after.st_size
              and real_stat_before.st_mtime == real_stat_after.st_mtime,
              f"{real_stat_before.st_size}->{real_stat_after.st_size}")

    fails = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed" +
          (" - ALL PASS" if not fails else f" - FAILURES: {fails}"))
    if not fails:
        print("cleanup: DB copy (+ sidecars) + profiles deleted; tracked DB never opened by a server (CF_DB_PATH)")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())