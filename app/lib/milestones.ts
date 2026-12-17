// MILESTONE CARDS (Gui 2026-12-17): a project's roadmap as cards, one per milestone.
// Source of truth = a ledger file in the platform repository (docs/MILESTONES.md for
// Compute Fund itself). The page only READS it, at request time, so the cards can never
// disagree with the ledger agents work from. Status is never edited on the page.
import { existsSync, readFileSync } from "fs";
import { join } from "path";
import { db } from "./db";

// idempotent migration: a project may name a ledger file (path relative to the repo root)
const projectCols = (db.prepare("PRAGMA table_info(projects)").all() as Array<{ name: string }>).map(c => c.name);
if (!projectCols.includes("roadmap_source")) db.exec("ALTER TABLE projects ADD COLUMN roadmap_source TEXT");

export type MilestoneProof = { label: string; url: string };
export type MilestoneRow = { id: string; title: string; status: string; note: string; proof: MilestoneProof[] };
export const MILESTONE_STATUSES = ["done", "in progress", "open", "unverified", "on hold"] as const;

export function parseMilestoneLedger(text: string): MilestoneRow[] {
  const rows: MilestoneRow[] = [];
  for (const line of text.split(/\r?\n/)) {
    if (!line.startsWith("| ") || line.startsWith("| ID ") || line.startsWith("|---")) continue;
    const cells = line.split("|").slice(1, -1).map(c => c.trim());
    if (cells.length < 5) continue;
    const [id, title, status, note, proof] = cells;
    if (!id || !title) continue;
    const links: MilestoneProof[] = [];
    for (const m of proof.matchAll(/\[([^\]]+)\]\(<([^>]+)>\)/g)) links.push({ label: m[1], url: m[2] });
    rows.push({ id, title, status: status.toLowerCase(), note: note === "-" ? "" : note, proof: links });
  }
  return rows;
}

export function milestonesFor(slug: string): { source: string; rows: MilestoneRow[] } | null {
  const row = db.prepare("SELECT roadmap_source FROM projects WHERE slug = ?").get(slug) as { roadmap_source: string | null } | undefined;
  const source = row?.roadmap_source;
  if (!source) return null;
  // the server runs with the app folder as its working directory; the ledger lives in the repo
  const path = join(process.cwd(), "..", source);
  if (!existsSync(path)) return { source, rows: [] };
  return { source, rows: parseMilestoneLedger(readFileSync(path, "utf8")) };
}
