// CF-S13 step 2: the shared agent-verb spine (MCP spec sections 3/4/5).
// The four REST verb routes (app/app/api/agent/{propose,claim,close,note}/
// route.ts) call into here; the laws live in ONE place (modular law): the
// step-3 MCP server and the later thin CLI front these same code paths.
import { createHash } from "node:crypto";
import { NextResponse } from "next/server";
import {
  db, newId, agentTokenByHash, stampAgentTokenUsed, agentHourlyWriteCount,
  agentHourlyDecisionOpens, agentHourlyPageEdits,
  insertReceipt, insertAgentEvent,
} from "./db";

export const WRITE_VERBS = ["propose", "claim", "close", "note"] as const;
export type WriteVerb = (typeof WRITE_VERBS)[number];

// CF-S35 step 3: ask_decision joins the gate chain as a fifth agent verb via
// a WIDENED type (the step-4 cancel precedent: WRITE_VERBS keeps the four
// milestone verbs - ask_decision is a fifth token scope, default-OFF at
// /account/agents, and rides its own receipt stream for the hourly cap).
// CF-S50: 'update_page' joins the same way (the page-editing door - the
// owner's prerogative, NOT a spine verb; it is NOT in WRITE_VERBS). Its
// scope joins /account/agents SCOPES at mint (default OFF) and it rides its
// own receipt stream (kind 'page') for the hourly cap.
export type AgentVerb = WriteVerb | "ask_decision" | "update_page";

// Hourly cap per token. Spec section 4 says "hourly" without a number; this
// build's choice: 60 writes per token per hour - generous for real milestone
// work. Section 6 keeps bursts flagged-not-blocked, so the cap is a backstop,
// not a policy (the report page's 5/hour is for anonymous web forms; agents
// are authenticated, rate-limited, and receipted).
export const MAX_WRITES_PER_HOUR = 60;

export type AgentAuth = {
  tokenId: string;
  userId: string;
  agentName: string;
  projectId: string;
  scopes: string[];
};

export type AgentProject = {
  id: string; cfq_id: string; owner_id: string; claimed: number; falsified_by: string;
};

export type WriteCtx = {
  auth: AgentAuth;
  project: AgentProject;
  body: Record<string, unknown>;
};

// A state-machine refusal (claim/close on the wrong state): the route maps it
// to 409. Distinct from a validation 422 - the request was well-formed, the
// STATION is not in a state that admits this move.
export class AgentConflict extends Error {
  reason: string;
  constructor(reason: string) {
    super(reason);
    this.reason = reason;
  }
}

function safeScopes(json: string): string[] {
  try {
    const v = JSON.parse(json);
    return Array.isArray(v) ? v.filter((s): s is string => typeof s === "string") : [];
  } catch {
    return [];
  }
}

// The honeypot (spec section 3: "honeypot trips -> fake success, nothing
// stored (the report-page pattern)"): a filled `website` field means a bot.
// The fake 200 wastes the bot's effort and stores NOTHING. Checked BEFORE
// auth so tokenless bots still get the fake success (the report-page pattern).
export function honeypotTripped(body: Record<string, unknown>): boolean {
  const w = body.website;
  return typeof w === "string" && w.trim().length > 0;
}

// The ownership gate (spec section 4, digest section 6 claim law):
// - claim/close: the token's user must BE the project owner (verified-owner
//   law). On an UNCLAIMED project the owner is the system user, so no token
//   can claim/close there - the open gates admit proposals and notes only.
// - propose/note: open gates on UNCLAIMED projects (open gates); owner-only
//   on claimed ones - community proposals from strangers are the site's
//   endorsement queue, NOT a free-for-all for agents.
function ownershipOk(
  auth: AgentAuth, project: AgentProject, verb: AgentVerb
): { ok: true } | { ok: false; reason: string } {
  if (verb === "claim" || verb === "close") {
    if (project.owner_id !== auth.userId) {
      return {
        ok: false,
        reason: "Only the project owner's agent can claim or close milestones (verified-owner law, the claim law).",
      };
    }
    return { ok: true };
  }
  // CF-S35 step 3: ask_decision rides the verified-owner law - the question
  // is addressed to the OWNER, so a stranger's agent cannot open an
  // owner-private question on someone else's project. On UNCLAIMED projects
  // the owner is the system user, so no token can ask there (consistent with
  // claim/close - the open-gates surface stays propose/note).
  if (verb === "ask_decision") {
    if (project.owner_id !== auth.userId) {
      return {
        ok: false,
        reason: "Only the project owner's agent can ask decisions (verified-owner law): the question is addressed to the owner - a stranger's agent cannot open an owner-private question on someone else's project.",
      };
    }
    return { ok: true };
  }
  // CF-S50: update_page rides the VERIFIED-OWNER law on EVERY project state
  // (the owner door's law - page editing is the owner's prerogative; the
  // row's own event text: 'owner <id> edited <field>'). The open-gates
  // surface stays propose/note per the comment above; on UNCLAIMED projects
  // the owner is the system user, so no agent token can edit a stub's page.
  if (verb === "update_page") {
    if (project.owner_id !== auth.userId) {
      return {
        ok: false,
        reason: "Only the project owner's agent can edit the project page (verified-owner law): page editing is the owner's prerogative - a stranger's agent cannot rewrite someone else's page.",
      };
    }
    return { ok: true };
  }
  if (project.claimed === 1 && project.owner_id !== auth.userId) {
    return {
      ok: false,
      reason: "On claimed projects, only the owner's agent can propose or note. Community proposals from strangers are the endorsement queue, not a free-for-all.",
    };
  }
  return { ok: true };
}

