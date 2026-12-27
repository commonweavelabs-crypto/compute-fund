#!/usr/bin/env python3
"""CF-S77 funding-emission DEBUG repro (scratch; not a harness).

Reproduces B11 on `next dev` (fast, no full build) over an INSTRUMENTED COPY
of the app (real source untouched). Prints: whether insertDonation's emission
branch runs, what emitFunding receives, any swallowed exception, and the
resulting notifications rows. Run, read, delete.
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
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
IS_WIN = os.name == "nt"

SCRATCH = tempfile.mkdtemp(prefix="cf-s77-dbg-")
SANDBOX = os.path.join(SCRATCH, "app")
DBF = os.path.join(SCRATCH, "dbg.db")
SECRET = "***" + "harness-secret"
PORT = None
server = None
server_log = os.path.join(SCRATCH, "server.log")


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def link_copy(src, dst):
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


try:
    # 1. copy source + hardlink node_modules
    shutil.copytree(APP, SANDBOX, ignore=shutil.ignore_patterns(
        "node_modules", ".next", ".git", "*.db", "*.db-wal", "*.db-shm", "*.log"))
    real_nm = os.path.join(APP, "node_modules")
    shutil.copytree(real_nm, os.path.join(SANDBOX, "node_modules"),
                    ignore=shutil.ignore_patterns(".cache"),
                    copy_function=link_copy, symlinks=True)

    # 2. instrument the COPY (real source untouched)
    ntf_path = os.path.join(SANDBOX, "lib", "notifications.ts")
    ntf = read(ntf_path)
    # emitFunding: log entry + surface the swallowed exception
    ntf = ntf.replace(
        'export function emitFunding(d: { projectId: string; donorId: string | null; amountCents: number }): void {\n  try {',
        'export function emitFunding(d: { projectId: string; donorId: string | null; amountCents: number }): void {\n  console.error("S77DBG emitFunding called", JSON.stringify(d));\n  try {')
    ntf = ntf.replace(
        '    notify(p.owner_id, "funding", { projectId: d.projectId, actorId: d.donorId, title: "funding received", sub: `${p.name} \u00b7 $${usd}` });\n  } catch { /* fail-safe */ }',
        '    console.error("S77DBG emitFunding -> notify owner", p.owner_id, "actor", d.donorId, "sub", `${p.name} \u00b7 $${usd}`);\n    notify(p.owner_id, "funding", { projectId: d.projectId, actorId: d.donorId, title: "funding received", sub: `${p.name} \u00b7 $${usd}` });\n  } catch (e) { console.error("S77DBG emitFunding THREW", String(e)); }')
    # notify: log every early-return + the insert
    ntf = ntf.replace(
        '    if (!userId || userId === e.actorId) return;',
        '    if (!userId || userId === e.actorId) { console.error("S77DBG notify SKIP (no userId or self)", userId, e.actorId); return; }')
    ntf = ntf.replace(
        '    const exists = db.prepare("SELECT 1 AS one FROM users WHERE id = ?").get(userId);\n    if (!exists) return;',
        '    const exists = db.prepare("SELECT 1 AS one FROM users WHERE id = ?").get(userId);\n    if (!exists) { console.error("S77DBG notify SKIP (recipient missing)", userId); return; }')
    with open(ntf_path, "w", encoding="utf-8") as f:
        f.write(ntf)
    # insertDonation: log the branch decision
    db_path = os.path.join(SANDBOX, "lib", "db.ts")
    dbts = read(db_path)
    dbts = dbts.replace(
        '  if (d.demo !== 2) {\n    emitFunding({',
        '  console.error("S77DBG insertDonation emission branch, d.demo =", d.demo);\n  if (d.demo !== 2) {\n    emitFunding({')
    with open(db_path, "w", encoding="utf-8") as f:
        f.write(dbts)
    print("instrumented copy ready")

    # 3. seed the DB (same as harness B0d, minimal)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + \
        f"{datetime.now(timezone.utc).microsecond // 1000:03d}Z"
    db = sqlite3.connect(DBF)
    db.executescript(read(os.path.join(APP, "lib", "schema.sql")))
    for uid, name in [("u_s77_owner", "Owner A"), ("u_s77_fan", "Fan B")]:
        db.execute("INSERT INTO users (id, email, pw_hash, display_name, role, created_at)"
                   " VALUES (?, ?, 'x$y', ?, 'user', ?)", (uid, uid + "@dbg.test", name, now))
    db.execute(
        "INSERT INTO projects (id, cfq_id, owner_id, slug, name, one_liner, question,"
        " data_inputs, method, deliverable, done_criteria, falsified_by, review_process,"
        " budget_credits, deadline, assumptions, status, created_at)"
        " VALUES ('p_s77', 'CFQ-2026-977', 'u_s77_owner', 'cf-s77-test', 'CF-S77 Test Project',"
        " 'test', 'q', '[]', '[]', 'd', 'dc', 'fb', 'rp', 0.0, '2030-01-01T00:00:00Z', 'as',"
        " 'active', ?)", (now,))
    db.commit()
    db.close()
    print("seeded", DBF)

    # 4. free port + start next dev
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
    env = {**os.environ, "CF_DB_PATH": DBF, "CF_AUTH_SECRET": SECRET,
           "NEXT_TELEMETRY_DISABLED": "1"}
    # Next.js loads .env.local at startup and fills UNDEFINED process.env keys;
    # .env.local carries a real STRIPE_SECRET_KEY. Popping it lets .env.local
    # re-inject it (stripeMode -> "test", the stripe path). Setting it to ""
    # (defined-but-empty) survives the fill and stripeMode() sees falsy -> "off".
    env["STRIPE_SECRET_KEY"] = ""
    with open(server_log, "w", encoding="utf-8") as lf:
        server = subprocess.Popen(f"npx next dev -H 127.0.0.1 -p {PORT}", shell=True,
                                  cwd=SANDBOX, env=env, stdout=lf, stderr=subprocess.STDOUT)
    up = False
    for _ in range(120):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/", timeout=3)
            up = True
            break
        except urllib.error.HTTPError:
            up = True
            break
        except OSError:
            time.sleep(2)
    print("server up:", up, "port", PORT)
    if not up:
        print("SERVER LOG:\n", read(server_log)[-2000:])
        sys.exit(1)

    # warm the lazy DB init
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/follow?slug=cf-s77-test", timeout=60)
    except Exception:
        pass

    # 5. checkout as the fan (C_B)
    expiry = int(time.time() * 1000) + 86_400_000
    payload = f"u_s77_fan.{expiry}"
    sig = hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
    cookie = f"cf_session={payload}.{sig}"
    body = json.dumps({"projectId": "p_s77", "tier": "25"}).encode()
    r = urllib.request.Request(f"http://127.0.0.1:{PORT}/api/checkout", data=body, method="POST")
    r.add_header("content-type", "application/json")
    r.add_header("cookie", cookie)
    try:
        with urllib.request.urlopen(r, timeout=120) as resp:
            print("checkout status", resp.status, resp.read().decode()[:300])
    except urllib.error.HTTPError as e:
        print("checkout HTTPError", e.code, e.read().decode()[:300])

    # 6. dump the notifications rows straight from the DB
    time.sleep(1)
    db2 = sqlite3.connect(DBF)
    rows = db2.execute("SELECT id, user_id, kind, actor_id, payload FROM notifications").fetchall()
    print("NOTIFICATIONS ROWS:", len(rows))
    for row in rows:
        print("  ", row)
    db2.close()

    # 7. server log (debug lines)
    print("\n===== SERVER LOG (S77DBG lines) =====")
    for line in read(server_log).splitlines():
        if "S77DBG" in line or "Error" in line or "error" in line:
            print(line[:300])

finally:
    if server is not None:
        if IS_WIN:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], capture_output=True)
        else:
            server.terminate()
    print("\nSCRATCH KEPT AT:", SCRATCH)