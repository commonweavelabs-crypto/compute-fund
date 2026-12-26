// CF-S49 item 3: the public engine showpiece page - the latest interactive
// map + the explainer video + the one-page PDF + the manifest facts. The
// artifacts are committed under app/public/engine/ (published by
// scripts/engine-map-regen.py; the manifest is the honest record of what they
// are - produced_at, source_git, per-artifact sha256). The admin doc library
// placement rides CF-S44 (open row) - until then this page is the public home
// of the map (honest absence, stated on the page).
import fs from "node:fs";
import path from "node:path";
import Link from "next/link";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Engine map - Compute Fund",
  description:
    "The interactive map of the Compute Fund codebase - every module, edge and receipt path - regenerated on engine-state changes.",
};

type ManifestArtifact = { file: string; sha256: string; bytes: number };
type Manifest = {
  tool?: string;
  mode?: string;
  produced_at?: string;
  copied_at?: string;
  source_git?: string | null;
  last_refresh?: { at?: string; drift?: string[] };
  palette?: { edges?: string; edge?: string; edge_strong?: string; note?: string };
  artifacts?: Record<string, ManifestArtifact>;
};

function readManifest(): Manifest | null {
  try {
    const p = path.join(process.cwd(), "public", "engine", "manifest.json");
    return JSON.parse(fs.readFileSync(p, "utf8")) as Manifest;
  } catch {
    return null; // honest absence - never invented
  }
}

function fmtBytes(n: number): string {
  if (!Number.isFinite(n)) return "-";
  return n >= 1048576
    ? `${(n / 1048576).toFixed(1)} MB`
    : `${Math.round(n / 1024)} KB`;
}

export default function EnginePage() {
  const m = readManifest();
  const arts = m?.artifacts ?? {};
  const names = Object.keys(arts);
  return (
    <main className="engine-page">
      <h1>ENGINE MAP</h1>
      <p className="engine-sub mono">
        the Compute Fund codebase as a living map - every module, every edge,
        every receipt path. rendered by{" "}
        <a
          href="https://github.com/felipesalinasr/show-my-code#readme"
          rel="noopener noreferrer"
        >
          show-my-code
        </a>{" "}
        (MIT), regenerated on engine-state changes (CF-S49).
      </p>

      <div className="engine-frame">
        <iframe src="/engine/map-viewer.html" title="Compute Fund engine map - interactive" />
      </div>

      <div className="engine-grid">
        <div className="engine-card">
          <h2>EXPLAINER VIDEO</h2>
          <video controls preload="metadata" poster="/engine/video.jpg" src="/engine/video.mp4" />
          <p className="engine-absent" style={{ marginTop: 8 }}>
            no narration - the map speaks; VO layers ride the media lane when approved
          </p>
        </div>
        <div className="engine-card">
          <h2>ONE-PAGER + EXPORTS</h2>
          <p>
            <a href="/engine/report.pdf">report.pdf</a> - the one-page PDF render of the map
          </p>
          <p>
            <a href="/engine/map.png">map.png</a> / <a href="/engine/map.svg">map.svg</a> - static exports
          </p>
          <p className="engine-absent">
            the admin doc library placement rides CF-S44 (open row) - until
            then this page is the public home of the map (honest absence).
          </p>
        </div>
      </div>

      <div className="engine-card">
        <h2>MANIFEST</h2>
        {!m || names.length === 0 ? (
          <p className="engine-absent">
            no manifest on record (honest absence) - run scripts/engine-map-regen.py
          </p>
        ) : (
          <table className="engine-facts">
            <tbody>
              <tr><td>tool</td><td>{String(m.tool ?? "-")} ({String(m.mode ?? "-")})</td></tr>
              <tr><td>produced</td><td>{String(m.produced_at ?? "-")}</td></tr>
              <tr><td>copied</td><td>{String(m.copied_at ?? "-")}</td></tr>
              <tr>
                <td>source git</td>
                <td>{m.source_git ? String(m.source_git) : "null (honest absence)"}</td>
              </tr>
              {m.palette?.note && (
                <tr><td>palette</td><td>{String(m.palette.note)}</td></tr>
              )}
              {names.map((n) => (
                <tr key={n}>
                  <td>{n}</td>
                  <td>
                    {fmtBytes(arts[n].bytes)} · sha256 {String(arts[n].sha256).slice(0, 16)}…
                  </td>
                </tr>
              ))}
              {m.last_refresh?.drift && m.last_refresh.drift.length > 0 && (
                <tr><td>drift</td><td>{m.last_refresh.drift.join(", ")}</td></tr>
              )}
            </tbody>
          </table>
        )}
      </div>

      <p className="engine-absent" style={{ marginTop: 24 }}>
        <Link href="/">home</Link> · <Link href="/p/compute-fund">compute fund ledger</Link>
      </p>
    </main>
  );
}