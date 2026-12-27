// CF-S66 (spec: docs/SPECS/GATEWAY-BROKER.md sec 5-6): the cost-estimation
// engine's open read door. Public, aggregates-only (the D5 aggregates law: no
// project identity, no user identity in the payload - nothing project-shaped
// exists here by construction). The billing basis is the mirrored table of
// provider published rates + capture dates (sec 3.1); the suggestion basis is
// the metered receipts corpus (sec 5) with the honest default-split fallback
// when the corpus is thin.
import { NextResponse } from "next/server";
import {
  PROVIDER_RATES, RATE_CAPTURE, RESYNC_LAW, suggestedSplit, kindMedians, expectedCost, METERED_KINDS,
} from "../../../lib/cost-estimates";

const noStore = { "cache-control": "no-store" };

export async function GET(req: Request) {
  const url = new URL(req.url);
  const num = (name: string): number | undefined => {
    const raw = url.searchParams.get(name);
    if (raw === null || raw.trim() === "") return undefined;
    const n = Number(raw);
    return Number.isFinite(n) ? n : undefined;
  };
  const projectId = url.searchParams.get("project");
  const windowDays = num("window_days") ?? 90;
  const kind = url.searchParams.get("kind");
  const model = url.searchParams.get("model");
  const tokensIn = num("tokens_in");
  const tokensOut = num("tokens_out");

  const payload: Record<string, unknown> = {
    about: "Cost estimation for computefund.dev milestones: a small mirrored table of provider PUBLISHED rates (capture date stamped per entry, quarterly re-sync - GATEWAY-BROKER.md 3.1), plus suggested budget splits and expected costs derived from the metered receipts corpus (sec 5). Aggregates only - no project or user identity is recorded here (D5 aggregates law). Estimates for planning, never mandates: the split is the creator's.",
    billing_basis: {
      basis: "mirror_provider_published_rates (GATEWAY-BROKER.md 3.1, DECIDED 2026-12-28)",
      capture_date: RATE_CAPTURE,
      resync: RESYNC_LAW,
      pricing_table: PROVIDER_RATES,
    },
    suggested_split: suggestedSplit({ projectId, windowDays }),
    kind_medians: kindMedians({ projectId, windowDays }),
    metered_kinds: METERED_KINDS,
  };
  if (kind && (model || (tokensIn !== undefined || tokensOut !== undefined))) {
    payload.expected_cost = expectedCost({
      kind, model, tokensIn, tokensOut, projectId, windowDays,
    });
  }
  return NextResponse.json(payload, { headers: noStore });
}
