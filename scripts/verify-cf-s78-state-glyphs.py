#!/usr/bin/env python3
"""CF-S78 harness - state glyphs on the platform lane cards.
The glyph derivation is SERVER-SIDE (app/app/api/milestones/[slug]/route.ts,
the transit module's data source). This harness:
  1. statically verifies the law at each committed surface:
     route STATUS_GLYPH (done ✓ green / claimed ⟳ amber / planned ○ / parked ×),
     the Station payload carries status_glyph, the client prefers the server
     glyph with a fallback, the retired lock glyph is gone, and the CSS spins
     ⟳ only under (prefers-reduced-motion: no-preference);
  2. EXERCISES the real derivation: with CF_VERIFY_URL set (a running server,
     e.g. a sandbox build), GET /api/milestones/compute-fund and assert every
     station carries a status_glyph consistent with its ledger status - and
     that the platform lane's real statuses (done / in progress / open) map to
     exactly the ordered glyphs. Without a URL the mode degrades honestly to
     the static checks (the prod serve lane is the coordinator's deploy).
Exit 0 only if all checks pass.
"""
import json, os, subprocess, sys, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROUTE = ROOT / "app" / "app" / "api" / "milestones" / "[slug]" / "route.ts"
MAPC = ROOT / "app" / "app" / "components" / "transit-map.tsx"
CSS = ROOT / "app" / "app" / "globals.css"

fails = []
def chk(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

rt = ROUTE.read_text(encoding="utf-8") if ROUTE.exists() else ""
mp = MAPC.read_text(encoding="utf-8") if MAPC.exists() else ""
cs = CSS.read_text(encoding="utf-8") if CSS.exists() else ""

chk("route payload carries status_glyph", "status_glyph?: { glyph: string; color:" in rt)
chk("server table: done = green check",
    'delivered: { glyph: "\\u2713", color: "green" }' in rt)
chk("server table: in progress = amber spinner (\\u27F3)",
    'claimed: { glyph: "\\u27F3", color: "amber" }' in rt)
chk("server table: open = planned marker",
    'planned: { glyph: "\\u25CB", color: "planned" }' in rt)
chk("server table: parked = \\u00D7", 'abandoned: { glyph: "\\u00D7", color: "red" }' in rt)
chk("rowToStation attaches the server glyph", "status_glyph: STATUS_GLYPH[map.state]" in rt)

chk("client prefers the SERVER glyph (card)", "s.status_glyph?.glyph ?? GLYPH[s.state]" in mp)
chk("client prefers the SERVER glyph (panel)", "selected.status_glyph?.glyph ?? GLYPH[selected.state]" in mp)
chk("client fallback: claimed is the spinner char", 'claimed: "\\u27F3"' in mp)
chk("retired lock glyph is GONE", '"\\u{1F512}' not in mp)
chk("fallback table: done stays the green-check class law", "delivered: \"\\u2713\"" in mp)

chk("CSS: spinner animation bound to the claimed class",
    ".cft-claimed .cft-glyph { animation: cft-spin-agent" in cs)
chk("CSS: spinner only for motion-tolerant browsers",
    "@media (prefers-reduced-motion: no-preference) {\n  .cft-claimed .cft-glyph { animation: cft-spin-agent" in cs)
chk("CSS: reduced-motion kill-switch still guards cft",
    ".cft *, .cft-module-card *, .cf-beta-banner { transition: none !important; animation: none !important" in cs)

# 2) REAL e2e mode (optional, explicit): the served payload must carry glyphs
url = os.environ.get("CF_VERIFY_URL")
if url:
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/milestones/compute-fund", timeout=30) as res:
            data = json.loads(res.read().decode("utf-8"))
        stations = data.get("stations") or []
        chk("live: payload carries stations", len(stations) > 0, f"n={len(stations)}")
        for s in stations:
            st = str(s.get("record", {}).get("ledger_status", "")).lower()
            g = (s.get("status_glyph") or {})
            want = {"done": "\u2713", "in progress": "\u27F3", "open": "\u25CB"}.get(st)
            got = g.get("glyph")
            chk(f"live: {s.get('id')} glyph matches '{st}'",
                (got == want) if want else bool(got), f"got={got!r}")
    except Exception as e:
        chk("live: fetch failed is a FAIL (URL was set)", False, str(e))
else:
    print("live mode not requested (set CF_VERIFY_URL to assert the served payload) - static checks only")

print(f"CF-S78 verify: {len(fails)} failures")
for x in fails: print("  FAIL:", x)
sys.exit(1 if fails else 0)
