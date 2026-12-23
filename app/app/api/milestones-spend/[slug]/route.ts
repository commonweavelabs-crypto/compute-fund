import { NextResponse } from "next/server";
import { db, milestoneSpendRollup, zeroCostTokenTotals } from "../../../../lib/db";
import { currentUser } from "../../../../lib/auth";
import { nodeCostProfile, impliedUsdPerMtok, impliedRunUsd } from "../../../../lib/node-cost";

// CF-S24: public, read-only per-milestone spend rollup - ONE SOURCE for the
// spend numbers: the same receipts spine the project-page cards stamp and the
// map rich-card COST field will consume (merge wave). Served at request time
// (dynamic law). Unknown / takedown-hidden projects 404 (the pubproj law);
// drafts are private to strangers (the pubproj draft law).
export async function GET(_req: Request, ctx: { params: Promise<{ slug: string }> }) {
  const { slug } = await ctx.params;
  const project = db.prepare("SELECT id, slug, status, hidden_at FROM projects WHERE slug = ?").get(slug) as
    { id: string; slug: string; status: string | null; hidden_at: string | null } | undefined;
  if (!project) return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  if (project.hidden_at) return NextResponse.json({ error: "Unknown project." }, { status: 404 });
  if (project.status === "draft") {
    const user = await currentUser();
    const owner = db.prepare("SELECT owner_id FROM projects WHERE slug = ?").get(slug) as { owner_id: string } | undefined;
    if (!user || !owner || (user as { id: string }).id !== owner.owner_id) {
      return NextResponse.json({ error: "Unknown project." }, { status: 404 });
    }
  }
  const spend = milestoneSpendRollup(String(project.id));
  // CF-S24 step 2 (spec PART 2 item 4): the IMPLIED block - additive alongside
  // the step-1 spend shape (the map rich-card COST field consumes 'spend'; the
  // shape is never broken). Zero-cost (self-hosted) runs converted to IMPLIED
  // $ at read time from the per-node profile; never stored, never cash, never
  // in the fund 'spent' number. No profile (or invalid) => available: false -
  // honest absence; the cards fall back to the step-1 wording.
  const profile = nodeCostProfile();
  const zeroTotals = zeroCostTokenTotals(String(project.id));
  const implied = profile
    ? {
        available: true,
        usd_per_mtok: Number(impliedUsdPerMtok(profile).toFixed(6)),
        label: "IMPLIED electricity estimate from the node cost profile - not cash paid.",
        per_milestone: Object.fromEntries(
          zeroTotals.map(z => [z.milestone_id, Number(impliedRunUsd(profile, z.tokens).toFixed(6))])
        ),
      }
    : { available: false, usd_per_mtok: null, label: null, per_milestone: {} };
  return NextResponse.json({ slug: project.slug, spend, implied });
}