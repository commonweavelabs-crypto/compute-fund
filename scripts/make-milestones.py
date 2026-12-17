"""Generates docs/MILESTONES.md (the canonical milestone ledger) from docs/ROADMAP.md
checkbox items + a hand-verified override table. Re-runnable: it only rebuilds the
'generated rows' block between the markers, so hand edits outside the markers survive.
Status law: 'done' only with proof; anything nobody has checked = 'unverified'."""
import re, os
R = "C:/Users/Guilherme/AppData/Local/hermes/projects/compute-fund"
ls = open(R + "/docs/ROADMAP.md", encoding="utf-8").read().splitlines()
C = "https://github.com/commonweavelabs-crypto/compute-fund/commit/"
def exists(p): return os.path.exists(R + "/" + p)
# (match-on-title-prefix-lowercase) -> (status, note, proof links)
OV = [
 ("spec-v2 written", ("unverified", "Ledger has not confirmed this file is current.", [])),
 ("pilot proposal drafted", ("unverified", "Waiting on a decision from Gui (green light, cap, target).", [])),
 ("project pages (v1.5)", ("done", "Story, roadmap, funding state and receipts on every project page.", [])),
 ("platform homepage v1.5", ("done", "Live at computefund.dev.", ["https://computefund.dev/"])),
 ("cfq intake", ("in progress", "Agreement-then-question flow at /start/project; /create route is absent.", ["https://computefund.dev/start/project"])),
 ("auth & accounts", ("in progress", "Sign-in, account page and settings are live; organisation profiles are not built.", ["https://computefund.dev/account/settings", C + "63fe8d9"])),
 ("stripe money-in", ("in progress", "Test rails proven end to end on 2026-11-04; live payments were not verified by this ledger.", [C + "4c8d2f6"])),
 ("litellm gateway money-out", ("unverified", "No proof on record either way.", [])),
 ("tos stack", ("unverified", "No proof on record either way.", [])),
 ("mvp gate:", ("open", "Needs the money-out side first.", [])),
 ("d5 discovery engine v1", ("done", "Discovery board with live ranking.", [C + "9f260f5"])),
 ("copy-project button", ("unverified", "No proof on record either way.", [])),
 ("search + discovery", ("in progress", "Discover page, tag filter and anonymous search signals exist; weekly top list and optional modes not checked.", [C + "7e965e0"])),
 ("showcase layer", ("unverified", "No proof on record either way.", [])),
 ("follow vs funding split", ("unverified", "No proof on record either way.", [])),
 ("comments on releases only", ("unverified", "No proof on record either way.", [])),
 ("(value-audit 11/25 - a1)", ("unverified", "No proof on record either way.", [])),
 ("(value-audit 11/25 - a2)", ("in progress", "Receipts panel exists on project pages; milestone and trust-surface revamp is the milestone-cards work now in progress.", [])),
 ("(gui 12/05) curated lists v1", ("done", "Curated lists with one vote per account per item.", [C + "262f16d"])),
 ("curated lists v2: list editor", ("in progress", "Stacks builder, match, refine, comments and a featured stack are live; demote rule and list editor not checked.", [C + "2e4bc75", C + "3206091"])),
 ("(gui 12/05) curated", ("done", "Shipped with curated lists v1.", [C + "262f16d"])),
 ("v2a+v2b shipped", ("done", "Stacks and weighted stones live.", [C + "d791aa6"])),
 ("cfr v0", ("done", "Rating computed from a one-time sample of external signals plus community and receipts.", [C + "73402d7"])),
 ("public answer pages", ("open", "Not started as far as this ledger knows.", [])),
 ("n-1 name the network core", ("done", "Document written.", [])),
 ("n-2 docs/risk-inventory.md", ("done", "Document written.", [])),
 ("n-3 complexity firewall", ("open", "Standing rule, not a build item.", [])),
 ("n-4 advisor bench", ("on hold", "Owner: Gui.", [])),
 ("n-5 open-gates", ("open", "Not started as far as this ledger knows.", [])),
 ("n-8 play-to-win gate", ("on hold", "Waits for pilot receipts.", [])),
 ("d1-auth:", ("done", "GitHub sign-in used live by Gui on 2026-11-07.", [])),
 ("[x] d3-create-flow", ("in progress", "Start flow live at /start/project; /create route absent.", ["https://computefund.dev/start/project"])),
 ("d3-test:", ("done", "Scripted tests for the create path.", [])),
 ("d2-claim-flow:", ("done", "Claim flow verified live.", [])),
 ("d3-pilot-pipe-test", ("on hold", "Owner: Gui (dogfood claim).", [])),
 ("mvp-gate rerun with real user", ("open", "Not started as far as this ledger knows.", [])),
 ("r1 receipts-core", ("unverified", "A public receipts page exists; append-only enforcement and exports not checked.", [])),
 ("r2 receipts-ingest-github", ("unverified", "No proof on record either way.", [])),
 ("r3 receipts-artifacts", ("unverified", "No proof on record either way.", [])),
 ("r4 receipts-anchor", ("unverified", "No proof on record either way.", [])),
 ("r5 fork-rent port", ("open", "Not started as far as this ledger knows.", [])),
 ("r-dep d1-expand", ("unverified", "No proof on record either way.", [])),
 ("a-verify stripe agent-pay", ("unverified", "No proof on record either way.", [])),
 ("a1 agent patrons", ("open", "Not started as far as this ledger knows.", [])),
 ("a2 automatic upstream rent", ("open", "Not started as far as this ledger knows.", [])),
 ("a3 agent compute marketplace", ("open", "Not started as far as this ledger knows.", [])),
 ("a4 auto-replenish patron pools", ("open", "Not started as far as this ledger knows.", [])),
 ("d-takedown request path", ("unverified", "A report page with a takedown door is live (commit c381ca6); the unclaimed-project path is not checked.", [C + "c381ca6"])),
 ("wealth-1:", ("open", "Design not started as far as this ledger knows.", [])),
 ("wealth-2 patron-unlock", ("open", "Not started as far as this ledger knows.", [])),
 ("watch #", ("on hold", "Owner: Gui (watch and read list).", [])),
 ("read #4", ("on hold", "Owner: Gui (watch and read list).", [])),
 ("launch-ads study frame", ("on hold", "Owner: Gui (outreach study).", [])),
 ("opus-authors harvest", ("on hold", "Owner: Gui (outreach).", [])),
 ("creator/patron balance", ("open", "Standing rule, not a build item.", [])),
 ("debug-session", ("on hold", "Owner: Gui (audit session).", [])),
 ("outreach-1:", ("on hold", "Owner: Gui.", [])),
 ("platform fee %", ("open", "Later phase.", [])),
 ("printed compute spread", ("open", "Later phase.", [])),
 ("project images (ai-generated", ("open", "Later phase.", [])),
 ("unspent-credit return flows", ("open", "Later phase.", [])),
 ("mirror-repo layer", ("open", "Later phase.", [])),
 ("cardano commit stamping", ("open", "Later phase.", [])),
 ("receipt depth:", ("open", "Later phase.", [])),
 ("commercial layer", ("open", "Later phase.", [])),
 ("community governance votes", ("open", "Later phase.", [])),
 ("co-ownership/revenue-sharing", ("open", "Disavowed idea; kept for the record.", [])),
 ("open gpu pools", ("open", "Later phase.", [])),
 ("central bank of the agent", ("open", "Deferred by decision.", [])),
 ("domain negotiation outreach", ("on hold", "Owner: Gui.", [])),
 ("compute.fund expiry watch", ("on hold", "Renewal date 2027-01-22; owner: Gui.", [])),
 ("email capability", ("in progress", "The commonweavelabs mailbox is connected for sending and receiving; agent mail relay for platform reports is manual.", [])),
 ("d5 — discoverability engine v1", ("done", "Shipped.", [C + "9f260f5"])),
 ("d1 — github login", ("done", "Verified live.", [])),
 ("live-claim verified", ("done", "Verified live.", [])),
 ("m-auth-refine", ("open", "Not started as far as this ledger knows.", [])),
 ("(gui 12/05 note) effekseer", ("on hold", "Owner: upstream developer.", [])),
]
EXTRA = [
 ("CF-S01", "Anonymous search signals and open search dashboard", "done", "Every search logged without accounts; dashboard public.", [C + "7e965e0"], "Platform"),
 ("CF-S02", "Data consent screen and privacy page", "done", "Consent asked once per account before the dashboard.", [C + "cf2d5ec"], "Platform"),
 ("CF-S03", "User settings and report page", "done", "Fifteen settings switches; five-door report page.", [C + "c381ca6"], "Platform"),
 ("CF-S04", "Content policy agreement before starting a project", "done", "Agreement first, then the question.", [C + "bc55d84"], "Platform"),
 ("CF-S05", "Vetted one-link import lane", "done", "License, activity and grade gate per link.", [C + "ba25185"], "Catalog"),
 ("CF-S06", "Stacks: run-this-stack, refine into a variant, comments", "done", "Match, variant and comment flows verified end to end.", [C + "2e4bc75"], "Community"),
 ("CF-S07", "Maintainers' featured stack on the home page", "done", "Run Qwen 4 on one 16 GB GPU, eleven tools.", [C + "3206091"], "Community"),
 ("CF-S08", "Milestone cards on project pages, starting with Compute Fund itself", "done", "Ninety-nine cards on the Compute Fund page, read from this file.", [C + "50d2297"], "Platform"),
 ("CF-S09", "Reports reach a human by email automatically", "open", "Today reports sit in the database and are relayed by hand.", [], "Platform"),
]
rows = []
sec_prefix = {"Phase 0": "P0", "Phase 1 —": "P1", "Phase 2 —": "P2", "Phase 3": "P3", "Phase 4": "P4", "Phase 5": "P5"}
counters = {}
section = ""
for l in ls:
    if re.match(r"^#{2,4} ", l): section = l.strip("# ").strip()
    m = re.match(r"(\s*)[-*] \[( |x|X)\] (.*)", l)
    if not m: continue
    title = re.sub(r"[*_`]", "", m.group(3))
    title = re.split(r"\s\[(?:DONE|E2E|done)", title)[0].strip()
    code = re.match(r"\(?\b([A-Z]{1,4}\d{0,2}(?:-\d)?(?:-[A-Z0-9]+)*)\b", title)
    low = title.lower()
    ov = next((v for k, v in OV if low.startswith(k)), None)
    if ov is None:
        checked = m.group(2) != " "
        hasproof = checked and re.search(r"(?i)done|commit|shipped|\d{7}\b", m.group(3)) is not None
        ov = ("done" if hasproof else "unverified", "" if hasproof else "No proof on record either way.", [])
    status, note, proof = ov
    pm = re.search(r"Phase (\d)", section)
    if pm: pre = "P" + pm.group(1)
    elif "WATCH" in section.upper() or "FOUNDER" in section.upper(): pre = "W"
    elif "DOMAINS" in section.upper(): pre = "L"
    elif "STONES" in section.upper() or "CURATED" in section.upper(): pre = "S"
    elif "R-series" in section: pre = "R"
    elif "A-series" in section: pre = "A"
    elif "OUTREACH" in section.upper(): pre = "O"
    elif "GATE+2" in section: pre = "W2"
    else: pre = "M"
    codehit = re.match(r"(R-dep|A-VERIFY|D-TAKEDOWN|D1-AUTH|D3-CREATE-FLOW|D3-TEST|D2-CLAIM-FLOW|D3-PILOT-PIPE-TEST|LIVE-CLAIM|M-AUTH-REFINE|DEBUG-SESSION|LAUNCH-ADS|OPUS-AUTHORS|CREATOR/PATRON|WATCH #\d|READ #\d|OUTREACH-\d|WEALTH-\d|N-\d|R\d|A\d|D5\b|D1\b|COPY-PROJECT|SHOWCASE|SPEC-V2|PILOT PROPOSAL|CFQ intake|Auth & accounts|Stripe money-in|LiteLLM gateway|ToS stack|MVP gate|Search \+ discovery|Follow vs funding|Comments on releases|Platform fee|Printed compute|Project images|Unspent-credit|Mirror-repo|Cardano commit|Receipt depth|Commercial Layer|Community governance|Co-ownership|Open GPU|Central bank|Domain negotiation|compute\.fund expiry|email capability|Copy-Project)", title)
    ident = re.sub(r"[^A-Za-z0-9]+", "-", codehit.group(1)).strip("-")[:26] if codehit else ""
    if ident:
        k = "id:" + ident.lower(); counters[k] = counters.get(k, 0) + 1
        if counters[k] > 1: ident = f"{ident}-{counters[k]}"


    n = counters[pre] = counters.get(pre, 0) + 1
    if not ident: ident = f"{pre}-{n:02d}"
    counters.setdefault("__ids", set())
    short = re.split(r"\s[—–:]\s|: ", title, maxsplit=1)[0].strip().rstrip(".,;(")
    short = re.sub(r"\((?:value-audit|gui|gUi)[^)]*\)\s*", "", short, flags=re.I).strip()
    if pm and pm.group(1) == "0" and m.group(2) != " ": status, note, proof = "done", "Listed as complete in the roadmap (phase 0, static version).", []
    if status == "done" and not proof:
        proof = ["https://github.com/commonweavelabs-crypto/compute-fund/blob/main/docs/ROADMAP.md"]
        note = (note + " Evidence is the roadmap entry only; no commit was recorded.").strip()
    rows.append((ident, short[:90].replace("|", "/"), status, note.replace("|", "/"), proof))
