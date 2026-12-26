import { NextResponse } from "next/server";
import { db } from "../../../../lib/db";
import { currentUser } from "../../../../lib/auth";
import { strField, withProjectWriteLock } from "../../../../lib/agent-api";
import { milestoneIdExistsForProject } from "../../../../lib/milestones";
import { ownerReassign, reassignEventText } from "../../../../lib/agent-registry";

// CF-S48 step 1 (spec V3-28 item 3): the REASSIGN DOOR - the owner's manual
// assignment ('owner X reassigned milestone M to agent Y'). The gate
// sequence (the cancel-route family law): sign-in (401) -> slug (400/404) ->
// OWNER (403, NAMING the law - V3-27: reassignment is the owner's
// prerogative) -> milestone existence (400, the milestoneIdExistsForProject
// ONE SOURCE - spine or ledger) -> token laws (unknown 404 / cross-project
// 400 NAMING the rule - the CF-S22 escalation law / revoked 409 - revoked
// tokens never direct work) -> rate (429, counted FROM THE ASSIGNMENT SPINE
// - the cancel precedent: no counter table to drift) -> write under
// withProjectWriteLock (the previous-capture rides the same serialized
// window - the endorse duplicate precedent).
//
// AGENTS MAY NOT REASSIGN (V3-28 item 4): the door is SESSION-owner gated
// only - an agent token (Bearer cfa_) never authenticates it (no session =
// 401; the token path is not read here at all, so the widened 'reassign'
// verb can never ride a token either). COMMUNITY VOTES UNTOUCHED: the
// milestone_comments / draft_endorsements spines are not read by this write.
//
// FUTURE-DIRECTING ONLY (V3-28 item 3): the write rides receiptedWrite
// (verb 'reassign', the owner-human path - tokenId null, model
// 'owner-voice'): receipt + event + the assignment row in ONE transaction.
// NO transition is written - the spine state is untouched; past receipts are
// never edited; the public milestone feed carries no assignment (never
// user-side). The raw receipt text never reaches the client (the
// output_hash/agent_error shape law - only ok/receipt_id ride the response).
const MAX_REASSIGNS_PER_HOUR = 20; // the cancel sibling precedent; the spec names no number

export async function POST(req: Request) {
  const body = (await req.json().catch(() => ({}))) as Record<string, unknown>;
  const errors: Array<{ field: string; rule: string }> = [];
  const slug = strField(body, "project_slug", errors, { required: true, max: 200 });
  const milestoneId = strField(body, "milestone_id", errors, { required: true, max: 200 });
  const agentTokenId = strField(body, "agent_token_id", errors, { required: true, max: 200 });
  if (errors.length) return NextResponse.json({ errors }, { status: 422 });

  const user = (await currentUser()) as { id: string } | null;
  if (!user) {
    return NextResponse.json(
      {
        error:
          "Sign in to reassign - the owner action carries your attribution (V3-27: reassignment is the owner's prerogative; agents may not reassign other agents' milestones).",
      },
      { status: 401 }
    );
  }

  const p = db
    .prepare("SELECT id, owner_id, slug, cfq_id FROM projects WHERE slug = ?")
    .get(slug!) as { id: string; owner_id: string; slug: string; cfq_id: string } | undefined;
  if (!p) {
    return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  }
  if (p.owner_id !== user.id) {
    return NextResponse.json(
      {
        error:
          "Only the project owner can reassign a milestone on it (V3-27: reassignment is the owner's prerogative).",
      },
      { status: 403 }
    );
  }

  if (!milestoneIdExistsForProject(p.id, milestoneId!)) {
    return NextResponse.json(
      {
        error:
          "Unknown milestone - it is not on this project (spine or ledger). Assignments attach to real stations; rows are never invented.",
      },
      { status: 400 }
    );
  }

  const token = db
    .prepare("SELECT id, project_id, agent_name, revoked_at FROM agent_tokens WHERE id = ?")
    .get(agentTokenId!) as
    | { id: string; project_id: string; agent_name: string; revoked_at: string | null }
    | undefined;
  if (!token) {
    return NextResponse.json({ error: "Unknown agent token." }, { status: 404 });
  }
  if (token.project_id !== p.id) {
    return NextResponse.json(
      {
        error:
          "This agent is not registered on this project - assignments never cross projects (the CF-S22 escalation law).",
      },
      { status: 400 }
    );
  }
  if (token.revoked_at) {
    return NextResponse.json(
      {
        error:
          "This agent token is revoked - mint a new one or pick another registered agent (the revoke law: revoked tokens never direct work).",
      },
      { status: 409 }
    );
  }

  // Rate limit: counted FROM THE SPINE (the cancel precedent: no counter
  // table to drift) - this user's reassignments in the last hour. ts formats
  // match (both ISO-8601 UTC), so the string comparison is the family law.
  const cutoff = new Date(Date.now() - 3600_000).toISOString();
  const recent = db
    .prepare(
      "SELECT COUNT(*) AS n FROM milestone_assignments WHERE assigned_by_user_id = ? AND ts >= ?"
    )
    .get(user.id, cutoff) as { n: number };
  if (recent.n >= MAX_REASSIGNS_PER_HOUR) {
    return NextResponse.json({ error: "Slow down - try again in a bit." }, { status: 429 });
  }

  return withProjectWriteLock(p.id, () => {
    // The previous-capture rides the same serialized window (the endorse
    // duplicate precedent): two owner tabs cannot both read 'unassigned' -
    // the second sees the first's row and records the true 'from'.
    const prev = db
      .prepare(
        "SELECT agent_token_id FROM milestone_assignments WHERE milestone_id = ? ORDER BY rowid DESC LIMIT 1"
      )
      .get(milestoneId!) as { agent_token_id: string } | undefined;
    const res = ownerReassign({
      projectId: p.id,
      cfqId: p.cfq_id,
      milestoneId: milestoneId!,
      agentTokenId: token.id,
      agentName: token.agent_name,
      previousAgentTokenId: prev?.agent_token_id ?? null,
      userId: user.id,
    });
    return NextResponse.json({
      ok: true,
      milestone_id: milestoneId,
      agent: token.agent_name,
      receipt_id: res.receiptId,
      event: reassignEventText(user.id, milestoneId!, token.agent_name),
    });
  });
}