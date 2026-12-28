// CF-S36 EPICS (spec V3-23, the LOD law): zoom-level day/hour grouping of
// milestones on the map. Pure transform - visual-only, it never touches the
// ledger and never merges milestones (a milestone is one stone forever). The
// map payload lane (GET /api/milestones/[slug]) uses this at request time:
//   - zoom=week -> lens "day"  (each DAY's milestones collapse into a DAY epic)
//   - zoom=day  -> lens "hour" (hourly ones collapse into an HOUR epic)
// - an epic expands to the stone + the next zoom level (the client zooms in,
//   the platform serves the finer lens)
// - label law: "Epic - N milestones <when>"
// Honest absence by construction: stations with no usable timestamp stay
// stones (never invented days), empty input stays empty, singletons never
// become epics (a group of one is not an epic).

export type Stoneish = { id: string; title: string; at: string | null };

export type LodEpic = {
  kind: "epic";
  key: string;          // "day:2026-12-20" | "hour:2026-12-20T14" (the bucket id)
  label: string;        // "Epic - N milestones on 2026-12-20" / "... around YYYY-MM-DD HH:00"
  count: number;
  member_ids: string[]; // the stones the epic expands to (never removed)
};

export type LodStone = {
  kind: "stone";
  id: string;
  title: string;
  at: string | null;    // passed through verbatim or null (honest absence)
};

export type LodItem = LodEpic | LodStone;

export type EpicLens = "day" | "hour";

export const EPIC_MIN_MEMBERS = 2;

// zoom -> lens mapping of record (spec V3-23): the wide zoom groups coarser.
export function lensForZoom(zoom: string | null | undefined): EpicLens | null {
  if (zoom === "week") return "day";
  if (zoom === "day") return "hour";
  return null; // unknown or absent zoom = no epics (the default payload is untouched)
}

function bucketKey(lens: EpicLens, t: Date): string {
  const y = t.getUTCFullYear();
  const m = String(t.getUTCMonth() + 1).padStart(2, "0");
  const d = String(t.getUTCDate()).padStart(2, "0");
  const day = `${y}-${m}-${d}`;
  if (lens === "day") return `day:${day}`;
  const h = String(t.getUTCHours()).padStart(2, "0");
  return `hour:${day}T${h}`;
}

function bucketLabel(lens: EpicLens, key: string, count: number): string {
  if (lens === "day") {
    return `Epic - ${count} milestones on ${key.slice("day:".length)}`;
  }
  return `Epic - ${count} milestones around ${key.slice("hour:".length).replace("T", " ")}:00`;
}

function parseAt(at: string): Date | null {
  // ISO-8601 only; anything unusable = honest absence (never guessed).
  const t = new Date(at);
  if (Number.isNaN(t.getTime())) return null;
  return t;
}

// THE grouping transform of record. Deterministic: buckets ordered by time
// (buckets with no sortable representative fall to the end, input order kept),
// members in input order.
export function groupEpics(items: Stoneish[], lens: EpicLens): LodItem[] {
  const buckets = new Map<string, Stoneish[]>();
  const loose: LodStone[] = [];
  for (const it of items) {
    const t = it.at ? parseAt(it.at) : null;
    if (!t) {
      loose.push({ kind: "stone", id: it.id, title: it.title, at: it.at });
      continue;
    }
    const key = bucketKey(lens, t);
    const members = buckets.get(key);
    if (members) members.push(it);
    else buckets.set(key, [it]);
  }
  const out: LodItem[] = [];
  const epics: Array<{ key: string; sort: number; epic: LodEpic }> = [];
  for (const [key, members] of buckets) {
    // bucket time = the members' earliest usable timestamp (their representative)
    let sort = Infinity;
    for (const m of members) {
      const t = parseAt(m.at as string);
      if (t && t.getTime() < sort) sort = t.getTime();
    }
    if (members.length >= EPIC_MIN_MEMBERS) {
      out.push({
        kind: "epic",
        key,
        label: bucketLabel(lens, key, members.length),
        count: members.length,
        member_ids: members.map(m => m.id),
      });
      epics.push({ key, sort, epic: out[out.length - 1] as LodEpic });
    } else {
      for (const m of members) {
        loose.push({ kind: "stone", id: m.id, title: m.title, at: m.at });
      }
    }
  }
  // buckets (epics) first, in time order; then singletons in input order
  epics.sort((a, b) => a.sort - b.sort);
  return [...epics.map(e => e.epic), ...loose];
}

// The API shape the payload lane serves under ?zoom=week|day.
export type EpicsPayload = {
  lens: EpicLens;
  items: LodItem[];
  epics: number;          // how many day/hour epics exist (honest count)
  stones_total: number;   // the input length - grouping never loses a stone
};

export function epicsPayload(stations: Stoneish[], zoom: string | null | undefined): EpicsPayload | null {
  const lens = lensForZoom(zoom);
  if (!lens) return null;
  const items = groupEpics(stations, lens);
  return {
    lens,
    items,
    epics: items.filter(i => i.kind === "epic").length,
    stones_total: stations.length,
  };
}
