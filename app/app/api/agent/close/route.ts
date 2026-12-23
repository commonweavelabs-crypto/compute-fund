import { NextResponse } from "next/server";
import { newId, insertMilestoneTransition, milestoneStationFor, mintFailureAnalysis } from "../../../../lib/db";
import {
  beginAgentWrite, withProjectWriteLock, receiptedWrite, AgentConflict,
  strField, strArrayField, enumField,
} from "../../../../lib/agent-api";

// CF-S13 step 2 (MCP spec section 3): close a milestone - claimed ->
// delivered/failed. THE PROOF LAW: close REQUIRES proof - a commit URL, a
// live page, or a file path (the ledger's own rule, ledger file section 3).
// Without proof the server refuses with a 4XX naming the rule. Cancel is NOT
// agent-writable (cancel-never-delete is an owner/human action with a reason
// string) - there is no cancel verb here, by design.
// A3 hook: outcome=failure mints the public failure-analysis receipt
// (P2-09 machinery). falsified_by is COPIED from the project's CFQ field of
// record - the body can never supply it (the P2-09 law, verbatim).
export async function POST(req: Request) {
  const gate = await beginAgentWrite(req, "close");
  if (!gate.ok) return gate.res;
  const { auth, project, body } = gate.ctx;

  const errors: Array<{ field: string; rule: string }> = [];
  const milestoneId = strField(body, "milestone_id", errors, { required: true, max: 64 });
  // proof_url: custom rule line - the refusal must NAME the rule (spec 3).
  const proofRaw = body.proof_url;
  const proofUrl = typeof proofRaw === "string" ? proofRaw.trim() : "";
  if (!proofUrl) {
    errors.push({
      field: "proof_url",
      rule: "proof required - a commit URL, a live page, or a file path. The ledger's own rule: no proof, no close (MCP spec section 3).",
    });
  } else if (proofUrl.length > 2000) {
    errors.push({ field: "proof_url", rule: "max 2000 characters" });
  }
  const outcome = enumField(body, "outcome", errors, ["delivered", "failure"], { required: true });
  const workNotes = strField(body, "work_notes", errors, { max: 4000 });
  const outputs = strArrayField(body, "outputs", errors, { max: 200, maxItems: 20 });
  if (errors.length) return NextResponse.json({ errors }, { status: 422 });

  const finalState = outcome === "failure" ? "failed" : "delivered";

  try {
    return await withProjectWriteLock(project.id, () => {
      const st = milestoneStationFor(project.id, milestoneId!);
      if (!st) {
        return NextResponse.json({ error: "Unknown milestone for this project." }, { status: 404 });
      }
      if (st.state !== "claimed") {
        throw new AgentConflict(
          `Milestone is in state '${String(st.state ?? "")}'; only claimed milestones can be closed (claimed -> delivered/failed).`
        );
      }
      let fanId: string | null = null;
      const receiptId = receiptedWrite({
        projectId: project.id,
        cfqId: project.cfq_id,
        verb: "close",
        tokenId: auth.tokenId,
        userId: auth.userId,
        milestoneId: milestoneId!,
        receiptOutcome: outcome === "failure" ? "failure" : "success",
        mutate: () => {
          insertMilestoneTransition({
            id: newId("mtr"),
            milestone_id: milestoneId!,
            project_id: project.id,
            transition: "closed",
            from_state: "claimed",
            to_state: finalState,
            agent_token_id: auth.tokenId,
            author_user_id: auth.userId,
            author_agent_name: auth.agentName,
            proof_url: proofUrl,
            work_notes: workNotes,
            outputs: outputs ? JSON.stringify(outputs) : null,
            outcome,
          });
          if (outcome === "failure") {
            // A3 hook: falsified work gets PUBLISHED, not quietly deleted.
            fanId = mintFailureAnalysis({
              project_id: project.id,
              cfq_id: project.cfq_id,
              milestone: milestoneId!,
              attempted: String(st.title ?? ""),
              found: workNotes || "(no work notes supplied)",
              falsified_by: project.falsified_by ?? "", // the record, never the body
              aftermath: null,
              author_id: auth.userId,
            });
          }
        },
      });
      return NextResponse.json({
        ok: true, receipt_id: receiptId, milestone_id: milestoneId, state: finalState,
        ...(fanId ? { failure_analysis_id: fanId } : {}),
      });
    });
  } catch (e) {
    if (e instanceof AgentConflict) return NextResponse.json({ error: e.reason }, { status: 409 });
    throw e;
  }
}