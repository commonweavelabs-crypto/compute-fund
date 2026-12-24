"""Monthly LLM search-pattern report generator (D5.3 cadence, 2026-12-21).

Reads the anonymized `search_queries` table (READ-ONLY — never writes the DB,
per the discovery iron law: no synthetic events, no backfill) and generates the
monthly pattern report for creators: docs/search-reports/<YYYY-MM>/report.md
+ data.json for the blog pipeline.

Laws honored:
- Only REAL logged rows are used. The `search_queries` table carries no user id,
  fingerprint, IP or session (that is the point of D5.3) — nothing linkable here.
- Minimum-volume gate: below --min-publish rows in the window the report is
  stamped DRAFT for internal review; it is NOT fit for the public blog until a
  month of real traffic exists. Never fake a pattern from test probes.
- Zero-result rows are the category-gap signal; hot queries must have
  n_results > 0 (law: a zero-result query is demand evidence, not hot demand).
- External listening rows (CF-S27 step 3, design sections 2-3): the capture
  JSONL files feed a SEPARATE source-labeled section ('External demand
  listening (NOT platform search signals)') rendered AFTER the platform
  sections. They never merge into the platform counters and never lift the
  publishing gate (law 2); every external row is labeled by lane + capture
  timestamp (law 3); facts only - interpretation is a separate labeled act.

Usage:
  python scripts/llm-search-report.py                  # current month
  python scripts/llm-search-report.py --month 2026-12
  python scripts/llm-search-report.py --out <dir> --listening-dir <dir>  # verification runs
"""
import argparse, json, sqlite3, sys, datetime, os, collections, statistics

R = "C:/Users/Guilherme/AppData/Local/hermes/projects/compute-fund"
DB = R + "/app/compute-fund.db"
OUT = R + "/docs/search-reports"


def month_bounds(month: str):
    y, m = int(month[:4]), int(month[5:7])
    first = f"{y:04d}-{m:02d}-01T00:00:00Z"
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    return first, f"{ny:04d}-{nm:02d}-01T00:00:00Z"


def external_captures(listening_dir: str, lo: str, hi: str):
    """CF-S27 step 3 (design sections 2-3): read the external listening
    capture JSONL files whose captured_at falls in [lo, hi).

    SOURCE-DISTINCTION LAW: these rows are REAL demand queries but NOT
    platform search signals. They live in docs/ops/listening/, NEVER in the
    search_queries table, and they never merge into the platform counters.
    Every returned row keeps its lane + captured_at label (law 3). The D5
    iron law governs: a missed window stays missed - nothing is backfilled.
    Malformed / unparseable lines are skipped, never guessed at.
    """
    out = []
    if not os.path.isdir(listening_dir):
        return out
    for fn in sorted(os.listdir(listening_dir)):
        if not fn.endswith(".jsonl"):
            continue
        path = os.path.join(listening_dir, fn)
        try:
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                    except Exception:
                        continue  # skip, never guess
                    if not isinstance(rec, dict):
                        continue
                    ca = rec.get("captured_at")
                    if not isinstance(ca, str):
                        continue
                    # captured_at is ISO-8601 UTC (Z); string-compare against
                    # the same-shaped window bounds (lexicographic == temporal
                    # for this fixed format).
                    if lo <= ca < hi:
                        out.append(rec)
        except OSError:
            continue
    return out


