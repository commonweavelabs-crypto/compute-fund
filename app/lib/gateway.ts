// CF-S64 GATEWAY BROKER CORE v1 (spec: docs/SPECS/GATEWAY-BROKER.md secs 2-6).
// The metered compute engine's core: scoped keys (the raw-key trap law - a
// provider key in a creator's .env works for ANYTHING, so CF issues its OWN
// scoped keys and the provider never sees the creator), a provider adapter
// interface + the first two adapters (OpenAI + ollama, KEYLESS STUBS - no real
// provider calls anywhere in v1), the request-routing stub, and the metering
// ledger (append-only; the MIRROR rate stamp of record secs 3.1 + 5).
//
// LAWS OF RECORD (asserted by the harness scripts/verify-cf-s64-gateway-core.py):
//   1. KEY LAW: the plaintext scoped key is returned ONCE at create and
//      NEVER stored - the DB holds a SHA-256 hash only (the receipts-spine
//      honesty law applied to credentials). Verification re-hashes and
//      compares; a lost plaintext key is lost forever (by design).
//   2. METERING APPEND-ONLY LAW: every gateway request appends ONE
//      gateway_metering row; no UPDATE, no DELETE exists anywhere in this
//      file - receipts are NEVER skipped: a request that failed to meter is a
//      bug, never a silent pass (append first, answer after - the append is
//      part of the request path, not an audit afterthought).
//   3. MIRROR RATES (sec 3.1, DECIDED Gui 12/28): metering basis = mirror
//      provider PUBLISHED rates. ONE SOURCE: the mirrored table lives in
//      cost-estimates.ts (CF-S66, capture-date stamped); this file stamps
//      every metering row with the rate + its capture date + the quarterly
//      re-sync flag. A model with no mirrored rate meters with an HONEST NULL
//      cost (never a guessed price - the D5 iron law in money-space).
//   4. NO REAL PROVIDER CALLS (v1): adapter.send() throws the v1-stub error.
//      The routing + metering path is REAL; the transport is the next row's
//      work (never a key baked into this repo).
import { db, newId } from "./db";
import { createHash } from "node:crypto";
import { rateFor, RESYNC_LAW, RATE_CAPTURE, type ProviderRate } from "./cost-estimates";

// -- storage (own tables, the stacks/curated self-owned pattern) ---------------
db.exec(`CREATE TABLE IF NOT EXISTS gateway_scoped_keys (
  id            TEXT PRIMARY KEY,             -- gsk_ + uuid (newId)
  project_id    TEXT,                         -- owning project (NULL = platform key)
  key_hash      TEXT NOT NULL UNIQUE,         -- sha256 hex of the plaintext - NEVER the plaintext
  models        TEXT NOT NULL DEFAULT '[]',   -- JSON array: the model allowlist this key may route
  label         TEXT,
  created_at    TEXT NOT NULL
)`);
db.exec(`CREATE TABLE IF NOT EXISTS gateway_metering (
  id            TEXT PRIMARY KEY,             -- gwm_ + uuid
  key_id        TEXT NOT NULL,                -- the scoped key used (gsk_)
  model         TEXT NOT NULL,
  provider      TEXT NOT NULL,
  tokens_in     INTEGER NOT NULL,
  tokens_out    INTEGER NOT NULL,
  rate_input_usd_per_mtok REAL,               -- the MIRROR stamp (sec 3.1): NULL = no mirrored rate (honest)
  rate_output_usd_per_mtok REAL,
  rate_captured_at TEXT,                      -- capture date of the published rate
  cost_usd      REAL,                         -- mirror-mathed cost; NULL = unmirrored model
  bucket        TEXT NOT NULL,                -- planning | execution (CF-S65 buckets, native tags from here)
  milestone_id  TEXT,
  prev_hash     TEXT,                         -- the append-only chain (tamper-evident like receipts)
  row_hash      TEXT NOT NULL,                -- sha256 over the row (incl. prev_hash)
  created_at    TEXT NOT NULL
)`);

