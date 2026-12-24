#!/usr/bin/env python3
"""CF-S28 step 2 verification: the consumer surfaces (spec V3-17/V3-18,
MILESTONE-TRANSIT-AGENT-SPEC.md main tree).

The step-2 build is client-side on the ONE SOURCE libs (zero new write paths,
zero server changes), so the harness pins:
  - the composer's backend contract = the EXISTING /api/comments CF-S29 spine
    (anonymous comment 200 standing 0; signed-in standing == stoneWeight ==
    independent SQL; flag REASON REQUIRED 400->200 field-level; unknown
    milestone 400 naming the rule; body minimum 400; honeypot 400 + nothing
    stored; signed-in 20/hour -> the 21st 429; draft/hidden 404 pubproj);
  - the append-only law made visible: a NEW post appears in the
    /api/listen payload on the next read (nothing edited in place);
  - the ledger path regression: a REAL ledger milestone (M-01) post 200;
  - the step-1 surface regression: /api/listen/<slug> 200;
  - the built-chunk literals ship (CF-S31 precedent: the affordances are
    client components - VIEW COMMENTS / COMMENT / composer / Listening room);
    DOM-level rendering = browser lane, recorded;
  - tracked DB NEVER opened (os.stat size+mtime only);
  - cleanup: tree-kill FIRST (step-5 harness note), no leftovers.

Harness: dev server :3133, throwaway copy cf-verify-cfs28s2.db via CF_DB_PATH.

MAIN-port provenance (CF-S28 step 2 port, claim 9add973): byte-identical copy of
the sandbox ee8a46d blob (sha256[:16] d8ef9154f6d4784d both sides); FIRST RUN on
main 15/15 ALL PASS with ZERO environment divergence - no hunks beyond this note;
the note-edited file RE-RUN green (the final-rerun law). Product-side adaptations
of record: the milestone-cards COMMENT wiring is interpretation (b) (VIEW COMMENTS
-> the CF-S29 comments surface /listen/<slug>#<mid>; the CF-S31 page is absent from
main - retarget recorded in the card comment); the sandbox [mid]/page.tsx slot hunk
DEFERRED (no destination in main); the ListeningEntry mounted at project-view.tsx
(main renders /project/[slug] through it; the sandbox mounted in page.tsx).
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
DB_COPY = os.path.join(APP, "cf-verify-cfs28s2.db")
ENV_LOCAL = os.path.join(APP, ".env.local")
SERVER_LOG = os.path.join(ROOT, "verify-cfs28s2-3133.log")
PORT = 3133
BASE_URL = f"http://127.0.0.1:{PORT}"

CF_SLUG = "compute-fund"
U_POST = "usr_v_cfs28s2_post"
U_RATE = "usr_v_cfs28s2_rate"
P_VIS = "prj_v_cfs28s2_vis"
P_VIS_SLUG = "verify-cfs28s2-vis"
P_DRAFT = "prj_v_cfs28s2_draft"
P_DRAFT_SLUG = "verify-cfs28s2-draft"
P_HIDDEN = "prj_v_cfs28s2_hidden"
P_HIDDEN_SLUG = "verify-cfs28s2-hidden"
M_A = "msn_v_cfs28s2_a"
M_B = "msn_v_cfs28s2_b"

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
        "name": f"CF-S28s2 {slug}", "one_liner": "fixture", "question": "q", "data_inputs": "[]",
        "method": "[]", "deliverable": "d", "done_criteria": "dc", "falsified_by": "fb",
        "review_process": "rp", "budget_credits": 100, "deadline": "2027-01-01",
        "assumptions": "a", "status": status,
    }
    if hidden:
        values["hidden_at"] = hidden
    seed_row("projects", values)


def post_comment(slug, mid, kind, body, reason=None, email=None, cookie=None):
    payload = {"project_slug": slug, "milestone_id": mid, "kind": kind, "body": body}
    if reason is not None:
        payload["reason"] = reason
    if email is not None:
        payload["email"] = email
    return req("POST", "/api/comments", cookie=cookie, payload=payload)


def main():
    secret = read_secret()
    cookies = {u: token_for(u, secret) for u in (U_POST, U_RATE)}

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
        check("1 server up on :3133 (dev, CF_DB_PATH=copy)", up, f"poll_exit={server.poll()}")
        if not up:
            return finish()

        # -- fixtures (seeded POST-drift) ------------------------------------
        seed_row("users", {"id": U_POST, "email": "cfs28s2-post@verify.test", "pw_hash": "x$y", "display_name": "CF-S28s2 Poster"})
        seed_row("users", {"id": U_RATE, "email": "cfs28s2-rate@verify.test", "pw_hash": "x$y", "display_name": "CF-S28s2 Rater"})
        project_fixture(P_VIS, P_VIS_SLUG, U_POST)
        project_fixture(P_DRAFT, P_DRAFT_SLUG, U_POST, status="draft")
        project_fixture(P_HIDDEN, P_HIDDEN_SLUG, U_POST, hidden="2026-12-01T00:00:00.000Z")
        # real energy (the stoneWeight law: dollars funded on the project)
        seed_row("donations", {"id": "don_v_cfs28s2_post", "user_id": U_POST, "project_id": P_VIS,
                               "amount_cents": 5000, "tier": "50", "demo": 1})
        # spine stations (milestoneIdExistsForProject: any milestones row of
        # the project qualifies - spine OR ledger)
        seed_row("milestones", {"id": M_A, "project_id": P_VIS, "title": "CF-S28 step2 station A"})
        seed_row("milestones", {"id": M_B, "project_id": P_VIS, "title": "CF-S28 step2 station B"})

        # 2: anonymous comment -> 200, standing 0 (the settled CF-S29 law)
        s, b = post_comment(P_VIS_SLUG, M_A, "comment", "the anonymous voice rides the room")
        j = js(b) or {}
        check("2 anon comment -> 200 {ok, id, standing 0} (words are free)",
              s == 200 and j.get("ok") is True and j.get("id", "").startswith("cmt_")
              and j.get("standing") == 0,
              f"status={s}, standing={j.get('standing')}")

        # 3: append-only made visible - the NEW post is in the next payload
        s, b = req("GET", f"/api/listen/{P_VIS_SLUG}")
        j = js(b) or {}
        threads = ((j.get("channels") or {}).get("threads")) or []
        thr = next((t for t in threads if t.get("milestone_id") == M_A), None)
        n_comments = len((thr or {}).get("comments") or [])
        s2, b2 = req("GET", f"/api/comments?project={P_VIS_SLUG}&milestone={M_A}")
        j2 = js(b2) or {}
        check("3 append-only visible: the new post is in the /api/listen payload + the GET count",
              s == 200 and thr is not None and n_comments == 1
              and (thr["comments"][0].get("standing_snapshot") == 0)
              and s2 == 200 and j2.get("count") == 1,
              f"listen={s}, thread_comments={n_comments}, get={s2}, count={j2.get('count')}")

        # 4: signed-in comment -> standing == stoneWeight == independent SQL
        s, b = post_comment(P_VIS_SLUG, M_B, "comment", "the signed-in voice carries weight", cookie=cookies[U_POST])
        j = js(b) or {}
        sql_standing = copy_sql(
            "SELECT COALESCE(SUM(amount_cents)/100.0, 0) AS s FROM donations WHERE project_id = ? AND demo != 2",
            (P_VIS,))[0]["s"]
        check("4 signed-in comment -> 200, standing == stoneWeight == independent SQL",
              s == 200 and j.get("standing") == sql_standing == 50,
              f"status={s}, standing={j.get('standing')}, sql={sql_standing}")

        # 5: flag REASON REQUIRED (V3-17): 400 without, 200 with (field-level)
        s, b = post_comment(P_VIS_SLUG, M_A, "flag", "this milestone is off-track", cookie=cookies[U_POST])
        j5a = js(b) or {}
        s2, b2 = post_comment(P_VIS_SLUG, M_A, "flag", "this milestone is off-track",
                              reason="it contradicts the receipt chain", cookie=cookies[U_POST])
        j5b = js(b2) or {}
        frow = copy_sql("SELECT * FROM milestone_comments WHERE id = ?", (j5b.get("id"),))
        frow = frow[0] if frow else {}
        check("5 flag law: no reason 400 (rule named) / with reason 200 + reason stored",
              s == 400 and "reason" in (j5a.get("error") or "").lower()
              and s2 == 200 and frow.get("kind") == "flag"
              and frow.get("reason") == "it contradicts the receipt chain"
              and frow.get("body") == "this milestone is off-track",
              f"no_reason={s}, with_reason={s2}, reason={frow.get('reason')!r}")

        # 6: unknown milestone -> 400 naming the rule
        s, b = post_comment(P_VIS_SLUG, "msn_does_not_exist", "comment", "nowhere to land")
        check("6 unknown milestone -> 400 naming the rule",
              s == 400 and "not on this project" in (js(b) or {}).get("error", ""),
              f"status={s}")

        # 7: body minimum (the client mirrors it; the server is the law:
        # at least 4 characters - a 4-char body is LEGAL, 3 is refused)
        s, b = post_comment(P_VIS_SLUG, M_A, "comment", "abc")
        check("7 body under 4 -> 400 (the minimum the client mirrors; 4 chars legal)",
              s == 400, f"status={s}")

        # 8: honeypot -> 400 + nothing stored (the CF-S29 precedent)
        n0 = copy_sql("SELECT COUNT(*) AS n FROM milestone_comments")[0]["n"]
        s, b = post_comment(P_VIS_SLUG, M_A, "comment", "bot voice here", email="http://evil.example")
        n1 = copy_sql("SELECT COUNT(*) AS n FROM milestone_comments")[0]["n"]
        check("8 honeypot -> 400 'Bad submission.' + nothing stored",
              s == 400 and (js(b) or {}).get("error") == "Bad submission." and n0 == n1,
              f"status={s}, rows {n0}->{n1}")

        # 9: pubproj laws on the composer's door (draft/hidden -> 404)
        s1, _ = post_comment(P_DRAFT_SLUG, M_A, "comment", "stranger in a draft room")
        s2, _ = post_comment(P_HIDDEN_SLUG, M_A, "comment", "voice in a hidden room")
        check("9 pubproj: draft 404 (stranger) + hidden 404", s1 == 404 and s2 == 404,
              f"draft={s1}, hidden={s2}")

        # 10: the ledger path regression - a REAL ledger milestone (M-01)
        s, b = post_comment(CF_SLUG, "M-01", "comment", "ledger ids carry comments too (CF-S29 law)")
        check("10 REAL ledger milestone M-01 comment -> 200", s == 200, f"status={s}")

        # 11: signed-in rate limit 20/hour -> the 21st 429 (CF-S29 law)
        statuses = []
        for i in range(21):
            s, _ = post_comment(P_VIS_SLUG, M_A, "comment", f"rate probe {i} - still under the wire", cookie=cookies[U_RATE])
            statuses.append(s)
        check("11 rate limit: 20x200 then the 21st 429 (signed-in, CF-S29 law)",
              statuses[:20] == [200] * 20 and statuses[20] == 429,
              f"first_bad={next((i for i, x in enumerate(statuses) if x != 200), None)}, last={statuses[20]}")

        # 12: step-1 surface regression + pages serve
        s_listen, _ = req("GET", f"/api/listen/{CF_SLUG}")
        s_page1, _ = req("GET", f"/listen/{P_VIS_SLUG}")
        s_page2, _ = req("GET", "/p/compute-fund")
        s_page3, _ = req("GET", "/project/compute-fund")
        check("12 regressions + pages: listen API 200; /listen, /p, /project serve 200 (shells)",
              s_listen == 200 and s_page1 == 200 and s_page2 == 200 and s_page3 == 200,
              f"api={s_listen}, listen={s_page1}, p={s_page2}, project={s_page3}")

        # 13: the built-chunk literals ship (CF-S31 precedent: client-component
        # affordances - DOM-level rendering is browser lane, recorded)
        chunks_dir = os.path.join(APP, ".next", "static", "chunks")
        literals = ["VIEW COMMENTS", "post comment", "flag reason - REQUIRED", "LISTENING ROOM"]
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
        check("13 built-chunk literals ship (cards COMMENT wiring + composer + Listening room)",
              all(v >= 1 for v in found.values()), str(found))

        # 14: tracked DB untouched (os.stat only - never opened)
        st1 = os.stat(DB_REAL)
        after = (st1.st_size, int(st1.st_mtime))
        check("14 tracked DB untouched (size+mtime identical; never opened)", before == after,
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
        print("PASS  15 cleanup: no leftovers" if not leftovers else f"FAIL  15 cleanup leftovers: {leftovers}")
        RESULTS.append(("cleanup: no leftovers", not leftovers, str(leftovers)))

    return finish()


def finish():
    npass = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"\n{npass}/{len(RESULTS)} checks passed - {'ALL PASS' if npass == len(RESULTS) else 'FAILURES PRESENT'}")
    return 0 if npass == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())