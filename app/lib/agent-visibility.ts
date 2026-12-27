// CF-S84 AGENT-ASSIGNMENT VISIBILITY (spec: docs/SPECS/AGENT-ASSIGNMENT-VISIBILITY.md).
// Every milestone card shows its WORKER: the assigned/claiming agent id + the
// model/endpoint it ran + a LIVE badge driven by the CANONICAL SIGNALS
// heartbeat (never guesswork), plus an advisory SUGGESTED line on unclaimed
// cards. A READ-ONLY view layer: every value is resolved from spines that
// already exist - the CF-S48 assignment table, the CF-S13 claim stamps on the
// transition spine, the receipts' model stamps, the canonical signals file -
// and NOTHING here writes.
//
// LAWS OF RECORD (asserted by scripts/verify-cf-s84-agent-assignability.py):
//   1. HEARTBEAT LAW: LIVE = the canonical signals file's generated_at is
//      < 15 minutes old. Missing / stale / garbled = NOT live, never guessed
//      (the spec's "no guesswork" is a hard negative as well).
//   2. WORKER RESOLUTION ORDER: the owner's CURRENT DIRECTION first (the
//      CF-S48 milestone_assignments row, rowid = the true sequence), then the
//      spine's claim stamp (the CF-S23 actor chain) - who directs the work
//      vs who claimed it are both honest, the assignment wins.
//   3. MODEL STAMP: the card's model line = the model on the milestone's
//      most recent milestone-bound receipt (the engine that ACTUALLY ran) -
//      absent = honest null, never a guessed model.
//   4. SUGGESTED = ADVISORY ONLY: derived from the project's own successful
//      receipts (past performance); a project with no history gets an honest
//      absence - and a suggestion NEVER constrains who claims.
import { existsSync, readFileSync } from "fs";
import { join } from "path";
import { db } from "./db";

export const LIVE_MAX_AGE_MIN = 15;
export const SIGNALS_LAW =
  "canonical signals heartbeat: LIVE only when the canonical file's generated_at is < 15 min old; " +
  "missing/stale/garbled = NOT live - the probe is never guessed.";

// The canonical heartbeat location: env override first, then the canonical
// writer's home path (vox_work/qwen4/SIGNALS.json). A harness points
// CF_SIGNALS_PATH at a controlled file; a deployment without the writer is an
// honest absence (the badge simply never claims LIVE).
export function heartbeatPath(): string {
  return (
    process.env.CF_SIGNALS_PATH ||
    join(process.env.USERPROFILE || process.env.HOME || "", "vox_work", "qwen4", "SIGNALS.json")
  );
}

export type Heartbeat = {
  live: boolean;
  age_minutes: number | null;
  generated_at: string | null;
  path: string;
  decision: string | null;
  note: string;
};

// generated_at parses in the writer's local form ("YYYY-MM-DD HH:MM:SS") and
// ISO. Unparseable timestamps are NOT live (a card never claims running on a
// reading it could not honestly evaluate).
export function readHeartbeat(now = Date.now()): Heartbeat {
  const path = heartbeatPath();
  const dead: Heartbeat = {
    live: false, age_minutes: null, generated_at: null, path, decision: null,
    note: "the canonical signals file is absent - no LIVE badge is claimed (honest absence)",
  };
  if (!existsSync(/*turbopackIgnore: true*/ path)) return dead;
  let raw: string;
  try {
    raw = readFileSync(/*turbopackIgnore: true*/ path, "utf8");
  } catch {
    return { ...dead, note: "the canonical signals file is unreadable - no LIVE badge is claimed" };
  }
  let generated: string | null = null;
  let decision: string | null = null;
  try {
    const j = JSON.parse(raw) as Record<string, unknown>;
    generated = typeof j.generated_at === "string" ? j.generated_at : null;
    decision = typeof j.decision === "string" ? j.decision : null;
  } catch {
    return { ...dead, note: "the canonical signals file is garbled - no LIVE badge is claimed" };
  }
  if (!generated) return { ...dead, note: "the heartbeat carries no generated_at - no LIVE badge is claimed" };
  const t = Date.parse(generated) || Date.parse(generated.replace(" ", "T"));
  if (!Number.isFinite(t) || Number.isNaN(t)) {
    return { ...dead, generated_at: generated, note: "the heartbeat timestamp is unparseable - NOT live (never guessed)" };
  }
  const age = (now - t) / 60_000;
  return {
    live: age >= 0 && age < LIVE_MAX_AGE_MIN,
    age_minutes: Math.round(age * 10) / 10,
    generated_at: generated,
    path,
    decision,
    note: age >= 0 && age < LIVE_MAX_AGE_MIN
      ? `heartbeat ${age} min old (< ${LIVE_MAX_AGE_MIN}) - LIVE`
      : `heartbeat ${Math.round(age)} min old (>= ${LIVE_MAX_AGE_MIN}) - stale, not LIVE`,
  };
}

