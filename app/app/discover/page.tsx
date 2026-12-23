// THE STANDARD CATEGORY TEMPLATE PAGE (Gui's ask, 2026-11-06): /discover is
// ONE page that serves the full catalog AND every category and subcategory
// (?cat=…, ?cat=&sub=… from the rail) in the homepage's v0 design language —
// no forks, the tabs and single Shell stay. This file renders <main> only
// (never its own chrome — C-3 law); main carries .cf0/.cf0-main so the v0
// tokens scope the whole board (same design feel as the homepage; v0 ignores
// the light-theme toggle by design).
//
// Data = a tiny server-side lib/db read (same active board slice + donations
// sum as /api/home, so homepage and catalog can never disagree), sorted by the
// SAME four tabs as the homepage (?tab=): trending (D5: the velocity rollup —
// 7-day fund×10/follow×3/view×1) / newest (default) / ending soon (deadline
// asc, nothing excluded — funded stays visible) / community priority (D5:
// follows count desc with the velocity rollup as tiebreak — the real M6.1
// seed). The tab list is a plain GET form of real <button role=tab> semantics
// that navigates without any client JS; the active tab is aria-selected and
// the grid is its tabpanel.
//
// D5: the two mechanism tabs are REAL — trending = the velocity rollup,
// community = follows count desc. Card counts stay mirrored with /api/home.
//
// Header pass v2 (Gui-approved): ?cat=<top>&sub=<sub> (slugified link params
// from the rail drawers) filter the board. LAW: when a category filter is
// present it takes PRECEDENCE over the tab ORDER — the category board renders
// newest-first, and the tab form carries the filter as hidden inputs (the
// tabs stay reachable; the status line states what actually ordered the grid).
//
// Template header (the v0 block): when a filter is present the page opens with
// the mono eyebrow 'BROWSING COMPUTE', the display heading = the pretty
// category (+' · '+pretty sub), one honest line from lib/categories' copy map,
// and SERVER-rendered chips: '<n> projects' + the sibling sub links as
// selectable chips (the current sub is phos-highlighted via .cf0-fchip.on).
// Clicking a chip re-enters page 1. The plain catalog renders the same block
// with the full-board count.
//
// Pagination: SERVER-side, 8 cards/page (?page=N; prev/next are real <Link>s
// styled like the tab buttons — no JS; tab submits and filter chips carry no
// ?page, so they reset to page 1). Out-of-range pages clamp to the last page.
//
// Grid + empties: the board is a paginated GRID of UnifiedCard (the merged
// platform card, components/home-client — claim status, pct/vbar, claim-it
// anatomy; cardPools powers the ▲▼ lane cycling). GUI'S LAW: /discover keeps
// the FULL
// honest board — the demo-project exclusion is NOT applied here (unlike the
// homepage's curation rows). The honest empty states keep their copy and name
// the sub when one is set. An unreadable DB degrades to the same honest
// empty — never an error page (a failed pools engine degrades the same way:
// never stub cards). The board keeps the static deadline text inside the
// card, as the homepage standard does; the old per-card hydration-safe
// DaysLeft chip belonged to MediaCard and cannot ride the pool-cycling
// UnifiedCard (the chip would keep the base card's days while the ▲▼ cycles
// another member — wrong information), so it is retired here with the note.
//
// Streaming law (set by /p/[slug], 2026-11-06): header pass v2 hit the
// /discover Suspense-hole's dev fill aborting out-of-place (stale shell +
// content appended inert after the scripts — the "runs TWICE per request in
// dev" double-pass the /p comment already warned about). The board is a
// BLOCKING route now, same as /p: `instant = false` + a top-level headers()
// await = ONE runtime pass per request, nothing at build time, normal
// in-place hydration; the Suspense hole is gone (no fallback needed).
import { headers } from "next/headers";
import Link from "next/link";
import type { Metadata } from "next";
import { db } from "../../lib/db";
import { velocityBySlug, followsBySlug, forYou, logSearch } from "../../lib/discover";
import { currentUser } from "../../lib/auth";
import type { HomeCard, TabId } from "../api/home/route";
import { CATEGORY_TAXONOMY, normCat, prettyLabel, slugify, categoryBlurb } from "../../lib/categories";
import { artFor } from "../../lib/art-map";
// UnifiedCard = THE merged platform card (builder-lane chrome + every bit of
// media-card furniture: unit/CFQ, claim status, pct/vbar, patrons, deadline,
// claim-it + '+ stack' chips — serializable props only, powered by cardPools).
// CfCarousel = the one rail (the FOR YOU band renders through it).
import { UnifiedCard, type Cf0Card } from "../../components/home-client";
import CfCarousel from "../components/cf-carousel";
import { cardPools, type LiteCard } from "../../lib/card-pools";

