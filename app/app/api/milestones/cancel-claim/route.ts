import { NextResponse } from "next/server";
import { db, newId, insertMilestoneTransition } from "../../../../lib/db";
import { currentUser } from "../../../../lib/auth";
import { strField, receiptedWrite, withProjectWriteLock } from "../../../../lib/agent-api";
import { milestoneIdExistsForProject } from "../../../../lib/milestones";

// CF-S84 (spec AGENT-ASSIGNMENT-VISIBILITY.md, "CREATOR REASSIGNMENT - what
// happens on submit"): the owner's RECEIPTED CLAIM-CANCEL - the current claim
// is cancelled WITH A RECEIPT (the CF-S48 event family - no silent kills),
// the milestone RETURNS TO OPEN (to_state 'planned'), and the cancel event
// row (receiptedWrite's insertAgentEvent) is the baton refire signal, exactly
// like any commit-event.
//
// THE LAWS:
//   - SESSION-owner gated ONLY (the /api/agents/reassign door family: an
//     agent token never authenticates it; V3-27 - reassignment/cancel is the
//     owner's prerogative; agents may not reassign others).
//   - KILL-SWITCH LAW INTACT: DONE rows are immutable (409 - owners cannot
//     force-flip delivered work), rows with no active claim get an honest 409
//     (nothing to cancel - the ledger-manual rows are edited in the ledger,
//     never here), and the reason rides AS DATA on the transition row.
//   - The write rides receiptedWrite (verb 'cancel' - the owner-human door,
//     tokenId null, model 'owner-voice'): receipt + event + transition in ONE
//     transaction. No receipt-less mutation, ever.
const MAX_CANCELS_PER_HOUR = 20; // the reassign-route sibling precedent

type ProjectRow = { id: string; owner_id: string; slug: string; cfq_id: string };

export async function POST(req: Request) {
  const body = (await req.json().catch(() => ({}))) as Record<string, unknown>;
  const errors: Array<{ field: string; rule: string }> = [];
  const slug = strField(body, "project_slug", errors, { required: true, max: 200 });
  const milestoneId = strField(body, "milestone_id", errors, { required: true, max: 200 });
  const reason = strField(body, "reason", errors, { max: 400 });
  if (errors.length) return NextResponse.json({ errors }, { status: 422 });

  const user = (await currentUser()) as { id: string } | null;
  if (!user) {
    return NextResponse.json(
      { error: "Sign in to cancel a claim - the action carries your attribution (V3-27: the owner prerogative; agents may not reassign or cancel other agents' work)." },
      { status: 401 },
    );
  }

  const p = db
    .prepare("SELECT id, owner_id, slug, cfq_id FROM projects WHERE slug = ?")
    .get(slug!) as ProjectRow | undefined;
  if (!p) return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  if (p.owner_id !== user.id) {
    return NextResponse.json(
      { error: "Only the project owner can cancel a claim on it (V3-27: reassignment is the owner's prerogative)." },
      { status: 403 },
    );
  }
  if (!milestoneIdExistsForProject(p.id, milestoneId!)) {
    return NextResponse.json(
      { error: "Unknown milestone - it is not on this project (spine or ledger)." },
      { status: 400 },
    );
  }

  // The spine's CURRENT state decides whether a cancel exists at all.
  const latest = db
    .prepare(
      `SELECT transition, to_state FROM milestone_transitions WHERE project_id = ? AND milestone_id = ?
       ORDER BY rowid DESC LIMIT 1`,
    )
    .get(p.id, milestoneId!) as { transition: string; to_state: string } | undefined;
  if (!latest) {
    return NextResponse.json(
      { error: "No spine state on this milestone - nothing to cancel. Claimed work lives on the milestone spine; the ledger's manual rows are edited in the ledger, never here." },
      { status: 409 },
    );
  }
  if (latest.to_state === "delivered") {
    return NextResponse.json(
      { error: "DONE rows are immutable (the kill-switch law): a closed milestone is never force-flipped or cancelled." },
      { status: 409 },
    );
  }
  if (latest.to_state !== "claimed") {
    return NextResponse.json(
      { error: `This milestone is not in a claimed state (latest state: ${latest.to_state}) - nothing to cancel.` },
      { status: 409 },
    );
  }

  // Rate limit counted FROM THE SPINE (the reassign-route precedent).
  const cutoff = new Date(Date.now() - 3600_000).toISOString();
  const recent = db
    .prepare(
      "SELECT COUNT(*) AS n FROM milestone_transitions WHERE author_user_id = ? AND transition = 'cancelled' AND ts >= ?",
    )
    .get(user.id, cutoff) as { n: number };
  if (recent.n >= MAX_CANCELS_PER_HOUR) {
    return NextResponse.json({ error: "Slow down - try again in a bit." }, { status: 429 });
  }

  return withProjectWriteLock(p.id, () =>
    // receiptOutcome success = the cancel itself succeeded (an owner action,
    // like the sibling reassign door). The receipt text never reaches the
    // client (the output_hash/agent_error shape law): only ok + receipt_id.
    (() => {
      const receiptId = receiptedWrite({
        projectId: p.id,
        cfqId: p.cfq_id,
        verb: "cancel", // widened HERE only - never a token scope
        tokenId: null, // the owner-human path (NULL = human/system)
        model: "owner-voice", // honest attribution (the ownerReassign sibling)
        userId: user.id,
        milestoneId: milestoneId!,
        receiptOutcome: "success",
        mutate: () => {
          insertMilestoneTransition({
            id: newId("mtr"),
            milestone_id: milestoneId!,
            project_id: p.id,
            transition: "cancelled",
            from_state: "claimed",
            to_state: "planned", // the milestone RETURNS TO OPEN
            agent_token_id: null,
            author_user_id: user.id,
            author_agent_name: null,
            reason: reason ?? "owner cancelled the claim (agent-assignment visibility door)",
          });
        },
      });
      return NextResponse.json({
        ok: true,
        milestone_id: milestoneId,
        receipt_id: receiptId,
        state: "planned",
        note: "Claim cancelled WITH a receipt (the CF-S48 event family - no silent kills); the milestone returned to open; the event row is the baton refire signal.",
      });
    })(),
  );
}
