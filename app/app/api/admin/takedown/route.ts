import { NextResponse } from "next/server";
import { db, hideImportBySlug, unhideImportBySlug } from "../../../../lib/db";
import { currentUser } from "../../../../lib/auth";

// Platform action surface (D-TAKEDOWN): admin-only (users.role='admin').
// GET  = inbox: pending takedown requests + currently hidden imports.
// POST = { slug, action: "hide"|"unhide", report_id? } — the hide mints an
// insert-only takedown receipt and marks the report honored; the unhide
// restores the page (license check passed) with an ops receipt.
async function adminUser() {
  const user = (await currentUser()) as { id: string; role?: string } | null;
  if (!user) return { user: null as null, error: "Sign in.", status: 401 };
  if (user.role !== "admin") return { user: null as null, error: "Admin only.", status: 403 };
  return { user, error: null, status: 200 };
}

export async function GET() {
  const { user, error, status } = await adminUser();
  if (error || !user) return NextResponse.json({ error: error ?? "Sign in." }, { status });
  const pending = db.prepare(
    "SELECT r.id, r.subject, r.body, r.email, r.at, r.url, r.project_id, p.slug FROM reports r LEFT JOIN projects p ON p.id = r.project_id WHERE r.kind = 'takedown' AND r.status = 'new' ORDER BY r.at DESC LIMIT 100"
  ).all();
  const hidden = db.prepare(
    "SELECT slug, name, hidden_at, hidden_receipt_id FROM projects WHERE hidden_at IS NOT NULL ORDER BY hidden_at DESC LIMIT 100"
  ).all();
  return NextResponse.json({ pending, hidden });
}

export async function POST(req: Request) {
  const { user, error, status } = await adminUser();
  if (error || !user) return NextResponse.json({ error: error ?? "Sign in." }, { status });
  const body = (await req.json().catch(() => ({}))) as { slug?: unknown; action?: unknown; report_id?: unknown };
  const slug = typeof body.slug === "string" ? body.slug.trim() : "";
  const action = body.action === "unhide" ? "unhide" : "hide";
  const reportId = typeof body.report_id === "string" ? body.report_id.trim() || null : null;
  if (!slug) return NextResponse.json({ error: "Missing slug." }, { status: 400 });

  const res = action === "hide"
    ? hideImportBySlug(slug, user.id, reportId)
    : unhideImportBySlug(slug, user.id);
  if (!res.ok) return NextResponse.json({ error: res.reason }, { status: res.status });
  return NextResponse.json({ ok: true, action, receipt_id: res.receipt_id });
}