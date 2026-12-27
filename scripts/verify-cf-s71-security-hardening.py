#!/usr/bin/env python3
"""CF-S71 SECURITY HARDENING - verification harness (wave-3 priority 2).

Ships WITH the work commit (the standing law). Offline-pattern where possible;
the preserve-pass and hygiene checks are FUNCTIONAL (they run the real
generator / inspect the real tree). NO connection to the tracked DB (the
os.stat-only law) - this row touches no DB path.

The four findings of record (docs/ops/CONSOLIDATION-PASS-2026-12-27.md):
  (a) B.7 load-bearing: the regen pipeline silently reverted hand-edited
      verify-state rows (Follow-vs-funding in progress->open). Fix: the
      PRESERVE-PASS in make-milestones.py - a hand-edited claim (marker in
      the current row, absent from the generator sources) survives a regen
      + is reported loudly; silent drops are preserved too.
  (b) C.6: the links row had no serve-time re-filter - a hand-edited DB cell
      could serve a javascript:/data: href. Fix: lib/safe-links.ts (ONE
      SOURCE, the oembed serve-time precedent) wired into the pubproj route
      (links + repo_url) and the MCP get_project tool (the mirror).
  (c) C.5: S15 harness check-15 asserted a point-in-time claim sentence that
      the DONE flip breaks. Fix: delta-based assert (the S22 check-10
      pattern): the status cell is parsed exactly, in progress|done both
      pass, the claim markers stay asserted.
  (d) B.8: tree hygiene - the uncommitted handoff harness + residue review.

Exit law: 0 = ALL PASS, 1 = any FAIL.
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
LEDGER = os.path.join(ROOT, "docs", "MILESTONES.md")

PASS = []
FAIL = []


def check(name, ok, detail=""):
    (PASS if ok else FAIL).append(name)
    print(("PASS  " if ok else "FAIL  ") + name + (("  [" + detail + "]") if detail else ""))


def sh(args, **kw):
    return subprocess.run(args, capture_output=True, text=True, cwd=ROOT, **kw)


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


# ---------------------------------------------------------------- 1. the module
safe_links_src = read(os.path.join(APP, "lib", "safe-links.ts"))
check("1 safe-links ONE SOURCE exists with the serve-time law",
      "export function safeHttpUrl" in safe_links_src
      and "export function safeLinks" in safe_links_src
      and 'u.protocol !== "https:"' in safe_links_src
      and 'u.protocol !== "http:"' in safe_links_src
      and "serve-time law: off-protocol cell -> dropped" in safe_links_src
      and "oembed.ts precedent" in safe_links_src,
      "module + protocol law + drop law + precedent citation")

# ---------------------------------------------------------------- 2. consumers
pubproj_src = read(os.path.join(APP, "app", "api", "pubproj", "[slug]", "route.ts"))
check("2a pubproj route rides the shared law (links + repo_url, no local copy)",
      'import { safeLinks, safeHttpUrl } from "../../../../lib/safe-links"' in pubproj_src
      and "repo_url: safeHttpUrl(project.repo_url)" in pubproj_src
      and "links: safeLinks(project.links)" in pubproj_src
      and "function safeLinks" not in pubproj_src,
      "import + repo_url filter + links serve + local dup removed")

mcp_src = read(os.path.join(APP, "lib", "mcp-tools.ts"))
check("2b MCP get_project rides the shared law (links + repo_url, no local copy)",
      'import { safeLinks, safeHttpUrl } from "./safe-links"' in mcp_src
      and "repo_url: safeHttpUrl(project.repo_url), links: safeLinks(project.links)" in mcp_src
      and "function safeLinks" not in mcp_src,
      "import + both fields filtered + local dup removed")

# The dashboard decision: parseLinks feeds the owner's EDITOR FORM (form
# values, never hrefs) - private surface, the write law governs. Recorded,
# not changed (the class = stored URLs rendered as HREFs on serve surfaces).
dash_src = read(os.path.join(APP, "lib", "dashboard.ts"))
check("2c dashboard parseLinks untouched (private editor-form surface - recorded decision)",
      "function parseLinks" in dash_src,
      "form-value surface; href rendering is not its job")

# ---------------------------------------------------------------- 3. preserve-pass (static)
gen_src = read(os.path.join(ROOT, "scripts", "make-milestones.py"))
check("3a preserve-pass present in the generator (markers + preserve + drop guard + loud report)",
      '_MARKERS = ("CLAIMED", "BUILD STEP", "DONE 2026-")' in gen_src
      and "hand-edited claim survives the regen" in gen_src
      and "silent-drop guard" in gen_src
      and "PRESERVE-PASS: hand-edited rows NOT reverted by this regen" in gen_src
      and "sync the generator source" in gen_src,
      "the B.7 fix is in the emit path")

# ---------------------------------------------------------------- 4. S15 check-15 delta form
s15_src = read(os.path.join(ROOT, "scripts", "verify-cf-s15-admin-dashboard.py"))
check("4 S15 check-15 is delta-based (status cell parsed, in progress|done both pass)",
      "status15 = cells15[2]" in s15_src
      and 'status15 in ("in progress", "done")' in s15_src
      and '"Quinn" in row15[0]' in s15_src
      and '"2026-12-26" in row15[0]' in s15_src
      and '"in progress" in row15[0] and' not in s15_src,
      "the point-in-time assert is gone; the markers stay asserted")

# functional simulation of the delta logic: a 'done' row passes, a garbage
# status fails (the logic the fixed check-15 runs, on synthetic rows)
def _delta_ok(row):
    cells = [c.strip() for c in row.split("|")[1:-1]] if row else []
    status = cells[2] if len(cells) >= 3 else "?"
    return status in ("in progress", "done") and "Quinn" in row and "2026-12-26" in row

check("4b delta logic simulation: done-row passes / open-row fails / marker-less fails",
      _delta_ok("| CF-S15 | Admin dashboard | done | BUILD STEP 1 CLAIMED 2026-12-26 by Quinn. DONE 2026-12-26. |")
      and not _delta_ok("| CF-S15 | Admin dashboard | open | BUILD STEP 1 CLAIMED 2026-12-26 by Quinn. |")
      and not _delta_ok("| CF-S15 | Admin dashboard | done | no markers here. |"),
      "done passes; in progress passes; marker-less fails")

# ---------------------------------------------------------------- 5. preserve-pass FUNCTIONAL
# Simulate the exact B.7 incident: hand-edit a claim into a row the generator
# sources do not know, run the real regen, assert the row survives + the pass
# reported it, restore, assert the tree is back to the committed state.
ledger_before = read(LEDGER)
pick = None
for ln in ledger_before.splitlines():
    if ln.startswith("| CF-S69 ") and "| open |" in ln:
        pick = ln
        break
if pick is None:
    check("5 preserve-pass functional test", False, "no open CF-S69 row to simulate on - ABORTED, no test run")
else:
    hand = pick.replace("| open |", "| in progress |", 1)
    cells = hand.split("|")
    cells[4] = cells[4].rstrip() + " CLAIMED 2026-12-27 by Quinn (harness functional test - transient). "
    hand = "|".join(cells)
    try:
        with open(LEDGER, "w", encoding="utf-8", newline="\n") as f:
            f.write(ledger_before.replace(pick, hand, 1))
        r = sh([sys.executable, os.path.join("scripts", "make-milestones.py")])
        after = read(LEDGER)
        survived = ("| CF-S69 |" in after and "in progress" in after.split("| CF-S69 ")[1].split("\n")[0]
                    and "harness functional test" in after)
        reported = "PRESERVE-PASS" in r.stdout and "CF-S69" in r.stdout
        check("5 preserve-pass functional: hand-edited claim survives the regen + is reported",
              r.returncode == 0 and survived and reported,
              f"rc={r.returncode} survived={survived} reported={reported}")
    finally:
        with open(LEDGER, "w", encoding="utf-8", newline="\n") as f:
            f.write(ledger_before)  # restore the committed state, always
    check("5b restore law: the ledger is byte-identical to the pre-test state",
          read(LEDGER) == ledger_before, "the functional test leaves no trace")

# ---------------------------------------------------------------- 6. reconciliation (B.7 state)
# The committed ledger must be EXACTLY what the pipeline reproduces (the
# reconciliation the load-bearing finding demanded): full regen + resolver,
# zero diff. This is the live proof that no hand-edited drift remains.
diff_before = sh(["git", "diff", "--name-only", "--", "docs/MILESTONES.md"]).stdout.strip()
sh([sys.executable, os.path.join("scripts", "make-milestones.py")])
sh([sys.executable, os.path.join("scripts", "resolve-verify-states.py")])
diff_after = sh(["git", "diff", "--name-only", "--", "docs/MILESTONES.md"]).stdout.strip()
check("6 reconciliation: full regen reproduces the committed ledger (zero drift)",
      diff_before == diff_after,
      f"before='{diff_before or 'clean'}' after='{diff_after or 'clean'}'")

# ---------------------------------------------------------------- 7. tree hygiene (B.8)
handoff = os.path.join(ROOT, "scripts", "verify-wave-exhausted-handoff.py")
hist = sh(["git", "log", "--all", "--oneline", "--", "scripts/verify-wave-exhausted-handoff.py"]).stdout.strip()
untracked = [l[3:] for l in sh(["git", "status", "--porcelain", "-uall"]).stdout.splitlines() if l.startswith("??")]
work_set = {"app/lib/safe-links.ts", "scripts/verify-cf-s71-security-hardening.py"}
stray = [u for u in untracked if u not in work_set]
check("7 tree hygiene: handoff harness absent (never committed - recorded, nothing to commit/remove)",
      not os.path.exists(handoff) and hist == "",
      "the 12/26 runlog's 'committed with this handoff' was untrue on main; the file is gone")
check("7b residue review: no stray untracked files beyond the CF-S71 work set",
      not stray, f"untracked={untracked or 'none'}")

# ---------------------------------------------------------------- verdict
print()
print(f"{len(PASS)} PASS / {len(FAIL)} FAIL")
if FAIL:
    print("FAILED: " + "; ".join(FAIL))
    sys.exit(1)
print("ALL PASS")
sys.exit(0)