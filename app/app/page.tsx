// C-8 DESIGN REVERSAL — mainline homepage rebuilt in the v0 approved design
// language (compute-fund-v0/src/app/archive/page.tsx 642-950, Gui's approved
// hero/featured/recommended/strip/values sections) with LIVE board data.
// Section order is v0's: hero (eyebrow / typed-terminal display h1 / mono sub /
// CTAs / 3 real HeroMetrics / living photo panel) → auto-rotating
// featured photo-card (stats side panel + receipt cascade + dots) →
// "Recommended for you" behind the EXISTING 4 tabs (the C-4 aria work kept;
// v0 tab styling; the heading lives inside the client component so it renders
// exactly once) → "Open for funding" strip (v0 B-style with vbar) → the
// Kickstarter-style discovery rows: first the D5 MECHANISM rows (staff picks =
// ONLY the Gui-owned staff_pick flag; then What's buzzing now / Ready for
// forking / Community picks / Most funded this month, each one rollup in
// lib/discover.ts against real events/follows/donations), then the three v0
// board slices (Nearly funded / Just launched / Open for claims) — every row
// auto-hides unless ≥2 qualifying projects (staff picks ≥1; an empty mechanism
// is an honest empty, never an invented card), and each see-all lands on the
// closest /discover tab (velocity → trending, follows/claims → community) →
// the v0 value-prop trio. The global Shell (header + footer) stays mounted by
// the root
// layout; this page never mounts chrome (C-3 law).
//
// Data = the live SQLite board, read the EXACT /api/home way: the route's GET
// query + card math (usd = SUM(amount_cents)/100, pct = funded/budget_credits)
// are mirrored here so the homepage, /api/home and /discover can never
// disagree — the two extra live columns this page adds (claimed, per-project
// receipt count) feed the v0 furniture. Keep the query in sync with the route.
//   metrics  = machine-time under stewardship (Σ funded) · patrons (Σ donors) ·
//              runs on the record (receipts count) — server-computed, no fetch
//   featured = /api/home's featured rule (most funded, then deadline, oldest)
//              and heads the 5-card rotation pool
//   tabs     = trending / newest / ending / community (TAB_SORTS imported from
//              the route); tab clicks re-fetch /api/home?tab=X and swap only
//              the grid; the featured slot is never repeated in any grid
//   strip    = the 3 next-newest projects (v0 takes the Newest slice of 3)
//   art      = lib/art-map.ts places themed v0 archive art per slug
//              (illustrative placeholders; no logos anywhere)
// Board reads are dynamic (cacheComponents opt-out: the headers() read below
// is the same request-time trick /api/home uses).
import { headers } from "next/headers";
import type { Metadata } from "next";

// CF-S21 — share metadata for the homepage. The title stays the layout default
// ("Compute Fund — fund compute, not promises"); the page-level keys below add
// the description + OG/Twitter cards with a REAL hero plate thumb (the 800×363
// crop that always serves) — every image URL here is an on-disk verified asset.
export const OG_HERO_IMAGE = "https://computefund.dev/project-art/thumb/hero.jpg";
export const metadata: Metadata = {
  description:
    "Fund real open-source work with public, verifiable receipts. Patronage only — no investors, no equity. The Terminal Commons: donate, claim, and fork for the commons.",
  alternates: { canonical: "https://computefund.dev" },
  openGraph: {
    type: "website",
    title: "Compute Fund — fund compute, not promises",
    description:
      "Fund real open-source work with public, verifiable receipts. Patronage only — no investors, no equity.",
    url: "https://computefund.dev",
    siteName: "Compute Fund",
    images: [{ url: OG_HERO_IMAGE, width: 800, height: 363 }],
  },
  twitter: {
    card: "summary_large_image",
    title: "Compute Fund — fund compute, not promises",
    description:
      "Fund real open-source work with public, verifiable receipts. Patronage only — no investors, no equity.",
    images: [OG_HERO_IMAGE],
  },
};


