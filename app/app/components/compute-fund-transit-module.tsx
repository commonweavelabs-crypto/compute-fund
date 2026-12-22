"use client";
// COMPUTE FUND transit-module (CF-S12, placement-law exception): the ONLY
// home-page map. An enclosed, windowed card near the featured/home content:
// the Compute Fund transit line above the TEXT + CSS wordmark (the header-mark
// law — no image logo). MODULAR LAW: this module is removable by deleting
// this file plus its single mount line in app/app/page.tsx — nothing else
// changes. It renders only when Compute Fund's roadmap_source is set (the
// inner TransitMap returns null otherwise).
import TransitMap from "./transit-map";
import Link from "next/link";
import { useEffect, useState } from "react";

const SLUG = "compute-fund";

export default function ComputeFundTransitModule() {
  const [ready, setReady] = useState(false);
  // The module only exists if the ledger serves stations; probe the same
  // payload the map uses so an empty board removes the card, not a stub.
  useEffect(() => {
    fetch(`/api/milestones/${SLUG}`)
      .then(r => (r.ok ? r.json() : null))
      .then((d: { source: string | null; stations?: unknown[] } | null) => {
        if (d && d.source !== null && Array.isArray(d.stations) && d.stations.length > 0) setReady(true);
      })
      .catch(() => {});
  }, []);
  if (!ready) return null;
  return (
    <section className="cft-module cf0-section" aria-label="compute fund milestone transit map">
      <div className="cft-module-card">
        <div className="cft-module-map">
          <TransitMap slug={SLUG} compact />
        </div>
        <div className="cft-module-mark">
          <Link href={`/project/${SLUG}`} className="cft-wordmark">
            <span className="cft-wordmark-sig" aria-hidden="true">▚</span>
            <b>COMPUTE&nbsp;FUND</b>
          </Link>
          <p className="cft-wordmark-sub mono">every stone on the line — fund the compute, see the receipts</p>
        </div>
      </div>
    </section>
  );
}
