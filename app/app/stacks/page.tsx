"use client";
// /stacks - browse + build your stacks (the playlist of provenance).
import { useEffect, useState } from "react";
import Link from "next/link";

type StackRow = { id: string; slug: string; title: string; claim: string; items: number; owner_id: string };

export default function StacksPage() {
  const [loading, setLoading] = useState(true);
  const [signedIn, setSignedIn] = useState(false);
  const [pub, setPub] = useState<StackRow[]>([]);
  const [mine, setMine] = useState<StackRow[]>([]);
  const [title, setTitle] = useState("");
  const [claim, setClaim] = useState("");
  const [items, setItems] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");

  function load() {
    fetch("/api/stacks").then(r => r.json()).then(d => {
      setPub(d.public ?? []); setMine(d.mine ?? []); setSignedIn(!!d.signedIn); setLoading(false);
    }).catch(() => setLoading(false));
  }
  useEffect(load, []);

  async function create() {
    if (busy) return;
    setBusy(true);
    const r = await fetch("/api/stacks", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title, claim, items: items.split(",").map(s => s.trim()).filter(Boolean) }) });
    const d = await r.json().catch(() => ({}));
    setBusy(false);
    if (d.ok) { setNote("Stack published ✓"); load(); } else setNote(d.error ?? "Failed.");
  }

  if (loading) return <main className="wrap"><p className="onedim">loading…</p></main>;

  return (
    <main className="wrap" style={{ maxWidth: 760 }}>
      <section style={{ padding: "26px 0 40px" }}>
        <h1 style={{ fontSize: "clamp(1.6rem, 4vw, 2.2rem)", margin: "0 0 6px", letterSpacing: "-0.02em" }}>Stacks</h1>
        <p className="mono" style={{ opacity: 0.65, fontSize: "0.85rem", margin: 0 }}>
          your tool playlist: the input you used, receipted so the world can see it
        </p>

        {signedIn && (
          <section style={{ border: "1px solid rgba(255,255,255,0.12)", borderRadius: 14, padding: "18px 20px", margin: "22px 0" }}>
            <h2 style={{ fontSize: "1.05rem", margin: "0 0 8px" }}>Build a stack</h2>
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              <input value={title} onChange={e => setTitle(e.target.value)} placeholder="title — e.g. The tools that built my business website" style={{ padding: "9px 12px", borderRadius: 8, border: "1px solid rgba(255,255,255,0.16)", background: "transparent", color: "inherit" }} />
              <input value={claim} onChange={e => setClaim(e.target.value)} placeholder="claim — what this stack BUILT (it will be on the box)" style={{ padding: "9px 12px", borderRadius: 8, border: "1px solid rgba(255,255,255,0.16)", background: "transparent", color: "inherit" }} />
              <input value={items} onChange={e => setItems(e.target.value)} placeholder="project slugs, comma-separated — terrain3d, joltphysics, …" style={{ padding: "9px 12px", borderRadius: 8, border: "1px solid rgba(255,255,255,0.16)", background: "transparent", color: "inherit", fontFamily: "monospace" }} />
              <button onClick={create} disabled={busy || title.length < 3 || claim.length < 3} style={{ padding: "10px 0", borderRadius: 8, cursor: "pointer", opacity: busy ? 0.6 : 1 }}>
                {busy ? "publishing…" : "Publish stack"}
              </button>
              <p className="mono" style={{ opacity: 0.6, fontSize: "0.8rem", margin: 0 }}>{note}</p>
            </div>
          </section>
        )}

        {mine.length > 0 && (
          <>
            <h2 style={{ fontSize: "1.05rem", margin: "22px 0 10px" }}>Your stacks</h2>
            {mine.map(s => (
              <Link key={s.id} href={`/stack/${s.slug}`} style={{ color: "inherit", textDecoration: "none" }}>
                <div style={{ border: "1px solid rgba(255,255,255,0.12)", borderRadius: 12, padding: "12px 16px", marginBottom: 8 }}>
                  <strong>{s.title}</strong>
                  <span className="mono" style={{ opacity: 0.6, marginLeft: 10, fontSize: "0.82rem" }}>{s.items} tools</span>
                </div>
              </Link>
            ))}
          </>
        )}

        <h2 style={{ fontSize: "1.05rem", margin: "26px 0 10px" }}>Community stacks</h2>
        {pub.length === 0 ? (
          <p style={{ opacity: 0.65, lineHeight: 1.6 }}>
            No published stacks yet — an honest empty. The first one in earns the family.
          </p>
        ) : (
          pub.map(s => (
            <Link key={s.id} href={`/stack/${s.slug}`} style={{ color: "inherit", textDecoration: "none" }}>
              <div style={{ border: "1px solid rgba(255,255,255,0.12)", borderRadius: 12, padding: "12px 16px", marginBottom: 8 }}>
                <strong>{s.title}</strong>
                <span className="mono" style={{ opacity: 0.6, marginLeft: 10, fontSize: "0.82rem" }}>{s.items} tools</span>
                <div style={{ opacity: 0.7, fontSize: "0.88rem", marginTop: 4 }}>{s.claim}</div>
              </div>
            </Link>
          ))
        )}
      </section>
    </main>
  );
}
