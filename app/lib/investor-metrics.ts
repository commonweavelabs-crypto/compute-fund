// CF-S38 step 1 - THE INVESTOR-METRICS SPINE (Gui 2026-12-23, the
// docs/ops/POSITIONING-ACTIONS.md game plan Stage 1: "investors read usage,
// not stars"). The five numbers investors actually read, derived over the
// EXISTING spines - ONE SOURCE per metric, never a second implementation:
//   - creators: the milestoneIdExistsForProject law (spine OR ledger); the
//     parse itself is lib/milestones milestonesFor reused, never re-implemented.
//   - funding: the funded law (donations demo != 2 - the same clause as
//     db.projectFundState / pubproj).
//   - receipts: the receipt ledger (insert-only; the CF-S24 kinds).
//   - metering: the CF-S24 step-2 cash-metered law (cost_usd > 0 AND real
//     tokens - the same clause as db.costAverages).
//   - patronage: the donations spine; repeat = 2+ donations.
// D5 AGGREGATES LAW (the /api/cost-averages precedent): counts and rates
// only - no project identity, no user identity ever appears (there is nothing
// project-shaped to hide). Honest absence: every rate is NULL at a zero
// denominator; empty months are zeros, never invented.
import { db } from "./db";
import { milestonesFor } from "./milestones";

export type MonthVolume = { month: string; receipts: number; tokens: number; cost_usd: number };
export type KindVolume = { kind: string; receipts: number; tokens: number; cost_usd: number };

export type InvestorMetrics = {
  creators: { total: number; retained: number; retention_rate: number | null };
  funding: { total_projects: number; funded_projects: number; funded_rate: number | null };
  receipts: {
    window_months: number;
    per_month: MonthVolume[];
    totals: { receipts: number; tokens: number; cost_usd: number };
    by_kind: KindVolume[];
  };
  metered_runtime: { runtime_runs: number; metered_runs: number; share: number | null };
  patronage: { distinct_patrons: number; repeat_patrons: number; retention_rate: number | null };
};

const WINDOW_MONTHS = 12;

// rate = num/den, NULL at a zero denominator (honest absence, never invented).
function rate(num: number, den: number): number | null {
  return den > 0 ? num / den : null;
}

