// CF-S50 (docs/ops/PROJECT-PAGE-BLUEPRINT.md OWNER VIEW): the owner-editing
// laws - ONE SOURCE (the family modular law: the owner door POST
// /api/project-page AND the agent verb POST /api/agent/update-page both
// import from here; nothing re-implements a law - the row's own text: "edits
// via manual form OR MCP verb 'update_page' - both through the same
// validation").
//
// The write law mirrors the openDecision precedent (lib/decisions.ts): a
// dedicated transaction (BEGIN IMMEDIATE) + its OWN receipt stream - the
// CF-S35 interpretation (b) verbatim: "the events CHECK law is milestone
// kinds - decision mutations stamp receipts (the step-1 precedent), no events
// row". Page edits are the same non-milestone shape: receipts.kind is FREE
// TEXT (schema.sql:64 - 'decision' already rides it), so one receipt PER
// changed field (output_hash 'page:<field>' - the descriptive-ref precedent)
// lands in ONE transaction and NO events row is written (the events CHECK
// stays untouched - no rebuild). receiptedWrite itself is NOT used here: it
// requires milestoneId + writes kind 'milestone' + an events row (the agent
// verb spine's shape), which the receipt-only law rules out for page edits.
//
// FIELD MAPPING OF RECORD (blueprint labels -> columns, the claim note):
//   one_liner   -> projects.one_liner   (exists, NOT NULL)
//   description -> projects.story       (the existing long-description column
//                                        the public pages render)
//   thumbnail   -> projects.logo_path   (the discover face; upload kind=logo)
//   hero        -> projects.hero_path   (NEW drift column; upload kind=hero)
//   links       -> projects.links       (JSON [{label,url}], cap 6 - the law
//                                        is NEW at this door; the legacy
//                                        setProjectFields carries no cap)
// Gallery images + video embeds are NOT fields of this lib: they ride the
// CF-S51 media rail (POST /api/project-media - the /u/ path law + GALLERY_CAP
// 12 + the oEmbed whitelist), reused untouched.
//
// THE NEGATIVE LAW (the row: "milestone/receipt/ledger NEVER editable from
// the dashboard"): the field allowlist below IS the law - validatePageEdits
// refuses every other body key with 422 (the errors-array convention), so
// no door can ever be talked into writing a spine column.
import { db, newId, insertReceipt } from "./db";
import { GALLERY_PATH_RE } from "./oembed";

export const ONE_LINER_MAX = 200;
export const STORY_MAX = 4000;
export const LINKS_CAP = 6;
export const LINK_LABEL_MAX = 80;
export const LINK_URL_MAX = 500;

export const PAGE_FIELDS = ["one_liner", "description", "thumbnail", "hero", "links"] as const;
export type PageField = (typeof PAGE_FIELDS)[number];

// field label -> projects column (the mapping of record above).
const FIELD_COLUMN: Record<PageField, string> = {
  one_liner: "one_liner",
  description: "story",
  thumbnail: "logo_path",
  hero: "hero_path",
  links: "links",
};

export type PageEditErrors = Array<{ field: string; rule: string }>;

// The validated change set: field label -> the value to store (string; links
// stored as its JSON; a cleared path/links stored as NULL).
export type PageChanges = Partial<Record<PageField, string>>;

