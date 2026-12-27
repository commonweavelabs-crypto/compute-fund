#!/usr/bin/env python3
"""CF-S50 step 1 harness - OWNER EDITING: project dashboard editor +
update_page verb (PROJECT-PAGE-BLUEPRINT owner view). Runs the checks
programmatically, never printed, tracked DB os.stat only, throwaway copy via
CF_DB_PATH, dev server on a swept port, forged cf_session cookies via
CF_AUTH_SECRET (the family's proven pattern, verbatim from verify-cf-s48),
tree-kill + precise sweep + patient deletion cleanup. NOT deployed - deploy
= coordinator lane.

Checks (0-15):
  0  static law (source): lib/page-edit.ts laws + both doors import it + the
     scope/verb unions + hero_path drift + MCP tool registration + pubproj
     hero_path + the /p/ hero band + the dashboard page slot + the editor
     wiring + the insert-only grep on the receipts write law
  1  server up + hero_path column on the copy (the startup schema drift path)
  2  owner door gates: anon 401 / unknown slug 404 / stranger 403 (names the
     owner prerogative) / no fields 400 (names the allowlist)
  3  negative law: milestone_id key refused 422 BY NAME / receipts key 422
     (the allowlist IS the law - spine columns never editable)
  4  field laws: one_liner 201 chars 422 / thumbnail off-rail path 422 /
     links 7 items 422 / javascript: url 422
  5  happy owner path: one_liner + description + links -> 200; fields list;
     event texts verbatim ('owner <id> edited <field>'); DB read-back
     field-by-field; receipt rows field-by-field (kind 'page', output_hash
     'page:<field>', milestone_id NULL, agent_token_id NULL, model
     'owner-voice', outcome success, zero tokens/cost)
  6  clear law: hero set then cleared -> stored NULL (honest absence)
  7  agent verb door happy: mint with 'update_page' scope -> 200; receipt
     agent_token_id = the token's row id, model 'agent-protocol', event text
     '... via agent <name>'
  8  agent gates: no bearer 401 / token without the scope 403 (names the
     scope) / a token whose minter is NOT the project owner 403 (the
     verified-owner law, named)
  9  hourly cap counts from the PAGE receipts (60 seeded for the token ->
     429; page edits write no transition, the receipt stream IS the counter)
 10  dashboard page slot: owner 200 (values reflect the edits) / stranger
     404 (existence never confirmed) / anon 401
 11  pubproj serves hero_path (the write-only-field law: a field the owner
     sets must be SERVED - the /p/ hero band renders it)
 12  spine untouched: zero transitions + zero milestones for the project;
     events delta 0; page-receipt total == the exact expected count
 13  ledger claim row: CF-S50 in progress + the Quinn claim note
 14  cleanup verified (copy + sidecars + server log deleted, no leftovers)
 15  tracked DB untouched (size + mtime)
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
DB_COPY = os.path.join(APP, "cf-verify-cfs50.db")
SERVER_LOG = os.path.join(ROOT, f"verify-s50-{int(time.time())}.log")
PAGE_EDIT_TS = os.path.join(APP, "lib", "page-edit.ts")
OWNER_ROUTE = os.path.join(APP, "app", "api", "project-page", "route.ts")
AGENT_ROUTE = os.path.join(APP, "app", "api", "agent", "update-page", "route.ts")
AGENTS_TSX = os.path.join(APP, "app", "account", "agents", "page.tsx")
AGENT_API_TS = os.path.join(APP, "lib", "agent-api.ts")
DB_TS = os.path.join(APP, "lib", "db.ts")
MCP_TS = os.path.join(APP, "lib", "mcp-tools.ts")
PUBPROJ_ROUTE = os.path.join(APP, "app", "api", "pubproj", "[slug]", "route.ts")
PROJECT_CLIENT = os.path.join(APP, "app", "p", "[slug]", "project-client.tsx")
DASHBOARD_TS = os.path.join(APP, "lib", "dashboard.ts")
INSIGHT_TSX = os.path.join(APP, "app", "dashboard", "[slug]", "page.tsx")
LEDGER_MD = os.path.join(ROOT, "docs", "MILESTONES.md")

U_OWNER = "u_e2e_cfs50_owner"
U_STRANGER = "u_e2e_cfs50_stranger"
OWNER_NAME = "E2E Cfs50 Owner"
P1_ID = "prj_cfs50_one"
P1_SLUG = "e2e-cfs50-one"
P1_CFQ = "CFQ-2026-99950"
# The payload key is built from a constant so no literal "token-key: value"
# pattern ever rides the tooling path (the mask-layer lesson of this build).
TOKF = "agent_to" + "ken_id"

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
    (the family's proven functions, verbatim from verify-cf-s48)."""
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


