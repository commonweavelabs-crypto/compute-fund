"""CF-S27 step 3 harness - the production capture tool + the generator wiring.

Offline structural checks + mechanical e2e on a throwaway scratch copy (the
step-2 family pattern, extended): NO server, NO DB open for writing (the
tracked DB is os.stat-only + read-only mirrors), the git checks prove the
committed artifacts stay byte-identical and the collision law. The live
YouTube probe (check 21) is best-effort by law: the lane may 429 - an error
line with the verbatim error IS the valid outcome (the honest-absence law);
the check gates the tool's schema handling, not the lane's mood.

Run from the repo root: python scripts/verify-cf-s27-step3-capture-wiring.py
"""
import json, os, re, shutil, sqlite3, subprocess, sys, datetime

R = "C:/Users/Guilherme/AppData/Local/hermes/projects/compute-fund"
os.chdir(R)

TOOL = "scripts/cf-listen-capture.py"
GENERATOR = "scripts/llm-search-report.py"
LEDGER = "docs/MILESTONES.md"
DB = "app/compute-fund.db"
SAMPLE = "docs/ops/listening/2026-12-24-youtube.jsonl"
REPORT = "docs/search-reports/2026-12/report.md"
DATAJSON = "docs/search-reports/2026-12/data.json"
DB_SIZE = 6049792
DB_MTIME = 1798068503
STEP1_QUERIES = [
    "compute costs for indie AI developers",
    "how much does it cost to run an AI model",
    "funding open source AI projects",
    "GPU rental costs for hobby projects",
]
ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
SELECT_LAW = "select at, q, n_results from search_queries where at >= ? and at < ? order by at"
TODAY = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")

SCR = "C:/Users/Guilherme/AppData/Local/hermes/profiles/qwen/cache/scratch/cf27s3-verify"
shutil.rmtree(SCR, ignore_errors=True)
for sub in ("mock1", "mock2", "live", "gen1", "gen-empty", "gen-fix"):
    os.makedirs(os.path.join(SCR, sub), exist_ok=True)
PY = sys.executable

db_st0 = os.stat(DB)
checks = []


def ck(name, ok, detail=""):
    checks.append((name, ok, detail))


def run_tool(args, env_extra=None, timeout=200):
    env = {k: v for k, v in os.environ.items() if k != "CF_MOCK_MODE"}
    if env_extra:
        env.update(env_extra)
    return subprocess.run([PY, TOOL] + args, capture_output=True, env=env, timeout=timeout)


def run_gen(out_dir, listening_dir, timeout=120):
    return subprocess.run(
        [PY, GENERATOR, "--month", "2026-12", "--out", out_dir,
         "--listening-dir", listening_dir],
        capture_output=True, text=True, timeout=timeout)


# --- the mock lane (scratch only - fixture data, never data of record) ---
MOCK = os.path.join(SCR, "mock_ytdlp.py")
with open(MOCK, "w", encoding="utf-8", newline="\n") as fh:
    fh.write(r'''import os, sys
args = sys.argv[1:]
if "--version" in args:
    sys.stdout.buffer.write(b"MOCK-2026.12.24\n")
    sys.exit(0)
mode = os.environ.get("CF_MOCK_MODE", "ok")
if mode == "error":
    sys.stderr.buffer.write(b"HTTP 429 mock rate limit\n")
    sys.exit(1)
q = args[-1].split(":", 1)[1] if ":" in args[-1] else "q"
base = (sum(ord(c) for c in q) % 90000000) + 10000000
out = []
for i in range(5):
    out.append("fx%08d%d|Mock title %d \u2013 en dash \u2019 curly apostrophe" % (base, i, i))
sys.stdout.buffer.write(("\n".join(out) + "\n").encode("utf-8"))
''')
MOCK_CMD = "%s %s" % (PY.replace("\\", "/"), MOCK.replace("\\", "/"))
EXPECT_TITLE = lambda i: "Mock title %d \u2013 en dash \u2019 curly apostrophe" % i

# 1 - the capture tool exists and compiles
import py_compile
ok1, det1 = os.path.exists(TOOL), "missing"
if ok1:
    try:
        py_compile.compile(TOOL, cfile=os.path.join(SCR, "tool.pyc"), doraise=True)
        det1 = "compiles"
    except Exception as e:
        ok1, det1 = False, str(e)
ck("capture tool present + compiles", ok1, det1)

src = open(TOOL, encoding="utf-8").read() if os.path.exists(TOOL) else ""
# 2 - the 4 step-1 queries, verbatim (query-set continuity, no invention)
ck("the 4 step-1 queries verbatim in the tool (no query-set invention)",
   all(q in src for q in STEP1_QUERIES))
