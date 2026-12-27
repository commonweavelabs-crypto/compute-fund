# CONSOLIDATION PASS 2026-12-27 — coordinator integration + unslop + security re-check

Wave under review: CF-S49, CF-S51, CF-S48, CF-S50, CF-S47 phase-2 pieces, CF-S53 v2, CF-S22, CF-S15, CF-S44.
Method: full read of each wave row in `docs/MILESTONES.md` + code/grep cross-check of the merged surface +
gates re-run (tsc, sandbox build) + the three newest harnesses re-run with their documented invocations +
an unslop pass on the new UI surfaces (findings only, no rewrites, per scope law).

## A. GATES (exit codes recorded verbatim)

| Gate | Invocation | Result |
|---|---|---|
| `npx tsc --noEmit` (cwd app/) | documented | **exit 0** |
| `npm run build` | via the skill-sanctioned sandbox copy (prod 8873 live — `next build` in the real tree is forbidden while prod serves; cf-verify-build-sandbox skill; junctionless robocopy of `app/` minus `public/.next`, identical tree, only the skill-mandated `turbopack.root` sandbox edit) | **BUILD_EXIT=0** (all routes compiled, PPR intact) |
| `scripts/verify-cf-s22-adversarial.py` (the CF-S22 forgery harness) | documented (`python scripts/...`) | **13/13 ALL PASS — exit 0** |
| `scripts/verify-cf-s15-admin-dashboard.py` (documented invocation, real repo) | documented | **16/17 — exit 1** (single fail = check 15, see S-7) |
| `scripts/verify-cf-s44-doc-library.py` | documented, on a clean local clone of HEAD (the working tree carries quarantined drift + an external kernel process holds the tracked-DB WAL, so the strict `-uall` collision law cannot run in the real tree — see I-8; every behavioral check is tree-independent) | **19/19 ALL PASS — exit 0** (second run after removing one coordinator-side stray; run 1 was 18/19 with only the collision-law string asserting on the stray file; db/ledger sub-assertions passed both runs) |

## B. INTEGRATION FINDINGS

1. **`app/lib/doc-library.ts` — `docById` is a dead export with a duplicated law.** Zero external consumers;
   `app/app/admin/docs/view/[id]/page.tsx:22-26` re-implements the same id-format-validate + scan-find law inline.
   One-source drift is the risk (two id-validation sites). Fix: delete the export or make the view route import it.
2. **`app/lib/agent-registry.ts` — `stationsWithAssignments` dead export** (declared, never consumed anywhere).
3. **Scope list mirrored in 3 code sites** — `app/app/api/agents/route.ts` (AGENT_SCOPES),
   `app/app/api/account/agents/route.ts` (WRITE_SCOPES), `app/app/dashboard/[slug]/agents/page.tsx:16` (SCOPES,
   client mirror, validated server-side per its comment). All three currently carry `update_page` — consistent
   today, but the CF-S50 scope law now lives in 3+ places; drift risk only.
4. **No duplicate route registrations anywhere in the wave** — 30 pages / 80 api route handlers inventoried; zero
   page+route collisions; no second media door (MediaEditor posts only `/api/project-media`); no second page-edit
   door (both doors import `lib/page-edit.ts`).
5. **ONE-SOURCE modules actually referenced everywhere** — `lib/doc-library.ts` ×2 (both admin/docs surfaces),
   `lib/oembed.ts` ×5 (media rail + pubproj + 3 display components), `lib/lib/admin.ts` `requireAdmin` ×4 (all
   admin doors), `lib/page-edit.ts` ×2, `lib/milestones.ts` ×8. No copied scanDocs/renderMarkdown/whitelist
   implementations found (whitelist host literals exist only in `lib/oembed.ts`). `lib/lib/dead-import` scan: tsc-clean.
6. **Stale public copy: `app/app/engine/page.tsx:86-89` and the head comment** still claim "the admin doc library
   placement rides CF-S44 (open row)" — CF-S44 is now DONE and the map IS in the doc library. Public copy no
   longer states truth. Suggested edit: replace with "the map also lives in the admin doc library" (or drop).