def external_facts(caps):
    """The external facts table - ALL facts, verbatim (design section 3).
    Interpretation stays OUT of this table (a separate labeled act, the
    step-1 section-4 precedent). Distinct queries, captures per lane, result
    ids per query (the 11-char permalink key), top titles as returned."""
    by_lane = collections.Counter()
    by_query = collections.OrderedDict()
    ids_per_query = collections.OrderedDict()
    titles_per_query = collections.OrderedDict()
    for rec in caps:
        lane = rec.get("lane") or "?"
        by_lane[lane] += 1
        q = rec.get("query") or "?"
        by_query[q] = by_query.get(q, 0) + 1
        ids = [r.get("id") for r in (rec.get("results") or []) if isinstance(r, dict) and r.get("id")]
        titles = [r.get("title") for r in (rec.get("results") or []) if isinstance(r, dict) and r.get("title")]
        ids_per_query.setdefault(q, []).extend(ids)
        titles_per_query.setdefault(q, []).extend(titles)
    return {
        "total_captures": len(caps),
        "distinct_queries": len(by_query),
        "per_lane": dict(by_lane),
        "queries": list(by_query.keys()),
        "ids_per_query": {q: ids_per_query.get(q, []) for q in by_query},
        "titles_per_query": {q: titles_per_query.get(q, [])[:5] for q in by_query},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", default=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m"))
    ap.add_argument("--min-publish", type=int, default=40, help="minimum REAL rows in the window to allow a publishable (non-DRAFT) report")
    ap.add_argument("--out", default=OUT, help="report output directory (default docs/search-reports)")
    ap.add_argument("--listening-dir", default=R + "/docs/ops/listening", help="external listening capture dir (CF-S27 design section 2)")
    a = ap.parse_args()
    month = a.month
    lo, hi = month_bounds(month)

    c = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
    rows = c.execute(
        "select at, q, n_results from search_queries where at >= ? and at < ? order by at",
        (lo, hi),
    ).fetchall()
    total = len(rows)
    hot = collections.Counter()
    zerogap = collections.Counter()
    dayvol = collections.Counter()
    nr = []
    uniq = set()
    for at, q, k in rows:
        u = (q or "").strip().lower()
        uniq.add(u)
        dayvol[(at or "")[:10]] += 1
        nr.append(k or 0)
        if k and k > 0:
            hot[q] += 1
        else:
            zerogap[q] += 1
    real_traffic = total >= max(int(a.min_publish), 1) and dayvol and len(dayvol) >= 7
    stamp = "PUBLISHABLE" if (total >= a.min_publish and real_traffic) else "DRAFT"
    first_at = rows[0][0] if rows else None
    last_at = rows[-1][0] if rows else None
    md = [
        f"# Search patterns — {month}",
        "",
        f"- Status: **{stamp}**"
        + (""
           if stamp == "PUBLISHABLE"
           else f" — below the publishing gate ({a.min_publish}+ real rows with 7+ distinct days of real traffic, D5 iron law: real rows only, never backfilled). For internal review only."),
        f"- Window: {lo[:10]} .. {hi[:10]} (exclusive end)",
        f"- Searches logged: {total} (anonymous: query + result count only, no users, no IPs)",
        f"- Unique queries: {len(uniq)}",
        f"- Zero-result queries: {sum(zerogap.values())} (the category-gap signal)",
        f"- Earliest logged: {first_at}   Latest logged: {last_at}",
        "",
        "## Top search demand (results found)",
        "",
    ]
    if hot:
        md += [f"| Query | Hits |", "|---|---|"] + [f"| {q} | {n} |" for q, n in hot.most_common(20)]
    else:
        md += ["None on record."]

    md += [
        "",
        "## Zero-result gaps (what creators searched for and did not find)",
        "",
    ]
    if zerogap:
        md += [f"| Query | Hits |", "|---|---|"] + [f"| {q} | {n} |" for q, n in zerogap.most_common(20)]
    else:
        md += ["None on record."]
    if stamp == "DRAFT":
        md += [
            "",
            "## Why this is a draft",
            "",
            "The search-signals engine (D5.3) logs every public search anonymously",
            "(query + how many results it found), and the first month of real public",
            "traffic has not accumulated yet. The only rows on record are the engine's",
            "own engine-room probes (for example an empty-test probe). Per the D5 iron",
            "law no synthetic or backfilled rows exist and none will be invented to",
            "fill a report. This generator exists now, runs monthly, and the first",
            "public creators' blog report ships the first window that clears the gate.",
            "",
            "Next step: when a publishable window clears, run this script, review the",
            "report, and post it to the platform blog (Gui's sign-off law for public",
            "surfaces).",
        ]
    # --- CF-S27 step 3: the EXTERNAL section (additive; the platform code
    # path above is untouched - the two never merge into one counter).
    # Source-distinction law: this section names the distinction in its own
    # header (law 3, at render time); the publishing gate above counts
    # PLATFORM rows ONLY (law 2 - external volume never lifts it); facts
    # only, interpretation stays out of the facts table.
    caps = external_captures(a.listening_dir, lo, hi)
    md += [
        "",
        "## External demand listening (NOT platform search signals)",
        "",
        "Source distinction (CF-S27 wiring design law 3): the rows below are",
        "external demand queries our agent ran on public lanes - they are NOT",
        "platform search signals, they never count toward the publishing gate,",
        "and every row is labeled by source lane + capture timestamp.",
        "",
    ]
    if caps:
        ext = external_facts(caps)
        md += [
            f"- Distinct queries captured: {ext['distinct_queries']}",
            "- Captures per lane: " + ", ".join(
                "%s: %d" % (k, v) for k, v in sorted(ext["per_lane"].items())),
            f"- Total result rows: {sum(len(v) for v in ext['ids_per_query'].values())}",
            "",
            "| Query | Lane | Captured (UTC) | Status | Result IDs (permalink keys) |",
            "|---|---|---|---|---|",
        ]
        for rec in caps:
            ids = " ".join(
                r.get("id", "?") for r in (rec.get("results") or [])
                if isinstance(r, dict) and r.get("id")) or "-"
            md.append("| %s | %s | %s | %s | %s |" % (
                rec.get("query", ""), rec.get("lane", ""),
                rec.get("captured_at", ""), rec.get("status", ""), ids))
        md += ["", "Top result titles (as returned, first in-window capture per query):", ""]
        seen = set()
        for rec in caps:
            q = rec.get("query") or "?"
            if q in seen:
                continue
            seen.add(q)
            if rec.get("status") == "error":
                md.append("- %s: ERROR - %s" % (q, rec.get("error", "")))
            else:
                titles = [r.get("title", "") for r in (rec.get("results") or [])
                          if isinstance(r, dict) and r.get("title")]
                md.append("- %s: %s" % (q, " | ".join(titles) if titles else "(no results returned)"))
        md += [
            "",
            "Interpretation is a separate labeled act and never appears in the",
            "facts table above (the AGENT-REACH-PILOT-1.md section-4 precedent).",
            "External volume never lifts the publishing gate (law 2).",
            "",
        ]
    else:
        md += [
            "No external captures in this window (honest absence - the D5 iron",
            "law: a missed window stays missed, never backfilled).",
            "",
        ]
    data = dict(month=month, status=stamp, gate_min=a.min_publish, total=total,
                unique=len(uniq), zero_result=sum(zerogap.values()),
                hot=[(q, n) for q, n in hot.most_common(50)],
                zero_gaps=[(q, n) for q, n in zerogap.most_common(50)],
                day_volume=sorted(dayvol.items()),
                # CF-S27 step 3: the external block is SEPARATE from the
                # platform keys above - the two never merge into one counter.
                external=(external_facts(caps) if caps else
                          {"total_captures": 0, "distinct_queries": 0,
                           "per_lane": {}, "queries": [],
                           "ids_per_query": {}, "titles_per_query": {}}))
    os.makedirs(a.out + "/" + month, exist_ok=True)
    open(f"{a.out}/{month}/report.md", "w", encoding="utf-8", newline="\n").write("\n".join(md) + "\n")
    open(f"{a.out}/{month}/data.json", "w", encoding="utf-8", newline="\n").write(json.dumps(data, indent=1) + "\n")
    print(f"{stamp} {month}: {total} rows -> {a.out}/{month}/report.md | external: {len(caps)} captures")


if __name__ == "__main__":
    main()
