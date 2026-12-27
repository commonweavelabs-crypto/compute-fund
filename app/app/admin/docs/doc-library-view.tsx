"use client";
// CF-S44: the doc-library browse + search module. The spec SEARCH law:
// client-side filter over an in-memory index (title + headings), no external
// search service. Doc CONTENT is never here: the view route renders it
// server-side (the spec's 'render server-side, HTML out'). The links carry
// OPAQUE ids only - no raw file paths ever leave the server.
import { useMemo, useState } from "react";
import Link from "next/link";

export type DocIndexItem = {
  id: string;
  title: string;
  category: string;
  headings: string[];
};

export default function DocLibraryView({
  docs,
  categories,
}: {
  docs: DocIndexItem[];
  categories: string[];
}) {
  const [q, setQ] = useState("");
  const query = q.trim().toLowerCase();
  const matches = useMemo(() => {
    if (!query) return null;
    return docs.filter(
      (d) =>
        d.title.toLowerCase().includes(query) ||
        d.headings.some((h) => h.toLowerCase().includes(query)),
    );
  }, [query, docs]);

  return (
    <main className="wrap" style={{ maxWidth: 900 }}>
      <section className="phero" style={{ display: "block" }}>
        <h1>Admin doc library</h1>
        <p style={{ opacity: 0.75 }}>
          Platform docs, categorized, admin-only. Search filters titles and
          headings in memory; click a doc to render it.
        </p>
      </section>

      <section style={{ marginTop: 18 }}>
        <input
          type="search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search docs (titles and headings)..."
          aria-label="Search docs"
          style={{
            width: "100%",
            padding: "10px 12px",
            background: "transparent",
            border: "1px solid var(--line, #24333b)",
            borderRadius: 8,
            color: "inherit",
          }}
        />
        {matches !== null && (
          <p style={{ marginTop: 10, opacity: 0.8 }}>
            {matches.length === 0
              ? "No docs match."
              : `${matches.length} doc${matches.length === 1 ? "" : "s"} match.`}
          </p>
        )}
      </section>

      {matches !== null ? (
        <section style={{ marginTop: 10 }}>
          <ul style={{ listStyle: "none", padding: 0 }}>
            {matches.map((d) => (
              <li key={d.id} style={{ padding: "6px 0", borderBottom: "1px solid var(--line, #24333b)" }}>
                <Link href={`/admin/docs/view/${d.id}`}>{d.title}</Link>
                <span style={{ opacity: 0.6, marginLeft: 8, fontSize: 13 }}>
                  {d.category}
                </span>
              </li>
            ))}
          </ul>
        </section>
      ) : (
        categories.map((cat) => {
          const inCat = docs.filter((d) => d.category === cat);
          if (inCat.length === 0) return null; // honest absence: an empty category never renders a header
          return (
            <section key={cat} style={{ marginTop: 22 }}>
              <h2 style={{ fontSize: 15, letterSpacing: 1, opacity: 0.85 }}>
                {cat} ({inCat.length})
              </h2>
              <ul style={{ listStyle: "none", padding: 0 }}>
                {inCat.map((d) => (
                  <li key={d.id} style={{ padding: "5px 0", borderBottom: "1px solid var(--line, #24333b)" }}>
                    <Link href={`/admin/docs/view/${d.id}`}>{d.title}</Link>
                  </li>
                ))}
              </ul>
            </section>
          );
        })
      )}
    </main>
  );
}