"use client";
// D5: the client half of /p/[slug], moved here verbatim when the page file
// became a server component whose only render duty beyond this is the one
// 'view' event (see ./page.tsx). Everything below is unchanged from the
// original client page.
import { useEffect, useState, Suspense } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import LiveProjectPanel from "../../../components/LiveProjectPanel";
import SharePanels from "../../../components/share-panels";
import ListeningEntry from "../../../components/listening-entry";
import OpsRail from "../../../components/ops-rail";
// CF-S51 (blueprint): project-scoped transit map + media surfaces.
import TransitMap from "../../components/transit-map";
import ProjectGallery from "../../components/project-gallery";
import CreatorStrip from "../../components/creator-strip";
import VideoEmbeds from "../../components/video-embeds";
import type { GalleryItem, ServedVideo } from "../../../lib/oembed";
import type { Creator } from "../../components/creator-strip";

type Meta = { cfq_id: string; name: string; question: string; deliverable: string; done_criteria: string; falsified_by: string; deadline: string; status?: string; logo_path?: string | null; hero_path?: string | null; repo_url?: string | null; links?: { label: string; url: string }[]; one_liner?: string; story?: string | null; roadmap?: string | null; gallery?: GalleryItem[]; video_embeds?: ServedVideo[]; creator?: Creator | null };

