// CF-S21 — server wrapper for the project page: the CLIENT view below used to
// own the whole route, which made per-project metadata impossible (generateMetadata
// cannot live in a "use client" file). Split per the /stack/[slug] law: this
// server file awaits params, generates the OG/Twitter metadata from a read-only
// DB read, and renders the unchanged client view inside Suspense.
import { Suspense } from "react";
import type { Metadata } from "next";
import { connection } from "next/server";
import { existsSync } from "node:fs";
import { join } from "node:path";
import { db } from "../../../lib/db";
import { artFor, artThumb } from "../../../lib/art-map";
import ProjectView from "./project-view";

// runtime data (DB slug lookup) by design — block prerender like the homepage/stack.
export const instant = false;

const BASE = "https://computefund.dev";

// An imported one_liner can run long (vetting prose); cap the share text.
function clamp(s: string, n = 197): string {
  return s.length > n ? `${s.slice(0, n)}…` : s;
}

// CF-S21 og image resolution: the project's OWN logo_path (uploaded logos are
// served at /u/...) when the file exists on disk; else the art-map thumb; else
// the default plate thumb. Never a guessed URL: every candidate is verified
// against public/ before it ships in a share card.
function ogImageFor(logoPath: string | null, slug: string): string {
  const candidates = [logoPath, artThumb(artFor(slug))];
  for (const c of candidates) {
    if (c && existsSync(join(process.cwd(), "public", c))) return `${BASE}${c}`;
  }
  return `${BASE}/project-art/thumb/sandcastle.jpg`;
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ slug: string }>;
}): Promise<Metadata> {
  // cacheComponents law: the DB read is runtime data — dynamic boundary first.
  await connection();
  const { slug } = await params;

  let name = "";
  let one = "";
  let logo: string | null = null;
  try {
    const row = db
      .prepare("SELECT name, one_liner, logo_path, status FROM projects WHERE slug = ? AND status = 'active' AND hidden_at IS NULL")
      .get(slug) as { name: string; one_liner: string | null; logo_path: string | null } | undefined;
    if (row) {
      name = row.name || slug;
      one = row.one_liner || "";
      logo = row.logo_path;
    }
  } catch (err) {
    console.error("project metadata read failed:", err);
  }

  const title = name ? `${name} — Compute Fund` : "Compute Fund";
  const description = one
    ? clamp(one)
    : "Patronage crowdfunding for LLM compute. Money in, compute out, public receipts.";
  const url = slug ? `${BASE}/project/${slug}` : BASE;
  const image = ogImageFor(logo, slug);

  return {
    title,
    description,
    alternates: { canonical: url },
    openGraph: {
      type: "website",
      title: name ? `${name} — Compute Fund` : "Compute Fund",
      description,
      url,
      siteName: "Compute Fund",
      images: [{ url: image }],
    },
    twitter: {
      card: "summary_large_image",
      title: name ? `${name} — Compute Fund` : "Compute Fund",
      description,
      images: [image],
    },
  };
}

export default async function ProjectPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return (
    <Suspense fallback={<main className="wrap" style={{ padding: "80px 20px" }}><p className="onedim">loading…</p></main>}>
      <ProjectView slug={slug} />
    </Suspense>
  );
}