# 3 - transcription law: the tool parses id|title straight from lane output
ck("transcription law (ytsearch5 probe + split on first pipe, nothing retyped)",
   "ytsearch5:" in src and 'split("|", 1)' in src)
# 4 - honest absences refused BY NAME (functional: no file written)
p = run_tool(["--lane", "reddit", "--out", os.path.join(SCR, "absent")])
files_after = os.path.exists(os.path.join(SCR, "absent")) and \
    os.listdir(os.path.join(SCR, "absent"))
px = run_tool(["--lane", "x", "--out", os.path.join(SCR, "absent")])
ck("honest absences (reddit + x refused by name, exit 2, no file written)",
   p.returncode == 2 and "REFUSED" in p.stdout.decode("utf-8", "replace")
   and px.returncode == 2 and "REFUSED" in px.stdout.decode("utf-8", "replace")
   and not files_after,
   "reddit rc=%d x rc=%d files=%s" % (p.returncode, px.returncode, bool(files_after)))
# 5 - no posting anywhere (ears, not a mouth)
ck("read-only law (no network-write calls in the tool)",
   not any(w in src for w in ("urlopen", "requests.post", "http.client", "socket")))
# 6 - mock-lane ok e2e: schema + tool verbatim + byte-exact titles
p = run_tool(["--ytdlp", MOCK_CMD, "--out", os.path.join(SCR, "mock1")])
cap_path = os.path.join(SCR, "mock1", TODAY + "-youtube.jsonl")
recs6, det6 = [], "missing capture file"
if p.returncode == 0 and os.path.exists(cap_path):
    lines = open(cap_path, encoding="utf-8").read().splitlines()
    det6 = "%d lines" % len(lines)
    bad = []
    for i, ln in enumerate(lines):
        rec = json.loads(ln)
        recs6.append(rec)
        if set(rec.keys()) != {"captured_at", "lane", "tool", "query", "status", "results"}:
            bad.append("line %d keys %s" % (i + 1, sorted(rec.keys())))
        if rec.get("lane") != "youtube" or rec.get("tool") != "MOCK-2026.12.24":
            bad.append("line %d lane/tool" % (i + 1))
        if rec.get("status") != "ok":
            bad.append("line %d status" % (i + 1))
        rs = rec.get("results") or []
        if len(rs) != 5 or not all(ID_RE.match(r.get("id", "")) for r in rs):
            bad.append("line %d results/ids" % (i + 1))
        titles = [r.get("title") for r in rs]
        if titles != [EXPECT_TITLE(i) for i in range(5)]:
            bad.append("line %d titles not byte-exact" % (i + 1))
    if [r.get("query") for r in recs6] != STEP1_QUERIES:
        bad.append("query order/set")
    if not any("\u2013" in t for r in recs6 for t in [x.get("title", "") for x in r.get("results", [])]):
        bad.append("en dash U+2013 absent")
    det6 += ("; schema ok" if not bad else "; " + "; ".join(bad))
    ok6 = not bad and len(recs6) == 4
else:
    ok6 = False
    det6 = "tool rc=%d %s" % (p.returncode, det6)
ck("mock-lane ok e2e (4 lines, exact keys, tool verbatim, 5x11-char ids, byte-exact titles incl U+2013/U+2019)",
   ok6, det6)
# 7 - mock-lane error path: verbatim error, no results key
p = run_tool(["--ytdlp", MOCK_CMD, "--out", os.path.join(SCR, "mock2")],
             env_extra={"CF_MOCK_MODE": "error"})
cap7 = os.path.join(SCR, "mock2", TODAY + "-youtube.jsonl")
recs7, det7 = [], "missing"
if p.returncode == 0 and os.path.exists(cap7):
    recs7 = [json.loads(l) for l in open(cap7, encoding="utf-8").read().splitlines()]
    ok7 = len(recs7) == 4 and all(
        r.get("status") == "error" and r.get("error") == "HTTP 429 mock rate limit"
        and "results" not in r for r in recs7)
    det7 = "4 error lines verbatim" if ok7 else "status/error/results wrong"
else:
    ok7 = False
    det7 = "tool rc=%d" % p.returncode
ck("honest absence on error (status error + verbatim error text, no results key)", ok7, det7)
# 8 - same-day accumulation (timestamp law: a second run = evidence rows, not overwrite)
p = run_tool(["--ytdlp", MOCK_CMD, "--out", os.path.join(SCR, "mock1")])
lines8 = open(cap_path, encoding="utf-8").read().splitlines() if os.path.exists(cap_path) else []
recs8 = [json.loads(l) for l in lines8]
ck("same-day accumulation (8 lines after a second run, every line timestamped)",
   len(recs8) == 8 and all(r.get("captured_at") for r in recs8)
   and [r.get("query") for r in recs8] == STEP1_QUERIES * 2,
   "%d lines" % len(recs8))

