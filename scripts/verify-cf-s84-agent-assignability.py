#!/usr/bin/env python3
"""CF-S84 harness: AGENT-ASSIGNMENT VISIBILITY.

Spec of record: docs/SPECS/AGENT-ASSIGNMENT-VISIBILITY.md - the cards under
the map render from the ledger live; this adds the WORKER dimension: in-
progress cards carry the assigned agent id + the model it ran + a LIVE badge
probed from the canonical signals heartbeat (< 15 min = running, never
guessed); unclaimed cards carry an ADVISORY suggested line; and the project
owner operates the reassignment dropdown + a RECEIPTED claim-cancel through
the CF-S48 event family.

Part A: STATIC - lib/agent-visibility.ts (the heartbeat law + the resolution
order + the honest model stamp + the advisory suggestion), the read door
(GET /api/milestones/assignments), the owner-only receipted claim-cancel door
(POST /api/milestones/cancel-claim), and the card surface wiring (worker
line, LIVE badge, SUGGESTED advisory, the dropdown + APPLY + CANCEL CLAIM).

Part B: FUNCTIONAL e2e on the served app - the S77 hardlink-sandbox recipe
(junction-free node_modules hardlink copy; prod 8873 NEVER touched;
`next start` on the sandbox .next; throwaway DB via CF_DB_PATH; forged
cf_session cookies; tree-kill teardown). The heartbeat is driven through
CF_SIGNALS_PATH pointed at a controlled scratch file (fresh -> LIVE, then
rewritten stale -> NOT live, read per request).

Exit: 0 = ALL PASS, 1 = any FAIL.
"""
import hashlib
import hmac
import json
import os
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

PASS, FAIL, RESULTS = [], [], []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    (PASS if ok else FAIL).append(name)
    print(("PASS  " if ok else "FAIL  ") + name + (("  [" + detail + "]") if detail else ""))


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


# ============================================================================
# PART A - STATIC CHECKS
# ============================================================================
print("== PART A: static checks ==")

vis = read(os.path.join(APP, "lib", "agent-visibility.ts"))
check("A1 heartbeat law: LIVE = generated_at < 15 min; every failure mode not-live",
      "LIVE_MAX_AGE_MIN = 15" in vis and "SIGNALS_LAW" in vis and "never guessed" in vis
      and vis.count("return") >= 6,
      "absent/unreadable/garbled/unparseable each fall through to live=false")
check("A2 resolution order: assignment (CF-S48) -> claim stamp (CF-S13) -> honest worker",
      "milestone_assignments" in vis and "transition = 'claimed'" in vis
      and 'source: "assignment"' in vis and 'source: "claim"' in vis,
      "the owner's current direction wins; the spine claim stamp is the fallback")
check("A3 model stamp: the receipts' engine, honest null - never guessed",
      "FROM receipts WHERE project_id = ? AND milestone_id = ?" in vis
      and "ORDER BY rowid DESC LIMIT 1" in vis,
      "the latest milestone-bound receipt's model")
check("A4 SUGGESTED advisory: past performance only, honest absence, never constrains",
      "suggestionFor" in vis and "outcome = 'success'" in vis and "advisory only" in vis,
      "no verified runs on the project = the line simply does not appear")

ar = read(os.path.join(APP, "app", "api", "milestones", "assignments", "route.ts"))
check("A5 read door: ids-driven, no invented rows, owner slots owner-only",
      "readHeartbeat" in ar and "visibilityRowsFor" in ar and "agentsForProject" in ar
      and "manageable: isOwner" in ar and "Unknown project." in ar,
      "the ledger rows come from the card; the agent list never rides a stranger's payload")

cc = read(os.path.join(APP, "app", "api", "milestones", "cancel-claim", "route.ts")).replace("\r\n", "\n")
check("A6 claim-cancel door: session-owner, receiptedWrite verb 'cancel', owner-voice, to_state planned",
      "currentUser()" in cc and 'verb: "cancel"' in cc and '"owner-voice"' in cc
      and 'to_state: "planned"' in cc and "receiptedWrite({" in cc
      and "transition: \"cancelled\"" in cc,
      "the CF-S48 event family: receipt + event + transition in ONE transaction")
check("A7 kill-switch law intact: DONE immutable + nothing-to-cancel + reason as data",
      'to_state === "delivered"' in cc and "never force-flipped" in cc
      and 'to_state !== "claimed"' in cc and "reason:" in cc,
      "the 409s name the law; the ledger-manual rows are edited in the ledger, never here")

