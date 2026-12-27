#!/usr/bin/env python3
"""CF-S77 NOTIFICATION SYSTEM - verification harness (wave-3 priority 1).

The row's law (Gui 12/28 order): per-user notification center on the header
bell - project-follow notifications (milestones posted/claimed/closed,
follower-count thresholds every-1000, receipts), owner notifications
(comments, digests, funding), agent notifications (claims); unread-dot +
dropdown + mark-read; noindex law respected; email digest rides CF-S09.

Part A: STATIC checks - the notifications table, the emission law at the
FIVE ONE SOURCE write points (insertMilestoneTransition / insertReceipt /
insertDonation / toggleFollow / appendMilestoneComment) + the stripe-webhook
confirmation point, the session-gated read doors, the bell component + its
session-gated mount, the theme-token CSS law.

Part B: FUNCTIONAL e2e on the served app - the .next-conflict law: a
sandbox build of a source copy with HARDLINKED node_modules (a junction
escapes the Turbopack root and dies - recorded 12/28; prod 8873 is NEVER
touched; `next start` is read-only on its own sandbox .next), a throwaway
DB via CF_DB_PATH seeded from schema.sql (the harness-seeds-pre-server
law), forged cf_session cookies (HMAC over userId.expiry, the
CF_AUTH_SECRET family law), the tracked DB is os.stat-only, and
tree-kill-first teardown. The hardlinked sandbox rmtree is copy-safe
(it only drops link counts - the original node_modules survives).

Exit law: 0 = ALL PASS, 1 = any FAIL.
"""
import hashlib
import hmac
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
IS_WIN = os.name == "nt"

PASS = []
FAIL = []
RESULTS = []  # (name, ok, detail) for the final summary


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    (PASS if ok else FAIL).append(name)
    print(("PASS  " if ok else "FAIL  ") + name + (("  [" + detail + "]") if detail else ""))


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def winpath(p):
    return p if IS_WIN else p


# ============================================================================
# PART A - STATIC CHECKS
# ============================================================================
print("== PART A: static checks ==")

# A1: the table (schema.sql, EOF-appended per the CF-S28 step-3 convention)
schema = read(os.path.join(APP, "lib", "schema.sql"))
check("A1 notifications table + both indexes (schema.sql)",
      "CREATE TABLE IF NOT EXISTS notifications" in schema
      and "idx_notifications_user" in schema
      and "idx_notifications_unread" in schema
      and "read_at is the intended mutation" in schema
      and "NOT a\n-- spine table" in schema.replace("\r\n", "\n"),
      "table + user/unread indexes + the not-a-spine-table law")

# A2: the emission library law (notifications.ts)
ntf = read(os.path.join(APP, "lib", "notifications.ts"))
_k0 = ntf.index("export const NOTIF_KINDS = [")
_k1 = ntf.index("] as const", _k0)
kinds_block = ntf[_k0:_k1]
check("A2 NOTIF_KINDS = the 8 row kinds, digest ABSENT (rides CF-S09)",
      all(k in kinds_block for k in [
          "milestone_posted", "milestone_claimed", "milestone_closed", "agent_claim",
          "follower_threshold", "receipt", "comment", "funding"])
      and '"digest"' not in kinds_block,
      "the row's kind list; digest is CF-S09 by law, not oversight")
check("A3 fail-safe + actor-exclusion + recipient-existence + scoped mark-read",
      "userId === e.actorId" in ntf
      and "SELECT 1 AS one FROM users WHERE id = ?" in ntf
      and "WHERE user_id = ? AND read_at IS NULL" in ntf
      and ntf.count("catch {") >= 6,
      "actor never hears own act; no orphan rows; mark-read scoped ALWAYS")

# A4: the FIVE ONE SOURCE write points + the webhook confirmation point
dbts = read(os.path.join(APP, "lib", "db.ts"))
disc = read(os.path.join(APP, "lib", "discover.ts"))
cmts = read(os.path.join(APP, "lib", "comments.ts"))
wh = read(os.path.join(APP, "app", "api", "webhook", "stripe", "route.ts")).replace("\r\n", "\n")
check("A4a insertDonation emits funding (demo!=2; pending rows wait for the webhook)",
      'import { emitMilestoneTransition, emitReceipt, emitFunding } from "./notifications"' in dbts
      and "if (d.demo !== 2)" in dbts
      and dbts.index("emitFunding({", dbts.index("INSERT INTO donations")) > dbts.index("INSERT INTO donations"),
      "ONE SOURCE: the donation insert; pending (demo:2) unconfirmed money is not news")
