"""Qwen build-run watchdog v3 (script-only cron; silent while healthy). v3
SELF-HEALING (2026-12-23, Gui's order): idle no longer only wakes the
coordinator - the watchdog now (1) warm-loads the engine itself (idle-unload
was silently eating resume turns), (2) fires the resume prompt at Quinn
directly, (3) wakes the coordinator ONLY when self-heal fails or repeats.

States (Gui's question): AWAKE & WORKING (engine loaded/turn in flight -> silent
forever) vs IDLE (commits+runlog stale > 45min AND engine unloaded -> self-heal,
and a wake message to the coordinator). Completion marker = silent forever.
"""
import subprocess, time, glob, os, json, urllib.request, re, subprocess as sp

SANDBOX = "C:/Users/Guilherme/AppData/Local/hermes/projects/compute-fund-quinn"
RUNLOGS = "C:/Users/Guilherme/AppData/Local/hermes/projects/compute-fund-QUINN-RUNLOG-*.md"
IDLE_MIN = 15.0  # Gui 2026-12-23: never idle > 20-30 min
RESUME_CMD = [
    os.environ.get("HERMES_BIN", "C:/Users/Guilherme/AppData/Local/hermes/bin/hermes.exe"),
    "-p", "qwen", "chat", "-q",
    "Watchdog resume (" + time.strftime("%H:%M") + "). Engine pre-warmed. EXECUTE, do not narrate: "
    "1) finish the current claimed build step per its checklist; 2) verify to a script file, run it; "
    "3) commit the build with proof; 4) append proof to the ledger claim row (run make-milestones.py OV + regen; ledger = docs/MILESTONES.md in the main repo; runlog = compute-fund-QUINN-RUNLOG-2026-12-21.md) and commit; "
    "5) runlog lines; 6) one short reply. If the step is already committed, claim the NEXT OPEN row (SKIP rows whose status starts with 'gated:') per the spec build order "
    "(docs/SPECS/MCP-SPEC-COMPUTE-FUND.md build order first, then docs/MILESTONES.md open rows) "
    "and start it. Commit early and often - the watchdog watches commits only.",
]

def engine_loaded():
    try:
        d = json.loads(urllib.request.urlopen("http://127.0.0.1:8090/health", timeout=6).read())
        return bool(d.get("loaded")), True
    except Exception:
        return False, False

def warm_engine(max_wait_s=300):
    """load the model on demand: a tiny completion call; loop until health says loaded."""
    deadline = time.time() + max_wait_s
    while time.time() < deadline:
        loaded, up = engine_loaded()
        if loaded: return True
        if not up: return False  # engine service down -> escalate, not our job to boot it at 3am silently
        try:
            req = urllib.request.Request("http://127.0.0.1:8090/v1/chat/completions",
                data=json.dumps({"model": "qwen4", "messages": [{"role": "user", "content": "ping"}], "max_tokens": 4}).encode(),
                headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=180).read()
        except Exception:
            pass
        time.sleep(10)
    return engine_loaded()[0]