export const metadata: Metadata = {
  title: "Discover — Compute Fund",
  description:
    "The live catalog of projects seeking patronage: trending, newest, ending soon, community priority. Every run posts a public receipt.",
  // CF-S21: OG/Twitter sharing cards added to this page (home/og law).
  openGraph: {
    type: "website",
    title: "Discover — Compute Fund",
    description:
      "The live catalog of projects seeking patronage: trending, newest, ending soon, community priority. Every run posts a public receipt.",
    url: "https://computefund.dev/discover",
    siteName: "Compute Fund",
    images: [{ url: "https://computefund.dev/project-art/thumb/hero.jpg", width: 800, height: 363 }],
  },
  twitter: {
    card: "summary_large_image",
    title: "Discover — Compute Fund",
    description:
      "The live catalog of projects seeking patronage: trending, newest, ending soon, community priority. Every run posts a public receipt.",
    images: ["https://computefund.dev/project-art/thumb/hero.jpg"],
  },
};

// Request-keyed blocking route (the /p/[slug] cacheComponents law): one
// runtime pass per request, no prerender, no hole.
export const instant = false;

// Tab ids/labels mirror the homepage TABS line-for-line (server twin).
const TABS: Array<{ id: TabId; label: string }> = [
  { id: "trending", label: "Trending" },
  { id: "newest", label: "Newest" },
  { id: "ending", label: "Ending soon" },
  { id: "community", label: "Community priority" },
];

// Mirrors /api/home parseTab/TAB_SORTS (types imported from the route keep one
// card shape; the comparators are duplicated here because a route module is an
// entry point — values are never imported out of one).
function parseTab(raw: string | null | undefined): TabId {
  const v = (raw ?? "").toLowerCase().replace(/[^a-z]/g, "");
  if (v === "trending") return "trending";
  if (v === "endingsoon" || v === "ending") return "ending";
  if (v === "community" || v === "communitypriority") return "community";
  return "newest";
}
const TAB_SORTS: Record<TabId, (a: HomeCard, b: HomeCard) => number> = {
  // D5 trending: velocity desc (the rollup), then most funded, then oldest.
  trending: (a, b) =>
    (b.velocity ?? 0) - (a.velocity ?? 0) ||
    b.funded_usd - a.funded_usd ||
    a.created_at.localeCompare(b.created_at),
  newest: (a, b) => b.created_at.localeCompare(a.created_at),
  ending: (a, b) =>
    a.deadline.localeCompare(b.deadline) ||
    b.fraction - a.fraction ||
    a.created_at.localeCompare(b.created_at),
  // D5 community priority: follows desc, velocity tiebreak, slug determinism
  // (mirrors /api/home TAB_SORTS exactly — the M6.1 seed is now the real move).
  community: (a, b) =>
    (b.follows ?? 0) - (a.follows ?? 0) ||
    (b.velocity ?? 0) - (a.velocity ?? 0) ||
    a.slug.localeCompare(b.slug),
};

// Template-pagination page size (Gui: "6 cards/page... use 8").
const PAGE_SIZE = 8;

type SP = { searchParams: Promise<Record<string, string | string[] | undefined>> };

