import { NextResponse } from "next/server";
import { requireAdmin } from "../../../../lib/admin";
import {
  KILL_SWITCH_FLAG, setPlatformFlag, clearPlatformFlag, killSwitchState,
} from "../../../../lib/community-gate";

// CF-S81 (spec of record: docs/SPECS/SELF-IMPROVING-LOOP.md sec 5): the
// platform flags door - the honest-off kill-switch is SET and CLEARED here.
// "Any agent-authored proposal wave can be paused by one platform flag (the
// honest-off law) - set once, tested, never needed so far."
//
// THE DOOR LAW: the CF-S15 admin gate (ONE gate, per-request re-check). A
// platform-wide flag has no single project owner - the admin IS the
// platform's own door (the claim note's "owner-or-admin" narrows to admin;
// interpretation recorded on the ledger row). Never an agent token: the
// agent-proposal paths CHECK the flag (lib/community-gate
// agentProposalsPaused), they never SET it.
//
// v1 carries exactly ONE flag name ('agent-proposals-paused'); any other
// name is a structured 400 (honest absence - the flag vocabulary grows by
// recorded decision, never by accident).
export async function GET() {
  const gate = await requireAdmin();
  if ("error" in gate) return NextResponse.json({ error: gate.error }, { status: gate.status });
  return NextResponse.json({ flags: [killSwitchState()], laws: {
    kill_switch: `The flag '${KILL_SWITCH_FLAG}' pauses ALL agent-proposal activity (the signal-pipe authoring path AND the agent propose verb). Set once, tested, never needed so far.`,
    mark_never_delete: "Clearing stamps cleared_at; the row stays (the CF-S86 X-button precedent).",
  } });
}

export async function POST(req: Request) {
  const gate = await requireAdmin();
  if ("error" in gate) return NextResponse.json({ error: gate.error }, { status: gate.status });

  let body: Record<string, unknown>;
  try {
    body = (await req.json()) as Record<string, unknown>;
  } catch {
    return NextResponse.json({ error: "Body must be JSON." }, { status: 400 });
  }

  const name = typeof body.name === "string" ? body.name.trim() : "";
  if (name !== KILL_SWITCH_FLAG) {
    return NextResponse.json(
      { error: `Unknown platform flag. v1 carries exactly one: '${KILL_SWITCH_FLAG}'. The flag vocabulary grows by recorded decision, never by accident.` },
      { status: 400 }
    );
  }

  const action = body.action === "clear" ? "clear" : "set";
  if (action === "clear") {
    const state = clearPlatformFlag({ name, clearedBy: gate.user.id });
    return NextResponse.json({ ok: true, action: "cleared", flag: state });
  }

  const note = typeof body.note === "string" && body.note.trim() ? body.note.trim().slice(0, 500) : null;
  const state = setPlatformFlag({ name, setBy: gate.user.id, note });
  return NextResponse.json({ ok: true, action: "set", flag: state });
}