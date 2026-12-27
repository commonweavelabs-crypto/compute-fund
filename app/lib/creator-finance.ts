// CF-S68 CREATOR DASHBOARD v1 - the money lane read side (spec:
// docs/SPECS/GATEWAY-BROKER.md secs 2/5/7 - "buckets, metering, burn-vs-proof,
// top-ups, key management - the smooth-feel page" + the Gui test loop:
// claim -> budget -> key in .env -> work -> close -> receipt -> payout).
//
// THE PAYOUT LAW (sec 5, verbatim): Payout releases on receipt-close, never on
// metered usage. Usage is COST; receipts are VALUE; funding follows value.
// The whole page is that sentence rendered as numbers:
//   BURN  = the gateway METERING ledger for the project's scoped keys (the
//           mirror-rate cost of every request, append-only, CF-S64) + the
//           receipts-basis spend (the CF-S24 rollup) - usage, clearly labeled.
//   PROOF = milestone-bound receipts' value + delivered milestones + the fund
//           state (real donated dollars, demo != 2) - the thing release rides.
// The card always shows BOTH so no creator can confuse the two columns (the
// community watches the receipt, not the meter, sec 2).
//
// ONE SOURCE per number (this module is an aggregator, never a re-implementation):
//   buckets    -> lib/budgets (CF-S65: budgetSummary shape = buckets + spend + capState)
//   metering   -> lib/gateway tables (gateway_metering keyed to the project's
//                 gateway_scoped_keys; NULL-cost rows = unmirrored models,
//                 counted honestly)
//   receipts   -> db.milestoneSpendRollup + projectFundState (CF-S24)
//   keys       -> gateway_scoped_keys metadata only (the store-at-mint law:
//                 only hashes live in the DB; a raw key was seen ONCE at mint)
//   agent id per row -> lib/agent-visibility (CF-S84 ONE SOURCE); the
//                 heartbeat LIVE state rides the row's worker stamp
// The TOP-UP stays the shipped CF-S65 door (POST /api/budget/topup) - no new
// write path is minted here; this row is a read-side + surface build.
import { db } from "./db";
import {
  bucketSpendFor, capState, bucketsFrom,
  type BudgetBuckets, type CapState, type BucketSpend,
} from "./budgets";
import { projectFundState, milestoneSpendRollup } from "./db";
import { readHeartbeat, suggestionFor, workerFor, type Suggestion, type Worker } from "./agent-visibility";

export type FinanceRow = {
  id: string;
  title: string;
  state: string | null;
  worker: Worker | null;
  suggested: Suggestion;
  budget: { buckets: BudgetBuckets; spend: BucketSpend; cap: CapState } | null;
};

export type KeyMeta = {
  id: string;
  label: string | null;
  models: string[];
  created_at: string;
};

export type FinanceView = {
  project: { id: string; slug: string; name: string; status: string };
  fund: { given: number; spent: number; held: number; available: number };
  burn: {
    metered_cost_usd: number;      // the mirror-mathed gateway metering sum
    metered_runs: number;
    unpriced_runs: number;         // NULL-cost metering rows (unmirrored model, honest)
    receipts_cost_usd: number;     // the CF-S24 receipts-basis spend
    note: string;
  };
  proof: {
    receipts_value_usd: number;    // milestone-bound receipt VALUE (the payout law)
    receipts_runs: number;
    delivered_milestones: number;
    note: string;
  };
  top_up: { endpoint: string; note: string };
  keys: KeyMeta[];
  rows: FinanceRow[];
  heartbeat: { live: boolean; age_minutes: number | null; generated_at: string | null };
};

const round2 = (x: number): number => Math.round(x * 100) / 100;

