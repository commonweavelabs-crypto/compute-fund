"use client";

// GUI 12/18 — the STACK CARD: a playlist displayed like the homepage's project
// cards, but the headline is the stack itself (title + claim "the text instead
// of just the category"). Thumbnail strip = the first tools of the playlist.
import Link from "next/link";
import { artThumb, artFor, THUMB_W, THUMB_H } from "../lib/art-map";

export type StackCardData = {
  id: string;
  slug: string;
  title: string;
  claim: string;
  items: number;
  stones: number;
  runners: number;
  thumbs?: Array<{ slug: string; name: string }>;
  featured?: number | boolean;
  mine?: boolean;
};

export default function StackCard({ s, wide, claim }: { s: StackCardData; wide?: boolean; claim?: boolean }) {
  const heads = claim
    ? { top: s.title, sub: s.claim }
    : { top: s.title, sub: "" };
  return (
    <Link href={`/stack/${s.slug}`} style={{ color: "inherit", textDecoration: "none", display: "block", width: "100%" }}>
      <article
        style={{
          border: "1px solid rgba(255,255,255,0.12)",
          borderRadius: 12,
          overflow: "hidden",
          background: "linear-gradient(180deg, rgba(255,255,255,0.055), rgba(255,255,255,0.02))",
          height: "100%",
          display: "flex",
          flexDirection: wide ? "row" : "column",
          transition: "transform .15s, box-shadow .15s",
        }}
        onMouseEnter={e => { (e.currentTarget as HTMLElement).style.transform = "translateY(-2px)"; (e.currentTarget as HTMLElement).style.boxShadow = "0 4px 16px rgba(0,0,0,0.4)"; }}
        onMouseLeave={e => { (e.currentTarget as HTMLElement).style.transform = ""; (e.currentTarget as HTMLElement).style.boxShadow = ""; }}
      >
        <div style={wide
          ? { padding: "14px 16px", display: "flex", alignItems: "center", gap: 14 }
          : { padding: "12px 14px", display: "flex", flexDirection: "column", gap: 6, flex: 1 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <h3 style={{ fontSize: wide ? "1.05rem" : "0.98rem", margin: 0, letterSpacing: "-0.01em", lineHeight: 1.25 }}>
              {heads.top}
            </h3>
            {s.mine && <span className="mono" style={{ fontSize: "0.7rem", padding: "2px 7px", borderRadius: 999, border: "1px solid rgba(255,255,255,0.25)" }}>yours</span>}
            {s.featured ? <span className="mono" style={{ fontSize: "0.7rem", padding: "2px 7px", borderRadius: 999, border: "1px solid rgba(255,255,255,0.25)" }}>maintainers' pick</span> : null}
          </div>
          <p className="mono" style={{ opacity: 0.72, fontSize: "0.8rem", margin: 0, display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical" as never, overflow: "hidden", minHeight: "1.9em" }}>
            {heads.sub || "curated playlist of tools that were run together"}
          </p>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginTop: "auto" }}>
            <span className="mono" style={{ fontSize: "0.78rem", opacity: 0.85 }}>{s.items} tool{s.items === 1 ? "" : "s"}</span>
            <span className="mono" style={{ fontSize: "0.78rem", opacity: 0.85 }}>● {s.stones} stone{s.stones === 1 ? "" : "s"}</span>
            {s.runners > 0 && <span className="mono" style={{ fontSize: "0.78rem", opacity: 0.85 }}>{s.runners} ran it</span>}
          </div>
          {s.thumbs && s.thumbs.length > 0 && (
            <div style={{ display: "flex", gap: 6, marginTop: wide ? 0 : 8 }}>
              {s.thumbs.map(t => (
                <img key={t.slug} src={artThumb(artFor(t.slug))} alt="" width={THUMB_W} height={THUMB_H}
                     style={{ height: 34, width: "auto", borderRadius: 6, border: "1px solid rgba(255,255,255,0.1)", objectFit: "cover" }} />
              ))}
              <span className="mono" style={{ fontSize: "0.72rem", opacity: 0.6, alignSelf: "center" }}>
                {s.thumbs.map(t => t.name.length > 14 ? t.name.slice(0, 13) + "…" : t.name).join(" · ")}{s.items > 3 ? ` +${s.items - 3}` : ""}
              </span>
            </div>
          )}
        </div>
      </article>
    </Link>
  );
}
