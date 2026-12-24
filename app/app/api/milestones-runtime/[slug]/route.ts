import { NextResponse } from "next/server";
import { db, milestoneRuntimeStamps } from "../../../../lib/db";
import { currentUser } from "../../../../lib/auth";

// CF-S34: public, read-only per-station RUN TIME + TOKEN stamps - the shared
// source for the milestone cards, the map rich-card panel (merge wave) and the
// future milestone full page (CF-S31). RUN TIME = the claim->close wall clock
// from the transitions spine (automatic - agents never self-report runtime);
// TOKENS = ONE SOURCE (the CF-S24 receipts rollup, never a second
// implementation). Served at request time (dynamic law). Unknown /
// takedown-hidden projects 404 (the pubproj law); drafts are private to
// strangers (the pubproj draft law) - the same gates as /api/milestones-spend.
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
  const stations = milestoneRuntimeStamps(String(project.id));
  return NextResponse.json({ slug: project.slug, stations, updated_at: new Date().toISOString() });
}