// CF-S81 COMMUNITY GATE (spec of record: docs/SPECS/SELF-IMPROVING-LOOP.md
// sec 4 + sec 5). "Three doors, all required for high-impact rows":
//   A. FLAG   - community members (any verified account) flag concerns on a
//               proposal. Below threshold = silent passage; at/above = human
//               review (a decision card - the CF-S35 spine, minted here).
//   B. VOTE   - platform-wide votes on structural/mechanism proposals; rules
//               changes ALWAYS go to vote, never silent. v1 honest absence:
//               no structural marker exists in the spine yet, so the vote
//               door REPORTS the vote state from the CF-S35 spine and names
//               the law (the CF-S63 pattern: honest absence, recorded).
//   C. FUNDING - quiet veto: a proposal nobody funds and nobody claims just
//               dies on its own. The gate REPORTS the standing (read-side);
//               it never deletes (cancel-never-delete) - "dies on its own"
//               means no active kill is needed, the proposal simply never
//               moves.
// Plus the HONEST-OFF kill-switch (sec 5): ONE platform flag pauses ALL
// agent-proposal activity - the signal-pipe authoring path (lib/proposals.ts)
// AND the agent propose verb both check agentProposalsPaused() first. Set
// once, tested, never needed so far. The set door = the admin gate (CF-S15
// ONE gate: lib/admin.ts requireAdmin) - a platform-wide flag has no single
// project owner; the admin IS the platform's own door. The claim note's
// "owner-or-admin" narrows to admin here; interpretation recorded on the row.
//
// ONE SOURCE per door, never a second implementation:
//   - flag door    -> milestone_comments (CF-S29 spine, kind='flag', reason
//                     required by that spine - the gate counts, never stores)
//   - vote door    -> milestone_decisions (CF-S35 spine, scope='platform';
//                     the review card rides openDecision - the ONE mint)
//   - funding door -> milestone_transitions (claimed) + donations (real money
//                     only: demo != 2, the CF-S41/CF-S76 real-money law)
// The gate itself stores exactly ONE thing: the platform flags (kill-switch),
// written only through the admin door. Mark-never-delete: clearing a flag
// stamps cleared_at, the row stays (the CF-S86 X-button precedent).
import { db, newId } from "./db";
import { milestoneCommentsFor } from "./comments";
import { openDecision } from "./decisions";

// -- the flag door -----------------------------------------------------------
// The spec sets no number; v1 named default, recorded as adjustable (the row
// note carries it). Below threshold = silent passage (spec 4a's own words).
export const FLAG_REVIEW_THRESHOLD = 3;

export type FlagDoor = {
  flags: number;
  threshold: number;
  review_required: boolean; // at/above threshold -> human review REQUIRED
  silent_passage: boolean;  // below threshold -> the spec's own law
  law: string;
};

export function flagDoorFor(projectId: string, milestoneId: string): FlagDoor {
  // the CF-S29 spine is the ONE SOURCE of flags (kind='flag'; the reason is
  // required by that spine - the gate counts rows, it never invents flags)
  const rows = milestoneCommentsFor(projectId, milestoneId);
  const flags = rows.filter((c) => c.kind === "flag").length;
  const review_required = flags >= FLAG_REVIEW_THRESHOLD;
  return {
    flags,
    threshold: FLAG_REVIEW_THRESHOLD,
    review_required,
    silent_passage: !review_required,
    law: review_required
      ? `FLAG door: ${flags} flags >= threshold ${FLAG_REVIEW_THRESHOLD} - human review REQUIRED (the review card IS the CF-S35 decision spine).`
      : `FLAG door: ${flags} flags < threshold ${FLAG_REVIEW_THRESHOLD} - silent passage (spec 4a: flags below threshold = silent passage).`,
  };
}

// -- the vote door -----------------------------------------------------------
export type VoteDoor = {
  vote_open: boolean;
  decision_id: string | null;
  law: string;
  note: string;
};

