import { NextResponse } from "next/server";
import { newId, insertMilestoneTransition, milestoneStationFor } from "../../../../lib/db";
import { beginAgentWrite, withProjectWriteLock, receiptedWrite, strField } from "../../../../lib/agent-api";

// CF-S13 step 2 (MCP spec section 3): append a note to a milestone - the
// [VOICE] layer, agent-drafted, stored with the author badge (the token's
// agent name + the human behind it ride on the transition row). A note does
// NOT move the state machine: from_state = to_state = the current state; the
// note is an append-only row on the transition spine. Notes are admissible on
// every state (post-hoc notes on delivered work are the point of the layer).
export async function POST(req: Request) {
  const gate = await beginAgentWrite(req, "note");
  if (!gate.ok) return gate.res;
  const { auth, project, body } = gate.ctx;

  const errors: Array<{ field: string; rule: string }> = [];
  const milestoneId = strField(body, "milestone_id", errors, { required: true, max: 64 });
  const note = strField(body, "note", errors, { required: true, max: 4000 });
  if (errors.length) return NextResponse.json({ errors }, { status: 422 });

  return withProjectWriteLock(project.id, () => {
    const st = milestoneStationFor(project.id, milestoneId!);
    if (!st) {
      return NextResponse.json({ error: "Unknown milestone for this project." }, { status: 404 });
    }
    const curState = String(st.state ?? "");
    let noteId = "";
    const receiptId = receiptedWrite({
      projectId: project.id,
      cfqId: project.cfq_id,
      verb: "note",
      tokenId: auth.tokenId,
      userId: auth.userId,
      milestoneId: milestoneId!,
      receiptOutcome: "success",
      mutate: () => {
        noteId = insertMilestoneTransition({
          id: newId("mtr"),
          milestone_id: milestoneId!,
          project_id: project.id,
          transition: "noted",
          from_state: curState,
          to_state: curState, // a note never moves the state machine
          agent_token_id: auth.tokenId,
          author_user_id: auth.userId,
          author_agent_name: auth.agentName, // the author badge
          note: note!,
        });
      },
    });
    return NextResponse.json({
      ok: true, receipt_id: receiptId, milestone_id: milestoneId,
      note_id: noteId, state: curState,
    });
  });
}