#!/usr/bin/env python3
"""CF-S70 INTEGRATION HARDENING - verification harness (wave-3 priority 3).

Ships WITH the work commit. Static/grep-pattern checks (the five findings of
docs/ops/CONSOLIDATION-PASS-2026-12-27.md: B.1 docById, B.2
stationsWithAssignments, B.3 scope mirrors, I-6 engine copy, I-9 proxy
robots). The served-app behavioral proof (robots headers + engine copy on
the wire) rides the sandbox e2e gate, cited in the row.

Exit law: 0 = ALL PASS, 1 = any FAIL.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")

PASS = []
FAIL = []


def check(name, ok, detail=""):
    (PASS if ok else FAIL).append(name)
    print(("PASS  " if ok else "FAIL  ") + name + (("  [" + detail + "]") if detail else ""))


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


# ---------------------------------------------------------------- B.1 docById
view_src = read(os.path.join(APP, "app", "admin", "docs", "view", "[id]", "page.tsx"))
lib_src = read(os.path.join(APP, "lib", "doc-library.ts"))
check("B.1 docById ONE SOURCE: view route imports it, inline re-implementation gone",
      'import { docById, renderMarkdown } from "../../../../../lib/doc-library"' in view_src
      and "const doc = docById(id)" in view_src
      and "/^[0-9a-f]{16}$/" not in view_src
      and "scanDocs()" not in view_src
      and "export function docById" in lib_src
      and "/^[0-9a-f]{16}$/" in lib_src,
      "route delegates; the format law lives in the lib only")

# ------------------------------------------------- B.2 stationsWithAssignments
# RE-VERIFICATION: the pass called it dead; it is CONSUMED (lib/dashboard.ts
# imports + uses it). Deleting it would break the dashboard - the honest
# action is the recorded re-verification, not the removal.
reg_src = read(os.path.join(APP, "lib", "agent-registry.ts"))
dash_src = read(os.path.join(APP, "lib", "dashboard.ts"))
check("B.2 stationsWithAssignments re-verified CONSUMED (dashboard.ts) - NOT dead, NOT removed",
      "export function stationsWithAssignments" in reg_src
      and "stationsWithAssignments," in dash_src
      and "stationsWithAssignments(p.id)" in dash_src,
      "the pass's dead-export claim was stale; removal would break the dashboard")

# ---------------------------------------------------------------- B.3 scope list
scopes_src = read(os.path.join(APP, "lib", "agent-scopes.ts"))
LIST = '["propose", "claim", "close", "note", "ask_decision", "update_page"]'
check("B.3a ONE SOURCE module exists with the full six-scope list",
      "export const AGENT_SCOPES" in scopes_src and LIST in scopes_src,
      "lib/agent-scopes.ts")

sites = {
    "mint route (api/agents)": os.path.join(APP, "app", "api", "agents", "route.ts"),
    "mint sibling (api/account/agents)": os.path.join(APP, "app", "api", "account", "agents", "route.ts"),
    "dashboard mirror": os.path.join(APP, "app", "dashboard", "[slug]", "agents", "page.tsx"),
    "mint-page mirror (the pass's undercounted 4th site)": os.path.join(APP, "app", "account", "agents", "page.tsx"),
}
all_import = True
no_local = True
for label, p in sites.items():
    src = read(p)
    if 'from "../../../lib/agent-scopes"' not in src and 'from "../../../../lib/agent-scopes"' not in src:
        all_import = False
    if LIST in src:
        no_local = False
check("B.3b all FOUR mirror sites import the ONE SOURCE (the pass named 3; the 4th fixed too)",
      all_import and no_local,
      "; ".join(sorted(sites)))

# the list literal exists in exactly ONE file under app/ (the source module)
hits = []
for dirpath, dirnames, filenames in os.walk(APP):
    dirnames[:] = [d for d in dirnames if d not in ("node_modules", ".next", ".git")]
    for fn in filenames:
        if fn.endswith((".ts", ".tsx")):
            fp = os.path.join(dirpath, fn)
            try:
                if LIST in read(fp):
                    hits.append(os.path.relpath(fp, APP))
            except OSError:
                pass
check("B.3c the scope-list literal appears in exactly one file under app/ (zero drift sites left)",
      hits == [os.path.join("lib", "agent-scopes.ts")], f"hits={hits}")

# the mint route still validates against the list (the law is wired, not just named)
mint_src = read(sites["mint route (api/agents)"])
check("B.3d mint route validation still wired to AGENT_SCOPES (re-export keeps the surface)",
      "export { AGENT_SCOPES }" in mint_src
      and "(AGENT_SCOPES as readonly string[]).includes(s)" in mint_src,
      "unknown scopes still refused by name")

# ---------------------------------------------------------------- I-6 engine copy
eng_src = read(os.path.join(APP, "app", "engine", "page.tsx"))
check("I-6 engine page copy states done-truth (stale 'rides CF-S44 (open row)' gone, both sites)",
      "rides CF-S44 (open row)" not in eng_src
      and eng_src.count("also lives in the admin doc library") >= 2
      and "CF-S44, done" in eng_src,
      "head comment + visible copy both updated")

# ---------------------------------------------------------------- I-9 proxy robots
proxy_src = read(os.path.join(APP, "proxy.ts"))
check("I-9 proxy robots matcher covers /admin* AND /api/admin* (the docs-only matcher gone)",
      'pathname.startsWith("/admin")' in proxy_src
      and 'pathname.startsWith("/api/admin")' in proxy_src
      and 'startsWith("/admin/docs")' not in proxy_src
      and 'response.headers.set("X-Robots-Tag", "noindex, nofollow")' in proxy_src,
      "whole admin surface noindexed; the zero-footprint 404-camouflage untouched")

# ---------------------------------------------------------------- verdict
print()
print(f"{len(PASS)} PASS / {len(FAIL)} FAIL")
if FAIL:
    print("FAILED: " + "; ".join(FAIL))
    sys.exit(1)
print("ALL PASS")
sys.exit(0)