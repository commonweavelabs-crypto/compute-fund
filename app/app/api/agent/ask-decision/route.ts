import { NextResponse } from "next/server";
import {
  beginAgentWrite, withProjectWriteLock, strField, strArrayField, enumField,
} from "../../../../lib/agent-api";
import {
  openDecision, DECISION_KINDS, QUESTION_MIN, QUESTION_MAX,
  OPTIONS_MIN, OPTIONS_MAX, OPTION_MAX, type DecisionKind,
} from "../../../../lib/decisions";
import { milestoneIdExistsForProject } from "../../../../lib/milestones";

// CF-S35 step 3 (spec V3-24 AGENT PROTOCOL): ask_decision - the agent-stall
// door. When an agent is blocked waiting for the owner's answer, it opens a
// decision card on the milestone, so the stall renders as visible work state
// instead of silence ("the 'is Quinn blocked?' signal becomes visible work
// state"). The laws ride the ONE SOURCES: beginAgentWrite (the full gate
// chain - honeypot, auth, one-project, scope, verified-owner, rate),
// lib/decisions.ts openDecision (the decision spine - the lib's NAMED join:
// "the agent ask_decision verb joins here in a named later step via
// openedByAgentTokenId"), milestoneIdExistsForProject (the spine-or-ledger
// milestone law - the manage-door precedent).
//
// Recorded interpretations (claim 9f58ad9):
// (a) the ask is OWNER-scoped - the question is addressed to the owner
//     (V3-24.1 owner-private; the community never sees it); community-scope
//     open stays the owner-credentialed manage door.
// (b) receipt-only: the events CHECK law is milestone kinds - decision
//     mutations stamp receipts (the step-1 precedent), no events row.
// (c) the 72h window is the step-1 openDecision default - never a second
//     window.
// (d) the response carries the decision view flat ({ok, id, question, kind,
//     options, milestone_id, scope, status, window_closes_at}); the spec
//     names {id, question, options[], kind} - the extras are honest context.
export async function POST(req: Request) {
  const gate = await beginAgentWrite(req, "ask_decision");
  if (!gate.ok) return gate.res;
  const { auth, project, body } = gate.ctx;

  const errors: Array<{ field: string; rule: string }> = [];
  const milestoneId = strField(body, "milestone_id", errors, { required: true, max: 64 });
  const question = strField(body, "question", errors, { required: true, max: QUESTION_MAX });
  const kind = enumField(body, "kind", errors, DECISION_KINDS, { required: true }) as DecisionKind | null;
  let options: string[] | null = null;
  if (kind === "choice") {
    options = strArrayField(body, "options", errors, { required: true, max: OPTION_MAX, maxItems: OPTIONS_MAX });
    if (options && options.length < OPTIONS_MIN) {
      errors.push({ field: "options", rule: `a choice decision needs ${OPTIONS_MIN}-${OPTIONS_MAX} options (got ${options.length})` });
      options = null;
    }
  }
  if (question && question.trim().length < QUESTION_MIN) {
    errors.push({ field: "question", rule: `required (min ${QUESTION_MIN} characters)` });
  }
  if (errors.length) return NextResponse.json({ errors }, { status: 422 });

  try {
    return await withProjectWriteLock(project.id, () => {
      // The manage-door precedent: spine OR ledger, ownership-safe (a
      // foreign milestone reads as unknown, never as "exists but not yours").
      if (!milestoneIdExistsForProject(project.id, milestoneId!)) {
        return NextResponse.json(
          { error: "That milestone is not on this project (spine or ledger)." }, { status: 400 }
        );
      }
      const d = openDecision({
        projectId: project.id,
        milestoneId: milestoneId!,
        scope: "owner",
        question: question!.trim(),
        kind: kind!,
        options: options ?? [],
        openedByUserId: auth.userId,
        openedByAgentTokenId: auth.tokenId,
      });
      return NextResponse.json({
        ok: true,
        id: d.id,
        question: d.question,
        kind: d.kind,
        options: JSON.parse(d.options) as string[],
        milestone_id: d.milestone_id,
        scope: d.scope,
        status: d.status,
        window_closes_at: d.window_closes_at,
      });
    });
  } catch (e) {
    // openDecision's own laws are the backstop (the route validates first -
    // the defense-in-depth convention); every refusal NAMES the rule.
    const msg = e instanceof Error ? e.message : "The decision door refused the call.";
    return NextResponse.json({ error: msg }, { status: 400 });
  }
}