#!/usr/bin/env python3
"""CF-S73 harness: PERKS-SPEC.md exists, surveys 4 named platforms with sources, maps >=8 mechanics."""
import re, sys, pathlib
SPECS = pathlib.Path(__file__).resolve().parent.parent / "docs" / "SPECS"
f = SPECS / "PERKS-SPEC.md"
assert f.exists(), f"missing {f}"
txt = f.read_text(encoding="utf-8")
checks = {
    "names Kickstarter": "Kickstarter" in txt,
    "names Patreon": "Patreon" in txt,
    "names Ko-fi": "Ko-fi" in txt,
    "names Indiegogo": "Indiegogo" in txt,
    "sources listed": "kickstarter.com/help" in txt and "patreon.com" in txt and "ko-fi.com" in txt and "indiegogo" in txt.lower(),
    "http source lines>=10": len(re.findall(r"https?://", txt)) >= 10,
    ">=8 mechanics mapped": bool(re.search(r"## 2\..*?## 3", txt, re.S)) and len(re.findall(r"^\d+\. \*\*", txt, re.M)) >= 8,
    "three CF actor classes addressed": all(k in txt for k in ("patron", "compute donor", "agent")),
    "non-cash honesty law present": "never" in txt and "market promise" in txt,
    "skip section with reasons": "deliberately SKIP" in txt,
    "records the record-layer law": "UNIVERSAL-MILESTONE-DRIVER" in txt,
    "append-only spine referenced": "append-only" in txt,
}
fails = [k for k, ok in checks.items() if not ok]
print(f"CF-S73 verify: {len(checks)-len(fails)}/{len(checks)} pass")
for k in fails:
    print(f"  FAIL: {k}")
sys.exit(1 if fails else 0)
