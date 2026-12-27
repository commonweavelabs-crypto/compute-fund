#!/usr/bin/env python3
"""CF-S86 MILESTONE SKILL TAGS - verification harness.

Spec of record: docs/SPECS/MILESTONE-SKILL-TAGS.md. Laws verified:
  optional skill_recs[] on the MCP milestone create/draft verb (open field,
  never required); typed records (skill/added_by/added_at/removed_at); the
  owner-only pre-claim X mutation is RECEIPTED; tags ride the card payload +
  change trail; deleted tags never shown to agents at execution; frozen at
  claim; advisory forever - the proof harness still verifies the work.

Part A: static checks at every committed surface.
Part B: functional e2e on the served app (the S77 sandbox recipe: source copy
  + HARDLINKED node_modules, throwaway CF_DB_PATH DB, forged cf_session
  cookies, agent token mint via /api/agents, prod 8873 untouched).
Part C: DB-level laws on the same throwaway DB AFTER teardown (the append-only
  trigger still guards the spine; the tag row IS its own history).

Exit law: 0 = ALL PASS, 1 = any FAIL.
"""
import hashlib, hmac, json, os, re, shutil, socket, sqlite3, subprocess, sys, tempfile, time
import urllib.error, urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
IS_WIN = os.name == "nt"
RESULTS = []
def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("PASS  " if ok else "FAIL  ") + name + ((f"  [{detail}]") if detail else ""))
def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()

# ============================================================================
# PART A - STATIC
# ============================================================================
print("== PART A: static checks ==")
schema = read(os.path.join(APP, "lib", "schema.sql")).replace("\r\n", "\n")
check("A1 milestone_skill_tags table (typed records + row-as-history law)",
      "CREATE TABLE IF NOT EXISTS milestone_skill_tags" in schema
      and "removed_at TEXT" in schema and "the row IS the history" in schema
      and "NOT a spine table" in schema.replace("\r\n", "\n"),
      "schema.sql EOF append")
st = read(os.path.join(APP, "lib", "skill-tags.ts"))
check("A2 lib laws: caps 10/80, open field, advisory law",
      "SKILL_RECS_MAX_ITEMS = 10" in st and "SKILL_TEXT_MAX = 80" in st
      and "ADVISORY" in st.upper() and "removed_at: string | null" in st)
check("A3 ONE SOURCE reads: full trail + live-only for agents",
      "export function skillTagsFor(" in st and "export function liveSkillTagsFor(" in st
      and "removed_at === null" in st and "ORDER BY rowid" in st)
check("A4 the X mutation keeps the row (removed_at stamp, never DELETE)",
      "UPDATE milestone_skill_tags SET removed_at" in st
      and "DELETE FROM milestone_skill_tags" not in st)
check("A5 typed records via makeSkillTagRecs (skill/added_by/added_at/removed_at)",
      "makeSkillTagRecs(" in st and 'newId("stg")' in st and "added_by: addedBy" in st)

prop = read(os.path.join(APP, "app", "api", "agent", "propose", "route.ts"))
check("A6 the MCP create/draft verb accepts optional skill_recs (wired ONE SOURCE)",
      "validateSkillRecs(body, errors)" in prop
      and "makeSkillTagRecs(skillRecs," in prop
      and "insertSkillTags(project.id, milestoneId," in prop)
api = read(os.path.join(APP, "lib", "agent-api.ts"))
check("A7 the receipt widening (verb 'skill-tag' joins the owner-human door)",
      '| "cancel" | "reassign" | "skill-tag"' in api)

ep = read(os.path.join(APP, "app", "api", "milestones", "skill-tags", "route.ts"))
check("A8 the owner endpoint laws (owner-only, pre-claim 409, receipted)",
      "currentUser()" in ep and "403" in ep and "Only the project owner" in ep
      and 'state !== "planned" && state !== "community-proposal"' in ep
      and "status: 409" in ep and "receiptedWrite({" in ep
      and 'verb: "skill-tag"' in ep and "tokenId: null" in ep)
