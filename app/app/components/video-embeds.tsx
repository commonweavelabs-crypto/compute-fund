"use client";

// CF-S51 MEDIA section (blueprint: "owner-pasted video embeds (whitelisted) +
// platform-produced feature videos (our series covers) - labeled differently
// so audiences know provenance").
//
// Security law (lib/oembed.ts): the iframe src is the DERIVED embedUrl from
// the whitelist parse - pubproj never serves a raw stored url here, and an
// entry that fails the whitelist never reaches this component at all. The
// provenance label is the row's own ask: CREATOR vs PLATFORM PRODUCTION.

import type { ServedVideo } from "../../lib/oembed";

export default function VideoEmbeds({ videos }: { videos: ServedVideo[] }) {
  if (!videos || videos.length === 0) return null; // honest absence
  return (
    <section className="cf-media" aria-label="media">
      <style>{CSS}</style>
      <div className="cfqhead"><span>MEDIA</span><span className="cfqid">{videos.length} EMBED{(videos.length === 1) ? "" : "S"}</span></div>
      <div className="cf-media-grid">
        {videos.map((v, i) => (
          <figure key={`${v.provider}-${v.id}-${i}`} className="cf-media-item">
            <div className="cf-media-frame">
              <iframe
                src={v.embedUrl}
                title={v.title || `${v.provider} video ${i + 1}`}
                loading="lazy"
                allow="accelerometer; autoplay; clipboard-write; encrypted-media; picture-in-picture; web-share"
                allowFullScreen
                referrerPolicy="strict-origin-when-cross-origin"
              />
            </div>
            <figcaption className="cf-media-cap mono">
              <span className={`cf-media-prov${v.provenance === "platform" ? " platform" : ""}`}>
                {v.provenance === "platform" ? "PLATFORM PRODUCTION" : "CREATOR"}
              </span>
              {v.title && <span className="cf-media-title">{v.title}</span>}
            </figcaption>
          </figure>
        ))}
      </div>
    </section>
  );
}

const CSS = `
  .cf-media { margin: 18px 0 4px; }
  .cf-media-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 14px; }
  .cf-media-item { margin: 0; border: 1px solid rgba(255,255,255,0.10); border-radius: 12px; overflow: hidden; background: rgba(255,255,255,0.02); }
  .cf-media-frame { position: relative; width: 100%; aspect-ratio: 16 / 9; background: #000; }
  .cf-media-frame iframe { position: absolute; inset: 0; width: 100%; height: 100%; border: 0; }
  .cf-media-cap { display: flex; align-items: center; gap: 8px; padding: 8px 12px; flex-wrap: wrap; }
  .cf-media-prov { font-size: 9.5px; letter-spacing: 1.5px; color: #cfd6dd; border: 1px solid rgba(255,255,255,0.25); border-radius: 5px; padding: 2px 6px; }
  .cf-media-prov.platform { color: #5CFE9D; border-color: rgba(92,254,157,0.45); }
  .cf-media-title { font-size: 12px; color: var(--ink-dim, #9aa4ad); }
`;