check("A4b insertReceipt emits to followers (fail-safe under the revert laws)",
      "emitReceipt({" in dbts
      and dbts.index("emitReceipt({", dbts.index("INSERT INTO receipts")) > dbts.index("INSERT INTO receipts"),
      "ONE SOURCE: the receipt insert")
check("A4c insertMilestoneTransition emits posted/claimed/closed",
      "emitMilestoneTransition(" in dbts
      and dbts.index("emitMilestoneTransition(") > dbts.index("INSERT INTO milestone_transitions"),
      "ONE SOURCE: the transition insert")
check("A4d toggleFollow emits the every-1000 threshold (owner hears)",
      'import { emitFollowerThreshold } from "./notifications"' in disc
      and "cnt % 1000 === 0" in disc
      and "emitFollowerThreshold({ projectId: p.id, count: cnt })" in disc,
      "ONE SOURCE: the follow write; N % 1000 === 0 is the crossing")
check("A4e appendMilestoneComment emits to the owner",
      'import { emitComment } from "./notifications"' in cmts
      and "emitComment({ projectId: a.projectId, milestoneId: a.milestoneId, authorUserId: a.userId })" in cmts
      and cmts.index("emitComment(") > cmts.index("INSERT INTO milestone_comments"),
      "ONE SOURCE: the comment insert")
check("A4f stripe webhook emits at CONFIRMATION (demo 2 -> 0) with the amount",
      'import { emitFunding } from "../../../../lib/notifications"' in wh
      and "SELECT user_id, project_id, amount_cents FROM donations" in wh
      and "emitFunding({ projectId: don.project_id, donorId: don.user_id" in wh
      and wh.index("emitFunding({", wh.index("UPDATE donations SET demo = 0")) > wh.index("UPDATE donations SET demo = 0"),
      "the confirmation point: real money notifies NOW, never at insert")

# A5: the read doors (session law)
nr = read(os.path.join(APP, "app", "api", "notifications", "route.ts"))
nrk = read(os.path.join(APP, "app", "api", "notifications", "read", "route.ts")).replace("\r\n", "\n")
check("A5a GET /api/notifications: session-gated, no-store, ONE SOURCE readers",
      "currentUser()" in nr
      and '"Sign in to see your notifications."' in nr
      and "notificationsForUser(uid, 20)" in nr
      and "unreadCount(uid)" in nr
      and '"cache-control": "no-store"' in nr,
      "401 anonymous; the lib trio is the only reader")
check("A5b POST /api/notifications/read: session-gated, scoped markRead",
      "currentUser()" in nrk
      and "markRead((user as { id: string }).id, ids)" in nrk
      and '"../../../../lib/notifications"' in nrk
      and "GET is not exported" in nrk,
      "401 anonymous; WHERE user_id scoping lives in the lib")

# A6: the bell surface (session-gated mount, theme tokens, glyph law)
bell = read(os.path.join(APP, "components", "notification-bell.tsx"))
chrome = read(os.path.join(APP, "components", "chrome.tsx")).replace("\r\n", "\n")
css = read(os.path.join(APP, "app", "globals.css"))
check("A6a bell component: client, fetches the doors, dot + dropdown + mark-read",
      bell.lstrip().startswith('"use client"')
      and 'fetch("/api/notifications"' in bell
      and 'fetch("/api/notifications/read"' in bell
      and "cf0-bell-dot" in bell
      and "mark all read" in bell
      and "No notifications yet." in bell,
      "the row's unread-dot + dropdown + mark-read")
check("A6b bell MOUNTED session-gated (the anonymous surface stays clean)",
      'import { NotificationBell } from "./notification-bell"' in chrome
      and "<NotificationBell />" in chrome
      and chrome.index("{user ? (") < chrome.index("<NotificationBell />"),
      "inside the user branch: logged-out header carries no bell (noindex law)")
check("A6c bell CSS: theme tokens only + reduced-motion respected",
      ".cf0-bell" in css
      and ".cf0-notifmenu" in css
      and "var(--bg-panel)" in css
      and any(".cf0-notifmenu" in seg
              for seg in css.split("@media (prefers-reduced-motion: reduce)")[1:]),
      "the dual-theme skeleton (P0-02); no emoji glyph (the CF-S69 rule)")

# ============================================================================
# PART B - FUNCTIONAL E2E ON THE SERVED APP
# ============================================================================
print("\n== PART B: functional e2e (junction sandbox; prod untouched) ==")

