// CF-S30 step 1: the owner digest ONE SOURCE (spec V3-19, the Amazon-reviews
// model, MILESTONE-TRANSIT-AGENT-SPEC.md main tree). The digest is the AI
// pass over a milestone's comments: (1) a sentiment summary (what the
// community is saying, main points), (2) top themes/asks, (3) flagged
// concerns - shown to the OWNER first (no surprise-leak), published at the
// top of the comment stack ONLY on owner approval. The summary never
// replaces the thread: the comments stay permanently public on the CF-S29
// spine (untouched - the digest consumes it via milestoneCommentsFor ONE
// SOURCE, never a second read).
//
// The lifecycle law follows the milestone_decisions precedent (CF-S35): the
// row is written ONCE by the platform compute pass (generation = the CF-S33/
// V3-22 rail, a named later step), and the status flips owner_first ->
// published ONLY through publishDigest (the owner-credentialed door),
// receipt-stamped (the stampDecisionReceipt shape verbatim). The CONTENT
// columns (summary/themes/concerns/comment_count/model) are never edited -
// a correction is a NEW digest row.
import { db, newId, insertReceipt } from "./db";
import { milestoneCommentsFor, type MilestoneComment } from "./comments";

export const DIGEST_STATUSES = ["owner_first", "published"] as const;
export type DigestStatus = (typeof DIGEST_STATUSES)[number];

export type DigestRow = {
  id: string;
  project_id: string;
  milestone_id: string;
  status: DigestStatus;
  summary: string;
  themes: string;       // JSON array of strings (raw)
  concerns: string;     // JSON array of strings (raw)
  comment_count: number;
  model: string;
  cost_usd: number | null;
  generation_receipt_id: string | null;
  generated_at: string;
  published_at: string | null;
  published_by: string | null;
  publish_receipt_id: string | null;
};

export type DigestView = {
  id: string;
  milestone_id: string;
  status: DigestStatus;
  summary: string;
  themes: string[];
  concerns: string[];
  comment_count: number;
  model: string;
  cost_usd: number | null;
  generated_at: string;
  published_at: string | null;
  published_by: string | null;
};

function law(code: string, message: string): Error & { code: string } {
  const e = new Error(message) as Error & { code: string };
  e.code = code;
  return e;
}

export function digestById(id: string): DigestRow | undefined {
  return db
    .prepare("SELECT * FROM milestone_digests WHERE id = ?")
    .get(id) as DigestRow | undefined;
}

// The latest digest for a milestone (owner view; generated_at desc, rowid
// tiebreak - the events-table rowid law).
export function digestForMilestone(
  projectId: string,
  milestoneId: string
): DigestRow | undefined {
  return db
    .prepare(
      `SELECT * FROM milestone_digests WHERE project_id = ? AND milestone_id = ?
       ORDER BY generated_at DESC, rowid DESC LIMIT 1`
    )
    .get(projectId, milestoneId) as DigestRow | undefined;
}

// The latest PUBLISHED digest for a milestone (the public read - V3-19: the
// summary publishes at the top of the comment stack on owner approval).
export function publishedDigestForMilestone(
  projectId: string,
  milestoneId: string
): DigestRow | undefined {
  return db
    .prepare(
      `SELECT * FROM milestone_digests WHERE project_id = ? AND milestone_id = ? AND status = 'published'
       ORDER BY generated_at DESC, rowid DESC LIMIT 1`
    )
    .get(projectId, milestoneId) as DigestRow | undefined;
}

// The project's digests. Owner view: all (owner_first + published). Public
// view: published ONLY - the V3-19 'shown to the OWNER first ... no
// surprise-leak' law (an owner_first digest is invisible to everyone but the
// owner).
export function digestsForProject(projectId: string, ownerView: boolean): DigestRow[] {
  const sql = ownerView
    ? `SELECT * FROM milestone_digests WHERE project_id = ?
       ORDER BY generated_at DESC, rowid DESC`
    : `SELECT * FROM milestone_digests WHERE project_id = ? AND status = 'published'
       ORDER BY generated_at DESC, rowid DESC`;
  return db.prepare(sql).all(projectId) as DigestRow[];
}

