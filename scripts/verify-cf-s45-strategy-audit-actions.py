#!/usr/bin/env python3
"""CF-S45 harness: STRATEGY-AUDIT-ACTIONS.md - the 3 audit actions, distribution-first list, record numbers, A1-A8 from POSITIONING-ACTIONS.md, honest limits."""
import sys, pathlib
SPECS = pathlib.Path(__file__).resolve().parent.parent / "docs" / "SPECS"
f = SPECS / "STRATEGY-AUDIT-ACTIONS.md"
assert f.exists(), f"missing {f}"
txt = f.read_text(encoding="utf-8")
checks = {
    "audit source doc named": "STRATEGY-AUDIT-2026-12-24.md" in txt,
    "POSITIONING-ACTIONS.md named": "POSITIONING-ACTIONS.md" in txt,
    "action 1 distribution-first": "DISTRIBUTION BEFORE FEATURES" in txt,
    "action 2 record numbers": "RECORD NUMBERS" in txt,
    "action 3 10-creator test": "10-CREATOR ACCEPTANCE TEST" in txt,
    "distribution items D1-D6": all(f"D{i}." in txt for i in range(1, 7)),
    "record items R1-R4": all(f"R{i}." in txt for i in range(1, 5)),
    "A1-A8 all present": all(s in txt for s in ("A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8")),
    "six metrics source (investor-metrics endpoint)": "investor-metrics" in txt,
    "CF-S24 tie named": "CF-S24" in txt,
    "order-of-operations section": "## 4. ORDER OF OPERATIONS" in txt,
    "honest limits section": "## 5. HONEST LIMITS" in txt,
    "under 250 lines": len(txt.splitlines()) <= 250,
}
fails = [k for k, ok in checks.items() if not ok]
print(f"CF-S45 verify: {len(checks)-len(fails)}/{len(checks)} pass")
for k in fails:
    print(f"  FAIL: {k}")
sys.exit(1 if fails else 0)
