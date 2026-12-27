// CF-S13 step 3 + step 4: the MCP tool registry - the four READ tools (step
// 3) + the four WRITE tools behind scopes (step 4; MCP spec of record
// docs/SPECS/MCP-SPEC-COMPUTE-FUND.md sections 3/5, section 8 build order).
// The WRITE tools front the step-2 REST verb handlers directly - the REST
// verbs ARE the code (spec section 5: "one source of truth, two
// transports"): each synthesizes the verb Request (args = body; the incoming
// MCP request's Authorization header forwarded) and calls the handler, so
// beginAgentWrite's gate sequence, receiptedWrite's spine and every refusal
// text are shared, never reimplemented.
//
// READ tools are public (no token, spec section 3) and cache-friendly; each
// mirrors an existing surface so agents and humans never diverge:
//   search_projects   -> the /discover board query + filters (mirrored lean)
//   get_project       -> the /api/pubproj/[slug] payload (same fields, laws)
//   list_milestones   -> the transit data shape (HALF ONE translation table,
//                        the same one /api/milestones/[slug] uses) + the
//                        agent-spine stations (milestones + transitions)
//   search_open_data  -> the /api/search-data CC0 feeds (hot + zero-result)
//
// Protocol facts verified against modelcontextprotocol.io 2026-12-22
// (revision 2025-11-25 current; Streamable HTTP arrived with 2025-03-26).
import { db, receiptsForProject, failureAnalysesForProject } from "./db";
import { milestonesFor, type MilestoneRow } from "./milestones";
import { CATEGORY_TAXONOMY, normCat } from "./categories";
import { ensureTagsColumn } from "./tags";
// CF-S71 (C.6): the links serve-time law (ONE SOURCE: lib/safe-links.ts) -
// the MCP get_project payload mirrors the pubproj route, so it rides the
// same http(s)-only re-filter (links + repo_url).
import { safeLinks, safeHttpUrl } from "./safe-links";
// The step-2 validation convention, reused so tool args and REST bodies name
// the same field/rule shape (one source of truth for the validators).
import { strField, numField, enumField } from "./agent-api";
// Step 4: the WRITE tools front these handlers directly (spec section 5:
// "the REST verbs it fronts live in app/app/api/agent/* ... one source of
// truth, two transports"). The handlers are plain modules - importing them
// is the modular law, not a shortcut.
import { POST as proposeRoute } from "../app/api/agent/propose/route";
import { POST as claimRoute } from "../app/api/agent/claim/route";
import { POST as closeRoute } from "../app/api/agent/close/route";
import { POST as noteRoute } from "../app/api/agent/note/route";
import { POST as askDecisionRoute } from "../app/api/agent/ask-decision/route";
// CF-S50: the page-editing verb fronts the same way (the tool args ARE the
// verb body - slug + the allowlisted page fields; the door's validation is
// lib/page-edit.ts, ONE SOURCE shared with the owner door).
import { POST as updatePageRoute } from "../app/api/agent/update-page/route";

export type ToolOutcome = { ok: true; data: unknown } | { ok: false; error: string };

export type McpTool = {
  name: string;
  description: string;
  inputSchema: Record<string, unknown>;
  // Read tools are sync (better-sqlite3 is sync); write tools are async
  // (they await the verb route handler). The optional second argument is the
  // incoming HTTP request: write tools forward its Authorization header into
  // the synthesized verb Request; read tools ignore it.
  run: (args: Record<string, unknown>, req?: Request) => ToolOutcome | Promise<ToolOutcome>;
};

// ---------------------------------------------------------------- constants

export const MCP_SERVER_INFO = { name: "computefund-mcp", version: "0.1.0" };

// Protocol revisions this implementation speaks. Streamable HTTP arrived with
// 2025-03-26; 2025-11-25 is the current revision (verified 2026-12-22).
export const MCP_PROTOCOL_VERSIONS = ["2025-11-25", "2025-06-18", "2025-03-26"] as const;
// The protocol's own fallback: a request with no negotiated version is read
// as 2025-03-26 (transports spec, backwards-compatibility clause).
export const MCP_DEFAULT_PROTOCOL_VERSION = "2025-03-26";

// search_projects limits (spec section 3: limit<=50; the /discover board
// slices ?q= to 80 characters - the tool mirrors that slice).
const SEARCH_Q_MAX = 80;
const SEARCH_LIMIT_MAX = 50;
const SEARCH_LIMIT_DEFAULT = 10;

// ---------------------------------------------------------------- helpers

