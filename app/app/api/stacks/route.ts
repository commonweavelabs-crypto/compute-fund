import { NextResponse } from "next/server";
import { currentUser } from "../../../lib/auth";
import { createStack, findIdenticalStack, listStacks, myStacks } from "../../../lib/stacks";

// STACKS API (v2a): user-composed tool playlists. Independent of curated_*;
// shares the donations ledger READ-ONLY for stone weights (see /stacks stone).
export async function GET() {
  const user = (await currentUser()) as { id: string } | null;
  const pub = listStacks();
  if (!user) return NextResponse.json({ public: pub, mine: [], signedIn: false });
  return NextResponse.json({ public: pub, mine: myStacks(user.id), signedIn: true });
}

export async function POST(req: Request) {
  const user = (await currentUser()) as { id: string } | null;
  if (!user) return NextResponse.json({ error: "Sign in to build a stack." }, { status: 401 });
  const body = (await req.json().catch(() => ({}))) as { title?: string; claim?: string; items?: string[] };
  const title = (body.title ?? "").trim();
  const claim = (body.claim ?? "").trim();
  if (title.length < 2 || claim.length < 3) {
    return NextResponse.json({ error: "Give the stack a NAME (2+ characters) and a CLAIM — one line saying what the stack built." }, { status: 400 });
  }
  const items = (body.items ?? []).filter(s => typeof s === "string").slice(0, 40);
  const dup = findIdenticalStack(user.id, title, items);
  if (dup) return NextResponse.json({ ok: true, alreadySaved: true, stack: dup });
  const stack = createStack(user.id, title, claim, items);
  return NextResponse.json({ ok: true, stack });
}
