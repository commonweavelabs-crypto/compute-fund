"use client";

// GUI 12/18 — the FLOATING STACK BAR (Gui's curation bin): a site-wide bar that
// docks to the bottom and FOLLOWS the user while they scroll, so any project
// they see can be dropped into the stack being assembled. It listens for
//   window event 'cf-stack-add'  {slug, name}   — from any project card
//   window event 'cf-stackbar'   (toggle/refresh open state)
// and keeps multiple named drafts (a dropdown of stacks) in localStorage.
// Saving publishes the active draft through /api/stacks (real slugs).

import { useEffect, useState } from "react";

type Draft = { slugs: string[] };
type Drafts = Record<string, Draft>;

const LS_DRAFTS = "cf-stack-drafts";
const LS_CLAIMS = "cf-stack-claims";
const LS_ACTIVE = "cf-stack-active";
const LS_OPEN = "cf-stackbar-open";

function loadDrafts(): Drafts {
  try { return JSON.parse(localStorage.getItem(LS_DRAFTS) ?? "{}") as Drafts; } catch { return {}; }
}
function saveDrafts(d: Drafts) {
  try { localStorage.setItem(LS_DRAFTS, JSON.stringify(d)); } catch { /* ignore */ }
}
function loadClaims(): Record<string, string> {
  try { return JSON.parse(localStorage.getItem(LS_CLAIMS) ?? "{}") as Record<string, string>; } catch { return {}; }
}
function saveClaims(c: Record<string, string>) {
  try { localStorage.setItem(LS_CLAIMS, JSON.stringify(c)); } catch { /* ignore */ }
}

