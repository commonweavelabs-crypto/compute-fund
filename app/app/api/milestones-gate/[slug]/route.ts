import { NextResponse } from "next/server";
import { db } from "../../../../lib/db";
import { currentUser } from "../../../../lib/auth";
import { evaluateProposal, killSwitchState, type GateState } from "../../../../lib/community-gate";
// CF-S81 STEP 2 (spec of record: docs/SPECS/SELF-IMPROVING-LOOP.md sec 4 +
// sec 5; ledger row CF-S81): the community gate read door. The laws live in
// lib/community-gate.ts (ONE SOURCE - step 1): this route NEVER re-implements
// a door, never counts a flag itself, never mints a card - it enumerates the
// ids the gate has something to say about and evaluates each through
// evaluateProposal, the aggregate. The surfaces (milestone cards, the
// proposal page) render this payload honestly; the server enforces.
//
// Selectivity law of record (recorded on the ledger row): gates carries
// EXACTLY the milestones where the gate has something to say -
//   - every spine station of the project (the proposal domain, spec sec 4),
//   - every milestone carrying >= 1 kind='flag' comment (both domains - a
//     flag can sit on a ledger row),
//   - every milestone with an open platform-scope decision.
// A row with no gate activity is ABSENT (honest absence - the endpoint never
// invents a gate state; the quiet-veto verdict is the PROPOSAL law - spec
// 4c - and applying it to every quiet row would be noise, not signal).
//
// The kill_switch is platform-wide state (the honest-off, sec 5) and is
// ALWAYS reported - it pauses ALL agent-proposal activity, so every surface
// deserves to see it.
//
// pubproj laws verbatim (the decisions-route pattern): unknown and
// takedown-hidden are both a plain 404; a draft is private to its owner.
// RECORDED INTERPRETATION: the draft branch's currentUser read is
// try/catch-wrapped - outside a request context (the harness driver) it
// reads as a stranger (the honest direction), never throws.
export async function GET(_req: Request, ctx: { params: Promise<{ slug: string }> }) {
  const { slug } = await ctx.params;
  const project = db
    .prepare("SELECT id, status, hidden_at, owner_id FROM projects WHERE slug = ?")
    .get(slug) as
    | { id: string; status: string | null; hidden_at: string | null; owner_id: string | null }
    | undefined;
  if (!project || project.hidden_at) {
    return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  }
  if (project.status === "draft") {
    let user: { id: string } | null = null;
    try {
      user = (await currentUser()) as { id: string } | null;
    } catch {
      user = null; // no request context = stranger (the honest direction)
    }
    if (!user || user.id !== project.owner_id) {
      return NextResponse.json({ error: "Unknown project." }, { status: 404 });
    }
  }

  // The ids the gate has something to say about (enumeration only - the
  // counting and the verdicts are the lib's, ONE SOURCE):
  //   flagged spine-or-ledger ids (kind='flag' on the CF-S29 spine),
  //   open platform-scope decisions (the CF-S35 spine),
  //   every spine station (the proposal domain).
  const flagged = db
    .prepare(
      `SELECT DISTINCT milestone_id AS mid FROM milestone_comments
       WHERE project_id = ? AND kind = 'flag'`
    )
    .all(project.id) as { mid: string }[];
  const openVotes = db
    .prepare(
      `SELECT DISTINCT milestone_id AS mid FROM milestone_decisions
       WHERE project_id = ? AND scope = 'platform' AND status = 'pending'`
    )
    .all(project.id) as { mid: string }[];
  const stations = db
    .prepare("SELECT id AS mid FROM milestones WHERE project_id = ?")
    .all(project.id) as { mid: string }[];

  const ids = new Set<string>();
  for (const r of [...flagged, ...openVotes, ...stations]) ids.add(r.mid);

  // ONE SOURCE: evaluateProposal is the aggregate (kill switch + three
  // doors + the verdict law). This route adds no law of its own.
  const gates: Record<string, GateState> = {};
  for (const id of ids) {
    gates[id] = evaluateProposal(project.id, id);
  }

  return NextResponse.json(
    { kill_switch: killSwitchState(), gates },
    { headers: { "Cache-Control": "no-store" } }
  );
}