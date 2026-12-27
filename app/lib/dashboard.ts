// CF-S32 step 1 (spec V3-21, MILESTONE-TRANSIT-AGENT-SPEC.md main tree - the
// "where do signals live" answer): the CREATOR dashboard - the every-creator
// surface (distinct from the platform-admin dashboard CF-S15, Gui-as-admin:
// no admin powers here). The user's projects as cards + the per-project
// insight view.
//
// ONE SOURCE laws: fund state = db.projectFundState (CF-S24); engagement feed
// = lib/comments.projectCommentsFeed (CF-S29). This lib ONLY aggregates - it
// never reimplements a law (modular law).
//
// last_seen_at drift: a lib-level ALTER on FIRST USE (the milestones.ts
// roadmap_source precedent), deferred to the first real call - db.ts's own
// law says DDL never runs at import time. users.last_seen_at is SESSION
// STATE, never audit data: the UPDATE is the honest mechanism (the D5
// view-recorder precedent stamps on GET); the append-only/no-edit laws bind
// the receipts/comments spine, never session state.
import { db, projectFundState } from "./db";
import { projectCommentsFeed, type ProjectFeedItem } from "./comments";
import { trayForProject, ownerSignalsFor, type TrayDraft } from "./listening";
// CF-S50: the page slot serves the gallery/video in the SAME served shapes the
// public surfaces use (ONE SOURCE: lib/oembed.ts's safeGallery/safeVideos -
// upload-rail path law + the whitelist re-filter; never a second filter).
import { safeGallery, safeVideos, type GalleryItem, type ServedVideo } from "./oembed";
import {
  agentsForProject,
  stationsWithAssignments,
  type AgentBadge,
  type StationAssignment,
} from "./agent-registry";

let lastSeenEnsured = false;
function ensureLastSeenColumn(): void {
  if (lastSeenEnsured) return;
  const cols = (db.prepare("PRAGMA table_info(users)").all() as Array<{ name: string }>).map(c => c.name);
  if (!cols.includes("last_seen_at")) {
    try {
      db.exec("ALTER TABLE users ADD COLUMN last_seen_at TEXT");
    } catch (e) {
      // Parallel-process race (parallel build workers): another process may
      // have added the column between our check and our ALTER (the db.ts
      // addCol precedent - verify and tolerate; a REAL error still throws).
      if (!/duplicate column name/i.test(String((e as Error)?.message ?? e))) throw e;
    }
  }
  lastSeenEnsured = true;
}

export type OwnedProject = {
  id: string;
  slug: string;
  name: string;
  status: string;
  budget_credits: number;
  created_at: string;
  hidden_at: string | null;
};

// The creator's projects (the owner law: projects.owner_id = the caller).
// Newest created first (honest order; no vanity ranking).
export function ownedProjects(userId: string): OwnedProject[] {
  ensureLastSeenColumn();
  return db.prepare(
    `SELECT id, slug, name, status, budget_credits, created_at, hidden_at
     FROM projects WHERE owner_id = ?
     ORDER BY created_at DESC, rowid DESC`
  ).all(userId) as OwnedProject[];
}

export function lastVisitFor(userId: string): string | null {
  ensureLastSeenColumn();
  const row = db.prepare("SELECT last_seen_at FROM users WHERE id = ?").get(userId) as
    { last_seen_at: string | null } | undefined;
  return row?.last_seen_at ?? null;
}

export function stampLastVisit(userId: string, iso: string): void {
  ensureLastSeenColumn();
  db.prepare("UPDATE users SET last_seen_at = ? WHERE id = ?").run(iso, userId);
}

