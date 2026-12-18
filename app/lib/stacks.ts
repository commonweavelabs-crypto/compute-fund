// STACKS v2 (Gui's playlist + stones system) - an INDEPENDENT module.
// Design law (Gui, 12/05): modular systems share history, not authority.
// - Stacks/stacks_items/stack_stones live in OWN tables; they never write
//   into curated_* or flags ledgers, and vice versa. Reads are the only
//   cross-module access (via lib/curated for family overlap of curated rows).
// - Stone weight is computed, not stored: SUM(donations to that project by
//   that user) — provable stake, no time limit in v1, re-checkable live.
// - Family aggregation is a pure function over public stacks; notifications
//   are event rows in a separate stack_events table.
import { db } from "./db";

// ── own tables (created here; independent of curated_*) ──
db.exec(`CREATE TABLE IF NOT EXISTS stacks (
  id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, slug TEXT UNIQUE NOT NULL,
  title TEXT NOT NULL, claim TEXT NOT NULL, visibility TEXT NOT NULL DEFAULT 'public',
  at TEXT NOT NULL DEFAULT (datetime('now')), updated TEXT)`);
db.exec(`CREATE TABLE IF NOT EXISTS stack_items (
  stack_id TEXT NOT NULL, slug TEXT NOT NULL, pos INTEGER NOT NULL DEFAULT 0,
  at TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY (stack_id, slug))`);
db.exec(`CREATE TABLE IF NOT EXISTS stack_stones (
  stack_id TEXT NOT NULL, slug TEXT NOT NULL, user_id TEXT NOT NULL,
  note TEXT, at TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY (stack_id, slug, user_id))`);
db.exec(`CREATE TABLE IF NOT EXISTS stack_events (
  id TEXT PRIMARY KEY, kind TEXT NOT NULL, stack_id TEXT, subject TEXT,
  at TEXT NOT NULL DEFAULT (datetime('now')))`);
// kind: family_formed | family_absorbed | gap_filled | stack_created

// GUI 12/17 — featured flag (maintainer-picked stack shown on the home page).
// Idempotent migration: the flag is a display hint only; it never changes votes,
// weights, or family detection (modular law: same history, no shared authority).
const stackCols = (db.prepare("PRAGMA table_info(stacks)").all() as Array<{ name: string }>).map(c => c.name);
if (!stackCols.includes("featured")) db.exec("ALTER TABLE stacks ADD COLUMN featured INTEGER NOT NULL DEFAULT 0");

export type Stack = {
  id: string;
  owner_id: string;
  slug: string;
  title: string;
  claim: string;
  visibility: string;
};

function uid(prefix: string): string {
  return prefix + Math.random().toString(16).slice(2, 18);
}


// GUI 12/18 — exact-stack dedupe (Gui's bug report): saving the SAME playlist
// (same owner + same title + identical item set, order-insensitive) returns the
// existing stack instead of minting twins. Same title + different items saves
// fine (versions are allowed; every stack is its own row).

// GUI 12/18 — owner-only hard delete (Gui's ask: permanently removed from the
// user's stacks). Cascades the stack's items/stones/matches/notes; the event
// log keeps one 'stack_deleted' receipt of the removal (append-only history).
export function deleteStack(stackId: string, userId: string): boolean {
  const s = getStack(stackId);
  if (!s || s.owner_id !== userId) return false;
  db.prepare("DELETE FROM stack_items WHERE stack_id = ?").run(stackId);
  db.prepare("DELETE FROM stack_stones WHERE stack_id = ?").run(stackId);
  db.prepare("DELETE FROM stack_matches WHERE stack_id = ?").run(stackId);
  db.prepare("DELETE FROM stack_notes WHERE stack_id = ?").run(stackId);
  db.prepare("DELETE FROM stacks WHERE id = ?").run(stackId);
  logStackEvent("stack_deleted", stackId, s.slug);
  return true;
}