function fieldErrors(errors: Array<{ field: string; rule: string }>): ToolOutcome | null {
  if (!errors.length) return null;
  return { ok: false, error: errors.map(e => `${e.field}: ${e.rule}`).join("; ") };
}

function parseTags(raw: unknown): string[] {
  try {
    const v = JSON.parse(String(raw ?? "[]"));
    return Array.isArray(v) ? v.map(String) : [];
  } catch {
    return [];
  }
}

// ---------------------------------------------------------- search_projects
// Mirrors the /discover board: the same active-board query, the same cat ->
// sub -> q -> tag filter order, the same star-weighted rank. Agent searches
// are NOT logged into the community open-data feed: that feed is the
// human-community signal (D5.3); the spec does not order agent-search
// logging, and the feed stays honest about its source.

function searchProjects(args: Record<string, unknown>): ToolOutcome {
  const errors: Array<{ field: string; rule: string }> = [];
  const q = strField(args, "q", errors, { required: true, max: SEARCH_Q_MAX });
  const category = strField(args, "category", errors, { max: 80 });
  const subcategory = strField(args, "subcategory", errors, { max: 80 });
  const tag = strField(args, "tag", errors, { max: 80 });
  const limit = numField(args, "limit", errors, { min: 1, max: SEARCH_LIMIT_MAX }) ?? SEARCH_LIMIT_DEFAULT;
  const bad = fieldErrors(errors);
  if (bad) return bad;

  // Category-signal law (spec section 3: "real taxonomy queries only"): a
  // category/subcategory outside CATEGORY_TAXONOMY is a designed refusal,
  // not a silently empty board.
  if (category) {
    const top = CATEGORY_TAXONOMY.find(t => normCat(t.top) === normCat(category));
    if (!top) {
      return {
        ok: false,
        error: `category: not a real taxonomy entry (got "${category}"). Valid tops: ${CATEGORY_TAXONOMY.map(t => t.top).join(", ")}.`,
      };
    }
    if (subcategory) {
      const sub = top.subs.find(s => normCat(s) === normCat(subcategory));
      if (!sub) {
        return {
          ok: false,
          error: `subcategory: "${subcategory}" is not a sub of "${top.top}". Valid subs: ${top.subs.join(", ")}.`,
        };
      }
    }
  } else if (subcategory) {
    return { ok: false, error: "subcategory: give a category first - the taxonomy is top -> subs." };
  }

  ensureTagsColumn(); // idempotent (lib/tags.ts): a fresh DB may predate the column
  const rows = db
    .prepare(
      `SELECT p.slug, p.name, p.one_liner, p.cfq_id, p.category, p.subcategory, p.tags,
              p.created_at, p.claimed, p.budget_credits,
              p.cfr_seed, p.cfr_community, p.cfr_receipts,
              COALESCE(m.stars, 0) AS stars,
              (SELECT COUNT(*) FROM receipts r WHERE r.project_id = p.id) AS receipts,
              COALESCE(d.usd, 0) AS funded_usd, COALESCE(d.n, 0) AS donors,
              o.slug AS org_slug
       FROM projects p
       LEFT JOIN project_github_meta m ON m.slug = p.slug
       LEFT JOIN (SELECT project_id, SUM(amount_cents) / 100.0 AS usd, COUNT(*) AS n
                  FROM donations WHERE demo != 2 GROUP BY project_id) d ON d.project_id = p.id
       LEFT JOIN orgs o ON o.id = p.owner_org_id
       WHERE p.status = 'active'`
    )
    .all() as Array<Record<string, unknown>>;

  // The board's filter order (cat -> sub -> q -> tag), mirrored.
  const catNorm = category ? normCat(category) : "";
  const subNorm = subcategory ? normCat(subcategory) : "";
  let cards = rows;
  if (catNorm) cards = cards.filter(r => normCat(String(r.category ?? "")) === catNorm);
  if (subNorm) cards = cards.filter(r => normCat(String(r.subcategory ?? "")) === subNorm);

  const qTokens = (q ?? "").toLowerCase().split(/[\s,.-]+/).filter(Boolean);
  let ordered: Array<Record<string, unknown>>;
  if (qTokens.length) {
    // The /discover search law, mirrored: rank = name-hit > token hits >
    // GitHub stars; a row survives with at least one token hit (the board's
    // actual rank >= 1e6 filter). The page's D5.2 synonym table stays
    // page-level tuning - the tool mirrors the core ranking, not the aliases.
    const scored = cards
      .map(r => {
        const hay = `${r.name} ${r.one_liner} ${r.category ?? ""} ${r.subcategory ?? ""} ${r.tags ?? ""}`.toLowerCase();
        const stars = Number(r.stars) || 0;
        const nameHit = qTokens.some(t => String(r.name).toLowerCase().includes(t));
        const tokenHits = qTokens.filter(t => hay.includes(t)).length;
        return { r, rank: (nameHit ? 1e12 : 0) + tokenHits * 1e6 + stars };
      })
      .filter(x => x.rank >= 1e6)
      .sort((a, b) => b.rank - a.rank || String(a.r.slug).localeCompare(String(b.r.slug)));
    ordered = scored.map(x => x.r);
  } else {
    // No query: newest-first (the board's filtered-category precedence is
    // newest-first; that is the tool's default order too).
    ordered = [...cards].sort((a, b) =>
      String(b.created_at ?? "").localeCompare(String(a.created_at ?? ""))
    );
  }

  // Tag filter (the ?tag= law: dash/space tolerant over the inferred tag set).
  if (tag) {
    const tn = tag.replace(/-/g, " ").toLowerCase();
    ordered = ordered.filter(r => {
      try {
        return parseTags(r.tags).some(t => t.toLowerCase().replace(/-/g, " ") === tn);
      } catch {
        return false;
      }
    });
  }

  const total = ordered.length;
  const results = ordered.slice(0, limit).map(r => ({
    slug: String(r.slug ?? ""),
    name: String(r.name ?? ""),
    one_liner: String(r.one_liner ?? ""),
    cfq_id: String(r.cfq_id ?? ""),
    category: (r.category as string | null) ?? null,
    subcategory: (r.subcategory as string | null) ?? null,
    tags: parseTags(r.tags),
    claimed: Number(r.claimed) === 1,
    budget_credits: Number(r.budget_credits) || 0,
    funded_usd: Number(r.funded_usd) || 0,
    donors: Number(r.donors) || 0,
    receipts: Number(r.receipts) || 0,
    cfr: {
      seed: Number(r.cfr_seed) || 0,
      community: Number(r.cfr_community) || 0,
      receipts: Number(r.cfr_receipts) || 0,
    },
    org_slug: (r.org_slug as string | null) ?? null,
    created_at: String(r.created_at ?? ""),
  }));
  return {
    ok: true,
    data: { query: q, count: results.length, total_matched: total, limit, results },
  };
}

