// CF-S67 TRUST-SCORE TIERS (spec: docs/SPECS/GATEWAY-BROKER.md sec 4, with the
// decided floors of docs/SPECS/DONATED-COMPUTE-TRUST-SPEC.md).
//
// THE LAW (Gateway-Broker sec 4, verbatim intent): premium = EARNED, not
// bought. Planning runs any model the budget covers (creator choice - the
// margin is where quality is born); EXECUTION gates PREMIUM models behind a
// trust score that grows with VERIFIED WORK: verified receipts history, never
// a payment, never a request. A creator cannot buy this tier; the only way in
// is closing real milestones that real receipts prove.
//
// TIER FLOWS OF RECORD (aligned with DONATED-COMPUTE-TRUST-SPEC.md, which
// DECIDED the floors 10 admission / 25 premium / 50 fast-lane - no second
// number set):
//   provisional  <10  0   standard execution models only
//   proven       >=10     the admission floor is met
//   premium      >=25     premium models UNLOCK in the execution bucket
//   fast-lane    >=50     the donor-node fast lane (S72; recorded, not consumed here)
//
// ONE SOURCES this module is a consumer of (never re-implemented):
//   - the receipts spine (db receipts, milestone-bound) - the money/proof law
//   - the transition spine (milestone_transitions) - who DELIVERED
//   - the mirror-rate table (cost-estimates.ts PROVIDER_RATES, CF-S66) - the
//     ONE SOURCE that names which models are the PREMIUM class (published
//     input rate >= 2 USD/Mtok = the frontier class; everything in the mirror
//     below the threshold = standard). No second pricing list, ever.
import { db } from "./db";
import { rateFor } from "./cost-estimates";

export const TRUST_WINDOW_DAYS = 90; // rolling window - the decay law (CF-S42): no forever crowns

export const TIER_ADMISSION_FLOOR = 10;
export const TIER_PREMIUM_FLOOR = 25;
export const TIER_FASTLANE_FLOOR = 50;

export const TRUST_TIERS = [
  { id: "provisional", min: 0, note: "standard execution models only" },
  { id: "proven", min: TIER_ADMISSION_FLOOR, note: "the admission floor is met (verified work on record)" },
  { id: "premium", min: TIER_PREMIUM_FLOOR, note: "premium models unlocked in the execution bucket" },
  { id: "fast-lane", min: TIER_FASTLANE_FLOOR, note: "the donor-node fast lane (S72 floor)" },
] as const;

// The score components (the formula lives HERE and nowhere else; every number
// rides a named constant so a later calibration is a one-place edit):
export const SCORE_PER_DELIVERED_MILESTONE = 4; // a closed+delivered spine transition
export const SCORE_PER_VERIFIED_RUN = 1;        // a milestone-bound receipt with outcome='success'
export const SCORE_PER_FAILED_RUN = -2;         // a failure is data, and it costs

// The PREMIUM class line: the mirror table's published input rate >= this
// threshold (claude-sonnet-4-5 3.0, gpt-4o 2.5 USD/Mtok vs deepseek 0.27 /
// gpt-4o-mini 0.15 / ollama 0). A model the mirror does not know is NOT
// premium (honest absence: an unmirrored model never gets gated OR guessed).
const PREMIUM_INPUT_USD_PER_MTOK = 2.0;

export type TrustScore = {
  project_id: string;
  score: number;
  tier: string;
  tier_note: string;
  breakdown: {
    delivered_milestones: number;
    verified_runs: number;
    failed_runs: number;
    window_days: number;
  };
  note: string;
};

export function tierForScore(score: number): { id: string; min: number; note: string } {
  let hit: { id: string; min: number; note: string } = TRUST_TIERS[0];
  for (const t of TRUST_TIERS) if (score >= t.min) hit = t;
  return hit;
}