// cacheComponents: the homepage is a BLOCKING route (live board + live metrics,
// no instant shell) — this is the "block" opt-out Next offers for routes whose
// every render must read runtime data (same spirit as /api/home).
export const instant = false;
import Link from "next/link";
import { db } from "../lib/db";
import { getCuratedListBySlug, curatedItemsWithVotes } from "../lib/curated";
import { listStacks, stackStats, featuredStack } from "../lib/stacks";
import { currentUser } from "../lib/auth";
import StackBuilder, { type BuilderCategory } from "./components/stack-builder";
import CfCarousel from "./components/cf-carousel";
import ComputeFundTransitModule from "./components/compute-fund-transit-module";
import { UnifiedCard } from "../components/home-client";
import { CuratedStackActions } from "../components/curated-stack-actions";
import { cardPools } from "../lib/card-pools";
import type { LiteCard } from "../lib/card-pools";
import SpatialNav from "./components/spatial-nav";
import { TAB_SORTS, type TabId } from "./api/home/route";
import {
  buzzing as buzzingSlugs, forkingReady, communityPicks, mostFunded30d, staffPicks,
  velocityBySlug, followsBySlug, isDemoProject,
} from "../lib/discover";
import { artFor, artThumb, THUMB_W, THUMB_H } from "../lib/art-map";
import {
  HeroFilm,
  HeroTyping,
  FeaturedRotator,
  MediaCard,
  CuratedVotePills,
  RecommendedTabs,
  type Cf0Card,
  type ReceiptLine,
  type TabDef,
} from "../components/home-client";

// Tab ids mirror the C-4 set; labels render through v0's lowercase + CSS
// uppercase (the active tab gets the ▸ prefix from the client component).
const TABS: TabDef[] = [
  { id: "trending", label: "trending" },
  { id: "newest", label: "newest" },
  { id: "ending", label: "ending soon" },
  { id: "community", label: "community priority" },
];
// The pre-tab default board (C-4 law: newest is the old homepage order).
const DEFAULT_TAB: TabId = "newest";

type Board = {
  cards: Cf0Card[];
  all: Cf0Card[];
  stacksPreview: Array<{ id: string; slug: string; title: string; claim: string; items: number }> | null;
  featuredStackData: ReturnType<typeof featuredStack>;
  stackStatsData: { stacks: number; runs: number; stones: number; builders: number };
  pool: Cf0Card[];
  recommended: Cf0Card[];
  strip: Cf0Card[];
  // Kickstarter-style discovery rows (each an honest slice of the SAME board
  // read — duplicates across curation rows are fine, no dedup law):
  nearly: Cf0Card[]; // pct 60..99, deadline asc
  launched: Cf0Card[]; // newest created first
  claims: Cf0Card[]; // unclaimed mirrors (CLAIM IT), newest first
  // D5 mechanism rows (same board read + the SQL rollups in lib/discover):
  buzzing: Cf0Card[]; // velocity > 0 over the last 7d, velocity desc
  forking: Cf0Card[]; // forkingReady() law (unclaimed + wanted + compute-quiet)
  picks: Cf0Card[]; // follows count desc (≥1 follow)
  funded30: Cf0Card[]; // SUM donations last 30d desc (≥1 donation row)
  staff: Cf0Card[]; // ONLY the Gui-owned staff_pick flag (≥1 → row shows)
  bigtech: Cf0Card[]; // Featured: Big Tech open source (category slice by meta stars)
  receipts: ReceiptLine[];
  claimedMap: Record<string, number>;
  totals: { funded: number; patrons: number; runs: number };
};

const usdFmt = (n: number) =>
  n.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });

function claimOf(p: Cf0Card, map: Record<string, number>): number {
  return p.claimed ?? map[p.slug] ?? 1;
}

