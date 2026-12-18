// /stacks — the playlist page (GUI 12/18 redesign). Homepage language: dark,
// rounded cards, carousels with gutter arrows, swipe, keyboard nav. But here
// the STACKS themselves are the rows — "the text instead of just the category".
// A stack = a playlist of tools that were actually run together (the claim on
// the box says what it built); discover, stone, and fund them as one.
import Link from "next/link";
import { headers } from "next/headers";
import CarouselRow from "../components/carousel-row";
import StackCard, { type StackCardData } from "../../components/stack-card";
import StackBar from "../../components/stack-bar";
import StackBarToggle from "../../components/stack-bar-toggle";
import { stackBrowse, myStacks, stackStats } from "../../lib/stacks";
import { currentUser } from "../../lib/auth";

type Row = { id: string; title: string; sub: string; cards: StackCardData[] };

// BLOCKING route (same as home, /p, /stack/[slug]): live board per visitor.
export const instant = false;

export default async function StacksPage() {
  await headers(); // request-time render: the board is live per visitor (cookie auth)
  const user = (await currentUser()) as { id: string } | null;
  const browse = stackBrowse();
  const mine = user ? myStacks(user.id) : [];
  const stats = stackStats();

  const featured = browse.featured.map(s => ({ ...s, featured: true }) as StackCardData);
  const asCards = (rows: StackCardData[], mineIds: Set<string>): StackCardData[] =>
    rows.map(s => ({ ...s, mine: mineIds.has(s.id) }) as StackCardData);
  const mineIds = new Set(mine.map(m => m.id));

  const rows: Row[] = [
    ...(browse.stoned.length ? [{ id: "stoned", title: "Most stoned", sub: "the playlists the community has staked its receipts on", cards: asCards(browse.stoned, mineIds) }] : []),
    ...(browse.fresh.length ? [{ id: "fresh", title: "Just launched", sub: "curations assembled this week", cards: asCards(browse.fresh, mineIds) }] : []),
    ...(browse.big.length ? [{ id: "big", title: "The longest playlists", sub: "stacks that assemble the most tools into one outcome", cards: asCards(browse.big, mineIds) }] : []),
  ];

  return (
    <main className="wrap cf0-main cf0">
      <StackBar />
      {/* ── page header ── */}
      <section style={{ padding: "26px 0 8px" }}>
        <p className="cf0-eyebrow mono">playlists of provenance</p>
        <h1 className="cf0-cath1 cf0-display" style={{ margin: "0 0 8px" }}>Stacks</h1>
        <p style={{ opacity: 0.75, lineHeight: 1.55, maxWidth: 760, margin: "0 0 14px" }}>
          A stack is a playlist: apps that work together to get one thing done.
          Curate one from anything you see on this platform — drop tools in as you
          browse, then publish it so the next person can discover, stone, and fund the whole shelf in one click.
        </p>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
          <StackBarToggle label="create my stack" />
          <span className="mono" style={{ opacity: 0.6, fontSize: "0.8rem" }}>
            {stats.stacks} stacks · {stats.stones} stones · {stats.builders} builders on the record
          </span>
        </div>
      </section>

      {/* ── your stacks (signed in) ── */}
      {mine.length > 0 && (
        <section aria-labelledby="s-mine" style={{ marginTop: 26 }}>
          <div className="cf0-rowhead">
            <h2 id="s-mine" className="cf0-h2 cf0-display">Your stacks</h2>
          </div>
          <div className="cf0-cards" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(250px, 1fr))", gap: 12 }}>
            {mine.map(m => (
              <StackCard key={m.id} s={{ ...m, stones: 0, runners: 0, mine: true } as never} />
            ))}
          </div>
        </section>
      )}

      {/* ── maintainers' featured ── */}
      {featured.length > 0 && (
        <section aria-label="maintainers' picks" style={{ marginTop: 26 }}>
          <div className="cf0-rowhead">
            <h2 className="cf0-h2 cf0-display">The claim chains</h2>
            <Link href="/stack/board" className="mono" style={{ color: "inherit", opacity: 0.7 }}>see all →</Link>
          </div>
          <p style={{ opacity: 0.7, fontSize: "0.9rem", marginTop: -4 }}>
            one playlist per claim: the tools a real build actually used
          </p>
          <CarouselRow label="claim chains">
            {featured.map(s => <StackCard key={s.id} s={s} />)}
          </CarouselRow>
        </section>
      )}

      {/* ── community slices ── */}
      {rows.map(r => (
        <section aria-label={r.title} key={r.id} style={{ marginTop: 30 }}>
          <div className="cf0-rowhead">
            <h2 className="cf0-h2 cf0-display">{r.title}</h2>
          </div>
          <p style={{ opacity: 0.7, fontSize: "0.9rem", marginTop: -4 }}>{r.sub}</p>
          <CarouselRow label={r.id}>
            {r.cards.map(s => <StackCard key={s.id} s={s} />)}
          </CarouselRow>
        </section>
      ))}

      {/* ── honest empty ── */}
      {stats.stacks === 0 && (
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
