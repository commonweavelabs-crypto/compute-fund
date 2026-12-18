import { NextResponse } from "next/server";
import { stackBrowse, myStacks } from "../../../../lib/stacks";
import { currentUser } from "../../../../lib/auth";

// GET /api/stacks/browse — the slices for the /stacks playlist page.
export async function GET() {
  const user = (await currentUser()) as { id: string } | null;
  const browse = stackBrowse();
  if (!user) return NextResponse.json({ ...browse, mine: [], signedIn: false });
  return NextResponse.json({ ...browse, mine: myStacks(user.id), signedIn: true });
}
