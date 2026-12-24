import { NextResponse } from "next/server";
import { db } from "../../../../lib/db";
import { currentUser } from "../../../../lib/auth";
import { withProjectWriteLock } from "../../../../lib/agent-api";
import { publishDigest } from "../../../../lib/digests";

// CF-S30 step 1 (spec V3-19): the OWNER-PUBLISH door - "shown to the OWNER
// first ... and, once the owner has read it, published at the top of the
// comment stack for everyone (creator-approved transparency, no surprise-
// leak)". The cancel-family gate sequence ADAPTED: honeypot -> sign-in (401,
// attribution) -> slug (400/404) -> OWNER GATE 404 'Unknown project.' for
// unknown/hidden/STRANGER (RECORDED INTERPRETATION: the manage-route
// existence-never-confirmed law, NOT the cancel 403-NAMING - digests are
// owner-first private artifacts; a stranger learns nothing; V3-19 no-
// surprise-leak) -> digest_id required (400) -> unknown/foreign digest 404
// (existence never confirmed) -> already-published 409 NAMING -> 20/hour
// rate counted FROM THE DIGEST SPINE (the cancel sibling precedent; no
// counter table) -> write under withProjectWriteLock (the state re-check
// rides the same serialized window). PUT/DELETE 405.
type ProjectRow = {
  id: string; slug: string; name: string; status: string | null;
  hidden_at: string | null; owner_id: string | null;
};

function projectBySlug(slug: string): ProjectRow | undefined {
  return db
    .prepare("SELECT id, slug, name, status, hidden_at, owner_id FROM projects WHERE slug = ?")
    .get(slug) as ProjectRow | undefined;
}

const MAX_PUBLISHES_PER_HOUR = 20;

export async function POST(req: Request) {
  const body = (await req.json().catch(() => ({}))) as {
    project_slug?: string; digest_id?: string; email?: string;
  };
  // Honeypot first (the CF-S29 comments-route precedent: bots fill the
  // email field).
  if (body.email && typeof body.email === "string" && body.email.includes("http")) {
    return NextResponse.json({ error: "Bad submission." }, { status: 400 });
  }
  // Sign-in law: the owner action carries attribution.
  const user = (await currentUser()) as { id: string } | null;
  if (!user) {
    return NextResponse.json(
      { error: "Sign in to publish - the digest carries your attribution (owner-first until you approve; V3-19)." },
      { status: 401 }
    );
  }
  const slug = (body.project_slug ?? "").trim();
  if (!slug) {
    return NextResponse.json({ error: "project_slug is required." }, { status: 400 });
  }
  const project = projectBySlug(slug);
  // OWNER GATE: existence never confirmed (the manage-route law - digests are
  // owner-first private artifacts; a stranger learns nothing, V3-19 no-
  // surprise-leak). The owner may publish on their own draft project too.
  if (!project || project.hidden_at || project.owner_id !== user.id) {
    return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  }
  const digestId = (body.digest_id ?? "").trim();
  if (!digestId) {
    return NextResponse.json({ error: "digest_id is required." }, { status: 400 });
  }
  // The target law: unknown/foreign digest = existence never confirmed.
  const digest = db
    .prepare("SELECT id, project_id, status FROM milestone_digests WHERE id = ?")
    .get(digestId) as { id: string; project_id: string; status: string } | undefined;
  if (!digest || digest.project_id !== project.id) {
    return NextResponse.json({ error: "Unknown digest - it is not on this project." }, { status: 404 });
  }
  // Already-published: 409 NAMING the owner-approval law.
  if (digest.status !== "owner_first") {
    return NextResponse.json(
      { error: "This digest is already published - the V3-19 owner-approval law lets each digest publish once (a correction is a NEW digest row)." },
      { status: 409 }
    );
  }
  // Rate limit: 20 publishes per hour per project-owner - counted FROM THE
  // DIGEST SPINE (the cancel sibling precedent; no counter table to drift).
  const cutoff = new Date(Date.now() - 3600 * 1000).toISOString();
  const rate = db
    .prepare(
      `SELECT COUNT(*) AS n FROM milestone_digests
       WHERE project_id = ? AND published_by = ? AND published_at >= ?`
    )
    .get(project.id, user.id, cutoff) as { n: number };
  if (rate.n >= MAX_PUBLISHES_PER_HOUR) {
    return NextResponse.json({ error: "Slow down - try again in a bit." }, { status: 429 });
  }
  // The write: state re-check rides the same serialized window (the cancel
  // sibling precedent - the endorse duplicate law).
  return withProjectWriteLock(project.id, () => {
    try {
      const { receiptId, digest: published } = publishDigest({
        digestId, projectId: project.id, userId: user.id,
      });
      return NextResponse.json(
        {
          ok: true,
          receipt_id: receiptId,
          digest_id: published.id,
          status: published.status,
          published_at: published.published_at,
        },
        { headers: { "cache-control": "no-store" } }
      );
    } catch (e) {
      const code = (e as { code?: string }).code;
      if (code === "already_published") {
        return NextResponse.json(
          { error: "This digest is already published - the V3-19 owner-approval law lets each digest publish once (a correction is a NEW digest row)." },
          { status: 409 }
        );
      }
      if (code === "unknown_digest" || code === "unknown_project") {
        return NextResponse.json({ error: "Unknown digest - it is not on this project." }, { status: 404 });
      }
      throw e;
    }
  });
}

// The no-edit law (the family structural law): a digest's lifecycle moves
// only through this door; the content never moves.
export async function PUT() {
  return NextResponse.json({ error: "Method not allowed." }, { status: 405 });
}
export async function DELETE() {
  return NextResponse.json({ error: "Method not allowed." }, { status: 405 });
}