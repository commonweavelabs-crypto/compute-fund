"use client";
// Platform inbox console (D-TAKEDOWN): pending takedown requests + hidden
// imports. Admin-only (users.role='admin'), the door is the API (/api/admin/
// takedown); this page is the console on top of it. Hide mints an insert-only
// takedown receipt; unhide restores the page after the license check.
import { useEffect, useState } from "react";
import Link from "next/link";

type Pending = { id: string; subject: string; body: string; email: string | null; at: string; url: string | null; project_id: string | null; slug: string | null };
type Hidden = { slug: string; name: string; hidden_at: string; hidden_receipt_id: string | null };

export default function AdminInboxPage() {
  const [state, setState] = useState<"loading" | "denied" | "ok">("loading");
  const [pending, setPending] = useState<Pending[]>([]);
  const [hidden, setHidden] = useState<Hidden[]>([]);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState("");

  async function load() {
    const res = await fetch("/api/admin/takedown");
    if (res.status === 401 || res.status === 403) { setState("denied"); return; }
    const d = await res.json().catch(() => ({}));
    setPending(Array.isArray(d.pending) ? d.pending : []);
    setHidden(Array.isArray(d.hidden) ? d.hidden : []);
    setState("ok");
  }
  useEffect(() => { load(); }, []);

  async function act(slug: string, action: "hide" | "unhide", reportId?: string) {
    setBusy(slug + action);
    const res = await fetch("/api/admin/takedown", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ slug, action, report_id: reportId ?? null }),
    });
    const d = await res.json().catch(() => ({}));
    setBusy("");
    setNote(res.ok ? `${action} applied to ${slug} — receipt ${d.receipt_id ?? ""}.` : (d.error ?? "Action failed."));
    load();
  }

  return (
    <main className="wrap">
      <section className="phero" style={{ display: "block" }}>
        <h1>Platform inbox, takedown</h1>
        <p className="pmeta">Admin only. Hide within 48h pending license check; takedown HIDES the page, receipt provenance is never deleted.</p>
      </section>
      {state === "loading" && <p className="onedim">loading…</p>}
      {state === "denied" && (
        <p className="onedim">
          Admin only, sign in with an admin account. <Link href="/login?next=/admin">Sign in ↗</Link>
        </p>
      )}
      {state === "ok" && (
        <>
          <section className="cfq">
            <div className="cfqhead"><span>PENDING TAKEDOWN REQUESTS</span><span className="cfqid">{pending.length}</span></div>
            {pending.length === 0 && <p className="onedim">Inbox clean, no pending takedown requests.</p>}
            {pending.map(p => (
              <div key={p.id} style={{ borderBottom: "1px solid rgba(128,128,128,.2)", padding: "8px 0" }}>
                <p className="cfqq" style={{ margin: 0 }}>{p.subject}</p>
                <p className="onedim" style={{ margin: "4px 0" }}>
                  {String(p.at).slice(0, 19).replace("T", " ")} · {p.slug ? <Link href={`/p/${p.slug}`}>/p/{p.slug}</Link> : (p.url ?? "no project link")} · {p.email ?? "no email"}
                </p>
                <p className="onedim" style={{ margin: "4px 0", whiteSpace: "pre-line" }}>{p.body}</p>
                {p.slug && (
                  <button
                    className="btn btn-primary"
                    disabled={busy === p.slug + "hide"}
                    onClick={() => act(p.slug!, "hide", p.id)}
                  >
                    {busy === p.slug + "hide" ? "hiding…" : `Hide /p/${p.slug}`}
                  </button>
                )}
              </div>
            ))}
          </section>
          <section className="cfq">
            <div className="cfqhead"><span>HIDDEN IMPORTS</span><span className="cfqid">{hidden.length}</span></div>
            {hidden.length === 0 && <p className="onedim">Nothing hidden.</p>}
            {hidden.map(h => (
              <div key={h.slug} style={{ borderBottom: "1px solid rgba(128,128,128,.2)", padding: "8px 0" }}>
                <p className="cfqq" style={{ margin: 0 }}>{h.name} <span className="cfqid">/p/{h.slug}</span></p>
                <p className="onedim" style={{ margin: "4px 0" }}>
                  hidden {String(h.hidden_at).slice(0, 19).replace("T", " ")} · takedown receipt {h.hidden_receipt_id ?? "—"}
                </p>
                <button
                  className="btn ghost"
                  disabled={busy === h.slug + "unhide"}
                  onClick={() => act(h.slug, "unhide")}
                >
                  {busy === h.slug + "unhide" ? "restoring…" : "Unhide (license check passed)"}
                </button>
              </div>
            ))}
          </section>
        </>
      )}
      {note && <p className="form-note" role="status">{note}</p>}
      <p className="backline"><Link href="/">← the fund</Link></p>
    </main>
  );
}