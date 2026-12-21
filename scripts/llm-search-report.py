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

Usage:
  python scripts/llm-search-report.py                  # current month
  python scripts/llm-search-report.py --month 2026-12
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", default=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m"))
    ap.add_argument("--min-publish", type=int, default=40, help="minimum REAL rows in the window to allow a publishable (non-DRAFT) report")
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
    data = dict(month=month, status=stamp, gate_min=a.min_publish, total=total,
                unique=len(uniq), zero_result=sum(zerogap.values()),
                hot=[(q, n) for q, n in hot.most_common(50)],
                zero_gaps=[(q, n) for q, n in zerogap.most_common(50)],
                day_volume=sorted(dayvol.items()))
    os.makedirs(OUT + "/" + month, exist_ok=True)
    open(f"{OUT}/{month}/report.md", "w", encoding="utf-8", newline="\n").write("\n".join(md) + "\n")
    open(f"{OUT}/{month}/data.json", "w", encoding="utf-8", newline="\n").write(json.dumps(data, indent=1) + "\n")
    print(f"{stamp} {month}: {total} rows -> docs/search-reports/{month}/report.md")


if __name__ == "__main__":
    main()
