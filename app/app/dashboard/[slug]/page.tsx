"use client";

// CF-S32 step 1 (spec V3-21): the per-project insight view - engagement feed
// with weights (standing = the trust-ladder dollars at post time), funding
// status, and the CF-S28 step-5 endorsed-drafts tray (the CF-S28 ONE SOURCE
// ranks it; the page only renders). The per-milestone AI digest arrives with
// CF-S30 - honest absence until then. Client-rendered shell: the API
// contract carries the payload (DOM-level rendering is browser-lane).
import { useEffect, useState } from "react";

type Item = {
  id: string;
  milestone_id: string;
  author_name: string | null;
  standing_snapshot: number;
  kind: string;
  reason: string | null;
  body: string;
  created_at: string;
};

// CF-S28 step 5: the tray draft as served (the lib/listening.ts TrayDraft
// shape - the page renders, never re-ranks).
type Draft = {
  id: string;
  title: string;
  state: string | null;
  reason: string | null;
  created_at: string;
  author_name: string | null;
  author_standing: number;
  endorsements: number;
  endorsement_energy: number;
  via: string;
};

type View = {
  project: {
    slug: string;
    name: string;
    status: string;
    budget_credits: number;
    hidden_at: string | null;
    fund: { given: number; spent: number; held: number; available: number };
  };
  engagement: { count: number; items: Item[] };
  digest: null;
  endorsed_drafts: { drafts: Draft[]; draft_count: number; cancelled_count: number };
  // CF-S48 step 1 (spec V3-28): the owner-side registration + assignment
  // slots - the ACTIVE registered agents (dropdown feed; the revoked history
  // rides the /dashboard/<slug>/agents panel) + the spine stations with
  // their current direction. Owner-gated by construction (the payload is
  // owner-only: a stranger gets 404 - existence is never confirmed).
  agents: AgentOption[];
  milestones: Station[];
  // CF-S50 step 1 (PROJECT-PAGE-BLUEPRINT owner view): the page fields the
  // editor below renders + writes back through POST /api/project-page (the
  // owner door; the laws live in lib/page-edit.ts - ONE SOURCE, this page
  // only renders). Owner-gated by construction (the payload is owner-only:
  // a stranger gets 404 - existence is never confirmed).
  page: PageSlot;
};

// The page fields as served by GET /api/dashboard/<slug> (the claim note's
// field mapping of record: description -> story, thumbnail -> logo_path,
// hero -> hero_path; gallery/video ride the CF-S51 rail in their served
// shapes - lib/oembed.ts is the ONE SOURCE for both).
type PageSlot = {
  one_liner: string | null;
  description: string | null;
  thumbnail: string | null;
  hero: string | null;
  links: Array<{ label: string; url: string }>;
  gallery: Array<{ path: string; caption?: string }>;
  video_embeds: Array<{ provider: string; id: string; embedUrl: string; title: string; provenance: string }>;
};

type AgentOption = {
  id: string;
  agent_name: string;
  scopes: string[];
  created_at: string;
  last_used_at: string | null;
  revoked_at: string | null;
};

type Station = {
  id: string;
  title: string;
  state: string | null;
  assigned: {
    agent_name: string;
    ts: string;
    previous_agent_name: string | null;
    assigned_by_name: string | null;
  } | null;
};

const GLYPH: Record<string, string> = { comment: "💬", flag: "⚑", report: "⚠" };

