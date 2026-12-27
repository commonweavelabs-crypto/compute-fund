// CF-S66 COST-ESTIMATION ENGINE (spec: docs/SPECS/GATEWAY-BROKER.md sec 5-6,
// with the metering basis of record sec 3.1: mirror provider published rates).
//
// THE DATA FLYWHEEL (sec 5): real metered cost accumulates per model, per
// milestone kind -> drives future budget SUGGESTIONS - the split the creator
// sees at claim time is a suggestion from cost data, never forced (the split
// is the creator's, GATEWAY-BROKER.md sec 3).
//
// METERING BASIS (sec 3.1, DECIDED Gui 12/28): every metered request records
// the provider's published rate + its capture date; the table below is the
// mirrored mirror - a small, dated table of provider PUBLISHED rates, no
// aggregator in the loop. The quarterly review re-syncs them; a rate that has
// drifted is re-captured, never invented here. Rates are the capture-date
// published numbers: verify against the provider's pricing page before
// relying on them.
//
// HONEST ABSENCE: an empty (or thin) corpus never invents a suggestion - the
// fallback names itself (source: 'fallback_default', the default 25/75 with a
// note), and an expected cost with no basis returns null + the reason.
import { db } from "./db";
import { isPlanningKind, DEFAULT_PLANNING_SHARE } from "./budgets";

export const RATE_CAPTURE = "2026-12-27";
export const RESYNC_LAW =
  "Quarterly re-sync (GATEWAY-BROKER.md 3.1): each entry records the provider's published rate + capture date; capture-date drift is re-synced, never silently aged.";
export const MIN_CORPUS_RUNS = 3;

export type ProviderRate = {
  model: string;
  provider: string;
  input_usd_per_mtok: number;
  output_usd_per_mtok: number;
  captured_at: string; // capture date of the published rate (the 3.1 law)
};

// The mirror: provider PUBLISHED rates at the capture date. Per-token prices
// are linear, so input/output $/Mtok is the whole rate (no tiers modeled -
// cache discounts and volume agreements are invisible to a mirror).
export const PROVIDER_RATES: ProviderRate[] = [
  { model: "deepseek-chat", provider: "deepseek", input_usd_per_mtok: 0.27, output_usd_per_mtok: 1.1, captured_at: RATE_CAPTURE },
  { model: "claude-sonnet-4-5", provider: "anthropic", input_usd_per_mtok: 3.0, output_usd_per_mtok: 15.0, captured_at: RATE_CAPTURE },
  { model: "gpt-4o", provider: "openai", input_usd_per_mtok: 2.5, output_usd_per_mtok: 10.0, captured_at: RATE_CAPTURE },
  { model: "gpt-4o-mini", provider: "openai", input_usd_per_mtok: 0.15, output_usd_per_mtok: 0.6, captured_at: RATE_CAPTURE },
  { model: "ollama-hosted", provider: "ollama", input_usd_per_mtok: 0.0, output_usd_per_mtok: 0.0, captured_at: RATE_CAPTURE },
];

const round6 = (x: number): number => Math.round(x * 1e6) / 1e6;
const round2 = (x: number): number => Math.round(x * 100) / 100;

export function rateFor(model: string): ProviderRate | null {
  const m = String(model ?? "").trim().toLowerCase();
  return PROVIDER_RATES.find((r) => r.model === m) ?? null;
}

// The mirror estimate for one request shape. null = no mirrored rate (the
// honest absence: an unknown model never gets a guessed price).
export function estimateFromRate(model: string, tokensIn: number, tokensOut: number): number | null {
  const rate = rateFor(model);
  if (!rate || !Number.isFinite(tokensIn) || !Number.isFinite(tokensOut)) return null;
  if (tokensIn < 0 || tokensOut < 0) return null;
  return round6(rate.input_usd_per_mtok * (tokensIn / 1_000_000) + rate.output_usd_per_mtok * (tokensOut / 1_000_000));
}

// -- the corpus (ONE SOURCE: milestone-bound cash-metered receipts) -----------
type CorpusRow = { kind: string; cost_usd: number; tokens: number };

function corpusRows(projectId: string | null, windowDays: number): CorpusRow[] {
  const days = Math.min(365, Math.max(1, Math.floor(windowDays) || 90));
  const sql = `SELECT kind, cost_usd, (tokens_in + tokens_out) AS tokens
    FROM receipts
    WHERE milestone_id IS NOT NULL AND cost_usd > 0 AND (tokens_in + tokens_out) > 0
      AND ts >= datetime('now', '-' || ? || ' days')
      ${projectId ? "AND project_id = ?" : ""}`;
  return (projectId
    ? db.prepare(sql).all(days, projectId)
    : db.prepare(sql).all(days)) as unknown as CorpusRow[];
}

export type SplitSuggestion = {
  source: "corpus" | "fallback_default";
  planning_share: number;
  execution_share: number;
  corpus_runs: number;
  corpus_planning_usd: number;
  corpus_total_usd: number;
  note: string;
};

