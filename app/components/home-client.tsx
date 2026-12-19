"use client";
// C-8 client parts of the v0-design homepage rebuild (mainline). The v0 archive
// page (compute-fund-v0/src/app/archive/page.tsx 642-950) is the approved design;
// this file carries the pieces that need browser state:
//   HeroFilm          — hero photo panel (still + looping film; ref-callback muted
//                       law, reduced-motion drops the film per the v0 law);
//   FeaturedRotator   — the auto-rotating featured photo-card + stats side panel
//                       with the live-receipt cascade and rotation dots (6s),
//                       no rotation under prefers-reduced-motion;
//   MediaCard         — v0 photo card for the Recommended grid (art via the
//                       art map, vbar funding bar, CFQ chip);
//   RecommendedTabs   — the C-4 tablist port (roving tabindex + arrow keys +
//                       role/aria work kept verbatim), restyled to the v0 tab
//                       buttons; a tab click re-fetches /api/home?tab=X and
//                       swaps ONLY the grid (the server paints the first grid).
// All data arrives via serializable props from the server page — no fetch on
// mount, no Date.now()-dependent SSR text (hydration-safe).
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import CfCarousel from "../app/components/cf-carousel";
import AddToStack from "./add-to-stack";
import type { LiteCard as PoolLite } from "../lib/card-pools";
import type { HomeCard, TabId } from "../app/api/home/route";
// Prebuilt art thumbs (800px jpgs, ~30-75KB) + intrinsic dims for the img
// width/height attributes — the ~1.2MB pngs stay only for print-time swaps.
import { artFor, artThumb, THUMB_W, THUMB_H, HERO_THUMB } from "../lib/art-map";
// The /discover board's hydration-safe "x days left" chip (browser clock in an
// effect — see that file). MediaCard renders it ONLY when the server page opts
// in (deadlineLive); the homepage keeps the static deadline text unchanged.
import { DaysLeft } from "../app/discover/DaysLeft";

export type Cf0Card = HomeCard & {
  tagsJson?: string | null;
  claimed?: number; // 1 | 0 | undefined (unknown on tab-fetched cards → resolved via claimedMap)
  unit: string; // v0 furniture: board index + 42, zero-padded (placeholder numbering)
  art: string; // /project-art/<file> from lib/art-map.ts
  receipts: number; // per-project receipt count (featured side panel)
};
export type ReceiptLine = { project: string; model: string; cost: string };
export type TabDef = { id: TabId; label: string };

const money = (n: number) =>
  n.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });

// claim-state resolver: card value first (server-known), then the request-time
// claimedMap, defaulting to claimed — an unknown future project never shows a
// parked badge by accident.
function claimOf(p: Cf0Card, map?: Record<string, number> | null): number {
  return p.claimed ?? map?.[p.slug] ?? 1;
}
// v0 runStatusText, mapped to the live board's two truths: claimed projects run
// receipts (RUNNING) or stand by; unclaimed mirrors sit parked.
function statusText(p: Cf0Card, claimed: number): string {
  if (!claimed) return "UNCLAIMED";
  return p.receipts > 0 ? "RUNNING" : "STANDBY";
}