7. **Generator divergence confirmed live** (pre-flagged by the CF-S22/Follow lane): running
   `make-milestones.py + resolve-verify-states.py` reverts the hand-edited 12/26 verify-state rows — observed on
   the Follow-vs-funding row (`in progress`→`open`). The regen pipeline remains UNSAFE until the resolver's OV
   table is reconciled with the hand-edits; claims stay hand-edited until then. (Observed reversion was restored
   from HEAD in the same session.)
8. **Working-tree residue blocks the strict collision harnesses in the real tree** (not a code finding): the tree
   carries wave residue — modified `app/compute-fund.db` (WAL mode with a 7.5 MB uncommitted WAL, checkpointed
   to 6,447,104 B, quarantined copy at scratch/consolidation-quarantine/compute-fund.db.MODIFIED-residue),
   untracked `app/cf-e2e-test.db` trio, uncommitted `scripts/verify-wave-exhausted-handoff.py`, and the
   timestamp-only `manifest.json` regen artifact. Quarantined during the pass; nothing deleted. The uncommitted
   `scripts/verify-wave-exhausted-handoff.py` is itself a wave residue: a harness that was never committed
   (the one-commit-on-main law breach — owner should commit or remove it).
9. **Next 16 route/proxy header law consistent except the recorded observation**: `app/proxy.ts` sets
   X-Robots-Tag noindex ONLY for `/admin/docs*`; the CF-S15 `/admin` page + `/api/admin/*` doors carry no
   robots meta (they are 404-camouflaged, which is the zero-footprint law — but they are also
   link-crawlable-through-a-leak surfaces). The observation is recorded in the CF-S44 row; trivial durable fix:
   extend the proxy matcher to `/admin` (one-line, scope law: record as a flag, not an edit).

## C. SECURITY RE-CHECK (new admin + doc surfaces)

1. **Zero-footprint law holds** — verified by the re-run harnesses: anon AND non-admin get 404 (notFound, no
   fingerprint, no title leak in the body) on `/admin`, `/admin/docs`, `/admin/docs/view/*`, and the
   `/api/admin/overview` + `/api/admin/tokens/revoke` doors name 401/404/404/409/400 per law (S15 checks 1-14).
2. **Path traversal — structurally impossible.** `lib/doc-library.ts`: ids are sha256-16 of the lowercased
   relpath; the view route validates `^[0-9a-f]{16}$` BEFORE lookup; the fs path comes only from the server-side
   `scanDocs()` walk (never user input). Harness proves raw-filename-as-id 404 + traversal 404 with no content.
3. **Receipts append-only triggers live on the tracked SQLite** — all 6 (`trg_receipts/milestones/
   milestone_transitions_{no_update,no_delete}`, RAISE ABORT) confirmed via the tracked DB's sqlite_master;
   sole `INSERT INTO receipts` call site = `app/lib/db.ts:572` (the ONE receiptedWrite spine); S22 harness
   13/13 re-proves raw UPDATE/DELETE ABORT + no forgery (fake milestones/receipts, cross-project escalation,
   revoked replays, double-close races all refused with nothing written).
4. **Secrets exclusion law enforced** — `lib/doc-library.ts` deny laws present verbatim (deny-by-list
   founder-watchlist/token-distribution, deny-by-prefix ops/, deny-by-name secret/credential/key/token/password,
   dot-env, logs); the serve-side id-set harness check mirrored it independently (103==103). A deny-grep of
   docs/ + the tracked tree for key shapes found ZERO key material (only shape references like `sk_test_`
   prose and the stripe.ts mode-detection prefix).
5. **Harness-verdict drift recorded, not a security failure** — S15 check 15 asserts the point-in-time claim
   sentence (`in progress + Quinn + 2026-12-26`) which the DONE flip breaks; same class as the recorded s53
   10/12 drift. Behavioral checks all PASS. Suggested: delta-based form (the S22 check-10 pattern) so the
   flip can't break the assertion.
6. **Defense-in-depth gap (low) — links row has no serve-time re-filter**: `lib/oembed.ts` re-filters stored
   gallery/video cells at serve time, but `app/app/p/[slug]/project-client.tsx:118` renders `meta.links` hrefs
   as-is. The CF-S50 write door validates http(s)+caps, but a hand-edited DB cell could serve a `javascript:`
   link (stored XSS-by-DB, not exploitable through the door). Suggested: apply the same
   http(s)-only re-filter at serve time (oEmbed serve-time-filter precedent).

