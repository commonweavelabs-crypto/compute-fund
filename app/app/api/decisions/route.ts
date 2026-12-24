import { NextResponse } from "next/server";
import { db } from "../../../lib/db";
import { currentUser } from "../../../lib/auth";
import { decisionsForMilestone, decisionsForProject, castVote } from "../../../lib/decisions";
import { milestoneIdExistsForProject } from "../../../lib/milestones";

// CF-S35 step 1: the decision API (spec V3-24 + V3-24.1, MILESTONE-TRANSIT-AGENT-SPEC.md
// main tree). GET = the milestone's decisions (public read for community +
// platform; owner-scope decisions are NEVER visible to non-owners - V3-24.1
// "the community never sees an owner-private decision"). POST = cast a
// community vote (the sign-in law: a vote carries attribution + weight - the
// draft_endorsements precedent; anonymous voice rides the comment/flag
// channels per the settled CF-S29 law).
//
// The vote laws live in lib/decisions.ts (ONE SOURCE): quorum = max(5 voters,
// 10% of followers); approval = MORE THAN 50% of standing-weighted votes
// (a strict majority, not a 50%-tie); weights = the stoneWeight standing/
// patronage ladder, never dollar-for-dollar. This route gates, the lib laws.
//
// Rate limit (signed-in): 20 votes per hour - the CF-S29 comments-route
// sibling precedent; one vote per person per decision makes this a
// cross-decision guard (the spec names no number).
const MAX_VOTES_PER_HOUR = 20;

type ProjectRow = {
  id: string; slug: string; status: string | null;
  hidden_at: string | null; owner_id: string | null;
};

function projectBySlug(slug: string): ProjectRow | undefined {
  return db
    .prepare("SELECT id, slug, status, hidden_at, owner_id FROM projects WHERE slug = ?")
    .get(slug) as ProjectRow | undefined;
}

// The pubproj visibility laws, verbatim (the comments-route pattern):
// unknown and takedown-hidden are both a plain 404; a draft is private to its
// owner. Returns undefined when the caller may not see the project.
async function visibleProject(slug: string): Promise<ProjectRow | undefined> {
  const p = projectBySlug(slug);
  if (!p || p.hidden_at) return undefined;
  if (p.status === "draft") {
    const user = (await currentUser()) as { id: string } | null;
    if (!user || p.owner_id !== user.id) return undefined;
  }
  return p;
}

export async function GET(req: Request) {
  const url = new URL(req.url);
  const slug = (url.searchParams.get("project") ?? "").trim();
  const milestoneId = (url.searchParams.get("milestone") ?? "").trim();
  if (!slug) {
    return NextResponse.json(
      { error: "project is required." }, { status: 400 }
    );
  }
  const project = await visibleProject(slug);
  if (!project) return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  const viewer = (await currentUser()) as { id: string } | null;
  const viewerIsOwner = !!viewer && viewer.id === project.owner_id;
  // CF-S35 step 2: the milestone param is OPTIONAL - present = the step-1
  // per-milestone feed (unchanged laws); absent = the project-wide feed (the
  // same laws via the shared mapper, ONE SOURCE). Lazy window evaluation
  // happens inside the lib on every touch.
  if (milestoneId) {
    if (!milestoneIdExistsForProject(project.id, milestoneId)) {
      return NextResponse.json(
        { error: "That milestone is not on this project (spine or ledger)." }, { status: 400 }
      );
    }
    const decisions = decisionsForMilestone(project.id, milestoneId, viewerIsOwner, viewer?.id);
    return NextResponse.json({ ok: true, count: decisions.length, decisions });
  }
  const decisions = decisionsForProject(project.id, viewerIsOwner, viewer?.id);
  return NextResponse.json({ ok: true, count: decisions.length, decisions });
}

export async function POST(req: Request) {
  const body = (await req.json().catch(() => ({}))) as {
    project_slug?: string; decision_id?: string; vote?: string; email?: string;
  };
  // Honeypot first (the report pattern: bots fill the email field).
  if (body.email && typeof body.email === "string" && body.email.includes("http")) {
    return NextResponse.json({ error: "Bad submission." }, { status: 400 });
  }
  const slug = (body.project_slug ?? "").trim();
  const decisionId = (body.decision_id ?? "").trim();
  if (!slug || !decisionId) {
    return NextResponse.json(
      { error: "project_slug and decision_id are required." }, { status: 400 }
    );
  }
  const project = await visibleProject(slug);
  if (!project) return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  // The sign-in law: a vote carries attribution + weight (endorsement precedent).
  const user = (await currentUser()) as { id: string } | null;
  if (!user) {
    return NextResponse.json(
      { error: "Sign in to vote - a vote carries your attribution and your standing weight." },
      { status: 401 }
    );
  }
  // Rate limit: signed-in only, cross-decision guard (the comments sibling).
  const cutoff = new Date(Date.now() - 3600_000).toISOString();
  const recent = db.prepare(
    "SELECT COUNT(*) AS n FROM decision_votes WHERE user_id = ? AND created_at >= ?"
  ).get(user.id, cutoff) as { n: number };
  if (recent.n >= MAX_VOTES_PER_HOUR) {
    return NextResponse.json({ error: "Slow down - try again in a bit." }, { status: 429 });
  }
  try {
    const res = castVote({
      decisionId,
      projectId: project.id,
      userId: user.id,
      vote: body.vote ?? "",
    });
    return NextResponse.json({ ok: true, id: res.id, standing: res.standing });
  } catch (e) {
    const err = e as Error & { code?: string };
    const status =
      err.code === "duplicate_vote" ? 409
      : err.code === "unknown_decision" ? 404
      : 400;
    return NextResponse.json({ error: err.message }, { status });
  }
}