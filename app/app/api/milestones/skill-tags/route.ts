// CF-S86 (spec of record: docs/SPECS/MILESTONE-SKILL-TAGS.md): the OWNER
// pre-claim X mutation - "Clicking X drops the tag: the skill is removed from
// the recommendation set and will not be shown to agents at execution. Deleting
// = untagging." (sec 2). Laws:
//   owner-only   - session law, the project owner (the claim law domain)
//   pre-claim    - only planned/community-proposal stations are X-able; the
//                  tag set freezes with the claim (sec 3) -> 409 after
//   receipted    - every mutation = an append-only receipts row (kind
//                  'milestone', the receiptedWrite ONE SOURCE); a receipt
//                  without a write and a write without a receipt are both
//                  impossible
//   history kept - the tag row is never deleted; removed_at is the change
//                  trail (sec 4: no silent loses). Live tags only render to
//                  agents at execution (lib/skill-tags liveSkillTagsFor).
// Accepts JSON (fetch/UI) AND form posts (the server-rendered chip X button):
// form posts get a 303 redirect back to the milestone full page.
import { NextResponse } from "next/server";
import { db, milestoneStationFor } from "../../../../lib/db";
import { currentUser } from "../../../../lib/auth";
import { receiptedWrite } from "../../../../lib/agent-api";
import { removeSkillTag } from "../../../../lib/skill-tags";

const noStore = { "cache-control": "no-store" };
type Body = { projectId?: unknown; milestoneId?: unknown; skill?: unknown; op?: unknown };

function bodyOf(req: Request, json: Body, form: URLSearchParams): Body {
  if (json.projectId !== undefined || json.milestoneId !== undefined) return json;
  const rec = (k: string) => form.get(k) ?? undefined;
  return { projectId: rec("projectId"), milestoneId: rec("milestoneId"), skill: rec("skill"), op: rec("op") };
}

export async function POST(req: Request) {
  const isForm = (req.headers.get("content-type") ?? "").includes("application/x-www-form-urlencoded");
  let form: URLSearchParams | null = null;
  let json: Body = {};
  if (isForm) {
    form = new URLSearchParams(await req.text());
  } else {
    json = (await req.json().catch(() => ({}))) as Body;
  }
  const body = bodyOf(req, json, form ?? new URLSearchParams());
  const projectId = typeof body.projectId === "string" ? body.projectId : "";
  const milestoneId = typeof body.milestoneId === "string" ? body.milestoneId : "";
  const skill = typeof body.skill === "string" ? body.skill.trim().slice(0, 80) : "";

  // the owner law (session domain, budget-door precedent)
  const user = await currentUser();
  if (!user) return NextResponse.json({ error: "Sign in first." }, { status: 401, headers: noStore });
  if (!projectId || !milestoneId || !skill) {
    return NextResponse.json({ error: "Pass 'projectId', 'milestoneId' and 'skill'." }, { status: 400, headers: noStore });
  }
  const project = db.prepare("SELECT id, owner_id, cfq_id, slug, name FROM projects WHERE id = ?")
    .get(projectId) as { id: string; owner_id: string; cfq_id: string; slug: string; name: string } | undefined;
  if (!project) return NextResponse.json({ error: "Unknown project." }, { status: 404, headers: noStore });
  if (project.owner_id !== (user as { id: string }).id) {
    return NextResponse.json({ error: "Only the project owner edits its milestones' skill tags." }, { status: 403, headers: noStore });
  }
  // existence-never-confirmed law (the claim route precedent): another
  // project's milestone reads as unknown.
  const station = milestoneStationFor(project.id, milestoneId) as Record<string, unknown> | undefined;
  if (!station) return NextResponse.json({ error: "Unknown milestone for this project." }, { status: 404, headers: noStore });
  // the freeze line (sec 3): ON CLAIM the tag set locks with the milestone's
  // editable surface; only unclaimed stations are X-able (cancelled included
  // in the owner's pre-claim editing room is NOT granted here - a cancelled
  // station is closed, its tags are history).
  const state = String(station.to_state ?? station.state ?? "");
  if (state !== "planned" && state !== "community-proposal") {
    return NextResponse.json(
      { error: `Milestone is '${state}': the skill-tag set froze at claim (MILESTONE-SKILL-TAGS.md sec 3).` },
      { status: 409, headers: noStore },
    );
  }

  let receiptId: string;
  try {
    receiptId = receiptedWrite({
      projectId: project.id,
      cfqId: project.cfq_id,
      verb: "skill-tag",
      tokenId: null, // the human/owner receipts law (CF-S28)
      userId: (user as { id: string }).id,
      milestoneId,
      model: "owner-voice",
      receiptOutcome: "success",
      mutate: () => {
        const id = removeSkillTag(project.id, milestoneId, skill);
        if (!id) throw new Error(`No live skill tag '${skill}' on this milestone.`);
      },
    });
  } catch (e) {
    const msg = e instanceof Error ? e.message : String(e);
    if (msg.startsWith("No live skill tag")) {
      return NextResponse.json({ error: msg }, { status: 404, headers: noStore });
    }
    throw e;
  }

  const ok = { ok: true, receipt_id: receiptId, milestone_id: milestoneId, skill };
  if (isForm) {
    // the server-rendered chip's X button: back to the card, never to a JSON dump
    const back = new URL(`/p/${project.slug}/${milestoneId}`, req.url);
    return NextResponse.redirect(back, { status: 303, headers: noStore });
  }
  return NextResponse.json(ok, { headers: noStore });
}