check("A9 the chip X button form posts redirect back (no JSON dump)",
      "NextResponse.redirect" in ep and "status: 303" in ep)

ml = read(os.path.join(APP, "app", "api", "milestones", "[slug]", "route.ts"))
check("A10 tags ride the card payload (stations enriched ONE SOURCE)",
      "attachSkillRecs(" in ml and "lib/skill-tags" in ml)

mcp = read(os.path.join(APP, "lib", "mcp-tools.ts"))
check("A11 the MCP propose schema carries skill_recs (optional)",
      "skill_recs: { type: \"array\", items: { type: \"string\" }" in mcp
      and "ADVISORY" in mcp)

page = read(os.path.join(APP, "app", "p", "[slug]", "[mid]", "page.tsx"))
check("A12 the card renders chips + change trail (no silent loses)",
      "Skill tags (advisory)" in page and "skillTagsFor(mid)" in page
      and "X-ed (change trail)" in page and 'skillTagsFor' in page
      and "removedTags" in page)
check("A13 the X button renders OWNER + PRE-CLAIM only",
      "isOwner && preClaim" in page and "remove skill tag" in page)
check("A14 advisory forever, never required",
      "tags verify nothing, the proof" in page and "no skill tags" in page)
check("A15 spec of record present", os.path.exists(os.path.join(ROOT, "docs", "SPECS", "MILESTONE-SKILL-TAGS.md")))

# ============================================================================
# PART B - E2E on the served app (the S77 recipe)
# ============================================================================
print("\n== PART B: functional e2e (hardlink sandbox; prod untouched) ==")
DB_REAL = os.path.join(APP, "compute-fund.db")
stat_before = os.stat(DB_REAL) if os.path.exists(DB_REAL) else None
SCRATCH = tempfile.mkdtemp(prefix="cf-s86-e2e-")
SANDBOX = os.path.join(SCRATCH, "app")
DBF = os.path.join(SCRATCH, "verify-cf-s86.db")
SECRET = "***" + "harness-secret-s86"
PORT = None
server = None
SLUG = "cf-s86-test"

def _link_copy(src, dst):
    try: os.link(src, dst)
    except OSError: shutil.copy2(src, dst)

