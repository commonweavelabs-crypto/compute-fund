"use client";

// GUI 12/18 — the curated list becomes an organic stack experience (Gui's
// redesign): the ✓/✗ pills go away; "save stack" saves the list AS-IS to the
// user's My stacks (the save IS the "it all belongs" vote); "edit stack" seeds
// the floating bar with the curated playlist (name + claim + items inherited)
// so the user removes/keeps with the same chips everyone uses; the row's last
// card becomes "browse all projects" → seeds the bin and takes the user to
// /discover to hunt more (the bin rides along — it is in the layout).

import { useState } from "react";

type Seed = { name: string; claim: string; slugs: string[] };

function useSeeded() {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const save = async (s: Seed) => {
    if (busy) return;
    setBusy(true); setNote("");
    try {
      const r = await fetch("/api/stacks", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: s.name, claim: s.claim || "curated: these tools belong together — " + s.name, items: s.slugs }) })
        .then(x => x.json().catch(() => ({})));
      if (r.ok) setNote(`saved ✓ — live under My stacks (/stack/${r.stack?.slug ?? ""})`);
      else {
        setNote(r.error === "Sign in to build a stack." ? "sign in first — your stacks belong to you" : (r.error ?? "Failed."));
        if (r.status === 401) window.dispatchEvent(new CustomEvent("cf-stackbar-refresh"));
      }
    } catch { setNote("network error"); }
    setBusy(false);
  };
  const seed = (s: Seed) => {
    try {
      sessionStorage.setItem("cf-stack-seed", JSON.stringify(s));
      window.dispatchEvent(new CustomEvent("cf-stack-seed", { detail: s }));
    } catch { /* ignore */ }
    setNote("");
  };
  return { note, busy, save, seed };
}

export function CuratedStackActions({ mode, title, claim, slugs }: { mode: "save-edit" | "browse-all"; title: string; claim: string; slugs: string[] }) {
  const seedObj: Seed = { name: title, claim, slugs };
  const { note, busy, save, seed } = useSeeded();
  if (mode === "browse-all") {
    return (
      <button
        aria-label="browse all projects with the stack bin open"
        className="mono"
        style={{ display: "flex", width: "100%", height: "100%", minHeight: 150, alignItems: "center", justifyContent: "center",
                 border: "1px dashed rgba(255,255,255,0.25)", borderRadius: 12, background: "transparent",
                 color: "inherit", cursor: "pointer", fontFamily: "var(--font-mono, monospace)", fontSize: "0.85rem" }}
        onClick={() => { seed(seedObj); setTimeout(() => { location.href = "/discover"; }, 60); }}
      >
        + browse all projects
      </button>
    );
  }
  return (
    <span style={{ display: "inline-flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
      <button className="mono" onClick={() => save(seedObj)} disabled={busy || slugs.length === 0}
        style={{ fontSize: "0.78rem", cursor: busy ? "wait" : "pointer", borderRadius: 8, padding: "5px 12px",
                 border: "1px solid #5CFE9D", background: "#5CFE9D", color: "#060E17", fontWeight: 700 }}>
        {busy ? "saving…" : "save stack"}
      </button>
      <button className="mono" onClick={() => seed(seedObj)}
        style={{ fontSize: "0.78rem", cursor: "pointer", borderRadius: 8, padding: "5px 12px",
                 border: "1px solid rgba(92,254,157,0.5)", background: "transparent", color: "#5CFE9D" }}>
        edit stack ▾
      </button>
      {note && <span className="mono" style={{ fontSize: "0.72rem", opacity: 0.8 }}>{note}</span>}
    </span>
  );
}
