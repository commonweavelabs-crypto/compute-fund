"use client";
// Transit Lab embed (v1.1 approved design of record): the lab transit map as a
// toggleable FULL MAP view of Compute Fund's REAL milestone ledger, one project,
// one line, no forks. The iframe is OUR static same-origin asset (no user
// input, no cross-page scripts), so it is NOT sandboxed — but it still talks
// to the module purely over postMessage:
//   iframe -> {type:'cf-transit-ready'}      (DOM up, parent may inject)
//   parent -> {type:'cf-transit-data', data} (DATA replaces the sample wholesale)
// The dynamic law: the payload is re-sent on every window focus so a reloaded
// or re-rendered iframe never sits on stale data.
import { useEffect, useMemo, useRef } from "react";

// The API station shape (subset needed here): id, title, state, mark?, note?,
// receipts [], record{ledger_status,set_by?}
export type Station = {
  id: string;
  title: string;
  state: string;
  mark?: string | null;
  note?: string | null;
  receipts?: unknown;
  record?: { ledger_status?: string | null; set_by?: string | null };
};

const PROJECT = {
  id: "compute-fund",
  name: "COMPUTE FUND",
  color: "#5cff9d",
  kind: "original",
  oneLiner: "the fund itself — every milestone on the line",
  claimState: "claimed",
  credits: null, // the ledger carries no credit figures — the map shows '—'
};

type Proof = { label?: string | null; url?: string | null; ref?: string | null; proof?: string | null };

function proofLinks(receipts: unknown): Array<{ proof: string }> {
  if (!Array.isArray(receipts)) return [];
  const out: Array<{ proof: string }> = [];
  receipts.forEach((r: unknown) => {
    if (typeof r === "string" && r.trim()) out.push({ proof: r.trim() });
    else if (r && typeof r === "object") {
      const o = r as Proof;
      const u = o.url || o.ref || o.proof || (typeof o.label === "string" && /^https?:\/\//.test(o.label) ? o.label : null);
      if (u && /^https?:\/\//.test(u)) out.push({ proof: u });
    }
  });
  // dedupe identical links; the ledger repeats the same proof per entry
  const seen = new Set<string>();
  return out.filter((x) => (seen.has(x.proof) ? false : (seen.add(x.proof), true)));
}

// API stations -> lab DATA schema. State mapping: planned stays planned;
// mark==='unverified' downgrades to planned + carries the note (position is
// computed from the ORDINAL index — __ord — never from an invented date).
export function toLabData(stations: Station[]): unknown {
  return {
    meta: {
      title: "COMPUTE FUND — PROJECT TRANSIT MAP",
      note: "LIVE LEDGER: docs/MILESTONES.md via /api/milestones/compute-fund. Position is ledger order (the ledger carries no dates); nothing is invented.",
    },
    projects: [PROJECT],
    forks: [],
    interchanges: [],
    milestones: stations.map((s, i) => {
      const unverified = s.mark === "unverified";
      const state = s.state === "delivered" || s.state === "claimed" || s.state === "planned" || s.state === "abandoned"
        ? (unverified ? "planned" : s.state)
        : "planned";
      const notes = [s.note].filter(Boolean) as string[];
      if (unverified) notes.unshift(s.note ? s.note + " (unverified)" : "unverified");
      return {
        id: s.id,
        projectId: "compute-fund",
        title: s.title,
        state,
        budget: null,
        __ord: i,
        note: notes.join(" — ") || null,
        setBy: s.record?.set_by ? { by: String(s.record.set_by) } : null,
        receipts: proofLinks(s.receipts),
        outputs: [],
      };
    }),
  };
}

// Cache-buster: bump this integer whenever the copy at
// public/transit-lab/index.html changes (v2 = script-splice repair + LOCK/
// center-zoom + single-lens search hide + 620px frame; v3 = v1.5 state-color
// schema + ranked ledger layout/TODAY + clock badge + lock-to-axis V3-2;
// v4 = S18 moving dotted-WHITE TODAY line + running claimed arc + S17
// milestone search — the search now works in single-lens, so the old
// body.single-lens search-hide rule is gone).
// v5 = S19: controls regroup (VIEW/TIME/MAP/DATA/tools group bar), 260px
// milestone search, grid-unit LOD tooltip (V3-3 is a later build), V3-6 peak
// halo on the LAST DELIVERED stone.
// v6 = V3-7 locked default view (wheel=timeline scroll, full-height TODAY @40%,
// 16-step zoom, re-lands on every applyData) + zoom badge + V3-8 ranked
// step-range grid/labels + cluster LOD (screen-space overlays outside the
// zoom transform).
// v7 = V3-13: overdue planned stones — faded ring + 'DUE PASSED' tick + panel
// 'OVERDUE - awaiting funding' badge + honest three-dates block (module edits
// only; the payload shape here is unchanged).
const VERSION = 7;

export default function TransitLabEmbed({ stations }: { stations: Station[] }) {
  const frameRef = useRef<HTMLIFrameElement | null>(null);
  const payload = useMemo(() => JSON.stringify(toLabData(stations)), [stations]);
  const payloadRef = useRef(payload);
  payloadRef.current = payload;

  const send = () => {
    const w = frameRef.current?.contentWindow;
    // envelope: the lab bridge filters on {type:'cf-transit-data', data}
    if (w) w.postMessage({ type: "cf-transit-data", data: JSON.parse(payloadRef.current) as unknown }, "*");
  };

  useEffect(() => {
    const onMsg = (e: MessageEvent) => {
      const d = e.data as { type?: string } | null;
      if (!d || d.type !== "cf-transit-ready") return;
      send();
      if (retryRef.current) window.clearInterval(retryRef.current);
    };
    // Send-probe: the iframe may load BEFORE this effect attaches its ready
    // listener (local file = instant). Post on mount plus a short retry
    // ladder; the iframe's applyData is idempotent, duplicates are harmless.
    const retryRef = { current: 0 as unknown as ReturnType<typeof setInterval> | null };
    send();
    let n = 0;
    const iv = setInterval(() => {
      n += 1;
      send();
      if (n >= 6) {
        window.clearInterval(iv);
        retryRef.current = null;
      }
    }, 500);
    retryRef.current = iv as unknown as ReturnType<typeof setInterval>;
    // the dynamic law: re-send whenever the window regains focus
    window.addEventListener("message", onMsg);
    window.addEventListener("focus", send);
    window.addEventListener("resize", send);
    return () => {
      window.clearInterval(iv);
      window.removeEventListener("message", onMsg);
      window.removeEventListener("focus", send);
      window.removeEventListener("resize", send);
    };
  }, []);

  return (
    <iframe
      ref={frameRef}
      src={`/transit-lab/index.html?v=${VERSION}`}
      title="Compute Fund full transit map (lab v1.1)"
      className="cft-lab-frame"
      style={{ width: "100%", maxWidth: "100%", height: 620, border: 0, borderRadius: 10, background: "#0c1013", display: "block" }}
      onLoad={send}
    />
  );
}
