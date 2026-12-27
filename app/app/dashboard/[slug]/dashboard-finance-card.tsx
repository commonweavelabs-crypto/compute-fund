"use client";

// CF-S68: the MONEY-LANE card on the creator dashboard (spec
// GATEWAY-BROKER.md secs 5/7 - "burn-vs-proof, top-ups, key management - the
// smooth-feel page"). The page reads; the server computes: every number comes
// from GET /api/dashboard/<slug>/finance (lib/creator-finance - the one
// aggregator over the REAL spines: budgets + gateway metering + receipts +
// agent-registry/visibility). The top-up button rides the SHIPPED CF-S65 door
// (POST /api/budget/topup) - the only write on this card, owner-gated there.
import { useEffect, useState } from "react";

type Fin = {
  ok: boolean;
  project: { id: string; slug: string; name: string; status: string };
  fund: { given: number; spent: number; held: number; available: number };
  burn: { metered_cost_usd: number; metered_runs: number; unpriced_runs: number; receipts_cost_usd: number; note: string };
  proof: { receipts_value_usd: number; receipts_runs: number; delivered_milestones: number; note: string };
  top_up: { endpoint: string; note: string };
  keys: Array<{ id: string; label: string | null; models: string[]; created_at: string }>;
  rows: Array<{
    id: string; title: string; state: string | null;
    worker: { agent_name: string | null; model: string | null; live: boolean; source: string | null } | null;
    suggested: { model: string; runs: number; note: string } | null;
    budget: {
      buckets: { total_usd: number; planning_usd: number; execution_usd: number };
      spend: { planning_usd: number; execution_usd: number; runs: number };
      cap: { state: "open" | "warning" | "paused"; cap_usd: number; spent_usd: number; remaining_usd: number; note: string };
    } | null;
  }>;
  heartbeat: { live: boolean; age_minutes: number | null; generated_at: string | null };
};

function money2(n: number | undefined | null): string {
  const x = typeof n === "number" && Number.isFinite(n) ? n : 0;
  return x >= 0.01 || x === 0 ? `$${x.toFixed(2)}` : `$${x.toFixed(4)}`;
}

