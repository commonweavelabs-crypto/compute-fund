#!/usr/bin/env python3
"""CF-S28 step 3 verification: the draft-endorsement mechanic (spec V3-17,
MILESTONE-TRANSIT-AGENT-SPEC.md main tree - "endorsements = real energy per
the trust ladder, the OWNER decides promotion; nothing auto-builds from
noise").

The harness pins:
  - the sign-in law: anonymous endorse -> 401 (the endorsement carries
    attribution + weight - the step-1 interpretation (a) family);
  - the write law: FIELD-LEVEL read-back of the draft_endorsements row (no
    transposition - the multi-column rule), standing == stoneWeight ==
    independent SQL;
  - the UNIQUE law: duplicate endorse -> 409 naming the rule + the row count
    unchanged + the DB-level backstop (a direct SQL duplicate INSERT raises
    IntegrityError - defense in depth, the flag-reason precedent);
  - the tray labels: count + energy per draft == independent SQL; the tray
    stays CHRONOLOGICAL (the queue law V3-11);
  - the digest ranking: top_drafts ENERGY-first (a low-energy draft with a
    high-standing author outranks... no - the high-energy draft outranks the
    high-author-standing one: energy is the first key);
  - the target laws: non-draft station 400 + foreign/unknown milestone 400,
    each NAMING the rule (rows are never invented);
  - pubproj laws verbatim (draft stranger 404 + hidden 404);
  - the honeypot (400 'Bad submission.' + nothing stored);
  - the rate limit: 20/hour -> the 21st POST 429 (the CF-S29 sibling law);
  - the append-only law: PUT/DELETE 405 + zero UPDATE/DELETE on
    draft_endorsements anywhere in the listening code;
  - regressions: /api/listen 200 + the /listen, /p pages serve;
  - the built-chunk literals ship (the ENDORSE affordance is a client
    component - DOM-level rendering is browser lane, recorded);
  - tracked DB NEVER opened (os.stat size+mtime only);
  - cleanup: tree-kill FIRST (step-5 harness note), no leftovers.

Harness: dev server :3135, throwaway copy cf-verify-cfs28s3.db via CF_DB_PATH.

MAIN-port provenance (CF-S28 step 3 port, claim a73eb4b, build f10e504):
byte-identical copy of the sandbox b70e109 blob (sha256[:16]
cbb1aaf06a40e551 both sides); FIRST RUN on main 17/17 ALL PASS with ZERO
environment divergence - no hunks beyond this note; the note-edited file
RE-RUN green (the final-rerun law). No product-side adaptations: every file
landed byte-identical (the staged numstat mirrors the sandbox diff per file:
138/0 + 66/3 + 58/6 + 28/0 + 485/0).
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
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
DB_REAL = os.path.join(APP, "compute-fund.db")
DB_COPY = os.path.join(APP, "cf-verify-cfs28s3.db")
ENV_LOCAL = os.path.join(APP, ".env.local")
SERVER_LOG = os.path.join(ROOT, "verify-cfs28s3-3135.log")
PORT = 3135
BASE_URL = f"http://127.0.0.1:{PORT}"

CF_SLUG = "compute-fund"
U_ONE = "usr_v_cfs28s3_one"        # endorser 1 (standing 50)
U_TWO = "usr_v_cfs28s3_two"        # endorser 2 (standing 30) + draft-stranger
U_AUTH_A = "usr_v_cfs28s3_autha"   # draft A author (standing 10)
U_AUTH_B = "usr_v_cfs28s3_authb"   # draft B author (standing 60 - the ranking trap)
U_RATE = "usr_v_cfs28s3_rate"      # rate-limit subject (20 seeded endorsements)
P_VIS = "prj_v_cfs28s3_vis"
P_VIS_SLUG = "verify-cfs28s3-vis"
P_DRAFT = "prj_v_cfs28s3_draft"
P_DRAFT_SLUG = "verify-cfs28s3-draft"
P_HIDDEN = "prj_v_cfs28s3_hidden"
P_HIDDEN_SLUG = "verify-cfs28s3-hidden"
P_OTHER = "prj_v_cfs28s3_other"
P_OTHER_SLUG = "verify-cfs28s3-other"
P_RATE = "prj_v_cfs28s3_rate"
P_RATE_SLUG = "verify-cfs28s3-rate"
M_A = "msn_v_cfs28s3_a"            # tray draft A (mark proposal, author U_AUTH_A)
M_B = "msn_v_cfs28s3_b"            # tray draft B (mark proposal, author U_AUTH_B)
M_N = "msn_v_cfs28s3_n"            # NON-draft station (mark NULL)
M_FOREIGN = "msn_v_cfs28s3_foreign"  # proposal station on P_OTHER
M_R20 = "msn_v_cfs28s3_r20"        # the 21st rate-probe target (unendorsed)
T0 = "2026-12-23T10:00:00.000Z"    # draft A birth (earlier -> chronological first)
T1 = "2026-12-23T11:00:00.000Z"    # draft B birth

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))


def read_secret():
    """CF_AUTH_SECRET from app/.env.local if present, else the dev default.
    Never printed (established harness discipline)."""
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
    except Exception:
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
    except (urllib.error.URLError, OSError) as e:
        return 0, str(e)


def req(method, path, cookie=None, payload=None, timeout=90):
    headers = {}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    if cookie:
        headers["Cookie"] = f"cf_session={cookie}"
    raw = json.dumps(payload) if payload is not None else None
    return http_req(method, BASE_URL + path, headers=headers, raw_body=raw, timeout=timeout)


def copy_sql(query, params=()):
    con = sqlite3.connect(DB_COPY, timeout=15)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(query, params).fetchall()]
    finally:
        con.close()


def exec_copy(query, params=()):
    con = sqlite3.connect(DB_COPY, timeout=15)
    try:
        con.execute(query, params)
        con.commit()
    finally:
        con.close()


def notnull_placeholders(table, values):
    """Fill every NOT NULL column the caller did not supply (the pragma rule:
    INT/REAL -> 0, else a placeholder string). Returns (cols, params)."""
    pragma = copy_sql(f"PRAGMA table_info({table})")
    cols, params = [], []
    for row in pragma:
        name = row["name"]
        if row["notnull"] and name not in values and not row["dflt_value"]:
            values[name] = 0 if row["type"].upper() in ("INTEGER", "REAL", "NUMERIC") else f"seed-{name}"
    for name in values:
        cols.append(name)
        params.append(values[name])
    return cols, params


def seed_row(table, values):
    """Idempotent DELETE-then-INSERT by primary key 'id'."""
    exec_copy(f"DELETE FROM {table} WHERE id = ?", (values.get("id"),))
    cols, params = notnull_placeholders(table, dict(values))
    sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})"
    exec_copy(sql, params)


def project_fixture(pid, slug, owner, status="active", hidden=None, cfq=None):
    values = {
        "id": pid, "cfq_id": cfq or f"CFQ-2027-{pid[-4:]}", "owner_id": owner, "slug": slug,
        "name": f"CF-S28s3 {slug}", "one_liner": "fixture", "question": "q", "data_inputs": "[]",
        "method": "[]", "deliverable": "d", "done_criteria": "dc", "falsified_by": "fb",
        "review_process": "rp", "budget_credits": 100, "deadline": "2027-01-01",
        "assumptions": "a", "status": status,
    }
    if hidden:
        values["hidden_at"] = hidden
    seed_row("projects", values)


def donation(did, uid, pid, cents):
    seed_row("donations", {"id": did, "user_id": uid, "project_id": pid,
                           "amount_cents": cents, "tier": str(cents // 100), "demo": 1})


def station(sid, pid, title, created_at, mark="proposal", author=None):
    values = {"id": sid, "project_id": pid, "title": title, "created_at": created_at}
    if mark is not None:
        values["mark"] = mark
    if author is not None:
        values["author_user_id"] = author
    seed_row("milestones", values)


def endorse(slug, mid, cookie=None, email=None):
    payload = {"project_slug": slug, "milestone_id": mid}
    if email is not None:
        payload["email"] = email
    return req("POST", "/api/listen/endorse", cookie=cookie, payload=payload)


def standing_sql(uid, pid):
    """The stoneWeight law as independent SQL (the step-2 precedent)."""
    return copy_sql(
        "SELECT COALESCE(SUM(amount_cents)/100.0, 0) AS s FROM donations "
        "WHERE project_id = ? AND user_id = ? AND demo != 2", (pid, uid))[0]["s"]


def main():
    secret = read_secret()
    cookies = {u: token_for(u, secret) for u in (U_ONE, U_TWO, U_AUTH_A, U_AUTH_B, U_RATE)}

    # -- tracked DB baseline: os.stat ONLY (never opened - step-6 lesson) ----
    st0 = os.stat(DB_REAL)
    before = (st0.st_size, int(st0.st_mtime))

    # -- throwaway copy (db + sidecars if present) ---------------------------
    shutil.copyfile(DB_REAL, DB_COPY)
    for suf in ("-wal", "-shm"):
        src = DB_REAL + suf
        if os.path.exists(src):
            shutil.copyfile(src, DB_COPY + suf)

    server = subprocess.Popen(
        f"npm run dev -- -p {PORT}",
        shell=True, cwd=APP,
        stdout=open(SERVER_LOG, "w", encoding="utf-8", errors="replace"),
        stderr=subprocess.STDOUT,
        env={**os.environ, "CF_DB_PATH": DB_COPY},
    )
    try:
        # -- warmup: first request triggers getDb -> schema.sql drift --------
        up = False
        deadline = time.time() + 180
        while time.time() < deadline:
            s, _ = http_req("GET", BASE_URL + f"/api/milestones-spend/{CF_SLUG}", timeout=8)
            if s in (200, 404, 400):
                up = True
                break
            if server.poll() is not None:
                break
            time.sleep(2)
        check("1 server up on :3135 (dev, CF_DB_PATH=copy)", up, f"poll_exit={server.poll()}")
        if not up:
            return finish()

        # -- fixtures (seeded POST-drift) ------------------------------------
        for uid, name in ((U_ONE, "One"), (U_TWO, "Two"), (U_AUTH_A, "AuthA"),
                          (U_AUTH_B, "AuthB"), (U_RATE, "Rater")):
            seed_row("users", {"id": uid, "email": f"cfs28s3-{uid}@verify.test",
                               "pw_hash": "x$y", "display_name": f"CF-S28s3 {name}"})
        project_fixture(P_VIS, P_VIS_SLUG, U_ONE, cfq="CFQ-2027-VIS3")
        project_fixture(P_DRAFT, P_DRAFT_SLUG, U_ONE, status="draft", cfq="CFQ-2027-DRA3")
        project_fixture(P_HIDDEN, P_HIDDEN_SLUG, U_ONE, hidden="2026-12-01T00:00:00.000Z", cfq="CFQ-2027-HID3")
        project_fixture(P_OTHER, P_OTHER_SLUG, U_ONE, cfq="CFQ-2027-OTH3")
        project_fixture(P_RATE, P_RATE_SLUG, U_ONE, cfq="CFQ-2027-RTE3")
        # real energy (the stoneWeight law: dollars funded on the project)
        donation("don_v_cfs28s3_one", U_ONE, P_VIS, 5000)    # standing 50
        donation("don_v_cfs28s3_two", U_TWO, P_VIS, 3000)    # standing 30
        donation("don_v_cfs28s3_autha", U_AUTH_A, P_VIS, 1000)  # standing 10
        donation("don_v_cfs28s3_authb", U_AUTH_B, P_VIS, 6000)  # standing 60
        # the tray: draft A (earlier) + draft B (later); the ranking trap:
        # B's author has HIGHER standing (60 > 10) - energy must win the ranking
        station(M_A, P_VIS, "CF-S28 step3 draft A", T0, mark="proposal", author=U_AUTH_A)
        station(M_B, P_VIS, "CF-S28 step3 draft B", T1, mark="proposal", author=U_AUTH_B)
        station(M_N, P_VIS, "CF-S28 step3 non-draft", T1, mark=None)
        station(M_FOREIGN, P_OTHER, "CF-S28 step3 foreign draft", T1, mark="proposal", author=U_TWO)
        # rate-limit fixtures: 20 stations + 20 endorsements by U_RATE (the 21st target unendorsed)
        for i in range(21):
            station(f"msn_v_cfs28s3_r{i:02d}", P_RATE, f"CF-S28s3 rate station {i}", T1,
                    mark="proposal", author=U_RATE)
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{datetime.now(timezone.utc).microsecond // 1000:03d}Z"
        for i in range(20):
            seed_row("draft_endorsements", {"id": f"end_v_cfs28s3_r{i:02d}", "project_id": P_RATE,
                                            "milestone_id": f"msn_v_cfs28s3_r{i:02d}", "user_id": U_RATE,
                                            "standing_snapshot": 0, "created_at": now_iso})

        # 2: anonymous endorse -> 401 (the sign-in law)
        s, b = endorse(P_VIS_SLUG, M_A)
        check("2 anon endorse -> 401 (the endorsement carries attribution + weight)",
              s == 401 and "sign in" in (js(b) or {}).get("error", "").lower(),
              f"status={s}")

        # 3: signed-in endorse -> 200 + FIELD-LEVEL read-back (no transposition)
        s, b = endorse(P_VIS_SLUG, M_A, cookie=cookies[U_ONE])
        j = js(b) or {}
        row = copy_sql("SELECT * FROM draft_endorsements WHERE id = ?", (j.get("endorsement_id", ""),))
        row = row[0] if row else {}
        st_one = standing_sql(U_ONE, P_VIS)
        check("3 endorse -> 200 + field-level read-back (standing == stoneWeight == independent SQL)",
              s == 200 and j.get("ok") is True
              and (j.get("endorsement_id") or "").startswith("end_")
              and j.get("standing") == st_one == 50.0
              and row.get("project_id") == P_VIS and row.get("milestone_id") == M_A
              and row.get("user_id") == U_ONE and row.get("standing_snapshot") == 50.0
              and (row.get("created_at") or "").startswith("2026-"),
              f"status={s}, standing={j.get('standing')}, sql={st_one}")

        # 4: the UNIQUE law - duplicate 409 naming the rule + count unchanged
        #    + the DB-level backstop (a direct SQL duplicate raises)
        n0 = copy_sql("SELECT COUNT(*) AS n FROM draft_endorsements WHERE milestone_id = ? AND user_id = ?",
                      (M_A, U_ONE))[0]["n"]
        s, b = endorse(P_VIS_SLUG, M_A, cookie=cookies[U_ONE])
        n1 = copy_sql("SELECT COUNT(*) AS n FROM draft_endorsements WHERE milestone_id = ? AND user_id = ?",
                      (M_A, U_ONE))[0]["n"]
        backstop = "no"
        try:
            exec_copy("INSERT INTO draft_endorsements (id, project_id, milestone_id, user_id, standing_snapshot, created_at) "
                      "VALUES ('end_v_cfs28s3_dup', ?, ?, ?, 0, ?)", (P_VIS, M_A, U_ONE, now_iso))
        except sqlite3.IntegrityError:
            backstop = "yes"
        check("4 UNIQUE law: duplicate 409 naming the rule + count unchanged + SQL backstop raises",
              s == 409 and "one endorsement per person" in (js(b) or {}).get("error", "")
              and n0 == 1 and n1 == 1 and backstop == "yes",
              f"status={s}, rows {n0}->{n1}, backstop={backstop}")

        # 5: a second endorser adds energy (U_TWO, standing 30); A energy == 80
        s, b = endorse(P_VIS_SLUG, M_A, cookie=cookies[U_TWO])
        j = js(b) or {}
        energy = copy_sql("SELECT COALESCE(SUM(standing_snapshot), 0) AS e FROM draft_endorsements WHERE milestone_id = ?",
                          (M_A,))[0]["e"]
        st_two = standing_sql(U_TWO, P_VIS)
        check("5 second endorser -> 200 standing 30 == stoneWeight == independent SQL; A energy 80",
              s == 200 and j.get("standing") == st_two == 30.0 and energy == 80.0,
              f"status={s}, standing={j.get('standing')}, energy={energy}")

        # 6: the tray labels: count + energy per draft == independent SQL;
        #    the tray stays CHRONOLOGICAL (A first - the queue law)
        s, b = req("GET", f"/api/listen/{P_VIS_SLUG}")
        j = js(b) or {}
        tray = {d["id"]: d for d in (j.get("tray") or [])}
        tray_order = [d["id"] for d in (j.get("tray") or [])]
        check("6 tray labels (A 2x/80, B 0x/0) == independent SQL + tray chronological",
              s == 200
              and tray.get(M_A, {}).get("endorsements") == 2
              and tray.get(M_A, {}).get("endorsement_energy") == 80.0
              and tray.get(M_B, {}).get("endorsements") == 0
              and tray.get(M_B, {}).get("endorsement_energy") == 0
              and tray_order[:2] == [M_A, M_B],
              f"status={s}, A={tray.get(M_A, {}).get('endorsements')}/{tray.get(M_A, {}).get('endorsement_energy')}, order={tray_order[:2]}")

        # 7: the digest ranks ENERGY first - A (energy 80, author standing 10)
        #    above B (energy 0, author standing 60): the ranking trap sprung
        top = (j.get("digest") or {}).get("top_drafts") or []
        top_ids = [d.get("id") for d in top[:2]]
        check("7 digest top_drafts ENERGY-first (A above B despite B's author standing 60 > 10)",
              top_ids == [M_A, M_B],
              f"order={top_ids}")

        # 8: the target law: a NON-draft station -> 400 naming the rule
        s, b = endorse(P_VIS_SLUG, M_N, cookie=cookies[U_ONE])
        check("8 non-draft station -> 400 naming the rule (endorsements attach to PROPOSED drafts)",
              s == 400 and "not a draft" in (js(b) or {}).get("error", "").lower(),
              f"status={s}")

        # 9: foreign + unknown milestone -> 400 each naming the rule
        s1, b1 = endorse(P_VIS_SLUG, M_FOREIGN, cookie=cookies[U_ONE])
        s2, b2 = endorse(P_VIS_SLUG, "msn_does_not_exist", cookie=cookies[U_ONE])
        check("9 foreign + unknown milestone -> 400 each naming the rule",
              s1 == 400 and "not on this project" in (js(b1) or {}).get("error", "")
              and s2 == 400 and "not on this project" in (js(b2) or {}).get("error", ""),
              f"foreign={s1}, unknown={s2}")

        # 10: pubproj laws verbatim (draft stranger 404 + hidden 404)
        s1, _ = endorse(P_DRAFT_SLUG, M_A, cookie=cookies[U_TWO])   # stranger in a draft room
        s2, _ = endorse(P_HIDDEN_SLUG, M_A, cookie=cookies[U_ONE])  # voice in a hidden room
        check("10 pubproj: draft 404 (stranger) + hidden 404", s1 == 404 and s2 == 404,
              f"draft={s1}, hidden={s2}")

        # 11: honeypot -> 400 'Bad submission.' + nothing stored
        n0 = copy_sql("SELECT COUNT(*) AS n FROM draft_endorsements")[0]["n"]
        s, b = endorse(P_VIS_SLUG, M_B, cookie=cookies[U_AUTH_A], email="http://evil.example")
        n1 = copy_sql("SELECT COUNT(*) AS n FROM draft_endorsements")[0]["n"]
        check("11 honeypot -> 400 'Bad submission.' + nothing stored",
              s == 400 and (js(b) or {}).get("error") == "Bad submission." and n0 == n1,
              f"status={s}, rows {n0}->{n1}")

        # 12: the rate limit - 20/hour -> the 21st POST 429 (CF-S29 sibling law)
        s, b = endorse(P_RATE_SLUG, M_R20, cookie=cookies[U_RATE])
        check("12 rate limit: 20 seeded endorsements -> the 21st POST 429",
              s == 429 and "slow down" in (js(b) or {}).get("error", "").lower(),
              f"status={s}")

        # 13: the append-only law: PUT/DELETE 405 + zero UPDATE/DELETE on
        #     draft_endorsements in the listening code
        s_put, _ = req("PUT", "/api/listen/endorse", payload={"project_slug": P_VIS_SLUG, "milestone_id": M_A})
        s_del, _ = req("DELETE", "/api/listen/endorse", payload={"project_slug": P_VIS_SLUG, "milestone_id": M_A})
        pat = re.compile(r"(UPDATE|DELETE\s+FROM)\s+draft_endorsements", re.IGNORECASE)
        hits = []
        scan_dirs = [os.path.join(APP, "lib"), os.path.join(APP, "app", "api", "listen")]
        for d in scan_dirs:
            for dirpath, _dirs, files in os.walk(d):
                for fn in files:
                    if not fn.endswith((".ts", ".tsx")):
                        continue
                    p = os.path.join(dirpath, fn)
                    try:
                        src = open(p, encoding="utf-8", errors="replace").read()
                    except OSError:
                        continue
                    if pat.search(src):
                        hits.append(os.path.relpath(p, ROOT))
        check("13 append-only: PUT/DELETE 405 + zero UPDATE/DELETE on draft_endorsements in code",
              s_put == 405 and s_del == 405 and not hits,
              f"put={s_put}, del={s_del}, hits={hits}")

        # 14: regressions: the listen API + the pages serve
        s_listen, _ = req("GET", f"/api/listen/{CF_SLUG}")
        s_page1, _ = req("GET", f"/listen/{P_VIS_SLUG}")
        s_page2, _ = req("GET", "/p/compute-fund")
        check("14 regressions: listen API 200; /listen + /p pages serve 200 (shells)",
              s_listen == 200 and s_page1 == 200 and s_page2 == 200,
              f"api={s_listen}, listen={s_page1}, p={s_page2}")

        # 15: the built-chunk literals ship (client-component affordance -
        #     DOM-level rendering is browser lane, recorded)
        chunks_dir = os.path.join(APP, ".next", "static", "chunks")
        literals = ["ENDORSE (real energy)", "top endorsed drafts (real energy first)", "sign in to endorse"]
        found = {lit: 0 for lit in literals}
        if os.path.isdir(chunks_dir):
            for dirpath, _dirs, files in os.walk(chunks_dir):
                for fn in files:
                    if not fn.endswith(".js"):
                        continue
                    try:
                        src = open(os.path.join(dirpath, fn), encoding="utf-8", errors="replace").read()
                    except OSError:
                        continue
                    for lit in literals:
                        if lit in src:
                            found[lit] += 1
        check("15 built-chunk literals ship (ENDORSE affordance + digest line + sign-in hint)",
              all(v >= 1 for v in found.values()), str(found))

        # 16: tracked DB untouched (os.stat only - never opened)
        st1 = os.stat(DB_REAL)
        after = (st1.st_size, int(st1.st_mtime))
        check("16 tracked DB untouched (size+mtime identical; never opened)", before == after,
              f"{before} -> {after}")
    finally:
        # tree-kill FIRST (step-5 harness note: zombie npm children hold handles)
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)],
                       capture_output=True, timeout=60)
        time.sleep(2)
        leftovers = []
        for p in [DB_COPY, DB_COPY + "-wal", DB_COPY + "-shm", SERVER_LOG]:
            for attempt in range(5):
                try:
                    if os.path.exists(p):
                        os.remove(p)
                except OSError:
                    time.sleep(1)
            if os.path.exists(p):
                leftovers.append(os.path.basename(p))
        print("PASS  17 cleanup: no leftovers" if not leftovers else f"FAIL  17 cleanup leftovers: {leftovers}")
        RESULTS.append(("cleanup: no leftovers", not leftovers, str(leftovers)))

    return finish()


def finish():
    npass = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"\n{npass}/{len(RESULTS)} checks passed - {'ALL PASS' if npass == len(RESULTS) else 'FAILURES PRESENT'}")
    return 0 if npass == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())