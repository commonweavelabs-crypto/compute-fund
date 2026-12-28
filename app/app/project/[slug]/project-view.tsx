"use client";
// Project page (v1.5): hero, CFQ panel, roadmap, funding, receipts, org record
// (CF-S21: this is now the CLIENT VIEW behind the server wrapper page.tsx —
// the wrapper owns generateMetadata; this file keeps the same UI, with slug
// passed as a prop instead of useParams, per the /stack/[slug] wrapper law.)
import MilestoneCards from "./milestone-cards";
import ListeningEntry from "../../../components/listening-entry";
import OpsRail from "../../../components/ops-rail";
import TransitMap from "../../components/transit-map";
import Link from "next/link";
import type React from "react";
import { useEffect, useState } from "react";
import { projects, orgs, ledgerSummary, type Project, type Org } from "../../../lib/data";

function daysLeft(deadline: string) {
  const d = Math.ceil((new Date(deadline).getTime() - Date.now()) / 86400000);
  return d;
}

// repo_url is free-text user data: a malformed URL must degrade the hostname
// label, never crash the page render.
function repoHost(url: string) {
  try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return "upstream"; }
}

function ProjectPageInner({ slug }: { slug: string }) {
  const [live, setLive] = useState<Project | null>(null);
  // B5 (2026-12-27, Gui-delegated): the funding mode of record from the pubproj
  // payload - the tier note renders the server's truth, never a guess.
  const [fundMode, setFundMode] = useState("");
  // B3 fix: the live mapping lives in ONE function so the fund handler can
  // refresh the board after a demo payment (the progress bar went stale).
  const mapLive = (d: any): Project => ({
    slug,
    name: d.name,
    one: d.one_liner ?? "",
    tags: [d.status ?? "active"].map((s: string) => (s === "active" ? "LIVE" : s)),
    license: (d.license ?? null) as string | null,
    raised_usd: d.funded_usd ?? 0,
    goal_usd: Number(d.budget_credits) || 500,
    tiers: [25, 100, 500],
    receipts: (d.receipts ?? []).map((r: { id: string; ts: string; model?: string; kind?: string; tokens_in?: number; tokens_out?: number; cost_usd?: number; outcome?: string }) => ({ id: r.id ?? "", ts: r.ts, project: String(slug), model: r.model ?? "", kind: (r.kind ?? "ops") as never, tokens_in: r.tokens_in ?? 0, tokens_out: r.tokens_out ?? 0, cost_usd: r.cost_usd ?? 0, outcome: (r.outcome ?? "success") as never })),
    org: "commons",
    location: "on-chain receipts",
    cfq_id: d.cfq_id ?? "CFQ-?",
    cfq_question: d.question ?? "",
    cfq_falsified_by: d.falsified_by ?? "",
    deadline: d.deadline ?? "",
    story: d.story || d.one_liner || "",
    cfr: d.cfr ?? undefined,
    repo_url: d.repo_url ?? undefined,
    links: Array.isArray(d.links) ? d.links : [],
    roadmap: Array.isArray(d.roadmap) && d.roadmap.length ? d.roadmap : [{ title: "Claim & publish the first milestone", state: "planned" as const }, { title: "Maintainer ownership verification", state: "planned" as const }],
  } as unknown as Project);
  const reloadLive = () => {
    fetch(`/api/pubproj/${slug}`)
      .then(r => (r.ok ? r.json() : null))
      .then(d => { if (d && d.name) { setLive(mapLive(d)); setFundMode(d.fund_mode ?? ""); } })
      .catch(() => {});
  };
  useEffect(() => {
    let alive = true;
    fetch(`/api/pubproj/${slug}`)
      .then(r => (r.ok ? r.json() : null))
      .then(d => {
        if (!alive || !d || !d.name) return;
        setLive(mapLive(d));
        setFundMode(d.fund_mode ?? "");
      })
      .catch(() => {});
    return () => { alive = false; };
  }, [slug]);
    const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [mounted, setMounted] = useState(false);
  useEffect(() => { setMounted(true); }, []);
  useEffect(() => {
    const id = requestAnimationFrame(() => document.documentElement.setAttribute("data-theme", theme));
    return () => cancelAnimationFrame(id);
  }, [theme]);
  const p = live ?? projects.find(x => x.slug === slug);
  // hooks BEFORE the early return — the API fetch flips p from undefined to data
  // mid-session, and a hooks-after-return layout crashes the re-render
  const [dl, setDl] = useState<number | null>(null);
  useEffect(() => { setDl(daysLeft(p?.deadline ?? "")); }, [p?.deadline]);
  // B3 fix: the tier buttons on this page were DEAD (rendered with no handler
  // -- recorded 2026-12-27). They now ride the SAME door as /p/[slug]'s panel:
  // POST /api/fund -> d.url = hosted checkout, 401 = sign-in note, ok = demo
  // note + live refresh. (The sponsor picker stays in the /p/ panel.)
  const [fundBusy, setFundBusy] = useState<string | null>(null);
  const [fundNote, setFundNote] = useState<React.ReactNode>("");
  async function fund(t: number) {
    setFundBusy(String(t));
    try {
      const res = await fetch("/api/fund", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ projectId: slug, tier: String(t) }),
      });
      const d = await res.json().catch(() => ({}));
      setFundBusy(null);
      if (res.ok && d.url) {
        // Stripe test/live mode: redirect to the hosted checkout. The webhook confirms.
        window.location.assign(d.url);
        return;
      }
      if (res.status === 401) {
        setFundNote(<>Sign in to fund this project — <a href={`/login?next=${encodeURIComponent(`/project/${slug}`)}`}>you come right back</a>.</>);
        return;
      }
      if (res.ok) {
        setFundNote(`+$${t} demo payment recorded. In live mode this is a real card charge.`);
        reloadLive();
      } else setFundNote(d.error ?? "Funding failed.");
    } catch {
      setFundBusy(null);
      setFundNote("The funding did not go through — try again in a moment.");
    }
  }
  if (!p) return (
    <main className="wrap" style={{ padding: "80px 20px" }}>
      <h1 className="nf">No such project (yet).</h1>
      <p className="onedim"><Link href="/" style={{ color: "var(--accent)" }}>← back to the grid</Link> · it may be planned, not live.</p>
    </main>
  );
  const org = orgs[p.org] ?? ({ avatar: "◈", name: "Compute Fund community", location: "stewarded on Compute Fund", joined: "2026-11-01", bio: "Community-stewarded project: fund the work, receive the artifacts as public receipts. Maintainer claim is verified against upstream ownership on adopt." } as (typeof orgs)[string]);
  const pct = Math.min(100, Math.round((p.raised_usd / p.goal_usd) * 100));
  const sum = ledgerSummary(p);
  const money = (n: number) => n.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
  // B5: the mode note renders the server's truth below the tiers.
  const modeNote = fundMode === "test"
    ? "Stripe test mode — the hosted checkout is real, no real charge. The webhook confirms the donation."
    : fundMode === "live"
      ? "Real card charge at checkout."
      : "";
  return (
    <>
      <header className="top">
        <div className="wrap inner">
          <Link href="/" className="brand"><span className="sig">▚</span><b>COMPUTE&nbsp;FUND</b></Link>
          <span className="badge-none">investors: none</span>
          <button className="theme-toggle" type="button" onClick={() => setTheme(t => t === "dark" ? "light" : "dark")}>
            {theme === "dark" ? "☾ terminal" : "☀ ledger"} — switch
          </button>
        </div>
      </header>

      <main className="wrap">
        {/* hero */}
        <section className="phero">
          <div className="phero-art" aria-hidden="true">
            <span className="phero-sig">{org.avatar}</span>
          </div>
          <div className="phero-meta">
            <div className="tags">
              {p.tags.map(t => <span key={t} className={`tag${t === "LIVE" ? " live" : ""}`}>{t}</span>)}
              <span className="tag">{p.location}</span>
            </div>
            <h1>{p.name}</h1>
            <div className="pmeta">{mounted ? (dl !== null && dl > 0 ? `${dl} days left` : "open — no deadline yet") : "—"} • {pct}% funded{p.cfr && (
            <span style={{ opacity: 0.75, marginLeft: 10 }} className="mono" title={`seed ${p.cfr.seed.toFixed(1)} · community ${p.cfr.community.toFixed(1)} · receipts ${p.cfr.receipts.toFixed(1)} (compute-fund rating: frozen import seed + community + receipts)`}>
              CFR {(p.cfr.seed + p.cfr.community + p.cfr.receipts).toFixed(1)}
            </span>
          )}</div>
            <div className="prog">
              <div className="row"><span>{money(p.raised_usd)} / {money(p.goal_usd)}</span><span className="pct">{pct}%</span></div>
              <div className="bar"><i style={{ ["--pct" as string]: `${pct}%` }} /></div>
            </div>
            <div className="tiers">
              {p.tiers.map(t => (
                <button key={t} className="tier" type="button"
                        onClick={() => fund(t)} disabled={fundBusy === String(t)}>
                  {fundBusy === String(t) ? `fund $${t}…` : `fund $${t}`}
                </button>
              ))}
            </div>
            {modeNote && <p className="onedim" style={{ marginTop: 6 }}>{modeNote}</p>}
            {fundNote && <p className="form-note" role="status">{fundNote}</p>}
          </div>
        </section>

        {/* org row — hover card */}
        <section className="orgrow">
          <span className="orgby">by</span>
          <OrgChip org={org} />
          {live && live.license ? (
            <a
              className="licchip"
              href={`https://spdx.org/licenses/${live.license.toUpperCase()}.html`}
              target="_blank"
              rel="noopener noreferrer"
              title="Project license (auto-recorded at import)"
            >
              {live.license.toUpperCase()}
            </a>
          ) : null}
        </section>

        {/* the QUESTION */}
        <section className="cfq">
          <div className="cfqhead"><span className="cfqid">{p.cfq_id}</span><span>THE QUESTION (deterministic, falsifiable)</span></div>
          <p className="cfqq">{p.cfq_question}</p>
          <p className="cfqf"><b>falsified-by:</b> {p.cfq_falsified_by}</p>
        </section>

        {/* story + roadmap two-col */}
        <section className="twocol">
          <div className="col">
            <h2>The work</h2>
            <p className="story">{p.story}</p>
            {(p.repo_url || (p.links ?? []).length > 0) && (
              <div style={{ marginTop: 10, fontSize: "0.92em" }}>
                {p.repo_url && (
                  <div>
                    <span style={{ opacity: 0.72 }}>
                      Upstream {repoHost(p.repo_url)}:
                    </span>{" "}
                    <a href={p.repo_url} target="_blank" rel="noreferrer noopener" style={{ color: "inherit" }}>
                      {p.repo_url}
                    </a>
                  </div>
                )}
                {(p.links ?? []).map((l, i) => (
                  <div key={i}>
                    <span style={{ opacity: 0.72 }}>{l.label}:</span>{" "}
                    <a href={l.url} target="_blank" rel="noreferrer noopener" style={{ color: "inherit" }}>
                      {l.url}
                    </a>
                  </div>
                ))}
              </div>
            )}
          </div>
          <div className="col">
            <h2>Roadmap</h2>
            <MilestoneCards slug={p.slug} />
            <ListeningEntry slug={p.slug} />
            <ul className="prmap">
              {p.roadmap.map(r => (
                <li key={r.title} className={r.state}>
                  <span className="dot" /> {r.title}
                </li>
              ))}
            </ul>
          </div>
        </section>

        {/* milestone transit map (CF-S12): Compute Fund only; TransitMap
            renders nothing itself unless roadmap_source is set + rows exist */}
        {slug === "compute-fund" && (
          <section className="transit full" aria-label="milestone transit map">
            <TransitMap slug={slug} />
          </section>
        )}

        {/* ops rail (CF-S33, V3-22): Compute Fund only - the platform's own
            service runs on the ops line ("a separate OPERATIONS rail on
            Compute Fund's own project page"; later waves extend it to project
            pages running platform services). Two rails adjacent, the V3-22
            two-rails law: timeline = creator promise/proof, ops = platform
            service truth. */}
        {slug === "compute-fund" && <OpsRail slug={slug} />}

        {/* receipts */}
        <section className="receipts full">
          <div className="rh"><span>COMPUTE RECEIPTS</span><span>{sum.runs} RUNS</span></div>
          <ul>
            {p.receipts.slice().reverse().map(r => (
              <li key={r.id}>
                <span>{r.ts}</span><span>{r.model}</span><span>{r.kind}</span>
                <span>{r.tokens_in.toLocaleString()} in / {r.tokens_out.toLocaleString()} out</span>
                <span className="cost">-${r.cost_usd.toFixed(4)}</span>
                <span className="ok">{r.outcome === "success" ? "✓" : "✗"}</span>
              </li>
            ))}
          </ul>
          <p className="receipt-note">
            demo ledger — same schema the production gateway will write (model, tokens, cost, CFQ id). No personal data. Unspent credits return to the fund.
          </p>
        </section>
      </main>

      <footer className="bottom big">
        <div className="footrow">
          <span>A <b>CommonWeave Labs</b> project — fund the compute, see the receipts.</span>
          <nav className="socials">
            <a href="https://x.com/Commonweavelabs" target="_blank" rel="noopener noreferrer">X</a>
            <a href="https://www.youtube.com/@CommonweaveLabs" target="_blank" rel="noopener noreferrer">YouTube</a>
            <a href="https://github.com/commonweavelabs-crypto" target="_blank" rel="noopener noreferrer">GitHub</a>
          </nav>
        </div>
      </footer>
    </>
  );
}

function OrgChip({ org }: { org?: Org }) {
  const [open, setOpen] = useState(false);
  if (!org) return null;
  return (
    <span className="orgwrap" onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}
      onFocus={() => setOpen(true)} onBlur={() => setOpen(false)}>
      <button className="orgchip" onClick={() => setOpen(o => !o)} aria-haspopup="dialog" aria-expanded={open}>
        <span className="popavatar">{org.avatar}</span> {org.name}
      </button>
      {open && (
        <div className="popup" role="dialog" aria-label={`${org.name} record`}>
          <div className="pophead">
            <span className="popavatar">{org.avatar}</span>
            <div><b>{org.name}</b><div className="popmeta">{org.location} · joined {org.joined.slice(0, 7)}</div></div>
          </div>
          <p className="popbio">{org.bio}</p>
          {org.links?.github && (
            <a className="popcta" href={org.links.github} target="_blank" rel="noopener noreferrer">GitHub profile →</a>
          )}
        </div>
      )}
    </span>
  );
}

export default ProjectPageInner;
