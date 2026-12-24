"""Production external-listening capture tool (CF-S27 step 3).

Lane-module architecture (spec of record: docs/ops/AGENT-REACH-WIRING-DESIGN.md
sections 2 + 9): one module per public lane. The YouTube module is implemented
today; Reddit and X are recorded honest absences - the tool refuses them BY
NAME, no lane pretends to run (design sections 5-6; the fixes are Gui action
items: the Reddit script-app registration, the X/agent-reach decision).

Laws honored (the design doc is the spec):
- READ-only ears, not a mouth (the row's own law): this tool READS public
  search results; it never posts, comments, likes or messages anyone.
  POSTING stays on official APIs - never here.
- TRANSCRIPTION LAW: the capture file is written by this probe DIRECTLY from
  the lane output - id|title lines are parsed and serialized, nobody retypes
  a title from a display (the step-1 byte lesson: en dash / curly apostrophe
  deaths are retype-from-display deaths).
- TIMESTAMP CAPTURE LAW: every line carries captured_at ISO-8601 UTC stamped
  at probe time. Two runs the same day accumulate lines in the day's file -
  each is its own evidence row; a shifted top-5 between them is DEMAND
  EVIDENCE (the ranking moved), never an error to reconcile.
- HONEST ABSENCE: a failed query is recorded status "error" with the VERBATIM
  error text - never retried to death, never dropped silently (the step-1
  Y5kof8F7nJc 429 precedent).
- D5 iron law: real rows only, never backfilled, never synthesized. A missed
  window stays missed.

Query set: the 4 step-1 real demand queries, re-run UNCHANGED (continuity;
extending the set = a later step decision - design section 8).

Capture home: docs/ops/listening/<YYYY-MM-DD>-<lane>.jsonl (committed to the
repo - captures are data of record). Verification runs pass --out to a
scratch dir so the committed samples stay byte-identical.

Usage:
  python scripts/cf-listen-capture.py                    # the 4-query set, youtube lane
  python scripts/cf-listen-capture.py --out <dir>        # scratch output (verification runs)
  python scripts/cf-listen-capture.py --query "..."      # ad-hoc query (repeatable)
  python scripts/cf-listen-capture.py --ytdlp "<cmd>"    # custom lane command (shlex-split; a mock in tests)
"""
import argparse, datetime, json, os, re, shlex, shutil, subprocess, sys

R = "C:/Users/Guilherme/AppData/Local/hermes/projects/compute-fund"
DEFAULT_OUT = R + "/docs/ops/listening"
YTDLP_CANDIDATES = ["C:/Python313/Scripts/yt-dlp.exe", "yt-dlp"]
QUERY_TIMEOUT_S = 120

# The 4 step-1 real demand queries (docs/ops/AGENT-REACH-PILOT-1.md), re-run
# UNCHANGED - no query-set invention (design section 8).
QUERIES = [
    "compute costs for indie AI developers",
    "how much does it cost to run an AI model",
    "funding open source AI projects",
    "GPU rental costs for hobby projects",
]

# Honest absences (design sections 5-6): recorded, refused BY NAME. A lane
# that cannot run today gets no capture file - the absence is named, never
# silently hole'd.
ABSENT_LANES = {
    "reddit": ("DEGRADED - anonymous Atom feed HTTP 404 on both step-1 probes; "
               "OAuth app credentials absent; fix = Gui one-minute free script-app "
               "registration + the two env values (design section 6)"),
    "x": ("ABSENT - xurl archived; agent-reach twitter experimental + login-gated; "
          "decision = Gui (design section 6)"),
}


def find_ytdlp():
    for c in YTDLP_CANDIDATES:
        if os.path.sep in c or "/" in c:
            if os.path.exists(c):
                return c
        else:
            w = shutil.which(c)
            if w:
                return w
    return None