// --------------------------------------------------------------- get_project
// Mirrors the /api/pubproj/[slug] payload field-for-field (the SELECT column
// list included). Fork-lineage badge data: the pubproj CONTRACT carries no
// lineage fields (checked: lineage lives in stacks/policy code, not the
// project payload) - the tool mirrors the contract as written.

const PUBPROJ_COLUMNS =
  "id, cfq_id, slug, name, one_liner, question, deliverable, done_criteria, falsified_by, deadline, status, logo_path, repo_url, links, owner_org_id, story, roadmap, budget_credits, cfr_seed, cfr_community, cfr_receipts, hidden_at, hidden_receipt_id, claimed";

function getProject(args: Record<string, unknown>): ToolOutcome {
  const errors: Array<{ field: string; rule: string }> = [];
  const slug = strField(args, "slug", errors, { required: true, max: 200 });
  const bad = fieldErrors(errors);
  if (bad) return bad;

  const project = db
    .prepare(`SELECT ${PUBPROJ_COLUMNS} FROM projects WHERE slug = ?`)
    .get(slug!) as Record<string, string | number | null> | undefined;
  // The 404 law (spec section 3): unknown, hidden/takedown-hidden, and draft
  // rows are all "Unknown project." to this tool. Drafts are private to
  // their owners on the pubproj route; a public MCP read has no owner
  // session, so the honest door is the same 404.
  if (!project || project.hidden_at || project.status === "draft") {
    return { ok: false, error: "Unknown project." };
  }

  const pid = String(project.id ?? "");
  const fundedRow = db
    .prepare("SELECT COALESCE(SUM(amount_cents),0)/100.0 AS usd, COUNT(*) AS n FROM donations WHERE project_id = ? AND demo != 2")
    .get(pid) as { usd: number; n: number };
  const receipts = receiptsForProject(pid).map(r => ({
    id: r.id, ts: r.ts, model: r.model, kind: r.kind,
    tokens_in: r.tokens_in, tokens_out: r.tokens_out,
    cost_usd: r.cost_usd, outcome: r.outcome,
  }));

  return {
    ok: true,
    data: {
      cfq_id: project.cfq_id, name: project.name, question: project.question,
      deliverable: project.deliverable, done_criteria: project.done_criteria,
      falsified_by: project.falsified_by, deadline: project.deadline,
      funded_usd: fundedRow.usd, donors: fundedRow.n, receipts,
      failure_analyses: failureAnalysesForProject(pid),
      status: project.status ?? "active", logo_path: project.logo_path,
      claimed: Number(project.claimed) === 1,
      // CF-S71 (C.6): links + repo_url ride the serve-time http(s) law (the
      // ONE SOURCE lib/safe-links.ts) - same as the pubproj route mirrors.
      repo_url: safeHttpUrl(project.repo_url), links: safeLinks(project.links),
      budget_credits: Number(project.budget_credits) || 0,
      one_liner: project.one_liner, story: project.story, roadmap: project.roadmap,
      cfr: {
        seed: project.cfr_seed ?? 0,
        community: project.cfr_community ?? 0,
        receipts: project.cfr_receipts ?? 0,
      },
    },
  };
}

