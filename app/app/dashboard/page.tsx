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
    <main className="cf0-dash">
      <h1 className="cf0-dash-h1">Creator dashboard</h1>
      <p className="mono cf0-dash-lede">
        Your projects, the community signal on them, and where the money stands.
        Words are free; weight is earned.
      </p>
      {state === "signin" && (
        <p className="cf0-dash-state">
          Sign in to see your dashboard. <a href="/login">Sign in</a>
        </p>
      )}
      {state === "loading" && <p className="mono cf0-dash-meta">loading…</p>}
      {state === "error" && <p className="mono cf0-dash-meta">could not load the dashboard.</p>}
      {state === "ready" && (
        <>
          {lastVisit && (
            <p className="mono cf0-dash-meta">
              last visit: {new Date(lastVisit).toLocaleString()} — new-signal badges count what arrived since then.
            </p>
          )}
          {cards.length === 0 && (
            <p className="cf0-dash-state">
              You do not own any projects yet. <a href="/start/project">Start one</a>.
            </p>
          )}
          <div className="cf0-dash-list">
            {cards.map(c => {
              const newTotal = c.new.comments + c.new.flags + c.new.reports;
              return (
                <a key={c.slug} href={`/dashboard/${encodeURIComponent(c.slug)}`} className="cf0-dash-card cf0-dash-cardlink">
                  <div className="cf0-dash-cardhead">
                    <strong className="cf0-dash-name">{c.name}</strong>
                    <span className="mono cf0-dash-slug">{c.slug} · {c.status}</span>
                  </div>
                  <div className="mono cf0-dash-row">
                    budget {c.budget_credits} credits · given ${c.fund.given.toFixed(2)} · spent ${c.fund.spent.toFixed(2)} · held ${c.fund.held.toFixed(2)}
                  </div>
                  <div className="mono cf0-dash-row2">
                    signal: {c.signals.by_kind.comments} comments · {c.signals.by_kind.flags} flags · {c.signals.by_kind.reports} reports · standing {c.signals.standing_total}
                    {newTotal > 0 && (
                      <span className="cf0-dash-new">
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
