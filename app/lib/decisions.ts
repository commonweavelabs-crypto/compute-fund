// CF-S35 step 1: the decision spine (spec V3-24 + V3-24.1, MILESTONE-TRANSIT-AGENT-SPEC.md
// main tree - "milestones ask, the interface answers"). ONE source of truth for
// the decision laws (modular law): the /api/decisions routes - and later surfaces
// (the milestone card, the ask_decision MCP verb) - call into here, never a
// second implementation.
//
// THE VOTE LAW (V3-24.1): approval = MORE THAN 50% of STANDING-WEIGHTED votes
// (a strict majority, not a 50%-tie), WITH A QUORUM: minimum 5 distinct voters
// or 10% of the project's followers, whichever is LARGER, so two donors can't
// pass a big decision quietly. Below quorum, the decision window extends; no
// quorum ever -> resolved as 'not passed' after the window (the owner can
// re-open). Weights are the standing/patronage ladder - never dollar-for-
// dollar.
//
// Standing: the vote snapshot is the trust-ladder weight - the stoneWeight law
// (dollars funded on the project, lib/stacks.ts) - frozen AT VOTE TIME (the
// settled CF-S29 signal-family law). Votes are SIGNALS: INSERT-ONLY (no
// UPDATE/DELETE anywhere in code), no receipts row (the draft_endorsements
// precedent - a vote is not a spine write). MUTATIONS (open/resolve/reopen)
// stamp receipts - 'no receipt-less mutation, ever' (the CF-S28 step-1 law);
// resolutions are receipted events (V3-24: "the decision itself is audit
// history like everything else").
//
// SCOPE LAW (V3-24.1): owner = owner-private (the community NEVER sees it);
// community = public voting; platform = public surfacing on the Compute Fund
// stone. The quorum/not_passed machine is the COMMUNITY vote law - owner/
// platform decisions wait for the owner-credentialed resolve, they never lapse
// on quorum grounds.
import { db, newId, insertReceipt } from "./db";
import { stoneWeight } from "./stacks";

export const DECISION_SCOPES = ["owner", "community", "platform"] as const;
export const DECISION_KINDS = ["yesno", "choice", "text"] as const;
export type DecisionScope = (typeof DECISION_SCOPES)[number];
export type DecisionKind = (typeof DECISION_KINDS)[number];

// This build's choices (the spec names the laws, not the numbers - the
// MAX_COMMENTS_PER_HOUR precedent): a 72h default window; a lapse below
// quorum extends ONCE (+24h from now); a second lapse without quorum ->
// not_passed. Bounds: question 4..1000 chars; choice options 2..12, each
// 1..200 chars; text answers 1..500 chars.
const DEFAULT_WINDOW_HOURS = 72;
const EXTENSION_HOURS = 24;
const MIN_QUORUM_VOTERS = 5;
const QUORUM_FOLLOWER_PCT = 0.10;
export const QUESTION_MIN = 4;
export const QUESTION_MAX = 1000;
export const OPTIONS_MIN = 2;
export const OPTIONS_MAX = 12;
export const OPTION_MAX = 200;
export const ANSWER_MAX = 500;

export type DecisionRow = {
  id: string;
  project_id: string;
  milestone_id: string;
  scope: string;
  question: string;
  kind: string;
  options: string;
  status: string;
  resolution: string | null;
  resolution_receipt_id: string | null;
  opened_by_user_id: string | null;
  opened_by_agent_token_id: string | null;
  window_closes_at: string;
  window_extensions: number;
  created_at: string;
  resolved_at: string | null;
};

export type DecisionTally = {
  voters: number;
  quorum_required: number;
  quorum_met: boolean;
  yes_weight: number;
  no_weight: number;
  total_weight: number;
  option_weights: Record<string, number>;
  answers: number;
};

// The public read shape - opened_by_* stays internal (the identity of the
// opener rides the card's authorship lane, not this payload).
export type DecisionView = {
  id: string;
  milestone_id: string;
  scope: string;
  question: string;
  kind: string;
  options: string[];
  status: string;
  resolution: string | null;
  window_closes_at: string;
  created_at: string;
  resolved_at: string | null;
  tally: DecisionTally | null;
  // CF-S35 step 2: viewer-relative state (the card renders without a second
  // law - both flags are server-computed, ONE SOURCE in lib/decisions.ts).
  voted: boolean;
  manageable: boolean;
};

