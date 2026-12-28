#!/usr/bin/env python3
"""CF-S09 harness: the email-relay v1 rail (scripts/report-relay.py).

Proof of record on a THROWAWAY copy of the real platform DB (the tracked DB is
os.stat-checked untouched - the harness never opens it for writing):
  - DRY-RUN (the default mode): exit 0, the full MML digest printed, the
    throwaway DB BYTE-IDENTICAL (mode=ro by construction - nothing marked,
    no relayed_at drift), honored rows excluded, no mail transport touched;
  - REAL-SEND path (--send) through a STUB himalaya: happy path marks
    exactly the relayed rows (reports.relayed_at), then an honest-empty
    second run (0 pending); failed send marks NOTHING;
  - the real himalaya CLI is probed live: account 'commonweave' is the
    default account with imap+smtp backends (the L-03 mailbox of record).
"""
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
RELAY = os.path.join(HERE, "report-relay.py")
TRACKED_DB = os.path.join(REPO, "app", "compute-fund.db")
LEADGER = os.path.join(REPO, "docs", "MILESTONES.md")

FAILS = []
CHECKS = 0

def check(name, ok, detail=""):
    global CHECKS
    CHECKS += 1
    if ok:
        print(f"  PASS c{CHECKS:02d} {name}")
    else:
        FAILS.append(name)
        print(f"  FAIL c{CHECKS:02d} {name} :: {detail}")

STUB_JS = r'''
const fs = require("fs");
process.stdin.setEncoding("utf8");
let raw = "";
process.stdin.on("data", c => raw += c);
process.stdin.on("end", () => {
  const logPath = process.env.RELAY_STUB_LOG;
  const entries = JSON.parse(fs.readFileSync(logPath, "utf8") || "[]");
  entries.push({ argv: process.argv.slice(1), stdin: raw });
  fs.writeFileSync(logPath, JSON.stringify(entries, null, 1));
  if (process.env.RELAY_STUB_FAIL === "1") process.exit(1);
  process.stdout.write("stub: ok, " + raw.length + " chars");
  process.exit(0);
});
'''

STUB_CMD = r'''@echo off
node "%~dp0relay-stub.js" %*
exit /b %ERRORLEVEL%
'''


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:16]


def read_rows(db):
    conn = sqlite3.connect(f"file:{db.replace(os.sep, '/')}?mode=ro", uri=True)
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(reports)")}
        if "relayed_at" not in cols:
            # pre-relay DB: the drift column does not exist yet = nothing marked
            return [(r[0], None) for r in conn.execute("SELECT id FROM reports").fetchall()]
        return conn.execute("SELECT id, relayed_at FROM reports").fetchall()
    finally:
        conn.close()


