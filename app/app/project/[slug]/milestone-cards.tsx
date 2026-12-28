"use client";

// Milestone cards: one card per milestone, read from the project's ledger file.
// A card opens to show the status, what exists and what is missing, and the proof.
// CF-S35 step 2: the decision card surface (spec V3-24) - a milestone holding a
// PENDING DECISION renders an amber badge + question glyph on the closed summary;
// opened, the card carries the inline YES/NO / multiple-choice / text forms, the
// community tally, and the owner manage controls. The laws live server-side
// (lib/decisions.ts ONE SOURCE): this surface renders the payload honestly and
// names every refusal - never a second law implementation.
import { useCallback, useEffect, useState } from "react";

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
// CF-S35 step 2: the decision payload (GET /api/decisions?project=<slug> - the
// project-wide feed). Visibility, the lazy window, the tally, voted and
// manageable are ALL server-computed (ONE SOURCE); the card renders them.
type DecisionTally = {
  voters: number; quorum_required: number; quorum_met: boolean;
  yes_weight: number; no_weight: number; total_weight: number;
  option_weights: Record<string, number>; answers: number;
};
type Decision = {
  id: string; milestone_id: string; scope: string; question: string; kind: string;
  options: string[]; status: string; resolution: string | null;
  window_closes_at: string; created_at: string; resolved_at: string | null;
  tally: DecisionTally | null; voted: boolean; manageable: boolean;
};
// CF-S84: the worker dimension as served by GET /api/milestones/assignments
// (lib/agent-visibility ONE SOURCE: CF-S48 assignment -> spine claim stamp ->
// the receipts' model stamp; LIVE = the canonical signals heartbeat < 15 min).
type Worker = { agent_name: string | null; agent_token_id: string | null; since: string | null; source: "assignment" | "claim" | null; model: string | null; live: boolean };
type VisRow = { milestone_id: string; worker: Worker; suggested: { model: string; runs: number; note: string } | null };
type VisAgent = { id: string; agent_name: string };
// CF-S81 step 2 (spec: docs/SPECS/SELF-IMPROVING-LOOP.md sec 4/5; ledger row
// CF-S81): the community gate payload shape - GET /api/milestones-gate/<slug>
// is a READ DOOR over lib/community-gate.ts (ONE SOURCE): the surface renders
// the payload honestly, the server enforces. A failed/absent fetch just means
// no gate state (honest absence by construction, the spend/runtime pattern).
type GateKill = { active: boolean; name: string; set_at: string | null };
type GateState = {
  verdict: "paused" | "human-review" | "quiet-veto-standing" | "silent-passage";
  kill_switch: GateKill;
  flag_door: { flags: number; threshold: number; review_required: boolean; silent_passage: boolean; law: string };
  vote_door: { vote_open: boolean; decision_id: string | null; law: string; note: string };
  funding_door: { claimed: boolean; funded_since: boolean; quiet_veto_standing: boolean; law: string };
};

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

