"use client";

// Milestone cards: one card per milestone, read from the project's ledger file.
// A card opens to show the status, what exists and what is missing, and the proof.
import { useEffect, useState } from "react";

type Proof = { label: string; url: string };
type Row = { id: string; title: string; status: string; note: string; proof: Proof[] };
// CF-S24: per-milestone spend (public /api/milestones-spend/<slug> - the same
// receipts spine rollup; absent spend = no stamp, honest empty by construction).
type Spend = { milestone_id: string; runs: number; tokens_in: number; tokens_out: number; cost_total_usd: number; cost_per_run_usd: number; zero_cost_runs: number };
// CF-S24 step 2 (spec PART 2 item 4): the IMPLIED block - the per-node profile's
// electricity estimate for zero-cost self-hosted runs. NEVER cash: the stamp
// says implied, and no profile means the step-1 wording (honest absence).
type Implied = { available: boolean; usd_per_mtok: number | null; per_milestone?: Record<string, number> };
// CF-S34: per-station runtime + token stamps (public /api/milestones-runtime/<slug> -
// RUN TIME = claim->close wall clock from the protocol spine, automatic;
// TOKENS = the CF-S24 receipts rollup, ONE SOURCE). Ledger-only rows carry no
// transitions -> honest absence today; the renderer fires per milestone id the
// payload carries (map-lane merge wave / CF-S31 deliver spine stations).
type RuntimeStamp = { id: string; state: string; claim_ts: string | null; close_ts: string | null; runtime_seconds: number | null; closed_cycles: number; runs: number; tokens_in: number; tokens_out: number };

const GLYPH: Record<string, string> = { done: "✓", "in progress": "◧", open: "○", unverified: "?", "on hold": "❚❚" };

