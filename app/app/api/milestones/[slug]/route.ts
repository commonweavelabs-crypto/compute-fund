import { NextResponse } from "next/server";
import { milestonesFor, type MilestoneRow } from "../../../../lib/milestones";
// CF-S86: the skill tags ride the card payload per station (ONE SOURCE read
// in lib/skill-tags; ledger rows carry none - honest absence, the ledger is
// the manual path).
import { attachSkillRecs } from "../../../../lib/skill-tags";
// CF-S36: the LOD grouping transform (this module's payload lane) - the
// pure groupEpics/epicsPayload laws live in lib/epics, never re-implemented.
import { epicsPayload } from "../../../../lib/epics";

// CF-S12 step 2: this route now serves TWO additive payloads over one ledger read:
//   1. the milestone-CARDS payload (unchanged, CF-S08): { source, rows }
//   2. the TRANSIT-MAP shape: { stations, counts, updated_at } — derived at
//      REQUEST time from the project's roadmap-source ledger (dynamic law: a
//      ledger commit updates the map with no manual regeneration step).
//
// State mapping (MILESTONE-TRANSIT-AGENT-SPEC, the ONLY translation; same table
// scripts/ledger-to-transit.py uses). Rows are never invented; an unknown
// status cannot be translated, so it parks at planned without a mark.
const STATE_MAP: Record<string, { state: Station["state"]; mark?: string }> = {
  "done": { state: "delivered" },
  "in progress": { state: "claimed" },
  "open": { state: "planned" },
  "unverified": { state: "planned", mark: "unverified" },
  "on hold": { state: "abandoned" },
};

// SHORT in-process cache (<60s): the map is dynamic but a station burst on
// focus should not re-parse the ledger mid-second. Bounded TTL, per slug.
type Station = {
  id: string;
  title: string;
  state: "delivered" | "claimed" | "planned" | "abandoned";
  mark?: string;
  // CF-S78: the status glyph IS COMPUTED SERVER-SIDE on the platform lane -
  // done = green check, in progress = the amber spinning-agent char, open =
  // the planned marker. The client renders what the server says (its local
  // GLYPH table is only the fallback for older payloads).
  status_glyph?: { glyph: string; color: "green" | "amber" | "planned" | "red" };
  budget_claimed: number | null;
  opened_at: string | null;
  delivered_at: string | boolean | null;
  receipts: Array<{ label: string; ref: string }>;
  credits: null;
  note: string;
  record: { ledger_status: string; source: string };
};
type TransitPayload = { stations: Station[]; counts: Record<string, number>; updated_at: string };

const CACHE_MS = 55_000;
const transitCache = new Map<string, { at: number; payload: TransitPayload }>();

// CF-S78: state -> status glyph (glyph = state, never color alone - the
// sanctioned text set; color tokens are server-named and stay CSS-resolved).
const STATUS_GLYPH: Record<Station["state"], Station["status_glyph"]> = {
  delivered: { glyph: "\u2713", color: "green" },   // done = green check
  claimed: { glyph: "\u27F3", color: "amber" },     // in progress = amber spinner
  planned: { glyph: "\u25CB", color: "planned" },   // open = planned marker
  abandoned: { glyph: "\u00D7", color: "red" },
};

function rowToStation(r: MilestoneRow, source: string): Station {
  // ledger statuses are lowercased by the parser; unknown -> planned, no mark
  const map = STATE_MAP[r.status.trim()] ?? { state: "planned" as const };
  return {
    id: r.id,
    title: r.title,
    state: map.state,
    status_glyph: STATUS_GLYPH[map.state],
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

function transitFor(slug: string): TransitPayload {
  const cached = transitCache.get(slug);
  const now = Date.now();
  if (cached && now - cached.at < CACHE_MS) return cached.payload;
  const m = milestonesFor(slug);
  const empty: TransitPayload = { stations: [], counts: {}, updated_at: new Date(now).toISOString() };
  if (!m) return empty;
  const stations = attachSkillRecs(m.rows.map(r => rowToStation(r, m.source))) as Station[];
  const counts: Record<string, number> = {};
  for (const s of stations) counts[s.state] = (counts[s.state] ?? 0) + 1;
  const payload: TransitPayload = { stations, counts, updated_at: new Date(now).toISOString() };
  transitCache.set(slug, { at: now, payload });
  return payload;
}

// Public, read-only: a project's milestone cards AND its transit map, read from
// its ledger file. Existing fields are untouched; the transit shape is additive.
export async function GET(req: Request, ctx: { params: Promise<{ slug: string }> }) {
  const { slug } = await ctx.params;
  const m = milestonesFor(slug);
  const transit = transitFor(slug);
  // CF-S36 (spec V3-23 LOD law): the additive epics payload keyed by the zoom
  // query param - zoom=week -> DAY epics, zoom=day -> HOUR epics; unknown or
  // absent zoom = no epics field (the default payload above stays byte-equal).
  // Pure read: the grouping never touches the ledger; stations without a
  // usable timestamp ride through as ungrouped stones (honest absence).
  let zoom: string | null = null;
  try {
    zoom = new URL(req.url).searchParams.get("zoom");
  } catch { zoom = null; }
  // map the station shape onto the transform's input (one mapping point):
  // at = the spine timestamp when the payload carries one; ledger-source
  // stations carry none and ride through as ungrouped stones (honest absence).
  const stoneish = transit.stations.map(s => ({
    id: s.id,
    title: s.title,
    at: typeof s.delivered_at === "string" ? s.delivered_at : (typeof s.opened_at === "string" ? s.opened_at : null),
  }));
  const epics = epicsPayload(stoneish, zoom);
  if (!m) return NextResponse.json({ source: null, rows: [], ...transit, transit_source: null, ...(epics ? { epics } : {}) });
  return NextResponse.json({ source: m.source, rows: m.rows, ...transit, ...(epics ? { epics } : {}) });
}
