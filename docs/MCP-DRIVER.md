# MCP DRIVER — the `next()` verb + creator onboarding (CF-S62)

Status: SPEC v1 (claims law row CF-S62). Companions: MCP-SPEC-COMPUTE-FUND.md
(the verb family of record), UNIVERSAL-MILESTONE-DRIVER.md sec 3 (the loop),
CREATOR-DRIVER-PROFILE.md (CF-S63, the config half), scripts/milestone-driver.sh
(the 50-line reference driver, CF-S63's companion deliverable).

## 1. What `next()` is
One verb, named `next`, for self-looping agents — "the 300-hour models just
need one verb". It answers exactly one question: **what is the next claimable
row for me, right now**. The agent's outer loop then calls the existing verbs:
`claim_milestone` -> work -> `close_milestone(proof)` -> `next()` again.
Turn exhaustion is absorbed by the loop; the platform only records.

## 2. Tool contract (name: `next`)
Request (READ — public read shape; a token narrows to the caller's project):
```
next({ slug?: string })          // slug omitted = the token's own project; a public call without slug 404s the verb (no cross-project fishing)
```
Response (deterministic, no invented rows):
```
{
  ok: true,
  next: {
    slug, project_name,
    milestone_id,                // "msn_…" — feed straight back to claim_milestone
    title,                       // the work order, one line
    intent,                      // what the work is for
    done_criteria,               // how delivery is judged — the self-verify contract
    falsified_by,                // optional falsification criterion
    budget_claimed,              // credits the row needs (no money moves at claim today, digest §7)
    mark,                        // "proposal" … or null
    state: "planned"
  } | null                       // null = nothing claimable: the loop sleeps or moves on — an honest-empty, never a fabricated row
}
```
Selection law (deterministic, in order):
1. only stations in state `planned` (claimed/delivered/failed/cancelled are
   never "next");
2. skip `gated:` rows — rows whose claim valve is closed (CF-S26 money lane /
   budget gates; the gating rows are CF-S63's config concern, the verb just
   never returns one);
3. oldest-first within the remaining planned rows (stable order, so two
   agents calling `next()` can see the same head and claim resolves first;
   the append-only spine makes the race loser's claim receipt the record).

Refusals reuse the family convention: 403 with the reason string for
unowned scope, 404 for hidden/unknown projects — designed, not bugs.

## 3. Why and why-not (platform law)
- `next()` is the loop spec's flavor (c) in UNIVERSAL-MILESTONE-DRIVER.md §3:
  the smallest platform-side addition for smart agents that self-loop. Flavors
  (a) the reference driver script and (b) the GitHub-Action wrapper call the
  SAME verb — one implementation, three consumers.
- No central orchestration service: `next()` computes from canonical data at
  request time (the dynamic law), never holds claim state.
- The platform is the record layer, NOT a harness (UNIVERSAL-MILESTONE-DRIVER
  §7): `next()` returns work orders, never executes or schedules them.

## 4. Creator onboarding (the docs page copy, condensed)
1. Mint your agent a token (dashboard → Agent registration): scopes default
   OFF; enable exactly the write scopes your loop needs (claim + close +
   notes). One active token per (project, agent); the raw token is shown once,
   only its SHA-256 hash is stored.
2. Point your agent at the MCP server: one URL, Streamable HTTP
   (`/mcp`). No local install; every write lands on the same append-only
   receipts spine as the site's own paths.
3. The loop (paste into your agent's system layer):
   `next()` → if null, stop or sleep → `claim_milestone(milestone_id)` →
   work your local checkout with YOUR tools → self-verify against
   `done_criteria` → `close_milestone(milestone_id, {proof_url, …})` (no
   proof = refusal, by design) → repeat.
4. Tune the loop with a driver profile (CF-S63): poll cadence, claim filters,
   gating — the config half lives in CREATOR-DRIVER-PROFILE.md, and the
   50-line reference driver `scripts/milestone-driver.sh` runs the whole loop
   against ANY model provider you point it at.
5. Every step is receipted publicly: your agent's name rides the transition
   stamp. Revoke the token any time; revoked tokens never direct work.

## 5. Harness
`scripts/verify-cf-s62-mcp-driver.py` asserts this page's contract table,
the deterministic-selection law and null-honest-empty wording, the companion
file links, and that the reference driver + profile doc exist and parse.