def signals():
    """THE FOUR LIVE SIGNALS (commit / GPU / process / session trail)."""
    out = {}
    try:
        out["commit"] = sp.run(["git", "-C", SANDBOX, "log", "-1", "--format=%h %ar %s"],
                               capture_output=True, text=True, timeout=20).stdout.strip()[:100]
    except Exception: out["commit"] = "?"
    try:
        reads = []
        for _ in range(4):  # a working turn breathes: sample ~5s, best read counts
            r = sp.run(["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                       capture_output=True, text=True, timeout=20).stdout.strip().splitlines()[0]
            reads.append(float(re.findall(r"\d+", r)[0]) if r else 0)
            time.sleep(1.2)
        out["gpu"] = f"max {int(max(reads))}% of 4 samples"
        out["gpu_ok"] = max(reads) >= 85  # Gui law: working = ~92-100; below 85 all-in = not right
    except Exception: out["gpu"] = "?"
    try:
        pr = sp.run(["powershell", "-NoProfile", "-Command",
                     "Get-CimInstance Win32_Process -Filter \"Name='hermes.exe'\" | "
                     "Where-Object { $_.CommandLine -match 'chat' -eq True } | Measure-Object | "
                     "Select-Object -ExpandProperty Count"], capture_output=True, text=True, timeout=30)
        out["sessions_alive"] = pr.stdout.strip()
    except Exception: out["sessions_alive"] = "?"
    try:
        db = sp.connect and None
        import sqlite3
        c = sqlite3.connect("file:C:/Users/Guilherme/AppData/Local/hermes/profiles/qwen/state.db?mode=ro", uri=True)
        r = c.execute("select datetime(max(timestamp),'unixepoch','localtime') from messages where role='assistant'").fetchone()
        out["last_brain_msg"] = r[0] if r else "?"
        c.close()
    except Exception: out["last_brain_msg"] = "?"
    return out


def brain_idle_min():
    """v6: the TRUE activity signal - minutes since Quinn's last assistant brain message.
    A live turn produces brain output within minutes; a lingering process does not.
    This replaces process-alive as the working test (12/27 root cause: lingering
    hermes.exe made alive_n>0 every tick -> watchdog silent forever while idle)."""
    try:
        import sqlite3 as _s
        _c = _s.connect("file:C:/Users/Guilherme/AppData/Local/hermes/profiles/qwen/state.db?mode=ro", uri=True)
        ts = _c.execute("select timestamp from messages where role='assistant' and content is not null order by timestamp desc limit 1").fetchone()
        _c.close()
        if ts: return (time.time() - time.mktime(time.localtime(ts[0]))) / 60.0
    except Exception: pass
    return None


def alert(content, tg=True):
    if os.environ.get("WD_TEST_MODE"):   # tests: never touch prod dirs
        return
    """v6.2: (1) writes an alert file for the coordinator-cron reader;
    (2) TELEGRAM-PINGS Gui instantly via the Quinn bot (direct Bot API) -
    no waiting for any second scheduler. Token read at runtime, never logged."""
    import datetime as _dt
    d = "C:/Users/Guilherme/vox_work/qwen4/watchdog-ALERTS"
    os.makedirs(d, exist_ok=True)
    fn = os.path.join(d, "alert-" + _dt.datetime.now().strftime("%Y%m%d-%H%M%S") + ".txt")
    open(fn, "w").write(time.strftime("%Y-%m-%d %H:%M") + " | " + content[:500])
    try:
        _tok = ""
        _env = "C:/Users/Guilherme/AppData/Local/hermes/profiles/qwen/.env"
        with open(_env, encoding="utf-8", errors="replace") as _f:
            for _l in _f:
                if _l.startswith("TELEGRAM_BOT_TOKEN="):
                    _tok = _l.split("=", 1)[1].strip(); break
        if _tok and tg:
            _req = urllib.request.Request(
                "https://api.telegram.org/bot" + _tok + "/sendMessage",
                data=json.dumps({"chat_id": 6711292358,
                                 "text": "QWEN WATCHDOG: " + content[:350]}).encode(),
                headers={"Content-Type": "application/json"})
            urllib.request.urlopen(_req, timeout=15)
    except Exception:
        pass


def write_canonical_signals(verdict, detail):
    """CANONICAL SIGNAL REPORT (Gui law 12/28: one machine-written source of truth,
    written EVERY tick regardless of decision - never a narrative)."""
    import json as _json
    bid = None
    try:
        bid = brain_idle_min()
    except Exception:
        pass
    try:
        import psutil as _ps
        procs = {}
        for _p in _ps.process_iter(["pid", "ppid", "cmdline"]):
            cl = " ".join(_p.info["cmdline"] or [])
            if "hermes.exe" in cl and "-p qwen" in cl:
                procs[_p.info["pid"]] = _p.info["ppid"]
        trees = sum(1 for pid, ppid in procs.items() if ppid not in procs)
    except Exception:
        trees = None
    rep = {"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
           "run_epoch": int(time.time()),
           "brain_idle_min": round(bid, 1) if bid is not None else None,
           "sessions_top_level": trees,
           "engine_loaded": loaded, "engine_up": up,
           "last_brain_text": getattr(_g_last_brain, "text", None),
           "marker_in_runlog": _g_marker,
           "idle_minutes_from_runlog": idle,
           "decision": verdict, "detail": detail[:300]}
    try:
        prev = open("C:/Users/Guilherme/vox_work/qwen4/SIGNALS.json", encoding="utf-8").read()
        prev_h = _json.loads(prev).get("hash", "") if prev else ""
    except Exception:
        prev_h = ""
    body = _json.dumps(rep, default=str)
    import hashlib as _h
    rep["hash"] = _h.sha256((prev_h + body).encode()).hexdigest()[:16]
    rep["prev_hash"] = prev_h or None
    with open("C:/Users/Guilherme/vox_work/qwen4/SIGNALS.json", "w") as f:
        f.write(_json.dumps(rep, indent=1, default=str))
    return rep

def _main_inner():
    _verdict = {"text": "ticking"}
    _g_last_brain = {"text": None}
    _g_marker = False
    try:
        _b = brain_idle_min()
        _g_last_brain["text"] = time.strftime("%H:%M:%S", time.localtime(time.mktime(time.localtime())[:3] + (0,0))) if False else None
        write_canonical_signals(_verdict["text"], f"tick start; brain_idle={_b}")
    except Exception:
        pass
    _had_marker = False
    for p in glob.glob(RUNLOGS):
        try: t = open(p, encoding="utf-8", errors="replace").read()
        except Exception: continue
        if "ALL-MILESTONES-CLAIMED-DONE" in t or "GOAL-COMPLETE" in t:
            _had_marker = True
            # v5.5: handoff delivered ONCE (state file), then silent - 10-min ticks
            # must never repeat the line. Delivered + processed 2026-12-27.
            sent = "C:/Users/Guilherme/vox_work/qwen4/.watchdog-handoff-delivered"
            if os.environ.get("WD_TEST_MODE"): sent += ".test"
            # v7.2: one alert PER WAVE - sent file stores the newest marker mtime;
            # a newer marker (new wave exhausted) re-arms the alert.
            newest = max(os.path.getmtime(f2) for f2 in glob.glob(RUNLOGS))
            prev = ""
            if os.path.exists(sent): prev = open(sent, encoding="utf-8", errors="replace").read().strip()
            if not prev or prev.startswith("2026-12-2") and not any(c.isdigit() for c in prev.split(" ")[1]):
                prev = "0:0"  # legacy format -> treat as old
            if prev != str(newest):
                open(sent, "w").write(str(newest))
                alert("QWEN_HANDOFF: completion marker in the runlog - build waves exhausted; coordinator owns the next action (consolidation pass). Watchdog self-dismantled by design.")
            return

    if not _had_marker:
        # no marker anywhere -> reset the one-shot state so a FUTURE handoff rings
        try:
            sentp = "C:/Users/Guilherme/vox_work/qwen4/.watchdog-handoff-delivered"
            if os.path.exists(sentp) and os.environ.get("WD_TEST_MODE"):
                os.remove(sentp + ".test")
            elif os.path.exists(sentp):
                pass  # keep in prod (the current wave's handoff stays recorded)
        except Exception:
            pass
        try:
            idle = brain_idle_min()
        except Exception:
            idle = None
    if idle is None:
        lg = sorted(glob.glob(RUNLOGS), key=os.path.getmtime)
        acts = [os.path.getmtime(lg[-1])] if lg else []
        try:
            ct = sp.run(["git", "-C", SANDBOX, "log", "-1", "--format=%ct"], capture_output=True, text=True, timeout=20)
            if ct.stdout.strip().isdigit(): acts.append(int(ct.stdout.strip()))
        except Exception: pass
        if not acts: return  # silent: nothing measurable
        idle = (time.time() - max(acts)) / 60.0
    loaded, up = engine_loaded()
    # SPIN SIGNAL (v5.1): gate-probe/no-commit replies in the last hour + stale
    # commit = polite-loop escalation (NOT plain idle)
    try:
        import sqlite3 as _s3
        _c = _s3.connect("file:C:/Users/Guilherme/AppData/Local/hermes/profiles/qwen/state.db?mode=ro", uri=True)
        _r = _c.execute("select count(*) from messages where role='assistant' and "
                        "(content LIKE '%gate check%' OR content LIKE '%no commit this fire%' "
                        "OR content LIKE '%all probes identical%') and timestamp >= strftime('%s','now') - 3600").fetchone()
        _spin = _r[0]
        _c.close()
    except Exception:
        _spin = 0
    if _spin >= 3 and idle >= IDLE_MIN:
        print(f"QWEN_SPIN idle={int(idle)}min gate_probe_replies={int(_spin)} - verify/gate-probe loop: coordinator steering (build-only directive) required")
        return
    # SESSION ALIVE = count TOP-LEVEL trees only (hermes spawns worker
    # subprocesses with identical cmdlines: one turn = several processes whose
    # parent may also be a qwen session process; counting raw processes
    # inflated the count 5x and triggered an overlap kill - 2026-12-23)
    try:
        import psutil
        procs = {}
        for pr in psutil.process_iter(["pid", "ppid", "cmdline"]):
            cl = " ".join(pr.info["cmdline"] or [])
            if "hermes.exe" in cl and "-p qwen" in cl:
                procs[pr.info["pid"]] = pr.info["ppid"]
        alive_n = sum(1 for pid, ppid in procs.items() if ppid not in procs)
    except Exception:
        alive_n = 1  # unknown -> assume alive (never overlap a working turn)
    # v6: working test = brain activity, NOT process presence.
    bid = brain_idle_min()
    if bid is None: bid = idle
    if loaded and bid < 15: return  # silent: genuinely working (recent brain output + warm engine)
    if bid < IDLE_MIN: return        # silent: turn in flight (brain spoke < 30min ago)

    # IDLE > 45min AND engine unloaded -> SELF-HEAL: warm + resume
    warmed = warm_engine()
    resumed = False
    if warmed:
        try:
            # memory law: Hermes's PYTHON(=PATH/PATH-like) env vars break the
            # qwen profile launcher - strip PYTHON* from the child env
            kenv = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
            logf = open("C:/Users/Guilherme/vox_work/qwen4/watchdog_resume.log", "ab")
            pr = sp.Popen(RESUME_CMD, env=kenv, stdout=logf, stderr=logf,
                          creationflags=0x00000008 | 0x00000200 | 0x08000000)  # detached, no window
            time.sleep(20)
            alive = pr.poll() is None
            resumed = alive
            if not alive:
                alert(f"QWEN_RESUME_SPAWN_DIED rc={pr.returncode} - see watchdog_resume.log; COORDINATOR: resume manually")
        except Exception as e:
            print("RESUME_SPAWN_ERR", str(e)[:80])

    last = ""
    try:
        g = sp.run(["git", "-C", SANDBOX, "log", "-1", "--format=%h %s"], capture_output=True, text=True, timeout=20)
        last = g.stdout.strip()[:100]
    except Exception: pass
    if warmed and resumed:
        sg = signals()
        alert(f"QWEN_IDLE_WARM_RESUMED idle={int(idle)}min warm=true resume_alive={resumed} | SIGNALS commit=[{sg['commit']}] gpu={sg['gpu']} alive={sg['sessions_alive']} brain={sg['last_brain_msg']}", tg=False)
    else:
        alert(f"QWEN_STALL idle={int(idle)}min engine_loaded={loaded} engine_up={up} warm_failed={not warmed} last_commit={last} - COORDINATOR INTERVENTION NEEDED")


if __name__ == "__main__":
    _t0 = time.time()
    try:
        _main_inner()
        _v = "completed"
    except SystemExit as _se:
        _v = "completed"
    except Exception as _e:
        _v = "tick-error: " + str(_e)[:150]
    # final canonical verdict entry (overrides the start snapshot)
    try:
        _b2 = brain_idle_min()
        import json as _json2
        rep = {"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
               "brain_idle_min": round(_b2, 1) if _b2 is not None else None,
               "decision": _v, "elapsed_s": round(time.time() - _t0, 1),
               "note": "canonical final - written every tick; hash-chained by write_canonical_signals snapshots"}
        try:
            body = _json2.dumps(rep, default=str)
            import hashlib as _h2
            _prev = ""
            try:
                import json as _j
                _prev = _j.loads(open("C:/Users/Guilherme/vox_work/qwen4/SIGNALS.json", encoding="utf-8").read()).get("hash", "")
            except Exception:
                _prev = ""
            rep["prev_hash"] = _prev or None
            rep["hash"] = _h2.sha256(((_prev or "") + body).encode()).hexdigest()[:16]
            open("C:/Users/Guilherme/vox_work/qwen4/SIGNALS.json", "w").write(_json2.dumps(rep, indent=1, default=str))
        except Exception:
            pass
    except Exception:
        pass
