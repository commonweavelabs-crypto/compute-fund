"use client";
// CF-S15 step 2: the platform-admin dashboard (spec panel order: PULSE,
// REPORTS INBOX, AGENT TOKENS, FEATURE FLAGS, DEV SPACE) - the D-TAKEDOWN
// console rides inside (the module merges WITH the existing admin work, the
// spec modularity law). Read door: /api/admin/overview (ONE admin-gated
// fetch); the takedown console keeps its own door (/api/admin/takedown -
// the proven D-TAKEDOWN behavior); the revoke action: /api/admin/tokens/
// revoke (the audit receipt mints server-side). Metadata only: token hashes
// never leave the DB (the CF-S13 law).
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";

type Pulse = {
  projects: number; users: number; receipts: number; events: number; reports: number;
  platformVersion: string; buildId: string | null; builtAt: string | null;
};
type ReportRow = { id: string; kind: string; subject: string; body: string; email: string | null; url: string | null; status: string; at: string };
type TokenRow = { id: string; agent_name: string; scopes: string[]; project_slug: string | null; owner_name: string | null; created_at: string; last_used_at: string | null; revoked_at: string | null };
type Overview = {
  pulse: Pulse; reports: ReportRow[]; relayNote: string; tokens: TokenRow[];
  tokenCounts: { active: number; revoked: number; total: number };
};
type Pending = { id: string; subject: string; body: string; email: string | null; at: string; url: string | null; project_id: string | null; slug: string | null };
type Hidden = { slug: string; name: string; hidden_at: string; hidden_receipt_id: string | null };

