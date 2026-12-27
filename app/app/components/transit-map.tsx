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
// CF-S78: claimed now renders the SERVER-computed spinning-agent glyph ⟳
// (status_glyph on the station payload; the lock glyph above is retired and
// the local table is fallback-only).
//
// CF-S53 v2 (Gui 12/25 order, port of the coordinator ledger-view v1 widgets):
//   (1) state filter chips in plain words (DONE / IN PROGRESS / OPEN / PARKED,
//       + AWAITING-REVIEW only when review stations exist) - each chip filters
//       to EXACTLY its own state;
//   (2) every card carries its WHY - a snippet of the ledger note (the
//       ledger's own reason text); the panel keeps the full note;
//   (3) decision widgets - stations carrying pending decisions get the amber
//       DECISION badge; the panel renders the form per kind (yesno / choice /
//       text) over the EXISTING CF-S35 decisions API (route + lib untouched -
//       this component is a consumer; the visibility + vote laws live
//       server-side, ONE SOURCE).
import { useCallback, useEffect, useRef, useState } from "react";

type Station = {
  id: string;
  title: string;
  state: "delivered" | "claimed" | "planned" | "abandoned";
  mark?: string;
  // CF-S78: the server-computed status glyph (route one source); absent on
  // older payloads -> the local GLYPH fallback below.
  status_glyph?: { glyph: string; color: "green" | "amber" | "planned" | "red" };
  budget_claimed: number | null;
  by?: string | null;
  receipts: Array<{ label: string; ref: string }>;
  note: string;
  record: { ledger_status: string };
};
type Payload = { source: string | null; stations: Station[]; counts: Record<string, number>; updated_at: string };

// CF-S53 v2: the decision feed shape this widget consumes - a local subset of
// lib/decisions.ts DecisionView. The client renders what the server returns;
// every law (visibility, voted, tally, quorum) is computed server-side.
type DecisionView = {
  id: string;
  milestone_id: string;
  scope: string;
  question: string;
  kind: string;
  options: string[];
  status: string;
  resolution: string | null;
  window_closes_at: string;
  resolved_at: string | null;
  tally: { voters: number; quorum_required: number; quorum_met: boolean } | null;
  voted: boolean;
  manageable: boolean;
};

// glyphs as text presentation
//
// CF-S78: the in-progress stone carries the spinning-agent glyph - the server
// computes status_glyph per station (route one source); the local table here
// is the fallback for payloads that predate it. Claims turn ⟳ (amber, CSS) -
// the old lock glyph retired.
const GLYPH: Record<Station["state"], string> = {
  delivered: "\u2713",      // check mark (done stays green via .cft-delivered)
  claimed: "\u27F3",        // spinning-agent char (amber; CSS cft-spin-agent)
  planned: "\u25CB",        // circle
  abandoned: "\u00D7",      // multiplication x
};

// CF-S53 v2: the state filter set in Gui's plain words, mapped onto the map's
// state vocabulary (the route's STATE_MAP is the ONLY translation, untouched).
// Each chip filters to EXACTLY its own state - the old coarse chips were rough:
// DELIVERED and CLAIMED both showed delivered+claimed. AWAITING-REVIEW renders
// only when review stations exist (honest absence - the current ledger has
// none; the v1 chip in the coordinator ledger viewer carries the ledger side).
const STATE_CHIPS: Array<{ key: Exclude<FilterKey, "review">; label: string }> = [
  { key: "ALL", label: "ALL" },
  { key: "delivered", label: "DONE" },
  { key: "claimed", label: "IN PROGRESS" },
  { key: "planned", label: "OPEN" },
  { key: "abandoned", label: "PARKED" },
];
type FilterKey = "ALL" | Station["state"] | "review";

function isReview(s: Station): boolean {
  const st = (s.record?.ledger_status ?? "").toLowerCase();
  return s.mark === "unverified" || st === "unverified" || st === "done-pending-review";
}

function visibleUnder(s: Station, f: FilterKey): boolean {
  if (f === "ALL") return true;
  if (f === "review") return isReview(s);
  return s.state === f;
}

// The WHY line: the ledger's own reason text, one honest snippet. Empty note
// means no line (never invents a reason).
function whySnippet(note: string): string {
  const clean = (note ?? "").replace(/\s+/g, " ").trim();
  return clean.length > 120 ? clean.slice(0, 117).trimEnd() + "\u2026" : clean;
}

function relTime(iso: string): string {
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  if (s < 90) return `${s}s ago`;
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  return `${Math.round(s / 3600)}h ago`;
}

