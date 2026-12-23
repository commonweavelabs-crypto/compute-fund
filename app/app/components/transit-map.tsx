"use client";
// TransitMap (CF-S12): the milestone transit map for ONE project, ported from
// docs/SPECS/timeline-map (lab v1.1) per MILESTONE-TRANSIT-AGENT-SPEC.
//
// Dynamic law: the canonical data is re-FETCHED at request time (this API call)
// and again on window focus — a ledger commit updates the map with no manual
// step. No polling, no websockets.
//
// Layout: desktop = horizontal line; <=768px = vertical single line (mobile
// law). One data file drives both (computed layout; no stored coordinates).
//
// Glyphs = state, never color alone (sanctioned text set only):
//   delivered ✓ · claimed lock (text presentation: \u{1F512}\u{FE0E}) ·
//   planned ○ · abandoned ×. Color = project identity/accent.
import { useCallback, useEffect, useRef, useState } from "react";

type Station = {
  id: string;
  title: string;
  state: "delivered" | "claimed" | "planned" | "abandoned";
  mark?: string;
  budget_claimed: number | null;
  by?: string | null;
  receipts: Array<{ label: string; ref: string }>;
  note: string;
  record: { ledger_status: string };
};
type Payload = { source: string | null; stations: Station[]; counts: Record<string, number>; updated_at: string };

const GLYPH: Record<Station["state"], string> = {
  delivered: "\u2713",      // check mark
  claimed: "\u{1F512}\u{FE0E}", // lock, forced text (non-emoji) presentation
  planned: "\u25CB",        // circle
  abandoned: "\u00D7",      // multiplication x
};
const FILTERS = ["ALL", "DELIVERED", "CLAIMED", "HORIZON"] as const;
type Filter = (typeof FILTERS)[number];

function visibleUnder(s: Station, f: Filter): boolean {
  if (f === "ALL") return true;
  if (f === "HORIZON") return s.state === "planned";
  return s.state === "delivered" || s.state === "claimed";
}

function relTime(iso: string): string {
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  if (s < 90) return `${s}s ago`;
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  return `${Math.round(s / 3600)}h ago`;
}