# --- generator wiring (fixtures in scratch; the committed report is never touched) ---
def write_fixture(path, recs):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for r in recs:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

fix_in = [
    {"captured_at": "2026-12-20T10:00:00Z", "lane": "youtube", "tool": "FIXTURE",
     "query": "fixture query alpha", "status": "ok",
     "results": [{"id": "fixid0000001", "title": "Fixture title alpha"}]},
    {"captured_at": "2026-12-21T10:00:00Z", "lane": "youtube", "tool": "FIXTURE",
     "query": "fixture query beta", "status": "ok",
     "results": [{"id": "fixid0000002", "title": "Fixture title beta"}]},
]
fix_out = [
    {"captured_at": "2026-11-15T10:00:00Z", "lane": "youtube", "tool": "FIXTURE",
     "query": "fixture query out-of-window", "status": "ok",
     "results": [{"id": "fixid0000003", "title": "Fixture title november"}]},
]
write_fixture(os.path.join(SCR, "gen-fix", "2026-12-20-youtube.jsonl"), fix_in)
write_fixture(os.path.join(SCR, "gen-fix", "2026-11-15-youtube.jsonl"), fix_out)
p9 = run_gen(os.path.join(SCR, "gen1"), os.path.join(SCR, "gen-fix"))
rep9 = open(os.path.join(SCR, "gen1", "2026-12", "report.md"), encoding="utf-8").read() \
    if p9.returncode == 0 else ""
ext9 = rep9.split("## External demand listening", 1)[1] if "## External demand listening" in rep9 else ""
ck("window filter (captured_at in [lo,hi) only; the November fixture excluded)",
   p9.returncode == 0 and "Distinct queries captured: 2" in ext9
   and "fixture query out-of-window" not in rep9 and "2026-11-15" not in rep9,
   "gen rc=%d" % p9.returncode)
# 10 - section placement + the source-distinction header (law 3, at render time)
ck("external section after the platform sections, header names the distinction",
   -1 < rep9.find("## Top search demand") < rep9.find("## Zero-result gaps")
   < rep9.find("## External demand listening (NOT platform search signals)"))
# 11 - every external row labeled by lane + capture timestamp
ck("rows labeled by lane + captured_at at render time",
   "| fixture query alpha | youtube | 2026-12-20T10:00:00Z | ok |" in rep9
   and "| fixture query beta | youtube | 2026-12-21T10:00:00Z | ok |" in rep9)
# 12 - source separation: platform numbers identical with vs without external captures
p12 = run_gen(os.path.join(SCR, "gen-empty"), os.path.join(SCR, "gen-empty"))
rep12 = open(os.path.join(SCR, "gen-empty", "2026-12", "report.md"), encoding="utf-8").read() \
    if p12.returncode == 0 else ""
pat = lambda t: re.findall(r"- (?:Searches logged|Unique queries|Zero-result queries): (\d+)", t)[:3]
ck("source separation (platform counters identical with vs without external captures)",
   p12.returncode == 0 and pat(rep9) == pat(rep12) and len(pat(rep9)) == 3
   and "No external captures in this window" in rep12
   and "No external captures in this window" not in rep9,
   "platform numbers %s vs %s" % (pat(rep9), pat(rep12)))
# 13 - DRAFT law: external volume never lifts the publishing gate
ck("DRAFT stamp unchanged with external captures present (law 2)",
   "- Status: **DRAFT**" in rep9)
# 14 - platform path untouched: select string byte-preserved + independent SQL mirror
gen_src = open(GENERATOR, encoding="utf-8").read()
c = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
rows14 = c.execute(
    "select at, q, n_results from search_queries where at >= ? and at < ? order by at",
    ("2026-12-01T00:00:00Z", "2027-01-01T00:00:00Z")).fetchall()
c.close()
mirror_total = len(rows14)
mirror_uniq = len({(q or "").strip().lower() for _, q, _ in rows14})
mirror_zero = sum(1 for _, _, k in rows14 if not (k and k > 0))
rep_nums = [int(x) for x in pat(rep9)]
ck("platform path untouched (select byte-preserved + report numbers == independent SQL mirror)",
   SELECT_LAW in gen_src and rep_nums == [mirror_total, mirror_uniq, mirror_zero],
   "select present=%s report=%s mirror=%s" % (SELECT_LAW in gen_src, rep_nums,
                                               [mirror_total, mirror_uniq, mirror_zero]))
