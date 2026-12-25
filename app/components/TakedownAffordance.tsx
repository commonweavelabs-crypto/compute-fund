"use client";
// D-TAKEDOWN affordance (ROADMAP 11/6 import-law addendum): the public takedown
// door on UNCLAIMED import pages, the piece the 2026-12-17 audit found missing
// ("no takedown affordance on unclaimed project pages"). Identity-protected:
// /api/takedown-request requires sign-in, records user_id + email, rate-limits
// 5/hour/user, and refuses claimed projects (owner first). Law copy mirrors the
// hidden notice: the platform hides the page within 48h pending license check;
// takedown HIDES the page, receipt provenance is never deleted. Callers render
// it ONLY when the page knows the project is unclaimed (claimed === false);
// claimed projects get no door.
import { useState } from "react";
import Link from "next/link";

export default function TakedownAffordance({ slug, nextPath }: { slug: string; nextPath?: string }) {
  const [open, setOpen] = useState(false);
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  async function submit() {
    setBusy(true);
    setMsg(null);
    try {
      const res = await fetch("/api/takedown-request", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ slug, body }),
      });
      const d = await res.json().catch(() => ({}));
      if (res.ok) {
        setMsg({ ok: true, text: `Request received (${d.id}). The platform reviews takedowns within 48h pending license check, the page gets hidden, never deleted; receipt provenance stays on the public ledger.` });
        setOpen(false);
        setBody("");
      } else if (res.status === 401) {
        setMsg({ ok: false, text: "SIGNIN_REQUIRED" });
      } else if (res.status === 409) {
        setMsg({ ok: false, text: d.error ?? "This project has a real owner, contact them directly. Platform takedown is for unclaimed imports." });
      } else if (res.status === 429) {
        setMsg({ ok: false, text: "Slow down, try again in a bit (5 identity-protected requests per hour per account)." });
      } else {
        setMsg({ ok: false, text: d.error ?? "Request failed, try again." });
      }
    } catch {
      setMsg({ ok: false, text: "Network error, try again." });
    }
    setBusy(false);
  }

  return (
    <section className="cfq" style={{ marginTop: 18 }}>
      <div className="cfqhead"><span>UNCLAIMED IMPORT</span><span className="cfqid">takedown door</span></div>
      <p className="onedim">
        This import has no verified owner. If something is wrong with it, license,
        content, attribution, you can request a takedown. Requests are identity-
        protected: sign-in required, the platform records your account, 5 per hour.
        The platform hides the page within 48h pending license check. The toggle
        law: takedown HIDES the page, receipt provenance is never deleted.
      </p>
      {!open && (
        <p>
          <button className="btn ghost" type="button" onClick={() => { setOpen(true); setMsg(null); }}>
            Request takedown
          </button>
        </p>
      )}
      {open && (
        <>
          <textarea
            className="inp"
            aria-label="Describe the takedown problem (license, content, attribution)"
            value={body}
            onChange={e => setBody(e.target.value.slice(0, 2000))}
            maxLength={2000}
            rows={4}
            placeholder="What is wrong with this import? (license, content, attribution, details speed up the license check)"
            style={{ width: "100%", marginTop: 6, background: "transparent", color: "inherit", resize: "vertical" }}
          />
          <p style={{ marginTop: 8 }}>
            <button className="btn btn-primary" type="button" disabled={busy} onClick={submit}>
              {busy ? "sending…" : "Send takedown request"}
            </button>{" "}
            <button className="btn ghost" type="button" disabled={busy} onClick={() => { setOpen(false); setMsg(null); }}>
              Cancel
            </button>
          </p>
        </>
      )}
      {msg && (
        <p className="form-note" role="status">
          {msg.ok ? msg.text : msg.text === "SIGNIN_REQUIRED" ? (
            <>Sign in to request a takedown, requests are identity-protected. <Link href={`/login?next=${encodeURIComponent(nextPath ?? "/")}`}>Sign in ↗</Link></>
          ) : msg.text}
        </p>
      )}
    </section>
  );
}