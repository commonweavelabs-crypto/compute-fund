// CF-S42 step 1: the public share-panels endpoint (SPONSOR-LEDGER-SPEC.md
// §4.3 + §1.2): MODEL SHARE + DONOR SHARE for one project, public, read-only,
// served at request time (the standing dynamic law - §4.3's 'cached' reads as
// the dynamic law, interpretation of record in the ledger claim). The pubproj
// laws are verbatim from /api/milestones-runtime: unknown / takedown-hidden
// projects 404; drafts are private to strangers. No auth (public display
// data). THE ONE SOURCE is lib/share-panels.ts - this route never computes a
// share (the modular law: the route fronts the lib, never a second
// implementation).
import { NextResponse } from "next/server";
import { db } from "../../../../lib/db";
import { currentUser } from "../../../../lib/auth";
import { projectSharesFor } from "../../../../lib/share-panels";

export async function GET(req: Request, ctx: { params: Promise<{ slug: string }> }) {
  const { slug } = await ctx.params;
  const project = db
    .prepare("SELECT id, slug, status, hidden_at FROM projects WHERE slug = ?")
    .get(slug) as
    | { id: string; slug: string; status: string | null; hidden_at: string | null }
    | undefined;
  if (!project) return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  if (project.hidden_at) return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  if (project.status === "draft") {
    const user = await currentUser();
    const owner = db
      .prepare("SELECT owner_id FROM projects WHERE slug = ?")
      .get(slug) as { owner_id: string } | undefined;
    if (!user || !owner || (user as { id: string }).id !== owner.owner_id) {
      return NextResponse.json({ error: "Unknown project." }, { status: 404 });
    }
  }
  const url = new URL(req.url);
  const shares = projectSharesFor(String(project.id), url.searchParams.get("days"));
  return NextResponse.json({
    slug: project.slug,
    window_days: shares.window_days,
    model_share: shares.model_share,
    donor_share: shares.donor_share,
    updated_at: new Date().toISOString(),
  });
}

// PUT/DELETE 405 (the sponsors/[slug] family precedent - the endpoint is
// read-only by law; the insert-only spine is never touched from here).
export async function PUT() {
  return NextResponse.json({ error: "Method not allowed." }, { status: 405 });
}

export async function DELETE() {
  return NextResponse.json({ error: "Method not allowed." }, { status: 405 });
}
