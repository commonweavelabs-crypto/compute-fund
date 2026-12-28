#!/usr/bin/env python3
"""CF-S09 EMAIL RELAY v1: pull new pending reports from the DB and reach a human
by email via the himalaya CLI (the L-03 mailbox, account 'commonweave'
-> commonweavelabs@gmail.com). Closes the manual-relay gap: reports land in the
database (the /report page) and were relayed by hand; this script automates the
relay in two strictly separated modes.

LAW OF THE MODES
  - DRY-RUN is the DEFAULT: nothing is sent, nothing is marked, the DB is
    opened READ-ONLY (`mode=ro`) so a dry-run structurally cannot write. The
    full message that WOULD be sent is printed to stdout.
  - A real send requires the explicit --send flag: the digest is piped to
    himalaya `message add --mailbox Inbox --send`; ONLY after a successful
    send are the relayed rows marked (reports.relayed_at = ISO-8601, drift
    column added on first use - mark-never-delete, the platform's own idiom).

Usage:
  python scripts/report-relay.py                    # dry-run, default DB
  python scripts/report-relay.py --send             # pull -> send -> mark
  python scripts/report-relay.py --db PATH [--send] [--to EMAIL] [--limit N]
       [--himalaya PATH] [--mailbox NAME]

Exit codes: 0 = ok (including 'no pending reports' - honest empty), 1 = failure.
"""
import argparse
import datetime
import os
import shutil
import sqlite3
import subprocess
import sys

DEFAULT_DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "compute-fund.db")
DEFAULT_TO = "commonweavelabs@gmail.com"
DEFAULT_HIMALAYA = shutil.which("himalaya") or shutil.which("himalaya.EXE") or "C:/Users/Guilherme/bin/himalaya.EXE"
DEFAULT_MAILBOX = "Inbox"
FROM_LABEL = "Compute Fund report relay"


def resolve_db(args):
    path = args.db or os.environ.get("CF_DB_PATH") or os.environ.get("CF_REPORT_DB")
    if not path:
        path = DEFAULT_DB
    path = os.path.abspath(path)
    if not os.path.exists(path):
        print(f"ERROR: DB not found: {path}", file=sys.stderr)
        sys.exit(1)
    return path


def ensure_relayed_at(conn):
    cols = {r[1] for r in conn.execute("PRAGMA table_info(reports)")}
    if "relayed_at" not in cols:
        conn.execute("ALTER TABLE reports ADD COLUMN relayed_at TEXT")
        conn.commit()


def fetch_pending(path, limit):
    # READ-ONLY by construction: a dry-run can never write, even by accident.
    conn = sqlite3.connect(f"file:{path.replace(chr(92), '/')}?mode=ro", uri=True)
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(reports)")}
        # 'relayed_at' may not exist on a pre-relay DB - the pending set then
        # only excludes honored rows.
        relay_col = "relayed_at" in cols
        sql = ("SELECT id, kind, subject, body, email, url, at, "
               + ("relayed_at, " if relay_col else "NULL AS relayed_at, ")
               + ("project_id " if "project_id" in cols else "NULL AS project_id "))
        sql += "FROM reports WHERE status != 'honored'" + (" AND relayed_at IS NULL" if relay_col else "")
        sql += " ORDER BY at, id"
        if limit:
            sql += f" LIMIT {int(limit)}"
        rows = conn.execute(sql).fetchall()
    finally:
        conn.close()
    return rows, relay_col


def compose(rows, to_addr):
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        f"From: {FROM_LABEL} <{to_addr}>",
        f"To: {to_addr}",
        f"Subject: [CF-REPORTS] {len(rows)} pending report(s) awaiting a human",
        "",
        f"The platform reports table has {len(rows)} pending row(s) (relayed via himalaya, {now}).",
        f"Mark rows relayed in the DB after reading; honored rows and already-relayed rows are excluded.",
        "",
    ]
    for r in rows:
        rid, kind, subject, body, email, url, at, _relayed, project = (list(r) + [None] * 9)[:9]
        lines.append(f"--- {rid} ---")
        lines.append(f"kind: {kind}")
        if project:
            lines.append(f"project: {project}")
        lines.append(f"subject: {subject}")
        if url:
            lines.append(f"url: {url}")
        if email:
            lines.append(f"reporter: {email}")
        lines.append(f"at: {at}")
        lines.append(f"body: {(body or '').strip()}")
        lines.append("")
    lines.append("--- end of pending reports ---")
    lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="CF-S09 report relay (himalaya L-03 lane)")
    ap.add_argument("--db", help="path to the platform SQLite DB (default: app/compute-fund.db; env CF_DB_PATH)")
    ap.add_argument("--send", action="store_true", help="REAL send via himalaya + mark rows relayed (default is dry-run)")
    ap.add_argument("--to", default=DEFAULT_TO, help=f"destination mailbox (default: {DEFAULT_TO})")
    ap.add_argument("--limit", default=None, help="max pending rows per relay run")
    ap.add_argument("--himalaya", default=DEFAULT_HIMALAYA, help="path to the himalaya binary")
    ap.add_argument("--mailbox", default=DEFAULT_MAILBOX, help="himalaya mailbox to file the message under")
    args = ap.parse_args()

    db = resolve_db(args)
    rows_sent = []

    rows, _rel = fetch_pending(db, args.limit)
    if not rows:
        print(f"CF-REPORT-RELAY: no pending reports in {db} - nothing to send (honest empty).")
        return 0

    message = compose(rows, args.to)

    if not args.send:
        print("DRY-RUN (default mode): nothing will be sent, nothing will be marked; the DB was opened read-only.\n")
        print(message)
        print(f"[dry-run summary: {len(rows)} row(s) would be relayed to {args.to} via himalaya; run with --send to actually send.]")
        return 0

    # REAL SEND PATH (--send explicit)
    try:
        proc = subprocess.run([args.himalaya, "message", "add", "--mailbox", args.mailbox, "--send"],
                              input=message, capture_output=True, text=True, timeout=120)
    except FileNotFoundError:
        print(f"ERROR: himalaya binary not found at {args.himalaya}", file=sys.stderr)
        return 1
    if proc.returncode != 0:
        print(f"ERROR: himalaya send failed (rc={proc.returncode}): {proc.stdout} {proc.stderr}", file=sys.stderr)
        # nothing is marked on a failed send - the report never silently vanishes
        return 1
    print(f"SENT: digest with {len(rows)} report(s) to {args.to} (himalaya rc=0).")
    if proc.stdout.strip():
        print(proc.stdout.strip())

    # MARK the relayed rows (mark-never-delete; the success is already mailed -
    # a marking failure is reported loudly on stderr, the relay is not repeated).
    conn = sqlite3.connect(db)
    try:
        ensure_relayed_at(conn)
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        for r in rows:
            conn.execute("UPDATE reports SET relayed_at = ? WHERE id = ?", (stamp, r[0]))
        conn.commit()
        for r in rows:
            rows_sent.append(r[0])
    except sqlite3.Error as e:
        print(f"ERROR: mark step failed (message was SENT: check himalaya output): {e}", file=sys.stderr)
        return 1
    finally:
        conn.close()
    print(f"MARKED: {len(rows_sent)} row(s) relayed_at={stamp} ({', '.join(rows_sent)}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
