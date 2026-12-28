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
    <section aria-label="money lane" className="cf0-dash-section">
      <h2 className="cf0-dash-h2">Money lane</h2>
      <p className="mono cf0-dash-meta">
        BURN = metered usage - releases nothing by itself. PROOF = receipts - what funding releases on. Usage is cost; receipts are value; funding follows value.
      </p>

      <div className="cf0-dash-stats">
        <div className="cf0-agentcard">
          <div className="mono cf0-dash-statl">BURN (metered usage)</div>
          <div className="cf0-dash-statv">{money2(fin.burn.metered_cost_usd)}</div>
          <div className="mono cf0-dash-statl">
            {fin.burn.metered_runs} metered run{fin.burn.metered_runs === 1 ? "" : "s"}
            {fin.burn.unpriced_runs > 0 ? ` · ${fin.burn.unpriced_runs} unpriced (honest)` : ""}
            {" · receipts basis "}{money2(fin.burn.receipts_cost_usd)}
          </div>
        </div>
        <div className="cf0-agentcard">
          <div className="mono cf0-dash-statl">PROOF (releases on this)</div>
          <div className="cf0-dash-statv">{money2(fin.proof.receipts_value_usd)}</div>
          <div className="mono cf0-dash-statl">
            {fin.proof.receipts_runs} receipt run{fin.proof.receipts_runs === 1 ? "" : "s"} · {fin.proof.delivered_milestones} delivered
          </div>
        </div>
        <div className="cf0-agentcard">
          <div className="mono cf0-dash-statl">POOLED FUND</div>
          <div className="cf0-dash-statv">{money2(fin.fund.available)}</div>
          <div className="mono cf0-dash-statl">
            given {money2(fin.fund.given)} · spent {money2(fin.fund.spent)}
          </div>
        </div>
        <div className="cf0-agentcard">
          <div className="mono cf0-dash-statl">KEYS (scoped; hashes only)</div>
          {fin.keys.length === 0 ? (
            <div className="mono cf0-dash-cardmeta">
              none yet - mint at /api/gateway/key (the raw key is shown once, at mint)
            </div>
          ) : (
            <div className="mono cf0-dash-cardmeta">
              {fin.keys.map(k => (
                <div key={k.id}>
                  {k.label || k.id} · {k.models.length > 0 ? k.models.join(", ") : "allowlist empty"} · {k.created_at.slice(0, 10)}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <h3 className="cf0-dash-h3">Buckets</h3>
      {fin.rows.filter(r => r.budget).length === 0 ? (
        <p className="mono cf0-dash-meta">
          No budget buckets yet - a row's budget is set at claim (POST /api/budget; suggested split rides cost data).
        </p>
      ) : (
        <div className="cf0-dash-list-tight">
          {fin.rows.filter(r => r.budget).map(r => {
            const b = r.budget!;
            return (
              <div key={r.id} className="cf0-agentcard">
                <div className="mono cf0-dash-cardmeta">
                  {r.id} · {r.title} {r.state ? `· ${r.state}` : ""}
                  {r.worker && r.worker.agent_name
                    ? ` · AGENT ${r.worker.agent_name}${r.worker.model ? ` (${r.worker.model})` : ""}${r.worker.live ? " · LIVE" : ""} `
                    : r.suggested
                      ? ` · suggested (advisory): ${r.suggested.model}`
                      : ""}
                </div>
                <div className="mono cf0-dash-cardmeta">
                  total {money2(b.buckets.total_usd)} · planning {money2(b.buckets.planning_usd)} / execution {money2(b.buckets.execution_usd)} ·
                  burn plan {money2(b.spend.planning_usd)} exec {money2(b.spend.execution_usd)} ({b.spend.runs} run{b.spend.runs === 1 ? "" : "s"})
                </div>
                <div className="mono cf0-dash-cardmeta">
                  CAP: {capBadges[b.cap.state]} · {money2(b.cap.spent_usd)} / {money2(b.cap.cap_usd)}
                  ({Math.round((b.cap.cap_usd > 0 ? b.cap.spent_usd / b.cap.cap_usd : 1) * 100)}%)
                  {b.cap.state === "paused" ? " - no silent burn; top up to continue" : b.cap.state === "warning" ? " - near cap" : ""}
                </div>
                <div className="cf0-dash-topup">
                  <input
                    aria-label={"top-up amount for " + r.id}
                    className="mono cf0-dash-topup-in" type="text" value={add} onChange={e => setAdd(e.target.value)}
                  />
                  <button type="button" className="mono cf0-editbtn" disabled={busy}
                    onClick={() => topUp(r.id)}>
                    TOP UP
                  </button>
                  <span className="mono cf0-dash-statl">{b.cap.note}</span>
                </div>
              </div>
            );
          })}
        </div>
      )}
      {flash && (
        <div className="mono cf0-dash-meta">{flash}</div>
      )}
      <p className="mono cf0-dash-meta">
        {fin.top_up.note}
      </p>
    </section>
  );
}
