import { NextResponse } from "next/server";
import { currentUser } from "../../../../lib/auth";
import { getStack, addItem, removeItem, placeStone, stonesFor, stackItems, detectFamilies,
         matchStack, matchesFor, forkVariant, addStackNote, stackNotes, deleteStack } from "../../../../lib/stacks";

// Stack mutations: add/remove items (owner-only), place stones (any member,
// weight = provable stake), read stones + families. Owner writes never touch
// curated_* or flags ledgers (modularity law).
type Ctx = { params: Promise<{ id: string }> };

export async function GET(_req: Request, ctx: Ctx) {
  const { id } = await ctx.params;
  const stack = getStack(id);
  if (!stack) return NextResponse.json({ error: "Unknown stack." }, { status: 404 });
  const items = stackItems(stack.id);
  const stones: Record<string, Array<unknown>> = {};
  for (const it of items) stones[it.slug] = stonesFor(stack.id, it.slug);
  const families = detectFamilies().filter(f => f.stackId === stack.id);
  return NextResponse.json({ stack, items, stones, families, matches: matchesFor(stack.id).length, notes: stackNotes(stack.id) });
}

export async function POST(req: Request, ctx: Ctx) {
  const user = (await currentUser()) as { id: string } | null;
  if (!user) return NextResponse.json({ error: "Sign in first." }, { status: 401 });
  const { id } = await ctx.params;
  const body = (await req.json().catch(() => ({}))) as {
    action?: string; slug?: string; note?: string; swap_in?: string;
  };
  if (body.action === "add" && body.slug) {
    const ok = addItem(id, user.id, body.slug);
    return NextResponse.json({ ok }, { status: ok ? 200 : 403 });
  }
  if (body.action === "remove" && body.slug) {
    const ok = removeItem(id, user.id, body.slug);
    return NextResponse.json({ ok }, { status: ok ? 200 : 403 });
  }
  if (body.action === "match") {
    const stack = getStack(id);
    if (!stack) return NextResponse.json({ error: "Unknown stack." }, { status: 404 });
    const ok = matchStack(stack.id, "*", user.id);
    return NextResponse.json({ ok, matches: matchesFor(stack.id).length });
  }
  if (body.action === "variant") {
    const stack = getStack(id);
    if (!stack) return NextResponse.json({ error: "Unknown stack." }, { status: 404 });
    if (!body.slug || !body.swap_in) return NextResponse.json({ error: "swap_out (slug) and swap_in required." }, { status: 400 });
    const created = forkVariant(stack.id, user.id, body.slug, body.swap_in);
    if (!created) return NextResponse.json({ error: "Refinement failed." }, { status: 400 });
    return NextResponse.json({ ok: true, slug: created.slug, title: created.title });
  }
  if (body.action === "note") {
    const stack = getStack(id);
    if (!stack) return NextResponse.json({ error: "Unknown stack." }, { status: 404 });
    const ok = addStackNote(stack.id, user.id, (body as { note?: string }).note ?? "");
    return NextResponse.json({ ok, notes: stackNotes(stack.id).length });
  }
  if (body.action === "stone" && body.slug) {
    const stack = getStack(id);
    if (!stack || stack.visibility !== "public") return NextResponse.json({ error: "Unknown stack." }, { status: 404 });
    const res = placeStone(stack.id, body.slug, user.id, body.note);
    if (!res) return NextResponse.json({ error: "Place stones on stack items only." }, { status: 400 });
    return NextResponse.json({ ok: true, weight: res.weight });
  }
  return NextResponse.json({ error: "Unknown action." }, { status: 400 });
}

// GUI 12/18 — owner-only delete (permanently removed from the user's stacks).
export async function DELETE(_req: Request, ctx: Ctx) {
  const user = (await currentUser()) as { id: string } | null;
  if (!user) return NextResponse.json({ error: "Sign in first." }, { status: 401 });
  const { id } = await ctx.params;
  const stack = getStack(id);
  if (!stack) return NextResponse.json({ error: "Unknown stack." }, { status: 404 });
  const ok = deleteStack(stack.id, user.id);
  return NextResponse.json({ ok }, { status: ok ? 200 : 403 });
}
