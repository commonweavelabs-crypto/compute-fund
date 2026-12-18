import { NextResponse } from "next/server";
import { stackTwins } from "../../../../lib/stacks";

// GET /api/stacks/twins?items=a,b,c — the shared-stack social cue:
// how many curators run this exact playlist + who first named it (oldest wins).
export function GET(req: Request) {
  const items = (new URL(req.url).searchParams.get("items") ?? "").split(",").map(s => s.trim()).filter(Boolean).slice(0, 40);
  if (items.length === 0) return NextResponse.json({ twins: 0, first: null });
  return NextResponse.json(stackTwins(items));
}
