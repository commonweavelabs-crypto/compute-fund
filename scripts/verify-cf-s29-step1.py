#!/usr/bin/env python3
"""CF-S29 step 1 verification: the comments spine (spec V3-19, main tree).

Laws pinned on a THROWAWAY COPY of the tracked DB (CF_DB_PATH):
  - schema drift: milestone_comments lands on the first app open;
  - anonymous post (report-page precedent) -> standing 0;
  - signed-in post -> standing snapshot == the stoneWeight trust-ladder law
    (dollars funded at post time) == independent SQL;
  - flag-reason law at BOTH levels: route 400 AND the DB CHECK (a direct
    reason-less flag INSERT is structurally impossible);
  - unknown/hidden project 404 + draft-private-to-strangers (pubproj laws);
  - unknown milestone 400 naming the rule (spine OR ledger existence);
  - real ledger milestone (compute-fund) + a seeded spine milestone;
  - public read: order + author names + standing payload;
  - NO-EDIT law: PUT/DELETE 405 + no UPDATE/DELETE statement anywhere in the
    spine code (DB triggers are CF-S22's job - this is the code-level proof);
  - honeypot fake-fail (report pattern) + signed-in hourly rate limit 429;
  - owner feed: owner-only content, newest first, since-filter, 401 anon;
  - regressions: /api/milestones/<slug> 200;
  - tracked DB NEVER opened (os.stat size+mtime only - the step-6 lesson);
  - cleanup: tree-kill FIRST (step-5 harness note), no leftovers.

Harness: dev server :3123, throwaway copy cf-verify-cfs29.db via CF_DB_PATH.

MAIN-port provenance (recorded hunk a): ported from the sandbox a1ae59e blob
byte-identical (sha256[:16] ee3a7a400c9a495c both sides); post-copy edits are the
recorded hunks only - this note + any first-run environment divergence (asserted,
never assumed; recorded in the build commit).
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
DB_COPY = os.path.join(APP, "cf-verify-cfs29.db")
ENV_LOCAL = os.path.join(APP, ".env.local")
SERVER_LOG = os.path.join(ROOT, "verify-cfs29-3123.log")
LEDGER = os.path.join(ROOT, "docs", "MILESTONES.md")
PORT = 3123
BASE_URL = f"http://127.0.0.1:{PORT}"

CF_ID = "prj_ac5a064f8f644b5d"          # compute-fund (real corpus row)
CF_SLUG = "compute-fund"
FIX_ID = "prj_v_cfs29_fix"              # fixture project (seeded directly)
FIX_SLUG = "verify-cfs29-fix"
U_OWNER = "usr_v_cfs29_owner"
U_PATRON = "usr_v_cfs29_patron"
U_OTHER = "usr_v_cfs29_other"
U_RL = "usr_v_cfs29_rl"
MSN_SPINE = "msn_v_cfs29_1"             # seeded spine milestone on the fixture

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
    except ValueError:
        return None


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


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


def ledger_first_id():
    """A REAL ledger milestone id from the tracked ledger file (the corpus)."""
    text = open(LEDGER, encoding="utf-8").read()
    for line in text.splitlines():
        m = re.match(r"^\|\s*([A-Z]+-\d+)\s*\|", line)
        if m:
            return m.group(1)
    return None


def main():
    secret = read_secret()
    cookies = {u: token_for(u, secret) for u in (U_OWNER, U_PATRON, U_OTHER, U_RL)}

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
        code = 0
        deadline = time.time() + 180
        while time.time() < deadline:
            code, _ = http_req("GET", BASE_URL + "/api/comments?project=compute-fund&milestone=CF-S13", timeout=10)
            if code in (200, 400, 404):
                up = True
                break
            time.sleep(2)
        check("1 server up on :3123 (dev, CF_DB_PATH=copy)", up, f"code={code}")
        if not up:
            return 1

        # 2: drift - the table exists on the copy after first open
        tbl = copy_sql("SELECT name FROM sqlite_master WHERE type='table' AND name='milestone_comments'")
        check("2 schema drift: milestone_comments created on first open", len(tbl) == 1)

        # -- seed fixtures POST-drift (the step-2 harness note) --------------
        con = sqlite3.connect(DB_COPY, timeout=15)
        for uid, name in [(U_OWNER, "Verify CFS29 Owner"), (U_PATRON, "Verify CFS29 Patron"),
                          (U_OTHER, "Verify CFS29 Other"), (U_RL, "Verify CFS29 RL")]:
            con.execute("INSERT OR IGNORE INTO users (id, email, pw_hash, display_name) VALUES (?,?,?,?)",
                        (uid, uid + "@verify.invalid", "x", name))
        con.execute(
            """INSERT OR IGNORE INTO projects
                 (id, cfq_id, owner_id, slug, name, one_liner, question, data_inputs, method,
                  deliverable, done_criteria, falsified_by, review_process, budget_credits,
                  deadline, assumptions, status)
               SELECT ?, 'CFQ-V-CFS29', ?, ?, name, one_liner, question, data_inputs, method,
                      deliverable, done_criteria, falsified_by, review_process, budget_credits,
                      deadline, assumptions, 'active'
               FROM projects WHERE id = ?""",
            (FIX_ID, U_OWNER, FIX_SLUG, CF_ID))
        con.execute("INSERT OR IGNORE INTO donations (id, user_id, project_id, amount_cents, tier, demo) VALUES (?,?,?,?,?,?)",
                    ("don_v_cfs29_1", U_PATRON, FIX_ID, 1200, "25", 1))
        con.execute("INSERT OR IGNORE INTO milestones (id, project_id, title, intent, question_list, budget_claimed, done_criteria, created_at) VALUES (?,?,?,?,?,?,?,?)",
                    (MSN_SPINE, FIX_ID, "Verify CFS29 spine milestone", "", "[]", 0, "", now_iso()))
        con.commit()
        con.close()

        # compute-fund must carry a roadmap_source ledger for the ledger law
        rs = copy_sql("SELECT roadmap_source FROM projects WHERE id = ?", (CF_ID,))
        ledger_id = ledger_first_id()
        check("3 corpus: compute-fund carries roadmap_source + a real ledger id",
              bool(rs and rs[0]["roadmap_source"]) and bool(ledger_id),
              f"roadmap_source={'set' if rs and rs[0]['roadmap_source'] else 'NULL'}, id={ledger_id}")

        FIX = f"?project={FIX_SLUG}&milestone={MSN_SPINE}"

        # 4: anonymous post (report-page precedent) -> standing 0
        time.sleep(0.05)
        s, b = req("POST", "/api/comments", payload={
            "project_slug": FIX_SLUG, "milestone_id": MSN_SPINE,
            "kind": "comment", "body": "Anonymous voice - the report-page precedent.",
        })
        j = js(b) or {}
        anon_ok = s == 200 and j.get("ok") and j.get("standing") == 0
        row = copy_sql("SELECT author_user_id, standing_snapshot, kind FROM milestone_comments WHERE id = ?", (j.get("id", ""),))
        check("4 anonymous post -> 200, standing 0, author NULL",
              anon_ok and bool(row) and row[0]["author_user_id"] is None and row[0]["standing_snapshot"] == 0,
              f"status={s}, standing={j.get('standing')}")

        # 5: patron post -> standing == stoneWeight == independent SQL
        time.sleep(0.05)
        s, b = req("POST", "/api/comments", cookie=cookies[U_PATRON], payload={
            "project_slug": FIX_SLUG, "milestone_id": MSN_SPINE,
            "kind": "comment", "body": "Patron comment - weight is earned.",
        })
        j = js(b) or {}
        inde = copy_sql("SELECT COALESCE(SUM(amount_cents),0) AS c FROM donations WHERE user_id=? AND project_id=? AND demo != 2",
                        (U_PATRON, FIX_ID))
        expect_standing = round((inde[0]["c"] or 0) / 100.0) if inde else 0
        check("5 patron post -> standing snapshot == stoneWeight == independent SQL",
              s == 200 and j.get("standing") == expect_standing,
              f"status={s}, standing={j.get('standing')}, expected={expect_standing}")

        # 6: signed-in user with no donations -> standing 0
        s, b = req("POST", "/api/comments", cookie=cookies[U_OTHER], payload={
            "project_slug": FIX_SLUG, "milestone_id": MSN_SPINE,
            "kind": "comment", "body": "No donations - standing honestly zero.",
        })
        j = js(b) or {}
        check("6 signed-in zero-patron post -> standing 0", s == 200 and j.get("standing") == 0, f"status={s}")

        # 7: flag without reason -> 400, nothing stored
        n0 = copy_sql("SELECT COUNT(*) AS n FROM milestone_comments")[0]["n"]
        s, b = req("POST", "/api/comments", cookie=cookies[U_OTHER], payload={
            "project_slug": FIX_SLUG, "milestone_id": MSN_SPINE, "kind": "flag", "body": "This is wrong.",
        })
        n1 = copy_sql("SELECT COUNT(*) AS n FROM milestone_comments")[0]["n"]
        check("7 flag without reason -> 400, nothing stored", s == 400 and n0 == n1, f"status={s}, rows {n0}->{n1}")

        # 8: flag with reason -> 200, reason stored
        s, b = req("POST", "/api/comments", cookie=cookies[U_OTHER], payload={
            "project_slug": FIX_SLUG, "milestone_id": MSN_SPINE, "kind": "flag",
            "body": "Flagging: the deliverable missed the criterion.",
            "reason": "Done-criteria item 2 not met by the proof.",
        })
        j = js(b) or {}
        frow = copy_sql("SELECT reason, kind FROM milestone_comments WHERE id = ?", (j.get("id", ""),))
        check("8 flag with reason -> 200, reason stored", s == 200 and bool(frow) and bool(frow[0]["reason"]), f"status={s}")

        # 9: DB-level flag-reason law: a reason-less flag INSERT is impossible
        integrity = False
        con = sqlite3.connect(DB_COPY, timeout=15)
        try:
            con.execute("INSERT INTO milestone_comments (id, project_id, milestone_id, standing_snapshot, kind, body, created_at) VALUES (?,?,?,?,?,?,?)",
                        ("cmt_v_cfs29_bad", FIX_ID, MSN_SPINE, 0, "flag", "no reason", now_iso()))
            con.commit()
        except sqlite3.IntegrityError:
            integrity = True
        finally:
            con.close()
        check("9 DB CHECK: a reason-less flag row is structurally impossible", integrity)

        # 10: invalid kind -> 400; short body -> 400
        s1, _ = req("POST", "/api/comments", cookie=cookies[U_OTHER], payload={
            "project_slug": FIX_SLUG, "milestone_id": MSN_SPINE, "kind": "shout", "body": "Invalid kind here."})
        s2, _ = req("POST", "/api/comments", cookie=cookies[U_OTHER], payload={
            "project_slug": FIX_SLUG, "milestone_id": MSN_SPINE, "kind": "comment", "body": "x"})
        check("10 invalid kind 400 + short body 400", s1 == 400 and s2 == 400, f"{s1}/{s2}")

        # 11: unknown project -> 404 (POST + GET)
        s1, _ = req("POST", "/api/comments", payload={
            "project_slug": "no-such-project", "milestone_id": MSN_SPINE, "kind": "comment", "body": "Ghost project."})
        s2, _ = req("GET", "/api/comments?project=no-such-project&milestone=" + MSN_SPINE)
        check("11 unknown project -> 404 on POST + GET", s1 == 404 and s2 == 404, f"{s1}/{s2}")

        # 12: hidden project -> 404 (pubproj law), then reset
        con = sqlite3.connect(DB_COPY, timeout=15)
        con.execute("UPDATE projects SET hidden_at = ? WHERE id = ?", (now_iso(), FIX_ID))
        con.commit()
        con.close()
        s1, _ = req("POST", "/api/comments", cookie=cookies[U_OWNER], payload={
            "project_slug": FIX_SLUG, "milestone_id": MSN_SPINE, "kind": "comment", "body": "Hidden project probe."})
        con = sqlite3.connect(DB_COPY, timeout=15)
        con.execute("UPDATE projects SET hidden_at = NULL WHERE id = ?", (FIX_ID,))
        con.commit()
        con.close()
        check("12 takedown-hidden project -> 404", s1 == 404, f"status={s1}")

        # 13: draft private to strangers, owner allowed
        con = sqlite3.connect(DB_COPY, timeout=15)
        con.execute("UPDATE projects SET status = 'draft' WHERE id = ?", (FIX_ID,))
        con.commit()
        con.close()
        s_stranger, _ = req("POST", "/api/comments", cookie=cookies[U_OTHER], payload={
            "project_slug": FIX_SLUG, "milestone_id": MSN_SPINE, "kind": "comment", "body": "Stranger on a draft."})
        s_anon, _ = req("POST", "/api/comments", payload={
            "project_slug": FIX_SLUG, "milestone_id": MSN_SPINE, "kind": "comment", "body": "Anonymous on a draft."})
        s_owner, _ = req("POST", "/api/comments", cookie=cookies[U_OWNER], payload={
            "project_slug": FIX_SLUG, "milestone_id": MSN_SPINE, "kind": "comment", "body": "Owner on own draft."})
        con = sqlite3.connect(DB_COPY, timeout=15)
        con.execute("UPDATE projects SET status = 'active' WHERE id = ?", (FIX_ID,))
        con.commit()
        con.close()
        check("13 draft: stranger + anon 404, owner 200",
              s_stranger == 404 and s_anon == 404 and s_owner == 200, f"{s_stranger}/{s_anon}/{s_owner}")

        # 14: unknown milestone -> 400 naming the rule (POST + GET)
        s1, b1 = req("POST", "/api/comments", cookie=cookies[U_OTHER], payload={
            "project_slug": FIX_SLUG, "milestone_id": "msn_does_not_exist", "kind": "comment", "body": "Ghost milestone."})
        s2, b2 = req("GET", f"/api/comments?project={FIX_SLUG}&milestone=msn_does_not_exist")
        named = s1 == 400 and "not on this project" in b1 and s2 == 400
        check("14 unknown milestone -> 400 naming the rule (both methods)", named, f"{s1}/{s2}")

        # 15: REAL ledger milestone on compute-fund -> 200
        if ledger_id:
            s, b = req("POST", "/api/comments", cookie=cookies[U_OTHER], payload={
                "project_slug": CF_SLUG, "milestone_id": ledger_id, "kind": "comment",
                "body": f"Real ledger milestone {ledger_id} receives a real comment."})
            check("15 real ledger milestone post -> 200", s == 200, f"status={s}, id={ledger_id}")
        else:
            check("15 real ledger milestone post -> 200", False, "no ledger id found")

        # 16: public read - order, author names, standing payload
        s, b = req("GET", "/api/comments" + FIX)
        j = js(b) or {}
        comments = j.get("comments", [])
        times = [c["created_at"] for c in comments]
        anon_row = next((c for c in comments if c["author_user_id"] is None), None)
        patron_row = next((c for c in comments if c["author_name"] == "Verify CFS29 Patron"), None)
        check("16 public read: oldest-first order + anon name null + patron name/standing served",
              s == 200 and times == sorted(times) and anon_row is not None
              and patron_row is not None and patron_row["standing_snapshot"] == expect_standing,
              f"status={s}, count={len(comments)}")

        # 17: GET missing params -> 400
        s, _ = req("GET", "/api/comments?project=" + FIX_SLUG)
        check("17 GET without milestone -> 400", s == 400, f"status={s}")

        # 18: no-edit law: PUT/DELETE 405 + no UPDATE/DELETE statement in code
        s_put, _ = req("PUT", "/api/comments", payload={"id": "x"})
        s_del, _ = req("DELETE", "/api/comments", payload={"id": "x"})
        code_files = [
            os.path.join(APP, "lib", "comments.ts"),
            os.path.join(APP, "app", "api", "comments", "route.ts"),
            os.path.join(APP, "app", "api", "comments", "feed", "route.ts"),
        ]
        dirty = []
        for f in code_files:
            t = open(f, encoding="utf-8").read().upper()
            if "UPDATE MILESTONE_COMMENTS" in t or "DELETE FROM MILESTONE_COMMENTS" in t:
                dirty.append(os.path.basename(f))
        check("18 no-edit law: PUT/DELETE 405 + zero UPDATE/DELETE in spine code",
              s_put == 405 and s_del == 405 and not dirty, f"{s_put}/{s_del}, dirty={dirty}")

        # 19: honeypot -> fake-fail, nothing stored
        n0 = copy_sql("SELECT COUNT(*) AS n FROM milestone_comments")[0]["n"]
        s, b = req("POST", "/api/comments", payload={
            "project_slug": FIX_SLUG, "milestone_id": MSN_SPINE, "kind": "comment",
            "body": "Honeypot submission with a link.", "email": "http://spam.example"})
        n1 = copy_sql("SELECT COUNT(*) AS n FROM milestone_comments")[0]["n"]
        check("19 honeypot -> 400, nothing stored", s == 400 and n0 == n1, f"status={s}, rows {n0}->{n1}")

        # 20: rate limit: dedicated user, 20 OK then 429
        statuses = []
        for i in range(21):
            s, _ = req("POST", "/api/comments", cookie=cookies[U_RL], payload={
                "project_slug": FIX_SLUG, "milestone_id": MSN_SPINE,
                "kind": "comment", "body": f"Rate-limit probe line {i}."})
            statuses.append(s)
        ok_run = statuses[:20] == [200] * 20
        check("20 hourly rate limit: 20 OK then 429", ok_run and statuses[20] == 429,
              f"last={statuses[20]}, oks={sum(1 for x in statuses[:20] if x == 200)}")

        # 21: owner feed laws
        s, b = req("GET", "/api/comments/feed", cookie=cookies[U_OWNER])
        j = js(b) or {}
        items = j.get("items", [])
        feed_times = [i["created_at"] for i in items]
        check("21a owner feed: 200, own-project items only, newest first",
              s == 200 and items and all(i["project_slug"] == FIX_SLUG for i in items)
              and feed_times == sorted(feed_times, reverse=True),
              f"status={s}, count={len(items)}")
        s, b = req("GET", "/api/comments/feed?since=" + now_iso(), cookie=cookies[U_OWNER])
        j = js(b) or {}
        check("21b feed since=now -> empty (filter honest)", s == 200 and j.get("count") == 0, f"status={s}")
        s2, b2 = req("GET", "/api/comments/feed", cookie=cookies[U_OTHER])
        check("21c signed-in stranger feed -> 200 empty (owns nothing)",
              s2 == 200 and (js(b2) or {}).get("count") == 0, f"status={s2}")
        s3, _ = req("GET", "/api/comments/feed")
        check("21d anon feed -> 401", s3 == 401, f"status={s3}")

        # 22: regression: the transit-milestones route still serves
        s, _ = req("GET", "/api/milestones/" + CF_SLUG)
        check("22 regression: /api/milestones/<slug> 200", s == 200, f"status={s}")

        # 23: tracked DB untouched (os.stat only - never opened)
        st1 = os.stat(DB_REAL)
        after = (st1.st_size, int(st1.st_mtime))
        check("23 tracked DB untouched (size+mtime identical; never opened)", before == after,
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
        print("PASS  24 cleanup: no leftovers" if not leftovers else f"FAIL  24 cleanup leftovers: {leftovers}")
        RESULTS.append(("cleanup: no leftovers", not leftovers, str(leftovers)))

    npass = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"\n{npass}/{len(RESULTS)} checks passed - {'ALL PASS' if npass == len(RESULTS) else 'FAILURES PRESENT'}")
    return 0 if npass == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())