// One validation source for BOTH doors. Unknown body keys are refused BY
// NAME (the allowlist IS the negative law). Returns the errors array (empty
// = clean) + the changes it will write.
export function validatePageEdits(body: Record<string, unknown>): { errors: PageEditErrors; changes: PageChanges } {
  const errors: PageEditErrors = [];
  const changes: PageChanges = {};

  // The negative law: every body key beyond slug + the allowlist is refused.
  const allowed = new Set<string>(["slug", ...PAGE_FIELDS]);
  for (const key of Object.keys(body)) {
    if (!allowed.has(key)) {
      errors.push({
        field: key,
        rule: `not a page field - the allowlist is: ${PAGE_FIELDS.join(", ")} (milestone/receipt/ledger fields are NEVER editable from the dashboard)`,
      });
    }
  }

  const oneLiner = body.one_liner;
  if (oneLiner !== undefined && oneLiner !== null) {
    if (typeof oneLiner !== "string") {
      errors.push({ field: "one_liner", rule: "must be a string" });
    } else {
      const t = oneLiner.trim();
      if (t.length === 0) errors.push({ field: "one_liner", rule: `required non-empty (max ${ONE_LINER_MAX} characters)` });
      else if (t.length > ONE_LINER_MAX) errors.push({ field: "one_liner", rule: `max ${ONE_LINER_MAX} characters (got ${t.length})` });
      else changes.one_liner = t;
    }
  }

  const description = body.description;
  if (description !== undefined && description !== null) {
    if (typeof description !== "string") {
      errors.push({ field: "description", rule: "must be a string" });
    } else if (description.length > STORY_MAX) {
      errors.push({ field: "description", rule: `max ${STORY_MAX} characters (got ${description.length})` });
    } else {
      changes.description = description.trim(); // empty allowed (the page falls back to the one-liner)
    }
  }

  // thumbnail + hero: the upload-rail path law (ONE SOURCE: lib/oembed.ts's
  // GALLERY_PATH_RE - the /u/... shape the upload rail returns). Empty/null
  // clears; anything else must be a rail path.
  for (const field of ["thumbnail", "hero"] as const) {
    const v = body[field];
    if (v === undefined || v === null) continue;
    if (typeof v !== "string") {
      errors.push({ field, rule: "must be a string (an upload-rail /u/... path, or empty to clear)" });
      continue;
    }
    const t = v.trim();
    if (t === "") { changes[field] = ""; continue; } // empty = clear (stored NULL below)
    if (!GALLERY_PATH_RE.test(t)) {
      errors.push({ field, rule: "paths come from the upload rail (/u/...) - images are uploaded first (2 MB, png/jpg/webp/svg)" });
      continue;
    }
    changes[field] = t;
  }

  const links = body.links;
  if (links !== undefined && links !== null) {
    if (!Array.isArray(links)) {
      errors.push({ field: "links", rule: `must be an array of {label, url} (max ${LINKS_CAP})` });
    } else if (links.length > LINKS_CAP) {
      errors.push({ field: "links", rule: `max ${LINKS_CAP} links (got ${links.length})` });
    } else {
      const out: Array<{ label: string; url: string }> = [];
      let ok = true;
      links.forEach((l, i) => {
        if (!l || typeof l !== "object") { errors.push({ field: `links[${i}]`, rule: "must be {label, url}" }); ok = false; return; }
        const o = l as Record<string, unknown>;
        const label = typeof o.label === "string" ? o.label.trim() : "";
        const url = typeof o.url === "string" ? o.url.trim() : "";
        if (label.length > LINK_LABEL_MAX) { errors.push({ field: `links[${i}].label`, rule: `max ${LINK_LABEL_MAX} characters` }); ok = false; }
        if (url.length === 0 || url.length > LINK_URL_MAX) { errors.push({ field: `links[${i}].url`, rule: `required, max ${LINK_URL_MAX} characters` }); ok = false; return; }
        let u: URL;
        try { u = new URL(url); } catch { errors.push({ field: `links[${i}].url`, rule: "must be a valid http(s) URL" }); ok = false; return; }
        if (u.protocol !== "https:" && u.protocol !== "http:") { errors.push({ field: `links[${i}].url`, rule: "must be an http(s) URL" }); ok = false; return; }
        out.push({ label, url });
      });
      if (ok) changes.links = out.length ? JSON.stringify(out) : ""; // empty = clear (stored NULL below)
    }
  }

  return { errors, changes };
}

// The event text the row names ('owner <id> edited <field>'; cf CF-S48
// reassignment pattern). The agent path names the instrument honestly.
// ONE SOURCE for the wording.
export function pageEditEventText(userId: string, field: PageField, agentName: string | null): string {
  return agentName
    ? `owner ${userId} edited ${field} via agent ${agentName}`
    : `owner ${userId} edited ${field}`;
}

// THE WRITE (both doors land here - the owner door passes tokenId null +
// model 'owner-voice' (the CF-S48 sibling attribution); the agent verb door
// passes its token id + the 'agent-protocol' default). ONE transaction: every
// changed field = one UPDATE + one append-only receipt (kind 'page',
// output_hash 'page:<field>', milestone_id NULL - page edits are never
// milestone-bound); the caller runs inside withProjectWriteLock.
export function pageEditWrite(a: {
  projectId: string;
  cfqId: string;
  userId: string;
  agentName: string | null;
  tokenId: string | null;
  model?: string;
  changes: PageChanges;
}): { receiptIds: string[]; events: string[]; fields: PageField[] } {
  const receiptIds: string[] = [];
  const events: string[] = [];
  const fields = Object.keys(a.changes) as PageField[];
  const model = a.model ?? (a.tokenId ? "agent-protocol" : "owner-voice");
  db.exec("BEGIN IMMEDIATE");
  try {
    for (const field of fields) {
      const column = FIELD_COLUMN[field];
      const raw = a.changes[field] ?? "";
      // empty string = clear -> NULL (honest absence: the column carries no
      // empty-string sentinel; the public pages already fall back).
      const value = raw === "" ? null : raw;
      db.prepare(`UPDATE projects SET ${column} = ? WHERE id = ?`).run(value, a.projectId);
      const receiptId = newId("rcp");
      insertReceipt({
        id: receiptId,
        project_id: a.projectId,
        cfq_id: a.cfqId,
        ts: new Date().toISOString(),
        model,
        kind: "page", // FREE TEXT (schema.sql:64) - the CF-S50 receipt stream
        tokens_in: 0,
        tokens_out: 0,
        cost_usd: 0,
        outcome: "success",
        output_hash: `page:${field}`, // the descriptive-ref precedent
        api_key_id: null,
        agent_token_id: a.tokenId, // NULL = the human/system path (schema law)
        milestone_id: null, // page edits are NEVER milestone-bound
      });
      receiptIds.push(receiptId);
      events.push(pageEditEventText(a.userId, field, a.agentName));
    }
    db.exec("COMMIT");
  } catch (e) {
    try { db.exec("ROLLBACK"); } catch { /* transaction already gone */ }
    throw e;
  }
  return { receiptIds, events, fields };
}