export function investorMetrics(now: Date = new Date()): InvestorMetrics {
  // -- 1. creators: creator = project owner; milestones = spine stations +
  // ledger rows (the milestoneIdExistsForProject law); retained = 2+.
  const owners = db.prepare("SELECT DISTINCT owner_id FROM projects").all() as { owner_id: string }[];
  const milestonesByOwner = new Map<string, number>();
  const spine = db
    .prepare(
      "SELECT p.owner_id AS owner, COUNT(*) AS n FROM milestones m JOIN projects p ON p.id = m.project_id GROUP BY p.owner_id"
    )
    .all() as { owner: string; n: number }[];
  for (const r of spine) milestonesByOwner.set(r.owner, (milestonesByOwner.get(r.owner) ?? 0) + r.n);
  const ledgerProjects = db
    .prepare("SELECT owner_id, slug FROM projects WHERE roadmap_source IS NOT NULL")
    .all() as { owner_id: string; slug: string }[];
  for (const lp of ledgerProjects) {
    const parsed = milestonesFor(lp.slug); // ONE SOURCE parser (lib/milestones)
    milestonesByOwner.set(
      lp.owner_id,
      (milestonesByOwner.get(lp.owner_id) ?? 0) + (parsed ? parsed.rows.length : 0)
    );
  }
  let retained = 0;
  for (const o of owners) {
    if ((milestonesByOwner.get(o.owner_id) ?? 0) >= 2) retained += 1;
  }
  const totalCreators = owners.length;

  // -- 2. funding: the funded law (demo != 2 - the projectFundState clause).
  const fundedRow = db
    .prepare("SELECT COUNT(DISTINCT project_id) AS n FROM donations WHERE demo != 2")
    .get() as { n: number };
  const totalRow = db.prepare("SELECT COUNT(*) AS n FROM projects").get() as { n: number };

  // -- 3. receipts volume/month: a 12-month series (honest zeros for empty
  // months) + all-time totals + by_kind (the receipt ledger is insert-only;
  // strftime handles both ts shapes in the corpus: ISO-Z and space-separated).
  const monthKeys: string[] = [];
  for (let i = WINDOW_MONTHS - 1; i >= 0; i--) {
    const d = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() - i, 1));
    monthKeys.push(d.toISOString().slice(0, 7));
  }
  const perMonthRows = db
    .prepare(
      "SELECT strftime('%Y-%m', ts) AS m, COUNT(*) AS receipts," +
        " COALESCE(SUM(tokens_in + tokens_out), 0) AS tokens, COALESCE(SUM(cost_usd), 0) AS cost" +
        " FROM receipts GROUP BY m"
    )
    .all() as { m: string; receipts: number; tokens: number; cost: number }[];
  const perMonthMap = new Map(perMonthRows.map((r) => [r.m, r]));
  const per_month: MonthVolume[] = monthKeys.map((k) => {
    const r = perMonthMap.get(k);
    return {
      month: k,
      receipts: r ? r.receipts : 0,
      tokens: r ? r.tokens : 0,
      cost_usd: r ? r.cost : 0,
    };
  });
  const totalsRow = db
    .prepare(
      "SELECT COUNT(*) AS receipts, COALESCE(SUM(tokens_in + tokens_out), 0) AS tokens," +
        " COALESCE(SUM(cost_usd), 0) AS cost FROM receipts"
    )
    .get() as { receipts: number; tokens: number; cost: number };
  const kindRows = db
    .prepare(
      "SELECT kind, COUNT(*) AS receipts, COALESCE(SUM(tokens_in + tokens_out), 0) AS tokens," +
        " COALESCE(SUM(cost_usd), 0) AS cost FROM receipts GROUP BY kind ORDER BY receipts DESC, kind"
    )
    .all() as { kind: string; receipts: number; tokens: number; cost: number }[];

  // -- 4. metered-runtime share: runtime = generation receipts; metered =
  // the CF-S24 step-2 cash-metered law (cost > 0 AND real tokens).
  const runtimeRow = db
    .prepare("SELECT COUNT(*) AS n FROM receipts WHERE kind = 'generation'")
    .get() as { n: number };
  const meteredRow = db
    .prepare(
      "SELECT COUNT(*) AS n FROM receipts WHERE kind = 'generation' AND cost_usd > 0" +
        " AND (tokens_in + tokens_out) > 0"
    )
    .get() as { n: number };

  // -- 5. patronage retention: distinct donors (demo != 2); repeat = 2+.
  const patronRow = db
    .prepare("SELECT COUNT(DISTINCT user_id) AS n FROM donations WHERE demo != 2")
    .get() as { n: number };
  const repeatRow = db
    .prepare(
      "SELECT COUNT(*) AS n FROM (SELECT user_id FROM donations WHERE demo != 2" +
        " GROUP BY user_id HAVING COUNT(*) >= 2)"
    )
    .get() as { n: number };

  return {
    creators: {
      total: totalCreators,
      retained,
      retention_rate: rate(retained, totalCreators),
    },
    funding: {
      total_projects: totalRow.n,
      funded_projects: fundedRow.n,
      funded_rate: rate(fundedRow.n, totalRow.n),
    },
    receipts: {
      window_months: WINDOW_MONTHS,
      per_month,
      totals: { receipts: totalsRow.receipts, tokens: totalsRow.tokens, cost_usd: totalsRow.cost },
      by_kind: kindRows.map((k) => ({
        kind: k.kind,
        receipts: k.receipts,
        tokens: k.tokens,
        cost_usd: k.cost,
      })),
    },
    metered_runtime: {
      runtime_runs: runtimeRow.n,
      metered_runs: meteredRow.n,
      share: rate(meteredRow.n, runtimeRow.n),
    },
    patronage: {
      distinct_patrons: patronRow.n,
      repeat_patrons: repeatRow.n,
      retention_rate: rate(repeatRow.n, patronRow.n),
    },
  };
}