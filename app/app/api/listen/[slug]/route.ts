import { NextResponse } from "next/server";
import { db } from "../../../../lib/db";
import { currentUser } from "../../../../lib/auth";
import { trayForProject, channelsForProject, ownerSignalsFor } from "../../../../lib/listening";

// CF-S28 step 1 (spec V3-17): the per-project listening payload - the tray
// (PROPOSE channel: every mark-'proposal' station on the spine, author +
// current state + author standing at query time), the RESPOND/FLAG channels
// (the CF-S29 spine grouped per milestone, thread order within), and the
// owner signal digest (flagged milestones + standing-weighted sentiment
// counts + top drafts; the AI sentiment summary is CF-S30's layer -
// labeled, never faked).
//
// Public read (the CF-S29 law: individual posts stay permanently readable
// by everyone - the owner and the public); pubproj visibility laws verbatim
// (the comments-route pattern): unknown/takedown-hidden 404, draft private
// to strangers.
type ProjectRow = {
  id: string; slug: string; name: string; status: string | null;
  hidden_at: string | null; owner_id: string | null;
};

function projectBySlug(slug: string): ProjectRow | undefined {
  return db
    .prepare("SELECT id, slug, name, status, hidden_at, owner_id FROM projects WHERE slug = ?")
    .get(slug) as ProjectRow | undefined;
}

async function visibleProject(slug: string): Promise<ProjectRow | undefined> {
  const p = projectBySlug(slug);
  if (!p || p.hidden_at) return undefined;
  if (p.status === "draft") {
    const user = (await currentUser()) as { id: string } | null;
    if (!user || p.owner_id !== user.id) return undefined;
  }
  return p;
}

export async function GET(req: Request, ctx: { params: Promise<{ slug: string }> }) {
  // cacheComponents law (the /api/session precedent): reading a request
  // header makes the handler per-request; no-store keeps it uncacheable -
  // the listening space is served at request time, never prerendered.
  void req.headers.get("cookie");
  const { slug } = await ctx.params;
  const project = await visibleProject(slug);
  if (!project) return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  // CF-S28 step 4: is_owner (server-computed from the session - the CANCEL
  // control is the owner's door, V3-17 'only owners cancel'). The route
  // already reads the cookie for the cacheComponents law; the payload stays
  // the ONE public read (the digest law is unchanged - it ships to everyone,
  // the owner's CANCEL door is gated at the WRITE route, never here).
  const user = (await currentUser()) as { id: string } | null;
  const isOwner = Boolean(user && project.owner_id === user.id);
  const tray = trayForProject(project.id, project.slug);
  const channels = channelsForProject(project.id, project.slug);
  const digest = ownerSignalsFor(project.id, project.slug, tray);
  return NextResponse.json(
    {
      ok: true,
      project: { slug: project.slug, name: project.name },
      is_owner: isOwner,
      tray,
      channels,
      digest,
    },
    { headers: { "cache-control": "no-store" } }
  );
}