export default function AdminDashboard() {
  const [ovw, setOvw] = useState<Overview | null>(null);
  const [ovwErr, setOvwErr] = useState("");
  const [state, setState] = useState<"loading" | "ok" | "expired">("loading");
  const [pending, setPending] = useState<Pending[]>([]);
  const [hidden, setHidden] = useState<Hidden[]>([]);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState("");

  const loadOverview = useCallback(async () => {
    const res = await fetch("/api/admin/overview");
    if (!res.ok) { setOvwErr(`The overview door refused (${res.status}).`); return; }
    const d = await res.json().catch(() => null);
    if (d) { setOvw(d); setOvwErr(""); }
  }, []);

  const loadTakedown = useCallback(async () => {
    const res = await fetch("/api/admin/takedown");
    if (res.status === 401 || res.status === 403) { setState("expired"); return; }
    const d = await res.json().catch(() => ({}));
    setPending(Array.isArray(d.pending) ? d.pending : []);
    setHidden(Array.isArray(d.hidden) ? d.hidden : []);
    setState("ok");
  }, []);

  useEffect(() => { loadOverview(); loadTakedown(); }, [loadOverview, loadTakedown]);

  async function revokeToken(id: string) {
    setBusy(id);
    const res = await fetch("/api/admin/tokens/revoke", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tokenId: id }),
    });
    const d = await res.json().catch(() => ({}));
    setBusy("");
    setNote(res.ok ? `Token revoked - audit receipt ${d.receipt_id ?? ""}.` : (d.error ?? "Revoke failed."));
    loadOverview();
  }

  async function act(slug: string, action: "hide" | "unhide", reportId?: string) {
    setBusy(slug + action);
    const res = await fetch("/api/admin/takedown", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ slug, action, report_id: reportId ?? null }),
    });
    const d = await res.json().catch(() => ({}));
    setBusy("");
    setNote(res.ok ? `${action} applied to ${slug} - receipt ${d.receipt_id ?? ""}.` : (d.error ?? "Action failed."));
    loadTakedown();
  }

  return (
    <main className="wrap">
      <section className="phero" style={{ display: "block" }}>
        <h1>Platform admin</h1>
        <p className="pmeta">Gui = admin of record. The flag of record is the users role; every admin action is receipted on the append-only spine.</p>
      </section>

      {state === "expired" && (
        <p className="onedim">
          The admin session is no longer valid. <Link href="/login?next=/admin">Sign in again ↗</Link>
        </p>
      )}

      {/* PULSE */}
      <section className="cfq">
        <div className="cfqhead"><span>PULSE</span>{ovw && <span className="cfqid">v{ovw.pulse.platformVersion}</span>}</div>
        {!ovw && <p className="onedim">{ovwErr || "loading…"}</p>}
        {ovw && (
          <>
            <div style={{ display: "flex", gap: 18, flexWrap: "wrap", padding: "6px 0" }}>
              {(["projects", "users", "receipts", "events", "reports"] as const).map(k => (
                <span key={k} className="onedim">{k}: <strong>{ovw.pulse[k]}</strong></span>
              ))}
            </div>
            <p className="onedim" style={{ margin: "4px 0" }}>
              {ovw.pulse.buildId
                ? <>build marker: {ovw.pulse.buildId} · {ovw.pulse.builtAt ? String(ovw.pulse.builtAt).slice(0, 19).replace("T", " ") : "timestamp unreadable"} (proves freshness - never trust a 200)</>
                : <>build marker: honest absence (.next/BUILD_ID unreadable)</>}
            </p>
          </>
        )}
      </section>

      {/* REPORTS INBOX */}
      <section className="cfq">
        <div className="cfqhead"><span>REPORTS INBOX</span><span className="cfqid">{ovw ? ovw.reports.length : "…"}</span></div>
        {ovw && ovw.reports.length === 0 && <p className="onedim">Inbox clean, no unresolved reports.</p>}
        {ovw?.reports.map(r => (
          <div key={r.id} style={{ borderBottom: "1px solid rgba(128,128,128,.2)", padding: "8px 0" }}>
            <p className="cfqq" style={{ margin: 0 }}>{r.subject} <span className="cfqid">{r.kind}</span></p>
            <p className="onedim" style={{ margin: "4px 0" }}>
              {String(r.at).slice(0, 19).replace("T", " ")} · {r.url ?? (r.email ?? "no contact")} · relay: pending
            </p>
            <p className="onedim" style={{ margin: "4px 0", whiteSpace: "pre-line" }}>{r.body}</p>
          </div>
        ))}
        {ovw && <p className="onedim" style={{ margin: "4px 0" }}>{ovw.relayNote}</p>}
      </section>

      {/* AGENT TOKENS */}
      <section className="cfq">
        <div className="cfqhead"><span>AGENT TOKENS</span><span className="cfqid">{ovw ? `${ovw.tokenCounts.active} active / ${ovw.tokenCounts.revoked} revoked` : "…"}</span></div>
        {ovw && ovw.tokens.length === 0 && <p className="onedim">No agent tokens minted.</p>}
        {ovw?.tokens.map(t => (
          <div key={t.id} style={{ borderBottom: "1px solid rgba(128,128,128,.2)", padding: "8px 0" }}>
            <p className="cfqq" style={{ margin: 0 }}>
              {t.agent_name} {t.project_slug && <span className="cfqid">/p/{t.project_slug}</span>}
              {t.revoked_at ? <span className="cfqid"> REVOKED</span> : null}
            </p>
            <p className="onedim" style={{ margin: "4px 0" }}>
              owner {t.owner_name ?? "—"} · scopes {t.scopes.length ? t.scopes.join(", ") : "none"} · minted {String(t.created_at).slice(0, 16).replace("T", " ")} · last used {t.last_used_at ? String(t.last_used_at).slice(0, 16).replace("T", " ") : "never"}
            </p>
            {!t.revoked_at && (
              <button className="btn ghost" disabled={busy === t.id} onClick={() => revokeToken(t.id)}>
                {busy === t.id ? "revoking…" : "Revoke (admin)"}
              </button>
            )}
          </div>
        ))}
        <p className="onedim" style={{ margin: "4px 0" }}>Hashes never leave the DB (the CF-S13 law). The owner door (/account/agents) stays owner-only; this panel is the platform-abuse lane.</p>
      </section>

      {/* FEATURE FLAGS */}
      <section className="cfq">
        <div className="cfqhead"><span>FEATURE FLAGS</span></div>
        <p className="onedim">Honest absence: no feature-flag surface exists in the codebase. View-only panel rides a later step; staff picks stay Gui-owned per the discovery law.</p>
      </section>

      {/* DEV SPACE */}
      <section className="cfq">
        <div className="cfqhead"><span>DEV SPACE</span></div>
        <p className="onedim">
          The remote route (quinn.computefund.dev behind Cloudflare Access) is Gui-gated and NOT live - CF-S14. Local review instance: <a href="http://127.0.0.1:3115">127.0.0.1:3115</a> (this machine only). This card is the ONE place the dev space is linked from.
        </p>
      </section>

      {/* TAKEDOWN CONSOLE - the D-TAKEDOWN module rides inside */}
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