// animated count-up; respects prefers-reduced-motion (verbatim v0 hook)
function useCountUp(target: number, durationMs = 900) {
  const [value, setValue] = useState(target);
  useEffect(() => {
    if (typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setValue(target);
      return;
    }
    let raf = 0;
    const t0 = performance.now();
    const from = 0;
    const tick = (t: number) => {
      const k = Math.min(1, (t - t0) / durationMs);
      setValue(Math.round(from + (target - from) * (1 - Math.pow(1 - k, 3))));
      if (k < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, durationMs]);
  return value;
}

/* ── hero typed-terminal headline (white → phosphor green, 12-sentence cycle) ── */

// Copy verbatim: [white part, green part] — the flat line is the full sentence.
const HERO_SENTENCES: ReadonlyArray<readonly [string, string]> = [
  ["Fund the work that", "moves us forward."],
  ["Back real builders,", "not marketing decks."],
  ["Compute for the commons,", "receipts for everyone."],
  ["Patronage, not promises —", "proof on the record."],
  ["Park your tokens,", "watch the work ship."],
  ["Every dollar becomes", "machine-time on the record."],
  ["Open source deserves", "a funding model that works."],
  ["The ledger is public.", "The receipts are the product."],
  ["No investors, no equity —", "just people funding work."],
  ["Fund the tools you use,", "then use the tools you funded."],
  ["Claims get verified.", "Runs get receipted."],
  ["A community effort,", "on the public record."],
];
const HERO_FLAT: ReadonlyArray<string> = HERO_SENTENCES.map(([w, g]) => `${w} ${g}`);
// Zero-layout-shift law: an invisible sizer carries the widest line so the h1
// reserves the longest sentence's full wrapped height at every breakpoint.
const HERO_SIZER = HERO_FLAT.reduce((a, b) => (b.length > a.length ? b : a));
const TYPE_MS = 30; // per-char in
const HOLD_MS = 3500; // full-sentence hold
const ERASE_MS = 12; // fast out-delete
const SWAP_MS = 320; // caret-dark beat between sentences
const H1_STATIC_TITLE = "Fund compute, not promises - Compute Fund";

type TypePhase = "type" | "hold" | "erase" | "swap";

export function HeroTyping() {
  // SSR paints sentence 1 whole (hydration-safe, no-js fallback, SEO reads it);
  // the machine takes over on mount: type → hold → fast out-delete → swap.
  const [sentIdx, setSentIdx] = useState(0);
  const [n, setN] = useState(HERO_FLAT[0].length);
  const [phase, setPhase] = useState<TypePhase>("hold");
  const [reduced, setReduced] = useState(false);

  // Reduced-motion law: resolve once mounted (server + first client paint agree),
  // then every sentence renders whole and instantly — no animation, just swaps.
  useEffect(() => {
    if (typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches)
      setReduced(true);
  }, []);

  useEffect(() => {
    if (reduced) {
      // Instant full sentence → hold → instant next (erase/typing are skipped).
      const full = HERO_FLAT[sentIdx].length;
      if (n !== full) {
        setN(full);
        return;
      }
      const t = setTimeout(() => setSentIdx((s) => (s + 1) % HERO_SENTENCES.length), HOLD_MS);
      return () => clearTimeout(t);
    }
    if (phase === "type") {
      if (n < HERO_FLAT[sentIdx].length) {
        const t = setTimeout(() => setN((c) => c + 1), TYPE_MS);
        return () => clearTimeout(t);
      }
      setPhase("hold");
      return;
    }
    if (phase === "hold") {
      const t = setTimeout(() => setPhase("erase"), HOLD_MS);
      return () => clearTimeout(t);
    }
    if (phase === "erase") {
      if (n > 0) {
        const t = setTimeout(() => setN((c) => c - 1), ERASE_MS);
        return () => clearTimeout(t);
      }
      setPhase("swap");
      return;
    }
    // swap: caret dark for one beat, then the next sentence starts typing.
    const t = setTimeout(() => {
      setSentIdx((s) => (s + 1) % HERO_SENTENCES.length);
      setN(0);
      setPhase("type");
    }, SWAP_MS);
    return () => clearTimeout(t);
  }, [reduced, sentIdx, n, phase]);

  const whiteLen = HERO_SENTENCES[sentIdx][0].length;
  const white = HERO_FLAT[sentIdx].slice(0, Math.min(n, whiteLen));
  const green = n > whiteLen ? HERO_FLAT[sentIdx].slice(whiteLen, n) : "";
  return (
    <h1 className="cf0-h1 cf0-display">
      {/* The accessible name stays stable for screen readers: the sr-only static
          title is the only copy AT reads. The typed copy below is aria-hidden
          (nothing to announce mid-type) and carries aria-live="off" per the law. */}
      <span className="cf0-h1-static" aria-hidden="false">
        {H1_STATIC_TITLE}
      </span>
      <span className="cf0-h1-size" aria-hidden="true">
        {HERO_SIZER}
      </span>
      <span className="cf0-h1-type" aria-hidden="true" aria-live="off" data-phase={phase}>
        <span className="cf0-h1-white">{white}</span>
        <span className="cf0-h1-em">{green}</span>
        {phase !== "swap" && <span className={phase === "hold" ? "cf0-caret cf0-caret-blink" : "cf0-caret"} />}
      </span>
    </h1>
  );
}

/* ── hero photo panel ─────────────────────────────────────────────────────── */

export function HeroFilm() {
  // Autoplay belt-and-braces: Chromium can defer the autoplay start (hidden tab
  // / timing), so the effect retries play() once mounted. The muted property is
  // already set by the ref; play() on a muted element needs no user gesture.
  const vidRef = useRef<HTMLVideoElement | null>(null);
  useEffect(() => {
    const el = vidRef.current;
    if (!el) return;
    el.muted = true;
    const p = el.play();
    if (p && typeof p.catch === "function") p.catch(() => {});
  }, []);
  // Hero variant rotation (Gui directive 2026-11-06: the single 5s loop read
  // artificial and soft; three new living-photograph renders (LTX-2.5, 1280x720,
  // rendered locally) join the original. Uniform pick per mount = every
  // page-load shows a variant; NO mid-session swap (no visual glitch). The
  // originals stay on disk untouched. Poster = the variant's own still.
  const HERO_VARIANTS = useMemo(
    () => [
      { src: "/project-art/hero-loop.mp4", poster: HERO_THUMB.src, w: HERO_THUMB.w, h: HERO_THUMB.h },
      { src: "/project-art/hero-v2.mp4", poster: "/project-art/hero-v2.png", w: 1280, h: 720 },
      { src: "/project-art/hero-v3.mp4", poster: "/project-art/hero-v3.png", w: 1280, h: 720 },
      { src: "/project-art/hero-v4.mp4", poster: "/project-art/hero-v4.png", w: 1280, h: 720 },
    ],
    [],
  );
  // Lazy pick: the first paint can be server-rendered with v0; the client
  // then swaps to its random variant before/at hydration effect time.
  const [heroIdx, setHeroIdx] = useState(0);
  useEffect(() => {
    setHeroIdx(Math.floor(Math.random() * HERO_VARIANTS.length));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const hero = HERO_VARIANTS[heroIdx];
  return (
    <div className="cf0-hero-photo">
      <img
        src={hero.poster}
        alt=""
        className="cf0-hero-img"
        width={hero.w}
        height={hero.h}
        loading="eager"
        decoding="async"
      />
      <video
        className="cf0-hero-video"
        src={hero.src}
        poster={hero.poster}
        ref={(el) => {
          vidRef.current = el;
          // React skips the muted ATTRIBUTE; set the property directly.
          if (el) el.muted = true;
        }}
        muted
        loop
        autoPlay
        playsInline
        aria-hidden="true"
        tabIndex={-1}
      />
      <div className="cf0-hero-scrim" aria-hidden="true" />
    </div>
  );
}

/* ── featured project (auto-rotating) — v0 archive 705-837 ────────────────── */

export function FeaturedRotator({
  pool,
  receipts,
  claimedMap,
}: {
  pool: Cf0Card[];
  receipts: ReceiptLine[];
  claimedMap: Record<string, number>;
}) {
  const [featuredIdx, setFeaturedIdx] = useState(0);
  useEffect(() => {
    if (pool.length < 2) return;
    if (typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches)
      return;
    const timer = setInterval(() => setFeaturedIdx((i) => (i + 1) % pool.length), 6000);
    return () => clearInterval(timer);
  }, [pool.length]);

  // hooks stay unconditional (Rules of Hooks) even for an empty pool
  const featured = pool[featuredIdx % Math.max(1, pool.length)];
  const featuredPct = useCountUp(featured ? featured.pct : 0);
  if (!featured) return null;
  const claimed = claimOf(featured, claimedMap);
  const status = statusText(featured, claimed);
  const lines = receipts.length > 0 ? receipts.slice(0, 3) : null;

  return (
    <section className="cf0-feat" data-spatial>
      {/* photo card — ONE link, inner elements carry no second link (nesting law) */}
      <Link
        href={`/p/${featured.slug}`}
        className="cf0-feat-photo"
        aria-label={`open ${featured.name} — featured project`}
        key={featured.slug}
      >
        {/* thumbs stay for the featured slot too (eager per the featured law) */}
        <img
          key={featured.slug}
          src={artThumb(featured.art ?? artFor(featured.slug))}
          alt=""
          className="cf0-feat-img cf0-anim-fadein"
          width={THUMB_W}
          height={THUMB_H}
          loading="eager"
          decoding="async"
        />
        <div className="cf0-feat-fade" aria-hidden="true" />
        <div className="cf0-feat-badges">
          <span className="cf0-badge mono">
            <span aria-hidden="true">★ </span>featured project
          </span>
          {!claimed && <span className="cf0-badge-amber mono">unclaimed · tokens parked</span>}
        </div>
        <div className="cf0-feat-overlay">
          <h2 className="cf0-feat-title cf0-display">{featured.name}</h2>
          <p className="cf0-feat-meta mono">
            by {featured.org_name ?? "the maintainers"} · {featured.cfq_id}
          </p>
          <div className="cf0-feat-chiprow">
            <span className="cf0-feat-chip">open source</span>
            {!claimed && <span className="cf0-feat-chip">independent mirror</span>}
          </div>
        </div>
      </Link>

      {/* stats side panel */}
      <aside className="cf0-feat-side">
        <div className="cf0-siderow mono">
          <span>
            <i className="cf0-live" aria-hidden="true" />
            UNIT {featured.unit} · {status}
          </span>
          <span className="cf0-amber-s">deadline {featured.deadline || "open"}</span>
        </div>
        <div className="cf0-pctrow mono">
          <span className="cf0-pct">{featuredPct}%</span>
          <span className="cf0-pctlabel">funded</span>
        </div>
        <div
          className="cf0-vbar"
          role="progressbar"
          aria-label={`${featured.name} funding progress`}
          aria-valuenow={featured.pct}
          aria-valuemin={0}
          aria-valuemax={100}
        >
          <i style={{ width: `${featured.pct}%` }} />
        </div>
        <div className="cf0-fundrow mono">
          <span>{money(featured.funded_usd)} committed{featured.pct >= 100 && featured.funded_usd > featured.budget_credits ? " · goal capped" : ""}</span>
          <span>{money(featured.budget_credits)} goal</span>
        </div>
        <dl className="cf0-stream mono">
          <div className="cf0-streamline">
            <span>&gt; patrons</span>
            <span>{featured.donors}</span>
          </div>
          <div className="cf0-streamline">
            <span>&gt; receipt stream</span>
            <span>{featured.receipts} entr{featured.receipts === 1 ? "y" : "ies"}</span>
          </div>
          <div className="cf0-streamline">
            <span>&gt; fund this unit</span>
            <span>
              <Link className="cf0-fundlink" href={`/p/${featured.slug}`}>
                on the project page →
              </Link>
            </span>
          </div>
        </dl>
        <Link href={`/p/${featured.slug}`} className="cf0-viewbtn mono">
          view project →
        </Link>

        {/* receipt cascade (v0: live receipts → real receipts table tail) */}
        <div className="cf0-cascade mono">
          <span className="cf0-cascade-label">
            <i className="cf0-live" aria-hidden="true" />
            live receipts
          </span>
          {lines
            ? lines.map((r, i) => (
                <div key={`${r.project}-${r.model}-${i}`} className="cf0-cascade-line" style={{ animationDelay: `${i * 120}ms` }}>
                  &gt; {r.project.slice(0, 16)} · {r.model}
                  {r.cost ? <b> −{r.cost}</b> : null}
                </div>
              ))
            : <div className="cf0-cascade-line">&gt; no runs yet — fund a unit to start the stream</div>}
        </div>

        <div className="cf0-dots">
          {pool.map((p, i) => (
            <button
              key={p.slug}
              type="button"
              onClick={() => setFeaturedIdx(i)}
              aria-label={`Feature ${p.name}`}
              aria-pressed={i === featuredIdx}
              className={i === featuredIdx ? "cf0-dot on" : "cf0-dot"}
            />
          ))}
        </div>
      </aside>
    </section>
  );
}

/* ── MediaCard (v0 archive 968-1039) — photo card for the recommended grid ── */

export function MediaCard({
  p,
  idx,
  claimedMap,
  deadlineLive,
  vote,
}: {
  p: Cf0Card;
  idx: number;
  vote?: { list: string; slug: string; net: number };
  claimedMap: Record<string, number>;
  // /discover keeps the live "x days left" chip (DaysLeft, browser-clock in an
  // effect); the homepage board passes nothing and renders the static date.
  deadlineLive?: boolean;
}) {
  const claimed = claimOf(p, claimedMap);
  return (
    <article className="cf0-mcard" draggable
    onDragStart={e => { try { e.dataTransfer.setData("text/cf-slug", p.slug); e.dataTransfer.setData("text/plain", p.slug); e.dataTransfer.effectAllowed = "copy"; } catch { /* ignore */ } }}>
      <div className="cf0-mcard-media">
        {/* art = decorative; the title link carries the card's accessible name */}
        <img
          src={artThumb(p.art ?? artFor(p.slug))}
          alt=""
          className="cf0-mcard-img"
          width={THUMB_W}
          height={THUMB_H}
          loading="lazy"
          decoding="async"
        />
      </div>
      <div className="cf0-mcard-strip mono">
        <span>
          UNIT {p.unit || String(42 + idx).padStart(4, "0")} · {statusText(p, claimed)}
        </span>
        <span className="cf0-amber-s">{p.cfq_id}</span>
      </div>
      <div className="cf0-mcard-body">
        <h3 className="cf0-mcard-title">
          <Link className="cf0-stretch" href={`/p/${p.slug}`} draggable
      onDragStart={e => { try { e.dataTransfer.setData("text/cf-slug", p.slug); e.dataTransfer.setData("text/plain", p.slug); } catch { /* ignore */ } }}>
            {p.name}
          </Link>
        </h3>
        <p className="cf0-mcard-line mono">{p.one_liner}</p>
        <div className="cf0-mcard-foot mono">
          <div className="cf0-pctrowsmall">
            <span className="cf0-mcard-pct">{p.pct}%</span>
            <span className="cf0-mcard-nums">
              {money(p.funded_usd)} / {money(p.budget_credits)}
              {p.pct >= 100 && p.funded_usd > p.budget_credits ? " · capped" : ""}
            </span>
          </div>
          <div
            className="cf0-vbar"
            role="progressbar"
            aria-label={`${p.name} funding progress`}
            aria-valuenow={p.pct}
            aria-valuemin={0}
            aria-valuemax={100}
          >
            <i style={{ width: `${p.pct}%` }} />
          </div>
          <div className="cf0-mcard-sub">
            <span>{p.donors} patron{p.donors === 1 ? "" : "s"}</span>
            <span>{deadlineLive ? <DaysLeft deadline={p.deadline} /> : p.deadline || "open"}</span>
          </div>
          <div className="cf0-mcard-chips">
            <span className="cf0-tagchip mono">open source</span>
            {!claimed && <span className="cf0-tagchip mono cf0-tagchip-amber">claim it</span>}
            <AddToStack slug={p.slug} name={p.name} />
          </div>
        </div>
        {vote && (
          <div style={{ padding: "0 12px 10px" }}>
            <CuratedVotePills list={vote.list} slug={vote.slug} net={vote.net} />
          </div>
        )}
      </div>
    </article>
  );
}

/* ── Recommended for you — C-4 tablist port, v0 tab buttons (archive 839-876) ─ */

export function RecommendedTabs({
  tabs,
  initial,
  initialTab,
  claimedMap,
}: {
  tabs: TabDef[];
  initial: Cf0Card[];
  initialTab?: TabId;
  claimedMap: Record<string, number>;
}) {
  // Tab state starts on the SERVER-PAINTED default tab (page passes DEFAULT_TAB
  // = newest; never tabs[0], which would select "trending" over a newest grid).
  const [tab, setTab] = useState<TabId>(initialTab ?? tabs[0]?.id ?? "newest");
  const [grid, setGrid] = useState<Cf0Card[]>(initial);
  const [pools, setPools] = useState<Record<string, string[]>>({});
  const [poolInfo, setPoolInfo] = useState<Record<string, PoolLite>>({});
  // Swap bookkeeping: swapping = a tab re-fetch is in flight (grid keeps its
  // panel slot and goes aria-busy); swapErr = the LAST tab re-fetch failed.
  const [swapping, setSwapping] = useState(false);
  const [swapErr, setSwapErr] = useState(false);
  // Sequence guard: a slow response from an older tab click must never
  // overwrite the grid a newer click already answered.
  const seqRef = useRef(0);
  // The server painted the first grid; only tab clicks fetch.
  const mounted = useRef(false);

  useEffect(() => {
    if (!mounted.current) {
      mounted.current = true;
      // GUI 12/18 — the server-painted grid still needs its ▲▼ pools: quiet
      // fetch on mount (no swap animation), same route as tab clicks.
      fetch(`/api/home?tab=${encodeURIComponent(tab)}`)
        .then((r) => r.json().catch(() => ({})))
        .then((j: { pools?: Record<string, string[]>; info?: Record<string, PoolLite> }) => {
          if (j.pools) { setPools(j.pools as Record<string, string[]>); setPoolInfo((j.info ?? {}) as Record<string, PoolLite>); }
        })
        .catch(() => { /* honest empty bins, retry on the next tab click */ });
      return;
    }
    const seq = ++seqRef.current;
    setSwapping(true);
    let alive = true;
    fetch(`/api/home?tab=${encodeURIComponent(tab)}`)
      .then((r) => r.json().catch(() => ({})))
      .then(
        (j: { recommended?: HomeCard[]; pools?: Record<string, string[]>; info?: Record<string, PoolLite> }) => {
          if (!alive || seqRef.current !== seq) return;
          setGrid((j.recommended ?? []) as Cf0Card[]);
          if (j.pools) { setPools(j.pools as Record<string, string[]>); setPoolInfo((j.info ?? {}) as Record<string, PoolLite>); }
          (window as unknown as Record<string, unknown>).__cfPoolProbe = j.pools ? Object.keys(j.pools).length : "missing";
          setSwapping(false);
          setSwapErr(false);
        },
        () => {
          if (!alive || seqRef.current !== seq) return;
          setSwapErr(true);
          setSwapping(false);
        }
      );
    return () => {
      alive = false;
    };
  }, [tab]);

  // Roving tabindex + arrow-key focus movement per the APG tab pattern (the
  // C-4 aria work, kept verbatim; only the classes are v0).
  const refs = useRef<Array<HTMLButtonElement | null>>([]);
  const onKeyDown = (e: React.KeyboardEvent<HTMLDivElement>) => {
    const idx = tabs.findIndex((t) => t.id === tab);
    let next = -1;
    if (e.key === "ArrowRight") next = (idx + 1) % tabs.length;
    else if (e.key === "ArrowLeft") next = (idx - 1 + tabs.length) % tabs.length;
    if (next >= 0) {
      e.preventDefault();
      setTab(tabs[next].id);
      refs.current[next]?.focus();
    }
  };

  return (
    <section className="cf0-section" aria-label="recommended for you">
      {/* v0 arrangement: h2 left, tab buttons right, one bottom-border row */}
      <div className="cf0-rowhead">
        <h2 className="cf0-h2 cf0-display">Recommended for you</h2>
        <div className="cf0-tablist" role="tablist" aria-label="recommended sort order" onKeyDown={onKeyDown} data-spatial>
          {tabs.map((t, i) => (
            <button
              key={t.id}
              ref={(el) => {
                refs.current[i] = el;
              }}
              type="button"
              role="tab"
              id={`tab-${t.id}`}
              aria-controls="rec-panel"
              aria-selected={t.id === tab}
              tabIndex={t.id === tab ? 0 : -1}
              className={t.id === tab ? "cf0-tab on" : "cf0-tab"}
              onClick={() => setTab(t.id)}
            >
              {t.id === tab && <span aria-hidden="true">▸ </span>}
              {t.label}
            </button>
          ))}
          <Link href="/discover" className="cf0-seeall mono">
            see all →
          </Link>
        </div>
      </div>
      <div
        id="rec-panel"
        role="tabpanel"
        aria-labelledby={`tab-${tab}`}
        aria-busy={swapping ? "true" : "false"}
      >
        {swapping ? (
          <p className="cf0-boot mono" role="status">
            ▚ sorting the board…
          </p>
        ) : swapErr ? (
          <div className="cf0-warm" role="status">
            <p>The board did not answer that reorder — the last set is still shown. Refresh to retry.</p>
          </div>
        ) : grid.length ? (
          <CfCarousel label="recommended projects">
            {grid.map((p, i) => (
              <UnifiedCard slug={p.slug} pool={pools[p.slug] ?? [p.slug]} info={poolInfo as never}
                             claimedMap={claimedMap} />
            ))}
            <Link href={`/discover?tab=${tab}`} className="cf-cc-browse">
              browse all the recommended projects →
            </Link>
          </CfCarousel>
        ) : (
          <div className="cf0-warm" role="status">
            <p>
              Nothing to recommend yet — the fund is warming.{" "}
              <Link href="/discover" className="cf0-warmlink">
                Browse discovery →
              </Link>
            </p>
          </div>
        )}
      </div>
    </section>
  );
}

// ─── Curated-list vote pills (Gui 12/05): per-project endorse/demote on curated
// carousels. One vote per account per item; votes reorder/demote within the
// list — they never auto-add unlisted projects (spam guard). Client state is
// optimistic; the row re-reads on next visit.
export function CuratedVotePills({ list, slug, net }: { list: string; slug: string; net: number }) {
  const [mine, setMine] = useState<number | null>(null);
  const [signedIn, setSignedIn] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    fetch(`/api/curated/vote?list=${encodeURIComponent(list)}`)
      .then(r => r.json())
      .then(d => { setSignedIn(!!d.signedIn); setMine(d.mine?.[slug] ?? null); })
      .catch(() => setSignedIn(false));
  }, [list, slug]);
  async function vote(v: 1 | -1) {
    if (!signedIn || busy) return;
    setBusy(true);
    const next = mine === v ? null : v; // toggle-off if same button pressed
    setMine(next);
    try {
      await fetch("/api/curated/vote", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ list, slug, vote: mine === v ? 0 : v }),
      });
    } finally { setBusy(false); }
  }
  return (
    <div style={{ display: "flex", gap: 6, marginTop: 6, alignItems: "center" }} aria-label={`Community endorsement for ${slug}`}>
      <button
        onClick={() => vote(1)}
        disabled={busy}
        aria-label="Endorse: this belongs on the list"
        title={signedIn === false ? "Sign in to endorse" : "Endorse: this belongs on this list"}
        style={{
          border: `1px solid ${mine === 1 ? "currentColor" : "rgba(255,255,255,0.2)"}`,
          borderRadius: 8, padding: "2px 8px", cursor: "pointer",
          background: mine === 1 ? "rgba(255,255,255,0.12)" : "transparent",
          color: "inherit", fontSize: "0.8rem", opacity: signedIn === false ? 0.5 : 1,
        }}
      >
        ✓ belongs
      </button>
      <button
        onClick={() => vote(-1)}
        disabled={busy}
        aria-label="Demote: this should not be on the list"
        title={signedIn === false ? "Sign in to vote it off" : "Vote it off: this should not be here"}
        style={{
          border: `1px solid ${mine === -1 ? "currentColor" : "rgba(255,255,255,0.2)"}`,
          borderRadius: 8, padding: "2px 8px", cursor: "pointer",
          background: mine === -1 ? "rgba(255,255,255,0.12)" : "transparent",
          color: "inherit", fontSize: "0.8rem", opacity: signedIn === false ? 0.5 : 1,
        }}
      >
        ✗ off
      </button>
      <span className="mono" style={{ opacity: 0.65, fontSize: "0.78rem" }}>community: {net >= 0 ? "+" : ""}{net}</span>
    </div>
  );
}

