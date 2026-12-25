"use client";
import Link from "next/link";
import { useState } from "react";

// SPREAD-400 (Gui 11/9): the content-policy agreement gate, the FIRST thing a
// project-opener sees on EVERY opener surface (/start/project AND /create);
// the checkbox is required before the wizard renders. Acceptance POSTs an
// append-only policy_acks record (receipts philosophy). The copy is single-
// sourced HERE so no opener surface can drift from the law text.
export default function ContentAgreementGate({ onAgreed }: { onAgreed: () => void }) {
  const [ack, setAck] = useState(false);
  const [sending, setSending] = useState(false);
  const [err, setErr] = useState("");
  return (
    <main className="wrap">
      <section className="auth-card">
        <p className="ptitle">BEFORE YOU OPEN A PROJECT</p>
        <h1 className="auth-h">The content agreement.</h1>
        <p className="auth-lead" style={{ textAlign: "left", lineHeight: 1.7 }}>
          One minute of education that protects you, everyone who funds you, and this platform:
        </p>
        <ul style={{ textAlign: "left", lineHeight: 1.9, margin: "14px 0 18px", paddingLeft: 22 }}>
          <li><b>Functionality is fair game.</b> Rebuilds, recompilations, decompilations and ports of how a program <i>works</i> are lawful engineering, courts have held it (<i>Sega v. Accolade</i>, <i>Sony v. Connectix</i>).</li>
          <li><b>Assets are not fair game.</b> Textures, models, sprites, music, characters and trademarks belong to their makers. A legal recomp with ripped textures is still a violation, make your own or license them.</li>
          <li><b>Inside Compute Fund, you fork, never copy.</b> A fork is public and credited; the original author stays visible in the ledger.</li>
          <li><b>Violations get pulled.</b> Verified takedown = your project goes (hidden, receipts preserved) in 48h. One honest miss = a fix window. Bad faith = removal.</li>
        </ul>
        <p className="auth-lead" style={{ textAlign: "left" }}>
          Read the full policy (educational, not legal advice):{" "}
          <Link className="mono" href="/policy/content" target="_blank" style={{ color: "var(--accent)" }}>/policy/content</Link>
        </p>
        <label className="lbl" style={{ display: "flex", gap: 10, alignItems: "flex-start", textAlign: "left", cursor: "pointer" }}>
          <input
            type="checkbox"
            checked={ack}
            onChange={(e) => setAck(e.target.checked)}
            style={{ marginTop: 4 }}
          />
          <span className="mono">
            I own the rights to everything I'm about to open, I've read the{" "}
            <Link href="/policy/content" target="_blank" style={{ color: "var(--accent)" }}>Content Policy</Link>, and if I break it I accept the project being pulled and my account being reviewed.
          </span>
        </label>
        <div style={{ marginTop: 18 }}>
          <button
            className="btn btn-primary"
            type="button"
            disabled={!ack || sending}
            onClick={async () => {
              setSending(true); setErr("");
              try {
                const r = await fetch("/api/policy/ack", { method: "POST", headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({ version: "content-policy-2026-11-1" }) });
                if (r.ok) { setAck(true); onAgreed(); }
                else setErr("The agreement could not be logged, try again.");
              } catch { setErr("The agreement could not be logged, try again."); }
              finally { setSending(false); }
            }}
          >
            {sending ? "Recording agreement" : "Agree and continue"}
          </button>
          {err && <p className="hint" role="alert" style={{ color: "#ff8a7a", marginTop: 8 }}>{err}</p>}
        </div>
        <p className="hint" style={{ marginTop: 10 }}>
          Checkbox first, then the button. Version content-policy-2026-11-1 — acceptance logged when you're signed in.
        </p>
      </section>
    </main>
  );
}