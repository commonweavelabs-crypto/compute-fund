import { NextResponse } from "next/server";
import { currentUser } from "../../../../lib/auth";
import { myFundedProjects } from "../../../../lib/stacks";

// the replace dropdown: projects THIS user funded (provenance pool), filterable
export async function GET(req: Request) {
  const user = (await currentUser()) as { id: string } | null;
  if (!user) return NextResponse.json({ error: "Sign in first." }, { status: 401 });
  const like = new URL(req.url).searchParams.get("like") ?? "";
  return NextResponse.json({ funded: myFundedProjects(user.id, like) });
}
