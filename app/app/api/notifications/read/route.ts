import { NextResponse } from "next/server";
import { currentUser } from "../../../../lib/auth";
import { markRead } from "../../../../lib/notifications";

// CF-S77: the mark-read door (the row's 'mark-read' mechanic). Session law
// verbatim (the /api/notifications sibling): currentUser() first, 401 when
// absent, no-store always. Body: { ids?: string[] } - ids null/empty marks
// ALL of the caller's unread rows; a list marks exactly those. The scoping
// law lives in lib/notifications.ts markRead (WHERE user_id = ? ALWAYS):
// one user can never read another's notifications - the session law's
// data-side twin. GET is not exported: Next 405s it (the comments-route
// no-edit precedent - this door writes only).
export async function POST(req: Request) {
  const noStore = { "cache-control": "no-store" } as const;
  const user = await currentUser();
  if (!user) {
    return NextResponse.json(
      { error: "Sign in to manage your notifications." },
      { status: 401, headers: noStore }
    );
  }
  const body = (await req.json().catch(() => ({}))) as { ids?: unknown };
  const ids = Array.isArray(body.ids)
    ? body.ids.map((x) => String(x)).filter((s) => s.length > 0).slice(0, 100)
    : null;
  const marked = markRead((user as { id: string }).id, ids);
  return NextResponse.json({ ok: true, marked }, { headers: noStore });
}