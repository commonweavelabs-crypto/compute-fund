import { NextResponse } from "next/server";
import { currentUser } from "../../../../lib/auth";
import { sponsorBySlug, verifySponsorDomainProof } from "../../../../lib/sponsors";

// CF-S41 step 1: the domain-proof verification door (holder-only). The domain
// is read from the sponsor ROW - the request body NEVER supplies it (the
// honest-verification law: a self-declared name is never verified by asking).
// A DNS failure is an honest 400 NAMING the rule, never a silent pass.
export async function POST(req: Request) {
  const user = await currentUser();
  if (!user) return NextResponse.json({ error: "Sign in first." }, { status: 401 });
  const body = (await req.json().catch(() => ({}))) as Record<string, unknown>;
  const slug = String(body.slug ?? "").trim();
  if (!slug) return NextResponse.json({ error: "slug required." }, { status: 400 });
  const s = sponsorBySlug(slug);
  if (!s) return NextResponse.json({ error: "Unknown sponsor account." }, { status: 404 });
  if (s.user_id !== (user as { id: string }).id) {
    return NextResponse.json(
      { error: "Not your sponsor account - only the holder verifies it." },
      { status: 403 }
    );
  }
  if (s.verified_at) {
    return NextResponse.json(
      { error: "Already verified - verified_at is stamped; verification is never re-run." },
      { status: 409 }
    );
  }
  const res = await verifySponsorDomainProof(s);
  if (!res.ok) return NextResponse.json({ error: res.error }, { status: 400 });
  const updated = sponsorBySlug(slug);
  return NextResponse.json({
    ok: true,
    verified_at: updated?.verified_at ?? null,
    proof_method: updated?.proof_method ?? null,
  });
}