// Rate limit (spec section 4: "hourly"; section 3 refusal: 429 + Retry-After).
// Counted from the append-only transition spine - no counter table to drift.
function rateLimitGate(auth: AgentAuth, verb: AgentVerb): { ok: true } | { ok: false; res: NextResponse } {
  // CF-S35 step 3: decision opens are NOT transitions, so the transitions
  // counter cannot see them - the ask_decision door counts its OWN receipt
  // stream (receipts kind 'decision' by token). Same cap, same 429 shape;
  // the four milestone verbs keep their counter untouched.
  const { n, oldest } = verb === "ask_decision"
    ? agentHourlyDecisionOpens(auth.tokenId)
    : verb === "update_page"
      ? agentHourlyPageEdits(auth.tokenId) // CF-S50: page edits count from the page receipts (no transition is written)
      : agentHourlyWriteCount(auth.tokenId);
  if (n < MAX_WRITES_PER_HOUR) return { ok: true };
  let retryAfter = 3600;
  if (oldest) {
    const t = Date.parse(oldest.endsWith("Z") ? oldest : `${oldest}Z`);
    if (!Number.isNaN(t)) retryAfter = Math.max(1, Math.ceil((t + 3_600_000 - Date.now()) / 1000));
  }
  return {
    ok: false,
    res: NextResponse.json(
      { error: `Rate limit: ${MAX_WRITES_PER_HOUR} writes per hour per agent token. Slow down.` },
      { status: 429, headers: { "Retry-After": String(retryAfter) } }
    ),
  };
}