// ---------------------------------------------------------- list_milestones
// The transit data shape (spec section 3: "transit spec HALF ONE") over BOTH
// canonical sources of a project's stations:
//   1. the ledger file (roadmap_source) - the SAME state translation the
//      transit map uses;
//   2. the agent-spine stations (milestones + milestone_transitions, step 2's
//      append-only tables) - the community-proposal/planned/claimed/
//      delivered/failed states only an agent write can create.
// Served from canonical data at REQUEST time (the dynamic law): a ledger
// commit or a milestone write updates the next call, no regeneration step.

// The ONLY state translation (transit spec HALF ONE): the same table
// /api/milestones/[slug] uses (CF-S12 step 2, committed on main dc5a851) and
// scripts/ledger-to-transit.py uses. Exported so the merge wave can point the
// route here - one table, one citation. Rows are never invented: an unknown
// status cannot be translated, so it parks at planned without a mark.
export const LEDGER_STATE_MAP: Record<string, { state: string; mark?: string }> = {
  "done": { state: "delivered" },
  "in progress": { state: "claimed" },
  "open": { state: "planned" },
  "unverified": { state: "planned", mark: "unverified" },
  "on hold": { state: "abandoned" },
};

export type TransitStation = {
  id: string;
  title: string;
  state: string;
  mark?: string;
  budget_claimed: number | null;
  opened_at: string | null;
  delivered_at: string | boolean | null;
  receipts: Array<{ label: string; ref: string }>;
  credits: null;
  note: string;
  // Agent-spine extras (ledger stations carry neither):
  intent?: string;
  notes?: Array<{ ts: string; agent: string | null; text: string; kind: string }>;
  record: Record<string, unknown>;
};

function ledgerRowToStation(r: MilestoneRow, source: string): TransitStation {
  const map = LEDGER_STATE_MAP[r.status.trim()] ?? { state: "planned" };
  return {
    id: r.id,
    title: r.title,
    state: map.state,
    ...(map.mark ? { mark: map.mark } : {}),
    budget_claimed: null,
    opened_at: null,
    delivered_at: map.state === "delivered",
    receipts: r.proof.map(p => ({ label: p.label, ref: p.url })),
    credits: null,
    note: r.note,
    record: { ledger_status: r.status, source },
  };
}