// CF-S35 step 2: one decision block inside an opened card. The form kind and
// the manage controls follow the payload (scope/kind/status + the server's
// voted and manageable flags): the server enforces every law, this surface
// offers what the payload says the viewer may do and names every refusal.
function DecisionBlock({ slug, decision, onDone }: {
  slug: string;
  decision: Decision;
  onDone: () => void;
}) {
  const [pick, setPick] = useState<string | null>(null);
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const d = decision;

  async function post(url: string, body: Record<string, unknown>) {
    setBusy(true);
    setMsg(null);
    try {
      const res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json().catch(() => ({})) as { error?: string };
      if (!res.ok) {
        setMsg(data.error || `Request failed (${res.status}).`);
        return;
      }
      setPick(null);
      setAnswer("");
      onDone(); // reload the feed: the voted flag, tally and status move server-side
    } catch {
      setMsg("Network error - try again.");
    } finally {
      setBusy(false);
    }
  }

  const vote = (v: string) =>
    post("/api/decisions", { project_slug: slug, decision_id: d.id, vote: v });
  const manage = (action: string, ans?: string) =>
    post("/api/decisions/manage", {
      project_slug: slug, action, decision_id: d.id,
      ...(ans != null && ans !== "" ? { answer: ans } : {}),
    });

  const pending = d.status === "pending";
  const communityVote = d.scope === "community" && pending && !d.voted;
  const btn = (extra?: React.CSSProperties): React.CSSProperties => ({
    cursor: busy ? "wait" : "pointer",
    border: "1px solid rgba(128,128,128,0.5)",
    borderRadius: 6,
    background: "rgba(128,128,128,0.12)",
    color: "inherit",
    fontSize: "0.74rem",
    padding: "3px 10px",
    marginRight: 6,
    ...extra,
  });

  // The answer a manage-resolve carries (the owner's answer, per kind).
  function resolveAnswer(): string | null {
    if (d.kind === "yesno") return pick === "yes" || pick === "no" ? pick : null;
    if (d.kind === "choice") return pick;
    return answer.trim() || null;
  }

  return (
    <div style={{ marginTop: 10, padding: "8px 10px", border: "1px solid rgba(217,119,6,0.45)", borderRadius: 8, background: "rgba(217,119,6,0.07)" }}>
      <div className="mono" style={{ fontSize: "0.66rem", opacity: 0.85, marginBottom: 4 }}>
        {d.scope === "owner" ? "OWNER DECISION" : d.scope === "platform" ? "PLATFORM DECISION" : "COMMUNITY VOTE"} · {d.kind.toUpperCase()} · {d.status === "pending" ? "PENDING" : d.status === "resolved" ? "RESOLVED" : "NOT PASSED"}
        {pending ? ` · window closes ${d.window_closes_at}` : ""}
      </div>
      <div style={{ fontSize: "0.84rem", lineHeight: 1.45, marginBottom: 6 }}>{d.question}</div>

      {communityVote && d.kind === "yesno" && (
        <div>
          <button type="button" className="mono" disabled={busy} style={btn()} onClick={() => vote("yes")}>YES</button>
          <button type="button" className="mono" disabled={busy} style={btn()} onClick={() => vote("no")}>NO</button>
        </div>
      )}
      {communityVote && d.kind === "choice" && (
        <div>
          {d.options.map(o => (
            <button key={o} type="button" className="mono" disabled={busy}
              style={btn(pick === o ? { background: "rgba(217,119,6,0.25)", borderColor: "rgba(217,119,6,0.6)" } : {})}
              onClick={() => setPick(o)}>{o}</button>
          ))}
          <button type="button" className="mono" disabled={busy || !pick} style={btn({ fontWeight: 700 })} onClick={() => pick && vote(pick)}>SUBMIT</button>
        </div>
      )}
      {communityVote && d.kind === "text" && (
        <div>
          <input className="mono" type="text" maxLength={500} value={answer} disabled={busy}
            placeholder="your answer"
            onChange={e => setAnswer(e.target.value)}
            style={{ width: "100%", boxSizing: "border-box", border: "1px solid rgba(128,128,128,0.5)", borderRadius: 6, background: "rgba(128,128,128,0.08)", color: "inherit", fontSize: "0.76rem", padding: "4px 8px", marginBottom: 6 }} />
          <div><button type="button" className="mono" disabled={busy || !answer.trim()} style={btn({ fontWeight: 700 })} onClick={() => vote(answer.trim())}>SUBMIT</button></div>
        </div>
      )}

      {d.scope === "community" && pending && d.voted && (
        <div className="mono" style={{ fontSize: "0.72rem", opacity: 0.85 }}>your vote is recorded - one vote per person (the UNIQUE law); the tally below is live</div>
      )}

      {pending && d.manageable && (
        <div style={{ marginTop: communityVote ? 8 : 0 }}>
          {d.kind !== "text" && (
            <div style={{ marginBottom: 6 }}>
              {(d.kind === "yesno" ? ["yes", "no"] : d.options).map(o => (
                <button key={o} type="button" className="mono" disabled={busy}
                  style={btn(pick === o ? { background: "rgba(217,119,6,0.25)", borderColor: "rgba(217,119,6,0.6)" } : {})}
                  onClick={() => setPick(o)}>{o}</button>
              ))}
            </div>
          )}
          {d.kind === "text" && (
            <input className="mono" type="text" maxLength={500} value={answer} disabled={busy}
              placeholder="the resolution"
              onChange={e => setAnswer(e.target.value)}
              style={{ width: "100%", boxSizing: "border-box", border: "1px solid rgba(128,128,128,0.5)", borderRadius: 6, background: "rgba(128,128,128,0.08)", color: "inherit", fontSize: "0.76rem", padding: "4px 8px", marginBottom: 6 }} />
          )}
          <button type="button" className="mono" disabled={busy || resolveAnswer() == null}
            style={btn({ fontWeight: 700 })}
            onClick={() => { const a = resolveAnswer(); if (a != null) manage("resolve", a); }}>RESOLVE</button>
          {d.status === "not_passed" && (
            <button type="button" className="mono" disabled={busy} style={btn()} onClick={() => manage("reopen")}>REOPEN</button>
          )}
        </div>
      )}

      {d.status === "resolved" && (
        <div className="mono" style={{ fontSize: "0.74rem", marginTop: 4 }}>
          RESOLVED · {d.resolution ?? "no answer recorded"}{d.resolved_at ? ` · ${d.resolved_at}` : ""}
        </div>
      )}
      {d.status === "not_passed" && !d.manageable && (
        <div className="mono" style={{ fontSize: "0.72rem", opacity: 0.85, marginTop: 4 }}>NOT PASSED - the window closed without a passing result</div>
      )}

      {d.tally && d.scope === "community" && (
        <div className="mono" style={{ fontSize: "0.68rem", opacity: 0.8, marginTop: 6 }}>
          {d.kind === "text"
            ? `${d.tally.answers} answer${d.tally.answers === 1 ? "" : "s"} collected`
            : `${d.tally.voters} voter${d.tally.voters === 1 ? "" : "s"} · quorum ${d.tally.quorum_required}${d.tally.quorum_met ? " met" : " not met"}`}
          {d.kind === "yesno" ? ` · yes ${d.tally.yes_weight} / no ${d.tally.no_weight} (standing-weighted)` : ""}
          {d.kind === "choice" ? ` · ${Object.entries(d.tally.option_weights).map(([k, v]) => `${k} ${v}`).join(", ")}` : ""}
        </div>
      )}

      {msg && <div className="mono" style={{ fontSize: "0.72rem", color: "#b45309", marginTop: 6 }}>{msg}</div>}
    </div>
  );
}

