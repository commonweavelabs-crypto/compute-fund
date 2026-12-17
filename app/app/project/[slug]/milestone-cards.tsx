"use client";

// Milestone cards: one card per milestone, read from the project's ledger file.
// A card opens to show the status, what exists and what is missing, and the proof.
import { useEffect, useState } from "react";

type Proof = { label: string; url: string };
type Row = { id: string; title: string; status: string; note: string; proof: Proof[] };

const GLYPH: Record<string, string> = { done: "✓", "in progress": "◧", open: "○", unverified: "?", "on hold": "❚❚" };

export default function MilestoneCards({ slug }: { slug: string }) {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    fetch(`/api/milestones/${slug}`).then(r => r.json()).then(d => { if (alive && Array.isArray(d.rows)) setRows(d.rows); }).catch(() => {});
    return () => { alive = false; };
  }, [slug]);
  if (!rows || rows.length === 0) return null;
  const count = (s: string) => rows.filter(r => r.status === s).length;
  const summary = `${count("done")} done · ${count("in progress")} in progress · ${count("open")} open · ${count("unverified")} not yet checked · ${count("on hold")} on hold`;
  return (
    <div aria-label="milestone cards" style={{ marginTop: 12 }}>
      <p className="mono" style={{ opacity: 0.7, fontSize: "0.78rem", margin: "0 0 10px" }}>
        {rows.length} milestones, each one a card. {summary}. Status is read from the project's milestone record; nothing is edited here.
      </p>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(170px, 1fr))", gap: 10 }}>
        {rows.map(r => (
          <details key={r.id} open={open === r.id} onToggle={e => { if ((e.target as HTMLDetailsElement).open) setOpen(r.id); }}
            style={{ border: "1px solid rgba(128,128,128,0.35)", borderRadius: 10, padding: "10px 12px", background: "rgba(128,128,128,0.06)", alignSelf: "start" }}>
            <summary style={{ cursor: "pointer", listStyle: "none" }}>
              <span className="mono" title={r.status} style={{ marginRight: 6, opacity: r.status === "done" ? 1 : 0.8 }}>{GLYPH[r.status] ?? "·"}</span>
              <span className="mono" style={{ display: "block", fontSize: "0.68rem", opacity: 0.6 }}>{r.id} · {r.status}</span>
              <strong style={{ fontSize: "0.88rem", lineHeight: 1.3 }}>{r.title}</strong>
            </summary>
            <div style={{ marginTop: 10, fontSize: "0.82rem", lineHeight: 1.5 }}>
              <p style={{ margin: "0 0 8px" }}>{r.note}</p>
              <div className="mono" style={{ fontSize: "0.74rem", opacity: 0.8 }}>
                {r.proof.length === 0 ? "no proof on record yet" : r.proof.map((p, i) => (
                  <a key={i} href={p.url} target="_blank" rel="noreferrer noopener" style={{ color: "inherit", display: "inline-block", marginRight: 12, textDecoration: "underline" }}>
                    {p.label}
                  </a>
                ))}
              </div>
            </div>
          </details>
        ))}
      </div>
    </div>
  );
}
