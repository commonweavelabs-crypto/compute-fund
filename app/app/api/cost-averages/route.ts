// OPEN DATA - CF-S24 step 2 (spec FUND-ACCOUNTING-AND-DONATED-COMPUTE-SPEC.md
// PART 2 item 5): rolling anonymized medians of milestone cost/token, per
// model and per category. CASH-METERED runs only (cost > 0, real tokens) -
// self-hosted implied runs ride a different cost basis and are never mixed in.
// D5 aggregates law: aggregates only - no project identity, no user identity
// ever appears in this payload (the takedown law is satisfied by construction:
// there is nothing project-shaped to hide). CC0, the same license as
// /api/search-data. Estimates for planning, never mandates.
import { NextResponse } from "next/server";
import { costAverages } from "../../../lib/db";

export async function GET(req: Request) {
  try {
    const url = new URL(req.url);
    const daysRaw = Number(url.searchParams.get("days") ?? 30);
    const days = Number.isFinite(daysRaw) ? daysRaw : 30; // clamped 1..365 in db.costAverages
    const averages = costAverages(days);
    return NextResponse.json({
      about: "Anonymized cost medians for computefund.dev milestones: what metered runs cost per million tokens, per model and per category, over a rolling window. Cash-metered runs only (cost > 0, real tokens); self-hosted implied runs are excluded (different cost basis). Aggregates only - no project or user identity is recorded here (D5 aggregates law). Estimates for planning, never mandates.",
      license: "CC0 1.0 — open data, use freely.",
      window_days: averages.window_days,
      runs: averages.runs,
      median_usd_per_mtok_all: averages.median_usd_per_mtok_all,
      per_model: averages.per_model,
      per_category: averages.per_category,
    });
  } catch (e) {
    return NextResponse.json({ error: "cost averages unavailable" }, { status: 500 });
  }
}