// Honest money stamp: 2 decimals at >= 1 cent, 4 below (small costs must not
// round to $0.00 and claim a total they did not have).
function money(n: number) {
  if (n >= 0.01) return `$${n.toFixed(2)}`;
  if (n > 0) return `$${n.toFixed(4)}`;
  return "$0.00";
}
// IMPLIED rate stamp (spec item 4: 'self-hosted @ implied $0.00xx / Mtok') -
// 4 decimals so a small implied rate never rounds to $0.00 and claims a rate
// it did not have (the honest-money law above, same rule).
function impliedMoney(n: number) {
  return `$${n.toFixed(4)}`;
}
// CF-S34: human wall-clock duration for the RUN TIME stamp (honest units:
// seconds < 1m, minutes < 1h, hours above; never a rounded-away precision
// claim - the raw seconds live in the API payload).
function humanDuration(sec: number) {
  const s = Math.round(sec);
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m ${s % 60}s`;
  const h = Math.floor(m / 60);
  return `${h}h ${m % 60}m`;
}

export default function MilestoneCards({ slug }: { slug: string }) {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [spend, setSpend] = useState<Record<string, Spend>>({});
  const [implied, setImplied] = useState<Implied | null>(null);
  // CF-S34: per-station runtime + token stamps (a failed/absent fetch just
  // means no stamps - honest absence by construction).
  const [runtime, setRuntime] = useState<Record<string, RuntimeStamp>>({});
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    fetch(`/api/milestones/${slug}`).then(r => r.json()).then(d => { if (alive && Array.isArray(d.rows)) setRows(d.rows); }).catch(() => {});
    // CF-S24: the spend rollup - a failed/absent fetch just means no stamps.
    fetch(`/api/milestones-spend/${slug}`).then(r => r.json()).then(d => {
      if (alive && Array.isArray(d.spend)) {
        const map: Record<string, Spend> = {};
        for (const s of d.spend) map[s.milestone_id] = s;
        setSpend(map);
      }
      // CF-S24 step 2: the IMPLIED block (absent/failed = the step-1 wording).
      if (alive && d.implied && typeof d.implied === "object" && typeof d.implied.available === "boolean") {
        setImplied(d.implied as Implied);
      }
    }).catch(() => {});
    // CF-S34: the runtime + token stamps - a failed/absent fetch just means
    // no stamps (honest absence by construction).
    fetch(`/api/milestones-runtime/${slug}`).then(r => r.json()).then(d => {
      if (alive && Array.isArray(d.stations)) {
        const map: Record<string, RuntimeStamp> = {};
        for (const st of d.stations) map[st.id] = st;
        setRuntime(map);
      }
    }).catch(() => {});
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
        {rows.map(r => { const s = spend[r.id]; const rt = runtime[r.id]; return (
          <details key={r.id} open={open === r.id} onToggle={e => { if ((e.target as HTMLDetailsElement).open) setOpen(r.id); }}
            style={{ border: "1px solid rgba(128,128,128,0.35)", borderRadius: 10, padding: "10px 12px", background: "rgba(128,128,128,0.06)", alignSelf: "start" }}>
            <summary style={{ cursor: "pointer", listStyle: "none" }}>
              <span className="mono" title={r.status} style={{ marginRight: 6, opacity: r.status === "done" ? 1 : 0.8 }}>{GLYPH[r.status] ?? "·"}</span>
              <span className="mono" style={{ display: "block", fontSize: "0.68rem", opacity: 0.6 }}>{r.id} · {r.status}</span>
              <strong style={{ fontSize: "0.88rem", lineHeight: 1.3 }}>{r.title}</strong>
              {/* CF-S24: the card stamp - real receipts numbers only; absent spend = nothing stamped */}
              {s && s.runs > 0 && (
                <span className="mono" style={{ display: "block", fontSize: "0.68rem", opacity: 0.75, marginTop: 2 }}>
                  {s.cost_total_usd > 0
                    ? `${money(s.cost_total_usd)} · ${s.runs} run${s.runs === 1 ? "" : "s"}`
                    : (s.zero_cost_runs > 0 && implied?.available && implied.usd_per_mtok != null
                        ? `${s.runs} run${s.runs === 1 ? "" : "s"} · self-hosted @ implied ${impliedMoney(implied.usd_per_mtok)} / Mtok`
                        : `${s.runs} run${s.runs === 1 ? "" : "s"} · unmetered`)}
                </span>
              )}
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
              {s && s.runs > 0 && (
                <div className="mono" style={{ fontSize: "0.72rem", opacity: 0.85, marginTop: 8 }}>
                  {s.cost_total_usd > 0
                    ? <>this milestone cost {money(s.cost_total_usd)} across {s.runs} run{s.runs === 1 ? "" : "s"} · {s.tokens_in}→{s.tokens_out} tokens · {money(s.cost_per_run_usd)}/run{s.zero_cost_runs > 0 && s.zero_cost_runs < s.runs ? (implied?.available && implied.usd_per_mtok != null ? ` · ${s.zero_cost_runs} self-hosted @ implied ${impliedMoney(implied.usd_per_mtok)} / Mtok` : ` · ${s.zero_cost_runs} unmetered`) : ""}</>
                    : (s.zero_cost_runs > 0 && implied?.available && implied.usd_per_mtok != null
                        ? <>self-hosted @ implied {impliedMoney(implied.usd_per_mtok)} / Mtok · {s.runs} run{s.runs === 1 ? "" : "s"} · implied = node-electricity estimate, NOT cash paid</>
                        : <>{s.runs} run{s.runs === 1 ? "" : "s"} · no platform-metered cost on record</>)}
                </div>
              )}
              {/* CF-S34: the RUN TIME + TOKENS BURNED stamp - fires per milestone id
                  the payload carries; honest absence when the station never closed
                  (ledger-only rows carry no transitions - nothing stamped). */}
              {rt && rt.runtime_seconds != null && (
                <div className="mono" style={{ fontSize: "0.72rem", opacity: 0.85, marginTop: 8 }}
                  title="RUN TIME = claim->close wall clock from the protocol spine (automatic - agents never self-report runtime); TOKENS = milestone-bound receipts (CF-S24 ONE SOURCE)">
                  RUN TIME {humanDuration(rt.runtime_seconds)}
                  {rt.runs > 0 ? ` · TOKENS BURNED ${rt.tokens_in}→${rt.tokens_out}` : ""}
                  {rt.closed_cycles > 1 ? ` · ${rt.closed_cycles} close cycles` : ""}
                </div>
              )}
            </div>
          </details>
        ); })}
      </div>
    </div>
  );
}