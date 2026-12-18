import { NextResponse } from "next/server";
import { searchStacks } from "../../../../lib/stacks";

// GET /api/stacks/search?q=… — stacks matched by title/claim for the header search.
export async function GET(req: Request) {
  const q = new URL(req.url).searchParams.get("q") ?? "";
  return NextResponse.json({ stacks: searchStacks(q) });
}
