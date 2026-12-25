"use client";
// /create, the creator workspace (ROADMAP D3-CREATE-FLOW).
// One surface for the whole create path: CFQ-linted intake (the Question
// Standard rejects bad answers at the door, field by field), image/logo upload
// (the static rail, no third-party host, per D3 law), repo/links fields,
// DRAFT state (private, personal-profile workspace), PUBLISH -> public page,
// and org/business-account creation UNDER the user (transferable per law).
// SPREAD-400 law: the content-agreement gate comes FIRST on every opener
// surface, shared with /start/project so the law copy is single-sourced.
// Private workspace: signed-out visitors get the sign-in card (same law as
// /account, the data behind it is personal).
import { useEffect, useState } from "react";
import Link from "next/link";
import ContentAgreementGate from "../../components/ContentAgreementGate";

const FIELDS = [
  ["question", "The Question", 'One falsifiable sentence: "Given <input>, does applying <method> produce <output>?"'],
  ["data_inputs", "Data inputs", "Named, versioned, accessible: URL/hash/corpus + license."],
  ["method", "Method (JSON array of models/tools)", 'e.g. ["qwen3:8b","llama.cpp"] — also the gateway allowlist'],
  ["deliverable", "Deliverable", "The concrete artifact a stranger can inspect."],
  ["done_criteria", "Done criteria", "Quantified thresholds. Numbers required."],
  ["falsified_by", "Falsified by", "The observation that would refute the work. No hedging."],
  ["review_process", "Review process", "Who checks done-criteria and how."],
  ["assumptions", "Assumptions & risks", "Premises and pipeline breakage modes."],
] as const;

type OwnedProject = { id: string; cfq_id: string; slug: string; name: string; status: string };
type OrgRow = { slug: string; name: string };

