// SQLite access for Compute Fund.
// node:sqlite keeps this dependency-free; WAL keeps reads cheap while receipts append.
import { DatabaseSync } from "node:sqlite";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { engineMapSnapshotRef } from "./engine-map"; // CF-S49: the claim/close engine-map stamp (ONE SOURCE)
// CF-S77: the notification emission law (ONE SOURCE write points). The cycle
// (notifications.ts imports ./db back) is deliberate and safe: BOTH sides use
// the other's exports at CALL time only, never at module-init (the db proxy
// is lazy by construction). Fail-safe: every emit* swallows its own errors.
import { emitMilestoneTransition, emitReceipt, emitFunding } from "./notifications";

const DB_PATH = process.env.CF_DB_PATH || join(process.cwd(), "compute-fund.db");
// Lazy init: route modules import this at build time; the database must not open
// (or create files) during prerender. First real query opens it.
let _db: DatabaseSync | null = null;
export function getDb(): DatabaseSync {
  if (!_db) {
    _db = new DatabaseSync(DB_PATH);
    _db.exec(readFileSync(join(process.cwd(), "lib", "schema.sql"), "utf8"));
    // Schema drift repair for databases created before the auth port: the
    // lazy initializer is the ONLY safe place for DDL (never at import time).
    const conn = _db;
    const addCol = (table: string, col: string, ddl: string) => {
      const c2 = conn.prepare(`PRAGMA table_info(${table})`).all() as Array<{ name: string }>;
      if (!c2.some((c) => c.name === col)) {
        try {
          conn.exec(`ALTER TABLE ${table} ADD COLUMN ${ddl}`);
        } catch (e) {
          // Concurrent-process race (parallel build workers): another process
          // may have added the column between our check and our ALTER.
          // Tolerance law (recorded 12/28, CF-S77 build gate): the race has
          // TWO symptom variants - 'duplicate column name' AND 'SQL logic
          // error' (errcode 1) when concurrent DDL lands mid-ALTER. The
          // column-existence re-check covers the whole class: column present
          // now => another worker added it => tolerate; absent => REAL error
          // => throw. (The supabase ALTER below used to sit OUTSIDE this
          // tolerance - same race, no catch - now folded in.)
          const msg = String((e as Error)?.message ?? e);
          if (/duplicate column name/i.test(msg)) return;
          const c3 = conn.prepare(`PRAGMA table_info(${table})`).all() as Array<{ name: string }>;
          if (c3.some((c) => c.name === col)) return;
          throw e;
        }
      }
    };
    addCol("users", "supabase_user_id", "supabase_user_id TEXT");
    // D3 create-flow schema drift: draft state, uploads, repo/links, orgs.
    // (schema.sql runs first above, so the `orgs` CREATE TABLE IF NOT EXISTS lands here.)
    addCol("projects", "status", "status TEXT DEFAULT 'active'"); // active | draft
    addCol("projects", "logo_path", "logo_path TEXT");
    addCol("projects", "repo_url", "repo_url TEXT");
    addCol("projects", "links", "links TEXT"); // JSON array [{label,url}]
    addCol("projects", "owner_org_id", "owner_org_id TEXT REFERENCES orgs(id)");
    addCol("projects", "story", "story TEXT"); // creator long-form: what/why
    addCol("projects", "roadmap", "roadmap TEXT"); // creator long-form: build plan milestones
    // CF-S51 (blueprint): page media - gallery images (JSON [{path,caption}],
    // upload-rail paths, cap 12) + video embeds (JSON [{url,title,provenance}],
    // whitelist-validated at write + re-filtered at serve; lib/oembed.ts).
    addCol("projects", "gallery", "gallery TEXT");
    addCol("projects", "video_embeds", "video_embeds TEXT");
    // CF-S50 (blueprint owner fields): the hero image (page face). The upload
    // rail already accepted kind=hero and returned /u/ paths - the COLUMN was
    // the gap. The other owner fields map onto existing columns (the claim
    // note's field mapping of record): description -> story, thumbnail
    // (discover face) -> logo_path, one-liner -> one_liner, links -> links.
    addCol("projects", "hero_path", "hero_path TEXT");
    addCol("users", "avatar_path", "avatar_path TEXT");
    addCol("users", "bio", "bio TEXT");
    // D2 claim-flow: unclaimed research-imported stubs. Existing projects default
    // to claimed=1 (true — they were created by their owners); only seeded stubs
    // carry claimed=0 until a maintainer claims (claim moves REAL ownership).
    addCol("projects", "claimed", "claimed INTEGER NOT NULL DEFAULT 1");
    // D-TAKEDOWN (ROADMAP 11/6 import-law addendum): platform takedown HIDES an
    // unclaimed import within 48h pending license check. Toggle law (DATA-WEALTH
    // §12): the page is hidden, receipt provenance is NEVER deleted — the
    // takedown itself is an insert-only receipts row referenced by hidden_receipt_id.
    addCol("projects", "hidden_at", "hidden_at TEXT");
    addCol("projects", "hidden_by", "hidden_by TEXT");
    addCol("projects", "hidden_report_id", "hidden_report_id TEXT");
    addCol("projects", "hidden_receipt_id", "hidden_receipt_id TEXT");
    // orgs table: existing DBs opened before the D3 schema landed need the table
    // even when a schema.exec already ran in this process — CREATE IF NOT EXISTS
    // is idempotent and matches schema.sql verbatim.

    try { _db.exec(`ALTER TABLE users ADD COLUMN github_handle TEXT`); } catch {}
    _db.exec(`CREATE TABLE IF NOT EXISTS orgs (
      id TEXT PRIMARY KEY, slug TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
      owner_id TEXT NOT NULL REFERENCES users(id), avatar_path TEXT, bio TEXT,
      created_at TEXT NOT NULL DEFAULT (datetime('now')))`);
    // (schema.sql above now carries events/follows + their indexes — the
    // schema.exec line applied them to every existing DB on this first open.)
    // D5 discovery-engine schema drift: staff-pick flag (Gui-owned, see
    // setStaffPick below), category (powers affinity(); backfilled below by a
    // NAIVE keyword pass, commented v1 heuristic), and a created_at guard for
    // hypothetical projects whose row predates the column (schema.sql has
    // carried created_at since Sprint-001, so this is dead code in practice).
    addCol("projects", "staff_pick", "staff_pick INTEGER NOT NULL DEFAULT 0");
    addCol("projects", "category", "category TEXT");
    // Header pass v2 (Gui-approved layered rail): projects.subcategory TEXT —
    // nullable, NO default (an unclassifiable sub is an honest NULL, the rail
    // renders a real 0 for that bin, never a guessed number). Same ALTER-able
    // drift pattern as the D5 category column above.
    addCol("projects", "subcategory", "subcategory TEXT");
    // Platform filters (Gui, 2026-11-08): platforms = CSV ("windows,mac,linux")
    // — NULL/empty = honestly unclaimed (never guessed). Filter-only, never a
    // category (Gui's own call).
    addCol("projects", "platforms", "platforms TEXT");
    // CFR v0 sub-scores (seed frozen at import; community/receipts internal-only).
    addCol("projects", "cfr_seed", "cfr_seed REAL");
    addCol("projects", "cfr_community", "cfr_community REAL");
    addCol("projects", "cfr_receipts", "cfr_receipts REAL");
    addCol("projects", "cfr_at", "cfr_at TEXT");
    addCol("users", "prefs", "prefs TEXT");
    // CF-S13 step 2 drift: receipts.agent_token_id (which agent token made an
    // agent-protocol write; NULL = human/system path). addCol pattern, same as above.
    addCol("receipts", "agent_token_id", "agent_token_id TEXT");
    // CF-S24 drift: receipts.milestone_id (milestone-bound spend ledger; NULL =
    // not milestone-bound - platform ops, human/system paths). Set at write time,
    // append-only: pre-existing rows stay NULL forever - no backfill, no rewrite.
    addCol("receipts", "milestone_id", "milestone_id TEXT");
    // CF-S41 drift: donations.sponsor_id (the attributed-sponsorship carrier;
    // NULL = not an attributed sponsorship). Set at write time, append-only:
    // pre-existing rows stay NULL forever - no backfill, no rewrite (the CF-S24
    // milestone_id precedent). The webhook's demo flip never touches it.
    addCol("donations", "sponsor_id", "sponsor_id TEXT");
    // CF-S13 step 2 drift: events.kind extends to 'milestone' (spec section 5:
    // every agent write = a receipts row + an events row). SQLite cannot ALTER a
    // CHECK constraint, so pre-step-2 databases get a GUARDED, transactional
    // table rebuild: rows copied VERBATIM (orphans included - history is never
    // silently dropped), the sqlite_master text is the version marker (the
    // rebuild runs exactly once, forever). The rebuilt table carries NO FK
    // clause on project_id: PRAGMA foreign_keys is a no-op inside a transaction,
    // so a table with the clause could not receive rows whose project_id points
    // at a deleted project - and the working DB has real orphan rows (seen in
    // the sandbox corpus; the FK was per-connection decoration, Python seeders
    // bypass it, and this fire-and-forget stream never relied on it). schema.sql
    // carries the same clause-free shape so fresh and migrated DBs converge.
    // D5 ranking is untouched: the velocity rollups weight fund/follow/view
    // only (CASE ... ELSE 0), so 'milestone' events are inert for discovery.
    // CONCURRENCY: parallel build workers (and any other process sharing the
    // file) open the DB at the same moment. BEGIN IMMEDIATE takes the write
    // lock up front (busy_timeout makes it wait, not fail); under the lock the
    // marker is RE-CHECKED - if another process finished the rebuild while we
    // waited, we roll back and skip. A SQLITE_BUSY that survives the timeout
    // retries a few times, then throws.
    const evSqlRow = _db.prepare("SELECT sql FROM sqlite_master WHERE type='table' AND name='events'").get() as { sql?: string } | undefined;
    const evSql = evSqlRow?.sql ?? "";
    if (evSql && !evSql.includes("'milestone'")) {
      const isBusy = (e: unknown) =>
        (e as { errcode?: number })?.errcode === 5 || /database is locked/i.test(String((e as Error)?.message ?? e));
      for (let attempt = 0; attempt < 3; attempt++) {
        _db.exec("BEGIN IMMEDIATE");
        try {
          const again = _db.prepare("SELECT sql FROM sqlite_master WHERE type='table' AND name='events'").get() as { sql?: string } | undefined;
          if ((again?.sql ?? "").includes("'milestone'")) {
            _db.exec("ROLLBACK"); // another process won the race; the rebuild is done
            break;
          }
          _db.exec(`DROP TABLE IF EXISTS events_cf_s13`);
          _db.exec(`CREATE TABLE events_cf_s13 (
            id TEXT PRIMARY KEY, at TEXT NOT NULL,
            kind TEXT NOT NULL CHECK(kind IN ('view','fund','follow','claim','milestone')),
            project_id TEXT, user_id TEXT, ref_id TEXT)`);
          _db.exec(`INSERT INTO events_cf_s13 (id, at, kind, project_id, user_id)
                    SELECT id, at, kind, project_id, user_id FROM events`);
          _db.exec("DROP TABLE events");
          _db.exec("ALTER TABLE events_cf_s13 RENAME TO events");
          _db.exec("CREATE INDEX IF NOT EXISTS idx_events_project ON events(project_id, at)");
          _db.exec("CREATE INDEX IF NOT EXISTS idx_events_user ON events(user_id, at)");
          _db.exec("COMMIT");
          break;
        } catch (e) {
          try { _db.exec("ROLLBACK"); } catch { /* transaction already gone */ }
          if (isBusy(e) && attempt < 2) continue;
          throw e;
        }
      }
    }
    // Content-policy acceptance audit (append-only; the /start gate POSTs here).
    _db.exec(`CREATE TABLE IF NOT EXISTS policy_acks (
      id TEXT PRIMARY KEY, user_id TEXT NOT NULL, version TEXT NOT NULL,
      at TEXT NOT NULL DEFAULT (datetime('now')))`);
    // Data-consent acceptance audit (append-only; the /account consent gate POSTs here).
    _db.exec(`CREATE TABLE IF NOT EXISTS privacy_acks (
      id TEXT PRIMARY KEY, user_id TEXT NOT NULL, version TEXT NOT NULL,
      at TEXT NOT NULL DEFAULT (datetime('now')))`)
    // Inbox: bugs, feature requests, takedowns, contact (the /report page writes here).
    _db.exec(`CREATE TABLE IF NOT EXISTS reports (
      id TEXT PRIMARY KEY, kind TEXT NOT NULL, subject TEXT NOT NULL,
      body TEXT NOT NULL, email TEXT, user_id TEXT, url TEXT,
      status TEXT NOT NULL DEFAULT 'new', at TEXT NOT NULL DEFAULT (datetime('now')))`);
    // platform inbox: which project a report is about (takedown requests carry it).
    // ORDER LAW (recorded 12/28, CF-S77 build gate): this addCol rides AFTER the
    // CREATE above - schema.sql does NOT carry the reports table, so at the old
    // position (before this CREATE) a FRESH database died with "no such table:
    // reports" on the very first getDb() (deterministic, not a race). Tables
    // created inside this block must have their drift addCols below their CREATE.
    addCol("reports", "project_id", "project_id TEXT");
    // CF-S28 step 4 drift: milestone_transitions.transition CHECK extends to
    // 'cancelled' (the owner-cancel mechanic - V3-17 'only owners cancel' +
    // cancel-never-delete: the reason rides as DATA on the transition row
    // that ended the station). SQLite cannot ALTER a CHECK constraint, so
    // pre-step-4 databases get the SAME guarded transactional rebuild as the
    // events CHECK above: rows copied VERBATIM (history is never silently
    // dropped), the sqlite_master text is the version marker (the rebuild
    // runs exactly once, forever). FK clauses are per-connection decoration
    // (no PRAGMA foreign_keys anywhere in this file), so the verbatim copy
    // never trips them. The reason column rides the new table shape; the
    // addCol below covers the race where a parallel process added it first.
    const mtSqlRow = _db.prepare("SELECT sql FROM sqlite_master WHERE type='table' AND name='milestone_transitions'").get() as { sql?: string } | undefined;
    const mtSql = mtSqlRow?.sql ?? "";
    if (mtSql && !mtSql.includes("'cancelled'")) {
      const isBusy = (e: unknown) =>
        (e as { errcode?: number })?.errcode === 5 || /database is locked/i.test(String((e as Error)?.message ?? e));
      for (let attempt = 0; attempt < 3; attempt++) {
        _db.exec("BEGIN IMMEDIATE");
        try {
          const again = _db.prepare("SELECT sql FROM sqlite_master WHERE type='table' AND name='milestone_transitions'").get() as { sql?: string } | undefined;
          if ((again?.sql ?? "").includes("'cancelled'")) {
            _db.exec("ROLLBACK"); // another process won the race; the rebuild is done
            break;
          }
          _db.exec(`DROP TABLE IF EXISTS milestone_transitions_cf_s28`);
          _db.exec(`CREATE TABLE milestone_transitions_cf_s28 (
            id TEXT PRIMARY KEY,
            milestone_id TEXT NOT NULL REFERENCES milestones(id),
            project_id TEXT NOT NULL REFERENCES projects(id),
            transition TEXT NOT NULL CHECK(transition IN ('proposed','claimed','closed','noted','cancelled')),
            from_state TEXT, to_state TEXT NOT NULL,
            agent_token_id TEXT, author_user_id TEXT, author_agent_name TEXT,
            proof_url TEXT, work_notes TEXT, outputs TEXT, note TEXT, outcome TEXT,
            reason TEXT, ts TEXT NOT NULL)`);
          _db.exec(`INSERT INTO milestone_transitions_cf_s28
            (id, milestone_id, project_id, transition, from_state, to_state,
             agent_token_id, author_user_id, author_agent_name,
             proof_url, work_notes, outputs, note, outcome, ts)
            SELECT id, milestone_id, project_id, transition, from_state, to_state,
             agent_token_id, author_user_id, author_agent_name,
             proof_url, work_notes, outputs, note, outcome, ts
            FROM milestone_transitions`);
          _db.exec("DROP TABLE milestone_transitions");
          _db.exec("ALTER TABLE milestone_transitions_cf_s28 RENAME TO milestone_transitions");
          _db.exec("CREATE INDEX IF NOT EXISTS idx_milestone_transitions_ms ON milestone_transitions(milestone_id, ts)");
          _db.exec("CREATE INDEX IF NOT EXISTS idx_milestone_transitions_project ON milestone_transitions(project_id, ts)");
          _db.exec("COMMIT");
          break;
        } catch (e) {
          try { _db.exec("ROLLBACK"); } catch { /* transaction already gone */ }
          if (isBusy(e) && attempt < 2) continue;
          throw e;
        }
      }
    }
    // CF-S28 step 4: the owner's cancel reason (the addCol pattern - race
    // tolerant; pre-existing rows stay NULL forever, no backfill).
    addCol("milestone_transitions", "reason", "reason TEXT");
    // CF-S23 (V3-15): the actor pairing - same addCol pattern (pre-existing
    // rows stay NULL forever; the read law DERIVES the pairing for them).
    addCol("milestone_transitions", "actor_type", "actor_type TEXT");
    addCol("milestone_transitions", "actor_ref", "actor_ref TEXT");
    // CF-S49: the engine-map snapshot stamp (claim/close evidence - 'the graph
    // as the engine stood'). Same addCol pattern: pre-existing rows stay NULL
    // forever (the drift law); the write law stamps claimed/closed only.
    addCol("milestone_transitions", "engine_map_snapshot", "engine_map_snapshot TEXT");
    // CF-S22 (adversarial pass): DB-LEVEL APPEND-ONLY LAW on the spine. The
    // helper-level law (zero UPDATE/DELETE on receipts/milestone_transitions/
    // milestones in app code - the grep of record) is upgraded to DB-level
    // refusal: BEFORE UPDATE / BEFORE DELETE triggers RAISE(ABORT) on all
    // three spine tables, so ANY connection - app code, raw SQL, a bug in a
    // future path - cannot mutate or delete a spine row. Idempotent (IF NOT
    // EXISTS), created on every init AFTER the guarded rebuilds (a rebuild
    // DROPs the old table and its triggers with it; this block re-creates
    // them on the final shape). Placement law (claim note of record): NOT
    // schema.sql - the harness seeds execute schema.sql directly PRE-server
    // and delete fixture rows (the idempotent-seed pattern); the app's own
    // bootstrap is the enforcement surface.
    for (const t of ["receipts", "milestone_transitions", "milestones"]) {
      _db.exec(`CREATE TRIGGER IF NOT EXISTS trg_${t}_no_update
        BEFORE UPDATE ON ${t}
        BEGIN
          SELECT RAISE(ABORT, '${t} are append-only: UPDATE refused (CF-S22 DB-level law)');
        END`);
      _db.exec(`CREATE TRIGGER IF NOT EXISTS trg_${t}_no_delete
        BEFORE DELETE ON ${t}
        BEGIN
          SELECT RAISE(ABORT, '${t} are append-only: DELETE refused (CF-S22 DB-level law)');
        END`);
    }
    const projCols = conn.prepare("PRAGMA table_info(projects)").all() as Array<{ name: string }>;
    if (!projCols.some((c) => c.name === "created_at")) {
      // backfill = slug timestamp: created_at takes the slug itself as a stable,
      // sortable-from-the-row string (no invented dates). Ordering-only fidelity.
      conn.exec(`ALTER TABLE projects ADD COLUMN created_at TEXT NOT NULL DEFAULT ''`);
      conn.exec(`UPDATE projects SET created_at = 'slug:' || slug WHERE created_at = ''`);
    }
    backfillCategories(conn);
    backfillSubcategories(conn);
  }
  return _db;
}

