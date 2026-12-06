import { NextResponse } from "next/server";
import { currentUser } from "../../../../lib/auth";
import { castCuratedVote, getCuratedListBySlug, myCuratedVotes } from "../../../../lib/curated";

// Curated-list voting: one vote per account per item (upsert), signed-in only.
// Votes reorder/demote within the list - they never auto-add unlisted projects.
export async function GET(req: Request) {
  const slug = new URL(req.url).searchParams.get("list") ?? "";
  const list = getCuratedListBySlug(slug);
  if (!list) return NextResponse.json({ error: "Unknown list." }, { status: 404 });
  const user = (await currentUser()) as { id: string } | null;
  if (!user) return NextResponse.json({ mine: {}, signedIn: false, list: { slug: list.slug, title: list.title } });
  return NextResponse.json({ mine: myCuratedVotes(list.id, user.id), signedIn: true });
}

export async function POST(req: Request) {
  const user = (await currentUser()) as { id: string } | null;
  if (!user) return NextResponse.json({ error: "Sign in to vote on curated lists." }, { status: 401 });
  const body = (await req.json().catch(() => ({}))) as { list?: string; slug?: string; vote?: number };
  const list = getCuratedListBySlug(body.list ?? "");
  if (!list) return NextResponse.json({ error: "Unknown list." }, { status: 404 });
  if (!body.slug || (body.vote !== -1 && body.vote !== 1)) {
    return NextResponse.json({ error: "slug and vote (+1/-1) required." }, { status: 400 });
  }
  const ok = castCuratedVote(list.id, body.slug, user.id, body.vote);
  if (!ok) return NextResponse.json({ error: "That project is not on this list." }, { status: 400 });
  return NextResponse.json({ ok: true, mine: myCuratedVotes(list.id, user.id) });
}
