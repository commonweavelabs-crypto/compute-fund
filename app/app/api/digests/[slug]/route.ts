import { NextResponse } from "next/server";
import { db } from "../../../../lib/db";
import { currentUser } from "../../../../lib/auth";
import { digestsForProject, digestViewOf } from "../../../../lib/digests";

// CF-S30 step 1 (spec V3-19): the digest READ surface - the per-project
// digest list. Public read (the V3-19 publish law: individual comments +
// published digests stay permanently readable by everyone); pubproj
// visibility laws verbatim (the comments-route pattern): unknown/takedown-
// hidden 404, draft private to strangers. The visibility law: anon/stranger
// see PUBLISHED digests ONLY (owner_first = the V3-19 'shown to the OWNER
// first ... no surprise-leak'); the owner sees all. is_owner server-computed.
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
  // the digest list is served at request time, never prerendered.
  void req.headers.get("cookie");
  const { slug } = await ctx.params;
  const project = await visibleProject(slug);
  if (!project) return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  const user = (await currentUser()) as { id: string } | null;
  const isOwner = Boolean(user && project.owner_id === user.id);
  const rows = digestsForProject(project.id, isOwner);
  return NextResponse.json(
    {
      ok: true,
      project: { slug: project.slug, name: project.name },
      is_owner: isOwner,
      digests: rows.map(digestViewOf),
      count: rows.length,
    },
    { headers: { "cache-control": "no-store" } }
  );
}

// The no-edit law (the family structural law): the digest list is read-only;
// a digest's lifecycle moves only through the publish door.
export async function PUT() {
  return NextResponse.json({ error: "Method not allowed." }, { status: 405 });
}
export async function DELETE() {
  return NextResponse.json({ error: "Method not allowed." }, { status: 405 });
}