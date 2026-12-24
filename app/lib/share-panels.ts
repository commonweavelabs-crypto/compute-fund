// CF-S42 step 1: the share-panels spine (SPONSOR-LEDGER-SPEC.md §1.2 + §2 +
// §3 + §4.3). ONE SOURCE for every share law - the route and the panel front
// this file, never a second implementation (the modular law):
//   - MODEL SHARE (§1.2): '% of this project's work ran with <model>' per
//     model, derived ONLY from receipts over a rolling window. share_pct =
//     the share of metered RUNS (receipt count) - the interpretation of
//     record for the spec's literal wording; tokens/cost ride as additive
//     facts - the display never invents a weighting the spec does not name.
//   - DONOR SHARE (§1.2 + §4.2/§4.3): the attributed donation rows grouped
//     by sponsor, rendered through THE BADGE LAW (publicViewOf - ONE SOURCE,
//     lib/sponsors.ts: verified = badge + logo data, unverified = name
//     WITHOUT badge/logo, §4.1 verbatim). The unattributed remainder renders
//     as ONE aggregate 'Other patrons' line: ZERO donor identities (the
//     count-only privacy convention the funding panel already honors:
//     'donors: N'). A donation whose sponsor_id no longer resolves is folded
//     into the same aggregate - no phantom badge, no identity leak (the
//     write-time law makes the row impossible; this is belt-and-braces).
//   - DECAY LAW (§2): the window = trailing 12 months DEFAULT, clamp 1..365
//     (the cost-averages precedent); the window is DISPLAYED in the payload
//     and on the panel - nothing expires hidden.
//   - ANTI-CAPTURE (§3): display-only fields; this module computes no
//     governance surface - stamps, never steering.
// READ-ONLY by construction: every query here is a SELECT; the panels never
// write (the insert-only law is untouched, not merely respected).
// INTERPRETATION OF RECORD (§4.3 'from receipts alone'): read as 'from the
// append-only record alone' - CF-S41 step 1 rejected minting compute receipts
// for money (the receipts law is the compute record), so the funding record
// IS the donations spine + the attributed-sponsor rows.
import { db } from "./db";
import { publicViewOf, sponsorById } from "./sponsors";

export type ModelShareRow = {
  model: string;
  runs: number;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
  share_pct: number;
};

export type DonorShareRow = {
  sponsor: ReturnType<typeof publicViewOf>;
  donations: number;
  cents: number;
  share_pct: number;
};

export type ProjectShares = {
  window_days: number;
  model_share: { runs_total: number; rows: ModelShareRow[] };
  donor_share: {
    cents_total: number;
    donations_total: number;
    rows: DonorShareRow[];
    other: { donations: number; cents: number; share_pct: number } | null;
  };
};

const WINDOW_DEFAULT = 365; // DECAY LAW §2: trailing 12 months default.

function clampDays(days: number): number {
  return Math.min(365, Math.max(1, Math.floor(days)));
}

// ?days= parsing: absent/empty/NaN = the default window; finite = clamped
// 1..365 (the cost-averages clamp precedent).
export function windowDaysOf(raw: string | null): number {
  if (raw === null || raw.trim() === "") return WINDOW_DEFAULT;
  const n = Number(raw);
  if (!Number.isFinite(n)) return WINDOW_DEFAULT;
  return clampDays(n);
}

function pct(part: number, whole: number): number {
  if (whole <= 0) return 0;
  return Math.round((part / whole) * 1000) / 10;
}

export function projectSharesFor(projectId: string, rawDays: string | null): ProjectShares {
  const days = windowDaysOf(rawDays);

  // MODEL SHARE - receipts in the window, grouped by model. The window
  // filters on the receipt ts with the SAME SQLite datetime basis as
  // db.costAverages (datetime('now', '-' || ? || ' days')).
  const modelRows = db
    .prepare(
      `SELECT model, COUNT(*) AS runs,
        COALESCE(SUM(tokens_in), 0)  AS tokens_in,
        COALESCE(SUM(tokens_out), 0) AS tokens_out,
        COALESCE(SUM(cost_usd), 0)   AS cost_usd
       FROM receipts
       WHERE project_id = ?
         AND ts >= datetime('now', '-' || ? || ' days')
       GROUP BY model
       ORDER BY runs DESC, model ASC`,
    )
    .all(projectId, days) as Array<{
      model: string;
      runs: number;
      tokens_in: number;
      tokens_out: number;
      cost_usd: number;
    }>;
  const runsTotal = modelRows.reduce((n, r) => n + r.runs, 0);
  const modelShare: ModelShareRow[] = modelRows.map((r) => ({
    model: r.model,
    runs: r.runs,
    tokens_in: r.tokens_in,
    tokens_out: r.tokens_out,
    cost_usd: r.cost_usd,
    share_pct: pct(r.runs, runsTotal),
  }));

  // DONOR SHARE - donations in the window. Attributed rows group by sponsor
  // and render through publicViewOf (THE BADGE LAW - ONE SOURCE); the
  // unattributed remainder (and any unresolvable sponsor_id) becomes ONE
  // aggregate line. ZERO donor identities ever leave this module.
  const donRows = db
    .prepare(
      `SELECT sponsor_id, COUNT(*) AS donations,
        COALESCE(SUM(amount_cents), 0) AS cents
       FROM donations
       WHERE project_id = ?
         AND created_at >= datetime('now', '-' || ? || ' days')
       GROUP BY sponsor_id`,
    )
    .all(projectId, days) as Array<{ sponsor_id: string | null; donations: number; cents: number }>;

  let centsTotal = 0;
  let donationsTotal = 0;
  let otherCents = 0;
  let otherDonations = 0;
  const bySponsor: Array<{ sponsor_id: string; donations: number; cents: number }> = [];
  for (const r of donRows) {
    centsTotal += r.cents;
    donationsTotal += r.donations;
    if (r.sponsor_id === null) {
      otherCents += r.cents;
      otherDonations += r.donations;
    } else {
      bySponsor.push({ sponsor_id: r.sponsor_id, donations: r.donations, cents: r.cents });
    }
  }
  const donorRows: DonorShareRow[] = [];
  for (const g of bySponsor) {
    const s = sponsorById(g.sponsor_id);
    if (!s) {
      // belt-and-braces: an unresolvable sponsor_id folds into the aggregate
      // (no phantom badge, no identity - the write-time law makes this row
      // impossible; honesty over invention either way).
      otherCents += g.cents;
      otherDonations += g.donations;
      continue;
    }
    donorRows.push({
      sponsor: publicViewOf(s),
      donations: g.donations,
      cents: g.cents,
      share_pct: pct(g.cents, centsTotal),
    });
  }
  donorRows.sort((a, b) => b.cents - a.cents);

  return {
    window_days: days,
    model_share: { runs_total: runsTotal, rows: modelShare },
    donor_share: {
      cents_total: centsTotal,
      donations_total: donationsTotal,
      rows: donorRows,
      other:
        otherDonations > 0
          ? { donations: otherDonations, cents: otherCents, share_pct: pct(otherCents, centsTotal) }
          : null,
    },
  };
}