// The gate reads the CF-S35 spine directly (the viewer-scoped reader
// decisionsForMilestone is the UI's door; the gate is the platform evaluating
// itself, not a viewer). A PENDING platform-scope decision on the milestone
// = the vote door is open.
export function voteDoorFor(projectId: string, milestoneId: string): VoteDoor {
  const open = db
    .prepare(
      `SELECT id FROM milestone_decisions
       WHERE project_id = ? AND milestone_id = ? AND scope = 'platform' AND status = 'pending'
       ORDER BY created_at, rowid LIMIT 1`
    )
    .get(projectId, milestoneId) as { id: string } | undefined;
  return {
    vote_open: !!open,
    decision_id: open?.id ?? null,
    law: "VOTE door: platform-wide votes on structural/mechanism proposals - rules changes ALWAYS go to vote, never silent (spec 4b).",
    note: open
      ? `The vote door is OPEN: platform-scope decision ${open.id} is pending on this proposal.`
      : "No platform vote is open on this proposal. v1 honest absence: no structural marker exists in the spine yet - when a proposal is classified structural/mechanism, its vote rides this door (openDecision scope 'platform'); until then the door reports, never invents a classifier.",
  };
}

// -- the review card (flag door at/above threshold) --------------------------
// Idempotent: an open platform-scope decision on the milestone IS the review
// card - the gate never mints twice (the dedupe precedent of the whole repo).
export function ensureReviewCard(a: {
  projectId: string;
  milestoneId: string;
  openedByUserId?: string | null;
}): { minted: boolean; decision_id: string | null } {
  const door = flagDoorFor(a.projectId, a.milestoneId);
  if (!door.review_required) return { minted: false, decision_id: null };
  const existing = db
    .prepare(
      `SELECT id FROM milestone_decisions
       WHERE project_id = ? AND milestone_id = ? AND scope = 'platform' AND status = 'pending'
       ORDER BY created_at, rowid LIMIT 1`
    )
    .get(a.projectId, a.milestoneId) as { id: string } | undefined;
  if (existing) return { minted: false, decision_id: existing.id };
  const m = db.prepare("SELECT title FROM milestones WHERE id = ?").get(a.milestoneId) as { title: string } | undefined;
  const title = m?.title ?? "this proposal";
  const decision = openDecision({
    projectId: a.projectId,
    milestoneId: a.milestoneId,
    scope: "platform",
    question: `Community review: approve or reject the proposal "${title}"? (${door.flags} flags crossed the review threshold of ${FLAG_REVIEW_THRESHOLD} - SELF-IMPROVING-LOOP.md sec 4a)`,
    kind: "yesno",
    openedByUserId: a.openedByUserId ?? null,
  });
  return { minted: true, decision_id: decision.id };
}

// -- the funding door (quiet veto, read-side) --------------------------------
export type FundingDoor = {
  claimed: boolean;
  funded_since: boolean; // real money (demo != 2) to the project since the proposal landed
  quiet_veto_standing: boolean; // unclaimed AND unfunded -> "dies on its own"
  law: string;
};

export function fundingDoorFor(projectId: string, milestoneId: string): FundingDoor {
  const claimed = !!db
    .prepare("SELECT 1 FROM milestone_transitions WHERE milestone_id = ? AND transition = 'claimed' LIMIT 1")
    .get(milestoneId);
  const m = db.prepare("SELECT created_at FROM milestones WHERE id = ?").get(milestoneId) as { created_at: string } | undefined;
  const since = m?.created_at ?? "1970-01-01";
  // real money only - demo donations are never revenue (the CF-S41/CF-S76 law)
  const funded = !!db
    .prepare("SELECT 1 FROM donations WHERE project_id = ? AND demo != 2 AND created_at >= ? LIMIT 1")
    .get(projectId, since);
  const standing = !claimed && !funded;
  return {
    claimed,
    funded_since: funded,
    quiet_veto_standing: standing,
    law: standing
      ? "FUNDING door: quiet veto STANDING - nobody funds and nobody claims; the proposal dies on its own (spec 4c). The gate reports, never deletes (cancel-never-delete)."
      : "FUNDING door: the proposal has a claim or real funding - the quiet veto does not stand.",
  };
}

// -- the honest-off kill-switch (spec sec 5) ---------------------------------
// ONE platform flag pauses ALL agent-proposal activity. Set once, tested,
// never needed so far. The set door = the admin gate (CF-S15); never an
// agent token (a platform-wide flag has no single project owner - the claim
// note's "owner-or-admin" narrows to admin; interpretation recorded on the
// ledger row). Mark-never-delete: clearing stamps cleared_at, the row stays.
export const KILL_SWITCH_FLAG = "agent-proposals-paused";

