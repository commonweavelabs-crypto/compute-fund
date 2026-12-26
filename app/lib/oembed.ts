// CF-S51: the media policy of record (docs/ops/PROJECT-PAGE-BLUEPRINT.md).
//
// VIDEO POLICY (blueprint, decided): embeds via an oEmbed WHITELIST
// (YouTube/Vimeo/Bilibili) - NEVER arbitrary iframes (security: no rogue
// scripts in a trusted page). The law implemented here:
//
//   1. parseEmbedUrl() accepts ONLY the whitelisted providers' canonical URL
//      shapes and returns a DERIVED embed URL built from the validated id.
//   2. The iframe src is ALWAYS the derived embedUrl - a stored/pasted URL is
//      never an iframe src. Both the write route (validate on submit) and the
//      public read (pubproj, re-filter at serve time) go through this ONE
//      source, so a hand-edited DB cell can never yield an iframe either.
//   3. Hosts are matched EXACTLY (parsed hostname equality) - lookalikes like
//      youtube.com.evil.com or notyoutube.com fall through to null.
//   4. Id shapes are strict: YouTube 11 chars of [A-Za-z0-9_-], Vimeo purely
//      numeric, Bilibili BV + 10 chars. No query-string passthrough - the
//      derived embed URL carries no attacker-controlled parameters.
//
// The gallery law lives here too (ONE source for both media routes):
// gallery images are upload-rail paths (/u/...) capped at 12 (the CF-S50
// field law; the blueprint's public view says 10-15, the owner-side 12 is
// the stricter write law - recorded in the CF-S51 row note).

export type EmbedProvider = "youtube" | "vimeo" | "bilibili";

export type Embed = {
  provider: EmbedProvider;
  id: string;
  /** the ONLY value ever placed in an iframe src */
  embedUrl: string;
};

const YT_ID = /^[A-Za-z0-9_-]{11}$/;
const VIMEO_ID = /^\d+$/;
const BV_ID = /^BV[0-9A-Za-z]{10}$/;

export function parseEmbedUrl(raw: unknown): Embed | null {
  if (typeof raw !== "string" || raw === "") return null;
  let u: URL;
  try {
    u = new URL(raw);
  } catch {
    return null;
  }
  if (u.protocol !== "https:" && u.protocol !== "http:") return null;
  const host = u.hostname.toLowerCase();

  // YouTube: watch?v= / /embed/ / /shorts/ / /live/ on youtube.com family,
  // or youtu.be/<id>. Embed domain = youtube-nocookie (privacy-enhanced).
  if (
    host === "youtube.com" || host === "www.youtube.com" || host === "m.youtube.com" ||
    host === "youtube-nocookie.com" || host === "www.youtube-nocookie.com"
  ) {
    const v = u.searchParams.get("v");
    if (v && YT_ID.test(v)) return { provider: "youtube", id: v, embedUrl: `https://www.youtube-nocookie.com/embed/${v}` };
    const m = u.pathname.match(/^\/(?:embed|shorts|live)\/([A-Za-z0-9_-]{11})\/?$/);
    if (m) return { provider: "youtube", id: m[1], embedUrl: `https://www.youtube-nocookie.com/embed/${m[1]}` };
    return null;
  }
  if (host === "youtu.be") {
    const m = u.pathname.match(/^\/([A-Za-z0-9_-]{11})\/?$/);
    if (m) return { provider: "youtube", id: m[1], embedUrl: `https://www.youtube-nocookie.com/embed/${m[1]}` };
    return null;
  }

  // Vimeo: vimeo.com/<numeric> or player.vimeo.com/video/<numeric>.
  if (host === "vimeo.com" || host === "www.vimeo.com") {
    const m = u.pathname.match(/^\/(\d+)\/?$/);
    if (m) return { provider: "vimeo", id: m[1], embedUrl: `https://player.vimeo.com/video/${m[1]}` };
    return null;
  }
  if (host === "player.vimeo.com") {
    const m = u.pathname.match(/^\/video\/(\d+)\/?$/);
    if (m) return { provider: "vimeo", id: m[1], embedUrl: `https://player.vimeo.com/video/${m[1]}` };
    return null;
  }

  // Bilibili: bilibili.com/video/BVxxxxxxxxxx.
  if (host === "bilibili.com" || host === "www.bilibili.com") {
    const m = u.pathname.match(/^\/video\/(BV[0-9A-Za-z]{10})\/?$/);
    if (m && BV_ID.test(m[1])) return { provider: "bilibili", id: m[1], embedUrl: `https://player.bilibili.com/player.html?bvid=${m[1]}` };
    return null;
  }

  return null;
}

