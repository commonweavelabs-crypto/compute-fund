import { NextResponse } from "next/server";
import { randomBytes, createHash } from "node:crypto";
import { db, newId, insertAgentToken, agentTokensForUser, activeAgentToken } from "../../../lib/db";
import { currentUser } from "../../../lib/auth";
// CF-S70 (B.3): the scope list is ONE SOURCE (lib/agent-scopes.ts) - the
// re-export keeps this route's public surface identical.
import { AGENT_SCOPES } from "../../../lib/agent-scopes";

export { AGENT_SCOPES };

// CF-S13 build step 1 (MCP spec §4, the token law): agent identity.
//   GET  /api/agents          - list the signer's tokens (metadata only; hashes never leave)
//   POST /api/agents          - mint {projectId, agentName, scopes[]} for the signer's OWN project
// Token shape: cfa_ + 32 hex chars (16 random bytes). The raw token is shown
// exactly once, in the mint response; only its SHA-256 hash is stored.
// Scopes default OFF: read is always on; propose/claim/close/note/ask_decision/update_page
// must be granted explicitly by the owner. One ACTIVE token per (project, agent).
// The scope list itself lives in lib/agent-scopes.ts (ONE SOURCE, CF-S70 B.3).

export async function GET() {
  const user = await currentUser();
  if (!user) return NextResponse.json({ error: "Sign in first." }, { status: 401 });
  const tokens = agentTokensForUser((user as { id: string }).id);
  return NextResponse.json({ tokens });
}

export async function POST(req: Request) {
  const user = await currentUser();
  if (!user) return NextResponse.json({ error: "Sign in first." }, { status: 401 });
  const body = await req.json().catch(() => ({})) as Record<string, unknown>;
  const projectId = typeof body.projectId === "string" ? body.projectId.trim() : "";
  const agentName = typeof body.agentName === "string" ? body.agentName.trim() : "";
  const scopesRaw = Array.isArray(body.scopes) ? body.scopes : [];

  if (!projectId) {
    return NextResponse.json({ error: "projectId is required." }, { status: 400 });
  }
  if (!agentName || agentName.length > 64) {
    return NextResponse.json({ error: "agentName is required (max 64 chars)." }, { status: 400 });
  }
  // Honest refusal, not a silent drop: an unknown scope name is a bug in the
  // caller, and silently ignoring it would hand out less than was asked for.
  const badScope = scopesRaw.find((s) => typeof s !== "string" || !(AGENT_SCOPES as readonly string[]).includes(s));
  if (badScope !== undefined) {
    return NextResponse.json({ error: `Unknown scope. Allowed: ${AGENT_SCOPES.join(", ")}.` }, { status: 400 });
  }

  const project = db.prepare("SELECT id, owner_id FROM projects WHERE id = ? OR slug = ?").get(projectId, projectId) as
    { id: string; owner_id: string } | undefined;
  if (!project) return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  // Ownership law (digest §6): only the project owner can mint an agent for it.
  if (project.owner_id !== (user as { id: string }).id) {
    return NextResponse.json({ error: "Only the project owner can mint an agent token for it." }, { status: 403 });
  }
  if (activeAgentToken(project.id, agentName)) {
    return NextResponse.json(
      { error: "An active token already exists for this agent on this project. Revoke it first, or pick another name." },
      { status: 409 },
    );
  }

  const raw = `cfa_${randomBytes(16).toString("hex")}`;
  insertAgentToken({
    id: newId("agt"),
    token_hash: createHash("sha256").update(raw).digest("hex"),
    user_id: (user as { id: string }).id,
    project_id: project.id,
    agent_name: agentName,
    scopes: JSON.stringify(scopesRaw),
  });
  // The raw token appears exactly once, in this response; only the hash is stored.
  return NextResponse.json({
    ok: true,
    token: raw,
    scopes: scopesRaw,
    note: "Shown once — store it now. Only its SHA-256 hash is kept; it is never shown again.",
  });
}
