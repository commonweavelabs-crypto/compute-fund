#!/usr/bin/env python3
"""CF-S76 harness - event-gates v1. Runs the REAL script in three modes:
  1. REAL platform DB (read-only, integrity-checked before==after by stat):
     exit 0, log lines written, gate states consistent with the metrics line;
  2. synthetic crossing DB: a temp sqlite with 1,001 users + $1,001.50 real
     revenue -> the users-1k and revenue-1k gates CROSSED, flip notes + the
     coordinator ALERT line present (real execution, real thresholds);
  3. bogus DB path -> honest-empty 0 (users=0, all gates PENDING, still exit 0).
Also asserts the threshold mapping (1K users / 10K users / $1K / $10K revenue)
and the flip targets Gui ordered, plus the honesty law (demo money never
revenue, receipts ride as context only). Exit 0 only if all pass.
"""
import os, sqlite3, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "event-gates.py"
LOG = ROOT / "docs" / "ops" / "event-gates.log"
PY = "C:/Python313/python.exe" if os.path.exists("C:/Python313/python.exe") else sys.executable

fails = []
def chk(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

src = SCRIPT.read_text(encoding="utf-8") if SCRIPT.exists() else ""
for needle in ["1_000", "10_000", "1,000", "10,000"]:
    chk(f"threshold literal present: {needle}", needle in src)

# 1) real DB run, tracked file untouched
dbp = ROOT / "app" / "compute-fund.db"
chk("real platform DB exists", dbp.exists())
log_before = LOG.read_text(encoding="utf-8", errors="replace") if LOG.exists() else ""
st0 = dbp.stat()
r = subprocess.run([PY, str(SCRIPT)], capture_output=True, text=True, timeout=120)
out = r.stdout or ""
st1 = dbp.stat()
chk("real run exit 0", r.returncode == 0, f"rc={r.returncode} {r.stderr[:200]}")
chk("tracked DB untouched (size exact)", st0.st_size == st1.st_size)
chk("tracked DB untouched (mtime)", st0.st_mtime == st1.st_mtime)
chk("real run logged users=", "users=" in out)
chk("real run gates enumerated", "GATE users-1k" in out and "GATE revenue-10k" in out)
chk("real run has an end line", "event-gates end" in out)
log_after = LOG.read_text(encoding="utf-8", errors="replace") if LOG.exists() else ""
chk("log file appended", len(log_after) > len(log_before))

# 2) synthetic crossing DB (real threshold execution)
tmp = tempfile.mktemp(prefix="cf-s76-crossing-", suffix=".db")
con = sqlite3.connect(tmp)
con.execute("CREATE TABLE users (id TEXT PRIMARY KEY, email TEXT)")
con.execute("CREATE TABLE donations (id TEXT PRIMARY KEY, amount_cents INTEGER, demo INTEGER)")
con.executemany("INSERT INTO users VALUES (?, ?)",
                [(f"u{i}", f"u{i}@x.test") for i in range(1001)])
con.execute("INSERT INTO donations VALUES ('d1', 100150, 0)")  # $1,001.50 real
con.execute("INSERT INTO donations VALUES ('d2', 99900, 1)")   # demo - never revenue
con.commit(); con.close()
env = dict(os.environ, CF_DB_PATH=tmp)
r2 = subprocess.run([PY, str(SCRIPT)], capture_output=True, text=True, env=env, timeout=120)
o2 = (r2.stdout or "") + (r2.stderr or "")
chk("crossing run exit 0", r2.returncode == 0, f"rc={r2.returncode}")
chk("crossing: users-1k CROSSED (1,001 >= 1,000)", "GATE users-1k" in o2 and "CROSSED" in o2)
chk("crossing: revenue counted WITHOUT demo money ($1,001.50)",
    "revenue_usd=1001.50" in o2, o2[:400])
chk("crossing: revenue-1k CROSSED", o2.count("CROSSED") >= 2)
chk("crossing: users-10k still PENDING", "GATE users-10k" in o2 and o2.count("PENDING") >= 2)
chk("crossing: flip-note emitted", "FLIP-NOTE LAUNCH-ADS" in o2)
chk("crossing: pricing flip-note emitted", "FLIP-NOTE Platform-fee" in o2)
chk("crossing: coordinator ALERT line", "ALERT coordinator: gate users-1k CROSSED" in o2)
chk("crossing: logged to the log file",
    os.path.exists(LOG) and "GATE users-1k" in LOG.read_text(encoding="utf-8"))
os.unlink(tmp)

# 3) honest-empty
env2 = dict(os.environ, CF_DB_PATH=os.path.join(tempfile.gettempdir(), "cf-s76-nope.db"))
r3 = subprocess.run([PY, str(SCRIPT)], capture_output=True, text=True, env=env2, timeout=120)
o3 = (r3.stdout or "") + (r3.stderr or "")
chk("bogus path exits 0 (honest-empty)", r3.returncode == 0, f"rc={r3.returncode}")
chk("bogus path reports honest-empty 0", "honest-empty 0" in o3)
chk("bogus path keeps all gates PENDING", "CROSSED" not in o3)

# 4) honesty static law
chk("demo money never revenue", "demo = 0" in src)
chk("receipts ride as context only (never revenue)", "receipts_spend_usd" in src and
    src.count("receipts_cost_usd") >= 1 and "donations_real_cents" in src)
chk("read-only DB access (mode=ro)", "mode=ro" in src)
chk("script never flips ledger rows itself", "MILESTONES.md" not in src)

print(f"CF-S76 verify: {len(fails)} failures")
for x in fails: print("  FAIL:", x)
sys.exit(1 if fails else 0)
