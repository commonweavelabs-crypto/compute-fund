import { NextResponse } from "next/server";
import { milestonesFor } from "../../../../lib/milestones";

// Public, read-only: a project's milestone cards, read from its ledger file.
export async function GET(_req: Request, ctx: { params: Promise<{ slug: string }> }) {
  const { slug } = await ctx.params;
  const m = milestonesFor(slug);
  if (!m) return NextResponse.json({ source: null, rows: [] });
  return NextResponse.json({ source: m.source, rows: m.rows });
}