// -- D5 categories (projects.category TEXT) -----------------------------------
// v1 HEURISTIC, deliberately naive and commented as such: classify a project
// into one of the cfqDomains (the homepage category strip in lib/data.ts:
// decision-models / research / video / infrastructure / wellness / tools) from
// keyword hits on the question + one_liner. Affinity joins on this column;
// when projects carry real category data someday, this pass retires.
const CATEGORY_KEYWORDS: Array<[string, string[]]> = [
  ["decision-models", ["decision", "router", "routing", "vote", "voting", "governance", "policy", "forecast", "jev", "classifier"]],
  ["research", ["research", "study", "benchmark", "analysis", "science", "falsif", "corpus", "evaluation", "dataset", "paper", "reproduc"]],
  ["video", ["video", "film", "documentary", "animation", "youtube", "thumbnail", "render", "caption"]],
  ["infrastructure", ["infrastructure", "infra", "agent", "gateway", "api", "library", "framework", "protocol", "compute", "llm", "open-source", "tooling"]],
  ["wellness", ["wellness", "health", "sleep", "fitness", "nutrition", "wellbeing"]],
  ["tools", ["tool ", "utility", "plugin", "extension", "editor", "app"]],
];
export function guessCategory(question: string | null, oneLiner: string | null): string | null {
  const hay = `${question ?? ""} ${oneLiner ?? ""}`.toLowerCase();
  for (const [cat, words] of CATEGORY_KEYWORDS) {
    if (words.some((w) => hay.includes(w))) return cat;
  }
  return null; // unclassified is honest: affinity just skips the category lift
}
function backfillCategories(conn: DatabaseSync) {
  const rows = conn.prepare(`SELECT id, question, one_liner FROM projects WHERE category IS NULL`).all() as
    Array<{ id: string; question: string; one_liner: string }>;
  for (const r of rows) {
    const cat = guessCategory(r.question, r.one_liner);
    if (cat) conn.prepare(`UPDATE projects SET category = ? WHERE id = ? AND category IS NULL`).run(cat, r.id);
  }
}

