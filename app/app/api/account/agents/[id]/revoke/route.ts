import { NextResponse } from "next/server";
import { revokeAgentToken } from "../../../../../../lib/db";
import { currentUser } from "../../../../../../lib/auth";

// CF-S13 step 1, token law (MCP spec section 4): the owner revokes an agent's
// badge any time. Ownership is checked at the route (id + the caller's user id:
// another user's token is simply "unknown" - 404, never a confirmation that
// the token exists). Revocation sets revoked_at; the row is history, never
// deleted - a revoked token frees the (project, agent) pair for a fresh mint.
type Ctx = { params: Promise<{ id: string }> };

export async function POST(_req: Request, ctx: Ctx) {
  const user = await currentUser();
  if (!user) return NextResponse.json({ error: "Sign in first." }, { status: 401 });
  const { id } = await ctx.params;
  const uid = (user as { id: string }).id;
  const res = revokeAgentToken(id, uid);
  if (!res.ok) return NextResponse.json({ error: res.reason }, { status: res.status });
  return NextResponse.json({ ok: true });
}