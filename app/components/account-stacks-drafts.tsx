"use client";

// MY STACKS — the in-progress drafts section (reads the floating bar's
// per-user localStorage drafts; "resume" pops the bar with that stack active).
import { useEffect, useState } from "react";

type Draft = { slugs: string[] };

export default function AccountStacksDrafts({ userId }: { userId: string }) {
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [ready, setReady] = useState(false);
  useEffect(() => {
    try { setDrafts(JSON.parse(localStorage.getItem(`cf-stack-drafts-${userId}`) ?? "{}") as Record<string, Draft>); } catch { /* ignore */ }
    setReady(true);
  }, [userId]);
  if (!ready) return null;
  const names = Object.keys(drafts).filter(n => (drafts[n]?.slugs?.length ?? 0) > 0);
  if (names.length === 0) return null;
  return (
    <section aria-label="drafts in progress" style={{ marginTop: 22 }}>
      <div className="cf0-rowhead"><h2 className="cf0-h2 cf0-display">In progress</h2></div>
      <p style={{ opacity: 0.7, fontSize: "0.9rem", marginTop: -4 }}>bins still being filled from the stack bar</p>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(250px, 1fr))", gap: 12 }}>
        {names.map(n => (
          <div key={n} style={{ border: "1px solid rgba(255,255,255,0.12)", borderRadius: 12, padding: "12px 14px" }}>
            <strong style={{ fontSize: "0.95rem" }}>{n}</strong>
            <p className="mono" style={{ margin: "6px 0 8px", fontSize: "0.74rem", opacity: 0.75, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
              {(drafts[n]?.slugs ?? []).join(" · ")}
            </p>
            <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <button className="mono" onClick={() => {
                try {
                  localStorage.setItem(`cf-stack-active-${userId}`, n);
                  window.dispatchEvent(new CustomEvent("cf-stackbar-refresh"));
                  window.dispatchEvent(new CustomEvent("cf-stackbar"));
                } catch { /* ignore */ }
              }} style={{ fontSize: "0.78rem", cursor: "pointer", borderRadius: 8, padding: "5px 12px", border: "1px solid #5CFE9D", background: "rgba(92,254,157,0.12)", color: "#5CFE9D" }}>
                resume ({(drafts[n]?.slugs ?? []).length})
              </button>
              <button className="mono" onClick={() => {
                const next = { ...drafts }; delete next[n]; setDrafts(next);
                try { localStorage.setItem(`cf-stack-drafts-${userId}`, JSON.stringify(next)); } catch { /* ignore */ }
              }} style={{ fontSize: "0.78rem", cursor: "pointer", borderRadius: 8, padding: "5px 10px", border: "1px solid rgba(255,255,255,0.2)", background: "transparent", color: "inherit" }}>
                discard
              </button>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