function iso(dt: Date): string {
  return dt.toISOString();
}

// Typed refusals: the routes map `code` to a status; the message NAMES the
// law (the family's named-refusal convention).
function law(code: string, message: string): Error & { code: string } {
  const e = new Error(message) as Error & { code: string };
  e.code = code;
  return e;
}

export function decisionById(id: string): DecisionRow | undefined {
  return db.prepare("SELECT * FROM milestone_decisions WHERE id = ?").get(id) as
    DecisionRow | undefined;
}

function projectSlug(projectId: string): string {
  const p = db.prepare("SELECT slug FROM projects WHERE id = ?").get(projectId) as
    | { slug: string }
    | undefined;
  if (!p) throw law("unknown_project", "Unknown project.");
  return p.slug;
}

// The quorum input (the discover.ts followers count - ONE SOURCE).
export function followerCount(projectId: string): number {
  const c = db
    .prepare("SELECT COUNT(*) AS n FROM follows WHERE project_id = ?")
    .get(projectId) as { n: number };
  return c.n;
}

// V3-24.1: minimum 5 distinct voters OR 10% of the project's followers,
// whichever is LARGER.
export function quorumFor(projectId: string): number {
  return Math.max(MIN_QUORUM_VOTERS, Math.ceil(followerCount(projectId) * QUORUM_FOLLOWER_PCT));
}

export function tallyFor(decisionId: string, projectId: string, kind?: string): DecisionTally {
  const rows = db
    .prepare("SELECT vote, standing_snapshot FROM decision_votes WHERE decision_id = ?")
    .all(decisionId) as Array<{ vote: string; standing_snapshot: number }>;
  const t: DecisionTally = {
    voters: rows.length, // UNIQUE(decision_id, user_id): one row per person
    quorum_required: quorumFor(projectId),
    quorum_met: false,
    yes_weight: 0,
    no_weight: 0,
    total_weight: 0,
    option_weights: {},
    answers: 0,
  };
  if (kind === "text") {
    // text: every vote IS one collected answer (the owner picks the winner).
    t.answers = rows.length;
  }
  for (const r of rows) {
    t.total_weight += r.standing_snapshot;
    if (r.vote === "yes") t.yes_weight += r.standing_snapshot;
    else if (r.vote === "no") t.no_weight += r.standing_snapshot;
    else t.option_weights[r.vote] = (t.option_weights[r.vote] ?? 0) + r.standing_snapshot;
  }
  t.quorum_met = t.voters >= t.quorum_required;
  return t;
}

// The strict-majority outcome (V3-24.1: MORE THAN 50% of standing-weighted
// votes - a tie is NOT a majority). Callers gate on quorum first.
function majorityOutcome(kind: string, t: DecisionTally): string | null {
  if (t.total_weight <= 0) return null;
  if (kind === "yesno") {
    return t.yes_weight > t.total_weight / 2 ? "yes" : null;
    // note: a 'no' win (yes_weight <= half) is still null here - 'no' wins are
    // resolved by the owner or lapse, never auto-'no' (the law names approval,
    // not rejection-by-default; recorded interpretation).
  }
  if (kind === "choice") {
    let best: string | null = null;
    let bestW = 0;
    for (const [opt, w] of Object.entries(t.option_weights)) {
      if (w > bestW) {
        bestW = w;
        best = opt;
      }
    }
    return best !== null && bestW > t.total_weight / 2 ? best : null;
  }
  return null; // text: the owner picks (never auto-resolved)
}

// The receipted-event stamp (V3-24 audit history; the CF-S28 honest-attribution
// law: the model column says who acted). Mutations only - votes are signals.
function stampDecisionReceipt(a: {
  projectId: string;
  milestoneId: string;
  decisionId: string;
  verb: string;
  model: string;
  outcome: "success" | "failure";
  tokenId?: string | null;
}): string {
  const p = db.prepare("SELECT cfq_id FROM projects WHERE id = ?").get(a.projectId) as
    | { cfq_id: string }
    | undefined;
  if (!p) throw law("unknown_project", "Unknown project.");
  const receiptId = newId("rcp");
  insertReceipt({
    id: receiptId,
    project_id: a.projectId,
    cfq_id: p.cfq_id,
    ts: new Date().toISOString(),
    model: a.model,
    kind: "decision",
    tokens_in: 0,
    tokens_out: 0,
    cost_usd: 0,
    outcome: a.outcome,
    output_hash: `decision:${a.decisionId}:${a.verb}`,
    api_key_id: null,
    agent_token_id: a.tokenId ?? null,
    milestone_id: a.milestoneId,
  });
  return receiptId;
}

