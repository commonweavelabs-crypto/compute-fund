#!/usr/bin/env python3
"""CF-S75 harness - receipt-share artifacts (og/title/description + canonical
on the done-milestone route /p/<slug>/<mid>).
  1. static law at the committed page: generateMetadata exists, press-release
     framing labels (What shipped / Proof / Falsifier verdict), "Shipped:"
     og:title framing, canonical alternates, done-gating (press release only
     for delivered/done), privacy law (hidden/draft-to-strangers -> no tags),
     never-invented proof (proof only from station/ledger/history), and no
     robots override (noindex law untouched);
  2. optional live mode (CF_VERIFY_URL set to a running server - e.g. a
     sandbox build): fetch the milestone-cards payload, pick a DONE row of
     the project, open its /p/<slug>/<id> page and assert the og:title /
     og:description / canonical TAGS RENDER in the served HTML.
Exit 0 only if all checks pass.
"""
import json, os, sys, urllib.request, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "app" / "app" / "p" / "[slug]" / "[mid]" / "page.tsx"

fails = []
def chk(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

src = PAGE.read_text(encoding="utf-8") if PAGE.exists() else ""
chk("page file exists", bool(src))
chk("generateMetadata exported", "export async function generateMetadata" in src)
chk("og:title press-release framing (\"Shipped:\")", '"Shipped:" in ogTitle' not in src and
    "ogTitle = `Shipped:" in src)
for label in ["What shipped:", "Proof:", "Falsifier verdict:"]:
    chk(f"press-release label: {label}", label in src)
chk("canonical alternates present", "alternates: { canonical: url }" in src)
chk("canonical base is the canonical domain", "https://computefund.dev" in src)
chk("done-gating: delivered state checked", '=== "delivered"' in src)
chk("done-gating: ledger status done checked", 'ledgerRow?.status === "done"' in src)
chk("non-done rows get a plain card (no press release)", "if (!isDone)" in src)
chk("privacy law: hidden projects get NO metadata",
    "if (!project || project.hidden_at) return {};" in src)
chk("privacy law: drafts stay owner-private",
    "(user as { id: string }).id !== project.owner_id) return {};" in src)
chk("unknown milestone id -> no metadata", "if (!station && !ledgerRow) return {};" in src)
chk("no invented proof (proof from recorded refs only)",
    'station?.proof_url' in src and 'ledgerRow.proof[0].url' in src and
    'proofLabel = String(closed.proof_url)' in src)
chk("noindex law untouched (no robots index override added)", "robots:" not in src)
chk("metadata failure degrades, page never breaks", "return {};" in src and "catch" in src)

# optional live mode
url = os.environ.get("CF_VERIFY_URL")
if url:
    base = url.rstrip("/")
    slug = os.environ.get("CF_VERIFY_SLUG", "compute-fund")
    data = json.loads(urllib.request.urlopen(
        base + f"/api/milestones/{slug}", timeout=30).read().decode("utf-8"))
    done = [r for r in data.get("rows", []) if str(r.get("status", "")).lower() == "done"]
    chk("live: a done milestone exists to verify", len(done) > 0)
    mid = done[0]["id"]
    html = urllib.request.urlopen(
        base + f"/p/{urllib.parse.quote(slug)}/{urllib.parse.quote(mid)}",
        timeout=60).read().decode("utf-8", "replace")
    og_title = re.search(r'<meta property="og:title" content="([^"]+)"', html)
    og_desc = re.search(r'<meta property="og:description" content="([^"]+)"', html)
    canon = re.search(r'<link rel="canonical" href="([^"]+)"', html)
    chk("live: og:title TAG RENDERS with the press-release framing",
        bool(og_title) and og_title.group(1).startswith("Shipped:"),
        og_title.group(1) if og_title else "absent")
    chk("live: og:description TAG RENDERS (press release body)",
        bool(og_desc) and "Falsifier verdict:" in og_desc.group(1),
        og_desc.group(1) if og_desc else "absent")
    chk("live: canonical TAG RENDERS", bool(canon) and f"/p/{slug}/{mid}" in canon.group(1),
        canon.group(1) if canon else "absent")
else:
    print("live mode not requested (set CF_VERIFY_URL) - static checks only")

print(f"CF-S75 verify: {len(fails)} failures")
for x in fails: print("  FAIL:", x)
sys.exit(1 if fails else 0)
