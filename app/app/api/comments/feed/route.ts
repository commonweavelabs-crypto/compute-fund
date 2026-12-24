import { NextResponse } from "next/server";
import { currentUser } from "../../../../lib/auth";
import { ownerCommentsFeed } from "../../../../lib/comments";

// CF-S29 step 1: the owner notification feed (spec V3-19: "every event
// notifies the owner: in-dashboard notification feed + email digest"). This
// route is the DASHBOARD-FEED half: the comments on the projects the CALLER
// OWNS, newest first, optionally since a timestamp (the feed badge reads
// since = last visit). Signed-in only - 401 otherwise (the owner law: the
// feed is the owner's, never a stranger's).
//
// The HOURLY EMAIL DIGEST half stays OPEN on the CF-S29 row: the L-03 mail
// relay is manual today (ledger row L-03). The digest content rides this
// same query when L-03 automates - one source, one filter, no new law.
export async function GET(req: Request) {
  const user = (await currentUser()) as { id: string } | null;
  if (!user) {
    return NextResponse.json({ error: "Sign in to see your feed." }, { status: 401 });
  }
  const url = new URL(req.url);
  const since = (url.searchParams.get("since") ?? "").trim();
  let sinceIso: string | null = null;
  if (since) {
    const d = new Date(since);
    if (Number.isNaN(d.getTime())) {
      return NextResponse.json(
        { error: "since must be an ISO-8601 timestamp." }, { status: 400 }
      );
    }
    sinceIso = d.toISOString();
  }
  const limitParam = Number(url.searchParams.get("limit") ?? "100");
  const items = ownerCommentsFeed(user.id, sinceIso, Number.isFinite(limitParam) ? limitParam : 100);
  return NextResponse.json({ ok: true, count: items.length, items });
}