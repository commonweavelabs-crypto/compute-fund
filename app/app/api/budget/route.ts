// CF-S65 (spec: docs/SPECS/GATEWAY-BROKER.md sec 3): the budget set/check API
// surface. POST sets the two-bucket split for a claimed milestone (the
// creator's split, guardrails only - never forced); GET is the check door:
// buckets + metered spend + the derived cap state, read-only.
import { NextResponse } from "next/server";
import { db } from "../../../lib/db";
import { currentUser } from "../../../lib/auth";
import { milestoneIdExistsForProject } from "../../../lib/milestones";
import {
  budgetSummary, setBudgetBucket, validateBudget, DEFAULT_PLANNING_SHARE,
  MIN_PLANNING_SHARE, MAX_PLANNING_SHARE,
} from "../../../lib/budgets";

type ProjectRow = { id: string; owner_id: string };
type NumBody = { projectId?: unknown; milestoneId?: unknown; total_usd?: unknown; planning_share?: unknown };

const noStore = { "cache-control": "no-store" };

export async function GET(req: Request) {
  const url = new URL(req.url);
  const milestoneId = url.searchParams.get("milestone") ?? "";
  const projectId = url.searchParams.get("project") ?? "";
  if (!milestoneId || !projectId) {
    return NextResponse.json({ error: "Pass 'project' and 'milestone'." }, { status: 400, headers: noStore });
  }
  const project = db.prepare("SELECT id, owner_id FROM projects WHERE id = ?").get(projectId) as ProjectRow | undefined;
  if (!project) return NextResponse.json({ error: "Unknown project." }, { status: 404, headers: noStore });
  const row = budgetSummary(project.id, milestoneId);
  if (!row) {
    return NextResponse.json(
      { error: `No budget set for milestone \"${milestoneId}\" yet - the honest absence, never a guessed bucket.` },
      { status: 404, headers: noStore },
    );
  }
  return NextResponse.json({ ...row, about: "The two-bucket budget: planning (flexible, metered) + execution (strict, capped). Spend reads from milestone-bound receipts; pause-at-cap is derived, never stored." }, { headers: noStore });
}

// The creator (project owner) sets the split. Re-setting adjusts the state
// row; spend history is untouched (receipts are append-only, always).
export async function POST(req: Request) {
  const user = await currentUser();
  if (!user) return NextResponse.json({ error: "Sign in first." }, { status: 401, headers: noStore });
  const body = (await req.json().catch(() => ({}))) as NumBody;
  const projectId = typeof body.projectId === "string" ? body.projectId : "";
  const milestoneId = typeof body.milestoneId === "string" ? body.milestoneId : "";
  if (!projectId || !milestoneId) {
    return NextResponse.json({ error: "Pass 'projectId' and 'milestoneId'." }, { status: 400, headers: noStore });
  }
  const project = db.prepare("SELECT id, owner_id FROM projects WHERE id = ?").get(projectId) as ProjectRow | undefined;
  if (!project) return NextResponse.json({ error: "Unknown project." }, { status: 404, headers: noStore });
  if (project.owner_id !== (user as { id: string }).id) {
    return NextResponse.json({ error: "Only the project owner sets its milestones' budgets." }, { status: 403, headers: noStore });
  }
  // ONE SOURCE: the same law as the gateway's X-CF-Milestone binding - a real
  // milestone of this project (spine id OR ledger row), never an invented one.
  if (!milestoneIdExistsForProject(project.id, milestoneId)) {
    return NextResponse.json(
      { error: `Unknown milestone \"${milestoneId}\" for this project: budgets ride real claimed milestones only.` },
      { status: 400, headers: noStore },
    );
  }
  const v = validateBudget(body.total_usd, body.planning_share ?? DEFAULT_PLANNING_SHARE);
  if (!v.ok) return NextResponse.json({ error: v.errors.join(" "), errors: v.errors }, { status: 400, headers: noStore });
  setBudgetBucket(project.id, milestoneId, v.total_usd, v.planning_share);
  const summary = budgetSummary(project.id, milestoneId);
  return NextResponse.json({
    ok: true,
    ...summary,
    law: `The split is the creator's (default 25/75 planning/execution, adjustable ${MIN_PLANNING_SHARE}..${MAX_PLANNING_SHARE}); the execution bucket caps hard and pauses at cap with a one-click top-up. Spend reads from receipts - funding still releases on receipts, never on usage.`,
  }, { headers: noStore });
}
