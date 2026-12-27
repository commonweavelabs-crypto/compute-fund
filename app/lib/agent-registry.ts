// CF-S48 step 1 (spec V3-28): the AGENT REGISTRY + REASSIGNMENT laws - ONE
// SOURCE (the family modular law: the routes + lib/dashboard.ts import from
// here; nothing re-implements them).
//
// The two laws this file carries:
//   1. READS - the project's registered agent badges (the panel + dropdown
//      feed) and the spine stations with their CURRENT direction (the
//      owner-side milestone surface). The current direction = the LATEST
//      milestone_assignments row per milestone (rowid = the true sequence,
//      the milestone_transitions law); the station state = the latest
//      transition's to_state (the milestoneRuntimeStamps LEFT-JOIN shape).
//   2. THE WRITE - ownerReassign: the owner-human path through the ONE write
//      path (receiptedWrite, verb 'reassign' - widened in the opts union
//      only, never a token scope, the CF-S28 cancel precedent). Receipt +
//      event + assignment row land in ONE transaction. tokenId null = the
//      human/system receipts law (schema: "NULL = human/system path");
//      model 'owner-voice' = honest attribution (the ownerCancelDraft
//      sibling). FUTURE-DIRECTING ONLY: no transition is written - the spine
//      state is untouched; past receipts are never edited (V3-28 item 3).
import { db, newId, insertMilestoneAssignment, agentTokensForProject } from "./db";
import { receiptedWrite } from "./agent-api";

export type AgentBadge = {
  id: string;
  agent_name: string;
  scopes: string[];
  created_at: string;
  last_used_at: string | null;
  revoked_at: string | null;
};

export type StationAssignment = {
  id: string;
  title: string;
  state: string | null; // the latest transition's to_state (null = never transitioned)
  assigned: {
    agent_name: string;
    ts: string;
    previous_agent_name: string | null;
    assigned_by_name: string | null; // the owner's display name (the event line)
  } | null;
};

// Scopes are stored as a JSON string (the mint law: JSON.stringify at write).
// A garbled cell is an empty list - honest absence, never a crash.
function parseScopes(raw: string): string[] {
  try {
    const v = JSON.parse(raw);
    return Array.isArray(v) ? v.filter((s): s is string => typeof s === "string") : [];
  } catch {
    return [];
  }
}

// The project's registered agent badges (active + revoked marked - the panel
// shows the history; the dropdown filters to active at the call site).
export function agentsForProject(projectId: string): AgentBadge[] {
  return agentTokensForProject(projectId).map((t) => ({
    id: t.id,
    agent_name: t.agent_name,
    scopes: parseScopes(t.scopes),
    created_at: t.created_at,
    last_used_at: t.last_used_at,
    revoked_at: t.revoked_at,
  }));
}

// The project's spine stations + their current direction. ONE SOURCE for the
// owner-side milestone surface: station state via the latest-transition
// LEFT-JOIN (the milestoneRuntimeStamps shape), direction via the latest
// assignment row (rowid law). previous_agent_name resolves the
// previous_agent_token_id through agent_tokens (the badge name at write time
// is denormalized on the CURRENT row; the previous name is resolved here -
// a revoked token's name still resolves, the rows are never deleted).
export function stationsWithAssignments(projectId: string): StationAssignment[] {
  const stations = db.prepare(
    `SELECT m.id, m.title, t.to_state AS state
     FROM milestones m
     LEFT JOIN milestone_transitions t ON t.id = (
       SELECT id FROM milestone_transitions WHERE milestone_id = m.id ORDER BY rowid DESC LIMIT 1)
     WHERE m.project_id = ? ORDER BY m.created_at`
  ).all(projectId) as Array<{ id: string; title: string; state: string | null }>;
  if (stations.length === 0) return [];

  // Latest assignment row per station: rows ordered by rowid, last wins.
  const rows = db.prepare(
    `SELECT a.milestone_id, a.agent_name, a.ts, a.previous_agent_token_id,
            u.display_name AS assigned_by_name
     FROM milestone_assignments a LEFT JOIN users u ON u.id = a.assigned_by_user_id
     WHERE a.project_id = ? ORDER BY a.rowid`
  ).all(projectId) as Array<{
    milestone_id: string; agent_name: string; ts: string;
    previous_agent_token_id: string | null; assigned_by_name: string | null;
  }>;
  const latest = new Map<string, (typeof rows)[number]>();
  for (const r of rows) latest.set(r.milestone_id, r); // last wins = latest (rowid law)

  // Resolve the 'from' names for every previous_agent_token_id in one query.
  const prevIds = [...new Set(rows.map((r) => r.previous_agent_token_id).filter((x): x is string => !!x))];
  const prevNames = new Map<string, string>();
  if (prevIds.length > 0) {
    const ph = prevIds.map(() => "?").join(",");
    const named = db.prepare(
      `SELECT id, agent_name FROM agent_tokens WHERE id IN (${ph})`
    ).all(...prevIds) as Array<{ id: string; agent_name: string }>;
    for (const n of named) prevNames.set(n.id, n.agent_name);
  }

  return stations.map((st) => {
    const a = latest.get(st.id);
    return {
      id: st.id,
      title: st.title,
      state: st.state,
      assigned: a
        ? {
            agent_name: a.agent_name,
            ts: a.ts,
            previous_agent_name: a.previous_agent_token_id
              ? prevNames.get(a.previous_agent_token_id) ?? null
              : null,
            assigned_by_name: a.assigned_by_name,
          }
        : null,
    };
  });
}

// The event text the ledger row names (spec V3-28 item 3):
// 'owner <id> reassigned milestone <mid> to agent <name>'. The exact id rides
// the response + the assignment row (assigned_by_user_id); the dashboard line
// renders this text. ONE SOURCE for the wording.
export function reassignEventText(userId: string, milestoneId: string, agentName: string): string {
  return `owner ${userId} reassigned milestone ${milestoneId} to agent ${agentName}`;
}

// THE WRITE (the owner-human path through receiptedWrite). The caller runs
// inside withProjectWriteLock and captures the previous direction INSIDE the
// same serialized window (the endorse duplicate precedent - two owner tabs
// cannot both read 'unassigned'). mutate inserts the assignment row; the
// receipt + the event row are written by receiptedWrite itself (ONE commit).
// FUTURE-DIRECTING ONLY: no transition - the spine state is untouched.
export function ownerReassign(a: {
  projectId: string;
  cfqId: string;
  milestoneId: string;
  agentTokenId: string;
  agentName: string;
  previousAgentTokenId: string | null;
  userId: string;
}): { receiptId: string } {
  const receiptId = receiptedWrite({
    projectId: a.projectId,
    cfqId: a.cfqId,
    verb: "reassign", // widened HERE only (the opts union) - never a token scope
    tokenId: null,    // the owner-human path (receipts schema: NULL = human/system)
    model: "owner-voice", // honest attribution (the ownerCancelDraft sibling)
    userId: a.userId,
    milestoneId: a.milestoneId,
    receiptOutcome: "success",
    mutate: () => {
      insertMilestoneAssignment({
        id: newId("asg"),
        project_id: a.projectId,
        milestone_id: a.milestoneId,
        agent_token_id: a.agentTokenId,
        agent_name: a.agentName, // denormalized at write time (the record stays honest)
        previous_agent_token_id: a.previousAgentTokenId,
        assigned_by_user_id: a.userId,
        ts: new Date().toISOString(),
      });
    },
  });
  return { receiptId };
}