def lane_youtube(cmd_prefix, queries, timeout=QUERY_TIMEOUT_S):
    """One capture line per query; rows carry the schema fields verbatim.

    cmd_prefix = the lane command as a list (real yt-dlp, or a mock in tests).
    The file is written by THIS code directly from the lane output - the
    transcription law. Nothing here retypes a title.
    """
    # UTF-8 decode from raw bytes: the lane speaks UTF-8 and Windows child
    # stdout defaults to the locale codepage (cp1252) - decoding that way is
    # where the step-1 byte characters (en dash / curly apostrophe) die.
    try:
        v = subprocess.run(cmd_prefix + ["--version"], capture_output=True, timeout=30)
        tool = v.stdout.decode("utf-8", errors="replace").strip() or "(version unavailable)"
    except Exception:
        tool = "(version unavailable)"
    rows = []
    for q in queries:
        captured_at = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        row = {"captured_at": captured_at, "lane": "youtube", "tool": tool, "query": q}
        try:
            p = subprocess.run(
                cmd_prefix + ["--flat-playlist", "--print", "%(id)s|%(title)s",
                              "ytsearch5:" + q],
                capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            row["status"] = "error"
            row["error"] = "timeout after %ds (no lane output to quote)" % timeout
            rows.append(row)
            continue
        except Exception as e:
            row["status"] = "error"
            row["error"] = str(e)
            rows.append(row)
            continue
        if p.returncode != 0:
            row["status"] = "error"
            err = (p.stderr or p.stdout or b"").decode("utf-8", errors="replace").strip()
            row["error"] = err or ("exit %d" % p.returncode)
            rows.append(row)
            continue
        results = []
        for line in p.stdout.decode("utf-8", errors="replace").splitlines():
            if "|" not in line:
                continue  # not an id|title result line (yt-dlp warnings ride stderr)
            rid, title = line.split("|", 1)
            rid = rid.strip()
            if not rid or not title:
                continue
            results.append({"id": rid, "title": title})
        row["status"] = "ok"
        row["results"] = results
        rows.append(row)
    return rows


# Lane modules, one at a time (design section 9): youtube implemented today;
# reddit/x sit in ABSENT_LANES until Gui acts; a future lane plugs in here.
LANES = {"youtube": lane_youtube}


def main():
    ap = argparse.ArgumentParser(
        description="CF-S27 external-listening capture (READ-only; never posts)")
    ap.add_argument("--lane", default="youtube", choices=["youtube", "reddit", "x"])
    ap.add_argument("--out", default=DEFAULT_OUT,
                    help="capture directory (default docs/ops/listening)")
    ap.add_argument("--query", action="append", default=None,
                    help="ad-hoc query (repeatable); default = the 4 step-1 queries")
    ap.add_argument("--ytdlp", default=None,
                    help="lane command (shlex-split list); default = known yt-dlp path or PATH")
    a = ap.parse_args()

    if a.lane in ABSENT_LANES:
        print("REFUSED by honest absence - lane '%s': %s" % (a.lane, ABSENT_LANES[a.lane]))
        print("No capture file is written for a lane that cannot run (design section 5).")
        sys.exit(2)

    queries = a.query if a.query else list(QUERIES)
    if a.ytdlp:
        cmd_prefix = shlex.split(a.ytdlp)
    else:
        exe = find_ytdlp()
        if not exe:
            print("yt-dlp not found (checked %s + PATH) - honest absence, no file written"
                  % ", ".join(YTDLP_CANDIDATES))
            sys.exit(3)
        cmd_prefix = [exe]

    rows = LANES[a.lane](cmd_prefix, queries)

    day = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, "%s-%s.jsonl" % (day, a.lane))
    need_nl = False
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, "rb") as fh:
            fh.seek(-1, os.SEEK_END)
            need_nl = fh.read(1) != b"\n"
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        if need_nl:
            fh.write("\n")
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    ok = sum(1 for r in rows if r["status"] == "ok")
    print("%d capture lines -> %s (ok %d / error %d)"
          % (len(rows), path, ok, len(rows) - ok))


if __name__ == "__main__":
    main()