// The generation CONTRACT (step 2 consumes): the AI pass reads the CF-S29
// spine verbatim (ONE SOURCE) - never a second read of the comments. Lib-
// level: no HTTP surface in step 1 (the build gate proves the export).
export function digestInputFor(
  projectId: string,
  milestoneId: string
): {
  projectId: string;
  milestoneId: string;
  commentCount: number;
  comments: MilestoneComment[];
} {
  const comments = milestoneCommentsFor(projectId, milestoneId);
  return { projectId, milestoneId, commentCount: comments.length, comments };
}

// The wire shape: themes/concerns parsed from JSON (honest absence on bad
// JSON - empty arrays, never a crash).
export function digestViewOf(row: DigestRow): DigestView {
  const parse = (raw: string): string[] => {
    try {
      const v = JSON.parse(raw);
      return Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : [];
    } catch {
      return [];
    }
  };
  return {
    id: row.id,
    milestone_id: row.milestone_id,
    status: row.status,
    summary: row.summary,
    themes: parse(row.themes),
    concerns: parse(row.concerns),
    comment_count: row.comment_count,
    model: row.model,
    cost_usd: row.cost_usd,
    generated_at: row.generated_at,
    published_at: row.published_at,
    published_by: row.published_by,
  };
}

// The publish law (the resolveByOwner precedent): unknown 404 family;
// not-owner_first 409 NAMING; receipt stamp + guarded lifecycle UPDATE under
// BEGIN IMMEDIATE. The CONTENT columns are never touched - the status flips,
// the publish stamps, and nothing else moves. The state re-check rides the
// same serialized window (the withProjectWriteLock law - the cancel sibling
// precedent): a concurrent publish loses, never doubles.
export function publishDigest(a: {
  digestId: string;
  projectId: string;
  userId: string;
}): { receiptId: string; digest: DigestRow } {
  const row = digestById(a.digestId);
  if (!row || row.project_id !== a.projectId) {
    throw law("unknown_digest", "Unknown digest - it is not on this project.");
  }
  if (row.status !== "owner_first") {
    throw law(
      "already_published",
      "This digest is already published - the V3-19 owner-approval law lets each digest publish once (a correction is a NEW digest row)."
    );
  }
  const project = db
    .prepare("SELECT cfq_id FROM projects WHERE id = ?")
    .get(a.projectId) as { cfq_id: string } | undefined;
  if (!project) throw law("unknown_project", "Unknown project.");
  const receiptId = newId("rcp");
  const now = new Date().toISOString();
  db.exec("BEGIN IMMEDIATE");
  try {
    // The state re-check inside the transaction (the serialized-window law).
    const fresh = db
      .prepare("SELECT status FROM milestone_digests WHERE id = ?")
      .get(a.digestId) as { status: string } | undefined;
    if (!fresh || fresh.status !== "owner_first") {
      throw law(
        "already_published",
        "This digest is already published - the V3-19 owner-approval law lets each digest publish once (a correction is a NEW digest row)."
      );
    }
    // The receipt stamp (the stampDecisionReceipt shape verbatim - the digest
    // family establishes kind 'digest'; the publish act is the owner's, so the
    // model is 'owner-publish' honest attribution; tokens/cost 0 - the publish
    // act consumes no compute, the generation does (step 2, the V3-22 rail)).
    insertReceipt({
      id: receiptId,
      project_id: a.projectId,
      cfq_id: project.cfq_id,
      ts: now,
      model: "owner-publish",
      kind: "digest",
      tokens_in: 0,
      tokens_out: 0,
      cost_usd: 0,
      outcome: "success",
      output_hash: `digest:${row.id}:published`,
      api_key_id: null,
      agent_token_id: null,
      milestone_id: row.milestone_id,
    });
    db.prepare(
      `UPDATE milestone_digests
       SET status = 'published', published_at = ?, published_by = ?, publish_receipt_id = ?
       WHERE id = ? AND status = 'owner_first'`
    ).run(now, a.userId, receiptId, a.digestId);
    db.exec("COMMIT");
  } catch (e) {
    try {
      db.exec("ROLLBACK");
    } catch {
      /* transaction already gone */
    }
    throw e;
  }
  const updated = digestById(a.digestId) as DigestRow;
  return { receiptId, digest: updated };
}