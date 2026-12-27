#!/usr/bin/env python3
"""CF-S63 harness: CREATOR-DRIVER-PROFILE.md carries claims filters/gating/cadence;
the profile example parses as JSON; driver script honors skip_gated + poll."""
import json, re, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
f = ROOT / "docs" / "CREATOR-DRIVER-PROFILE.md"
fails = []
def chk(name, ok, detail=""):
    if not ok: fails.append(f"{name} {detail}")
chk("profile doc exists", f.exists())
txt = f.read_text(encoding="utf-8") if f.exists() else ""
txt_ws = " ".join(txt.split())
for needle in ["skip_gated", "poll_seconds", "gating", "cadence", "claim_filters",
               "backoff", "UNIVERSAL-MILESTONE-DRIVER", "next()", "Credentials",
               "driver.profile.json", "403"]:
    chk(f"doc mentions {needle!r}", needle in txt)
chk("platform-decided gating law stated", "platform-decided" in txt)
chk("no server reads the file (platform-is-record law)", "No server reads this file ever" in txt_ws)

# the embedded profile example must be valid JSON
m = re.search(r"```json\n(.*?)```", txt, re.S)
chk("profile example block present", bool(m))
if m:
    try:
        prof = json.loads(m.group(1))
        chk("claim_filters.skip_gated present", prof["claim_filters"]["skip_gated"] is True)
        chk("cadence.poll_seconds present", prof["cadence"]["poll_seconds"] > 0)
        chk("no credentials in the profile", not any("token" in k.lower() or "secret" in k.lower() for k in json.dumps(prof).lower().split(',')) and "CF_AGENT_TOKEN" not in m.group(1))
    except Exception as e:
        chk("profile example parses as JSON", False, str(e))

# driver script mirrors the profile contract
drv = ROOT / "scripts" / "milestone-driver.sh"
chk("reference driver exists", drv.exists())
if drv.exists():
    code = drv.read_text(encoding="utf-8")
    chk("driver reads CF_SKIP_GATED", "CF_SKIP_GATED" in code)
    chk("driver reads CF_POLL_S", "CF_POLL_S" in code)
    chk("driver never stores the token (env only)", "CF_AGENT_TOKEN:?" in code and "token-file" not in code)
    r = subprocess.run(["bash", "-n", drv.name], cwd=str(drv.parent), capture_output=True, text=True, shell=False)
    chk("bash -n parses driver", r.returncode == 0, r.stderr[:120])

print(f"CF-S63 verify: {len(fails)} failures")
for x in fails: print(f"  FAIL: {x}")
sys.exit(1 if fails else 0)