// Renders a DB-born project (created through the CFQ form). Seed projects keep their
// hand-built pages under /project/[slug]; both link types coexist during the sprint.
// DRAFT state: owner sees the badge + PUBLISH; strangers were served a 404 by the API.
function DbProjectInner() {
  const params = useParams<{ slug: string }>();
  const slug = params?.slug;
  const [meta, setMeta] = useState<Meta | null>(null);
  const [missing, setMissing] = useState(false);
  // D-TAKEDOWN: hidden imports render the hidden notice (takedown receipt
  // visible) instead of content — the page is hidden, provenance never deleted.
  const [hidden, setHidden] = useState<{ receipt: { id: string; ts: string; model: string; kind: string; outcome: string } | null; cfq_id?: string } | null>(null);
  const [isOwner, setIsOwner] = useState(false);
  const [me, setMe] = useState<{ display_name: string } | null>(null);
  const [published, setPublished] = useState(false);

  useEffect(() => {
    if (!slug) return;
    fetch(`/api/pubproj/${slug}`).then(r => r.json()).then(d => {
      if (d.error) { setMissing(true); return; }
      if (d.hidden) { setHidden(d); return; }
      setMeta(d);
    });
    fetch("/api/auth/me").then(r => r.json()).then(d => setMe(d.user));
  }, [slug]);

  useEffect(() => {
    if (!me || !meta || !slug) return;
    fetch("/api/ownerof", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ slug }) })
      .then(r => r.json()).then(d => setIsOwner(!!d.owner));
  }, [me, meta, slug]);

  async function publish() {
    const r = await fetch("/api/project", { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ slug, action: "publish" }) });
    if (r.ok) { setPublished(true); fetch(`/api/pubproj/${slug}`).then(r => r.json()).then(d => setMeta(d)); }
  }

  if (missing) return <main className="wrap"><p className="onedim">Unknown project.</p></main>;
  if (hidden) return (
    <main className="wrap">
      <section className="cfq">
        <div className="cfqhead"><span>HIDDEN BY PLATFORM ACTION</span></div>
        <h1>This import has been hidden</h1>
        <p className="cfqq">Hidden pending license check (takedown request path). The toggle law: takedown HIDES the page — receipt provenance is never deleted.</p>
        {hidden.receipt && (
          <p className="onedim">
            Takedown receipt <code>{hidden.receipt.id}</code> — {String(hidden.receipt.ts).slice(0, 19).replace("T", " ")} — {hidden.receipt.outcome}. It stays on the public receipts ledger.
          </p>
        )}
        <p className="onedim"><a href="/policy/content">Content policy</a> · <a href="/report">Report a problem</a></p>
      </section>
      <p className="backline"><Link href="/">← the fund</Link></p>
    </main>
  );
  if (!meta) return <main className="wrap"><p className="onedim">loading…</p></main>;

  return (
    <main className="wrap">
      <section className="phero" style={{ display: "block" }}>
        <p className="ptitle">{meta.cfq_id}{meta.status === "draft" && !published ? " · DRAFT (private to you)" : ""}</p>
        <h1>{meta.logo_path ? <img src={meta.logo_path} alt={`${meta.name} logo`} style={{ maxWidth: 42, marginRight: 8, verticalAlign: "middle" }} /> : null}{meta.name}</h1>
        {meta.one_liner && meta.one_liner !== meta.name && <p className="pmeta">{meta.one_liner}</p>}
        {/* CF-S50: the hero image (page face) - the owner-editable field.
            Honest absence: nothing renders until the owner sets one. */}
        {meta.hero_path && (
          <img src={meta.hero_path} alt={`${meta.name} hero image`} style={{ display: "block", width: "100%", maxWidth: 960, maxHeight: 420, objectFit: "cover", borderRadius: 12, margin: "10px 0 2px" }} />
        )}
        {meta.repo_url && <p className="pmeta"><a href={meta.repo_url} rel="noopener noreferrer">repo ↗</a></p>}
        {isOwner && meta.status === "draft" && !published && <p><button className="btn btn-primary" onClick={publish}>PUBLISH — make it public</button></p>}
      </section>
      {/* CF-S51 (blueprint public-view order): gallery carousel cycling beneath
          the hero band, the creator strip, the project's OWN transit map, then
          the MEDIA section. All four are honest-absence consumers - each
          renders nothing when its data is empty, so a project without gallery
          images / embeds keeps a byte-identical page. The map section carries
          no extra head: TransitMap ships its own 'MILESTONE TRANSIT MAP' head
          and renders null without ledger rows (an added head would orphan). */}
      <ProjectGallery items={meta.gallery ?? []} projectName={meta.name} />
      <CreatorStrip creator={meta.creator ?? null} links={meta.links ?? []} repoUrl={meta.repo_url ?? null} />
      <section aria-label="roadmap">
        <TransitMap slug={String(slug ?? "")} />
      </section>
      <VideoEmbeds videos={meta.video_embeds ?? []} />
      <section className="cfq">
        <div className="cfqhead"><span>THE QUESTION</span><span className="cfqid">{meta.cfq_id}</span></div>
        <p className="cfqq">{meta.question}</p>
        <div className="cfqhead"><span>DELIVERABLE</span></div>
        <p className="cfqf">{meta.deliverable}</p>
        <div className="cfqhead"><span>DONE CRITERIA</span></div>
        <p className="cfqf">{meta.done_criteria}</p>
        <div className="cfqhead"><span>FALSIFIED BY</span></div>
        <p className="cfqf">{meta.falsified_by}</p>
        {meta.story && (<div><div className="cfqhead"><span>THE STORY</span></div><p className="cfqf">{meta.story}</p></div>)}
        {meta.roadmap && (<div><div className="cfqhead"><span>THE BUILD PLAN</span></div><p className="cfqf" style={{ whiteSpace: "pre-line" }}>{meta.roadmap}</p></div>)}
        {meta.links && meta.links.length > 0 && (
          <div className="links-row" style={{ marginTop: 12 }}>
            {meta.links.map((l, i) => <a key={i} className="tag" href={l.url} rel="noopener noreferrer">{l.label || l.url}</a>)}
          </div>
        )}
      </section>
      <LiveProjectPanel slug={String(slug ?? "")} isOwner={isOwner} />
      {/* CF-S42 (spec §1.2/§4.3): MODEL SHARE + DONOR SHARE panels - pure
          consumers of the public share endpoint; honest absence (the panel
          never renders on failure/empty, zero layout change for everyone
          else). */}
      <SharePanels slug={String(slug ?? "")} />
      <ListeningEntry slug={String(slug ?? "")} />
      {/* ops rail (CF-S33, V3-22): Compute Fund only - the platform's own
          service runs on the ops line; later waves extend it to project
          pages running platform services. */}
      {slug === "compute-fund" && <OpsRail slug={String(slug ?? "")} />}
      <p className="backline"><Link href="/">← the fund</Link></p>
    </main>
  );
}

export default function DbProjectPage() {
  return (
    <Suspense fallback={<main className="wrap"><p className="onedim">loading…</p></main>}>
      <DbProjectInner />
    </Suspense>
  );
}
