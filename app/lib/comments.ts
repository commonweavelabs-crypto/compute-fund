// CF-S29 step 1: the comments spine (spec V3-19, MILESTONE-TRANSIT-AGENT-SPEC.md
// main tree - "Amazon reviews for milestones"). ONE source of truth for the
// comment laws (modular law): the /api/comments routes - and later transports
// (the CF-S28 listening space, the CF-S31 milestone page) - call into here.
//
// INSERT-ONLY LAW: no UPDATE, no DELETE on milestone_comments exists anywhere
// in this file or the codebase - a correction is a NEW post; the old row stays
// forever (the digest section-3 append-only law; the no-edit law of V3-19).
//
// Standing: words are free, weight is earned (V3-17 voicing rule). The
// standing snapshot is the trust-ladder weight - the stoneWeight law (dollars
// funded on the project, lib/stacks.ts) - frozen AT POST TIME. Anonymous posts
// are allowed (the report-page cookie-free precedent) and carry standing 0.
import { db, newId } from "./db";
import { stoneWeight } from "./stacks";
import { emitComment } from "./notifications"; // CF-S77: the owner-hears-the-community emission (ONE SOURCE write point)

export const COMMENT_KINDS = ["comment", "flag", "report"] as const;
export type CommentKind = (typeof COMMENT_KINDS)[number];

export type MilestoneComment = {
  id: string;
  project_id: string;
  milestone_id: string;
  author_user_id: string | null;
  author_name: string | null;
  standing_snapshot: number;
  kind: string;
  reason: string | null;
  body: string;
  created_at: string;
};

// The append path. The route validates first (kind, flag-reason, body bounds);
// the lib re-gates kind + flag-reason as the second gate - the DB CHECK is the
// third. A refusal here is a bug in the caller, never a silent write.
export function appendMilestoneComment(a: {
  projectId: string;
  milestoneId: string;
  userId: string | null;
  kind: CommentKind;
  body: string;
  reason?: string | null;
}): { id: string; standing: number; created_at: string } {
  if (!COMMENT_KINDS.includes(a.kind)) throw new Error("Unknown comment kind.");
  const reason = (a.reason ?? "").trim();
  if (a.kind === "flag" && reason.length === 0) {
    // The flag-reason law (V3-17): a negative signal carries a reason.
    throw new Error("A flag requires a reason.");
  }
  let standing = 0;
  if (a.userId) {
    const p = db.prepare("SELECT slug FROM projects WHERE id = ?").get(a.projectId) as
      { slug: string } | undefined;
    if (p) standing = stoneWeight(a.userId, p.slug);
  }
  const id = newId("cmt");
  const created_at = new Date().toISOString();
  db.prepare(
    `INSERT INTO milestone_comments
       (id, project_id, milestone_id, author_user_id, standing_snapshot, kind, reason, body, created_at)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)`
  ).run(
    id, a.projectId, a.milestoneId, a.userId, standing, a.kind,
    a.kind === "flag" ? reason : null, a.body, created_at
  );
  // CF-S77 comment emission (ONE SOURCE law): the owner hears the community.
  // Fail-safe: never breaks the comment write (the row is already committed).
  emitComment({ projectId: a.projectId, milestoneId: a.milestoneId, authorUserId: a.userId });
  return { id, standing, created_at };
}

// Public read (V3-19: individual comments stay permanently readable by
// everyone - the owner and the public). Oldest first: the thread reads in
// order, like a reviews stack. rowid breaks same-millisecond ties (true
// sequence; the milestone_transitions precedent).
export function milestoneCommentsFor(projectId: string, milestoneId: string): MilestoneComment[] {
  return db
    .prepare(
      `SELECT c.id, c.project_id, c.milestone_id, c.author_user_id,
              u.display_name AS author_name,
              c.standing_snapshot, c.kind, c.reason, c.body, c.created_at
       FROM milestone_comments c
       LEFT JOIN users u ON u.id = c.author_user_id
       WHERE c.project_id = ? AND c.milestone_id = ?
       ORDER BY c.created_at, c.rowid`
    )
    .all(projectId, milestoneId) as MilestoneComment[];
}

export type OwnerFeedItem = {
  id: string;
  project_slug: string;
  project_name: string;
  milestone_id: string;
  author_name: string | null;
  standing_snapshot: number;
  kind: string;
  reason: string | null;
  body: string;
  created_at: string;
};

// The dashboard-feed half of "every event notifies the owner" (V3-19):
// comments on projects the CALLER OWNS, newest first, optionally since a
// timestamp (the feed badge reads `since` = last visit). The hourly EMAIL
// digest via L-03 stays OPEN on the CF-S29 row - the L-03 mail relay is
// manual today; the digest CONTENT rides this same query (no new law needed
// when L-03 automates: one source, one filter).
export function ownerCommentsFeed(
  userId: string,
  sinceIso: string | null,
  limit = 100
): OwnerFeedItem[] {
  const lim = Math.min(Math.max(Math.floor(limit) || 100, 1), 200);
  const params: Array<string | number> = [userId];
  let where = "p.owner_id = ?";
  if (sinceIso) {
    where += " AND c.created_at >= ?";
    params.push(sinceIso);
  }
  params.push(lim);
  return db
    .prepare(
      `SELECT c.id, p.slug AS project_slug, p.name AS project_name, c.milestone_id,
              u.display_name AS author_name, c.standing_snapshot, c.kind, c.reason, c.body, c.created_at
       FROM milestone_comments c
       JOIN projects p ON p.id = c.project_id
       LEFT JOIN users u ON u.id = c.author_user_id
       WHERE ${where}
       ORDER BY c.created_at DESC, c.rowid DESC
       LIMIT ?`
    )
    .all(...params) as OwnerFeedItem[];
}

export type ProjectFeedItem = {
  id: string;
  milestone_id: string;
  author_name: string | null;
  standing_snapshot: number;
  kind: string;
  reason: string | null;
  body: string;
  created_at: string;
};

// CF-S32 step 1 (spec V3-21, the creator insight view): the PROJECT-scoped read
// of the same spine - every comment/flag/report on one project, newest first,
// author names + standing weights joined. Same SQL family as ownerCommentsFeed
// (this file stays the ONE source of truth for the comment laws - the file's
// own header: "later transports ... call into here"); the dashboard aggregates,
// never reimplements.
export function projectCommentsFeed(projectId: string, limit = 200): ProjectFeedItem[] {
  const lim = Math.min(Math.max(Math.floor(limit) || 200, 1), 500);
  return db
    .prepare(
      `SELECT c.id, c.milestone_id,
              u.display_name AS author_name, c.standing_snapshot, c.kind, c.reason, c.body, c.created_at
       FROM milestone_comments c
       LEFT JOIN users u ON u.id = c.author_user_id
       WHERE c.project_id = ?
       ORDER BY c.created_at DESC, c.rowid DESC
       LIMIT ?`
    )
    .all(projectId, lim) as ProjectFeedItem[];
}