function resolveRow(a: {
  decision: DecisionRow;
  status: string;
  resolution: string | null;
  verb: string;
  model: string;
  outcome: "success" | "failure";
}): DecisionRow {
  const d = a.decision;
  db.exec("BEGIN IMMEDIATE");
  try {
    const receiptId = stampDecisionReceipt({
      projectId: d.project_id,
      milestoneId: d.milestone_id,
      decisionId: d.id,
      verb: a.verb,
      model: a.model,
      outcome: a.outcome,
      tokenId: d.opened_by_agent_token_id,
    });
    db.prepare(
      `UPDATE milestone_decisions
       SET status = ?, resolution = ?, resolved_at = ?, resolution_receipt_id = ?
       WHERE id = ?`
    ).run(
      a.status,
      a.resolution,
      a.status === "pending" ? null : iso(new Date()),
      a.status === "pending" ? null : receiptId,
      d.id
    );
    db.exec("COMMIT");
  } catch (e) {
    db.exec("ROLLBACK");
    throw e;
  }
  return decisionById(d.id) as DecisionRow;
}

// The community vote law's machine (lazy - called on every touch: GET read,
// post-vote, post-open). Community scope only: owner/platform decisions wait
// for the owner-credentialed resolve (they never lapse on quorum grounds).
export function evaluateDecision(id: string): DecisionRow | undefined {
  const d = decisionById(id);
  if (!d || d.status !== "pending" || d.scope !== "community") return d;
  const lapsed = new Date(d.window_closes_at).getTime() <= Date.now();
  const t = tallyFor(id, d.project_id);
  if (lapsed) {
    if (!t.quorum_met) {
      if (d.window_extensions === 0) {
        // Below quorum, the window extends (V3-24.1) - ONCE (this build's choice).
        db.prepare(
          "UPDATE milestone_decisions SET window_closes_at = ?, window_extensions = 1 WHERE id = ?"
        ).run(iso(new Date(Date.now() + EXTENSION_HOURS * 3600_000)), id);
        return decisionById(id);
      }
      // No quorum ever -> resolved as 'not passed' after the window.
      return resolveRow({
        decision: d,
        status: "not_passed",
        resolution: null,
        verb: "not_passed",
        model: "community-vote",
        outcome: "failure",
      });
    }
    // Quorum met at the window: the strict majority decides.
    if (d.kind === "text") {
      // text: the owner picks; the window ran out without a pick.
      return resolveRow({
        decision: d,
        status: "not_passed",
        resolution: null,
        verb: "not_passed",
        model: "community-vote",
        outcome: "failure",
      });
    }
    const m = majorityOutcome(d.kind, t);
    if (m) {
      return resolveRow({
        decision: d,
        status: "resolved",
        resolution: m,
        verb: "resolved",
        model: "community-vote",
        outcome: "success",
      });
    }
    // Quorum met, no strict majority -> 'not passed' (recorded interpretation
    // (b): the same outcome as no-quorum-ever; the owner can re-open).
    return resolveRow({
      decision: d,
      status: "not_passed",
      resolution: null,
      verb: "not_passed",
      model: "community-vote",
      outcome: "failure",
    });
  }
  // Window still open: early resolution the moment the law is satisfied.
  if (t.quorum_met && d.kind !== "text") {
    const m = majorityOutcome(d.kind, t);
    if (m) {
      return resolveRow({
        decision: d,
        status: "resolved",
        resolution: m,
        verb: "resolved",
        model: "community-vote",
        outcome: "success",
      });
    }
  }
  return d;
}