// GUI 12/18 — the SHARED-STACK social cue (Gui's Instagram-reshare idea): for a
// given exact playlist (order-insensitive item set), how many OTHER curators
// run it, and who first named it (the oldest stack wins the "first named by"
// credit). A creator names their stack privately; the community sees how many
// people arrived at the same shelf — the credit goes to the first, not the last.
export function stackTwins(items: string[]): {
  twins: number;
  first: { title: string; slug: string; by: string; at: string } | null;
} {
  const set = [...new Set(items.filter(s => typeof s === "string"))].sort();
  if (set.length === 0) return { twins: 0, first: null };
  const ph = set.map(() => "?").join(",");
  const rows = db
    .prepare(
      `SELECT s.id, s.slug, s.title, s.owner_id, s.at AS created_at, u.display_name AS by,
              (SELECT COUNT(DISTINCT slug) FROM stack_items i WHERE i.stack_id = s.id) AS n
       FROM stacks s
       JOIN stack_items i ON i.stack_id = s.id AND i.slug IN (${ph})
       LEFT JOIN users u ON u.id = s.owner_id
       WHERE s.visibility = 'public'
       GROUP BY s.id
       HAVING n = ${set.length} AND COUNT(DISTINCT i.slug) = ${set.length}
       ORDER BY s.at ASC LIMIT 12`
    )
    .all(...set) as Array<{ id: string; slug: string; title: string; owner_id: string; created_at: string; by: string | null; n: number }>;
  if (rows.length === 0) return { twins: 0, first: null };
  const first = rows[0];
  return {
    twins: Math.max(0, rows.length - 1), // the viewer's own stack (if it is theirs) is not a twin
    first: { title: first.title, slug: first.slug, by: (first.by ?? first.owner_id.slice(0, 8)) + "", at: first.created_at },
  };
}

export function findIdenticalStack(owner: string, title: string, items: string[]): Stack | null {
  const wanted = [...items].sort().join("|");
  const rows = db
    .prepare(`SELECT s.id, s.owner_id, s.slug, s.title, s.claim, s.visibility FROM stacks s WHERE s.owner_id = ? AND lower(s.title) = lower(?)`)
    .all(owner, title) as Stack[];
  for (const s of rows) {
    const have = (db.prepare("SELECT slug FROM stack_items WHERE stack_id = ?").all(s.id) as Array<{ slug: string }>).map(x => x.slug).sort().join("|");
    if (have === wanted) return s;
  }
  return null;
}

export function createStack(owner: string, title: string, claim: string, items: string[]): Stack {
  const slug = title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40) || "stack";
  const id = uid("stk_");
  db.prepare("INSERT INTO stacks (id, owner_id, slug, title, claim, updated) VALUES (?, ?, ?, ?, ?, datetime('now'))")
    .run(id, owner, id.slice(4) + "-" + slug, title.slice(0, 120), claim.slice(0, 400));
  const s = db.prepare("SELECT slug FROM stacks WHERE id = ?").get(id) as { slug: string };
  items.forEach((slug, pos) => {
    db.prepare("INSERT OR IGNORE INTO stack_items (stack_id, slug, pos) VALUES (?, ?, ?)").run(id, slug, pos);
  });
  db.prepare("INSERT INTO stack_events (id, kind, stack_id, subject) VALUES (?, 'stack_created', ?, ?)")
    .run(uid("sev_"), id, s.slug);
  return { id, owner_id: owner, slug: s.slug, title: title.slice(0, 120), claim: claim.slice(0, 400), visibility: "public" };
}

export function getStack(idOrSlug: string): Stack | null {
  const s = db
    .prepare("SELECT id, owner_id, slug, title, claim, visibility FROM stacks WHERE id = ? OR slug = ?")
    .get(idOrSlug, idOrSlug) as Stack | undefined;
  return s ?? null;
}

export function listStacks(limit = 50): Array<Stack & { items: number; featured: number }> {
  return db
    .prepare(
      `SELECT s.id, s.owner_id, s.slug, s.title, s.claim, s.visibility, s.featured,
              (SELECT COUNT(*) FROM stack_items i WHERE i.stack_id = s.id) AS items
       FROM stacks s WHERE s.visibility = 'public'
       ORDER BY s.featured DESC, s.updated DESC, s.at DESC LIMIT ?`
    )
    .all(limit) as Array<Stack & { items: number; featured: number }>;
}

// GUI 12/17 — the maintainers' featured stack with its items, for the home page card.
export function setFeatured(stackId: string, on: boolean): boolean {
  const s = getStack(stackId);
  if (!s) return false;
  db.prepare("UPDATE stacks SET featured = ?, updated = datetime('now') WHERE id = ?").run(on ? 1 : 0, s.id);
  return true;
}

export function featuredStack(): null | (Stack & {
  runners: number;
  items: Array<{ slug: string; name: string; one_liner: string; weight: number; stones: number }>;
}) {
  const s = db
    .prepare(
      `SELECT s.id, s.owner_id, s.slug, s.title, s.claim, s.visibility, s.featured,
              (SELECT COUNT(*) FROM stack_matches m WHERE m.stack_id = s.id) AS runners
       FROM stacks s WHERE s.visibility = 'public' AND s.featured = 1
       ORDER BY s.updated DESC LIMIT 1`
    )
    .get() as (Stack & { runners: number }) | undefined;
  if (!s) return null;
  const items = stackItems(s.id).map(it => {
    const p = db.prepare("SELECT name, one_liner FROM projects WHERE slug = ?").get(it.slug) as { name: string; one_liner: string } | undefined;
    const stones = stonesFor(s.id, it.slug);
    return { slug: it.slug, name: p?.name ?? it.slug, one_liner: p?.one_liner ?? "", weight: stones.reduce((a, x) => a + x.weight, 0), stones: stones.length };
  });
  return { ...s, items };
}

