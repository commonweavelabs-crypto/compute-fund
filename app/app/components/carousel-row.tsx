"use client";

// GUI 12/07 — shared section carousel: the Stack Builder's motion language
// (gutter arrows, scroll-snap rail, smooth horizontal paging, mobile swipe,
// rounded tactile cards with the slide-in + hover-lift animation) for EVERY
// homepage row. Order is preserved exactly; works with any number of cards.

import { useRef, useState, useCallback } from "react";

export default function CarouselRow({ children, label }: { children: React.ReactNode; label?: string }) {
  const railRef = useRef<HTMLDivElement>(null);
  const [bounds, setBounds] = useState<{ left: boolean; right: boolean }>({ left: false, right: false });
  const measure = useCallback(() => {
    const el = railRef.current;
    if (!el) return;
    setBounds({ left: el.scrollLeft <= 2, right: el.scrollLeft + el.clientWidth >= el.scrollWidth - 2 });
  }, []);
  const scroll = (dir: 1 | -1) => {
    const el = railRef.current;
    if (!el) return;
    const start = el.scrollLeft;
    // Page by WHOLE visible cards (4 on desktop) so the row lands exactly on a
    // snap point — the smooth animation then plays fully instead of snapping.
    const first = el.querySelector(":scope > *") as HTMLElement | null;
    const gap = 12;
    const cardW = first ? first.getBoundingClientRect().width + gap : 300;
    const visible = Math.max(1, Math.floor((el.clientWidth + gap) / cardW));
    const left = start + dir * visible * cardW;
    el.scrollTo({ left, behavior: "smooth" }); // animated where supported
    setTimeout(() => { if (Math.abs(el.scrollLeft - start) < 2) el.scrollTo({ left, behavior: "instant" }); }, 350); // fallback
  };
  return (
    <div className="cf-cr" role="region" aria-label={label ?? "carousel"}>
      <style>{`
        .cf-cr-row { display: flex; align-items: stretch; gap: 6px; }
        .cf-cr-rail { display: flex; gap: 12px; overflow-x: auto; scroll-snap-type: x proximity; scroll-behavior: smooth; padding: 4px 2px 10px; flex: 1; }
        .cf-cr-rail::-webkit-scrollbar { height: 6px; }
        .cf-cr-rail::-webkit-scrollbar-thumb { background: rgba(92,254,157,0.25); border-radius: 3px; }
        .cf-cr-rail > * { scroll-snap-align: start; flex: 0 0 calc(25% - 9px); min-width: 250px; border-radius: 12px !important; overflow: hidden !important; animation: cf-cr-in .22s ease; transition: transform .15s, border-color .15s, box-shadow .15s; }
        .cf-cr-rail > *:hover { transform: translateY(-2px); box-shadow: 0 4px 16px rgba(0,0,0,0.4); }
        .cf-cr-rail > *:focus-within { outline: 2px solid #5CFE9D; outline-offset: 2px; }
        .cf-cr-rail img { border-radius: inherit; }
        .cf-cr-rail .cf0-mcard-title, .cf-cr-rail .cf0-scard-title { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; min-height: 2.4em; }
        .cf-cr-browse { flex: 0 0 calc(25% - 9px); min-width: 230px; display: flex; align-items: center; justify-content: center; border: 1px dashed rgba(255,255,255,0.2) !important; background: transparent !important; color: inherit; text-decoration: none; font-family: var(--font-mono, monospace); font-size: 0.85rem; }
        @media (max-width: 1100px) { .cf-cr-rail > *, .cf-cr-browse { flex-basis: calc(33.33% - 8px); } }
        @media (max-width: 800px) { .cf-cr-rail > *, .cf-cr-browse { flex-basis: calc(50% - 6px); } }
        @media (max-width: 520px) { .cf-cr-rail > *, .cf-cr-browse { flex-basis: 86%; } }
        .cf-cr-arrow { align-self: center; background: rgba(6,14,23,0.85); border: 1px solid rgba(92,254,157,0.35); color: #5CFE9D; width: 34px; height: 44px; border-radius: 8px; cursor: pointer; font-size: 16px; flex: 0 0 34px; }
        .cf-cr-arrow:hover { background: rgba(92,254,157,0.12); }
        .cf-cr-arrow[data-end="true"] { opacity: 0.35; cursor: default; }
        @keyframes cf-cr-in { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: none; } }
      `}</style>
      <div className="cf-cr-row">
        <button className="cf-cr-arrow" data-end={bounds.left} aria-label={`scroll ${label ?? "row"} backward`} onClick={() => scroll(-1)}>‹</button>
        <div className="cf-cr-rail" ref={railRef} onScroll={measure}>{children}</div>
        <button className="cf-cr-arrow" data-end={bounds.right} aria-label={`scroll ${label ?? "row"} forward`} onClick={() => scroll(1)}>›</button>
      </div>
    </div>
  );
}