// -- header pass v2: projects.subcategory (lib/categories taxonomy) -----------
// Same commented v1-heuristic law as the category fill above: guess the SUB
// from question + one_liner keywords, constrained to the row's (already
// guessed) category. Deliberately naive; NULL stays "unclassified" — the
// drawer renders a real 0 for that bin. Idempotent: only fills NULLs, so the
// lazy init can re-run it on every open without rewriting curated rows.
// Keys are normCat()-forms of the taxonomy tops (the v1 category fill stores
// "decision-models" with a dash; the taxonomy says "decision models").
const SUBCATEGORY_KEYWORDS: Record<string, Array<[string, string[]]>> = {
  gaming: [
    ["decomp & preservation", ["decomp", "disassembl", "preserv"]],
    ["recomp ports", ["recomp", " ports"]],
    ["mod loaders", ["mod loader", "modload", " mod "]],
    ["retro tooling", ["retro", "emulat"]],
  ],
  modding: [
    ["trainers & overlays", ["trainer", "overlay", "cheat"]],
    ["asset extractors", ["asset", "extract", "unpack"]],
    ["scripting/patching", ["script", "patch"]],
    ["community maps", ["map ", "level editor", "custom level"]],
  ],
  video: [
    ["captions & transcription", ["caption", "transcri", "subtitle"]],
    ["upscaling & restoration", ["upscale", "upscal", "restor", "remaster", "denois"]],
    ["editing & tooling", ["edit", "pipeline", "composit", "tooling"]],
    ["creation", ["creat", "film", "record", "shoot"]],
  ],
  infrastructure: [
    ["inference serving", ["serving", "infer"]],
    ["GPU scheduling", ["gpu", "schedul", "fleet", "queue"]],
    ["storage & caching", ["storage", "caching", "cache"]],
    ["network proxies", ["proxy", "gateway", "load balan"]],
  ],
  "decision models": [
    ["routers", ["router", "routing", "route", "decision", "policy"]],
    ["evaluation harnesses", ["eval", "harness", "bench"]],
    ["guardrails", ["guardrail", "safety", "moderation", "red-team", "redteam"]],
  ],
  research: [
    ["benchmarks", ["bench", "golden set", "eval"]],
    ["corpora & datasets", ["corpus", "dataset", "corpora"]],
    ["replication", ["replic", "reproduc", "re-ru"]],
    ["papers-to-code", ["paper", "arxiv"]],
  ],
  wellness: [
    ["focus & habits", ["focus", "habit", "pomodoro"]],
    ["tracking", ["track", "metric"]],
    ["sound & sleep", ["sleep", "sound", "noise", "audi"]],
  ],
  tools: [
    ["agent skills", ["skill"]],
    ["CLIs & automation", ["cli", "automation", "automate"]],
    ["scrapers", ["scrap", "crawl", "spider"]],
    ["design", ["design", "figma", "typography", "logo"]],
  ],
};
export function guessSubcategory(
  category: string | null,
  question: string | null,
  oneLiner: string | null
): string | null {
  const subs = SUBCATEGORY_KEYWORDS[String(category ?? "").toLowerCase().trim().replace(/[^a-z0-9]+/g, " ").trim()];
  if (!subs) return null; // unknown top -> no sub guess (honest NULL)
  const hay = `${question ?? ""} ${oneLiner ?? ""}`.toLowerCase();
  for (const [sub, words] of subs) {
    if (words.some((w) => hay.includes(w))) return sub; // first hit wins, v1 law
  }
  return null;
}
function backfillSubcategories(conn: DatabaseSync) {
  const rows = conn
    .prepare(`SELECT id, category, question, one_liner FROM projects WHERE subcategory IS NULL AND category IS NOT NULL`)
    .all() as Array<{ id: string; category: string; question: string; one_liner: string }>;
  for (const r of rows) {
    const sub = guessSubcategory(r.category, r.question, r.one_liner);
    if (sub) conn.prepare(`UPDATE projects SET subcategory = ? WHERE id = ? AND subcategory IS NULL`).run(sub, r.id);
  }
}

// Staff picks: the flag is Gui-owned (a human curation, never computed). Set it
// via plain SQL (UPDATE projects SET staff_pick = 1 WHERE slug = '…') or this
// helper; the flag is 0 everywhere until he names picks — no default picks.
export function setStaffPick(slug: string, pick: number) {
  db.prepare(`UPDATE projects SET staff_pick = ? WHERE slug = ?`).run(pick ? 1 : 0, slug);
}
// Convenience proxy so callers can keep using `db.prepare(...)`.
export const db = new Proxy({} as DatabaseSync, {
  get(_t, prop) {
    const d = getDb() as unknown as Record<string | symbol, unknown>;
    const v = d[prop];
    return typeof v === "function" ? (v as (...a: unknown[]) => unknown).bind(d) : v;
  },
});

export function newId(prefix: string): string {
  return `${prefix}_${crypto.randomUUID().replace(/-/g, "").slice(0, 20)}`;
}

// -- users -------------------------------------------------------------------
export function findUserByEmail(email: string) {
  return db.prepare("SELECT * FROM users WHERE email = ?").get(email.toLowerCase());
}
export function findUserById(id: string) {
  return db.prepare("SELECT id, email, display_name, role, created_at, avatar_path, bio FROM users WHERE id = ?").get(id);
}
export function createUser(email: string, pwHash: string, displayName: string) {
  const id = newId("usr");
  db.prepare("INSERT INTO users (id, email, pw_hash, display_name) VALUES (?, ?, ?, ?)")
    .run(id, email.toLowerCase(), pwHash, displayName);
  return findUserById(id);
}


// -- supabase identity join (the auth port; SQLite stays the ledger) -----------
// The Supabase cloud profile is the front door; this row is the local ledger
// identity. pw_hash stays blank for OAuth-only users (not null: the column is
// NOT NULL — the sentinel means "no local password set").
export function ensureUserByEmail(email: string, displayName: string, supabaseUserId: string) {
  const em = email.toLowerCase();
  const existing = db.prepare("SELECT * FROM users WHERE email = ?").get(em) as
    { id: string; supabase_user_id?: string | null } | undefined;
  if (existing) {
    if (!existing.supabase_user_id) {
      db.prepare("UPDATE users SET supabase_user_id = ? WHERE id = ?").run(supabaseUserId, existing.id);
      return db.prepare("SELECT id, email, display_name FROM users WHERE id = ?").get(existing.id);
    }
    return existing;
  }
  const id = newId("usr");
  db.prepare("INSERT INTO users (id, email, pw_hash, display_name, supabase_user_id) VALUES (?, ?, ?, ?, ?)")
    .run(id, em, "oauth-no-local-password", displayName || "patron", supabaseUserId);
  return db.prepare("SELECT id, email, display_name FROM users WHERE id = ?").get(id);
}

// -- projects ----------------------------------------------------------------
export function insertProject(p: Record<string, unknown>) {
  db.prepare(`INSERT INTO projects
    (id, cfq_id, owner_id, slug, name, one_liner, question, data_inputs, method,
     deliverable, done_criteria, falsified_by, review_process, budget_credits,
     deadline, assumptions, status, logo_path, repo_url, links, owner_org_id,
      story, roadmap)
     VALUES (@id, @cfq_id, @owner_id, @slug, @name, @one_liner, @question, @data_inputs,
      @method, @deliverable, @done_criteria, @falsified_by, @review_process,
      @budget_credits, @deadline, @assumptions, @status, @logo_path, @repo_url,
      @links, @owner_org_id, @story, @roadmap)`).run({
     status: "active", logo_path: null, repo_url: null, links: null, owner_org_id: null,
     story: null, roadmap: null,
     ...p,
     } as never);
  // category: never left NULL when the naive heuristic can name it (affinity
  // joins on this column; an explicit override wins). Same insert-time law for
  // subcategory (header pass v2) — the guess is constrained to the row's
  // category, so NULL category rows keep an honest NULL sub.
  if (!p.category) {
    db.prepare(`UPDATE projects SET category = ? WHERE id = ? AND category IS NULL`).run(
      guessCategory(p.question as string | null, p.one_liner as string | null),
      String(p.id ?? ""),
    );
  }
  if (!p.subcategory) {
    // The sub guess is constrained to the row's EFFECTIVE category (an explicit
    // p.category, or the one the block above just guessed) — read it back.
    const rowCat = db.prepare(`SELECT category, subcategory FROM projects WHERE id = ?`).get(String(p.id ?? "")) as
      { category: string | null; subcategory?: string | null } | undefined;
    if (rowCat && rowCat.subcategory == null) {
      db.prepare(`UPDATE projects SET subcategory = ? WHERE id = ? AND subcategory IS NULL`).run(
        guessSubcategory(rowCat.category, p.question as string | null, p.one_liner as string | null),
        String(p.id ?? ""),
      );
    }
  }
}
export function nextCfqId(): string {
  const year = new Date().getFullYear();
  // MAX(numeric)+1, NOT COUNT(*)+1: row deletions (dup scrubs) shrink COUNT()
  // and a count-based id collides with an already-issued one (UNIQUE burn).
  const existing = db.prepare("SELECT cfq_id AS c FROM projects").all() as Array<{ c: string|number}>;
  let mx = 0;
  for (const r of existing) {
    const m = String(r.c ?? "").match(/-(\d+)$/);
    if (m) { const n = parseInt(m[1], 10); if (n > mx) mx = n; }
  }
  return `CFQ-${year}-${String(mx + 1).padStart(3, "0")}`;
}

