import { NextResponse } from "next/server";
import { db } from "../../../../lib/db";
import { currentUser } from "../../../../lib/auth";
import {
  openDecision, resolveByOwner, reopenDecision,
  DECISION_SCOPES, DECISION_KINDS, DecisionScope, DecisionKind,
} from "../../../../lib/decisions";
import { milestoneIdExistsForProject } from "../../../../lib/milestones";

// CF-S35 step 1: the decision MANAGE route (spec V3-24 + V3-24.1,
// MILESTONE-TRANSIT-AGENT-SPEC.md main tree). POST only, owner-credentialed
// ONLY - the V3-24.1 scope law: "project-manager decisions are
// owner-credentialed ONLY (owner or co-owners of record) - the community
// never sees an owner-private decision." Actions: open | resolve | reopen.
//
// The laws live in lib/decisions.ts (ONE SOURCE): open stamps an 'opened'
// receipt; resolve stamps a 'resolved' receipt (the V3-24 receipted event);
// reopen stamps a 'reopened' receipt and resets the window. Every mutation
// is receipted - 'no receipt-less mutation, ever' (the CF-S28 step-1 law).
//
// Owner law (the dashboard ownerCommentsFeed precedent): stranger/unknown =
// a plain 404 - existence is never confirmed. Drafts: the owner only.
type ProjectRow = {
  id: string; slug: string; status: string | null;
  hidden_at: string | null; owner_id: string | null;
};

function projectBySlug(slug: string): ProjectRow | undefined {
  return db
    .prepare("SELECT id, slug, status, hidden_at, owner_id FROM projects WHERE slug = ?")
    .get(slug) as ProjectRow | undefined;
}

export async function POST(req: Request) {
  const body = (await req.json().catch(() => ({}))) as {
    project_slug?: string; action?: string; milestone_id?: string;
    scope?: string; question?: string; kind?: string; options?: string[];
    decision_id?: string; answer?: string;
  };
  const user = (await currentUser()) as { id: string } | null;
  if (!user) {
    return NextResponse.json(
      { error: "Sign in - managing decisions is owner-credentialed (V3-24.1)." },
      { status: 401 }
    );
  }
  const slug = (body.project_slug ?? "").trim();
  const p = slug ? projectBySlug(slug) : undefined;
  // The owner law: unknown/takedown-hidden = 404; stranger on a real project
  // = 404 (existence never confirmed); draft = the owner only.
  if (!p || p.hidden_at || p.owner_id !== user.id) {
    return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  }
  const action = (body.action ?? "").trim();
  if (!["open", "resolve", "reopen"].includes(action)) {
    return NextResponse.json(
      { error: "Pick an action: open, resolve or reopen." }, { status: 400 }
    );
  }
  try {
    if (action === "open") {
      const milestoneId = (body.milestone_id ?? "").trim();
      if (!milestoneId) {
        return NextResponse.json(
          { error: "milestone_id is required to open a decision." }, { status: 400 }
        );
      }
      if (!milestoneIdExistsForProject(p.id, milestoneId)) {
        return NextResponse.json(
          { error: "That milestone is not on this project (spine or ledger)." }, { status: 400 }
        );
      }
      const scope = (body.scope ?? "") as DecisionScope;
      const kind = (body.kind ?? "") as DecisionKind;
      if (!DECISION_SCOPES.includes(scope)) {
        return NextResponse.json(
          { error: "Pick a scope: owner, community or platform." }, { status: 400 }
        );
      }
      if (!DECISION_KINDS.includes(kind)) {
        return NextResponse.json(
          { error: "Pick a kind: yesno, choice or text." }, { status: 400 }
        );
      }
      const d = openDecision({
        projectId: p.id,
        milestoneId,
        scope,
        question: body.question ?? "",
        kind,
        options: Array.isArray(body.options) ? body.options : [],
        openedByUserId: user.id,
      });
      return NextResponse.json({ ok: true, decision: { id: d.id, status: d.status, scope: d.scope, window_closes_at: d.window_closes_at } });
    }
    if (action === "resolve") {
      const decisionId = (body.decision_id ?? "").trim();
      if (!decisionId) {
        return NextResponse.json({ error: "decision_id is required." }, { status: 400 });
      }
      const d = resolveByOwner({
        decisionId,
        projectId: p.id,
        answer: body.answer ?? "",
      });
      return NextResponse.json({ ok: true, decision: { id: d.id, status: d.status, resolution: d.resolution } });
    }
    // action === "reopen"
    const decisionId = (body.decision_id ?? "").trim();
    if (!decisionId) {
      return NextResponse.json({ error: "decision_id is required." }, { status: 400 });
    }
    const d = reopenDecision({ decisionId, projectId: p.id });
    return NextResponse.json({ ok: true, decision: { id: d.id, status: d.status, window_closes_at: d.window_closes_at } });
  } catch (e) {
    const err = e as Error & { code?: string };
    const status = err.code === "unknown_decision" ? 404 : 400;
    return NextResponse.json({ error: err.message }, { status });
  }
}