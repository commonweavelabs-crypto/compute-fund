"""CF-S27 step 2 harness - the wiring design + the timestamped sample capture.
Offline structural checks (docs-step pattern - the step-1 family): NO server, NO DB
open (the tracked DB is os.stat-only), the git checks prove the generator-untouched
law and the collision law. Run from the repo root: python scripts/verify-cf-s27-step2-wiring-design.py
"""
import json, os, re, subprocess, sys, datetime

R = "C:/Users/Guilherme/AppData/Local/hermes/projects/compute-fund"
os.chdir(R)

DESIGN = "docs/ops/AGENT-REACH-WIRING-DESIGN.md"
CAPTURE = "docs/ops/listening/2026-12-24-youtube.jsonl"
GENERATOR = "scripts/llm-search-report.py"
LEDGER = "docs/MILESTONES.md"
DB = "app/compute-fund.db"
DB_SIZE = 6049792
DB_MTIME = 1798068503
STEP1_QUERIES = [
    "compute costs for indie AI developers",
    "how much does it cost to run an AI model",
    "funding open source AI projects",
    "GPU rental costs for hobby projects",
]
ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")

checks = []

def ck(name, ok, detail=""):
    checks.append((name, ok, detail))

design = open(DESIGN, encoding="utf-8").read() if os.path.exists(DESIGN) else ""

# 1 - design doc present
ck("design doc present", os.path.exists(DESIGN))
# 2 - source-distinction law: the platform table never receives external rows
ck("source-distinction law (search_queries never receives external rows)",
   "search_queries" in design and "NEVER receives external rows" in design)
# 3 - publish-gate separation: the gate counts platform rows only
ck("gate separation (counts PLATFORM rows ONLY + the 40+ gate)",
   "counts PLATFORM rows ONLY" in design and "40+" in design)
# 4 - D5 iron law governs both sources
ck("D5 iron law governs BOTH sources (never backfilled)",
   "never backfilled" in design and "governs BOTH sources" in design)
# 5 - timestamp capture law
ck("timestamp capture law (TIMESTAMP CAPTURE LAW + captured_at + ISO-8601)",
   "TIMESTAMP CAPTURE LAW" in design and "captured_at" in design and "ISO-8601" in design)
# 6 - rank-instability law: drift is evidence, never an error
ck("rank-instability law (DEMAND EVIDENCE, never an error)",
   "DEMAND EVIDENCE" in design and "never an error" in design)
# 7 - transcription law
ck("transcription law (capture written directly, never retyped)",
   "TRANSCRIPTION LAW" in design and "retyped" in design)
# 8 - read-only law (ears, not a mouth)
ck("read-only law (never posts + ears not a mouth)",
   "never posts" in design and "ears, not a mouth" in design)
# 9 - honest absences + Gui action items
ck("Gui action items (Reddit + agent-reach + recorded not agent acts)",
   "Reddit" in design and "agent-reach" in design and "Gui action items" in design)
# 10 - both consumers named
ck("both consumers (CF-S11 report + CF-S37 research lane)",
   "CF-S11" in design and "CF-S37" in design)
# 11 - design references the sample capture file
ck("design references the sample capture", "2026-12-24-youtube.jsonl" in design)