export default function CreateWorkspacePage() {
  const [me, setMe] = useState<{ display_name: string } | null>(null);
  const [loading, setLoading] = useState(true);
  // SPREAD-400: the gate must be passed before the workspace renders.
  const [ack, setAck] = useState(false);
  const [projects, setProjects] = useState<OwnedProject[]>([]);
  const [orgs, setOrgs] = useState<OrgRow[]>([]);

  const [slugName, setSlugName] = useState("");
  const [oneLiner, setOneLiner] = useState("");
  const [budget, setBudget] = useState("");
  const [deadline, setDeadline] = useState("");
  const [repoUrl, setRepoUrl] = useState("");
  const [links, setLinks] = useState("");
  const [story, setStory] = useState("");
  const [roadmap, setRoadmap] = useState("");
  const [logoPath, setLogoPath] = useState("");
  const [orgSlug, setOrgSlug] = useState("");
  const [fields, setFields] = useState<Record<string, string>>({});
  const [errors, setErrors] = useState<{ field: string; rule: string }[]>([]);
  const [created, setCreated] = useState<{ slug: string; cfq_id: string; status: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [orgName, setOrgName] = useState("");
  const [orgBusy, setOrgBusy] = useState(false);
  const [orgNote, setOrgNote] = useState("");

  useEffect(() => {
    fetch("/api/auth/me").then(r => r.json()).then(d => setMe(d.user ?? null)).catch(() => setMe(null)).finally(() => setLoading(false));
  }, []);

  function refresh() {
    fetch("/api/account").then(r => r.json()).then(d => setProjects(d.projects ?? [])).catch(() => {});
    fetch("/api/org").then(r => r.json()).then(d => setOrgs(d.orgs ?? [])).catch(() => {});
  }
  useEffect(() => { if (me) refresh(); }, [me]);

  async function publish(slug: string) {
    const r = await fetch("/api/project", { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ slug, action: "publish" }) });
    if (r.ok) { refresh(); }
    else {
      const d = await r.json().catch(() => ({}));
      setErrors([{ field: "publish", rule: d.error || d.reason || "Publish failed" }]);
    }
  }

  async function upload(f: File | undefined) {
    if (!f) return;
    setUploading(true);
    const fd = new FormData(); fd.set("file", f); fd.set("kind", "logo");
    const r = await fetch("/api/upload", { method: "POST", body: fd });
    const d = await r.json().catch(() => ({}));
    setUploading(false);
    if (r.ok && d.path) setLogoPath(d.path); else setErrors([{ field: "logo", rule: d.error ?? "Upload failed." }]);
  }

  async function createOrg() {
    if (!orgName.trim()) return;
    setOrgBusy(true); setOrgNote("");
    const r = await fetch("/api/org", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: orgName }) });
    const d = await r.json().catch(() => ({}));
    setOrgBusy(false);
    if (r.ok) { setOrgName(""); setOrgSlug(d.slug); setOrgNote(`Org "${d.slug}" created and selected below, transferable any time.`); refresh(); }
    else setOrgNote(d.error ?? "Org creation failed.");
  }

  async function submit(e: React.FormEvent, asDraft: boolean) {
    e.preventDefault();
    setBusy(true);
    const res = await fetch("/api/project", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: slugName, one_liner: oneLiner, budget_credits: Number(budget), deadline,
        repo_url: repoUrl,
        links: links ? links.split("\n").map(l => { const [label, url] = l.split("|"); return { label: (label ?? "").trim(), url: (url ?? "").trim() }; }).filter(x => x.url) : [],
        story: story, roadmap: roadmap,
        logo_path: logoPath || undefined, status: asDraft ? "draft" : "active",
        org_slug: orgSlug || undefined, ...fields,
      }),
    });
    const data = await res.json().catch(() => ({}));
    setBusy(false);
    if (res.ok) { setCreated(data); refresh(); }
    else setErrors(data.errors ?? [{ field: "server", rule: data.error ?? "Creation failed." }]);
  }

  if (loading) return <main className="wrap"><p className="onedim">loading…</p></main>;

  if (!me) return (
    <main className="wrap">
      <section className="auth-card">
        <p className="ptitle">CREATOR WORKSPACE</p>
        <h1 className="auth-h">Sign in to your workspace.</h1>
        <p className="auth-lead">Your drafts are private to you, this workspace holds them until you press PUBLISH.</p>
        <p><a className="btn btn-primary" href={`/login?next=${encodeURIComponent("/create")}`}>Sign in</a></p>
      </section>
    </main>
  );

  if (!ack) return <ContentAgreementGate onAgreed={() => setAck(true)} />;

  if (created) return (
    <main className="wrap">
      <section className="auth-card">
        <p className="ptitle">{created.status === "draft" ? "SAVED AS DRAFT" : "PROJECT OPEN"}</p>
        <h1 className="auth-h">{created.cfq_id}</h1>
        {created.status === "draft" ? (
          <>
            <p className="auth-lead">Private to you, it lives in your workspace below. Open it any time and press PUBLISH when it's ready.</p>
            <p className="auth-lead"><Link href={`/p/${created.slug}`}>Open your draft →</Link></p>
          </>
        ) : (
          <p className="auth-lead">Your question is live at <Link href={`/project/${created.slug}`}>/project/{created.slug}</Link>.</p>
        )}
        <p><button className="btn ghost" type="button" onClick={() => setCreated(null)}>← back to the workspace</button></p>
      </section>
    </main>
  );

  return (
    <main className="wrap">
      <section className="form-card">
        <p className="ptitle">CREATOR WORKSPACE</p>
        <h1 className="auth-h">Every experiment starts with the same question.</h1>

        <h2 className="cf0-h2 cf0-display" style={{ margin: "18px 0 8px", fontSize: "1.05rem" }}>Your projects</h2>
        {projects.length === 0 && <p className="onedim">None yet, the form below is where it starts.</p>}
        {projects.map(p => (
          <div className="card" key={String(p.slug)} style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
            <span className="cfqbadge">{String(p.cfq_id)}</span>
            <Link href={`/project/${p.slug}`} className="cardlink" style={{ flex: "1 1 auto" }}>{String(p.name)}</Link>
            {String(p.status) === "draft" ? (
              <>
                <span className="cfqbadge">DRAFT · private</span>
                <button className="btn btn-primary" type="button" onClick={() => publish(String(p.slug))}>PUBLISH — make it public</button>
              </>
            ) : (
              <span className="cfqbadge">PUBLIC</span>
            )}
          </div>
        ))}
      </section>

      <section className="form-card" style={{ marginTop: 18 }}>
        <p className="ptitle">NEW PROJECT</p>
        {errors.length > 0 && (
          <div className="form-error-block" role="alert">
            <p className="form-error-h">The standard rejected these fields:</p>
            <ul>{errors.map((e, i) => <li key={i}><b>{e.field}</b>: {e.rule}</li>)}</ul>
          </div>
        )}
        <form onSubmit={(e) => { e.preventDefault(); submit(e, false); }} className="auth-form">
          <label className="lbl">project name
            <input className="inp" required value={slugName} onChange={(e) => setSlugName(e.target.value)} placeholder="Chunked analysis of the N-001 corpus" />
          </label>
          <label className="lbl">one-liner
            <input className="inp" required value={oneLiner} onChange={(e) => setOneLiner(e.target.value)} placeholder="What this project does in one line" />
          </label>
          {FIELDS.map(([key, label, hint]) => (
            <label className="lbl" key={key}>{label}
              <textarea className="inp" required rows={key === "question" ? 3 : 2}
                placeholder={hint}
                value={fields[key] ?? ""}
                onChange={(e) => setFields({ ...fields, [key]: e.target.value })} />
              <span className="hint">{hint}</span>
            </label>
          ))}
          <div className="grid-2">
            <label className="lbl">budget (credits)
              <input className="inp" type="number" required min={1} value={budget} onChange={(e) => setBudget(e.target.value)} placeholder="2000" />
            </label>
            <label className="lbl">deadline
              <input className="inp" type="date" required value={deadline} onChange={(e) => setDeadline(e.target.value)} />
            </label>
          </div>
          <div className="grid-2">
            <label className="lbl">repo
              <input className="inp" type="url" value={repoUrl} onChange={(e) => setRepoUrl(e.target.value)} placeholder="https://github.com/you/the-work" />
            </label>
            <label className="lbl">logo
              <input className="inp" type="file" accept="image/png,image/jpeg,image/webp,image/svg+xml" disabled={uploading}
                onChange={(e) => upload(e.target.files?.[0])} />
              {logoPath && <img src={logoPath} alt="project logo preview" className="projlogo" style={{ maxWidth: 64 }} />}
            </label>
          </div>
          <label className="lbl">links (one per line: label|url)
            <textarea className="inp" rows={2} value={links} onChange={(e) => setLinks(e.target.value)} placeholder="Code|https://github.com/you/the-work" />
          </label>
          <label className="lbl">the story
            <textarea className="inp" rows={4} value={story} onChange={(e) => setStory(e.target.value)} placeholder="What this is and why it matters, your words, your page." />
          </label>
          <label className="lbl">the build plan
            <textarea className="inp" rows={4} value={roadmap} onChange={(e) => setRoadmap(e.target.value)} placeholder="One milestone per line. People fund plans they can check." />
          </label>

          <div className="grid-2">
            <label className="lbl">create an org (business account)
              <span style={{ display: "flex", gap: 8 }}>
                <input className="inp" value={orgName} onChange={(e) => setOrgName(e.target.value)} placeholder="Studio or company name" />
                <button className="btn ghost" type="button" disabled={orgBusy || !orgName.trim()} onClick={(ev) => { ev.preventDefault(); createOrg(); }}>
                  {orgBusy ? "…" : "Create"}
                </button>
              </span>
              <span className="hint">An org holds projects under your account, transferable any time, no re-create.</span>
            </label>
            <label className="lbl">held by
              <select className="inp" value={orgSlug} onChange={(e) => setOrgSlug(e.target.value)}>
                <option value="">personal profile</option>
                {orgs.map(o => <option key={o.slug} value={o.slug}>{o.name}</option>)}
              </select>
              <span className="hint">{orgNote || "org default-recommended; transferable any time, no re-create."}</span>
            </label>
          </div>

          <div className="grid-2">
            <button className="btn btn-primary" type="button" disabled={busy} onClick={(ev) => { ev.preventDefault(); submit(ev, false); }}>
              {busy ? "Linting…" : "Open the question"}
            </button>
            <button className="btn ghost" type="button" disabled={busy} onClick={(ev) => { ev.preventDefault(); submit(ev, true); }} title="Private to you until you press PUBLISH">
              {busy ? "…" : "Save as DRAFT"}
            </button>
          </div>
        </form>
      </section>
    </main>
  );
}