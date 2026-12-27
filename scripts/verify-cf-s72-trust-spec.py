"""CF-S72 harness - offline structural checks for the donated-compute trust spec.
Docs-step pattern (the CF-S27 precedent): NO app code, NO server, NO DB writes.
Usage: python scripts/verify-cf-s72-trust-spec.py   (run from repo root, or anywhere)
Exits 0 only when every check passes. Read-only: git + os.stat + text scans.
"""
import os, re, subprocess, sys

R = "C:/Users/Guilherme/AppData/Local/hermes/projects/compute-fund"
SPEC = "docs/SPECS/DONATED-COMPUTE-TRUST-SPEC.md"
LEDGER = "docs/MILESTONES.md"
GATELOG = "docs/SPECS/GATE-DECISIONS-LOG.md"
DB = R + "/app/compute-fund.db"

results = []
def check(n, ok, msg):
    results.append((n, ok, msg))
    print(("PASS " if ok else "FAIL ") + "check %d: %s" % (n, msg))

def git(*args):
    p = subprocess.run(["git"] + list(args), cwd=R, capture_output=True)
    return p.returncode, p.stdout.decode("utf-8", "replace")

# 0. DB baseline (os.stat only - NEVER connect; the skill law)
st0 = os.stat(DB)

spec_path = os.path.join(R, SPEC.replace("/", os.sep))
check(1, os.path.exists(spec_path) and os.path.getsize(spec_path) > 8000,
      "spec file exists and is substantive (>8KB): %s" % SPEC)

text = open(spec_path, encoding="utf-8").read() if os.path.exists(spec_path) else ""

# 2. committed to git
rc, out = git("ls-files", "--error-unmatch", SPEC)
check(2, rc == 0, "spec file tracked by git (committed)")

# 3. the decision list (8 numbered decisions)
check(3, "WHAT THIS SPEC DECIDES" in text and len(re.findall(r"^\d\. [A-Z]", text, re.M)) >= 8,
      "decision list present (section 0, >=8 numbered decisions)")

# 4. approved-models families (the gate-3 brainstorm names, verbatim)
fams = ["qwen4-family", "kimi-k3", "glm-5", "deepseek", "devstral", "llama-3.3", "qwen3-vl"]
missing = [f for f in fams if f not in text.lower()]
check(4, not missing, "all 7 approved-model families named (missing: %s)" % (missing or "none"))

# 5. tier structure + official-weights-only law
check(5, "OFFICIAL TIER" in text and "STARRED TIER" in text and "OFFICIAL WEIGHTS ONLY" in text,
      "official + starred tiers named; official-weights-only law present")

# 6. the floor decision (three numbers, three jobs)
check(6, "ADMISSION FLOOR = 10" in text and "PREMIUM TIER = 25" in text
      and "FAST-LANE BENCHMARK = 50" in text,
      "floor DECIDED: 10 admission / 25 premium / 50 fast-lane recorded")

# 7. serve-time tokens/s metering law
check(7, "SERVE-TIME TOKENS/S" in text and "INFRASTRUCTURE-METERED" in text,
      "benchmark is serve-time tokens/s, infrastructure-metered (never self-reported)")

# 8. the six taxonomy classes (the row's list, verbatim)
classes = ["forgery", "tampering", "fraud", "squatting", "farming", "exfil"]
missing = [c for c in classes if c not in text.lower()]
check(8, not missing, "all 6 malicious-behavior classes named (missing: %s)" % (missing or "none"))

# 9. lifecycle: flag -> review -> ban-with-appeal
check(9, all(w in text for w in ["FLAG", "REVIEW", "BAN", "APPEAL", "LADDER"]),
      "flag/review/ban-with-appeal lifecycle + ladder present")

# 10. non-cash positioning law (case-insensitive: the spec writes 'NEVER cash')
check(10, "never cash" in text.lower() and "no-returns" in text.lower(),
      "rewards non-cash law + no-returns law present")

# 11. privacy thesis
check(11, "process, they do not store" in text.lower() and "PUBLIC BY LAW" in text,
      "privacy thesis: nodes process-don't-store + node-visible data public by law")

# 12. CF-S25 unblock mapping (build order names the rails)
check(12, all(w in text for w in ["CF-S64", "CF-S25", "R2", "R3"]),
      "CF-S25 unblock mapping present (CF-S64 first, R2/R3 prerequisite carried)")

# 13. ledger row: CF-S72 claimed by Quinn, status in progress or done
led = open(os.path.join(R, LEDGER.replace("/", os.sep)), encoding="utf-8").read()
row = None
for ln in led.splitlines():
    if ln.startswith("| CF-S72 "):
        row = ln
        break
ok13 = bool(row) and ("in progress" in row or "| done |" in row) and "Quinn" in row
check(13, ok13, "ledger row CF-S72 claimed (Quinn, in progress|done)")

# 14. cross-reference: the gate log exists and waits on this spec
gl = open(os.path.join(R, GATELOG.replace("/", os.sep)), encoding="utf-8").read()
check(14, "CF-S72" in gl, "GATE-DECISIONS-LOG.md references CF-S72 (gate 3/5 cross-ref intact)")

# 15. tracked DB untouched (os.stat equality; concurrent prod writes would fail this
#      check for reasons that are NOT the harness - reported honestly either way)
st1 = os.stat(DB)
check(15, (st0.st_size, st0.st_mtime) == (st1.st_size, st1.st_mtime),
      "tracked DB os.stat-only untouched (%d bytes)" % st0.st_size)

fails = [n for n, ok, _ in results if not ok]
print("%d/%d %s" % (len(results) - len(fails), len(results),
                    "ALL PASS" if not fails else "FAILED: checks %s" % fails))
sys.exit(0 if not fails else 1)