// ---- the gallery law (ONE source for both media routes) ----------------------

export const GALLERY_CAP = 12;
/** upload-rail law: gallery paths come from /api/upload (public/u/<rand>.<ext>) */
export const GALLERY_PATH_RE = /^\/u\/[A-Za-z0-9._-]+$/;

export type GalleryItem = { path: string; caption?: string };
export type VideoItem = {
  url: string;
  title?: string;
  provenance?: "creator" | "platform";
};
export type ServedVideo = Embed & { title: string; provenance: "creator" | "platform" };

function strCap(v: unknown, cap: number): string {
  return typeof v === "string" ? v.slice(0, cap) : "";
}

/** Garbled/hand-edited cell -> empty list, never a throw (the safeLinks precedent). */
export function safeGallery(raw: unknown): GalleryItem[] {
  if (typeof raw !== "string" || raw === "") return [];
  let v: unknown;
  try {
    v = JSON.parse(raw);
  } catch {
    return [];
  }
  if (!Array.isArray(v)) return [];
  const out: GalleryItem[] = [];
  for (const it of v) {
    if (!it || typeof it !== "object") continue;
    const o = it as Record<string, unknown>;
    if (typeof o.path !== "string" || !GALLERY_PATH_RE.test(o.path)) continue;
    const item: GalleryItem = { path: o.path };
    const cap = strCap(o.caption, 200);
    if (cap) item.caption = cap;
    out.push(item);
  }
  return out;
}

/** Parse the STORED video JSON leniently (the owner's input shape
 * {url,title?,provenance?}). Non-object / url-less entries drop; the whitelist
 * filter happens at serve time (safeVideos) and add_video validates on input -
 * this parser never rejects, it only normalizes the shape. */
export function rawVideos(raw: unknown): VideoItem[] {
  if (typeof raw !== "string" || raw === "") return [];
  let v: unknown;
  try {
    v = JSON.parse(raw);
  } catch {
    return [];
  }
  if (!Array.isArray(v)) return [];
  const out: VideoItem[] = [];
  for (const it of v) {
    if (!it || typeof it !== "object") continue;
    const o = it as Record<string, unknown>;
    if (typeof o.url !== "string" || o.url === "") continue;
    const item: VideoItem = { url: o.url };
    const title = strCap(o.title, 200);
    if (title) item.title = title;
    if (o.provenance === "platform") item.provenance = "platform";
    out.push(item);
  }
  return out;
}

/** Serve-time whitelist re-filter: an entry whose url does not parse through
 * the whitelist is DROPPED - the stored url itself never reaches the page. */
export function safeVideos(raw: unknown): ServedVideo[] {
  if (typeof raw !== "string" || raw === "") return [];
  let v: unknown;
  try {
    v = JSON.parse(raw);
  } catch {
    return [];
  }
  if (!Array.isArray(v)) return [];
  const out: ServedVideo[] = [];
  for (const it of v) {
    if (!it || typeof it !== "object") continue;
    const o = it as Record<string, unknown>;
    const embed = parseEmbedUrl(o.url);
    if (!embed) continue; // defense in depth: off-whitelist cell -> no iframe
    const served: ServedVideo = {
      provider: embed.provider,
      id: embed.id,
      embedUrl: embed.embedUrl,
      title: strCap(o.title, 200),
      provenance: o.provenance === "platform" ? "platform" : "creator",
    };
    out.push(served);
  }
  return out;
}
