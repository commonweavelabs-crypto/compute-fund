"use client";

// CF-S51 gallery (blueprint: "carousel/collage of owner images cycling beneath
// (Kickstarter pattern), 10-15 images max"). The CfCarousel law governs
// SECTION carousels (rails of cards); this is the HERO element - one image at
// a time, arrows + dots + counter, no auto-advance (reduced-motion friendly by
// construction). Renders NOTHING when the gallery is empty (honest absence -
// the hero band is byte-identical for projects without gallery images).

import { useState } from "react";
import type { GalleryItem } from "../../lib/oembed";

export default function ProjectGallery({ items, projectName }: { items: GalleryItem[]; projectName: string }) {
  const [i, setI] = useState(0);
  if (!items || items.length === 0) return null;
  const n = items.length;
  const cur = items[Math.min(i, n - 1)];
  const go = (d: number) => setI((p) => (p + d + n) % n);

  return (
    <div className="cf-pgal" aria-label={`${projectName} gallery`}>
      <style>{CSS}</style>
      <figure className="cf-pgal-frame">
        <img src={cur.path} alt={cur.caption || `${projectName} gallery image ${Math.min(i, n - 1) + 1} of ${n}`} loading="lazy" />
        {n > 1 && (
          <>
            <button type="button" className="cf-pgal-arrow left" aria-label="previous image" onClick={() => go(-1)}>‹</button>
            <button type="button" className="cf-pgal-arrow right" aria-label="next image" onClick={() => go(1)}>›</button>
          </>
        )}
        {n > 1 && (
          <span className="cf-pgal-count mono" suppressHydrationWarning>{Math.min(i, n - 1) + 1} / {n}</span>
        )}
      </figure>
      {cur.caption && <figcaption className="cf-pgal-cap mono">{cur.caption}</figcaption>}
      {n > 1 && (
        <div className="cf-pgal-dots mono" role="tablist" aria-label="gallery images">
          {items.map((it, d) => (
            <button key={d} type="button" role="tab" aria-selected={d === Math.min(i, n - 1)}
              aria-label={`image ${d + 1}`}
              className={`cf-pgal-dot${d === Math.min(i, n - 1) ? " on" : ""}`}
              onClick={() => setI(d)} />
          ))}
        </div>
      )}
    </div>
  );
}

const CSS = `
  .cf-pgal { margin: 14px 0 4px; }
  .cf-pgal-frame { position: relative; margin: 0; border-radius: 12px; overflow: hidden; border: 1px solid rgba(255,255,255,0.12); background: rgba(255,255,255,0.02); }
  .cf-pgal-frame img { display: block; width: 100%; max-height: 420px; object-fit: cover; }
  .cf-pgal-arrow { position: absolute; top: 50%; transform: translateY(-50%); background: rgba(6,14,23,0.85); border: 1px solid rgba(92,254,157,0.35); color: #5CFE9D; width: 34px; height: 44px; border-radius: 8px; cursor: pointer; font-size: 16px; }
  .cf-pgal-arrow:hover { background: rgba(92,254,157,0.12); }
  .cf-pgal-arrow.left { left: 10px; }
  .cf-pgal-arrow.right { right: 10px; }
  .cf-pgal-count { position: absolute; right: 10px; bottom: 8px; background: rgba(6,14,23,0.8); border: 1px solid rgba(255,255,255,0.15); color: #cfd6dd; font-size: 11px; padding: 2px 8px; border-radius: 6px; }
  .cf-pgal-cap { margin: 8px 2px 0; color: var(--ink-dim, #9aa4ad); font-size: 12px; }
  .cf-pgal-dots { display: flex; gap: 6px; margin-top: 10px; flex-wrap: wrap; }
  .cf-pgal-dot { width: 10px; height: 10px; border-radius: 50%; border: 1px solid rgba(92,254,157,0.4); background: transparent; cursor: pointer; padding: 0; }
  .cf-pgal-dot.on { background: #5CFE9D; }
  .cf-pgal-dot:focus-visible { outline: 2px solid #5CFE9D; outline-offset: 2px; }
`;
