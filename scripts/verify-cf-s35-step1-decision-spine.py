"""CF-S35 BUILD STEP 1: the decision spine (spec V3-24 + V3-24.1).

VERIFICATION script (Quinn, 2026-12-23, MAIN port of the proven sandbox harness
compute-fund-quinn ea031bc, sandbox claim 44c45f6; chain-runner fast resume, main
claim 73f291b). Differs from the sandbox blob ONLY by (a) this MAIN-port provenance
note and (b) the check-17 regression-surface adaptation - ORIGINALLY 'comments +
listen are CF-S29-family surfaces ABSENT from main: the sandbox asserts 200
because CF-S29 is built there; main's honest state is 404'; the CF-S29 step 1
port (BUILD STEP 1, this tree) makes comments LIVE, so the BY-DESIGN update
asserts comments 200 + listen still 404 (CF-S28 unported) - asserted, never
assumed; the docstring laws-list line updated to match. SECOND BY-DESIGN
update (CF-S28 step 1 port, this tree): /api/listen/[slug] is now LIVE, so
check 17 asserts listen 200 - asserted, never assumed; the laws-list line
updated to match. NO token-shape
class here (this harness authenticates with forged cf_session cookies via
CF_AUTH_SECRET, not cfa_ bearer tokens). Gui's row text: 'DECISION CARDS: pending-decision
state + inline forms + agent ask_decision'; the spec of record's STATUS line
(V3-24.1, main c2e84d1): 'the decision card itself is CF-S35 - NOT YET BUILT
... CF-S35 is next in the chain'. This step ships the SPINE: tables + laws +
API + receipts (the card surface is step 2, the ask_decision verb is step 3).

What shipped:
  1. schema.sql: milestone_decisions (dec_+uuid; scope/kind/status CHECKs;
     window_closes_at + window_extensions) + decision_votes (vot_+uuid;
     UNIQUE(decision_id, user_id); standing_snapshot at vote time; INSERT-ONLY).
  2. lib/decisions.ts ONE SOURCE: openDecision/castVote/resolveByOwner/
     reopenDecision + evaluateDecision (the lazy window machine) + THE VOTE
     LAW (V3-24.1): quorum = max(5 voters, 10% of followers); approval =
     MORE THAN 50% of STANDING-WEIGHTED votes (strict majority, never a
     50%-tie); weights = the stoneWeight standing ladder, never
     dollar-for-dollar; below quorum the window extends once; no quorum ever
     -> not_passed; the owner can re-open.
  3. Routes: GET/POST /api/decisions (pubproj laws; visibility: owner-scope
     NEVER visible to non-owners; sign-in law on votes) + POST
     /api/decisions/manage (owner-credentialed open|resolve|reopen).
  4. Receipts: every mutation stamps a receipt (opened/resolved/not_passed/
     reopened - kind 'decision', cost/tokens 0, milestone-bound, honest model
     stamps). Votes are signals: NO receipt (the endorsement precedent).

Laws exercised (the check list below names them):
  - open laws: owner-credentialed (anon 401, stranger 404); unknown milestone
    400 naming the rule; bad kind/options/question 400
  - visibility law: owner-scope decisions invisible to strangers AND anon;
    community decisions public
  - vote laws: anon 401 (sign-in); owner-scope vote refused naming the scope
    law; one vote per person (409 naming the UNIQUE law); standing snapshot
    == stoneWeight == independent donations SQL
  - quorum law: 5 voters < 6 required (60 followers -> 10% = 6, the LARGER)
    -> pending; the 6th voter meets quorum
  - strict majority, standing-weighted NOT count-weighted: yes 12 vs no 3 by
    weight (3/6 by COUNT - a count-majority implementation diverges) -> the
    heavy voter's side passes; resolves EARLY (window still open)
  - window machine: lapse below quorum extends ONCE (+24h); second lapse ->
    not_passed (failure receipt); tie with quorum met -> not_passed (a tie is
    not a strict majority)
  - re-open law: not_passed -> pending, window reset, resolution cleared,
    reopened receipt; reopening a pending/resolved decision refused
  - owner resolve: owner-scope resolves with the owner's answer (receipt);
    community yesno/choice refused naming the vote law; community TEXT the
    owner picks (recorded interpretation (c))
  - choice kind: the winning option needs >50% of cast weight
  - insert-only votes: zero UPDATE/DELETE on decision_votes in code; PUT/
    DELETE 405 on the routes
  - pubproj laws: unknown 404 / hidden 404 / draft stranger 404 / owner 200
  - regressions: comments 200 (the CF-S29 step 1 port makes the spine live on
    main) + cost-averages + milestones-runtime 200 + listen 200 (the CF-S28
    step 1 port makes the listening space live - asserted, never assumed;
    the BY-DESIGN law update of check 17, second update)
  - the tracked DB is never touched (size + mtime identical; never opened)

Runs against a THROWAWAY copy of compute-fund.db (server pointed at it via
CF_DB_PATH). The copy (+ sidecars) and the server log are deleted at the end
(tree-kill FIRST per the step-5 harness note; retry for Windows locks).
Dev server on :3145. Usage: python scripts/verify-cf-s35-step1-decision-spine.py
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
DB_COPY = os.path.join(APP, "cf-verify-cfs35s1.db")
SERVER_LOG = os.path.join(ROOT, "verify-3145-s35-1.log")
ENV_LOCAL = os.path.join(APP, ".env.local")
PORT = 3145
BASE_URL = f"http://127.0.0.1:{PORT}"

# Fixture project (generic NOT NULL fill, the s34 harness pattern).
P_ID, P_SLUG, P_CAT = "prj_e2e_cfs35_p", "e2e-cfs35-p", "e2e-cat-cfs35"
PH_ID, PH_SLUG = "prj_e2e_cfs35_hidden", "e2e-cfs35-hidden"   # takedown-hidden
PD_ID, PD_SLUG = "prj_e2e_cfs35_draft", "e2e-cfs35-draft"    # draft, owner-only
M1 = "msn_e2e_cfs35_m1"
M_PD = "msn_e2e_cfs35_mpd"   # the draft project's own milestone (check 16)

# Users: the owner, a stranger, and the voters. Donations set the standing
# (stoneWeight = round(cents/100)): VA/VG = 10, VB..VF = 1.
U_OWNER = "u_e2e_cfs35_owner"
U_STRANGER = "u_e2e_cfs35_stranger"
VOTERS = ["u_e2e_cfs35_va", "u_e2e_cfs35_vb", "u_e2e_cfs35_vc",
          "u_e2e_cfs35_vd", "u_e2e_cfs35_ve", "u_e2e_cfs35_vf", "u_e2e_cfs35_vg"]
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
    for uid, name in [(U_OWNER, "E2E s35 owner"), (U_STRANGER, "E2E s35 stranger")] + \
                     [(v, f"E2E s35 {v[-2:]}") for v in VOTERS]:
        db.execute("DELETE FROM users WHERE id = ?", (uid,))
        db.execute("INSERT INTO users (id, email, pw_hash, display_name) VALUES (?, ?, ?, ?)",
                   (uid, f"{uid}@example.com", "scrypt$placeholder", name))
    # Projects: the fixture (active, owned), a hidden one, a draft one.
    cols = {c[1] for c in db.execute("PRAGMA table_info(projects)").fetchall()}
    cf = db.execute("SELECT owner_id FROM projects WHERE slug = 'compute-fund'").fetchone()
    assert cf is not None, "compute-fund missing from the corpus"
    for pid, slug, name, status, hidden, cfq in [
        (P_ID, P_SLUG, "E2E s35 fixture", "active", None, "CFQ-2026-99971"),
        (PH_ID, PH_SLUG, "E2E s35 hidden", "active", ago(1), "CFQ-2026-99972"),
        (PD_ID, PD_SLUG, "E2E s35 draft", "draft", None, "CFQ-2026-99973"),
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
    # The milestone + donations (standing) + followers (the quorum input).
    db.execute("DELETE FROM milestones WHERE id = ?", (M1,))
    db.execute("INSERT INTO milestones (id, project_id, title, created_at) VALUES (?, ?, ?, ?)",
               (M1, P_ID, "e2e s35 fixture station", "2026-12-22T00:00:00.000Z"))
    db.execute("DELETE FROM milestones WHERE id = ?", (M_PD,))
    db.execute("INSERT INTO milestones (id, project_id, title, created_at) VALUES (?, ?, ?, ?)",
               (M_PD, PD_ID, "e2e s35 draft station", "2026-12-22T00:00:00.000Z"))
    db.execute("DELETE FROM donations WHERE project_id = ?", (P_ID,))
    for i, v in enumerate(VOTERS, 1):
        db.execute("INSERT INTO donations (id, user_id, project_id, amount_cents, tier, demo)"
                   " VALUES (?, ?, ?, ?, '500', 1)",
                   (f"don_e2e_cfs35_{i}", v, P_ID, DONATIONS_CENTS[v]))
    db.execute("DELETE FROM follows WHERE project_id = ?", (P_ID,))
    for n in range(1, FOLLOWERS_N + 1):
        db.execute("INSERT INTO follows (user_id, project_id, at) VALUES (?, ?, ?)",
                   (f"foll_e2e_cfs35_{n}", P_ID, ago(2)))
    db.commit()


def open_decision(token, scope, kind, question, options=None, slug=P_SLUG, milestone=M1, extra=None):
    payload = {"project_slug": slug, "action": "open", "milestone_id": milestone,
               "scope": scope, "kind": kind, "question": question}
    if options is not None:
        payload["options"] = options
    if extra:
        payload.update(extra)
    return req("POST", "/api/decisions/manage", token=token, payload=payload)


def vote(token, decision_id, value, slug=P_SLUG):
    return req("POST", "/api/decisions", token=token,
               payload={"project_slug": slug, "decision_id": decision_id, "vote": value})


def get_decisions(slug=P_SLUG, milestone=M1, token=None):
    return req("GET", f"/api/decisions?project={slug}&milestone={milestone}", token=token)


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
        # 1: server up (poll the decisions route - the first hit compiles it).
        up = False
        for _ in range(90):
            try:
                s, _ = http_req("GET", BASE_URL + f"/api/decisions?project={P_SLUG}&milestone={M1}", timeout=5)
                up = s == 200
                if up:
                    break
            except OSError:
                time.sleep(2)
        check("1 server up on :3145 (dev, CF_DB_PATH=copy)", up,
              "" if up else "no 200 from /api/decisions within 180s")
        if not up:
            return 1

        # 2: OPEN an owner-scope decision (owner-credentialed) + field-level
        # read-back (no transposition) + the 'opened' receipt.
        s, b = open_decision(tok_owner, "owner", "yesno", "Ship the amber badge this week?")
        d2 = js(b) or {}
        dec2 = d2.get("decision") or {}
        dec_id = dec2.get("id", "")
        row = copy_sql("SELECT * FROM milestone_decisions WHERE id = ?", (dec_id,))
        row = row[0] if row else {}
        rcpt = copy_sql("SELECT * FROM receipts WHERE output_hash = ?", (f"decision:{dec_id}:opened",))
        rcpt = rcpt[0] if rcpt else {}
        check("2 open owner-scope decision: 200 dec_ pending + field-level read-back"
              " (scope/kind/question/opened_by/window_extensions) + 'opened' receipt"
              " (model owner-decision, milestone-bound, cost/tokens 0, token NULL)",
              s == 200 and dec_id.startswith("dec_") and dec2.get("status") == "pending"
              and row.get("scope") == "owner" and row.get("kind") == "yesno"
              and row.get("question") == "Ship the amber badge this week?"
              and row.get("opened_by_user_id") == U_OWNER and row.get("window_extensions") == 0
              and row.get("opened_by_agent_token_id") is None
              and rcpt.get("kind") == "decision" and rcpt.get("model") == "owner-decision"
              and rcpt.get("milestone_id") == M1 and rcpt.get("cost_usd") == 0
              and rcpt.get("tokens_in") == 0 and rcpt.get("agent_token_id") is None
              and rcpt.get("outcome") == "success",
              f"http {s}, id={dec_id[:12]}, row scope={row.get('scope')}, receipt={rcpt.get('model')}")

        # 3: open laws - anon 401, stranger 404, unknown milestone 400 named,
        # bad kind 400, choice with 1 option 400, short question 400.
        s_anon, _ = open_decision(None, "owner", "yesno", "Anon open attempt?")
        s_str, _ = open_decision(tok_stranger, "owner", "yesno", "Stranger open attempt?")
        s_umn, b_umn = open_decision(tok_owner, "owner", "yesno", "Q", milestone="msn_nope")
        s_bk, _ = open_decision(tok_owner, "owner", "poll", "Bad kind decision?")
        s_opt, _ = open_decision(tok_owner, "community", "choice", "Choice with one option?", options=["only"])
        s_q, _ = open_decision(tok_owner, "community", "yesno", "hi")
        check("3 open laws: anon 401 / stranger 404 / unknown milestone 400 naming the"
              " rule / bad kind 400 / 1-option choice 400 / short question 400",
              s_anon == 401 and s_str == 404 and s_umn == 400
              and "not on this project" in (b_umn or "")
              and s_bk == 400 and s_opt == 400 and s_q == 400,
              f"{s_anon}/{s_str}/{s_umn}/{s_bk}/{s_opt}/{s_q}")

        # 4: visibility law - the owner decision is visible to the owner ONLY
        # (stranger + anon excluded); a community decision is public.
        s_own, b_own = get_decisions(token=tok_owner)
        s_strg, b_strg = get_decisions(token=tok_stranger)
        s_an, b_an = get_decisions()
        ids_own = [d["id"] for d in ((js(b_own) or {}).get("decisions") or [])]
        ids_strg = [d["id"] for d in ((js(b_strg) or {}).get("decisions") or [])]
        ids_an = [d["id"] for d in ((js(b_an) or {}).get("decisions") or [])]
        s_com, b_com = open_decision(tok_owner, "community", "yesno", "Adopt the vote law as written?")
        dec_com = (js(b_com) or {}).get("decision") or {}
        dec_com_id = dec_com.get("id", "")
        s_an2, b_an2 = get_decisions()
        ids_an2 = [d["id"] for d in ((js(b_an2) or {}).get("decisions") or [])]
        check("4 visibility law: owner-scope decision visible to the owner ONLY"
              " (stranger + anon excluded - the community never sees it);"
              " community decision public (anon sees it)",
              s_own == 200 and dec_id in ids_own and s_strg == 200 and dec_id not in ids_strg
              and dec_id not in ids_an and s_com == 200 and dec_com_id.startswith("dec_")
              and dec_com_id in ids_an2,
              f"owner={dec_id in ids_own} stranger={dec_id in ids_strg} anon={dec_com_id in ids_an2}")

        # 5: vote laws - anon 401 (sign-in); owner-scope vote refused naming
        # the scope law; duplicate 409 naming the UNIQUE law; honeypot 400.
        s_av, _ = vote(None, dec_com_id, "yes")
        s_ov, b_ov = vote(tok_v[VOTERS[0]], dec_id, "yes")   # dec_id = owner-scope
        s_dv1, _ = vote(tok_v[VOTERS[0]], dec_com_id, "yes")   # VA's first vote (200) -
        s_dv2, b_dv2 = vote(tok_v[VOTERS[0]], dec_com_id, "no")  # ...and the duplicate law (409)
        # honeypot: email field carrying a URL
        s_hp2, _ = http_req("POST", BASE_URL + "/api/decisions",
                            headers={"Content-Type": "application/json", "Cookie": f"cf_session={tok_v[VOTERS[1]]}"},
                            raw_body=json.dumps({"project_slug": P_SLUG, "decision_id": dec_com_id,
                                                 "vote": "yes", "email": "http://spam.example"}))
        check("5 vote laws: anon 401 / owner-scope vote 400 naming the scope law /"
              " duplicate 409 naming the UNIQUE law / honeypot 400",
              s_av == 401 and s_ov == 400 and "owner-credentialed" in (b_ov or "")
              and s_dv1 == 200 and s_dv2 == 409 and "UNIQUE" in (b_dv2 or "")
              and s_hp2 == 400,
              f"{s_av}/{s_ov}/{s_dv1}/{s_dv2}/{s_hp2}")

        # 6: standing snapshot == stoneWeight == independent donations SQL
        # (VA = 10 dollars funded -> weight 10 - the real-energy law, frozen
        # at vote time; VB's snapshot is verified in check 7, where VB votes).
        vrows = copy_sql("SELECT user_id, standing_snapshot FROM decision_votes WHERE decision_id = ?",
                         (dec_com_id,))
        va_snap = next((r["standing_snapshot"] for r in vrows if r["user_id"] == VOTERS[0]), None)
        indep = copy_sql("SELECT user_id, ROUND(SUM(amount_cents)/100.0) AS w FROM donations"
                         " WHERE project_id = ? AND demo != 2 GROUP BY user_id", (P_ID,))
        indep_map = {r["user_id"]: r["w"] for r in indep}
        check("6 standing snapshot AT VOTE TIME == stoneWeight == independent donations SQL"
              " (VA 10 dollars funded -> weight 10 - the real-energy law, frozen at vote time)",
              va_snap == 10.0 == indep_map.get(VOTERS[0]),
              f"va={va_snap} indep={indep_map.get(VOTERS[0])}")

        # 7: QUORUM law - 5 voters < 6 required (60 followers -> 10% = 6, the
        # LARGER of 5/6): the decision stays pending (the quorum law holds even
        # with a heavy yes voter - 'two donors can't pass a big decision
        # quietly', and neither can one). VA's yes is already cast (check 5's
        # first-vote half of the duplicate law) - this casts VB/VC/VD/VE.
        for v, val in [(VOTERS[1], "no"), (VOTERS[2], "no"),
                       (VOTERS[3], "yes"), (VOTERS[4], "yes")]:
            s_v, _ = vote(tok_v[v], dec_com_id, val)
            assert s_v == 200, f"vote {v} failed: {s_v}"
        s_g, b_g = get_decisions(token=tok_owner)
        dcom = next((d for d in ((js(b_g) or {}).get("decisions") or []) if d["id"] == dec_com_id), {})
        t7 = dcom.get("tally") or {}
        vb_snap7 = copy_sql("SELECT standing_snapshot AS s FROM decision_votes WHERE decision_id = ? AND user_id = ?",
                            (dec_com_id, VOTERS[1]))
        vb_snap7 = vb_snap7[0]["s"] if vb_snap7 else None
        check("7 quorum law: 5 distinct voters < 6 required (max(5, 10% of 60 followers))"
              " -> quorum_met false, status stays pending (early resolution blocked)"
              " + VB standing snapshot 1.0 == independent SQL",
              t7.get("voters") == 5 and t7.get("quorum_required") == 6
              and t7.get("quorum_met") is False and dcom.get("status") == "pending"
              and vb_snap7 == 1.0 == indep_map.get(VOTERS[1]),
              f"voters={t7.get('voters')} required={t7.get('quorum_required')} status={dcom.get('status')} vb={vb_snap7}")

        # 8: the 6th voter meets quorum + the strict majority resolves EARLY
        # (window still open): yes 12 vs no 3 by WEIGHT (3/6 by COUNT - a
        # count-majority implementation diverges) -> resolved 'yes' + success
        # receipt (model community-vote) + tally == independent SQL.
        s_v6, _ = vote(tok_v[VOTERS[5]], dec_com_id, "no")
        assert s_v6 == 200
        s_g2, b_g2 = get_decisions(token=tok_owner)
        dcom2 = next((d for d in ((js(b_g2) or {}).get("decisions") or []) if d["id"] == dec_com_id), {})
        t8 = dcom2.get("tally") or {}
        rcpt8 = copy_sql("SELECT * FROM receipts WHERE output_hash = ?", (f"decision:{dec_com_id}:resolved",))
        rcpt8 = rcpt8[0] if rcpt8 else {}
        row8 = copy_sql("SELECT * FROM milestone_decisions WHERE id = ?", (dec_com_id,))
        row8 = row8[0] if row8 else {}
        early = (row8.get("resolved_at") or "") < (row8.get("window_closes_at") or "z")
        indep8 = copy_sql("SELECT vote, SUM(standing_snapshot) AS w, COUNT(*) AS n"
                          " FROM decision_votes WHERE decision_id = ? GROUP BY vote", (dec_com_id,))
        indep_map8 = {r["vote"]: (round(r["w"], 6), r["n"]) for r in indep8}
        check("8 strict majority STANDING-weighted not count-weighted: 6th voter meets"
              " quorum, yes 12 vs no 3 by weight (3/6 by count) -> resolved 'yes' EARLY"
              " (window open) + community-vote success receipt + tally == independent SQL",
              s_v6 == 200 and dcom2.get("status") == "resolved" and dcom2.get("resolution") == "yes"
              and early and t8.get("yes_weight") == 12.0 and t8.get("no_weight") == 3.0
              and t8.get("total_weight") == 15.0 and t8.get("quorum_met") is True
              and rcpt8.get("model") == "community-vote" and rcpt8.get("outcome") == "success"
              and rcpt8.get("milestone_id") == M1 and row8.get("resolution_receipt_id") == rcpt8.get("id")
              and indep_map8.get("yes", (None,))[0] == 12.0 and indep_map8.get("no", (None,))[0] == 3.0,
              f"status={dcom2.get('status')} res={dcom2.get('resolution')} early={early}"
              f" yes={t8.get('yes_weight')} no={t8.get('no_weight')} receipt={rcpt8.get('model')}")

        # 9: window machine - lapse below quorum EXTENDS ONCE (+24h); a second
        # lapse without quorum -> not_passed (failure receipt).
        s_l, b_l = open_decision(tok_owner, "community", "yesno", "Lapse-window decision?")
        dec_l = (js(b_l) or {}).get("decision") or {}
        dec_l_id = dec_l.get("id", "")
        set_window(dec_l_id, ago(2))     # lapsed 2h ago, zero voters
        get_decisions(token=tok_owner)   # touch -> the lazy machine runs
        row9a = copy_sql("SELECT * FROM milestone_decisions WHERE id = ?", (dec_l_id,))[0]
        extended = row9a.get("window_extensions") == 1 and row9a.get("status") == "pending" \
            and row9a.get("window_closes_at", "") > iso(NOW)
        set_window(dec_l_id, ago(1))     # lapsed again, still zero voters
        get_decisions(token=tok_owner)
        row9b = copy_sql("SELECT * FROM milestone_decisions WHERE id = ?", (dec_l_id,))[0]
        rcpt9 = copy_sql("SELECT * FROM receipts WHERE output_hash = ?", (f"decision:{dec_l_id}:not_passed",))
        rcpt9 = rcpt9[0] if rcpt9 else {}
        check("9 window machine: lapse below quorum extends ONCE (+24h, still pending);"
              " second lapse without quorum -> not_passed (failure receipt, audit history)",
              extended and row9b.get("status") == "not_passed"
              and rcpt9.get("outcome") == "failure" and rcpt9.get("kind") == "decision",
              f"extended={extended} second_lapse_status={row9b.get('status')} receipt={rcpt9.get('outcome')}")

        # 10: tie with quorum met -> NOT a strict majority -> not_passed
        # (VA 10 + VB 1 + VC 1 = 12 yes vs VG 10 + VD 1 + VE 1 = 12 no).
        s_t, b_t = open_decision(tok_owner, "community", "yesno", "Tie-window decision?")
        dec_t = (js(b_t) or {}).get("decision") or {}
        dec_t_id = dec_t.get("id", "")
        for v, val in [(VOTERS[0], "yes"), (VOTERS[1], "yes"), (VOTERS[2], "yes"),
                       (VOTERS[6], "no"), (VOTERS[3], "no"), (VOTERS[4], "no")]:
            s_v, _ = vote(tok_v[v], dec_t_id, val)
            assert s_v == 200, f"tie vote {v} failed: {s_v}"
        s_g3, b_g3 = get_decisions(token=tok_owner)
        dtie = next((d for d in ((js(b_g3) or {}).get("decisions") or []) if d["id"] == dec_t_id), {})
        check("10 quorum met but TIE (12 vs 12 by weight) is NOT a strict majority:"
              " decision still pending while the window is open (the tie law waits)",
              (dtie.get("tally") or {}).get("quorum_met") is True
              and dtie.get("status") == "pending",
              f"status={dtie.get('status')} quorum={(dtie.get('tally') or {}).get('quorum_met')}")
        set_window(dec_t_id, ago(1))     # lapse -> the tie resolves not_passed
        get_decisions(token=tok_owner)
        row10 = copy_sql("SELECT * FROM milestone_decisions WHERE id = ?", (dec_t_id,))[0]
        check("10b tie at window close -> not_passed (a 50%-tie never passes - V3-24.1)",
              row10.get("status") == "not_passed",
              f"status={row10.get('status')}")

        # 11: re-open law - the owner re-opens the not_passed decision (window
        # reset, resolution cleared, reopened receipt); reopening a resolved
        # decision refused naming the law.
        s_r, b_r = req("POST", "/api/decisions/manage", token=tok_owner,
                       payload={"project_slug": P_SLUG, "action": "reopen", "decision_id": dec_l_id})
        row11 = copy_sql("SELECT * FROM milestone_decisions WHERE id = ?", (dec_l_id,))[0]
        rcpt11 = copy_sql("SELECT * FROM receipts WHERE output_hash = ?", (f"decision:{dec_l_id}:reopened",))
        rcpt11 = rcpt11[0] if rcpt11 else {}
        s_r2, b_r2 = req("POST", "/api/decisions/manage", token=tok_owner,
                         payload={"project_slug": P_SLUG, "action": "reopen", "decision_id": dec_com_id})
        check("11 re-open law: not_passed -> pending, window reset (~72h out),"
              " extensions 0, resolution cleared + reopened receipt; reopening a"
              " resolved decision refused naming the law",
              s_r == 200 and row11.get("status") == "pending"
              and row11.get("window_extensions") == 0 and row11.get("resolution") is None
              and row11.get("resolved_at") is None
              and row11.get("window_closes_at", "") > iso(NOW + timedelta(hours=70))
              and rcpt11.get("outcome") == "success" and s_r2 == 400
              and "not-passed" in (b_r2 or ""),
              f"reopen={s_r} status={row11.get('status')} refused={s_r2}")

        # 12: owner resolve - the owner-scope decision resolves with the
        # owner's answer (receipt, model owner-decision); community yesno
        # refused naming the vote law; resolved decision refused.
        s_res, b_res = req("POST", "/api/decisions/manage", token=tok_owner,
                           payload={"project_slug": P_SLUG, "action": "resolve",
                                    "decision_id": dec_id, "answer": "yes"})
        row12 = copy_sql("SELECT * FROM milestone_decisions WHERE id = ?", (dec_id,))[0]
        rcpt12 = copy_sql("SELECT * FROM receipts WHERE output_hash = ?", (f"decision:{dec_id}:resolved",))
        rcpt12 = rcpt12[0] if rcpt12 else {}
        s_com_res, b_com_res = req("POST", "/api/decisions/manage", token=tok_owner,
                                   payload={"project_slug": P_SLUG, "action": "resolve",
                                            "decision_id": dec_l_id, "answer": "yes"})
        # (dec_l_id = D_LAPSE: community yesno, re-opened pending in check 11 -
        #  the owner does NOT override the community vote law)
        s_res2, _ = req("POST", "/api/decisions/manage", token=tok_owner,
                        payload={"project_slug": P_SLUG, "action": "resolve",
                                 "decision_id": dec_id, "answer": "no"})
        check("12 owner resolve: owner-scope resolves with the answer (receipt"
              " owner-decision); community yesno refused naming the vote law;"
              " resolved decision refused",
              s_res == 200 and row12.get("status") == "resolved"
              and row12.get("resolution") == "yes" and rcpt12.get("model") == "owner-decision"
              and s_com_res == 400 and "vote law" in (b_com_res or "") and s_res2 == 400,
              f"{s_res}/{s_com_res}/{s_res2} res={row12.get('resolution')}")

        # 13: choice kind - the winning option needs >50% of cast weight
        # (red 12 vs green 1 + blue 2 of 15 total -> red wins, early).
        s_c, b_c = open_decision(tok_owner, "community", "choice", "Which badge color?",
                                 options=["red", "green", "blue"])
        dec_c = (js(b_c) or {}).get("decision") or {}
        dec_c_id = dec_c.get("id", "")
        for v, val in [(VOTERS[0], "red"), (VOTERS[3], "red"), (VOTERS[4], "red"),
                       (VOTERS[1], "green"), (VOTERS[2], "blue"), (VOTERS[5], "blue")]:
            s_v, _ = vote(tok_v[v], dec_c_id, val)
            assert s_v == 200, f"choice vote {v} failed: {s_v}"
        s_g4, b_g4 = get_decisions(token=tok_owner)
        dchoice = next((d for d in ((js(b_g4) or {}).get("decisions") or []) if d["id"] == dec_c_id), {})
        check("13 choice kind: winning option needs >50% of cast weight"
              " (red 12/15 -> resolved 'red', early)",
              dchoice.get("status") == "resolved" and dchoice.get("resolution") == "red",
              f"status={dchoice.get('status')} res={dchoice.get('resolution')}")

        # 14: text kind - community text COLLECTS answers (no auto-resolution);
        # the owner picks the winner at resolve time (interpretation (c)).
        s_tx, b_tx = open_decision(tok_owner, "community", "text", "New name for the badge?")
        dec_tx = (js(b_tx) or {}).get("decision") or {}
        dec_tx_id = dec_tx.get("id", "")
        s_t1, _ = vote(tok_v[VOTERS[0]], dec_tx_id, "rename it")
        s_t2, _ = vote(tok_v[VOTERS[1]], dec_tx_id, "keep it")
        s_g5, b_g5 = get_decisions(token=tok_owner)
        dtext = next((d for d in ((js(b_g5) or {}).get("decisions") or []) if d["id"] == dec_tx_id), {})
        s_txr, b_txr = req("POST", "/api/decisions/manage", token=tok_owner,
                           payload={"project_slug": P_SLUG, "action": "resolve",
                                    "decision_id": dec_tx_id, "answer": "rename it"})
        check("14 text kind: community text COLLECTS answers (pending, no auto-resolution);"
              " the owner picks the winning answer at resolve time",
              s_t1 == 200 and s_t2 == 200 and dtext.get("status") == "pending"
              and (dtext.get("tally") or {}).get("answers") == 2
              and s_txr == 200,
              f"votes={s_t1}/{s_t2} status={dtext.get('status')} resolve={s_txr}")

        # 15: insert-only votes - zero UPDATE/DELETE on decision_votes in the
        # code; PUT/DELETE 405 on both routes (the family's structural law).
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
        s_del, _ = http_req("DELETE", BASE_URL + "/api/decisions/manage", timeout=30)
        check("15 insert-only votes: zero UPDATE/DELETE on decision_votes in code"
              " + PUT/DELETE 405 on the routes (the structural law)",
              not grep_hits and s_put == 405 and s_del == 405,
              f"grep_hits={grep_hits} put={s_put} delete={s_del}")

        # 16: pubproj laws - unknown 404 / hidden 404 / draft stranger 404 /
        # draft owner 200 (the comments-route family, verbatim).
        s_u, _ = get_decisions(slug="e2e-cfs35-unknown")
        s_h, _ = get_decisions(slug=PH_SLUG)
        s_ds, _ = get_decisions(slug=PD_SLUG, token=tok_stranger)
        s_do, _ = get_decisions(slug=PD_SLUG, milestone=M_PD, token=tok_owner)
        check("16 pubproj laws: unknown 404 / takedown-hidden 404 / draft stranger 404"
              " / draft owner 200",
              s_u == 404 and s_h == 404 and s_ds == 404 and s_do == 200,
              f"{s_u}/{s_h}/{s_ds}/{s_do}")

        # 17: regressions - the neighbouring surfaces stay green. MAIN-port
        # adaptation (recorded, BY-DESIGN update - CF-S29 step 1): the old law
        # asserted comments/listen STAY 404 (CF-S29-family absent from main);
        # the CF-S29 step 1 port makes comments LIVE. SECOND BY-DESIGN update
        # (CF-S28 step 1 port, this tree): /api/listen/[slug] is LIVE, so the
        # new honest law: comments 200 (the real-corpus feed), listen 200
        # (the real-corpus listening payload), cost-averages +
        # milestones-runtime still 200.
        s_c1, _ = req("GET", "/api/comments?project=compute-fund&milestone=M-01")
        s_c2, _ = req("GET", "/api/listen/compute-fund")
        s_c3, _ = req("GET", "/api/cost-averages")
        s_c4, _ = req("GET", "/api/milestones-runtime/compute-fund")
        check("17 regressions: comments 200 (CF-S29 step 1 live)"
              " + cost-averages 200 + milestones-runtime 200"
              " + listen 200 (CF-S28 step 1 live)",
              s_c1 == 200 and s_c2 == 200 and s_c3 == 200 and s_c4 == 200,
              f"{s_c1}/{s_c2}/{s_c3}/{s_c4}")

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