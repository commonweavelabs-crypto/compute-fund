// CF-S33 step 1 (V3-22, the self-funding answer): the PLATFORM OPERATIONS
// rail ONE SOURCE. Every platform service run (digest generation, insights,
// signal processing - and later services) is a SERVICE-RUN record = the
// metered receipt of the run's compute, shown on the ops line, aggregated as
// the platform's burn. Two rails, two meanings (the V3-22 law): the milestone
// timeline is creator work promise/proof; the operations rail is platform
// service truth. Funded by the platform pool (fee law) and platform donors,
// NEVER a project's stones.
//
// INSERT-ONLY: zero UPDATE/DELETE anywhere - a wrong record is corrected by a
// NEW run, never an edit. The write law (recordServiceRun) is LIB-LEVEL: no
// HTTP write door in step 1 - service runners are trusted server code, and
// agents NEVER self-report platform compute (the CF-S34 'agents never report
// their own runtime' law). The first end-to-end exercise = the CF-S30 step-2
// consumer (the digest generation pass); the gateway metering hook is the
// named future connection (recordServiceRun takes the metered values as
// parameters - the numbers come from the metered path when the rail goes
// live). Honest absences: no runs = zero totals + empty list, never
// invented; the funding side (platform pool / platform donors) stays absent
// until its rows ship - the rail never touches a project's stones.
import { db, newId, insertReceipt } from "./db";

export type ServiceRunRow = {
  id: string;
  project_id: string;
  kind: string;
  model: string;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
  detail: string;
  ran_at: string;
  receipt_id: string | null;
};

export type ServiceRunView = {
  id: string;
  kind: string;
  model: string;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
  detail: string;
  ran_at: string;
  receipt_id: string | null;
};

export type OpsRailTotals = {
  runs: number;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
};

export type OpsRailByKind = {
  kind: string;
  runs: number;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
};

function law(code: string, message: string): Error & { code: string } {
  const e = new Error(message) as Error & { code: string };
  e.code = code;
  return e;
}

// The validation rules (the 422 NAMING family: every rule names its field;
// the future consumer route maps a throw to the errors-array convention).
export const RUN_LIMITS = {
  kindMax: 100,
  modelMax: 200,
  detailMax: 2000,
} as const;

export type RecordRunInput = {
  projectId: string;
  kind: string;
  model: string;
  tokensIn: number;
  tokensOut: number;
  costUsd: number;
  detail: string;
};

function validateRun(a: RecordRunInput): void {
  const errors: Array<{ field: string; rule: string }> = [];
  const str = (field: string, value: unknown, max: number): string => {
    if (typeof value !== "string" || value.trim() === "") {
      errors.push({ field, rule: `required (max ${max} characters)` });
      return "";
    }
    const t = value.trim();
    if (t.length > max) {
      errors.push({ field, rule: `max ${max} characters (got ${t.length})` });
    }
    return t;
  };
  const nonNegInt = (field: string, value: unknown): number => {
    if (typeof value !== "number" || !Number.isInteger(value) || value < 0) {
      errors.push({ field, rule: "must be a non-negative integer" });
      return 0;
    }
    return value;
  };
  const nonNegNum = (field: string, value: unknown): number => {
    if (typeof value !== "number" || !Number.isFinite(value) || value < 0) {
      errors.push({ field, rule: "must be a non-negative number" });
      return 0;
    }
    return value;
  };
  str("kind", a.kind, RUN_LIMITS.kindMax);
  str("model", a.model, RUN_LIMITS.modelMax);
  str("detail", a.detail, RUN_LIMITS.detailMax);
  nonNegInt("tokens_in", a.tokensIn);
  nonNegInt("tokens_out", a.tokensOut);
  nonNegNum("cost_usd", a.costUsd);
  if (errors.length) {
    const named = errors.map((e) => `${e.field}: ${e.rule}`).join("; ");
    throw law("invalid_run", `Service run rejected - ${named}.`);
  }
}

