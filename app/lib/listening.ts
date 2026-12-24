// CF-S28 step 1: the listening space data path (spec V3-17,
// MILESTONE-TRANSIT-AGENT-SPEC.md main tree - "per-project page like the
// transit map"). ONE source of truth for the listening-space laws (modular
// law): the /api/listen routes - and later transports (the project-page
// embed, the milestone-card COMMENT wiring) - call into here, never
// reimplement.
//
// The three channels (V3-17):
//   1. PROPOSE - community drafts become PROPOSED stones in the project's
//      tray. The SAME milestone spine the agent protocol writes (mark
//      'proposal'): V3-11 - "PROPOSED = NOT the creator's authorship lane:
//      community/agent drafts for the OWNER'S review, living in the
//      proposal tray". The owner decides promotion; nothing auto-builds
//      from noise.
//   2. RESPOND - comments on milestones (the CF-S29 spine, ONE SOURCE).
//   3. FLAGS - negative signals carrying a reason (the CF-S29 flag kind).
//      A flag is a signal to the owner + platform admins, NEVER an
//      automatic cancellation: only owners cancel (and that mechanic is
//      not built yet - flags structurally cannot cancel anything here).
//
// Voicing rule: words are free; weight is earned. Comments/flags stand on
// the settled CF-S29 law (anonymous allowed, standing 0); community
// PROPOSALS carry attribution (sign-in required - the draft names its
// author so the trust ladder can weigh it).
import { db, newId, insertMilestone, insertMilestoneTransition } from "./db";
import { receiptedWrite } from "./agent-api";
import { stoneWeight } from "./stacks";
import { projectCommentsFeed } from "./comments";
import { milestonesFor } from "./milestones";

export type TrayDraft = {
  id: string;
  title: string;
  intent: string;
  question_list: string[];
  budget_claimed: number;
  done_criteria: string;
  falsified_by: string | null;
  state: string | null;
  created_at: string;
  author_name: string | null;
  author_standing: number;
  via: "agent" | "community";
};

// The community PROPOSE write: a draft stone on the protocol spine, receipted
// through the SAME single write path as every agent verb (receiptedWrite,
// agent-api.ts - tokenId null = the human voice path; model 'community-voice'
// = honest attribution; no receipt-less mutation, ever). Caller gates first
// (sign-in, bounds, pubproj, rate limit); this is the write law only.
export function communityPropose(a: {
  projectId: string;
  cfqId: string;
  userId: string;
  title: string;
  intent: string;
  questionList: string[];
  budgetClaimed: number;
  doneCriteria: string;
  falsifiedBy: string | null;
}): { milestoneId: string; receiptId: string; state: string } {
  const milestoneId = newId("msn");
  // V3-11: a community draft is the tray lane whether the project is claimed
  // or not - "PROPOSED is NOT the creator's authorship lane". The agent path
  // keeps its own claimed->planned law (the owner-only gate, spec section 4);
  // this path never writes 'planned'.
  const state = "community-proposal";
  const receiptId = receiptedWrite({
    projectId: a.projectId,
    cfqId: a.cfqId,
    verb: "propose",
    tokenId: null, // the human voice path (receipts schema: NULL = human/system)
    model: "community-voice", // honest attribution - never 'agent-protocol'
    userId: a.userId,
    milestoneId,
    receiptOutcome: "success",
    mutate: () => {
      insertMilestone({
        id: milestoneId,
        project_id: a.projectId,
        title: a.title,
        intent: a.intent,
        question_list: JSON.stringify(a.questionList),
        budget_claimed: a.budgetClaimed,
        done_criteria: a.doneCriteria,
        falsified_by: a.falsifiedBy,
        mark: "proposal",
        author_token_id: null,
        author_user_id: a.userId,
        author_agent_name: null,
      });
      insertMilestoneTransition({
        id: newId("mtr"),
        milestone_id: milestoneId,
        project_id: a.projectId,
        transition: "proposed",
        from_state: null,
        to_state: state,
        agent_token_id: null,
        author_user_id: a.userId,
        author_agent_name: null,
      });
    },
  });
  return { milestoneId, receiptId, state };
}

// The tray (PROPOSE channel): every mark-'proposal' station on the project's
// spine - community AND agent drafts alike (V3-11: "community/agent drafts
// for the OWNER'S review, living in the proposal tray") - with author +
// current state + the author's standing at query time (the settled
// trust-ladder law; D5: weights are computed at query time, never stored).
export function trayForProject(projectId: string, slug: string): TrayDraft[] {
  const rows = db.prepare(
    `SELECT m.id, m.title, m.intent, m.question_list, m.budget_claimed, m.done_criteria,
            m.falsified_by, m.author_user_id, m.author_token_id, m.created_at,
            t.to_state AS state, u.display_name AS author_name
     FROM milestones m
     LEFT JOIN milestone_transitions t ON t.id = (
       SELECT id FROM milestone_transitions WHERE milestone_id = m.id ORDER BY rowid DESC LIMIT 1)
     LEFT JOIN users u ON u.id = m.author_user_id
     WHERE m.project_id = ? AND m.mark = 'proposal'
     ORDER BY m.created_at, m.rowid`
  ).all(projectId) as Array<{
    id: string; title: string; intent: string; question_list: string;
    budget_claimed: number; done_criteria: string; falsified_by: string | null;
    author_user_id: string | null; author_token_id: string | null; created_at: string;
    state: string | null; author_name: string | null;
  }>;
  return rows.map((r) => {
    let ql: string[] = [];
    try {
      const parsed = JSON.parse(r.question_list);
      if (Array.isArray(parsed)) ql = parsed.map(String);
    } catch { /* honest: an unparseable list serves empty, never a crash */ }
    return {
      id: r.id,
      title: r.title,
      intent: r.intent,
      question_list: ql,
      budget_claimed: r.budget_claimed,
      done_criteria: r.done_criteria,
      falsified_by: r.falsified_by,
      state: r.state,
      created_at: r.created_at,
      author_name: r.author_name,
      author_standing: r.author_user_id ? stoneWeight(r.author_user_id, slug) : 0,
      via: r.author_token_id ? "agent" : "community",
    };
  });
}

