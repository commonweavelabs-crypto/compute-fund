import { NextResponse } from "next/server";
import { newId, insertMilestone, insertMilestoneTransition } from "../../../../lib/db";
import {
  beginAgentWrite, withProjectWriteLock, receiptedWrite,
  strField, strArrayField, numField,
} from "../../../../lib/agent-api";
// CF-S86: the optional skill_recs field (spec MILESTONE-SKILL-TAGS.md) -
// validation + typed-record insertion live in ONE SOURCE (lib/skill-tags).
import { validateSkillRecs, makeSkillTagRecs, insertSkillTags } from "../../../../lib/skill-tags";
// CF-S81: the honest-off law (SELF-IMPROVING-LOOP.md sec 5) - ONE platform
// flag pauses ALL agent-proposal activity; the propose verb is one of them.
import { agentProposalsPaused } from "../../../../lib/community-gate";

// CF-S13 step 2 (MCP spec sections 3/5 + section 8 build order): propose a
// milestone. An agent appends a STATION to a project's milestone spine:
// - UNCLAIMED project  -> state 'community-proposal' (the open gates: anyone's
//   agent may propose; the station is queued for the eventual owner).
// - claimed project    -> state 'planned' (owner-only per the ownership gate:
//   community proposals from strangers are the endorsement queue, not a
//   free-for-all - spec section 4).
// Every proposal carries mark 'proposal' and lands as an append-only
// receipts row (kind 'milestone') + events row (kind 'milestone') - no
// receipt-less mutation, ever (digest section 3). The [AUTO] fields are
// infrastructure-written; the creator-facing copy is the [VOICE] layer.
export async function POST(req: Request) {
  const gate = await beginAgentWrite(req, "propose");
  if (!gate.ok) return gate.res;
  const { auth, project, body } = gate.ctx;

  // CF-S81 honest-off law (SELF-IMPROVING-LOOP.md sec 5): ONE platform flag
  // pauses ALL agent-proposal activity. Checked after the auth laws (401/404
  // first - identity before state) and before any validation or spine write.
  // 423 Locked: the operation is locked by a platform flag, not by the
  // caller's identity. The refusal NAMES the law - never silent.
  const paused = agentProposalsPaused();
  if (paused) {
    return NextResponse.json(
      { error: paused.refusal, flag: { name: paused.flag.name, set_at: paused.flag.set_at, set_by: paused.flag.set_by } },
      { status: 423 }
    );
  }

  const errors: Array<{ field: string; rule: string }> = [];
  const title = strField(body, "title", errors, { required: true, max: 200 });
  const intent = strField(body, "intent", errors, { required: true, max: 4000 });
  const doneCriteria = strField(body, "done_criteria", errors, { required: true, max: 2000 });
  const questionList = strArrayField(body, "question_list", errors, { max: 500, maxItems: 50 });
  const budgetClaimed = numField(body, "budget_claimed", errors, { min: 0, max: 1e9 }) ?? 0;
  const falsifiedBy = strField(body, "falsified_by", errors, { max: 2000 });
  // CF-S86 (MILESTONE-SKILL-TAGS.md sec 1/5): the OPTIONAL skill_recs field -
  // open, not required; advisory forever, tags verify nothing. Typed records
  // (skill/added_by/added_at/removed_at) land via lib/skill-tags.
  const skillRecs = validateSkillRecs(body, errors);
  if (errors.length) return NextResponse.json({ errors }, { status: 422 });

  const state = project.claimed === 0 ? "community-proposal" : "planned";
  const milestoneId = newId("msn");

  return withProjectWriteLock(project.id, () => {
    const receiptId = receiptedWrite({
      projectId: project.id,
      cfqId: project.cfq_id,
      verb: "propose",
      tokenId: auth.tokenId,
      userId: auth.userId,
      milestoneId,
      receiptOutcome: "success",
      mutate: () => {
        insertMilestone({
          id: milestoneId,
          project_id: project.id,
          title: title!,
          intent: intent!,
          question_list: JSON.stringify(questionList ?? []),
          budget_claimed: budgetClaimed,
          done_criteria: doneCriteria!,
          falsified_by: falsifiedBy,
          mark: "proposal",
          author_token_id: auth.tokenId,
          author_user_id: auth.userId,
          author_agent_name: auth.agentName,
        });
        insertSkillTags(project.id, milestoneId,
          makeSkillTagRecs(skillRecs, auth.agentName ?? `user:${auth.userId}`));
        insertMilestoneTransition({
          id: newId("mtr"),
          milestone_id: milestoneId,
          project_id: project.id,
          transition: "proposed",
          from_state: null,
          to_state: state,
          agent_token_id: auth.tokenId,
          author_user_id: auth.userId,
          author_agent_name: auth.agentName,
        });
      },
    });
    return NextResponse.json({
      ok: true, receipt_id: receiptId, milestone_id: milestoneId, state,
    });
  });
}