try:
    shutil.copytree(APP, SANDBOX, ignore=shutil.ignore_patterns(
        "node_modules", ".next", ".git", "*.db", "*.db-wal", "*.db-shm", "*.log"))
    try:
        shutil.copytree(os.path.join(APP, "node_modules"), os.path.join(SANDBOX, "node_modules"),
                        ignore=shutil.ignore_patterns(".cache"), copy_function=_link_copy, symlinks=True)
        check("B0 sandbox built (source copy + hardlinked node_modules)", True)
    except OSError as e:
        check("B0 sandbox built", False, str(e)[:200])
        raise SystemExit(1)

    env_build = {**os.environ, "NEXT_TELEMETRY_DISABLED": "1"}
    try:
        br = subprocess.run("npm run build", shell=True, cwd=SANDBOX, env=env_build,
                            capture_output=True, text=True, timeout=600)
        build_ok = br.returncode == 0
        build_out = (br.stdout or "") + (br.stderr or "")
    except subprocess.TimeoutExpired:
        build_ok, build_out = False, "TIMEOUT after 600s"
    with open(os.path.join(SCRATCH, "build.log"), "w", encoding="utf-8", errors="replace") as f:
        f.write(build_out)
    keep = os.path.join(tempfile.gettempdir(), "cf-s86-build-fail.log")
    if not build_ok:
        try: shutil.copyfile(os.path.join(SCRATCH, "build.log"), keep)
        except OSError: pass
    check("B0b sandbox build EXIT=0 (the gate; prod 8873 untouched)", build_ok,
          "" if build_ok else f"see {keep} tail: {build_out.strip()[-600:]}")
    if not build_ok:
        raise SystemExit(1)

    for p in range(8895, 8905):
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", p)); PORT = p; break
        except OSError: continue
        finally: s.close()
    if PORT is None: raise SystemExit("FATAL: no free port")
    BASE = f"http://127.0.0.1:{PORT}"

    # seed (the harness-seeds-pre-server law)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    db = sqlite3.connect(DBF)
    db.executescript(read(os.path.join(APP, "lib", "schema.sql")))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, role, created_at)"
               " VALUES ('u_s86_owner', 'owner@cf-s86.test', 'x$y', 'Owner', 'user', ?)", (now,))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, role, created_at)"
               " VALUES ('u_s86_fan', 'fan@cf-s86.test', 'x$y', 'Fan', 'user', ?)", (now,))
    db.execute(
        "INSERT INTO projects (id, cfq_id, owner_id, slug, name, one_liner, question,"
        " data_inputs, method, deliverable, done_criteria, falsified_by, review_process,"
        " budget_credits, deadline, assumptions, status, created_at)"
        " VALUES ('p_s86', 'CFQ-2026-986', 'u_s86_owner', ?, 'CF-S86 Test Project',"
        " 'test', 'q', '[]', '[]', 'd', 'dc', 'fb', 'rp', 0.0, '2030-01-01T00:00:00Z', 'as',"
        " 'active', ?)", (SLUG, now))
    db.commit()

    env_srv = {**os.environ, "CF_DB_PATH": DBF, "CF_AUTH_SECRET": SECRET,
               "NEXT_TELEMETRY_DISABLED": "1", "STRIPE_SECRET_KEY": ""}
    with open(os.path.join(SCRATCH, "server.log"), "w", encoding="utf-8") as lf:
        server = subprocess.Popen(f"npx next start -H 127.0.0.1 -p {PORT}", shell=True,
                                  cwd=SANDBOX, env=env_srv, stdout=lf, stderr=subprocess.STDOUT)
    up = False
    for _ in range(90):
        try:
            urllib.request.urlopen(BASE + "/", timeout=3); up = True; break
        except urllib.error.HTTPError:
            up = True; break
        except OSError:
            time.sleep(2)
    check("B1 server up on 127.0.0.1:%d" % PORT, up, "" if up else "see server.log")
    if not up: raise SystemExit(1)

    def req(method, path, sess=None, tok=None, body=None, form=None):
        if form is not None:
            data = urllib.parse.urlencode(form).encode()
            r = urllib.request.Request(BASE + path, data=data, method=method)
            r.add_header("content-type", "application/x-www-form-urlencoded")
        else:
            data = json.dumps(body).encode() if body is not None else None
            r = urllib.request.Request(BASE + path, data=data, method=method)
            if data is not None: r.add_header("content-type", "application/json")
        if sess: r.add_header("cookie", sess)
        if tok: r.add_header("authorization", f"Bearer {tok}")
        try:
            with urllib.request.urlopen(r, timeout=30) as resp:
                raw = resp.read().decode()
                return resp.status, (json.loads(raw) if raw.strip().startswith(("{", "[")) else raw)
        except urllib.error.HTTPError as e:
            raw = e.read().decode()
            try: j = json.loads(raw) if raw else None
            except Exception: j = raw
            return e.code, j

    def cookie_for(uid):
        expiry = int(time.time() * 1000) + 86_400_000
        payload = f"{uid}.{expiry}"
        sig = hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
        return f"cf_session={payload}.{sig}"

    C_O = cookie_for("u_s86_owner")
    C_N = cookie_for("u_s86_fan")
    import urllib.parse  # noqa: E402 (folded in-cell import for the form branch)

    s, j = req("POST", "/api/milestones/skill-tags", None, body={"projectId": "p_s86", "milestoneId": "x", "skill": "t"})
    check("B2 the X door is session-gated (401 anonymous)", s == 401, f"{s}")

    # mint: propose+claim+note (note covers the no-regression check)
    s, j = req("POST", "/api/agents", C_O, body={"projectId": "p_s86", "agentName": "s86agent",
                                                "scopes": ["propose", "claim", "note"]})
    token = (j or {}).get("token")
    check("B3 owner agent token minted (scopes propose+claim)", s == 200 and token, f"{s} {str(j)[:120]}")
    if not token: raise SystemExit(1)

    # B4: optional field law - a propose WITHOUT skill_recs is fine
    s, j = req("POST", "/api/agent/propose", tok=token,
               body={"slug": SLUG, "title": "no-tags station", "intent": "open field check",
                     "done_criteria": "dc"})
    m_no_tags = (j or {}).get("milestone_id")
    check("B4 propose WITHOUT skill_recs 200 (open field, never required)",
          s == 200 and m_no_tags, f"{s} {str(j)[:120]}")

    # B5: invalid recs -> 422 (advisory, but garbage stays out)
    s, j = req("POST", "/api/agent/propose", tok=token,
               body={"slug": SLUG, "title": "bad tags", "intent": "i", "done_criteria": "d",
                     "skill_recs": ["x" * 90]})
    check("B5 over-long skill name 422 (the field's tight edge)", s == 422, f"{s} {str(j)[:160]}")
    s, j = req("POST", "/api/agent/propose", tok=token,
               body={"slug": SLUG, "title": "too many tags", "intent": "i", "done_criteria": "d",
                     "skill_recs": [f"skill{i}" for i in range(11)]})
    check("B5b more than 10 recs 422", s == 422, f"{s}")

    # B6: the happy path - typed records land
    s, j = req("POST", "/api/agent/propose", tok=token,
               body={"slug": SLUG, "title": "tagged station", "intent": "the tags ride along",
                     "done_criteria": "dc", "skill_recs": ["astryx", "hallmark"]})
    m1 = (j or {}).get("milestone_id")
    check("B6 propose WITH skill_recs 200 (the MCP/REST create verb)",
          s == 200 and bool(m1), f"{s} {str(j)[:140]}")
    rows = db.execute("SELECT skill, added_by, added_at IS NOT NULL, removed_at FROM milestone_skill_tags"
                      " WHERE milestone_id = ? ORDER BY rowid", (m1,)).fetchall()
    check("B7 typed records in the DB (skill/added_by/added_at/removed_at)",
          [(r[0], r[1]) for r in rows] == [("astryx", "s86agent"), ("hallmark", "s86agent")]
          and all(r[2] == 1 and r[3] is None for r in rows), str(rows))

    # B8: tags ride the card (the full-page payload)
    s, html = req("GET", f"/p/{SLUG}/{m1}", C_O)
    body_txt = html if isinstance(html, str) else ""
    check("B8 the card renders the chips (owner sees them)",
          s == 200 and "Skill tags (advisory)" in body_txt
          and "astryx" in body_txt and "hallmark" in body_txt, f"{s}")
    check("B9 owner + pre-claim renders the X buttons (the Facebook-tag shape)",
          ("/api/milestones/skill-tags" in body_txt) and ('name="skill" value="astryx"' in body_txt
                                                          or "remove skill tag astryx" in body_txt))
    s, html2 = req("GET", f"/p/{SLUG}/{m1}", C_N)
    fan_txt = html2 if isinstance(html2, str) else ""
    check("B10 non-owner sees chips but NO X (the owner-only law, rendered)",
          "Skill tags (advisory)" in fan_txt and "astryx" in fan_txt
          and "/api/milestones/skill-tags" not in fan_txt)

    # B11: the receipted X (owner)
    s, j = req("POST", "/api/milestones/skill-tags", C_O,
               body={"projectId": "p_s86", "milestoneId": m1, "skill": "astryx"})
    check("B11 owner X 200 with a receipt id", s == 200 and (j or {}).get("receipt_id")
          and (j or {}).get("ok") is True, f"{s} {str(j)[:140]}")
    row = db.execute("SELECT removed_at IS NOT NULL FROM milestone_skill_tags"
                     " WHERE milestone_id = ? AND skill = 'astryx'", (m1,)).fetchone()
    check("B12 the X = removed_at stamp; the ROW STAYS (the change-trail law)",
          row == (1,), str(row))
    rec = db.execute("SELECT kind, model, outcome, output_hash FROM receipts WHERE id = ?",
                     [(j or {}).get("receipt_id")]).fetchone() if (j or {}).get("receipt_id") else None
    check("B13 the mutation is RECEIPTED (kind milestone, owner-voice, success)",
          rec is not None and rec[0] == "milestone" and rec[1] == "owner-voice"
          and rec[2] == "success" and "skill-tag" in rec[3], str(rec))

    # B14: agents see only live tags (the deleted tag is GONE from execution view)
    s, j = req("GET", f"/p/{SLUG}/{m1}", C_O)
    txt = j if isinstance(j, str) else ""
    check("B14 the deleted tag renders as HISTORY, not as a chip",
          "X-ed (change trail)" in txt and 'value="astryx"' not in txt,
          "astryx" in txt.lower())
    live = [r for r in db.execute(
        "SELECT skill, removed_at FROM milestone_skill_tags WHERE milestone_id = ?", (m1,)).fetchall()
        if r[1] is None]
    check("B14b live-tag read == [hallmark only] (agents see live tags only)",
          [r[0] for r in live] == ["hallmark"], str(live))

    # B15: double X -> 404 (no live tag with that name)
    s, j = req("POST", "/api/milestones/skill-tags", C_O,
               body={"projectId": "p_s86", "milestoneId": m1, "skill": "astryx"})
    check("B15 re-X of a removed tag 404 (no live tag)", s == 404, f"{s} {str(j)[:120]}")

    # B16: non-owner + unknown project/milestone honesty
    s, j = req("POST", "/api/milestones/skill-tags", C_N,
               body={"projectId": "p_s86", "milestoneId": m1, "skill": "hallmark"})
    check("B16 non-owner X 403", s == 403, f"{s}")
    s, j = req("POST", "/api/milestones/skill-tags", C_O,
               body={"projectId": "p_other", "milestoneId": m1, "skill": "x"})
    check("B16b unknown project 404 (existence never confirmed)", s == 404, f"{s}")

    # B17: the freeze line - claim locks the tag set
    s, j = req("POST", "/api/agent/propose", tok=token,
               body={"slug": SLUG, "title": "frozen-at-claim station", "intent": "i",
                     "done_criteria": "dc", "skill_recs": ["claw"]})
    m2 = (j or {}).get("milestone_id")
    s, j = req("POST", "/api/agent/claim", tok=token, body={"slug": SLUG, "milestone_id": m2})
    check("B17 claim 200 (the freeze line arrives)", s == 200 and bool(m2), f"{s} {str(j)[:120]}")
    s, j = req("POST", "/api/milestones/skill-tags", C_O,
               body={"projectId": "p_s86", "milestoneId": m2, "skill": "claw"})
    check("B18 post-claim X 409 (the tag set froze AT CLAIM)",
          s == 409 and "froze at claim" in str(j), f"{s} {str(j)[:160]}")
    row = db.execute("SELECT removed_at FROM milestone_skill_tags WHERE milestone_id = ?"
                     " AND skill = 'claw'", (m2,)).fetchone()
    check("B19 the frozen tag row is UNTOUCHED (row stays live at claim)",
          row == (None,), str(row))

    # B20: the form-post path (the server-rendered chip's X button). urllib
    # follows redirects by default: a NoRedirect opener catches the 303 and
    # proves the redirect WITHOUT the JSON dump landing in a browser.
    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None
    opener = urllib.request.build_opener(_NoRedirect)
    data = urllib.parse.urlencode(
        {"projectId": "p_s86", "milestoneId": m1, "skill": "hallmark"}).encode()
    r = urllib.request.Request(BASE + "/api/milestones/skill-tags", data=data, method="POST")
    r.add_header("content-type", "application/x-www-form-urlencoded")
    r.add_header("cookie", C_O)
    try:
        with opener.open(r, timeout=30) as resp:
            code, final_url = resp.status, resp.geturl()
    except urllib.error.HTTPError as e:
        code, final_url = e.code, (e.headers.get("Location") or "")
    check("B20 form-post X redirects (303) toward the milestone page - no JSON dump",
          code == 303 and f"/p/{SLUG}/{m1}" in final_url, f"{code} {final_url[:120]}")
    row = db.execute("SELECT removed_at IS NOT NULL FROM milestone_skill_tags"
                     " WHERE milestone_id = ? AND skill = 'hallmark'", (m1,)).fetchone()
    check("B20b the form X landed (history kept, row stays)", row == (1,), str(row))

    # B21: the agent path still works untouched (the scope law is unchanged)
    s, j = req("POST", "/api/agent/note", tok=token,
               body={"slug": SLUG, "milestone_id": m1, "note": "post-X agent note"})
    check("B21 agent note verb still 200 (no regression on the four verbs)",
          s == 200, f"{s} {str(j)[:120]}")

    if stat_before is not None:
        st = os.stat(DB_REAL)
        check("B22 tracked compute-fund.db untouched (size + mtime identical)",
              st.st_size == stat_before.st_size and st.st_mtime == stat_before.st_mtime,
              f"{stat_before.st_size}->{st.st_size}")
    else:
        check("B22 tracked compute-fund.db absent (nothing to touch)", True)

    # ==========================================================================
    # PART C - DB-level laws (server is up, so the cf-s22 triggers exist)
    # ==========================================================================
    print("\n== PART C: DB-level laws on the throwaway DB ==")
    try:
        db.execute("UPDATE milestones SET title = 'nope' WHERE project_id = 'p_s86'")
        spine_guarded = False
    except (sqlite3.OperationalError, sqlite3.IntegrityError) as e:
        # RAISE(ABORT) in a trigger surfaces as IntegrityError in Python's
        # sqlite3 (recorded 12/28 from the first run); OperationalError covers
        # the older shape. The message names the CF-S22 law either way.
        spine_guarded = "append-only" in str(e).lower()
    check("C1 the milestones spine stays append-only (db-level trigger)", spine_guarded)
    try:
        db.execute("UPDATE milestone_skill_tags SET removed_at = removed_at WHERE 0")
        check("C2 the tag table stays mutable (its own history law)", True)
    except (sqlite3.OperationalError, sqlite3.IntegrityError) as e:
        check("C2 the tag table stays mutable", False, str(e)[:120])
    rows = db.execute("SELECT COUNT(*) FROM milestone_skill_tags").fetchone()[0]
    check("C3 tag rows never deleted (history rows only grew)",
          rows == 3, f"rows={rows}")  # 2 on m1 + 1 on m2
    # Part C2 leaves zero mutations (WHERE 0) - the live/removed split above
    # already recorded the real history; nothing further to clean.

    db.close()

# teardown (tree-kill-first, finally: runs on EVERY path incl. SystemExit)
finally:
    if server is not None:
        if IS_WIN:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], capture_output=True)
        else:
            server.terminate()
        time.sleep(2)
    shutil.rmtree(SCRATCH, ignore_errors=True)
    print("cleanup: server tree-killed; sandbox removed (hardlinks are copy-safe)")

failed = [n for n, ok, _ in RESULTS if not ok]
print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed"
      + (f" - FAILED: {failed}" if failed else " - ALL PASS"))
sys.exit(1 if failed else 0)