// The open path (owner-credentialed route; the agent ask_decision verb joins
// here in a named later step via openedByAgentTokenId). A mutation -> receipt.
export function openDecision(a: {
  projectId: string;
  milestoneId: string;
  scope: DecisionScope;
  question: string;
  kind: DecisionKind;
  options?: string[];
  openedByUserId: string | null;
  openedByAgentTokenId?: string | null;
}): DecisionRow {
  if (!DECISION_SCOPES.includes(a.scope)) throw law("bad_scope", "Pick a scope: owner, community or platform.");
  if (!DECISION_KINDS.includes(a.kind)) throw law("bad_kind", "Pick a kind: yesno, choice or text.");
  const question = (a.question ?? "").trim();
  if (question.length < QUESTION_MIN || question.length > QUESTION_MAX) {
    throw law("bad_question", `Write a clear question (${QUESTION_MIN}-${QUESTION_MAX} characters).`);
  }
  let options: string[] = [];
  if (a.kind === "choice") {
    options = (a.options ?? []).map((o) => (o ?? "").trim()).filter((o) => o.length > 0);
    if (options.length < OPTIONS_MIN || options.length > OPTIONS_MAX) {
      throw law("bad_options", `A choice decision needs ${OPTIONS_MIN}-${OPTIONS_MAX} options.`);
    }
    if (options.some((o) => o.length > OPTION_MAX)) {
      throw law("bad_options", `Each option is at most ${OPTION_MAX} characters.`);
    }
  }
  const id = newId("dec");
  const now = new Date();
  const window_closes_at = iso(new Date(now.getTime() + DEFAULT_WINDOW_HOURS * 3600_000));
  const created_at = iso(now);
  const tokenId = a.openedByAgentTokenId ?? null;
  db.exec("BEGIN IMMEDIATE");
  try {
    db.prepare(
      `INSERT INTO milestone_decisions
        (id, project_id, milestone_id, scope, question, kind, options, status,
         opened_by_user_id, opened_by_agent_token_id, window_closes_at, created_at)
       VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?, ?)`
    ).run(
      id, a.projectId, a.milestoneId, a.scope, question, a.kind,
      JSON.stringify(options), a.openedByUserId, tokenId, window_closes_at, created_at
    );
    stampDecisionReceipt({
      projectId: a.projectId,
      milestoneId: a.milestoneId,
      decisionId: id,
      verb: "opened",
      model: tokenId ? "agent-protocol" : "owner-decision",
      outcome: "success",
      tokenId,
    });
    db.exec("COMMIT");
  } catch (e) {
    db.exec("ROLLBACK");
    throw e;
  }
  return decisionById(id) as DecisionRow;
}

// The vote path (community scope only - the V3-24.1 scope law). A signal:
// INSERT-ONLY, no receipt (the endorsement precedent). The UNIQUE constraint
// is the second gate behind the route's pre-check (defense in depth).
export function castVote(a: {
  decisionId: string;
  projectId: string;
  userId: string;
  vote: string;
}): { id: string; standing: number; created_at: string } {
  const d = decisionById(a.decisionId);
  if (!d || d.project_id !== a.projectId) {
    throw law("unknown_decision", "That decision is not on this project.");
  }
  if (d.status !== "pending") {
    throw law("not_pending", "That decision is no longer pending - the window has run its course.");
  }
  if (d.scope !== "community") {
    throw law(
      "scope_law",
      d.scope === "owner"
        ? "Owner decisions are owner-credentialed only - the community never votes them (V3-24.1)."
        : "Platform decisions do not carry community votes - voting is the community scope (V3-24.1)."
    );
  }
  const vote = (a.vote ?? "").trim();
  if (d.kind === "yesno") {
    if (vote !== "yes" && vote !== "no") throw law("bad_vote", "Pick yes or no.");
  } else if (d.kind === "choice") {
    const opts: string[] = JSON.parse(d.options);
    if (!opts.includes(vote)) throw law("bad_vote", "Pick one of the options.");
  } else {
    if (vote.length < 1 || vote.length > ANSWER_MAX) {
      throw law("bad_vote", `Write a one-line answer (1-${ANSWER_MAX} characters).`);
    }
  }
  const dup = db
    .prepare("SELECT 1 FROM decision_votes WHERE decision_id = ? AND user_id = ?")
    .get(a.decisionId, a.userId);
  if (dup) {
    throw law(
      "duplicate_vote",
      "One vote per person per decision (the UNIQUE law) - a re-vote is not a correction; the signal stays what it was."
    );
  }
  const standing = stoneWeight(a.userId, projectSlug(a.projectId));
  const id = newId("vot");
  const created_at = iso(new Date());
  try {
    db.prepare(
      `INSERT INTO decision_votes (id, decision_id, project_id, user_id, standing_snapshot, vote, created_at)
       VALUES (?, ?, ?, ?, ?, ?, ?)`
    ).run(id, a.decisionId, a.projectId, a.userId, standing, vote, created_at);
  } catch (e) {
    // The UNIQUE constraint as the second gate (a concurrent duplicate).
    if (String((e as Error).message).includes("UNIQUE")) {
      throw law(
        "duplicate_vote",
        "One vote per person per decision (the UNIQUE law) - a re-vote is not a correction; the signal stays what it was."
      );
    }
    throw e;
  }
  evaluateDecision(a.decisionId); // the law may resolve the moment it is satisfied
  return { id, standing, created_at };
}