// -- orgs (MVP create-flow; TRANSFERABLE law: owner may move projects) ---------
export function insertOrg(o: Record<string, unknown>) {
  db.prepare("INSERT INTO orgs (id, slug, name, owner_id, avatar_path, bio) VALUES (@id, @slug, @name, @owner_id, @avatar_path, @bio)").run(o as never);
}
export function orgsOwnedBy(userId: string) {
  return db.prepare("SELECT id, slug, name, avatar_path, bio FROM orgs WHERE owner_id = ? ORDER BY created_at").all(userId);
}
export function orgBySlug(slug: string) {
  return db.prepare("SELECT id, slug, name, avatar_path, bio, owner_id FROM orgs WHERE slug = ?").get(slug);
}
export function orgProjects(orgId: string) {
  return db.prepare("SELECT id, cfq_id, slug, name, one_liner, status FROM projects WHERE owner_org_id = ? AND status != 'draft' ORDER BY created_at DESC").all(orgId);
}
export function userBySlugForOrg(userId: string) { return orgsOwnedBy(userId); }
export function setOrgFields(orgId: string, fields: Record<string, unknown>) {
  const allowed = ["name", "avatar_path", "bio"];
  const sets: string[] = [];
  const vals: Record<string, unknown> = { id: orgId };
  for (const k of allowed) if (k in fields) { sets.push(`${k} = @${k}`); vals[k] = fields[k]; }
  if (!sets.length) return;
  db.prepare(`UPDATE orgs SET ${sets.join(", ")} WHERE id = @id`).run(vals as never);
}

// -- projects extend (draft/publish/transfer) ---------------------------------
export function projectBySlug(slug: string) {
  return db.prepare("SELECT * FROM projects WHERE slug = ?").get(slug);
}
export function setProjectStatus(id: string, status: string) {
  db.prepare("UPDATE projects SET status = ? WHERE id = ?").run(status, id);
}
export function setProjectOrg(id: string, orgId: string | null) {
  db.prepare("UPDATE projects SET owner_org_id = ? WHERE id = ?").run(orgId, id);
}
export function setProjectFields(id: string, fields: Record<string, unknown>) {
  const allowed = ["logo_path", "repo_url", "links", "one_liner", "story", "roadmap"];
  const sets: string[] = [];
  const vals: Record<string, unknown> = { id };
  for (const k of allowed) if (k in fields) { sets.push(`${k} = @${k}`); vals[k] = fields[k]; }
  if (!sets.length) return;
  db.prepare(`UPDATE projects SET ${sets.join(", ")} WHERE id = @id`).run(vals as never);
}
export function updateProfile(userId: string, fields: Record<string, unknown>) {
  const allowed = ["display_name", "avatar_path", "bio"];
  const sets: string[] = [];
  const vals: Record<string, unknown> = { id: userId };
  for (const k of allowed) if (k in fields) { sets.push(`${k} = @${k}`); vals[k] = fields[k]; }
  if (!sets.length) return;
  db.prepare(`UPDATE users SET ${sets.join(", ")} WHERE id = @id`).run(vals as never);
}

// -- donations ---------------------------------------------------------------
export function insertDonation(d: Record<string, unknown>) {
  // sponsor_id defaults to null: every pre-CF-S41 caller is untouched (the
  // insertReceipt default pattern). The checkout door passes it only when a
  // VALIDATED sponsor attribution resolved (an invalid binding never spends).
  db.prepare(`INSERT INTO donations (id, user_id, project_id, amount_cents, tier, demo, stripe_ref, sponsor_id)
    VALUES (@id, @user_id, @project_id, @amount_cents, @tier, @demo, @stripe_ref, @sponsor_id)`)
    .run({ sponsor_id: null, ...d } as never);
  // CF-S77 funding emission (ONE SOURCE law): the owner hears the donation.
  // Pending rows (demo: 2) do NOT notify here - unconfirmed money is not
  // news; the stripe webhook (demo 2 -> 0, webhook/stripe/route.ts) is the
  // confirmation point and emits there. Test-rail money (demo: 1) IS real at
  // insert ("demo money is real at this moment" - the checkout law).
  if (d.demo !== 2) {
    emitFunding({
      projectId: String(d.project_id ?? ""),
      donorId: (d.user_id as string | undefined) ?? null,
      amountCents: Number(d.amount_cents ?? 0),
    });
  }
}
export function sumFundedCents(projectId: string): number {
  const row = db.prepare("SELECT COALESCE(SUM(amount_cents),0) AS total FROM donations WHERE project_id = ? AND demo != 2")
    .get(projectId) as { total: number };
  return row.total;
}

// -- receipts (append-only) ----------------------------------------------------
export function insertReceipt(r: Record<string, unknown>) {
  // agent_token_id defaults to null: every pre-step-2 caller is untouched; the
  // agent verbs pass their token id (spec section 4: the audit line).
  // milestone_id defaults to null: CF-S24 - only milestone-bound writes pass it
  // (the agent verbs + the gateway's optional X-CF-Milestone binding).
  db.prepare(`INSERT INTO receipts
    (id, project_id, cfq_id, ts, model, kind, tokens_in, tokens_out, cost_usd, outcome, output_hash, api_key_id, agent_token_id, milestone_id)
    VALUES (@id, @project_id, @cfq_id, @ts, @model, @kind, @tokens_in, @tokens_out, @cost_usd, @outcome, @output_hash, @api_key_id, @agent_token_id, @milestone_id)`)
    .run({ agent_token_id: null, milestone_id: null, ...r } as never);
  // CF-S77 receipt emission (ONE SOURCE law): followers hear the spend.
  // Fail-safe by construction: emitReceipt swallows its own errors, so a
  // notification failure can never trip the claim/takedown revert laws that
  // wrap this insert (the receipt row is already committed when this runs).
  emitReceipt({
    projectId: String(r.project_id ?? ""),
    agentTokenId: (r.agent_token_id as string | undefined) ?? null,
    kind: String(r.kind ?? ""),
    costUsd: Number(r.cost_usd ?? 0),
  });
}
export function receiptsForProject(projectId: string) {
  return db.prepare("SELECT * FROM receipts WHERE project_id = ? ORDER BY ts DESC LIMIT 100").all(projectId);
}

// -- CF-S24: milestone-linked spend ledger -------------------------------------
// Rollup over the receipts spine: ONE row per milestone_id (NULL rows excluded -
// platform ops are not milestone spend). Runs = receipts bound to the milestone;
// cost totals are the platform's cost basis (receipts are infrastructure-
// generated - the receipts law). Read-only by construction: never writes.
export type MilestoneSpend = {
  milestone_id: string;
  runs: number;
  tokens_in: number;
  tokens_out: number;
  cost_total_usd: number;
  cost_per_run_usd: number;
  zero_cost_runs: number;  // cost_usd = 0 runs (the self-hosted/implied stamp is CF-S24 step 2)
  models: string[];
};
export function milestoneSpendRollup(projectId: string): MilestoneSpend[] {
  const rows = db.prepare(`SELECT milestone_id, COUNT(*) AS runs,
      COALESCE(SUM(tokens_in),0) AS tokens_in, COALESCE(SUM(tokens_out),0) AS tokens_out,
      COALESCE(SUM(cost_usd),0) AS cost_total_usd,
      SUM(CASE WHEN cost_usd = 0 THEN 1 ELSE 0 END) AS zero_cost_runs,
      GROUP_CONCAT(DISTINCT model) AS models
    FROM receipts WHERE project_id = ? AND milestone_id IS NOT NULL
    GROUP BY milestone_id ORDER BY MIN(ts)`).all(projectId) as Array<{
      milestone_id: string; runs: number; tokens_in: number; tokens_out: number;
      cost_total_usd: number; zero_cost_runs: number; models: string | null;
    }>;
  return rows.map(r => ({
    milestone_id: r.milestone_id,
    runs: r.runs,
    tokens_in: r.tokens_in,
    tokens_out: r.tokens_out,
    cost_total_usd: Number(r.cost_total_usd.toFixed(4)),
    cost_per_run_usd: r.runs > 0 ? Number((r.cost_total_usd / r.runs).toFixed(4)) : 0,
    zero_cost_runs: r.zero_cost_runs,
    models: r.models ? String(r.models).split(",") : [],
  }));
}

// Fund state per project (CF-S24 spec PART 2 item 3): the four honest numbers -
// given (donations, demo != 2), spent (receipts cost_usd sum - the platform's
// cost basis), held = given - spent, available = held. held == available TODAY
// because claims move no funds yet (the claim-valve regimes are Phase-4 work,
// CF-S13 step 2); the split exists so the panel stays honest when claims start
// locking credits. Never a market promise: no projection, no return.
export function projectFundState(projectId: string) {
  const givenRow = db.prepare("SELECT COALESCE(SUM(amount_cents),0)/100.0 AS usd FROM donations WHERE project_id = ? AND demo != 2")
    .get(projectId) as { usd: number };
  const spentRow = db.prepare("SELECT COALESCE(SUM(cost_usd),0) AS usd FROM receipts WHERE project_id = ?")
    .get(projectId) as { usd: number };
  const given = Number(givenRow.usd.toFixed(2));
  const spent = Number(spentRow.usd.toFixed(2));
  const held = Number((given - spent).toFixed(2));
  return { given, spent, held, available: held };
}

// -- CF-S24 step 2 (spec PART 2 item 4): zero-cost self-hosted token totals --
// cost_usd = 0 rows bound to a milestone = the self-hosted runs; the per-node
// profile (lib/node-cost) converts them to IMPLIED $/Mtok AT READ TIME. Never
// stored on the receipt, never cash, never in projectFundState's 'spent'.
export function zeroCostTokenTotals(projectId: string): Array<{ milestone_id: string; tokens: number; runs: number }> {
  return db.prepare(`SELECT milestone_id, COALESCE(SUM(tokens_in + tokens_out), 0) AS tokens, COUNT(*) AS runs
    FROM receipts WHERE project_id = ? AND milestone_id IS NOT NULL AND cost_usd = 0
    GROUP BY milestone_id`).all(projectId) as Array<{ milestone_id: string; tokens: number; runs: number }>;
}

// -- CF-S24 step 2 (spec PART 2 item 5): rolling anonymized cost medians -----
// The data product: medians of milestone cost per million tokens, per model
// and per category, over a rolling window. CASH-METERED runs only (cost > 0
// AND real tokens): self-hosted implied runs ride a different cost basis and
// are never mixed into the medians. D5 aggregates law: the output is
// aggregates only - no project identity, no user identity, ever.
export type CostAverageGroup = { key: string; runs: number; median_usd_per_mtok: number; median_cost_usd: number };
export type CostAverages = {
  window_days: number;
  runs: number;
  per_model: CostAverageGroup[];
  per_category: CostAverageGroup[];
  median_usd_per_mtok_all: number | null; // pooled, for the CFQ suggested budget
};