async function loadBoard(): Promise<Board> {
  const empty: Board = {
    cards: [], all: [], stacksPreview: null, featuredStackData: null, stackStatsData: { stacks: 0, runs: 0, stones: 0, builders: 0 }, pool: [], recommended: [], strip: [],
    nearly: [], launched: [], claims: [],
    buzzing: [], forking: [], picks: [], funded30: [], staff: [], bigtech: [], receipts: [],
    claimedMap: {}, totals: { funded: 0, patrons: 0, runs: 0 },
  };
  try {
    // D5 rollup maps first — cards get velocity/follows at build time so every
    // sort downstream (incl. TAB_SORTS.trending/community) sorts a full card.
    const vel = velocityBySlug();
    const fols = followsBySlug();
    const rows = db
      .prepare(
        `SELECT p.slug, p.name, p.one_liner, p.cfq_id, p.budget_credits, p.deadline,
                p.logo_path, p.repo_url, p.created_at, p.claimed,
                (SELECT COUNT(*) FROM receipts r WHERE r.project_id = p.id) AS receipts,
                COALESCE(d.usd, 0) AS funded_usd, COALESCE(d.n, 0) AS donors,
                o.slug AS org_slug, o.name AS org_name
         FROM projects p
         LEFT JOIN (SELECT project_id, SUM(amount_cents) / 100.0 AS usd, COUNT(*) AS n
                    FROM donations WHERE demo != 2 GROUP BY project_id) d ON d.project_id = p.id
         LEFT JOIN orgs o ON o.id = p.owner_org_id
         WHERE p.status = 'active'`
      )
      .all() as Array<Record<string, unknown>>;

    const cards: Cf0Card[] = rows.map((r, i): Cf0Card => {
      const budget = Number(r.budget_credits) || 0;
      const funded = Number(r.funded_usd) || 0;
      const fraction = budget > 0 ? funded / budget : 0;
      return {
        slug: String(r.slug ?? ""),
        name: String(r.name ?? ""),
        one_liner: String(r.one_liner ?? ""),
        cfq_id: String(r.cfq_id ?? ""),
        budget_credits: budget,
        funded_usd: funded,
        donors: Number(r.donors) || 0,
        pct: Math.min(100, Math.round(fraction * 100)),
        fraction,
        deadline: String(r.deadline ?? ""),
        logo_path: (r.logo_path as string | null) || null,
        repo_url: (r.repo_url as string | null) || null,
        created_at: String(r.created_at ?? ""),
        org_slug: (r.org_slug as string | null) || null,
        org_name: (r.org_name as string | null) || null,
        claimed: Number(r.claimed) ? 1 : 0,
        unit: String(42 + i).padStart(4, "0"),
        art: artFor(String(r.slug ?? "")),
        receipts: Number(r.receipts) || 0,
        velocity: vel[String(r.slug ?? "")] ?? 0,
        follows: fols[String(r.slug ?? "")] ?? 0,
      };
    });

    // (Gui's law: curation surfaces exclude the engineering-probe demos.)
    const curation = cards.filter((p) => !isDemoProject(p));

    // Featured = /api/home's featured rule (most funded, soonest deadline, oldest).
    // (Gui 11/8 demo-leak report: the featured rotator drew from `cards`, letting
    // engineering-probe rows like big-tok headline the hero — featured + pool now
    // draw from the same curation set as every other homepage surface.)
    const featured =
      [...curation].sort(
        (a, b) =>
          b.funded_usd - a.funded_usd ||
          a.deadline.localeCompare(b.deadline) ||
          a.created_at.localeCompare(b.created_at)
      )[0] ?? null;

    // Rotation pool v0 = top-5; featured heads it, the rest ranked by funding
    // fraction then funded (the priority stand-in), oldest first on ties.
    const pool: Cf0Card[] = featured
      ? [
          featured,
          ...curation
            .filter((p) => p.slug !== featured.slug)
            .sort(
              (a, b) =>
                b.fraction - a.fraction ||
                b.funded_usd - a.funded_usd ||
                a.created_at.localeCompare(b.created_at)
            )
            .slice(0, 4),
        ]
      : [];

    // Kickstarter-style discovery rows — honest slices of this same board read.
    // (Gui 11/8 replaced the old "no dedup law": the same project must not fill
    // five rows down the page. Rows now consume one shared seen-set IN RENDER
    // ORDER — hero (featured + rotation pool) → Recommended → Open-for-funding
    // strip → staff → buzzing → forking → picks → most-funded → nearly →
    // just-launched → open-for-claims — so every card gets its first shot in the
    // row whose mechanism fits it best. A row still auto-hides when fewer than
    // its min survive dedupe (honest empty, never a filler card), and the
    // honest full board on /discover is untouched. The name-set also keeps two
    // same-titled rows (e.g. the corpus pass re-runs) from stacking in one row.)
    const seenSlugs = new Set<string>(pool.map((p) => p.slug));
    const seenNames = new Set<string>(pool.map((p) => p.name));
    const take = (list: Cf0Card[], n: number, keep?: (c: Cf0Card) => boolean): Cf0Card[] => {
      const out: Cf0Card[] = [];
      for (const c of list) {
        if (keep && !keep(c)) continue;
        if (seenSlugs.has(c.slug) || seenNames.has(c.name)) continue;
        out.push(c);
        seenSlugs.add(c.slug);
        seenNames.add(c.name);
        if (out.length >= n) break;
      }
      return out;
    };
    const takeSorted = (n: number, sort: (a: Cf0Card, b: Cf0Card) => number, keep?: (c: Cf0Card) => boolean): Cf0Card[] =>
      take([...curation].sort(sort), n, keep);
    const byOrder = (order: string[], keep?: (c: Cf0Card) => boolean): Cf0Card[] =>
      take(
        [...new Set(order)].map((s) => cards.find((c) => c.slug === s)).filter((c): c is Cf0Card => !!c),
        40, // GUI 12/07: rows scroll up to 40 projects (then a browse-all end card)
        keep
      );

    const recommended = takeSorted(40, TAB_SORTS[DEFAULT_TAB], (p) => !featured || p.slug !== featured.slug);

    // Open-for-funding strip = the next 3 after Recommended (the old shape
    // re-sorted the same slice and duplicated Recommended's cards verbatim).
    const strip = takeSorted(40, TAB_SORTS[DEFAULT_TAB], (p) => !featured || p.slug !== featured.slug);

    // D5 mechanism rows FIRST (they render first among the discovery rows):
    // the mechanisms are SQL rollups in lib/discover.ts; the composition here
    // only maps their slug order onto THIS board's cards. Every row auto-hides
    // when it has <2 qualifying projects (staff picks hide under 1 — one pick
    // is a curation, not a crowd). Empty mechanisms stay hidden: the fund shows
    // only what really happened, never invented rows.
    const staff = byOrder(staffPicks());
    const buzzing = byOrder(buzzingSlugs(), (c) => c.velocity > 0 && !isDemoProject(c));
    const forking = byOrder(forkingReady(), (c) => !isDemoProject(c));
    const picks = byOrder(communityPicks().map((c2) => c2.slug), (c) => !isDemoProject(c));
    const funded30 = byOrder(mostFunded30d().map((c2) => c2.slug), (c) => !isDemoProject(c));

    // Featured: Big Tech open source (Gui's row, 11/8) — the same featured-slice
    // mechanism as staff picks: category slice ORDERED BY GitHub stars (the meta
    // join) — the giants' genuinely open repos, no inventing, auto-hidden < 4.
    const bigtech = (() => {
      try {
        const slugs = db
          .prepare(
            `SELECT p.slug FROM projects p
             LEFT JOIN project_github_meta m ON m.slug = p.slug
             WHERE p.status = 'active' AND lower(p.category) = 'bigtech'
             ORDER BY COALESCE(m.stars, 0) DESC, p.created_at DESC
             LIMIT 40`
          )
          .all() as Array<{ slug: string }>;
        return take(
          slugs.map((s) => cards.find((c) => c.slug === s.slug)).filter((c): c is Cf0Card => !!c),
          40
        );
      } catch {
        return [];
      }
    })();

    // The three v0 board slices render after the mechanism rows — they consume
    // the seen-set next, in the same order.
    const nearly = takeSorted(40, TAB_SORTS["ending"], (p) => p.pct >= 60 && p.pct < 100);
    const launched = takeSorted(40, TAB_SORTS["newest"]);
    const claims = takeSorted(40, TAB_SORTS["newest"], (p) => claimOf(p, {}) === 0);

    // v0 receipt cascade → the real receipts table tail (public data).
    const receipts = (
      db
        .prepare(
          `SELECT r.model, r.cost_usd, p.name AS project
           FROM receipts r LEFT JOIN projects p ON p.id = r.project_id
           ORDER BY r.ts DESC LIMIT 6`
        )
        .all() as Array<Record<string, unknown>>
    ).map((r): ReceiptLine => {
      const c = Number(r.cost_usd) || 0;
      return {
        project: String(r.project ?? "unlinked receipt"),
        model: String(r.model ?? "—"),
        cost: c > 0 ? `$${c.toFixed(4).replace(/0+$/, "").replace(/\.$/, "")}` : "",
      };
    });

    const claimedMap: Record<string, number> = {};
    for (const c of cards) claimedMap[c.slug] = claimOf(c, {});

    const totals = {
      funded: cards.reduce((s, c) => s + c.funded_usd, 0),
      patrons: cards.reduce((s, c) => s + c.donors, 0),
      runs: (db.prepare("SELECT COUNT(*) AS n FROM receipts").get() as { n: number }).n,
    };

    const stacksPreview = listStacks(8);
    const stackStatsData = stackStats();
    const featuredStackData = featuredStack();
    return { cards, all: cards, pool, stacksPreview, stackStatsData, featuredStackData, recommended, strip, nearly, launched, claims, buzzing, forking, picks, funded30, staff, bigtech, receipts, claimedMap, totals };
  } catch (err) {
    // Hard DB failure degrades to the honest empty board (never an error page).
    console.error("home board read failed:", err);
    return empty;
  }
}