// New engagement since a stamp (V3-21 card badge: "new comments/flags since
// last visit"). A null stamp = FIRST VISIT = everything unseen (honest: there
// is no floor yet). The route reads the stamp BEFORE computing, then stamps
// the visit - compute-then-stamp, so nothing is lost and nothing is
// double-counted across visits.
export function newEngagementSince(
  projectIds: string[],
  sinceIso: string | null
): { comments: number; flags: number; reports: number } {
  if (projectIds.length === 0) return { comments: 0, flags: 0, reports: 0 };
  const ph = projectIds.map(() => "?").join(",");
  const floor = sinceIso ? " AND created_at >= ?" : "";
  const params: Array<string> = sinceIso ? [...projectIds, sinceIso] : [...projectIds];
  const rows = db.prepare(
    `SELECT kind, COUNT(*) AS n FROM milestone_comments
     WHERE project_id IN (${ph})${floor} GROUP BY kind`
  ).all(...params) as Array<{ kind: string; n: number }>;
  const by: Record<string, number> = {};
  for (const r of rows) by[r.kind] = r.n;
  return { comments: by["comment"] ?? 0, flags: by["flag"] ?? 0, reports: by["report"] ?? 0 };
}

// Signals summary (V3-21): by-kind counts + the standing total. The standing
// law: words are free, weight is earned - standing_snapshot is the stoneWeight
// trust-ladder dollars frozen at post time (CF-S29); the sum is the project's
// "real energy" signal. Anonymous posts carry standing 0 (free words, zero
// weight - honest by construction). No invented formula: counts + sum only.
export function signalsSummary(
  projectIds: string[]
): { by_kind: { comments: number; flags: number; reports: number }; standing_total: number } {
  if (projectIds.length === 0) return { by_kind: { comments: 0, flags: 0, reports: 0 }, standing_total: 0 };
  const ph = projectIds.map(() => "?").join(",");
  const rows = db.prepare(
    `SELECT kind, COUNT(*) AS n, COALESCE(SUM(standing_snapshot), 0) AS standing
     FROM milestone_comments WHERE project_id IN (${ph}) GROUP BY kind`
  ).all(...projectIds) as Array<{ kind: string; n: number; standing: number }>;
  const by = { comments: 0, flags: 0, reports: 0 };
  let standing = 0;
  for (const r of rows) {
    standing += r.standing;
    if (r.kind === "comment") by.comments = r.n;
    else if (r.kind === "flag") by.flags = r.n;
    else if (r.kind === "report") by.reports = r.n;
  }
  return { by_kind: by, standing_total: standing };
}

// CF-S28 step 5: the endorsed-drafts slot - the CF-S28 tray served through
// the CF-S28 ONE SOURCE (lib/listening.ts ownerSignalsFor): energy-first
// ranking with author standing the tie-break (the step-3 law), cancelled
// drafts excluded but counted (the step-4 law), draft_count = the whole
// tray. The dashboard ONLY aggregates - the ranking law lives in
// lib/listening.ts, never reimplemented here. An empty tray serves an
// honest empty payload (the slot IS built; 'no drafts yet' is a state,
// not an absence of the surface); null stays reserved for the unbuilt
// CF-S30 digest slot.
export type EndorsedDraftsSlot = {
  drafts: TrayDraft[];
  draft_count: number;
  cancelled_count: number;
};

export type InsightView = {
  project: {
    slug: string;
    name: string;
    status: string;
    budget_credits: number;
    hidden_at: string | null;
    fund: { given: number; spent: number; held: number; available: number };
  };
  engagement: { count: number; items: ProjectFeedItem[] };
  // Honest-absence slot: the per-milestone AI digest waits on CF-S30.
  // Never invented. (CF-S28 step 5 filled the endorsed_drafts slot below.)
  digest: null;
  endorsed_drafts: EndorsedDraftsSlot;
  // CF-S48 step 1 (spec V3-28): the owner-side registration + assignment
  // slots - the ACTIVE registered agents (the reassignment dropdown feed;
  // the revoked history rides the /dashboard/<slug>/agents panel feed) +
  // the spine stations with their current direction. Owner-gated by
  // construction (insightFor returns null for a stranger; the route serves
  // 404 - existence is never confirmed). lib/agent-registry.ts is the ONE
  // SOURCE; this lib ONLY aggregates (the modular law).
  agents: AgentBadge[];
  milestones: StationAssignment[];
  // CF-S50 step 1 (PROJECT-PAGE-BLUEPRINT owner view): the page fields the
  // dashboard editor renders + writes back through POST /api/project-page
  // (the owner door; the laws live in lib/page-edit.ts - this slot only READS,
  // the modular law). Owner-gated by construction (insightFor returns null
  // for a stranger; the route serves 404 - existence is never confirmed).
  page: PageSlot;
};

