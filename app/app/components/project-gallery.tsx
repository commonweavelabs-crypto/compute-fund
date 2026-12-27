"use client";

// CF-S51 gallery (blueprint: "carousel/collage of owner images cycling beneath
// (Kickstarter pattern), 10-15 images max"). The CfCarousel law governs
// SECTION carousels (rails of cards); this is the HERO element - one image at
// a time, arrows + dots + counter, no auto-advance (reduced-motion friendly by
// construction). Renders NOTHING when the gallery is empty (honest absence -
// the hero band is byte-identical for projects without gallery images).
//
// CF-S69 unslop polish: the furniture lives in app/globals.css (cf0- section),
// tokens only (--phos/--tx-dim/--panel/--line), zero hardcoded color; the img
// carries explicit width/height attrs for the CLS law.

import { useState } from "react";
import type { GalleryItem } from "../../lib/oembed";

export default function ProjectGallery({ items, projectName }: { items: GalleryItem[]; projectName: string }) {
  const [i, setI] = useState(0);
  if (!items || items.length === 0) return null;
  const n = items.length;
  const cur = items[Math.min(i, n - 1)];
  const go = (d: number) => setI((p) => (p + d + n) % n);

  return (
    <div className="cf0-pgal" aria-label={`${projectName} gallery`}>
      <figure className="cf0-pgal-frame">
        <img
          src={cur.path}
          alt={cur.caption || `${projectName} gallery image ${Math.min(i, n - 1) + 1} of ${n}`}
          loading="lazy"
          width={1280}
          height={720}
        />
        {n > 1 && (
          <>
            <button type="button" className="cf0-pgal-arrow left" aria-label="previous image" onClick={() => go(-1)}>‹</button>
            <button type="button" className="cf0-pgal-arrow right" aria-label="next image" onClick={() => go(1)}>›</button>
          </>
        )}
        {n > 1 && (
          <span className="cf0-pgal-count mono" suppressHydrationWarning>{Math.min(i, n - 1) + 1} / {n}</span>
        )}
      </figure>
      {cur.caption && <figcaption className="cf0-pgal-cap mono">{cur.caption}</figcaption>}
      {n > 1 && (
        <div className="cf0-pgal-dots mono" role="tablist" aria-label="gallery images">
          {items.map((it, d) => (
            <button key={d} type="button" role="tab" aria-selected={d === Math.min(i, n - 1)}
              aria-label={`image ${d + 1}`}
              className={`cf0-pgal-dot${d === Math.min(i, n - 1) ? " on" : ""}`}
              onClick={() => setI(d)} />
          ))}
        </div>
      )}
    </div>
  );
}
