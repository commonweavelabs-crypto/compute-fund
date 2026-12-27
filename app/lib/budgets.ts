// CF-S65 BUDGET BUCKETS (spec: docs/SPECS/GATEWAY-BROKER.md sec 3).
//
// The two-bucket budget: every funded milestone carries a budget split chosen
// by the creator at claim time - PLANNING (default 25%, flexible: chats,
// drafts, dead ends, research) + EXECUTION (default 75%, strict: the claimed
// milestone surface, metered, capped hard). The split IS the creator's: any
// value inside the 5..95 guardrails, never forced. Pushback (sec 3, verbatim
// intent): the execution bucket is strict because community money rides it;
// the planning bucket is loose because thinking is where quality is born.
//
// CAP LAW: overruns pause the bucket at cap (no silent burn) with a visible
// notice and a one-click top-up. Pause is a DERIVED read state (spent >= cap),
// never a stored flag - the only way a bucket "un-pauses" is a top-up, by
// construction (capState).
//
// MONEY SPINE: the receipts table stays the only spend record (the receipts
// law). Spend is read at check time from milestone-bound receipts; the
// read-side bucket tag maps the current corpus kinds (classify/bench =
// thinking, generation = building) until the gateway core (CF-S64) writes
// native bucket tags on every metered request. The mapping lives HERE and
// nowhere else.
import { db, newId } from "./db";

export const DEFAULT_PLANNING_SHARE = 0.25;
export const MIN_PLANNING_SHARE = 0.05;
export const MAX_PLANNING_SHARE = 0.95;
// The visible-notice threshold: at 80% of the cap the check state flips to
// 'warning' (the notice), before 'paused' at 100% (no silent burn).
export const WARNING_UTILISATION = 0.8;

// Read-side bucket tag over today's receipts kinds. ONE SOURCE: the gateway
// core (CF-S64) replaces this with native bucket tags at request time; until
// then a milestone's metered spend reads through this mapping and never
// claims otherwise.
export const PLANNING_KINDS = ["classify", "bench"] as const;

export type BudgetSplit = { planning_share: number; execution_share: number };
export type BudgetBuckets = {
  total_usd: number;
  planning_usd: number;
  execution_usd: number;
  split: BudgetSplit;
};
export type BudgetValidation =
  | { ok: true; total_usd: number; planning_share: number }
  | { ok: false; errors: string[] };

const round2 = (x: number): number => Math.round(x * 100) / 100;

export function isPlanningKind(kind: string): boolean {
  return (PLANNING_KINDS as readonly string[]).includes(kind);
}

// Guardrail validation - the split is the creator's, inside the guardrails; a
// bucket that cannot exist is not a budget. Errors name the law in plain words.
export function validateBudget(totalUsd: unknown, planningShare: unknown): BudgetValidation {
  const errors: string[] = [];
  const total = typeof totalUsd === "string" && (totalUsd as string).trim() !== ""
    ? Number((totalUsd as string).trim())
    : totalUsd;
  const share = typeof planningShare === "string" && (planningShare as string).trim() !== ""
    ? Number((planningShare as string).trim())
    : planningShare;
  if (typeof total !== "number" || !Number.isFinite(total) || total <= 0 || total > 1e9) {
    errors.push("total_usd must be a positive number (the community money riding this milestone).");
  }
  if (typeof share !== "number" || !Number.isFinite(share) || share < MIN_PLANNING_SHARE || share > MAX_PLANNING_SHARE) {
    errors.push(
      `planning_share must be between ${MIN_PLANNING_SHARE} and ${MAX_PLANNING_SHARE}: ` +
      "the split is the creator's, but both buckets must exist (planning margin, execution cap).",
    );
  }
  if (errors.length) return { ok: false, errors };
  return { ok: true, total_usd: round2(total as number), planning_share: share as number };
}

export function bucketsFrom(totalUsd: number, planningShare: number): BudgetBuckets {
  const share = Math.min(MAX_PLANNING_SHARE, Math.max(MIN_PLANNING_SHARE, planningShare));
  const planning = round2(totalUsd * share);
  // The execution bucket takes the remainder (never a double-rounding drift).
  return {
    total_usd: round2(totalUsd),
    planning_usd: planning,
    execution_usd: round2(totalUsd - planning),
    split: { planning_share: share, execution_share: round2(1 - share) },
  };
}

// -- metered spend (read side) -------------------------------------------------
export type BucketSpend = {
  planning_usd: number;
  execution_usd: number;
  planning_runs: number;
  execution_runs: number;
  runs: number;
};

