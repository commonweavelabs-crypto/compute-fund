#!/usr/bin/env python3
"""CF-S30 step 1 - the owner digest spine (spec V3-19, the Amazon-reviews
model). From-scratch build (NO sandbox precedent - the runlog recorded the
build needs the platform-pool-compute design, so GENERATION ITSELF = step 2
riding the V3-22/CF-S33 compute-rail design; this step is the SPINE: storage +
read law + owner-publish door).

Laws proven here (the family pattern):
  - milestone_digests table + columns (the schema.sql EOF append, proven
    through the real schema path - seed applies schema.sql to the copy).
  - Owner view: all digests (owner_first + published). Public view (anon /
    stranger): published ONLY - the V3-19 'shown to the OWNER first ... no
    surprise-leak' law.
  - pubproj visibility laws verbatim (unknown/hidden 404; draft owner-only).
  - The owner-publish door: honeypot -> sign-in 401 -> slug 400/404 -> OWNER
    GATE 404 existence-never-confirmed (RECORDED INTERPRETATION: the manage-
    route law, NOT the cancel 403-NAMING - digests are owner-first private
    artifacts) -> digest_id required 400 -> unknown/foreign 404 -> already-
    published 409 NAMING -> 20/hour rate counted FROM THE DIGEST SPINE ->
    write under withProjectWriteLock.
  - The publish receipt (kind 'digest', model 'owner-publish', tokens/cost 0,
    milestone-bound, token NULL - the stampDecisionReceipt shape verbatim).
  - Content immutability: the publish UPDATE flips ONLY the lifecycle columns;
    summary/themes/concerns/comment_count/model never move (a correction = a
    NEW digest row). The CF-S29 comment spine is untouched (the summary never
    replaces the thread).
  - PUT/DELETE 405 (the family structural law).
  - Regressions: comments + listen + cost-averages + milestones-runtime 200 +
    the real-corpus digest list honest-absence 200.
  - The tracked DB is os.stat-only, never opened.

Authentication: forged cf_session cookies via CF_AUTH_SECRET (the CF-S29/30
family pattern - NO token-shape class; this step mints no agent tokens).
Throwaway copy cf-verify-cfs30.db via CF_DB_PATH; dev :3149 (3100-3148 sweep:
no LISTEN); tree-kill-first cleanup.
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

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
APP = os.path.join(ROOT, "app")
DB_REAL = os.path.join(APP, "compute-fund.db")
DB_COPY = os.path.join(APP, "cf-verify-cfs30.db")
SERVER_LOG = os.path.join(ROOT, "verify-3149-s30-1.log")
ENV_LOCAL = os.path.join(APP, ".env.local")
PORT = 3149
BASE_URL = f"http://127.0.0.1:{PORT}"

# Fixture projects (generic NOT NULL fill, the s34/s35 harness pattern).
P_ID, P_SLUG, P_CAT = "prj_e2e_cfs30_p", "e2e-cfs30-p", "e2e-cat-cfs30"
PH_ID, PH_SLUG = "prj_e2e_cfs30_hidden", "e2e-cfs30-hidden"    # takedown-hidden
PD_ID, PD_SLUG = "prj_e2e_cfs30_draft", "e2e-cfs30-draft"      # draft, owner-only
PF_ID, PF_SLUG = "prj_e2e_cfs30_foreign", "e2e-cfs30-foreign"  # foreign (stranger-owned)
M1 = "msn_e2e_cfs30_m1"
M1F = "msn_e2e_cfs30_m1f"
M1D = "msn_e2e_cfs30_m1d"

U_OWNER = "u_e2e_cfs30_owner"
U_STRANGER = "u_e2e_cfs30_stranger"

# Digest fixtures.
D1 = "dgt_e2e_cfs30_d1"   # P/M1 owner_first - the happy-path publish target
D2 = "dgt_e2e_cfs30_d2"   # P/M1 published (seeded) - the 409 + public-read target
D3 = "dgt_e2e_cfs30_d3"   # P/M1 owner_first - the rate-limit target
D4 = "dgt_e2e_cfs30_d4"   # PF/M1F owner_first - the foreign-digest target
D5 = "dgt_e2e_cfs30_d5"   # PD/M1D owner_first - the draft-owner-publish target
C1 = "cmt_e2e_cfs30_c1"
C2 = "cmt_e2e_cfs30_c2"

NOW = datetime.now(timezone.utc)
RESULTS = []


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def ago(hours=0):
    return iso(NOW - timedelta(hours=hours))


def read_secret():
    """CF_AUTH_SECRET from app/.env.local if present, else the dev default. Never printed."""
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


SECRET = None


def req(method, path, token=None, payload=None, timeout=90):
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    if token:
        headers["Cookie"] = f"cf_session={token}"
    raw = json.dumps(payload) if payload is not None else None
    return http_req(method, BASE_URL + path, headers=headers, raw_body=raw, timeout=timeout)


def copy_sql(query, params=()):
    con = sqlite3.connect(DB_COPY, timeout=15)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(query, params).fetchall()]
    finally:
        con.close()


def seed(db):
    """Schema + ALL fixtures pre-start. seed applies schema.sql to the copy so
    the NEW milestone_digests table is proven through the real schema path
    (the app's startup CREATE IF NOT EXISTS is idempotent on top)."""
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("PRAGMA busy_timeout = 5000")
    # Users (pw_hash is a placeholder - the forged cf_session never verifies it).
    for uid, name in [(U_OWNER, "E2E s30 owner"), (U_STRANGER, "E2E s30 stranger")]:
        db.execute("DELETE FROM users WHERE id = ?", (uid,))
        db.execute("INSERT INTO users (id, email, pw_hash, display_name) VALUES (?, ?, ?, ?)",
                   (uid, f"{uid}@example.com", "scrypt$placeholder", name))
    # Projects: the fixture (active, owned), a hidden one, a draft one, a
    # foreign one (stranger-owned, for the foreign-digest law).
    cols = {c[1] for c in db.execute("PRAGMA table_info(projects)").fetchall()}
    cf = db.execute("SELECT owner_id FROM projects WHERE slug = 'compute-fund'").fetchone()
    assert cf is not None, "compute-fund missing from the corpus"
    for pid, slug, name, status, hidden, cfq, owner in [
        (P_ID, P_SLUG, "E2E s30 fixture", "active", None, "CFQ-2026-99981", U_OWNER),
        (PH_ID, PH_SLUG, "E2E s30 hidden", "active", ago(1), "CFQ-2026-99982", U_OWNER),
        (PD_ID, PD_SLUG, "E2E s30 draft", "draft", None, "CFQ-2026-99983", U_OWNER),
        (PF_ID, PF_SLUG, "E2E s30 foreign", "active", None, "CFQ-2026-99984", U_STRANGER),
    ]:
        db.execute("DELETE FROM projects WHERE id = ?", (pid,))
        values = {"id": pid, "cfq_id": cfq, "owner_id": owner,
                  "slug": slug, "name": name, "status": status, "category": P_CAT,
                  "hidden_at": hidden}
        for cid, cname, ctype, notnull, dflt, pk in db.execute("PRAGMA table_info(projects)").fetchall():
            if cname in values or cname not in cols:
                continue
            if notnull and not dflt and not pk:
                values[cname] = 0 if "INT" in ctype.upper() or "REAL" in ctype.upper() else "e2e placeholder"
        if "claimed" in cols:
            values["claimed"] = 1
        names = list(values)
        db.execute(f"INSERT INTO projects ({', '.join(names)}) VALUES ({', '.join('?' for _ in names)})",
                   [values[n] for n in names])
    # Milestones (spine fixtures for the digest milestone_id - no FK by design).
    for mid, proj, title in [(M1, P_ID, "e2e s30 fixture station"),
                             (M1F, PF_ID, "e2e s30 foreign station"),
                             (M1D, PD_ID, "e2e s30 draft station")]:
        db.execute("DELETE FROM milestones WHERE id = ?", (mid,))
        db.execute("INSERT INTO milestones (id, project_id, title, created_at) VALUES (?, ?, ?, ?)",
                   (mid, proj, title, "2026-12-22T00:00:00.000Z"))
    # Two comments on M1 (the CF-S29 spine - the digest's ONE SOURCE input).
    for cid, author, body in [(C1, U_OWNER, "Love the amber badge idea."),
                              (C2, U_STRANGER, "Ship it this week please.")]:
        db.execute("DELETE FROM milestone_comments WHERE id = ?", (cid,))
        db.execute("INSERT INTO milestone_comments (id, project_id, milestone_id, author_user_id, standing_snapshot, kind, reason, body, created_at)"
                   " VALUES (?, ?, ?, ?, ?, 'comment', NULL, ?, ?)",
                   (cid, P_ID, M1, author, 50 if author == U_OWNER else 0, body, ago(1)))
    # Digest fixtures.
    digests = [
        (D1, P_ID, M1, "owner_first", "The community is bullish on the amber badge; main ask = ship it this week.",
         '["badge","deadline"]', '["timeline risk"]', 2, ago(1), None, None, None),
        (D2, P_ID, M1, "published", "Seeded published digest.",
         '[]', '[]', 2, ago(2), ago(2), U_OWNER, None),
        (D3, P_ID, M1, "owner_first", "Rate-limit target digest.",
         '[]', '[]', 0, ago(0), None, None, None),
        (D4, PF_ID, M1F, "owner_first", "Foreign digest.",
         '[]', '[]', 0, ago(0), None, None, None),
        (D5, PD_ID, M1D, "owner_first", "Draft-project digest.",
         '[]', '[]', 0, ago(0), None, None, None),
    ]
    for did, proj, mid, status, summary, themes, concerns, cc, gen_at, pub_at, pub_by, pub_rcpt in digests:
        db.execute("DELETE FROM milestone_digests WHERE id = ?", (did,))
        db.execute("INSERT INTO milestone_digests (id, project_id, milestone_id, status, summary, themes, concerns, comment_count, model, cost_usd, generation_receipt_id, generated_at, published_at, published_by, publish_receipt_id)"
                   " VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'platform-digest', NULL, NULL, ?, ?, ?, ?)",
                   (did, proj, mid, status, summary, themes, concerns, cc, gen_at, pub_at, pub_by, pub_rcpt))
    db.commit()


def seed_rate_rows(db, n):
    """n extra published_by-owner rows on P (recent) - the rate-limit seed
    (counted FROM THE DIGEST SPINE, the cancel sibling precedent)."""
    for i in range(n):
        rid = f"dgt_e2e_cfs30_rate{i}"
        db.execute("DELETE FROM milestone_digests WHERE id = ?", (rid,))
        db.execute("INSERT INTO milestone_digests (id, project_id, milestone_id, status, summary, themes, concerns, comment_count, model, cost_usd, generation_receipt_id, generated_at, published_at, published_by, publish_receipt_id)"
                   " VALUES (?, ?, ?, 'published', 'Rate seed.', '[]', '[]', 0, 'platform-digest', NULL, NULL, ?, ?, ?, NULL)",
                   (rid, P_ID, M1, ago(0), ago(0), U_OWNER))
    db.commit()


def publish(token, digest_id, slug=P_SLUG, extra=None):
    payload = {"project_slug": slug, "digest_id": digest_id}
    if extra:
        payload.update(extra)
    return req("POST", "/api/digests/publish", token=token, payload=payload)


def get_digests(slug=P_SLUG, token=None):
    return req("GET", f"/api/digests/{slug}", token=token)


def main():
    global SECRET
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    real_stat_before = os.stat(DB_REAL)   # stat ONLY - never open the tracked DB
    SECRET = read_secret()
    tok_owner = token_for(U_OWNER, SECRET)
    tok_stranger = token_for(U_STRANGER, SECRET)

    shutil.copyfile(DB_REAL, DB_COPY)
    db = sqlite3.connect(DB_COPY)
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
    try:
        # 1: server up (poll the digest route - the first hit compiles it).
        up = False
        for _ in range(90):
            try:
                s, _ = http_req("GET", BASE_URL + f"/api/digests/{P_SLUG}", timeout=5)
                up = s == 200
                if up:
                    break
            except OSError:
                time.sleep(2)
        check("1 server up on :3149 (dev, CF_DB_PATH=copy)", up,
              "" if up else "no 200 from /api/digests within 180s")
        if not up:
            return 1

        # 2: the milestone_digests table + columns (the schema.sql EOF append,
        # proven through the real schema path - seed applied schema.sql).
        con = sqlite3.connect(DB_COPY)
        try:
            cols = [c[1] for c in con.execute("PRAGMA table_info(milestone_digests)").fetchall()]
        finally:
            con.close()
        expected = ["id", "project_id", "milestone_id", "status", "summary", "themes", "concerns",
                    "comment_count", "model", "cost_usd", "generation_receipt_id", "generated_at",
                    "published_at", "published_by", "publish_receipt_id"]
        check("2 milestone_digests table + 15 columns (schema.sql EOF append)",
              cols == expected, f"cols={cols}")

        # 3: owner view - all digests (D1 owner_first + D2 published + D3
        # owner_first) + field-level read-back + is_owner true.
        s, b = get_digests(token=tok_owner)
        d = js(b) or {}
        digests = d.get("digests") or []
        ids = {x.get("id") for x in digests}
        d1 = next((x for x in digests if x.get("id") == D1), {})
        check("3 owner view: all 3 digests (owner_first + published) + field-level"
              " (summary/themes/concerns/comment_count/model) + is_owner true",
              s == 200 and d.get("is_owner") is True and d.get("count") == 3
              and ids == {D1, D2, D3}
              and d1.get("status") == "owner_first"
              and d1.get("summary") == "The community is bullish on the amber badge; main ask = ship it this week."
              and d1.get("themes") == ["badge", "deadline"]
              and d1.get("concerns") == ["timeline risk"]
              and d1.get("comment_count") == 2
              and d1.get("model") == "platform-digest",
              f"http {s}, is_owner={d.get('is_owner')}, count={d.get('count')}, ids={sorted(ids)}")

        # 4: anon view - published ONLY (D2; the owner_first digests are
        # invisible - the V3-19 no-surprise-leak law).
        s, b = get_digests()
        d = js(b) or {}
        digests = d.get("digests") or []
        ids = {x.get("id") for x in digests}
        check("4 anon view: published ONLY (D2; owner_first invisible - no surprise-leak)",
              s == 200 and d.get("is_owner") is False and d.get("count") == 1 and ids == {D2},
              f"http {s}, count={d.get('count')}, ids={sorted(ids)}")

        # 5: stranger view - published ONLY.
        s, b = get_digests(token=tok_stranger)
        d = js(b) or {}
        ids = {x.get("id") for x in (d.get("digests") or [])}
        check("5 stranger view: published ONLY (D2)",
              s == 200 and d.get("is_owner") is False and ids == {D2},
              f"http {s}, ids={sorted(ids)}")

        # 6: pubproj laws - unknown 404 / hidden 404 / draft stranger 404 /
        # draft owner 200 (the comments-route family, verbatim).
        s_u, _ = get_digests(slug="e2e-cfs30-unknown")
        s_h, _ = get_digests(slug=PH_SLUG)
        s_ds, _ = get_digests(slug=PD_SLUG, token=tok_stranger)
        s_do, _ = get_digests(slug=PD_SLUG, token=tok_owner)
        check("6 pubproj laws: unknown 404 / takedown-hidden 404 / draft stranger 404"
              " / draft owner 200",
              s_u == 404 and s_h == 404 and s_ds == 404 and s_do == 200,
              f"{s_u}/{s_h}/{s_ds}/{s_do}")

        # 7: publish anon -> 401 (sign-in law).
        s, _ = publish(None, D1)
        check("7 publish anon -> 401 (sign-in law)", s == 401, f"http {s}")

        # 8: publish stranger on P -> 404 'Unknown project.' (existence never
        # confirmed - the RECORDED INTERPRETATION: the manage-route law, NOT
        # the cancel 403-NAMING).
        s, b = publish(tok_stranger, D1)
        d = js(b) or {}
        check("8 publish stranger on P -> 404 'Unknown project.' (existence never confirmed)",
              s == 404 and d.get("error") == "Unknown project.",
              f"http {s}, err={d.get('error')}")

        # 9: publish owner, unknown digest -> 404 'Unknown digest.'
        s, b = publish(tok_owner, "dgt_e2e_cfs30_nope")
        d = js(b) or {}
        check("9 publish owner, unknown digest -> 404 'Unknown digest.'",
              s == 404 and "Unknown digest" in (d.get("error") or ""),
              f"http {s}, err={d.get('error')}")

        # 10: publish owner, foreign digest D4 (on PF) -> 404 (existence never
        # confirmed).
        s, b = publish(tok_owner, D4)
        check("10 publish owner, foreign digest D4 -> 404", s == 404, f"http {s}")

        # 11: publish owner, already-published D2 -> 409 NAMING the law.
        s, b = publish(tok_owner, D2)
        d = js(b) or {}
        check("11 publish owner, already-published D2 -> 409 NAMING the owner-approval law",
              s == 409 and "already published" in (d.get("error") or ""),
              f"http {s}, err={d.get('error')}")

        # 12: happy-path publish D1 -> 200 + field-level read-back (status
        # published, published_at set, published_by owner, publish_receipt_id
        # set) + the receipt (kind digest, model owner-publish, tokens/cost 0,
        # milestone-bound, token NULL - the stampDecisionReceipt shape).
        row_before = copy_sql("SELECT * FROM milestone_digests WHERE id = ?", (D1,))[0]
        s, b = publish(tok_owner, D1)
        d = js(b) or {}
        rcpt_id = d.get("receipt_id", "")
        row = copy_sql("SELECT * FROM milestone_digests WHERE id = ?", (D1,))[0]
        rcpt = copy_sql("SELECT * FROM receipts WHERE id = ?", (rcpt_id,))
        rcpt = rcpt[0] if rcpt else {}
        check("12 publish owner D1 -> 200 + field-level read-back (published/"
              "published_at/published_by/publish_receipt_id) + receipt (kind digest,"
              " model owner-publish, tokens/cost 0, milestone-bound, token NULL)",
              s == 200 and d.get("ok") is True and d.get("status") == "published"
              and row.get("status") == "published"
              and row.get("published_at") is not None
              and row.get("published_by") == U_OWNER
              and row.get("publish_receipt_id") == rcpt_id
              and rcpt.get("kind") == "digest" and rcpt.get("model") == "owner-publish"
              and rcpt.get("tokens_in") == 0 and rcpt.get("tokens_out") == 0
              and rcpt.get("cost_usd") == 0 and rcpt.get("outcome") == "success"
              and rcpt.get("output_hash") == f"digest:{D1}:published"
              and rcpt.get("agent_token_id") is None
              and rcpt.get("milestone_id") == M1
              and rcpt.get("project_id") == P_ID,
              f"http {s}, status={row.get('status')}, receipt={rcpt.get('model')}/{rcpt.get('kind')}")

        # 13: content immutability + the comment spine untouched - the publish
        # UPDATE flips ONLY the lifecycle columns; summary/themes/concerns/
        # comment_count/model never move; milestone_comments count stays 2
        # (the summary never replaces the thread).
        comments_before = len(copy_sql("SELECT id FROM milestone_comments WHERE milestone_id = ?", (M1,)))
        check("13 content immutability (summary/themes/concerns/comment_count/model"
              " unchanged) + comment spine untouched (2 comments; summary never replaces the thread)",
              row.get("summary") == row_before.get("summary")
              and row.get("themes") == row_before.get("themes")
              and row.get("concerns") == row_before.get("concerns")
              and row.get("comment_count") == row_before.get("comment_count") == 2
              and row.get("model") == row_before.get("model")
              and len(copy_sql("SELECT id FROM milestone_comments WHERE milestone_id = ?", (M1,))) == comments_before == 2,
              f"cc={row.get('comment_count')}, comments={comments_before}")

        # 14: after publish, anon sees D1+D2 (the public read - the published
        # digest is now readable by everyone).
        s, b = get_digests()
        d = js(b) or {}
        ids = {x.get("id") for x in (d.get("digests") or [])}
        check("14 after publish: anon sees D1+D2 (the published digest is public)",
              s == 200 and d.get("count") == 2 and ids == {D1, D2},
              f"http {s}, count={d.get('count')}, ids={sorted(ids)}")

        # 15: honeypot -> 400 'Bad submission.', nothing stored (D3 still
        # owner_first, count unchanged).
        s, _ = publish(tok_owner, D3, extra={"email": "http://bot.example/spam"})
        d3 = copy_sql("SELECT status FROM milestone_digests WHERE id = ?", (D3,))[0]
        check("15 honeypot -> 400 'Bad submission.', nothing stored (D3 still owner_first)",
              s == 400 and d3.get("status") == "owner_first",
              f"http {s}, d3={d3.get('status')}")

        # 16: missing digest_id -> 400 naming the field; missing slug -> 400.
        s1, b1 = publish(tok_owner, "")
        s2, b2 = publish(tok_owner, D3, slug="")
        d1, d2 = js(b1) or {}, js(b2) or {}
        check("16 missing digest_id -> 400 naming the field; missing slug -> 400",
              s1 == 400 and "digest_id" in (d1.get("error") or "")
              and s2 == 400 and "project_slug" in (d2.get("error") or ""),
              f"{s1}/{s2}")

        # 17: draft-owner publish - the owner publishes D5 on their OWN draft
        # project -> 200 (the owner gate passes for their own draft).
        s, b = publish(tok_owner, D5, slug=PD_SLUG)
        d = js(b) or {}
        d5 = copy_sql("SELECT status FROM milestone_digests WHERE id = ?", (D5,))[0]
        check("17 draft-owner publish D5 on own draft project -> 200 (owner gate passes)",
              s == 200 and d.get("status") == "published" and d5.get("status") == "published",
              f"http {s}, d5={d5.get('status')}")

        # 18: rate limit - seed 19 more published_by-owner rows on P (the D1
        # publish makes 1; 1+19=20 >= 20) -> publish D3 -> 429 (counted FROM
        # THE DIGEST SPINE, the cancel sibling precedent; no counter table).
        con = sqlite3.connect(DB_COPY, timeout=15)
        seed_rate_rows(con, 19)
        con.close()
        s, b = publish(tok_owner, D3)
        d = js(b) or {}
        check("18 rate limit: 20 publishes in the window -> 21st (D3) 429"
              " (counted from the digest spine)",
              s == 429 and "Slow down" in (d.get("error") or ""),
              f"http {s}, err={d.get('error')}")

        # 19: PUT/DELETE 405 on both routes (the family structural law).
        s_put, _ = req("PUT", f"/api/digests/{P_SLUG}")
        s_del, _ = req("DELETE", f"/api/digests/{P_SLUG}")
        s_put2, _ = req("PUT", "/api/digests/publish")
        s_del2, _ = req("DELETE", "/api/digests/publish")
        check("19 PUT/DELETE 405 on both routes (the family structural law)",
              s_put == 405 and s_del == 405 and s_put2 == 405 and s_del2 == 405,
              f"{s_put}/{s_del}/{s_put2}/{s_del2}")

        # 20: regressions - the neighbouring surfaces stay green + the real-
        # corpus digest list honest-absence 200 (compute-fund has no digest
        # rows until generation - the V3-22 rail, step 2).
        s_c1, _ = req("GET", "/api/comments?project=compute-fund&milestone=M-01")
        s_c2, _ = req("GET", "/api/listen/compute-fund")
        s_c3, _ = req("GET", "/api/cost-averages")
        s_c4, _ = req("GET", "/api/milestones-runtime/compute-fund")
        s_c5, b5 = req("GET", "/api/digests/compute-fund")
        d5 = js(b5) or {}
        check("20 regressions: comments 200 + listen 200 + cost-averages 200"
              " + milestones-runtime 200 + real-corpus digests honest-absence 200",
              s_c1 == 200 and s_c2 == 200 and s_c3 == 200 and s_c4 == 200
              and s_c5 == 200 and d5.get("count") == 0,
              f"{s_c1}/{s_c2}/{s_c3}/{s_c4}/{s_c5} corpus_count={d5.get('count')}")

        # 21: the tracked DB is untouched (size + mtime; never opened).
        real_stat_after = os.stat(DB_REAL)
        check("21 tracked DB untouched (size + mtime identical)",
              real_stat_before.st_size == real_stat_after.st_size
              and real_stat_before.st_mtime == real_stat_after.st_mtime,
              f"{real_stat_before.st_size}->{real_stat_after.st_size} bytes")
    finally:
        # tree-kill FIRST (the step-5 harness note: zombie npm children hold
        # file handles on Windows and defeat the delete retry otherwise).
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)],
                       capture_output=True)
        # Belt-and-suspenders: also kill anything still LISTENING on the port
        # (the npm shim can re-launch the dev server outside the killed tree -
        # this step's first runs left the WAL sidecars locked because the node
        # child survived the shell-PID tree-kill).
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
        # Windows: the npm/node tree can take a few seconds to release file
        # handles on the DB copy + WAL sidecars - poll until gone (widened
        # budget; the tight 5x1s retry lost the race twice).
        time.sleep(3)
        leftovers = []
        for p in [DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal", SERVER_LOG]:
            for attempt in range(20):
                try:
                    if os.path.exists(p):
                        os.remove(p)
                    break
                except OSError:
                    time.sleep(1)
            if os.path.exists(p):
                leftovers.append(p)
        print("cleanup:", "no leftovers" if not leftovers else f"LEFTOVERS: {leftovers}")
        check("22 cleanup verified (copy + sidecars + server log deleted)", not leftovers,
              "" if not leftovers else str(leftovers))

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    total = len(RESULTS)
    fails = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{passed}/{total} checks passed - " + ("ALL PASS" if not fails else f"FAILURES: {fails}"))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())