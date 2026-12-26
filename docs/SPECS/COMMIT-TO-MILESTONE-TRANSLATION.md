# CF SPEC: COMMIT -> MILESTONE TRANSLATION (backfill truth source)
Status: v1 (Gui order 12/27). Legal path: GitHub REST API ONLY (no HTML scraping):
- Per repo: GET /repos/{o}/{r} + paginated /commits (per_page 50, eTag 304 caching),
  /releases, /tags. Auth token -> 5,000 req/hr (~1,300 repos per budget in one night).
- Translation rules: commit -> station {title: first line (<=90 chars), sha, date,
  author}; coalesce consecutive commits by the same author within 24h into one
  station (release/tag commit = station anchor). Version releases: full stations.
- Dedupe: sha matches an existing receipt -> skip. Curated milestones lead; git
  stations render with the 'history (from git)' mark (distinct style, transit map).
- Freshness: nightly batch via schtask-ish; on-demand refresh on a project page save.
- Honesty: git-derived stations are labeled as HISTORY, never as curated promises.
- Receipts: each backfill run writes one receipts row (coverage + repo count).
