// /account/stacks — MY STACKS (Gui 12/18): each PUBLISHED stack renders as a
// homepage-style ROW — the stack name as the title, its projects as unified
// cards inside a CfCarousel (the same look as the front page, so the curator
// SEES their playlist laid out). New stacks float to the top (myStacks orders
// by updated DESC). The floating bar's In-progress bins sit above them.
import { headers } from "next/headers";
import Link from "next/link";
import CfCarousel from "../../components/cf-carousel";
import UnifiedCard from "../../../components/stack-card-unified";
import AccountStacksDrafts from "../../../components/account-stacks-drafts";
import StackRowActions from "../../../components/stack-row-actions";
import { currentUser } from "../../../lib/auth";
import { myStacks, stackItems, stackTwins } from "../../../lib/stacks";
import { cardPools } from "../../../lib/card-pools";

export const instant = false;

export default async function AccountStacksPage() {
  await headers();
  const user = (await currentUser()) as { id: string; name?: string } | null;
  if (!user) {
    return (
      <main className="wrap" style={{ maxWidth: 640 }}>
        <p className="onedim" style={{ padding: "40px 0" }}>Sign in to see your stacks.</p>
        <Link href="/login?next=/account/stacks" className="cf0-viewbtn mono">sign in →</Link>
      </main>
    );
  }
  const mine = myStacks(user.id);
  // per-stack rows: the stack's items as unified cards (pools served so the
  // curator can even browse categories from their own shelf).
  const rows = mine.map(m => {
    const items = stackItems(m.id).map((i: { slug: string }) => i.slug);
    const pack = items.length ? cardPools(items.map(s => ({ slug: s }))) : { pools: {} as Record<string, string[]>, info: {} as Record<string, never> };
    const twins = items.length >= 2 ? stackTwins(items) : { twins: 0, first: null };
    return { stack: m, items, pools: pack.pools, info: pack.info, twins };
  });

  return (
    <main className="wrap cf0-main cf0">
      <section style={{ padding: "26px 0 8px" }}>
        <p className="cf0-eyebrow mono">your curations</p>
        <h1 className="cf0-cath1 cf0-display" style={{ margin: "0 0 8px" }}>My stacks</h1>
        <p style={{ opacity: 0.75, lineHeight: 1.55, maxWidth: 680, margin: "0 0 14px" }}>
          Every playlist you curated, laid out like the front page — one row per stack,
          newest first. The floating bar's in-progress bins live up top.
        </p>
      </section>

      {/* the floating bar's in-progress drafts */}
      <AccountStacksDrafts userId={user.id} />

      {/* published stacks: ONE ROW PER STACK, homepage-style */}
      {rows.map(r => (
        <section aria-label={`stack: ${r.stack.title}`} key={r.stack.id} style={{ marginTop: 30 }}>
          <div className="cf0-rowhead">
            <h2 className="cf0-h2 cf0-display">{r.stack.title}</h2>
            <StackRowActions stack={{ id: r.stack.id, slug: r.stack.slug, title: r.stack.title, claim: r.stack.claim }} />
          </div>
          <p style={{ opacity: 0.7, fontSize: "0.9rem", marginTop: -4 }}>{r.stack.claim}</p>
          {r.twins.twins > 0 ? (
            <p className="mono" style={{ fontSize: "0.74rem", margin: "0 0 6px" }}>
              <span style={{ color: "#5CFE9D" }}>⧉ {r.twins.twins} other curator{r.twins.twins === 1 ? "" : "s"} run this exact stack</span>
              {r.twins.first ? <> · first named <Link href={`/stack/${r.twins.first.slug}`} style={{ color: "#5CFE9D" }}>“{r.twins.first.title}”</Link> by {r.twins.first.by}</> : null}
            </p>
          ) : null}
          <CfCarousel label={`my stack: ${r.stack.title}`}>
            {r.items.map(s => {
              const info = r.info[s];
              return info ? (
                <UnifiedCard key={s} slug={s} pool={r.pools[s] ?? [s]} info={r.info} />
              ) : null;
            })}
          </CfCarousel>
        </section>
      ))}

      {rows.length === 0 && (
        <section style={{ margin: "40px 0 60px", padding: "26px 24px", border: "1px dashed rgba(255,255,255,0.22)", borderRadius: 14 }}>
          <p style={{ margin: 0, lineHeight: 1.6 }}>
            Nothing published yet. Open the <b>stack builder</b> or a card's <b>+ stack</b> chip,
            fill the bin, save — your rows appear right here.
          </p>
        </section>
      )}
    </main>
  );
}
