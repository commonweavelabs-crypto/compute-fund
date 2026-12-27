import { notFound } from "next/navigation";
import { requireAdmin } from "../../../lib/admin";
import { scanDocs, CATEGORIES } from "../../../lib/doc-library";
import DocLibraryView from "./doc-library-view";

// CF-S44 (spec ADMIN-DOC-LIBRARY-SPEC.md): the admin doc library listing.
// The CF-S15 ONE gate (app/lib/admin.ts): anon AND signed-in non-admin both
// notFound() - the spec zero-footprint law ('not a login tease'). The index
// (titles + headings + opaque ids) is scanned server-side at request time;
// doc CONTENT never rides this page (the view route renders it).
export const instant = false;

export default async function AdminDocsPage() {
  const gate = await requireAdmin();
  if ("error" in gate) notFound();
  const docs = scanDocs();
  return (
    <DocLibraryView
      docs={docs.map((d) => ({ id: d.id, title: d.title, category: d.category, headings: d.headings }))}
      categories={[...CATEGORIES]}
    />
  );
}