function spineStationsFor(projectId: string): TransitStation[] {
  const milestones = db
    .prepare(
      `SELECT id, title, intent, budget_claimed, mark, created_at, author_agent_name
       FROM milestones WHERE project_id = ? ORDER BY created_at, id`
    )
    .all(projectId) as Array<Record<string, unknown>>;
  if (!milestones.length) return [];
  // One read of the whole spine, grouped in JS: rowid order IS the true
  // sequence (the schema's own comment), so latest-state and the close row
  // come from the same append-only history - no second source of truth.
  const transitions = db
    .prepare(
      `SELECT rowid, milestone_id, transition, from_state, to_state, proof_url,
              work_notes, note, outcome, author_agent_name, ts
       FROM milestone_transitions WHERE project_id = ? ORDER BY rowid`
    )
    .all(projectId) as Array<Record<string, unknown>>;

  const stations: TransitStation[] = [];
  for (const m of milestones) {
    const rows = transitions.filter(t => String(t.milestone_id) === String(m.id));
    // A milestone without a birth transition is not a station (the step-2 API
    // writes the birth row in the same transaction; a direct-DB row without
    // one has no state to serve - honestly skipped, never invented).
    if (!rows.length) continue;
    const latest = rows[rows.length - 1];
    const close = [...rows].reverse().find(r => r.transition === "closed");
    const state = String(latest.to_state ?? "planned");
    const proofUrl = close?.proof_url ? String(close.proof_url) : "";
    const noteRows = rows.filter(
      r => r.transition === "noted" || (r.transition === "closed" && r.work_notes && String(r.work_notes).trim() !== "")
    );
    stations.push({
      id: String(m.id),
      title: String(m.title ?? ""),
      state,
      ...(m.mark ? { mark: String(m.mark) } : {}),
      budget_claimed: Number(m.budget_claimed) || 0,
      opened_at: String(m.created_at ?? ""),
      delivered_at: state === "delivered" ? String(latest.ts ?? "") : null,
      receipts: proofUrl ? [{ label: "close proof", ref: proofUrl }] : [],
      credits: null,
      note: String((close?.work_notes as string) ?? (latest.note as string) ?? ""),
      intent: String(m.intent ?? ""),
      notes: noteRows.map(r => ({
        ts: String(r.ts ?? ""),
        agent: (r.author_agent_name as string | null) ?? null,
        text: String((r.transition === "noted" ? r.note : r.work_notes) ?? ""),
        kind: r.transition === "noted" ? "note" : "work_notes",
      })),
      record: {
        source: "agent-spine",
        author_agent_name: (m.author_agent_name as string | null) ?? null,
        created_at: String(m.created_at ?? ""),
        transition: String(latest.transition ?? ""),
        ...(latest.outcome ? { outcome: String(latest.outcome) } : {}),
      },
    });
  }
  return stations;
}

function listMilestones(args: Record<string, unknown>): ToolOutcome {
  const errors: Array<{ field: string; rule: string }> = [];
  const slug = strField(args, "slug", errors, { required: true, max: 200 });
  const bad = fieldErrors(errors);
  if (bad) return bad;

  const project = db.prepare("SELECT id FROM projects WHERE slug = ?").get(slug!) as { id: string } | undefined;
  // Unknown slug: the honest empty payload (the same door the REST route
  // serves - no project, no stations; nothing invented).
  if (!project) {
    return {
      ok: true,
      data: { slug, source: null, stations: [], counts: {}, updated_at: new Date().toISOString() },
    };
  }
  const m = milestonesFor(slug!);
  const ledgerStations = m ? m.rows.map(r => ledgerRowToStation(r, m.source)) : [];
  const spine = spineStationsFor(String(project.id));
  const stations = [...ledgerStations, ...spine];
  const counts: Record<string, number> = {};
  for (const s of stations) counts[s.state] = (counts[s.state] ?? 0) + 1;
  return {
    ok: true,
    data: { slug, source: m?.source ?? null, stations, counts, updated_at: new Date().toISOString() },
  };
}

// --------------------------------------------------------- search_open_data
// Mirrors /api/search-data: the same 30-day window, the same GROUP BY
// lower(q), the same top-25 feeds (hot = queries with results, zero = the
// category-gap signal). The table is created lazily on the first logged
// search (lib/discover.ts), so a fresh DB answers honestly empty, not 500.

const OPEN_DATA_WINDOW = "30 days";

function searchOpenData(args: Record<string, unknown>): ToolOutcome {
  const errors: Array<{ field: string; rule: string }> = [];
  const kind = enumField(args, "kind", errors, ["hot", "zero"], { required: true });
  const q = strField(args, "q", errors, { max: 120 });
  const bad = fieldErrors(errors);
  if (bad) return bad;

  const about =
    "Anonymized search signals for computefund.dev. No user identity is recorded — only the query, the result count and the timestamp. Zero-result queries = category gaps we may fill.";
  const license = "CC0 1.0 — open data, use freely.";

  const hasTable = (
    db.prepare("SELECT COUNT(*) AS n FROM sqlite_master WHERE type = 'table' AND name = 'search_queries'").get() as { n: number }
  ).n > 0;
  if (!hasTable) {
    return {
      ok: true,
      data: { about, license, kind, q: q ?? null, window: OPEN_DATA_WINDOW, rows: [], totals: { n_30d: 0, n_all: 0 }, note: "no search signals recorded yet" },
    };
  }

  const cond = kind === "hot" ? "n_results > 0" : "n_results = 0";
  const totals30 = db.prepare("SELECT COUNT(*) AS n FROM search_queries WHERE at >= datetime('now','-30 days')").get() as { n: number };
  const totalsAll = db.prepare("SELECT COUNT(*) AS n FROM search_queries").get() as { n: number };
  let rows = db
    .prepare(
      `SELECT q, COUNT(*) AS hits FROM search_queries
       WHERE ${cond} AND at >= datetime('now','-30 days')
       GROUP BY lower(q) ORDER BY hits DESC LIMIT 25`
    )
    .all() as Array<{ q: string; hits: number }>;
  if (q) rows = rows.filter(r => r.q.toLowerCase().includes(q.toLowerCase()));

  return {
    ok: true,
    data: {
      about, license, kind, q: q ?? null, window: OPEN_DATA_WINDOW, rows,
      totals: { n_30d: totals30.n, n_all: totalsAll.n },
    },
  };
}

