#!/usr/bin/env python3
"""CF-S37 harness: CREATOR-OUTREACH-PLAYBOOK.md - demographic, wants, congregation, incumbent mechanisms, sources + verification labels."""
import re, sys, pathlib
SPECS = pathlib.Path(__file__).resolve().parent.parent / "docs" / "SPECS"
f = SPECS / "CREATOR-OUTREACH-PLAYBOOK.md"
assert f.exists(), f"missing {f}"
txt = f.read_text(encoding="utf-8")
checks = {
    "names the archetype (kubLbppwEaE)": "kubLbppwEaE" in txt,
    "WHO section": "## 1. WHO THEY ARE" in txt,
    "WANTS section": "## 2. WHAT THEY WANT" in txt,
    "CONGREGATION section": "## 3. WHERE THEY CONGREGATE" in txt,
    "INCUMBENT MECHANISMS section": "## 4. THE INCUMBENT PLAYBOOK" in txt,
    "mechanism table present": "| Mechanism | Patreon | Ko-fi |" in txt,
    "names Patreon + Ko-fi + BMC fees": all(k in txt for k in ("Patreon", "Ko-fi", "Buy Me a Coffee")) and "10%" in txt and "0%" in txt and "5%" in txt,
    "CF-S27 target-list tie": "CF-S27" in txt,
    "email-asset tie (OUTREACH-CREATORS-EMAILS)": "OUTREACH-CREATORS-EMAILS.md" in txt,
    "10-creator acceptance test named": "10-CREATOR ACCEPTANCE TEST" in txt or "10 real first-contact" in txt,
    "honest limits section": "## 7. HONEST LIMITS" in txt,
    "verified/unverified labels": "[VERIFIED]" in txt and "[UNVERIFIED]" in txt,
    "http/scheme source lines >= 5": len(re.findall(r"(ko-fi\.com|patreon|buymeacoffee|Agent Reach)", txt)) >= 5,
    "under 250 lines": len(txt.splitlines()) <= 250,
}
fails = [k for k, ok in checks.items() if not ok]
print(f"CF-S37 verify: {len(checks)-len(fails)}/{len(checks)} pass")
for k in fails:
    print(f"  FAIL: {k}")
sys.exit(1 if fails else 0)
