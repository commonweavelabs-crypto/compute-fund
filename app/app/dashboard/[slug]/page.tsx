"use client";

// CF-S32 step 1 (spec V3-21): the per-project insight view - engagement feed
// with weights (standing = the trust-ladder dollars at post time), funding
// status, and the CF-S28 step-5 endorsed-drafts tray (the CF-S28 ONE SOURCE
// ranks it; the page only renders). The per-milestone AI digest arrives with
// CF-S30 - honest absence until then. Client-rendered shell: the API
// contract carries the payload (DOM-level rendering is browser-lane).
import { useEffect, useState } from "react";

type Item = {
  id: string;
  milestone_id: string;
  author_name: string | null;
  standing_snapshot: number;
  kind: string;
  reason: string | null;
  body: string;
  created_at: string;
};

// CF-S28 step 5: the tray draft as served (the lib/listening.ts TrayDraft
// shape - the page renders, never re-ranks).
type Draft = {
  id: string;
  title: string;
  state: string | null;
  reason: string | null;
  created_at: string;
  author_name: string | null;
  author_standing: number;
  endorsements: number;
  endorsement_energy: number;
  via: string;
};

type View = {
  project: {
    slug: string;
    name: string;
    status: string;
    budget_credits: number;
    hidden_at: string | null;
    fund: { given: number; spent: number; held: number; available: number };
  };
  engagement: { count: number; items: Item[] };
  digest: null;
  endorsed_drafts: { drafts: Draft[]; draft_count: number; cancelled_count: number };
};

const GLYPH: Record<string, string> = { comment: "💬", flag: "⚑", report: "⚠" };

