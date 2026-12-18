"use client";
// /stack/[slug] view - items, stone placement (weight = provable stake), families.
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";

type Item = { slug: string; pos: number };
type Stone = { user_id: string; note: string | null; weight: number; at: string };
type Stack = { id: string; slug: string; title: string; claim: string; owner_id: string };
type Family = { stackId: string; family: string; overlap: number };
type Data = { stack: Stack; items: Item[]; stones: Record<string, Stone[]>; families: Family[]; matches: number; notes: Array<{ user_id: string; body: string; at: string }>; error?: string };

export default function StackView({ slug }: { slug: string }) {
  const [data, setData] = useState<Data | null>(null);
  const [err, setErr] = useState("");
  const [signedIn, setSignedIn] = useState(false);
  const [note, setNote] = useState<Record<string, string>>({});
  const [flash, setFlash] = useState<Record<string, string>>({});
  const [matches, setMatches] = useState(0);
  const [notes, setNotes] = useState<Array<{ user_id: string; body: string; at: string }>>([]);
  const [comment, setComment] = useState("");
  const [swapping, setSwapping] = useState<string | null>(null);
  const [swapSearch, setSwapSearch] = useState("");
  const [matchMsg, setMatchMsg] = useState("");
  const [noteErr, setNoteErr] = useState("");

  const load = useCallback(() => {
    fetch(`/api/stacks/${slug}`).then(r => r.json()).then(d => {
      if (d.error) { setErr(d.error); setData(null); return; }
      setData(d as Data);
      if (d.matches !== undefined) setMatches(d.matches);
      if (d.notes) setNotes(d.notes);
    }).catch(() => { setErr("stack ledger unreachable - try again."); setData(null); });
    fetch("/api/stacks").then(r => r.json()).then(d => setSignedIn(!!d.signedIn)).catch(() => {});
  }, [slug]);
  useEffect(load, [load]);

  async function runMatch() {
    const r = await fetch(`/api/stacks/${slug}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action: "match" }) });
    const d = await r.json().catch(() => ({}));
    if (d.ok) setMatches(d.matches); else setMatchMsg(d.error ?? "match failed - try again.");
  }
  async function runVariant(swapOut: string, swapIn: string) {
    if (!swapIn) return;
    const r2 = await fetch(`/api/stacks/${slug}`, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "variant", slug: swapOut, swap_in: swapIn }) });
    const d = await r2.json().catch(() => ({}));
    if (d.slug) window.location.href = `/stack/${d.slug}`; else setFlash(f => ({ ...f, [swapOut]: d.error ?? "refinement failed" }));
  }
  async function postNote() {
    const r = await fetch(`/api/stacks/${slug}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action: "note", note: comment }) });
    const d = await r.json().catch(() => ({}));
    if (d.ok) { setComment(""); setNoteErr(""); load(); } else setNoteErr(d.error ?? "note failed - try again.");
  }
  const [fundPool, setFundPool] = useState<Array<{ slug: string; weight: number }> | null>(null);
  async function act(action: string, itemSlug?: string) {
    const r = await fetch(`/api/stacks/${slug}`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, slug: itemSlug, note: note[itemSlug ?? ""] }),
    });
    const d = await r.json().catch(() => ({}));
    if (d.weight !== undefined) setFlash(f => ({ ...f, [itemSlug ?? ""]: `stone placed · weight ${d.weight}` }));
    else setFlash(f => ({ ...f, [itemSlug ?? ""]: d.error ?? "stone failed - try again." }));
    if (d.ok) load();
  }

  if (err) return <main className="wrap"><p className="onedim">{err}</p></main>;
  if (!data) return <main className="wrap"><p className="onedim">loading…</p></main>;
  return (
    <main className="wrap" style={{ maxWidth: 760 }}>
      <section style={{ padding: "26px 0 40px" }}>
        <h1 style={{ fontSize: "clamp(1.6rem, 4vw, 2.2rem)", margin: "0 0 6px", letterSpacing: "-0.02em" }}>{data.stack.title}</h1>
        <p className="mono" style={{ opacity: 0.7, margin: "0 0 4px", fontSize: "0.9rem" }}>claim: what this stack BUILT</p>
        <p style={{ opacity: 0.85, lineHeight: 1.6, marginTop: 6 }}>{data.stack.claim}</p>
        <div style={{ display: "flex", gap: 10, alignItems: "center", marginTop: 10, flexWrap: "wrap" }}>
          {signedIn ? (
            <button onClick={runMatch} title="I ran this stack - stones on every item"
              className="mono"
              style={{ padding: "8px 14px", borderRadius: 12, cursor: "pointer", border: "1px solid rgba(92,254,157,0.5)", background: "rgba(92,254,157,0.12)", color: "#5CFE9D" }}>
              I ran this stack ▣ ({matches})
            </button>
          ) : (
            <Link href="/login" className="mono"
              style={{ padding: "8px 14px", borderRadius: 12, border: "1px solid rgba(255,255,255,0.16)", background: "transparent", color: "inherit", textDecoration: "none" }}>
              sign in to match ▣ ({matches})
            </Link>
          )}
          <span className="mono" style={{ opacity: 0.6, fontSize: "0.8rem" }}>matching places stones on every item (weighted or light)</span>
          {matchMsg && <span style={{ color: "#ff6b57", fontSize: "0.85rem" }}>{matchMsg}</span>}
        </div>

        <h2 style={{ fontSize: "1.05rem", margin: "28px 0 10px" }}>The input - tools in this stack</h2>
        {data.items.length === 0 ? (
          <p style={{ opacity: 0.65 }}>Empty stack - an honest empty.</p>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            {data.items.map(it => {
              const stones = data.stones[it.slug] ?? [];
              const total = stones.reduce((a, s) => a + s.weight, 0);
              return (
                <div key={it.slug} style={{ border: "1px solid rgba(255,255,255,0.12)", borderRadius: 12, padding: "14px 18px" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "flex-start" }}>
                    <div>
                      <Link href={`/project/${it.slug}`} style={{ color: "inherit", textDecoration: "none" }}>
                        <strong style={{ fontSize: "1rem" }}>{it.slug}</strong>
                      </Link>
                      <div className="mono" style={{ opacity: 0.6, fontSize: "0.8rem", marginTop: 2 }}>
                        {stones.length} stone{stones.length === 1 ? "" : "s"} | combined weight {total}$
                      </div>
                    </div>
                    <button onClick={() => act("stone", it.slug)} title="Place your stone - its weight is what you funded on this project"
                      className="mono"
                      style={{ padding: "7px 14px", borderRadius: 12, cursor: "pointer", whiteSpace: "nowrap", border: "1px solid rgba(92,254,157,0.5)", background: "transparent", color: "#5CFE9D" }}>
                      place stone
                    </button>
                  </div>
                  {flash[it.slug] && <p className="mono" style={{ opacity: 0.75, fontSize: "0.8rem", margin: "6px 0 0" }}>{flash[it.slug]}</p>}
                  <input value={note[it.slug] ?? ""} onChange={e => setNote(n => ({ ...n, [it.slug]: e.target.value }))}
                    placeholder="note on your stone (optional)"
                    style={{ width: "100%", marginTop: 8, padding: "8px 10px", borderRadius: 12, border: "1px solid rgba(255,255,255,0.14)", background: "transparent", color: "inherit", fontSize: "0.85rem" }} />
                  {stones.length > 0 && (
                    <div className="mono" style={{ opacity: 0.7, fontSize: "0.8rem", marginTop: 8, display: "flex", flexDirection: "column", gap: 3 }}>
                      {stones.map((s, i) => (<div key={i}>stone by {s.user_id.slice(0, 10)}... weight {s.weight}{s.note ? ` - ${s.note}` : ""}</div>))}
                    </div>
                  )}
                  {signedIn && (
                    <div style={{ marginTop: 8, display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                      <span className="mono" style={{ opacity: 0.6, fontSize: "0.78rem" }}>refine:</span>
                      <button title="Suggest my replacement for this tool - forks your variant stack"
                        onClick={() => { setSwapping(swapping === it.slug ? null : it.slug); setSwapSearch(""); }}
                        style={{ padding: "4px 10px", borderRadius: 12, cursor: "pointer", border: "1px solid rgba(255,255,255,0.2)", background: "transparent", color: "inherit", fontSize: "0.8rem" }}>
                        I get better results with another tool
                      </button>
                      {swapping === it.slug && (
                        <>
                          <input value={swapSearch} onChange={e => { setSwapSearch(e.target.value); if (signedIn) fetch("/api/stacks/my-funded?like=" + encodeURIComponent(e.target.value)).then(r => r.json()).then(d => setFundPool(d.funded ?? [])).catch(() => setFundPool([])); }} placeholder="search the projects you funded..." style={{ padding: "6px 10px", borderRadius: 12, border: "1px solid rgba(255,255,255,0.16)", background: "transparent", color: "inherit", fontSize: "0.82rem", minWidth: 220 }} />
                          {(fundPool ?? []).map(c => (
                            <button key={c.slug} onClick={() => runVariant(it.slug, c.slug)}
                              title={`fork the stack with ${c.slug} in place of ${it.slug} (weight ${c.weight})`}
                              style={{ padding: "4px 10px", borderRadius: 12, cursor: "pointer", border: "1px solid rgba(255,255,255,0.2)", background: "transparent", color: "inherit", fontSize: "0.8rem" }}>
                              {c.slug} ▣{c.weight}
                            </button>
                          ))}
                          {fundPool && fundPool.length === 0 && <span className="mono" style={{ opacity: 0.6, fontSize: "0.78rem" }}>nothing funded matches - place your stone instead (light stone = weight 0)</span>}
                        </>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}

        <h2 style={{ fontSize: "1.05rem", margin: "28px 0 10px" }}>Why this stack works (the record)</h2>
        <div style={{ display: "flex", gap: 10, marginBottom: 10 }}>
          <input value={comment} onChange={e => setComment(e.target.value)} placeholder="why does this stack work together? what breaks? what would you swap?" style={{ flex: 1, padding: "9px 12px", borderRadius: 12, border: "1px solid rgba(255,255,255,0.16)", background: "transparent", color: "inherit", fontSize: "0.88rem" }} />
          <button onClick={postNote} disabled={!signedIn || comment.trim().length < 3} className="mono" style={{ padding: "9px 16px", borderRadius: 12, cursor: signedIn && comment.trim().length >= 3 ? "pointer" : "not-allowed", opacity: signedIn && comment.trim().length >= 3 ? 1 : 0.5, border: "1px solid rgba(255,255,255,0.16)", background: "transparent", color: "inherit" }}>add</button>
        </div>
        {noteErr && <p style={{ color: "#ff6b57", fontSize: "0.85rem", margin: "0 0 8px" }}>{noteErr}</p>}
        {(notes ?? []).map((n, i) => (
          <div key={i} style={{ borderLeft: "3px solid rgba(255,255,255,0.18)", paddingLeft: 12, marginBottom: 8 }}>
            <div style={{ fontSize: "0.92rem" }}>{n.body}</div>
            <div className="mono" style={{ opacity: 0.55, fontSize: "0.78rem" }}>{n.at} - {n.user_id.slice(0, 10)}...</div>
          </div>
        ))}
        {(notes ?? []).length === 0 && <p style={{ opacity: 0.6, fontSize: "0.85rem" }}>No reasoning recorded yet - the summaries built from these will power stack search.</p>}

        <h2 style={{ fontSize: "1.05rem", margin: "28px 0 10px" }}>Families</h2>
        {(data.families ?? []).length === 0 ? (
          <p style={{ opacity: 0.65, lineHeight: 1.6 }}>
            No overlapping stacks yet - when others publish a stack sharing most of these items,
            a family forms here: who ran the same stack, the median stone per project, and the piece you are missing.
          </p>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {(data.families ?? []).map((f: Family, i: number) => (
              <div key={i} style={{ border: "1px solid rgba(255,255,255,0.12)", borderRadius: 12, padding: "10px 14px" }}>
                Family <span className="mono">{f.family}</span> - {f.overlap}% item overlap with another published stack.
              </div>
            ))}
          </div>
        )}

        <div style={{ display: "flex", gap: 16, marginTop: 22, flexWrap: "wrap", fontSize: "0.9rem" }}>
          <Link href="/stacks" style={{ color: "inherit", textDecoration: "underline" }}>all stacks</Link>
        </div>
      </section>
    </main>
  );
}
