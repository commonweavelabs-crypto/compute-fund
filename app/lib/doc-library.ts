// CF-S44 (spec of record: docs/SPECS/ADMIN-DOC-LIBRARY-SPEC.md) - ONE SOURCE
// for the admin doc library: the docs/ scan (categories + the exclusion law),
// the opaque-id index (NO raw file paths ever leave the server - the spec's
// 'no API exposure of raw file paths' law), and the escape-first markdown
// renderer. No markdown library exists in package.json (probed 2026-12-26) -
// the renderer is written here, escape-first, injection-safe by construction.
// fs path law: ../docs relative to cwd (the milestones.ts:37
// join(process.cwd(), "..", source) anchor precedent - cwd = app/ at runtime,
// the DB-path law's anchor). READ-ONLY: this lib never writes.
import { createHash } from "crypto";
import { readdirSync, readFileSync, statSync } from "fs";
import { join } from "path";

const DOCS_ROOT = join(process.cwd(), "..", "docs");

export const CATEGORIES = [
  "Laws & Specs",
  "Operations",
  "Rules & Mechanisms",
  "Roadmap & Ledger",
  "Creative",
  "Reports",
  "Reference",
] as const;
export type Category = (typeof CATEGORIES)[number];

// ---- THE EXCLUSION LAW (spec SAFETY LAW): DENY-BY-LIST + DENY-BY-NAME ----
// The default in the renderer is DENY: unknown sensitive files don't
// accidentally appear.
const DENY_LIST = new Set(["founder-watchlist.md", "token-distribution.md"]);
const DENY_NAME = /(secret|credential|key|token|password)/i;
const OPS_PREFIX = "ops/";               // everything under ops/ is excluded ...
const OPS_EXCEPTION = "public-official"; // ... except names containing this (zero such files today)

export type DocIndexItem = {
  id: string;          // opaque sha256-16 of the relpath - never a raw path
  title: string;       // first heading or the filename stem
  category: Category;
  headings: string[];  // the search index (spec: title + headings)
};
export type DocEntry = DocIndexItem & { absPath: string; relPath: string };

function docId(relPath: string): string {
  return createHash("sha256").update(relPath.toLowerCase(), "utf8").digest("hex").slice(0, 16);
}

function excluded(rel: string): boolean {
  const base = rel.split("/").pop() ?? rel;
  if (DENY_LIST.has(base.toLowerCase())) return true;             // deny-by-list
  if (DENY_NAME.test(base)) return true;                          // deny-by-name
  if (base.startsWith(".")) return true;                          // .env-like artifacts
  if (/\.log$/i.test(base)) return true;                          // logs
  if (rel.startsWith(OPS_PREFIX) && !base.toLowerCase().includes(OPS_EXCEPTION)) return true;
  return false;
}

// Deterministic category rule (spec CATEGORIES, first match wins; rel is
// lowercased forward-slash). The ops/ branch exists for completeness: the
// exclusion law empties it today (no PUBLIC-OFFICIAL names), so Operations
// renders business-model.md only - the spec's own category list + the spec's
// own exclusion law, both honored.
function categorize(rel: string): Category {
  if (rel.startsWith("specs/")) return "Laws & Specs";
  if (rel.startsWith("ops/")) return "Operations";
  if (rel === "business-model.md") return "Operations";
  if (rel === "roadmap.md" || rel === "milestones.md") return "Roadmap & Ledger";
  if (rel.startsWith("video-scripts/") || rel.startsWith("brand/") || rel.startsWith("voice-catalog/")) return "Creative";
  if (/^(video-ideas|voice-catalog|video-script-|template-shared-truth-video)/.test(rel)) return "Creative";
  if (rel.startsWith("search-reports/")) return "Reports";
  if (rel.startsWith("reference/")) return "Reference";
  if (rel === "game-theory-mechanisms.md" || rel === "question-standard.md" || rel === "accounts-charter.md") return "Rules & Mechanisms";
  return "Reference"; // misc supporting docs (the spec's category 7 catch-all)
}

