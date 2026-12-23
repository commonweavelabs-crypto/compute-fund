// CF-S21 — sitemap.xml for https://computefund.dev: the static public pages +
// every ACTIVE project row (read-only SQLite read of the live DB).
// cacheComponents law: a sitemap route is request-rendered like any handler and
// the DB read must sit behind a runtime boundary, so the sitemap awaits
// connection() before the query (same shape as the plain-GET route law —
// without it the entries freeze at build epoch / the prerender crashes on the
// unstable DB read). Reads only; the DB is never written here.
import type { MetadataRoute } from "next";
import { connection } from "next/server";
import { db } from "../lib/db";

const BASE = "https://computefund.dev";

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  // Dynamic boundary: the project slug set is live data, never frozen at build.
  await connection();

  const entries: MetadataRoute.Sitemap = ["/", "/discover", "/policy/content", "/report", "/privacy/data", "/login"].map(
    (path) => ({
      url: `${BASE}${path}`,
      lastModified: new Date(),
      changeFrequency: path === "/" || path === "/discover" ? "daily" : "monthly",
      priority: path === "/" ? 1 : path === "/discover" ? 0.9 : 0.3,
    })
  );

  try {
    const rows = db
      .prepare(`SELECT slug, created_at FROM projects WHERE status = 'active' AND hidden_at IS NULL ORDER BY created_at DESC`)
      .all() as Array<{ slug: string; created_at: string }>;
    for (const r of rows) {
      if (!r.slug) continue;
      entries.push({
        url: `${BASE}/project/${r.slug}`,
        lastModified: r.created_at ? new Date(r.created_at) : new Date(),
        changeFrequency: "daily",
        priority: 0.7,
      });
    }
  } catch (err) {
    // Honest degrade: a failed board read still ships the static pages, never
    // an invented slug list.
    console.error("sitemap project read failed:", err);
  }

  return entries;
}
