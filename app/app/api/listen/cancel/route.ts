import { NextResponse } from "next/server";
import { db } from "../../../../lib/db";
import { currentUser } from "../../../../lib/auth";
import { strField, withProjectWriteLock } from "../../../../lib/agent-api";
import { ownerCancelDraft } from "../../../../lib/listening";

// CF-S28 step 4 (spec V3-17): the OWNER-CANCEL door - "flags are per-milestone
// signals to the owner + platform admins, never automatic cancellations (only
// owners cancel)" + the V3-11 glossary "cancelled/abandoned = owner ended it,
// with a reason (stone stays on the line)" + cancel-never-delete. lib/
// listening.ts ONE SOURCE (ownerCancelDraft - the write law only); the route
// gates first.
//
// The gate sequence (the family law): honeypot -> sign-in (401) -> slug
// (400/404) -> OWNER (403, naming the law) -> target laws (400/409, each
// NAMING the rule) -> reason (422/400) -> rate (429, counted FROM THE SPINE)
// -> write under withProjectWriteLock (the state re-check rides the same
// serialized window - the endorse duplicate precedent).
//
// Sign-in law: the owner action carries attribution (the step-1
// interpretation (a) family - every write here names its author).
//
// Rate limit: 20 cancels per hour per user - the endorse sibling precedent
// (the human voice surface family); the spec names no number. Counted from
// the append-only transition spine (the step-2 law: no counter table to
// drift). Honeypot per the family (the email-field bot pattern).
const MAX_CANCELS_PER_HOUR = 20;
const REASON_MIN = 4;   // the flag-reason law mirror (the comments route
const REASON_MAX = 4000; // BODY_MIN/BODY_MAX - one family, no second set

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

// The station's current state = the LATEST transition by rowid (the step-2
// read law: rowid is the true sequence; ts alone can tie).
function stationState(milestoneId: string): string | null {
  const row = db.prepare(
    `SELECT t.to_state AS state FROM milestone_transitions t
     WHERE t.milestone_id = ? ORDER BY t.rowid DESC LIMIT 1`
  ).get(milestoneId) as { state: string } | undefined;
  return row?.state ?? null;
}

// The refusal texts - each NAMES its rule (the family law: refusals are
// designed, not bugs).
const ALREADY_CANCELLED =
  "This draft is already cancelled - cancel-never-delete: the stone stays on the line and the decision is made. A second cancel is refused (the history stays forever).";
const LEFT_THE_LANE =
  "A cancellation attaches to a draft still in the review lane (community-proposal or planned). A claimed/delivered/failed station ends by the claim law / the close verb, never by this door.";

export async function POST(req: Request) {
  const body = (await req.json().catch(() => ({}))) as {
    project_slug?: string; milestone_id?: string; reason?: string; email?: string;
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
      { error: "Sign in to cancel - the owner action carries your attribution (only owners cancel; flags are signals, never cancellations)." },
      { status: 401 }
    );
  }
  const slug = (body.project_slug ?? "").trim();
  if (!slug) {
    return NextResponse.json({ error: "project_slug is required." }, { status: 400 });
  }
  const project = await visibleProject(slug);
  if (!project) return NextResponse.json({ error: "Unknown project." }, { status: 404 });

  // The OWNER gate (V3-17: "only owners cancel") - 403 NAMING the law. A
  // flag is a signal; it never cancels anything, and neither does a stranger.
  if (project.owner_id !== user.id) {
    return NextResponse.json(
      { error: "Only the project owner can cancel - flags are per-milestone signals, never automatic cancellations (V3-17: only owners cancel)." },
      { status: 403 }
    );
  }

  const milestoneId = (body.milestone_id ?? "").trim();
  if (!milestoneId) {
    return NextResponse.json({ error: "milestone_id is required." }, { status: 400 });
  }
  // The target law: a mark-'proposal' station IN this project's spine, still
  // in the REVIEW lane (the tray law - V3-11 drafts awaiting the owner's
  // decision). Unknown/foreign 400 + non-draft 400 + left-the-lane 400, each
  // NAMING the rule (the unknown-milestone-400 precedent; rows are never
  // invented).
  const station = db.prepare("SELECT mark FROM milestones WHERE id = ? AND project_id = ?")
    .get(milestoneId, project.id) as { mark: string | null } | undefined;
  if (!station) {
    return NextResponse.json(
      { error: "Unknown milestone - it is not on this project. Cancellation attaches to a PROPOSED draft in the project's tray (rows are never invented)." },
      { status: 400 }
    );
  }
  if (station.mark !== "proposal") {
    return NextResponse.json(
      { error: "Cancellations attach to PROPOSED drafts in the tray (mark 'proposal') - this station is not a draft. The owner decides promotion; nothing auto-builds from noise." },
      { status: 400 }
    );
  }
  const state = stationState(milestoneId);
  if (state === "cancelled") {
    return NextResponse.json({ error: ALREADY_CANCELLED }, { status: 409 });
  }
  if (state !== "community-proposal" && state !== "planned") {
    return NextResponse.json(
      { error: `${LEFT_THE_LANE} (this station's state: ${state ?? "unknown"})` },
      { status: 400 }
    );
  }

  // Reason REQUIRED (V3-11: "owner ended it, with a reason") - the
  // field-law ONE SOURCE (strField) + the flag-reason min-4 mirror.
  const errors: Array<{ field: string; rule: string }> = [];
  const reason = strField(body, "reason", errors, { required: true, max: REASON_MAX });
  if (errors.length) return NextResponse.json({ errors }, { status: 422 });
  if (reason !== null && reason.length < REASON_MIN) {
    return NextResponse.json(
      { error: `A cancellation carries a reason - say why (at least ${REASON_MIN} characters).` },
      { status: 400 }
    );
  }

  // Rate limit: counted FROM THE SPINE (the step-2 law: no counter table to
  // drift) - this user's 'cancelled' transitions in the last hour.
  const cutoff = new Date(Date.now() - 3600_000).toISOString();
  const recent = db.prepare(
    "SELECT COUNT(*) AS n FROM milestone_transitions WHERE author_user_id = ? AND transition = 'cancelled' AND ts >= ?"
  ).get(user.id, cutoff) as { n: number };
  if (recent.n >= MAX_CANCELS_PER_HOUR) {
    return NextResponse.json({ error: "Slow down - try again in a bit." }, { status: 429 });
  }

  return withProjectWriteLock(project.id, () => {
    // The state re-check rides the same serialized window as the write (the
    // endorse duplicate precedent): two owner tabs cannot double-cancel the
    // same stone - the second sees the first's transition and is refused.
    const stateNow = stationState(milestoneId);
    if (stateNow === "cancelled") {
      return NextResponse.json({ error: ALREADY_CANCELLED }, { status: 409 });
    }
    if (stateNow !== "community-proposal" && stateNow !== "planned") {
      return NextResponse.json(
        { error: `${LEFT_THE_LANE} (this station's state: ${stateNow ?? "unknown"})` },
        { status: 400 }
      );
    }
    const res = ownerCancelDraft({
      projectId: project.id,
      cfqId: project.cfq_id,
      milestoneId,
      fromState: stateNow,
      userId: user.id,
      reason: reason!,
    });
    return NextResponse.json({
      ok: true, milestone_id: milestoneId, state: res.state, receipt_id: res.receiptId,
    });
  });
}