export default function InsightPage({ params }: { params: Promise<{ slug: string }> }) {
  const [slug, setSlug] = useState<string | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "signin" | "missing" | "error">("loading");
  const [view, setView] = useState<View | null>(null);

  useEffect(() => {
    let alive = true;
    params.then(p => setSlug(p.slug));
    return () => { alive = false; };
  }, [params]);

  useEffect(() => {
    if (!slug) return;
    let alive = true;
    fetch(`/api/dashboard/${encodeURIComponent(slug)}`)
      .then(async r => {
        if (!alive) return;
        if (r.status === 401) { setState("signin"); return; }
        if (r.status === 404) { setState("missing"); return; }
        if (!r.ok) { setState("error"); return; }
        const d = await r.json();
        if (d && d.project && d.engagement) { setView(d as View); setState("ready"); }
        else setState("error");
      })
      .catch(() => { if (alive) setState("error"); });
    return () => { alive = false; };
  }, [slug]);

  return (
    <main style={{ maxWidth: 860, margin: "0 auto", padding: "28px 16px" }}>
      <p className="mono" style={{ fontSize: "0.74rem", opacity: 0.6, margin: "0 0 10px" }}>
        <a href="/dashboard" style={{ color: "inherit", textDecoration: "underline" }}>creator dashboard</a>
      </p>
      {state === "signin" && (
        <p style={{ fontSize: "0.9rem" }}>
          Sign in to see your project insights. <a href="/login" style={{ textDecoration: "underline" }}>Sign in</a>
        </p>
      )}
      {state === "missing" && <p style={{ fontSize: "0.9rem" }}>Unknown project — or it is not yours to see.</p>}
      {(state === "loading") && <p className="mono" style={{ opacity: 0.6, fontSize: "0.8rem" }}>loading…</p>}
      {state === "error" && <p className="mono" style={{ opacity: 0.6, fontSize: "0.8rem" }}>could not load the insight view.</p>}
      {state === "ready" && view && (
        <>
          <h1 style={{ fontSize: "1.3rem", margin: "0 0 4px" }}>{view.project.name}</h1>
          <p className="mono" style={{ opacity: 0.7, fontSize: "0.76rem", margin: "0 0 14px" }}>
            {view.project.slug} · {view.project.status} · budget {view.project.budget_credits} credits
            {view.project.hidden_at ? " · hidden (takedown review)" : ""}
          </p>
          <div className="mono" style={{ fontSize: "0.78rem", opacity: 0.85, border: "1px solid rgba(128,128,128,0.35)", borderRadius: 10, padding: "10px 12px", background: "rgba(128,128,128,0.06)", marginBottom: 18 }}>
            funding: given ${view.project.fund.given.toFixed(2)} · spent ${view.project.fund.spent.toFixed(2)} · held ${view.project.fund.held.toFixed(2)} · available ${view.project.fund.available.toFixed(2)}
          </div>

          <h2 style={{ fontSize: "1rem", margin: "0 0 4px" }}>Engagement</h2>
          <p className="mono" style={{ opacity: 0.6, fontSize: "0.72rem", margin: "0 0 10px" }}>
            {view.engagement.count} items, newest first · weight = the commenter&apos;s standing (dollars funded at post time) · anonymous words carry zero weight.
          </p>
          {view.engagement.count === 0 && (
            <p style={{ fontSize: "0.85rem", opacity: 0.75 }}>No comments, flags or reports on this project yet.</p>
          )}
          <div style={{ display: "grid", gap: 10 }}>
            {view.engagement.items.map(it => (
              <div key={it.id} style={{ border: "1px solid rgba(128,128,128,0.3)", borderRadius: 10, padding: "10px 12px", background: "rgba(128,128,128,0.04)" }}>
                <div className="mono" style={{ fontSize: "0.72rem", opacity: 0.7 }}>
                  {GLYPH[it.kind] ?? "·"} {it.kind} · {it.author_name ?? "anonymous"} · standing {it.standing_snapshot} · {new Date(it.created_at).toLocaleString()} · milestone {it.milestone_id}
                </div>
                <p style={{ fontSize: "0.85rem", margin: "6px 0 0", lineHeight: 1.5 }}>{it.body}</p>
                {it.kind === "flag" && it.reason && (
                  <p className="mono" style={{ fontSize: "0.74rem", margin: "6px 0 0", opacity: 0.85 }}>reason: {it.reason}</p>
                )}
              </div>
            ))}
          </div>

          <h2 style={{ fontSize: "1rem", margin: "22px 0 4px" }}>Endorsed drafts (real energy first)</h2>
          <p className="mono" style={{ opacity: 0.6, fontSize: "0.72rem", margin: "0 0 10px" }}>
            The CF-S28 tray, ranked by endorsement energy (author standing the tie-break) · a cancelled draft is decided - it leaves the ranking, the stone stays on the line · you decide promotion; nothing auto-builds from noise.
          </p>
          {view.endorsed_drafts.drafts.length === 0 && (
            <p style={{ fontSize: "0.85rem", opacity: 0.75 }}>
              No drafts proposed on this project yet.
              {view.endorsed_drafts.cancelled_count > 0
                ? ` ${view.endorsed_drafts.cancelled_count} decided by the owner - the stone stays on the line.`
                : ""}
            </p>
          )}
          <div style={{ display: "grid", gap: 10 }}>
            {view.endorsed_drafts.drafts.map(d => (
              <div key={d.id} style={{ border: "1px solid rgba(128,128,128,0.3)", borderRadius: 10, padding: "10px 12px", background: "rgba(128,128,128,0.04)" }}>
                <div className="mono" style={{ fontSize: "0.72rem", opacity: 0.7 }}>
                  {d.via} · {d.state ?? "in review"} · {d.endorsements} endorsement{d.endorsements === 1 ? "" : "s"} · energy {d.endorsement_energy} · author {d.author_name ?? "unknown"} (standing {d.author_standing}) · {new Date(d.created_at).toLocaleString()}
                </div>
                <p style={{ fontSize: "0.9rem", margin: "6px 0 0", lineHeight: 1.5 }}>{d.title}</p>
                <p className="mono" style={{ fontSize: "0.72rem", margin: "4px 0 0", opacity: 0.8 }}>
                  <a href={`/listen/${encodeURIComponent(view.project.slug)}`} style={{ color: "inherit", textDecoration: "underline" }}>review in the room</a>
                </p>
              </div>
            ))}
          </div>
          <p className="mono" style={{ opacity: 0.6, fontSize: "0.74rem", margin: "14px 0 0" }}>
            Per-milestone AI digests arrive with CF-S30. Nothing invented in the meantime.
          </p>
        </>
      )}
    </main>
  );
}