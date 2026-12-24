import { NextResponse } from "next/server";
import { db } from "../../../../lib/db";
import { currentUser } from "../../../../lib/auth";
import { opsRailForProject, opsRailViewOf, sponsorSupportView } from "../../../../lib/opsrail";

// CF-S33 step 1 (V3-22, the self-funding answer): the OPERATIONS rail READ
// surface - the platform's own service runs on the project's ops line, shown
// to everyone (the V3-22 law: 'Both public' - the rail is platform service
// truth; no owner view needed, the burn is the platform's to show). pubproj
// visibility laws verbatim (the digests-route pattern): unknown/takedown-
// hidden 404, draft private to strangers. Honest absence: a project with no
// service runs serves zero totals + an empty list (never invented). The
// WRITE law (recordServiceRun) is lib-level - no HTTP write door in step 1
// (service runners are trusted server code; agents never self-report
// platform compute - the CF-S34 law).
//
// CF-S43 step 1 ADDITIVE: a top-level sponsor_support block (the SPONSOR
// SPOTLIGHT, spec §4.4 + §3: 'Platform decisions (ops rail) disclose sponsor
// support on the OPS page'). The block rides EVERY slug additively - the rail
// is platform truth ('Both public', V3-22) and gifts are platform-level
// records; the §3 disclosure lives on the OPS page through the existing
// mount gate (unchanged). The rail field contract is byte-stable (the s33s2
// regression proves it). Gifts render through the badge-law ONE SOURCE
// (publicViewOf via lib/opsrail.ts); zero gifts = honest absence, never
// invented. The gift WRITE law is lib-level (recordSponsorGift) - no HTTP
// write door; a wrong record is corrected by a NEW gift, never an edit.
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
  // the ops line is served at request time, never prerendered.
  void req.headers.get("cookie");
  const { slug } = await ctx.params;
  const project = await visibleProject(slug);
  if (!project) return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  const rail = opsRailForProject(project.id);
  return NextResponse.json(
    {
      ok: true,
      project: { slug: project.slug, name: project.name },
      rail: {
        runs: rail.runs.map(opsRailViewOf),
        totals: rail.totals,
        by_kind: rail.by_kind,
      },
      count: rail.runs.length,
      sponsor_support: sponsorSupportView(),
    },
    { headers: { "cache-control": "no-store" } }
  );
}

// The no-edit law (the family structural law + the V3-22 insert-only rail):
// the ops line is read-only over HTTP; a run is recorded by the platform's
// own compute path (lib-level), never by a request. A wrong record is
// corrected by a NEW run, never an edit. CF-S43: the same law covers sponsor
// gifts - recorded by trusted platform code (recordSponsorGift), never by a
// request; a wrong gift is corrected by a NEW gift, never an edit.
export async function POST() {
  return NextResponse.json({ error: "Method not allowed." }, { status: 405 });
}
export async function PUT() {
  return NextResponse.json({ error: "Method not allowed." }, { status: 405 });
}
export async function DELETE() {
  return NextResponse.json({ error: "Method not allowed." }, { status: 405 });
}