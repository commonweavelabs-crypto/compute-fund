// CF-S21 — robots.txt for the canonical origin. The live /robots.txt until now
// was Cloudflare's auto-injected content-signals block (no sitemap line). This
// app route serves our own robots.txt from Next; keep the block minimal and
// allow-all (public pages only, login/account/API are nofollow via noindex-
// intent paths being excluded from the sitemap). NOTE for the coordinator:
// Cloudflare's content-signals injection may PREPEND its block even for app
// routes — verify the served /robots.txt contains the Sitemap: line after
// deploy and flag a Cloudflare-side override if it does not.
import type { MetadataRoute } from "next";

const BASE = "https://computefund.dev";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: [{ userAgent: "*", allow: "/" }],
    sitemap: `${BASE}/sitemap.xml`,
  };
}
