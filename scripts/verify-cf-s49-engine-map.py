#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify-cf-s49-engine-map.py - CF-S49 harness: THE ENGINE-MAP EVIDENCE SPINE.

What the row ships (the delta under test):
  1. HOME: third toggle chip ENGINE MAP in compute-fund-transit-module.tsx
     (the show-my-code viewer embedded as a same-origin static asset, the
     transit-lab-embed pattern; modularity law kept: module file + mount line).
  2. MILESTONES: engine_map_snapshot column (schema.sql CREATE + db.ts addCol
     drift) stamped ONE SOURCE inside insertMilestoneTransition on
     claimed/closed transitions - the manifest identity of the committed
     engine artifacts ('the graph as the engine stood'). Honest NULL when the
     manifest is absent. Rendered in the milestone full-page state history.
  3. PAGE: the public /engine showpiece (latest map + video + PDF + manifest
     facts; the admin doc library placement rides CF-S44 - honest absence).
  4. STYLE: SMC dark look kept; connecting edges recolored to the Compute
     Fund palette by the regen hook's post-process step (#2e5741 / #4f9a72).
  5. FRESHNESS: scripts/engine-map-regen.py (the post-regen hook alongside
     make-milestones.py: --smc full WSL regeneration / --copy-only / --refresh)
     + app/public/engine/ artifacts + manifest.json.
  6. TOOL ADOPTION: recorded in the ledger row (Gui owner override).

Checks (0-16 = 17):
  0  artifacts + manifest exist (the published set)
  1  manifest hashes: per-artifact sha256/bytes == recomputed (field-by-field)
  2  palette: viewer carries the CF edge colors, the SMC gray is gone
  3  hook --refresh: exit 0 + 'refresh ok' + copied_at advances + no drift
  4  server up + drift col engine_map_snapshot on milestone_transitions
  5  agent token minted via the owner API (cfa_ prefix + row id resolved)
  6  agent propose: 200 + engine_map_snapshot NULL (proposed not stamped)
  7  claim: claimed row stamped - produced_at/source_git/map_sha256_16
     field-by-field == the manifest (ONE SOURCE read-back)
  8  close: closed row stamped + matches; the claimed row's stamp UNCHANGED
     (append-only: the stamp is written once, never rewritten)
  9  milestone page /p/<slug>/<mid>: 200 + the 'engine map:' evidence line
  10 /engine showpiece: 200 + iframe + video + pdf + manifest facts
  11 static assets served: map.png / map-viewer.html / report.pdf / video.jpg
     200 + video.mp4 HEAD 200
  12 home page 200 (the module is client-rendered - DOM unverified, recorded)
  13 insert-only: zero UPDATE/DELETE on milestone_transitions in app code +
     row counts invariant across the chain
  14 regressions: /api/milestones/compute-fund + /p/compute-fund 200
  15 tracked DB untouched (size + mtime)
  16 cleanup verified (copy + sidecars + server log deleted, no leftovers)

Discipline (the family pattern): throwaway DB copy (CF_DB_PATH), dev server
on a swept free port, agent token MINTED through the owner API (the raw token
never sits in source), forged cf_session cookies via CF_AUTH_SECRET, tracked
DB os.stat only, tree-kill + precise sweep + patient deletion cleanup.
NOT deployed - merge/deploy stay Gui's call.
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
import urllib.request
import urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
DB_TRACKED = os.path.join(APP, "compute-fund.db")
DB_COPY = os.path.join(APP, "cf-verify-cfs49.db")
ENGINE_DIR = os.path.join(APP, "public", "engine")
MANIFEST = os.path.join(ENGINE_DIR, "manifest.json")
REGEN = os.path.join(ROOT, "scripts", "engine-map-regen.py")

CF_SLUG = "compute-fund"
U_OWNER = "u_e2e_cfs49_owner"
H_OWNER = "e2e-cfs49-owner"
P1_ID = "prj_e2e_cfs49_p1"
P1_SLUG = "e2e-cfs49-p1"          # claimed + owner-owned: the full agent chain
AGENT_1 = "cfs49-e2e-agent-1"

