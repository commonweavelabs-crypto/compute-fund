"use client";

// GUI 12/18 — the FLOATING STACK BAR v2 (Gui's curation bin):
// - A MINI CAROUSEL of slots inside the bar itself (same CarouselRow language:
//   round cards, gutter arrows, swipe, keyboard nav) holding 4 empty radar
//   slots (+) for the stack being assembled — DRAG any project card from the
//   page and drop it in. A full carousel grows past 4; an empty "+" slot always
//   trails the last chip. Same animations as every discovery row.
// - Close (×) collapses into a quiet BUBBLE on the right edge with the item
//   count; click the bubble to reopen. Nothing ever auto-interrupts.
// - OWNERSHIP LAW (Gui's bug report): stacks are PER USER. Creating a stack
//   name, adding tools, saving — all require sign-in; nothing anonymous
//   carries into a logged-in account. Drafts live in a per-user namespace
//   (cf-stack-drafts-<userId>): login as someone else = their own stacks.
//   A signed-out pick is HELD as a pending suggestion (sessionStorage) and
//   OFFERED after sign-in — never auto-created.

import { useEffect, useState, useRef, useCallback } from "react";

type Draft = { slugs: string[] };
type Drafts = Record<string, Draft>;

interface MeInfo { user: { id: string; name?: string; username?: string } | null }

const EVENT_ADD = "cf-stack-add";
const EVENT_TOGGLE = "cf-stackbar";

function draftKey(userId: string) { return `cf-stack-drafts-${userId}`; }
function claimKey(userId: string) { return `cf-stack-claims-${userId}`; }
function activeKey(userId: string) { return `cf-stack-active-${userId}`; }

function loadDrafts(userId: string): Drafts {
  try { return JSON.parse(localStorage.getItem(draftKey(userId)) ?? "{}") as Drafts; } catch { return {}; }
}
function saveDrafts(userId: string, d: Drafts) {
  try { localStorage.setItem(draftKey(userId), JSON.stringify(d)); } catch { /* ignore */ }
}
function loadClaims(userId: string): Record<string, string> {
  try { return JSON.parse(localStorage.getItem(claimKey(userId)) ?? "{}") as Record<string, string>; } catch { return {}; }
}
function saveClaims(userId: string, c: Record<string, string>) {
  try { localStorage.setItem(claimKey(userId), JSON.stringify(c)); } catch { /* ignore */ }
}
// read the slug out of a drag event (both the custom type and text fallback)
function slugFromDrag(e: { dataTransfer: DataTransfer | null }): string {
  const dt = e.dataTransfer;
  if (!dt) return "";
  return dt.getData("text/cf-slug") || dt.getData("text/plain") || "";
}