// beginAgentWrite: the full gate sequence in ONE place - the verb routes never
// reimplement the laws. Order: honeypot -> auth (401) -> slug (400/404) ->
// token/project match (403) -> scope (403) -> ownership (403) -> rate (429).
// The honeypot fake-success returns ok:false with the fake 200 as the
// response (nothing stored, no write performed).
export async function beginAgentWrite(
  req: Request, verb: AgentVerb
): Promise<{ ok: true; ctx: WriteCtx } | { ok: false; res: NextResponse }> {
  const body = (await req.json().catch(() => ({}))) as Record<string, unknown>;
  if (honeypotTripped(body)) {
    return { ok: false, res: NextResponse.json({ ok: true }) };
  }
  // -- auth: bearer token; store-at-mint resolution (SHA-256 of the raw);
  //    unknown or revoked = dead (401 - the credential itself, not a scope).
  //    Shape: cfa_ + 32 hex chars - the MAIN tree's step-1 token (16 random
  //    bytes; the step-1 verify script asserts this shape, ec99f61). The
  //    sandbox port carried a {64} regex for the sandbox's own mint; the verb
  //    follows the tree it ships in.
  const header = req.headers.get("authorization") ?? "";
  const m = header.match(/^Bearer\s+(cfa_[0-9a-f]{32})$/i);
  if (!m) {
    return {
      ok: false,
      res: NextResponse.json(
        { error: "Agent token required. Send Authorization: Bearer <token> - the cfa_ token minted at /account/agents." },
        { status: 401 }
      ),
    };
  }
  const token = agentTokenByHash(createHash("sha256").update(m[1]).digest("hex"));
  if (!token) {
    return { ok: false, res: NextResponse.json({ error: "Unknown agent token." }, { status: 401 }) };
  }
  if (token.revoked_at) {
    return { ok: false, res: NextResponse.json({ error: "Agent token revoked." }, { status: 401 }) };
  }
  // Every authenticated use stamps last_used_at (spec section 4 audit line) -
  // stamped here, before the scope/ownership gates: a use is a use.
  stampAgentTokenUsed(token.id);
  const auth: AgentAuth = {
    tokenId: token.id,
    userId: token.user_id,
    agentName: token.agent_name,
    projectId: token.project_id,
    scopes: safeScopes(token.scopes),
  };
  // -- slug: missing 400, unknown 404 (step-1 route conventions).
  const slug = typeof body.slug === "string" ? body.slug.trim() : "";
  if (!slug) {
    return { ok: false, res: NextResponse.json({ error: "Missing slug." }, { status: 400 }) };
  }
  const project = db.prepare(
    "SELECT id, cfq_id, owner_id, claimed, falsified_by FROM projects WHERE slug = ?"
  ).get(slug) as AgentProject | undefined;
  if (!project) {
    return { ok: false, res: NextResponse.json({ error: "Unknown project." }, { status: 404 }) };
  }
  // -- the token is scoped to ONE project (spec section 4): a slug mismatch
  //    means the agent is aiming at the wrong project - refused, not rerouted.
  if (project.id !== auth.projectId) {
    return {
      ok: false,
      res: NextResponse.json(
        { error: "This token is scoped to one project; it cannot write to this slug." },
        { status: 403 }
      ),
    };
  }
  // -- scope: the token must carry this verb (scopes default OFF at mint).
  if (!auth.scopes.includes(verb)) {
    return {
      ok: false,
      res: NextResponse.json(
        { error: `Token scope missing: '${verb}' is not enabled for this agent. The owner enables scopes at /account/agents.` },
        { status: 403 }
      ),
    };
  }
  // -- ownership gate (spec section 4).
  const own = ownershipOk(auth, project, verb);
  if (!own.ok) {
    return { ok: false, res: NextResponse.json({ error: own.reason }, { status: 403 }) };
  }
  // -- rate limit last: the deterministic gates answer first.
  const rate = rateLimitGate(auth, verb);
  if (!rate.ok) return rate;
  return { ok: true, ctx: { auth, project, body } };
}

// Per-project write serialization (spec section 4: "per-project concurrency
// of 1 write"). In-process (single process, spec section 5): a promise chain
// per project id - writes queue, none is dropped, none interleaves.
const projectLocks = new Map<string, Promise<unknown>>();
export function withProjectWriteLock<T>(projectId: string, fn: () => T | Promise<T>): Promise<T> {
  const prev = projectLocks.get(projectId) ?? Promise.resolve(undefined);
  const next = prev.then(() => fn(), () => fn());
  projectLocks.set(projectId, next.catch(() => undefined));
  return next;
}

// receiptedWrite: the ONE write path (spec section 5: "validate -> ownership/
// scope check -> append receipt + event -> return the receipt id. No
// receipt-less mutation, ever (digest section 3)"). mutate() performs the
// INSERT-only milestone mutation; the receipts row (kind 'milestone') and the
// events row (kind 'milestone', ref_id = the milestone) land in the SAME
// transaction - if any insert fails, everything rolls back: no half-written
// history, ever.
export function receiptedWrite(opts: {
  projectId: string;
  cfqId: string;
  // CF-S28 step 4: 'cancel' joins the verb vocabulary HERE only - the
  // owner-human door (V3-17 'only owners cancel'). WRITE_VERBS and the four
  // agent verb routes keep their WriteVerb type (the scopes law is untouched:
  // no agent token can ever carry a 'cancel' scope - cancel-never-delete is
  // an owner/human action, MCP spec section 3).
  // CF-S48 step 1 widens it once more the same way: 'reassign' joins the
  // owner-human door vocabulary HERE only - never a token scope (spec V3-28:
  // reassignment is the owner's prerogative, V3-27; the door is session-owner
  // gated, so the widened verb can never ride the token path either).
  // CF-S86: 'skill-tag' joins the same owner-human door (the pre-claim X
  // mutation of MILESTONE-SKILL-TAGS.md - receipted, never a token scope).
  verb: WriteVerb | "cancel" | "reassign" | "skill-tag";
  // CF-S28: the community voice path rides the SAME single write path -
  // tokenId null = the human/system receipts law (the schema comment:
  // "NULL = human/system path"). The agent path always passes its token id
  // (behavior untouched - the four verbs + the MCP tools + the CLI front
  // this code unchanged).
  tokenId: string | null;
  // CF-S28: honest attribution - the community receipt stamps
  // 'community-voice'; the agent path keeps the 'agent-protocol' default.
  model?: string;
  userId: string;
  milestoneId: string;
  receiptOutcome: "success" | "failure";
  mutate: () => void;
}): string {
  const receiptId = newId("rcp");
  db.exec("BEGIN IMMEDIATE");
  try {
    opts.mutate();
    insertReceipt({
      id: receiptId,
      project_id: opts.projectId,
      cfq_id: opts.cfqId,
      ts: new Date().toISOString(),
      model: opts.model ?? "agent-protocol",
      kind: "milestone",
      tokens_in: 0,
      tokens_out: 0,
      cost_usd: 0,
      outcome: opts.receiptOutcome,
      // the claim-flow/takedown precedent: a descriptive ref in output_hash
      output_hash: `milestone:${opts.verb}:${opts.milestoneId}`,
      api_key_id: null,
      agent_token_id: opts.tokenId,
      // CF-S24: the milestone binding (set at write time; the rollup groups on it)
      milestone_id: opts.milestoneId,
    });
    insertAgentEvent(opts.projectId, opts.userId, opts.milestoneId);
    db.exec("COMMIT");
  } catch (e) {
    try { db.exec("ROLLBACK"); } catch { /* transaction already gone */ }
    throw e;
  }
  return receiptId;
}