function median(xs: number[]): number {
  if (!xs.length) return 0;
  const s = [...xs].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

export function costAverages(windowDays: number): CostAverages {
  const days = Math.min(365, Math.max(1, Math.floor(windowDays)));
  const rows = db.prepare(`SELECT r.model, COALESCE(p.category, 'unclassified') AS category,
      r.cost_usd, (r.tokens_in + r.tokens_out) AS tokens
    FROM receipts r LEFT JOIN projects p ON p.id = r.project_id
    WHERE r.milestone_id IS NOT NULL AND r.cost_usd > 0 AND (r.tokens_in + r.tokens_out) > 0
      AND r.ts >= datetime('now', '-' || ? || ' days')`).all(days) as Array<
    { model: string; category: string | null; cost_usd: number; tokens: number }>;
  const groups = (keyOf: (r: { model: string; category: string | null }) => string): CostAverageGroup[] => {
    const by = new Map<string, { perMtok: number[]; cost: number[] }>();
    for (const r of rows) {
      const k = keyOf(r);
      let g = by.get(k);
      if (!g) { g = { perMtok: [], cost: [] }; by.set(k, g); }
      g.perMtok.push(r.cost_usd / (r.tokens / 1_000_000));
      g.cost.push(r.cost_usd);
    }
    return [...by.entries()]
      .map(([key, g]) => ({
        key,
        runs: g.perMtok.length,
        median_usd_per_mtok: Number(median(g.perMtok).toFixed(6)),
        median_cost_usd: Number(median(g.cost).toFixed(4)),
      }))
      .sort((a, b) => b.runs - a.runs || a.key.localeCompare(b.key));
  };
  const allPerMtok = rows.map(r => r.cost_usd / (r.tokens / 1_000_000));
  return {
    window_days: days,
    runs: rows.length,
    per_model: groups(r => r.model),
    per_category: groups(r => r.category || "unclassified"),
    median_usd_per_mtok_all: allPerMtok.length ? Number(median(allPerMtok).toFixed(6)) : null,
  };
}

// -- CF-S34 step 2 (Gui's row: 'Feeds the cost/time averages (CF-S24)'):
// rolling anonymized RUNTIME medians. The sample is ONE CLOSE CYCLE's wall
// clock (claim->close) from the transitions spine - ONE pairing law:
// closeCycleDurations, shared with milestoneRuntimeStamps, never a second
// implementation. The window filters on the CLOSE ts (a cycle COMPLETED
// inside the window; its claim may predate it - SQLite datetime string
// comparison, the same basis as costAverages above). Cycles without a claim,
// or with a malformed ts, contribute nothing (the stamps' honest law).
// D5 aggregates law: aggregates only - no project identity, no user identity,
// ever. METERED per-run durations do NOT exist yet (the gateway does not
// meter them yet - the row's conditional clause); this payload is wall clock
// only and says so. Honest absence: no closed cycles in the window =
// cycles 0, median null, per_category empty - never invented.
export type RuntimeAverageGroup = { key: string; cycles: number; median_runtime_seconds: number };
export type RuntimeAverages = {
  window_days: number;
  cycles: number;
  per_category: RuntimeAverageGroup[];
  median_runtime_seconds_all: number | null; // pooled; null = honest absence
};

export function runtimeAverages(windowDays: number): RuntimeAverages {
  const days = Math.min(365, Math.max(1, Math.floor(windowDays)));
  const cutoff = (db.prepare("SELECT datetime('now', '-' || ? || ' days') AS cutoff").get(days) as { cutoff: string }).cutoff;
  const rows = db.prepare(`SELECT t.milestone_id, t.transition, t.ts,
      COALESCE(p.category, 'unclassified') AS category
    FROM milestone_transitions t LEFT JOIN projects p ON p.id = t.project_id
    WHERE t.transition IN ('claimed', 'closed') ORDER BY t.rowid`).all() as Array<
    { milestone_id: string; transition: string; ts: string; category: string }>;
  const byStation = new Map<string, { category: string; transitions: Array<{ transition: string; ts: string }> }>();
  for (const r of rows) {
    let g = byStation.get(r.milestone_id);
    if (!g) { g = { category: r.category, transitions: [] }; byStation.set(r.milestone_id, g); }
    g.transitions.push({ transition: r.transition, ts: r.ts });
  }
  const byCategory = new Map<string, number[]>();
  const allSecs: number[] = [];
  for (const g of byStation.values()) {
    for (const c of closeCycleDurations(g.transitions).perCycle) {
      if (c.close_ts < cutoff) continue; // the window filters on the CLOSE ts
      const secs = c.runtime_ms / 1000;
      let arr = byCategory.get(g.category);
      if (!arr) { arr = []; byCategory.set(g.category, arr); }
      arr.push(secs);
      allSecs.push(secs);
    }
  }
  const per_category = [...byCategory.entries()]
    .map(([key, secs]) => ({ key, cycles: secs.length, median_runtime_seconds: Number(median(secs).toFixed(3)) }))
    .sort((a, b) => b.cycles - a.cycles || a.key.localeCompare(b.key));
  return {
    window_days: days,
    cycles: allSecs.length,
    per_category,
    median_runtime_seconds_all: allSecs.length ? Number(median(allSecs).toFixed(3)) : null,
  };
}

// -- virtual keys --------------------------------------------------------------
export function insertVirtualKey(vk: Record<string, unknown>) {
  db.prepare(`INSERT INTO virtual_keys
    (id, project_id, beneficiary_id, key_hash, cap_credits, model_allowlist)
    VALUES (@id, @project_id, @beneficiary_id, @key_hash, @cap_credits, @model_allowlist)`).run(vk as never);
}
export function virtualKeyByKeyHash(hash: string) {
  return db.prepare("SELECT * FROM virtual_keys WHERE key_hash = ? AND revoked = 0").get(hash);
}
export function addSpend(keyId: string, credits: number) {
  db.prepare("UPDATE virtual_keys SET spent_credits = spent_credits + ? WHERE id = ?").run(credits, keyId);
}

// -- agent tokens (CF-S13 build step 1; MCP spec §4 token law) ------------------
// The raw cfa_ token exists exactly once: in the mint response. The stored row
// carries only its SHA-256 hash. Revocation marks revoked_at - rows are never
// deleted, so the token history stays auditable. Scopes default OFF: read is
// always on; propose/claim/close/note are granted explicitly by the owner.
export function insertAgentToken(t: Record<string, unknown>) {
  db.prepare(`INSERT INTO agent_tokens
    (id, token_hash, user_id, project_id, agent_name, scopes)
    VALUES (@id, @token_hash, @user_id, @project_id, @agent_name, @scopes)`).run(t as never);
}
// Agent-protocol auth read (step 2): resolve a bearer token by its hash.
// token_hash is NEVER selected (store-at-mint law on the read side, same as
// agentTokensForUser); revoked_at rides along so the route can refuse it.
export function agentTokenByHash(hash: string) {
  return db.prepare(
    "SELECT id, user_id, project_id, agent_name, scopes, revoked_at FROM agent_tokens WHERE token_hash = ?"
  ).get(hash) as
    | { id: string; user_id: string; project_id: string; agent_name: string; scopes: string; revoked_at: string | null }
    | undefined;
}
export function activeAgentToken(projectId: string, agentName: string) {
  return db.prepare(
    "SELECT * FROM agent_tokens WHERE project_id = ? AND agent_name = ? AND revoked_at IS NULL"
  ).get(projectId, agentName);
}
export function agentTokensForUser(userId: string) {
  // Metadata only - token_hash is NEVER selected out of this table for display.
  return db.prepare(`SELECT t.id, t.agent_name, t.scopes, t.created_at, t.last_used_at, t.revoked_at,
      p.id AS project_id, p.slug AS project_slug, p.name AS project_name
    FROM agent_tokens t JOIN projects p ON p.id = t.project_id
    WHERE t.user_id = ? ORDER BY t.created_at DESC`).all(userId);
}
export function revokeAgentTokenTokenRow(tokenId: string, userId: string): boolean {
  const res = db.prepare(
    "UPDATE agent_tokens SET revoked_at = datetime('now') WHERE id = ? AND user_id = ? AND revoked_at IS NULL"
  ).run(tokenId, userId) as { changes: number };
  return res.changes > 0;
}
// Stamped on every authenticated use of a token (step 2 write routes call this);
// the dashboard shows it as the per-token audit line.
export function stampAgentTokenUsed(tokenId: string) {
  db.prepare("UPDATE agent_tokens SET last_used_at = datetime('now') WHERE id = ?").run(tokenId);
}
// Hourly write window for the rate limit (spec section 4: "hourly"). Counted
// from the append-only transition spine: no counter table to drift.
export function agentHourlyWriteCount(tokenId: string): { n: number; oldest: string | null } {
  const row = db.prepare(
    `SELECT COUNT(*) AS n, MIN(ts) AS oldest FROM milestone_transitions
     WHERE agent_token_id = ? AND ts >= strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-1 hour')`
  ).get(tokenId) as { n: number | bigint; oldest: string | null };
  return { n: Number(row.n), oldest: row.oldest ?? null };
}

// CF-S35 step 3: the ask_decision door's hourly counter. Decision opens are
// NOT transitions, so the transitions-based counter above cannot see them;
// the decision receipts ARE the append-only stream to count (no counter
// table to drift). Same 1-hour window basis as agentHourlyWriteCount.
export function agentHourlyDecisionOpens(tokenId: string): { n: number; oldest: string | null } {
  const row = db.prepare(
    `SELECT COUNT(*) AS n, MIN(ts) AS oldest FROM receipts
     WHERE agent_token_id = ? AND kind = 'decision' AND ts >= strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-1 hour')`
  ).get(tokenId) as { n: number | bigint; oldest: string | null };
  return { n: Number(row.n), oldest: row.oldest ?? null };
}

// CF-S50: the update_page door's hourly counter - same shape as the decision
// opens above (page edits write NO transition, so the spine counter cannot see
// them; the page receipts ARE the append-only stream to count). Same 1-hour
// window basis as agentHourlyWriteCount.
export function agentHourlyPageEdits(tokenId: string): { n: number; oldest: string | null } {
  const row = db.prepare(
    `SELECT COUNT(*) AS n, MIN(ts) AS oldest FROM receipts
     WHERE agent_token_id = ? AND kind = 'page' AND ts >= strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-1 hour')`
  ).get(tokenId) as { n: number | bigint; oldest: string | null };
  return { n: Number(row.n), oldest: row.oldest ?? null };
}

// -- CF-S13 step 2: the milestone spine (append-only; INSERT-only helpers) -----
// Two tables, one law: milestones = station headers (the proposal as filed),
// milestone_transitions = the event spine (every state move + every note).
// No helper UPDATEs or DELETEs either table - status transitions are RECORDED,
// never overwritten (transit spec HALF TWO; digest section 3).
export function insertMilestone(m: {
  id: string; project_id: string; title: string; intent: string;
  question_list: string; budget_claimed: number; done_criteria: string;
  falsified_by: string | null; mark: string | null;
  author_token_id: string | null; author_user_id: string | null;
  author_agent_name: string | null;
}): string {
  db.prepare(`INSERT INTO milestones
    (id, project_id, title, intent, question_list, budget_claimed, done_criteria,
     falsified_by, mark, author_token_id, author_user_id, author_agent_name, created_at)
    VALUES (@id, @project_id, @title, @intent, @question_list, @budget_claimed, @done_criteria,
     @falsified_by, @mark, @author_token_id, @author_user_id, @author_agent_name, @created_at)`)
    .run({ ...m, created_at: new Date().toISOString() } as never);
  return m.id;
}
export function insertMilestoneTransition(t: {
  id: string; milestone_id: string; project_id: string;
  // CF-S28 step 4: 'cancelled' joins the vocabulary (the owner-cancel door -
  // the agent verb routes keep passing the four protocol verbs).
  transition: "proposed" | "claimed" | "closed" | "noted" | "cancelled";
  from_state: string | null; to_state: string;
  agent_token_id: string | null; author_user_id: string | null; author_agent_name: string | null;
  proof_url?: string | null; work_notes?: string | null; outputs?: string | null;
  note?: string | null; outcome?: string | null;
  reason?: string | null; // cancelled only: the owner's reason string (CF-S28 step 4)
}): string {
  // CF-S23 (V3-15): the actor pairing is stamped HERE - ONE SOURCE, every
  // caller untouched (the four verb routes + the listening propose/cancel).
  // actor_type: an agent write always carries its token; a human write never
  // does (the schema's NULL = human/system law). actor_ref: the token id for
  // agents (the agent name is implied via the token table + author_agent_name
  // already on the row - the V3-15 'one field already implies the other'
  // note); the GitHub handle for humans (the 2026-11-07 claim-proof law
  // column), NULL when the identity carries no handle - honest, never invented.
  const actorType = t.agent_token_id ? "agent" : "human";
  const actorRef = t.agent_token_id
    ? t.agent_token_id
    : t.author_user_id
      ? getGithubHandle(t.author_user_id)
      : null;
  // CF-S49: the engine-map snapshot stamp - claimed/closed transitions attach
  // 'the graph as the engine stood' (the manifest identity of the committed
  // engine artifacts). ONE SOURCE: computed HERE, never from the caller (the
  // key is placed AFTER ...t so a caller-supplied value can never override
  // it). Honest NULL when the manifest is absent - never invented.
  const engineSnap =
    t.transition === "claimed" || t.transition === "closed"
      ? engineMapSnapshotRef()
      : null;
  db.prepare(`INSERT INTO milestone_transitions
    (id, milestone_id, project_id, transition, from_state, to_state,
     agent_token_id, author_user_id, author_agent_name, actor_type, actor_ref,
     proof_url, work_notes, outputs, engine_map_snapshot, note, outcome, reason, ts)
    VALUES (@id, @milestone_id, @project_id, @transition, @from_state, @to_state,
     @agent_token_id, @author_user_id, @author_agent_name, @actor_type, @actor_ref,
     @proof_url, @work_notes, @outputs, @engine_map_snapshot, @note, @outcome, @reason, @ts)`)
    .run({
      proof_url: null, work_notes: null, outputs: null, note: null, outcome: null,
      reason: null,
      ...t, actor_type: actorType, actor_ref: actorRef,
      engine_map_snapshot: engineSnap, ts: new Date().toISOString(),
    } as never);
  // CF-S77 transition emission (ONE SOURCE law): followers hear the station's
  // posted/claimed/closed moves; noted/cancelled are not notification events
  // (the row's list). The actor never hears their own act; the agent token
  // owner hears agent_claim. Fail-safe: never breaks the spine write.
  emitMilestoneTransition({
    projectId: t.project_id, milestoneId: t.milestone_id, transition: t.transition,
    agentTokenId: t.agent_token_id, authorUserId: t.author_user_id,
  });
  return t.id;
}
// Current-state read: the header + the LATEST transition (rowid = the true
// sequence; ts alone can tie within a millisecond). Every station has its
// birth transition, so the LEFT JOIN always resolves in practice.
export function milestoneStationFor(projectId: string, milestoneId: string) {
  return db.prepare(
    `SELECT m.id, m.project_id, m.title, m.intent, m.question_list, m.budget_claimed,
            m.done_criteria, m.falsified_by, m.mark, m.author_token_id, m.author_user_id,
            m.author_agent_name, m.created_at,
            t.id AS transition_id, t.transition, t.from_state, t.to_state AS state,
            t.author_agent_name AS last_actor, t.ts AS state_ts,
            t.proof_url, t.work_notes, t.outputs, t.note, t.outcome
     FROM milestones m
     LEFT JOIN milestone_transitions t ON t.id = (
       SELECT id FROM milestone_transitions WHERE milestone_id = m.id ORDER BY rowid DESC LIMIT 1)
     WHERE m.id = ? AND m.project_id = ?`
  ).get(milestoneId, projectId) as Record<string, unknown> | undefined;
}
// All stations of a project with their current state (the list_milestones read
// side, step 3's MCP tool consumes the same shape).
export function milestoneStationsForProject(projectId: string) {
  return db.prepare(
    `SELECT m.id, m.title, m.intent, m.question_list, m.budget_claimed, m.done_criteria,
            m.mark, m.author_agent_name, m.created_at,
            t.transition, t.from_state, t.to_state AS state, t.ts AS state_ts,
            t.author_agent_name AS last_actor, t.proof_url, t.work_notes, t.outputs, t.note, t.outcome
     FROM milestones m
     LEFT JOIN milestone_transitions t ON t.id = (
       SELECT id FROM milestone_transitions WHERE milestone_id = m.id ORDER BY rowid DESC LIMIT 1)
     WHERE m.project_id = ? ORDER BY m.created_at`
  ).all(projectId);
}
// Every note on a station, oldest first ([VOICE] layer: append-only).
export function milestoneNotesFor(milestoneId: string) {
  return db.prepare(
    `SELECT id, author_agent_name, author_user_id, note, ts
     FROM milestone_transitions WHERE milestone_id = ? AND transition = 'noted' ORDER BY rowid`
  ).all(milestoneId);
}

// -- CF-S31: the milestone full page reads -------------------------------------
// Two read-only helpers over the EXISTING spines (modular law: the page is a
// consumer, never a second implementation). The receipt chain for ONE milestone
// (the audit line - the agent name joined for display; receipts bind at write
// time, CF-S24) + the full transition history (rowid = the true sequence; the
// raw source of the CF-S34 stamp law). Both work across BOTH canonical id
// domains - spine stations AND ledger rows (the receipts spine carries either).
export function receiptsForMilestone(projectId: string, milestoneId: string): Array<Record<string, unknown>> {
  return db.prepare(
    `SELECT r.id, r.ts, r.model, r.kind, r.tokens_in, r.tokens_out, r.cost_usd,
            r.outcome, r.output_hash, r.agent_token_id, t.agent_name AS agent_name
     FROM receipts r
     LEFT JOIN agent_tokens t ON t.id = r.agent_token_id
     WHERE r.project_id = ? AND r.milestone_id = ?
     ORDER BY r.ts, r.rowid`
  ).all(projectId, milestoneId) as Array<Record<string, unknown>>;
}
export function milestoneHistoryFor(milestoneId: string): Array<Record<string, unknown>> {
  return db.prepare(
    `SELECT id, transition, from_state, to_state, author_agent_name, author_user_id,
            proof_url, work_notes, outputs, engine_map_snapshot, note, outcome, ts
     FROM milestone_transitions WHERE milestone_id = ? ORDER BY rowid`
  ).all(milestoneId) as Array<Record<string, unknown>>;
}

// -- CF-S23 (V3-15): the actor chain - the read law for the rendering surfaces --
// Every transition row carries its actor. Pre-CF-S23 rows (actor_type NULL)
// DERIVE the pairing from the columns that were always there - never invented.
// The derivation MIRRORS insertMilestoneTransition (the write law) - one
// pairing shape on both sides, so step 2's surfaces render one honest chain.
export type MilestoneActor = {
  transition_id: string;
  transition: string;
  to_state: string;
  ts: string;
  actor_type: "agent" | "human";
  actor_name: string | null;  // the agent name, or the human's GitHub handle
  actor_ref: string | null;   // the token id, or the handle (stored or derived)
};
export function milestoneActorsFor(milestoneId: string): MilestoneActor[] {
  const rows = db.prepare(
    `SELECT id, transition, to_state, ts, actor_type, actor_ref,
            agent_token_id, author_user_id, author_agent_name
     FROM milestone_transitions WHERE milestone_id = ? ORDER BY rowid`
  ).all(milestoneId) as Array<Record<string, string | null>>;
  return rows.map((r) => {
    const stored = r.actor_type === "agent" || r.actor_type === "human";
    const actorType: "agent" | "human" = stored
      ? (r.actor_type as "agent" | "human")
      : (r.agent_token_id ? "agent" : "human");   // the derived fallback
    const actorRef = stored && r.actor_ref
      ? r.actor_ref
      : actorType === "agent"
        ? r.agent_token_id                        // the stored token id
        : (r.author_user_id ? getGithubHandle(r.author_user_id) : null);
    const actorName = actorType === "agent"
      ? r.author_agent_name
      : (r.author_user_id ? getGithubHandle(r.author_user_id) : null);
    return {
      transition_id: String(r.id ?? ""),
      transition: String(r.transition ?? ""),
      to_state: String(r.to_state ?? ""),
      ts: String(r.ts ?? ""),
      actor_type: actorType,
      actor_name: actorName ?? null,
      actor_ref: actorRef ?? null,
    };
  });
}

// CF-S23 (V3-15): the close-verb receipt linkage - 'verified by receipt #<id>'.
// The close route stamps receipts.output_hash = 'milestone:close:<mid>' (the
// agent-api receiptedWrite precedent); the LATEST such row is the current
// close cycle's receipt (multi-cycle milestones keep every row - append-only).
export function closeReceiptForMilestone(milestoneId: string): { receipt_id: string; ts: string } | null {
  const row = db.prepare(
    `SELECT id AS receipt_id, ts FROM receipts
     WHERE output_hash = ? ORDER BY ts DESC, rowid DESC LIMIT 1`
  ).get(`milestone:close:${milestoneId}`) as { receipt_id: string; ts: string } | undefined;
  return row ?? null;
}

// -- CF-S34: runtime + token stamps on closed milestones ---------------------
// RUN TIME = the claim->close WALL CLOCK from the milestone_transitions spine
// (rowid = the true sequence; ts alone can tie within a millisecond). Per
// close cycle: runtime = close.ts - the most recent preceding claim's ts.
// A close without a preceding claim contributes NOTHING (honest - the verbs
// make that sequence impossible, but the data law never invents a clock;
// a malformed ts degrades the same way, never crashes). Claimed-but-never-
// closed = no runtime (honest absence). Agents NEVER self-report runtime -
// this is computed from the spine at read time, from existing data only.
// TOKENS = ONE SOURCE: the CF-S24 receipts rollup (db.milestoneSpendRollup),
// never a second implementation.
export type MilestoneRuntimeStamp = {
  id: string;
  title: string;
  state: string;                    // the station's current state (latest transition)
  claim_ts: string | null;          // first claim (display)
  close_ts: string | null;          // last close (display)
  runtime_seconds: number | null;   // sum of close-cycle durations; null = never closed
  closed_cycles: number;
  runs: number;                     // CF-S24 rollup numbers for this station
  tokens_in: number;
  tokens_out: number;
};

// ONE pairing law (CF-S34, shared): walk a station's transitions in rowid
// order and pair each close with the most recent preceding claim. A close
// without a preceding claim contributes NOTHING (honest - the verbs make that
// sequence impossible, but the data law never invents a clock); one claim per
// close cycle; a non-positive delta (malformed ts) contributes nothing. Shared
// by milestoneRuntimeStamps (per station) and runtimeAverages (platform-wide
// aggregates): never a second implementation (the CF-S24 ONE SOURCE law).
export type CloseCycle = { runtime_ms: number; close_ts: string };
export function closeCycleDurations(transitions: Array<{ transition: string; ts: string }>): {
  runtimeMs: number;
  cycles: number;
  firstClaimTs: string | null;
  lastCloseTs: string | null;
  perCycle: CloseCycle[];
} {
  let runtimeMs = 0;
  let lastClaimTs: string | null = null;
  let firstClaimTs: string | null = null;
  let lastCloseTs: string | null = null;
  const perCycle: CloseCycle[] = [];
  for (const t of transitions) {
    if (t.transition === "claimed") {
      lastClaimTs = t.ts;
      if (firstClaimTs === null) firstClaimTs = t.ts;
    } else if (t.transition === "closed") {
      lastCloseTs = t.ts;
      if (lastClaimTs !== null) {
        const dtMs = new Date(t.ts).getTime() - new Date(lastClaimTs).getTime();
        if (dtMs > 0) { runtimeMs += dtMs; perCycle.push({ runtime_ms: dtMs, close_ts: t.ts }); }
      }
      lastClaimTs = null; // one claim per close cycle
    }
  }
  return { runtimeMs, cycles: perCycle.length, firstClaimTs, lastCloseTs, perCycle };
}

export function milestoneRuntimeStamps(projectId: string): MilestoneRuntimeStamp[] {
  const stations = db.prepare(
    `SELECT m.id, m.title, t.to_state AS state
     FROM milestones m
     LEFT JOIN milestone_transitions t ON t.id = (
       SELECT id FROM milestone_transitions WHERE milestone_id = m.id ORDER BY rowid DESC LIMIT 1)
     WHERE m.project_id = ? ORDER BY m.created_at`
  ).all(projectId) as Array<{ id: string; title: string; state: string | null }>;
  if (stations.length === 0) return [];
  const byStation = new Map<string, Array<{ transition: string; ts: string }>>();
  for (const t of db.prepare(
    `SELECT milestone_id, transition, ts FROM milestone_transitions
     WHERE project_id = ? ORDER BY rowid`
  ).all(projectId) as Array<{ milestone_id: string; transition: string; ts: string }>) {
    const arr = byStation.get(t.milestone_id) ?? [];
    arr.push({ transition: t.transition, ts: t.ts });
    byStation.set(t.milestone_id, arr);
  }
  const spend = new Map(milestoneSpendRollup(projectId).map(s => [s.milestone_id, s]));
  const out: MilestoneRuntimeStamp[] = [];
  for (const st of stations) {
    // ONE pairing law: closeCycleDurations (shared with runtimeAverages).
    const { runtimeMs, cycles, firstClaimTs, lastCloseTs } = closeCycleDurations(byStation.get(st.id) ?? []);
    const s = spend.get(st.id);
    out.push({
      id: st.id,
      title: st.title,
      state: st.state ?? "planned",
      claim_ts: firstClaimTs,
      close_ts: lastCloseTs,
      runtime_seconds: cycles > 0 ? runtimeMs / 1000 : null,
      closed_cycles: cycles,
      runs: s ? s.runs : 0,
      tokens_in: s ? s.tokens_in : 0,
      tokens_out: s ? s.tokens_out : 0,
    });
  }
  return out;
}
// The events row every agent write carries (spec section 5: receipt + event).
// kind='milestone' is inert for D5 velocity (CASE ... ELSE 0); ref_id points
// at the milestone the write is about.
export function insertAgentEvent(projectId: string, userId: string | null, refId: string | null) {
  db.prepare("INSERT INTO events (id, at, kind, project_id, user_id, ref_id) VALUES (?, ?, 'milestone', ?, ?, ?)")
    .run(crypto.randomUUID(), new Date().toISOString(), projectId, userId, refId);
}

// -- CF-S13 step 4: the owner-only agent log (MCP spec section 6: "per-token
// history of every write with receipt ids") ----------------------------------
// The receipts spine IS the audit trail: every agent write carries a receipts
// row (kind 'milestone', agent_token_id set, output_hash =
// 'milestone:<verb>:<milestone_id>' - the step-2 shape). The verb + milestone
// ride on the row itself; the milestone title joins in for the owner's eyes.
// READ-only: no helper here mutates (the append-only law governs the spine).
export function agentWritesForToken(tokenId: string) {
  const rows = db.prepare(
    `SELECT id AS receipt_id, ts, outcome, output_hash
     FROM receipts
     WHERE agent_token_id = ? AND kind = 'milestone'
     ORDER BY ts DESC, id DESC`
  ).all(tokenId) as Array<{ receipt_id: string; ts: string; outcome: string; output_hash: string | null }>;
  // Parse the step-2 output_hash shape defensively: 'milestone:<verb>:<id>'.
  // msn_ ids carry no colon (newId = prefix + uuid hex), but the parse splits
  // from a known prefix so a garbled row degrades to empty fields, never a
  // wrong join.
  const parsed = rows.map((r) => {
    const parts = String(r.output_hash ?? "").split(":");
    const shaped = parts.length >= 3 && parts[0] === "milestone";
    return {
      receipt_id: r.receipt_id,
      ts: r.ts,
      outcome: r.outcome,
      verb: shaped ? parts[1] : "",
      milestone_id: shaped ? parts.slice(2).join(":") : "",
      milestone_title: "",
    };
  });
  const ids = [...new Set(parsed.map((p) => p.milestone_id).filter(Boolean))];
  if (ids.length) {
    const ph = ids.map(() => "?").join(",");
    const titled = db.prepare(`SELECT id, title FROM milestones WHERE id IN (${ph})`)
      .all(...ids) as Array<{ id: string; title: string }>;
    const byId = new Map(titled.map((m) => [m.id, m.title]));
    for (const p of parsed) p.milestone_title = byId.get(p.milestone_id) ?? "";
  }
  return parsed;
}

// -- P2-09 failure analyses (append-only; POSITIONING-ACTIONS A3) --------------
// Rides into the main tree with CF-S13 step 2 as the close-verb dependency
// (the A3 hook: outcome=failure mints the public analysis). The falsified_by
// observation is ALWAYS copied from the project's CFQ field of record (the
// route enforces this) - a receipt quotes the original falsifier, the body can
// never overwrite it.
export function mintFailureAnalysis(a: {
  project_id: string; cfq_id: string; milestone: string | null;
  attempted: string; found: string; falsified_by: string;
  aftermath: string | null; author_id: string;
}): string {
  const id = newId("fan");
  db.prepare(`INSERT INTO failure_analyses
    (id, project_id, cfq_id, milestone, attempted, found, falsified_by, aftermath, author_id, ts)
    VALUES (@id, @project_id, @cfq_id, @milestone, @attempted, @found, @falsified_by, @aftermath, @author_id, @ts)`)
    .run({ ...a, id, ts: new Date().toISOString() });
  return id;
}
// Public read: author_name is joined in (display_name is public identity — the
// org chip renders it); author_id itself stays private.
export function failureAnalysesForProject(projectId: string) {
  return db.prepare(
    `SELECT fa.id, fa.milestone, fa.attempted, fa.found, fa.falsified_by, fa.aftermath, fa.ts,
            u.display_name AS author_name
     FROM failure_analyses fa JOIN users u ON u.id = fa.author_id
     WHERE fa.project_id = ? ORDER BY fa.ts DESC LIMIT 100`
  ).all(projectId);
}

// -- D2 claim-flow: UNCLAIMED research-imported stubs + the claim move ----------
// Law: a claim moves REAL ownership. Unclaimed stubs are held by the system user
// ('cf_system', auth-impossible sentinel); claiming flips claimed 0 -> 1 and
// owner_id -> the claimant's user id (TRANSFERABLE law), receipted as kind='ops'.
export const SYSTEM_USER_EMAIL = "claims+noreply@commonweavelabs.com";
const SYSTEM_PW_SENTINEL = "oauth-no-local-password"; // no salt$hash pair => verifyPassword is impossible

export function ensureSystemUser(): { id: string } {
  const existing = db.prepare("SELECT id FROM users WHERE email = ?").get(SYSTEM_USER_EMAIL) as
    { id: string } | undefined;
  if (existing) return existing;
  const id = newId("usr");
  db.prepare("INSERT INTO users (id, email, pw_hash, display_name, role) VALUES (?, ?, ?, ?, ?)")
    .run(id, SYSTEM_USER_EMAIL, SYSTEM_PW_SENTINEL, "CommonWeave Labs System", "system");
  return { id };
}

// Seed insert: same shape as insertProject plus the claim state (claimed=0,
// owner = the system user). Idempotency is enforced by the CALLER (skip if slug exists).
export function insertStubProject(p: Record<string, unknown>) {
  db.prepare(`INSERT INTO projects
    (id, cfq_id, owner_id, slug, name, one_liner, question, data_inputs, method,
     deliverable, done_criteria, falsified_by, review_process, budget_credits,
     deadline, assumptions, status, logo_path, repo_url, links, owner_org_id, claimed)
    VALUES (@id, @cfq_id, @owner_id, @slug, @name, @one_liner, @question, @data_inputs,
     @method, @deliverable, @done_criteria, @falsified_by, @review_process,
     @budget_credits, @deadline, @assumptions, @status, @logo_path, @repo_url,
     @links, @owner_org_id, @claimed)`).run({
    status: "active", logo_path: null, links: null, owner_org_id: null, claimed: 0,
    ...p,
  } as never);
  // Same category rule as insertProject (v1 heuristic, see guessCategory), and
  // the same subcategory mirror on top (header pass v2): the sub guess reads
  // the row's EFFECTIVE category back (guessed or explicit).
  if (!p.category) {
    db.prepare(`UPDATE projects SET category = ? WHERE id = ? AND category IS NULL`).run(
      guessCategory(p.question as string | null, p.one_liner as string | null),
      String(p.id ?? ""),
    );
  }
  if (!p.subcategory) {
    const rowCat = db.prepare(`SELECT category, subcategory FROM projects WHERE id = ?`).get(String(p.id ?? "")) as
      { category: string | null; subcategory?: string | null } | undefined;
    if (rowCat && rowCat.subcategory == null) {
      db.prepare(`UPDATE projects SET subcategory = ? WHERE id = ? AND subcategory IS NULL`).run(
        guessSubcategory(rowCat.category, p.question as string | null, p.one_liner as string | null),
        String(p.id ?? ""),
      );
    }
  }
}

export function projectClaimState(slug: string) {
  return db.prepare("SELECT id, slug, name, one_liner, repo_url, claimed, status, cfq_id, owner_id FROM projects WHERE slug = ?").get(slug) as
    { id: string; slug: string; name: string; one_liner: string; repo_url: string | null; claimed: number; status: string; cfq_id: string; owner_id: string } | undefined;
}

// The claim move itself: atomic on the claimed=0 guard (duplicate claims race to
// the same UPDATE and only one wins), then the 'ops' receipt. If the receipt
// write fails, the ownership move is reverted (no receipt-less transfer).
export function claimProjectBySlug(slug: string, claimantId: string, proofHash: string):
  { ok: true; owner_id: string; receipt_id: string } | { ok: false; reason: "not-found" | "already-claimed" | "receipt-failed" } {
  const p = projectClaimState(slug);
  if (!p) return { ok: false, reason: "not-found" };
  if (p.claimed) return { ok: false, reason: "already-claimed" };
  const res = db.prepare("UPDATE projects SET claimed = 1, owner_id = ? WHERE id = ? AND claimed = 0")
    .run(claimantId, p.id) as { changes: number };
  if (res.changes === 0) return { ok: false, reason: "already-claimed" };
  const receiptId = newId("rcp");
  try {
    insertReceipt({
      id: receiptId, project_id: p.id, cfq_id: p.cfq_id, ts: new Date().toISOString(),
      model: "claim-flow", kind: "ops", tokens_in: 0, tokens_out: 0, cost_usd: 0,
      outcome: "success", output_hash: proofHash, api_key_id: null,
    });
  } catch {
    // revert: ownership without its receipt is not a valid move (audit law)
    db.prepare("UPDATE projects SET claimed = 0, owner_id = ? WHERE id = ?").run(p.owner_id, p.id);
    return { ok: false, reason: "receipt-failed" };
  }
  return { ok: true, owner_id: claimantId, receipt_id: receiptId };
}
// 2026-11-07 claim-proof: persist the logged-in GitHub handle at provision/login.
export function setGithubHandle(userId: string, handle: string) {
  if (!_db) return;
  _db.prepare("UPDATE users SET github_handle = ? WHERE id = ?").run(handle.replace(/^@/, ""), userId);
}
export function getGithubHandle(userId: string): string | null {
  if (!_db) return null;
  const row = _db.prepare("SELECT github_handle AS h FROM users WHERE id = ?").get(userId) as { h: string | null } | undefined;
  return (row?.h ?? null);
}

// ---- D-TAKEDOWN: platform hide action (ROADMAP 11/6 import-law addendum) ----
// Law: takedown HIDES an UNCLAIMED import within 48h pending license check.
// Toggle law (DATA-WEALTH §12): the page is hidden, receipt provenance is NEVER
// deleted — each action writes an insert-only receipts row (kind 'takedown' for
// the hide, 'ops' for the unhide), referenced by projects.hidden_receipt_id.
export function hideImportBySlug(slug: string, adminId: string, reportId?: string | null):
  { ok: true; receipt_id: string } | { ok: false; reason: string; status: number } {
  const p = db.prepare("SELECT id, cfq_id, claimed, hidden_at FROM projects WHERE slug = ?").get(slug) as
    { id: string; cfq_id: string; claimed: number; hidden_at: string | null } | undefined;
  if (!p) return { ok: false, reason: "Unknown project.", status: 404 };
  if (p.claimed) return { ok: false, reason: "Claimed projects are handled through their owner — platform takedown is for unclaimed imports.", status: 409 };
  if (p.hidden_at) return { ok: false, reason: "Already hidden.", status: 409 };
  const receiptId = newId("rcp");
  const res = db.prepare(
    "UPDATE projects SET hidden_at = datetime('now'), hidden_by = ?, hidden_report_id = ?, hidden_receipt_id = ? WHERE id = ? AND hidden_at IS NULL"
  ).run(adminId, reportId ?? null, receiptId, p.id) as { changes: number };
  if (res.changes === 0) return { ok: false, reason: "Already hidden.", status: 409 };
  try {
    insertReceipt({
      id: receiptId, project_id: p.id, cfq_id: p.cfq_id, ts: new Date().toISOString(),
      model: "platform", kind: "takedown", tokens_in: 0, tokens_out: 0, cost_usd: 0,
      outcome: "success", output_hash: `takedown:${slug}:${adminId}`, api_key_id: null,
    });
  } catch {
    // revert: hidden state without its receipt is not a valid action (audit law)
    db.prepare("UPDATE projects SET hidden_at = NULL, hidden_by = NULL, hidden_report_id = NULL, hidden_receipt_id = NULL WHERE id = ?").run(p.id);
    return { ok: false, reason: "Receipt failed — hide not applied.", status: 500 };
  }
  if (reportId) db.prepare("UPDATE reports SET status = 'honored' WHERE id = ?").run(reportId);
  return { ok: true, receipt_id: receiptId };
}

export function unhideImportBySlug(slug: string, adminId: string):
  { ok: true; receipt_id: string } | { ok: false; reason: string; status: number } {
  const p = db.prepare("SELECT id, cfq_id, hidden_at, hidden_by, hidden_report_id, hidden_receipt_id FROM projects WHERE slug = ?").get(slug) as
    { id: string; cfq_id: string; hidden_at: string | null; hidden_by: string | null; hidden_report_id: string | null; hidden_receipt_id: string | null } | undefined;
  if (!p) return { ok: false, reason: "Unknown project.", status: 404 };
  if (!p.hidden_at) return { ok: false, reason: "Not hidden.", status: 409 };
  const receiptId = newId("rcp");
  const res = db.prepare(
    "UPDATE projects SET hidden_at = NULL, hidden_by = NULL, hidden_report_id = NULL, hidden_receipt_id = NULL WHERE id = ? AND hidden_at IS NOT NULL"
  ).run(p.id) as { changes: number };
  if (res.changes === 0) return { ok: false, reason: "Not hidden.", status: 409 };
  try {
    insertReceipt({
      id: receiptId, project_id: p.id, cfq_id: p.cfq_id, ts: new Date().toISOString(),
      model: "platform", kind: "ops", tokens_in: 0, tokens_out: 0, cost_usd: 0,
      outcome: "success", output_hash: `unhide:${slug}:${adminId}`, api_key_id: null,
    });
  } catch {
    // revert: restore the exact hidden state (license check did not pass yet)
    db.prepare("UPDATE projects SET hidden_at = ?, hidden_by = ?, hidden_report_id = ?, hidden_receipt_id = ? WHERE id = ?")
      .run(p.hidden_at, p.hidden_by, p.hidden_report_id, p.hidden_receipt_id, p.id);
    return { ok: false, reason: "Receipt failed — unhide not applied.", status: 500 };
  }
  return { ok: true, receipt_id: receiptId };
}


// MERGE CF-S46 (coordinator 2026-12-25): helpers from Quinn's wave (panel-approved)
export function activeAgentTokenForPair(projectId: string, agentName: string) {
  return db.prepare(
    "SELECT id FROM agent_tokens WHERE project_id = ? AND agent_name = ? AND revoked_at IS NULL"
  ).get(projectId, agentName);
}

export function revokeAgentToken(id: string, userId: string):
  { ok: true } | { ok: false; reason: string; status: number } {
  const t = db.prepare("SELECT id, revoked_at FROM agent_tokens WHERE id = ? AND user_id = ?").get(id, userId) as
    { id: string; revoked_at: string | null } | undefined;
  if (!t) return { ok: false, reason: "Unknown token.", status: 404 };
  if (t.revoked_at) return { ok: false, reason: "Already revoked.", status: 409 };
  db.prepare("UPDATE agent_tokens SET revoked_at = ? WHERE id = ?").run(new Date().toISOString(), id);
  return { ok: true };
}

// -- CF-S48 step 1 (spec V3-28): the assignment spine -------------------------
// INSERT-ONLY LAW (the append-only family): no UPDATE/DELETE on this table
// anywhere in code - a re-reassignment is a NEW row; the current direction is
// the LATEST row per milestone (rowid law; read in lib/agent-registry.ts -
// ONE SOURCE). The write law (ownerReassign) inserts through here inside the
// receiptedWrite transaction: receipt + event + assignment, one commit.
export function insertMilestoneAssignment(t: Record<string, unknown>) {
  db.prepare(`INSERT INTO milestone_assignments
    (id, project_id, milestone_id, agent_token_id, agent_name, previous_agent_token_id, assigned_by_user_id, ts)
    VALUES (@id, @project_id, @milestone_id, @agent_token_id, @agent_name, @previous_agent_token_id, @assigned_by_user_id, @ts)`).run(t as never);
}
// The project's registered agent badges (the CF-S48 panel + dropdown feed;
// sibling of agentTokensForUser). Metadata only - token_hash is NEVER
// selected out of this table for display (the store-at-mint law on the read
// side). Revoked rows ride along with the mark (the history stays auditable -
// the revoke law: rows are never deleted).
export function agentTokensForProject(projectId: string) {
  return db.prepare(`SELECT id, agent_name, scopes, created_at, last_used_at, revoked_at
    FROM agent_tokens WHERE project_id = ? ORDER BY created_at DESC`).all(projectId) as
    Array<{ id: string; agent_name: string; scopes: string; created_at: string; last_used_at: string | null; revoked_at: string | null }>;
}
