import { NextResponse } from "next/server";
import { db } from "../../../lib/db";
import { currentUser } from "../../../lib/auth";
import { COMMENT_KINDS, appendMilestoneComment, milestoneCommentsFor, CommentKind } from "../../../lib/comments";
import { milestoneIdExistsForProject } from "../../../lib/milestones";

// CF-S29 step 1: the comments spine API (spec V3-19). Public read - individual
// comments stay permanently readable by everyone (the summary never replaces
// the thread); signed-in and anonymous posting both allowed (the report-page
// cookie-free precedent: words are free, weight is earned - the standing
// snapshot carries the weight, lib/comments.ts).
//
// The NO-EDIT law is structural: this route exports GET + POST only - Next 405s
// every other method, and lib/comments.ts has no UPDATE/DELETE anywhere. A
// correction is a NEW post; the old row stays forever.
//
// Rate limit (signed-in): 20 posts per hour - this build's choice; the spec
// names no number. The report page uses 5/hour for its five report types and
// the agent verbs use 60/hour (MAX_WRITES_PER_HOUR); 20 sits between for a
// per-user comment stream. Anonymous posts are cookie-free (no identity to
// limit - the report route's honest comment applies verbatim); the honeypot
// is the anti-bot layer there.
const MAX_COMMENTS_PER_HOUR = 20;
const BODY_MIN = 4;
const BODY_MAX = 4000;

type ProjectRow = {
  id: string; slug: string; status: string | null;
  hidden_at: string | null; owner_id: string | null;
};

function projectBySlug(slug: string): ProjectRow | undefined {
  return db
    .prepare("SELECT id, slug, status, hidden_at, owner_id FROM projects WHERE slug = ?")
    .get(slug) as ProjectRow | undefined;
}

// The pubproj visibility laws, verbatim (the milestones-spend route pattern):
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
  if (!slug || !milestoneId) {
    return NextResponse.json(
      { error: "Both project and milestone are required." }, { status: 400 }
    );
  }
  const project = await visibleProject(slug);
  if (!project) return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  if (!milestoneIdExistsForProject(project.id, milestoneId)) {
    return NextResponse.json(
      { error: "That milestone is not on this project (spine or ledger)." }, { status: 400 }
    );
  }
  const comments = milestoneCommentsFor(project.id, milestoneId);
  return NextResponse.json({ ok: true, count: comments.length, comments });
}

export async function POST(req: Request) {
  const body = (await req.json().catch(() => ({}))) as {
    project_slug?: string; milestone_id?: string; kind?: string;
    body?: string; reason?: string; email?: string;
  };
  // Honeypot first (the report pattern: bots fill the email field).
  if (body.email && typeof body.email === "string" && body.email.includes("http")) {
    return NextResponse.json({ error: "Bad submission." }, { status: 400 });
  }
  const kind = (body.kind ?? "") as CommentKind;
  if (!COMMENT_KINDS.includes(kind)) {
    return NextResponse.json(
      { error: "Pick a kind: comment, flag or report." }, { status: 400 }
    );
  }
  const text = (body.body ?? "").trim();
  if (text.length < BODY_MIN || text.length > BODY_MAX) {
    return NextResponse.json(
      { error: `Write a little more (at least ${BODY_MIN} characters).` }, { status: 400 }
    );
  }
  const reason = (body.reason ?? "").trim();
  if (kind === "flag" && (reason.length < BODY_MIN || reason.length > BODY_MAX)) {
    // The flag-reason law (V3-17): a negative signal carries a reason.
    return NextResponse.json(
      { error: "A flag requires a reason - say what the milestone is doing wrong." },
      { status: 400 }
    );
  }
  const slug = (body.project_slug ?? "").trim();
  const milestoneId = (body.milestone_id ?? "").trim();
  if (!slug || !milestoneId) {
    return NextResponse.json(
      { error: "project_slug and milestone_id are required." }, { status: 400 }
    );
  }
  const project = await visibleProject(slug);
  if (!project) return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  if (!milestoneIdExistsForProject(project.id, milestoneId)) {
    return NextResponse.json(
      { error: "That milestone is not on this project (spine or ledger)." }, { status: 400 }
    );
  }
  // Rate limit: signed-in only (cookie-free anonymous, the report precedent).
  const user = (await currentUser()) as { id: string } | null;
  if (user) {
    const cutoff = new Date(Date.now() - 3600_000).toISOString();
    const recent = db.prepare(
      "SELECT COUNT(*) AS n FROM milestone_comments WHERE author_user_id = ? AND created_at >= ?"
    ).get(user.id, cutoff) as { n: number };
    if (recent.n >= MAX_COMMENTS_PER_HOUR) {
      return NextResponse.json({ error: "Slow down - try again in a bit." }, { status: 429 });
    }
  }
  const res = appendMilestoneComment({
    projectId: project.id,
    milestoneId,
    userId: user?.id ?? null,
    kind,
    body: text,
    reason: kind === "flag" ? reason : null,
  });
  return NextResponse.json({ ok: true, id: res.id, standing: res.standing });
}