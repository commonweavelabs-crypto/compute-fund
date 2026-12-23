import { NextResponse } from "next/server";
import { db, milestoneSpendRollup } from "../../../../lib/db";
import { currentUser } from "../../../../lib/auth";

// CF-S24: public, read-only per-milestone spend rollup - ONE SOURCE for the
// spend numbers: the same receipts spine the project-page cards stamp and the
// map rich-card COST field will consume (merge wave). Served at request time
// (dynamic law). Unknown / takedown-hidden projects 404 (the pubproj law);
// drafts are private to strangers (the pubproj draft law).
export async function GET(_req: Request, ctx: { params: Promise<{ slug: string }> }) {
  const { slug } = await ctx.params;
  const project = db.prepare("SELECT id, slug, status, hidden_at FROM projects WHERE slug = ?").get(slug) as
    { id: string; slug: string; status: string | null; hidden_at: string | null } | undefined;
  if (!project) return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  if (project.hidden_at) return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  if (project.status === "draft") {
    const user = await currentUser();
    const owner = db.prepare("SELECT owner_id FROM projects WHERE slug = ?").get(slug) as { owner_id: string } | undefined;
    if (!user || !owner || (user as { id: string }).id !== owner.owner_id) {
      return NextResponse.json({ error: "Unknown project." }, { status: 404 });
    }
  }
  const spend = milestoneSpendRollup(String(project.id));
  return NextResponse.json({ slug: project.slug, spend });
}