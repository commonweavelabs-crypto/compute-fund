// /stacks — the playlist of provenance (Gui 12/18 polish pass). Homepage
// language all the way: NO bundles — every STACK is a ROW (name as the title,
// its projects as unified cards in a CfCarousel: the claim-on-the-box line
// under it, stones + runners counts on the row). Maintainainers' featured
// first, newest next; a "+ browse all projects" hop rides each row's bin.
import { headers } from "next/headers";
import Link from "next/link";
import CfCarousel from "../components/cf-carousel";
import UnifiedCard from "../../components/stack-card-unified";
import StackBar from "../../components/stack-bar";
import StackBarToggle from "../../components/stack-bar-toggle";
import { listStacks, stackItems, stackStats, stonesFor, myStacks } from "../../lib/stacks";
import { cardPools, type LiteCard } from "../../lib/card-pools";
import { currentUser } from "../../lib/auth";

export const instant = false;

type StackRow = { id: string; owner_id: string; slug: string; title: string; claim: string; items: number; featured: number };

export default async function StacksPage() {
  await headers();
  const user = (await currentUser()) as { id: string } | null;
  // featured chains first, then the newest playlists (the same order listStacks ships)
  const stacks = listStacks(40) as StackRow[];
  const mineIds = new Set((user ? myStacks(user.id) : []).map(m => m.id as string));
  const stats = stackStats();

  const rows = stacks.map(s => {
    const items = (stackItems(s.id) as Array<{ slug: string }>).map(i => ({ slug: String(i.slug), stones: (stonesFor(s.id, i.slug) || []).length }));
    const pack = items.length ? cardPools(items.map(i => ({ slug: i.slug }))) : { pools: {} as Record<string, string[]>, info: {} as Record<string, LiteCard> };
    const stones = items.reduce((n: number) => n + 0, 0); // per-item stones listed on each card's page; the row keeps it simple
    void stones;
    return {
      stack: s,
      items,
      pools: pack.pools,
      info: pack.info,
      totalStones: items.reduce((n: number, i) => n + i.stones, 0),
      mine: mineIds.has(s.id),
    };
  });

  return (
    <main className="wrap cf0-main cf0">
      <StackBar />
      {/* ── page header ── */}
      <section style={{ padding: "26px 0 8px" }}>
        <p className="cf0-eyebrow mono">playlists of provenance</p>
        <h1 className="cf0-cath1 cf0-display" style={{ margin: "0 0 8px" }}>Stacks</h1>
        <p style={{ opacity: 0.75, lineHeight: 1.55, maxWidth: 760, margin: "0 0 14px" }}>
          A stack is a playlist: apps that work together to get one thing done.
          Drop tools in from anywhere on the platform, then publish it — the next
          person can discover, stone, and fund the whole shelf in one click.
        </p>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
          <StackBarToggle label="create my stack" />
          <span className="mono" style={{ opacity: 0.6, fontSize: "0.8rem" }}>
            {stats.stacks} stacks · {stats.stones} stones · {stats.builders} builders on the record
          </span>
        </div>
      </section>

      {/* ── ONE ROW PER STACK — homepage standard, no bundles ── */}
      {rows.map(r => (
        <section aria-label={`stack: ${r.stack.title}`} key={r.stack.id} style={{ marginTop: 30 }}>
          <div className="cf0-rowhead">
            <h2 className="cf0-h2 cf0-display">
              {r.stack.title}
              {r.mine ? <span className="mono" style={{ fontSize: "0.66rem", color: "#5CFE9D", marginLeft: 8 }}>· yours</span> : null}
              {r.stack.featured ? <span className="mono" style={{ fontSize: "0.66rem", opacity: 0.6, marginLeft: 8 }}>· maintainers' pick</span> : null}
            </h2>
            <Link href={`/stack/${r.stack.slug}`} className="mono" style={{ color: "inherit", opacity: 0.7 }}>
              open stack page →
            </Link>
          </div>
          <p style={{ opacity: 0.72, fontSize: "0.9rem", marginTop: -4 }}>{r.stack.claim}</p>
          <p className="mono" style={{ opacity: 0.6, fontSize: "0.76rem", margin: "0 0 6px" }}>
            {r.items.length} tool{r.items.length === 1 ? "" : "s"} · {r.totalStones} stone{r.totalStones === 1 ? "" : "s"} placed
          </p>
          <CfCarousel label={`stack: ${r.stack.title}`}>
            {r.items.map(it => {
              const info: LiteCard | undefined = r.info[it.slug];
              return info ? (
                <UnifiedCard key={it.slug} slug={it.slug} pool={r.pools[it.slug] ?? [it.slug]} info={r.info} />
              ) : null;
            })}
          </CfCarousel>
        </section>
      ))}

      {rows.length === 0 && (
        <section style={{ margin: "40px 0 60px", padding: "26px 24px", border: "1px dashed rgba(255,255,255,0.22)", borderRadius: 14 }}>
          <h2 style={{ marginTop: 0 }}>No stacks published yet.</h2>
          <p style={{ opacity: 0.75, lineHeight: 1.6 }}>
            Be the first: hit <b>create my stack</b> above, drop tools in from any card on the homepage,
            and publish the playlist that built your last project.
          </p>
        </section>
      )}
    </main>
  );
}
