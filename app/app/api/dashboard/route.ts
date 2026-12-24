import { NextResponse } from "next/server";
import { currentUser } from "../../../lib/auth";
import { projectFundState } from "../../../lib/db";
import {
  ownedProjects,
  lastVisitFor,
  newEngagementSince,
  stampLastVisit,
  signalsSummary,
} from "../../../lib/dashboard";

// CF-S32 step 1 (spec V3-21): the CREATOR dashboard home - the user's
// projects as cards (budget, new engagement since last visit, signals
// summary). Signed-in only - 401 otherwise (the owner law: this is the
// creator's surface, never a stranger's).
//
// Visit law: "new since last visit" is computed against the STORED stamp,
// then the visit is stamped (the D5 view-recorder precedent: GET stamps).
// Compute-then-stamp: nothing lost, nothing double-counted across visits.
// A null stamp = first visit = everything unseen (honest: no floor yet).
//
// ONE SOURCE laws: fund = db.projectFundState (CF-S24); the engagement
// counts + standing sums live in lib/dashboard (CF-S29 spine, aggregated -
// never reimplemented).
export async function GET() {
  const user = (await currentUser()) as { id: string } | null;
  if (!user) {
    return NextResponse.json({ error: "Sign in to see your dashboard." }, { status: 401 });
  }
  const projects = ownedProjects(user.id);
  const lastVisit = lastVisitFor(user.id);
  const cards = projects.map(p => ({
    slug: p.slug,
    name: p.name,
    status: p.status,
    budget_credits: p.budget_credits,
    hidden_at: p.hidden_at,
    fund: projectFundState(p.id), // ONE SOURCE: CF-S24
    new: newEngagementSince([p.id], lastVisit), // V3-21 badge
    signals: signalsSummary([p.id]), // V3-21 summary (counts + standing sum)
  }));
  const visitedAt = new Date().toISOString();
  stampLastVisit(user.id, visitedAt);
  return NextResponse.json({ ok: true, last_visit: lastVisit, visited_at: visitedAt, projects: cards });
}