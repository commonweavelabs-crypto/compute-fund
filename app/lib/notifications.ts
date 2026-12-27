// CF-S77: the notification center - ONE SOURCE for the emission + read law.
//
// The row (Gui 12/28 order): per-user notification center on the header bell -
// project-follow notifications (milestones posted/claimed/closed,
// follower-count thresholds every-1000, receipts), owner notifications
// (comments, digests, funding), agent notifications (claims); unread-dot +
// dropdown + mark-read; noindex law respected; email digest rides CF-S09.
//
// THE EMISSION LAW: every emit* function is wired into a ONE SOURCE write
// point (the same law CF-S70 just single-sourced for scopes):
//   insertMilestoneTransition (db.ts)  -> milestone_posted/claimed/closed
//                                          + agent_claim (token owner)
//   insertReceipt           (db.ts)    -> receipt (followers)
//   insertDonation          (db.ts)    -> funding (owner)
//   toggleFollow            (discover) -> follower_threshold (owner, every 1000)
//   appendMilestoneComment  (comments) -> comment (owner)
// The 'digest' kind rides CF-S09 (open row - the email digest surface); this
// file carries NO digest emission (honest absence, recorded on the row).
//
// FAIL-SAFE LAW: every emit* function swallows its own errors - a notification
// failure NEVER breaks the spine write it rides (the receipts/transition/donation
// row is already committed when the emission runs; a 500 from here would be a
// lie about the write that succeeded). The callers wrap in try/catch as belt.
//
// READ LAW: notificationsForUser / unreadCount / markRead are the ONLY readers;
// mark-read is scoped to the caller's own rows (WHERE user_id = ?). The
// notifications table is NOT a spine table (the CF-S22 append-only law governs
// receipts/milestone_transitions/milestones only) - read_at is the intended
// mutation (the row's own 'mark-read' mechanic).
//
// noindex law: the bell + API are session-gated per-user surfaces - no new
// public crawlable surface is created (the row's 'noindex law respected').
//
// IMPORT NOTE: this file imports ./db (the db proxy) and db.ts imports the
// emit* functions back - a deliberate cycle, safe because BOTH sides use the
// other's exports at CALL time only (function bodies), never at module-init;
// the db proxy is lazy by construction (getDb on first access). The build
// gate (tsc + next build) is the proof of record.
import { db, newId } from "./db";

export const NOTIF_KINDS = [
  "milestone_posted", "milestone_claimed", "milestone_closed", "agent_claim",
  "follower_threshold", "receipt", "comment", "funding",
] as const; // 'digest' rides CF-S09 (open row) - absent here by law, not oversight
export type NotifKind = (typeof NOTIF_KINDS)[number];

type EmitBase = {
  projectId: string;
  milestoneId?: string | null;
  actorId?: string | null;   // excluded from the recipient set (never notify the actor about their own act)
  title: string;
  sub?: string | null;
};

// The single insert path. Guards: the recipient must EXIST (no orphan rows -
// a deleted user never accumulates notifications) and must not BE the actor.
function notify(userId: string | null | undefined, kind: NotifKind, e: EmitBase): void {
  try {
    if (!userId || userId === e.actorId) return;
    const exists = db.prepare("SELECT 1 AS one FROM users WHERE id = ?").get(userId);
    if (!exists) return;
    db.prepare(
      `INSERT INTO notifications (id, user_id, kind, project_id, milestone_id, actor_id, payload, created_at)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?)`
    ).run(
      newId("ntf"), userId, kind, e.projectId ?? null, e.milestoneId ?? null, e.actorId ?? null,
      JSON.stringify({ title: e.title, sub: e.sub ?? null }), new Date().toISOString()
    );
  } catch {
    // fail-safe: a notification never breaks the write it rides (header law)
  }
}

function projectRow(projectId: string): { name: string; owner_id: string | null } | undefined {
  return db.prepare("SELECT name, owner_id FROM projects WHERE id = ?").get(projectId) as
    | { name: string; owner_id: string | null }
    | undefined;
}

function followersOf(projectId: string): string[] {
  return (db.prepare("SELECT user_id FROM follows WHERE project_id = ?").all(projectId) as
    Array<{ user_id: string }>).map((r) => r.user_id);
}

// -- emission: milestone transitions (the spine write point) ------------------
const MSN_KIND: Record<string, NotifKind> = {
  proposed: "milestone_posted",
  claimed: "milestone_claimed",
  closed: "milestone_closed",
};

export function emitMilestoneTransition(t: {
  projectId: string; milestoneId: string; transition: string;
  agentTokenId: string | null; authorUserId: string | null;
}): void {
  try {
    const kind = MSN_KIND[t.transition];
    if (!kind) return; // noted/cancelled are not notification events (the row's list)
    const p = projectRow(t.projectId);
    if (!p) return;
    const m = db.prepare("SELECT title FROM milestones WHERE id = ?").get(t.milestoneId) as
      | { title: string } | undefined;
    // The actor: an agent write's actor is its token owner; a human write's is
    // the author. The actor never receives a notification about their own act.
    let actorId: string | null = t.authorUserId;
    if (t.agentTokenId) {
      const tok = db.prepare("SELECT user_id FROM agent_tokens WHERE id = ?").get(t.agentTokenId) as
        | { user_id: string } | undefined;
      if (tok) actorId = tok.user_id;
    }
    const title = m?.title ?? "milestone";
    const sub = p.name;
    for (const uid of followersOf(t.projectId)) notify(uid, kind, { projectId: t.projectId, milestoneId: t.milestoneId, actorId, title, sub });
    // agent_claim: the token's owner hears 'your agent claimed' - UNLESS the
    // token owner IS the project owner (the follower notification already
    // reaches them; one notification per person per event, recorded decision).
    if (t.transition === "claimed" && t.agentTokenId) {
      const tok = db.prepare("SELECT user_id FROM agent_tokens WHERE id = ?").get(t.agentTokenId) as
        | { user_id: string } | undefined;
      if (tok && tok.user_id !== p.owner_id) {
        notify(tok.user_id, "agent_claim", { projectId: t.projectId, milestoneId: t.milestoneId, actorId: null, title, sub });
      }
    }
  } catch { /* fail-safe */ }
}

