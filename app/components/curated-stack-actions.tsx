"use client";

// GUI 12/18 — the curated list becomes an organic stack experience (Gui's
// redesign): the ✓/✗ pills go away; "save stack" saves the playlist AS-IS to the
// user's My stacks (the save IS the "it all belongs" vote); "edit stack" seeds
// the floating bar with the curated playlist (name + claim + items inherited)
// so the user removes/keeps with the same chips everyone uses; the row's last
// card becomes "browse all projects" → seeds the bin and takes the user to
// /discover to hunt more (the bin rides along — it is in the layout).

// 12/18 refinement (Gui): once saved, the buttons GIVE WAY to feedback —
// "your stack has been saved · view your stacks here →" — and identical
// re-saves return the existing stack from the server (idempotent), never twins.

import { useState } from "react";

type Seed = { name: string; claim: string; slugs: string[] };

export function CuratedStackActions({ mode, title, claim, slugs }: { mode: "save-edit" | "browse-all"; title: string; claim: string; slugs: string[] }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [savedHref, setSavedHref] = useState<string | null>(null); // set = the buttons give way
  const [savedNotice, setSavedNotice] = useState(false);

  const save = async () => {
    if (busy || savedHref) return;
    setBusy(true); setNote("");
    try {
      const r = await fetch("/api/stacks", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title, claim: claim || "curated: these tools belong together — " + title, items: slugs }) })
        .then(x => x.json().catch(() => ({})));
      if (r.ok) {
        setSavedHref(`/stack/${r.stack?.slug ?? ""}`);
        setSavedNotice(r.alreadySaved === true);
      } else {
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

  if (mode === "browse-all") {
    return (
      <button
        aria-label="browse all projects with the stack bin open"
        className="mono"
        style={{ display: "flex", width: "100%", height: "100%", minHeight: 150, alignItems: "center", justifyContent: "center",
                 border: "1px dashed rgba(255,255,255,0.25)", borderRadius: 12, background: "transparent",
                 color: "inherit", cursor: "pointer", fontFamily: "var(--font-mono, monospace)", fontSize: "0.85rem" }}
        onClick={() => { seed({ name: title, claim, slugs }); setTimeout(() => { location.href = "/discover"; }, 60); }}
      >
        + browse all projects
      </button>
    );
  }

  // POST-SAVE STATE: the buttons give way to the feedback + the My stacks link.
  if (savedHref) {
    return (
      <span className="mono" style={{ display: "inline-flex", gap: 10, alignItems: "center", fontSize: "0.78rem" }}>
        <span style={{ color: "#5CFE9D" }}>{savedNotice ? "already in My stacks ✓" : "your stack has been saved ✓"}</span>
        <LinkLike href="/account/stacks">view your stacks here →</LinkLike>
      </span>
    );
  }

  return (
    <span style={{ display: "inline-flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
      <button className="mono" onClick={() => save()} disabled={busy || slugs.length === 0}
        style={{ fontSize: "0.78rem", cursor: busy ? "wait" : "pointer", borderRadius: 8, padding: "5px 12px",
                 border: "1px solid #5CFE9D", background: "#5CFE9D", color: "#060E17", fontWeight: 700 }}>
        {busy ? "saving…" : "save stack"}
      </button>
      <button className="mono" onClick={() => seed({ name: title, claim, slugs })}
        style={{ fontSize: "0.78rem", cursor: "pointer", borderRadius: 8, padding: "5px 12px",
                 border: "1px solid rgba(92,254,157,0.5)", background: "transparent", color: "#5CFE9D" }}>
        edit stack ▾
      </button>
      {note && <span className="mono" style={{ fontSize: "0.72rem", opacity: 0.8 }}>{note}</span>}
    </span>
  );
}

function LinkLike({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a href={href} style={{ color: "#5CFE9D", textDecoration: "underline", cursor: "pointer" }}>{children}</a>
  );
}
