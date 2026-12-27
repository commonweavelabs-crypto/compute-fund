import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

// CF-S44 (spec of record: docs/SPECS/ADMIN-DOC-LIBRARY-SPEC.md, the INDEXING
// law): the doc-library routes serve X-Robots-Tag: noindex, nofollow - never
// crawlable, never public (the admin login gate is the second law; this is
// the indexing law). Scoped to /admin/docs* ONLY: the CF-S15 /admin page
// surface is untouched (out of this row's scope - the observation is recorded
// for the coordinator in the CF-S44 runlog entry).
// Next 16: proxy.ts = the renamed middleware (node_modules/next constants:
// PROXY_FILENAME 'proxy' + MIDDLEWARE_FILENAME 'middleware', probed 2026-12-26).
export default function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  if (!pathname.startsWith("/admin/docs")) return NextResponse.next();
  const response = NextResponse.next();
  response.headers.set("X-Robots-Tag", "noindex, nofollow");
  return response;
}