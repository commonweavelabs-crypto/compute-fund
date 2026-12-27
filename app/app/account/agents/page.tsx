"use client";
// CF-S13 build step 1 (MCP spec §4): the owner's agent control room.
// Mint a cfa_ token for one of YOUR projects (shown once), grant write scopes
// explicitly (read is always on), revoke any time. Every token's last use is
// shown as the audit line.
import { useEffect, useState } from "react";
import Link from "next/link";

type Me = { display_name: string; email: string } | null;
type Project = { id: string; slug: string; name: string };
type Token = {
  id: string; agent_name: string; scopes: string; created_at: string;
  last_used_at: string | null; revoked_at: string | null;
  project_slug: string; project_name: string;
};
// Step 4 (spec section 6): the owner-only agent log - per-token write
// history with receipt ids (the receipts spine IS the audit trail).
type LogWrite = {
  receipt_id: string; ts: string; outcome: string; verb: string;
  milestone_id: string; milestone_title: string;
};
type LogData = {
  ok: boolean;
  token: {
    agent_name: string; project_slug: string; project_name: string;
    scopes: string[]; created_at: string; last_used_at: string | null;
    revoked_at: string | null; hash_fp: string;
  };
  writes: LogWrite[];
};
// CF-S50: 'update_page' joins the mint-time scopes (default OFF at mint, the
// ask_decision precedent): the page-editing door is the owner's prerogative
// verb - scope at mint + the verified-owner law gate it at the door.
// CF-S70 (B.3): the scope list is ONE SOURCE (lib/agent-scopes.ts) - this
// mint-page checkbox mirror imports it (the alias keeps the local name).
import { AGENT_SCOPES as SCOPES } from "../../../lib/agent-scopes";

