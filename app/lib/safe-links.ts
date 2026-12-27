// CF-S71 (C.6): the links serve-time law - ONE SOURCE for every consumer.
//
// Stored link cells (projects.links JSON; projects.repo_url) are owner/DB
// input. The write door validates http(s) + caps (the CF-S50 page-edit law),
// but a HAND-EDITED DB cell could still hold javascript:/data:/file: - the
// serve-time re-filter (the oembed.ts precedent, verbatim law: "a stored
// value NEVER reaches the page unfiltered"; safeVideos drops off-whitelist
// cells at serve time) drops any non-http(s) url HERE, on every consumer.
//
// Consumers: the pubproj route (public project pages: the links row + the
// creator strip + repo_url) and the MCP tools (agent-facing serve). The
// creator dashboard's parseLinks feeds the owner's EDITOR FORM (form values,
// never hrefs) - private surface, the write law governs; recorded decision.

export type SafeLink = { label: string; url: string };

/** http(s)-only URL check - the oembed.ts parse law (URL parse + protocol
 * equality; javascript:/data:/file: fall through). Returns the raw string
 * (the write door owns shape/caps) or null when off-protocol/garbled. */
export function safeHttpUrl(raw: unknown): string | null {
  if (typeof raw !== "string" || raw.trim() === "") return null;
  let u: URL;
  try {
    u = new URL(raw);
  } catch {
    return null;
  }
  if (u.protocol !== "https:" && u.protocol !== "http:") return null;
  return raw;
}

/** Serve-time links law: lenient parse (garbled/hand-edited cell -> empty
 * list, never a throw - the safeLinks precedent) + http(s)-only re-filter
 * (an entry whose url is off-protocol is DROPPED, never served). */
export function safeLinks(raw: unknown): SafeLink[] {
  if (!raw) return [];
  let v: unknown;
  try {
    v = JSON.parse(String(raw));
  } catch {
    return [];
  }
  if (!Array.isArray(v)) return [];
  const out: SafeLink[] = [];
  for (const l of v) {
    if (!l || typeof l !== "object") continue;
    const o = l as Record<string, unknown>;
    const url = safeHttpUrl(o.url);
    if (!url) continue; // serve-time law: off-protocol cell -> dropped
    const label = typeof o.label === "string" ? o.label : "";
    out.push({ label, url });
  }
  return out;
}