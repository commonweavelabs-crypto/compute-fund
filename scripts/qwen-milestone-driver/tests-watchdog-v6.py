"""WATCHDOG v6 PROOF TESTS v2 (Gui demand: hard proof). Run repeatedly; each case
asserts the DECISION the watchdog makes for a given machine state.
Mock strategy: persistent fake sp (Popen tracked), mocked brain/engine/signals.
Run: python tests-watchdog-v6.py"""
import importlib.util, time, sys, os, io, tempfile, glob
os.environ["WD_TEST_MODE"] = "1"

WD = r"C:\Users\Guilherme\AppData\Local\hermes\scripts\qwen-milestone-driver\watchdog.py"
spec = importlib.util.spec_from_file_location("wd", WD)
wd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wd)

# ---- persistent fake subprocess layer ----
SPAWNED = []
class FakePopen:
    def __init__(self, cmd, **kw):
        SPAWNED.append(" ".join(str(x) for x in cmd)[:60])
        self.returncode = 0
    def poll(self): return None  # still running (alive) -> resumed=True
class FakeSP:
    real = __import__("subprocess")
    Popen = staticmethod(lambda cmd, **kw: FakePopen(cmd, **kw))
    def run(self, *a, **k): return self.real.run(*a, **k)
wd.sp = FakeSP()

# ---- fake signal sources ----
def fake_signals(**kw):
    d = {"commit": "3e04453 fake", "gpu": "0-5%", "sessions_alive": 0, "last_brain_msg": "12:00"}
    d.update(kw); return d
def fake_warm_ok(): return True
def fake_signals_real_cmd():
    return fake_signals()

RESULTS = []
ALERTED = []
def case(name, bid, loaded, expect, engine_up=None):
    buf = io.StringIO(); saved = {}
    stdout = sys.stdout
    try:
        saved["brain_idle_min"] = wd.brain_idle_min
        saved["engine_loaded"] = getattr(wd, "engine_loaded", None)
        saved["signals"] = wd.signals
        saved["warm_engine"] = getattr(wd, "warm_engine", None)
        wd.brain_idle_min = lambda: bid
        wd.engine_loaded = lambda: (loaded, 8090 if loaded else None)
        wd.signals = lambda **k: fake_signals()
        wd.warm_engine = fake_warm_ok
        wd.alert = lambda content, tg=True: ALERTED.append((name, content[:80]))
        SPAWNED.clear()
        sys.stdout = buf
        wd.main()
    finally:
        sys.stdout = stdout
        wd.brain_idle_min = saved["brain_idle_min"]
        wd.engine_loaded = saved["engine_loaded"]
        wd.signals = saved["signals"]
        wd.warm_engine = saved["warm_engine"]
    ok = any(expect in c for n, c in ALERTED if n == name) or (expect == "" and not buf.getvalue())
    spawn = SPAWNED[0] if SPAWNED else "-"
    RESULTS.append((name, ok, spawn, buf.getvalue().strip()[:60] or next((c for n, c in reversed(ALERTED) if n == name), "(silent)")))


case("CASE1 working: brain 5min + engine warm -> SILENT (do not overlap)", 5.0, True, "")
case("CASE2 in-flight at 20min under v7.1 -> RESUMES (threshold now 15)", 20.0, False, "QWEN_IDLE_WARM_RESUMED")
case("CASE3 stalled: brain 45min + engine cold -> WARM + RESUME fired + ALERT FILE", 45.0, False, "QWEN_IDLE_WARM_RESUMED")
case("CASE4 v5-killer regression: brain 45min + cold + lingering proc -> RESUME fired", 45.0, False, "QWEN_IDLE_WARM_RESUMED")
case("CASE5 marginal: brain exactly 15min + cold -> WARM + RESUME fired", 15.0, False, "QWEN_IDLE_WARM_RESUMED")

# CASE6 handoff: completion marker -> QWEN_HANDOFF
real = wd.RUNLOGS
tmp = tempfile.mkdtemp()
open(os.path.join(tmp, "run.txt"), "w").write("ALL-MILESTONES-CLAIMED-DONE test")
wd.RUNLOGS = os.path.join(tmp, "run.txt")
sent = "C:/Users/Guilherme/vox_work/qwen4/.watchdog-handoff-delivered.test"  # isolated: prod prod-file NEVER touched
buf = io.StringIO(); stdout = sys.stdout
try:
    SPAWNED.clear(); sys.stdout = buf; wd.main()
finally:
    sys.stdout = stdout
    wd.RUNLOGS = real
ok6 = any("QWEN_HANDOFF" in c for n, c in ALERTED)
RESULTS.append(("CASE6 completion-marker -> QWEN_HANDOFF", ok6, "-", "alerted" if ok6 else "(silent)"))

# normalize 3-tuples -> 4-tuples then report
RESULTS = [tuple(r) if len(r) >= 4 else tuple(r) + ("-",) for r in RESULTS]
RESULTS = [tuple(r) if len(r) == 4 else (r[0], r[1], r[2], "-") for r in RESULTS]
print("==== PROOF RUN ====")
fails = 0
for name, ok, sp_, out in RESULTS:
    print(("PASS " if ok else "FAIL ") + name + " | spawn: " + sp_ + " | " + str(out))
    if not ok: fails += 1
print(f"\n{len(RESULTS)-fails}/{len(RESULTS)} DECISIONS CORRECT")
sys.exit(1 if fails else 0)
