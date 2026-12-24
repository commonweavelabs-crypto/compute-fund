import { NextResponse } from "next/server";
import { sponsorBySlug, publicViewOf } from "../../../../lib/sponsors";

// CF-S41 step 1: the public sponsor read - THE BADGE LAW (§4.1 verbatim):
// unverified org names render WITHOUT logo/badge and without attribution
// styling; contact/domain/proof_token are NEVER public. Dynamic law (the
// /api/home precedent): headers touched + no-store (cacheComponents: route
// segment configs are illegal in this repo). PUT/DELETE 405 (the family
// structural law - the read surface adds no write path).
export async function GET(req: Request, ctx: { params: Promise<{ slug: string }> }) {
  req.headers.get("user-agent"); // dynamic access (the investor-metrics precedent)
  const { slug } = await ctx.params;
  const s = sponsorBySlug(decodeURIComponent(slug));
  if (!s) return NextResponse.json({ error: "Unknown sponsor account." }, { status: 404 });
  return NextResponse.json({ sponsor: publicViewOf(s) }, { headers: { "Cache-Control": "no-store" } });
}

export async function PUT() {
  return NextResponse.json({ error: "Method not allowed." }, { status: 405 });
}
export async function DELETE() {
  return NextResponse.json({ error: "Method not allowed." }, { status: 405 });
}