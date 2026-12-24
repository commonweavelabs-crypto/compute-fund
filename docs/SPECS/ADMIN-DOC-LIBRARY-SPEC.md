# ADMIN DOC LIBRARY SPEC (Gui 2026-12-23 order: browse platform docs in the admin dashboard)

## WHAT IT IS
An admin-dashboard page that renders Compute Fund's own documentation
(docs/ directory) neatly organized, category-titled, searchable - FOR THE
PLATFORM ADMINISTRATOR ONLY (Gui), behind the admin login. Never public,
never indexed (noindex headers), never rendered for signed-out visitors.

## SAFETY LAW (answers to Gui's safety questions)
- DOABLE: yes - Next.js server component + fs read of docs/ at request time
  (dev/admin-only surface; docs live in this same machine/repo).
- SAFE, with an EXCLUSION LIST: some files must never render (sensitive or
  ops-internal): FOUNDER-WATCHLIST.md, TOKEN-DISTRIBUTION.md, anything under
  ops/ EXCEPT PUBLIC-OFFICIAAL summaries, any file matching
  *(secret|credential|key|token|password)*, .env-like artifacts, logs. The
  default in the renderer is DENY-BY-LIST + DENY-BY-NAME - unknown sensitive
  files don't accidentally appear.
- INDEXING: the route serves `X-Robots-Tag: noindex, nofollow` + login gate
  (admin role only, existing account session) - not crawlable, not public.
- SEARCH: client-side filter over an in-memory index (title + headings),
  no external search service.

## CATEGORIES (Gui: titled sections, docs grouped)
1. LAWS & SPECS - SPECS/* (MILESTONE-TRANSIT-AGENT-SPEC, MCP-SPEC,
   SPONSOR-LEDGER-SPEC, FUND-ACCOUNTING, timeline/map/stack specs...)
2. OPERATIONS - ops/* + POSITIONING/BUSINESS-MODEL (business layers)
3. RULES & MECHANISMS - root rules docs (GAME-THEORY-MECHANISMS,
   QUESTION-STANDARD, rules digest, ACCOUNTS-CHARTER, donations-accounting...)
4. ROADMAP & LEDGER - MILESTONES.md, ROADMAP.md, milestone-adjacent
5. CREATIVE - video-scripts/*, VIDEO-IDEAS, voice-catalog, BRAND
6. REPORTS - search-reports/* (D5 windows)
7. REFERENCE - reference/* + misc supporting docs
- Each category header = the title; docs list under it with their titles
  derived from their first heading; click opens the rendered markdown.

## BUILD NOTES (for whoever implements - Quinn lane, CF-S44)
- Server-only route (admin role gate); markdown renderer already chosen by
  the codebase pattern; fs path = repo docs/, READ-ONLY, no writes.
- No API exposure of raw file paths; render server-side, HTML out.
- Counts today: 121 files under docs/ across 7 categories (68 root-level,
  26 video-scripts, 12 specs, 6 ops, 4 search-reports, 2 brand, 1 reference).
- Sensitive exclusions above are part of the acceptance test.

## ACCEPTANCE
- Signed-in admin sees: categorized list, doc search box, click-to-render.
- Signed-out visitor: 404-style response (not a login tease - zero footprint).
- curl by anyone: no doc content without admin session. Headers: noindex.
- Exclusion list files absent from list AND from rendered routes.
