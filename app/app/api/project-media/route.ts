import { NextResponse } from "next/server";
import { db } from "../../../lib/db";
import { currentUser } from "../../../lib/auth";
import {
  GALLERY_CAP, GALLERY_PATH_RE, parseEmbedUrl, rawVideos, safeGallery, safeVideos,
  type VideoItem,
} from "../../../lib/oembed";

// CF-S51 (blueprint video policy + owner fields): the media write rail for
// /p/[slug] - gallery images + whitelisted video embeds, OWNER-ONLY.
//
// The validation laws live HERE and in lib/oembed.ts (ONE source) so CF-S50's
// dashboard editor + MCP verb 'update_page' reuse the SAME validation - its
// row: "edits via manual form OR MCP verb 'update_page' - both through the
// same validation". The receipted-event spine for page edits ("EVERY change =
// receipted event", CF-S50's row text) rides CF-S50 and wraps this route.
//
// Laws enforced here:
//   - video url: lib/oembed.ts whitelist ONLY (off-list = 400; no arbitrary
//     iframes, ever - the stored url is re-filtered at serve time too)
//   - gallery path: upload-rail law (/u/... paths from /api/upload)
//   - gallery cap: 12 images (the CF-S50 field law)
//   - owner law: 401 anon / 404 unknown slug / 403 non-owner (the
//     /api/project PATCH pattern, verbatim)

type ProjectRow = { id: string; owner_id: string; slug: string; gallery: string | null; video_embeds: string | null };

export async function POST(req: Request) {
  const user = await currentUser();
  if (!user) return NextResponse.json({ error: "Sign in first." }, { status: 401 });
  const uid = (user as { id: string }).id;

  let body: Record<string, unknown>;
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "JSON body required." }, { status: 400 });
  }
  const slug = String(body.slug ?? "");
  const action = String(body.action ?? "");
  const p = db.prepare("SELECT id, owner_id, slug, gallery, video_embeds FROM projects WHERE slug = ?")
    .get(slug) as ProjectRow | undefined;
  if (!p) return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  if (p.owner_id !== uid) return NextResponse.json({ error: "Not your project." }, { status: 403 });

  const gallery = safeGallery(p.gallery); // stored shape normalized on every write
  const videos = rawVideos(p.video_embeds); // stored shape (owner input); the
  // whitelist filter is serve-time (safeVideos) - add_video validates on input,
  // so an off-list url can never enter through this rail.

  if (action === "add_gallery") {
    const path = String(body.path ?? "");
    if (!GALLERY_PATH_RE.test(path)) {
      return NextResponse.json({ error: "Gallery paths come from the upload rail (/u/...)." }, { status: 400 });
    }
    if (gallery.length >= GALLERY_CAP) {
      return NextResponse.json({ error: `Gallery is full (${GALLERY_CAP} images max).` }, { status: 400 });
    }
    const caption = typeof body.caption === "string" ? body.caption.slice(0, 200) : undefined;
    gallery.push(caption ? { path, caption } : { path });
    db.prepare("UPDATE projects SET gallery = ? WHERE id = ?").run(JSON.stringify(gallery), p.id);
  } else if (action === "remove_gallery") {
    const i = Number(body.index);
    if (!Number.isInteger(i) || i < 0 || i >= gallery.length) {
      return NextResponse.json({ error: "index out of range." }, { status: 400 });
    }
    gallery.splice(i, 1);
    db.prepare("UPDATE projects SET gallery = ? WHERE id = ?").run(JSON.stringify(gallery), p.id);
  } else if (action === "add_video") {
    const url = String(body.url ?? "");
    const embed = parseEmbedUrl(url);
    if (!embed) {
      return NextResponse.json(
        { error: "Video URL is not on the embed whitelist (YouTube/Vimeo/Bilibili only)." },
        { status: 400 },
      );
    }
    const title = typeof body.title === "string" ? body.title.slice(0, 200) : undefined;
    const provenance = body.provenance === "platform" ? "platform" : "creator";
    const entry: VideoItem = { url };
    if (title) entry.title = title;
    entry.provenance = provenance;
    videos.push(entry);
    db.prepare("UPDATE projects SET video_embeds = ? WHERE id = ?").run(JSON.stringify(videos), p.id);
  } else if (action === "remove_video") {
    const i = Number(body.index);
    if (!Number.isInteger(i) || i < 0 || i >= videos.length) {
      return NextResponse.json({ error: "index out of range." }, { status: 400 });
    }
    videos.splice(i, 1);
    db.prepare("UPDATE projects SET video_embeds = ? WHERE id = ?").run(JSON.stringify(videos), p.id);
  } else {
    return NextResponse.json(
      { error: "action must be add_gallery|remove_gallery|add_video|remove_video." },
      { status: 400 },
    );
  }

  // echo the post-write state (the harness reads it back field-by-field)
  const row = db.prepare("SELECT gallery, video_embeds FROM projects WHERE id = ?")
    .get(p.id) as { gallery: string | null; video_embeds: string | null };
  return NextResponse.json({
    ok: true,
    gallery: safeGallery(row.gallery),
    video_embeds: safeVideos(row.video_embeds),
  });
}
