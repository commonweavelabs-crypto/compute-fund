import { NextResponse } from "next/server";
import { currentUser } from "../../../../lib/auth";
import { insightFor } from "../../../../lib/dashboard";

// CF-S32 step 1 (spec V3-21): the per-project insight view - engagement feed
// with weights (the CF-S29 spine via lib/comments ONE SOURCE), funding status
// (CF-S24 projectFundState), and the honest-absence slots: the per-milestone
// AI digest waits on CF-S30, the endorsed-drafts tray waits on CF-S28.
//
// Owner law (the revoke-route precedent): unknown project OR stranger = 404 -
// existence is never confirmed to a non-owner.
export async function GET(_req: Request, ctx: { params: Promise<{ slug: string }> }) {
  const user = (await currentUser()) as { id: string } | null;
  if (!user) {
    return NextResponse.json({ error: "Sign in to see your dashboard." }, { status: 401 });
  }
  const { slug } = await ctx.params;
  const view = insightFor(user.id, slug);
  if (!view) {
    return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  }
  return NextResponse.json({ ok: true, ...view });
}