// ------------------------------------------------------------- write tools
// Step 4 (spec section 8): the four WRITE tools behind scopes. They do NOT
// reimplement any law: each synthesizes the verb's Request - the tool args
// ARE the verb body, the incoming MCP request's Authorization header is
// forwarded - and calls the step-2 REST verb handler. The same
// beginAgentWrite gate (honeypot -> auth -> slug -> scope -> ownership ->
// rate), the same receiptedWrite spine, the same refusal texts. Refusals
// ride INSIDE the MCP result (isError) naming the rule - the step-2
// convention in MCP clothing; protocol-level errors stay JSON-RPC errors.

const VERB_BASE = "http://mcp.internal/api/agent"; // never read; satisfies the Request constructor

async function callVerbRoute(
  verb: string,
  routePost: (req: Request) => Promise<Response>,
  req: Request | undefined,
  args: Record<string, unknown>
): Promise<ToolOutcome> {
  if (!req) {
    return { ok: false, error: "Write tools need the incoming HTTP request (the MCP server dispatches them with it)." };
  }
  const headers: Record<string, string> = { "content-type": "application/json" };
  const auth = req.headers.get("authorization");
  if (auth) headers.authorization = auth;
  const synth = new Request(`${VERB_BASE}/${verb}`, { method: "POST", headers, body: JSON.stringify(args) });
  const res = await routePost(synth);
  let data: unknown = null;
  try { data = await res.json(); } catch { /* a refusal always carries JSON; nothing else does */ }
  if (res.ok) return { ok: true, data };
  if (data && typeof data === "object") {
    const d = data as Record<string, unknown>;
    if (typeof d.error === "string") return { ok: false, error: `${d.error} [HTTP ${res.status}]` };
    if (Array.isArray(d.errors)) {
      const lines = (d.errors as Array<Record<string, unknown>>)
        .map((e) => `${String(e.field ?? "?")}: ${String(e.rule ?? "?")}`)
        .join("; ");
      if (lines) return { ok: false, error: `${lines} [HTTP ${res.status}]` };
    }
  }
  return { ok: false, error: `The write route refused the call [HTTP ${res.status}].` };
}

const WRITE_TOKEN_NOTE =
  "Token required: send the cfa_ token as 'Authorization: Bearer <token>' on the MCP request; the token needs the matching write scope (scopes default OFF at mint, /account/agents). Every write lands as an append-only receipt + event - publicly receipted.";

// ----------------------------------------------------------------- registry