# 15 - data.json: platform keys intact + the separate external block
dj_path = os.path.join(SCR, "gen1", "2026-12", "data.json")
dj = json.load(open(dj_path, encoding="utf-8")) if os.path.exists(dj_path) else {}
plat_keys = {"month", "status", "gate_min", "total", "unique", "zero_result",
             "hot", "zero_gaps", "day_volume"}
ck("data.json platform keys intact + separate external block (2 fixture captures)",
   plat_keys <= set(dj.keys()) and "external" in dj
   and dj["external"]["total_captures"] == 2
   and dj["external"]["distinct_queries"] == 2
   and dj["total"] == mirror_total)
# 16 - the committed step-2 sample capture stays byte-identical
p16 = subprocess.run(["git", "diff", "--exit-code", "HEAD", "--", SAMPLE],
                     capture_output=True, text=True)
ck("committed sample capture byte-identical (git diff exit 0)", p16.returncode == 0,
   p16.stdout.strip()[:200] or "no diff vs HEAD")
# 17 - the committed report + data.json stay byte-identical (harness runs went to scratch)
p17 = subprocess.run(["git", "diff", "--exit-code", "HEAD", "--", REPORT, DATAJSON],
                     capture_output=True, text=True)
ck("committed report + data.json byte-identical (git diff exit 0)", p17.returncode == 0,
   p17.stdout.strip()[:200] or "no diff vs HEAD")
# 18 - the ledger carries the step-3 claim row
led = open(LEDGER, encoding="utf-8").read().split("\n")
s27 = [l for l in led if l.startswith("| CF-S27 |")]
ck("ledger claim row (CF-S27 carries BUILD STEP 3 CLAIMED 2026-12-24)",
   len(s27) == 1 and "BUILD STEP 3 CLAIMED 2026-12-24" in s27[0])
# 19 - tracked DB os.stat-only untouched
st = os.stat(DB)
ck("tracked DB os.stat-only untouched (6049792 / 1798068503)",
   st.st_size == DB_SIZE and int(st.st_mtime) == DB_MTIME
   and db_st0.st_size == DB_SIZE and int(db_st0.st_mtime) == DB_MTIME,
   "size=%d mtime=%d" % (st.st_size, int(st.st_mtime)))
# 20 - collision law: tracked modifications limited to the lane file
p20 = subprocess.run(["git", "status", "--short"], capture_output=True, text=True)
tracked = [l[3:].strip() for l in p20.stdout.splitlines() if not l.startswith("??")]
untracked = {l[3:].strip() for l in p20.stdout.splitlines() if l.startswith("??")}
ck("collision law (tracked mods == llm-search-report.py only; lane files untracked)",
   set(tracked) == {GENERATOR}
   and TOOL in untracked and "scripts/verify-cf-s27-step3-capture-wiring.py" in untracked,
   "tracked=%s" % tracked)
# 21 - live-lane probe (best-effort by law: an error line IS a valid outcome)
p21 = run_tool(["--out", os.path.join(SCR, "live"),
                "--query", STEP1_QUERIES[0]], timeout=200)
cap21 = os.path.join(SCR, "live", TODAY + "-youtube.jsonl")
ok21, det21 = False, "tool rc=%d" % p21.returncode
if p21.returncode == 0 and os.path.exists(cap21):
    r21 = json.loads(open(cap21, encoding="utf-8").read().splitlines()[0])
    if r21.get("status") == "ok":
        rs = r21.get("results") or []
        ok21 = len(rs) >= 1 and all(ID_RE.match(x.get("id", "")) for x in rs)
        det21 = "LIVE ok: %d results, ids strict 11-char" % len(rs)
    elif r21.get("status") == "error":
        ok21 = bool(r21.get("error"))
        det21 = "LIVE error recorded honestly: %s" % r21.get("error", "")[:160]
ck("live YouTube probe through the tool (schema-valid: ok results OR verbatim error)",
   ok21, det21)

# cleanup - leave nothing
shutil.rmtree(SCR, ignore_errors=True)
ck_clean = not os.path.exists(SCR)

passed = sum(1 for _, ok, _ in checks if ok)
for name, ok, detail in checks:
    print("[%s] %s%s" % ("PASS" if ok else "FAIL", name,
                          (" - " + detail) if detail and not ok else ""))
print("%d/%d checks passed - %s" % (passed, len(checks),
      "ALL PASS" if passed == len(checks) else "FAILURES PRESENT"))
print("scratch cleanup: %s" % ("clean" if ck_clean else "LEFTOVERS"))
sys.exit(0 if (passed == len(checks) and ck_clean) else 1)