export default function TransitMap({ slug, compact = false }: { slug: string; compact?: boolean }) {
  const [data, setData] = useState<Payload | null>(null);
  const [filter, setFilter] = useState<Filter>("ALL");
  const [open, setOpen] = useState<string | null>(null);
  // V3-18 comments drawer state (honest placeholder; the room ships with CF-S28)
  const [comments, setComments] = useState<{ id: string; open: boolean } | null>(null);
  const mounted = useRef(false);

  const load = useCallback(() => {
    fetch(`/api/milestones/${slug}`)
      .then(r => (r.ok ? r.json() : null))
      .then((d: Payload | null) => { if (d) setData(d); })
      .catch(() => {});
  }, [slug]);

  useEffect(() => { load(); }, [load]);
  // re-read when the tab regains focus (agents committing update the map live)
  useEffect(() => {
    const onFocus = () => load();
    window.addEventListener("focus", onFocus);
    document.addEventListener("visibilitychange", onFocus);
    return () => { window.removeEventListener("focus", onFocus); document.removeEventListener("visibilitychange", onFocus); };
  }, [load]);

  // roadmap_source not set (or no ledger rows): the map does not exist —
  // never invent stations for a project without canonical data.
  if (!data || data.source === null || data.stations.length === 0) return null;

  const stations = data.stations.filter(s => visibleUnder(s, filter));
  const selected = open ? data.stations.find(s => s.id === open) : null;
  const fresh = mounted.current ? relTime(data.updated_at) : "";
  const stateWord = (s: Station) => (s.mark ? `${s.state} · ${s.mark}` : s.state);

  return (
    <div className={`cft${compact ? " cft-compact" : ""}`}>
      <div className="cft-head mono">
        <span className="cft-title">MILESTONE TRANSIT MAP</span>
        <span className="cft-fresh" suppressHydrationWarning>{fresh && `ledger updated ${fresh}`}</span>
      </div>
      <div className="cft-chips mono" role="group" aria-label="filter stations">
        {FILTERS.map(f => (
          <button key={f} type="button" className={`cft-chip${filter === f ? " on" : ""}`}
            aria-pressed={filter === f} onClick={() => setFilter(f)}>
            {f}
            {f === "ALL" && data.counts ? "" : ""}
          </button>
        ))}
      </div>
      <ol className="cft-line">
        {stations.map(s => (
          <li key={s.id} className={`cft-st cft-${s.state}${open === s.id ? " open" : ""}`}>
            <button type="button" className="cft-card mono"
              tabIndex={0}
              aria-label={`${s.id} ${s.title} — ${stateWord(s)}`}
              aria-expanded={open === s.id}
              onClick={() => setOpen(o => (o === s.id ? null : s.id))}>
              <span className={`cft-glyph cft-${s.state}`} aria-hidden="true">{GLYPH[s.state]}</span>
              <span className="cft-body">
                <span className="cft-stid">{s.id}</span>
                <span className="cft-sttitle">{s.title}</span>
                {s.mark ? <span className="cft-mark">{s.mark}</span> : null}
              </span>
            </button>
          </li>
        ))}
      </ol>
      {selected && (
        <div className="cft-panel mono" role="dialog" aria-label={`${selected.id} detail`}>
          <div className="cft-panelhead">
            <span className="cft-stid">{selected.id}</span>
            <span className={`cft-glyph cft-${selected.state}`} aria-hidden="true">{GLYPH[selected.state]}</span>
            <span className="cft-stateword">{stateWord(selected)}</span>
            <button type="button" className="cft-close" aria-label="close detail" onClick={() => setOpen(null)}>×</button>
          </div>
          <h3 className="cft-panelt">{selected.title}</h3>
          {selected.budget_claimed !== null && <p><span className="cft-k">BUDGET</span> {selected.budget_claimed}</p>}
          {/* V3-18 rich panel: COST + RAN BY keep honest dashes until the
              ledger carries spend (CF-S24) and actor stamps (CF-S23); a dash
              means unknown, never zero. */}
          <p><span className="cft-k">COST</span> {"-"}</p>
          <p><span className="cft-k">RAN BY</span> {selected.by ?? "-"}</p>
          {selected.note && <p className="cft-note">{selected.note}</p>}
          {selected.receipts.length > 0 && (
            <ul className="cft-proof">
              {selected.receipts.map((p, i) => (
                <li key={i}>
                  <span className="cft-k">PROOF</span>{" "}
                  <a href={p.ref} target="_blank" rel="noreferrer noopener">{p.label || p.ref}</a>
                </li>
              ))}
            </ul>
          )}
          {/* V3-18 comment affordance (Gui 2026-12-23): per-milestone comments
              live inside the listening space (CF-S28); until it ships these
              buttons tell the truth — nothing to read yet, room opening. */}
          <div className="cft-actions mono">
            <button
              type="button"
              className="cft-actbtn"
              title="comments live in each milestone's listening space"
              onClick={() => setComments({ id: selected.id, open: true })}
              aria-expanded={comments?.id === selected.id && comments?.open}
            >
              VIEW COMMENTS
            </button>
            <button
              type="button"
              className="cft-actbtn"
              title="share your read of this milestone"
              onClick={() => setComments({ id: selected.id, open: true })}
            >
              COMMENT
            </button>
          </div>
          {comments?.id === selected.id && comments?.open && (
            <p className="cft-comments-note">
              No comments yet — per-milestone comment rooms open with the listening space (CF-S28). Your voice will carry its standing's weight.
            </p>
          )}
          <p className="cft-meta">ledger status: {selected.record.ledger_status}</p>
        </div>
      )}
    </div>
  );
}