export type ChannelThread = {
  milestone_id: string;
  title: string | null;
  comments: Array<{
    id: string; author_name: string | null; standing_snapshot: number;
    body: string; created_at: string;
  }>;
  flags: Array<{
    id: string; author_name: string | null; standing_snapshot: number;
    reason: string | null; body: string; created_at: string;
  }>;
};

// The RESPOND + FLAG channels: the CF-S29 project feed (ONE SOURCE -
// lib/comments.ts projectCommentsFeed; this file's sibling header: "later
// transports ... call into here") grouped per milestone. Group order =
// newest activity first (the feed law); thread order within a milestone =
// oldest-first (the CF-S29 public-read law: the thread reads in order).
// Milestone titles resolve spine-first, then the ledger (milestones.ts ONE
// SOURCE); an id resolving in neither serves null - honest absence, never a
// wrong title. Reports (kind 'report') ride the platform inbox: counted,
// not threaded into the milestone channels.
export function channelsForProject(projectId: string, slug: string): {
  threads: ChannelThread[];
  report_count: number;
} {
  const feed = projectCommentsFeed(projectId, 500);
  const ledger = milestonesFor(slug);
  const ledgerTitles = new Map((ledger?.rows ?? []).map((r) => [r.id, r.title]));
  const order: string[] = [];
  const byMilestone = new Map<string, ChannelThread>();
  let reportCount = 0;
  for (const item of feed) {
    if (!byMilestone.has(item.milestone_id)) {
      const spine = db.prepare("SELECT title FROM milestones WHERE id = ?")
        .get(item.milestone_id) as { title: string } | undefined;
      byMilestone.set(item.milestone_id, {
        milestone_id: item.milestone_id,
        title: spine?.title ?? ledgerTitles.get(item.milestone_id) ?? null,
        comments: [],
        flags: [],
      });
      order.push(item.milestone_id);
    }
    const th = byMilestone.get(item.milestone_id)!;
    const entry = {
      id: item.id,
      author_name: item.author_name,
      standing_snapshot: item.standing_snapshot,
      body: item.body,
      created_at: item.created_at,
    };
    if (item.kind === "comment") th.comments.push(entry);
    else if (item.kind === "flag") th.flags.push({ ...entry, reason: item.reason });
    else reportCount += 1;
  }
  // thread order within a milestone: oldest-first (the feed is newest-first)
  for (const th of byMilestone.values()) {
    th.comments.reverse();
    th.flags.reverse();
  }
  return { threads: order.map((id) => byMilestone.get(id)!), report_count: reportCount };
}

// The owner signal digest (V3-17: "top endorsed drafts, weighted sentiment,
// flagged milestones" - SIGNALS FOR OWNERS). Mechanical standing-weighted
// counts ONLY: the AI sentiment summary (AI-SUMMARY labeled, cost visible)
// is CF-S30's layer. Draft ranking = real energy (author standing at query
// time, the settled trust-ladder law) because the draft-endorsement mechanic
// does not exist yet - named here as honest absence, never invented;
// nothing auto-builds from a ranking either way (the owner decides).
export function ownerSignalsFor(projectId: string, slug: string, tray: TrayDraft[]) {
  const flagged = db.prepare(
    `SELECT milestone_id, COUNT(*) AS flags, COALESCE(SUM(standing_snapshot), 0) AS standing_total
     FROM milestone_comments
     WHERE project_id = ? AND kind = 'flag'
     GROUP BY milestone_id
     ORDER BY flags DESC, standing_total DESC`
  ).all(projectId) as Array<{ milestone_id: string; flags: number; standing_total: number }>;
  const ledger = milestonesFor(slug);
  const ledgerTitles = new Map((ledger?.rows ?? []).map((r) => [r.id, r.title]));
  const flaggedWithTitles = flagged.map((f) => {
    const spine = db.prepare("SELECT title FROM milestones WHERE id = ?")
      .get(f.milestone_id) as { title: string } | undefined;
    return { ...f, title: spine?.title ?? ledgerTitles.get(f.milestone_id) ?? null };
  });
  const byKind = db.prepare(
    `SELECT kind, COUNT(*) AS n, COALESCE(SUM(standing_snapshot), 0) AS standing
     FROM milestone_comments WHERE project_id = ? GROUP BY kind`
  ).all(projectId) as Array<{ kind: string; n: number; standing: number }>;
  const kindOf = (k: string) =>
    byKind.find((r) => r.kind === k) ?? { kind: k, n: 0, standing: 0 };
  const topDrafts = [...tray].sort((a, b) =>
    b.author_standing - a.author_standing || b.created_at.localeCompare(a.created_at)
  ).slice(0, 10);
  return {
    flagged_milestones: flaggedWithTitles,
    sentiment: {
      comments: kindOf("comment"),
      flags: kindOf("flag"),
      reports: kindOf("report"),
    },
    top_drafts: topDrafts,
    draft_count: tray.length,
  };
}