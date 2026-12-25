import { NextResponse } from "next/server";
import { mintFailureAnalysis, projectBySlug } from "../../../lib/db";
import { currentUser } from "../../../lib/auth";

// P2-09 FAILURE-ANALYSIS receipts (POSITIONING-ACTIONS A3): a falsified milestone
// mints a PUBLIC failure-analysis receipt — what was attempted, what the check
// found. Nobody in open-source funding does this: the platform's answer to
// falsification is a published analysis, not a quiet deletion.
//
// Minting law: the project's owner OR a platform admin (same role gate as
// /api/admin/takedown). The falsified_by observation is COPIED from the
// project's CFQ field of record — never body-supplied; a receipt must quote the
// original falsifier. The CFQ field-7 no-hedging law applies to `found`: a
// falsified claim gets a plain finding.
// Append-only law (schema header): no PATCH/DELETE here — Next 405s them.
export async function POST(req: Request) {
  const user = await currentUser();
  if (!user) return NextResponse.json({ error: "Sign in first." }, { status: 401 });
  const uid = (user as { id: string }).id;
  const role = (user as { role?: string }).role;
  const body = (await req.json().catch(() => ({}))) as Record<string, unknown>;

  const slug = typeof body.slug === "string" ? body.slug.trim() : "";
  if (!slug) return NextResponse.json({ error: "Missing slug." }, { status: 400 });
  const p = projectBySlug(slug) as
    { id: string; cfq_id: string; owner_id: string; falsified_by: string } | undefined;
  if (!p) return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  if (p.owner_id !== uid && role !== "admin")
    return NextResponse.json(
      { error: "Only the project owner or a platform admin can mint a failure analysis." },
      { status: 403 }
    );

  const attempted = typeof body.attempted === "string" ? body.attempted.trim() : "";
  const found = typeof body.found === "string" ? body.found.trim() : "";
  const milestone = typeof body.milestone === "string" && body.milestone.trim() ? body.milestone.trim() : null;
  const aftermath = typeof body.aftermath === "string" && body.aftermath.trim() ? body.aftermath.trim() : null;

  const errors: Array<{ field: string; rule: string }> = [];
  if (!attempted) errors.push({ field: "attempted", rule: "required: what was attempted" });
  if (!found) errors.push({ field: "found", rule: "required: what the check found" });
  else if (/\b(maybe|probably|unlikely|i think|unknown)\b/i.test(found))
    // CFQ field-7 law applied to the finding: state what the check found
    // plainly; a hedged finding is not a failure analysis.
    errors.push({ field: "found", rule: "state what the check found plainly; a hedged finding is not a failure analysis" });
  if (errors.length) return NextResponse.json({ errors }, { status: 422 });

  const id = mintFailureAnalysis({
    project_id: p.id, cfq_id: p.cfq_id, milestone,
    attempted, found, falsified_by: p.falsified_by,
    aftermath, author_id: uid,
  });
  return NextResponse.json({ ok: true, id });
}