// -- emission: receipts (followers hear the spend - the row's 'receipts') ----
export function emitReceipt(r: { projectId: string; agentTokenId: string | null; kind: string; costUsd: number }): void {
  try {
    const p = projectRow(r.projectId);
    if (!p) return;
    // The actor of a receipt: the token owner when the write was agent-path
    // (the receipts row carries no user id of its own - the agent_token_id is
    // the audit line, CF-S13 step 2). Human/system receipts carry no actor.
    let actorId: string | null = null;
    if (r.agentTokenId) {
      const tok = db.prepare("SELECT user_id FROM agent_tokens WHERE id = ?").get(r.agentTokenId) as
        | { user_id: string } | undefined;
      if (tok) actorId = tok.user_id;
    }
    const cost = Number(r.costUsd ?? 0);
    for (const uid of followersOf(r.projectId)) {
      notify(uid, "receipt", { projectId: r.projectId, actorId, title: `receipt · ${r.kind}`, sub: `${p.name} · $${cost.toFixed(2)}` });
    }
  } catch { /* fail-safe */ }
}

// -- emission: funding (the owner hears the donation) -------------------------
export function emitFunding(d: { projectId: string; donorId: string | null; amountCents: number }): void {
  try {
    const p = projectRow(d.projectId);
    if (!p || !p.owner_id) return;
    const usd = (Number(d.amountCents ?? 0) / 100).toFixed(2);
    notify(p.owner_id, "funding", { projectId: d.projectId, actorId: d.donorId, title: "funding received", sub: `${p.name} · $${usd}` });
  } catch { /* fail-safe */ }
}

// -- emission: follower-count threshold (every 1000 - the row's number) ------
export function emitFollowerThreshold(t: { projectId: string; count: number }): void {
  try {
    const p = projectRow(t.projectId);
    if (!p || !p.owner_id) return;
    // Recorded decision: the threshold notification goes to the OWNER (the
    // follower-count milestone is the project's news, the owner is the
    // recipient; the row lists it under project-follow notifications).
    notify(p.owner_id, "follower_threshold", { projectId: t.projectId, title: `${t.count} followers`, sub: `${p.name} crossed the 1000-follower mark` });
  } catch { /* fail-safe */ }
}

// -- emission: comments (the owner hears the community) -----------------------
export function emitComment(t: { projectId: string; milestoneId: string; authorUserId: string | null }): void {
  try {
    const p = projectRow(t.projectId);
    if (!p || !p.owner_id) return;
    const m = db.prepare("SELECT title FROM milestones WHERE id = ?").get(t.milestoneId) as
      | { title: string } | undefined;
    notify(p.owner_id, "comment", {
      projectId: t.projectId, milestoneId: t.milestoneId, actorId: t.authorUserId,
      title: "new comment", sub: m ? `${m.title} · ${p.name}` : p.name,
    });
  } catch { /* fail-safe */ }
}

// -- read law ------------------------------------------------------------------
export type NotificationRow = {
  id: string; kind: string; project_id: string | null; milestone_id: string | null;
  payload: string | null; created_at: string; read_at: string | null;
  project_slug: string | null;
};

export function notificationsForUser(userId: string, limit = 20): NotificationRow[] {
  const lim = Math.min(Math.max(Math.floor(limit) || 20, 1), 100);
  return db.prepare(
    `SELECT n.id, n.kind, n.project_id, n.milestone_id, n.payload, n.created_at, n.read_at,
            p.slug AS project_slug
     FROM notifications n LEFT JOIN projects p ON p.id = n.project_id
     WHERE n.user_id = ? ORDER BY n.created_at DESC, n.rowid DESC LIMIT ?`
  ).all(userId, lim) as NotificationRow[];
}

export function unreadCount(userId: string): number {
  const row = db.prepare("SELECT COUNT(*) AS n FROM notifications WHERE user_id = ? AND read_at IS NULL")
    .get(userId) as { n: number };
  return Number(row.n) || 0;
}

// Mark-read: ids null/empty = ALL of the caller's unread rows. Scoped to the
// caller's own rows ALWAYS (WHERE user_id = ?) - one user can never read
// another's notifications (the session law's data-side twin).
export function markRead(userId: string, ids: string[] | null): number {
  try {
    if (ids && ids.length) {
      const ph = ids.map(() => "?").join(",");
      const res = db.prepare(
        `UPDATE notifications SET read_at = strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE user_id = ? AND read_at IS NULL AND id IN (${ph})`
      ).run(userId, ...ids) as { changes: number };
      return Number(res.changes) || 0;
    }
    const res = db.prepare(
      "UPDATE notifications SET read_at = strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE user_id = ? AND read_at IS NULL"
    ).run(userId) as { changes: number };
    return Number(res.changes) || 0;
  } catch {
    return 0;
  }
}