## D. UNSLOP + DESIGN FINDINGS (findings only — no pages rewritten, per scope law)

Severity order: token-drift (1) > law-violations/copy (2) > pattern consistency (3).

1. **Token drift + hardcoded hexes in the three new CF-S51 components** (law: tokens only, ZERO hardcoded hex;
   per-component `<style>` injection also violates the identity-furniture-in-globals law):
   - `app/app/components/project-gallery.tsx:52-63` — `#5CFE9D` (off-by-one NEAR-DUPLICATE of the real
     `--phos #5cff9d` token), `#cfd6dd`, `#9aa4ad`, `rgba(255,255,255,0.12)`, `rgba(6,14,23,0.85)`,
     `rgba(92,254,157,0.35)`. Suggested: `var(--phos) / var(--tx-dim) / var(--panel) / var(--line)` and move
     the block to a `cf0-`-prefixed globals section.
   - `app/app/components/video-embeds.tsx:46-55` — same set plus `#000` frame fill.
   - `app/app/components/creator-strip.tsx:50-60` — same set.
2. **Emoji in a UI glyph map**: `app/app/dashboard/[slug]/page.tsx:99` — `💬` violates the NO-EMOJI law
   (sanctioned set: ✓ ⟳ ▸ ★ ▲). Suggested: ✓.
3. **Copy narrates instead of states** (anti-slop: state, don't explain the law at the reader):
   - `dashboard/[slug]/agents/page.tsx:91` "minted - the raw token is shown exactly once (only its SHA-256
     hash is kept)" + line 150 repeats the same sentence in the header line; line 115 "revoked - revoked
     tokens never direct work; the row stays for the audit trail." Suggested: state once ("Token shown once
     after mint. Only the hash is stored."), drop the repeat.
   - `app/app/admin/admin-dashboard.tsx:81` "Gui = admin of record. The flag of record is the users role…",
     `:103` "(proves freshness - never trust a 200)", `:146` "…(the CF-S13 law)", `:152` "Honest absence: no
     feature-flag surface exists in the codebase…". Suggested: strip the internal-law parentheticals from the
     panel copy; keep the facts.
4. **CLS law gap**: gallery `img` (`project-gallery.tsx:24`) and the hero `img` (`project-client.tsx:87`) carry
   `loading="lazy"` but no explicit width/height (the thumb-layer law requires explicit dimensions); hero
   `maxHeight: 420` inline instead of a reserved aspect box. Suggested: explicit dimension attrs or a fixed
   aspect-ratio frame.
5. **Inline-style sprawl on the new dashboard surfaces** (`dashboard/[slug]/agents/page.tsx:128-224`,
   `dashboard/[slug]/page.tsx:259-372` PageEditor/MediaEditor): bespoke paddings (5/6/10/12px), `rgba(128,128,128,…)`
   grays instead of `--line/--panel`, and raw unstyled `<button>`s not on the site's `btn/ghost` system. Suggested:
   normalize to the token classes so spacing follows the 4/8-based site scale.
6. Positive notes: no glowing gradients or emoji-heavy cards anywhere in the wave; honest-empty states render
   correctly (gallery/creator/media never render a header on empty); dark terminal palette respected; the map
   module and admin dashboard reuse existing CSS classes cleanly.

## E. VERDICT

**Ship-ready.** All nine wave rows carry green proven gates; the re-run harnesses reproduce the recorded
pass states (S22 13/13 exit 0; S44 behavioral surface 19/19 on the clean tree; S15 16/17 with the single
point-in-time ledger-state assertion — a harness-drift record, not a product failure). Zero blocking
integration or security findings. The findings above are advisory fixes for the next pass: the token-drift
hexes (U-1), the stale /engine copy (I-6), the links-row serve-time filter (S-6), and the
`/admin` robots extension (I-9) are the four worth scheduling.

Coordinator actions taken during this pass: prod verified down/up safely (8873 stopped for the DB-preserving
checkpoint dance, relaunched, home + /p/compute-fund 200, served chunk freshness marker verified); drift
quarantined to scratch (nothing deleted); an accidental regen reversion of the hand-edited Follow-vs-funding
claim row was caught and restored from HEAD.