// CF-S48 step 1: the owner's reassignment control for ONE station. The
// dropdown lists the project's ACTIVE registered agents (spec V3-28 item 3);
// APPLY rides POST /api/agents/reassign (the cancel-route family gate
// sequence - the server names every refusal). FUTURE-DIRECTING ONLY: the
// receipt + the assignment row are the record; the station state is
// untouched; past receipts are never edited. The raw receipt text never
// reaches the client (the output_hash/agent_error shape law - only ok/
// receipt_id/event ride the response).
function ReassignControl({ slug, station, agents, onDone }: {
  slug: string;
  station: Station;
  agents: AgentOption[];
  onDone: () => void;
}) {
  const [pick, setPick] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const apply = async () => {
    if (!pick || busy) return;
    setBusy(true);
    setMsg(null);
    try {
      const r = await fetch("/api/agents/reassign", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          project_slug: slug,
          milestone_id: station.id,
          agent_token_id: pick,
        }),
      });
      const d = await r.json().catch(() => ({}));
      if (r.ok && d.ok) {
        setMsg(`reassigned → ${d.agent} · receipt ${d.receipt_id}`);
        onDone();
      } else {
        setMsg(
          d.error ??
            (Array.isArray(d.errors)
              ? d.errors.map((e: { field: string; rule: string }) => `${e.field}: ${e.rule}`).join("; ")
              : `reassign failed (${r.status})`)
        );
      }
    } catch {
      setMsg("reassign failed - network.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
      <select
        value={pick}
        onChange={e => setPick(e.target.value)}
        disabled={busy}
        style={{ fontSize: "0.78rem", padding: "3px 6px", borderRadius: 6 }}
        aria-label={`assign ${station.id}`}
      >
        <option value="">{agents.length ? "pick an agent…" : "(no active agents)"}</option>
        {agents.map(a => (
          <option key={a.id} value={a.id}>{a.agent_name}</option>
        ))}
      </select>
      <button
        onClick={apply}
        disabled={!pick || busy}
        style={{ fontSize: "0.78rem", padding: "3px 10px", borderRadius: 6, cursor: pick && !busy ? "pointer" : "default" }}
      >
        {busy ? "applying…" : "APPLY"}
      </button>
      {msg && <span className="mono" style={{ fontSize: "0.72rem", opacity: 0.85 }}>{msg}</span>}
    </div>
  );
}