// The suggested split: the corpus's COST share of planning-kind metered runs
// (the CF-S65 read-side bucket tag is the ONE SOURCE for the mapping). Below
// MIN_CORPUS_RUNS the flywheel has not spun up yet - the default 25/75 with a
// note, never a guess.
export function suggestedSplit(opts: { projectId?: string | null; windowDays?: number } = {}): SplitSuggestion {
  const rows = corpusRows(opts.projectId ?? null, opts.windowDays ?? 90);
  const planning = rows.filter((r) => isPlanningKind(r.kind));
  const planningUsd = planning.reduce((s, r) => s + r.cost_usd, 0);
  const totalUsd = rows.reduce((s, r) => s + r.cost_usd, 0);
  if (rows.length < MIN_CORPUS_RUNS || totalUsd <= 0) {
    return {
      source: "fallback_default",
      planning_share: DEFAULT_PLANNING_SHARE,
      execution_share: round6(1 - DEFAULT_PLANNING_SHARE),
      corpus_runs: rows.length,
      corpus_planning_usd: round2(planningUsd),
      corpus_total_usd: round2(totalUsd),
      note: `Metered corpus empty or thin (${rows.length} cash-metered runs; needs ${MIN_CORPUS_RUNS}): the honest fallback is the default split from GATEWAY-BROKER.md sec 3 - planning 25% (flexible), execution 75% (capped). The creator can still set their own.`,
    };
  }
  const share = round6(planningUsd / totalUsd);
  return {
    source: "corpus",
    planning_share: share,
    execution_share: round6(1 - share),
    corpus_runs: rows.length,
    corpus_planning_usd: round2(planningUsd),
    corpus_total_usd: round2(totalUsd),
    note: `Suggested from the metered receipts corpus (cost-proportional share of planning-kind runs over the window; ${rows.length} runs). An estimate, never a mandate - the split is the creator's.`,
  };
}

// -- medians per metered kind --------------------------------------------------
export type KindMedian = {
  kind: string;
  runs: number;
  median_usd_per_mtok: number | null; // per-million across the kind's cash-metered runs
  median_cost_usd: number | null; // the typical run cost for this kind
};

function median(xs: number[]): number {
  if (!xs.length) return 0;
  const s = [...xs].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

export const METERED_KINDS = ["classify", "generation", "bench", "ops"] as const;

function kindMediansInternal(projectId: string | null, windowDays: number): Record<string, KindMedian> {
  const rows = corpusRows(projectId, windowDays);
  const out: Record<string, KindMedian> = {};
  for (const kind of METERED_KINDS) {
    const rs = rows.filter((r) => r.kind === kind);
    out[kind] = rs.length
      ? {
          kind, runs: rs.length,
          median_usd_per_mtok: round6(median(rs.map((r) => r.cost_usd / (r.tokens / 1_000_000)))),
          median_cost_usd: round2(median(rs.map((r) => r.cost_usd))),
        }
      : { kind, runs: 0, median_usd_per_mtok: null, median_cost_usd: null };
  }
  return out;
}

export function kindMedians(opts: { projectId?: string | null; windowDays?: number } = {}): KindMedian[] {
  const inner = kindMediansInternal(opts.projectId ?? null, opts.windowDays ?? 90);
  return Object.values(inner);
}

// -- the expected-cost estimate ------------------------------------------------
export type ExpectedCost = {
  kind: string;
  model: string | null;
  tokens_in: number;
  tokens_out: number;
  mirror_usd: number | null; // the published-rate estimate (null = no mirrored rate)
  corpus_median_usd: number | null; // the kind's typical run cost from the corpus
  expected_usd: number | null;
  source: "pricing_mirror" | "corpus_median" | "none";
  note: string;
};

// Expected cost per milestone type: the pricing mirror when the model and the
// request shape are known; otherwise the kind's corpus median; otherwise an
// honest null (no basis, never a guess).
export function expectedCost(opts: {
  kind: string;
  model?: string | null;
  tokensIn?: number;
  tokensOut?: number;
  projectId?: string | null;
  windowDays?: number;
}): ExpectedCost {
  const kind = String(opts.kind ?? "").trim();
  const tokensIn = Number(opts.tokensIn ?? 0);
  const tokensOut = Number(opts.tokensOut ?? 0);
  const haveShape = Number.isFinite(tokensIn) && Number.isFinite(tokensOut) && (tokensIn > 0 || tokensOut > 0);
  const inner = kindMediansInternal(opts.projectId ?? null, opts.windowDays ?? 90);
  const corpusKind = inner[kind] ?? null;
  const mirror = opts.model && haveShape ? estimateFromRate(opts.model, tokensIn, tokensOut) : null;
  const out: ExpectedCost = {
    kind,
    model: opts.model ? String(opts.model) : null,
    tokens_in: haveShape ? tokensIn : 0,
    tokens_out: haveShape ? tokensOut : 0,
    mirror_usd: mirror,
    corpus_median_usd: corpusKind ? corpusKind.median_cost_usd : null,
    expected_usd: null,
    source: "none",
    note: "",
  };
  if (mirror !== null) {
    out.expected_usd = mirror;
    out.source = "pricing_mirror";
    out.note = `Provider published rate (input ${opts.model} @ capture date ${RATE_CAPTURE}); mirror provider rates, no aggregator (GATEWAY-BROKER.md 3.1).`;
  } else if (corpusKind && corpusKind.median_cost_usd !== null) {
    out.expected_usd = corpusKind.median_cost_usd;
    out.source = "corpus_median";
    out.note = `Typical ${kind} run cost from the metered receipts corpus (${corpusKind.runs} runs) - pass model + tokens for the published-rate mirror.`;
  } else {
    out.note =
      "No basis for this estimate: no mirrored rate for the model/shape and no metered corpus for this kind yet - the honest absence. The estimate appears when either lane has data.";
  }
  return out;
}