export default function StackBar() {
  const [open, setOpen] = useState(false);
  const [drafts, setDrafts] = useState<Drafts>({});
  const [active, setActive] = useState("");
  const [claim, setClaim] = useState("");
  const [slugs, setSlugs] = useState<string[]>([]);
  const [menuOpen, setMenuOpen] = useState(false);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [newName, setNewName] = useState("");

  useEffect(() => {
    // Draft store changed in another component (the homepage builder, /stacks)
    const sync = () => {
      const d = loadDrafts();
      setDrafts(d);
      const a = localStorage.getItem(LS_ACTIVE) ?? Object.keys(d)[0] ?? "";
      setActive(prev => prev || a);
      setClaim(loadClaims()[a] ?? "");
      setSlugs(d[a]?.slugs ?? []);
    };
    sync();
    const toggle = () => {
      setOpen(o => {
        const next = !o;
        try { localStorage.setItem(LS_OPEN, next ? "1" : ""); } catch { /* ignore */ }
        return next;
      });
    };
    const refresh = () => { setOpen(true); try { localStorage.setItem(LS_OPEN, "1"); } catch { /* ignore */ } };
    const add = (e: Event) => {
      const detail = (e as CustomEvent<{ slug: string }>).detail;
      if (!detail?.slug) return;
      refresh();
      // Use the CURRENT active stack + existing claim for the new slug
      const name = active || "my stack";
      const d = loadDrafts();
      const cur = d[name]?.slugs ?? [];
      if (!cur.includes(detail.slug)) d[name] = { slugs: [...cur, detail.slug] };
      else d[name] = { slugs: cur };
      saveDrafts(d);
      setDrafts(d);
      setActive(name);
      setSlugs(d[name]?.slugs ?? cur);
      setNote("");
    };
    window.addEventListener("cf-stackbar", toggle as EventListener);
    window.addEventListener("cf-stackbar-refresh", refresh as EventListener);
    window.addEventListener("cf-stack-add", add as EventListener);
    return () => {
      window.removeEventListener("cf-stackbar", toggle as EventListener);
      window.removeEventListener("cf-stackbar-refresh", refresh as EventListener);
      window.removeEventListener("cf-stack-add", add as EventListener);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active]);

  if (!open) return null;

  const names = Object.keys(drafts).sort();
  const pick = (n: string) => {
    setActive(n);
    localStorage.setItem(LS_ACTIVE, n);
    setSlugs(loadDrafts()[n]?.slugs ?? []);
    setClaim(loadClaims()[n] ?? "");
    setMenuOpen(false);
    setNote("");
  };
  const newStack = () => {
    const base = (newName.trim() || "my stack").slice(0, 60);
    let n = base, i = 2;
    while (drafts[n]) n = `${base} ${i++}`;
    setActive(n);
    localStorage.setItem(LS_ACTIVE, n);
    setDrafts(d => { const x = { ...d, [n]: { slugs: [] } }; saveDrafts(x); return x; });
    setSlugs([]);
    setClaim("");
    setNewName("");
    setMenuOpen(false);
    setNote("new stack — drop tools in from any card");
  };
  const removeSlug = (slug: string) => {
    setSlugs(s => {
      const next = s.filter(x => x !== slug);
      setDrafts(d => { const x = { ...d, [active]: { slugs: next } }; saveDrafts(x); return x; });
      return next;
    });
  };
  const save = async () => {
    if (busy) return;
    setBusy(true); setNote("");
    const r = await fetch("/api/stacks", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: active, claim: claim || `tools assembled while browsing — ${active}`, items: slugs }) })
      .then(x => x.json().catch(() => ({})));
    setBusy(false);
    if (r.ok) {
      setNote(`published ✓ — /stack/${r.stack?.slug ?? ""}`);
      const claims = loadClaims();
      delete claims[active];
      saveClaims(claims);
      setDrafts(d => { const { [active]: _drop, ...rest } = d; saveDrafts(rest as Drafts); setSlugs([]); return rest as Drafts; });
      setClaim("");
    } else {
      setNote(r.error ?? "Failed.");
    }
  };

  return (
    <div
      style={{
        position: "fixed", left: "50%", transform: "translateX(-50%)",
        bottom: 14, maxWidth: "min(94vw, 860px)", width: "max-content",
        background: "rgba(6,14,23,0.96)", border: "1px solid rgba(255,255,255,0.18)",
        borderRadius: 14, boxShadow: "0 10px 40px rgba(0,0,0,0.6)",
        padding: "10px 12px", zIndex: 60, display: "flex", flexDirection: "column", gap: 8,
      }}
      className="cf-sbbar"
      data-testid="stack-bar"
      role="region"
      aria-label="my stack bar"
    >
      <style>{`
        .cf-sbbar input, .cf-sbbar button { font: inherit; }
        .cf-sbbar .chip { display: inline-flex; align-items: center; gap: 5px; padding: 3px 9px; border: 1px solid rgba(255,255,255,0.2); border-radius: 999px; font-size: 0.78rem; font-family: ui-monospace, monospace; }
        .cf-sbbar .chip b { opacity: 0.75; cursor: pointer; font-weight: 400; }
        .cf-sbbar .chip b:hover { color: #5CFE9D; }
        .cf-sbbar .row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; justify-content: center; }
        .cf-sbbar input { padding: 6px 10px; border-radius: 8px; border: 1px solid rgba(255,255,255,0.2); background: transparent; color: inherit; font-size: 0.82rem; }
        .cf-sbbar button { padding: 6px 12px; border-radius: 8px; border: 1px solid rgba(255,255,255,0.2); background: transparent; color: inherit; cursor: pointer; font-size: 0.82rem; }
        .cf-sbbar button.go { border-color: rgba(92,254,157,0.5); color: #5CFE9D; }
        .cf-sbbar button.go:disabled { opacity: 0.5; cursor: default; }
        .cf-sbbar .dropdown { position: absolute; bottom: calc(100% + 8px); left: 50%; transform: translateX(-50%); background: rgba(6,14,23,0.98); border: 1px solid rgba(255,255,255,0.2); border-radius: 10px; padding: 8px; min-width: 240px; max-height: 260px; overflow: auto; display: flex; flex-direction: column; gap: 4px; }
        .cf-sbbar .dropdown button { text-align: left; }
        .cf-sbbar .relative { position: relative; }
        @media (max-width: 640px) { .cf-sbbar { width: 94vw; } }
      `}</style>
      <div className="row">
        <div className="relative">
          <button onClick={() => setMenuOpen(o => !o)} aria-haspopup="menu" aria-expanded={menuOpen}>
            ▾ {active || "my stack"}
          </button>
          {menuOpen && (
            <div className="dropdown" role="menu">
              {names.map(n => (
                <button key={n} onClick={() => pick(n)} role="menuitem" style={n === active ? { color: "#5CFE9D" } : undefined}>
                  {n} <span style={{ opacity: 0.55 }}>({drafts[n]?.slugs?.length ?? 0})</span>
                </button>
              ))}
              <div style={{ borderTop: "1px solid rgba(255,255,255,0.15)", margin: "4px 0" }} />
              <input value={newName} onChange={e => setNewName(e.target.value)} placeholder="new stack name…" style={{ width: "100%" }} />
              <button className="go" onClick={newStack} disabled={newName.trim().length === 0} style={{ width: "100%" }}>+ create</button>
            </div>
          )}
        </div>
        <input value={claim} onChange={e => { setClaim(e.target.value); const c = loadClaims(); c[active] = e.target.value; saveClaims(c); }} placeholder="claim — what this stack built (one line)" style={{ minWidth: 230 }} />
        <button className="go" onClick={save} disabled={busy || slugs.length === 0}>
          {busy ? "saving…" : `SAVE STACK (${slugs.length})`}
        </button>
      </div>
      <div className="row" style={{ maxWidth: "min(92vw, 820px)" }}>
        {slugs.length === 0 ? (
          <span className="mono" style={{ opacity: 0.6, fontSize: "0.78rem" }}>empty — click “+ stack” on any project card to drop it in</span>
        ) : (
          slugs.map(s => (
            <span key={s} className="chip">
              {s}
              <b onClick={() => removeSlug(s)} title="remove">×</b>
            </span>
          ))
        )}
      </div>
      {note && <p className="mono" style={{ margin: 0, fontSize: "0.75rem", opacity: 0.8, textAlign: "center" }}>{note}</p>}
    </div>
  );
}