function untilTime(iso: string): string {
  const s = Math.round((new Date(iso).getTime() - Date.now()) / 1000);
  if (s <= 0) return "closing now";
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))}m`;
  if (s < 86400) return `${Math.round(s / 3600)}h`;
  return `${Math.round(s / 86400)}d`;
}

// CF-S53 v2: one decision block in the panel - the form per kind over the
// EXISTING vote door (POST /api/decisions; the sign-in law, the UNIQUE law and
// the rate law are the route's, shown verbatim on refusal).
function DecisionBlock({ d, slug, onVoted }: { d: DecisionView; slug: string; onVoted: () => void }) {
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const pending = d.status === "pending";
  const community = d.scope === "community";

  async function cast(vote: string) {
    if (busy) return;
    setBusy(true);
    setErr(null);
    try {
      const r = await fetch("/api/decisions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project_slug: slug, decision_id: d.id, vote }),
      });
      const j = await r.json().catch(() => null);
      if (!r.ok) {
        setErr(j && typeof j.error === "string" ? j.error : "Vote refused.");
        if (r.status === 409) onVoted(); // the UNIQUE law: re-read the truth
        return;
      }
      onVoted(); // the payload is the truth - re-read it
    } catch {
      setErr("Vote refused - the network did not answer.");
    } finally {
      setBusy(false);
    }
  }

  const kindWord = d.kind === "yesno" ? "YES / NO" : d.kind === "choice" ? "PICK ONE" : "TEXT ANSWER";
  return (
    <div className="cft-decision">
      <div className="cft-decision-head">
        <span className="cft-dec-kind">{kindWord} · {d.scope.toUpperCase()} SCOPE</span>
        {pending && community && (
          <span className="cft-dec-kind">window closes in {untilTime(d.window_closes_at)}</span>
        )}
      </div>
      <p className="cft-q">{d.question}</p>
      {!pending && (
        <p className="cft-dec-res">
          RESOLVED: {d.resolution ?? "-"}{d.resolved_at ? ` (${d.resolved_at.slice(0, 10)})` : ""} -
          {" "}audit history; the thread stays permanent.
        </p>
      )}
      {pending && !community && (
        <p className="cft-dec-note">
          {d.scope === "owner"
            ? "Owner-credentialed decision - the community never votes it (V3-24.1)."
            : "Platform-scope decision - community votes do not carry it (V3-24.1)."}{" "}
          Awaiting the owner-credentialed resolve.
        </p>
      )}
      {pending && community && !d.voted && d.kind === "yesno" && (
        <div className="cft-dec-btns">
          <button type="button" className="cft-dec-btn" disabled={busy} onClick={() => cast("yes")}>YES</button>
          <button type="button" className="cft-dec-btn" disabled={busy} onClick={() => cast("no")}>NO</button>
        </div>
      )}
      {pending && community && !d.voted && d.kind === "choice" && (
        <div className="cft-dec-btns">
          {d.options.map(o => (
            <button key={o} type="button" className="cft-dec-btn" disabled={busy} onClick={() => cast(o)}>{o}</button>
          ))}
        </div>
      )}
      {pending && community && !d.voted && d.kind === "text" && (
        <form
          className="cft-dec-form"
          onSubmit={e => {
            e.preventDefault();
            const v = answer.trim();
            if (v) cast(v);
          }}
        >
          <input
            className="cft-dec-in"
            value={answer}
            onChange={e => setAnswer(e.target.value)}
            maxLength={500}
            placeholder="one-line answer (1-500)"
            aria-label="your answer"
          />
          <button type="submit" className="cft-dec-btn" disabled={busy || answer.trim().length === 0}>SUBMIT</button>
        </form>
      )}
      {pending && community && d.voted && (
        <p className="cft-dec-note">your vote is recorded - the signal stays what it was (one vote per person per decision).</p>
      )}
      {pending && community && d.tally && (
        <p className="cft-dec-note">
          {d.tally.voters} voter{d.tally.voters === 1 ? "" : "s"} · quorum{" "}
          {d.tally.quorum_met ? "met" : `short (${d.tally.quorum_required} needed)`} · standing-weighted, never dollar-for-dollar.
        </p>
      )}
      {err && <p className="cft-dec-err">{err}</p>}
    </div>
  );
}

export default function TransitMap({ slug, compact = false }: { slug: string; compact?: boolean }) {
  const [data, setData] = useState<Payload | null>(null);
  const [filter, setFilter] = useState<FilterKey>("ALL");
  const [open, setOpen] = useState<string | null>(null);
  // V3-18 comments drawer state (honest placeholder; the room ships with CF-S28)
  const [comments, setComments] = useState<{ id: string; open: boolean } | null>(null);
  // CF-S53 v2: the project-wide decision feed (ONE fetch per load; the route
  // filters owner-scope + computes voted per viewer - server-side laws).
  const [decisions, setDecisions] = useState<DecisionView[] | null>(null);
  const mounted = useRef(false);

  const loadDecisions = useCallback(() => {
    fetch(`/api/decisions?project=${encodeURIComponent(slug)}`)
      .then(r => (r.ok ? r.json() : null))
      .then((d: { decisions?: DecisionView[] } | null) => {
        if (d && Array.isArray(d.decisions)) setDecisions(d.decisions);
        else setDecisions([]);
      })
      .catch(() => {});
  }, [slug]);

  const load = useCallback(() => {
    fetch(`/api/milestones/${slug}`)
      .then(r => (r.ok ? r.json() : null))
      .then((d: Payload | null) => { if (d) setData(d); })
      .catch(() => {});
    loadDecisions();
  }, [slug, loadDecisions]);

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
  const reviewCount = data.stations.filter(isReview).length;
  const decisionsFor = (mid: string) => (decisions ?? []).filter(d => d.milestone_id === mid);
  const pendingFor = (mid: string) => decisionsFor(mid).filter(d => d.status === "pending");

  return (
    <div className={`cft${compact ? " cft-compact" : ""}`}>
      <div className="cft-head mono">
        <span className="cft-title">MILESTONE TRANSIT MAP</span>
        <span className="cft-fresh" suppressHydrationWarning>{fresh && `ledger updated ${fresh}`}</span>
      </div>
      <div className="cft-chips mono" role="group" aria-label="filter stations">
        {STATE_CHIPS.map(({ key, label }) => {
          const count = key === "ALL" ? data.stations.length : (data.counts?.[key] ?? 0);
          return (
            <button key={key} type="button" className={`cft-chip${filter === key ? " on" : ""}`}
              aria-pressed={filter === key} onClick={() => setFilter(key)}>
              {label} {count}
            </button>
          );
        })}
        {reviewCount > 0 && (
          <button type="button" className={`cft-chip${filter === "review" ? " on" : ""}`}
            aria-pressed={filter === "review"} onClick={() => setFilter("review")}>
            AWAITING-REVIEW {reviewCount}
          </button>
        )}
      </div>
      <ol className="cft-line">
        {stations.map(s => {
          const pending = pendingFor(s.id).length;
          return (
            <li key={s.id} className={`cft-st cft-${s.state}${open === s.id ? " open" : ""}`}>
              <button type="button" className="cft-card mono"
                tabIndex={0}
                aria-label={`${s.id} ${s.title} — ${stateWord(s)}${pending > 0 ? ` — ${pending} open decision${pending === 1 ? "" : "s"}` : ""}`}
                aria-expanded={open === s.id}
                onClick={() => setOpen(o => (o === s.id ? null : s.id))}>
                <span className={`cft-glyph cft-${s.state}`} aria-hidden="true">{s.status_glyph?.glyph ?? GLYPH[s.state]}</span>
                <span className="cft-body">
                  <span className="cft-stid">
                    {s.id}
                    {pending > 0 && (
                      <span className="cft-decision-badge" title="open decision - answer it in the panel">DECISION</span>
                    )}
                  </span>
                  <span className="cft-sttitle">{s.title}</span>
                  {s.mark ? <span className="cft-mark">{s.mark}</span> : null}
                  {s.note ? <span className="cft-why">{whySnippet(s.note)}</span> : null}
                </span>
              </button>
            </li>
          );
        })}
      </ol>
      {stations.length === 0 && <p className="cft-empty">no stations in this state.</p>}
      {selected && (
        <div className="cft-panel mono" role="dialog" aria-label={`${selected.id} detail`}>
          <div className="cft-panelhead">
            <span className="cft-stid">{selected.id}</span>
            <span className={`cft-glyph cft-${selected.state}`} aria-hidden="true">{selected.status_glyph?.glyph ?? GLYPH[selected.state]}</span>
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
          {/* CF-S53 v2: the decision widgets - the panel IS the expanded card,
              so the prompt renders here; the collapsed stone carries the
              amber DECISION badge (a full form inside a 168px rail stone
              would overflow the rail - interpretation recorded). */}
          {decisionsFor(selected.id).length > 0 && (
            <div className="cft-decisions">
              {decisionsFor(selected.id).map(d => (
                <DecisionBlock key={d.id} d={d} slug={slug} onVoted={loadDecisions} />
              ))}
            </div>
          )}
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