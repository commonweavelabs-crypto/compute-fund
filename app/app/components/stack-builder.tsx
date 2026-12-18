"use client";

// GUI 12/07 — Interactive AAA Gaming Stack Builder (homepage "Curate your stack" section).
// Horizontal category carousel (4 visible) + per-category vertical project selector
// (slot-machine cycling) + assemble-and-save via the EXISTING /api/stacks persistence.
// Honest data only: real projects, real follows as the interaction signal, no fakes.

import { useMemo, useRef, useState } from "react";

export type BuilderProject = {
  slug: string; name: string; desc: string; art: string;
  repo?: string | null; sub?: string | null; followed?: boolean;
};
export type BuilderCategory = { key: string; label: string; projects: BuilderProject[] };

type Sel = Record<string, string>; // category key -> selected slug

export default function StackBuilder({ categories, signedIn }: { categories: BuilderCategory[]; signedIn: boolean }) {
  const [idx, setIdx] = useState<Record<string, number>>({});
  const [sel, setSel] = useState<Sel>({});
  const railRef = useRef<HTMLDivElement>(null);

  const selCount = Object.keys(sel).length;

  const cycle = (k: string, dir: 1 | -1) => {
    const n = categories.find(c => c.key === k)?.projects.length ?? 0;
    if (!n) return;
    setIdx(m => ({ ...m, [k]: ((m[k] ?? 0) + dir + n) % n }));
  };
  const toggle = (k: string, slug: string) => {
    const wasSel = sel[k] === slug;
    setSel(m => {
      const next = { ...m };
      if (next[k] === slug) delete next[k]; else next[k] = slug;
      return next;
    });
    if (wasSel) {
      // removed visually; the authoritative draft lives in the floating bar
      window.dispatchEvent(new CustomEvent("cf-stack-remove", { detail: { slug: slug } }));
    } else {
      window.dispatchEvent(new CustomEvent("cf-stack-add", { detail: { slug: slug, name: "" } }));
    }
  };
  const scrollRail = (dir: 1 | -1) => {
    const el = railRef.current;
    if (!el) return;
    const start = el.scrollLeft;
    // Page by WHOLE visible cards so the row lands exactly on a snap point.
    const first = el.querySelector(":scope > *") as HTMLElement | null;
    const gap = 12;
    const cardW = first ? first.getBoundingClientRect().width + gap : 300;
    const visible = Math.max(1, Math.floor((el.clientWidth + gap) / cardW));
    const left = start + dir * visible * cardW;
    el.scrollTo({ left, behavior: "smooth" }); // animated where supported
    setTimeout(() => { if (Math.abs(el.scrollLeft - start) < 2) el.scrollTo({ left, behavior: "instant" }); }, 350); // fallback
  };

  return (
    <div className="cf-sb" role="region" aria-label="gaming stack builder"
         onKeyDown={e => { if (e.key === "ArrowRight") { scrollRail(1); e.preventDefault(); } if (e.key === "ArrowLeft") { scrollRail(-1); e.preventDefault(); } }}>
      <style>{`
        .cf-sb { position: relative; }
        .cf-sb-row { display: flex; align-items: stretch; gap: 6px; }
        .cf-sb-rail { display: flex; gap: 12px; overflow-x: auto; scroll-snap-type: x mandatory; scroll-behavior: smooth; padding: 4px 2px 10px; flex: 1; }
        .cf-sb-rail::-webkit-scrollbar { height: 6px; }
        .cf-sb-rail::-webkit-scrollbar-thumb { background: rgba(92,254,157,0.25); border-radius: 3px; }
        .cf-sb-card { flex: 0 0 calc(25% - 9px); min-width: 230px; scroll-snap-align: start; border: 1px solid rgba(255,255,255,0.12); border-radius: 12px; overflow: hidden; background: rgba(255,255,255,0.02); box-shadow: 0 2px 10px rgba(0,0,0,0.35); transition: border-color .15s, transform .15s; }
        .cf-sb-card:hover { border-color: rgba(92,254,157,0.4); transform: translateY(-2px); }
        .cf-sb-card:focus-visible { outline: 2px solid #5CFE9D; outline-offset: 2px; }
        .cf-sb-card.selected { border-color: #5CFE9D; box-shadow: 0 0 0 1px #5CFE9D, 0 2px 14px rgba(92,254,157,0.18); }
        .cf-sb-head { display: flex; align-items: center; justify-content: space-between; padding: 8px 12px; border-bottom: 1px solid rgba(255,255,255,0.08); }
        .cf-sb-body { position: relative; }
        .cf-sb-slide { animation: cf-sb-in .22s ease; }
        @keyframes cf-sb-in { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: none; } }
        .cf-sb-nav { background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.14); color: #cfd6dd; border-radius: 8px; width: 26px; height: 22px; cursor: pointer; font-size: 11px; line-height: 1; }
        .cf-sb-nav:hover { border-color: #5CFE9D; color: #5CFE9D; }
        .cf-sb-arrow { align-self: center; background: rgba(6,14,23,0.85); border: 1px solid rgba(92,254,157,0.35); color: #5CFE9D; width: 34px; height: 44px; border-radius: 8px; cursor: pointer; font-size: 16px; flex: 0 0 34px; }
        .cf-sb-arrow:hover { background: rgba(92,254,157,0.12); }
        .cf-sb-glyph { height: 120px; display: flex; align-items: center; justify-content: center; font-family: var(--font-display, monospace); font-weight: 700; font-size: 2rem; letter-spacing: 0.06em; color: #5CFE9D; background: linear-gradient(135deg, rgba(92,254,157,0.10), rgba(92,254,157,0.02)); border-bottom: 1px solid rgba(255,255,255,0.08); }
        @media (max-width: 1100px) { .cf-sb-card { flex-basis: calc(33.33% - 8px); } }
        @media (max-width: 800px) { .cf-sb-card { flex-basis: calc(50% - 6px); } }
        @media (max-width: 520px) { .cf-sb-card { flex-basis: 86%; } }
      `}</style>

      <div className="cf-sb-row">
      <button className="cf-sb-arrow" aria-label="previous categories" onClick={() => scrollRail(-1)}>‹</button>
      <div className="cf-sb-rail" ref={railRef}>
        {categories.map(cat => {
          const i = idx[cat.key] ?? 0;
          const p = cat.projects[i];
          const isSel = !!p && sel[cat.key] === p.slug;
          return (
            <div key={cat.key} className={`cf-sb-card${isSel ? " selected" : ""}`} tabIndex={0}
                 role="group" aria-label={`${cat.label} — use up and down arrows to browse projects`}
                 onKeyDown={e => { if (e.key === "ArrowDown") { cycle(cat.key, 1); e.preventDefault(); } if (e.key === "ArrowUp") { cycle(cat.key, -1); e.preventDefault(); } }}>
              <div className="cf-sb-head">
                <span className="mono" style={{ fontSize: "0.72rem", letterSpacing: "0.08em", textTransform: "uppercase", color: "#5CFE9D" }}>{cat.label}</span>
                <span style={{ display: "flex", gap: 4 }}>
                  <button className="cf-sb-nav" aria-label={`previous ${cat.label} project`} onClick={() => cycle(cat.key, -1)}>▲</button>
                  <button className="cf-sb-nav" aria-label={`next ${cat.label} project`} onClick={() => cycle(cat.key, 1)}>▼</button>
                </span>
              </div>
              {!p ? (
                <div style={{ padding: "18px 14px", opacity: 0.55 }} className="mono">nothing in this lane yet — the community hasn't receipted a tool here.</div>
              ) : (
                <div className="cf-sb-body" key={i}>
                  <div className="cf-sb-slide">
                    {p.art ? (
                      <img src={p.art} alt="" width={640} height={360} loading="lazy" decoding="async"
                           style={{ width: "100%", height: 120, objectFit: "cover", display: "block", borderBottom: "1px solid rgba(255,255,255,0.08)" }} />
                    ) : (
                      <div className="cf-sb-glyph" aria-hidden="true">
                        {(p.name.split(/[\s_-]+/).length > 1
                          ? p.name.split(/[\s_-]+/).map(w => w[0]).filter(Boolean).slice(0, 2).join("")
                          : p.name.slice(0, 2)).toUpperCase()}
                      </div>
                    )}
                    <div style={{ padding: "10px 12px 12px" }}>
                      <strong style={{ fontSize: "0.95rem", display: "block" }}>{p.name}
                        {p.followed ? <span className="mono" style={{ fontSize: "0.66rem", color: "#5CFE9D", marginLeft: 6 }}>· you follow this</span> : null}
                        {isSel ? <span className="mono" style={{ fontSize: "0.66rem", color: "#5CFE9D", marginLeft: 6 }}>· in your stack ✓</span> : null}
                      </strong>
                      <p className="mono" style={{ opacity: 0.68, fontSize: "0.78rem", margin: "4px 0 8px", minHeight: 34 }}>
                        {p.desc?.length > 92 ? p.desc.slice(0, 90) + "…" : p.desc}
                      </p>
                      {p.sub ? <span className="mono" style={{ fontSize: "0.68rem", opacity: 0.5, border: "1px solid rgba(255,255,255,0.12)", borderRadius: 4, padding: "1px 6px", marginRight: 6 }}>{p.sub}</span> : null}
                      <div style={{ display: "flex", gap: 6, marginTop: 8, flexWrap: "wrap" }}>
                        <button onClick={() => toggle(cat.key, p.slug)} aria-pressed={isSel}
                                className="mono" style={{ fontSize: "0.72rem", cursor: "pointer", borderRadius: 6, padding: "3px 8px",
                                border: `1px solid ${isSel ? "#5CFE9D" : "rgba(255,255,255,0.2)"}`, background: isSel ? "rgba(92,254,157,0.12)" : "transparent", color: isSel ? "#5CFE9D" : "#cfd6dd" }}>
                          {isSel ? "remove from stack" : "+ add to stack"}
                        </button>
                        {p.repo ? <a className="mono" href={p.repo} target="_blank" rel="noopener noreferrer" style={{ fontSize: "0.72rem", border: "1px solid rgba(255,255,255,0.2)", borderRadius: 6, padding: "3px 8px", color: "#cfd6dd", textDecoration: "none" }}>OPEN SOURCE</a> : null}
                        <a className="mono" href={`/p/${p.slug}`} style={{ fontSize: "0.72rem", border: "1px solid rgba(255,255,255,0.2)", borderRadius: 6, padding: "3px 8px", color: "#cfd6dd", textDecoration: "none" }}>CLAIM IT</a>
                      </div>
                      <div className="mono" style={{ fontSize: "0.66rem", opacity: 0.4, marginTop: 6 }}>{i + 1} / {cat.projects.length}</div>
                    </div>
                  </div>
                </div>
              )}
            </div>
          );
        })}
        <a href="/stacks" style={{ color: "inherit", textDecoration: "none", flex: "0 0 calc(25% - 9px)", minWidth: 230, scrollSnapAlign: "start" }}>
          <div style={{ border: "1px dashed rgba(255,255,255,0.2)", borderRadius: 12, padding: "12px 16px", display: "flex", alignItems: "center", justifyContent: "center", minHeight: 150, height: "100%" }}>
            <span className="mono">+ browse all community stacks →</span>
          </div>
        </a>
      </div>
      <button className="cf-sb-arrow" aria-label="next categories" onClick={() => scrollRail(1)}>›</button>
      </div>

      {/* the floating stack bar (site-wide) owns assembly + saving — 12/18 unification:
          'add' here dispatches cf-stack-add and the bar pops/keeps the pick. */}
    </div>
  );
}
