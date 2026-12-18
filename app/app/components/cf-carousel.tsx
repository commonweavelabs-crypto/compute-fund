"use client";

// ── THE CfCarousel BLUEPRINT (GUI 12/18: ONE carousel module for the platform ──
// The "curate your stack" carousel (Engines & physics / 3D & animation / Audio /
// Tools & pipelines) is THE standard: same rail, same green gutter arrows, same
// 12px rounded cards, same slide-in + hover-lift animations, same whole-card
// paging, same snap + swipe. Every section carousel on the platform renders
// through THIS module — update here and it updates everywhere. Variations are
// PROPS (lane cards, bar slots, browse-all end cards), never style copies.

import { useCallback, useEffect, useRef, useState } from "react";

export type CfCarouselProps = {
  label?: string;
  children: React.ReactNode;
  /** passthrough handlers for the rail itself (the stack bar's drag targets use this) */
  railProps?: React.HTMLAttributes<HTMLDivElement> & Record<string, unknown>;
  /** an end card ("browse all …") appended after the children */
  endSlot?: React.ReactNode;
  /** boundary-dim the arrows when scrolled to an end (default true) */
  dimAtEnds?: boolean;
  /** force uniform card height inside the row (default true) */
  equalHeight?: boolean;
};

export default function CfCarousel({ label, children, railProps, endSlot, dimAtEnds = true, equalHeight = true }: CfCarouselProps) {
  const railRef = useRef<HTMLDivElement>(null);
  const [bounds, setBounds] = useState<{ left: boolean; right: boolean }>({ left: false, right: false });
  const measure = useCallback(() => {
    const el = railRef.current;
    if (!el) return;
    setBounds({ left: el.scrollLeft <= 2, right: el.scrollLeft + el.clientWidth >= el.scrollWidth - 2 });
  }, []);
  useEffect(measure, [measure]);

  const scroll = (dir: 1 | -1) => {
    const el = railRef.current;
    if (!el) return;
    const start = el.scrollLeft;
    const first = el.querySelector(":scope > *") as HTMLElement | null;
    const gap = 12;
    const cardW = first ? first.getBoundingClientRect().width + gap : 300;
    const visible = Math.max(1, Math.floor((el.clientWidth + gap) / cardW));
    const left = start + dir * visible * cardW;
    el.scrollTo({ left, behavior: "smooth" }); // animated where supported
    setTimeout(() => { if (Math.abs(el.scrollLeft - start) < 2) el.scrollTo({ left, behavior: "instant" }); }, 350); // fallback
  };

  return (
    <div className="cf-cc" role="region" aria-label={label ?? "carousel"}>
      <style>{CC_CSS}</style>
      <div className="cf-cc-row">
        <button className="cf-cc-arrow" data-end={dimAtEnds ? bounds.left : undefined}
                aria-label={`scroll ${label ?? "row"} backward`} onClick={() => scroll(-1)}>‹</button>
        <div className="cf-cc-rail" ref={railRef} onScroll={measure} {...railProps}>
          {children}
          {endSlot}
        </div>
        <button className="cf-cc-arrow" data-end={dimAtEnds ? bounds.right : undefined}
                aria-label={`scroll ${label ?? "row"} forward`} onClick={() => scroll(1)}>›</button>
      </div>
    </div>
  );
}

// The builder's chrome, verbatim values, renamed once. Children keep their own
// border/background (MediaCards etc.) — the rail adds shape + motion + paging:
// the browse-all end card opts in via .cf-cc-browse.
const CC_CSS = `
  .cf-cc-row { display: flex; align-items: stretch; gap: 6px; }
  .cf-cc-rail { display: flex; gap: 12px; overflow-x: auto; scroll-snap-type: x mandatory; scroll-behavior: smooth; padding: 4px 2px 10px; flex: 1; }
  .cf-cc-rail::-webkit-scrollbar { height: 6px; }
  .cf-cc-rail::-webkit-scrollbar-thumb { background: rgba(92,254,157,0.25); border-radius: 3px; }
  .cf-cc-arrow { align-self: center; background: rgba(6,14,23,0.85); border: 1px solid rgba(92,254,157,0.35); color: #5CFE9D; width: 34px; height: 44px; border-radius: 8px; cursor: pointer; font-size: 16px; flex: 0 0 34px; transition: opacity .15s, background .15s; }
  .cf-cc-arrow:hover { background: rgba(92,254,157,0.12); }
  .cf-cc-arrow[data-end="true"] { opacity: 0.35; cursor: default; }
  @keyframes cf-cc-in { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: none; } }
  .cf-cc-rail > * { scroll-snap-align: start; flex: 0 0 calc(25% - 9px); min-width: 230px;
    border-radius: 12px; overflow: hidden; animation: cf-cc-in .22s ease;
    transition: transform .15s, box-shadow .15s; }
  .cf-cc-rail > *:hover { transform: translateY(-2px); box-shadow: 0 4px 16px rgba(0,0,0,0.4); }
  .cf-cc-rail > *:focus-visible { outline: 2px solid #5CFE9D; outline-offset: 2px; }
  .cf-cc-browse { display: flex; align-items: center; justify-content: center;
    border: 1px dashed rgba(255,255,255,0.2); background: transparent !important;
    color: inherit; text-decoration: none; font-family: var(--font-mono, monospace); font-size: 0.85rem; }
  /* THE UNIFIED CARD (Gui 12/18 merge): builder lane card + media card in one.
     Lives in the module so EVERY page renders the merged style. */
  .cf-sb-card { border: 1px solid rgba(255,255,255,0.12); background: rgba(255,255,255,0.02); box-shadow: 0 2px 10px rgba(0,0,0,0.35); transition: border-color .15s, transform .15s; position: relative; }
  .cf-sb-card:hover { border-color: rgba(92,254,157,0.4); }
  .cf-sb-card.selected { border-color: #5CFE9D; box-shadow: 0 0 0 1px #5CFE9D, 0 2px 14px rgba(92,254,157,0.18); }
  .cf-sb-head { display: flex; align-items: center; justify-content: space-between; padding: 8px 12px; border-bottom: 1px solid rgba(255,255,255,0.08); }
  .cf-sb-body { position: relative; }
  .cf-sb-slide { animation: cf-sb-in .22s ease; }
  @keyframes cf-sb-in { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: none; } }
  .cf-sb-nav { background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.14); color: #cfd6dd; border-radius: 8px; width: 26px; height: 22px; cursor: pointer; font-size: 11px; line-height: 1; }
  .cf-sb-nav:hover { border-color: #5CFE9D; color: #5CFE9D; }
  @media (max-width: 1100px) { .cf-cc-rail > * { flex-basis: calc(33.33% - 8px); } }
  @media (max-width: 800px) { .cf-cc-rail > * { flex-basis: calc(50% - 6px); } }
  @media (max-width: 520px) { .cf-cc-rail > * { flex-basis: 86%; } }
`;
