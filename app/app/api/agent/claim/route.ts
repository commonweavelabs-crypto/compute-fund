import { NextResponse } from "next/server";
import { newId, insertMilestoneTransition, milestoneStationFor } from "../../../../lib/db";
import {
  beginAgentWrite, withProjectWriteLock, receiptedWrite, AgentConflict, strField,
} from "../../../../lib/agent-api";

// CF-S13 step 2 (MCP spec section 3): claim a milestone - planned -> claimed.
// The claimant is the token's agent name under the owner (spec: "claimant =
// the token's agent name under the owner, claim date recorded"); the claim
// date is the transition row's ts. Money-side claim-valve regimes stay
// Phase-4 work (digest section 7): today the claim moves NO funds - it is a
// ledger event + receipt.
// The ownership gate (spec section 4) already ran in beginAgentWrite: claim
// is verified-owner-only (the claim law, digest section 6).
export async function POST(req: Request) {
  const gate = await beginAgentWrite(req, "claim");
  if (!gate.ok) return gate.res;
  const { auth, project, body } = gate.ctx;

  const errors: Array<{ field: string; rule: string }> = [];
  const milestoneId = strField(body, "milestone_id", errors, { required: true, max: 64 });
  if (errors.length) return NextResponse.json({ errors }, { status: 422 });

  try {
    return await withProjectWriteLock(project.id, () => {
      const st = milestoneStationFor(project.id, milestoneId!);
      // 404, ownership-safe: a milestone belonging to ANOTHER project reads
      // as unknown (never as "exists but not yours").
      if (!st) {
        return NextResponse.json({ error: "Unknown milestone for this project." }, { status: 404 });
      }
      if (st.state !== "planned") {
        throw new AgentConflict(
          `Milestone is in state '${String(st.state ?? "")}'; only planned milestones can be claimed (planned -> claimed).`
        );
      }
      const receiptId = receiptedWrite({
        projectId: project.id,
        cfqId: project.cfq_id,
        verb: "claim",
        tokenId: auth.tokenId,
        userId: auth.userId,
        milestoneId: milestoneId!,
        receiptOutcome: "success",
        mutate: () => {
          insertMilestoneTransition({
            id: newId("mtr"),
            milestone_id: milestoneId!,
            project_id: project.id,
            transition: "claimed",
            from_state: "planned",
            to_state: "claimed",
            agent_token_id: auth.tokenId,
            author_user_id: auth.userId,
            author_agent_name: auth.agentName, // the claimant, under the owner
          });
        },
      });
      return NextResponse.json({
        ok: true, receipt_id: receiptId, milestone_id: milestoneId,
        state: "claimed", claimant: auth.agentName,
      });
    });
  } catch (e) {
    if (e instanceof AgentConflict) return NextResponse.json({ error: e.reason }, { status: 409 });
    throw e;
  }
}