import { NextResponse } from "next/server";
import { db, agentWritesForToken } from "../../../../../../lib/db";
import { currentUser } from "../../../../../../lib/auth";

// CF-S13 step 4 (MCP spec section 6): the owner-only agent log - "per-token
// history of every write with receipt ids". The receipts spine IS the audit
// trail (every agent write carries a receipts row, kind 'milestone', with the
// token id + the verb/milestone in output_hash); lib/db.agentWritesForToken
// parses it and joins the milestone titles. Ownership at the route (the
// revoke route's law: another user's token is simply "unknown" - 404, never
// a confirmation that the token exists). READ-only: no mutation here.
type Ctx = { params: Promise<{ id: string }> };

export async function GET(_req: Request, ctx: Ctx) {
  const user = await currentUser();
  if (!user) return NextResponse.json({ error: "Sign in first." }, { status: 401 });
  const { id } = await ctx.params;
  const uid = (user as { id: string }).id;
  const token = db.prepare(
    `SELECT t.id, t.agent_name, t.scopes, t.created_at, t.last_used_at, t.revoked_at,
            substr(t.token_hash, 1, 8) AS hash_fp, p.slug AS project_slug, p.name AS project_name
     FROM agent_tokens t JOIN projects p ON p.id = t.project_id
     WHERE t.id = ? AND t.user_id = ?`
  ).get(id, uid) as Record<string, unknown> | undefined;
  if (!token) return NextResponse.json({ error: "Unknown token." }, { status: 404 });
  // Garbled scopes degrade to read-only, never a 500 (the list route's law).
  let scopes: string[] = [];
  try {
    const v = JSON.parse(String(token.scopes ?? "[]"));
    if (Array.isArray(v)) scopes = v.filter((s): s is string => typeof s === "string");
  } catch { /* keep the empty default */ }
  return NextResponse.json({
    ok: true,
    token: { ...token, scopes },
    writes: agentWritesForToken(id),
  });
}