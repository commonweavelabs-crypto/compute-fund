import { NextResponse } from "next/server";
import { db, receiptsForProject, projectFundState } from "../../../../lib/db";
import { currentUser } from "../../../../lib/auth";
// CF-S51: the media policy of record (whitelist + gallery law) - serve-time
// re-filter so a hand-edited DB cell never yields an iframe or a rogue path.
import { safeGallery, safeVideos } from "../../../../lib/oembed";
// CF-S71 (C.6): the links serve-time law (ONE SOURCE: lib/safe-links.ts) -
// http(s)-only re-filter on links + repo_url, the oembed serve-time precedent.
import { safeLinks, safeHttpUrl } from "../../../../lib/safe-links";
// B5 (2026-12-27, Gui-delegated): the funding mode of record rides the public
// payload so tier labels render the SERVER's truth, never a client guess.
import { stripeMode } from "../../../../lib/stripe";

// Public, read-only project data: funding state + receipts (the trust product).
// DRAFT projects are private: they 404 here unless the caller is the owner.
export async function GET(_req: Request, ctx: { params: Promise<{ slug: string }> }) {
  const { slug } = await ctx.params;
  const project = db.prepare("SELECT p.id, p.cfq_id, p.slug, p.name, p.one_liner, p.question, p.deliverable, p.done_criteria, p.falsified_by, p.deadline, p.status, p.logo_path, p.hero_path, p.repo_url, p.links, p.owner_id, p.owner_org_id, p.story, p.roadmap, p.gallery, p.video_embeds, p.budget_credits, p.cfr_seed, p.cfr_community, p.cfr_receipts, p.hidden_at, p.hidden_receipt_id, g.license AS license FROM projects p LEFT JOIN project_github_meta g ON g.slug = p.slug WHERE p.slug = ?")
    .get(slug) as Record<string, string | null> | undefined;
  if (!project) return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  // D-TAKEDOWN: hidden imports serve ONLY the hidden notice + the takedown
  // receipt (visible — provenance preserved). Project content is not served.
  if (project.hidden_at) {
    const tReceipt = project.hidden_receipt_id
      ? db.prepare("SELECT id, ts, model, kind, outcome FROM receipts WHERE id = ?").get(String(project.hidden_receipt_id)) ?? null
      : null;
    return NextResponse.json({ hidden: true, receipt: tReceipt, cfq_id: project.cfq_id });
  }
  if (project.status === "draft") {
    const user = await currentUser();
    const owner = db.prepare("SELECT owner_id FROM projects WHERE slug = ?").get(slug) as { owner_id: string } | undefined;
    if (!user || !owner || (user as { id: string }).id !== owner.owner_id) {
      return NextResponse.json({ error: "Unknown project." }, { status: 404 });
    }
  }
  const pid = String(project.id ?? "");
  const fundedRow = db.prepare("SELECT COALESCE(SUM(amount_cents),0)/100.0 AS usd, COUNT(*) AS n FROM donations WHERE project_id = ? AND demo != 2")
    .get(pid) as { usd: number; n: number };
  const receipts = receiptsForProject(pid).map(r => ({
    id: r.id, ts: r.ts, model: r.model, kind: r.kind,
    tokens_in: r.tokens_in, tokens_out: r.tokens_out,
    cost_usd: r.cost_usd, outcome: r.outcome,
  }));
  // CF-S24: the four honest fund numbers (given/spent/held/available) from the
  // donations + receipts tables - additive; funded_usd/donors stay as they were.
  const fund = projectFundState(pid);
  // CF-S51 creator strip: the owner's public face (name + avatar). The owner
  // law FK guarantees the row; a missing one serves null and the strip renders
  // nothing (honest absence - never invents a person).
  const ownerRow = db.prepare("SELECT display_name, avatar_path FROM users WHERE id = ?")
    .get(String(project.owner_id ?? "")) as { display_name: string; avatar_path: string | null } | undefined;
  return NextResponse.json({
    cfq_id: project.cfq_id, name: project.name, question: project.question,
    // B5: off = demo write, test = Stripe test checkout, live = real charge.
    fund_mode: stripeMode(),
    deliverable: project.deliverable, done_criteria: project.done_criteria,
    falsified_by: project.falsified_by, deadline: project.deadline,
    funded_usd: fundedRow.usd, donors: fundedRow.n, receipts,
    fund,
    status: project.status ?? "active", logo_path: project.logo_path,
    license: project.license ?? null,
    // CF-S50: the hero image (page face) - the owner-editable field the /p/
    // hero band renders. A write-only field would be dishonest: it is served
    // here (null until the owner sets one - honest absence).
    hero_path: project.hero_path ?? null,
    // CF-S71 (C.6): repo_url rides the serve-time http(s) law too - a
    // hand-edited cell can never serve an off-protocol href to the strip.
    repo_url: safeHttpUrl(project.repo_url),
    links: safeLinks(project.links),
    // CF-S51 media: gallery (upload-rail paths only) + video embeds
    // (whitelist re-filtered at serve time; embedUrl is DERIVED, never the
    // stored url) + the creator identity for the strip.
    gallery: safeGallery(project.gallery),
    video_embeds: safeVideos(project.video_embeds),
    creator: ownerRow
      ? { name: ownerRow.display_name, avatar_path: ownerRow.avatar_path ?? null }
      : null,
    budget_credits: Number(project.budget_credits) || 0,
    one_liner: project.one_liner, story: project.story, roadmap: project.roadmap,
    cfr: { seed: project.cfr_seed ?? 0, community: project.cfr_community ?? 0, receipts: project.cfr_receipts ?? 0 },
  });
}
