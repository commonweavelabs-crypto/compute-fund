import { NextResponse } from "next/server";
import fs from "node:fs";
import path from "node:path";
import { db } from "../../../../lib/db";
import { requireAdmin } from "../../../../lib/admin";

// CF-S15 step 2: the dashboard read door - ONE admin-gated overview (pulse +
// reports inbox + agent tokens). Metadata only: token hashes NEVER leave
// (the CF-S13 law); owner identities are display names only (emails never
// ride). Admin data leaves the DB only to the admin (the spec security
// law); every request re-checks the gate server-side (the per-request law).
export async function GET() {
  const gate = await requireAdmin();
  if ("error" in gate) return NextResponse.json({ error: gate.error }, { status: gate.status });

  const count = (table: string) =>
    (db.prepare(`SELECT COUNT(*) AS n FROM ${table}`).get() as { n: number }).n;

  // engine/platform version: the package.json version (no other engine-
  // version surface exists in the codebase - interpretation of record).
  let platformVersion = "unknown";
  try {
    const pkg = JSON.parse(fs.readFileSync(path.join(process.cwd(), "package.json"), "utf8"));
    if (typeof pkg.version === "string") platformVersion = pkg.version;
  } catch { /* honest absence */ }

  // last-deploy marker: the build id + mtime of .next/BUILD_ID (proves
  // freshness - the spec: never trust a 200). Honest absence when unreadable.
  let buildId: string | null = null;
  let builtAt: string | null = null;
  try {
    const idFile = path.join(process.cwd(), ".next", "BUILD_ID");
    buildId = fs.readFileSync(idFile, "utf8").trim() || null;
    builtAt = fs.statSync(idFile).mtime.toISOString();
  } catch { /* honest absence */ }

  // unresolved reports: status 'new' (the takedown door's own vocabulary -
  // 'honored' = handled). Relay state: CF-S09 (reports-by-email) is absent -
  // honest absence, manual relay today.
  const reports = db.prepare(
    "SELECT id, kind, subject, body, email, url, status, at FROM reports WHERE status = 'new' ORDER BY at DESC LIMIT 200"
  ).all();

  const tokenRows = (db.prepare(
    `SELECT t.id, t.agent_name, t.scopes, t.created_at, t.last_used_at, t.revoked_at,
            p.slug AS project_slug, u.display_name AS owner_name
     FROM agent_tokens t
     LEFT JOIN projects p ON p.id = t.project_id
     LEFT JOIN users u ON u.id = t.user_id
     ORDER BY (t.revoked_at IS NOT NULL), t.created_at DESC`
  ).all() as Array<Record<string, unknown>>).map((t) => {
    let scopes: string[] = [];
    try {
      const s = JSON.parse(String(t.scopes));
      if (Array.isArray(s)) scopes = s.filter((x): x is string => typeof x === "string");
    } catch { /* keep [] */ }
    return {
      id: t.id,
      agent_name: t.agent_name,
      scopes,
      project_slug: (t.project_slug as string | null) ?? null,
      owner_name: (t.owner_name as string | null) ?? null,
      created_at: t.created_at,
      last_used_at: (t.last_used_at as string | null) ?? null,
      revoked_at: (t.revoked_at as string | null) ?? null,
    };
  });

  return NextResponse.json({
    pulse: {
      projects: count("projects"),
      users: count("users"),
      receipts: count("receipts"),
      events: count("events"),
      reports: count("reports"),
      platformVersion,
      buildId,
      builtAt,
    },
    reports,
    relayNote: "Relay state: CF-S09 (reports-by-email) is absent - unresolved reports are relayed by hand today; this inbox is the manual-relay surface.",
    tokens: tokenRows,
    tokenCounts: {
      active: tokenRows.filter((t) => !t.revoked_at).length,
      revoked: tokenRows.filter((t) => t.revoked_at).length,
      total: tokenRows.length,
    },
  });
}