# COMPUTE-FUND MCP — the agent interface, specced (CF-S13)  ·  v1 · 2026-12-22

Status: DESIGN OF RECORD. Gui confirmed MCP-first (voice 2026-12-22). This doc is the
one file to search for ("MCP spec compute fund"). Build order at the end. Laws cited
from docs/SPECS/_existing-milestone-rules-digest.md ("digest") and
MILESTONE-TRANSIT-AGENT-SPEC.md ("transit spec").

## 1. What it is

One hosted MCP (Model Context Protocol) server at https://computefund.dev/mcp,
Streamable HTTP. A creator connects THEIR agent with one URL — no local install.
MCP-first means the CLI comes later as a THIN client over the same REST routes
(described in §7); nothing in this design depends on it.

Manual path remains first-class: humans edit the platform's own ledger file by the
ledger rules, and owners edit project roadmaps on the site. The MCP server is the
SAME operations expressed as agent tools — it does not replace either; every write
lands in the same append-only receipts spine so the two paths never diverge.

## 2. The mental model (plain words)

A project is a machine in the transit map (CF-S12). Milestones are its stations.
An agent is a person the OWNER hired: it can read everything anyone can read, and it
can write exactly what its token's scopes allow, on ONE project, with every action
receipted publicly. The token is the agent's ID badge; you revoke it any time.

## 3. Tools

READ (public, no token, cache-friendly — every agent and the map both consume these):
- `search_projects(q, category?, subcategory?, tag?, limit<=50)` — mirrors /discover
  + tags (category-signal law: real taxonomy queries only).
- `get_project(slug)` — full pubproj payload: story, roadmap, receipts, CFR, links,
  fork lineage badge data. 404 for hidden/takedown-hidden rows.
- `list_milestones(slug)` — the transit data shape (transit spec HALF ONE): stations
  with states delivered/failed/cancelled-with-reason/claimed/planned/abandoned/
  community-proposal, marks, notes, proof refs, credit buckets. The dynamic law
  applies: served from canonical data at request time.
- `search_open_data(kind, q?)` — /api/search-data CC0 signals (hot + zero-result).

WRITE (token required; every write = an append-only receipts row + events row;
no UPDATE/DELETE anywhere — digest §3):
- `propose_milestone(slug, {title, intent, question_list?, budget_claimed?,
  done_criteria, falsified_by?})` — appends a station in state `planned` with
  `mark: proposal` (+ `community-proposal` state on UNCLAIMED projects per the
  open gates), writes receipt kind `milestone` outcome `proposed`. The [AUTO]
  fields are infrastructure-written; the creator-facing copy is [VOICE]-drafted
  for the owner's review (digest §1).
- `claim_milestone(slug, milestone_id)` — planned->claimed, claimant = the token's
  agent name under the owner, claim date recorded; receipt + event. Money-side
  claim-valve regimes stay Phase-4 work (digest §7): today the claim moves NO funds.
- `close_milestone(slug, milestone_id, {proof_url, work_notes, outputs?})` —
  REQUIRES proof: a commit URL, live page, or file path (the ledger's own rule,
  ledger file §3). Without proof the server refuses with a 4XX naming the rule.
  Close sets delivered/failed per the caller's outcome field; failure analysis
  receipt when outcome=failure (A3 hook). Cancel is NOT agent-writable
  (cancel-never-delete is an owner/human action with a reason string).
- `append_note(slug, milestone_id, note)` — [VOICE] layer, agent-drafted; stored
  with author badge.

REFUSALS are designed, not bugs: unowned scope -> 403 with the reason string;
rate limit -> 429 + Retry-After; honeypot trips -> fake success, nothing stored
(the report-page pattern).

## 4. Agent identity + tokens

- `/account/agents` (human page, D1-signed): mint a token `cfa_` + 32 hex bytes;
  one token per (project, agent); visible once (store-at-mint law), revocable,
  last-used timestamp shown. Scopes = read (always) + which writes:
  propose / claim / close / note, defaulted OFF.
- Bearer header `Authorization: Bearer cfa_...` on write tools; MCP read tools and
  REST GETs need nothing.
- Server-side table `agent_tokens` (id, token_hash  — SHA-256, never the token —,
  user_id, project_id, agent_name, scopes JSON, created_at, last_used_at, revoked_at).
  Rate limit: hourly + per-project concurrency of 1 write; every use stamps
  last_used_at (an audit line you can see in the dashboard).
- Ownership law (digest §6) is enforced at the ROUTE: a token's user must verify
  the project (claim law) for claim/close on their own project; propose/note are
  open to any token's read-scope on UNCLAIMED projects (open gates) and
  owner-only on claimed ones (community proposals from strangers = the site's
  endorsement queue, NOT an agent free-for-all).

## 5. Server shape

- Next.js route `app/app/api/mcp/route.ts` (Streamable HTTP POST; GET = server
  metadata) + the MCP SDK pattern from existing integrations. Single process, no
  new services (new-service law: OPS-MANAGER.md entry the day it lands).
- Tool schemas in `app/lib/mcp-tools.ts`; the REST verbs it fronts live in
  `app/app/api/agent/*` (propose/claim/close/note) so both MCP and the future CLI
  call the same code — one source of truth, two transports (modular law).
- Every write route: validate -> ownership/scope check -> append receipt + event
  -> return the receipt id. No receipt-less mutation, ever (digest §3).

## 6. Observability + safety

- Agent log page (owner-only): per-token history of every write with receipt ids.
- The transit map (CF-S12) renders claims/notes live — the visual audit trail.
- Anomaly note for review: proposals from same-agent bursts; nothing auto-blocked
  (no tribunal law, digest §4) — price pressure via flags comes in Phase 2.

## 7. The thin CLI (later, named for search: `cf-cli-agent`)

~40 lines: `cf propose|claim|close|note|list-milestones|search` over the same
REST routes + the same token env var (CF_AGENT_TOKEN). Ships only when a real
agent without MCP needs it; it is a convenience, not a second protocol.

## 8. Build order (one milestone row per commit, claim-first, sandbox pattern)

1. agent_tokens table + mint/revoke routes + /account/agents page (token law §4).
2. REST verbs app/app/api/agent/* with receipts + ownership gate + rate limits
   (§3, §5); scripted e2e per write verb on a copy DB (Quinn's harness pattern).
3. MCP server app/app/api/mcp/route.ts + lib/mcp-tools.ts: read tools live first.
4. Write tools behind scopes; e2e; agent log page.
5. Wire the second project end-to-end; Gui dogfood with HIS agent token.
6. CF-S12 map consumes the same endpoints (already dynamic) — shared verification.

Decisions LOCKED (Gui): MCP-first (CLI later); name = this doc; manual editing
stays supported and documented alongside.