export default function StackBar() {
  const [open, setOpen] = useState(false);
  const [me, setMe] = useState<MeInfo["user"] | "loading">("loading");
  const [drafts, setDrafts] = useState<Drafts>({});
  const [active, setActive] = useState("");
  const [claim, setClaim] = useState("");
  const [slugs, setSlugs] = useState<string[]>([]);
  const [menuOpen, setMenuOpen] = useState(false);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [newName, setNewName] = useState("");
  const [naming, setNaming] = useState<string | null>(null); // a pending slug waiting for a stack name
  const [pendingPick, setPendingPick] = useState<string | null>(null); // signed-out hold

  const refreshSession = useCallback(() => {
    return fetch("/api/account").then(r => r.json()).then((d: MeInfo) => {
      const u = d?.user ?? null;
      setMe(u);
      const id = u?.id ?? "ANON";
      const d2 = loadDrafts(id);
      setDrafts(d2);
      const a = localStorage.getItem(activeKey(id)) ?? Object.keys(d2)[0] ?? "";
      setActive(a);
      setClaim(loadClaims(id)[a] ?? "");
      setSlugs(d2[a]?.slugs ?? []);
      return u;
    }).catch(() => { setMe(null); return null; });
  }, []);

  useEffect(() => {
    refreshSession();
    const toggle = () => setOpen(o => !o);
    const refresh = () => { setOpen(true); void refreshSession(); };
    const add = (e: Event) => {
      const detail = (e as CustomEvent<{ slug: string; name?: string }>).detail;
      if (!detail?.slug) return;
      setOpen(true);
      const u = me;
      if (!u || u === "loading") {
        // Signed out: hold the pick as a PENDING suggestion (never auto-created).
        try { sessionStorage.setItem("cf-pending-pick", JSON.stringify({ slug: detail.slug, name: detail.name ?? detail.slug })); } catch { /* ignore */ }
        setPendingPick(`${detail.name ?? detail.slug}`);
        void refreshSession(); // refresh signed-in state in case they just logged in elsewhere
        return;
      }
      const id = u.id;
      const d = loadDrafts(id);
      const name = localStorage.getItem(activeKey(id)) || Object.keys(d)[0] || "";
      if (!name) { setNaming(detail.slug); return; } // no stack name yet → naming flow with this slug waiting
      const cur = d[name]?.slugs ?? [];
      if (!cur.includes(detail.slug)) d[name] = { slugs: [...cur, detail.slug] };
      saveDrafts(id, d);
      setDrafts(d);
      setActive(name);
      setSlugs(d[name]?.slugs ?? cur);
      setNote("");
      try { localStorage.setItem(activeKey(id), name); } catch { /* ignore */ }
    };
    const removePick = (e: Event) => {
      const detail = (e as CustomEvent<{ slug: string }>).detail;
      if (!detail?.slug) return;
      setSlugs(slugs => {
        const next = slugs.filter(x => x !== detail.slug);
        const u = me;
        if (u && u !== "loading") {
          setDrafts(d => { const x = { ...d, [active]: { slugs: next } }; saveDrafts(u.id, x); return x; });
        }
        return next;
      });
      setNote("");
    };
    window.addEventListener(EVENT_ADD, add as EventListener);
    window.addEventListener("cf-stack-remove", removePick as EventListener);
    window.addEventListener(EVENT_TOGGLE, toggle as EventListener);
    window.addEventListener(EVENT_TOGGLE + "-refresh", refresh as EventListener);
    return () => {
      window.removeEventListener(EVENT_ADD, add as EventListener);
      window.removeEventListener("cf-stack-remove", removePick as EventListener);
      window.removeEventListener(EVENT_TOGGLE, toggle as EventListener);
      window.removeEventListener(EVENT_TOGGLE + "-refresh", refresh as EventListener);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [me]);

  // signed-in and holding an offered pick? surface it once
  useEffect(() => {
    if (!me) return;
    try {
      const raw = sessionStorage.getItem("cf-pending-pick");
      if (raw) setPendingPick(JSON.parse(raw).name ?? JSON.parse(raw).slug);
      else setPendingPick(null);
    } catch { /* ignore */ }
  }, [me]);

  if (!open) {
    // The quiet bubble: only when the bar was closed while it had content worth returning to.
    const hasWork = me && me !== "loading" && Object.values(loadDrafts(me.id)).some(x => (x.slugs?.length ?? 0) > 0);
    if (!hasWork) {
      // A signed-out visitor with a pending pick still gets a tiny nudge bubble.
      if (pendingPick && me === null) {
        return <button onClick={() => setOpen(true)} aria-label="open my stack"
          style={{ position: "fixed", right: 12, bottom: 12, zIndex: 60, width: 40, height: 40, borderRadius: "50%", border: "1px solid rgba(92,254,157,0.5)", background: "rgba(6,14,23,0.92)", color: "#5CFE9D", cursor: "pointer", fontSize: "1rem" }}>▚</button>;
      }
      return null;
    }
    const count = Object.values(loadDrafts((me as NonNullable<MeInfo["user"]>).id)).reduce((n, x) => n + (x.slugs?.length ?? 0), 0);
    return (
      <button onClick={() => setOpen(true)} aria-label={`open my stack bar, ${count} tools waiting`}
        title="my stack — click to keep curating"
        style={{ position: "fixed", right: 12, bottom: 12, zIndex: 60, width: 44, height: 44, borderRadius: "50%", border: "1px solid rgba(92,254,157,0.5)", background: "rgba(6,14,23,0.92)", color: "#5CFE9D", cursor: "pointer", fontSize: "1.05rem", boxShadow: "0 6px 18px rgba(0,0,0,0.5)" }}>
        ▚{count > 0 && <span style={{ position: "absolute", top: -6, right: -6, background: "#5CFE9D", color: "#060E17", borderRadius: 999, fontSize: "0.68rem", padding: "1px 6px", fontWeight: 700 }}>{count}</span>}
      </button>
    );
  }

  // ── signed-out: the honest gate ──
  if (!me) {
    return (
      <div className="cf-sbbar" style={{ position: "fixed", left: "50%", transform: "translateX(-50%)", bottom: 14, zIndex: 60, background: "rgba(6,14,23,0.96)", border: "1px solid rgba(255,255,255,0.18)", borderRadius: 14, boxShadow: "0 10px 40px rgba(0,0,0,0.6)", padding: "14px 18px", width: "min(92vw, 480px)", textAlign: "center" }}>
        <button aria-label="close my stack bar" onClick={() => setOpen(false)} style={{ position: "absolute", top: 8, right: 10, background: "transparent", border: "none", color: "inherit", cursor: "pointer", opacity: 0.7, fontSize: "0.9rem" }}>×</button>
        <p style={{ margin: "0 0 4px", fontWeight: 700 }}>Before you build — connect your GitHub.</p>
        <p style={{ margin: "0 6px 10px", opacity: 0.75, fontSize: "0.86rem", lineHeight: 1.5 }}>
          Stacks belong to their curator:{pendingPick ? <> your pick (<b>{pendingPick}</b>) is waiting</> : null}{pendingPick ? " and " : "sign in so your playlists are yours alone — "}
          nothing assembled anonymously carries into any account.
        </p>
        <a href={`/login?next=${encodeURIComponent(location.pathname)}`} className="btn-primary mono"
           style={{ display: "inline-block", padding: "9px 16px", borderRadius: 10, background: "#5CFE9D", color: "#060E17", textDecoration: "none", fontWeight: 700 }}>
          Sign in with GitHub
        </a>
        <div style={{ marginTop: 8 }}>
          <button onClick={() => setOpen(false)} style={{ background: "transparent", border: "none", color: "inherit", opacity: 0.6, cursor: "pointer", fontSize: "0.8rem" }}>later — keep browsing</button>
        </div>
        <style>{CSS_BLOCK}</style>
      </div>
    );
  }
  if (me === "loading") return null;

  const userId = me.id;
  const names = Object.keys(drafts).sort();
  const hasName = active.length > 0;
  const pick = (n: string) => {
    setActive(n);
    localStorage.setItem(activeKey(userId), n);
    setSlugs((loadDrafts(userId)[n] ?? { slugs: [] }).slugs);
    setClaim(loadClaims(userId)[n] ?? "");
    setMenuOpen(false);
    setNote("");
  };
  const createNamed = (name: string) => {
    let n = name.trim().slice(0, 60) || "my stack";
    let i = 2;
    while (drafts[n]) n = `${n} ${i++}`;
    setActive(n);
    localStorage.setItem(activeKey(userId), n);
    setDrafts(d => { const x = { ...d, [n]: { slugs: naming ? [naming] : [] } }; saveDrafts(userId, x); return x; });
    setSlugs(naming ? [naming] : []);
    setClaim("");
    setNewName("");
    setMenuOpen(false);
    setNaming(null);
    setNote("");
  };
  const removeSlug = (slug: string) => {
    setSlugs(s => {
      const next = s.filter(x => x !== slug);
      setDrafts(d => { const x = { ...d, [active]: { slugs: next } }; saveDrafts(userId, x); return x; });
      return next;
    });
  };
  const drop = (e: React.DragEvent) => {
    e.preventDefault();
    const slug = slugFromDrag(e);
    if (!slug) return;
    if (!hasName) { setNaming(slug); return; }
    if (slugs.includes(slug)) { setNote("already in the stack"); return; }
    setSlugs(s => { const x = [...s, slug]; setDrafts(d => { const y = { ...d, [active]: { slugs: x } }; saveDrafts(userId, y); return y; }); return x; });
    setNote("");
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
      const c = loadClaims(userId); delete c[active]; saveClaims(userId, c);
      setDrafts(d => { const { [active]: _drop, ...rest } = d; saveDrafts(userId, rest as Drafts); return rest as Drafts; });
      setSlugs([]);
      setClaim("");
    } else {
      setNote(r.error ?? "Failed.");
    }
  };

  // the slot rail: committed chips + at least 4 empty radar slots, dropping works anywhere on the rail
  const slots: React.ReactNode[] = slugs.map(s => (
    <div key={s} className="cf-sbslot cf-sbslot-filled" title={s}>
      <span className="mono cf-sbslug">{s}</span>
      <b onClick={() => removeSlug(s)} title="remove">×</b>
    </div>
  ));
  while (slots.length < 4) slots.push(<div key={`slot${slots.length}`} className="cf-sbslot cf-sbslot-empty" aria-hidden="true">+</div>);
  if (slugs.length >= 4) slots.push(<div key="slotAdd" className="cf-sbslot cf-sbslot-empty" aria-hidden="true">+</div>);

  return (
    <div
      className="cf-sbbar"
      data-testid="stack-bar"
      style={{
        position: "fixed", left: "50%", transform: "translateX(-50%)", bottom: 14,
        width: "min(94vw, 860px)", maxHeight: "46vh",
        background: "rgba(6,14,23,0.96)", border: "1px solid rgba(255,255,255,0.18)",
        borderRadius: 14, boxShadow: "0 10px 40px rgba(0,0,0,0.6)",
        padding: "10px 12px", zIndex: 60, overflow: "auto",
      }}
      role="region" aria-label="my stack bar"
    >
      <style>{CSS_BLOCK}</style>
      <button aria-label="close my stack bar (your stack is kept)" onClick={() => setOpen(false)}
        style={{ position: "absolute", top: 8, right: 10, background: "transparent", border: "none", color: "inherit", cursor: "pointer", opacity: 0.7, fontSize: "1rem" }}>×</button>

      {/* stack selector row */}
      <div className="row" style={{ paddingRight: 22 }}>
        <div className="relative">
          <button onClick={() => setMenuOpen(o => !o)} aria-haspopup="menu" aria-expanded={menuOpen}>
            ▾ {active || "name your stack…"}
          </button>
          {menuOpen && (
            <div className="dropdown" role="menu">
              {names.map(n => (
                <button key={n} onClick={() => pick(n)} role="menuitem" style={n === active ? { color: "#5CFE9D" } : undefined}>
                  {n} <span style={{ opacity: 0.55 }}>({(drafts[n]?.slugs ?? []).length})</span>
                </button>
              ))}
              <div style={{ borderTop: "1px solid rgba(255,255,255,0.15)", margin: "4px 0" }} />
              <input value={newName} onChange={e => setNewName(e.target.value)} placeholder="new stack name…" style={{ width: "100%" }}
                     onKeyDown={e => { if (e.key === "Enter" && newName.trim()) createNamed(newName); }} />
              <button className="go" onClick={() => createNamed(newName)} disabled={newName.trim().length === 0} style={{ width: "100%" }}>+ create</button>
            </div>
          )}
        </div>
        {hasName ? (
          <>
            <input value={claim} onChange={e => { setClaim(e.target.value); const c = loadClaims(userId); c[active] = e.target.value; saveClaims(userId, c); }} placeholder="claim — what this stack built (one line)" style={{ minWidth: 210 }} />
            <button className="go" onClick={save} disabled={busy || slugs.length === 0}>
              {busy ? "saving…" : `SAVE STACK (${slugs.length})`}
            </button>
          </>
        ) : (
          <span className="mono" style={{ opacity: 0.65, fontSize: "0.8rem" }}>drag a project card here — you'll name the stack on the first drop</span>
        )}
      </div>

      {/* naming flow (first drop / dropdown create) */}
      {naming !== null && (
        <div className="row" style={{ border: "1px solid rgba(92,254,157,0.4)", borderRadius: 10, padding: "8px 10px", marginTop: 8 }}>
          <span className="mono" style={{ fontSize: "0.8rem" }}>name this stack to drop <b>{naming}</b> in:</span>
          <input value={newName} onChange={e => setNewName(e.target.value)} placeholder="stack name…" onKeyDown={e => { if (e.key === "Enter" && newName.trim()) createNamed(`${newName}`); }} style={{ minWidth: 180 }} />
          <button className="go" onClick={() => createNamed(newName)} disabled={newName.trim().length === 0}>create + drop</button>
          <button onClick={() => { setNaming(null); setNewName(""); }} title="later">cancel</button>
        </div>
      )}

      {/* the mini carousel of radar slots — drag targets */}
      <div data-testid="stack-slots"
           onKeyDown={e => { if (e.key === "ArrowRight") { (e.currentTarget as HTMLElement).querySelector< HTMLElement>(".cf-cr-rail")?.scrollBy({ left: 200, behavior: "smooth" }); } if (e.key === "ArrowLeft") { (e.currentTarget as HTMLElement).querySelector<HTMLElement>(".cf-cr-rail")?.scrollBy({ left: -200, behavior: "smooth" }); } }}>
        <CarouselSlotRow onDrop={drop} label="my stack slots">
          {slots}
        </CarouselSlotRow>
      </div>
      {note && <p className="mono" style={{ margin: 0, fontSize: "0.75rem", opacity: 0.8, textAlign: "center" }}>{note}</p>}
    </div>
  );
}

/* The bar's own CarouselRow instance: the SAME component language (gutter
   arrows, snap, keyboard) wrapping droppable radar slots. Slots drop ONLY here
   (stopPropagation keeps the page-wide drag handlers out). */
function CarouselSlotRow({ children, onDrop, label }: { children: React.ReactNode; onDrop: (e: React.DragEvent) => void; label: string }) {
  const [over, setOver] = useState(false);
  const rail = useRef<HTMLDivElement>(null);
  const scroll = (dir: 1 | -1) => {
    const el = rail.current;
    if (!el) return;
    const first = el.querySelector(":scope > *") as HTMLElement | null;
    const gap = 10;
    const cardW = first ? first.getBoundingClientRect().width + gap : 170;
    const visible = Math.max(1, Math.floor((el.clientWidth + gap) / cardW));
    const left = el.scrollLeft + dir * visible * cardW;
    el.scrollTo({ left, behavior: "smooth" });
    setTimeout(() => { if (Math.abs(el.scrollLeft - left) > 4) el.scrollTo({ left, behavior: "instant" }); }, 350);
  };
  return (
    <div className="cf-cr" role="region" aria-label={label}>
      <div className="cf-cr-row">
        <button className="cf-cr-arrow" aria-label={`scroll ${label} backward`} onClick={() => scroll(-1)}>‹</button>
        <div className="cf-cr-rail cf-sbslot-rail" ref={rail}
             onDragOver={e => { e.preventDefault(); e.stopPropagation(); setOver(true); }}
             onDragLeave={e => { e.stopPropagation(); setOver(false); }}
             onDrop={e => { e.preventDefault(); e.stopPropagation(); setOver(false); onDrop(e); }}>
          {children}
        </div>
        <button className="cf-cr-arrow" aria-label={`scroll ${label} forward`} onClick={() => scroll(1)}>›</button>
      </div>
      <style>{SLOT_CSS(over)}</style>
    </div>
  );
}

const CSS_BLOCK = `
  .cf-sbbar input, .cf-sbbar button { font: inherit; }
  .cf-sbbar .row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; justify-content: center; margin: 4px 0; position: relative; }
  .cf-sbbar input { padding: 6px 10px; border-radius: 8px; border: 1px solid rgba(255,255,255,0.2); background: transparent; color: inherit; font-size: 0.82rem; }
  .cf-sbbar .relative button { padding: 6px 12px; border-radius: 8px; border: 1px solid rgba(255,255,255,0.2); background: transparent; color: inherit; cursor: pointer; font-size: 0.82rem; }
  .cf-sbbar .relative { position: relative; }
  .cf-sbbar .dropdown { position: absolute; bottom: calc(100% + 8px); left: 50%; transform: translateX(-50%); background: rgba(6,14,23,0.98); border: 1px solid rgba(255,255,255,0.2); border-radius: 10px; padding: 8px; min-width: 240px; max-height: 260px; overflow: auto; display: flex; flex-direction: column; gap: 4px; z-index: 70; }
  .cf-sbbar button.go { border-color: rgba(92,254,157,0.5) !important; color: #5CFE9D !important; }
  .cf-sbbar button.go:disabled { opacity: 0.5; cursor: default; }
  @media (max-width: 640px) { .cf-sbbar { width: 94vw; } }
`;

function SLOT_CSS(over: boolean) {
  return `
    .cf-sbslot-rail { gap: 10px !important; }
    .cf-sbslot { scroll-snap-align: start; flex: 0 0 calc(25% - 8px); min-width: 120px; height: 84px; border-radius: 12px; transition: transform .15s, border-color .15s, box-shadow .15s; }
    .cf-sbslot-empty { border: 1px dashed ${over ? "rgba(92,254,157,0.85)" : "rgba(255,255,255,0.25)"}; background: ${over ? "rgba(92,254,157,0.08)" : "transparent"}; display: flex; align-items: center; justify-content: center; font-size: 1.4rem; opacity: 0.55; pointer-events: auto; }
    .cf-sbslot-filled { border: 1px solid rgba(255,255,255,0.15); background: linear-gradient(180deg, rgba(255,255,255,0.06), rgba(255,255,255,0.02)); display: flex; align-items: center; gap: 6px; padding: 0 10px; overflow: hidden; animation: cf-cr-in .22s ease; }
    .cf-sbslot-filled .cf-sbslug { font-size: 0.74rem; opacity: 0.9; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .cf-sbslot-filled b { opacity: 0.7; cursor: pointer; font-weight: 400; }
    .cf-sbslot-filled b:hover { color: #5CFE9D; }
  `;
}
