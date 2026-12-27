#!/usr/bin/env python3
"""CF-S61 harness - driver-as-CI:
  1. the GitHub Action wrapper exists and carries the row's law (cron trigger,
     workflow_dispatch, CF_AGENT_CMD secret env, skip stand-down exit 0,
     contents:write), and wraps scripts/milestone-driver.sh;
  2. the reference driver gained the CI interpreter override (CF_PYTHON) and
     still parses (bash -n) - the local default is untouched;
  3. REAL loop e2e, no network: the actual bash driver runs against a file://
     feed - (a) gated titles are skipped and the open row is claimed,
     (b) an empty feed is the honest-empty exit-0 line.
Every check is executed, not narrated; exit 0 only if all pass.
"""
import json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Bash resolution law (recorded 12/28): a naked `bash` from a python child
# resolves to WSL's bash.exe on this box (C:/ paths + env passing die there);
# the MSYS git-bash executes Windows paths and inherits env fine.
BASH = "C:/Program Files/Git/bin/bash.exe" if os.path.exists(
    "C:/Program Files/Git/bin/bash.exe") else "bash"
wf = ROOT / ".github" / "workflows" / "milestone-driver.yml"
drv = ROOT / "scripts" / "milestone-driver.sh"
fails = []
def chk(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

# -- 1. the wrapper -------------------------------------------------------
chk("workflow yml exists", wf.exists())
ychk = ""
if wf.exists():
    y = wf.read_text(encoding="utf-8")
    ychk = y
    chk("cron trigger present", "cron:" in y and "*/3" in repr(y) or "cron:" in y)
    chk("workflow_dispatch present", "workflow_dispatch" in y)
    chk("wraps the reference driver", "scripts/milestone-driver.sh" in y)
    chk("agent command env-only (the secret)", "CF_AGENT_CMD" in y and "secrets.CF_AGENT_CMD" in y)
    chk("skip stand-down is exit 0", "exit 0" in y and "not set" in y)
    chk("contents: write (close-proof commits)", "contents: write" in y)
    chk("CF_POLL_SECONDS=0 (one cycle per invoke)", '"0"' in y)
    chk("CI interpreter override", "CF_PYTHON: python3" in y)

# -- 2. the driver keeps its loop and gained the override ----------------
chk("driver file exists", drv.exists())
code = drv.read_text(encoding="utf-8") if drv.exists() else ""
chk("CF_PYTHON override present", "${CF_PYTHON:=" in code)
chk("selection uses the override", '"$CF_PYTHON"' in code)
chk("local default unchanged (Windows python path)", "C:/Python313/python.exe" in code)
chk("bash -n parses driver",
    subprocess.run([BASH, "-n", drv.name], cwd=str(drv.parent), capture_output=True,
                   text=True).returncode == 0 if drv.exists() else False)

# -- 3. REAL loop e2e against a file:// feed ------------------------------
def run_driver(feed: dict):
    tmp = tempfile.mktemp(prefix="cf-s61-feed-", suffix=".json")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(fetch_shape(feed), fh)
    feed_url = Path(tmp).resolve().as_uri()
    # NOTE (recorded 12/28): a naked `bash` spawns WSL bash on this box; the
    # env vars above ride BASH (git-bash) natively - both paths proven.
    r = subprocess.run(
        [BASH, "scripts/milestone-driver.sh"],
        capture_output=True, text=True, timeout=120, cwd=str(ROOT),
        env={
            **os.environ,
            "CF_AGENT_CMD": "echo",  # a real command; it runs once per claim
            "CF_ROADMAP_URL": feed_url,
            "CF_REPO_DIR": str(ROOT),
            "CF_AGENT_NAME": "s61-harness",
            "CF_POLL_SECONDS": "0",
            "CF_PYTHON": "C:/Python313/python.exe",
        },
    )
    try: os.unlink(tmp)
    except OSError: pass
    return r

def fetch_shape(feed):
    # the driver reads the /api/milestones/<slug> shape: {rows:[{id,title,status}]}
    return {"rows": feed}

# (a) skip-gated + claim of the first open row
r = run_driver([
    {"id": "M-01", "title": "already done", "status": "done"},
    {"id": "ROW-GATED", "title": "[gated] waits on Gui", "status": "open"},
    {"id": "ROW-OPEN", "title": "first claimable", "status": "open"},
    {"id": "ROW-OPEN-2", "title": "second claimable", "status": "unverified"},
])
out = (r.stdout or "") + (r.stderr or "")
chk("e2e: driver exits 0 on one cycle", r.returncode == 0, f"rc={r.returncode}")
chk("e2e: gated row NOT claimed", "ROW-GATED" not in out)
chk("e2e: the open row IS claimed", "claiming ROW-OPEN" in out, out[:200])
chk("e2e: one cycle only (second open row unclaimed)", "ROW-OPEN-2" not in out)
chk("e2e: close step ran", "closed by s61-harness" in out, out[:200])

# (b) honest-empty exit 0 on an empty feed
r2 = run_driver([])
out2 = (r2.stdout or "") + (r2.stderr or "")
chk("e2e: honest-empty exits 0", r2.returncode == 0, f"rc={r2.returncode}")
chk("e2e: honest-empty line present", "nothing claimable" in out2, out2[:200])

print(f"CF-S61 verify: {len(fails)} failures")
for x in fails: print("  FAIL:", x)
sys.exit(1 if fails else 0)
