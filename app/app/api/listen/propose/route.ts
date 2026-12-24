import { NextResponse } from "next/server";
import { db } from "../../../../lib/db";
import { currentUser } from "../../../../lib/auth";
import { strField, strArrayField, numField, withProjectWriteLock } from "../../../../lib/agent-api";
import { communityPropose } from "../../../../lib/listening";

// CF-S28 step 1 (spec V3-17 + V3-11): the community PROPOSE channel - a
// signed-in user's draft lands as a PROPOSED stone in the project's tray
// (the SAME milestone spine the agent protocol writes; lib/listening.ts ONE
// SOURCE). The tray law (V3-11): drafts fade in the tray, the OWNER decides
// promotion, nothing auto-builds from noise - so the channel is open on any
// visible project (claimed or not). The agent path keeps its own owner-only
// gate on claimed projects (MCP spec section 4): different transport,
// different law, both recorded.
//
// Sign-in law (this build's interpretation, recorded on the ledger row):
// the draft carries attribution - anonymous voice rides the RESPOND/FLAG
// channels per the settled CF-S29 law (standing 0).
//
// Field laws: REUSED from agent-api ONE SOURCE (strField/strArrayField/
// numField - the same bounds as the agent verb; one validator family, no
// second set of rules).
//
// Rate limit: 10 community proposals per hour per user - this build's
// choice; the spec names no number (comments 20, agent verbs 60, reports 5
// precedents). The 429 wording follows the CF-S29 comments-route sibling
// (the human voice surface family); the agent lane keeps its own per-token
// limit + Retry-After law.
const MAX_PROPOSALS_PER_HOUR = 10;

type ProjectRow = {
  id: string; slug: string; name: string; status: string | null;
  hidden_at: string | null; owner_id: string | null; cfq_id: string;
};

function projectBySlug(slug: string): ProjectRow | undefined {
  return db
    .prepare("SELECT id, slug, name, status, hidden_at, owner_id, cfq_id FROM projects WHERE slug = ?")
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
    project_slug?: string; title?: string; intent?: string;
    question_list?: unknown; budget_claimed?: unknown;
    done_criteria?: string; falsified_by?: string; email?: string;
  };
  // Honeypot first (the CF-S29 comments-route precedent: bots fill the
  // email field).
  if (body.email && typeof body.email === "string" && body.email.includes("http")) {
    return NextResponse.json({ error: "Bad submission." }, { status: 400 });
  }
  // Sign-in law: the draft carries attribution (the trust ladder weighs it).
  const user = (await currentUser()) as { id: string } | null;
  if (!user) {
    return NextResponse.json(
      { error: "Sign in to propose - a draft carries your attribution (anonymous voice rides the comment/flag channels)." },
      { status: 401 }
    );
  }
  const errors: Array<{ field: string; rule: string }> = [];
  const title = strField(body, "title", errors, { required: true, max: 200 });
  const intent = strField(body, "intent", errors, { required: true, max: 4000 });
  const doneCriteria = strField(body, "done_criteria", errors, { required: true, max: 2000 });
  const questionList = strArrayField(body, "question_list", errors, { max: 500, maxItems: 50 });
  const budgetClaimed = numField(body, "budget_claimed", errors, { min: 0, max: 1e9 }) ?? 0;
  const falsifiedBy = strField(body, "falsified_by", errors, { max: 2000 });
  if (errors.length) return NextResponse.json({ errors }, { status: 422 });

  const slug = (body.project_slug ?? "").trim();
  if (!slug) {
    return NextResponse.json({ error: "project_slug is required." }, { status: 400 });
  }
  const project = await visibleProject(slug);
  if (!project) return NextResponse.json({ error: "Unknown project." }, { status: 404 });

  // Rate limit: community proposals only (the agent lane keeps its own
  // per-token limit) - count this user's mark-'proposal' stations with a
  // NULL token in the last hour.
  const cutoff = new Date(Date.now() - 3600_000).toISOString();
  const recent = db.prepare(
    "SELECT COUNT(*) AS n FROM milestones WHERE author_user_id = ? AND author_token_id IS NULL AND mark = 'proposal' AND created_at >= ?"
  ).get(user.id, cutoff) as { n: number };
  if (recent.n >= MAX_PROPOSALS_PER_HOUR) {
    return NextResponse.json({ error: "Slow down - try again in a bit." }, { status: 429 });
  }

  return withProjectWriteLock(project.id, () => {
    const res = communityPropose({
      projectId: project.id,
      cfqId: project.cfq_id,
      userId: user.id,
      title: title!,
      intent: intent!,
      questionList: questionList ?? [],
      budgetClaimed,
      doneCriteria: doneCriteria!,
      falsifiedBy,
    });
    return NextResponse.json({
      ok: true, receipt_id: res.receiptId, milestone_id: res.milestoneId, state: res.state,
    });
  });
}