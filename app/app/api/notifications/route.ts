import { NextResponse } from "next/server";
import { currentUser } from "../../../lib/auth";
import { notificationsForUser, unreadCount } from "../../../lib/notifications";

// CF-S77: the notification center READ law. Session-gated per-user surface
// (the row's 'noindex law respected': no new public crawlable surface - the
// bell + this API exist only for the signed-in reader). The session law is
// the /api/session pattern verbatim: currentUser() first, 401 when absent,
// cache-control no-store always. The READERS are the ONE SOURCE trio in
// lib/notifications.ts (notificationsForUser / unreadCount / markRead) -
// this route assembles, never queries.
export async function GET() {
  const noStore = { "cache-control": "no-store" } as const;
  const user = await currentUser();
  if (!user) {
    return NextResponse.json(
      { error: "Sign in to see your notifications." },
      { status: 401, headers: noStore }
    );
  }
  const uid = (user as { id: string }).id;
  const rows = notificationsForUser(uid, 20);
  // The payload is the render text stamped at emit time ({title, sub}); an
  // unreadable payload falls back to the kind - the honest name of the event.
  const notifications = rows.map((r) => {
    let title = r.kind;
    let sub: string | null = null;
    try {
      const p = r.payload ? JSON.parse(r.payload) : null;
      if (p && typeof p.title === "string" && p.title.length > 0) {
        title = p.title;
        sub = typeof p.sub === "string" && p.sub.length > 0 ? p.sub : null;
      }
    } catch { /* payload unreadable: the kind is the honest fallback */ }
    return {
      id: r.id,
      kind: r.kind,
      project_slug: r.project_slug,
      milestone_id: r.milestone_id,
      title,
      sub,
      created_at: r.created_at,
      read_at: r.read_at,
    };
  });
  return NextResponse.json(
    { ok: true, notifications, unread: unreadCount(uid) },
    { headers: noStore }
  );
}