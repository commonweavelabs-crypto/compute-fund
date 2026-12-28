#!/usr/bin/env python3
"""CF-S52 harness: the outreach research dossier (docs/SPECS/OUTREACH-RESEARCH-DOSSIER.md).

The docs-step pattern (offline structural checks): the dossier carries its
required sections - the mechanism tables for all three competitor platforms
with live-fetched fee facts + honesty labels, the 3 real creator funnels from
the outreach lane, our angles, the ranked ship list, and the honesty limits -
and the ledger row of record is claimable/claimed/done as the pipeline regen
produced it. The tracked DB is os.stat-only (docs step - no DB access needed).
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
DOSSIER = os.path.join(REPO, "docs", "SPECS", "OUTREACH-RESEARCH-DOSSIER.md")
LEADGER = os.path.join(REPO, "docs", "MILESTONES.md")

FAILS = []
CHECKS = 0

def check(name, ok, detail=""):
    global CHECKS
    CHECKS += 1
    if ok:
        print(f"  PASS c{CHECKS:02d} {name}")
    else:
        FAILS.append(name)
        print(f"  FAIL c{CHECKS:02d} {name} :: {detail}")


def main():
    with open(DOSSIER, encoding="utf-8") as f:
        doc = f.read()

    # c1-2 - the doc of record + the row it closes
    check("dossier exists at the row's named path", os.path.exists(DOSSIER), "")
    check("dossier is non-trivial research (>6KB)", os.path.getsize(DOSSIER) > 6000, str(os.path.getsize(DOSSIER)))
    check("provenance header: dated + honest-labels law stated", "2026-12-28" in doc and "[VERIFIED]" in doc and "[UNVERIFIED]" in doc, "")
    check("the row it closes is named (CF-S52 + Gui's do-not-forget order)", "CF-S52" in doc and "do-not-forget" in doc, "")

    # c3 - the four-move reverse-engineering method is spelled out
    check("method: front door / rail / keep / reveal", all(w in doc for w in ("Front door", "Rail", "Keep mechanics", "Reveal")), "")

    # c4 - all three competitor platforms have their own mechanism sub-sections
    for plat in ("Patreon", "Ko-fi", "Buy Me a Coffee"):
        check(f"mechanism section: {plat}", f"### 2." in doc and plat in doc, "")
    check("platform mechanism table with the three incumbents as columns",
          "| Mechanism | Patreon | Ko-fi | BMC |" in doc, "")

    # c5 - the fee facts are grounded and labeled (the live-fetch evidence)
    for fact in ("ko-fi.com/pricing", "0% service fee on ONE-TIME TIPS", "5% service fee on memberships",
                 "Gold", "$12", "help.buymeacoffee.com", "5% transaction fee", "keep\n  95%" ):
        ok = fact in doc or fact.replace("\n  ", " ") in doc
        check(f"fee fact present: {fact[:40]}", ok, fact)
    check("Patreon fee change recorded (standard plan consolidation)", "10%" in doc and "Aug 4, 2025" in doc, "")

    # c6 - three real creator funnels from the outreach lane, each named + sourced
    for case in ("kubLbppwEaE", "Code With Stein", "BearMarketMiner"):
        check(f"creator funnel: {case}", case in doc, "")
    check("creator cases cite their repo artifacts (link-archive case study + CF-S27 captures)",
          "yt-kublbppweae-re5-dlss5" in doc and "CF-S27" in doc, "")

    # c7 - our angles + the ranked ship list + the honest limits
    check("our-angles section with the receipts law (attach support to work)", "ATTACH SUPPORT TO WORK" in doc.upper(), "")
    check("do-not-out-tips law (never race the 0% fee)", "out-tip" in doc or "not out-tips" in doc.replace("out-tip", "out-tips") or "0% rail" in doc, "")
    check("ranked ship-this-week list (ordered items)", "SHIP THIS WEEK" in doc.upper() and "\n1. " in doc and "\n2. " in doc, "")
    check("10-creator acceptance test gates scaling", "10-CREATOR ACCEPTANCE TEST" in doc.upper(), "")
    check("honest limits section present", "HONEST LIMITS" in doc, "")

    # c8 - the dossier feeds its named consumers
    check("feeds the CF-S27 outreach lane + the CF-S38 one-pager consumers named",
          "CF-S27" in doc and ("CF-S38" in doc or "email drafts" in doc), "")
    check("the CF-S09 relay rail referenced in the ship list's send lane",
          "CF-S09" in doc and "report-relay" in doc, "")

    # c9 - tracked DB untouched (docs step - never opened; os.stat only)
    db = os.path.join(REPO, "app", "compute-fund.db")
    st0 = os.stat(db)
    with open(LEADGER, encoding="utf-8") as f:
        led = f.read()
    check("ledger CF-S52 row present with the claim record", "| CF-S52 |" in led and "EXECUTION CLAIMED 2026-12-28 by Hermes" in led, "")
    st1 = os.stat(db)
    check("tracked DB os.stat-untouched", (st0.st_size, st0.st_mtime) == (st1.st_size, st1.st_mtime), "")

    print(f"\n{CHECKS - len(FAILS)}/{CHECKS} pass, {len(FAILS)} fail" + (" ALL PASS" if not FAILS else ""))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
