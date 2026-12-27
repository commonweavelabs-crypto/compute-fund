"use client";

// CF-S48 step 1 (spec V3-28 item 1): the AGENT REGISTRATION PANEL - the
// project's registered agent badges (id, name, scopes, last-used, revoked
// mark) + mint + revoke controls. The controls ride the SAME spine (POST
// /api/agents mint + POST /api/agents/revoke - untouched, reused; the spec's
// "same spine" law). Token law (MCP spec section 4 / the mint route): the
// raw cfa_ token is shown EXACTLY ONCE at mint - only its SHA-256 hash is
// kept; scopes default OFF (read always on; the rest granted explicitly by
// the owner); one ACTIVE token per (project, agent). Owner law: unknown
// project OR stranger = 404 - existence is never confirmed (the panel feed
// /api/dashboard/<slug>/agents carries the same law). Client-rendered shell:
// the API contract carries the payload (DOM-level rendering is browser-lane).
import { useCallback, useEffect, useState } from "react";
// CF-S70 (B.3): the scope list is ONE SOURCE (lib/agent-scopes.ts) - the
// checkbox mirror imports it (the alias keeps the local name; a plain const
// array is client-safe). The server validates regardless.
import { AGENT_SCOPES as SCOPES } from "../../../../lib/agent-scopes";

type Badge = {
  id: string;
  agent_name: string;
  scopes: string[];
  created_at: string;
  last_used_at: string | null;
  revoked_at: string | null;
};

type Panel = {
  ok: true;
  project: { id: string; slug: string; name: string };
  agents: Badge[];
};