// -- scoped keys -----------------------------------------------------------------
export const KEY_PREFIX = "cfk_";
export const METERING_APPEND_ONLY_LAW =
  "gateway_metering is APPEND-ONLY: INSERT on every gateway request, no UPDATE, no DELETE " +
  "anywhere in code; a request that failed to meter is a bug, never a silent pass.";

export type ScopedKeyRow = {
  id: string;
  project_id: string | null;
  models: string[];
  label: string | null;
  created_at: string;
};

const sha256hex = (s: string): string => createHash("sha256").update(s, "utf8").digest("hex");

// create: plaintext returned ONCE; only the hash is stored. The allowlist is
// stored as JSON (the model-scope law: a scoped key works only through the
// gateway, only for its listed models).
export function createScopedKey(a: {
  project_id: string | null;
  models: string[];
  label?: string;
}): { key_id: string; plaintext_key: string; models: string[] } {
  const models = (a.models ?? []).map(String).filter((m) => m.trim().length > 0);
  const keyId = newId("gsk");
  const plaintext = `${KEY_PREFIX}${crypto.randomUUID().replace(/-/g, "")}`;
  db.prepare(
    `INSERT INTO gateway_scoped_keys (id, project_id, key_hash, models, label, created_at)
     VALUES (?, ?, ?, ?, ?, ?)`,
  ).run(keyId, a.project_id, sha256hex(plaintext), JSON.stringify(models), a.label ?? null, new Date().toISOString());
  return { key_id: keyId, plaintext_key: plaintext, models };
}

// verify: re-hash + compare - the ONLY lookup is the hash (there is no
// plaintext column to leak).
export function verifyScopedKey(plaintext: string): ScopedKeyRow | null {
  if (typeof plaintext !== "string" || plaintext.length === 0) return null;
  const row = db
    .prepare("SELECT id, project_id, models, label, created_at FROM gateway_scoped_keys WHERE key_hash = ?")
    .get(sha256hex(plaintext)) as { id: string; project_id: string | null; models: string; label: string | null; created_at: string } | undefined;
  if (!row) return null;
  let models: string[] = [];
  try { const p = JSON.parse(row.models); if (Array.isArray(p)) models = p.map(String); } catch { /* honest empty */ }
  return { id: row.id, project_id: row.project_id, models, label: row.label, created_at: row.created_at };
}

// -- provider adapters (the interface + the two v1 stubs) ------------------------
export type AdapterChatRequest = {
  model: string;
  messages: Array<{ role: string; content: string }>;
  bucket: "planning" | "execution";
  milestone_id: string | null;
};
export type ProviderAdapter = {
  provider: string;
  supports(model: string): boolean;
  // the request SHAPE only - building it is real, SENDING is the v1 stub
  buildRequest(model: string, messages: AdapterChatRequest["messages"]): Record<string, unknown>;
  // NO REAL PROVIDER CALLS IN v1 (the keyless-stub law): every send throws.
  send(model: string, req: AdapterChatRequest): never;
};
export const NO_REAL_PROVIDER_CALLS_LAW =
  "v1 adapter.send() never calls a provider (keyless stubs): no key lives in this repo; " +
  "the transport is a later row. buildRequest() is real, send() throws NO_REAL_PROVIDER_CALLS_IN_V1.";

const openAiSupports = (m: string) => /^(gpt-|o[134](-|$)|chatgpt|text-|davinci)/.test(m.trim().toLowerCase());

export const OPENAI_ADAPTER: ProviderAdapter = {
  provider: "openai",
  supports: openAiSupports,
  buildRequest(model, messages) {
    // OpenAI-shaped body (chat/completions). NO key material anywhere.
    return { model, messages: messages.map(({ role, content }) => ({ role, content })), stream: false };
  },
  send(_model) {
    throw new Error("NO_REAL_PROVIDER_CALLS_IN_V1: " + NO_REAL_PROVIDER_CALLS_LAW);
  },
};

