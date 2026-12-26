// CF-S49: the engine-map snapshot identity - ONE SOURCE for the stamp that
// insertMilestoneTransition attaches on claimed/closed transitions ("the graph
// as the engine stood when the milestone closed" - the row's law). The stamp
// is the manifest identity of the committed engine artifacts
// (app/public/engine/manifest.json, published by scripts/engine-map-regen.py).
// Honest NULL when the manifest or its map artifact is absent - never invented
// (the CF-S21 zero-claim law). Read failures degrade to NULL: a stamping bug
// must never break a write.
import fs from "node:fs";
import path from "node:path";

export type EngineMapSnapshotRef = {
  produced_at: string | null;
  source_git: string | null;
  map_sha256_16: string | null;
};

export function engineMapSnapshotRef(): string | null {
  try {
    // process.cwd() is app/ at runtime (the DB path law - same anchor).
    const p = path.join(process.cwd(), "public", "engine", "manifest.json");
    const m = JSON.parse(fs.readFileSync(p, "utf8")) as {
      produced_at?: string; source_git?: string | null;
      artifacts?: Record<string, { sha256?: string }>;
    };
    const sha = m?.artifacts?.["map.png"]?.sha256;
    if (!sha) return null;
    return JSON.stringify({
      produced_at: m.produced_at ?? null,
      source_git: m.source_git ?? null,
      map_sha256_16: sha.slice(0, 16),
    });
  } catch {
    return null;
  }
}