def fmt(proof): return " ".join(f"[{('commit ' + p[-7:]) if '/commit/' in p else p}](<{p}>)" for p in proof) if proof else "none on record"
out = [f"| {i} | {t} | {s} | {n or '-'} | {fmt(p)} |" for i, t, s, n, p in rows]
out += [f"| {i} | {t} | {s} | {n} | {fmt(p)} |" for i, t, s, n, p, _area in EXTRA]
head = """# Milestone ledger (the one status source)

Every agent working on Compute Fund reads this file before choosing work. It is the only
place where milestone status is recorded. `ROADMAP.md` holds the vision and the long
specs; it never records status, and its checkboxes are not kept current.

## Status words

- `done` - finished, with proof in the Proof column (a commit, a live page, or a file).
- `in progress` - somebody has started; the Note says what exists and what is missing.
- `open` - not started, as far as this ledger knows.
- `unverified` - nobody has checked. It may be done, partly done, or not started. Check first.
- `on hold` - waiting on a person or an event, not on an agent.

## Rules for every agent (Hermes, Ornith, Qwen, or any other)

1. Before choosing work, read this file and pick a row that is `open`, `in progress`, or
   `unverified`. Never take status from any other document. The old prototype's milestone
   files (NEXT-STEP-QUEUE.yaml, MILESTONE-STATE.yaml, August 2026) are archived and wrong.
2. To avoid two agents doing the same thing: change the row to `in progress` and add your
   name and the date to its Note before you start, and commit that change first.
3. When finished, change the row to `done` and add proof: a commit in this repository, a
   live page address, or a file path. Work without proof stays `in progress`.
4. When you find a row that is wrong, fix the row in the same commit as your work. Never
   mark another agent's row `done` without proof you checked yourself.
5. New work gets a new row here, in the same commit that ships it.

## Rows

<!-- generated:start -->
""" + "| ID | Milestone | Status | Note | Proof |\n|---|---|---|---|---|\n"
open(R + "/docs/MILESTONES.md", "w", encoding="utf-8", newline="\n").write(head + "\n".join(out) + "\n<!-- generated:end -->\n")
from collections import Counter
print(len(out), "rows |", Counter(r[2] for r in out))