function walk(dir: string, base: string, out: string[]): void {
  let names: string[];
  try {
    names = readdirSync(dir);
  } catch {
    return; // honest absence: an unreadable dir contributes nothing, never throws
  }
  for (const name of names) {
    const abs = join(dir, name);
    const rel = base ? base + "/" + name : name;
    let st;
    try {
      st = statSync(abs);
    } catch {
      continue;
    }
    if (st.isDirectory()) walk(abs, rel, out);
    else if (name.toLowerCase().endsWith(".md")) out.push(rel);
    // non-.md assets (images/audio/json/html/txt/log) never render (spec:
    // docs are markdown; the count re-verified programmatically, never recalled).
  }
}

// Fence-aware heading scan: a '#' line inside a fenced code block is code,
// not a heading (the renderer and the index agree on what a heading is).
function headingsOf(text: string): string[] {
  const out: string[] = [];
  let inFence = false;
  for (const line of text.replace(/\r\n/g, "\n").split("\n")) {
    if (/^```/.test(line.trim())) {
      inFence = !inFence;
      continue;
    }
    if (inFence) continue;
    const m = line.match(/^(#{1,6})\s+(.+?)\s*#*\s*$/);
    if (m) out.push(m[2]);
  }
  return out;
}

function titleOf(text: string, rel: string): string {
  const h = headingsOf(text);
  if (h.length > 0) return h[0];
  const base = rel.split("/").pop() ?? rel;
  return base.replace(/\.md$/i, "");
}

export function scanDocs(): DocEntry[] {
  const rels: string[] = [];
  try {
    statSync(DOCS_ROOT);
    walk(DOCS_ROOT, "", rels);
  } catch {
    return []; // honest absence: docs/ absent = an empty library, never a crash
  }
  rels.sort();
  const out: DocEntry[] = [];
  for (const rel of rels) {
    if (excluded(rel)) continue;
    const absPath = join(DOCS_ROOT, ...rel.split("/"));
    let text = "";
    try {
      text = readFileSync(absPath, "utf8");
    } catch {
      continue; // unreadable file = honest absence
    }
    out.push({
      id: docId(rel),
      title: titleOf(text, rel),
      category: categorize(rel.toLowerCase()),
      headings: headingsOf(text),
      absPath,
      relPath: rel,
    });
  }
  return out;
}

export function docById(id: string): DocEntry | null {
  if (!/^[0-9a-f]{16}$/.test(id)) return null; // the id format is validated BEFORE lookup
  return scanDocs().find((d) => d.id === id) ?? null;
}

// ---- THE RENDERER (escape-first: every HTML entity is escaped BEFORE any
// markdown transform - injection-safe by construction) ----

function escapeHtml(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function unescapeHtml(s: string): string {
  return s
    .replace(/&quot;/g, '"')
    .replace(/&gt;/g, ">")
    .replace(/&lt;/g, "<")
    .replace(/&amp;/g, "&");
}

// Link hrefs are sanitized to http(s)/mailto/relative/anchor ONLY -
// javascript: and friends are refused by construction (the docs are ours,
// but the law is deny-by-default).
function sanitizeHref(href: string): string | null {
  const h = unescapeHtml(href.trim());
  if (/^https?:\/\//i.test(h) || /^mailto:/i.test(h)) return escapeHtml(h);
  if (h.startsWith("/") || h.startsWith("#")) return escapeHtml(h);
  return null;
}

// Inline transforms run on ALREADY-ESCAPED text. Code spans are tokenized
// first (their content never receives bold/italic/link treatment).
function inlineMarkdown(escaped: string): string {
  const parts = escaped.split(/(`[^`]*`)/g);
  return parts
    .map((part) => {
      if (part.startsWith("`") && part.endsWith("`") && part.length >= 2) {
        return "<code>" + part.slice(1, -1) + "</code>";
      }
      let s = part.replace(/\[([^\]]*)\]\(([^)\s]+)\)/g, (m, text: string, href: string) => {
        const safe = sanitizeHref(href);
        return safe ? `<a href="${safe}">${text}</a>` : text; // unsafe href: the text stays, the link dies
      });
      s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
      s = s.replace(/(^|[^*])\*([^*\n]+)\*(?!\*)/g, "$1<em>$2</em>");
      return s;
    })
    .join("");
}

