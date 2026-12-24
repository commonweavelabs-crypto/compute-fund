"use client";
import { useEffect, useState } from "react";

// CF-S42 step 1: the MODEL SHARE + DONOR SHARE panels on the project page
// (SPONSOR-LEDGER-SPEC.md §1.2 + §4.3). A PURE CONSUMER of the public
// endpoint /api/project-shares/<slug> (ZERO second implementation - the
// modular law): the shares are computed server-side in lib/share-panels.ts
// over the receipts + donations spines; this component only fetches and
// renders.
// HONEST ABSENCE (the CF-S34 additive pattern): fetch failure or an empty
// window = the panel never renders - zero layout change for everyone else.
// DECAY LAW (§2): the window is displayed ('trailing N days') - nothing
// expires hidden. ANTI-CAPTURE (§3): display-only - stamps, never steering.
// THE BADGE LAW (§4.1) visible: a verified sponsor renders with the VERIFIED
// mark; an unverified org name renders WITHOUT badge/logo styling (plain text
// only - the server publicViewOf is the truth; the client never dresses up an
// unverified name). Logo images ride a later refinement - the payload carries
// logo_path for verified rows today.
type ModelRow = { model: string; runs: number; share_pct: number };
type DonorRow = {
  sponsor: { slug: string; legal_name: string; verified: boolean };
  donations: number;
  cents: number;
  share_pct: number;
};
type Shares = {
  slug: string;
  window_days: number;
  model_share: { runs_total: number; rows: ModelRow[] };
  donor_share: {
    cents_total: number;
    donations_total: number;
    rows: DonorRow[];
    other: { donations: number; cents: number; share_pct: number } | null;
  };
};

export default function SharePanels({ slug }: { slug: string }) {
  const [shares, setShares] = useState<Shares | null>(null);

  useEffect(() => {
    let on = true;
    fetch(`/api/project-shares/${encodeURIComponent(slug)}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (on && d) setShares(d as Shares);
      })
      .catch(() => {
        // honest absence: the panel never renders on failure
      });
    return () => {
      on = false;
    };
  }, [slug]);

  if (!shares) return null;
  const models = shares.model_share?.rows ?? [];
  const donors = shares.donor_share?.rows ?? [];
  const other = shares.donor_share?.other ?? null;
  if (models.length === 0 && donors.length === 0 && !other) return null; // honest absence

  return (
    <section className="cfq">
      <div className="cfqhead">
        <span>MODEL SHARE</span>
        <span className="cfqid">trailing {shares.window_days} days</span>
      </div>
      {models.length > 0 ? (
        <p className="cfqq">{models.map((m) => `${m.model} ${m.share_pct}%`).join(" · ")}</p>
      ) : (
        <p className="cfqf">No metered work in the window yet.</p>
      )}
      {(donors.length > 0 || other) && (
        <>
          <div className="cfqhead">
            <span>DONOR SHARE</span>
            <span className="cfqid">trailing {shares.window_days} days</span>
          </div>
          <p className="cfqq">
            {donors.map((d, i) => (
              <span key={d.sponsor.slug}>
                {d.sponsor.legal_name} {d.sponsor.verified ? "(VERIFIED)" : "(UNVERIFIED)"} {d.share_pct}%
                {i < donors.length - 1 || other ? " · " : ""}
              </span>
            ))}
            {other && <>Other patrons {other.share_pct}%</>}
          </p>
          <p className="cfqf">
            Display-only shares over the displayed window - stamps, never steering (anti-capture).
          </p>
        </>
      )}
    </section>
  );
}