// CF-S50 step 1: the PAGE field editor (the blueprint's owner fields). Every
// change rides POST /api/project-page (the owner door) and lands as its own
// append-only receipt ('owner <id> edited <field>' - the laws live in
// lib/page-edit.ts, ONE SOURCE; this component only renders + collects). The
// door's field allowlist IS the negative law: milestone/receipt/ledger fields
// are NEVER editable here - unknown keys are refused BY NAME (422).
// Dirty-tracking: only touched fields ride the save (one receipt per CHANGED
// field - an untouched field writes no receipt).
function PageEditor({ slug, page, onDone }: {
  slug: string;
  page: PageSlot;
  onDone: () => void;
}) {
  const [oneLiner, setOneLiner] = useState(page.one_liner ?? "");
  const [desc, setDesc] = useState(page.description ?? "");
  const [thumb, setThumb] = useState(page.thumbnail ?? "");
  const [heroImg, setHeroImg] = useState(page.hero ?? "");
  const [links, setLinks] = useState<Array<{ label: string; url: string }>>(page.links ?? []);
  const [dirty, setDirty] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const mark = (f: string) => setDirty(d => new Set(d).add(f));

  const upload = async (file: File, field: "thumbnail" | "hero") => {
    setBusy(true); setMsg(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("kind", field === "thumbnail" ? "logo" : "hero"); // the upload rail's kinds (2 MB, png/jpg/webp/svg)
      const r = await fetch("/api/upload", { method: "POST", body: fd });
      const d = await r.json().catch(() => ({}));
      if (r.ok && typeof d.path === "string") {
        if (field === "thumbnail") setThumb(d.path); else setHeroImg(d.path);
        mark(field);
        setMsg(`uploaded → ${d.path} · SAVE to write it (receipted).`);
      } else {
        setMsg(d.error ?? `upload failed (${r.status}).`);
      }
    } catch {
      setMsg("upload failed - network.");
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    if (busy || dirty.size === 0) return;
    setBusy(true); setMsg(null);
    const payload: Record<string, unknown> = { slug };
    if (dirty.has("one_liner")) payload.one_liner = oneLiner;
    if (dirty.has("description")) payload.description = desc;
    if (dirty.has("thumbnail")) payload.thumbnail = thumb;
    if (dirty.has("hero")) payload.hero = heroImg;
    if (dirty.has("links")) payload.links = links;
    try {
      const r = await fetch("/api/project-page", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const d = await r.json().catch(() => ({}));
      if (r.ok && d.ok) {
        setMsg(`saved · ${(d.edits ?? []).join(" · ")}`);
        setDirty(new Set());
        onDone(); // the payload is the truth: re-fetch, the editor re-mounts fresh
      } else {
        setMsg(
          d.error ??
            (Array.isArray(d.errors)
              ? d.errors.map((e: { field: string; rule: string }) => `${e.field}: ${e.rule}`).join("; ")
              : `save failed (${r.status}).`)
        );
      }
    } catch {
      setMsg("save failed - network.");
    } finally {
      setBusy(false);
    }
  };

  const inputStyle: React.CSSProperties = { width: "100%", fontSize: "0.85rem", padding: "5px 7px", borderRadius: 6 };
  const rowStyle: React.CSSProperties = { display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" };
  const labelStyle: React.CSSProperties = { fontSize: "0.74rem", opacity: 0.75, minWidth: 84 };

  return (
    <div style={{ border: "1px solid rgba(128,128,128,0.35)", borderRadius: 10, padding: "12px 14px", background: "rgba(128,128,128,0.05)", marginBottom: 14 }}>
      <div style={{ display: "grid", gap: 10 }}>
        <div style={rowStyle}>
          <span style={labelStyle} className="mono">one-liner</span>
          <input
            value={oneLiner}
            onChange={e => { setOneLiner(e.target.value); mark("one_liner"); }}
            maxLength={200}
            disabled={busy}
            aria-label="project one-liner"
            style={inputStyle}
          />
          <span className="mono" style={{ fontSize: "0.68rem", opacity: 0.55 }}>{oneLiner.length}/200</span>
        </div>
        <div style={{ display: "grid", gap: 4 }}>
          <span style={labelStyle} className="mono">description (the story)</span>
          <textarea
            value={desc}
            onChange={e => { setDesc(e.target.value); mark("description"); }}
            maxLength={4000}
            rows={4}
            disabled={busy}
            aria-label="project description"
            style={{ ...inputStyle, resize: "vertical" }}
          />
          <span className="mono" style={{ fontSize: "0.68rem", opacity: 0.55 }}>{desc.length}/4000 · empty allowed (the page falls back to the one-liner)</span>
        </div>
        {([["thumbnail", thumb, setThumb, "logo", "discover face"] as const,
           ["hero", heroImg, setHeroImg, "hero", "page face"] as const]).map(([field, value, setValue, kind, face]) => (
          <div key={field} style={rowStyle}>
            <span style={labelStyle} className="mono">{field}</span>
            <span className="mono" style={{ fontSize: "0.72rem", opacity: 0.7, flex: 1, wordBreak: "break-all" }}>
              {value || `(none - ${face})`}
            </span>
            <label className="mono" style={{ fontSize: "0.72rem", cursor: "pointer", border: "1px solid rgba(128,128,128,0.4)", borderRadius: 6, padding: "3px 8px" }}>
              upload…
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp,image/svg+xml"
                style={{ display: "none" }}
                disabled={busy}
                onChange={e => { const f = e.target.files?.[0]; if (f) void upload(f, field); e.target.value = ""; }}
              />
            </label>
            {value && (
              <button
                onClick={() => { setValue(""); mark(field); }}
                disabled={busy}
                style={{ fontSize: "0.72rem", padding: "3px 8px", borderRadius: 6, cursor: "pointer" }}
              >
                clear
              </button>
            )}
          </div>
        ))}
        <div style={{ display: "grid", gap: 6 }}>
          <span style={labelStyle} className="mono">links (max 6)</span>
          {links.map((l, i) => (
            <div key={i} style={rowStyle}>
              <input
                value={l.label}
                placeholder="label"
                onChange={e => { const n = [...links]; n[i] = { ...n[i], label: e.target.value }; setLinks(n); mark("links"); }}
                maxLength={80}
                disabled={busy}
                aria-label={`link ${i} label`}
                style={{ ...inputStyle, maxWidth: 180 }}
              />
              <input
                value={l.url}
                placeholder="https://…"
                onChange={e => { const n = [...links]; n[i] = { ...n[i], url: e.target.value }; setLinks(n); mark("links"); }}
                maxLength={500}
                disabled={busy}
                aria-label={`link ${i} url`}
                style={inputStyle}
              />
              <button
                onClick={() => { setLinks(links.filter((_, j) => j !== i)); mark("links"); }}
                disabled={busy}
                style={{ fontSize: "0.72rem", padding: "3px 8px", borderRadius: 6, cursor: "pointer" }}
              >
                remove
              </button>
            </div>
          ))}
          <button
            onClick={() => { if (links.length < 6) { setLinks([...links, { label: "", url: "" }]); mark("links"); } }}
            disabled={busy || links.length >= 6}
            style={{ fontSize: "0.74rem", padding: "4px 10px", borderRadius: 6, cursor: links.length < 6 && !busy ? "pointer" : "default", justifySelf: "start" }}
          >
            {links.length >= 6 ? "cap reached (6)" : "+ add link"}
          </button>
        </div>
        <div style={rowStyle}>
          <button
            onClick={save}
            disabled={busy || dirty.size === 0}
            style={{ fontSize: "0.8rem", padding: "5px 14px", borderRadius: 6, cursor: dirty.size && !busy ? "pointer" : "default" }}
          >
            {busy ? "saving…" : `SAVE${dirty.size ? ` (${dirty.size} field${dirty.size === 1 ? "" : "s"})` : ""}`}
          </button>
          <span className="mono" style={{ fontSize: "0.7rem", opacity: 0.6 }}>
            {dirty.size === 0 ? "no changes yet" : `${dirty.size} field(s) dirty - only these ride the save`}
          </span>
        </div>
        {msg && <span className="mono" style={{ fontSize: "0.72rem", opacity: 0.85 }}>{msg}</span>}
      </div>
    </div>
  );
}

// CF-S50 step 1: the MEDIA editor - gallery images + video embeds ride the
// CF-S51 rail (POST /api/project-media) UNTOUCHED: the rail's own owner door +
// its own laws (upload-rail /u/ paths, GALLERY_CAP 12, the YouTube/Vimeo/
// Bilibili whitelist). No second media door, no re-implementation (the
// modular law); the rail echoes the post-write state and the page re-reads.
function MediaEditor({ slug, page, onDone }: {
  slug: string;
  page: PageSlot;
  onDone: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [videoUrl, setVideoUrl] = useState("");

  const act = async (payload: Record<string, unknown>, okMsg: string) => {
    setBusy(true); setMsg(null);
    try {
      const r = await fetch("/api/project-media", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ slug, ...payload }),
      });
      const d = await r.json().catch(() => ({}));
      if (r.ok && d.ok) {
        setMsg(okMsg);
        onDone();
      } else {
        setMsg(d.error ?? `media action failed (${r.status}).`);
      }
    } catch {
      setMsg("media action failed - network.");
    } finally {
      setBusy(false);
    }
  };

  const uploadGallery = async (file: File) => {
    setBusy(true); setMsg(null);
    let path: string | null = null;
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("kind", "logo"); // the rail stores /u/<name> regardless of kind; the path is what matters
      const r = await fetch("/api/upload", { method: "POST", body: fd });
      const d = await r.json().catch(() => ({}));
      if (r.ok && typeof d.path === "string") path = d.path;
      else setMsg(d.error ?? `upload failed (${r.status}).`);
    } catch {
      setMsg("upload failed - network.");
    } finally {
      setBusy(false);
    }
    if (path) await act({ action: "add_gallery", path }, `gallery ← ${path}`);
  };

  return (
    <div style={{ border: "1px solid rgba(128,128,128,0.35)", borderRadius: 10, padding: "12px 14px", background: "rgba(128,128,128,0.05)", marginBottom: 14 }}>
      <div style={{ display: "grid", gap: 10 }}>
        <div style={{ display: "grid", gap: 6 }}>
          <span className="mono" style={{ fontSize: "0.74rem", opacity: 0.75 }}>gallery (max 12 · 2 MB images)</span>
          {(page.gallery ?? []).map((g, i) => (
            <div key={i} style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
              <span className="mono" style={{ fontSize: "0.72rem", opacity: 0.75, flex: 1, wordBreak: "break-all" }}>
                {g.path}{g.caption ? ` · ${g.caption}` : ""}
              </span>
              <button
                onClick={() => void act({ action: "remove_gallery", index: i }, "gallery row removed")}
                disabled={busy}
                style={{ fontSize: "0.72rem", padding: "3px 8px", borderRadius: 6, cursor: "pointer" }}
              >
                remove
              </button>
            </div>
          ))}
          {(page.gallery ?? []).length === 0 && (
            <span className="mono" style={{ fontSize: "0.72rem", opacity: 0.55 }}>no gallery images yet</span>
          )}
          <label className="mono" style={{ fontSize: "0.74rem", cursor: "pointer", border: "1px solid rgba(128,128,128,0.4)", borderRadius: 6, padding: "4px 10px", justifySelf: "start" }}>
            + upload image
            <input
              type="file"
              accept="image/png,image/jpeg,image/webp,image/svg+xml"
              style={{ display: "none" }}
              disabled={busy}
              onChange={e => { const f = e.target.files?.[0]; if (f) void uploadGallery(f); e.target.value = ""; }}
            />
          </label>
        </div>
        <div style={{ display: "grid", gap: 6 }}>
          <span className="mono" style={{ fontSize: "0.74rem", opacity: 0.75 }}>video embeds (whitelist: YouTube / Vimeo / Bilibili)</span>
          {(page.video_embeds ?? []).map((v, i) => (
            <div key={i} style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
              <span className="mono" style={{ fontSize: "0.72rem", opacity: 0.75, flex: 1, wordBreak: "break-all" }}>
                {v.provider} · {v.title || "(untitled)"} · {v.provenance}
              </span>
              <button
                onClick={() => void act({ action: "remove_video", index: i }, "video removed")}
                disabled={busy}
                style={{ fontSize: "0.72rem", padding: "3px 8px", borderRadius: 6, cursor: "pointer" }}
              >
                remove
              </button>
            </div>
          ))}
          {(page.video_embeds ?? []).length === 0 && (
            <span className="mono" style={{ fontSize: "0.72rem", opacity: 0.55 }}>no video embeds yet</span>
          )}
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <input
              value={videoUrl}
              onChange={e => setVideoUrl(e.target.value)}
              placeholder="https://youtube.com/watch?v=…"
              disabled={busy}
              aria-label="video url"
              style={{ flex: 1, minWidth: 220, fontSize: "0.8rem", padding: "5px 7px", borderRadius: 6 }}
            />
            <button
              onClick={() => { if (videoUrl.trim()) { void act({ action: "add_video", url: videoUrl.trim() }, "video added"); setVideoUrl(""); } }}
              disabled={busy || !videoUrl.trim()}
              style={{ fontSize: "0.74rem", padding: "4px 10px", borderRadius: 6, cursor: videoUrl.trim() && !busy ? "pointer" : "default" }}
            >
              + add video
            </button>
          </div>
        </div>
        {msg && <span className="mono" style={{ fontSize: "0.72rem", opacity: 0.85 }}>{msg}</span>}
      </div>
    </div>
  );
}

