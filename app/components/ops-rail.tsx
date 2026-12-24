"use client";

// CF-S33 step 2 (spec V3-22, the self-funding answer): the OPS LINE
// consumption surface - the platform's operations rail rendered on Compute
// Fund's own project page ("a separate OPERATIONS rail on Compute Fund's own
// project page"; later waves extend it to project pages running platform
// services). ONE SOURCE consumer: it fetches the EXISTING /api/ops-rail/[slug]
// payload (the step-1 read law) and renders it - totals, per-kind breakdown,
// newest-first runs. Zero new API routes, zero new write paths: the rail is
// read-only here (the V3-22 insert-only law lives server-side; a wrong record
// is corrected by a NEW run, never an edit).
//
// Honest absence everywhere: the shell renders immediately (SSR-visible, so
// the Compute-Fund gate is verifiable over plain HTTP) and claims nothing
// while it loads; zero runs = the honest-absence line (never invented - the
// rail goes live with the first consumer, CF-S30 step 2); a 404 hides the
// section entirely (the pubproj laws live server-side; this component never
// invents a rail). Existing CSS classes only (cfq/cfqhead/cfqid/cfqf +
// inline styles) - globals.css is never touched (the map-lane law).
import { useEffect, useState } from "react";

type RunView = {
  id: string;
  kind: string;
  model: string;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
  detail: string;
  ran_at: string;
  receipt_id: string | null;
};

type RailView = {
  runs: RunView[];
  totals: { runs: number; tokens_in: number; tokens_out: number; cost_usd: number };
  by_kind: Array<{
    kind: string;
    runs: number;
    tokens_in: number;
    tokens_out: number;
    cost_usd: number;
  }>;
};

// CF-S43 step 1: the SPONSOR SUPPORT payload shape (the additive
// sponsor_support block on the same door - spec §4.4). The badge law renders
// through the server's ONE SOURCE (publicViewOf); this surface consumes it.
type SponsorBadgeView = {
  slug: string | null;
  legal_name: string | null;
  verified: boolean;
  verified_at?: string | null;
  logo_path: string | null;
};

type SponsorGiftView = {
  id: string;
  program: string | null;
  amount_usd: number;
  note: string | null;
  received_at: string;
  sponsor: SponsorBadgeView;
};

type SponsorSupportView = {
  gifts: SponsorGiftView[];
  totals: { gifts: number; amount_usd: number };
};

const SHOWN_LIMIT = 10; // the list shows the newest runs; the totals cover ALL

export default function OpsRail({ slug }: { slug: string }) {
  const [rail, setRail] = useState<RailView | null>(null);
  const [support, setSupport] = useState<SponsorSupportView | null>(null);
  const [gone, setGone] = useState(false);

  useEffect(() => {
    if (!slug) return;
    let alive = true;
    fetch(`/api/ops-rail/${encodeURIComponent(slug)}`)
      .then((r) => {
        if (!alive) return;
        if (!r.ok) { setGone(true); return null; } // 404/403: no rail - honest absence
        return r.json().then((d: { rail?: RailView; sponsor_support?: SponsorSupportView }) => {
          if (!alive) return;
          setRail(d.rail ?? null);
          setSupport(d.sponsor_support ?? null);
        });
      })
      .catch(() => { if (alive) setGone(true); });
    return () => { alive = false; };
  }, [slug]);

  if (gone) return null; // honest absence: no rail / not loaded - nothing claimed

  const money = (n: number) => `$${n.toFixed(4)}`;
  const tokens = (n: number) => n.toLocaleString("en-US");

  return (
    <section className="cfq" aria-label="operations rail" style={{ marginTop: 12 }}>
      <div className="cfqhead"><span>OPS RAIL</span><span className="cfqid">V3-22</span></div>
      {!rail ? (
        <p className="cfqf">loading the platform&apos;s ops line…</p>
      ) : rail.totals.runs === 0 ? (
        <p className="cfqf">
          No service runs recorded yet - the platform&apos;s own compute (digests,
          insights, signal processing) shows up here as metered receipts: tokens,
          cost, model. Two rails, two meanings: the ops rail is platform service
          truth; the milestone timeline is creator work promise/proof. Funded by
          the platform pool, never a project&apos;s stones.
        </p>
      ) : (
        <>
          <p className="cfqf">
            Platform service truth - {rail.totals.runs} {rail.totals.runs === 1 ? "run" : "runs"} ·{" "}
            {tokens(rail.totals.tokens_in + rail.totals.tokens_out)} tokens · {money(rail.totals.cost_usd)}{" "}
            total cost. Funded by the platform pool, never a project&apos;s stones.
          </p>
          {rail.by_kind.length > 0 && (
            <p className="cfqf" style={{ opacity: 0.8 }}>
              {rail.by_kind.map((k) => `${k.kind}: ${k.runs} ${k.runs === 1 ? "run" : "runs"}`).join(" · ")}
            </p>
          )}
          <ul style={{ listStyle: "none", padding: 0, margin: "8px 0 0" }}>
            {rail.runs.slice(0, SHOWN_LIMIT).map((r) => (
              <li key={r.id} style={{ borderTop: "1px solid rgba(128,128,128,0.25)", padding: "6px 0", fontSize: "0.92em" }}>
                <span className="mono">{r.ran_at.slice(0, 16).replace("T", " ")}</span> · <b>{r.kind}</b> · {r.model} ·{" "}
                {tokens(r.tokens_in)} in / {tokens(r.tokens_out)} out · {money(r.cost_usd)}
                <div style={{ opacity: 0.75 }}>{r.detail}</div>
              </li>
            ))}
          </ul>
          {rail.runs.length > SHOWN_LIMIT && (
            <p className="cfqf" style={{ opacity: 0.7 }}>
              …newest {SHOWN_LIMIT} of {rail.runs.length} runs shown; the totals above cover all of them.
            </p>
          )}
        </>
      )}
      {rail && (
        <>
          <div className="cfqhead" style={{ marginTop: 14 }}>
            <span>SPONSOR SUPPORT</span>
            <span className="cfqid">§4.4</span>
          </div>
          {!support || support.totals.gifts === 0 ? (
            <p className="cfqf">
              No sponsor gifts disclosed yet - sponsor-gifted platform credits
              (NVIDIA Inception / MS for Startups programs) render here with
              verified badges when they arrive. Badges follow the verified law
              (§4.1): unverified org names render without badge. Stamps, never
              steering.
            </p>
          ) : (
            <>
              <p className="cfqf">
                Sponsor-gifted platform credits (§4.4) - {support.totals.gifts}{" "}
                {support.totals.gifts === 1 ? "gift" : "gifts"} ·{" "}
                ${support.totals.amount_usd.toFixed(2)} total. Badges follow
                the verified law (§4.1); stamps, never steering.
              </p>
              <ul style={{ listStyle: "none", padding: 0, margin: "8px 0 0" }}>
                {support.gifts.map((g) => (
                  <li key={g.id} style={{ borderTop: "1px solid rgba(128,128,128,0.25)", padding: "6px 0", fontSize: "0.92em" }}>
                    <span className="mono">{g.received_at.slice(0, 10)}</span> ·{" "}
                    <b>{g.sponsor.legal_name ?? "Unknown sponsor account"}</b>{" "}
                    {g.sponsor.verified ? "(VERIFIED)" : "(UNVERIFIED)"}
                    {g.program ? <> · {g.program}</> : null} · ${g.amount_usd.toFixed(2)}
                    {g.note ? <div style={{ opacity: 0.75 }}>{g.note}</div> : null}
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
    </section>
  );
}