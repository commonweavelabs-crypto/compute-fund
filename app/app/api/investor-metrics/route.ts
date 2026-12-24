// OPEN DATA - CF-S38 step 1 (the docs/ops/POSITIONING-ACTIONS.md game plan
// Stage 1: "investors read usage, not stars"): the numbers investors actually
// read, derived over the EXISTING spines (ONE SOURCE per metric -
// lib/investor-metrics: the receipt ledger, the milestone ledger, the
// funded-donations spine). D5 AGGREGATES LAW (the /api/cost-averages
// precedent): aggregates only - no project identity, no user identity ever
// appears in this payload (there is nothing project-shaped to hide). CC0,
// the same license as /api/search-data. Estimates for planning, never
// mandates. Dynamic law (the /api/home precedent): headers touched + no-store
// (cacheComponents: route segment configs are illegal in this repo).
import { NextResponse } from "next/server";
import { investorMetrics } from "../../../lib/investor-metrics";

export async function GET(req: Request) {
  // Touching the request (headers read = dynamic API access) is what excludes
  // this handler from build-time prerender under cacheComponents.
  req.headers.get("user-agent");
  try {
    const m = investorMetrics();
    return NextResponse.json(
      {
        about:
          "The numbers investors actually read on computefund.dev, derived from the platform's own spines (the receipt ledger, the milestone ledger, the funded-donations spine): retained creators (owners with 2+ milestones), funded projects, receipts volume per month, the token-metered runtime share, and patronage retention. Aggregates only - no project or user identity is recorded here (D5 aggregates law). Honest absence: rates are null at a zero denominator; empty months are zeros, never invented. Estimates for planning, never mandates.",
        license: "CC0 1.0 — open data, use freely.",
        updated_at: new Date().toISOString(),
        ...m,
      },
      { headers: { "Cache-Control": "no-store" } }
    );
  } catch (e) {
    return NextResponse.json({ error: "investor metrics unavailable" }, { status: 500 });
  }
}