import { NextResponse } from "next/server";
import { db, newId, insertReceipt } from "../../../../../lib/db";
import { requireAdmin } from "../../../../../lib/admin";

// CF-S15 step 2: the ADMIN revoke door (the spec: the tokens overview
// carries revoke - "owner does not need it, but visibility does"). The
// owner-only door (/api/agents/revoke, CF-S13) stays UNTOUCHED; this door
// is the platform-abuse lane: an admin revokes ANY active token. Rows are
// never deleted - revoked_at is the mark (the CF-S13 law). Every admin
// action mints an audit receipt on the append-only spine (the takedown-
// receipt pattern: the actor id rides output_hash; on mint failure the
// stamp reverts - a revoked state without its receipt is not valid).
export async function POST(req: Request) {
  const gate = await requireAdmin();
  if ("error" in gate) return NextResponse.json({ error: gate.error }, { status: gate.status });
  const admin = gate.user;

  const body = (await req.json().catch(() => ({}))) as { tokenId?: unknown };
  const tokenId = typeof body.tokenId === "string" ? body.tokenId.trim() : "";
  if (!tokenId) return NextResponse.json({ error: "tokenId is required." }, { status: 400 });

  const row = db.prepare("SELECT id, revoked_at, project_id FROM agent_tokens WHERE id = ?").get(tokenId) as
    { id: string; revoked_at: string | null; project_id: string } | undefined;
  if (!row) return NextResponse.json({ error: "Unknown token." }, { status: 404 });
  if (row.revoked_at) return NextResponse.json({ error: "Already revoked." }, { status: 409 });

  const res = db.prepare(
    "UPDATE agent_tokens SET revoked_at = datetime('now') WHERE id = ? AND revoked_at IS NULL"
  ).run(tokenId) as { changes: number };
  if (res.changes === 0) return NextResponse.json({ error: "Already revoked." }, { status: 409 });

  const proj = db.prepare("SELECT cfq_id FROM projects WHERE id = ?").get(row.project_id) as
    { cfq_id: string } | undefined;
  const receiptId = newId("rcp");
  try {
    insertReceipt({
      id: receiptId,
      project_id: row.project_id,
      cfq_id: proj?.cfq_id ?? "unlinked",
      ts: new Date().toISOString(),
      model: "platform",
      kind: "admin_revoke",
      tokens_in: 0,
      tokens_out: 0,
      cost_usd: 0,
      outcome: "success",
      output_hash: `admin-revoke:${tokenId}:${admin.id}`,
    });
  } catch {
    db.prepare("UPDATE agent_tokens SET revoked_at = NULL WHERE id = ?").run(tokenId);
    return NextResponse.json(
      { error: "Revoke failed - the audit receipt did not mint (the audit law)." },
      { status: 500 }
    );
  }
  return NextResponse.json({ ok: true, receipt_id: receiptId });
}