// The owner-credentialed resolve (V3-24.1: project-manager decisions are
// owner-credentialed ONLY; community yesno/choice resolve by the vote law -
// the owner does not override the community vote. Community TEXT decisions
// are the exception: the owner picks the winning answer - recorded
// interpretation (c)). A mutation -> receipt.
export function resolveByOwner(a: {
  decisionId: string;
  projectId: string;
  answer: string;
}): DecisionRow {
  const d = decisionById(a.decisionId);
  if (!d || d.project_id !== a.projectId) {
    throw law("unknown_decision", "That decision is not on this project.");
  }
  if (d.status !== "pending") {
    throw law("not_pending", "Only a pending decision can be resolved.");
  }
  if (d.scope === "community" && d.kind !== "text") {
    throw law(
      "scope_law",
      "Community yes/no and choice decisions resolve by the vote law (V3-24.1) - the owner does not override the community vote."
    );
  }
  const answer = (a.answer ?? "").trim();
  if (d.kind === "yesno") {
    if (answer !== "yes" && answer !== "no") throw law("bad_answer", "Pick yes or no.");
  } else if (d.kind === "choice") {
    const opts: string[] = JSON.parse(d.options);
    if (!opts.includes(answer)) throw law("bad_answer", "Pick one of the options.");
  } else {
    if (answer.length < 1 || answer.length > ANSWER_MAX) {
      throw law("bad_answer", `Write a one-line answer (1-${ANSWER_MAX} characters).`);
    }
  }
  return resolveRow({
    decision: d,
    status: "resolved",
    resolution: answer,
    verb: "resolved",
    model: "owner-decision",
    outcome: "success",
  });
}

// The re-open law (V3-24.1: "the owner can re-open" - after the window ran
// without quorum). Resets the window; the not_passed receipt in the receipts
// spine preserves the audit history (recorded interpretation (e)).
export function reopenDecision(a: { decisionId: string; projectId: string }): DecisionRow {
  const d = decisionById(a.decisionId);
  if (!d || d.project_id !== a.projectId) {
    throw law("unknown_decision", "That decision is not on this project.");
  }
  if (d.status !== "not_passed") {
    throw law(
      "reopen_law",
      "Only a not-passed decision can be re-opened (the owner can re-open after the window - V3-24.1)."
    );
  }
  db.exec("BEGIN IMMEDIATE");
  try {
    const receiptId = stampDecisionReceipt({
      projectId: d.project_id,
      milestoneId: d.milestone_id,
      decisionId: d.id,
      verb: "reopened",
      model: "owner-decision",
      outcome: "success",
      tokenId: d.opened_by_agent_token_id,
    });
    db.prepare(
      `UPDATE milestone_decisions
       SET status = 'pending', resolution = NULL, resolved_at = NULL,
           resolution_receipt_id = ?, window_closes_at = ?, window_extensions = 0
       WHERE id = ?`
    ).run(
      receiptId,
      iso(new Date(Date.now() + DEFAULT_WINDOW_HOURS * 3600_000)),
      d.id
    );
    db.exec("COMMIT");
  } catch (e) {
    db.exec("ROLLBACK");
    throw e;
  }
  return decisionById(d.id) as DecisionRow;
}

