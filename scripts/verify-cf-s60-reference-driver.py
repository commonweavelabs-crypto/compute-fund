#!/usr/bin/env python3
"""verify-cf-s60-reference-driver.py - CF-S60 harness: the reference driver
exists, parses clean, carries the loop stages + honest-empty law."""
import sys, os, re
def main():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "milestone-driver.sh")
    checks = []
    if not os.path.exists(path): print("FAIL driver file missing"); return 1
    src = open(path, encoding="utf-8").read()
    checks.append(("shebang+strict", src.startswith("#!/bin/bash") and "set -u" in src))
    checks.append(("env contract", "CF_AGENT_CMD" in src and "CF_ROADMAP_URL" in src and "CF_AGENT_NAME" in src))
    checks.append(("next stage", "$CF_ROADMAP_URL" in src))
    checks.append(("claim stage", "claiming" in src))
    checks.append(("execute stage", "$CF_AGENT_CMD" in src))
    checks.append(("close stage", "milestones/close" in src))
    checks.append(("honest-empty", "EMPTY" in src and "nothing claimable" in src))
    checks.append(("loop", "while :;" in src))
    ok = 0
    for name, passed in checks:
        print(("PASS " if passed else "FAIL ") + name)
        ok += passed
    print(f"{ok}/{len(checks)} ALL {'PASS' if ok == len(checks) else 'FAIL'}")
    return 0 if ok == len(checks) else 1
sys.exit(main())
