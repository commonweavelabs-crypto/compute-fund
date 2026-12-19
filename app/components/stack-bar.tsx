"use client";

// ── the FLOATING STACK BAR v3 (12/18, Gui's refined law) ──
// 1. NAMELESS-FIRST: no name is ever pre-filled. The dropdown button reads
//    "name the stack" while the bin is nameless; after the user names it, the
//    button carries that name. A stale name never survives a fresh open.
// 2. ADD FREELY: chip clicks and drag-drops land in the current bin without a
//    name request. The ONLY moment a name is requested = SAVE, if the bin is
//    still nameless ("name the stack to save" prompt) — never before.
// 3. CLOSE (×) → a quiet bubble on the right edge whenever the bin holds
//    tools (named or not); click = reopen. Nothing auto-interrupts.
// 4. OWNERSHIP: everything is per-user (drafts keyed cf-stack-*<userId>); a
//    signed-out pick is HELD as a pending suggestion and offered after
//    sign-in, never auto-created.
// 5. SAVE: chime + "Your stack has been saved — view your stacks here" link,
//    then a fresh nameless bin. Identical re-save = "already in My stacks".

import { useEffect, useState, useCallback, useRef } from "react";
import Link from "next/link";
import CfCarousel from "../app/components/cf-carousel";
import { artThumb, artFor } from "../lib/art-map";

const EVENT_ADD = "cf-stack-add";
const EVENT_TOGGLE = "cf-stackbar";
const UNTITLED = "__untitled__"; // the nameless bin's internal key (never shown as a name)

type Draft = { slugs: string[]; dirty?: boolean; editOf?: string };
type Drafts = Record<string, Draft>;
interface MeInfo { user: { id: string; name?: string; username?: string } | null }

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