// GUI 12/07 — claim-progress stats for the curation widget:
// the community tests (runs), votes (stones), and curates (stacks) until the AAA claim is true.
export function stackStats(): { stacks: number; runs: number; stones: number; builders: number } {
  const n = (sql: string) => (db.prepare(sql).get() as { n: number }).n;
  return {
    stacks: n(`SELECT COUNT(*) n FROM stacks WHERE visibility = 'public'`),
    runs: n(`SELECT COUNT(*) n FROM stack_matches`),
    stones: n(`SELECT COUNT(*) n FROM stack_stones`),
    builders: n(`SELECT COUNT(DISTINCT user_id) n FROM (
                    SELECT user_id FROM stack_matches UNION SELECT user_id FROM stack_stones)`),
  };
}

export function myStacks(owner: string): Array<Stack & { items: number }> {
  return db
    .prepare(
      `SELECT s.id, s.owner_id, s.slug, s.slug AS slug, s.title, s.claim, s.visibility,
              (SELECT COUNT(*) FROM stack_items i WHERE i.stack_id = s.id) AS items
       FROM stacks s WHERE s.owner_id = ? ORDER BY s.updated DESC`
    )
    .all(owner) as Array<Stack & { items: number }>;
}

export function stackItems(stackId: string): Array<{ slug: string; pos: number }> {
  return db
    .prepare("SELECT slug, pos FROM stack_items WHERE stack_id = ? ORDER BY pos")
    .all(stackId) as Array<{ slug: string; pos: number }>;
}

export function addItem(stackId: string, owner: string, slug: string): boolean {
  const s = getStack(stackId);
  if (!s || s.owner_id !== owner) return false;
  const n = (db.prepare("SELECT COUNT(*) AS n FROM stack_items WHERE stack_id = ?").get(s.id) as { n: number }).n;
  db.prepare("INSERT OR IGNORE INTO stack_items (stack_id, slug, pos) VALUES (?, ?, ?)").run(s.id, slug, n);
  db.prepare("UPDATE stacks SET updated = datetime('now') WHERE id = ?").run(s.id);
  return true;
}

export function removeItem(stackId: string, owner: string, slug: string): boolean {
  const s = getStack(stackId);
  if (!s || s.owner_id !== owner) return false;
  db.prepare("DELETE FROM stack_items WHERE stack_id = ? AND slug = ?").run(s.id, slug);
  db.prepare("UPDATE stacks SET updated = datetime('now') WHERE id = ?").run(s.id);
  return true;
}

// ── stones: placement + computed weight ──
export function stoneWeight(userId: string, slug: string): number {
  // provable stake = dollars funded on that project (donations ledger, read-only)
  const row = db
    .prepare(
      `SELECT COALESCE(SUM(d.amount_cents), 0) AS cents
       FROM donations d JOIN projects p ON p.id = d.project_id
       WHERE d.user_id = ? AND p.slug = ? AND d.demo != 2`
    )
    .get(userId, slug) as { cents: number };
  return Math.round((row.cents || 0) / 100.0);
}

export function placeStone(stackId: string, slug: string, userId: string, note?: string): { weight: number } | null {
  const s = getStack(stackId);
  if (!s || s.visibility !== "public") return null;
  const on = db.prepare("SELECT 1 FROM stack_items WHERE stack_id = ? AND slug = ?").get(s.id, slug);
  if (!on) return null;
  const w = stoneWeight(userId, slug);
  db.prepare(
    `INSERT INTO stack_stones (stack_id, slug, user_id, note) VALUES (?, ?, ?, ?)
     ON CONFLICT (stack_id, slug, user_id) DO UPDATE SET note = excluded.note, at = datetime('now')`
  ).run(s.id, slug, userId, note ?? null);
  return { weight: w };
}

export function stonesFor(stackId: string, slug: string): Array<{ user_id: string; note: string | null; weight: number; at: string }> {
  const rows = db
    .prepare("SELECT user_id, note, at FROM stack_stones WHERE stack_id = ? AND slug = ? ORDER BY at")
    .all(stackId, slug) as Array<{ user_id: string; note: string | null; at: string }>;
  return rows.map(r => ({ ...r, weight: stoneWeight(r.user_id, slug) }));
}