export default function InsightPage({ params }: { params: Promise<{ slug: string }> }) {
  const [slug, setSlug] = useState<string | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "signin" | "missing" | "error">("loading");
  const [view, setView] = useState<View | null>(null);
  // CF-S48 step 1: the reassignment reload counter - APPLY re-fetches the
  // insight payload so the direction + the event line move server-side (the
  // decisions onDone pattern: the payload is the truth, the page re-reads).
  const [bump, setBump] = useState(0);

  useEffect(() => {
    let alive = true;
    params.then(p => setSlug(p.slug));
    return () => { alive = false; };
  }, [params]);

  useEffect(() => {
    if (!slug) return;
    let alive = true;
    fetch(`/api/dashboard/${encodeURIComponent(slug)}`)
      .then(async r => {
        if (!alive) return;
        if (r.status === 401) { setState("signin"); return; }
        if (r.status === 404) { setState("missing"); return; }
        if (!r.ok) { setState("error"); return; }
        const d = await r.json();
        if (d && d.project && d.engagement) { setView(d as View); setState("ready"); }
        else setState("error");
      })
      .catch(() => { if (alive) setState("error"); });
    return () => { alive = false; };
  }, [slug, bump]);

  return (
    <main style={{ maxWidth: 860, margin: "0 auto", padding: "28px 16px" }}>
      <p className="mono" style={{ fontSize: "0.74rem", opacity: 0.6, margin: "0 0 10px" }}>
        <a href="/dashboard" style={{ color: "inherit", textDecoration: "underline" }}>creator dashboard</a>
      </p>
      {state === "signin" && (
        <p style={{ fontSize: "0.9rem" }}>
          Sign in to see your project insights. <a href="/login" style={{ textDecoration: "underline" }}>Sign in</a>
        </p>
      )}
      {state === "missing" && <p style={{ fontSize: "0.9rem" }}>Unknown project — or it is not yours to see.</p>}
      {(state === "loading") && <p className="mono" style={{ opacity: 0.6, fontSize: "0.8rem" }}>loading…</p>}
      {state === "error" && <p className="mono" style={{ opacity: 0.6, fontSize: "0.8rem" }}>could not load the insight view.</p>}
      {state === "ready" && view && (
        <>
          <h1 style={{ fontSize: "1.3rem", margin: "0 0 4px" }}>{view.project.name}</h1>
          <p className="mono" style={{ opacity: 0.7, fontSize: "0.76rem", margin: "0 0 14px" }}>
            {view.project.slug} · {view.project.status} · budget {view.project.budget_credits} credits
            {view.project.hidden_at ? " · hidden (takedown review)" : ""}
          </p>
          <div className="mono" style={{ fontSize: "0.78rem", opacity: 0.85, border: "1px solid rgba(128,128,128,0.35)", borderRadius: 10, padding: "10px 12px", background: "rgba(128,128,128,0.06)", marginBottom: 18 }}>
            funding: given ${view.project.fund.given.toFixed(2)} · spent ${view.project.fund.spent.toFixed(2)} · held ${view.project.fund.held.toFixed(2)} · available ${view.project.fund.available.toFixed(2)}
          </div>

          <h2 style={{ fontSize: "1rem", margin: "22px 0 4px" }}>Page + media editor (owner fields)</h2>
          <p className="mono" style={{ opacity: 0.6, fontSize: "0.72rem", margin: "0 0 10px" }}>
            Every field change is receipted (&apos;owner &lt;id&gt; edited &lt;field&gt;&apos;) · milestone/receipt/ledger fields are NEVER editable here - the door refuses unknown fields by name · gallery + video ride the CF-S51 media rail (owner door, upload-rail paths, embed whitelist).
          </p>
          <PageEditor key={`pe-${JSON.stringify(view.page)}`} slug={view.project.slug} page={view.page} onDone={() => setBump(b => b + 1)} />
          <MediaEditor key={`me-${JSON.stringify(view.page)}`} slug={view.project.slug} page={view.page} onDone={() => setBump(b => b + 1)} />

          <h2 style={{ fontSize: "1rem", margin: "22px 0 4px" }}>
            Milestones + assignment (owner controls)
            {" · "}
            <a href={`/dashboard/${encodeURIComponent(view.project.slug)}/agents`} style={{ color: "inherit", textDecoration: "underline", fontSize: "0.8rem" }}>agent registration →</a>
          </h2>
          <p className="mono" style={{ opacity: 0.6, fontSize: "0.72rem", margin: "0 0 10px" }}>
            Reassignment is the owner&apos;s prerogative (V3-27) · it directs FUTURE claims only - past receipts are never edited · agents may not reassign · community votes untouched.
          </p>
          {(view.milestones ?? []).length === 0 && (
            <p style={{ fontSize: "0.85rem", opacity: 0.75 }}>
              No protocol milestones on this project yet - nothing to assign. (The ledger cards live on the project page.)
            </p>
          )}
          <div style={{ display: "grid", gap: 10 }}>
            {(view.milestones ?? []).map(st => (
              <div key={st.id} style={{ border: "1px solid rgba(128,128,128,0.3)", borderRadius: 10, padding: "10px 12px", background: "rgba(128,128,128,0.04)" }}>
                <div className="mono" style={{ fontSize: "0.72rem", opacity: 0.7 }}>
                  {st.id} · {st.state ?? "planned"}
                  {st.assigned
                    ? <> · directed: <strong>{st.assigned.agent_name}</strong> · {new Date(st.assigned.ts).toLocaleString()}{st.assigned.previous_agent_name ? ` (from ${st.assigned.previous_agent_name})` : ""}{st.assigned.assigned_by_name ? ` · owner ${st.assigned.assigned_by_name}` : ""}</>
                    : " · unassigned"}
                </div>
                <p style={{ fontSize: "0.88rem", margin: "4px 0 8px", lineHeight: 1.45 }}>{st.title}</p>
                <ReassignControl slug={view.project.slug} station={st} agents={view.agents ?? []} onDone={() => setBump(b => b + 1)} />
              </div>
            ))}
          </div>

          <h2 style={{ fontSize: "1rem", margin: "22px 0 4px" }}>Engagement</h2>
          <p className="mono" style={{ opacity: 0.6, fontSize: "0.72rem", margin: "0 0 10px" }}>
            {view.engagement.count} items, newest first · weight = the commenter&apos;s standing (dollars funded at post time) · anonymous words carry zero weight.
          </p>
          {view.engagement.count === 0 && (
            <p style={{ fontSize: "0.85rem", opacity: 0.75 }}>No comments, flags or reports on this project yet.</p>
          )}
          <div style={{ display: "grid", gap: 10 }}>
            {view.engagement.items.map(it => (
              <div key={it.id} style={{ border: "1px solid rgba(128,128,128,0.3)", borderRadius: 10, padding: "10px 12px", background: "rgba(128,128,128,0.04)" }}>
                <div className="mono" style={{ fontSize: "0.72rem", opacity: 0.7 }}>
                  {GLYPH[it.kind] ?? "·"} {it.kind} · {it.author_name ?? "anonymous"} · standing {it.standing_snapshot} · {new Date(it.created_at).toLocaleString()} · milestone {it.milestone_id}
                </div>
                <p style={{ fontSize: "0.85rem", margin: "6px 0 0", lineHeight: 1.5 }}>{it.body}</p>
                {it.kind === "flag" && it.reason && (
                  <p className="mono" style={{ fontSize: "0.74rem", margin: "6px 0 0", opacity: 0.85 }}>reason: {it.reason}</p>
                )}
              </div>
            ))}
          </div>

          <h2 style={{ fontSize: "1rem", margin: "22px 0 4px" }}>Endorsed drafts (real energy first)</h2>
          <p className="mono" style={{ opacity: 0.6, fontSize: "0.72rem", margin: "0 0 10px" }}>
            The CF-S28 tray, ranked by endorsement energy (author standing the tie-break) · a cancelled draft is decided - it leaves the ranking, the stone stays on the line · you decide promotion; nothing auto-builds from noise.
          </p>
          {view.endorsed_drafts.drafts.length === 0 && (
            <p style={{ fontSize: "0.85rem", opacity: 0.75 }}>
              No drafts proposed on this project yet.
              {view.endorsed_drafts.cancelled_count > 0
                ? ` ${view.endorsed_drafts.cancelled_count} decided by the owner - the stone stays on the line.`
                : ""}
            </p>
          )}
          <div style={{ display: "grid", gap: 10 }}>
            {view.endorsed_drafts.drafts.map(d => (
              <div key={d.id} style={{ border: "1px solid rgba(128,128,128,0.3)", borderRadius: 10, padding: "10px 12px", background: "rgba(128,128,128,0.04)" }}>
                <div className="mono" style={{ fontSize: "0.72rem", opacity: 0.7 }}>
                  {d.via} · {d.state ?? "in review"} · {d.endorsements} endorsement{d.endorsements === 1 ? "" : "s"} · energy {d.endorsement_energy} · author {d.author_name ?? "unknown"} (standing {d.author_standing}) · {new Date(d.created_at).toLocaleString()}
                </div>
                <p style={{ fontSize: "0.9rem", margin: "6px 0 0", lineHeight: 1.5 }}>{d.title}</p>
                <p className="mono" style={{ fontSize: "0.72rem", margin: "4px 0 0", opacity: 0.8 }}>
                  <a href={`/listen/${encodeURIComponent(view.project.slug)}`} style={{ color: "inherit", textDecoration: "underline" }}>review in the room</a>
                </p>
              </div>
            ))}
          </div>
          <p className="mono" style={{ opacity: 0.6, fontSize: "0.74rem", margin: "14px 0 0" }}>
            Per-milestone AI digests arrive with CF-S30. Nothing invented in the meantime.
          </p>
        </>
      )}
    </main>
  );
}