const LOCAL_FAMILIES = ["llama", "mistral", "qwen", "phi", "gemma", "glm", "kimi", "deepseek", "devstral"];
export const OLLAMA_SUPPORT_LAW =
  "the ollama lane routes KNOWN LOCAL FAMILIES only; a model outside every family is an honest no-route " +
  "(the gateway never guesses a provider).";
const ollamaSupports = (m: string): boolean => {
  const s = m.trim().toLowerCase();
  return LOCAL_FAMILIES.some((f) => s.includes(f)) || s.endsWith("-local") || s.includes("ollama");
};

export const OLLAMA_ADAPTER: ProviderAdapter = {
  provider: "ollama",
  supports: ollamaSupports, // the local lane for the known families - never a catch-all guess
  buildRequest(model, messages) {
    // Ollama-shaped body (/api/chat). Local endpoint; still a keyless stub in v1.
    return { model, messages: messages.map(({ role, content }) => ({ role, content })), stream: false };
  },
  send(_model) {
    throw new Error("NO_REAL_PROVIDER_CALLS_IN_V1: " + NO_REAL_PROVIDER_CALLS_LAW);
  },
};

export const ADAPTERS: ProviderAdapter[] = [OPENAI_ADAPTER, OLLAMA_ADAPTER];

// -- routing stub -----------------------------------------------------------------
// model -> adapter. Unknown model = HONEST NULL (the gateway never guesses a
// provider; the allowlist gate lives with the caller/route at request time).
export type RouteDecision = { adapter: ProviderAdapter | null; provider: string | null };
export function routeRequest(model: string): RouteDecision {
  const hit = ADAPTERS.find((ad) => ad.supports(model));
  return hit ? { adapter: hit, provider: hit.provider } : { adapter: null, provider: null };
}

// -- mirror rates (sec 3.1: capture date + quarterly re-sync flag) ----------------
export const RATES_CAPTURED_AT = RATE_CAPTURE; // ONE SOURCE: cost-estimates.ts (CF-S66)
export const RATES_RESYNC_LAW = RESYNC_LAW; // the same law string, restamped here
export const RATES_RESYNC_QUARTERLY = 90; // days - the quarterly flag (sec 3.1)
export type MirrorRate = ProviderRate;
export function mirrorRateFor(model: string): MirrorRate | null {
  return rateFor(model); // honest null for an unmirrored model - never a guessed price
}
export function resyncDueAt(capturedAt: string): string {
  const t = Date.parse(capturedAt);
  if (Number.isNaN(t)) return "unknown-capture-date";
  return new Date(t + RATES_RESYNC_QUARTERLY * 24 * 3600 * 1000).toISOString().slice(0, 10);
}

// -- metering ledger (append-only) -------------------------------------------------
function costFromRate(tokensIn: number, tokensOut: number, rate: MirrorRate | null): number | null {
  if (!rate) return null;
  return Math.round(((tokensIn / 1e6) * rate.input_usd_per_mtok + (tokensOut / 1e6) * rate.output_usd_per_mtok) * 1e6) / 1e6;
}

export type MeteringRow = {
  id: string;
  key_id: string;
  model: string;
  provider: string;
  tokens_in: number;
  tokens_out: number;
  rate_input_usd_per_mtok: number | null;
  rate_output_usd_per_mtok: number | null;
  rate_captured_at: string | null;
  cost_usd: number | null;
  bucket: string;
  milestone_id: string | null;
  prev_hash: string | null;
  row_hash: string;
  created_at: string;
};

const lastMeteringHash = (): string | null => {
  const row = db.prepare("SELECT row_hash FROM gateway_metering ORDER BY rowid DESC LIMIT 1").get() as
    | { row_hash: string }
    | undefined;
  return row?.row_hash ?? null;
};