export type KillSwitchState = {
  active: boolean;
  name: string;
  set_by: string | null;
  set_at: string | null;
  note: string | null;
  cleared_at: string | null;
};

export function killSwitchState(): KillSwitchState {
  const row = db
    .prepare("SELECT name, active, set_by, set_at, note, cleared_at FROM platform_flags WHERE name = ?")
    .get(KILL_SWITCH_FLAG) as
    | { name: string; active: number; set_by: string; set_at: string; note: string | null; cleared_at: string | null }
    | undefined;
  if (!row) return { active: false, name: KILL_SWITCH_FLAG, set_by: null, set_at: null, note: null, cleared_at: null };
  return {
    active: row.active === 1,
    name: row.name,
    set_by: row.set_by,
    set_at: row.set_at,
    note: row.note,
    cleared_at: row.cleared_at,
  };
}

// The check BOTH agent-proposal paths run first (lib/proposals.ts
// authorProposalFromCluster + app/app/api/agent/propose/route.ts). Returns
// the structured refusal payload when paused, null when clear. The refusal
// NAMES the law - the honest-off is never silent.
export function agentProposalsPaused(): { paused: true; refusal: string; flag: KillSwitchState } | null {
  const state = killSwitchState();
  if (!state.active) return null;
  return {
    paused: true,
    flag: state,
    refusal:
      `HONEST-OFF (SELF-IMPROVING-LOOP.md sec 5): agent-proposal activity is paused by the platform flag '${KILL_SWITCH_FLAG}'` +
      ` (set ${state.set_at ?? "?"} by ${state.set_by ?? "?"}${state.note ? ` - ${state.note}` : ""}).` +
      ` The proposal is not lost - it is held until the flag is cleared through the admin door.`,
  };
}

// The admin door's write paths (the CF-S15 gate is the caller's responsibility -
// the route owns auth; these functions own the mark-never-delete law).
export function setPlatformFlag(a: { name: string; setBy: string; note?: string | null }): KillSwitchState {
  const now = new Date().toISOString();
  db.prepare(
    `INSERT INTO platform_flags (id, name, active, set_by, set_at, note, cleared_at)
     VALUES (?, ?, 1, ?, ?, ?, NULL)
     ON CONFLICT(name) DO UPDATE SET active = 1, set_by = excluded.set_by, set_at = excluded.set_at,
       note = excluded.note, cleared_at = NULL`
  ).run(newId("pfl"), a.name, a.setBy, now, a.note ?? null);
  return killSwitchState();
}

export function clearPlatformFlag(a: { name: string; clearedBy: string }): KillSwitchState {
  const now = new Date().toISOString();
  db.prepare("UPDATE platform_flags SET active = 0, cleared_at = ? WHERE name = ?").run(now, a.name);
  return killSwitchState();
}

// -- the aggregate -----------------------------------------------------------
export type GateVerdict = "paused" | "human-review" | "quiet-veto-standing" | "silent-passage";

export type GateState = {
  project_id: string;
  milestone_id: string;
  kill_switch: KillSwitchState;
  flag_door: FlagDoor;
  vote_door: VoteDoor;
  funding_door: FundingDoor;
  verdict: GateVerdict;
};

// The verdict law of record (order matters, recorded here so it is not
// re-litigated per call): paused beats everything (the honest-off); then the
// flag door (human review at/above threshold); then the quiet veto standing
// (the proposal is dying on its own); else silent passage (the spec's own
// below-threshold law). The vote door is reported independently - it does not
// change the verdict in v1 (honest absence: no structural classifier yet).
export function evaluateProposal(projectId: string, milestoneId: string): GateState {
  const kill = killSwitchState();
  const flags = flagDoorFor(projectId, milestoneId);
  const vote = voteDoorFor(projectId, milestoneId);
  const funding = fundingDoorFor(projectId, milestoneId);
  let verdict: GateVerdict;
  if (kill.active) verdict = "paused";
  else if (flags.review_required) verdict = "human-review";
  else if (funding.quiet_veto_standing) verdict = "quiet-veto-standing";
  else verdict = "silent-passage";
  return {
    project_id: projectId,
    milestone_id: milestoneId,
    kill_switch: kill,
    flag_door: flags,
    vote_door: vote,
    funding_door: funding,
    verdict,
  };
}