// ONE SOURCE: milestone-bound receipts, split by the bucket tag. Zero-cost
// runs still count as their bucket's runs but add nothing to cost (the
// self-hosted/implied basis, CF-S24 law - the implied stamp is never cash).
export function bucketSpendFor(projectId: string, milestoneId: string): BucketSpend {
  const rows = db.prepare(
    "SELECT kind, cost_usd FROM receipts WHERE project_id = ? AND milestone_id = ?",
  ).all(projectId, milestoneId) as Array<{ kind: string; cost_usd: number }>;
  const out: BucketSpend = {
    planning_usd: 0, execution_usd: 0, planning_runs: 0, execution_runs: 0, runs: rows.length,
  };
  for (const r of rows) {
    if (isPlanningKind(r.kind)) {
      out.planning_usd += r.cost_usd;
      out.planning_runs += 1;
    } else {
      out.execution_usd += r.cost_usd;
      out.execution_runs += 1;
    }
  }
  out.planning_usd = round2(out.planning_usd);
  out.execution_usd = round2(out.execution_usd);
  return out;
}

// -- cap state (derived, never stored) ------------------------------------------
export type CapState = {
  state: "open" | "warning" | "paused";
  cap_usd: number;
  spent_usd: number;
  remaining_usd: number;
  utilisation: number;
  top_up_needed_usd: number;
  note: string;
};

export function capState(spend: BucketSpend, buckets: BudgetBuckets): CapState {
  const cap = buckets.execution_usd;
  const spent = spend.execution_usd;
  const remaining = round2(cap - spent);
  const utilisation = cap > 0 ? Number(Math.min(1, spent / cap).toFixed(4)) : 1;
  let state: CapState["state"];
  let note: string;
  if (spent >= cap) {
    state = "paused";
    note = "Execution cap reached: the key pauses at cap - no silent burn. Top up to continue.";
  } else if (utilisation >= WARNING_UTILISATION) {
    state = "warning";
    note = "Execution bucket near cap - top up before it pauses.";
  } else {
    state = "open";
    note = "Execution bucket open.";
  }
  return {
    state, cap_usd: cap, spent_usd: spent, remaining_usd: Math.max(0, remaining),
    utilisation, top_up_needed_usd: state === "paused" ? round2(spent - cap) : 0, note,
  };
}

// -- storage --------------------------------------------------------------------
export type BudgetBucketRow = {
  id: string;
  project_id: string;
  milestone_id: string;
  total_usd: number;
  planning_share: number;
  created_at: string;
  updated_at: string | null;
};

export function budgetBucketFor(milestoneId: string): BudgetBucketRow | undefined {
  return db.prepare("SELECT * FROM budget_buckets WHERE milestone_id = ?").get(milestoneId) as
    BudgetBucketRow | undefined;
}

export function setBudgetBucket(projectId: string, milestoneId: string, totalUsd: number, planningShare: number): BudgetBucketRow {
  const existing = budgetBucketFor(milestoneId);
  if (existing) {
    db.prepare("UPDATE budget_buckets SET total_usd = ?, planning_share = ?, updated_at = ? WHERE milestone_id = ?")
      .run(totalUsd, planningShare, new Date().toISOString(), milestoneId);
  } else {
    db.prepare(`INSERT INTO budget_buckets (id, project_id, milestone_id, total_usd, planning_share)
      VALUES (?, ?, ?, ?, ?)`).run(newId("bud"), projectId, milestoneId, totalUsd, planningShare);
  }
  return budgetBucketFor(milestoneId) as BudgetBucketRow;
}

// The one-click top-up (creator's own credits or the funder's): grows the
// total, never touches the split. Re-setting the split is a plain re-set.
export function topUpBudgetBucket(milestoneId: string, addUsd: number): BudgetBucketRow | null {
  const row = budgetBucketFor(milestoneId);
  if (!row) return null;
  const total = round2(row.total_usd + addUsd);
  db.prepare("UPDATE budget_buckets SET total_usd = ?, updated_at = ? WHERE milestone_id = ?")
    .run(total, new Date().toISOString(), milestoneId);
  return budgetBucketFor(milestoneId) as BudgetBucketRow;
}

// The full check payload: buckets + spend + derived cap state in one shape.
export function budgetSummary(projectId: string, milestoneId: string): Record<string, unknown> | null {
  const row = budgetBucketFor(milestoneId);
  if (!row) return null;
  const buckets = bucketsFrom(row.total_usd, row.planning_share);
  const spend = bucketSpendFor(projectId, milestoneId);
  return {
    milestone_id: milestoneId,
    project_id: projectId,
    buckets,
    spend,
    cap: capState(spend, buckets),
    default_split: { planning_share: DEFAULT_PLANNING_SHARE, execution_share: round2(1 - DEFAULT_PLANNING_SHARE) },
  };
}
