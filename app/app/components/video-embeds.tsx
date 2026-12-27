"use client";

// CF-S51 MEDIA section (blueprint: "owner-pasted video embeds (whitelisted) +
// platform-produced feature videos (our series covers) - labeled differently
// so audiences know provenance").
//
// Security law (lib/oembed.ts): the iframe src is the DERIVED embedUrl from
// the whitelist parse - pubproj never serves a raw stored url here, and an
// entry that fails the whitelist never reaches this component at all. The
// provenance label is the row's own ask: CREATOR vs PLATFORM PRODUCTION.
//
// CF-S69 unslop polish: furniture in app/globals.css (cf0- section), tokens
// only (--phos/--tx-dim/--panel/--line), zero hardcoded color.

import type { ServedVideo } from "../../lib/oembed";

export default function VideoEmbeds({ videos }: { videos: ServedVideo[] }) {
  if (!videos || videos.length === 0) return null; // honest absence
  return (
    <section className="cf0-media" aria-label="media">
      <div className="cfqhead"><span>MEDIA</span><span className="cfqid">{videos.length} EMBED{(videos.length === 1) ? "" : "S"}</span></div>
      <div className="cf0-media-grid">
        {videos.map((v, i) => (
          <figure key={`${v.provider}-${v.id}-${i}`} className="cf0-media-item">
            <div className="cf0-media-frame">
              <iframe
                src={v.embedUrl}
                title={v.title || `${v.provider} video ${i + 1}`}
                loading="lazy"
                allow="accelerometer; autoplay; clipboard-write; encrypted-media; picture-in-picture; web-share"
                allowFullScreen
                referrerPolicy="strict-origin-when-cross-origin"
              />
            </div>
            <figcaption className="cf0-media-cap mono">
              <span className={`cf0-media-prov${v.provenance === "platform" ? " platform" : ""}`}>
                {v.provenance === "platform" ? "PLATFORM PRODUCTION" : "CREATOR"}
              </span>
              {v.title && <span className="cf0-media-title">{v.title}</span>}
            </figcaption>
          </figure>
        ))}
      </div>
    </section>
  );
}