// CF-S84: the WORKER line + the owner's operate doors on one card. The laws
// live server-side (lib/agent-visibility + the two door routes); this surface
// renders the payload honestly: the worker line only when a stamp exists, the
// LIVE badge only when the server says live, the dropdown only when the
// payload says the viewer is the owner - and the suggested line is labeled
// advisory (suggestions never constrain who claims).
function WorkerBar({ row, slug, manageable, agents, doors, onDone }: {
  row: VisRow;
  slug: string;
  manageable: boolean;
  agents: VisAgent[];
  doors: { reassign: string; cancel_claim: string };
  onDone: () => void;
}) {
  const [pick, setPick] = useState<string>("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const w = row.worker;

  async function post(url: string, body: Record<string, unknown>) {
    setBusy(true);
    setMsg(null);
    try {
      const res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json().catch(() => ({})) as { error?: string };
      if (!res.ok) {
        setMsg(data.error || `Request failed (${res.status}).`);
        return;
      }
      onDone(); // the assignment/spine moved server-side; re-read the payload
    } catch {
      setMsg("Network error - try again.");
    } finally {
      setBusy(false);
    }
  }
  const btn: React.CSSProperties = {
    cursor: busy ? "wait" : "pointer",
    border: "1px solid rgba(128,128,128,0.5)",
    borderRadius: 6, background: "rgba(128,128,128,0.12)", color: "inherit",
    fontSize: "0.68rem", padding: "2px 8px", marginLeft: 6,
  };
  const claimed = w && w.agent_name != null;

  if (!claimed && !row.suggested) return null;
  return (
    <>
      {claimed ? (
        <div className="mono" style={{ fontSize: "0.7rem", opacity: 0.9, marginTop: 6 }}
          title="assigned/claiming agent + the engine stamp from the receipts spine; LIVE reads the canonical signals heartbeat (< 15 min = running), never guessed">
          AGENT {w!.agent_name}{w!.model ? ` · ${w!.model}` : ""}
          {w!.live ? (
            <span className="mono" title="canonical signals heartbeat < 15 min: the agent is running now"
              style={{ marginLeft: 6, fontWeight: 700, border: "1px solid var(--ok, rgba(46,125,50,0.6))", background: "rgba(46,125,50,0.15)", borderRadius: 6, padding: "0 6px", opacity: 1 }}>
              &#9679; LIVE
            </span>
          ) : null}
        </div>
      ) : (
        <div className="mono" style={{ fontSize: "0.68rem", opacity: 0.65, marginTop: 6 }}
          title="advisory only - from this project's own verified runs; a suggestion never constrains who claims">
          SUGGESTED: {row.suggested!.model} · advisory
        </div>
      )}
      {manageable && agents.length > 0 ? (
        <div style={{ marginTop: 8, display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6 }}>
          <select className="mono" value={pick} disabled={busy} onChange={e => setPick(e.target.value)}
            style={{ fontSize: "0.68rem", padding: "2px 6px", background: "rgba(128,128,128,0.08)", color: "inherit", border: "1px solid rgba(128,128,128,0.5)", borderRadius: 6 }}>
            <option value="">assign to agent...</option>
            {agents.map(a => <option key={a.id} value={a.id}>{a.agent_name}</option>)}
          </select>
          <button type="button" className="mono" disabled={busy || !pick}
            style={{ ...btn, marginLeft: 0, fontWeight: 700 }}
            onClick={() => pick && post(doors.reassign, {
              project_slug: slug, milestone_id: row.milestone_id, agent_token_id: pick,
            })}>
            APPLY
          </button>
          {claimed ? (
            <button type="button" className="mono" disabled={busy} style={{ ...btn, marginLeft: 0 }}
              onClick={() => post(doors.cancel_claim, {
                project_slug: slug, milestone_id: row.milestone_id,
                ...(reason.trim() !== "" ? { reason: reason.trim() } : {}),
              })}>
              CANCEL CLAIM
            </button>
          ) : null}
          {claimed ? (
            <input className="mono" type="text" maxLength={400} value={reason} disabled={busy}
              placeholder="cancel reason (optional)" onChange={e => setReason(e.target.value)}
              style={{ fontSize: "0.66rem", padding: "2px 6px", background: "rgba(128,128,128,0.08)", color: "inherit", border: "1px solid rgba(128,128,128,0.5)", borderRadius: 6, width: 150 }} />
          ) : null}
          {msg && <span className="mono" style={{ fontSize: "0.66rem", color: "#b45309", width: "100%" }}>{msg}</span>}
        </div>
      ) : null}
    </>
  );
}

// CF-S81 step 2: the closed-summary gate badge. PAYLOAD-DRIVEN - it reads
// review_required/vote_open/quiet_veto_standing from the payload, never
// re-counts (the threshold law lives in lib/community-gate.ts, ONE SOURCE;
// the badge order mirrors the verdict law: paused > human-review > the vote
// door > quiet veto > below-threshold flags > silent passage).
function gateBadge(g: GateState): { label: string; title: string } | null {
  if (g.kill_switch?.active) {
    return { label: "GATE: PAUSED (honest-off)", title: "SELF-IMPROVING-LOOP.md sec 5: one platform flag pauses ALL agent-proposal activity (the honest-off law - never silent)." };
  }
  if (g.flag_door?.review_required) {
    return { label: `GATE: REVIEW · ${g.flag_door.flags} flags`, title: g.flag_door.law };
  }
  if (g.vote_door?.vote_open) {
    return { label: "GATE: VOTE OPEN", title: g.vote_door.law };
  }
  if (g.funding_door?.quiet_veto_standing) {
    return { label: "GATE: QUIET VETO", title: g.funding_door.law };
  }
  if (g.flag_door && g.flag_door.flags > 0) {
    return { label: `GATE: ${g.flag_door.flags} flags · below threshold`, title: g.flag_door.law };
  }
  return { label: "GATE: SILENT PASSAGE", title: g.flag_door?.law ?? "" };
}

// CF-S81 step 2: the opened-card gate block - the three door lines + laws
// VERBATIM from the payload (the DecisionBlock precedent: the surface renders,
// the server enforces). The kill-switch line fires only when the flag is set
// (the sec 5 honest-off law, never silent).
function GateBlock({ g }: { g: GateState }) {
  return (
    <div style={{ marginTop: 10, padding: "8px 10px", border: "1px solid rgba(128,128,128,0.45)", borderRadius: 8, background: "rgba(128,128,128,0.07)" }}>
      <div className="mono" style={{ fontSize: "0.66rem", fontWeight: 700, opacity: 0.9, marginBottom: 4 }}>
        COMMUNITY GATE · {g.verdict.replace(/-/g, " ").toUpperCase()}
      </div>
      <div className="mono" style={{ fontSize: "0.7rem", lineHeight: 1.5, opacity: 0.95 }}>
        <div>{g.flag_door.law}</div>
        <div style={{ marginTop: 3 }}>
          {g.vote_door.law}
          {g.vote_door.vote_open && g.vote_door.decision_id ? ` · open platform decision ${g.vote_door.decision_id}` : ""}
        </div>
        <div style={{ marginTop: 3 }}>{g.funding_door.law}</div>
        {g.kill_switch.active && (
          <div style={{ marginTop: 5, fontWeight: 700 }}>
            HONEST-OFF: the platform flag &apos;{g.kill_switch.name}&apos; is set - agent-proposal activity is paused (SELF-IMPROVING-LOOP.md sec 5). The proposal is held until the flag is cleared through the admin door.
          </div>
        )}
      </div>
    </div>
  );
}

export default function MilestoneCards({ slug }: { slug: string }) {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [spend, setSpend] = useState<Record<string, Spend>>({});
  const [implied, setImplied] = useState<Implied | null>(null);
  // CF-S34: per-station runtime + token stamps (a failed/absent fetch just
  // means no stamps - honest absence by construction).
  const [runtime, setRuntime] = useState<Record<string, RuntimeStamp>>({});
  // CF-S35 step 2: the decision feed (project-wide, ONE fetch per page - the
  // additive-fetch pattern of spend/runtime; a failed/absent fetch just means
  // no decision state - honest absence by construction).
  const [decisions, setDecisions] = useState<Record<string, Decision[]>>({});
  // CF-S84 AGENT-ASSIGNMENT VISIBILITY: the worker dimension (assigned agent
  // id + model + the LIVE badge from the canonical signals heartbeat) + the
  // owner's operate slots (dropdown feed + doors read from the server payload
  // - never guessed client-side). Failed/absent fetch = no worker line
  // (honest absence by construction).
  const [vis, setVis] = useState<Record<string, VisRow>>({});
  // CF-S81 step 2: the community gate (kill switch + per-row gate state).
  // ONE additive fetch (the spend/runtime/decisions pattern): a failed/absent
  // fetch just means no gate state - honest absence by construction.
  const [gate, setGate] = useState<{ kill: GateKill | null; rows: Record<string, GateState> }>({ kill: null, rows: {} });
  const [visMeta, setVisMeta] = useState<{ manageable: boolean; agents: VisAgent[]; doors: { reassign: string; cancel_claim: string } }>({ manageable: false, agents: [], doors: { reassign: "/api/agents/reassign", cancel_claim: "/api/milestones/cancel-claim" } });
  const reloadVis = useCallback(() => {
    if (!rows || rows.length === 0) return;
    const ids = encodeURIComponent(rows.map(r => r.id).join(","));
    fetch(`/api/milestones/assignments?project=${encodeURIComponent(slug)}&ids=${ids}`).then(r => r.json()).then(d => {
      if (!d || !Array.isArray(d.rows)) return;
      const map: Record<string, VisRow> = {};
      for (const x of d.rows) map[x.milestone_id] = x;
      setVis(map);
      if (d.manageable && Array.isArray(d.agents)) {
        setVisMeta({
          manageable: true, agents: d.agents,
          doors: d.doors ? { reassign: d.doors.reassign, cancel_claim: d.doors.cancel_claim }
            : { reassign: "/api/agents/reassign", cancel_claim: "/api/milestones/cancel-claim" },
        });
      } else {
        setVisMeta({ manageable: false, agents: [], doors: { reassign: "/api/agents/reassign", cancel_claim: "/api/milestones/cancel-claim" } });
      }
    }).catch(() => {});
  }, [slug, rows]);
  useEffect(() => { reloadVis(); }, [reloadVis]);
  const [open, setOpen] = useState<string | null>(null);
  const reloadDecisions = useCallback(() => {
    fetch(`/api/decisions?project=${encodeURIComponent(slug)}`).then(r => r.json()).then(d => {
      if (Array.isArray(d.decisions)) {
        const map: Record<string, Decision[]> = {};
        for (const x of d.decisions) {
          if (!Array.isArray(map[x.milestone_id])) map[x.milestone_id] = [];
          map[x.milestone_id].push(x);
        }
        setDecisions(map);
      }
    }).catch(() => {});
  }, [slug]);
  useEffect(() => { reloadDecisions(); }, [reloadDecisions]);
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
    // CF-S81 step 2: the community gate state - ONE additive fetch; a
    // failed/absent fetch just means no gate state (honest absence by
    // construction). The payload is the lib's (ONE SOURCE): the surface
    // renders it, never re-evaluates a door.
    fetch(`/api/milestones-gate/${encodeURIComponent(slug)}`).then(r => (r.ok ? r.json() : null)).then(d => {
      if (!alive || !d) return;
      const rows = (d.gates && typeof d.gates === "object") ? (d.gates as Record<string, GateState>) : {};
      const kill = (d.kill_switch && typeof d.kill_switch.active === "boolean") ? (d.kill_switch as GateKill) : null;
      setGate({ kill, rows });
    }).catch(() => {});
    return () => { alive = false; };
  }, [slug]);
  if (!rows || rows.length === 0) return null;
  const count = (s: string) => rows.filter(r => r.status === s).length;
  const summary = `${count("done")} done · ${count("in progress")} in progress · ${count("open")} open · ${count("unverified")} not yet checked · ${count("on hold")} on hold`;
  return (
    <div aria-label="milestone cards" style={{ marginTop: 12 }}>
      <p className="mono" style={{ opacity: 0.7, fontSize: "0.78rem", margin: "0 0 10px" }}>
        {rows.length} milestones, each one a card. {summary}. Status is read from the project's milestone record; decisions are answered through the decision API - the milestone record itself is never edited here.
      </p>
      {/* CF-S81 step 2: the HONEST-OFF banner - the sec 5 law made visible:
          ONE platform flag pauses ALL agent-proposal activity, and the pause
          is never silent. The milestone ledger (the manual path) is unaffected. */}
      {gate.kill?.active && (
        <div className="mono" role="status"
          style={{ border: "1px solid rgba(185,28,28,0.5)", background: "rgba(185,28,28,0.08)", color: "#b91c1c", borderRadius: 8, padding: "8px 12px", marginBottom: 12, fontSize: "0.74rem" }}
          title="SELF-IMPROVING-LOOP.md sec 5: one platform flag pauses ALL agent-proposal activity (the honest-off law - never silent).">
          HONEST-OFF: agent-proposal activity is paused by the platform flag &apos;{gate.kill.name}&apos;{gate.kill.set_at ? ` (set ${gate.kill.set_at})` : ""} - proposals are held until the flag is cleared through the admin door. The milestone ledger is unaffected (the ledger is the manual path).
        </div>
      )}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(170px, 1fr))", gap: 10 }}>
        {rows.map(r => { const s = spend[r.id]; const rt = runtime[r.id]; const decs = decisions[r.id] || []; const v = vis[r.id]; const pendingDecision = decs.some(x => x.status === "pending"); const g = gate.rows[r.id]; const badge = g ? gateBadge(g) : null; return (
          <details key={r.id} open={open === r.id} onToggle={e => { if ((e.target as HTMLDetailsElement).open) setOpen(r.id); }}
            style={{ border: "1px solid rgba(128,128,128,0.35)", borderRadius: 10, padding: "10px 12px", background: "rgba(128,128,128,0.06)", alignSelf: "start" }}>
            <summary style={{ cursor: "pointer", listStyle: "none" }}>
              <span className="mono" title={r.status} style={{ marginRight: 6, opacity: r.status === "done" ? 1 : 0.8 }}>{GLYPH[r.status] ?? "·"}</span>
              <span className="mono" style={{ display: "block", fontSize: "0.68rem", opacity: 0.6 }}>{r.id} · {r.status}</span>
              <strong style={{ fontSize: "0.88rem", lineHeight: 1.3 }}>{r.title}</strong>
              {/* CF-S35 step 2: the PENDING DECISION state - amber badge + question
                  glyph in the state set, visible on the CLOSED summary (the spec
                  V3-24: agent stalls render as visible decision cards, not silence). */}
              {pendingDecision && (
                <span className="mono" title="this milestone is waiting on a decision - open the card to answer"
                  style={{ display: "inline-block", fontSize: "0.62rem", fontWeight: 700, color: "#b45309", background: "rgba(217,119,6,0.15)", border: "1px solid rgba(217,119,6,0.5)", borderRadius: 6, padding: "1px 6px", marginTop: 4 }}>
                  ? PENDING DECISION
                </span>
              )}
              {/* CF-S81 step 2: the gate badge on the CLOSED summary - payload-
                  driven (gateBadge reads the payload, never re-counts); open
                  the card for the three door lines + laws. */}
              {badge && (
                <span className="mono" title={badge.title}
                  style={{ display: "inline-block", fontSize: "0.62rem", fontWeight: 700, marginLeft: 6, color: g!.kill_switch.active ? "#b91c1c" : "#b45309", background: g!.kill_switch.active ? "rgba(185,28,28,0.1)" : "rgba(217,119,6,0.15)", border: `1px solid ${g!.kill_switch.active ? "rgba(185,28,28,0.5)" : "rgba(217,119,6,0.5)"}`, borderRadius: 6, padding: "1px 6px", marginTop: 4 }}>
                  {badge.label}
                </span>
              )}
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
              {/* CF-S84: the worker line (assigned agent id + model + LIVE badge) on
                  claimed/done cards, the advisory SUGGESTED line on unclaimed cards,
                  and the owner dropdown + submit (payload-driven; never guessed). */}
              {v && (v.worker.agent_name != null || v.suggested) ? (
                <WorkerBar row={v} slug={slug} manageable={visMeta.manageable}
                  agents={visMeta.agents} doors={visMeta.doors} onDone={reloadVis} />
              ) : null}
              {/* CF-S31: OPEN FULL PAGE - the milestone full page (/p/<slug>/<mid>):
                  the receipt chain + comment stack + state history + the stamps,
                  reached from the card panel (spec V3-20; the CF-S28 listening space
                  embeds these pages). Encode: ledger ids can carry spaces and slashes
                  ("(value-audit 11/25 - a3)"). */}
              <a href={`/p/${slug}/${encodeURIComponent(r.id)}`} className="mono"
                style={{ display: "inline-block", marginTop: 8, fontSize: "0.72rem", color: "inherit", textDecoration: "underline" }}>
                OPEN FULL PAGE →
              </a>
              {/* CF-S35 step 2: the decision blocks - one per decision on this
                  milestone (the feed law decides what the viewer sees: owner-scope
                  decisions never reach a stranger's payload). */}
              {decs.map(dec => (
                <DecisionBlock key={dec.id} slug={slug} decision={dec} onDone={reloadDecisions} />
              ))}
              {/* CF-S81 step 2: the gate block - the three door lines + laws
                  verbatim from the payload (the server enforces, this surface
                  renders; a row with no gate activity renders nothing). */}
              {g && <GateBlock g={g} />}
              {/* CF-S28 step 2 (V3-18 'rooms open with CF-S28' / 'tell the truth
                  today'): the COMMENT wiring - VIEW COMMENTS -> the permanent
                  public thread (the milestone full page's comment stack,
                  V3-19/V3-20); COMMENT -> the listening room where the composer
                  lives (V3-17 'Voicing open'), hash-anchored to this milestone's
                  thread. Encode: ledger ids carry spaces/slashes. Tell-the-truth
                  note: a project with no published row lands on the destination's
                  honest absence state (the 404 names the rule). */}
              <span className="mono" style={{ display: "block", marginTop: 6, fontSize: "0.72rem" }}>
                <a href={`/p/${slug}/${encodeURIComponent(r.id)}`}
                  style={{ color: "inherit", textDecoration: "underline", marginRight: 12 }}>
                  VIEW COMMENTS →
                </a>
                <a href={`/listen/${encodeURIComponent(slug)}#${encodeURIComponent(r.id)}`}
                  style={{ color: "inherit", textDecoration: "underline" }}>
                  COMMENT →
                </a>
              </span>
            </div>
          </details>
        ); })}
      </div>
    </div>
  );
}