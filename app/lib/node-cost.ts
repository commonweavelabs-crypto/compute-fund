// CF-S24 BUILD STEP 2 (spec FUND-ACCOUNTING-AND-DONATED-COMPUTE-SPEC.md PART 2
// item 4): the per-node cost profile -> IMPLIED $/M-token for self-hosted runs.
//
// THE LAW (item 4, verbatim intent): watts under load x $/kWh x implied
// tokens/sec at load converts zero-cost self-hosted runs into an IMPLIED
// $/M-token, stamped 'self-hosted @ implied $0.00xx / Mtok' - clearly labeled
// implied, NEVER presented as cash paid. The implied number is a read-time
// label: it is never stored on a receipt, never enters the fund 'spent' total
// (db.projectFundState stays cash-only), and never claims money moved.
//
// Config: app/node-cost-profile.json - a per-node file, gitignored ("Gui's
// box: one number, set once" = write the file once per node). Env override:
// CF_NODE_COST_PROFILE_FILE points at any path. Absent, unreadable or invalid
// profile => null => NO implied stamp anywhere (honest absence; the cards fall
// back to the step-1 wording).
import { readFileSync } from "node:fs";
import { isAbsolute, resolve } from "node:path";

export type NodeCostProfile = {
  watts_under_load: number;  // wall watts while the node is generating
  kwh_price_usd: number;     // $ per kWh at this node
  tokens_per_sec: number;    // implied throughput at load (tokens/sec)
};

export function nodeCostProfile(): NodeCostProfile | null {
  const override = (process.env.CF_NODE_COST_PROFILE_FILE || "").trim();
  const candidates: string[] = override
    ? [isAbsolute(override) ? override : resolve(/*turbopackIgnore: true*/ process.cwd(), override)]
    : [resolve(process.cwd(), "node-cost-profile.json")];
  for (const p of candidates) {
    try {
      const raw = JSON.parse(readFileSync(p, "utf8")) as Record<string, unknown>;
      const w = Number(raw.watts_under_load);
      const k = Number(raw.kwh_price_usd);
      const t = Number(raw.tokens_per_sec);
      // Validation law: a profile that cannot produce an honest rate is no
      // profile at all - never guess, never default to a number.
      if (!Number.isFinite(w) || w <= 0) continue;
      if (!Number.isFinite(k) || k < 0) continue;
      if (!Number.isFinite(t) || t <= 0) continue;
      return { watts_under_load: w, kwh_price_usd: k, tokens_per_sec: t };
    } catch { /* absent / unreadable / bad JSON -> next candidate */ }
  }
  return null;
}

// IMPLIED $ per million tokens: seconds for 1M tokens = 1e6 / tokens_per_sec;
// kWh = (watts/1000) * (seconds/3600); $ = kWh * price. The cost is linear in
// tokens, so this collapses to ONE constant per node profile - the spec's
// "one number, set once".
export function impliedUsdPerMtok(p: NodeCostProfile): number {
  const secondsPerMtok = 1_000_000 / p.tokens_per_sec;
  const kwhPerMtok = (p.watts_under_load / 1000) * (secondsPerMtok / 3600);
  return kwhPerMtok * p.kwh_price_usd;
}

// Implied $ for one run of tokensTotal tokens (same linear law).
export function impliedRunUsd(p: NodeCostProfile, tokensTotal: number): number {
  return impliedUsdPerMtok(p) * (tokensTotal / 1_000_000);
}

// The spec's stamp text: 'self-hosted @ implied $0.00xx / Mtok'. 4 decimals so
// a small implied rate never rounds to $0.00 and claims a rate it did not have
// (the step-1 honest-money law).
export function impliedStampText(p: NodeCostProfile): string {
  return `self-hosted @ implied $${impliedUsdPerMtok(p).toFixed(4)} / Mtok`;
}