// The trust score: verified work inside the rolling window, read from the
// receipts + transition spines (append-only - a score is DERIVED, never
// stored: there is nothing to forge and nothing to freeze). Empty corpus =
// score 0 = provisional, honestly (a blank record is not a penalty - the
// score floor clamps at 0; debt never follows the worker).
export function trustScoreFor(projectId: string): TrustScore {
  const cutoff = new Date(Date.now() - TRUST_WINDOW_DAYS * 86_400_000).toISOString();
  const delivered = (db.prepare(
    `SELECT COUNT(*) AS n FROM milestone_transitions
     WHERE project_id = ? AND transition = 'closed' AND outcome = 'delivered' AND ts >= ?`,
  ).get(projectId, cutoff) as { n: number }).n;
  const runs = db.prepare(
    `SELECT outcome, COUNT(*) AS n FROM receipts
     WHERE project_id = ? AND milestone_id IS NOT NULL AND ts >= ?
     GROUP BY outcome`,
  ).all(projectId, cutoff) as Array<{ outcome: string; n: number }>;
  const verified_runs = runs.find(r => (r.outcome ?? "") === "success")?.n ?? 0;
  const failed_runs = runs.find(r => (r.outcome ?? "") === "failure")?.n ?? 0;
  const raw = SCORE_PER_DELIVERED_MILESTONE * delivered
    + SCORE_PER_VERIFIED_RUN * verified_runs
    + SCORE_PER_FAILED_RUN * failed_runs;
  const score = Math.max(0, raw);
  const tier = tierForScore(score);
  return {
    project_id: projectId,
    score,
    tier: tier.id,
    tier_note: tier.note,
    breakdown: {
      delivered_milestones: delivered,
      verified_runs,
      failed_runs,
      window_days: TRUST_WINDOW_DAYS,
    },
    note:
      score >= TIER_PREMIUM_FLOOR
        ? "Premium models unlocked in the execution bucket - earned by verified receipts history, not bought."
        : `Execution-bucket premium models need a score of ${TIER_PREMIUM_FLOOR} (closed milestones + verified runs inside ${TRUST_WINDOW_DAYS} days). Closing more milestones earns it.`,
  };
}

// -- the sec-4 model policy as ONE gate ------------------------------------------
// isPremiumModel: the mirror's published input rate names the class. An
// unmirrored model = not premium (never guessed, never invented).
export function isPremiumModel(model: string): boolean {
  const rate = rateFor(model);
  if (!rate) return false;
  return rate.input_usd_per_mtok >= PREMIUM_INPUT_USD_PER_MTOK;
}

export type GateDecision = {
  allowed: boolean;
  model: string;
  bucket: "planning" | "execution";
  premium: boolean;
  tier: string;
  score: number;
  reason: string;
};

// THE GATE (spec sec 4):
//   planning  -> any model the budget covers. No trust gate, ever (the margin
//                bucket is where thinking happens; sec 3/4).
//   execution -> premium models need score >= TIER_PREMIUM_FLOOR. Standard
//                models are open to every tier (provisional included).
export function premiumGateFor(a: {
  model: string;
  bucket: "planning" | "execution";
  projectId: string;
}): GateDecision {
  const trust = trustScoreFor(a.projectId);
  const premium = isPremiumModel(a.model);
  if (a.bucket === "planning") {
    return {
      allowed: true, model: a.model, bucket: a.bucket, premium,
      tier: trust.tier, score: trust.score,
      reason: "Planning bucket: any model the budget covers (creator choice - GATEWAY-BROKER sec 4); premium here is the creator's spend, not a trust question.",
    };
  }
  if (premium && trust.score < TIER_PREMIUM_FLOOR) {
    return {
      allowed: false, model: a.model, bucket: a.bucket, premium,
      tier: trust.tier, score: trust.score,
      reason: `PREMIUM-EARNED LAW: ${a.model} is a premium execution model and this project's trust score is ${trust.score} < ${TIER_PREMIUM_FLOOR}. Premium access is earned with verified receipts history - close milestones, prove the work, unlock the tier. It is never bought.`,
    };
  }
  return {
    allowed: true, model: a.model, bucket: a.bucket, premium,
    tier: trust.tier, score: trust.score,
    reason: premium
      ? `Premium earned: trust score ${trust.score} >= ${TIER_PREMIUM_FLOOR} (tier ${trust.tier}).`
      : "Standard execution model - open to every tier.",
  };
}
