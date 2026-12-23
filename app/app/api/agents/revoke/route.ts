import { NextResponse } from "next/server";
import { db } from "../../../../lib/db";
import { revokeAgentToken } from "../../../../lib/db";
import { currentUser } from "../../../../lib/auth";

// CF-S13 build step 1: revoke an agent token. The signer that minted it is the
// only one who can revoke it (spec §4: "you revoke it any time"). Rows are never
// deleted - revoked_at is the mark; the history stays auditable.
export async function POST(req: Request) {
  const user = await currentUser();
  if (!user) return NextResponse.json({ error: "Sign in first." }, { status: 401 });
  const body = await req.json().catch(() => ({})) as Record<string, unknown>;
  const tokenId = typeof body.tokenId === "string" ? body.tokenId.trim() : "";
  if (!tokenId) return NextResponse.json({ error: "tokenId is required." }, { status: 400 });

  const row = db.prepare("SELECT id, user_id, revoked_at FROM agent_tokens WHERE id = ?").get(tokenId) as
    { id: string; user_id: string; revoked_at: string | null } | undefined;
  if (!row) return NextResponse.json({ error: "Unknown token." }, { status: 404 });
  if (row.user_id !== (user as { id: string }).id) {
    return NextResponse.json({ error: "Only the signer that minted the token can revoke it." }, { status: 403 });
  }
  if (row.revoked_at) return NextResponse.json({ error: "Already revoked." }, { status: 409 });

  revokeAgentToken(tokenId, (user as { id: string }).id);
  return NextResponse.json({ ok: true });
}