ARTIFACTS = ["map-viewer.html", "map.png", "map.svg", "report.pdf",
             "video.mp4", "video.jpg"]
# CF-S49 item 4: the palette law - CF edge colors in, SMC gray out.
CF_EDGE = "#2e5741"
CF_EDGE_STRONG = "#4f9a72"
SMC_GRAY_OLD = "#34363c"

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (("  | " + detail) if detail else ""))


def pick_port(lo=3200, hi=3260):
    for p in range(lo, hi):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.3)
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    raise SystemExit("no free port in sweep")


PORT = pick_port()
BASE_URL = f"http://127.0.0.1:{PORT}"
SERVER_LOG = os.path.join(ROOT, f"verify-{PORT}-s49.log")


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


def req(method, path, auth=None, cookie=None, payload=None, timeout=90):
    headers = {"Content-Type": "application/json"}
    if auth:
        headers["Authorization"] = f"Bearer {auth}"
    if cookie:
        headers["Cookie"] = f"cf_session={cookie}"
    raw = json.dumps(payload) if payload is not None else None
    return http_req(method, BASE_URL + path, headers=headers, raw_body=raw, timeout=timeout)


def auth_secret():
    """CF_AUTH_SECRET from app/.env.local if present, else the dev default
    (the family's proven functions, verbatim from verify-cf-s33-step1)."""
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


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_manifest():
    try:
        with open(MANIFEST, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def main():
    import sqlite3

    tracked_before = os.stat(DB_TRACKED)
    snap_before = (tracked_before.st_size, tracked_before.st_mtime_ns)

    # ------------------------------------------------- 0: artifacts exist
    missing = [a for a in ARTIFACTS if not os.path.exists(os.path.join(ENGINE_DIR, a))]
    check("0 engine artifacts + manifest exist", not missing and os.path.exists(MANIFEST),
          f"missing={missing}" if missing else "6 artifacts + manifest.json")
    if missing or not os.path.exists(MANIFEST):
        print("artifacts missing - aborting (run scripts/engine-map-regen.py)")
        return 1

    # ------------------------------------- 1: manifest hashes (field-by-field)
    m = read_manifest() or {}
    arts = m.get("artifacts") or {}
    hash_ok, hash_detail = True, []
    for name in ARTIFACTS:
        meta = arts.get(name)
        p = os.path.join(ENGINE_DIR, name)
        if not meta or meta.get("sha256") != sha256_file(p) \
                or meta.get("bytes") != os.path.getsize(p):
            hash_ok = False
            hash_detail.append(name)
    check("1 manifest sha256/bytes == recomputed (all artifacts)", hash_ok,
          f"drift={hash_detail}" if hash_detail else f"{len(ARTIFACTS)} artifacts verified")

    # ------------------------------------------------------ 2: palette law
    with open(os.path.join(ENGINE_DIR, "map-viewer.html"), "r",
              encoding="utf-8", errors="replace") as f:
        viewer = f.read()
    check("2 palette: CF edge colors in, SMC gray out",
          CF_EDGE in viewer and CF_EDGE_STRONG in viewer and SMC_GRAY_OLD not in viewer,
          f"edge={CF_EDGE in viewer} strong={CF_EDGE_STRONG in viewer} "
          f"gray_gone={SMC_GRAY_OLD not in viewer}")

    # ------------------------------------------- 3: hook --refresh behavior
    before = read_manifest() or {}
    copied_before = before.get("copied_at", "")
    r = subprocess.run([sys.executable, REGEN, "--refresh"],
                       capture_output=True, text=True, timeout=120)
    after = read_manifest() or {}
    check("3 hook --refresh: exit 0 + 'refresh ok' + copied_at advances + no drift",
          r.returncode == 0 and "refresh ok" in (r.stdout or "")
          and "DRIFT" not in (r.stdout or "")
          and after.get("copied_at", "") >= copied_before,
          f"rc={r.returncode} out={(r.stdout or '').strip()[:80]}")

    # (re-read: the refresh may have touched copied_at/last_refresh only -
    #  the stamp-relevant fields are produced_at/source_git/artifacts)
    m = after
    arts = m.get("artifacts") or {}

    # ------------------------------------------- throwaway copy + seed
    shutil.copy2(DB_TRACKED, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    db.row_factory = sqlite3.Row

    db.execute("DELETE FROM users WHERE id = ?", (U_OWNER,))
    db.execute(
        "INSERT INTO users (id, email, pw_hash, display_name) VALUES (?, ?, ?, ?)",
        (U_OWNER, f"{U_OWNER}@example.com", "scrypt$placeholder", "E2E s49 owner"),
    )
    try:
        db.execute("UPDATE users SET github_handle = ? WHERE id = ?", (H_OWNER, U_OWNER))
    except sqlite3.OperationalError:
        db.execute("ALTER TABLE users ADD COLUMN github_handle TEXT")
        db.execute("UPDATE users SET github_handle = ? WHERE id = ?", (H_OWNER, U_OWNER))

    db.execute("DELETE FROM projects WHERE id = ?", (P1_ID,))
    insert_fill(db, "projects", {
        "id": P1_ID, "slug": P1_SLUG, "name": "E2E s49 p1 (claimed)", "status": "active",
        "owner_id": U_OWNER, "claimed": 1, "cfq_id": "CFQ-2026-99949",
    })
    db.commit()

    secret = auth_secret()
    cookie_owner = token_for(U_OWNER, secret)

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
        # 4: server up + the drift col landed (the copy predates the column;
        #    the app's startup addCol drift adds it - the drift path under test)
        up = False
        for _ in range(120):
            try:
                s, _ = http_req("GET", BASE_URL + f"/api/listen/{P1_SLUG}", timeout=5)
                if s in (200, 404):
                    up = True
                    break
            except Exception:
                pass
            time.sleep(1)
        cols = set()
        if up:
            # EXPLICIT CLOSE - the anonymous chain leaks the file handle
            # (WinError 32; the family's recorded trap - only .close() releases)
            _pragma = sqlite3.connect(DB_COPY)
            try:
                cols = {c[1] for c in _pragma.execute(
                    "PRAGMA table_info(milestone_transitions)").fetchall()}
            finally:
                _pragma.close()
        check("4 server up + drift col engine_map_snapshot on milestone_transitions",
              up and "engine_map_snapshot" in cols,
              f"up={up} col={'engine_map_snapshot' in cols}")
        if not up:
            print("server never came up - aborting (log: " + SERVER_LOG + ")")
            return 1

        # ------------------------------------- 5: mint token (owner API)
        s_m, b_m = req("POST", "/api/agents", cookie=cookie_owner, payload={
            "projectId": P1_ID, "agentName": AGENT_1,
            "scopes": ["propose", "claim", "close", "note"]})
        d_m = js(b_m) or {}
        tok1 = d_m.get("token", "")
        rid1 = db.execute(
            "SELECT id FROM agent_tokens WHERE project_id = ? AND agent_name = ?",
            (P1_ID, AGENT_1)).fetchone()["id"]
        check("5 agent token minted via the owner API (row id resolved)",
              s_m == 200 and tok1.startswith("cfa_") and rid1,
              f"mint={s_m} token={tok1[:8]}… row={rid1[:12]}")

        rows_before = db.execute(
            "SELECT COUNT(*) AS n FROM milestone_transitions").fetchone()["n"]

        # ------------------------------------------- 6: agent propose (no stamp)
        s_p, b_p = req("POST", "/api/agent/propose", auth=tok1, payload={
            "slug": P1_SLUG, "title": "E2E s49 engine-map station",
            "intent": "the propose row carries NO engine-map stamp (claim/close only)",
            "done_criteria": "the verify checks pass verbatim"})
        d_p = js(b_p) or {}
        mid = d_p.get("milestone_id", "")
        row = db.execute(
            "SELECT engine_map_snapshot FROM milestone_transitions"
            " WHERE milestone_id = ? AND transition = 'proposed'", (mid,)).fetchone() if mid else None
        check("6 agent propose: 200 + engine_map_snapshot NULL (not stamped)",
              s_p == 200 and mid and row is not None
              and row["engine_map_snapshot"] is None,
              f"status={s_p} stamp={row['engine_map_snapshot'] if row else None}")

        # ---------------------------------------------- 7: claim (stamped)
        s_c, _ = req("POST", "/api/agent/claim", auth=tok1,
                     payload={"slug": P1_SLUG, "milestone_id": mid}) if mid else (0, "")
        row_cl = db.execute(
            "SELECT engine_map_snapshot FROM milestone_transitions"
            " WHERE milestone_id = ? AND transition = 'claimed'", (mid,)).fetchone() if mid else None
        # the expected stamp: the manifest identity (ONE SOURCE read-back)
        exp_sha = (arts.get("map.png") or {}).get("sha256", "")[:16]
        snap_cl = js(row_cl["engine_map_snapshot"]) if row_cl and row_cl["engine_map_snapshot"] else None
        check("7 claim: claimed row stamped - field-by-field == the manifest",
              s_c == 200 and snap_cl is not None
              and snap_cl.get("produced_at") == m.get("produced_at")
              and snap_cl.get("source_git") == m.get("source_git")
              and snap_cl.get("map_sha256_16") == exp_sha,
              f"status={s_c} snap={json.dumps(snap_cl) if snap_cl else None} "
              f"expect sha16={exp_sha}")

        # ----------------------------------- 8: close (stamped; claim unchanged)
        s_cl, _ = req("POST", "/api/agent/close", auth=tok1, payload={
            "slug": P1_SLUG, "milestone_id": mid,
            "proof_url": "docs/MILESTONES.md", "outcome": "delivered",
            "work_notes": "E2E s49 engine-map close - the stamp read-back"}) if mid else (0, "")
        row_op = db.execute(
            "SELECT engine_map_snapshot FROM milestone_transitions"
            " WHERE milestone_id = ? AND transition = 'closed'", (mid,)).fetchone() if mid else None
        snap_op = js(row_op["engine_map_snapshot"]) if row_op and row_op["engine_map_snapshot"] else None
        # append-only: the claimed row's stamp must be UNCHANGED after the close
        row_cl2 = db.execute(
            "SELECT engine_map_snapshot FROM milestone_transitions"
            " WHERE milestone_id = ? AND transition = 'claimed'", (mid,)).fetchone() if mid else None
        check("8 close: closed row stamped + matches; claimed row's stamp unchanged",
              s_cl == 200 and snap_op is not None
              and snap_op.get("map_sha256_16") == exp_sha
              and row_cl2 is not None
              and row_cl2["engine_map_snapshot"] == (row_cl["engine_map_snapshot"] if row_cl else None),
              f"status={s_cl} closed_snap={'set' if snap_op else None} "
              f"claim_unchanged={row_cl2['engine_map_snapshot'] == (row_cl['engine_map_snapshot'] if row_cl else None) if row_cl2 else None}")

        # ------------------------------- 9: milestone page renders the evidence
        s_mp, b_mp = req("GET", f"/p/{P1_SLUG}/{mid}") if mid else (0, "")
        check("9 milestone page: 200 + the 'engine map:' evidence line",
              s_mp == 200 and "engine map:" in b_mp,
              f"status={s_mp} line={'engine map:' in b_mp}")

        # -------------------------------------- 10: /engine showpiece page
        s_eg, b_eg = req("GET", "/engine")
        check("10 /engine showpiece: 200 + iframe + video + pdf + manifest facts",
              s_eg == 200
              and "/engine/map-viewer.html" in b_eg
              and "/engine/video.mp4" in b_eg
              and "/engine/report.pdf" in b_eg
              and str(m.get("produced_at", "")) in b_eg
              and (m.get("source_git") is None or str(m.get("source_git")) in b_eg),
              f"status={s_eg} iframe={'/engine/map-viewer.html' in b_eg} "
              f"facts={str(m.get('produced_at', '')) in b_eg}")

        # -------------------------------------------- 11: static assets served
        static_ok, static_detail = [], []
        for a in ["map.png", "map-viewer.html", "report.pdf", "video.jpg"]:
            s_a, _ = http_req("GET", BASE_URL + f"/engine/{a}", timeout=60)
            (static_ok if s_a == 200 else static_detail).append(a)
        s_vid, _ = http_req("HEAD", BASE_URL + "/engine/video.mp4", timeout=60)
        if s_vid != 200:
            static_detail.append(f"video.mp4({s_vid})")
        check("11 static assets served (4x GET 200 + video HEAD 200)",
              len(static_detail) == 0, f"bad={static_detail}" if static_detail else "all 200")

        # --------------------------------------------- 12: home page 200
        s_home, _ = req("GET", "/")
        check("12 home page 200 (module client-rendered - DOM unverified, recorded)",
              s_home == 200, f"status={s_home}")

        # --------------------------------------- 13: insert-only regression
        hits = []
        for root_dir, _dirs, files in os.walk(os.path.join(APP, "lib")):
            for fn in files:
                if fn.endswith((".ts", ".tsx")):
                    txt = open(os.path.join(root_dir, fn), encoding="utf-8",
                               errors="replace").read()
                    if re.search(r"UPDATE\s+milestone_transitions", txt, re.I) or \
                       re.search(r"DELETE\s+FROM\s+milestone_transitions", txt, re.I):
                        hits.append(fn)
        for root_dir, _dirs, files in os.walk(os.path.join(APP, "app", "api")):
            for fn in files:
                if fn.endswith((".ts", ".tsx")):
                    txt = open(os.path.join(root_dir, fn), encoding="utf-8",
                               errors="replace").read()
                    if re.search(r"UPDATE\s+milestone_transitions", txt, re.I) or \
                       re.search(r"DELETE\s+FROM\s+milestone_transitions", txt, re.I):
                        hits.append(fn)
        rows_after = db.execute(
            "SELECT COUNT(*) AS n FROM milestone_transitions").fetchone()["n"]
        check("13 insert-only: zero UPDATE/DELETE in app code + rows invariant",
              not hits and rows_after == rows_before + 3,
              f"hits={hits} rows {rows_before}->{rows_after} (expect +3)")

        # ------------------------------------------- 14: regressions
        s_mile, _ = req("GET", f"/api/milestones/{CF_SLUG}")
        s_proj, _ = req("GET", f"/p/{CF_SLUG}")
        check("14 regressions: milestones API + project page 200",
              s_mile == 200 and s_proj == 200,
              f"api={s_mile} page={s_proj}")

    finally:
        # ------------------------------------------------- 16: cleanup
        try:
            db.close()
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
        # precise sweep: any node process whose command line names OUR copy
        try:
            ps = ("Get-CimInstance Win32_Process -Filter \"name='node.exe'\" | "
                  "Where-Object { $_.CommandLine -like '*cf-verify-cfs49*' } | "
                  "ForEach-Object { $_.ProcessId }")
            out = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps],
                                 capture_output=True, text=True, timeout=30).stdout
            for tok in out.split():
                if tok.isdigit():
                    subprocess.run(["taskkill", "/F", "/T", "/PID", tok],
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
        # PATIENT DELETION (the family's recorded lag - up to 60s of retries)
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

    check("16 cleanup verified (copy + sidecars + server log deleted)", not leftovers,
          "" if not leftovers else str(leftovers))

    # -------------------------------------- 15: tracked DB untouched
    tracked_after = os.stat(DB_TRACKED)
    check("15 tracked DB untouched (size + mtime)",
          (tracked_after.st_size, tracked_after.st_mtime_ns) == snap_before,
          f"{snap_before} -> {(tracked_after.st_size, tracked_after.st_mtime_ns)}")

    n_fail = sum(1 for _, ok, _ in CHECKS if not ok)
    fails = [n for n, ok, _ in CHECKS if not ok]
    print(f"\nRESULT: {len(CHECKS) - n_fail}/{len(CHECKS)} checks pass"
          + (" - ALL PASS" if not fails else f" FAILURES: {fails}"))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())