"use client";
// COMPUTE FUND transit-module (CF-S12, placement-law exception): the ONLY
// home-page map. An enclosed, windowed card near the featured/home content:
// an inset GRAPHIC map square (the rail, dots per milestone, computed layout,
// Gui 2026-12-22: "another square inside of that card with the actual map")
// ABOVE the existing scrollable milestone bar, then the TEXT + CSS wordmark
// (the header-mark law — no image logo). MODULAR LAW: this module is removable
// by deleting this file plus its single mount line in app/app/page.tsx —
// nothing else changes. It renders only when Compute Fund's roadmap_source is
// set (the inner TransitMap returns null otherwise).
import TransitMap from "./transit-map";
import TransitLabEmbed from "./transit-lab-embed";
import Link from "next/link";
import { useEffect, useState } from "react";

const SLUG = "compute-fund";

// V3-6 card furniture: FOLLOW + SHARE + the honest credit chip. Numbers come
// only from /api/pubproj/compute-fund (budget_credits = available,
// funded_usd = given); a missing number renders '-' — never invented.
type Funding = { available: string; given: string };

function fmtNum(n: unknown): string {
  return typeof n === "number" ? String(n) : "-";
}

type Station = {
  id: string;
  title: string;
  state: string;
  color?: string | null;
  mark?: string | null;
  note?: string | null;
};

const STATE_ORDER: Record<string, number> = {
  delivered: 0,
  claimed: 1,
  abandoned: 2,
  planned: 3,
};

// The rail: dots evenly spaced in LEDGER ORDER (time moves forward, the v2
// visual law), each dot a state color from the CSS layer, <title> tooltip.
function MiniRail({ stations }: { stations: Station[] }) {
  const n = stations.length;
  if (!n) return null;
  // Same ranked order as the v1.5 module: ran (left) -> today -> horizon.
  const RANK: Record<string, number> = { delivered: 0, failed: 1, cancelled: 2, abandoned: 3, claimed: 4, planned: 5, proposed: 6 };
  const ordered = stations
    .map((s, i) => ({ s, i }))
    .sort((a, b) => (RANK[a.s.state] ?? 9) - (RANK[b.s.state] ?? 9) || a.i - b.i)
    .map((x) => x.s);
  const W = 1000;
  const H = 96;
  const pad = 14;
  const step = n > 1 ? (W - pad * 2) / (n - 1) : 0;
  const y = 46;
  const claimedCount = ordered.filter((s) => s.state === "claimed").length;
  const counts = STATE_ORDER;
  return (
    <div className="cft-map-inset" role="img" aria-label="Milestone transit rail: every ledger milestone as a dot on the line, delivered in green">
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="cft-map-svg" aria-hidden="true">
        <line className="cft-map-rail" x1={pad} y1={y} x2={W - pad} y2={y} />
        {ordered.map((s, i) => {
          const cx = n > 1 ? pad + i * step : W / 2;
          const st = s.state in counts ? s.state : "planned";
          const cls =
            st === "delivered" ? "cft-dot cft-dot-delivered"
            : st === "claimed" ? "cft-dot cft-dot-claimed"
            : st === "abandoned" ? "cft-dot cft-dot-abandoned"
            : "cft-dot cft-dot-planned";
          return (
            <circle key={s.id} className={cls} cx={cx} cy={y} r={st === "claimed" ? 5.5 : 4}>
              <title>{`${s.title} — ${st}${s.mark ? ` (${s.mark})` : ""}`}</title>
            </circle>
          );
        })}
        {claimedCount > 0 && (
          (() => {
            const first = ordered.findIndex((s) => s.state === "claimed");
            const cx = n > 1 ? pad + first * step : W / 2;
            return (
              <g>
                <line className="cft-map-today" x1={cx} y1={y - 16} x2={cx} y2={y + 16} />
                <text className="cft-map-today-txt" x={cx} y={y - 20} textAnchor="middle">today</text>
              </g>
            );
          })()
        )}
      </svg>
      <p className="cft-map-legend mono">
        <span className="cft-lg cft-lg-green">✓ delivered</span>
        <span className="cft-lg cft-lg-amber">locked claimed</span>
        <span className="cft-lg cft-lg-dim">○ planned</span>
        <span className="cft-lg cft-lg-red">× parked</span>
        <span className="cft-lg cft-lg-count">{n} milestones</span>
      </p>
    </div>
  );
}

