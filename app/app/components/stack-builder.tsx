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
  const [title, setTitle] = useState("My AAA gaming stack");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string; href?: string } | null>(null);
  const railRef = useRef<HTMLDivElement>(null);

  const selCount = Object.keys(sel).length;
  const selNames = useMemo(
    () => Object.entries(sel).map(([k, s]) => categories.find(c => c.key === k)?.projects.find(p => p.slug === s)?.name).filter(Boolean) as string[],
    [sel, categories],
  );

  const cycle = (k: string, dir: 1 | -1) => {
    const n = categories.find(c => c.key === k)?.projects.length ?? 0;
    if (!n) return;
    setIdx(m => ({ ...m, [k]: ((m[k] ?? 0) + dir + n) % n }));
  };
  const toggle = (k: string, slug: string) => {
    setSel(m => {
      const next = { ...m };
      if (next[k] === slug) delete next[k]; else next[k] = slug;
      return next;
    });
    setMsg(null);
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
  const save = async () => {
    const items = Object.values(sel);
    if (items.length === 0) { setMsg({ ok: false, text: "Pick at least one tool for your stack." }); return; }
    setBusy(true); setMsg(null);
    try {
      const claim = "Assembled with the community-curated AAA tooling: " + selNames.join(" + ");
      const r = await fetch("/api/stacks", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: title.trim() || "My AAA gaming stack", claim, items }),
      });
      const j = await r.json().catch(() => ({}));
      if (r.ok && j?.ok) setMsg({ ok: true, text: "Stack saved — it's live in the community list.", href: `/stack/${j.stack?.slug ?? ""}` });
      else setMsg({ ok: false, text: j?.error ?? (r.status === 401 ? "Sign in to save your stack." : "Could not save — try again.") });
    } catch {
      setMsg({ ok: false, text: "Network error — try again." });
    } finally { setBusy(false); }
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

      {/* selection bar — save persists REAL project ids + categories via the existing stacks API */}
      <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap", marginTop: 10, border: "1px solid rgba(255,255,255,0.1)", borderRadius: 10, padding: "10px 12px" }}>
        <span className="mono" style={{ fontSize: "0.78rem", color: "#5CFE9D" }}>my stack ({selCount})</span>
        {selNames.map(n => <span key={n} className="mono" style={{ fontSize: "0.7rem", border: "1px solid rgba(92,254,157,0.35)", color: "#5CFE9D", borderRadius: 999, padding: "1px 8px" }}>{n}</span>)}
        {selCount === 0 ? <span className="mono" style={{ fontSize: "0.72rem", opacity: 0.5 }}>pick a tool from any lane to start assembling</span> : null}
        <span style={{ flex: 1 }} />
        <input value={title} onChange={e => setTitle(e.target.value)} aria-label="stack title"
               className="mono" style={{ background: "transparent", border: "1px solid rgba(255,255,255,0.18)", color: "inherit", borderRadius: 6, padding: "4px 8px", fontSize: "0.75rem", width: 180 }} />
        <button onClick={save} disabled={busy} className="mono"
                style={{ fontSize: "0.75rem", cursor: busy ? "wait" : "pointer", borderRadius: 6, padding: "5px 12px", border: "1px solid #5CFE9D", background: "rgba(92,254,157,0.12)", color: "#5CFE9D" }}>
          {busy ? "saving…" : "SAVE STACK"}
        </button>
        {!signedIn ? <span className="mono" style={{ fontSize: "0.68rem", opacity: 0.5 }}>sign in to save</span> : null}
      </div>
      {msg ? (
        <p className="mono" role="status" style={{ fontSize: "0.76rem", margin: "8px 0 0", color: msg.ok ? "#5CFE9D" : "#f2b43a" }}>
          {msg.text}{msg.ok && msg.href ? <> · <a href={msg.href} style={{ color: "#5CFE9D" }}>view your stack →</a></> : null}
        </p>
      ) : null}
    </div>
  );
}
