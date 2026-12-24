import { NextResponse } from "next/server";
import { currentUser } from "../../../lib/auth";
import {
  registerSponsor,
  validateSponsorRegistration,
  sponsorsForUser,
  setSponsorAccountFields,
  sponsorBySlug,
} from "../../../lib/sponsors";

// CF-S41 step 1: the sponsor-account doors (SPONSOR-LEDGER-SPEC.md §4.1).
// POST = register (UNVERIFIED at registration - verification is its own door,
// POST /api/sponsors/verify; the raw proof_token is returned once - the
// store-at-mint family law). GET = the holder's own list (the proof_token is
// holder-visible; strangers see nothing). PATCH = the holder's account fields
// (attribution_default + logo_path - the revocable-for-FUTURE-events toggle;
// the org PATCH precedent). Every rule NAMING itself in its 4XX.
export async function POST(req: Request) {
  const user = await currentUser();
  if (!user) return NextResponse.json({ error: "Sign in first." }, { status: 401 });
  const body = (await req.json().catch(() => ({}))) as Record<string, unknown>;
  const bad = validateSponsorRegistration(body);
  if (bad) return NextResponse.json(bad, { status: 400 });
  const res = registerSponsor((user as { id: string }).id, body);
  if ("error" in res) return NextResponse.json({ error: res.error }, { status: res.status });
  const s = res.sponsor!;
  return NextResponse.json({
    ok: true,
    sponsor: { id: s.id, slug: s.slug, legal_name: s.legal_name, verified: false },
    proof_token: res.proof_token,
    verify_hint: `Publish ${res.proof_token} as a TXT record on ${s.domain}, then POST /api/sponsors/verify with slug ${s.slug}.`,
  });
}

export async function GET() {
  const user = await currentUser();
  if (!user) return NextResponse.json({ error: "Sign in first." }, { status: 401 });
  const rows = sponsorsForUser((user as { id: string }).id);
  // The holder sees everything about their OWN accounts (the proof_token they
  // need to publish); strangers never reach this door.
  return NextResponse.json({ sponsors: rows });
}

export async function PATCH(req: Request) {
  const user = await currentUser();
  if (!user) return NextResponse.json({ error: "Sign in first." }, { status: 401 });
  const body = (await req.json().catch(() => ({}))) as Record<string, unknown>;
  const slug = String(body.slug ?? "").trim();
  if (!slug) return NextResponse.json({ error: "slug required." }, { status: 400 });
  const s = sponsorBySlug(slug);
  if (!s) return NextResponse.json({ error: "Unknown sponsor account." }, { status: 404 });
  if (s.user_id !== (user as { id: string }).id) {
    return NextResponse.json({ error: "Not your sponsor account." }, { status: 403 });
  }
  const fields = ((body.fields ?? body) as Record<string, unknown>);
  const res = setSponsorAccountFields(s, fields);
  if (!res.ok) return NextResponse.json({ error: res.error }, { status: 400 });
  const updated = sponsorBySlug(slug);
  return NextResponse.json({ ok: true, sponsor: updated });
}