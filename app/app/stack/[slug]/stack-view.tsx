"use client";
// /stack/[slug] view - items, stone placement (weight = provable stake), families.
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";

type Item = { slug: string; pos: number };
type Stone = { user_id: string; note: string | null; weight: number; at: string };
type Stack = { id: string; slug: string; title: string; claim: string; owner_id: string };
type Family = { stackId: string; family: string; overlap: number };
type Data = { stack: Stack; items: Item[]; stones: Record<string, Stone[]>; families: Family[]; error?: string };

export default function StackView({ slug }: { slug: string }) {
  const [data, setData] = useState<Data | null>(null);
  const [err, setErr] = useState("");
  const [signedIn, setSignedIn] = useState(false);
  const [note, setNote] = useState<Record<string, string>>({});
  const [flash, setFlash] = useState<Record<string, string>>({});

  const load = useCallback(() => {
    fetch(`/api/stacks/${slug}`).then(r => r.json()).then(d => {
      if (d.error) { setErr(d.error); setData(null); return; }
      setData(d as Data);
    });
    fetch("/api/stacks").then(r => r.json()).then(d => setSignedIn(!!d.signedIn)).catch(() => {});
  }, [slug]);
  useEffect(load, [load]);

  async function act(action: string, itemSlug?: string) {
    const r = await fetch(`/api/stacks/${slug}`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, slug: itemSlug, note: note[itemSlug ?? ""] }),
    });
    const d = await r.json().catch(() => ({}));
    if (d.weight !== undefined) setFlash(f => ({ ...f, [itemSlug ?? ""]: `stone placed · weight ${d.weight}` }));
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
                      style={{ padding: "7px 14px", borderRadius: 8, cursor: "pointer", whiteSpace: "nowrap" }}>
                      place stone
                    </button>
                  </div>
                  {flash[it.slug] && <p className="mono" style={{ opacity: 0.75, fontSize: "0.8rem", margin: "6px 0 0" }}>{flash[it.slug]}</p>}
                  <input value={note[it.slug] ?? ""} onChange={e => setNote(n => ({ ...n, [it.slug]: e.target.value }))}
                    placeholder="note on your stone (optional)"
                    style={{ width: "100%", marginTop: 8, padding: "8px 10px", borderRadius: 8, border: "1px solid rgba(255,255,255,0.14)", background: "transparent", color: "inherit", fontSize: "0.85rem" }} />
                  {stones.length > 0 && (
                    <div className="mono" style={{ opacity: 0.7, fontSize: "0.8rem", marginTop: 8, display: "flex", flexDirection: "column", gap: 3 }}>
                      {stones.map((s, i) => (<div key={i}>stone by {s.user_id.slice(0, 10)}... weight {s.weight}{s.note ? ` - ${s.note}` : ""}</div>))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}

        <h2 style={{ fontSize: "1.05rem", margin: "28px 0 10px" }}>Families</h2>
        {(data.families ?? []).length === 0 ? (
          <p style={{ opacity: 0.65, lineHeight: 1.6 }}>
            No overlapping stacks yet - when others publish a stack sharing most of these items,
            a family forms here: who ran the same stack, the median stone per project, and the piece you are missing.
          </p>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {(data.families ?? []).map((f: Family, i: number) => (
              <div key={i} style={{ border: "1px solid rgba(255,255,255,0.12)", borderRadius: 10, padding: "10px 14px" }}>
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