/* ── UNIFIED CARD (GUI 12/18 merge): the builder lane card's chrome (category
   header + ▲▼ category browsing) with EVERY piece of the media card's data
   (unit + CFQ id, claim status, pct / funded / goal, progress bar, patrons,
   deadline, tags, vote pills, + stack). Nothing from either style was lost; ▲▼
   cycles the project's own category bin (subcategories first; forks ride in
   because a fork shares its parent's category). Props come from lib/card-pools
   (pools + lite info) — the platform serves the bin, never handwritten. ── */
export type UnifiedProps = {
  slug: string;
  pool: string[];
  info: Record<string, {
    slug: string; name: string; one_liner: string; cfq_id: string;
    budget_credits: number; funded_usd: number; donors: number; pct: number;
    deadline: string; category: string; subcategory: string; receipts: number; repo_url: string | null;
  }>;
  claimedMap?: Record<string, number> | null;
  vote?: { list: string; slug: string; net: number };
  followedSlugs?: Set<string>;
};

export function UnifiedCard({ slug, pool, info, claimedMap, vote, followedSlugs }: UnifiedProps) {
  const bin = pool.length ? pool : [slug];
  const [i, setI] = useState(0);
  const cur = info[bin[i % bin.length]] ?? { slug, name: slug, one_liner: "", cfq_id: "",
    budget_credits: 0, funded_usd: 0, donors: 0, pct: 0, deadline: "", category: "",
    subcategory: "", receipts: 0, repo_url: null };
  const isBase = cur.slug === slug;
  // GUI 12/18 — the cycle sound (Gui's up-and-down file): plays on every
  // ▲/▼ category-bin cycling press, on every project's card.
  let cycleAudio: HTMLAudioElement | null = null;
  const cycleSound = () => {
    try {
      cycleAudio ??= new Audio("/sfx/cycle-updown.mp3");
      cycleAudio.currentTime = 0;
      cycleAudio.play().catch(() => { /* silent-safe */ });
    } catch { /* silent */ }
  };
  // VARIANT A (Gui's try-me pass): the press direction sets the pitch —
  // up = brighter, down = deeper (native pitch-shift, preservesPitch off).
  const cycle = (d: 1 | -1) => {
    try {
      cycleAudio ??= new Audio("/sfx/cycle-updown.mp3");
      (cycleAudio as HTMLAudioElement & { webkitPreservesPitch?: boolean }).webkitPreservesPitch = false;
      cycleAudio.preservesPitch = false;
      cycleAudio.volume = 0.5;
      cycleAudio.playbackRate = d === 1 ? 1.15 : 0.87; // the pitch (file's own speed handled by playbackRate)
      cycleAudio.currentTime = 0;
      cycleAudio.play().catch(() => { /* silent */ });
    } catch { /* silent */ }
    setI(x => (x + d + bin.length) % bin.length);
  };
  const claimed = (cur as { claimed?: number }).claimed ?? claimedMap?.[cur.slug] ?? 1;
  const status = !claimed ? "UNCLAIMED" : cur.receipts > 0 ? "RUNNING" : "STANDBY";
  const laneLabel = (cur.subcategory || cur.category || "catalog").replace(/[-_]+/g, " ");
  return (
    <article className="cf-sb-card" draggable
      onDragStart={e => { try { e.dataTransfer.setData("text/cf-slug", cur.slug); e.dataTransfer.setData("text/plain", cur.slug); e.dataTransfer.effectAllowed = "copy"; } catch { /* ignore */ } }}>
      <div className="cf-sb-head">
        <span className="mono" style={{ fontSize: "0.72rem", letterSpacing: "0.08em", textTransform: "uppercase", color: "#5CFE9D" }}>
          {laneLabel}
        </span>
        <span style={{ display: "flex", gap: 4 }}>
          <button className="cf-sb-nav" aria-label={`previous ${laneLabel} project`} onClick={() => cycle(-1)}>▲</button>
          <button className="cf-sb-nav" aria-label={`next ${laneLabel} project`} onClick={() => cycle(1)}>▼</button>
        </span>
      </div>
      <div className="cf-sb-body">
        <div className="cf-sb-slide" key={cur.slug}>
          <img src={artThumb(artFor(cur.slug))} alt="" width={THUMB_W} height={THUMB_H} loading="lazy" decoding="async"
               style={{ width: "100%", height: 120, objectFit: "cover", display: "block", borderBottom: "1px solid rgba(255,255,255,0.08)" }} />
          <div style={{ padding: "10px 12px 12px" }}>
            <div className="mono" style={{ fontSize: "0.68rem", opacity: 0.6, marginBottom: 4 }}>
              <span className="cf0-amber-s">UNIT {cur.cfq_id.slice(-4) || "0000"}</span>
              {" · "}
              <span style={{ color: claimed ? "inherit" : "#ffc95c" }}>{status}</span>
              {" · "}
              <span className="cf0-amber-s">{cur.cfq_id}</span>
            </div>
            <strong style={{ fontSize: "0.95rem", display: "block", lineHeight: 1.25 }}>
              <Link href={`/p/${cur.slug}`} style={{ color: "inherit", textDecoration: "none" }}>{cur.name}</Link>
              {followedSlugs?.has(cur.slug) ? <span className="mono" style={{ fontSize: "0.66rem", color: "#5CFE9D", marginLeft: 6 }}>· you follow this</span> : null}
            </strong>
            <p className="mono" style={{ opacity: 0.68, fontSize: "0.78rem", margin: "4px 0 8px", minHeight: 34, display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical" as never, overflow: "hidden" }}>
              {cur.one_liner}
            </p>
            <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 8 }}>
              <span className="mono" style={{ fontSize: "0.9rem", fontWeight: 700 }}>
                <span style={{ color: "#5CFE9D" }}>{cur.pct}%</span> funded
              </span>
              <span className="mono" style={{ fontSize: "0.74rem", opacity: 0.8 }}>
                {money(cur.funded_usd)} / {money(cur.budget_credits)}
              </span>
            </div>
            <div className="cf0-vbar" role="progressbar" aria-label={`${cur.name} funding progress`}
                 aria-valuenow={cur.pct} aria-valuemin={0} aria-valuemax={100}>
              <i style={{ width: `${cur.pct}%` }} />
            </div>
            <div className="cf0-mcard-sub">
              <span>{cur.donors} patron{cur.donors === 1 ? "" : "s"}</span>
              <span>{cur.deadline || "open"}</span>
            </div>
            <div className="cf0-mcard-chips">
              {cur.repo_url ? <span className="cf0-tagchip mono">open source</span> : null}
              {!claimed && <span className="cf0-tagchip mono cf0-tagchip-amber">claim it</span>}
              <AddToStack slug={cur.slug} name={cur.name} />
            </div>
            {isBase && vote ? (
              <div style={{ padding: "8px 0 2px" }}>
                <CuratedVotePills list={vote.list} slug={vote.slug} net={vote.net} />
              </div>
            ) : null}
            <div className="mono" style={{ fontSize: "0.66rem", opacity: 0.4, marginTop: 6 }}>
              {i + 1} / {bin.length} in {laneLabel}
            </div>
          </div>
        </div>
      </div>
    </article>
  );
}
