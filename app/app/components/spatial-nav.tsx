"use client";

// GUI 12/07 — keyboard spatial navigation: the page browsable with arrow keys.
// Down/Up move the highlight between sections (header → hero → each carousel
// row → the builder → footer). Right/Left move card-to-card inside a row; on
// the last visible card, Right pages the row (same as pressing its › arrow)
// and focuses the newly revealed card. Focus rings are the existing
// :focus-visible outlines plus the card :focus-within outline.

import { useEffect } from "react";

export default function SpatialNav() {
  useEffect(() => {
    let last: HTMLElement | null = null;
    const visible = (el: Element) => {
      const r = el.getBoundingClientRect();
      return r.width > 8 && r.height > 8 && getComputedStyle(el).visibility !== "hidden";
    };
    const focusables = (root: Element) =>
      [...root.querySelectorAll<HTMLElement>('a[href], button, [tabindex]:not([tabindex="-1"])')].filter(visible);
    const cardsOf = (rail: Element) => [...rail.children].filter(visible) as HTMLElement[];
    const railOf = (el: Element | null) => el?.closest(".cf-cr-rail, .cf-sb-rail") ?? null;
    const focus = (el: HTMLElement | null, o?: { block?: ScrollLogicalPosition; inline?: ScrollLogicalPosition }) => {
      if (!el) return;
      last = el;
      el.focus({ preventScroll: true });
      const block = o?.block ?? "nearest";
      const inline = o?.inline ?? "nearest";
      el.scrollIntoView({ block, inline, behavior: "smooth" });
      // Highlighted things must be FULLY visible (and smooth-less environments
      // need the instant fallback).
      setTimeout(() => { if (!onScreen(el)) el.scrollIntoView({ block, inline, behavior: "instant" }); }, 120);
    };
    const focusCard = (card: HTMLElement, o?: { block?: ScrollLogicalPosition; inline?: ScrollLogicalPosition }) => {
      card.tabIndex = -1;
      const inner = focusables(card)[0] ?? card;
      focus(inner, o);
    };
    const stops = (): HTMLElement[] => {
      // Every carousel/builder region is a stop; header/hero/footer stops come
      // from data-spatial anchors placed in the page markup.
      return [...document.querySelectorAll<HTMLElement>("[data-spatial], .cf-cr, .cf-sb, footer")]
        .filter(visible);
    };
    // GUI 12/07: after scrolling with the mouse/sidebar the highlight can be
    // off-screen and the keyboard feels "lost". Re-anchor: on any arrow key, if
    // the page was scrolled by the user since our last key (and the focus is
    // now out of view), continue from the section nearest mid-viewport instead.
    let lastScrollY = -1;
    const userScrolledSinceLastKey = () => {
      const y = window.scrollY;
      const moved = lastScrollY >= 0 && Math.abs(y - lastScrollY) > 40;
      return moved;
    };
    const onScreen = (el: Element | null) => {
      if (!el) return false;
      const r = el.getBoundingClientRect();
      return r.bottom > 4 && r.top < window.innerHeight - 4 && r.width > 8;
    };
    const nearestRegion = () => {
      const all = stops();
      const mid = window.innerHeight / 2;
      let best: HTMLElement | null = null, bestD = Infinity;
      for (const r of all) {
        const rect = r.getBoundingClientRect();
        const d = Math.abs(rect.top + rect.height / 2 - mid);
        if (d < bestD) { bestD = d; best = r; }
      }
      return best;
    };
    const currentStopIndex = () => {
      const all = stops();
      const cur = document.activeElement as HTMLElement | null;
      let container = cur?.closest(".cf-cr, .cf-sb, [data-spatial], footer") ?? null;
      // Re-anchor only when the user scrolled away with the mouse/sidebar.
      if (!container || (userScrolledSinceLastKey() && !onScreen(cur)) || cur === document.body) {
        container = nearestRegion();
      }
      const idx = container ? all.indexOf(container as HTMLElement) : -1;
      return { all, idx: idx >= 0 ? idx : 0 };
    };
    const moveVertical = (dir: 1 | -1) => {
      const { all, idx } = currentStopIndex();
      if (!all.length) return;
      let next = idx + dir;
      while (next >= 0 && next < all.length) {
        const stop = all[next];
        const rail = stop.querySelector<HTMLElement>(".cf-cr-rail, .cf-sb-rail");
        const cards = rail ? cardsOf(rail) : [];
        if (cards.length) { focusCard(cards[0], { block: "center" }); return; }
        const f = focusables(stop)[0];
        if (f) { focus(f, { block: "center" }); return; }
        next += dir;
      }
    };
    const moveHorizontal = (dir: 1 | -1) => {
      const cur = document.activeElement as HTMLElement | null;
      if (!cur) return;
      // Outside any rail? Then left/right step through the focused STOP's
      // focusables (header links, categories, tabs, featured-panel buttons).
      const rail = railOf(cur);
      if (!rail) {
        const stop = cur.closest<HTMLElement>("[data-spatial], footer");
        if (stop) {
          const items = focusables(stop);
          const i = items.indexOf(cur);
          const next = items[i + dir];
          if (next) focus(next);
          return;
        }
        // Nothing focused / scrolled away: re-anchor to the nearest visible
        // region's first VISIBLE card.
        if (userScrolledSinceLastKey() && !onScreen(cur)) {
          const region = nearestRegion();
          const r2 = region?.querySelector<HTMLElement>(".cf-cr-rail, .cf-sb-rail") ?? null;
          if (r2) {
            const rr = r2.getBoundingClientRect();
            const vis = cardsOf(r2).filter(c => { const cr = c.getBoundingClientRect(); return cr.right > rr.left + 8 && cr.left < rr.right - 8; });
            focusCard((dir === 1 ? vis[0] : vis[vis.length - 1]) ?? cardsOf(r2)[0], { block: "center" });
          }
        }
        return;
      }
      if (rail) {
        // Arrow button focused? Let its own action run (page the row).
        if (cur.classList.contains("cf-cr-arrow") || cur.classList.contains("cf-sb-arrow")) { cur.click(); return; }
        const cards = cardsOf(rail);
        let card = cur.closest<HTMLElement>(".cf-cr-rail > *, .cf-sb-rail > *") as HTMLElement | null;
        let i = card ? cards.indexOf(card) : -1;
        if (i < 0 && cur.classList.contains("cf-cr-browse")) i = cards.length - 1;
        const target = cards[i + dir] ?? null;
        if (target) {
          // Off-screen target: scroll the TARGET in as the FIRST fully visible
          // card of the newly revealed batch (whole-card paging, smooth).
          const rr = rail.getBoundingClientRect();
          const tr = target.getBoundingClientRect();
          const out = dir === 1 ? tr.left >= rr.right - 4 : tr.right <= rr.left + 4;
          if (out) {
            const railEl = rail as HTMLElement;
            // offsetLeft of a direct child = position within the rail's content box
            const toLeft = dir === 1
              ? Math.max(0, target.offsetLeft - 2)
              : Math.max(0, target.offsetLeft - (railEl.clientWidth - target.offsetWidth) + 8);
            railEl.scrollTo({ left: toLeft, behavior: "smooth" });
            setTimeout(() => { if (Math.abs(railEl.scrollLeft - toLeft) > 4) railEl.scrollTo({ left: toLeft, behavior: "instant" }); }, 350);
          }
          focusCard(target, { inline: "center" });
          return;
        }
        return; // end of the row: stay
      }
      // Not in a row: horizontal moves step through the STOP's focusables
      // (header links, categories, tabs, featured-panel buttons).
      const stop = cur.closest<HTMLElement>("[data-spatial], footer");
      if (stop) {
        const items = focusables(stop);
        const i = items.indexOf(cur);
        const next = items[i + dir];
        if (next) focus(next);
      }
    };
    // GUI 12/07 — game-menu click on every arrow-key move (user-provided sound).
    let clickAudio: HTMLAudioElement | null = null;
    const click = () => {
      try {
        clickAudio ??= new Audio("/sfx/nav-click-a.mp3");
        clickAudio.volume = 0.55;
        clickAudio.currentTime = 0;
        clickAudio.play().catch(() => {});
      } catch { /* audio unavailable — silent */ }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey) return;
      const t = e.target as HTMLElement | null;
      if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.isContentEditable)) return;
      const k = e.key;
      if (!["ArrowDown", "ArrowUp", "ArrowRight", "ArrowLeft"].includes(k)) return;
      e.preventDefault();
      lastScrollY = window.scrollY;
      click();
      // Ignore arrows on the builder's own lane cards' up/down (they cycle projects)
      const inBuilderLane = (e.target as HTMLElement)?.closest?.(".cf-sb-card");
      if (inBuilderLane && (k === "ArrowUp" || k === "ArrowDown")) return;
      if (k === "ArrowDown") moveVertical(1);
      else if (k === "ArrowUp") moveVertical(-1);
      else moveHorizontal(k === "ArrowRight" ? 1 : -1);
    };
    window.addEventListener("keydown", onKey, { passive: false });
    // GUI 12/07 — the SAME click when the mouse activates a card (once per card).
    let lastHover: Element | null = null;
    const onHover = (e: MouseEvent) => {
      const t = e.target as Element | null;
      const card = t?.closest?.(".cf-cr-rail > *, .cf-sb-card, .cf-sb-rail > *") ?? null;
      if (card && card !== lastHover) { lastHover = card; click(); }
      else if (!card) lastHover = null;
    };
    document.addEventListener("mouseover", onHover);
    return () => {
      window.removeEventListener("keydown", onKey);
      document.removeEventListener("mouseover", onHover);
    };
  }, []);
  return null;
}
