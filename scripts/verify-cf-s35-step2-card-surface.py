"""CF-S35 BUILD STEP 2: the decision card surface (spec V3-24).

VERIFICATION script (Quinn, 2026-12-23, MAIN tree; chain-runner fast resume,
main claim 39aa1eb). Mirrors the step-1 harness infrastructure (forged
cf_session cookies via CF_AUTH_SECRET, throwaway DB copy via CF_DB_PATH,
tracked DB stat-only never opened, tree-kill-first cleanup). The build gate
(npx tsc --noEmit + npm run build) runs BEFORE this harness - check 15 scans
the BUILT chunks for the card literals (the sandbox step-5 precedent).

What this step ships (the product side):
  1. lib/decisions.ts ADDITIVE: decisionsForProject (the project-wide feed -
     the SAME visibility + lazy-window + tally laws via the shared row mapper,
     ONE SOURCE, never a second implementation) + DecisionView gains voted
     (the viewer's own vote - one batch query; false signed-out) + manageable
     (viewerIsOwner AND NOT(community AND kind !== text) - derived beside
     resolveByOwner in the SAME file).
  2. GET /api/decisions: project REQUIRED, milestone OPTIONAL (present = the
     step-1 per-milestone feed unchanged + the additive fields; absent = the
     project-wide feed; neither = 400).
  3. milestone-cards.tsx card surface: additive decision fetch (failed/absent
     = honest absence, the spend/runtime pattern) + amber PENDING DECISION
     badge + question glyph on the CLOSED summary + per-kind inline forms
     (yesno YES/NO buttons; choice pick + SUBMIT; text input + SUBMIT; the
     sign-in law surfaces the server's named 401; duplicate 409 names the
     UNIQUE law; 'your vote is recorded' state) + community tally/quorum
     display + owner manage controls (resolve/reopen, gated on the server's
     manageable flag) + resolution display (audit history).

Laws exercised (the check list below names them):
  - honest absence: a decision-free project feeds {count 0, decisions []}
  - the project-wide feed carries the step-1 visibility law verbatim:
    owner-scope decisions NEVER reach a stranger's or anon payload
  - feed shape: count == len(decisions); milestone grouping; the step-1
    DecisionView keys all present + the additive voted/manageable fields
  - voted flag: false signed-out; true only for the voter's own feed
  - manageable flag: owner true for owner-scope + community-text + platform,
    false for community yesno/choice (the vote law resolves those); false
    for anon/stranger on everything they can see
  - 400 laws: no project 400; unknown milestone 400 naming the rule;
    project-only 200
  - vote flow from the card's perspective: 200 / duplicate 409 UNIQUE /
    anon 401 sign-in law
  - owner resolve flow: owner-scope resolves with the answer + receipt;
    community yesno refused naming the vote law (the flag is a hint, the
    server law never moves)
  - text kind: community text COLLECTS answers; the owner picks at resolve
  - reopen flow: lapse twice -> not_passed; owner reopen -> pending
  - card contract: the built chunks carry the badge/form/status literals
  - insert-only votes: zero UPDATE/DELETE on decision_votes in code
  - regressions: milestones/[slug] + milestones-runtime + cost-averages 200
    (the map-lane file untouched - the feed never touches it) + the real
    corpus project feeds 200
  - the tracked DB is never touched (size + mtime identical; never opened)

Runs against a THROWAWAY copy of compute-fund.db (server pointed at it via
CF_DB_PATH). The copy (+ sidecars) and the server log are deleted at the end
(tree-kill FIRST per the step-5 harness note; retry for Windows locks).
Dev server on :3149. Usage: python scripts/verify-cf-s35-step2-card-surface.py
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
DB_COPY = os.path.join(APP, "cf-verify-cfs35s2.db")
SERVER_LOG = os.path.join(ROOT, "verify-3149-s35-2.log")
ENV_LOCAL = os.path.join(APP, ".env.local")
PORT = 3149
BASE_URL = f"http://127.0.0.1:{PORT}"

# Fixture project (generic NOT NULL fill, the s34/s35 harness pattern).
P_ID, P_SLUG, P_CAT = "prj_e2e_cfs35s2_p", "e2e-cfs35s2-p", "e2e-cat-cfs35s2"
PH_ID, PH_SLUG = "prj_e2e_cfs35s2_hidden", "e2e-cfs35s2-hidden"   # takedown-hidden
PD_ID, PD_SLUG = "prj_e2e_cfs35s2_draft", "e2e-cfs35s2-draft"    # draft, owner-only
M1 = "msn_e2e_cfs35s2_m1"
M2 = "msn_e2e_cfs35s2_m2"   # the second milestone (feed grouping)
M_PD = "msn_e2e_cfs35s2_mpd"   # the draft project's own milestone

# Users: the owner, a stranger, and the voters. Donations set the standing
# (stoneWeight = round(cents/100)): VA/VG = 10, VB..VF = 1.
U_OWNER = "u_e2e_cfs35s2_owner"
U_STRANGER = "u_e2e_cfs35s2_stranger"
VOTERS = ["u_e2e_cfs35s2_va", "u_e2e_cfs35s2_vb", "u_e2e_cfs35s2_vc",
          "u_e2e_cfs35s2_vd", "u_e2e_cfs35s2_ve", "u_e2e_cfs35s2_vf",
          "u_e2e_cfs35s2_vg"]
DONATIONS_CENTS = {VOTERS[0]: 1000, VOTERS[1]: 100, VOTERS[2]: 100, VOTERS[3]: 100,
                   VOTERS[4]: 100, VOTERS[5]: 100, VOTERS[6]: 1000}
FOLLOWERS_N = 60   # 10% = 6 -> quorum_required = max(5, 6) = 6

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
    """Schema + ALL fixtures pre-start (decisions are created via the API
    during the checks - the copy starts decision-free)."""
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("PRAGMA busy_timeout = 5000")
    # Users (pw_hash is a placeholder - the forged cf_session never verifies it).
    for uid, name in [(U_OWNER, "E2E s35s2 owner"), (U_STRANGER, "E2E s35s2 stranger")] + \
                     [(v, f"E2E s35s2 {v[-2:]}") for v in VOTERS]:
        db.execute("DELETE FROM users WHERE id = ?", (uid,))
        db.execute("INSERT INTO users (id, email, pw_hash, display_name) VALUES (?, ?, ?, ?)",
                   (uid, f"{uid}@example.com", "scrypt$placeholder", name))
    # Projects: the fixture (active, owned), a hidden one, a draft one.
    cols = {c[1] for c in db.execute("PRAGMA table_info(projects)").fetchall()}
    cf = db.execute("SELECT owner_id FROM projects WHERE slug = 'compute-fund'").fetchone()
    assert cf is not None, "compute-fund missing from the corpus"
    for pid, slug, name, status, hidden, cfq in [
        (P_ID, P_SLUG, "E2E s35s2 fixture", "active", None, "CFQ-2026-99981"),
        (PH_ID, PH_SLUG, "E2E s35s2 hidden", "active", ago(1), "CFQ-2026-99982"),
        (PD_ID, PD_SLUG, "E2E s35s2 draft", "draft", None, "CFQ-2026-99983"),
    ]:
        db.execute("DELETE FROM projects WHERE id = ?", (pid,))
        values = {"id": pid, "cfq_id": cfq, "owner_id": U_OWNER,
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
    # The milestones + donations (standing) + followers (the quorum input).
    for mid, proj, title in [(M1, P_ID, "e2e s35s2 fixture station 1"),
                             (M2, P_ID, "e2e s35s2 fixture station 2"),
                             (M_PD, PD_ID, "e2e s35s2 draft station")]:
        db.execute("DELETE FROM milestones WHERE id = ?", (mid,))
        db.execute("INSERT INTO milestones (id, project_id, title, created_at) VALUES (?, ?, ?, ?)",
                   (mid, proj, title, "2026-12-22T00:00:00.000Z"))
    db.execute("DELETE FROM donations WHERE project_id = ?", (P_ID,))
    for i, v in enumerate(VOTERS, 1):
        db.execute("INSERT INTO donations (id, user_id, project_id, amount_cents, tier, demo)"
                   " VALUES (?, ?, ?, ?, '500', 1)",
                   (f"don_e2e_cfs35s2_{i}", v, P_ID, DONATIONS_CENTS[v]))
    db.execute("DELETE FROM follows WHERE project_id = ?", (P_ID,))
    for n in range(1, FOLLOWERS_N + 1):
        db.execute("INSERT INTO follows (user_id, project_id, at) VALUES (?, ?, ?)",
                   (f"foll_e2e_cfs35s2_{n}", P_ID, ago(2)))
    db.commit()


def open_decision(token, scope, kind, question, options=None, slug=P_SLUG, milestone=M1):
    payload = {"project_slug": slug, "action": "open", "milestone_id": milestone,
               "scope": scope, "kind": kind, "question": question}
    if options is not None:
        payload["options"] = options
    return req("POST", "/api/decisions/manage", token=token, payload=payload)


def vote(token, decision_id, value, slug=P_SLUG):
    return req("POST", "/api/decisions", token=token,
               payload={"project_slug": slug, "decision_id": decision_id, "vote": value})


def manage(token, action, decision_id=None, answer=None):
    payload = {"project_slug": P_SLUG, "action": action}
    if decision_id:
        payload["decision_id"] = decision_id
    if answer is not None:
        payload["answer"] = answer
    return req("POST", "/api/decisions/manage", token=token, payload=payload)


def feed(slug=P_SLUG, milestone=None, token=None):
    q = f"/api/decisions?project={slug}"
    if milestone:
        q += f"&milestone={milestone}"
    return req("GET", q, token=token)


def feed_ids(slug=P_SLUG, token=None, milestone=None):
    s, b = feed(slug=slug, token=token, milestone=milestone)
    return s, [d["id"] for d in ((js(b) or {}).get("decisions") or [])], js(b) or {}


def feed_json(slug=P_SLUG, token=None, milestone=None):
    """The feed as (status, parsed payload)."""
    s, b = feed(slug=slug, token=token, milestone=milestone)
    return s, js(b) or {}


def by_id(payload, dec_id):
    return next((d for d in (payload.get("decisions") or []) if d["id"] == dec_id), {})


def set_window(dec_id, when_iso):
    con = sqlite3.connect(DB_COPY, timeout=15)
    con.execute("UPDATE milestone_decisions SET window_closes_at = ? WHERE id = ?", (when_iso, dec_id))
    con.commit()
    con.close()


def main():
    global SECRET
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    real_stat_before = os.stat(DB_REAL)   # stat ONLY - never open the tracked DB
    SECRET = read_secret()
    tok_owner = token_for(U_OWNER, SECRET)
    tok_stranger = token_for(U_STRANGER, SECRET)
    tok_v = {v: token_for(v, SECRET) for v in VOTERS}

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
        # 1: server up (poll the decisions feed - the first hit compiles it).
        up = False
        for _ in range(90):
            try:
                s, _ = http_req("GET", BASE_URL + f"/api/decisions?project={P_SLUG}", timeout=5)
                up = s == 200
                if up:
                    break
            except OSError:
                time.sleep(2)
        check("1 server up on :3149 (dev, CF_DB_PATH=copy)", up,
              "" if up else "no 200 from /api/decisions within 180s")
        if not up:
            return 1

        # 2: HONEST ABSENCE - a decision-free project feeds {count 0, decisions []}
        # (anon AND owner: the feed itself never invents a decision).
        s_a, b_a = feed()
        s_o, b_o = feed(token=tok_owner)
        check("2 honest absence: a decision-free project feeds {count 0, decisions []}"
              " (anon + owner - the feed never invents a decision)",
              s_a == 200 and (js(b_a) or {}).get("count") == 0
              and (js(b_a) or {}).get("decisions") == []
              and s_o == 200 and (js(b_o) or {}).get("count") == 0,
              f"anon={s_a} owner={s_o}")

        # 3: open the four fixture decisions (owner-credentialed): D1 community
        # yesno (M1), D2 owner yesno (M1), D3 community choice (M2), D4
        # community text (M2).
        d1 = (js(open_decision(tok_owner, "community", "yesno", "Adopt the amber badge law?")[1]) or {}).get("decision") or {}
        d2 = (js(open_decision(tok_owner, "owner", "yesno", "Ship the receipt chain this week?")[1]) or {}).get("decision") or {}
        d3 = (js(open_decision(tok_owner, "community", "choice", "Which badge color?", options=["red", "green", "blue"], milestone=M2)[1]) or {}).get("decision") or {}
        d4 = (js(open_decision(tok_owner, "community", "text", "New name for the badge?", milestone=M2)[1]) or {}).get("decision") or {}
        D1, D2, D3, D4 = d1.get("id", ""), d2.get("id", ""), d3.get("id", ""), d4.get("id", "")
        ok_open = all(x.startswith("dec_") for x in [D1, D2, D3, D4]) \
            and d1.get("status") == "pending" and d2.get("status") == "pending"
        check("3 open the four fixture decisions via manage (D1 community yesno M1,"
              " D2 owner yesno M1, D3 community choice M2, D4 community text M2)",
              ok_open, f"D1={D1[:12]} D2={D2[:12]} D3={D3[:12]} D4={D4[:12]}")

        # 4: the project-wide feed carries the step-1 VISIBILITY LAW verbatim:
        # owner-scope decisions NEVER reach a stranger's or anon payload;
        # community decisions are public.
        s_an, ids_an, _ = feed_ids()
        s_st, ids_st, _ = feed_ids(token=tok_stranger)
        s_ow, ids_ow, _ = feed_ids(token=tok_owner)
        s_u, _, _ = feed_ids(slug="e2e-cfs35s2-unknown")
        s_h, _, _ = feed_ids(slug=PH_SLUG)
        s_ds, _, _ = feed_ids(slug=PD_SLUG, token=tok_stranger)
        s_do, _, _ = feed_ids(slug=PD_SLUG, token=tok_owner)
        check("4 project-feed visibility law: owner-scope D2 visible to the owner"
              " ONLY (stranger + anon excluded); community D1/D3/D4 public;"
              " pubproj laws unknown 404 / hidden 404 / draft stranger 404 /"
              " draft owner 200",
              s_ow == 200 and D2 in ids_ow and D1 in ids_ow
              and s_st == 200 and D2 not in ids_st and D1 in ids_st and D3 in ids_st and D4 in ids_st
              and s_an == 200 and D2 not in ids_an and D1 in ids_an
              and s_u == 404 and s_h == 404 and s_ds == 404 and s_do == 200,
              f"owner={D2 in ids_ow} stranger={D2 in ids_st} anon={D2 in ids_an}"
              f" pubproj={s_u}/{s_h}/{s_ds}/{s_do}")

        # 5: feed shape + milestone grouping + the step-1 DecisionView keys +
        # the additive voted/manageable fields.
        s_sh, ids_sh, pay_sh = feed_ids(token=tok_owner)
        decs = pay_sh.get("decisions") or []
        m_of = {d["id"]: d.get("milestone_id") for d in decs}
        keys_ok = all({"id", "milestone_id", "scope", "question", "kind", "options", "status",
                       "resolution", "window_closes_at", "created_at", "resolved_at", "tally",
                       "voted", "manageable"} <= set(d) for d in decs)
        check("5 feed shape: count == len(decisions) == 4; milestone grouping (D1/D2 -> M1,"
              " D3/D4 -> M2); the step-1 DecisionView keys ALL present + the additive"
              " voted/manageable fields",
              s_sh == 200 and pay_sh.get("count") == len(decs) == 4 and keys_ok
              and m_of.get(D1) == M1 and m_of.get(D2) == M1
              and m_of.get(D3) == M2 and m_of.get(D4) == M2,
              f"count={pay_sh.get('count')} keys={keys_ok} grouping={m_of.get(D1)},{m_of.get(D3)}")

        # 6: the 400 laws - no project 400; unknown milestone 400 naming the
        # rule; project-only 200 (the new optional-milestone law).
        s_np, b_np = req("GET", "/api/decisions")
        s_um, b_um = feed(milestone="msn_nope")
        s_po, _ = feed()
        check("6 400 laws: no project 400 / unknown milestone 400 naming the rule /"
              " project-only 200 (the optional-milestone law)",
              s_np == 400 and s_um == 400 and "not on this project" in (b_um or "") and s_po == 200,
              f"{s_np}/{s_um}/{s_po}")

        # 7: the vote flow from the card's perspective - VA votes D1 yes (200);
        # the duplicate 409 names the UNIQUE law; anon 401 names the sign-in law.
        s_v1, _ = vote(tok_v[VOTERS[0]], D1, "yes")
        s_v2, b_v2 = vote(tok_v[VOTERS[0]], D1, "no")
        s_v3, b_v3 = vote(None, D1, "yes")
        check("7 vote flow from the card: 200 / duplicate 409 naming the UNIQUE law /"
              " anon 401 naming the sign-in law",
              s_v1 == 200 and s_v2 == 409 and "UNIQUE" in (b_v2 or "")
              and s_v3 == 401 and "Sign in" in (b_v3 or ""),
              f"{s_v1}/{s_v2}/{s_v3}")

        # 8: the voted flag - true ONLY for the voter's own feed (VA voted D1);
        # false for everyone else + false signed-out + false on decisions the
        # viewer never touched.
        _, pay_va = feed_json(token=tok_v[VOTERS[0]])
        _, pay_vb = feed_json(token=tok_v[VOTERS[1]])
        _, pay_an8 = feed_json()
        va_d1 = by_id(pay_va, D1)
        vb_d1 = by_id(pay_vb, D1)
        an_d1 = by_id(pay_an8, D1)
        va_d3 = by_id(pay_va, D3)
        check("8 voted flag: true only for the voter's own feed (VA on D1); false for"
              " VB, false signed-out (anon), false on untouched decisions (VA on D3)",
              va_d1.get("voted") is True and vb_d1.get("voted") is False
              and an_d1.get("voted") is False and va_d3.get("voted") is False,
              f"va={va_d1.get('voted')} vb={vb_d1.get('voted')} anon={an_d1.get('voted')} va_d3={va_d3.get('voted')}")

        # 9: the manageable flag - owner: true for owner-scope (D2) + community
        # text (D4), false for community yesno/choice (D1/D3 - the vote law
        # resolves those); anon/stranger: false on everything they can see.
        _, pay_ow9 = feed_json(token=tok_owner)
        _, pay_st9 = feed_json(token=tok_stranger)
        m_own = {d["id"]: d.get("manageable") for d in (pay_ow9.get("decisions") or [])}
        m_st = {d["id"]: d.get("manageable") for d in (pay_st9.get("decisions") or [])}
        check("9 manageable flag: owner true for owner-scope D2 + community text D4,"
              " false for community yesno D1 + choice D3 (the vote law resolves those);"
              " stranger false on everything visible",
              m_own.get(D2) is True and m_own.get(D4) is True
              and m_own.get(D1) is False and m_own.get(D3) is False
              and all(v is False for v in m_st.values()),
              f"owner={m_own} stranger={m_st}")

        # 10: the per-milestone feed is UNCHANGED (step-1 laws) + carries the
        # additive fields: ?milestone=M1 -> D1+D2 per the visibility law, the
        # step-1 keys present, voted/manageable present.
        s_m1o, b_m1o = feed(milestone=M1, token=tok_owner)
        s_m1s, b_m1s = feed(milestone=M1, token=tok_stranger)
        decs_m1o = (js(b_m1o) or {}).get("decisions") or []
        ids_m1o = {d["id"] for d in decs_m1o}
        ids_m1s = {d["id"] for d in ((js(b_m1s) or {}).get("decisions") or [])}
        check("10 per-milestone feed unchanged + additive: ?milestone=M1 -> D1+D2 for"
              " the owner, D1 only for the stranger (the visibility law); the step-1"
              " keys + voted/manageable all present",
              s_m1o == 200 and ids_m1o == {D1, D2} and ids_m1s == {D1}
              and all({"voted", "manageable"} <= set(d) for d in decs_m1o),
              f"owner={sorted(ids_m1o)} stranger={sorted(ids_m1s)}")

        # 11: the owner resolve flow - D2 (owner scope) resolves with the
        # owner's answer + the owner-decision receipt; the feed read-back shows
        # resolved + the resolution (the card's audit history).
        s_r, b_r = manage(tok_owner, "resolve", D2, "yes")
        rcpt = copy_sql("SELECT * FROM receipts WHERE output_hash = ?", (f"decision:{D2}:resolved",))
        rcpt = rcpt[0] if rcpt else {}
        _, pay_r = feed_json(token=tok_owner)
        d2r = by_id(pay_r, D2)
        check("11 owner resolve flow: D2 resolves with the answer (200) + the"
              " owner-decision receipt (milestone-bound); the feed read-back shows"
              " resolved + the resolution (audit history)",
              s_r == 200 and rcpt.get("model") == "owner-decision"
              and rcpt.get("milestone_id") == M1 and rcpt.get("kind") == "decision"
              and d2r.get("status") == "resolved" and d2r.get("resolution") == "yes",
              f"resolve={s_r} receipt={rcpt.get('model')} status={d2r.get('status')}")

        # 12: the server law never moves behind the flag - resolving a community
        # YESNO is refused naming the vote law even though the owner is credentialed
        # (the manageable flag is a UI hint, the law is the server's).
        s_cr, b_cr = manage(tok_owner, "resolve", D1, "yes")
        check("12 the server law never moves behind the flag: community yesno D1"
              " resolve refused (400) naming the vote law",
              s_cr == 400 and "vote law" in (b_cr or ""),
              f"{s_cr} {b_cr[:60]}")

        # 13: text kind - community text COLLECTS answers (VB + VC answer D4;
        # tally answers == 2); the owner picks at resolve time.
        s_t1, _ = vote(tok_v[VOTERS[1]], D4, "rename it")
        s_t2, _ = vote(tok_v[VOTERS[2]], D4, "keep it")
        _, pay_t = feed_json(token=tok_owner)
        d4t = by_id(pay_t, D4)
        s_t3, _ = manage(tok_owner, "resolve", D4, "rename it")
        _, pay_t2 = feed_json(token=tok_owner)
        d4t2 = by_id(pay_t2, D4)
        check("13 text kind: community text COLLECTS answers (VB + VC; tally answers 2);"
              " the owner picks at resolve (200, resolved + the resolution)",
              s_t1 == 200 and s_t2 == 200 and (d4t.get("tally") or {}).get("answers") == 2
              and d4t.get("status") == "pending" and s_t3 == 200
              and d4t2.get("status") == "resolved" and d4t2.get("resolution") == "rename it",
              f"answers={(d4t.get('tally') or {}).get('answers')} resolve={s_t3} status={d4t2.get('status')}")

        # 14: the reopen flow - D3 lapses twice (zero voters -> extend once,
        # then not_passed); the owner re-opens -> pending again (the card's
        # REOPEN control rides the manage API).
        set_window(D3, ago(2))
        feed(token=tok_owner)   # touch -> the lazy machine runs
        set_window(D3, ago(1))
        feed(token=tok_owner)
        row14 = copy_sql("SELECT * FROM milestone_decisions WHERE id = ?", (D3,))[0]
        s_ro, b_ro = manage(tok_owner, "reopen", D3)
        _, pay_ro = feed_json(token=tok_owner)
        d3ro = by_id(pay_ro, D3)
        check("14 reopen flow: D3 lapses twice -> not_passed (the lazy window machine);"
              " the owner re-opens -> pending again (window reset)",
              row14.get("status") == "not_passed" and s_ro == 200
              and d3ro.get("status") == "pending",
              f"lapsed={row14.get('status')} reopen={s_ro} now={d3ro.get('status')}")

        # 15: the card contract - the BUILT chunks carry the card literals
        # (the build gate ran before this harness; the sandbox step-5 precedent).
        chunks_dir = os.path.join(APP, ".next", "static", "chunks")
        literals = ["PENDING DECISION", "your vote is recorded", "OWNER DECISION",
                    "COMMUNITY VOTE", "PLATFORM DECISION", "SUBMIT", "RESOLVE",
                    "REOPEN", "NOT PASSED", "standing-weighted", "quorum",
                    "window closes"]
        hit_chunks = []
        if os.path.isdir(chunks_dir):
            for fn in os.listdir(chunks_dir):
                if not fn.endswith(".js"):
                    continue
                p = os.path.join(chunks_dir, fn)
                try:
                    text = open(p, encoding="utf-8", errors="replace").read()
                except OSError:
                    continue
                if any(lit in text for lit in literals):
                    hit_chunks.append(fn)
        found = set()
        for fn in hit_chunks:
            text = open(os.path.join(chunks_dir, fn), encoding="utf-8", errors="replace").read()
            for lit in literals:
                if lit in text:
                    found.add(lit)
        check("15 card contract: the built chunks carry the card literals (badge,"
              " forms, status, tally wording) - every literal found",
              os.path.isdir(chunks_dir) and found == set(literals),
              f"chunks={len(hit_chunks)} found={len(found)}/{len(literals)}"
              + ("" if found == set(literals) else f" missing={sorted(set(literals) - found)}"))

        # 16: insert-only votes - zero UPDATE/DELETE on decision_votes in the
        # code; PUT 405 on the decisions route (the structural law).
        grep_hits = []
        for root_dir in [os.path.join(APP, "lib"), os.path.join(APP, "app", "api", "decisions")]:
            for dirpath, _dirnames, filenames in os.walk(root_dir):
                for fn in filenames:
                    if not fn.endswith((".ts", ".tsx")):
                        continue
                    p = os.path.join(dirpath, fn)
                    text = open(p, encoding="utf-8").read()
                    if "UPDATE decision_votes" in text or "DELETE FROM decision_votes" in text:
                        grep_hits.append(os.path.relpath(p, APP))
        s_put, _ = http_req("PUT", BASE_URL + "/api/decisions", timeout=30)
        check("16 insert-only votes: zero UPDATE/DELETE on decision_votes in code"
              " + PUT 405 on the route (the structural law)",
              not grep_hits and s_put == 405,
              f"grep_hits={grep_hits} put={s_put}")

        # 17: regressions - the neighbouring surfaces stay green (the map-lane
        # file untouched: the feed never touches milestones/[slug]/route.ts).
        s_ms, b_ms = req("GET", "/api/milestones/compute-fund")
        s_rt, _ = req("GET", "/api/milestones-runtime/compute-fund")
        s_ca, _ = req("GET", "/api/cost-averages")
        s_cf, b_cf = feed(slug="compute-fund")
        cf_ok = s_cf == 200 and isinstance((js(b_cf) or {}).get("decisions"), list)
        check("17 regressions: milestones/[slug] 200 (the map-lane route untouched)"
              " + milestones-runtime 200 + cost-averages 200 + the real corpus"
              " project feeds 200",
              s_ms == 200 and s_rt == 200 and s_ca == 200 and cf_ok,
              f"{s_ms}/{s_rt}/{s_ca}/{s_cf}")

        # 18: the tracked DB is untouched (size + mtime; never opened).
        real_stat_after = os.stat(DB_REAL)
        check("18 tracked DB untouched (size + mtime identical)",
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
        check("19 cleanup verified (copy + sidecars + server log deleted)", not leftovers,
              "" if not leftovers else str(leftovers))

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    total = len(RESULTS)
    fails = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{passed}/{total} checks passed - " + ("ALL PASS" if not fails else f"FAILURES: {fails}"))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())