// THE VIEW (owner law enforced at the route; unknown/stranger = null here).
export function financeFor(userId: string, slug: string): FinanceView | null {
  const p = db
    .prepare("SELECT id, slug, name, status, owner_id FROM projects WHERE slug = ?")
    .get(slug) as { id: string; slug: string; name: string; status: string; owner_id: string } | undefined;
  if (!p || p.owner_id !== userId) return null;

  // -- the FUND (given/spent/held - the CF-S24 ONE SOURCE) --------------------
  const fund = projectFundState(p.id);

  // -- the BURN (the metering ledger keyed to this project's scoped keys) -----
  const metered = db.prepare(
    `SELECT COUNT(*) AS runs,
            SUM(m.cost_usd) AS cost_usd,
            SUM(CASE WHEN m.cost_usd IS NULL THEN 1 ELSE 0 END) AS unpriced
     FROM gateway_metering m JOIN gateway_scoped_keys k ON k.id = m.key_id
     WHERE k.project_id = ?`,
  ).get(p.id) as { runs: number; cost_usd: number | null; unpriced: number };
  const rollup = milestoneSpendRollup(p.id);
  const burn = {
    metered_cost_usd: metered.cost_usd != null ? round2(metered.cost_usd) : 0,
    metered_runs: metered.runs,
    unpriced_runs: metered.unpriced ?? 0,
    receipts_cost_usd: round2(rollup.reduce((s, r) => s + r.cost_total_usd, 0)),
    note:
      "BURN = metered usage (the gateway metering ledger, append-only, + the receipts cost basis). Usage is COST - it releases nothing by itself; unpriced runs are honest (unmirrored model, no guessed price).",
  };

  // -- the PROOF (the payout side) --------------------------------------------
  const proofRows = db.prepare(
    `SELECT COUNT(*) AS runs, COALESCE(SUM(cost_usd),0) AS value
     FROM receipts WHERE project_id = ? AND milestone_id IS NOT NULL`,
  ).get(p.id) as { runs: number; value: number };
  const delivered = (db.prepare(
    `SELECT COUNT(DISTINCT milestone_id) AS n FROM milestone_transitions
     WHERE project_id = ? AND transition = 'closed' AND outcome = 'delivered'`,
  ).get(p.id) as { n: number }).n;
  const proof = {
    receipts_value_usd: round2(proofRows.value),
    receipts_runs: proofRows.runs,
    delivered_milestones: delivered,
    note:
      "PROOF = milestone-bound receipts (value + runs) + delivered milestones. PROOF is what funding releases on (the payout law) - never the meter.",
  };

  // -- the BUCKETS (per bucketed milestone; the shipped CF-S65 check shape) ----
  const bucketRows = db.prepare(
    "SELECT project_id, milestone_id, total_usd, planning_share FROM budget_buckets WHERE project_id = ?",
  ).all(p.id) as Array<{ project_id: string; milestone_id: string; total_usd: number; planning_share: number }>;
  const rollupByMs = new Map(rollup.map(r => [r.milestone_id, r]));
  const perMilestone = bucketRows.map(r => {
    const b = bucketsFrom(r.total_usd, r.planning_share);
    const spend = bucketSpendFor(p.id, r.milestone_id);
    const cap = capState(spend, b);
    const r24 = rollupByMs.get(r.milestone_id) ?? null;
    return {
      milestone_id: r.milestone_id,
      total_usd: b.total_usd,
      split: b.split,
      bucket_spend: spend,
      cap,
      receipts_rollup: r24
        ? { runs: r24.runs, cost_total_usd: r24.cost_total_usd, zero_cost_runs: r24.zero_cost_runs }
        : null,
    };
  });
  const bucketByMs = new Map(perMilestone.map(b => [b.milestone_id, b]));

  // -- the KEYS (metadata only; only hashes live in the DB - the key law) ------
  const keyRows = db.prepare(
    `SELECT id, label, models, created_at FROM gateway_scoped_keys WHERE project_id = ? ORDER BY created_at DESC`,
  ).all(p.id) as Array<{ id: string; label: string | null; models: string; created_at: string }>;
  const keys: KeyMeta[] = keyRows.map(k => {
    let models: string[] = [];
    try {
      const v = JSON.parse(k.models);
      if (Array.isArray(v)) models = v.map(String);
    } catch { /* honest empty */ }
    return { id: k.id, label: k.label, models, created_at: k.created_at };
  });

  // -- the ROWS (agent id per row - the CF-S84 ONE SOURCE) ---------------------
  const stations = db.prepare(
    `SELECT m.id, m.title, t.to_state AS state
     FROM milestones m
     LEFT JOIN milestone_transitions t ON t.id = (
       SELECT id FROM milestone_transitions WHERE milestone_id = m.id ORDER BY rowid DESC LIMIT 1)
     WHERE m.project_id = ? ORDER BY m.created_at`,
  ).all(p.id) as Array<{ id: string; title: string; state: string | null }>;
  const heartbeat = readHeartbeat();
  const suggested = suggestionFor(p.id);
  const rows: FinanceRow[] = stations.map(st => ({
    id: st.id,
    title: st.title,
    state: st.state,
    worker: workerFor(p.id, st.id, heartbeat.live),
    suggested,
    budget: bucketByMs.has(st.id)
      ? {
          buckets: bucketsFrom(
            (bucketByMs.get(st.id) as { total_usd: number }).total_usd,
            (bucketByMs.get(st.id) as { split: { planning_share: number } }).split.planning_share,
          ),
          spend: (bucketByMs.get(st.id) as { bucket_spend: BucketSpend }).bucket_spend,
          cap: (bucketByMs.get(st.id) as { cap: CapState }).cap,
        }
      : null,
  }));

  return {
    project: { id: p.id, slug: p.slug, name: p.name, status: p.status },
    fund,
    burn,
    proof,
    top_up: {
      endpoint: "/api/budget/topup",
      note: "Top-up grows the total and clears the cap pause immediately (pause is derived, never stored) - the shipped CF-S65 door; funding still releases on receipts, never on usage.",
    },
    keys,
    rows,
    heartbeat: { live: heartbeat.live, age_minutes: heartbeat.age_minutes, generated_at: heartbeat.generated_at },
  };
}