// -- the two stamp sources (read-only; rowid = the true sequence) --------------
export type Worker = {
  agent_name: string | null;
  agent_token_id: string | null;
  since: string | null;
  source: "assignment" | "claim" | null;
  model: string | null;
  live: boolean;
};

// The owner's current direction: the CF-S48 ONE SOURCE (lib/agent-registry
// owns the write; the read is the same table, latest row by rowid).
function assignmentRowFor(milestoneId: string): { agent_token_id: string; agent_name: string; ts: string } | undefined {
  return db
    .prepare(
      "SELECT agent_token_id, agent_name, ts FROM milestone_assignments WHERE milestone_id = ? ORDER BY rowid DESC LIMIT 1",
    )
    .get(milestoneId) as { agent_token_id: string; agent_name: string; ts: string } | undefined;
}

// The spine's claim stamp (the CF-S13/CF-S23 chain): the latest 'claimed'
// transition row - who claimed it, when.
function claimRowFor(projectId: string, milestoneId: string): { author_agent_name: string | null; token_agent_name: string | null; agent_token_id: string | null; ts: string } | undefined {
  return db
    .prepare(
      `SELECT tr.author_agent_name, (SELECT agent_name FROM agent_tokens WHERE id = tr.agent_token_id) AS token_agent_name,
              tr.agent_token_id, tr.ts
       FROM milestone_transitions tr
       WHERE tr.project_id = ? AND tr.milestone_id = ? AND tr.transition = 'claimed'
       ORDER BY tr.rowid DESC LIMIT 1`,
    )
    .get(projectId, milestoneId) as { author_agent_name: string | null; token_agent_name: string | null; agent_token_id: string | null; ts: string } | undefined;
}

// The engine stamp: the milestone's most recent milestone-bound receipt
// model, EXCLUDING the protocol attribution stamps (owner-voice /
// agent-protocol / community-voice are receipts' honest attribution, not
// engines - a worker line never names a voice as a model).
const NON_ENGINE_MODELS = ["owner-voice", "agent-protocol", "community-voice"];
function latestModelFor(projectId: string, milestoneId: string): string | null {
  const row = db
    .prepare(
      `SELECT model FROM receipts WHERE project_id = ? AND milestone_id = ? AND model IS NOT NULL AND model != ''
       ORDER BY rowid DESC LIMIT 1`,
    )
    .get(projectId, milestoneId) as { model: string } | undefined;
  const model = row?.model ?? null;
  return model && !NON_ENGINE_MODELS.includes(model) ? model : null;
}

export function workerFor(projectId: string, milestoneId: string, heartbeatLive: boolean): Worker {
  const asg = assignmentRowFor(milestoneId);
  const claim = claimRowFor(projectId, milestoneId);
  const model = latestModelFor(projectId, milestoneId);
  if (asg) {
    return {
      agent_name: asg.agent_name, agent_token_id: asg.agent_token_id, since: asg.ts,
      source: "assignment", model, live: heartbeatLive,
    };
  }
  if (claim) {
    return {
      agent_name: claim.author_agent_name ?? claim.token_agent_name ?? null,
      agent_token_id: claim.agent_token_id, since: claim.ts,
      source: "claim", model, live: heartbeatLive,
    };
  }
  return { agent_name: null, agent_token_id: null, since: null, source: null, model: null, live: false };
}

// -- the SUGGESTED advisory line (unclaimed cards) ------------------------------
export type Suggestion = { model: string; runs: number; note: string } | null;

// ADVISORY ONLY (spec: "from cost estimation CF-S66 + past performance;
// suggestions never constrain who claims"). ONE SOURCE: the project's own
// milestone-bound SUCCESS receipts (past performance, most-run model). No
// history = honest absence - the line never invents a model it has not SEEN
// work on this project.
export function suggestionFor(projectId: string): Suggestion {
  const row = db
    .prepare(
      `SELECT model, COUNT(*) AS n FROM receipts
       WHERE project_id = ? AND milestone_id IS NOT NULL AND outcome = 'success'
         AND model IS NOT NULL AND model != '' AND model != 'agent-protocol' AND model != 'owner-voice'
       GROUP BY model ORDER BY n DESC, model LIMIT 1`,
    )
    .get(projectId) as { model: string; n: number } | undefined;
  if (!row) return null;
  return {
    model: row.model,
    runs: row.n,
    note: `suggested (advisory only - from this project's own verified runs: ${row.n} with ${row.model}); any qualified agent may claim`,
  };
}

// -- the batch read the cards page uses -----------------------------------------
export type VisibilityRow = { milestone_id: string; worker: Worker; suggested: Suggestion };

export function visibilityRowsFor(projectId: string, milestoneIds: string[], heartbeatLive: boolean): VisibilityRow[] {
  return milestoneIds.map((id) => ({
    milestone_id: id,
    worker: workerFor(projectId, id, heartbeatLive),
    suggested: suggestionFor(projectId),
  }));
}