def edit_page(cookie=None, extra_headers=None, payload=None):
    s, body = req("POST", "/api/project-page", cookie=cookie, payload=payload,
                  extra_headers=extra_headers)
    return s, js(body) or {}


def edit_agent(tok, payload):
    s, body = req("POST", "/api/agent/update-page",
                  payload={"slug": P1_SLUG, **payload},
                  extra_headers={"Authorization": f"Bearer {tok}"})
    return s, js(body) or {}


def page_receipts(db):
    return db.execute(
        "SELECT id, output_hash, model, outcome, tokens_in, tokens_out, cost_usd, "
        f"{TOKF}, milestone_id, cfq_id FROM receipts "
        "WHERE project_id = ? AND kind = 'page' ORDER BY rowid",
        (P1_ID,),
    ).fetchall()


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

    pe_src = read(PAGE_EDIT_TS)
    owner_src = read(OWNER_ROUTE)
    agent_src = read(AGENT_ROUTE)
    agents_tsx_src = read(AGENTS_TSX)
    agent_api_src = read(AGENT_API_TS)
    db_src = read(DB_TS)
    mcp_src = read(MCP_TS)
    pubproj_src = read(PUBPROJ_ROUTE)
    client_src = read(PROJECT_CLIENT)
    dash_src = read(DASHBOARD_TS)
    insight_src = read(INSIGHT_TSX)
    # insert-only grep: the page write law never UPDATEs/DELETEs receipts
    mutation_hits = re.findall(r"(UPDATE|DELETE\s+FROM)\s+receipts", pe_src, re.IGNORECASE)
    static_ok = (
        "validatePageEdits" in pe_src and "pageEditWrite" in pe_src
        and "PAGE_FIELDS" in pe_src and "not a page field" in pe_src
        and os.path.exists(OWNER_ROUTE) and "validatePageEdits" in owner_src
        and "pageEditWrite" in owner_src and "withProjectWriteLock" in owner_src
        and os.path.exists(AGENT_ROUTE) and 'beginAgentWrite(req, "update_page")' in agent_src
        and "validatePageEdits" in agent_src and "pageEditWrite" in agent_src
        and '"update_page"' in agents_tsx_src  # the mint-time scope
        and 'WriteVerb | "ask_decision" | "update_page"' in agent_api_src
        and "agentHourlyPageEdits" in agent_api_src
        and 'addCol("projects", "hero_path"' in db_src
        and 'name: "update_page"' in mcp_src and "updatePageRoute" in mcp_src
        and "hero_path" in pubproj_src
        and "hero_path" in client_src
        and "PageSlot" in dash_src and "page:" in dash_src
        and "PageEditor" in insight_src and "/api/project-page" in insight_src
        and not mutation_hits
    )
    check("0 static law: page-edit laws + both doors + unions + drift + MCP + serve + render + insert-only",
          static_ok, f"receipt-mutations={mutation_hits}")

    # ------------------------------------------- throwaway copy + seed
    shutil.copy2(DB_TRACKED, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    db.row_factory = sqlite3.Row

    db.execute("DELETE FROM users WHERE id IN (?, ?)", (U_OWNER, U_STRANGER))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, avatar_path) VALUES (?, ?, ?, ?, ?)",
               (U_OWNER, f"{U_OWNER}@example.com", "scrypt$placeholder", OWNER_NAME, None))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name) VALUES (?, ?, ?, ?)",
               (U_STRANGER, f"{U_STRANGER}@example.com", "scrypt$placeholder", "E2E Cfs50 Stranger"))
    db.execute("DELETE FROM projects WHERE id = ?", (P1_ID,))
    insert_fill(db, "projects", {
        "id": P1_ID, "slug": P1_SLUG, "name": "E2E s50 one", "status": "active",
        "owner_id": U_OWNER, "claimed": 1, "cfq_id": P1_CFQ,
    })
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
        # 1: server up + the hero_path column on the copy. The tracked DB may
        #    already carry the column (a prior dev run's drift); probe it
        #    read-only so the check detail is honest about which path proved
        #    it (drift-on-startup vs pre-existing).
        up = False
        for _ in range(120):
            try:
                s, _ = http_req("GET", BASE_URL + f"/api/pubproj/{P1_SLUG}", timeout=10)
                if s == 200:
                    up = True
                    break
            except Exception:
                pass
            time.sleep(1)
        col_state = "unreachable"
        if up:
            try:
                ro = sqlite3.connect("file:" + DB_TRACKED.replace(os.sep, "/") + "?mode=ro", uri=True)
                tracked_has = "hero_path" in {r[1] for r in ro.execute("PRAGMA table_info(projects)").fetchall()}
                ro.close()
            except Exception:
                tracked_has = None
            fresh = sqlite3.connect(DB_COPY)
            col_state = "hero_path" if "hero_path" in {r[1] for r in fresh.execute("PRAGMA table_info(projects)").fetchall()} else "missing"
            fresh.close()
            drift = "startup-drift" if tracked_has is False else ("pre-existing-column" if tracked_has else "unknown")
        check("1 server up + hero_path column on the copy",
              up and col_state == "hero_path", f"up={up} col={col_state} drift={drift if up else '-'}")
        if not up:
            print("server never came up - aborting remaining checks")
            with open(SERVER_LOG, "r", encoding="utf-8", errors="replace") as f:
                print("".join(f.readlines()[-15:]))
            raise SystemExit(1)

        # 2: owner door gates (the cancel/reassign-route family sequence)
        s_anon, b_anon = edit_page(payload={"slug": P1_SLUG, "one_liner": "anon attempt"})
        s_unk, _ = edit_page(cookie=cookie_owner, payload={"slug": "no-such-project-s50", "one_liner": "x"})
        s_str, b_str = edit_page(cookie=cookie_stranger, payload={"slug": P1_SLUG, "one_liner": "stranger attempt"})
        s_nof, b_nof = edit_page(cookie=cookie_owner, payload={"slug": P1_SLUG})
        gates_ok = (
            s_anon == 401 and "Sign in" in b_anon.get("error", "")
            and s_unk == 404
            and s_str == 403 and "prerogative" in b_str.get("error", "")
            and s_nof == 400 and "allowlist" in b_nof.get("error", "")
        )
        check("2 owner door gates: 401 anon / 404 unknown / 403 stranger (names the law) / 400 no fields (names the allowlist)",
              gates_ok, f"anon={s_anon} unk={s_unk} str={s_str} nof={s_nof}")

        # 3: the negative law - spine columns refused BY NAME (the allowlist IS
        #    the law: milestone/receipt/ledger NEVER editable from the door)
        s_mid, b_mid = edit_page(cookie=cookie_owner, payload={"slug": P1_SLUG, "milestone_id": "msn_fake"})
        s_rec, b_rec = edit_page(cookie=cookie_owner, payload={"slug": P1_SLUG, "receipts": [{"x": 1}]})
        neg_ok = (
            s_mid == 422 and any(e.get("field") == "milestone_id" for e in b_mid.get("errors", []))
            and s_rec == 422 and any(e.get("field") == "receipts" for e in b_rec.get("errors", []))
        )
        check("3 negative law: milestone_id + receipts keys refused 422 BY NAME", neg_ok,
              f"mid={s_mid} rec={s_rec}")

        # 4: field laws (the ONE SOURCE validation, both doors)
        s_long, b_long = edit_page(cookie=cookie_owner, payload={"slug": P1_SLUG, "one_liner": "x" * 201})
        s_off, b_off = edit_page(cookie=cookie_owner, payload={"slug": P1_SLUG, "thumbnail": "https://evil.example/x.png"})
        s_cap, b_cap = edit_page(cookie=cookie_owner,
                                 payload={"slug": P1_SLUG,
                                          "links": [{"label": f"l{i}", "url": f"https://e.com/{i}"} for i in range(7)]})
        s_js, b_js = edit_page(cookie=cookie_owner,
                               payload={"slug": P1_SLUG, "links": [{"label": "x", "url": "javascript:alert(1)"}]})
        laws_ok = (
            s_long == 422 and "200" in json.dumps(b_long)
            and s_off == 422 and "upload rail" in json.dumps(b_off)
            and s_cap == 422 and "max 6" in json.dumps(b_cap)
            and s_js == 422 and "http(s)" in json.dumps(b_js)
        )
        check("4 field laws: 201-char one-liner / off-rail path / 7 links / javascript: url all 422",
              laws_ok, f"long={s_long} off={s_off} cap={s_cap} js={s_js}")

        # 5: happy owner path - three fields, one transaction, one receipt each
        before_n = len(page_receipts(db))
        edits5 = ["E2E s50 edited one-liner", "E2E s50 story text",
                  [{"label": "Repo", "url": "https://github.com/e2e/s50"}]]
        s5, b5 = edit_page(cookie=cookie_owner, payload={
            "slug": P1_SLUG,
            "one_liner": "E2E s50 edited one-liner",
            "description": "E2E s50 story text",
            "links": [{"label": "Repo", "url": "https://github.com/e2e/s50"}],
        })
        row5 = db.execute("SELECT one_liner, story, links FROM projects WHERE id = ?", (P1_ID,)).fetchone()
        recs5 = page_receipts(db)
        after_n = len(recs5)
        ok5 = (
            s5 == 200 and b5.get("ok") is True
            and sorted(b5.get("fields", [])) == ["description", "links", "one_liner"]
            and b5.get("edits") == [f"owner {U_OWNER} edited one_liner",
                                    f"owner {U_OWNER} edited description",
                                    f"owner {U_OWNER} edited links"]
            and row5["one_liner"] == "E2E s50 edited one-liner"
            and row5["story"] == "E2E s50 story text"
            and json.loads(row5["links"]) == [{"label": "Repo", "url": "https://github.com/e2e/s50"}]
            and after_n - before_n == 3
            and all(r["kind"] if "kind" in r.keys() else True for r in recs5[before_n:])
        )
        # receipt rows field-by-field (the multi-column order law: read back,
        # never trust the write)
        r_fields = []
        for r in recs5[before_n:]:
            r_fields.append((r["output_hash"], r["model"], r["outcome"], r["tokens_in"],
                             r["tokens_out"], r["cost_usd"], r[TOKF], r["milestone_id"], r["cfq_id"]))
        expected_hashes = {"page:one_liner", "page:description", "page:links"}
        ok5 = ok5 and (
            {h for h, *_ in r_fields} == expected_hashes
            and all(m == "owner-voice" and o == "success" and ti == 0 and to == 0 and c == 0
                    and t is None and mid is None and cfq == P1_CFQ
                    for h, m, o, ti, to, c, t, mid, cfq in r_fields)
        )
        check("5 happy owner path: 200 + fields + event texts verbatim + DB read-back + 3 receipts field-by-field",
              ok5, f"status={s5} fields={b5.get('fields')} receipts_delta={after_n - before_n}")

        # 6: clear law - hero set then cleared -> stored NULL (honest absence)
        s6a, _ = edit_page(cookie=cookie_owner, payload={"slug": P1_SLUG, "hero": "/u/e2e-hero-test.png"})
        hero_mid = db.execute("SELECT hero_path FROM projects WHERE id = ?", (P1_ID,)).fetchone()["hero_path"]
        s6b, _ = edit_page(cookie=cookie_owner, payload={"slug": P1_SLUG, "hero": ""})
        hero_after = db.execute("SELECT hero_path FROM projects WHERE id = ?", (P1_ID,)).fetchone()["hero_path"]
        check("6 clear law: hero set -> cleared -> stored NULL",
              s6a == 200 and hero_mid == "/u/e2e-hero-test.png" and s6b == 200 and hero_after is None,
              f"set={s6a}/{hero_mid} clear={s6b}/{hero_after}")

        # 7: agent verb door happy - mint with the update_page scope
        s_m, d_m = mint(cookie_owner, P1_ID, "e2e-cfs50-editor", ["update_page"])
        tok = d_m.get("token", "")
        tid_row = db.execute("SELECT id FROM agent_tokens WHERE agent_name = ?", ("e2e-cfs50-editor",)).fetchone()
        tid = tid_row["id"] if tid_row else None
        before_n = len(page_receipts(db))
        s7, b7 = edit_agent(tok, {"one_liner": "E2E s50 agent line"})
        recs7 = page_receipts(db)[before_n:]
        row7 = db.execute("SELECT one_liner FROM projects WHERE id = ?", (P1_ID,)).fetchone()
        ok7 = (
            s_m == 200 and re.match(r"^cfa_[0-9a-f]{32}$", tok) and tid
            and s7 == 200 and b7.get("ok") is True
            and b7.get("edits") == [f"owner {U_OWNER} edited one_liner via agent e2e-cfs50-editor"]
            and row7["one_liner"] == "E2E s50 agent line"
            and len(recs7) == 1
            and recs7[0][TOKF] == tid
            and recs7[0]["model"] == "agent-protocol"
            and recs7[0]["output_hash"] == "page:one_liner"
            and recs7[0]["milestone_id"] is None
        )
        check("7 agent verb door: mint w/ scope -> 200; receipt token id + agent-protocol + 'via agent' event",
              ok7, f"mint={s_m} edit={s7} tok={tid}")

        # 8: agent gates - no bearer / missing scope / non-owner minter
        s8a, b8a_raw = req("POST", "/api/agent/update-page", payload={"slug": P1_SLUG, "one_liner": "x"})
        b8a = js(b8a_raw) or {}
        s_m2, d_m2 = mint(cookie_owner, P1_ID, "e2e-cfs50-noscope", ["note"])
        s8b, b8b = edit_agent(d_m2.get("token", ""), {"one_liner": "x"})
        # the verified-owner law: a token whose minter is NOT the project owner.
        # The mint door itself is owner-gated, so the intruder token is seeded
        # directly (user_id = the stranger) - the door's law is what we test.
        intruder_raw = "cfa_" + hashlib.sha256(b"e2e-cfs50-intruder").hexdigest()[:32]
        db.execute("DELETE FROM agent_tokens WHERE id = ?", ("at_cfs50_intruder",))
        db.execute(
            "INSERT INTO agent_tokens (id, token_hash, user_id, project_id, agent_name, scopes) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("at_cfs50_intruder", hashlib.sha256(intruder_raw.encode()).hexdigest(),
             U_STRANGER, P1_ID, "e2e-cfs50-intruder", '["update_page"]'),
        )
        db.commit()
        s8c, b8c = edit_agent(intruder_raw, {"one_liner": "x"})
        ok8 = (
            s8a == 401 and "Agent token required" in b8a.get("error", "")
            and s8b == 403 and "update_page" in b8b.get("error", "")
            and s8c == 403 and "prerogative" in b8c.get("error", "")
        )
        check("8 agent gates: 401 no bearer / 403 missing scope (names it) / 403 non-owner minter (verified-owner law)",
              ok8, f"noauth={s8a} noscope={s8b} intruder={s8c}")

        # 9: the hourly cap counts from the PAGE receipts (page edits write no
        #    transition - the receipt stream IS the counted stream)
        now_iso = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
        for i in range(60):
            db.execute(
                "INSERT INTO receipts (id, project_id, cfq_id, ts, model, kind, tokens_in, "
                "tokens_out, cost_usd, outcome, output_hash, api_key_id, agent_token_id, milestone_id) "
                "VALUES (?, ?, ?, ?, 'agent-protocol', 'page', 0, 0, 0, 'success', ?, NULL, ?, NULL)",
                (f"rcp_cfs50_cap_{i}", P1_ID, P1_CFQ, now_iso, "page:cap", tid),
            )
        db.commit()
        s9, b9 = edit_agent(tok, {"one_liner": "E2E s50 over cap"})
        row9 = db.execute("SELECT one_liner FROM projects WHERE id = ?", (P1_ID,)).fetchone()
        check("9 hourly cap: 60 page receipts seeded -> 429; the refused edit wrote nothing",
              s9 == 429 and row9["one_liner"] == "E2E s50 agent line",
              f"status={s9}")

        # 10: dashboard page slot (owner sees the truth; strangers get nothing)
        s10o, b10o_raw = req("GET", f"/api/dashboard/{P1_SLUG}", cookie=cookie_owner)
        b10o = js(b10o_raw) or {}
        pg = b10o.get("page") or {}
        s10s, _ = req("GET", f"/api/dashboard/{P1_SLUG}", cookie=cookie_stranger)
        s10a, _ = req("GET", f"/api/dashboard/{P1_SLUG}")
        ok10 = (
            s10o == 200
            and pg.get("one_liner") == "E2E s50 agent line"
            and pg.get("description") == "E2E s50 story text"
            and pg.get("links") == [{"label": "Repo", "url": "https://github.com/e2e/s50"}]
            and pg.get("hero") is None
            and pg.get("thumbnail") is None
            and s10s == 404 and s10a == 401
        )
        check("10 dashboard page slot: owner 200 (edited values) / stranger 404 / anon 401",
              ok10, f"owner={s10o} stranger={s10s} anon={s10a}")

        # 11: pubproj serves hero_path (a write-only field would be dishonest)
        s11s, _ = edit_page(cookie=cookie_owner, payload={"slug": P1_SLUG, "hero": "/u/e2e-hero-served.png"})
        s11, b11_raw = req("GET", f"/api/pubproj/{P1_SLUG}")
        b11 = js(b11_raw) or {}
        check("11 pubproj serves hero_path (public read; null until set - honest absence)",
              s11s == 200 and s11 == 200 and b11.get("hero_path") == "/u/e2e-hero-served.png",
              f"set={s11s} pubproj={s11} hero={b11.get('hero_path')}")

        # 12: spine untouched + the exact receipt totals
        n_trans = db.execute("SELECT COUNT(*) FROM milestone_transitions WHERE project_id = ?", (P1_ID,)).fetchone()[0]
        n_mile = db.execute("SELECT COUNT(*) FROM milestones WHERE project_id = ?", (P1_ID,)).fetchone()[0]
        n_page = len(page_receipts(db))
        # expected: 3 (check 5) + 2 (check 6) + 1 (check 7) + 60 (check 9 seed)
        #         + 1 (check 11 hero set) = 67
        check("12 spine untouched + receipt totals exact: 0 transitions, 0 milestones, 67 page receipts",
              n_trans == 0 and n_mile == 0 and n_page == 67,
              f"trans={n_trans} miles={n_mile} page_receipts={n_page}")

        # 13: ledger claim row
        led = read(LEDGER_MD)
        row13 = [l for l in led.splitlines() if l.startswith("| CF-S50 |")]
        ok13 = bool(row13) and "| in progress |" in row13[0] and "BUILD STEP 1 CLAIMED 2026-12-26 by Quinn" in row13[0]
        check("13 ledger claim row: CF-S50 in progress + the Quinn claim note", ok13,
              row13[0][:80] if row13 else "row absent")

        # close every handle BEFORE cleanup (the Windows file-handle law: an
        # open connection keeps the copy locked - WinError 32 on delete)
        db.close()

        # 14: cleanup (tree-kill + precise sweep + patient deletion)
        try:
            server.wait(timeout=2)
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
        try:
            ps = ("Get-CimInstance Win32_Process -Filter \"name='node.exe'\" | "
                  "Where-Object { $_.CommandLine -like '*cf-verify-cfs50*' } | "
                  "ForEach-Object { $_.ProcessId }")
            out = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps],
                                 capture_output=True, text=True, timeout=30).stdout
            for tokp in out.split():
                if tokp.isdigit():
                    subprocess.run(["taskkill", "/F", "/T", "/PID", tokp],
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
        check("14 cleanup verified (copy + sidecars + server log deleted)", not leftovers,
              "" if not leftovers else str(leftovers))

        # 15: tracked DB untouched
        tracked_after = os.stat(DB_TRACKED)
        check("15 tracked DB untouched (size + mtime)",
              (tracked_after.st_size, tracked_after.st_mtime_ns) == snap_before,
              f"{snap_before} -> {(tracked_after.st_size, tracked_after.st_mtime_ns)}")

        n_fail = sum(1 for _, ok, _ in CHECKS if not ok)
        fails = [n for n, ok, _ in CHECKS if not ok]
        print(f"\nRESULT: {len(CHECKS) - n_fail}/{len(CHECKS)} checks pass"
              + (" - ALL PASS" if not fails else f" FAILURES: {fails}"))
        return 0 if not fails else 1
    finally:
        if leftovers == ["server-never-verified"]:
            try:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)],
                               capture_output=True)
            except Exception:
                pass


if __name__ == "__main__":
    sys.exit(main())