// Shared body-field validators (422 errors-array convention, step-1 shape).
export function strField(
  body: Record<string, unknown>, field: string,
  errors: Array<{ field: string; rule: string }>,
  opts: { required?: boolean; max: number }
): string | null {
  const v = body[field];
  if (v === undefined || v === null || (typeof v === "string" && v.trim() === "")) {
    if (opts.required) errors.push({ field, rule: `required (max ${opts.max} characters)` });
    return null;
  }
  if (typeof v !== "string") {
    errors.push({ field, rule: "must be a string" });
    return null;
  }
  const t = v.trim();
  if (t.length > opts.max) {
    errors.push({ field, rule: `max ${opts.max} characters (got ${t.length})` });
    return null;
  }
  return t;
}

export function strArrayField(
  body: Record<string, unknown>, field: string,
  errors: Array<{ field: string; rule: string }>,
  opts: { required?: boolean; max: number; maxItems: number }
): string[] | null {
  const v = body[field];
  if (v === undefined || v === null) {
    if (opts.required) errors.push({ field, rule: `required (array of strings, max ${opts.maxItems})` });
    return null;
  }
  if (!Array.isArray(v)) {
    errors.push({ field, rule: "must be an array of strings" });
    return null;
  }
  if (v.length > opts.maxItems) {
    errors.push({ field, rule: `max ${opts.maxItems} items (got ${v.length})` });
    return null;
  }
  const out: string[] = [];
  for (const item of v) {
    if (typeof item !== "string" || item.trim() === "") {
      errors.push({ field, rule: "every item must be a non-empty string" });
      return null;
    }
    if (item.trim().length > opts.max) {
      errors.push({ field, rule: `items: max ${opts.max} characters each` });
      return null;
    }
    out.push(item.trim());
  }
  return out;
}

export function numField(
  body: Record<string, unknown>, field: string,
  errors: Array<{ field: string; rule: string }>,
  opts: { required?: boolean; min: number; max: number }
): number | null {
  const v = body[field];
  if (v === undefined || v === null) {
    if (opts.required) errors.push({ field, rule: `required (number, ${opts.min}..${opts.max})` });
    return null;
  }
  if (typeof v !== "number" || !Number.isFinite(v)) {
    errors.push({ field, rule: "must be a number" });
    return null;
  }
  if (v < opts.min || v > opts.max) {
    errors.push({ field, rule: `must be between ${opts.min} and ${opts.max}` });
    return null;
  }
  return v;
}

export function enumField(
  body: Record<string, unknown>, field: string,
  errors: Array<{ field: string; rule: string }>,
  allowed: readonly string[], opts: { required?: boolean }
): string | null {
  const v = body[field];
  if (v === undefined || v === null || v === "") {
    if (opts.required) errors.push({ field, rule: `required: one of ${allowed.join(", ")}` });
    return null;
  }
  if (typeof v !== "string" || !allowed.includes(v)) {
    errors.push({ field, rule: `must be one of ${allowed.join(", ")} (got ${JSON.stringify(v)})` });
    return null;
  }
  return v;
}