// ── families: computed, never stored as authority ──
export function detectFamilies(threshold = 0.6): Array<{ stackId: string; slug: string; family: string; overlap: number }> {
  const stacks = db.prepare("SELECT id FROM stacks WHERE visibility = 'public'").all() as Array<{ id: string }>;
  const itemSets = stacks.map(s => ({
    id: s.id,
    items: new Set((stackItems(s.id) || []).map(i => i.slug)),
  }));
  const out: Array<{ stackId: string; slug: string; family: string; overlap: number }> = [];
  for (let i = 0; i < itemSets.length; i++) {
    for (let j = i + 1; j < itemSets.length; j++) {
      const A = itemSets[i], B = itemSets[j];
      const inter = [...A.items].filter(x => B.items.has(x)).length;
      const smaller = Math.min(A.items.size, B.items.size);
      if (smaller >= 2 && inter / smaller >= threshold) {
        out.push({
          stackId: A.id, slug: "family", family: `family:${A.id.slice(4, 12)}~${B.id.slice(4, 12)}`,
          overlap: Math.round((inter / smaller) * 100),
        });
        out.push({ stackId: B.id, slug: "family", family: `family:${A.id.slice(4, 12)}~${B.id.slice(4, 12)}`, overlap: Math.round((inter / smaller) * 100) });
      }
    }
  }
  return out;
}

export function logStackEvent(kind: string, stackId: string, subject: string): void {
  db.prepare("INSERT INTO stack_events (id, kind, stack_id, subject) VALUES (?, ?, ?, ?)")
    .run(uid("sev_"), kind, stackId, subject);
}

export function stackEvents(limit = 20): Array<{ kind: string; stack_id: string | null; subject: string | null; at: string }> {
  return db
    .prepare("SELECT kind, stack_id, subject, at FROM stack_events ORDER BY at DESC LIMIT ?")
    .all(limit) as Array<{ kind: string; stack_id: string | null; subject: string | null; at: string }>;
}

// ── MATCH + VARIANTS + COMMENTS (Gui 12/07): the refine-and-match flow ──
// match = "I ran this stack": stones on every item (weighted or light).
// variant = "this item's replacement is my better one": forks the stack with a
// swap, lineage to the parent. comments = the latent-space input layer.
db.exec(`CREATE TABLE IF NOT EXISTS stack_matches (
  stack_id TEXT NOT NULL, user_id TEXT NOT NULL,
  variant_stack_id TEXT,
  at TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY (stack_id, user_id))`);
db.exec(`CREATE TABLE IF NOT EXISTS stack_notes (
  id TEXT PRIMARY KEY, stack_id TEXT NOT NULL, user_id TEXT NOT NULL,
  body TEXT NOT NULL, at TEXT NOT NULL DEFAULT (datetime('now')))`);

export function myFundedProjects(userId: string, like: string): Array<{ slug: string; weight: number }> {
  const q = `%${like.toLowerCase()}%`;
  const rows = db
    .prepare(
      `SELECT p.slug AS slug, SUM(d.amount_cents) / 100.0 AS weight
       FROM donations d JOIN projects p ON p.id = d.project_id
       WHERE d.user_id = ? AND p.slug LIKE ? AND d.demo != 2
       GROUP BY p.slug ORDER BY weight DESC LIMIT 12`
    )
    .all(userId, q) as Array<{ slug: string; weight: number }>;
  return rows.map(r => ({ slug: r.slug, weight: Math.round(r.weight) }));
}

export function matchesFor(stackId: string): Array<{ user_id: string; variant_stack_id: string | null; at: string }> {
  return db.prepare("SELECT user_id, variant_stack_id, at FROM stack_matches WHERE stack_id = ? ORDER BY at DESC LIMIT 50")
    .all(stackId) as Array<{ user_id: string; variant_stack_id: string | null; at: string }>;
}

export function matchStack(stackId: string, slug: string, userId: string): boolean {
  const s = getStack(stackId);
  if (!s || s.visibility !== "public") return false;
  const items = stackItems(stackId);
  for (const it of items) {
    db.prepare(
      `INSERT INTO stack_stones (stack_id, slug, user_id, note) VALUES (?, ?, ?, 'matched this stack')
       ON CONFLICT (stack_id, slug, user_id) DO NOTHING`
    ).run(stackId, it.slug, userId);
  }
  db.prepare(
    `INSERT INTO stack_matches (stack_id, user_id) VALUES (?, ?)
     ON CONFLICT (stack_id, user_id) DO UPDATE SET at = datetime('now')`
  ).run(stackId, userId);
  return true;
}