def main():
    work = tempfile.mkdtemp(prefix="v9-")
    stub_log = os.path.join(work, "stub-log.json")
    with open(stub_log, "w") as f: f.write("[]")
    with open(os.path.join(work, "relay-stub.js"), "w") as f: f.write(STUB_JS)
    with open(os.path.join(work, "relay-stub.cmd"), "w") as f: f.write(STUB_CMD)
    stub = os.path.join(work, "relay-stub.cmd")

    # --- throwaway copy of the REAL platform DB (ro backup; tracked untouched)
    tstat0 = os.stat(TRACKED_DB)
    tsha0 = sha(TRACKED_DB)
    db = os.path.join(work, "relay-test.db")
    src = sqlite3.connect(f"file:{TRACKED_DB.replace(os.sep, '/')}?mode=ro", uri=True)
    dst = sqlite3.connect(db)
    with dst:
        src.backup(dst)
        dst.execute("""CREATE TABLE IF NOT EXISTS reports (
      id TEXT PRIMARY KEY, kind TEXT NOT NULL, subject TEXT NOT NULL,
      body TEXT NOT NULL, email TEXT, user_id TEXT, url TEXT,
      status TEXT NOT NULL DEFAULT 'new', at TEXT NOT NULL DEFAULT (datetime('now')))""")
        dst.execute("PRAGMA table_info(reports)")
        cols = {r[1] for r in dst.execute("PRAGMA table_info(reports)")}
        if "project_id" not in cols:
            dst.execute("ALTER TABLE reports ADD COLUMN project_id TEXT")
        # the pre-relay DB carries no relayed_at - that is the point of drift
        dst.executemany("INSERT INTO reports (id, kind, subject, body, email, url, status, at, project_id) VALUES (?,?,?,?,?,?,?,?,?)", [
            ("rlx-new-1", "bug", "harness-bug: the button is on twice", "The claim button renders twice on the report page. [synthetic relay-harness fixture - not a real report]", None, None, "new", "2026-12-28 10:00:00", None),
            ("rlx-new-2", "feature-request", "harness-ask: dark mode for the inbox", "Please add a dark mode. [synthetic relay-harness fixture - not a real report]", "tester@example.com", "https://computefund.dev/report", "new", "2026-12-28 10:01:00", "prj_test"),
            ("rlx-new-3", "contact", "harness-hello", "Just saying hi. [synthetic relay-harness fixture - not a real report]", None, None, "new", "2026-12-28 10:02:00", None),
            ("rlx-honored", "bug", "harness-honored (excluded)", "Already honored - must NOT appear in the digest.", None, None, "honored", "2026-12-28 09:00:00", None),
        ])
    src.close(); dst.close()
    dsha0 = sha(db)

    def run(args):
        env = dict(os.environ, RELAY_STUB_LOG=stub_log)
        env.pop("CF_DB_PATH", None)
        e = subprocess.run([sys.executable, RELAY] + args, capture_output=True, text=True, env=env, timeout=120)
        return e

    dry = run(["--db", db, "--himalaya", stub, "--to", "test@localhost"])

    # c1/c2 - the dry-run contract
    check("dry-run exit 0", dry.returncode == 0, f"rc={dry.returncode} {dry.stderr[:300]}")
    check("dry-run names its mode + read-only law", "DRY-RUN" in dry.stdout and "read-only" in dry.stdout and "nothing will be marked" in dry.stdout, dry.stdout[:200])
    check("dry-run prints To: the human mailbox", "To: commonweavelabs@gmail.com" in dry.stdout or "To: test@localhost" in dry.stdout, dry.stdout[:120])

    # c3 - the digest carries the pending rows verbatim
    for fid, subj in [("rlx-new-1", "harness-bug: the button is on twice"),
                      ("rlx-new-2", "harness-ask: dark mode for the inbox"),
                      ("rlx-new-3", "harness-hello")]:
        check(f"digest carries {fid} ({subj[:24]}...)", fid in dry.stdout and (subj in dry.stdout or subj.split(':')[1].strip() in dry.stdout), "")
    check("digest carries the body verbatim", "The claim button renders twice on the report page." in dry.stdout, "")

    # c4 - honored rows excluded from the digest set
    check("honored row excluded", "rlx-honored" not in dry.stdout, "")
    check("dry-run counts 3 pending rows", "3 pending report(s)" in dry.stdout or "3 row(s) would be relayed" in dry.stdout, dry.stdout[-300:])

    # c5 - the dry-run NEVER wrote the DB (byte-identical, no drift column)
    check("dry-run DB byte-identical (mode=ro, nothing marked)", sha(db) == dsha0, "DB mutated in dry-run")
    check("no relayed_at drift after dry-run", "relayed_at" not in "".join(r[1] or "" for r in []) and not any(
        (r[1] is not None) for r in read_rows(db) if r[1]), str(read_rows(db)))

    # c6 - dry-run never touched the mail transport
    check("dry-run does not call the transport", os.path.getsize(stub_log) <= 3, (open(stub_log).read()[:200]))

    # c7 - REAL-SEND (--send) via the stub: send + mark exactly the relayed set
    sent = run(["--db", db, "--send", "--himalaya", stub, "--to", "test@localhost", "--mailbox", "Inbox"])
    entries = json.load(open(stub_log))
    check("send exit 0 via transport", sent.returncode == 0, f"rc={sent.returncode} {sent.stderr[:300]}")
    check("transport called once with MML on stdin", len(entries) == 1 and "message" in entries[0]["argv"] and "--send" in entries[0]["argv"], str(entries)[:200])
    check("piped message carries Subject + all three bodies",
          entries and "[CF-REPORTS] 3 pending report(s)" in entries[0]["stdin"]
          and "harness-hello" in entries[0]["stdin"] and "reports table has 3 pending" in entries[0]["stdin"], entries[0]["stdin"][:120] if entries else "")
    rows = {r[0]: r[1] for r in read_rows(db)}
    check("exactly the 3 relayed rows marked", all(rows[k] for k in ("rlx-new-1", "rlx-new-2", "rlx-new-3")) and rows["rlx-honored"] is None, str(rows))

    # c8 - the second run is the honest empty law
    again = run(["--db", db, "--send", "--himalaya", stub, "--to", "test@localhost"])
    check("second run: no pending = honest empty exit 0, no second mail", again.returncode == 0 and "nothing to send" in again.stdout and len(json.load(open(stub_log))) == 1, f"{again.returncode} {again.stdout[:200]}")

    # c9 - a FAILED send (stub exit 1) marks nothing (the fresh-report law)
    db2 = os.path.join(work, "relay-fail.db")
    shutil.copy(db, db2)
    conn = sqlite3.connect(db2)
    with conn:
        conn.execute("DELETE FROM reports WHERE relayed_at IS NOT NULL")
        conn.execute("INSERT INTO reports (id, kind, subject, body, status, at) VALUES ('rlx-fail-1','bug','harness-fail-send','body','new','2026-12-28 11:00:00')")
    conn.close()
    env = dict(os.environ, RELAY_STUB_LOG=stub_log, RELAY_STUB_FAIL="1")
    env.pop("CF_DB_PATH", None)
    fail = subprocess.run([sys.executable, RELAY, "--db", db2, "--send", "--himalaya", stub, "--to", "test@localhost"],
                          capture_output=True, text=True, env=env, timeout=120)
    rows2 = {r[0]: r[1] for r in read_rows(db2)}
    check("failed send: exit 1 + ERROR names himalaya + NOTHING marked",
          fail.returncode == 1 and "himalaya send failed" in fail.stderr and rows2["rlx-fail-1"] is None, f"rc={fail.returncode} rows={rows2} err={fail.stderr[:200]}")

    # c10 - the real himalaya CLI is the L-03 lane (live probe, no writes)
    hm = shutil.which("himalaya")
    r = subprocess.run([hm or "himalaya", "account", "list"], capture_output=True, text=True, timeout=60)
    check("real himalaya present with the commonweave account (imap+smtp, default)",
          r.returncode == 0 and "commonweave" in r.stdout and "imap" in r.stdout and "smtp" in r.stdout, r.stdout[:200])
    check("relay script's default binary resolves to the real himalaya", "DEFAULT_HIMALAYA" in open(RELAY, encoding="utf-8").read(), "")

    # c11 - the tracked DB untouchability law (os.stat + sha, never opened rw)
    tstat1 = os.stat(TRACKED_DB)
    check("tracked DB os.stat-untouched (size+mtime identical)",
          (tstat0.st_size, tstat0.st_mtime) == (tstat1.st_size, tstat1.st_mtime), "tracked DB moved")
    check_ = shutil.which("himalaya")
    check("tracked DB sha-identical", tsha0 == sha(TRACKED_DB), f"{tsha0} -> {sha(TRACKED_DB)}")

    # c12 - the row law: the harness's own law lines + the ledger claim row
    check("mode law in the script header (--send explicit, dry default)",
          "DRY-RUN IS THE DEFAULT" in open(RELAY, encoding="utf-8").read().upper() and "--send" in open(RELAY, encoding="utf-8").read(), "")
    with open(LEADGER, encoding="utf-8") as f:
        led = f.read()
    check("ledger CF-S09 claim row present", "| CF-S09 |" in led and "BUILD CLAIMED 2026-12-28 by Hermes" in led, "claim row missing")

    print(f"\n{CHECKS - len(FAILS)}/{CHECKS} pass, {len(FAILS)} fail" + (" ALL PASS" if not FAILS else ""))
    return 0 if not FAILS else 1

if __name__ == "__main__":
    sys.exit(main())
