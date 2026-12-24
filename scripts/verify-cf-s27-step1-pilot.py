"""CF-S27 step 1 harness - the Agent Reach pilot artifact (offline, docs-step pattern).

Verifies docs/ops/AGENT-REACH-PILOT-1.md structurally: the lane proof is recorded
verbatim, the real queries + real results are on the page with consistent ids,
the transcript quotes are carried, the honest absences are named, the claim is in
the ledger, and the tracked DB is untouched (os.stat only - never opened).

No server, no network, no DB writes. Run: python3 scripts/verify-cf-s27-step1-pilot.py
"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ART = os.path.join(ROOT, "docs", "ops", "AGENT-REACH-PILOT-1.md")
LEDGER = os.path.join(ROOT, "docs", "MILESTONES.md")
DB = os.path.join(ROOT, "app", "compute-fund.db")
DB_SIZE, DB_MTIME = 6049792, 1798068503  # the recorded baseline (precedent runs)

checks = []
def ck(name, ok, detail=""):
    checks.append((name, ok, detail))
    print(("PASS " if ok else "FAIL ") + name + ((" - " + detail) if detail else ""))

txt = open(ART, encoding="utf-8").read() if os.path.exists(ART) else ""

# 1 artifact present + non-empty
ck("1 artifact present + non-empty", len(txt) > 3000, f"{len(txt)} chars")
# 2 the row's law (READ-only, never posts)
ck("2 row law carried (READ-only + never posts)", "READ-only" in txt and "never posts" in txt)
# 3 the D5 iron law
ck("3 D5 iron law (real rows only, never backfilled)", "never backfilled" in txt and "real rows only" in txt)
# 4-8 lane proof verbatim markers
ck("4 agent-reach NOT installed (command not found)", "command not found" in txt)
ck("5 yt-dlp version recorded (2026.10.26)", "2026.10.26" in txt)
ck("6 Reddit 404 verbatim", "HTTP 404 for https://www.reddit.com/r/announcements/hot.rss?limit=1" in txt)
ck("7 Reddit backend recorded (anonymous-atom)", "anonymous-atom" in txt)
ck("8 X lane absence recorded (xurl archived)", "archived" in txt)
# 9 the four real queries
QUERIES = ["compute costs for indie AI developers",
           "how much does it cost to run an AI model",
           "funding open source AI projects",
           "GPU rental costs for hobby projects"]
ck("9 all four real queries recorded", all(q in txt for q in QUERIES))
# 10-11 strict result lines: exactly 20, unique, 11-char ids
ids = re.findall(r"(?m)^([A-Za-z0-9_-]{11})\|", txt)
ck("10 exactly 20 strict result lines", len(ids) == 20, f"found {len(ids)}")
ck("11 ids unique 11-char + meta/transcript ids subset",
   len(set(ids)) == 20 and all(len(i) == 11 for i in ids)
   and {"Y5kof8F7nJc", "egH5hKD913Y"} <= set(ids))
# 12 meta extractions verbatim
ck("12 meta verbatim (Code With Stein + BearMarketMiner)",
   "Code With Stein|20261221|589|237" in txt and "BearMarketMiner|20251109|1419|24167" in txt)
# 13 transcript extraction + the per-video 429 honest absence
ck("13 transcript chars (22,600) + HTTP Error 429 recorded", "22,600" in txt and "HTTP Error 429" in txt)
# 14 transcript quotes carried
ck("14 transcript quotes ($10,000 / $56 a day / 25 cents an hour / Salad)",
   all(s in txt for s in ["$10,000", "$56 a day", "25 cents an hour", "Salad"]))
# 15 byte-verified title characters (en dash U+2013, curly apostrophe U+2019)
ck("15 byte-verified chars (en dash + curly apostrophe)",
   "($38K\u2013$200K+)" in txt and "Here\u2019s How to Do It" in txt)
# 16 dynamic-rank note (second-probe ids recorded in prose)
ck("16 dynamic-rank note (second-probe ids)", "exjhaHmZk8g" in txt and "BIpbfthsYWw" in txt)
# 17 honest absences (Reddit fix path + JS runtime warning)
ck("17 honest absences (app registration + JS runtime warning)",
   "app registration" in txt and "No supported JavaScript runtime" in txt)
# 18 the claim is in the ledger
led = open(LEDGER, encoding="utf-8").read()
row27 = [l for l in led.splitlines() if l.startswith("| CF-S27 |")]
ck("18 CF-S27 row carries the 2026-12-24 claim",
   len(row27) == 1 and "BUILD STEP 1 CLAIMED 2026-12-24 by Quinn" in row27[0])
# 19 tracked DB os.stat-only untouched
st = os.stat(DB)
ck("19 tracked DB os.stat-only untouched",
   st.st_size == DB_SIZE and int(st.st_mtime) == DB_MTIME,
   f"{st.st_size}/{int(st.st_mtime)}")

failed = [n for n, ok, _ in checks if not ok]
print(f"\n{len(checks) - len(failed)}/{len(checks)} checks passed" +
      (" - ALL PASS" if not failed else f" - FAILURES: {failed}"))
sys.exit(0 if not failed else 1)