// variant = fork the stack with one item swapped (the refinement flow)
export function forkVariant(stackId: string, userId: string, swapOut: string, swapIn: string): Stack | null {
  const s = getStack(stackId);
  if (!s || s.visibility !== "public") return null;
  if (!db.prepare("SELECT 1 FROM stack_items WHERE stack_id = ? AND slug = ?").get(stackId, swapOut)) return null;
  const items = stackItems(stackId).map(i => i.slug);
  const next = items.map(x => (x === swapOut ? swapIn : x));
  const created = createStack(userId, `${s.title} (variant)`, `variant of ${s.slug}: swapped ${swapOut} -> ${swapIn}`, next);
  db.prepare("INSERT OR IGNORE INTO stack_matches (stack_id, user_id, variant_stack_id) VALUES (?, ?, ?)")
    .run(stackId, userId, created.id);
  logStackEvent("variant_forked", created.id, s.slug);
  return created;
}

export function addStackNote(stackId: string, userId: string, body: string): boolean {
  if ((body ?? "").trim().length < 3) return false;
  db.prepare("INSERT INTO stack_notes (id, stack_id, user_id, body) VALUES (?, ?, ?, ?)")
    .run(uid("sn_"), stackId, userId, body.slice(0, 1000));
  return true;
}

export function stackNotes(stackId: string): Array<{ user_id: string; body: string; at: string }> {
  return db.prepare("SELECT user_id, body, at FROM stack_notes WHERE stack_id = ? ORDER BY at DESC LIMIT 50")
    .all(stackId) as Array<{ user_id: string; body: string; at: string }>;
}

// GUI 12/18 — /stacks playlist page (Gui's redesign): stacks ARE the rows.
// A stack card = the playlist itself: title/claim as the headline ("the text
// instead of just the category"), N tools, item thumbs, stone stake, runners.
// Modular law kept: reads only; slices never write into curated_*.
export type StackCard = Stack & {
  items: number;
  stones: number;
  runners: number;
  thumbs: Array<{ slug: string; name: string }>;
};

const CARD_SELECT = `s.id, s.owner_id, s.slug, s.title, s.claim, s.visibility,
  (SELECT COUNT(*) FROM stack_items i WHERE i.stack_id = s.id) AS items,
  (SELECT COUNT(*) FROM stack_stones st WHERE st.stack_id = s.id) AS stones,
  (SELECT COUNT(*) FROM stack_matches m WHERE m.stack_id = s.id) AS runners`;

function cardOf(row: Stack & { items: number; stones: number; runners: number }): StackCard {
  const thumbRows = db
    .prepare(
      `SELECT s.slug, COALESCE((SELECT name FROM projects p WHERE p.slug = s.slug), s.slug) AS name
       FROM stack_items s WHERE s.stack_id = ? ORDER BY s.pos LIMIT 3`
    )
    .all(row.id) as Array<{ slug: string; name: string }>;
  // better-sqlite3 rows are null-prototype objects — clone into plain objects
  // before they cross the server→client boundary.
  return { ...row, thumbs: thumbRows.map(t => ({ slug: String(t.slug), name: String(t.name) })) };
}

function sliceCards(tailSql: string, limit: number, params: Array<string | number> = []): StackCard[] {
  const rows = db
    .prepare(`SELECT ${CARD_SELECT} FROM stacks s WHERE s.visibility = 'public' ${tailSql} LIMIT ?`)
    .all(...params, limit) as Array<Stack & { items: number; stones: number; runners: number }>;
  return rows.map(cardOf);
}

export function stackBrowse(): {
  featured: StackCard[];
  stoned: StackCard[];
  fresh: StackCard[];
  big: StackCard[];
} {
  return {
    featured: sliceCards(`AND s.featured = 1 ORDER BY s.updated DESC`, 6),
    stoned: sliceCards(`ORDER BY stones DESC, s.updated DESC`, 24),
    fresh: sliceCards(`ORDER BY s.at DESC`, 24),
    big: sliceCards(`ORDER BY items DESC, s.updated DESC`, 24),
  };
}

export function searchStacks(q: string, limit = 12): StackCard[] {
  const like = `%${q.trim()}%`;
  if (q.trim().length < 2) return [];
  // SQLite LIKE is case-insensitive for ASCII — the SQL already filtered.
  return sliceCards(
    `AND (s.title LIKE ? OR s.claim LIKE ?) ORDER BY stones DESC, s.updated DESC`,
    limit,
    [like, like]
  );
}
