import { NextResponse } from "next/server";
import { db } from "../../../../lib/db";
import { currentUser } from "../../../../lib/auth";
import { withProjectWriteLock } from "../../../../lib/agent-api";
import { endorseDraft } from "../../../../lib/listening";

// CF-S28 step 3 (spec V3-17): the draft-endorsement mechanic - a signed-in
// user's endorsement of a PROPOSED tray draft is REAL ENERGY per the trust
// ladder ("endorsements = real energy per the trust ladder, the OWNER decides
// promotion; nothing auto-builds from noise"). lib/listening.ts ONE SOURCE
// (endorseDraft - the write law only); the route gates first.
//
// Sign-in law (the step-1 interpretation (a) family): an endorsement carries
// attribution + weight - anonymous voice rides the comment/flag channels per
// the settled CF-S29 law.
//
// One endorsement per person per draft (the UNIQUE law, schema-level): an
// endorsement is a vote of energy, not a speech act - a duplicate is 409
// NAMING the rule (the pre-check rides the same withProjectWriteLock window
// as the insert; the constraint is the backstop).
//
// The target law: the endorsement attaches to a mark='proposal' station IN
// the project's spine (the tray law - V3-11 drafts awaiting the owner's
// review). Unknown/foreign 400 + non-draft 400, each NAMING the rule (the
// unknown-milestone-400 precedent; rows are never invented).
//
// Rate limit: 20 endorsements per hour per user - the CF-S29 comments-route
// sibling precedent (the human voice surface family); the spec names no
// number. Honeypot per the family (the email-field bot pattern).
//
// Signal family, NOT the receipts spine: an endorsement touches no receipted
// spine (the milestone rows are untouched - the draft stays what it is);
// draft_endorsements IS the append-only record (the milestone_comments
// precedent: no receipts row, no receipt-less mutation of a receipted spine).
const MAX_ENDORSEMENTS_PER_HOUR = 20;

type ProjectRow = {
  id: string; slug: string; name: string; status: string | null;
  hidden_at: string | null; owner_id: string | null;
};

function projectBySlug(slug: string): ProjectRow | undefined {
  return db
    .prepare("SELECT id, slug, name, status, hidden_at, owner_id FROM projects WHERE slug = ?")
    .get(slug) as ProjectRow | undefined;
}

// The pubproj visibility laws, verbatim (the comments-route pattern):
// unknown and takedown-hidden are both a plain 404; a draft is private to
// its owner. Returns undefined when the caller may not see the project.
async function visibleProject(slug: string): Promise<ProjectRow | undefined> {
  const p = projectBySlug(slug);
  if (!p || p.hidden_at) return undefined;
  if (p.status === "draft") {
    const user = (await currentUser()) as { id: string } | null;
    if (!user || p.owner_id !== user.id) return undefined;
  }
  return p;
}

export async function POST(req: Request) {
  const body = (await req.json().catch(() => ({}))) as {
    project_slug?: string; milestone_id?: string; email?: string;
  };
  // Honeypot first (the CF-S29 comments-route precedent: bots fill the
  // email field).
  if (body.email && typeof body.email === "string" && body.email.includes("http")) {
    return NextResponse.json({ error: "Bad submission." }, { status: 400 });
  }
  // Sign-in law: the endorsement carries attribution + weight.
  const user = (await currentUser()) as { id: string } | null;
  if (!user) {
    return NextResponse.json(
      { error: "Sign in to endorse - an endorsement carries your attribution and weight (words are free; weight is earned)." },
      { status: 401 }
    );
  }
  const slug = (body.project_slug ?? "").trim();
  if (!slug) {
    return NextResponse.json({ error: "project_slug is required." }, { status: 400 });
  }
  const project = await visibleProject(slug);
  if (!project) return NextResponse.json({ error: "Unknown project." }, { status: 404 });

  const milestoneId = (body.milestone_id ?? "").trim();
  if (!milestoneId) {
    return NextResponse.json({ error: "milestone_id is required." }, { status: 400 });
  }
  // The target law: a PROPOSED station IN this project's tray (the queue
  // law: endorsements attach to drafts awaiting the owner's review - the
  // tray law, V3-11).
  const station = db.prepare("SELECT mark FROM milestones WHERE id = ? AND project_id = ?")
    .get(milestoneId, project.id) as { mark: string | null } | undefined;
  if (!station) {
    return NextResponse.json(
      { error: "Unknown milestone - it is not on this project. Endorsements attach to a PROPOSED draft in the project's tray (rows are never invented)." },
      { status: 400 }
    );
  }
  if (station.mark !== "proposal") {
    return NextResponse.json(
      { error: "Endorsements attach to PROPOSED drafts in the tray (mark 'proposal') - this station is not a draft. The owner decides promotion; nothing auto-builds from noise." },
      { status: 400 }
    );
  }

  // Rate limit: endorsements only (the CF-S29 comments-route sibling law).
  const cutoff = new Date(Date.now() - 3600_000).toISOString();
  const recent = db.prepare(
    "SELECT COUNT(*) AS n FROM draft_endorsements WHERE user_id = ? AND created_at >= ?"
  ).get(user.id, cutoff) as { n: number };
  if (recent.n >= MAX_ENDORSEMENTS_PER_HOUR) {
    return NextResponse.json({ error: "Slow down - try again in a bit." }, { status: 429 });
  }

  return withProjectWriteLock(project.id, () => {
    // The duplicate check rides the same serialized window as the insert
    // (the UNIQUE constraint is the backstop): one endorsement per person
    // per draft - an endorsement is a vote of energy, not a speech act.
    const existing = db.prepare(
      "SELECT id FROM draft_endorsements WHERE milestone_id = ? AND user_id = ?"
    ).get(milestoneId, user.id) as { id: string } | undefined;
    if (existing) {
      return NextResponse.json(
        { error: "You already endorsed this draft - one endorsement per person per draft (endorsement = a vote of energy, not a speech act; the signal stays what it was)." },
        { status: 409 }
      );
    }
    const res = endorseDraft({
      projectId: project.id,
      milestoneId,
      userId: user.id,
    });
    return NextResponse.json({
      ok: true, endorsement_id: res.id, standing: res.standing, created_at: res.created_at,
    });
  });
}