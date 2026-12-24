"use client";

// CF-S32 step 1 (spec V3-21): the creator dashboard home - the user's
// projects as cards (budget, new engagement since last visit, signals
// summary). Client-rendered shell: the API contract carries the payload
// (DOM-level rendering is browser-lane, per the standing skill rule).
// Signed-out visitors get the honest sign-in hint (the API is 401 by law).
import { useEffect, useState } from "react";

type Card = {
  slug: string;
  name: string;
  status: string;
  budget_credits: number;
  hidden_at: string | null;
  fund: { given: number; spent: number; held: number; available: number };
  new: { comments: number; flags: number; reports: number };
  signals: { by_kind: { comments: number; flags: number; reports: number }; standing_total: number };
};

export default function DashboardPage() {
  const [state, setState] = useState<"loading" | "ready" | "signin" | "error">("loading");
  const [cards, setCards] = useState<Card[]>([]);
  const [lastVisit, setLastVisit] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    fetch("/api/dashboard")
      .then(async r => {
        if (!alive) return;
        if (r.status === 401) { setState("signin"); return; }
        if (!r.ok) { setState("error"); return; }
        const d = await r.json();
        if (Array.isArray(d.projects)) {
          setCards(d.projects);
          setLastVisit(d.last_visit ?? null);
          setState("ready");
        } else setState("error");
      })
      .catch(() => { if (alive) setState("error"); });
    return () => { alive = false; };
  }, []);

  return (
    <main style={{ maxWidth: 860, margin: "0 auto", padding: "28px 16px" }}>
      <h1 style={{ fontSize: "1.4rem", margin: "0 0 4px" }}>Creator dashboard</h1>
      <p className="mono" style={{ opacity: 0.7, fontSize: "0.78rem", margin: "0 0 18px" }}>
        Your projects, the community signal on them, and where the money stands.
        Words are free; weight is earned.
      </p>
      {state === "signin" && (
        <p style={{ fontSize: "0.9rem" }}>
          Sign in to see your dashboard. <a href="/login" style={{ textDecoration: "underline" }}>Sign in</a>
        </p>
      )}
      {state === "loading" && <p className="mono" style={{ opacity: 0.6, fontSize: "0.8rem" }}>loading…</p>}
      {state === "error" && <p className="mono" style={{ opacity: 0.6, fontSize: "0.8rem" }}>could not load the dashboard.</p>}
      {state === "ready" && (
        <>
          {lastVisit && (
            <p className="mono" style={{ opacity: 0.6, fontSize: "0.72rem", margin: "0 0 10px" }}>
              last visit: {new Date(lastVisit).toLocaleString()} — new-signal badges count what arrived since then.
            </p>
          )}
          {cards.length === 0 && (
            <p style={{ fontSize: "0.9rem", opacity: 0.8 }}>
              You do not own any projects yet. <a href="/start/project" style={{ textDecoration: "underline" }}>Start one</a>.
            </p>
          )}
          <div style={{ display: "grid", gap: 12 }}>
            {cards.map(c => {
              const newTotal = c.new.comments + c.new.flags + c.new.reports;
              return (
                <a key={c.slug} href={`/dashboard/${encodeURIComponent(c.slug)}`}
                  style={{ border: "1px solid rgba(128,128,128,0.35)", borderRadius: 10, padding: "12px 14px", background: "rgba(128,128,128,0.06)", color: "inherit", textDecoration: "none", display: "block" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 8 }}>
                    <strong style={{ fontSize: "1rem" }}>{c.name}</strong>
                    <span className="mono" style={{ fontSize: "0.7rem", opacity: 0.6 }}>{c.slug} · {c.status}</span>
                  </div>
                  <div className="mono" style={{ fontSize: "0.74rem", opacity: 0.8, marginTop: 6 }}>
                    budget {c.budget_credits} credits · given ${c.fund.given.toFixed(2)} · spent ${c.fund.spent.toFixed(2)} · held ${c.fund.held.toFixed(2)}
                  </div>
                  <div className="mono" style={{ fontSize: "0.72rem", opacity: 0.75, marginTop: 4 }}>
                    signal: {c.signals.by_kind.comments} comments · {c.signals.by_kind.flags} flags · {c.signals.by_kind.reports} reports · standing {c.signals.standing_total}
                    {newTotal > 0 && (
                      <span style={{ marginLeft: 10, border: "1px solid rgba(128,128,128,0.5)", borderRadius: 8, padding: "1px 7px" }}>
                        {newTotal} new since last visit
                      </span>
                    )}
                  </div>
                </a>
              );
            })}
          </div>
        </>
      )}
    </main>
  );
}