// The page fields as the editor sees them (the claim note's field mapping of
// record: description -> story, thumbnail -> logo_path, hero -> hero_path;
// gallery/video ride the CF-S51 rail in their SERVED shapes).
export type PageSlot = {
  one_liner: string | null;
  description: string | null;
  thumbnail: string | null;
  hero: string | null;
  links: Array<{ label: string; url: string }>;
  gallery: GalleryItem[];
  video_embeds: ServedVideo[];
};

// The per-project insight view (V3-21). Owner law (the revoke-route precedent):
// unknown project OR stranger = null (the route serves 404 - existence is never
// confirmed to a non-owner).
export function insightFor(userId: string, slug: string): InsightView | null {
  ensureLastSeenColumn();
  const p = db.prepare(
    `SELECT id, owner_id, slug, name, status, budget_credits, hidden_at,
            one_liner, story, logo_path, hero_path, links, gallery, video_embeds
     FROM projects WHERE slug = ?`
  ).get(slug) as
    | {
        id: string; owner_id: string; slug: string; name: string; status: string;
        budget_credits: number; hidden_at: string | null;
        one_liner: string | null; story: string | null; logo_path: string | null;
        hero_path: string | null; links: string | null; gallery: string | null;
        video_embeds: string | null;
      }
    | undefined;
  if (!p || p.owner_id !== userId) return null;
  const items = projectCommentsFeed(p.id, 200);
  // CF-S28 step 5: the endorsed-drafts slot - the CF-S28 ONE SOURCE serves
  // the tray; the ranking law (energy-first, cancelled excluded) lives in
  // lib/listening.ts. ownerSignalsFor's flagged/sentiment reads ride along
  // harmlessly (read-only; ONE SOURCE beats a partial reimplementation).
  const tray = trayForProject(p.id, p.slug);
  const signals = ownerSignalsFor(p.id, p.slug, tray);
  return {
    project: {
      slug: p.slug,
      name: p.name,
      status: p.status,
      budget_credits: p.budget_credits,
      hidden_at: p.hidden_at,
      fund: projectFundState(p.id), // ONE SOURCE: CF-S24
    },
    engagement: { count: items.length, items },
    digest: null,            // honest absence: CF-S30 owner digest
    endorsed_drafts: {       // CF-S28 step 5: the tray slot is REAL now
      drafts: signals.top_drafts,
      draft_count: signals.draft_count,
      cancelled_count: signals.cancelled_count,
    },
    agents: agentsForProject(p.id).filter((a) => !a.revoked_at), // dropdown: ACTIVE only (ONE SOURCE: lib/agent-registry.ts)
    milestones: stationsWithAssignments(p.id), // spine stations + current direction (ONE SOURCE)
    // CF-S50: the page slot the editor renders (READ-only; the write laws live
    // in lib/page-edit.ts). links is TEXT holding JSON - a garbled cell reads
    // as an empty list, never a throw (the pubproj safeLinks precedent; the
    // STORE law is enforced at the door, not here). gallery/video ride the
    // CF-S51 served shapes (ONE SOURCE: lib/oembed.ts).
    page: {
      one_liner: p.one_liner ?? null,
      description: p.story ?? null,
      thumbnail: p.logo_path ?? null,
      hero: p.hero_path ?? null,
      links: parseLinks(p.links),
      gallery: safeGallery(p.gallery),
      video_embeds: safeVideos(p.video_embeds),
    },
  };
}

// Defensive links read (the pubproj safeLinks precedent, aggregated here):
// garbled/hand-edited cells -> empty list, never a throw.
function parseLinks(raw: string | null): Array<{ label: string; url: string }> {
  if (!raw) return [];
  try {
    const v = JSON.parse(raw);
    if (!Array.isArray(v)) return [];
    const out: Array<{ label: string; url: string }> = [];
    for (const l of v) {
      if (!l || typeof l !== "object") continue;
      const o = l as Record<string, unknown>;
      if (typeof o.url !== "string") continue;
      out.push({ label: typeof o.label === "string" ? o.label : "", url: o.url });
    }
    return out;
  } catch {
    return [];
  }
}