import { NextResponse } from "next/server";
import { db } from "../../../../lib/db";
import { currentUser } from "../../../../lib/auth";
import { agentsForProject } from "../../../../lib/agent-registry";
import {
  readHeartbeat, visibilityRowsFor, SIGNALS_LAW, LIVE_MAX_AGE_MIN,
} from "../../../../lib/agent-visibility";

// CF-S84 AGENT-ASSIGNMENT VISIBILITY (spec AGENT-ASSIGNMENT-VISIBILITY.md):
// the READ door for the platform lane cards. ONE SOURCE per value:
//   worker        = lib/agent-visibility (CF-S48 assignment table -> spine
//                   claim stamps -> the receipts' model stamp),
//   heartbeat     = the canonical signals file (LIVE only when < 15 min old),
//   suggested     = the project's own verified runs (advisory only),
//   agents        = the CF-S48 registered badges (owner-only; the reassignment
//                   dropdown feed - lib/agent-registry.agentsForProject).
//
// The cards' ids ride the query (?project=<slug>&ids=a,b) - rows are NEVER
// invented server-side: the ledger is parsed by /api/milestones/<slug> and
// this door only decorates what the card already renders. Owner additions
// (manageable + the active agent list) ride ONLY an owner session.
type ProjectRow = { id: string; owner_id: string; status: string; hidden_at: string | null };

const noStore = { "cache-control": "no-store" };

export async function GET(req: Request) {
  const url = new URL(req.url);
  const slug = url.searchParams.get("project");
  const ids = (url.searchParams.get("ids") ?? "")
    .split(",")
    .map(s => s.trim())
    .filter(Boolean)
    .slice(0, 500);
  if (!slug) return NextResponse.json({ error: "Pass 'project'." }, { status: 400, headers: noStore });

  const user = (await currentUser()) as { id: string } | null;
  const p = db
    .prepare("SELECT id, owner_id, status, hidden_at FROM projects WHERE slug = ?")
    .get(slug) as ProjectRow | undefined;
  // Draft/takedown-hidden = the pubproj law family: existence is NEVER
  // confirmed to a stranger - unknown, hidden, and draft-to-stranger all
  // answer the same 404. The owner may read their own draft.
  const isOwner = !!user && !!p && user.id === p.owner_id;
  if (!p || p.hidden_at || (p.status === "draft" && !isOwner)) {
    return NextResponse.json({ error: "Unknown project." }, { status: 404, headers: noStore });
  }

  const heartbeat = readHeartbeat();
  const rows = visibilityRowsFor(p.id, ids, heartbeat.live);
  return NextResponse.json(
    {
      ok: true,
      project: slug,
      heartbeat: { live: heartbeat.live, age_minutes: heartbeat.age_minutes, generated_at: heartbeat.generated_at },
      rows,
      // the owner's operate slots (a stranger's payload never lists agents)
      manageable: isOwner,
      agents: isOwner ? agentsForProject(p.id).filter(a => !a.revoked_at) : [],
      doors: isOwner
        ? { reassign: "/api/agents/reassign", cancel_claim: "/api/milestones/cancel-claim" }
        : {},
      law: SIGNALS_LAW,
      live_max_age_min: LIVE_MAX_AGE_MIN,
    },
    { headers: noStore },
  );
}