export default async function Home() {
  // Request-time read = the cacheComponents opt-out (dynamic board, live math).
  await headers();
  const board = await loadBoard();
  const { totals, claimedMap, receipts, stackStatsData, featuredStackData } = board;

  // GUI 12/07 — Interactive Gaming Stack Builder data: REAL catalog projects in
  // real category lanes; the AAA curated list pins the engines lane first; a
  // signed-in user's followed projects surface first (honest interaction signal).
  const builderUser = (await currentUser()) as { id: string } | null;
  let followedSlugs = new Set<string>();
  if (builderUser) {
    try {
      followedSlugs = new Set(
        (db.prepare("SELECT p.slug FROM follows f JOIN projects p ON p.id = f.project_id WHERE f.user_id = ?").all(builderUser.id) as Array<{ slug: string }>).map(r => r.slug),
      );
    } catch { /* follows unavailable -> catalog fallback order */ }
  }
  const aaaOrder = new Map(curatedItemsWithVotes(getCuratedListBySlug("build-your-first-aaa-game-with-ai")?.id ?? "") .map(i => [i.slug, i.pos] as const));
  const laneRows = db.prepare(
    `SELECT slug, name, one_liner AS one, logo_path, repo_url AS repo, subcategory AS sub, category FROM projects
     WHERE category IN ('gaming','3d','audio','tools') ORDER BY name`,
  ).all() as Array<{ slug: string; name: string; one: string | null; logo_path: string | null; repo: string | null; sub: string | null; category: string }>;
  const lane = (cat: string, label: string): BuilderCategory => ({
    key: cat, label,
    projects: laneRows.filter(r => r.category === cat)
      .sort((a, b) => {
        const fa = followedSlugs.has(a.slug) ? 1 : 0, fb = followedSlugs.has(b.slug) ? 1 : 0;
        if (fb !== fa) return fb - fa;                                  // interacted-with first
        const aa = aaaOrder.get(a.slug) ?? 99, ab = aaaOrder.get(b.slug) ?? 99;
        if (ab !== aa) return aa - ab;                                  // AAA-curated first
        return a.name.localeCompare(b.name);
      })
      .slice(0, 12)
      .map(r => ({ slug: r.slug, name: r.name, desc: r.one ?? "", art: r.logo_path ? artThumb(r.logo_path) : "", repo: r.repo, sub: r.sub, followed: followedSlugs.has(r.slug) })),
  });
  const stackBuilderCats: BuilderCategory[] = [
    lane("gaming", "Engines & physics"),
    lane("3d", "3D & animation"),
    lane("audio", "Audio"),
    lane("tools", "Tools & pipelines"),
  ];

  // Discovery rows render only when ≥2 qualifying projects exist (never an
  // invented card): nearly-funded → ending tab, just-launched → newest,
  // open-for-claims → community tab (the outreach angle). D5 rows join them in
  // v0-strip order — staff picks first (curation beats algorithms; the flag is
  // Gui-owned, so its row hides entirely while the flag is 0 everywhere), then
  // the four mechanisms, each see-all mapping to its closest /discover tab
  // (buzzing/most-funded → trending = velocity, forking/picks → community).
  const discoveryRows = (
    [
      { id: "staff-picks", title: "Staff picks", tab: "", min: 1, cards: board.staff },
      { id: "featured-bigtech", title: "Featured: Big Tech open source", tab: "", min: 4, cards: board.bigtech, href: "/discover?cat=bigtech" },
      { id: "buzzing-now", title: "What's buzzing now", tab: "trending", min: 2, cards: board.buzzing },
      { id: "ready-for-forking", title: "Ready for forking", tab: "community", min: 2, cards: board.forking },
      { id: "community-picks", title: "Community picks", tab: "community", min: 2, cards: board.picks },
      { id: "most-funded-30d", title: "Most funded this month", tab: "trending", min: 2, cards: board.funded30 },
      { id: "nearly-funded", title: "Nearly funded", tab: "ending", min: 2, cards: board.nearly },
      { id: "just-launched", title: "Just launched", tab: "newest", min: 2, cards: board.launched },
      { id: "open-for-claims", title: "Open for claims", tab: "community", min: 2, cards: board.claims },
    ] as const
  ).filter((row) => row.cards.length >= row.min);

  // CURATED LIST (Gui 12/05): editorial seed -> community votes reorder/demote.
  // Vote pills rendered on the cards; votes never auto-add unlisted projects.
  const curated = getCuratedListBySlug("build-your-first-aaa-game-with-ai");
  const curatedRow: { id: string; title: string; tab: string; min: number; cards: Cf0Card[]; href?: string; claim: string; invite: string; netBySlug: Record<string, number> } | null =
    curated
      ? (() => {
          const items = curatedItemsWithVotes(curated.id);
          const slugSet = new Set(items.map(i => i.slug));
          const cards = board.all
            .filter((c) => slugSet.has(c.slug))
            .sort((a, b) => {
              const na = items.find(i => i.slug === a.slug)?.net ?? 0;
              const nb = items.find(i => i.slug === b.slug)?.net ?? 0;
              if (nb !== na) return nb - na; // community first
              return (items.find(i => i.slug === a.slug)?.pos ?? 99) - (items.find(i => i.slug === b.slug)?.pos ?? 99);
            });
          if (curated.cap && cards.length > curated.cap) cards.length = curated.cap;
          const netBySlug: Record<string, number> = {};
          for (const it of items) netBySlug[it.slug] = it.net;
          return { id: "curated-aaa", title: curated.title, tab: "", min: 1, cards, href: "/discover?cat=gaming", claim: curated.claim, invite: curated.invite, netBySlug };
        })()
      : null;
  if (curatedRow && curatedRow.cards.length >= curatedRow.min) {
    (discoveryRows as unknown as Array<{ id: string; title: string; tab: string; min: number; cards: Cf0Card[]; href?: string; claim?: string; invite?: string; netBySlug?: Record<string, number> }>).unshift(curatedRow);
  }

  // GUI 12/18 — the card POOLS for every unified card's ▲▼ category browsing
  // (itself + same subcategory, then same category, cap 12; forks ride in via
  // the shared category). The engine serves it — never handwritten.
  const allCards: Array<{ slug: string }> = [
    ...board.cards, ...board.recommended, ...board.strip,
  ];
  const { pools: cardPoolMap, info: cardPoolInfo } = cardPools(allCards);

  return (
    <main className="wrap cf0-main cf0">
      <SpatialNav />
      {/* ── hero (v0 archive 644-706) ── */}
      <section className="cf0-hero" data-spatial>
        <div className="cf0-hero-copy">
          <p className="cf0-eyebrow mono">patronage only · receipts are the product</p>
          <HeroTyping />
          <p className="cf0-sub mono">
            &gt; real open-source projects, mirrored for the commons. fund the tools you
            believe in — every claim verified, every run receipted, every token
            accounted. investors: none.
          </p>
          <div className="cf0-ctas">
            <Link href="/discover" className="cf0-btn mono">
              explore projects →
            </Link>
            <Link href="/guide" className="cf0-btn-ghost mono">
              how it works
            </Link>
          </div>
          <div className="cf0-metrics">
            <div className="cf0-metric">
              <p className="cf0-metric-v mono">{usdFmt(totals.funded)}</p>
              <p className="cf0-metric-l mono">machine-time under stewardship</p>
            </div>
            <div className="cf0-metric">
              <p className="cf0-metric-v mono">{String(totals.patrons)}</p>
              <p className="cf0-metric-l mono">patrons</p>
            </div>
            <div className="cf0-metric">
              <p className="cf0-metric-v mono">{String(totals.runs)}</p>
              <p className="cf0-metric-l mono">runs on the record</p>
            </div>
          </div>
        </div>
        <HeroFilm />
      </section>

      {/* ── featured project (auto-rotating) ── */}
      {board.pool.length > 0 && (
        <FeaturedRotator pool={board.pool} receipts={receipts} claimedMap={claimedMap} />
      )}

      {/* CF-S12 COMPUTE FUND transit module (the ONLY home-page map):
          enclosed windowed card, removable by deleting
          components/compute-fund-transit-module.tsx + this one mount line */}
      <ComputeFundTransitModule />

      {/* ── recommended for you (tabs + photo grid; the section + heading live
          inside RecommendedTabs — page-level wrapper removed C-9: the heading
          used to render twice) ── */}
      <RecommendedTabs
        tabs={TABS}
        initial={board.recommended}
        initialTab={DEFAULT_TAB}
        claimedMap={claimedMap}
      />

      {/* ── open for funding strip (v0 B-style) ── */}
      <section className="cf0-section" aria-label="open for funding">
        <div className="cf0-rowhead">
          <h2 className="cf0-h2 cf0-display">Open for funding</h2>
          <Link href="/discover" className="cf0-seeall mono">
            see all projects →
          </Link>
        </div>
        {board.strip.length ? (
          <CfCarousel label="open for funding">
            {board.strip.map((p) => (
              <UnifiedCard key={p.slug} slug={p.slug} pool={cardPoolMap[p.slug] ?? [p.slug]} info={cardPoolInfo}
                           claimedMap={claimedMap} followedSlugs={followedSlugs} />
            ))}
            <Link href="/discover" className="cf-cc-browse">
              browse all open-for-funding projects →
            </Link>
          </CfCarousel>
        ) : (
          <div className="cf0-warm" role="status">
            <p>No live projects on the board yet — be the first to name the question and fund it.</p>
          </div>
        )}
      </section>

      {/* ── discovery rows (Kickstarter-style slices of the same board read;
          a row renders only when ≥2 qualifying projects exist — staff picks
          ≥1; D5 rows see-all → the closest /discover tab) ── */}
      {discoveryRows.map((row) => (
        <section key={row.id} className="cf0-section" aria-label={row.id}>
          <div className="cf0-rowhead">
            <h2 className="cf0-h2 cf0-display">{row.title}</h2>
            {(row as unknown as { id?: string }).id?.startsWith("curated-") ? (
              <CuratedStackActions mode="save-edit" title={row.title}
                claim={(row as unknown as { claim?: string }).claim ?? ""}
                slugs={(row as unknown as { cards: Array<{ slug: string }> }).cards.map(c => c.slug)} />
            ) : null}
            {(row as unknown as { claim?: string }).claim ? (
              <p className="mono" style={{ width: "100%", opacity: 0.7, fontSize: "0.85rem", margin: "6px 0 0" }}>
                claim: {(row as unknown as { claim: string }).claim}
                {" — "}{(row as unknown as { invite: string }).invite}
              </p>
            ) : null}
            <Link
              href={row.tab ? `/discover?tab=${row.tab}` : (row as any).href ?? "/discover"}
              className="cf0-seeall mono"
            >
              see all →
            </Link>
          </div>
          <CfCarousel label={row.title}>
            {row.cards.map((p, i) => (
              <UnifiedCard slug={p.slug} pool={cardPoolMap[p.slug] ?? [p.slug]} info={cardPoolInfo}
                       claimedMap={claimedMap}
                       followedSlugs={followedSlugs} />
            ))}
            {!((row as unknown as { id?: string }).id ?? "").startsWith("curated-") ? (
              <Link href={row.tab ? `/discover?tab=${row.tab}` : (row as any).href ?? "/discover"} className="cf-cc-browse">
                browse all the {row.title.toLowerCase()} projects →
              </Link>
            ) : null}
                      {(row as unknown as { id?: string }).id?.startsWith("curated-") ? (
              <CuratedStackActions mode="browse-all" title={row.title}
                claim={(row as unknown as { claim?: string }).claim ?? ""}
                slugs={(row as unknown as { cards: Array<{ slug: string }> }).cards.map(c => c.slug)} />
            ) : null}
          </CfCarousel>
        </section>
      ))}

      {/* GUI 12/07 CURATION WIDGET (physicalization) */}

      <section className="cf0-section" aria-label="curate-your-stack">
        <div className="cf0-rowhead">
          <h2 className="cf0-h2 cf0-display">Curate your stack</h2>
          <Link href="/stacks" className="cf0-seeall mono">browse stacks →</Link>
        </div>
        <p className="mono" style={{ opacity: 0.7, margin: "0 0 14px", fontSize: "0.85rem" }}>
          the playlist of provenance: every tool you used, receipted - AI made output infinite; what is scarce now is provenance, trust, and care.
        </p>
        {(stackStatsData.stacks > 0 || stackStatsData.runs > 0 || stackStatsData.stones > 0) ? (
          <p className="mono cf0-phos-s" style={{ margin: "0 0 12px", fontSize: "0.85rem" }}>
            {stackStatsData.stacks} {stackStatsData.stacks === 1 ? "stack" : "stacks"}
            {" · "}{stackStatsData.runs} builder {stackStatsData.runs === 1 ? "run" : "runs"}
            {" · "}{stackStatsData.stones} {stackStatsData.stones === 1 ? "stone" : "stones"} placed
            {" — the community tests, votes, and funds the missing pieces until the claim is true."}
          </p>
        ) : null}
        {featuredStackData ? (
          <div aria-label="featured stack" style={{ border: "1px solid rgba(255,255,255,0.2)", borderRadius: 14, padding: "18px 20px", margin: "0 0 18px", background: "rgba(255,255,255,0.03)" }}>
            <div className="mono" style={{ fontSize: "0.74rem", opacity: 0.75, margin: "0 0 6px" }}>◆ maintainers&rsquo; stack</div>
            <h3 className="cf0-display" style={{ margin: "0 0 6px", fontSize: "1.3rem" }}>{featuredStackData.title}</h3>
            <p style={{ opacity: 0.85, lineHeight: 1.55, margin: "0 0 14px", maxWidth: 780 }}>{featuredStackData.claim}</p>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
              {featuredStackData.items.map(it => (
                <Link key={it.slug} href={`/project/${it.slug}`} title={it.one_liner} style={{ color: "inherit", textDecoration: "none" }}>
                  <span className="mono" style={{ display: "inline-block", border: "1px solid rgba(255,255,255,0.16)", borderRadius: 999, padding: "4px 11px", fontSize: "0.8rem" }}>
                    {it.name}{it.stones > 0 ? ` ▣ ${it.weight}` : ""}
                  </span>
                </Link>
              ))}
            </div>
            <div style={{ display: "flex", gap: 14, alignItems: "baseline", marginTop: 14, flexWrap: "wrap" }}>
              <Link href={`/stack/${featuredStackData.slug}`} style={{ color: "inherit", fontWeight: 600 }}>open the stack →</Link>
              <span className="mono" style={{ opacity: 0.6, fontSize: "0.78rem" }}>
                {featuredStackData.items.length} tools · {featuredStackData.runners} {featuredStackData.runners === 1 ? "builder" : "builders"} ran it
              </span>
            </div>
          </div>
        ) : null}
        <StackBuilder categories={stackBuilderCats} signedIn={!!builderUser} />
        {(board.stacksPreview ?? []).length ? (
          <p className="mono" style={{ margin: "10px 0 0", fontSize: "0.74rem", opacity: 0.55 }}>
            recent community stacks:{" "}
            {(board.stacksPreview ?? []).slice(0, 4).map(s => (
              <Link key={s.id} href={`/stack/${s.slug}`} style={{ color: "inherit", textDecoration: "none" }}>
                {s.title} · {s.items} tools
              </Link>
            )).reduce((acc: React.ReactNode, el, i) => acc === null ? el : <>{acc}{"  ·  "}{el}</>, null)}
            {" — "}<Link href="/stacks" style={{ color: "inherit" }}>browse all →</Link>
          </p>
        ) : null}
      </section>
      <section className="cf0-values" aria-label="how the fund works">
        <div className="cf0-value">
          <span className="cf0-glyph mono" aria-hidden="true">⌘</span>
          <span className="cf0-value-body">
            <h3>A community of builders</h3>
            <p className="mono">
              Creators, researchers, and everyday people funding useful work together — no
              investors in the ledger, patronage only.
            </p>
          </span>
        </div>
        <div className="cf0-value">
          <span className="cf0-glyph mono" aria-hidden="true">◎</span>
          <span className="cf0-value-body">
            <h3>Receipts you can verify</h3>
            <p className="mono">
              Every run, prompt, and cost is public. The receipts are the product — open to
              verify, auditable by anyone.
            </p>
          </span>
        </div>
        <div className="cf0-value">
          <span className="cf0-glyph mono" aria-hidden="true">⇄</span>
          <span className="cf0-value-body">
            <h3>No dead tokens</h3>
            <p className="mono">
              Unclaimed work passes the torch: day 90 the community steers parked tokens to
              forks and keeps projects alive. No gates, no gatekeepers.
            </p>
          </span>
        </div>
      </section>
    </main>
  );
}