export default function AgentsPage() {
  const [me, setMe] = useState<Me>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [tokens, setTokens] = useState<Token[]>([]);
  const [loading, setLoading] = useState(true);
  const [projectId, setProjectId] = useState("");
  const [agentName, setAgentName] = useState("");
  const [scopes, setScopes] = useState<string[]>([]); // default OFF, by law
  const [minted, setMinted] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [copied, setCopied] = useState(false);
  // Step 4 (spec section 6): the owner-only agent log state.
  const [logFor, setLogFor] = useState<string | null>(null);
  const [logData, setLogData] = useState<LogData | null>(null);
  const [logErr, setLogErr] = useState("");

  useEffect(() => {
    fetch("/api/account").then((r) => r.json()).then((d) => {
      if (d.user) {
        setMe(d.user);
        setProjects(d.projects ?? []);
        setProjectId((d.projects?.[0]?.id) ?? "");
      }
      loadTokens();
      setLoading(false);
    }).catch(() => setLoading(false));
  }, []);

  async function loadTokens() {
    const r = await fetch("/api/agents").catch(() => null);
    if (r && r.ok) setTokens((await r.json()).tokens ?? []);
  }

  async function mint() {
    setBusy(true); setNote(""); setCopied(false);
    const r = await fetch("/api/agents", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ projectId, agentName, scopes }),
    });
    const d = await r.json().catch(() => ({}));
    setBusy(false);
    if (!r.ok) { setNote(d.error ?? "Mint failed."); return; }
    setMinted(d.token); setAgentName(""); setScopes([]);
    loadTokens();
  }

  async function revoke(id: string) {
    setBusy(true); setNote("");
    const r = await fetch("/api/agents/revoke", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tokenId: id }),
    });
    const d = await r.json().catch(() => ({}));
    setBusy(false);
    if (!r.ok) { setNote(d.error ?? "Revoke failed."); return; }
    setNote("Revoked. The row stays on record — nothing is deleted.");
    loadTokens();
  }

  // Step 4 (spec section 6): the owner-only agent log. The Log button rides
  // every token row - revoked tokens keep their history (history is never
  // deleted, the token law).
  async function openLog(id: string) {
    setLogFor(id); setLogData(null); setLogErr("");
    try {
      const r = await fetch(`/api/account/agents/${encodeURIComponent(id)}/log`);
      const d = await r.json().catch(() => ({}));
      if (r.ok) setLogData(d);
      else setLogErr(d.error ?? `Log failed (${r.status}).`);
    } catch { setLogErr("Log failed - network error."); }
  }

  function toggleLog(id: string) {
    if (logFor === id) { setLogFor(null); setLogData(null); setLogErr(""); }
    else openLog(id);
  }

  return (
    <main className="wrap" style={{ maxWidth: 720 }}>
      <section className="orgpage" style={{ padding: "26px 0 40px" }}>
        <h1 style={{ fontSize: "clamp(1.6rem, 4vw, 2.2rem)", margin: "0 0 6px", letterSpacing: "-0.02em" }}>Agents</h1>
        <p className="mono" style={{ opacity: 0.65, margin: 0, fontSize: "0.85rem" }}>
          your hired help, on badge and on record - one token per project + agent, shown once, revocable any time
        </p>

        {loading ? (
          <p className="onedim" style={{ marginTop: 18 }}>loading...</p>
        ) : !me ? (
          <p className="onedim" style={{ marginTop: 18 }}>Not signed in. <Link href="/login">Log in</Link></p>
        ) : (
        <>
        {projects.length === 0 ? (
          <p className="onedim" style={{ marginTop: 18 }}>
            No projects yet. An agent token is minted for a project you own - <Link href="/start/project">start one</Link> first.
          </p>
        ) : (
          <>
            <h2 className="mono" style={{ opacity: 0.6, margin: "26px 0 4px", fontSize: "0.8rem", letterSpacing: "0.08em", textTransform: "uppercase" }}>Mint a token</h2>
            <div style={{ display: "grid", gap: 10, padding: "12px 0", borderTop: "1px solid rgba(255,255,255,0.06)" }}>
              <label style={{ display: "grid", gap: 4, fontSize: "0.9rem" }}>
                Project
                <select value={projectId} onChange={(e) => setProjectId(e.target.value)}
                  style={{ background: "transparent", color: "inherit", border: "1px solid rgba(255,255,255,0.2)", padding: "8px 10px", borderRadius: 6 }}>
                  {projects.map((p) => <option key={p.id} value={p.id} style={{ color: "#000" }}>{p.name} ({p.slug})</option>)}
                </select>
              </label>
              <label style={{ display: "grid", gap: 4, fontSize: "0.9rem" }}>
                Agent name
                <input value={agentName} onChange={(e) => setAgentName(e.target.value)} placeholder="e.g. build-runner"
                  style={{ background: "transparent", color: "inherit", border: "1px solid rgba(255,255,255,0.2)", padding: "8px 10px", borderRadius: 6 }} />
              </label>
              <div style={{ display: "grid", gap: 4 }}>
                <span className="mono" style={{ fontSize: "0.75rem", opacity: 0.6, textTransform: "uppercase", letterSpacing: "0.08em" }}>
                  write scopes (read is always on)
                </span>
                {SCOPES.map((s) => (
                  <label key={s} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: "0.9rem" }}>
                    <input type="checkbox" checked={scopes.includes(s)}
                      onChange={(e) => setScopes(e.target.checked ? [...scopes, s] : scopes.filter((x) => x !== s))} />
                    {s}
                    <span className="mono" style={{ opacity: 0.55, fontSize: "0.75rem" }}>
                      {s === "propose" ? "append a planned milestone" : s === "claim" ? "claim a planned milestone" : s === "close" ? "close with proof (receipt law)" : s === "ask_decision" ? "open a decision card for the owner (agent stall door)" : s === "update_page" ? "edit the project page fields (owner prerogative)" : "append a note"}
                    </span>
                  </label>
                ))}
              </div>
              <button onClick={mint} disabled={busy || !projectId || !agentName.trim()}
                style={{ justifySelf: "start", padding: "9px 16px", borderRadius: 8, border: "1px solid rgba(255,255,255,0.25)", background: "transparent", color: "inherit", cursor: "pointer" }}>
                {busy ? "working..." : "MINT TOKEN"}
              </button>
            </div>

            {minted && (
              <div style={{ marginTop: 12, padding: "12px 14px", border: "1px solid rgba(120,220,140,0.45)", borderRadius: 8 }}>
                <div className="mono" style={{ fontSize: "0.75rem", opacity: 0.7, textTransform: "uppercase", letterSpacing: "0.08em" }}>shown once — store it now</div>
                <div className="mono" style={{ wordBreak: "break-all", margin: "6px 0", fontSize: "0.9rem" }}>{minted}</div>
                <button onClick={() => { navigator.clipboard.writeText(minted).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1500); }); }}
                  style={{ padding: "6px 12px", borderRadius: 6, border: "1px solid rgba(255,255,255,0.25)", background: "transparent", color: "inherit", cursor: "pointer" }}>
                  {copied ? "COPIED" : "COPY"}
                </button>
                <div className="mono" style={{ fontSize: "0.78rem", opacity: 0.6, marginTop: 8 }}>
                  only its SHA-256 hash is kept - this is the one and only time the raw token exists in front of you
                </div>
              </div>
            )}
          </>
        )}

        <h2 className="mono" style={{ opacity: 0.6, margin: "26px 0 4px", fontSize: "0.8rem", letterSpacing: "0.08em", textTransform: "uppercase" }}>Your tokens</h2>
        {tokens.length === 0 ? (
          <p className="onedim" style={{ padding: "12px 0" }}>none yet - minted tokens land here with their audit line.</p>
        ) : (
          <div style={{ borderTop: "1px solid rgba(255,255,255,0.06)" }}>
            {tokens.map((t) => {
              let parsed: string[] = [];
              try { parsed = JSON.parse(t.scopes); } catch { /* honest empty */ }
              const revoked = Boolean(t.revoked_at);
              return (
                <div key={t.id} style={{ display: "flex", alignItems: "flex-start", gap: 14, padding: "12px 0", borderTop: "1px solid rgba(255,255,255,0.06)", opacity: revoked ? 0.55 : 1 }}>
                  <div style={{ flex: 1 }}>
                    <div style={{ fontSize: "0.97rem" }}>
                      {t.agent_name}
                      <span className="mono" style={{ opacity: 0.55, fontSize: "0.75em", marginLeft: 8 }}>{t.project_name}</span>
                      <span className="mono" style={{ marginLeft: 8, fontSize: "0.72rem", color: revoked ? "#e08080" : "#80c090" }}>
                        {revoked ? "REVOKED" : "ACTIVE"}
                      </span>
                    </div>
                    <div className="mono" style={{ opacity: 0.68, fontSize: "0.8rem", lineHeight: 1.5, marginTop: 2 }}>
                      scopes: {parsed.length ? parsed.join(", ") : "read only"} · created {t.created_at} · last used {t.last_used_at ?? "never"}
                    </div>
                  </div>
                  {!revoked && (
                    <button onClick={() => revoke(t.id)} disabled={busy}
                      style={{ padding: "6px 12px", borderRadius: 6, border: "1px solid rgba(224,128,128,0.5)", background: "transparent", color: "inherit", cursor: "pointer", fontSize: "0.82rem" }}>
                      REVOKE
                    </button>
                  )}
                  <button onClick={() => toggleLog(t.id)}
                    style={{ padding: "6px 12px", borderRadius: 6, border: "1px solid rgba(255,255,255,0.25)", background: "transparent", color: "inherit", cursor: "pointer", fontSize: "0.82rem" }}>
                    {logFor === t.id ? "HIDE LOG" : "LOG"}
                  </button>
                </div>
              );
            })}
          </div>
        )}
        {logFor && (
          <div style={{ marginTop: 14, borderTop: "1px solid rgba(255,255,255,0.15)", paddingTop: 12, fontSize: "0.85rem" }}>
            {logErr && <p style={{ color: "#ff8a8a" }}>{logErr}</p>}
            {!logErr && !logData && <p style={{ opacity: 0.7 }}>Loading…</p>}
            {logData && (
              <>
                <strong>{logData.token.agent_name}</strong>
                <span style={{ opacity: 0.7 }}> on {logData.token.project_slug} — write history</span>
                <span style={{ opacity: 0.7 }}>
                  {" · "}{logData.token.scopes.length ? `write: ${logData.token.scopes.join(", ")}` : "read only"}
                  {logData.token.revoked_at ? ` · revoked ${logData.token.revoked_at}` : ""}
                </span>
                {logData.writes.length === 0 ? (
                  <p style={{ opacity: 0.7, marginTop: 8 }}>No writes yet - every agent write lands here with its receipt id.</p>
                ) : (
                  <div style={{ marginTop: 8 }}>
                    {logData.writes.map((w) => (
                      <div key={w.receipt_id} style={{ borderBottom: "1px solid rgba(255,255,255,0.08)", padding: "6px 0" }}>
                        <span style={{ opacity: 0.7 }}>{w.ts}</span>
                        {" · "}<strong>{w.verb || "?"}</strong>
                        {w.milestone_title ? <> on {w.milestone_title}</> : null}
                        {w.milestone_id ? <span style={{ opacity: 0.6 }}> ({w.milestone_id})</span> : null}
                        {" · "}{w.outcome}
                        <div style={{ fontFamily: "monospace", fontSize: "0.75rem", opacity: 0.65, wordBreak: "break-all" }}>
                          receipt {w.receipt_id}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}
          </div>
        )}
        {note && <p className="mono" style={{ margin: "14px 0 0", fontSize: "0.85rem", opacity: 0.8 }}>{note}</p>}
        <p className="mono" style={{ marginTop: 22, fontSize: "0.78rem", opacity: 0.5, lineHeight: 1.6 }}>
          how an agent uses this token: it signs write calls with it and every action lands as a public receipt -
          see the milestone protocol spec (docs/SPECS/MCP-SPEC-COMPUTE-FUND.md).
        </p>
        </>
        )}
      </section>
    </main>
  );
}
