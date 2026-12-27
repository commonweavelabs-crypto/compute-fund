#!/usr/bin/env python3
"""CF-S62 harness: MCP-DRIVER.md carries the next() verb contract + onboarding,
and the companion deliverables (driver script + profile doc) exist and parse."""
import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
f = ROOT / "docs" / "MCP-DRIVER.md"
fails = []
def chk(name, ok, detail=""):
    if not ok: fails.append(f"{name} {detail}")
chk("MCP-DRIVER.md exists", f.exists())
txt = f.read_text(encoding="utf-8") if f.exists() else ""
for needle in ['next(', 'claim_milestone', 'close_milestone', 'done_criteria',
               'state: "planned"', 'gated', 'null',
               'Streamable HTTP', 'SHA-256', 'proof']:
    chk(f"page mentions {needle!r}", needle in txt)
chk("deterministic selection section", "Selection law" in txt)
chk("honest-empty law stated", "honest-empty" in txt or "an honest-empty" in txt)
chk("refusals law stated", "Refusals reuse" in txt)
chk("companion profile (CF-S63) linked", "CREATOR-DRIVER-PROFILE.md" in txt)
chk("reference driver linked", "scripts/milestone-driver.sh" in txt)
chk("platform-is-record law cited", "UNIVERSAL-MILESTONE-DRIVER" in txt)

# companion: the 50-line reference driver parses and stays ~50 lines
drv = ROOT / "scripts" / "milestone-driver.sh"
chk("milestone-driver.sh exists", drv.exists())
if drv.exists():
    code = drv.read_text(encoding="utf-8")
    lines = [l for l in code.splitlines() if l.strip() and not l.strip().startswith("#")]
    chk("driver <= 60 executable lines (50-line reference)", 40 <= len(lines) <= 60, f"{len(lines)}")
    chk("driver is bash", code.startswith("#!/" ) or "#!/bin" in code.splitlines()[0])
    for n in ["next", "claim", "close", "proof", "sleep", "while"]:
        chk(f"driver loop step {n!r}", n in code)
    r = subprocess.run(["bash", "-n", drv.name], cwd=str(drv.parent), capture_output=True, text=True, shell=False)
    chk("bash -n parses driver", r.returncode == 0, r.stderr[:120])

# companion: the profile doc exists
chk("CREATOR-DRIVER-PROFILE.md exists", (ROOT / "docs" / "CREATOR-DRIVER-PROFILE.md").exists())

print(f"CF-S62 verify: {len(fails)} failures")
for x in fails: print(f"  FAIL: {x}")
sys.exit(1 if fails else 0)
