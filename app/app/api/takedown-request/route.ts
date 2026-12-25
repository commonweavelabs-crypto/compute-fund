import { NextResponse } from "next/server";
import { db } from "../../../lib/db";
import { currentUser } from "../../../lib/auth";

// D-TAKEDOWN (ROADMAP 11/6 import-law addendum): identity-protected takedown
// request from an UNCLAIMED import page -> platform inbox (reports table,
// kind=takedown). The generic /report door stays anonymous by design (Gui
// D5.3); THIS door is identity-protected: sign-in required, user_id + email
// recorded, rate-limited per user. Platform action = hide within 48h pending
// license check; the hide HIDES the page and never deletes receipt provenance.
export async function POST(req: Request) {
  const user = (await currentUser()) as { id: string; email?: string } | null;
  if (!user) {
    return NextResponse.json(
      { error: "Sign in to request a takedown — requests are identity-protected." },
      { status: 401 },
    );
  }
  const body = (await req.json().catch(() => ({}))) as { slug?: unknown; body?: unknown };
  const slug = typeof body.slug === "string" ? body.slug.trim() : "";
  const text = typeof body.body === "string" ? body.body.trim().slice(0, 2000) : "";
  if (!slug) return NextResponse.json({ error: "Missing project slug." }, { status: 400 });

  const p = db.prepare("SELECT id, name, claimed FROM projects WHERE slug = ?").get(slug) as
    { id: string; name: string; claimed: number } | undefined;
  if (!p) return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  if (Number(p.claimed) === 1) {
    return NextResponse.json(
      { error: "This project has a real owner — contact them directly. Platform takedown is for unclaimed imports." },
      { status: 409 },
    );
  }

  // rate limit: 5 identity-protected takedown requests per hour per user
  const recent = db.prepare(
    "SELECT COUNT(*) AS n FROM reports WHERE COALESCE(user_id,'') = ? AND kind = 'takedown' AND at >= datetime('now','-1 hour')"
  ).get(user.id) as { n: number };
  if (recent.n >= 5) return NextResponse.json({ error: "Slow down — try again in a bit." }, { status: 429 });

  const id = "rpt_" + crypto.randomUUID().slice(0, 20);
  // Column order: id, kind, subject, body, email, user_id, url, project_id.
  // (2026-12-21 Quinn: user.id and the url path were transposed in the original
  // WIP — the e2e caught it: reports landed with user_id='/p/<slug>'.)
  db.prepare("INSERT INTO reports (id, kind, subject, body, email, user_id, url, project_id) VALUES (?, 'takedown', ?, ?, ?, ?, ?, ?)")
    .run(id, `Takedown request: ${p.name}`, text || "(no details given)", user.email ?? null, user.id, `/p/${slug}`, p.id);
  return NextResponse.json({ ok: true, id });
}