export default function StackBar() {
  const meRef = useRef<MeInfo["user"] | "loading">("loading");
  const [open, setOpen] = useState(false);
  const [me, setMe] = useState<MeInfo["user"] | "loading">("loading");
  const [drafts, setDrafts] = useState<Drafts>({});
  const [active, setActive] = useState(""); // "" = the nameless bin currently being filled
  const [claim, setClaim] = useState("");
  const [slugs, setSlugs] = useState<string[]>([]);
  const [menuOpen, setMenuOpen] = useState(false);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [newName, setNewName] = useState("");
  const nameRef = useRef<HTMLInputElement | null>(null);
  const [savedStamp, setSavedStamp] = useState(false); // a save just landed (feedback + My stacks button)
  const [namelessWarn, setNamelessWarn] = useState(false); // the SAVE button IS the warning until the bin is named
  const [mySaved, setMySaved] = useState<Array<{ id: string; slug: string; title: string; items: number }>>([]);
  const [twins, setTwins] = useState<{ n: number; by: string; title: string; slug: string } | null>(null);
  const [pendingPick, setPendingPick] = useState<string | null>(null);
  const unsetPending = () => { try { sessionStorage.removeItem("cf-pending-pick"); } catch { /* ignore */ } setPendingPick(null); };

  useEffect(() => { meRef.current = me; }, [me]);
  const refreshSession = useCallback(() => {
    return fetch("/api/account").then(r => r.json()).then((d: MeInfo) => {
      const u = d?.user ?? null;
      setMe(u);
      if (u) {
        const id = u.id;
        let d = loadDrafts(id);
        // STALE-NAME PURGE (Gui 12/18): a draft with no tools is noise; delete
        // it + its claim, so a fresh open can never inherit a dead name.
        const storedActive0 = localStorage.getItem(activeKey(id));
        for (const [k, v] of Object.entries(d)) {
          if (!(v?.slugs?.length ?? 0) && k !== storedActive0) {
            delete d[k];
            const c = loadClaims(id); delete c[k]; saveClaims(id, c);
          }
        }
        saveDrafts(id, d);
        setDrafts(d);
        // the active pointer survives only if it names a bin that still holds tools
        const a = localStorage.getItem(activeKey(id)) ?? "";
        if (!a || !d[a] || !(d[a].slugs?.length ?? 0)) localStorage.removeItem(activeKey(id));
        setSlugs(d[a]?.slugs ?? []); // resumable bins restore; a fresh start = none
        setClaim(d[a] ? loadClaims(id)[a] ?? "" : "");
        setActive(a);
        fetch("/api/stacks").then(r => r.json().catch(() => ({}))).then((j: { mine?: Array<{ id: string; slug: string; title: string; items: number }> }) => {
          if (j?.mine) setMySaved(j.mine);
        }).catch(() => { /* ignore */ });
      } else {
        setMySaved([]);
      }
      return u;
    }).catch(() => { setMe(null); return null; });
  }, []);

  useEffect(() => {
    // GUI 12/18 — the shared-stack social cue: as the bin's item set matches other
    // curators' exact playlists, surface it live (Instagram-reshare analog).
    if (slugs.length < 2) { setTwins(null); return; }
    const id = window.setTimeout(() => {
      fetch(`/api/stacks/twins?items=${encodeURIComponent(slugs.join(","))}`)
        .then(r => r.json().catch(() => ({})))
        .then((j: { twins?: number; first?: { by: string; title: string; slug: string } | null }) => {
          setTwins(j.twins && j.twins > 0 ? { n: j.twins, by: j.first?.by ?? "the first curator", title: j.first?.title ?? "", slug: j.first?.slug ?? "" } : null);
        })
        .catch(() => { /* silent */ });
    }, 500);
    return () => window.clearTimeout(id);
  }, [slugs]);

  useEffect(() => {
    void refreshSession();
    const toggle = () => setOpen(o => !o);
    const refresh = () => { setOpen(true); void refreshSession(); };
    const add = (e: Event) => {
      const detail = (e as CustomEvent<{ slug: string; name?: string }>).detail;
      if (!detail?.slug) return;
      setOpen(true);
      const u = meRef.current;
      if (!u || u === "loading") {
        // Signed out: hold the pick as a PENDING suggestion (never auto-created).
        try { sessionStorage.setItem("cf-pending-pick", JSON.stringify({ slug: detail.slug, name: detail.name ?? detail.slug })); } catch { /* ignore */ }
        setPendingPick(`${detail.name ?? detail.slug}`);
        void refreshSession();
        return;
      }
      const id = u.id;
      // Nameless-first law: adding ALWAYS lands in the current bin — the name
      // request waits for SAVE, never blocks the build.
      const d = loadDrafts(id);
      const stored = localStorage.getItem(activeKey(id)) || "";
      const name = stored && d[stored] ? stored : UNTITLED;
      const cur = d[name]?.slugs ?? [];
      // the chips TOGGLE: a slug the bin already holds = the "off" vote (remove)
      if (cur.includes(detail.slug)) {
        d[name] = { slugs: cur.filter(x => x !== detail.slug), dirty: true };
        saveDrafts(id, d);
        setDrafts(d); setActive(name); setSlugs(d[name].slugs);
        setNote("removed from the stack");
        try { localStorage.setItem(activeKey(id), name); } catch { /* ignore */ }
        return;
      }
      d[name] = { slugs: [...cur, detail.slug], dirty: true };
      saveDrafts(id, d);
      setDrafts(d);
      setActive(name);
      setSlugs(d[name].slugs);
      setSavedStamp(false);
      setNote("");
      try { localStorage.setItem(activeKey(id), name); } catch { /* ignore */ }
      dropSound();
      setSavedStamp(false);
    };
    const removePick = (e: Event) => {
      const detail = (e as CustomEvent<{ slug: string }>).detail;
      if (!detail?.slug) return;
      setSlugs(sl => {
        const next = sl.filter(x => x !== detail.slug);
        const u = meRef.current;
        if (u && u !== "loading") {
          setDrafts(d => { const x = { ...d, [active]: { slugs: next, dirty: true } }; saveDrafts(u.id, x); return x; });
        }
        return next;
      });
      setNote("");
    };
    const onSeed = (e: Event) => {
      const s = (e as CustomEvent<{ name: string; claim: string; slugs: string[] }>).detail;
      if (!s?.name) return;
      // Signed-out = the honest gate opens (never a silent ignore).
      const u = meRef.current;
      if (!u || u === "loading") { setOpen(true); return; }
      const id = u.id;
      const d = loadDrafts(id);
      if (!d[s.name] || !(d[s.name].dirty)) d[s.name] = { slugs: s.slugs ?? [] };
      saveDrafts(id, d);
      const c = loadClaims(id);
      c[s.name] = s.claim ?? c[s.name] ?? "";
      saveClaims(id, c);
      localStorage.setItem(activeKey(id), s.name);
      void refreshSession();
      setOpen(true);
    };
    window.addEventListener(EVENT_ADD, add as EventListener);
    window.addEventListener("cf-stack-remove", removePick as EventListener);
    window.addEventListener(EVENT_TOGGLE, toggle as EventListener);
    window.addEventListener(EVENT_TOGGLE + "-refresh", refresh as EventListener);
    window.addEventListener("cf-stack-seed", onSeed as EventListener);
    return () => {
      window.removeEventListener(EVENT_ADD, add as EventListener);
      window.removeEventListener("cf-stack-remove", removePick as EventListener);
      window.removeEventListener(EVENT_TOGGLE, toggle as EventListener);
      window.removeEventListener(EVENT_TOGGLE + "-refresh", refresh as EventListener);
      window.removeEventListener("cf-stack-seed", onSeed as EventListener);
    };
  }, []); // register once; handlers read meRef — NO me dep (an identity loop used to resync + purge every tick)

  // signed-in and holding an offered pick? surface it once
  useEffect(() => {
    if (!me) return;
    try {
      const raw = sessionStorage.getItem("cf-pending-pick");
      if (raw) setPendingPick(JSON.parse(raw).name ?? JSON.parse(raw).slug);
      else setPendingPick(null);
    } catch { /* ignore */ }
  }, [me]);

  // ── sounds ──
  let dropAudio: HTMLAudioElement | null = null;
  const dropSound = () => {
    try {
      dropAudio ??= new Audio("/sfx/stack-drop.mp3");
      dropAudio.volume = 0.5;
      dropAudio.currentTime = 0;
      dropAudio.play().catch(() => { /* silent-safe */ });
    } catch { /* silent */ }
  };
  let warnAudio: HTMLAudioElement | null = null;
  const warnSound = () => {
    try {
      warnAudio ??= new Audio("/sfx/stack-warn.mp3");
      warnAudio.currentTime = 0;
      warnAudio.play().catch(() => { /* silent-safe */ });
    } catch { /* silent */ }
  };
  let saveAudio: HTMLAudioElement | null = null;
  const saveSound = () => {
    try {
      saveAudio ??= new Audio("/sfx/stack-save.mp3");
      saveAudio.volume = 0.5;
      saveAudio.currentTime = 0;
      saveAudio.play().catch(() => { /* silent-safe */ });
    } catch { /* silent */ }
  };

  if (!open) {
    // The quiet bubble: the bin holds tools (named or the nameless session bin).
    const count = ((me && me !== "loading" ? loadDrafts(me.id) : ({} as Drafts)) &&
      Object.values(me && me !== "loading" ? loadDrafts(me.id) : {}).reduce((n: number, x) => n + (x.slugs?.length ?? 0), 0)) || slugs.length;
    if (!(count > 0) && !pendingPick) return null;
    return <button onClick={() => setOpen(true)} aria-label={`open my stack bar, ${count} tools waiting`}
      title="my stack — click to keep curating"
      style={{ position: "fixed", right: 12, bottom: 12, zIndex: 60, width: 44, height: 44, borderRadius: "50%", border: "1px solid rgba(92,254,157,0.5)", background: "rgba(6,14,23,0.92)", color: "#5CFE9D", cursor: "pointer", fontSize: "1.05rem", boxShadow: "0 6px 18px rgba(0,0,0,0.5)" }}>
      ▚{count > 0 && <span style={{ position: "absolute", top: -6, right: -6, background: "#5CFE9D", color: "#060E17", borderRadius: 999, fontSize: "0.68rem", padding: "1px 6px", fontWeight: 700 }}>{count}</span>}
    </button>;
  }

  // ── signed-out: the honest gate ──
  if (!me) {
    return (
      <div className="cf-sbbar" style={{ position: "fixed", left: "50%", transform: "translateX(-50%)", bottom: 14, zIndex: 60, background: "rgba(6,14,23,0.96)", border: "1px solid rgba(255,255,255,0.18)", borderRadius: 14, boxShadow: "0 10px 40px rgba(0,0,0,0.6)", padding: "14px 18px", width: "min(92vw, 480px)", textAlign: "center" }}>
        <style>{CSS_BLOCK}</style>
        <button aria-label="close my stack bar" onClick={() => setOpen(false)} style={{ position: "absolute", top: 8, right: 10, background: "transparent", border: "none", color: "inherit", cursor: "pointer", opacity: 0.7, fontSize: "0.9rem" }}>×</button>
        <p style={{ margin: "0 0 4px", fontWeight: 700 }}>Before you build — connect your GitHub.</p>
        <p style={{ margin: "0 6px 10px", opacity: 0.75, fontSize: "0.86rem", lineHeight: 1.5 }}>
          Stacks belong to their curator:{pendingPick ? <> your pick (<b>{pendingPick}</b>) is waiting</> : null}{pendingPick ? " and " : "sign in so your playlists are yours alone — "}
          nothing assembled anonymously carries into any account.
        </p>
        <a href={`/login?next=${encodeURIComponent(location.pathname)}`} className="mono"
           style={{ display: "inline-block", padding: "9px 16px", borderRadius: 10, background: "#5CFE9D", color: "#060E17", textDecoration: "none", fontWeight: 700 }}>
          Sign in with GitHub
        </a>
        <div style={{ marginTop: 8 }}>
          <button onClick={() => setOpen(false)} style={{ background: "transparent", border: "none", color: "inherit", opacity: 0.6, cursor: "pointer", fontSize: "0.8rem" }}>later — keep browsing</button>
        </div>
      </div>
    );
  }
  if (me === "loading") return null;

  const userId = me.id;
  const hasName = active !== "" && active !== UNTITLED; // a real bin name
  const isUntitledBin = active === UNTITLED;
  const selectorLabel = hasName ? `▾ ${active}` : "▾ name the stack";
  const pick = (n: string) => {
    setActive(n);
    localStorage.setItem(activeKey(userId), n);
    setSlugs((loadDrafts(userId)[n] ?? { slugs: [] }).slugs);
    setClaim(loadClaims(userId)[n] ?? "");
    setMenuOpen(false);
    setSavedStamp(false);
    setNote("");
  };
  const untitled = (d: Drafts) => (d[UNTITLED] ?? { slugs: [] });
  const drop = (e: React.DragEvent) => {
    e.preventDefault();
    const slug = slugFromDrag(e);
    if (!slug) return;
    if (slugs.includes(slug)) { setNote("already in the stack"); return; }
    setSlugs(s => { const x = [...s, slug]; setDrafts(d => { const y = { ...d, [hasName ? active : UNTITLED]: { slugs: x, dirty: true } }; saveDrafts(userId, y); return y; }); dropSound(); return x; });
    setNote("");
  };
  const removeSlug = (slug: string) => {
    setSlugs(s => {
      const next = s.filter(x => x !== slug);
      const key = hasName ? active : UNTITLED;
      setDrafts(d => { const x = { ...d, [key]: { slugs: next, dirty: true } }; saveDrafts(userId, x); return x; });
      return next;
    });
  };
  const save = async () => {
    if (busy) return;
    if (!hasName) {
      // the WARNING lives on the button itself: green -> the platform's light
      // yellow, label flips, the wrong-buzzer plays on EVERY press until named
      setNamelessWarn(true);
      warnSound();
      setNote("name the stack to save");
      return;
    }
    setNamelessWarn(false);
    if (slugs.length === 0) return;
    setBusy(true); setNote("");
    const r = await fetch("/api/stacks", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: active, claim: claim || `tools assembled while browsing — ${active}`, items: slugs }) })
      .then(x => x.json().catch(() => ({})));
    setBusy(false);
    if (r.ok) {
      saveSound();
      const wasEdit = (loadDrafts(userId)[active] as Draft | undefined)?.editOf;
      setNote(r.alreadySaved ? "Already in your stack list ✓ — nothing changed"
        : ""); // the feedback row below carries the single message
      const claims = loadClaims(userId); delete claims[active]; saveClaims(userId, claims);
      setDrafts(d => { const { [active]: _drop, ...rest } = d; saveDrafts(userId, rest as Drafts); return rest as Drafts; });
      setSlugs([]);
      setClaim("");
      // a fresh start: back to the nameless bin, the selector reads "name the stack"
      setActive("");
      localStorage.removeItem(activeKey(userId));
      setSavedStamp(true);
    } else {
      setNote(r.error ?? "Failed.");
    }
  };
  const editSaved = (s: { id: string; slug: string; title: string }) => {
    fetch(`/api/stacks/${s.id}`).then(r => r.json()).then((j: { items?: Array<{ slug: string }> }) => {
      const items = (j.items ?? []).map(x => x.slug);
      const d = loadDrafts(userId);
      const cur = d[s.title];
      if (cur?.dirty) { setDrafts(d); setSlugs(cur.slugs); } // keep the user's unsaved edits
      else { const x = { ...d, [s.title]: { slugs: items, editOf: s.id } }; saveDrafts(userId, x); setDrafts(x); setSlugs(items); }
      setActive(s.title);
      localStorage.setItem(activeKey(userId), s.title);
      setClaim(loadClaims(userId)[s.title] ?? "");
      setMenuOpen(false);
      setSavedStamp(false);
      setNote(cur?.dirty ? "your unsaved edits were kept" : `editing "${s.title}" — add or drop tools, then SAVE STACK`);
    }).catch(() => { setNote("could not load that stack"); });
  };
  const createNamed = (name: string, thenSave = false) => {
    const chosen = name.trim().slice(0, 60);
    if (!chosen) { setNote("name the stack first"); return; }
    let n = chosen, i = 2;
    while (drafts[n] && n !== chosen) n = `${chosen} ${i++}`;
    const d = loadDrafts(userId);
    // the nameless bin's tools ride into the new name (a rename, not a fresh empty bin)
    d[n] = { slugs: [...new Set([...(slugs ?? []), ...((d[n] ?? { slugs: [] }).slugs)])], dirty: true };
    if (d[UNTITLED] && n !== UNTITLED) delete d[UNTITLED];
    saveDrafts(userId, d);
    const claims = loadClaims(userId);
    claims[n] = claim;
    saveClaims(userId, claims);
    setDrafts(d);
    setActive(n);
    localStorage.setItem(activeKey(userId), n);
    setNewName("");
    setMenuOpen(false);
    setSavedStamp(false);
    setNamelessWarn(false); // named: the button reverts to green SAVE STACK
    setNote("");
    if (thenSave) { void save(); }
  };

  // the selector + slots + save row
  const saveLabel = busy ? "saving…" : (namelessWarn ? "name the stack to save" : `SAVE STACK (${slugs.length})`); // the button IS the warning
  const slots: React.ReactNode[] = slugs.map(s => (
    <div key={s} className="cf-sbslot cf-sbslot-filled" title={s}>
      <b onClick={() => removeSlug(s)} title="remove" style={{ position: "absolute", top: 2, right: 6 }}>×</b>
      <img src={artThumb(artFor(s))} alt="" width={640} height={360}
           style={{ width: "100%", height: 78, objectFit: "cover", display: "block", borderRadius: 6 }} />
      <span className="mono" style={{ fontSize: "0.72rem", opacity: 0.92, textAlign: "center", width: "100%", padding: "0 4px", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{s}</span>
    </div>
  ));
  while (slots.length < 4) slots.push(<div key={`slot${slots.length}`} className="cf-sbslot cf-sbslot-empty" aria-hidden="true">+</div>);
  if (slots.length >= 4) slots.push(<div key="slotAdd" className="cf-sbslot cf-sbslot-empty" aria-hidden="true">+</div>);

  return (
    <div
      className="cf-sbbar"
      data-testid="stack-bar"
      style={{
        position: "fixed", left: "50%", transform: "translateX(-50%)", bottom: 14,
        width: "min(94vw, 860px)",
        background: "rgba(6,14,23,0.96)", border: "1px solid rgba(255,255,255,0.18)",
        borderRadius: 14, boxShadow: "0 10px 40px rgba(0,0,0,0.6)",
        padding: "10px 12px", zIndex: 60,
      }}
      role="region" aria-label="my stack bar"
    >
      <style>{CSS_BLOCK}</style>
      <div className="row" style={{ justifyContent: "space-between", paddingRight: 22 }}>
        <span className="mono" style={{ fontSize: "0.8rem", letterSpacing: "0.08em", textTransform: "uppercase", color: "#5CFE9D" }}>stack builder</span>
      </div>
      <button aria-label="close my stack bar (your stack is kept)" onClick={() => { try { localStorage.setItem(`cf-sbbar-was-open-${userId}`, slugs.length ? "1" : ""); } catch { /* ignore */ } setOpen(false); unsetPending(); }}
        style={{ position: "absolute", top: 8, right: 10, background: "transparent", border: "none", color: "inherit", cursor: "pointer", opacity: 0.7, fontSize: "1rem" }}>×</button>

      {/* selector row: the dropdown button is "name the stack" while nameless */}
      <div className="row" style={{ paddingRight: 22 }}>
        <div className="relative">
          <button onClick={() => setMenuOpen((o: boolean) => !o)} aria-haspopup="menu" aria-expanded={menuOpen}
                  className="mono" style={hasName ? undefined : { color: "#5CFE9D", borderColor: "rgba(92,254,157,0.6)" }}>
            {selectorLabel}
          </button>
          {menuOpen && (
            <div className="dropdown" role="menu" data-testid="stack-dropdown">
              {namesOf(drafts).length > 0 && <p className="mono" style={{ margin: "0 0 2px", fontSize: "0.68rem", opacity: 0.55 }}>in progress</p>}
              {namesOf(drafts).map(n => (
                <button key={n} onClick={() => pick(n)} role="menuitem" style={n === active ? { color: "#5CFE9D" } : undefined}>
                  {n === UNTITLED ? "untitled bin" : n} <span style={{ opacity: 0.55 }}>({(drafts[n]?.slugs ?? []).length})</span>
                </button>
              ))}
              {mySaved.length > 0 && (
                <>
                  <p className="mono" style={{ margin: "6px 0 2px", fontSize: "0.68rem", opacity: 0.55 }}>your saved stacks</p>
                  {mySaved.slice(0, 8).map(s => (
                    <button key={s.id} onClick={() => editSaved(s)} role="menuitem">
                      {s.title} <span style={{ opacity: 0.55 }}>({s.items} saved)</span>
                    </button>
                  ))}
                  {mySaved.length > 8 && (
                    <a href="/account/stacks" role="menuitem" style={{ fontSize: "0.78rem", opacity: 0.7 }}>…{mySaved.length - 8} more — view all my stacks</a>
                  )}
                </>
              )}
              <a href="/account/stacks" role="menuitem" className="mono" style={{ fontSize: "0.78rem", opacity: 0.8, marginTop: 4 }}>view all my stacks →</a>
              <div style={{ borderTop: "1px solid rgba(255,255,255,0.15)", margin: "4px 0" }} />
              <input ref={nameRef} autoFocus={menuOpen && !hasName} value={newName} onChange={e => setNewName(e.target.value)} placeholder="name the stack…" style={{ width: "100%" }}
                     onKeyDown={e => { if (e.key === "Enter" && (newName.trim().length >= 2 || (nameRef.current?.value.trim().length ?? 0) >= 2)) createNamed(nameRef.current?.value ?? newName); }} />
              <button className="go" onClick={() => createNamed(nameRef.current?.value ?? newName)} style={{ width: "100%" }}>+ create</button>
            </div>
          )}
        </div>
        <button onClick={save} disabled={busy || (!hasName && slugs.length === 0)}
          className={namelessWarn ? "" : "go"}
          style={namelessWarn
            ? { padding: "6px 12px", borderRadius: 8, border: "1px solid #ffc95c", background: "#ffc95c", color: "#060E17", fontWeight: 700, cursor: busy ? "wait" : "pointer", fontSize: "0.82rem" }
            : undefined}>
          {saveLabel}
        </button>
      </div>


      {/* the claim (optional): what this stack does / what it built — one line */}
      <div className="row" style={{ paddingRight: 22 }}>
        <input
          value={claim}
          onChange={e => setClaim(e.target.value)}
          onBlur={() => { if (hasName) { const c = loadClaims(userId); c[active] = claim; saveClaims(userId, c); } }}
          placeholder="claim — one line: what this stack does (optional)"
          style={{ width: "100%", fontSize: "0.8rem" }} aria-label="stack claim" />
      </div>

      {/* the mini carousel of radar slots — THE CfCarousel module, droppable */}
      <CfCarousel label="my stack slots" railProps={{
        "data-testid": "stack-slots",
        onDragOver: (e: React.DragEvent) => { e.preventDefault(); e.stopPropagation(); },
        onDragLeave: (e: React.DragEvent) => { e.stopPropagation(); },
        onDrop: (e: React.DragEvent) => { e.preventDefault(); e.stopPropagation(); drop(e); },
      }}>
        {slots}
      </CfCarousel>
      {savedStamp && (
        <div style={{ display: "flex", gap: 12, alignItems: "center", justifyContent: "center", flexWrap: "wrap", marginTop: 6 }}>
          <span className="mono" style={{ fontSize: "0.78rem", color: "#5CFE9D" }}>✓ Your stack has been successfully saved to your stack list</span>
          <span className="mono" style={{ fontSize: "0.78rem", opacity: 0.8 }}>view your stacks here:</span>
          <a href="/account/stacks" className="mono" style={{ padding: "6px 12px", borderRadius: 8, background: "#5CFE9D", color: "#060E17", textDecoration: "none", fontWeight: 700, fontSize: "0.78rem" }}>
            My stacks →
          </a>
        </div>
      )}
      {twins && (
        <p className="mono" data-testid="stack-twins" style={{ margin: 0, fontSize: "0.74rem", textAlign: "center" }}>
          <span style={{ color: "#5CFE9D" }}>⧉ {twins.n} other curator{twins.n === 1 ? "" : "s"} {twins.n === 1 ? "runs" : "run"} this exact stack</span>
          {" · first named "}
          <Link href={`/stack/${twins.slug}`} style={{ color: "#5CFE9D" }}>“{twins.title}”</Link>
          {" by "}
          <span style={{ opacity: 0.85 }}>{twins.by}</span>
        </p>
      )}
      {note && <p className="mono" style={{ margin: 0, fontSize: "0.75rem", opacity: 0.8, textAlign: "center" }}>{note}</p>}
    </div>
  );
}

function namesOf(d: Drafts) { return Object.keys(d).filter(k => k !== UNTITLED).sort(); }
function slugFromDrag(e: { dataTransfer: DataTransfer | null }): string {
  const dt = e.dataTransfer;
  if (!dt) return "";
  return dt.getData("text/cf-slug") || dt.getData("text/plain") || "";
}

const CSS_BLOCK = `
  .cf-sbbar input, .cf-sbbar button { font: inherit; }
  .cf-sbbar .row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; justify-content: center; margin: 4px 0; position: relative; }
  .cf-sbbar input { padding: 6px 10px; border-radius: 8px; border: 1px solid rgba(255,255,255,0.2); background: transparent; color: inherit; font-size: 0.82rem; }
  .cf-sbbar .relative button { padding: 6px 12px; border-radius: 8px; border: 1px solid rgba(255,255,255,0.2); background: transparent; color: inherit; cursor: pointer; font-size: 0.82rem; }
  .cf-sbbar .relative { position: relative; }
  .cf-sbbar .dropdown { position: absolute; bottom: calc(100% + 8px); left: 50%; transform: translateX(-50%); background: rgba(6,14,23,0.98); border: 1px solid rgba(255,255,255,0.2); border-radius: 10px; padding: 8px; min-width: 240px; max-height: 248px; overflow: auto; display: flex; flex-direction: column; gap: 4px; z-index: 70; }
  .cf-sbbar button.go { border: 1px solid #5CFE9D !important; color: #060E17 !important; background: #5CFE9D !important; font-weight: 700 !important; }
  .cf-sbbar button.go:disabled { opacity: 0.5; cursor: default; }
  .cf-sbslot-rail { gap: 10px !important; }
  .cf-sbslot { scroll-snap-align: start; flex: 0 0 calc(33.33% - 8px); min-width: 150px; height: 128px; border-radius: 12px; transition: transform .15s, border-color .15s, box-shadow .15s; position: relative; }
  .cf-sbslot-empty { border: 1px dashed rgba(255,255,255,0.25); background: transparent; display: flex; align-items: center; justify-content: center; font-size: 1.6rem; opacity: 0.55; }
  .cf-sbslot-filled { border: 1px solid rgba(255,255,255,0.15); background: linear-gradient(180deg, rgba(255,255,255,0.06), rgba(255,255,255,0.02)); display: flex; flex-direction: column; gap: 5px; padding: 7px; overflow: hidden; animation: cf-cc-in .22s ease; }
  .cf-sbslot-filled b { position: absolute; top: 2px; right: 6px; opacity: 0.8; cursor: pointer; font-weight: 400; background: rgba(6,14,23,0.6); border-radius: 999px; padding: 1px 5px; }
  .cf-sbslot-filled b:hover { color: #5CFE9D; }
  @media (max-width: 640px) { .cf-sbbar { width: 94vw; } }
`;
