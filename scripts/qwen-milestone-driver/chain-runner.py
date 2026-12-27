"""Qwen chain-runner ( Gui's optimization, 2026-12-23 ): continuous work loop
Script-only (ZERO model/token cost). Watches the qwen build session; the
moment a turn finishes (commit moved + process gone), it fires the NEXT resume
immediately - no waiting for the 20-min watchdog tick. The watchdog stays as
the 30-min safety net; this is the fast lane.

Chaining rules (safe-by-construction):
- Only resumes when NO build session process is alive (never overlaps).
- After a turn ends, waits 60s (commit flush + runlog write), then warms
  (if needed) and fires the next-step resume (commit-early law).
- Stops forever on the ledger completion marker (ALL-MILESTONES-CLAIMED-DONE).
- Every action is logged to chain-runner.log (GUI-visible, no silent path).
"""
import subprocess, time, os, json, urllib.request, sqlite3

SANDBOX = "C:/Users/Guilherme/AppData/Local/hermes/projects/compute-fund-quinn"
LOG = "C:/Users/Guilherme/vox_work/qwen4/chain-runner.log"
HERM = "C:/Users/Guilherme/AppData/Local/hermes/bin/hermes.exe"
RESUME = [
    HERM, "-p", "qwen", "chat", "-q",
    "Chain-runner fast resume. Engine pre-warmed, previous step committed EXECUTE, do not narrate: "
    "read docs/MILESTONES.md (your claimed row) + docs/SPECS/MCP-SPEC-COMPUTE-FUND.md build order; "
    "perform the next open build step of the row in progress; if none open, claim the NEXT OPEN row - SKIP any ledger row whose status starts with 'gated:' (event-gated, invisible until the gate fires), "
    "IF NO OPEN ROW EXISTS AT ALL (wave exhausted): append the line 'ALL-MILESTONES-CLAIMED-DONE' to the runlog AND close with 'WAVE EXHAUSTED - coordinator has the baton', verify to a script file, run it, commit with proof, regen + runlog, one short reply. "
    "Commit early and often - the watcher fires the next step the moment yours lands.",
]
KENV = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
DETACHED = 0x00000008 | 0x00000200 | 0x08000000

def log(msg):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(time.strftime("[%H:%M:%S] ") + msg + "\n")

def last_commit_ts():
    try:
        o = subprocess.run(["git", "-C", SANDBOX, "log", "-1", "--format=%ct"],
                           capture_output=True, text=True, timeout=20)
        return int(o.stdout.strip() or 0)
    except Exception:
        return 0

def session_alive():
    try:
        pr = subprocess.run(["powershell", "-NoProfile", "-Command",
            "Get-CimInstance Win32_Process -Filter \"Name='hermes.exe'\" | Where-Object { "
            "$_.CommandLine -match ' -p qwen ' } | Measure-Object | Select-Object -ExpandProperty Count"],
            capture_output=True, text=True, timeout=30)
        return int(pr.stdout.strip() or 0) > 0
    except Exception:
        return True  # unknown -> assume alive (conservative: never overlap)

def engine_loaded():
    try:
        d = json.loads(urllib.request.urlopen("http://127.0.0.1:8090/health", timeout=6).read())
        return bool(d.get("loaded")), d
    except Exception:
        return False, None

def warm():
    deadline = time.time() + 330
    while time.time() < deadline:
        loaded, _ = engine_loaded()
        if loaded: return True
        try:
            req = urllib.request.Request("http://127.0.0.1:8090/v1/chat/completions",
                data=json.dumps({"model": "qwen4", "messages": [{"role": "user", "content": "ping"}],
                                 "max_tokens": 4}).encode(), headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=180).read()
        except Exception: pass
        time.sleep(10)
    return engine_loaded()[0]

def done_forever():
    for p in ["C:/Users/Guilherme/AppData/Local/hermes/projects/compute-fund-QUINN-RUNLOG-2026-12-21.md"]:
        try:
            t = open(p, encoding="utf-8", errors="replace").read()
            if "ALL-MILESTONES-CLAIMED-DONE" in t: return True
        except Exception: pass
    return False

log("chain-runner started (fast lane; watchdog remains the 30-min net)")
prev_commit = last_commit_ts()
last_fire = 0.0
no_commit_fires = 0
while True:
    if done_forever():
        log("completion marker seen - chain runner exits forever")
        break
    if session_alive():
        while session_alive():
            time.sleep(20)
        # turn just ended: flush window for commit + runlog
        time.sleep(60)
    ts = last_commit_ts()
    moved = ts > prev_commit
    prev_commit = max(ts, prev_commit)
    if moved: no_commit_fires = 0
    if not moved:
        # SPIN GUARD (v5.1): 3 consecutive no-commit idle-gap fires = agent in a
        # verify/gate-probe loop - stop firing, log loudly, exit (cron re-runs it
        # later with the same guard; a fired commit resets the streak).
        if no_commit_fires >= 2 and idle_s > 180:
            log("SPIN GUARD tripped: %d no-commit fires - agent likely in verify/probe loop; stopping fires" % no_commit_fires)
            print("QWEN_SPIN no_commit_fires=%d - verify/gate-probe loop suspected; coordinator steering needed (build-only directive)" % no_commit_fires)
            time.sleep(1800)  # 30-min cooldown instead of a fire
            continue
        # idle-gap fast lane: turn ended WITHOUT a new commit (claimed-only or
        # crashed early) - don't wait for the 30-min watchdog; fire if idle > 3min
        idle_s = time.time() - (ts or 0)
        if idle_s > 180 and time.time() - last_fire > 300:
            no_commit_fires += 1
            loaded, _ = engine_loaded()
            if not loaded:
                log("warming (idle gap, no fresh commit)")
                warm()
            try:
                f = open(LOG, "ab")
                subprocess.Popen(RESUME, env=KENV, stdout=f, stderr=f, creationflags=DETACHED)
                last_fire = time.time()
                log(f"IDLE-GAP resume fired (idle {int(idle_s//60)}min)")
            except Exception as e:
                log("RESUME FIRE FAILED: " + str(e)[:100])
        time.sleep(30)
        continue
    loaded, _ = engine_loaded()
    if not loaded:
        log("warming after turn end")
        warm()
    try:
        f = open(LOG, "ab")
        subprocess.Popen(RESUME, env=KENV, stdout=f, stderr=f, creationflags=DETACHED)
        time.sleep(25)
        log("next-step resume fired")
    except Exception as e:
        log("RESUME FIRE FAILED: " + str(e)[:100])
    time.sleep(20)