export function DashboardFinanceCard({ slug }: { slug: string }) {
  const [fin, setFin] = useState<Fin | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [add, setAdd] = useState("5.00");
  const [busy, setBusy] = useState(false);
  const [flash, setFlash] = useState<string | null>(null);

  const load = () => {
    // A failed read = no card numbers; the page never invents (honest absence).
    fetch("/api/dashboard/" + encodeURIComponent(slug) + "/finance")
      .then(r => (r.ok ? r.json() : Promise.reject(new Error("not available"))))
      .then(d => { setErr(null); setFin(d as Fin); })
      .catch(() => { setFin(null); setErr("The finance read is unavailable - the card stays empty rather than guessing."); });
  };
  void err;
  useEffect(() => {
    load();
  }, [slug]);

  // The one-click top-up: the CF-S65 door, owner-gated there. The cap state
  // recomputes on the card the moment the payload re-reads.
  async function topUp(milestoneId: string) {
    if (!fin) return;
    setBusy(true);
    setFlash(null);
    try {
      const res = await fetch(fin.top_up.endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ projectId: fin.project.id, milestoneId, add_usd: add }),
      });
      const data = (await res.json().catch(() => ({}))) as { error?: string };
      if (!res.ok) {
        setFlash(data.error || `Top-up failed (${res.status}).`);
      } else {
        setFlash("Top-up applied - the cap state re-read below.");
        load();
      }
    } catch {
      setFlash("Network error - try again.");
    } finally {
      setBusy(false);
    }
  }

  if (!fin || fin.ok !== true || !fin.project) return null;
  const capBadges: Record<string, string> = { open: "OPEN", warning: "NEAR CAP", paused: "PAUSED AT CAP" };
  return (
    <section aria-label="money lane" style={{ marginTop: 18 }}>
      <h2 style={{ fontSize: "1rem", margin: "22px 0 4px" }}>Money lane</h2>
      <p className="mono" style={{ opacity: 0.6, fontSize: "0.72rem", margin: "0 0 10px" }}>
        BURN = metered usage - releases nothing by itself. PROOF = receipts - what funding releases on. Usage is cost; receipts are value; funding follows value.
      </p>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))", gap: 10 }}>
        <div className="cf0-agentcard">
          <div className="mono" style={{ fontSize: "0.7rem", opacity: 0.7 }}>BURN (metered usage)</div>
          <div style={{ fontSize: "1.05rem", fontWeight: 700 }}>{money2(fin.burn.metered_cost_usd)}</div>
          <div className="mono" style={{ fontSize: "0.68rem", opacity: 0.75 }}>
            {fin.burn.metered_runs} metered run{fin.burn.metered_runs === 1 ? "" : "s"}
            {fin.burn.unpriced_runs > 0 ? ` · ${fin.burn.unpriced_runs} unpriced (honest)` : ""}
            {" · receipts basis "}{money2(fin.burn.receipts_cost_usd)}
          </div>
        </div>
        <div className="cf0-agentcard">
          <div className="mono" style={{ fontSize: "0.7rem", opacity: 0.7 }}>PROOF (releases on this)</div>
          <div style={{ fontSize: "1.05rem", fontWeight: 700 }}>{money2(fin.proof.receipts_value_usd)}</div>
          <div className="mono" style={{ fontSize: "0.68rem", opacity: 0.75 }}>
            {fin.proof.receipts_runs} receipt run{fin.proof.receipts_runs === 1 ? "" : "s"} · {fin.proof.delivered_milestones} delivered
          </div>
        </div>
        <div className="cf0-agentcard">
          <div className="mono" style={{ fontSize: "0.7rem", opacity: 0.7 }}>POOLED FUND</div>
          <div style={{ fontSize: "1.05rem", fontWeight: 700 }}>{money2(fin.fund.available)}</div>
          <div className="mono" style={{ fontSize: "0.68rem", opacity: 0.75 }}>
            given {money2(fin.fund.given)} · spent {money2(fin.fund.spent)}
          </div>
        </div>
        <div className="cf0-agentcard">
          <div className="mono" style={{ fontSize: "0.7rem", opacity: 0.7 }}>KEYS (scoped; hashes only)</div>
          {fin.keys.length === 0 ? (
            <div className="mono" style={{ fontSize: "0.72rem", opacity: 0.8 }}>
              none yet - mint at /api/gateway/key (the raw key is shown once, at mint)
            </div>
          ) : (
            <div className="mono" style={{ fontSize: "0.68rem", opacity: 0.8 }}>
              {fin.keys.map(k => (
                <div key={k.id}>
                  {k.label || k.id} · {k.models.length > 0 ? k.models.join(", ") : "allowlist empty"} · {k.created_at.slice(0, 10)}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <h3 style={{ fontSize: "0.9rem", margin: "14px 0 6px" }}>Buckets</h3>
      {fin.rows.filter(r => r.budget).length === 0 ? (
        <p className="mono" style={{ opacity: 0.7, fontSize: "0.76rem" }}>
          No budget buckets yet - a row's budget is set at claim (POST /api/budget; suggested split rides cost data).
        </p>
      ) : (
        <div style={{ display: "grid", gap: 8 }}>
          {fin.rows.filter(r => r.budget).map(r => {
            const b = r.budget!;
            return (
              <div key={r.id} className="cf0-agentcard">
                <div className="mono" style={{ fontSize: "0.72rem", opacity: 0.75 }}>
                  {r.id} · {r.title} {r.state ? `· ${r.state}` : ""}
                  {r.worker && r.worker.agent_name
                    ? ` · AGENT ${r.worker.agent_name}${r.worker.model ? ` (${r.worker.model})` : ""}${r.worker.live ? " · LIVE" : ""} `
                    : r.suggested
                      ? ` · suggested (advisory): ${r.suggested.model}`
                      : ""}
                </div>
                <div className="mono" style={{ fontSize: "0.72rem", marginTop: 4 }}>
                  total {money2(b.buckets.total_usd)} · planning {money2(b.buckets.planning_usd)} / execution {money2(b.buckets.execution_usd)} ·
                  burn plan {money2(b.spend.planning_usd)} exec {money2(b.spend.execution_usd)} ({b.spend.runs} run{b.spend.runs === 1 ? "" : "s"})
                </div>
                <div className="mono" style={{ fontSize: "0.72rem", marginTop: 4 }}>
                  CAP: {capBadges[b.cap.state]} · {money2(b.cap.spent_usd)} / {money2(b.cap.cap_usd)}
                  ({Math.round((b.cap.cap_usd > 0 ? b.cap.spent_usd / b.cap.cap_usd : 1) * 100)}%)
                  {b.cap.state === "paused" ? " - no silent burn; top up to continue" : b.cap.state === "warning" ? " - near cap" : ""}
                </div>
                <div style={{ marginTop: 6, display: "flex", alignItems: "center", gap: 8 }}>
                  <input
                    aria-label={"top-up amount for " + r.id}
                    className="mono" type="text" value={add} onChange={e => setAdd(e.target.value)}
                    style={{ width: 90, fontSize: "0.72rem", padding: "2px 6px", background: "rgba(128,128,128,0.08)", color: "inherit", border: "1px solid rgba(128,128,128,0.5)", borderRadius: 6 }}
                  />
                  <button type="button" className="mono" disabled={busy}
                    onClick={() => topUp(r.id)}
                    style={{ fontSize: "0.7rem", padding: "3px 10px", cursor: busy ? "wait" : "pointer", border: "1px solid rgba(128,128,128,0.5)", borderRadius: 6, background: "rgba(128,128,128,0.12)", color: "inherit" }}>
                    TOP UP
                  </button>
                  <span className="mono" style={{ fontSize: "0.66rem", opacity: 0.7 }}>{b.cap.note}</span>
                </div>
              </div>
            );
          })}
        </div>
      )}
      {flash && (
        <div className="mono" style={{ fontSize: "0.72rem", marginTop: 8 }}>{flash}</div>
      )}
      <p className="mono" style={{ opacity: 0.55, fontSize: "0.66rem", margin: "10px 0 0" }}>
        {fin.top_up.note}
      </p>
    </section>
  );
}
