import { NextResponse } from "next/server";
import { db } from "../../../lib/db";
import { currentUser } from "../../../lib/auth";
import { strField, withProjectWriteLock } from "../../../lib/agent-api";
import { validatePageEdits, pageEditWrite, PAGE_FIELDS } from "../../../lib/page-edit";

// CF-S50 (docs/ops/PROJECT-PAGE-BLUEPRINT.md OWNER VIEW): the OWNER DOOR for
// page editing - the manual form's endpoint ('edits via manual form OR MCP
// verb update_page - both through the same validation', the row's own text).
// The gate sequence (the cancel/reassign-route family law): sign-in (401) ->
// slug (400 missing / 404 unknown) -> OWNER (403, NAMING the law - page
// editing is the owner's prerogative; the row's event text: 'owner <id>
// edited <field>') -> validation (422 errors-array, ONE SOURCE
// lib/page-edit.ts - the same laws the agent verb door imports) -> write
// under withProjectWriteLock.
//
// AGENT TOKENS NEVER AUTHENTICATE THIS DOOR: it reads the session only (the
// reassign precedent - no Bearer cfa_ path is read here at all), so the
// owner-human attribution (tokenId null, model 'owner-voice') is the only
// shape it can produce. The agent path is POST /api/agent/update-page (the
// beginAgentWrite gate chain) - both doors land in pageEditWrite, ONE
// SOURCE.
//
// NO hourly cap on this door (the reassign sibling carries one; page edits
// are low-frequency, idempotent field saves and the receipt stream - one
// append-only receipt per changed field - IS the record). The agent verb
// door carries the 60/hour token cap (agentHourlyPageEdits).
//
// NO TRANSITIONS: page edits write receipts (kind 'page') + field updates
// and nothing else - the milestone spine, the ledger and the receipts of
// other kinds are untouched (the row: "milestone/receipt/ledger NEVER
// editable from the dashboard" - the door's field allowlist IS the law:
// validatePageEdits refuses every other body key BY NAME).
export async function POST(req: Request) {
  const body = (await req.json().catch(() => ({}))) as Record<string, unknown>;
  const errors: Array<{ field: string; rule: string }> = [];
  const slug = strField(body, "slug", errors, { required: true, max: 200 });
  if (errors.length) return NextResponse.json({ errors }, { status: 422 });

  const user = (await currentUser()) as { id: string } | null;
  if (!user) {
    return NextResponse.json(
      {
        error:
          "Sign in to edit the project page - the owner action carries your attribution ('owner <id> edited <field>').",
      },
      { status: 401 }
    );
  }

  const p = db
    .prepare("SELECT id, owner_id, slug, cfq_id FROM projects WHERE slug = ?")
    .get(slug!) as { id: string; owner_id: string; slug: string; cfq_id: string } | undefined;
  if (!p) {
    return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  }
  if (p.owner_id !== user.id) {
    return NextResponse.json(
      {
        error:
          "Only the project owner can edit the project page (the owner's prerogative - the page is the project's public face; agents may not rewrite it on another's behalf).",
      },
      { status: 403 }
    );
  }

  // ONE SOURCE validation (lib/page-edit.ts) - the same laws the agent verb
  // door imports: the allowlist IS the negative law (milestone/receipt/
  // ledger fields refused BY NAME), the upload-rail path law for images,
  // the links cap + http(s) law.
  const validated = validatePageEdits(body);
  if (validated.errors.length) return NextResponse.json({ errors: validated.errors }, { status: 422 });
  const fields = Object.keys(validated.changes);
  if (fields.length === 0) {
    return NextResponse.json(
      { error: `No page fields provided (allowlist: ${PAGE_FIELDS.join(", ")}).` },
      { status: 400 }
    );
  }

  return withProjectWriteLock(p.id, () => {
    const res = pageEditWrite({
      projectId: p.id,
      cfqId: p.cfq_id,
      userId: user.id,
      agentName: null, // the owner-human path (the reassign sibling)
      tokenId: null, // NULL = human/system receipts law (the schema comment)
      changes: validated.changes,
    });
    // The raw receipt shape never reaches the client beyond ok/fields/edits/
    // receipt_ids (the output_hash/agent_error shape law - the reassign
    // sibling): the event text the row names rides the response.
    return NextResponse.json({
      ok: true,
      fields: res.fields,
      edits: res.events,
      receipt_ids: res.receiptIds,
    });
  });
}