export default function AgentsPanelPage({ params }: { params: Promise<{ slug: string }> }) {
  const [slug, setSlug] = useState<string | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "signin" | "missing" | "error">("loading");
  const [panel, setPanel] = useState<Panel | null>(null);
  // mint form
  const [agentName, setAgentName] = useState("");
  const [scopes, setScopes] = useState<string[]>([]);
  const [minting, setMinting] = useState(false);
  const [mintMsg, setMintMsg] = useState<string | null>(null);
  const [rawToken, setRawToken] = useState<string | null>(null); // shown EXACTLY ONCE (the token law)
  // per-row revoke
  const [revoking, setRevoking] = useState<string | null>(null);
  const [revokeMsg, setRevokeMsg] = useState<string | null>(null);

  const load = useCallback(() => {
    if (!slug) return;
    let alive = true;
    fetch(`/api/dashboard/${encodeURIComponent(slug)}/agents`)
      .then(async r => {
        if (!alive) return;
        if (r.status === 401) { setState("signin"); return; }
        if (r.status === 404) { setState("missing"); return; }
        if (!r.ok) { setState("error"); return; }
        const d = await r.json();
        if (d && d.ok && d.project && Array.isArray(d.agents)) { setPanel(d as Panel); setState("ready"); }
        else setState("error");
      })
      .catch(() => { if (alive) setState("error"); });
    return () => { alive = false; };
  }, [slug]);

  useEffect(() => {
    let alive = true;
    params.then(p => setSlug(p.slug));
    return () => { alive = false; };
  }, [params]);

  useEffect(() => {
    if (!slug) return;
    return load();
  }, [slug, load]);

  const mint = async () => {
    if (!panel || !agentName.trim() || minting) return;
    setMinting(true);
    setMintMsg(null);
    setRawToken(null);
    try {
      const r = await fetch("/api/agents", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ projectId: panel.project.id, agentName: agentName.trim(), scopes }),
      });
      const d = await r.json().catch(() => ({}));
      if (r.ok && d.token) {
        setRawToken(d.token); // EXACTLY ONCE - the panel never re-fetches it; only the hash is kept
        setAgentName("");
        setScopes([]);
        setMintMsg("minted - the raw token is shown exactly once (only its SHA-256 hash is kept).");
        load();
      } else {
        setMintMsg(d.error ?? `mint failed (${r.status})`);
      }
    } catch {
      setMintMsg("mint failed - network.");
    } finally {
      setMinting(false);
    }
  };

  const revoke = async (tokenId: string) => {
    if (revoking) return;
    setRevoking(tokenId);
    setRevokeMsg(null);
    try {
      const r = await fetch("/api/agents/revoke", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tokenId }),
      });
      const d = await r.json().catch(() => ({}));
      if (r.ok && d.ok) {
        setRevokeMsg("revoked - revoked tokens never direct work; the row stays for the audit trail.");
        load();
      } else {
        setRevokeMsg(d.error ?? `revoke failed (${r.status})`);
      }
    } catch {
      setRevokeMsg("revoke failed - network.");
    } finally {
      setRevoking(null);
    }
  };

  return (
    <main style={{ maxWidth: 860, margin: "0 auto", padding: "28px 16px" }}>
      <p className="mono" style={{ fontSize: "0.74rem", opacity: 0.6, margin: "0 0 10px" }}>
        <a href="/dashboard" style={{ color: "inherit", textDecoration: "underline" }}>creator dashboard</a>
        {slug && (
          <>
            {" · "}
            <a href={`/dashboard/${encodeURIComponent(slug)}`} style={{ color: "inherit", textDecoration: "underline" }}>project insight</a>
          </>
        )}
      </p>
      {state === "signin" && (
        <p style={{ fontSize: "0.9rem" }}>
          Sign in to manage your project&apos;s agents. <a href="/login" style={{ textDecoration: "underline" }}>Sign in</a>
        </p>
      )}
      {state === "missing" && <p style={{ fontSize: "0.9rem" }}>Unknown project — or it is not yours to manage.</p>}
      {state === "loading" && <p className="mono" style={{ opacity: 0.6, fontSize: "0.8rem" }}>loading…</p>}
      {state === "error" && <p className="mono" style={{ opacity: 0.6, fontSize: "0.8rem" }}>could not load the agent panel.</p>}
      {state === "ready" && panel && (
        <>
          <h1 style={{ fontSize: "1.3rem", margin: "0 0 4px" }}>Agent registration — {panel.project.name}</h1>
          <p className="mono" style={{ opacity: 0.7, fontSize: "0.76rem", margin: "0 0 14px" }}>
            {panel.project.slug} · the raw token is shown exactly once at mint (only its SHA-256 hash is kept) · scopes default OFF · one active token per (project, agent)
          </p>

          <h2 style={{ fontSize: "1rem", margin: "18px 0 6px" }}>Registered agents</h2>
          {panel.agents.length === 0 && (
            <p style={{ fontSize: "0.85rem", opacity: 0.75 }}>No agents registered on this project yet — mint the first below.</p>
          )}
          <div style={{ display: "grid", gap: 10 }}>
            {panel.agents.map(a => (
              <div key={a.id} style={{ border: "1px solid rgba(128,128,128,0.3)", borderRadius: 10, padding: "10px 12px", background: a.revoked_at ? "rgba(128,128,128,0.10)" : "rgba(128,128,128,0.04)" }}>
                <div className="mono" style={{ fontSize: "0.74rem", opacity: 0.85 }}>
                  <strong>{a.agent_name}</strong>
                  {a.revoked_at ? " · REVOKED" : ""} · scopes: {a.scopes.length ? a.scopes.join(", ") : "(read only)"} · minted {new Date(a.created_at).toLocaleString()} · last used {a.last_used_at ? new Date(a.last_used_at).toLocaleString() : "never"}
                </div>
                <div className="mono" style={{ fontSize: "0.68rem", opacity: 0.55, marginTop: 4, wordBreak: "break-all" }}>id: {a.id}</div>
                {!a.revoked_at && (
                  <button
                    onClick={() => revoke(a.id)}
                    disabled={revoking === a.id}
                    style={{ marginTop: 8, fontSize: "0.74rem", padding: "3px 10px", borderRadius: 6, cursor: "pointer" }}
                  >
                    {revoking === a.id ? "revoking…" : "revoke"}
                  </button>
                )}
              </div>
            ))}
          </div>
          {revokeMsg && <p className="mono" style={{ fontSize: "0.74rem", marginTop: 10, opacity: 0.85 }}>{revokeMsg}</p>}

          <h2 style={{ fontSize: "1rem", margin: "22px 0 6px" }}>Register a new agent</h2>
          <div style={{ border: "1px solid rgba(128,128,128,0.35)", borderRadius: 10, padding: "12px", background: "rgba(128,128,128,0.06)" }}>
            <label className="mono" style={{ fontSize: "0.74rem", display: "block", marginBottom: 6 }}>
              agent name (max 64 chars)
              <input
                value={agentName}
                onChange={e => setAgentName(e.target.value)}
                maxLength={64}
                style={{ display: "block", width: "100%", marginTop: 4, fontSize: "0.82rem", padding: "5px 8px", borderRadius: 6, boxSizing: "border-box" }}
              />
            </label>
            <div className="mono" style={{ fontSize: "0.74rem", margin: "8px 0" }}>
              scopes (default OFF — read is always on):
              {SCOPES.map(s => (
                <label key={s} style={{ marginRight: 12, whiteSpace: "nowrap" }}>
                  <input
                    type="checkbox"
                    checked={scopes.includes(s)}
                    onChange={e => setScopes(prev => e.target.checked ? [...prev, s] : prev.filter(x => x !== s))}
                    style={{ marginRight: 4 }}
                  />
                  {s}
                </label>
              ))}
            </div>
            <button
              onClick={mint}
              disabled={!agentName.trim() || minting}
              style={{ fontSize: "0.8rem", padding: "5px 14px", borderRadius: 6, cursor: agentName.trim() && !minting ? "pointer" : "default" }}
            >
              {minting ? "minting…" : "MINT token"}
            </button>
            {mintMsg && <p className="mono" style={{ fontSize: "0.74rem", marginTop: 10, opacity: 0.85 }}>{mintMsg}</p>}
            {rawToken && (
              <div style={{ marginTop: 10, border: "1px solid rgba(180,120,40,0.6)", borderRadius: 8, padding: "10px 12px", background: "rgba(180,120,40,0.10)" }}>
                <p className="mono" style={{ fontSize: "0.72rem", margin: "0 0 6px", opacity: 0.85 }}>
                  SHOWN EXACTLY ONCE — copy it now; only the SHA-256 hash is kept, it can never be re-displayed.
                </p>
                <code style={{ fontSize: "0.78rem", wordBreak: "break-all" }}>{rawToken}</code>
              </div>
            )}
          </div>
          <p className="mono" style={{ opacity: 0.6, fontSize: "0.74rem", margin: "14px 0 0" }}>
            Reassignment (directing which agent claims which milestone) lives on the project insight page — owner controls, future-claims only.
          </p>
        </>
      )}
    </main>
  );
}