// The read path (lazy evaluation on every touch - the window machine lives
// here, never in the routes). VISIBILITY LAW (V3-24.1): community + platform
// decisions are public; owner-scope decisions are NEVER visible to non-owners.
// ONE SOURCE: the per-milestone feed and the project-wide feed share the same
// mapper + the same laws - never a second implementation.
function manageableFor(scope: string, kind: string, viewerIsOwner: boolean): boolean {
  // Derived beside resolveByOwner (the SAME file): the owner resolves everything
  // EXCEPT community yesno/choice, which resolve by the vote law. The card
  // gates its manage controls on this flag; the server law never moves.
  return viewerIsOwner && !(scope === "community" && kind !== "text");
}

function decisionViewFromRow(
  evaluated: DecisionRow,
  projectId: string,
  viewerIsOwner: boolean,
  voted: boolean
): DecisionView {
  return {
    id: evaluated.id,
    milestone_id: evaluated.milestone_id,
    scope: evaluated.scope,
    question: evaluated.question,
    kind: evaluated.kind,
    options: JSON.parse(evaluated.options),
    status: evaluated.status,
    resolution: evaluated.resolution,
    window_closes_at: evaluated.window_closes_at,
    created_at: evaluated.created_at,
    resolved_at: evaluated.resolved_at,
    tally: evaluated.scope === "community" ? tallyFor(evaluated.id, projectId, evaluated.kind) : null,
    // CF-S35 step 2: the viewer's own state - the card shows "your vote is
    // recorded" instead of re-offering a vote the UNIQUE law would refuse.
    voted,
    manageable: manageableFor(evaluated.scope, evaluated.kind, viewerIsOwner),
  };
}

// The viewer's own votes across a set of decisions - ONE batch query per read.
function votedDecisionIds(userId: string | null | undefined, decisionIds: string[]): Set<string> {
  const out = new Set<string>();
  if (!userId || decisionIds.length === 0) return out;
  const placeholders = decisionIds.map(() => "?").join(",");
  const rows = db
    .prepare(
      `SELECT decision_id FROM decision_votes WHERE user_id = ? AND decision_id IN (${placeholders})`
    )
    .all(userId, ...decisionIds) as Array<{ decision_id: string }>;
  for (const r of rows) out.add(r.decision_id);
  return out;
}

// The visibility law, ONE SOURCE: an owner-scope decision is visible only
// to the owner; everything else is public (V3-24.1).
function ownerScopeVisible(r: DecisionRow, viewerIsOwner: boolean): boolean {
  return r.scope !== "owner" || viewerIsOwner;
}

export function decisionsForMilestone(
  projectId: string,
  milestoneId: string,
  viewerIsOwner: boolean,
  viewerId?: string | null
): DecisionView[] {
  const rows = db
    .prepare(
      `SELECT * FROM milestone_decisions
       WHERE project_id = ? AND milestone_id = ?
       ORDER BY created_at, rowid`
    )
    .all(projectId, milestoneId) as DecisionRow[];
  const visible = rows.filter((r) => ownerScopeVisible(r, viewerIsOwner)); // the community never sees owner-scope
  const voted = votedDecisionIds(viewerId, visible.map((r) => r.id));
  const out: DecisionView[] = [];
  for (const r of visible) {
    const evaluated = evaluateDecision(r.id) ?? r;
    out.push(decisionViewFromRow(evaluated, projectId, viewerIsOwner, voted.has(r.id)));
  }
  return out;
}

// CF-S35 step 2: the project-wide feed - every decision on every milestone of
// a project, the SAME laws (visibility + lazy window + tally + voted) via the
// shared mapper. The milestone card surface consumes this: ONE fetch per page,
// not one per card (the additive-fetch pattern of spend/runtime).
export function decisionsForProject(
  projectId: string,
  viewerIsOwner: boolean,
  viewerId?: string | null
): DecisionView[] {
  const rows = db
    .prepare(
      `SELECT * FROM milestone_decisions
       WHERE project_id = ?
       ORDER BY created_at, rowid`
    )
    .all(projectId) as DecisionRow[];
  const visible = rows.filter((r) => ownerScopeVisible(r, viewerIsOwner));
  const voted = votedDecisionIds(viewerId, visible.map((r) => r.id));
  const out: DecisionView[] = [];
  for (const r of visible) {
    const evaluated = evaluateDecision(r.id) ?? r;
    out.push(decisionViewFromRow(evaluated, projectId, viewerIsOwner, voted.has(r.id)));
  }
  return out;
}