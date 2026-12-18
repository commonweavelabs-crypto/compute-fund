"use client";

// GUI 12/18 — MY STACKS row actions: every published stack is editable IN the
// stack builder (loads its items + name into the bin: overwrite unless the
// user holds unsaved edits) and deletable with the are-you-sure prompt
// (permanently removed from the user's stacks).

import { useState } from "react";
import Link from "next/link";

export default function StackRowActions({ stack }: { stack: { id: string; slug: string; title: string; claim?: string } }) {
  const [confirming, setConfirming] = useState(false);
  const [note, setNote] = useState("");
  const [gone, setGone] = useState(false);
  const [busy, setBusy] = useState(false);

  if (gone) {
    return (
      <span className="mono" style={{ fontSize: "0.74rem", opacity: 0.6 }}>deleted</span>
    );
  }

  const editInBuilder = () => {
    fetch(`/api/stacks/${stack.id}`).then(r => r.json()).then((j: { items?: Array<{ slug: string }>; stack?: { title: string; claim: string } }) => {
      const slugs = (j.items ?? []).map(x => x.slug);
      const seed = { name: stack.title, claim: stack.claim ?? "", slugs };
      try {
        sessionStorage.setItem("cf-stack-seed", JSON.stringify(seed));
        window.dispatchEvent(new CustomEvent("cf-stack-seed", { detail: seed }));
      } catch { /* ignore */ }
      setNote("");
    }).catch(() => setNote("could not load that stack"));
  };

  const doDelete = () => {
    if (busy) return;
    setBusy(true);
    fetch(`/api/stacks/${stack.id}`, { method: "DELETE" })
      .then(x => x.json().catch(() => ({})))
      .then(j => {
        setBusy(false);
        if (j.ok) setGone(true);
        else setNote(j.error === "Sign in first." ? "sign in first" : (j.error ?? "Failed."));
      }).catch(() => { setBusy(false); setNote("network error"); });
  };

  return (
    <span style={{ display: "inline-flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
      <Link href={`/stack/${stack.slug}`} className="mono" style={{ color: "inherit", opacity: 0.7 }}>
        open stack page →
      </Link>
      <button className="mono" onClick={editInBuilder}
        style={{ fontSize: "0.76rem", cursor: "pointer", borderRadius: 8, padding: "4px 10px",
                 border: "1px solid rgba(92,254,157,0.5)", background: "transparent", color: "#5CFE9D" }}>
        edit in builder ▾
      </button>
      {!confirming ? (
        <button className="mono" onClick={() => setConfirming(true)}
          style={{ fontSize: "0.76rem", cursor: "pointer", borderRadius: 8, padding: "4px 10px",
                   border: "1px solid rgba(255,255,255,0.25)", background: "transparent", color: "inherit", opacity: 0.75 }}>
          delete
        </button>
      ) : (
        <span className="mono" style={{ display: "inline-flex", gap: 6, alignItems: "center", fontSize: "0.74rem" }}>
          <span style={{ opacity: 0.85 }}>delete this stack permanently?</span>
          <button className="mono" onClick={doDelete} disabled={busy}
            style={{ fontSize: "0.74rem", cursor: busy ? "wait" : "pointer", borderRadius: 8, padding: "4px 10px",
                     border: "1px solid rgba(255,107,87,0.6)", background: "rgba(255,107,87,0.12)", color: "#ff6b57" }}>
            {busy ? "deleting…" : "yes, delete forever"}
          </button>
          <button className="mono" onClick={() => setConfirming(false)}
            style={{ fontSize: "0.74rem", cursor: "pointer", borderRadius: 8, padding: "4px 10px",
                     border: "1px solid rgba(255,255,255,0.25)", background: "transparent", color: "inherit" }}>
            cancel
          </button>
        </span>
      )}
      {note && <span className="mono" style={{ fontSize: "0.72rem", opacity: 0.8 }}>{note}</span>}
    </span>
  );
}
