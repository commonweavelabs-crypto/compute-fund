import { NextResponse } from "next/server";
import { db } from "../../../../../lib/db";
import { currentUser } from "../../../../../lib/auth";
import { agentsForProject } from "../../../../../lib/agent-registry";

// CF-S48 step 1 (spec V3-28 item 1): the REGISTRATION PANEL feed - the
// project's registered agent badges (id, name, scopes, created, last_used,
// revoked mark) + the project id the mint form needs. Owner law (the
// /api/dashboard/[slug] precedent): sign-in 401; unknown project OR stranger
// = 404 - existence is never confirmed to a non-owner. The mint + revoke
// controls ride the SAME spine (POST /api/agents + POST /api/agents/revoke -
// untouched, reused; the spec's "same spine = the CF-S41 mint endpoint"
// law). Metadata only: token_hash is NEVER selected out of agent_tokens
// (the store-at-mint law on the read side, the agentTokensForUser law); the
// raw cfa_ token exists exactly once - in its mint response.
export async function GET(_req: Request, ctx: { params: Promise<{ slug: string }> }) {
  const user = (await currentUser()) as { id: string } | null;
  if (!user) {
    return NextResponse.json(
      { error: "Sign in to see your project's registered agents." },
      { status: 401 }
    );
  }
  const { slug } = await ctx.params;
  const p = db
    .prepare("SELECT id, owner_id, slug, name FROM projects WHERE slug = ?")
    .get(slug) as { id: string; owner_id: string; slug: string; name: string } | undefined;
  if (!p || p.owner_id !== user.id) {
    return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  }
  return NextResponse.json({
    ok: true,
    project: { id: p.id, slug: p.slug, name: p.name },
    agents: agentsForProject(p.id),
  });
}