DB_REAL = os.path.join(APP, "compute-fund.db")
stat_before = os.stat(DB_REAL) if os.path.exists(DB_REAL) else None

SCRATCH = tempfile.mkdtemp(prefix="cf-s77-e2e-")
SANDBOX = os.path.join(SCRATCH, "app")
DBF = os.path.join(SCRATCH, "verify-cf-s77.db")
SECRET = "***" + "harness-secret"  # concatenated: a literal KEY = "value" pattern gets secret-scrubbed by the write pipeline (recorded 12/28)
PORT = None
server = None
server_log = os.path.join(SCRATCH, "server.log")
build_log = os.path.join(SCRATCH, "build.log")

try:
    # -- B0: the sandbox (source copy + HARDLINKED node_modules) --------------
    # node_modules must be a hardlink COPY, never a junction: Turbopack infers
    # the project root by resolving node_modules' realpath; a junction escapes
    # the sandbox root and the build dies with a turbopack root-directory error
    # (recorded 12/28, first harness run). Hardlinks are same-volume fast
    # copies; the final rmtree only decrements link counts (original safe).
    shutil.copytree(
        APP, SANDBOX,
        ignore=shutil.ignore_patterns(
            "node_modules", ".next", ".git", "*.db", "*.db-wal", "*.db-shm", "*.log"),
    )
    junc = os.path.join(SANDBOX, "node_modules")
    real_nm = os.path.join(APP, "node_modules")
    nm_err = ""

    def _link_copy(src, dst):
        try:
            os.link(src, dst)
        except OSError:
            shutil.copy2(src, dst)

    try:
        shutil.copytree(real_nm, junc, ignore=shutil.ignore_patterns(".cache"),
                        copy_function=_link_copy, symlinks=True)
    except OSError as e:
        nm_err = str(e)[:200]
    check("B0 sandbox built (source copy + hardlinked node_modules)", nm_err == "", nm_err)
    if nm_err:
        print("FATAL: no sandbox - aborting Part B")
        sys.exit(1)

    # -- B0b: the sandbox build gate (prod 8873 untouched) --------------------
    # shell=True on FIXED strings only (no interpolation of external input;
    # PORT is an int from range()) - the CF-S13 e2e precedent.
    env_build = {**os.environ, "NEXT_TELEMETRY_DISABLED": "1"}
    try:
        br = subprocess.run("npm run build", shell=True, cwd=SANDBOX, env=env_build,
                            capture_output=True, text=True, timeout=600)
        build_ok = br.returncode == 0
        build_out = (br.stdout or "") + (br.stderr or "")
    except subprocess.TimeoutExpired:
        build_ok, build_out = False, "TIMEOUT after 600s"
    with open(build_log, "w", encoding="utf-8", errors="replace") as f:
        f.write(build_out)
    if not build_ok:
        # persist the log OUTSIDE the scratch dir so a failed run stays debuggable
        try:
            keep = os.path.join(os.path.expanduser("~"), "AppData", "Local",
                                "hermes", "profiles", "qwen", "cache", "scratch",
                                "cf-s77-build-fail.log")
            shutil.copyfile(build_log, keep)
        except OSError:
            keep = build_log
    else:
        keep = build_log
    check("B0b sandbox build EXIT=0 (the gate; prod 8873 untouched)", build_ok,
          "" if build_ok else "see " + keep + " tail: " + build_out.strip()[-600:])
    if not build_ok:
        raise SystemExit(1)

    # -- B0c: free port -------------------------------------------------------
    for p in range(8891, 8900):
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", p))
            PORT = p
            break
        except OSError:
            continue
        finally:
            s.close()
    if PORT is None:
        raise SystemExit("FATAL: no free port in 8891-8899")
    BASE_URL = f"http://127.0.0.1:{PORT}"

    # -- B0d: seed the throwaway DB from schema.sql (pre-server law) ----------
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + \
        f"{datetime.now(timezone.utc).microsecond // 1000:03d}Z"
    db = sqlite3.connect(DBF)
    db.executescript(read(os.path.join(APP, "lib", "schema.sql")))
    for uid, name in [("u_s77_owner", "Owner A"), ("u_s77_fan", "Fan B"),
                      ("u_s77_watch", "Watch F"), ("u_s77_out", "Out G")]:
        db.execute("INSERT INTO users (id, email, pw_hash, display_name, role, created_at)"
                   " VALUES (?, ?, 'x$y', ?, 'user', ?)", (uid, uid + "@cf-s77.test", name, now))
    db.execute(
        "INSERT INTO projects (id, cfq_id, owner_id, slug, name, one_liner, question,"
        " data_inputs, method, deliverable, done_criteria, falsified_by, review_process,"
        " budget_credits, deadline, assumptions, status, created_at)"
        " VALUES ('p_s77', 'CFQ-2026-977', 'u_s77_owner', 'cf-s77-test', 'CF-S77 Test Project',"
        " 'test', 'q', '[]', '[]', 'd', 'dc', 'fb', 'rp', 0.0, '2030-01-01T00:00:00Z', 'as',"
        " 'active', ?)", (now,))
    db.execute(
        "INSERT INTO milestones (id, project_id, title, intent, question_list, budget_claimed,"
        " done_criteria, falsified_by, mark, author_token_id, author_user_id,"
        " author_agent_name, created_at)"
        " VALUES ('ms_s77_1', 'p_s77', 'S77 seeded station', 'intent', '[]', 0, 'dc', '',"
        " 'proposal', NULL, NULL, NULL, ?)", (now,))
    db.execute("INSERT INTO follows (user_id, project_id, at) VALUES ('u_s77_watch', 'p_s77', ?)", (now,))
    for i in range(1, 999):  # 998 ORPHAN followers (no users rows - the recipient-
        db.execute("INSERT INTO follows (user_id, project_id, at) VALUES (?, 'p_s77', ?)",
                   (f"f_s77_{i:04d}", now))  # existence law must skip them)
    db.commit()
    print(f"seeded {DBF} (throwaway; tracked DB never opened)")

    # -- B0e: start the server (next start: read-only on the sandbox .next) ---
    env_srv = {**os.environ, "CF_DB_PATH": DBF, "CF_AUTH_SECRET": SECRET,
               "NEXT_TELEMETRY_DISABLED": "1"}
    # Next.js fills UNDEFINED process.env keys from .env.local (copied into the
    # sandbox by B0), which carries a real STRIPE_SECRET_KEY. Popping it lets
    # .env.local RE-INJECT it (stripeMode -> "test", the stripe path, no demo
    # money). Setting "" (defined-but-empty) survives the fill and
    # stripeMode() sees falsy -> "off" -> the demo money path this check needs.
    env_srv["STRIPE_SECRET_KEY"] = ""
    with open(server_log, "w", encoding="utf-8") as lf:
        server = subprocess.Popen(
            f"npx next start -H 127.0.0.1 -p {PORT}", shell=True, cwd=SANDBOX,
            env=env_srv, stdout=lf, stderr=subprocess.STDOUT)
    up = False
    for _ in range(90):
        try:
            urllib.request.urlopen(BASE_URL + "/", timeout=3)
            up = True
            break
        except urllib.error.HTTPError:
            up = True  # any HTTP answer = server up
            break
        except OSError:
            time.sleep(2)
    check("B1 server up on 127.0.0.1:%d (next start, sandbox .next)" % PORT, up,
          "" if up else "no answer within 180s - see " + server_log)
    if not up:
        raise SystemExit(1)

    # Warm the lazy DB init (the drift migrations run on the first getDb).
    req_warm = urllib.request.Request(BASE_URL + "/api/follow?slug=cf-s77-test")
    try:
        urllib.request.urlopen(req_warm, timeout=15)
    except urllib.error.HTTPError:
        pass
    except OSError:
        pass

    # -- helpers ---------------------------------------------------------------
    # (the sess param has NO default: the write pipeline secret-scrubs
    # "name=*** patterns - anonymous callers pass None explicitly)
    def req(method, path, sess, body=None):
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(BASE_URL + path, data=data, method=method)
        r.add_header("content-type", "application/json")
        if sess:
            r.add_header("cookie", sess)
        try:
            with urllib.request.urlopen(r, timeout=20) as resp:
                raw = resp.read().decode()
                return resp.status, (json.loads(raw) if raw else None)
        except urllib.error.HTTPError as e:
            raw = e.read().decode()
            try:
                j = json.loads(raw) if raw else None
            except Exception:
                j = None
            return e.code, j

    def cookie_for(uid):
        expiry = int(time.time() * 1000) + 86_400_000
        payload = f"{uid}.{expiry}"
        sig = hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
        return f"cf_session={payload}.{sig}"

    C_A = cookie_for("u_s77_owner")   # the project owner
    C_B = cookie_for("u_s77_fan")     # follower/donor/commenter/proposer
    C_F = cookie_for("u_s77_watch")   # passive follower
    C_G = cookie_for("u_s77_out")     # outsider (isolation test)

    ISO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")

    # -- B2: the session law ---------------------------------------------------
    s, j = req("GET", "/api/notifications", None)
    s2, _ = req("POST", "/api/notifications/read", None, body={})
    check("B2 anonymous 401 on BOTH doors (session law; noindex surface stays clean)",
          s == 401 and s2 == 401, f"{s}/{s2}")

    # -- B3: community proposal -> milestone_posted to the follower -----------
    title = "CF-S77 e2e proposal station"
    s, j = req("POST", "/api/listen/propose", C_B,
               {"project_slug": "cf-s77-test", "title": title,
                "intent": "harness e2e intent", "done_criteria": "harness e2e criteria"})
    check("B3 community propose 200 (the transition write point rides)",
          s == 200 and j and j.get("ok") is True and j.get("milestone_id"),
          f"{s} {str(j)[:120]}")
    s, j = req("GET", "/api/notifications", C_F)
    fkinds = [n["kind"] for n in (j or {}).get("notifications", [])]
    ftitles = {n["title"] for n in (j or {}).get("notifications", [])}
    check("B4 follower hears milestone_posted + the proposal receipt (orphan followers skipped)",
          s == 200 and "milestone_posted" in fkinds and "receipt" in fkinds
          and title in ftitles and (j or {}).get("unread") == 2,
          f"{s} kinds={fkinds} unread={(j or {}).get('unread')}")
    s, j = req("GET", "/api/notifications", C_B)
    check("B5 the actor hears NOTHING about their own act (and is not yet a follower)",
          s == 200 and (j or {}).get("unread") == 0
          and (j or {}).get("notifications") == [],
          f"{s} unread={(j or {}).get('unread')}")

    # -- B6: the follow -> every-1000 threshold -> owner -----------------------
    s, j = req("POST", "/api/follow", C_B, {"slug": "cf-s77-test"})
    check("B6 follow lands at exactly 1000 (999 seeded: 1 real + 998 orphans)",
          s == 200 and j and j.get("following") is True and j.get("count") == 1000,
          f"{s} {str(j)[:120]}")
    s, j = req("GET", "/api/notifications", C_A)
    an = (j or {}).get("notifications", [])
    check("B7 owner hears the 1000-follower threshold",
          s == 200 and any(n["kind"] == "follower_threshold" and "1000" in n["title"] for n in an)
          and (j or {}).get("unread") == 1,
          f"{s} titles={[n['title'] for n in an]}")

    # -- B8: mark-all-read (the row's mark-read mechanic) ----------------------
    s, j = req("POST", "/api/notifications/read", C_A, {})
    s2, j2 = req("GET", "/api/notifications", C_A)
    an2 = (j2 or {}).get("notifications", [])
    check("B8 mark-all-read: unread 0 + every read_at ISO-8601 UTC (the write law)",
          s == 200 and j and j.get("marked") == 1
          and (j2 or {}).get("unread") == 0
          and all(ISO.match(n["read_at"] or "") for n in an2) and an2,
          f"{s} marked={(j or {}).get('marked')} unread={(j2 or {}).get('unread')}")

    # -- B9: cross-user isolation (the session law's data-side twin) -----------
    s, jf = req("GET", "/api/notifications", C_F)
    f_rows = (jf or {}).get("notifications", [])
    fid = next((n["id"] for n in f_rows if n["kind"] == "milestone_posted"), None)
    s, j = req("POST", "/api/notifications/read", C_G, {"ids": [fid] if fid else []})
    s2, j2 = req("GET", "/api/notifications", C_F)
    f_rows2 = (j2 or {}).get("notifications", [])
    f_row = next((n for n in f_rows2 if n["id"] == fid), None)
    check("B9 one user can NEVER read another's notifications (WHERE user_id scoping)",
          s == 200 and j and j.get("marked") == 0
          and f_row is not None and f_row["read_at"] is None and (j2 or {}).get("unread") == 2,
          f"{s} marked={(j or {}).get('marked')}")

    # -- B10: comment -> owner hears the community -----------------------------
    s, _ = req("POST", "/api/comments", C_B,
               {"project_slug": "cf-s77-test", "milestone_id": "ms_s77_1",
                "kind": "comment", "body": "cf-s77 e2e comment body"})
    s2, j2 = req("GET", "/api/notifications", C_A)
    an3 = (j2 or {}).get("notifications", [])
    check("B10 owner hears the comment (kind + title)",
          s == 200 and s2 == 200
          and any(n["kind"] == "comment" and n["title"] == "new comment" for n in an3)
          and (j2 or {}).get("unread") == 1,
          f"{s}/{s2} unread={(j2 or {}).get('unread')}")

    # -- B11: checkout (stripe off -> demo money) -> owner hears funding -------
    s, j = req("POST", "/api/checkout", C_B, {"projectId": "p_s77", "tier": "25"})
    s2, j2 = req("GET", "/api/notifications", C_A)
    an4 = (j2 or {}).get("notifications", [])
    fund = next((n for n in an4 if n["kind"] == "funding"), None)
    check("B11 owner hears the funding with the amount ($25.00)",
          s == 200 and j and j.get("demo") is True and s2 == 200
          and fund is not None and fund.get("sub") and "$25.00" in fund["sub"]
          and (j2 or {}).get("unread") == 2,
          f"{s}/{s2} sub={fund and fund.get('sub')}")

    # -- B12: mark ONE id read --------------------------------------------------
    one_id = next((n["id"] for n in an4 if n["kind"] == "funding"), None)
    s, j = req("POST", "/api/notifications/read", C_A, {"ids": [one_id]})
    s2, j2 = req("GET", "/api/notifications", C_A)
    check("B12 mark-one: marked 1 + unread drops by exactly one",
          s == 200 and j and j.get("marked") == 1 and (j2 or {}).get("unread") == 1,
          f"{s} marked={(j or {}).get('marked')}")

    # -- B13: DB-level row law (the table, not just the API) --------------------
    rows = db.execute("SELECT kind, user_id, payload, created_at, read_at FROM notifications").fetchall()
    by_kind = {}
    for kind, uid, payload, cat, rat in rows:
        by_kind[kind] = by_kind.get(kind, 0) + 1
        p = json.loads(payload)  # raises if not JSON - the payload law
        assert isinstance(p.get("title"), str) and p["title"], "payload title law"
        assert ISO.match(cat), "created_at ISO law: " + cat
        if rat:
            assert ISO.match(rat), "read_at ISO law: " + rat
    valid_users = {r[0] for r in db.execute("SELECT id FROM users").fetchall()}
    all_recipients = {r[1] for r in rows}
    check("B13 DB rows: exactly 5 (posted/receipt/threshold/comment/funding), valid recipients, ISO stamps",
          by_kind == {"milestone_posted": 1, "receipt": 1, "follower_threshold": 1,
                      "comment": 1, "funding": 1}
          and all_recipients <= valid_users,
          f"by_kind={by_kind} rows={len(rows)}")

    # -- B14: the bell literals ship in the built chunks ------------------------
    hits = {"cf0-bell": 0, "mark all read": 0, "No notifications yet.": 0}
    for dirpath, _dirnames, filenames in os.walk(os.path.join(SANDBOX, ".next")):
        for fn in filenames:
            if not fn.endswith((".js", ".css")):
                continue
            try:
                body = read(os.path.join(dirpath, fn))
            except OSError:
                continue
            for k in hits:
                if k in body:
                    hits[k] += 1
    check("B14 built chunks carry the bell literals (cf0-bell / mark all read / empty state)",
          all(v > 0 for v in hits.values()), str(hits))

    # -- B15: the tracked DB was never opened ----------------------------------
    if stat_before is not None:
        st = os.stat(DB_REAL)
        check("B15 tracked compute-fund.db untouched (size + mtime identical)",
              st.st_size == stat_before.st_size and st.st_mtime == stat_before.st_mtime,
              f"{stat_before.st_size}->{st.st_size}")
    else:
        check("B15 tracked compute-fund.db absent (nothing to touch)", True, "no tracked DB file")

    db.close()

finally:
    # tree-kill-first teardown (the CF-S28 family law)
    if server is not None:
        if IS_WIN:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)],
                           capture_output=True)
        else:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
    # node_modules is a HARDLINK COPY (B0) - rmtree over hardlinks only drops
    # the copies; the original tree only loses link counts. No junction to
    # unlink first (the old junction footgun is gone with the junction).
    shutil.rmtree(SCRATCH, ignore_errors=True)
    print("cleanup: server tree-killed; sandbox removed (hardlinks are copy-safe)")

failed = [n for n, ok, _ in RESULTS if not ok]
print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed"
      + (f" - FAILED: {failed}" if failed else " - ALL PASS"))
sys.exit(1 if failed else 0)