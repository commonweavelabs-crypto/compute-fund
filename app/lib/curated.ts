// CURATED LISTS (Gui, 2026-12-05): editorial seed → community votes reorder and
// demote; votes never auto-ADD unlisted projects (spam guard); one vote per
// account per item, upserted; capped lists push the lowest out.
// Tables live here (CREATE IF NOT EXISTS at import, same pattern as policy_acks).
import { db } from "./db";

db.exec(`CREATE TABLE IF NOT EXISTS curated_lists (
  id TEXT PRIMARY KEY, slug TEXT UNIQUE NOT NULL, title TEXT NOT NULL,
  claim TEXT NOT NULL, invite TEXT NOT NULL, cap INTEGER,
  category_hint TEXT, at TEXT NOT NULL DEFAULT (datetime('now')))`);
db.exec(`CREATE TABLE IF NOT EXISTS curated_list_items (
  list_id TEXT NOT NULL, slug TEXT NOT NULL, pos INTEGER NOT NULL DEFAULT 0,
  note TEXT, added_at TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY (list_id, slug))`);
db.exec(`CREATE TABLE IF NOT EXISTS curated_votes (
  list_id TEXT NOT NULL, slug TEXT NOT NULL, user_id TEXT NOT NULL,
  vote INTEGER NOT NULL CHECK (vote IN (-1, 1)),
  at TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY (list_id, slug, user_id))`);

export type CuratedList = {
  id: string;
  slug: string;
  title: string;
  claim: string;
  invite: string;
  cap: number | null;
  categoryHint: string | null;
};

export type CuratedItem = {
  slug: string;
  pos: number;
  note: string | null;
  net: number;
  up: number;
  down: number;
};

export function getCuratedListBySlug(slug: string): CuratedList | null {
  const l = db
    .prepare("SELECT id, slug, title, claim, invite, cap, category_hint AS categoryHint FROM curated_lists WHERE slug = ?")
    .get(slug) as CuratedList | null;
  return l ?? null;
}

export function curatedItemsWithVotes(listId: string): CuratedItem[] {
  const rows = db
    .prepare(
      `SELECT i.slug AS slug, i.pos AS pos, i.note AS note,
              COALESCE(SUM(CASE v.vote WHEN 1 THEN 1 ELSE 0 END), 0) AS up,
              COALESCE(SUM(CASE v.vote WHEN -1 THEN 1 ELSE 0 END), 0) AS down
       FROM curated_list_items i
       LEFT JOIN curated_votes v ON v.list_id = i.list_id AND v.slug = i.slug
       WHERE i.list_id = ?
       GROUP BY i.slug ORDER BY i.pos`
    )
    .all(listId) as Array<{ slug: string; pos: number; note: string | null; up: number; down: number }>;
  return rows.map(r => ({ ...r, net: r.up - r.down }));
}

export function castCuratedVote(listId: string, slug: string, userId: string, vote: number): boolean {
  const item = db
    .prepare("SELECT 1 FROM curated_list_items WHERE list_id = ? AND slug = ?")
    .get(listId, slug);
  if (!item) return false;
  db.prepare(
    `INSERT INTO curated_votes (list_id, slug, user_id, vote) VALUES (?, ?, ?, ?)
     ON CONFLICT (list_id, slug, user_id) DO UPDATE SET vote = excluded.vote, at = datetime('now')`
  ).run(listId, slug, userId, vote === -1 ? -1 : 1);
  return true;
}

export function myCuratedVotes(listId: string, userId: string): Record<string, number> {
  const rows = db
    .prepare("SELECT slug, vote FROM curated_votes WHERE list_id = ? AND user_id = ?")
    .all(listId, userId) as Array<{ slug: string; vote: number }>;
  const out: Record<string, number> = {};
  for (const r of rows) out[r.slug] = r.vote;
  return out;
}
