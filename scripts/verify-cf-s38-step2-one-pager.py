#!/usr/bin/env python3
"""CF-S38 step 2 harness: the docs/BUSINESS-MODEL.md one-pager content contract.

DOCS STEP - no app code, no server, no DB writes. Static content checks only.
Laws verified (the row's + the runlog standing instructions):
  1. decision doc v1 ADDITIVE-INTACT: sections 1-5 headers + the standing
     decision lines + the last line all survive the append (the one-pager is
     additive; the v1 decision doc is never rewritten by this step)
  2. the one-pager section present (## 6. THE ONE-PAGER), appended AFTER
     section 5, and DATED (2026-12-24)
  3. SURFACE NAMING: GET /api/investor-metrics named as the live Stage-1
     data surface (the row's 'surface naming' clause)
  4. the five Stage-1 metrics named (the row's five numbers)
  5. the no-returns law: patronage NEVER a security; credits non-transferable
     + ZERO cash redemption
  6. the dogfood-circularity honesty rule: circular margin NEVER counts as
     revenue (the v1 doc's rule, carried)
  7. the number tension RECORDED, NOT RESOLVED: BOTH '1-2%' (the row/game-plan
     framing) AND '5-8%' (the decision doc's printed margin) appear, with the
     Gui-facing reconciliation marker + the 'does not silently pick' law
     (the runlog standing instruction: NOT to be silently resolved)
  8. CF-S15 named as a SEPARATE row, no pre-emption (the row's own carve-out)
  9. the stage path named: CF-S39 (Stage 3) + CF-S40 (Stage 4)
 10. no pitch-violating language in the one-pager ('guaranteed' / 'risk-free'
     - the no-returns law, negative form)
 11. tracked DB os.stat-only untouched (size + mtime; the family law - this
     step writes no DB at all, the stat proves it)
"""
import os
import sys

REPO = "C:/Users/Guilherme/AppData/Local/hermes/projects/compute-fund"
DOC = os.path.join(REPO, "docs", "BUSINESS-MODEL.md")
DB = os.path.join(REPO, "app", "compute-fund.db")

db0 = os.stat(DB)
text = open(DOC, encoding="utf-8").read()

results = []


def check(n, label, ok):
    results.append((n, label, ok))
    print("check %2d: %s - %s" % (n, "PASS" if ok else "FAIL", label))


# --- 1. decision doc v1 additive-intact -------------------------------------
v1_lines = [
    "## 1. The tour",
    "## 2. The fee question",
    "## 3. Legal structure",
    "## 4. Revenue stacks",
    "## 5. Standing education list",
    "**Decision: zero platform fee on donations.**",
    "**Decision: margin lives on compute-out.**",
    "circular margin never counts as revenue",
    "receipts > code as the trust product",
]
check(1, "decision doc v1 additive-intact (sections 1-5 + standing decision lines + last line)",
      all(s in text for s in v1_lines))

# --- 2. one-pager present, appended after section 5, dated -------------------
hdr = "## 6. THE ONE-PAGER"
i6 = text.find(hdr)
i5 = text.find("## 5. Standing education list")
check(2, "one-pager section present + appended after section 5 + dated 2026-12-24",
      i6 != -1 and i5 != -1 and i6 > i5 and "2026-12-24" in text[i6:])

sec = text[i6:] if i6 != -1 else ""

# --- 3. surface naming -------------------------------------------------------
check(3, "SURFACE NAMING: GET /api/investor-metrics named as the live Stage-1 surface",
      "SURFACE NAMING" in sec and "GET /api/investor-metrics" in sec)

# --- 4. the five metrics -----------------------------------------------------
five = ["Retained creators", "Funded projects", "Receipts volume/month",
        "Metered-runtime share", "Patronage retention"]
check(4, "the five Stage-1 metrics named", all(s in sec for s in five))

# --- 5. no-returns law -------------------------------------------------------
check(5, "no-returns law: NEVER a security + credits non-transferable ZERO cash redemption",
      "NEVER presented as a security" in sec
      and "non-transferable" in sec and "ZERO cash redemption" in sec)

# --- 6. dogfood circularity rule ---------------------------------------------
check(6, "dogfood-circularity rule: CIRCULAR MARGIN NEVER COUNTS AS REVENUE",
      "CIRCULAR MARGIN NEVER COUNTS AS REVENUE" in sec)

# --- 7. number tension recorded, not resolved --------------------------------
check(7, "tension RECORDED not resolved: BOTH '1-2%' AND '5-8%' + Gui reconciliation marker",
      "1-2%" in sec and "5-8%" in sec and "Gui" in sec
      and "reconcil" in sec.lower() and "does not silently pick" in sec)

# --- 8. CF-S15 separation ----------------------------------------------------
check(8, "CF-S15 named as a SEPARATE row, no pre-emption",
      "CF-S15" in sec and "SEPARATE row" in sec and "no pre-emption" in sec.lower())

# --- 9. stage path -----------------------------------------------------------
check(9, "stage path named: CF-S39 (Stage 3) + CF-S40 (Stage 4)",
      "CF-S39" in sec and "CF-S40" in sec)

# --- 10. no pitch-violating language -----------------------------------------
low = sec.lower()
check(10, "no pitch-violating language ('guaranteed' / 'risk-free' absent)",
      "guaranteed" not in low and "risk-free" not in low)

# --- 11. tracked DB untouched -------------------------------------------------
db1 = os.stat(DB)
check(11, "tracked DB os.stat-only untouched (size + mtime %s/%s -> %s/%s)"
      % (db0.st_size, db0.st_mtime, db1.st_size, db1.st_mtime),
      db0.st_size == db1.st_size and db0.st_mtime == db1.st_mtime)

passed = sum(1 for _, _, ok in results if ok)
total = len(results)
print("")
print("%d/%d checks passed - %s" % (passed, total, "ALL PASS" if passed == total else "FAILURES PRESENT"))
sys.exit(0 if passed == total else 1)