// The write law: the run row + the metered receipt, ONE atomic window
// (BEGIN IMMEDIATE - the publishDigest shape). The receipt stamps the run's
// compute (kind 'service_run', the metered tokens/cost, milestone_id NULL =
// the documented platform-ops precedent: 'NULL = not milestone-bound, e.g.
// platform ops'; agent_token_id NULL - the platform path is not an agent
// write; output_hash srv:<id>:recorded). The run row links its receipt.
export function recordServiceRun(a: RecordRunInput): { run: ServiceRunRow; receiptId: string } {
  validateRun(a);
  const project = db
    .prepare("SELECT cfq_id FROM projects WHERE id = ?")
    .get(a.projectId) as { cfq_id: string } | undefined;
  if (!project) throw law("unknown_project", "Unknown project.");
  const runId = newId("srv");
  const receiptId = newId("rcp");
  const now = new Date().toISOString();
  db.exec("BEGIN IMMEDIATE");
  try {
    insertReceipt({
      id: receiptId,
      project_id: a.projectId,
      cfq_id: project.cfq_id,
      ts: now,
      model: a.model.trim(),
      kind: "service_run",
      tokens_in: a.tokensIn,
      tokens_out: a.tokensOut,
      cost_usd: a.costUsd,
      outcome: "success",
      output_hash: `srv:${runId}:recorded`,
      api_key_id: null,
      agent_token_id: null,
      milestone_id: null,
    });
    db.prepare(
      `INSERT INTO service_runs
       (id, project_id, kind, model, tokens_in, tokens_out, cost_usd, detail, ran_at, receipt_id)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`
    ).run(
      runId,
      a.projectId,
      a.kind.trim(),
      a.model.trim(),
      a.tokensIn,
      a.tokensOut,
      a.costUsd,
      a.detail.trim(),
      now,
      receiptId
    );
    db.exec("COMMIT");
  } catch (e) {
    try {
      db.exec("ROLLBACK");
    } catch {
      /* transaction already gone */
    }
    throw e;
  }
  const run = serviceRunById(runId) as ServiceRunRow;
  return { run, receiptId };
}

export function serviceRunById(id: string): ServiceRunRow | undefined {
  return db
    .prepare("SELECT * FROM service_runs WHERE id = ?")
    .get(id) as ServiceRunRow | undefined;
}

// The wire shape.
export function opsRailViewOf(row: ServiceRunRow): ServiceRunView {
  return {
    id: row.id,
    kind: row.kind,
    model: row.model,
    tokens_in: row.tokens_in,
    tokens_out: row.tokens_out,
    cost_usd: row.cost_usd,
    detail: row.detail,
    ran_at: row.ran_at,
    receipt_id: row.receipt_id,
  };
}

// The read law: the project's ops line - runs newest-first (ran_at DESC,
// rowid DESC - the events-table rowid law) + the platform-burn aggregation
// (totals + per-kind breakdown). Honest absence: a project with no runs
// serves zero totals + an empty list (never invented).
export function opsRailForProject(projectId: string): {
  runs: ServiceRunRow[];
  totals: OpsRailTotals;
  by_kind: OpsRailByKind[];
} {
  const runs = db
    .prepare(
      `SELECT * FROM service_runs WHERE project_id = ?
       ORDER BY ran_at DESC, rowid DESC`
    )
    .all(projectId) as ServiceRunRow[];
  const t = db
    .prepare(
      `SELECT COUNT(*) AS runs,
              COALESCE(SUM(tokens_in), 0) AS tokens_in,
              COALESCE(SUM(tokens_out), 0) AS tokens_out,
              COALESCE(SUM(cost_usd), 0) AS cost_usd
       FROM service_runs WHERE project_id = ?`
    )
    .get(projectId) as { runs: number; tokens_in: number; tokens_out: number; cost_usd: number };
  const byKind = db
    .prepare(
      `SELECT kind,
              COUNT(*) AS runs,
              COALESCE(SUM(tokens_in), 0) AS tokens_in,
              COALESCE(SUM(tokens_out), 0) AS tokens_out,
              COALESCE(SUM(cost_usd), 0) AS cost_usd
       FROM service_runs WHERE project_id = ?
       GROUP BY kind ORDER BY runs DESC, kind`
    )
    .all(projectId) as OpsRailByKind[];
  return {
    runs,
    totals: {
      runs: t.runs,
      tokens_in: t.tokens_in,
      tokens_out: t.tokens_out,
      cost_usd: t.cost_usd,
    },
    by_kind: byKind,
  };
}