import Link from "next/link";
import { notFound } from "next/navigation";
import { readFileSync } from "fs";
import { requireAdmin } from "../../../../../lib/admin";
import { docById, renderMarkdown } from "../../../../../lib/doc-library";

// CF-S44: click-to-render. The id is OPAQUE (sha256-16 of the relpath - the
// spec's 'no API exposure of raw file paths' law). CF-S70 (B.1): the id
// format-validate + scan-find law is ONE SOURCE - lib/doc-library's docById
// (the route used to re-implement it inline; the view route now imports it).
// Unknown/invalid id = notFound; the fs path comes ONLY from the server-side
// scan (never user input - path traversal is structurally impossible). The
// read + render happen at request time; HTML out (escape-first renderer -
// injection-safe by construction). The CF-S15 ONE gate: anon AND non-admin
// both notFound (the spec zero-footprint law).
export const instant = false;

export default async function DocViewPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const gate = await requireAdmin();
  if ("error" in gate) notFound();
  const { id } = await params;
  const doc = docById(id); // the ONE SOURCE law: format-validate BEFORE lookup
  if (!doc) notFound();
  let html = "";
  try {
    html = renderMarkdown(readFileSync(doc.absPath, "utf8"));
  } catch {
    notFound();
  }
  return (
    <main className="wrap" style={{ maxWidth: 860 }}>
      <style>{`
        .cf-doc-view h1 { font-size: 26px; margin: 18px 0 10px; }
        .cf-doc-view h2 { font-size: 20px; margin: 22px 0 8px; }
        .cf-doc-view h3 { font-size: 17px; margin: 18px 0 6px; }
        .cf-doc-view h4, .cf-doc-view h5, .cf-doc-view h6 { font-size: 15px; margin: 14px 0 6px; }
        .cf-doc-view p { line-height: 1.65; margin: 10px 0; }
        .cf-doc-view ul, .cf-doc-view ol { margin: 10px 0; padding-left: 22px; }
        .cf-doc-view li { margin: 4px 0; }
        .cf-doc-view pre { background: rgba(255,255,255,0.04); border: 1px solid var(--line, #24333b); border-radius: 8px; padding: 12px; overflow-x: auto; }
        .cf-doc-view code { font-family: ui-monospace, monospace; font-size: 13px; }
        .cf-doc-view blockquote { border-left: 3px solid var(--line, #24333b); margin: 10px 0; padding: 2px 14px; opacity: 0.85; }
        .cf-doc-view hr { border: none; border-top: 1px solid var(--line, #24333b); margin: 18px 0; }
        .cf-doc-view a { color: inherit; }
      `}</style>
      <p style={{ marginTop: 16 }}>
        <Link href="/admin/docs">&larr; doc library</Link>
      </p>
      <article className="cf-doc-view" dangerouslySetInnerHTML={{ __html: html }} />
    </main>
  );
}