cards = read(os.path.join(APP, "app", "project", "[slug]", "milestone-cards.tsx")).replace("\r\n", "\n")
check("A8 card surface: worker line + LIVE badge + SUGGESTED advisory",
      "AGENT " in cards and "LIVE" in cards and "SUGGESTED:" in cards and "advisory" in cards
      and "api/milestones/assignments" in cards,
      "the payload is rendered honestly; a failed fetch = no worker line")
check("A9 owner dropdown + submit: APPLY rides the CF-S48 door, CANCEL CLAIM rides the receipted door",
      "doors.reassign" in cards and "doors.cancel_claim" in cards
      and "agent_token_id: pick" in cards and "CANCEL CLAIM" in cards,
      "the doors are read from the server payload - never guessed client-side")

# ============================================================================
# PART B - FUNCTIONAL E2E ON THE SERVED APP
# ============================================================================
print("\n== PART B: functional e2e (junction sandbox; prod untouched) ==")

DB_REAL = os.path.join(APP, "compute-fund.db")
stat_before = os.stat(DB_REAL)

SCRATCH = tempfile.mkdtemp(prefix="cf-s84-e2e-")
SANDBOX = os.path.join(SCRATCH, "app")
DBF = os.path.join(SCRATCH, "verify-cf-s84.db")
HB = os.path.join(SCRATCH, "SIGNALS.json")
SECRET = "***" + "harness-secret"
PORT, server = None, None


def hb_write(fresh: bool):
    # generated_at in the canonical writer's local form; fresh = now-1min,
    # stale = now-20min (> the 15-min window both ways).
    from datetime import timedelta
    dt = datetime.now() - timedelta(minutes=1 if fresh else 20)  # LOCAL time - the canonical writer's format
    stamp = dt.strftime("%Y-%m-%d %H:%M:%S")
    with open(HB, "w", encoding="utf-8") as f:
        json.dump({"generated_at": stamp, "brain_idle_min": 0.2, "decision": "running",
                   "note": "harness-controlled heartbeat", "prev_hash": "0" * 16, "hash": "1" * 16}, f)


