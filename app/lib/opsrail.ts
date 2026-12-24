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
import { publicViewOf, sponsorById } from "./sponsors";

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

// ---- CF-S43 step 1: the SPONSOR SPOTLIGHT (spec §4.4 + §3) ----
// A sponsor gift (NVIDIA Inception / MS for Startups class credits) is a
// PLATFORM-LEVEL DISCLOSURE record: NOT a service run (the service truth
// above is untouched), NOT a donation (no project's stones - anti-capture
// §3), and NO compute receipt is minted (the CF-S41 money law: the receipts
// law is the compute record). The badge law renders through publicViewOf -
// THE ONE SOURCE, consumed never reimplemented (the CF-S42 precedent).

export type SponsorGiftRow = {
  id: string;
  sponsor_id: string;
  program: string | null;
  amount_usd: number;
  note: string | null;
  received_at: string;
};

// The render shape of publicViewOf (§4.1 badge law). An unresolvable sponsor
// (row drift - SQLite FKs are not enforced in this codebase) serves honest
// absence: nulls + verified false, never invented.
export type SponsorBadgeView = {
  slug: string | null;
  legal_name: string | null;
  verified: boolean;
  verified_at?: string | null;
  logo_path: string | null;
};

export type SponsorGiftView = {
  id: string;
  program: string | null;
  amount_usd: number;
  note: string | null;
  received_at: string;
  sponsor: SponsorBadgeView;
};

export type SponsorSupportView = {
  gifts: SponsorGiftView[];
  totals: { gifts: number; amount_usd: number };
};

// The validation rules (the 422 NAMING family - the invalid_run precedent).
export const GIFT_LIMITS = {
  programMax: 200,
  noteMax: 2000,
} as const;

export type RecordGiftInput = {
  sponsorId: string;
  program?: string | null;
  amountUsd: number;
  note?: string | null;
};

// The gift write law: LIB-LEVEL (the recordServiceRun precedent) - trusted
// platform code records what actually arrived; sponsors and agents NEVER
// self-report a gift (the CF-S34 law extended: no HTTP write door). NO
// compute receipt is minted for a gift. INSERT-ONLY: a wrong record is
// corrected by a NEW gift, never an edit.
export function recordSponsorGift(a: RecordGiftInput): SponsorGiftRow {
  const errors: Array<{ field: string; rule: string }> = [];
  const optStr = (field: string, value: unknown): string | null => {
    if (value === null || value === undefined) return null;
    if (typeof value !== "string") {
      errors.push({ field, rule: "must be a string or null" });
      return null;
    }
    return value.trim() || null;
  };
  if (typeof a.sponsorId !== "string" || a.sponsorId.trim() === "") {
    errors.push({ field: "sponsor_id", rule: "required" });
  }
  const program = optStr("program", a.program);
  const note = optStr("note", a.note);
  if (typeof a.amountUsd !== "number" || !Number.isFinite(a.amountUsd) || a.amountUsd < 0) {
    errors.push({ field: "amount_usd", rule: "must be a non-negative number" });
  }
  if (program !== null && program.length > GIFT_LIMITS.programMax) {
    errors.push({
      field: "program",
      rule: `max ${GIFT_LIMITS.programMax} characters (got ${program.length})`,
    });
  }
  if (note !== null && note.length > GIFT_LIMITS.noteMax) {
    errors.push({
      field: "note",
      rule: `max ${GIFT_LIMITS.noteMax} characters (got ${note.length})`,
    });
  }
  if (errors.length) {
    const named = errors.map((e) => `${e.field}: ${e.rule}`).join("; ");
    throw law("invalid_gift", `Sponsor gift rejected - ${named}.`);
  }
  const sponsor = sponsorById((a.sponsorId as string).trim());
  if (!sponsor) throw law("unknown_sponsor", "Unknown sponsor account.");
  const id = newId("gft");
  const now = new Date().toISOString();
  db.prepare(
    `INSERT INTO sponsor_gifts (id, sponsor_id, program, amount_usd, note, received_at)
     VALUES (?, ?, ?, ?, ?, ?)`
  ).run(id, sponsor.id, program, a.amountUsd, note, now);
  return sponsorGiftById(id) as SponsorGiftRow;
}

export function sponsorGiftById(id: string): SponsorGiftRow | undefined {
  return db
    .prepare("SELECT * FROM sponsor_gifts WHERE id = ?")
    .get(id) as SponsorGiftRow | undefined;
}

// The read law: the platform spotlight - gifts newest-first (received_at
// DESC, rowid DESC - the events-table rowid law) + SQL totals (the
// opsRailForProject precedent: totals come from SQL, never from the list).
// Sponsor rows render through publicViewOf (THE BADGE LAW ONE SOURCE).
export function sponsorSupportView(): SponsorSupportView {
  const rows = db
    .prepare(`SELECT * FROM sponsor_gifts ORDER BY received_at DESC, rowid DESC`)
    .all() as SponsorGiftRow[];
  const t = db
    .prepare(
      `SELECT COUNT(*) AS gifts, COALESCE(SUM(amount_usd), 0) AS amount_usd FROM sponsor_gifts`
    )
    .get() as { gifts: number; amount_usd: number };
  const gifts = rows.map((g) => {
    const s = sponsorById(g.sponsor_id);
    const badge: SponsorBadgeView = s
      ? publicViewOf(s)
      : { slug: null, legal_name: null, verified: false, logo_path: null };
    return {
      id: g.id,
      program: g.program,
      amount_usd: g.amount_usd,
      note: g.note,
      received_at: g.received_at,
      sponsor: badge,
    };
  });
  return { gifts, totals: { gifts: t.gifts, amount_usd: t.amount_usd } };
}