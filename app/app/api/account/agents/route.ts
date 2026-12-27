import { NextResponse } from "next/server";
import { randomBytes, createHash } from "node:crypto";
import { db, newId, insertAgentToken, activeAgentTokenForPair, agentTokensForUser } from "../../../../lib/db";
import { currentUser } from "../../../../lib/auth";
// CF-S70 (B.3): the scope list is ONE SOURCE (lib/agent-scopes.ts); the
// alias keeps this route's local name (usage sites untouched).
import { AGENT_SCOPES as WRITE_SCOPES } from "../../../../lib/agent-scopes";

// CF-S13 step 1 (docs/SPECS/MCP-SPEC-COMPUTE-FUND.md section 4 token law +
// section 8 build order): agent tokens are the ID badges an owner's agents
// carry. Laws baked in here:
// - MINTING IS OWNER-ONLY (same law as the gateway virtual key: "Only the
//   project owner can issue its key") - a token grants write access to the
//   project, so no admin path; ownership is checked at the route.
// - STORE-AT-MINT: the raw token (cfa_ + 32 bytes hex) appears exactly once,
//   in the mint response; only its SHA-256 hash is stored (virtual_keys law).
// - SCOPES DEFAULT OFF: read is always on; write scopes (propose/claim/close/
//   note/ask_decision/update_page) are opt-in per token. CF-S35 step 3 adds
//   ask_decision (the agent-stall verb - spec V3-24); CF-S50 adds update_page
//   (the page-editing verb - PROJECT-PAGE-BLUEPRINT owner view).
// - ONE ACTIVE TOKEN PER (PROJECT, AGENT): 409 while one is active; a revoked
//   token frees the pair (the row stays as history - never deleted).
// - Receipts spine: step 2's write verbs (propose/claim/close/note) carry the
//   append-only receipt + event rows. Credential issuance follows the
//   virtual_keys precedent (no compute receipt - the receipts table is the
//   compute spine: model/tokens/cost are NOT NULL there).
// The write-scope list itself lives in lib/agent-scopes.ts (ONE SOURCE,
// CF-S70 B.3) - imported above as WRITE_SCOPES.

export async function GET() {
  const user = await currentUser();
  if (!user) return NextResponse.json({ error: "Sign in first." }, { status: 401 });
  const uid = (user as { id: string }).id;
  // The mint form needs the owner's project list; the list never carries a
  // raw token or a full hash (only an 8-hex fingerprint).
  const projects = db.prepare(
    "SELECT id, cfq_id, slug, name, status FROM projects WHERE owner_id = ? ORDER BY created_at DESC").all(uid);
  const tokens = agentTokensForUser(uid);
  return NextResponse.json({ projects, tokens });
}

export async function POST(req: Request) {
  const user = await currentUser();
  if (!user) return NextResponse.json({ error: "Sign in first." }, { status: 401 });
  const uid = (user as { id: string }).id;
  const body = (await req.json().catch(() => ({}))) as Record<string, unknown>;

  const slug = typeof body.slug === "string" ? body.slug.trim() : "";
  if (!slug) return NextResponse.json({ error: "Missing slug." }, { status: 400 });
  const p = db.prepare("SELECT id, owner_id FROM projects WHERE slug = ?").get(slug) as
    { id: string; owner_id: string } | undefined;
  if (!p) return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  if (p.owner_id !== uid)
    return NextResponse.json(
      { error: "Only the project owner can mint an agent token for it." },
      { status: 403 }
    );

  const agentName = typeof body.agent_name === "string" ? body.agent_name.trim() : "";
  const errors: Array<{ field: string; rule: string }> = [];
  if (!agentName)
    errors.push({ field: "agent_name", rule: "required: the agent's name (one active token per project + agent)" });
  else if (agentName.length > 64)
    errors.push({ field: "agent_name", rule: "64 characters max" });

  // Scopes default OFF: an omitted scopes field = a read-only agent.
  let scopes: string[] = [];
  const scopesRaw = body.scopes;
  if (scopesRaw !== undefined) {
    if (!Array.isArray(scopesRaw)) {
      errors.push({ field: "scopes", rule: "must be an array of write scopes" });
    } else {
      for (const s of scopesRaw) {
        if (typeof s !== "string" || !(WRITE_SCOPES as readonly string[]).includes(s))
          errors.push({ field: "scopes", rule: `unknown scope ${JSON.stringify(s)}; allowed: ${WRITE_SCOPES.join(", ")}` });
        else if (!scopes.includes(s)) scopes.push(s);
      }
    }
  }
  if (errors.length) return NextResponse.json({ errors }, { status: 422 });

  if (activeAgentTokenForPair(p.id, agentName))
    return NextResponse.json(
      { error: `An active token already exists for ${agentName} on this project. Revoke it first - one active token per project + agent.` },
      { status: 409 }
    );

  const raw = `cfa_${randomBytes(32).toString("hex")}`;
  const id = newId("agt");
  insertAgentToken({
    id,
    token_hash: createHash("sha256").update(raw).digest("hex"),
    user_id: uid,
    project_id: p.id,
    agent_name: agentName,
    scopes: JSON.stringify(scopes),
  });
  // Raw token appears exactly once, in this response; only its hash is stored.
  return NextResponse.json({
    ok: true, id, token: raw, scopes,
    note: "Store it now. It is not shown again.",
  });
}