# 12 - capture file: schema, timestamps, lane, status
cap_ok, cap_detail, records = os.path.exists(CAPTURE), "missing", []
cap_lines = open(CAPTURE, encoding="utf-8").read().splitlines() if cap_ok else []
if cap_ok:
    if len(cap_lines) != 4:
        cap_detail = f"expected 4 lines, got {len(cap_lines)}"
    else:
        bad = []
        for i, ln in enumerate(cap_lines):
            try:
                rec = json.loads(ln)
            except Exception as e:
                bad.append(f"line {i+1}: not JSON ({e})")
                continue
            records.append(rec)
            for k in ("captured_at", "lane", "tool", "query", "status"):
                if k not in rec:
                    bad.append(f"line {i+1}: missing {k}")
            if rec.get("lane") != "youtube":
                bad.append(f"line {i+1}: lane != youtube")
            try:
                ts = datetime.datetime.fromisoformat(str(rec.get("captured_at", "")).replace("Z", "+00:00"))
                if ts.strftime("%Y-%m-%d") != "2026-12-24":
                    bad.append(f"line {i+1}: captured_at not 2026-12-24")
            except Exception:
                bad.append(f"line {i+1}: captured_at not ISO-8601")
            if rec.get("status") == "ok":
                rs = rec.get("results")
                if not isinstance(rs, list) or not rs:
                    bad.append(f"line {i+1}: ok without a non-empty results list")
                else:
                    for r in rs:
                        if not isinstance(r, dict) or "id" not in r or "title" not in r:
                            bad.append(f"line {i+1}: result missing id/title")
            elif rec.get("status") == "error":
                if not rec.get("error"):
                    bad.append(f"line {i+1}: error status without verbatim error")
            else:
                bad.append(f"line {i+1}: status not ok|error")
        cap_ok = not bad
        cap_detail = "; ".join(bad) if bad else "4 valid JSONL lines, schema + ISO timestamps ok"
ck("capture schema (4 lines, keys, lane, status, ISO-8601 captured_at)", cap_ok, cap_detail)

# 13 - the 4 step-1 queries, exact set
qset = [r.get("query") for r in records]
ck("the 4 step-1 demand queries re-run unchanged",
   len(records) == 4 and sorted(qset) == sorted(STEP1_QUERIES),
   f"queries on record: {qset}")

# 14 - exactly 20 results, strict 11-char ids, all unique
all_ids = [r["id"] for rec in records if rec.get("status") == "ok" for r in rec.get("results", [])]
strict = all(ID_RE.match(i) for i in all_ids)
ck("20 results, strict 11-char ids, all unique",
   len(all_ids) == 20 and strict and len(set(all_ids)) == 20,
   f"{len(all_ids)} results, {len(set(all_ids))} unique, strict={strict}")

# 15 - tool version verbatim (non-empty, dotted numeric)
tools = {r.get("tool", "") for r in records}
ck("tool version verbatim on every line",
   len(tools) == 1 and re.match(r"^\d+\.\d+\.\d+$", next(iter(tools), "")) is not None,
   f"tools: {tools}")

# 16 - the CF-S11 generator is UNTOUCHED (git proof)
p = subprocess.run(["git", "diff", "--exit-code", "HEAD", "--", GENERATOR], capture_output=True, text=True)
ck("CF-S11 generator untouched (git diff exit 0)", p.returncode == 0,
   p.stdout.strip()[:200] or "no diff vs HEAD")

# 17 - the ledger carries the step-2 claim row
led = open(LEDGER, encoding="utf-8").read().split("\n")
s27 = [l for l in led if l.startswith("| CF-S27 |")]
ck("ledger claim row (CF-S27 carries BUILD STEP 2 CLAIMED 2026-12-24)",
   len(s27) == 1 and "BUILD STEP 2 CLAIMED 2026-12-24" in s27[0])

# 18 - tracked DB os.stat-only untouched
st = os.stat(DB)
ck("tracked DB os.stat-only untouched (6049792 / 1798068503)",
   st.st_size == DB_SIZE and int(st.st_mtime) == DB_MTIME,
   f"size={st.st_size} mtime={int(st.st_mtime)}")

# 19 - collision law: no tracked modifications (only ?? untracked entries)
p = subprocess.run(["git", "status", "--short"], capture_output=True, text=True)
tracked_mods = [l for l in p.stdout.splitlines() if not l.startswith("??")]
ck("collision law (no tracked modifications at harness run)", not tracked_mods,
   "; ".join(tracked_mods) if tracked_mods else "tree clean (untracked WIP untouched)")

passed = sum(1 for _, ok, _ in checks if ok)
for name, ok, detail in checks:
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" - {detail}" if detail and not ok else ""))
print(f"{passed}/{len(checks)} checks passed - " + ("ALL PASS" if passed == len(checks) else "FAILURES PRESENT"))
sys.exit(0 if passed == len(checks) else 1)