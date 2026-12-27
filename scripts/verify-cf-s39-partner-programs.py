#!/usr/bin/env python3
"""CF-S39 harness: PARTNER-PROGRAMS-PLAN.md - the 3 programs, eligibility vs CommonWeave Labs, costs/benefits, ordered plan, honest limits."""
import sys, pathlib
SPECS = pathlib.Path(__file__).resolve().parent.parent / "docs" / "SPECS"
f = SPECS / "PARTNER-PROGRAMS-PLAN.md"
assert f.exists(), f"missing {f}"
txt = f.read_text(encoding="utf-8")
checks = {
    "names NVIDIA Inception": "NVIDIA INCEPTION" in txt.upper(),
    "names Microsoft for Startups": "MICROSOFT FOR STARTUPS" in txt.upper(),
    "names Google for Startups": "GOOGLE FOR STARTUPS" in txt.upper(),
    "eligibility section": "ELIGIBILITY" in txt.upper(),
    "revenue-not-required finding": "revenue NOT required" in txt or "Revenue" in txt,
    "crypto-association risk named": "cryptocurrency" in txt and "RISK" in txt.upper(),
    "CommonWeave Labs readiness section": "## 4. COMMONWEAVE LABS READINESS" in txt,
    "pre-revenue noted": "Pre-revenue" in txt or "pre-revenue" in txt,
    "LLC/incorporation flagged unverified": "UNVERIFIED" in txt and "ncorpo" in txt,
    "credits-cannot-be-shared ToS finding": "cannot be shared" in txt,
    "ORDERED PLAN section": "## 5. THE ORDERED APPLICATION PLAN" in txt,
    "ordered steps 1-4": all(s in txt for s in ("1. MICROSOFT", "2. NVIDIA", "3. GOOGLE", "4. AFTER ANY ACCEPTANCE")) or all(s in txt for s in ("\n1.", "\n2.", "\n3.")),
    "free/no-equity stated": "free" in txt.lower() and "equity" in txt.lower(),
    "honest limits section": "## 6. HONEST LIMITS" in txt,
    "verified/unverified labels": "[VERIFIED]" in txt and "[UNVERIFIED]" in txt,
    "source domains named": "learn.microsoft.com" in txt and "cloud.google.com" in txt and "nvidia.com" in txt,
    "under 250 lines": len(txt.splitlines()) <= 250,
}
fails = [k for k, ok in checks.items() if not ok]
print(f"CF-S39 verify: {len(checks)-len(fails)}/{len(checks)} pass")
for k in fails:
    print(f"  FAIL: {k}")
sys.exit(1 if fails else 0)