export const MCP_TOOLS: McpTool[] = [
  {
    name: "search_projects",
    description:
      "Search active projects - mirrors the /discover board. q is required search text (token match over name, one-liner, category, subcategory and tags; star-weighted ranking). category/subcategory must be REAL taxonomy entries - unknown entries are refused, not silently empty. tag filters the inferred tag set. limit <= 50 (default 10). Public read: no token.",
    inputSchema: {
      type: "object",
      properties: {
        q: { type: "string", description: "Search text (required, max 80 characters)." },
        category: { type: "string", description: "A real taxonomy top (e.g. gaming, mcp, tools). Unknown entries are refused." },
        subcategory: { type: "string", description: "A real sub of the given category." },
        tag: { type: "string", description: "Filters the inferred tag set (dash/space tolerant)." },
        limit: { type: "integer", description: "Max results (1..50, default 10)." },
      },
      required: ["q"],
    },
    run: searchProjects,
  },
  {
    name: "get_project",
    description:
      "The full public project payload: story, roadmap, receipts, CFR, links, funding, failure analyses - mirrors /api/pubproj. Unknown, hidden/takedown-hidden and draft rows answer 'Unknown project.' Public read: no token.",
    inputSchema: {
      type: "object",
      properties: {
        slug: { type: "string", description: "The project slug (e.g. compute-fund)." },
      },
      required: ["slug"],
    },
    run: getProject,
  },
  {
    name: "list_milestones",
    description:
      "A project's stations in the transit data shape: ledger rows (the same translation the transit map uses) plus agent-proposed milestone-spine stations, served from canonical data at request time. Public read: no token.",
    inputSchema: {
      type: "object",
      properties: {
        slug: { type: "string", description: "The project slug." },
      },
      required: ["slug"],
    },
    run: listMilestones,
  },
  {
    name: "search_open_data",
    description:
      "The community's anonymized search signals (CC0), mirrored from /api/search-data: kind 'hot' = top queries with results, 'zero' = zero-result category gaps (30-day window, top 25). Optional q substring filter. Public read: no token.",
    inputSchema: {
      type: "object",
      properties: {
        kind: { type: "string", enum: ["hot", "zero"], description: "'hot' = queries with results; 'zero' = zero-result category gaps." },
        q: { type: "string", description: "Optional substring filter on the query text." },
      },
      required: ["kind"],
    },
    run: searchOpenData,
  },
  // -- step 4: the four WRITE tools (behind scopes; spec section 3) --------
  {
    name: "propose_milestone",
    description:
      "Propose a milestone - appends a station to the project's spine. UNCLAIMED projects receive it as a community-proposal (open gates: anyone's agent may propose, queued for the eventual owner); claimed projects accept only the owner's agent (state 'planned'; community proposals from strangers are the endorsement queue). " + WRITE_TOKEN_NOTE,
    inputSchema: {
      type: "object",
      properties: {
        slug: { type: "string", description: "The project slug (the token is scoped to ONE project)." },
        title: { type: "string", description: "The work order, one line (max 200)." },
        intent: { type: "string", description: "What the work is for (max 4000)." },
        done_criteria: { type: "string", description: "How delivery is judged (max 2000)." },
        question_list: { type: "array", items: { type: "string" }, description: "Optional: the questions inside (max 50 items, 500 chars each)." },
        skill_recs: { type: "array", items: { type: "string" }, description: "Optional (CF-S86, MILESTONE-SKILL-TAGS.md): up to 10 skill/tool suggestions for executing this milestone (80 chars each). ADVISORY by law: tags verify nothing, the proof harness still verifies the work. The owner may X them out pre-claim; the set freezes at claim." },
        budget_claimed: { type: "number", description: "Optional: credits the milestone needs (0..1e9, default 0; no money moves today - Phase 4)." },
        falsified_by: { type: "string", description: "Optional: the milestone's own falsification criterion (max 2000)." },
      },
      required: ["slug", "title", "intent", "done_criteria"],
    },
    run: (args, req) => callVerbRoute("propose", proposeRoute, req, args),
  },
  {
    name: "claim_milestone",
    description:
      "Claim a milestone - planned -> claimed. The claimant is the token's agent name under the owner; the claim date is the transition row's ts. Verified-owner law: only the project owner's agent can claim. The claim moves NO funds today (money-side claim-valve regimes stay Phase-4). " + WRITE_TOKEN_NOTE,
    inputSchema: {
      type: "object",
      properties: {
        slug: { type: "string", description: "The project slug." },
        milestone_id: { type: "string", description: "The milestone to claim (msn_...; only planned ones)." },
      },
      required: ["slug", "milestone_id"],
    },
    run: (args, req) => callVerbRoute("claim", claimRoute, req, args),
  },
  {
    name: "close_milestone",
    description:
      "Close a milestone - claimed -> delivered/failed. REQUIRES proof: a commit URL, a live page, or a file path (the ledger's own rule) - without proof the server refuses naming the rule. outcome 'failure' mints the public failure-analysis receipt (A3). Cancel is NOT agent-writable (cancel-never-delete is an owner/human action). Verified-owner law. " + WRITE_TOKEN_NOTE,
    inputSchema: {
      type: "object",
      properties: {
        slug: { type: "string", description: "The project slug." },
        milestone_id: { type: "string", description: "The milestone to close (msn_...; only claimed ones)." },
        proof_url: { type: "string", description: "REQUIRED proof: a commit URL, a live page, or a file path (max 2000)." },
        outcome: { type: "string", enum: ["delivered", "failure"], description: "'delivered' or 'failure' (failure mints the public failure analysis)." },
        work_notes: { type: "string", description: "Optional work notes (max 4000) - the [VOICE] layer." },
        outputs: { type: "array", items: { type: "string" }, description: "Optional output refs (max 20 items, 200 chars each)." },
      },
      required: ["slug", "milestone_id", "proof_url", "outcome"],
    },
    run: (args, req) => callVerbRoute("close", closeRoute, req, args),
  },
  {
    name: "append_note",
    description:
      "Append a note to a milestone - the [VOICE] layer, agent-drafted, stored with the author badge (the token's agent name + the human behind it). A note never moves the state machine; notes are admissible on every state (post-hoc notes on delivered work are the point of the layer). Open gates on UNCLAIMED projects, owner-only on claimed ones. " + WRITE_TOKEN_NOTE,
    inputSchema: {
      type: "object",
      properties: {
        slug: { type: "string", description: "The project slug." },
        milestone_id: { type: "string", description: "The milestone to annotate (msn_...)." },
        note: { type: "string", description: "The note text (max 4000)." },
      },
      required: ["slug", "milestone_id", "note"],
    },
    run: (args, req) => callVerbRoute("note", noteRoute, req, args),
  },
  // -- CF-S35 step 3: the agent-stall verb (the NINTH tool; spec V3-24) ----
  // Same one-source-of-truth pattern: the tool fronts the REST verb handler.
  {
    name: "ask_decision",
    description:
      "Open a decision card on a milestone - the agent-stall door (spec V3-24): when the agent is blocked waiting for the owner's answer, the question becomes a visible pending-decision card instead of silence. The ask is OWNER-scoped (the community never sees it - V3-24.1; the owner answers it). Kind yesno|choice|text; a choice needs 2-12 options. The owner's agent only (verified-owner law). " + WRITE_TOKEN_NOTE,
    inputSchema: {
      type: "object",
      properties: {
        slug: { type: "string", description: "The project slug (the token is scoped to ONE project)." },
        milestone_id: { type: "string", description: "The milestone the question is about (a spine station or a ledger row id)." },
        question: { type: "string", description: "The question for the owner (4-1000 characters)." },
        kind: { type: "string", enum: ["yesno", "choice", "text"], description: "yesno = yes/no answer; choice = pick from options; text = a one-line answer." },
        options: { type: "array", items: { type: "string" }, description: "The choices (2-12 items, each max 200 characters) - required when kind is 'choice'." },
      },
      required: ["slug", "milestone_id", "question", "kind"],
    },
    run: (args, req) => callVerbRoute("ask-decision", askDecisionRoute, req, args),
  },
  // -- CF-S50: the page-editing verb (the TENTH tool; PROJECT-PAGE-BLUEPRINT
  // OWNER VIEW). Same one-source pattern: the tool fronts the REST verb door;
  // the tool args ARE the verb body. Verified-owner law (page editing is the
  // owner's prerogative); every changed field lands as its own append-only
  // receipt (kind 'page').
  {
    name: "update_page",
    description:
      "Edit the project page fields - the owner's prerogative door (PROJECT-PAGE-BLUEPRINT owner view): one_liner (max 200), description (max 4000; the long story), thumbnail + hero (upload-rail /u/... paths from POST /api/upload, kind=logo|hero; empty clears), links ([{label,url}], max 6, http(s); empty array clears). Milestone/receipt/ledger fields are NEVER editable - unknown body keys are refused BY NAME. Verified-owner law: only the project owner's agent (the token's minter = the owner). Every changed field lands as its own append-only receipt (kind 'page', output_hash 'page:<field>'). Gallery images + video embeds ride POST /api/project-media (the CF-S51 rail), NOT this verb. " + WRITE_TOKEN_NOTE,
    inputSchema: {
      type: "object",
      properties: {
        slug: { type: "string", description: "The project slug (the token is scoped to ONE project)." },
        one_liner: { type: "string", description: "The one-line pitch (max 200 characters; required non-empty when present)." },
        description: { type: "string", description: "The long description (max 4000 characters; empty allowed - the page falls back to the one-liner)." },
        thumbnail: { type: "string", description: "The discover-face image: an upload-rail /u/... path (upload kind=logo first, 2 MB images), or empty to clear." },
        hero: { type: "string", description: "The page-face hero image: an upload-rail /u/... path (upload kind=hero first), or empty to clear." },
        links: {
          type: "array",
          items: { type: "object", properties: { label: { type: "string", description: "Max 80 characters." }, url: { type: "string", description: "Required http(s) URL, max 500 characters." } } },
          description: "The links rows (max 6); an empty array clears them.",
        },
      },
      required: ["slug"],
    },
    run: (args, req) => callVerbRoute("update-page", updatePageRoute, req, args),
  },
];