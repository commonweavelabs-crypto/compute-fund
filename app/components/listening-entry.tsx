"use client";

// CF-S28 step 2 (spec V3-17/V3-18): the Listening-room entry on the project
// pages - the door to the project's listening space (/listen/<slug>).
// ONE SOURCE consumer: it fetches the EXISTING /api/listen/[slug] payload and
// renders honest counts (community drafts in the tray / voices in the
// channels); a 404 hides the entry entirely - honest absence: no room for an
// unpublished project, and the page claims nothing (the pubproj laws live
// server-side; this component never invents a room). Zero new write paths.
import { useEffect, useState } from "react";

export default function ListeningEntry({ slug }: { slug: string }) {
  const [counts, setCounts] = useState<{ drafts: number; voices: number } | null>(null);
  const [gone, setGone] = useState(false);

  useEffect(() => {
    if (!slug) return;
    let alive = true;
    fetch(`/api/listen/${encodeURIComponent(slug)}`)
      .then((r) => {
        if (!alive) return;
        if (!r.ok) { setGone(true); return null; } // 404/403: no room - honest absence
        return r.json().then((d: { tray?: unknown[]; channels?: { threads?: Array<{ comments?: unknown[]; flags?: unknown[] }> } }) => {
          if (!alive) return;
          const threads = d.channels?.threads ?? [];
          const voices = threads.reduce(
            (n, t) => n + (t.comments?.length ?? 0) + (t.flags?.length ?? 0), 0
          );
          setCounts({ drafts: (d.tray ?? []).length, voices });
        });
      })
      .catch(() => { if (alive) setGone(true); });
    return () => { alive = false; };
  }, [slug]);

  if (gone || !counts) return null; // honest absence: no room / not loaded - nothing claimed

  return (
    <section className="cfq" aria-label="listening room" style={{ marginTop: 12 }}>
      <div className="cfqhead"><span>LISTENING ROOM</span><span className="cfqid">V3-17</span></div>
      <p className="cfqf">
        <a href={`/listen/${encodeURIComponent(slug)}`} style={{ color: "inherit" }}>
          Open the listening room →
        </a>{" "}
        — community drafts in the tray: {counts.drafts} · voices in the channels: {counts.voices}.
        Words are free, weight is earned: every post carries the author&apos;s standing at post time.
      </p>
    </section>
  );
}