try:
    shutil.copytree(APP, SANDBOX,
                    ignore=shutil.ignore_patterns("node_modules", ".next", ".git", "*.db", "*.db-wal", "*.db-shm", "*.log"))
    junc, real_nm = os.path.join(SANDBOX, "node_modules"), os.path.join(APP, "node_modules")

    def _link_copy(src, dst):
        try:
            os.link(src, dst)
        except OSError:
            shutil.copy2(src, dst)

    try:
        shutil.copytree(real_nm, junc, ignore=shutil.ignore_patterns(".cache"), copy_function=_link_copy, symlinks=True)
        check("B0 sandbox built (source copy + hardlinked node_modules)", True)
    except OSError as e:
        check("B0 sandbox built (source copy + hardlinked node_modules)", False, str(e)[:200])
        raise SystemExit(1)

    env_build = {**os.environ, "NEXT_TELEMETRY_DISABLED": "1"}
    try:
        br = subprocess.run("npm run build", shell=True, cwd=SANDBOX, env=env_build, capture_output=True, text=True, timeout=900)
        build_ok, build_out = br.returncode == 0, (br.stdout or "") + (br.stderr or "")
    except subprocess.TimeoutExpired:
        build_ok, build_out = False, "TIMEOUT after 900s"
    build_log = os.path.join(SCRATCH, "build.log")
    with open(build_log, "w", encoding="utf-8", errors="replace") as f:
        f.write(build_out)
    check("B0b sandbox build EXIT=0 (the gate; prod 8873 untouched)", build_ok,
          "" if build_ok else build_out.strip()[-500:])
    if not build_ok:
        raise SystemExit(1)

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

    # -- seed (harness-seeds-pre-server law) ----------------------------------
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{datetime.now(timezone.utc).microsecond // 1000:03d}Z"
    db = sqlite3.connect(DBF)
    db.executescript(read(os.path.join(APP, "lib", "schema.sql")))
    db.execute("INSERT INTO users (id,email,pw_hash,display_name,role,created_at) VALUES (?,?,?,?, 'user', ?)",
               ("u_s84_owner", "o@cf-s84.test", "x$y", "Owner", now))
    db.execute("INSERT INTO users (id,email,pw_hash,display_name,role,created_at) VALUES (?,?,?,?, 'user', ?)",
               ("u_s84_str", "s@cf-s84.test", "x$y", "Stranger", now))
    db.execute("INSERT INTO projects (id,cfq_id,owner_id,slug,name,one_liner,question,data_inputs,method,deliverable,"
               "done_criteria,falsified_by,review_process,budget_credits,deadline,assumptions,status,created_at)"
               " VALUES ('p_s84','CFQ-2026-984','u_s84_owner','cf-s84-test','S84 Test','t','q','[]','[]','d','dc','fb','rp',0,'2030-01-01T00:00:00Z','as','active',?)", (now,))
    # the spine: ms CLAIMED by agent; ms_done DELIVERED; ms_open planned
    for mid, title in [("ms_s84_live", "claimed station"), ("ms_s84_done", "delivered station"), ("ms_s84_open", "open station")]:
        db.execute("INSERT INTO milestones (id,project_id,title,intent,question_list,budget_claimed,done_criteria,"
                   "falsified_by,mark,author_token_id,author_user_id,author_agent_name,created_at)"
                   " VALUES (?,?,?,?,0,'dc','','',NULL,NULL,NULL,NULL,?)", (mid, "p_s84", title, "intent", now))
        db.execute("INSERT INTO milestone_transitions (id,milestone_id,project_id,transition,from_state,to_state,"
                   "agent_token_id,author_user_id,author_agent_name,actor_type,actor_ref,ts)"
                   " VALUES (?,?,?,'proposed',NULL,'planned',NULL,NULL,NULL,NULL,NULL,?)", (f"mtr_{mid}_0", mid, "p_s84", now))
    db.execute("INSERT INTO milestone_transitions (id,milestone_id,project_id,transition,from_state,to_state,"
               "agent_token_id,author_user_id,author_agent_name,actor_type,actor_ref,ts)"
               " VALUES ('mtr_s84_live_1','ms_s84_live','p_s84','claimed','planned','claimed','cfa_s84_tok','u_s84_owner','Qwen-4','agent','cfa_s84_tok',?)", (now,))
    db.execute("INSERT INTO milestone_transitions (id,milestone_id,project_id,transition,from_state,to_state,"
               "agent_token_id,author_user_id,author_agent_name,actor_type,actor_ref,outcome,ts)"
               " VALUES ('mtr_s84_done_1','ms_s84_done','p_s84','claimed','planned','claimed','cfa_s84_tok','u_s84_owner','Qwen-4','agent','cfa_s84_tok',NULL,?)", (now,))
    db.execute("INSERT INTO milestone_transitions (id,milestone_id,project_id,transition,from_state,to_state,"
               "agent_token_id,author_user_id,author_agent_name,actor_type,actor_ref,outcome,ts)"
               " VALUES ('mtr_s84_done_2','ms_s84_done','p_s84','closed','claimed','delivered','cfa_s84_tok','u_s84_owner','Qwen-4','agent','cfa_s84_tok','delivered',?)", (now,))
    db.execute("INSERT INTO receipts (id,project_id,cfq_id,ts,model,kind,tokens_in,tokens_out,cost_usd,outcome,output_hash,"
               "api_key_id,agent_token_id,milestone_id) VALUES ('rcp_s84_1','p_s84','CFQ-2026-984',?,'glm-5-flash:cloud','generation',100,200,0.01,'success',"
               "'milestone:close:ms_s84_done',NULL,NULL,'ms_s84_done')", (now,))
    db.execute("INSERT INTO agent_tokens (id,project_id,user_id,agent_name,token_hash,scopes,created_at,last_used_at,revoked_at)"
               " VALUES ('cfa_s84_tok','p_s84','u_s84_owner','Qwen-4',?,?,'[\"claim\",\"close\"]',?,NULL)", (("ab" * 32), now, now))
    db.commit()
    print(f"seeded {DBF}")

    hb_write(True)  # fresh by default; the stale case rewrites below
    env_srv = {**os.environ, "CF_DB_PATH": DBF, "CF_AUTH_SECRET": SECRET, "CF_SIGNALS_PATH": HB,
               "NEXT_TELEMETRY_DISABLED": "1", "STRIPE_SECRET_KEY": ""}
    server_log = os.path.join(SCRATCH, "server.log")
    with open(server_log, "w", encoding="utf-8") as lf:
        server = subprocess.Popen(f"npx next start -H 127.0.0.1 -p {PORT}", shell=True, cwd=SANDBOX,
                                  env=env_srv, stdout=lf, stderr=subprocess.STDOUT)
    up = False
    for _ in range(90):
        try:
            urllib.request.urlopen(BASE_URL + "/", timeout=3)
            up = True
            break
        except urllib.error.HTTPError:
            up = True
            break
        except OSError:
            time.sleep(2)
    check(f"B1 server up on 127.0.0.1:{PORT} (CF_SIGNALS_PATH -> scratch heartbeat; prod untouched)", up)
    if not up:
        raise SystemExit(1)

    def req(method, path, sess, body=None):
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(BASE_URL + path, data=data, method=method)
        r.add_header("content-type", "application/json")
        if sess:
            r.add_header("cookie", sess)
        try:
            with urllib.request.urlopen(r, timeout=30) as resp:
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

    C_O, C_S = cookie_for("u_s84_owner"), cookie_for("u_s84_str")
    ASSIGN = "/api/milestones/assignments?project=cf-s84-test&ids=" + \
        "ms_s84_live%2Cms_s84_done%2Cms_s84_open"

    # -- B2: the read door (worker resolution + heartbeat LIVE) ----------------
    s, j = req("GET", ASSIGN, None)
    rows = {r["milestone_id"]: r for r in (j or {}).get("rows", [])} if j else {}
    check("B2a read door: claim-stamp worker on the claimed card; the DELIVERED card carries the receipts' engine stamp",
          s == 200 and rows.get("ms_s84_live", {}).get("worker", {}).get("agent_name") == "Qwen-4"
          and rows["ms_s84_live"]["worker"]["source"] == "claim"
          and rows["ms_s84_live"]["worker"]["model"] is None
          and rows["ms_s84_done"]["worker"]["agent_name"] == "Qwen-4"
          and rows["ms_s84_done"]["worker"]["model"] == "glm-5-flash:cloud",
          f"status {s}; live={rows.get('ms_s84_live', {}).get('worker')}; done={rows.get('ms_s84_done', {}).get('worker')}")
    check("B2b LIVE badge TRUE on a fresh heartbeat (< 15 min; the canonical file is read per request)",
          rows and rows["ms_s84_live"]["worker"]["live"] is True and (j or {}).get("heartbeat", {}).get("live") is True,
          str((j or {}).get("heartbeat")))
    check("B2c open (unclaimed) card carries the ADVISORY suggestion and no worker stamp",
          rows.get("ms_s84_open", {}).get("suggested", {}).get("model") == "glm-5-flash:cloud"
          and "advisory" in (rows.get("ms_s84_open", {}).get("suggested", {}).get("note") or "")
          and rows.get("ms_s84_open", {}).get("worker", {}).get("agent_name") is None,
          f"open suggested = {rows and rows.get('ms_s84_open', {}).get('suggested')}")
    check("B2d a stranger sees NO agent list and NO doors (owner slots are owner-only)",
          (j or {}).get("manageable") is False and (j or {}).get("agents") == [] and (j or {}).get("doors") == {},
          "community views, owners operate")
    s2, j2 = req("GET", "/api/milestones/assignments?project=cf-s84-nope&ids=ms_s84_live", None)
    check("B2e unknown project 404 (existence never confirmed)", s2 == 404)

    # -- B3: the heartbeat is never guessed -----------------------------------
    hb_write(False)  # 20 min old now
    s, j = req("GET", ASSIGN, None)
    heart = (j or {}).get("heartbeat", {})
    check("B3 stale heartbeat (20 min) = live false on the payload AND the worker line",
          heart.get("live") is False and (j and j["rows"][0]["worker"]["live"] is False),
          str(heart))

    # -- B4: the RECEIPTED claim-cancel (owner door) ---------------------------
    s, j = req("POST", "/api/milestones/cancel-claim", None,
               body={"project_slug": "cf-s84-test", "milestone_id": "ms_s84_live"})
    s2, j2 = req("POST", "/api/milestones/cancel-claim", C_S,
                 body={"project_slug": "cf-s84-test", "milestone_id": "ms_s84_live"})
    check("B4a anonymous 401 + stranger 403 (session-owner law; the attribution carries)",
          s == 401 and s2 == 403, f"{s}/{s2}")
    s, j = req("POST", "/api/milestones/cancel-claim", C_O,
               body={"project_slug": "cf-s84-test", "milestone_id": "ms_s84_done"})
    s2, j2 = req("POST", "/api/milestones/cancel-claim", C_O,
                 body={"project_slug": "cf-s84-test", "milestone_id": "ms_s84_open"})
    check("B4b DONE rows immutable (409) + unclaimed rows have nothing to cancel (409)",
          s == 409 and s2 == 409, f"delivered {s} / open {s2}")
    s, j = req("POST", "/api/milestones/cancel-claim", C_O,
               body={"project_slug": "cf-s84-test", "milestone_id": "ms_s84_live", "reason": "reassigning to the faster lane"})
    check("B4c the claimed row cancels OK (ok+receipt_id; the response carries no receipt internals)",
          s == 200 and (j or {}).get("ok") is True and str((j or {}).get("receipt_id") or "").startswith("rcp_")
          and (j or {}).get("state") == "planned", json.dumps(j))
    c = sqlite3.connect(DBF)
    tr = c.execute("SELECT transition, to_state, reason FROM milestone_transitions WHERE milestone_id='ms_s84_live' ORDER BY rowid DESC LIMIT 1").fetchone()
    rc = c.execute("SELECT kind, model, agent_token_id, outcome, output_hash FROM receipts WHERE id LIKE 'rcp_%' ORDER BY rowid DESC LIMIT 1").fetchone()
    ev = c.execute("SELECT COUNT(*) FROM events WHERE project_id='p_s84' AND kind='milestone'").fetchone()[0]
    check("B4d the cancel landed WITH A RECEIPT: transition cancelled->planned w/ reason as data; receipt kind milestone model owner-voice tokenId NULL; an event row = the baton refire",
          tr and tr[0] == "cancelled" and tr[1] == "planned" and tr[2] == "reassigning to the faster lane"
          and rc[0] == "milestone" and rc[1] == "owner-voice" and rc[2] is None and rc[3] == "success"
          and "milestone:cancel:ms_s84_live" in rc[4] and ev >= 1,
          f"transition={tr} receipt={rc} events={ev}")
    re_cancel = req("POST", "/api/milestones/cancel-claim", C_O,
                    body={"project_slug": "cf-s84-test", "milestone_id": "ms_s84_live"})
    check("B4e re-cancel of the now-OPEN row 409 (the cancel itself is not repeatable on the same state)",
          re_cancel[0] == 409)
    # -- B5: the reassignment dropdown (the CF-S48 door, end to end) ----------
    s, j = req("POST", "/api/agents/reassign", C_O,
               body={"project_slug": "cf-s84-test", "milestone_id": "ms_s84_live", "agent_token_id": "cfa_s84_tok"})
    check("B5 owner reassign via the CF-S48 door: ok + receipt + the event text",
          s == 200 and (j or {}).get("ok") is True and "reassigned milestone" in (j or {}).get("event", ""),
          f"{s} {(j or {}).get('event')}")
    hb_write(True)
    s, j = req("GET", ASSIGN, C_O)
    rows = {r["milestone_id"]: r for r in (j or {}).get("rows", [])} if j else {}
    check("B6 the reassigned card now renders the ASSIGNMENT direction (source=assignment; owner sees the dropdown feed)",
          rows.get("ms_s84_live", {}).get("worker", {}).get("source") == "assignment"
          and (j or {}).get("manageable") is True
          and any(a.get("agent_name") == "Qwen-4" for a in (j or {}).get("agents", [])),
          f"worker={rows.get('ms_s84_live', {}).get('worker')}")
    c.close()

except SystemExit:
    raise
except Exception as e:
    check("B harness body", False, repr(e)[:300])
finally:
    if server is not None:
        try:
            subprocess.run(f"taskkill /PID {server.pid} /T /F", shell=True, capture_output=True)
        except Exception:
            pass
    for _ in range(10):
        try:
            _x = subprocess.run(f"netstat -ano | findstr :{PORT}", shell=True, capture_output=True, text=True)
            if not _x.stdout.strip():
                break
            pids = {_r.split()[-1] for _r in _x.stdout.strip().splitlines()}
            for pid in pids:
                subprocess.run(f"taskkill /PID {pid} /T /F", shell=True, capture_output=True)
            time.sleep(1)
        except Exception:
            break
    shutil.rmtree(SCRATCH, ignore_errors=True)

check("B7 tracked DB stat-untouched (size+mtime)",
      (os.stat(DB_REAL).st_size, os.stat(DB_REAL).st_mtime) == (stat_before.st_size, stat_before.st_mtime))

ok = all(r[1] for r in RESULTS)
print(f"\n{'ALL PASS' if ok else 'FAILURES'}: {len(PASS)}/{len(RESULTS)} checks pass")
sys.exit(0 if ok else 1)