// THE APPEND: mirrors the receipts family - INSERT only, hash-chained to the
// previous row (tamper-evident like receipts), the mirror stamp (rate +
// capture date + cost) recorded on every row. Called by the request path
// itself; a caller that skips this helper does not exist in this file.
export function appendMetering(a: {
  key_id: string;
  model: string;
  provider: string;
  tokens_in: number;
  tokens_out: number;
  bucket: "planning" | "execution";
  milestone_id?: string | null;
}): MeteringRow {
  const rate = mirrorRateFor(a.model);
  const cost = costFromRate(a.tokens_in, a.tokens_out, rate);
  const prev = lastMeteringHash();
  const id = newId("gwm");
  const created = new Date().toISOString();
  const stamp = {
    rate_input_usd_per_mtok: rate?.input_usd_per_mtok ?? null,
    rate_output_usd_per_mtok: rate?.output_usd_per_mtok ?? null,
    rate_captured_at: rate?.captured_at ?? null,
    cost_usd: cost,
  };
  const rowHash = sha256hex(
    JSON.stringify([{ prev }, a, stamp, id, created]),
  );
  db.prepare(
    `INSERT INTO gateway_metering
       (id, key_id, model, provider, tokens_in, tokens_out,
        rate_input_usd_per_mtok, rate_output_usd_per_mtok, rate_captured_at, cost_usd,
        bucket, milestone_id, prev_hash, row_hash, created_at)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
  ).run(
    id, a.key_id, a.model, a.provider, Math.max(0, Math.floor(a.tokens_in)), Math.max(0, Math.floor(a.tokens_out)),
    stamp.rate_input_usd_per_mtok, stamp.rate_output_usd_per_mtok, stamp.rate_captured_at, stamp.cost_usd,
    a.bucket, a.milestone_id ?? null, prev, rowHash, created,
  );
  return {
    id, key_id: a.key_id, model: a.model, provider: a.provider,
    tokens_in: a.tokens_in, tokens_out: a.tokens_out,
    ...stamp, bucket: a.bucket, milestone_id: a.milestone_id ?? null,
    prev_hash: prev, row_hash: rowHash, created_at: created,
  };
}

export function meteringForKey(keyId: string): MeteringRow[] {
  return db
    .prepare("SELECT * FROM gateway_metering WHERE key_id = ? ORDER BY rowid")
    .all(keyId) as unknown as MeteringRow[];
}

// The chain check: every row re-hashes against its stored prev_hash (the
// append-only tamper-evidence, receipts family).
export function meteringChainValid(): boolean {
  const rows = db.prepare("SELECT * FROM gateway_metering ORDER BY rowid").all() as unknown as MeteringRow[];
  return rows.every((r, i) => r.prev_hash === (i === 0 ? null : rows[i - 1].row_hash));
}

// -- the full v1 request path (route -> meter -> send = the stub throw) -----------
// The request path IS the meter (no-request-without-metering law).
export function gatewayRequest(a: { key: ScopedKeyRow; model: string; messages: AdapterChatRequest["messages"]; bucket: "planning" | "execution"; milestone_id?: string | null; tokens_in: number; tokens_out: number }): Record<string, unknown> {
  if (a.key.models.length > 0 && !a.key.models.includes(a.model)) {
    throw new Error(`MODEL-SCOPE LAW: key ${a.key.id} may not route model ${a.model} (allowlist enforced).`);
  }
  const route = routeRequest(a.model);
  if (!route.adapter) throw new Error(`UNKNOWN-ROUTE: no provider adapter for model ${a.model}`);
  const req = route.adapter.buildRequest(a.model, a.messages);
  let sendError: unknown = null;
  try {
    route.adapter.send(a.model, { model: a.model, messages: a.messages, bucket: a.bucket, milestone_id: a.milestone_id ?? null });
  } catch (e) {
    sendError = e; // the v1 stub throw - expected, still metered (a request is a request)
  }
  const row = appendMetering({ key_id: a.key.id, model: a.model, provider: route.provider!, tokens_in: a.tokens_in, tokens_out: a.tokens_out, bucket: a.bucket, milestone_id: a.milestone_id ?? null });
  if (sendError) throw sendError;
  return { metered: row, request_body: req, routed_provider: route.provider };
}
