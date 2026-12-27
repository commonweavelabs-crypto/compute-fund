#!/usr/bin/env python3
"""CF-S76 EVENT-GATE MILESTONES v1 - the five-gate format, institutionalized.

Reads the platform DB (users table + donations/receipts sums, READ-ONLY),
evaluates the thresholds Gui ordered, and appends gated-row FLIP NOTES +
coordinator ALERT lines to docs/ops/event-gates.log. Absent DB / absent
tables = honest-empty 0 (the line still goes to the log, the run still exits
0 - never a red failure for a quiet platform).

Gates (ledger CF-S76):
  users  >= 1,000 -> ads posture revisit      (LAUNCH-ADS row)
  users  >= 10,000 -> growth review           (growth lane)
  revenue >= $1,000 -> pricing review         (Platform-fee row)
  revenue >= $10,000 -> paid-campaigns + raise posture (CF-S40 + CF-S45)

Revenue = REAL donations only (demo=0, amount_cents) - demo money is never
revenue; receipts cost_usd is provider spend and rides the log as context,
never counted as revenue. The script NEVER writes the database (mode=ro) and
NEVER flips ledger rows itself - it emits the flip NOTES; the coordinator
(or a future resolver row) applies them with proof.
Env: CF_DB_PATH (default <repo>/app/compute-fund.db). Exit 0 on any honest
run; nonzero only on an internal error.
"""
import datetime as dt
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, "docs", "ops", "event-gates.log")

GATES = [
    ("users-1k", "users", 1_000, "ads posture revisit",
     ["LAUNCH-ADS: on hold -> revisit the ads study frame (threshold met)"]),
    ("users-10k", "users", 10_000, "growth review",
     ["growth lane: review growth posture (threshold met)"]),
    ("revenue-1k", "revenue_usd", 1_000, "pricing review",
     ["Platform-fee: fee % decision is due (threshold met)"]),
    ("revenue-10k", "revenue_usd", 10_000, "paid-campaigns + raise posture",
     ["CF-S40: raise posture revisit due (threshold met)",
      "CF-S45: paid-campaigns lane opens (threshold met)"]),
]


def db_path():
    return os.environ.get("CF_DB_PATH") or os.path.join(ROOT, "app", "compute-fund.db")


def read_metrics():
    """(metrics dict, absence note). Honesty law: counts never guessed."""
    path = db_path()
    m = {"users": 0, "donations_real_cents": 0, "receipts_cost_usd": 0.0, "revenue_usd": 0.0}
    note = None
    if not os.path.exists(path):
        note = f"platform DB absent at {path} - honest-empty 0"
        return m, note
    uri = "file:" + path.replace("\\", "/") + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=5)
    try:
        for name in ("users", "donations", "receipts"):
            try:
                con.execute("SELECT 1 FROM %s LIMIT 1" % name)
            except sqlite3.OperationalError:
                note = note or (f"table absent: {name} - its metric = honest 0")
        def one(sql, default=0):
            try:
                row = con.execute(sql).fetchone()
                return (row[0] if row else default) or default
            except sqlite3.OperationalError:
                return default  # absent table = honest 0 (never guessed)
        m["users"] = int(one("SELECT COUNT(*) FROM users") or 0)
        m["donations_real_cents"] = int(
            one("SELECT SUM(amount_cents) FROM donations WHERE demo = 0") or 0)
        m["receipts_cost_usd"] = float(
            one("SELECT SUM(cost_usd) FROM receipts") or 0.0)
    finally:
        con.close()
    m["revenue_usd"] = m["donations_real_cents"] / 100.0
    return m, note


def main():
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    m, note = read_metrics()
    lines = [f"[{ts}] event-gates run: users={m['users']} "
             f"revenue_usd={m['revenue_usd']:.2f} "
             f"(donations real cents={m['donations_real_cents']}) "
             f"receipts_spend_usd={m['receipts_cost_usd']:.4f}"]
    if note:
        lines.append(f"[{ts}] {note}")
    exits = []
    for gid, metric, threshold, action, flips in GATES:
        value = m.get(metric, 0)
        crossed = value >= threshold
        state = "CROSSED" if crossed else "PENDING"
        lines.append(f"[{ts}] GATE {gid}: {metric}={value:g} threshold>={threshold:g} "
                     f"state={state} action={action}")
        if crossed:
            for f in flips:
                lines.append(f"[{ts}] FLIP-NOTE {f}")
            lines.append(f"[{ts}] ALERT coordinator: gate {gid} CROSSED ({value:g} >= {threshold:g}) - {action}")
        exits.append((gid, crossed))
    lines.append(f"[{ts}] event-gates end: {sum(c for _, c in exits)} gate(s) crossed")
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # internal error only; honest runs always exit 0
        print(f"event-gates internal error: {e}")
        sys.exit(1)
