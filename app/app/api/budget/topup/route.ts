// CF-S65 (spec: docs/SPECS/GATEWAY-BROKER.md sec 3): the one-click top-up.
// The cap pause clears only through a top-up (creator credits or a funder) -
// the derived cap state recomputes immediately after the total grows. Owner
// law: only the project owner tops up its milestones' buckets.
import { NextResponse } from "next/server";
import { db } from "../../../../lib/db";
import { currentUser } from "../../../../lib/auth";
import { budgetSummary, topUpBudgetBucket } from "../../../../lib/budgets";

type ProjectRow = { id: string; owner_id: string };
type TopUpBody = { projectId?: unknown; milestoneId?: unknown; add_usd?: unknown };

const noStore = { "cache-control": "no-store" };

export async function POST(req: Request) {
  const user = await currentUser();
  if (!user) return NextResponse.json({ error: "Sign in first." }, { status: 401, headers: noStore });
  const body = (await req.json().catch(() => ({}))) as TopUpBody;
  const projectId = typeof body.projectId === "string" ? body.projectId : "";
  const milestoneId = typeof body.milestoneId === "string" ? body.milestoneId : "";
  const add = typeof body.add_usd === "string" && (body.add_usd as string).trim() !== ""
    ? Number((body.add_usd as string).trim())
    : body.add_usd;
  if (!projectId || !milestoneId) {
    return NextResponse.json({ error: "Pass 'projectId' and 'milestoneId'." }, { status: 400, headers: noStore });
  }
  if (typeof add !== "number" || !Number.isFinite(add) || add <= 0) {
    return NextResponse.json({ error: "add_usd must be a positive number." }, { status: 400, headers: noStore });
  }
  const project = db.prepare("SELECT id, owner_id FROM projects WHERE id = ?").get(projectId) as ProjectRow | undefined;
  if (!project) return NextResponse.json({ error: "Unknown project." }, { status: 404, headers: noStore });
  if (project.owner_id !== (user as { id: string }).id) {
    return NextResponse.json({ error: "Only the project owner tops up its milestones' buckets." }, { status: 403, headers: noStore });
  }
  const row = topUpBudgetBucket(milestoneId, add);
  if (!row) {
    return NextResponse.json({ error: "No budget set for this milestone yet - set one first." }, { status: 404, headers: noStore });
  }
  const summary = budgetSummary(project.id, milestoneId);
  return NextResponse.json({
    ok: true,
    added_usd: add,
    ...summary,
    note: "Top-up grows the total and clears the cap pause immediately (pause is derived, never stored). Funding still releases on receipts, never on usage.",
  }, { headers: noStore });
}