export function renderMarkdown(src: string): string {
  const lines = src.replace(/\r\n/g, "\n").split("\n");
  const out: string[] = [];
  let para: string[] = [];
  let listType: "ul" | "ol" | null = null;
  let listItems: string[] = [];
  let quote: string[] = [];
  let inFence = false;
  let fenceBuf: string[] = [];

  const flushPara = () => {
    if (para.length === 0) return;
    out.push("<p>" + inlineMarkdown(escapeHtml(para.join(" "))) + "</p>");
    para = [];
  };
  const flushList = () => {
    if (listType === null || listItems.length === 0) {
      listType = null;
      listItems = [];
      return;
    }
    const tag = listType;
    out.push(`<${tag}>` + listItems.map((li) => "<li>" + inlineMarkdown(escapeHtml(li)) + "</li>").join("") + `</${tag}>`);
    listType = null;
    listItems = [];
  };
  const flushQuote = () => {
    if (quote.length === 0) return;
    out.push("<blockquote>" + quote.map((q) => "<p>" + inlineMarkdown(escapeHtml(q)) + "</p>").join("") + "</blockquote>");
    quote = [];
  };
  const flushAll = () => {
    flushPara();
    flushList();
    flushQuote();
  };

  for (const raw of lines) {
    const line = raw.replace(/\s+$/, "");
    if (/^```/.test(line.trim())) {
      flushAll();
      if (inFence) {
        out.push("<pre><code>" + fenceBuf.map(escapeHtml).join("\n") + "</code></pre>");
        fenceBuf = [];
        inFence = false;
      } else {
        inFence = true;
      }
      continue;
    }
    if (inFence) {
      fenceBuf.push(raw);
      continue;
    }
    if (line.trim() === "") {
      flushAll();
      continue;
    }
    const h = line.match(/^(#{1,6})\s+(.+?)\s*#*\s*$/);
    if (h) {
      flushAll();
      const level = h[1].length;
      out.push(`<h${level}>` + inlineMarkdown(escapeHtml(h[2])) + `</h${level}>`);
      continue;
    }
    if (/^(-{3,}|\*{3,}|_{3,})\s*$/.test(line.trim())) {
      flushAll();
      out.push("<hr/>");
      continue;
    }
    const q = line.match(/^>\s?(.*)$/);
    if (q) {
      flushPara();
      flushList();
      quote.push(q[1]);
      continue;
    }
    flushQuote();
    const ul = line.match(/^\s*[-*+]\s+(.*)$/);
    if (ul) {
      flushPara();
      if (listType !== null && listType !== "ul") flushList();
      listType = "ul";
      listItems.push(ul[1]);
      continue;
    }
    const ol = line.match(/^\s*\d+[.)]\s+(.*)$/);
    if (ol) {
      flushPara();
      if (listType !== null && listType !== "ol") flushList();
      listType = "ol";
      listItems.push(ol[1]);
      continue;
    }
    flushList();
    para.push(line.trim());
    // Table rows (lines starting with '|') fall through to paragraph lines -
    // honest simplicity, recorded in the claim (no table renderer this step).
  }
  if (inFence && fenceBuf.length > 0) {
    out.push("<pre><code>" + fenceBuf.map(escapeHtml).join("\n") + "</code></pre>");
  }
  flushAll();
  return out.join("\n");
}