export default function ComputeFundTransitModule() {
  const [ready, setReady] = useState(false);
  const [stations, setStations] = useState<Station[]>([]);
  // V3-6 furniture state: follow (signed-out = the friendly connect hint,
  // never a bare 401), share (transient COPIED, no tracking), honest credits.
  const [funding, setFunding] = useState<Funding>({ available: "-", given: "-" });
  const [following, setFollowing] = useState<boolean | null>(null);
  const [followPhase, setFollowPhase] = useState<"idle" | "busy" | "signedout">("idle");
  const [copied, setCopied] = useState(false);
  // the three-chip card toggle: CONDENSED (default: MiniRail inset + bar, the
  // original views, untouched) | FULL MAP (the lab v1.1 map, replaces BOTH) |
  // ENGINE MAP (CF-S49: the show-my-code viewer of this codebase, a same-origin
  // static asset - the modularity law is kept: this file + the mount line only)
  const [view, setView] = useState<"condensed" | "full" | "engine">("condensed");
  // The module only exists if the ledger serves stations; probe the same
  // payload the map uses so an empty board removes the card, not a stub.
  useEffect(() => {
    fetch(`/api/milestones/${SLUG}`)
      .then(r => (r.ok ? r.json() : null))
      .then((d: { source: string | null; stations?: Station[] } | null) => {
        if (d && d.source !== null && Array.isArray(d.stations) && d.stations.length > 0) {
          setStations(d.stations);
          setReady(true);
        }
      })
      .catch(() => {});
    // honest credit chip: the pubproj payload is the only source.
    fetch(`/api/pubproj/${SLUG}`)
      .then(r => (r.ok ? r.json() : null))
      .then((d: { budget_credits?: unknown; funded_usd?: unknown } | null) => {
        if (d) setFunding({ available: fmtNum(d.budget_credits), given: fmtNum(d.funded_usd) });
      })
      .catch(() => {});
    // follow state: painted from truth when the user is signed in.
    fetch(`/api/follow?slug=${SLUG}`)
      .then(r => (r.ok ? r.json() : null))
      .then((d: { following?: boolean } | null) => {
        if (d && typeof d.following === "boolean") setFollowing(d.following);
      })
      .catch(() => {});
  }, []);
  const onFollow = async () => {
    if (followPhase !== "idle") return;
    setFollowPhase("busy");
    try {
      const r = await fetch("/api/follow", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ slug: SLUG }),
      });
      if (r.status === 401) {
        setFollowPhase("signedout");
        return;
      }
      const d = (await r.json().catch(() => null)) as { following?: boolean } | null;
      if (r.ok && d) {
        setFollowing(!!d.following);
        setFollowPhase("idle");
      } else {
        setFollowPhase("idle");
      }
    } catch {
      setFollowPhase("idle");
    }
  };
  const onShare = async () => {
    try {
      await navigator.clipboard.writeText(location.origin + "/p/" + SLUG);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      /* clipboard blocked — the button stays honest: nothing claims COPIED */
    }
  };
  if (!ready) return null;
  return (
    <section className="cft-module cf0-section" aria-label="compute fund milestone transit map">
      <div className="cft-module-card">
        <div className="cft-toggle" role="group" aria-label="map view">
          <button
            type="button"
            className="cft-toggle-chip"
            aria-pressed={view === "condensed"}
            onClick={() => setView("condensed")}
          >
            CONDENSED
          </button>
          <button
            type="button"
            className="cft-toggle-chip"
            aria-pressed={view === "full"}
            onClick={() => setView("full")}
          >
            FULL MAP
          </button>
          <button
            type="button"
            className="cft-toggle-chip"
            aria-pressed={view === "engine"}
            onClick={() => setView("engine")}
          >
            ENGINE MAP
          </button>
        </div>
        {view === "engine" ? (
          <div className="cft-module-engine">
            <iframe
              src="/engine/map-viewer.html"
              title="Compute Fund engine map - the show-my-code viewer of this codebase"
              loading="lazy"
            />
            <p className="cft-module-engine-note mono">
              the live engine map - every module, edge and receipt path of this
              codebase. <Link href="/engine">showpiece page</Link>
            </p>
          </div>
        ) : view === "full" ? (
          <div className="cft-module-lab">
            <TransitLabEmbed stations={stations} />
          </div>
        ) : (
          <>
            <div className="cft-module-inset">
              <MiniRail stations={stations} />
            </div>
            <div className="cft-module-map">
              <TransitMap slug={SLUG} compact />
            </div>
          </>
        )}
        <div className="cft-furniture">
          {followPhase === "signedout" ? (
            <Link href="/login?next=/" className="cft-fhint">
              connect your GitHub to follow
            </Link>
          ) : (
            <button
              type="button"
              className="cft-fbtn"
              aria-pressed={following === true}
              onClick={onFollow}
              disabled={followPhase === "busy"}
            >
              {following === true ? "FOLLOWING" : "FOLLOW"}
            </button>
          )}
          <button type="button" className="cft-fbtn" onClick={onShare}>
            {copied ? "COPIED" : "SHARE"}
          </button>
          <span className="cft-fchip mono" aria-label="compute fund credit ledger">
            <span>CREDITS AVAILABLE: {funding.available}</span>
            <span>GIVEN: {funding.given}</span>
          </span>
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