export default async function DiscoverPage({ searchParams }: SP) {
  // The top-level headers() await is the request-time opt-out — after it the
  // board can read searchParams + the DB inline (single pass, no hole).
  await headers();
  return (
    <main className="wrap cf0 cf0-main">
      <DiscoverBoard searchParams={searchParams} />
    </main>
  );
}

function pick(sp: Record<string, string | string[] | undefined>, key: string): string {
  const v = sp[key];
  return (Array.isArray(v) ? v[0] : v) ?? "";
}

async function DiscoverBoard({
  searchParams,
}: {
  searchParams: SP["searchParams"];
}) {
  const sp = await searchParams;
  const tab = parseTab(pick(sp, "tab"));

  // -- header pass v2: ?cat= / ?sub= (slug params from the rail) --------------
  // The rail links carry SLUGS (slugify), the DB rows carry display forms
  // ("recomp ports", "decision-models") — the two meet only through normCat
  // (lowercase, dashes <-> spaces), the same tolerant compare /api/categories
  // uses, so ?cat=gaming&sub=recomp-ports and a ?sub=recomp%20ports variant
  // both resolve. Unknown cats still filter (honestly empty).
  // SPREAD-400 (Gui 11/8): ?q= = full-catalog search (star-weighted) and
  // ?plat= = the platform FILTER (windows/mac/linux/android/ios/web — filter,
  // never a category; platforms = the per-row CSV, NULL = unspecified).
  const catSlug = slugify(pick(sp, "cat"));
  const subSlug = slugify(pick(sp, "sub"));
  const qRaw = (pick(sp, "q") ?? "").trim().slice(0, 80);
  const platRaw = slugify(pick(sp, "plat"));
  const tagRaw = slugify(pick(sp, "tag"));
  const PLATS = ["windows", "mac", "linux", "android", "ios", "web"];
  const catNorm = catSlug ? normCat(catSlug) : "";
  const subNorm = subSlug ? normCat(subSlug) : "";
  const taxTop = catNorm ? CATEGORY_TAXONOMY.find((t) => normCat(t.top) === catNorm) : undefined;
  const taxSub = taxTop && subNorm ? taxTop.subs.find((s) => normCat(s) === subNorm) : undefined;
  const catLabel = taxTop ? taxTop.top : catSlug ? catSlug.replace(/-/g, " ") : "";
  const subLabel = taxSub ? taxSub : subNorm ? subSlug.replace(/-/g, " ") : "";
  const hasCat = catNorm !== "";

  // -- server-side pagination ------------------------------------------------
  let page = Math.max(1, parseInt(pick(sp, "page") || "1", 10) || 1);

  // SPREAD-400: per-slug side map (platforms CSV + stars) driving ?plat= and
  // the star-weighted ?q= sort without widening the card shape — assigned from
  // the same rows read that builds the cards (inside the try below).
  const sideMap: Record<string, { platforms: string; stars: number }> = {};

  let allIn: Cf0Card[] = []; // the full active board (stable unit indexing)
  let dbFailed = false;
  try {
    const vel = velocityBySlug();
    const fols = followsBySlug();
    const rows = db
      .prepare(
        `SELECT p.slug, p.name, p.one_liner, p.cfq_id, p.budget_credits, p.deadline,
                p.logo_path, p.repo_url, p.created_at, p.category, p.subcategory, p.claimed, p.platforms, p.tags,
                COALESCE(m.stars, 0) AS stars,
                (SELECT COUNT(*) FROM receipts r WHERE r.project_id = p.id) AS receipts,
                COALESCE(d.usd, 0) AS funded_usd, COALESCE(d.n, 0) AS donors,
                o.slug AS org_slug, o.name AS org_name
         FROM projects p
         LEFT JOIN project_github_meta m ON m.slug = p.slug
         LEFT JOIN (SELECT project_id, SUM(amount_cents) / 100.0 AS usd, COUNT(*) AS n
                    FROM donations WHERE demo != 2 GROUP BY project_id) d ON d.project_id = p.id
         LEFT JOIN orgs o ON o.id = p.owner_org_id
         WHERE p.status = 'active'`
      )
      .all() as Array<Record<string, unknown>>;
    // Same card math as /api/home + the homepage board (usd = SUM/100,
    // pct = funded/budget), enriched with the unified-card furniture: claimed,
    // per-project receipt count, UNIT placeholder index, themed art. The unit
    // index is stable (board row order), so pagination never re-numbers cards.
    allIn = rows.map((r, i): Cf0Card => {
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
        velocity: vel[String(r.slug ?? "")] ?? 0,
        follows: fols[String(r.slug ?? "")] ?? 0,
        category: (r.category as string | null) ?? null,
        subcategory: (r.subcategory as string | null) ?? null,
        tagsJson: typeof r.tags === 'string' ? r.tags : null,
        claimed: Number(r.claimed) ? 1 : 0,
        receipts: Number(r.receipts) || 0,
        unit: String(42 + i).padStart(4, "0"),
        art: artFor(String(r.slug ?? "")),
      };
    });
    // SPREAD-400: per-slug side map (platforms CSV + stars) driving ?plat= and
    // the star-weighted ?q= sort without widening the card shape.
    for (const r of rows) {
      sideMap[String(r.slug ?? "")] = {
        platforms: String(r.platforms ?? ""),
        stars: Number(r.stars) || 0,
      };
    }
  } catch (err) {
    // Hard DB failure degrades to the honest empty state — never an error page
    // (the same degrade law as /api/home).
    console.error("discover board read failed:", err);
    dbFailed = true;
  }

  // Category/sub WHERE-equivalents in JS (the tolerant compare has to
  // normalize both sides — the DB may store "decision-models" while the
  // taxonomy top says "decision models"). inCat keeps the cat-unsubbed set for
  // the header chips' honest counts.
  const inCat = hasCat
    ? allIn.filter((c) => normCat(c.category ?? "") === catNorm)
    : allIn;
  let cards = subNorm
    ? inCat.filter((c) => normCat(c.subcategory ?? "") === subNorm)
    : inCat;

  // SPREAD-400: ?q= search then ?plat= platform filter (compose in order:
  // cat -> sub -> q -> plat). Search = token AND over name/one_liner/category/
  // subcategory; the board then ranks STAR-WEIGHTED (name-hit > token count >
  // GitHub stars from the meta join). Platform filter = the CSV carries the
  // slug; NULL = only matches the unspecified pseudo-bucket (honest: a project
  // that never claimed a platform sits out of every plat filter).
  const qTokens = qRaw.toLowerCase().split(/[\s,.-]+/).filter(Boolean);
  // D5.2 search synonyms (Gui: "make it more like Google"): purpose-words alias
  // to the vocabulary that actually lives in one-liners. Adjust the map; the
  // engine stays modular. Original tokens always kept.
  const SYN: Record<string, string[]> = {
    social: ["social", "media", "twitter", "mastodon", "post", "scheduler"],
    media: ["media", "social", "post", "scheduler"],
    marketing: ["marketing", "outreach", "crm", "scheduler", "social", "email"],
    outreach: ["outreach", "crm", "email", "marketing"],
    email: ["email", "mail", "smtp", "inbox"],
    gpu: ["gpu", "verilog", "fpga", "cuda", "graphics"],
    hardware: ["hardware", "verilog", "fpga", "firmware", "schematic", "pcb", "hdl"],
    chat: ["chat", "chatbot", "assistant", "llm"],
    agent: ["agent", "mcp", "bot", "assistant", "ai"],
    ai: ["ai", "llm", "agent", "model"],
    photo: ["photo", "image", "psd", "editor"],
    video: ["video", "edit", "transcode", "movie"],
    game: ["game", "gaming", "emu", "recomp", "decomp"],
    games: ["game", "gaming", "emu", "recomp", "decomp"],
    music: ["audio", "music", "synth", "daw"],
    scheduler: ["scheduler", "cron", "calendar", "social"],
    pdf: ["pdf", "reader"],
    notes: ["notes", "markdown", "journal", "docs"],
  };
  const qExpanded = [...new Set(qTokens.flatMap((t) => SYN[t] ? [t, ...SYN[t]] : [t]))];
  if (qTokens.length) {
    const hay = (c: Cf0Card) =>
      `${c.name} ${c.one_liner} ${c.category ?? ""} ${c.subcategory ?? ""} ${c.tagsJson ?? ""}`.toLowerCase();
    const scored = cards
      .map((c) => {
        const h = hay(c);
        const s = sideMap[c.slug]?.stars ?? 0;
        const nameHit = qExpanded.some((t) => c.name.toLowerCase().includes(t));
        const tokenHits = qExpanded.filter((t) => h.includes(t)).length;
        return { c, rank: (nameHit ? 1e12 : 0) + tokenHits * 1e6 + s };
      })
      .filter((x) => x.rank >= 1e6)
      .sort((a, b) => b.rank - a.rank || a.c.slug.localeCompare(b.c.slug))
      .map((x) => x.c);
    cards = scored;
  }
  const prePlat = cards; // chips count against the board BEFORE the plat filter
  if (platRaw && !["unspecified"].includes(platRaw)) {
    cards = cards.filter((c) => (sideMap[c.slug]?.platforms ?? "").split(",").includes(platRaw));
  }
  // D5.2 tag filter: ?tag= matches the inferred tag set (dashes/space tolerant)
  if (tagRaw) {
    const tn = tagRaw.replace(/-/g, " ");
    cards = cards.filter((c) => {
      try { return JSON.parse(c.tagsJson ?? "[]").some((t: string) => String(t).toLowerCase().replace(/-/g, " ") === tn); }
      catch { return false; }
    });
  }

  if (hasCat) {
    // cat precedence (the documented law above): a filtered category board is
    // ALWAYS newest-first, regardless of ?tab — the tab form stays reachable
    // but a filtered category cannot be reordered by tab.
    cards.sort((a, b) => b.created_at.localeCompare(a.created_at));
  } else if (qTokens.length) {
    // SPREAD-400 search law: an active ?q= KEEP its star-weighted rank — the
    // tab sort must not reshuffle search results.
  } else {
    cards = [...cards].sort(TAB_SORTS[tab]);
  }
  // D5.3: log the search — q + the final result count (after the q filter,
  // before pagination), anonymized: only the query and the count are recorded.
  if (qRaw) logSearch(qRaw, cards.length);

  // The pagination slice: 8 per page; ?page beyond the last clamps to it (the
  // status line still carries the full honest count).
  const total = cards.length;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  if (page > totalPages) page = totalPages;
  // D5.2 "FOR YOU" (Gui 11/18): logged-in personal band — the affinity ladder,
  // already-interacted removed, active-only. Private: sourced from the user's
  // own events; renders only for that user. Degrades to nothing when signed out.
  // Unified-card pass: the band now carries SLUGS only — the cards fetch the
  // real funded/pct/deadline data through cardPools, so the band can never
  // show the fabricated zeros (budget 0 · pct 0 · no deadline) stubbed here
  // before. The user's own follows ride along for the "you follow this" badge.
  const fuSlugs: string[] = [];
  let fuUser: string | null = null;
  let followedSlugs = new Set<string>();
  try {
    const cu = await currentUser();
    if (cu) {
      fuUser = (cu as { id: string }).id;
      fuSlugs.push(...forYou(fuUser, 4).filter((s) => allIn.some((c) => c.slug === s)));
      try {
        followedSlugs = new Set(
          (db
            .prepare(
              `SELECT p.slug FROM follows f JOIN projects p ON p.id = f.project_id
               WHERE f.user_id = ?`
            )
            .all(fuUser) as Array<{ slug: string }>).map((r) => r.slug)
        );
      } catch { /* follows unavailable -> cards just skip the follow badge */ }
    }
  } catch {}
  const pageCards = dbFailed ? [] : cards.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  // GUI 12/18 — the card POOLS for every unified card's ▲▼ category browsing
  // (itself + same subcategory, then same category, cap 12; forks ride in via
  // the shared category). The engine serves it — never handwritten. One call
  // covers the rendered board page AND the FOR YOU band. A pools failure
  // degrades to the honest empty board (same law as a failed board read) —
  // never stub cards, never an error page.
  let cardPoolMap: Record<string, string[]> = {};
  let cardPoolInfo: Record<string, LiteCard> = {};
  let poolsOk = !dbFailed;
  if (!dbFailed) {
    try {
      const r = cardPools([...pageCards, ...fuSlugs.map((s) => ({ slug: s }))]);
      cardPoolMap = r.pools;
      cardPoolInfo = r.info;
    } catch (err) {
      console.error("discover card pools failed:", err);
      poolsOk = false;
    }
  }

  const activeTab = hasCat
    ? TABS.find((t) => t.id === "newest") ?? TABS[1] // honest: the render IS newest-first
    : TABS.find((t) => t.id === tab) ?? TABS[1];

  const claimedMap: Record<string, number> = {};
  for (const c of allIn) claimedMap[c.slug] = c.claimed ?? 1;

  // Header chips' honest counts (server-rendered, same tolerant compare as
  // the /api/categories rail rollup).
  const catCount = hasCat ? inCat.length : allIn.length;
  const subCountOf = (s: string) =>
    inCat.filter((c) => normCat(c.subcategory ?? "") === normCat(s)).length;

  const filterTail = subNorm
    ? `category: ${prettyLabel(catLabel)} · sub: ${prettyLabel(subLabel)}`
    : hasCat
      ? `category: ${prettyLabel(catLabel)}`
      : "";

  // prev/next page hrefs carry the current filter (cat/sub or tab) — chips and
  // tab submits never carry ?page, so they always re-enter page 1.
  const pageHref = (n: number): string => {
    const qs: string[] = [];
    if (hasCat) {
      qs.push(`cat=${encodeURIComponent(catSlug)}`);
      if (subSlug) qs.push(`sub=${encodeURIComponent(subSlug)}`);
    } else {
      qs.push(`tab=${tab}`);
    }
    if (qRaw) qs.push(`q=${encodeURIComponent(qRaw)}`);
    if (platRaw) qs.push(`plat=${encodeURIComponent(platRaw)}`);
    qs.push(`page=${n}`);
    return `/discover?${qs.join("&")}`;
  };

  const heading = hasCat
    ? { top: prettyLabel(catLabel), sub: subLabel ? prettyLabel(subLabel) : "" }
    : { top: "Discover", sub: "" };

  return (
    <>
      {/* v0 template header: eyebrow / display heading / one honest line. The
          copy map lives in lib/categories (patronage tone, no investor speak);
          the unknown-cat fallback keeps the block honest. Server-rendered
          chips: the count + sibling sub links (current sub = phos chip). */}
      <section className="cf0-cathead" aria-labelledby="cf0-cath1">
        <p className="cf0-eyebrow mono">browsing compute</p>
        <h1 id="cf0-cath1" className="cf0-cath1 cf0-display">
          {heading.top}
          {heading.sub ? <span className="cf0-catdot"> · {heading.sub}</span> : null}
        </h1>
        <p className="cf0-catdesc mono">{categoryBlurb(catLabel)}</p>
        <div className="cf0-chiprow">
          {hasCat ? (
            <>
              <Link
                className={"cf0-countchip mono" + (subSlug ? "" : " on")}
                href={`/discover?cat=${encodeURIComponent(catSlug)}`}
                aria-current={subSlug ? undefined : "page"}
              >
                {catCount} project{catCount === 1 ? "" : "s"}
              </Link>
              {taxTop
                ? taxTop.subs.map((s) => {
                    const isCur = subNorm !== "" && normCat(s) === subNorm;
                    return (
                      <Link
                        key={s}
                        className={"cf0-fchip mono" + (isCur ? " on" : "")}
                        href={`/discover?cat=${encodeURIComponent(catSlug)}&sub=${encodeURIComponent(slugify(s))}`}
                        aria-current={isCur ? "page" : undefined}
                      >
                        {s}
                        <span className="cf0-fcount">{subCountOf(s)}</span>
                      </Link>
                    );
                  })
                : null}
              {/* a ?sub= outside the taxonomy still gets its honest chip */}
              {subSlug && !taxSub ? (
                <Link
                  className="cf0-fchip mono on"
                  href={`/discover?cat=${encodeURIComponent(catSlug)}&sub=${encodeURIComponent(subSlug)}`}
                  aria-current="page"
                >
                  {subLabel}
                </Link>
              ) : null}
            </>
          ) : (
            <span className="cf0-countchip mono on" aria-current="page">
              {catCount} project{catCount === 1 ? "" : "s"}
            </span>
          )}
        </div>
        {hasCat && (
          <p className="cf0-clearfilter">
            <Link href="/discover">× clear the {prettyLabel(catLabel)} filter — the full catalog</Link>
          </p>
        )}
        {/* SPREAD-400: platform filter chips (the ?plat= param — filter, never a
            category; composes with cat/sub/q). Each chip preserves the board's
            other filters and re-enters page 1; the active one is `on` and links
            plat-less (a toggle-off). Counts = per-platform inside the CURRENT
            board set (honest counts of what is actually here). */}
        <div className="cf0-chiprow" aria-label="platform filter">
          {PLATS.map((pl) => {
            const isCur = platRaw === pl;
            const n = prePlat
              .filter((c) => (sideMap[c.slug]?.platforms ?? "").split(",").includes(pl)).length;
            if (n === 0) return null; // chips of zero = dead decoration; hide them
            const qs = new URLSearchParams();
            if (hasCat) { qs.set("cat", catSlug); if (subSlug) qs.set("sub", subSlug); }
            if (qRaw) qs.set("q", qRaw);
            if (!isCur) qs.set("plat", pl);
            return (
              <Link
                key={pl}
                className={"cf0-fchip mono" + (isCur ? " on" : "")}
                href={`/discover?${qs.toString()}`}
                aria-current={isCur ? "page" : undefined}
              >
                {pl}
                <span className="cf0-fcount">{n}</span>
              </Link>
            );
          })}
        </div>
      </section>

      {/* tab list = plain GET form: real <button role=tab> semantics that work
          with scripts off; the active tab is aria-selected, the grid below is
          its tabpanel. With a category filter the cat/sub ride along as hidden
          inputs (the filter takes precedence over the tab ORDER — see the law
          comment above; the selected tab stays "newest" because that is what
          actually rendered). Tab submits carry no ?page → page 1. */}
      <form method="get" action="/discover" className="tabform">
        {hasCat && <input type="hidden" name="cat" value={catSlug} />}
        {hasCat && subSlug && <input type="hidden" name="sub" value={subSlug} />}
        {qRaw && <input type="hidden" name="q" value={qRaw} />}
        {platRaw && <input type="hidden" name="plat" value={platRaw} />}
        <div className="tabs" role="tablist" aria-label="discover sort order">
          {TABS.map((t) => (
            <button
              key={t.id}
              type="submit"
              name="tab"
              value={t.id}
              role="tab"
              id={`dtab-${t.id}`}
              aria-controls="discover-panel"
              aria-selected={t.id === activeTab.id}
              tabIndex={t.id === activeTab.id ? 0 : -1}
              className="tab"
            >
              {t.label}
            </button>
          ))}
        </div>
      </form>

      <div className="dmeta" role="status">
        {total} active project{total === 1 ? "" : "s"}
        {filterTail ? ` · ${filterTail}` : ""} · sorted by{" "}
        {hasCat
          ? "newest (category filter takes precedence over the tab order)"
          : activeTab.label.toLowerCase()}
        {totalPages > 1 ? ` · page ${page} of ${totalPages}` : ""}
      </div>

      {dbFailed || !poolsOk ? (
        <div className="cf0-warm" role="status">
          <p>
            The catalog could not be read right now — refresh in a moment. The reader answers again
            the second the fund is back.
          </p>
        </div>
      ) : total ? (
        <>
          {/* the unified-card surfaces — the homepage's THE merged platform card
              (cf-sb chrome, claim status, pct/vbar, claim-it, '+ stack'), full
              honest board (demo exclusion is a homepage curation law, never
              applied here). The board keeps a paginated GRID; the FOR YOU band
              renders through the ONE CfCarousel rail like every homepage row. */}

          {/* D5.2 FOR YOU band: CfCarousel + UnifiedCard, the homepage row
              pattern verbatim (rowhead => rail). Slugs the user has already
              interacted with never appear (forYou removes them), so the
              "you follow this" badge stays off here by construction. */}
          {fuSlugs.some((s) => cardPoolInfo[s]) && (
            <section className="cf0-section" id="foryou-band" aria-label="for you">
              <div className="cf0-rowhead">
                <h2 className="cf0-h2 cf0-display">For you</h2>
                <span className="mono" style={{ opacity: 0.7, fontSize: "0.8rem" }}>
                  tuned to your follows, funding and views — private to you
                </span>
              </div>
              <CfCarousel label="for you">
                {fuSlugs.map((slug) =>
                  cardPoolInfo[slug] ? (
                    <UnifiedCard
                      key={slug}
                      slug={slug}
                      pool={cardPoolMap[slug] ?? [slug]}
                      info={cardPoolInfo}
                      claimedMap={claimedMap}
                      followedSlugs={followedSlugs}
                    />
                  ) : null
                )}
              </CfCarousel>
            </section>
          )}

          {/* The board stays a paginated GRID (never a rail — the catalog is
              meant to be read page by page), but its cards are the shared
              UnifiedCard, whose chrome ships inside the CfCarousel module's
              injected <style>. One headless carrier mounts that chrome
              page-wide for grid pages with no rail of their own — no CSS copy,
              the blueprint stays the only definition. */}
          {pageCards.length > 0 && (
            <div aria-hidden="true" style={{ display: "none" }}>
              <CfCarousel label="unified card chrome carrier">
                <span />
              </CfCarousel>
            </div>
          )}
          <div
            className="cf0-cards"
            id="discover-panel"
            role="tabpanel"
            aria-labelledby={`dtab-${activeTab.id}`}
          >
            {pageCards.map((p) => (
              <UnifiedCard
                key={p.slug}
                slug={p.slug}
                pool={cardPoolMap[p.slug] ?? [p.slug]}
                info={cardPoolInfo}
                claimedMap={claimedMap}
                followedSlugs={followedSlugs}
              />
            ))}
          </div>
          {totalPages > 1 && (
            <nav className="cf0-pages" aria-label="catalog pages">
              {page > 1 ? (
                <Link className="cf0-page" href={pageHref(page - 1)}>
                  ← prev
                </Link>
              ) : (
                <span className="cf0-page cf0-page-off" aria-disabled="true">
                  ← prev
                </span>
              )}
              <span className="cf0-pageinfo mono">
                page {page} / {totalPages}
              </span>
              {page < totalPages ? (
                <Link className="cf0-page" href={pageHref(page + 1)}>
                  next →
                </Link>
              ) : (
                <span className="cf0-page cf0-page-off" aria-disabled="true">
                  next →
                </span>
              )}
            </nav>
          )}
        </>
      ) : hasCat ? (
        // honest filtered empty state (header pass v2; the copy names the sub
        // when one is set — unchanged)
        <div className="cf0-warm" role="status">
          <p>
            {prettyLabel(catLabel)}{subLabel ? ` · ${prettyLabel(subLabel)}` : ""} is warming —
            nothing here yet.
          </p>
          <p>
            <Link href="/start">Start a project →</Link> ·{" "}
            <Link href="/discover">the full catalog →</Link>
          </p>
        </div>
      ) : (
        <div className="cf0-warm" role="status">
          <p>
            The catalog is warming — no active projects on the board yet. Name a question and fund
            it, or browse the homepage while the fund wakes up.
          </p>
          <p>
            <Link href="/start">Start a project →</Link> · <Link href="/">back to the grid →</Link>
          </p>
        </div>
      )}
    </>
  );
}
