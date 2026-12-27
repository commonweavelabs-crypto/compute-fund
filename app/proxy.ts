import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

// CF-S44 (spec of record: docs/SPECS/ADMIN-DOC-LIBRARY-SPEC.md, the INDEXING
// law): the doc-library routes serve X-Robots-Tag: noindex, nofollow - never
// crawlable, never public (the admin login gate is the second law; this is
// the indexing law). CF-S70 (I-9): the matcher now covers the WHOLE admin
// surface - /admin* (the CF-S15 page + the doc library) AND /api/admin* (the
// admin doors): the zero-footprint law is 404-camouflage, but a leaked link
// must not make any admin surface crawlable (the pass's recorded observation;
// the one-line extension it called for).
// Next 16: proxy.ts = the renamed middleware (node_modules/next constants:
// PROXY_FILENAME 'proxy' + MIDDLEWARE_FILENAME 'middleware', probed 2026-12-26).
export default function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  if (!pathname.startsWith("/admin") && !pathname.startsWith("/api/admin")) return NextResponse.next();
  const response = NextResponse.next();
  response.headers.set("X-Robots-Tag", "noindex, nofollow");
  return response;
}