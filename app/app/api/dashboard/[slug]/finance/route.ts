import { NextResponse } from "next/server";
import { currentUser } from "../../../../../lib/auth";
import { financeFor } from "../../../../../lib/creator-finance";

// CF-S68 (spec GATEWAY-BROKER.md secs 5/7): the CREATOR dashboard's money lane
// read door - the burn-vs-proof numbers + budget buckets + metering + key
// metadata + the agent id per row (CF-S84), read from the REAL spines through
// lib/creator-finance (the aggregator; no number is computed here).
//
// OWNER LAW (the /api/dashboard/<slug> family): anonymous = 401; unknown OR
// stranger = 404 - existence is never confirmed to a non-owner. The top-up
// itself stays the shipped CF-S65 door (POST /api/budget/topup) - the
// dashboard card calls it; nothing double-gates it here.
const noStore = { "cache-control": "no-store" };

export async function GET(_req: Request, ctx: { params: Promise<{ slug: string }> }) {
  const user = (await currentUser()) as { id: string } | null;
  if (!user) {
    return NextResponse.json({ error: "Sign in to see your dashboard." }, { status: 401, headers: noStore });
  }
  const { slug } = await ctx.params;
  const view = financeFor(user.id, slug);
  if (!view) {
    return NextResponse.json({ error: "Unknown project." }, { status: 404, headers: noStore });
  }
  return NextResponse.json({ ok: true, ...view }, { headers: noStore });
}
