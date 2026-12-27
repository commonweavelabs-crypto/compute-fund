import { NextResponse } from "next/server";
import { beginAgentWrite, withProjectWriteLock } from "../../../../lib/agent-api";
import { validatePageEdits, pageEditWrite, PAGE_FIELDS } from "../../../../lib/page-edit";

// CF-S50 (docs/ops/PROJECT-PAGE-BLUEPRINT.md OWNER VIEW): the AGENT VERB
// door - the MCP verb 'update_page' in REST clothing (the row: "edits via
// manual form OR MCP verb 'update_page' - both through the same
// validation"). The gate sequence is the beginAgentWrite chain, ONE place:
// honeypot -> auth (401) -> slug (400/404) -> token/project match (403) ->
// scope 'update_page' (403, default-OFF at mint) -> verified-owner (403 -
// page editing is the owner's prerogative; the row's event text: 'owner
// <id> edited <field>') -> rate (429, agentHourlyPageEdits - page edits
// write no transition, so the page receipts ARE the counted stream) ->
// validation (422 errors-array, ONE SOURCE lib/page-edit.ts - the SAME laws
// the owner door POST /api/project-page imports) -> write under
// withProjectWriteLock.
//
// NO TRANSITIONS + NO EVENTS ROW: pageEditWrite lands one append-only
// receipt (kind 'page', output_hash 'page:<field>', milestone_id NULL) per
// changed field in ONE transaction. The events CHECK law is milestone kinds
// (the CF-S35 interpretation (b): non-milestone writes stamp receipts
// ONLY) - the events table is untouched, no CHECK rebuild. The agent
// path's attribution is honest: the token's user id (the minter = the
// owner) + the agent name ('... via agent <name>').
export async function POST(req: Request) {
  const gate = await beginAgentWrite(req, "update_page");
  if (!gate.ok) return gate.res;
  const { auth, project, body } = gate.ctx;

  const validated = validatePageEdits(body);
  if (validated.errors.length) return NextResponse.json({ errors: validated.errors }, { status: 422 });
  const fields = Object.keys(validated.changes);
  if (fields.length === 0) {
    return NextResponse.json(
      { error: `No page fields provided (allowlist: ${PAGE_FIELDS.join(", ")}).` },
      { status: 400 }
    );
  }

  return withProjectWriteLock(project.id, () => {
    const res = pageEditWrite({
      projectId: project.id,
      cfqId: project.cfq_id,
      userId: auth.userId,
      agentName: auth.agentName,
      tokenId: auth.tokenId, // the agent path always carries its token
      changes: validated.changes,
    });
    return NextResponse.json({
      ok: true,
      fields: res.fields,
      edits: res.events,
      receipt_ids: res.receiptIds,
    });
  });
}