-- Compute Fund schema (SQLite, WAL). MVP sprint: module db.
-- One file, zero external deps. Receipts = append-only. Money rows record demo vs live.

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
-- CF-S13 step 2: concurrent processes (parallel build workers, a review
-- instance) share this file; let a contended write WAIT for the lock instead
-- of failing instantly with SQLITE_BUSY.
PRAGMA busy_timeout = 5000;

CREATE TABLE IF NOT EXISTS users (
  id            TEXT PRIMARY KEY,             -- uuid
  email         TEXT NOT NULL UNIQUE,
  pw_hash       TEXT NOT NULL,                -- scrypt: salt$hash
  display_name  TEXT NOT NULL,
  role          TEXT NOT NULL DEFAULT 'user', -- user only in MVP
  supabase_user_id TEXT,
  created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS projects (
  id            TEXT PRIMARY KEY,
  cfq_id        TEXT NOT NULL UNIQUE,         -- CFQ-YYYY-NNN
  owner_id      TEXT NOT NULL REFERENCES users(id),
  slug          TEXT NOT NULL UNIQUE,
  name          TEXT NOT NULL,
  one_liner     TEXT NOT NULL,
  question      TEXT NOT NULL,                -- CFQ field 2
  data_inputs   TEXT NOT NULL,                -- field 3
  method        TEXT NOT NULL,                -- field 4 (JSON array of model names = gateway allowlist)
  deliverable   TEXT NOT NULL,                -- field 5
  done_criteria TEXT NOT NULL,                -- field 6
  falsified_by  TEXT NOT NULL,                -- field 7
  review_process TEXT NOT NULL,               -- field 8
  budget_credits REAL NOT NULL,               -- field 9
  deadline      TEXT NOT NULL,                -- field 9
  assumptions   TEXT NOT NULL,                -- field 10
  status        TEXT NOT NULL DEFAULT 'active',  -- active | funded | complete | revoked
  created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS donations (
  id            TEXT PRIMARY KEY,
  user_id       TEXT NOT NULL REFERENCES users(id),
  project_id    TEXT NOT NULL REFERENCES projects(id),
  amount_cents  INTEGER NOT NULL,
  tier          TEXT NOT NULL,                -- 25 | 100 | 500
  demo          INTEGER NOT NULL DEFAULT 1,   -- 1 = demo-mode payment
  stripe_ref    TEXT,                         -- session id (demo) or payment intent (live)
  sponsor_id    TEXT,                         -- CF-S41: the attributed-sponsorship carrier
                                              -- (NULL = not an attributed sponsorship; set
                                              -- at write time, append-only - pre-existing
                                              -- rows stay NULL forever, no backfill; the
                                              -- webhook's demo flip never touches it)
  created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS receipts (
  id            TEXT PRIMARY KEY,
  project_id    TEXT NOT NULL REFERENCES projects(id),
  cfq_id        TEXT NOT NULL,
  ts            TEXT NOT NULL,
  model         TEXT NOT NULL,
  kind          TEXT NOT NULL,                -- classify | generation | bench | ops
  tokens_in     INTEGER NOT NULL,
  tokens_out    INTEGER NOT NULL,
  cost_usd      REAL NOT NULL,
  outcome       TEXT NOT NULL,                -- success | failure
  output_hash   TEXT,                         -- sha256 of output artifact when any
  api_key_id    TEXT,                         -- virtual key id (gateway)
  agent_token_id TEXT,                        -- CF-S13 step 2: agent token behind an
                                              -- agent-protocol write (NULL = human/system path)
  milestone_id  TEXT                          -- CF-S24: milestone-bound spend ledger
                                              -- (NULL = not milestone-bound, e.g. platform
                                              -- ops; set at write time, append-only -
                                              -- pre-existing rows stay NULL, no backfill)
);

CREATE TABLE IF NOT EXISTS virtual_keys (
  id            TEXT PRIMARY KEY,
  project_id    TEXT NOT NULL REFERENCES projects(id),
  beneficiary_id TEXT NOT NULL REFERENCES users(id),
  key_hash      TEXT NOT NULL,                -- sha256; raw key shown once at issue
  cap_credits   REAL NOT NULL,                -- hard cap = funded amount
  spent_credits REAL NOT NULL DEFAULT 0,
  model_allowlist TEXT NOT NULL,              -- JSON array from CFQ field 4
  revoked       INTEGER NOT NULL DEFAULT 0,
  created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

-- CF-S13 build step 1 (MCP spec §4): agent identity. One token per (project,
-- agent); the raw cfa_ token is shown exactly once at mint - only its SHA-256
-- hash is ever stored. Scopes default OFF (read is always on; propose/claim/
-- close/note must be granted explicitly). revoked_at is the revocation mark -
-- rows are never deleted (the token history stays auditable).
CREATE TABLE IF NOT EXISTS agent_tokens (
  id            TEXT PRIMARY KEY,
  token_hash    TEXT NOT NULL UNIQUE,         -- sha256 of the raw token; never the token
  user_id       TEXT NOT NULL REFERENCES users(id),   -- the owner who minted (D1 identity)
  project_id    TEXT NOT NULL REFERENCES projects(id),
  agent_name    TEXT NOT NULL,
  scopes        TEXT NOT NULL DEFAULT '[]',   -- JSON array: propose | claim | close | note
  created_at    TEXT NOT NULL DEFAULT (datetime('now')),
  last_used_at  TEXT,                         -- stamped on every authenticated use (audit line)
  revoked_at    TEXT
);
-- One ACTIVE token per (project, agent_name); a revoked row never blocks a re-mint.
CREATE UNIQUE INDEX IF NOT EXISTS idx_agent_tokens_active
  ON agent_tokens(project_id, agent_name) WHERE revoked_at IS NULL;

CREATE TABLE IF NOT EXISTS orgs (
  id            TEXT PRIMARY KEY,
  slug          TEXT NOT NULL UNIQUE,
  name          TEXT NOT NULL,
  owner_id      TEXT NOT NULL REFERENCES users(id),
  avatar_path   TEXT,
  bio           TEXT,
  created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Projects may live under the creator's personal profile OR under an org
-- (org default-recommended; orgs are TRANSFERABLE per standing law). owner_id
-- stays the human who created it; owner_org_id = the public holder when set.
CREATE INDEX IF NOT EXISTS idx_receipts_project ON receipts(project_id, ts);
CREATE INDEX IF NOT EXISTS idx_donations_project ON donations(project_id);

-- D5 discovery engine v1: one real-signal event stream + follows ledger.
-- events = view / fund / follow / claim facts ONLY, all written by the app path
-- that caused them (page render, confirmed checkout, claim move, follow toggle).
-- Weights (fund*10 + follow*3 + view*1) are hardcoded AT QUERY TIME in
-- lib/discover.ts and are never stored. No event is ever synthesized.
CREATE TABLE IF NOT EXISTS events (
  id            TEXT PRIMARY KEY,             -- crypto.randomUUID (request-local)
  at            TEXT NOT NULL,                -- ISO-8601 UTC (new Date().toISOString())
  kind          TEXT NOT NULL CHECK(kind IN ('view','fund','follow','claim','milestone')),
  -- No FK clause on project_id, deliberately: this fire-and-forget stream has
  -- always carried orphan rows in practice (the FK was per-connection
  -- decoration; seeders bypass it), and the CF-S13 step-2 rebuild that extends
  -- the CHECK must copy every row verbatim - which a clause-bearing table
  -- cannot receive, because PRAGMA foreign_keys is a no-op inside a
  -- transaction. The db.ts drift rebuild converges old databases to this
  -- exact shape.
  project_id    TEXT,                         -- null-able (e.g. view of unknown slug skipped, never stored without one)
  user_id       TEXT,                         -- session user when the moment has one (anon views = null)
  ref_id        TEXT                          -- CF-S13 step 2: the row the event is about
                                              -- (milestone id for kind='milestone'); NULL for legacy kinds
);
CREATE INDEX IF NOT EXISTS idx_events_project ON events(project_id, at);
CREATE INDEX IF NOT EXISTS idx_events_user ON events(user_id, at);

-- follows: ONE row per (user, project) — a toggle deletes it, never negates.
CREATE TABLE IF NOT EXISTS follows (
  user_id       TEXT NOT NULL,
  project_id    TEXT NOT NULL REFERENCES projects(id),
  at            TEXT NOT NULL,
  PRIMARY KEY(user_id, project_id)
);
CREATE INDEX IF NOT EXISTS idx_follows_project ON follows(project_id);

-- P2-09 failure analyses (append-only; POSITIONING-ACTIONS A3) --------------
-- Falsified work gets PUBLISHED, not quietly deleted. Rides into the main tree
-- with CF-S13 step 2 as the close-verb dependency (outcome=failure mints the
-- public analysis; the A3 hook in the close route). The falsified_by
-- observation is ALWAYS copied from the project's CFQ field of record - a
-- receipt quotes the original falsifier, the body can never overwrite it.
CREATE TABLE IF NOT EXISTS failure_analyses (
  id            TEXT PRIMARY KEY,
  project_id    TEXT NOT NULL REFERENCES projects(id),
  cfq_id        TEXT NOT NULL,
  milestone     TEXT,                        -- which milestone/claim was falsified (NULL = project-level)
  attempted     TEXT NOT NULL,               -- what was attempted
  found         TEXT NOT NULL,               -- what the check found
  falsified_by  TEXT NOT NULL,               -- CFQ field-7 observation of record (copied from the project, never body-supplied)
  aftermath     TEXT,                        -- what happens next (funds, lesson)
  author_id     TEXT NOT NULL REFERENCES users(id),
  ts            TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_failure_analyses_project ON failure_analyses(project_id, ts);

-- CF-S13 step 2: the agent-to-platform milestone spine (MCP spec sections 3/5,
-- digest section 3 append-only law, digest section 7: "Does NOT exist yet: a
-- milestones table"). TWO append-only tables, INSERT-only everywhere - no
-- UPDATE, no DELETE, ever:
--   milestones           = the station HEADERS (propose writes one; a header is
--                          never edited - it is the proposal as filed)
--   milestone_transitions = the APPEND-ONLY event spine: every state move and
--                          every note is a row; the station's CURRENT state is
--                          the latest transition row (ordered by rowid, the true
--                          sequence). Status transitions are RECORDED, never
--                          overwritten (transit spec, HALF TWO).
-- State vocabulary = the transit machine (TIMELINE-BRAINSTORM v2, cited by the
-- MCP spec): planned | community-proposal | claimed | delivered | failed.
-- cancelled/abandoned are owner/human states (cancel-never-delete) and are NOT
-- agent-writable per spec section 3.
CREATE TABLE IF NOT EXISTS milestones (
  id            TEXT PRIMARY KEY,             -- msn_ + uuid (newId)
  project_id    TEXT NOT NULL REFERENCES projects(id),
  title         TEXT NOT NULL,                -- the work order, one line
  intent        TEXT NOT NULL DEFAULT '',     -- what the work is for
  question_list TEXT NOT NULL DEFAULT '[]',   -- JSON array of strings (the questions inside)
  budget_claimed REAL NOT NULL DEFAULT 0,     -- credits the milestone needs (no money moves today - Phase 4)
  done_criteria TEXT NOT NULL DEFAULT '',     -- how delivery is judged
  falsified_by  TEXT,                         -- the milestone's own falsification criterion (optional)
  mark          TEXT,                         -- 'proposal' (every agent-proposed station is marked)
  author_token_id TEXT,                       -- agent token that proposed it (NULL = non-token path)
  author_user_id TEXT,                        -- the human behind the token
  author_agent_name TEXT,                     -- the agent's name (public badge)
  created_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_milestones_project ON milestones(project_id, created_at);

CREATE TABLE IF NOT EXISTS milestone_transitions (
  id            TEXT PRIMARY KEY,             -- mtr_ + uuid
  milestone_id  TEXT NOT NULL REFERENCES milestones(id),
  project_id    TEXT NOT NULL REFERENCES projects(id),
  -- CF-S28 step 4: 'cancelled' joins the transition vocabulary (V3-17 'only
  -- owners cancel' + cancel-never-delete: the stone stays on the line). The
  -- owner's reason rides as DATA on the row that ended the station (the v2
  -- brainstorm names the state 'cancelled-with-reason'; ONE state + the
  -- reason as data - recorded on the CF-S28 ledger row).
  transition    TEXT NOT NULL CHECK(transition IN ('proposed','claimed','closed','noted','cancelled')),
  from_state    TEXT,                         -- NULL on the birth row (proposed)
  to_state      TEXT NOT NULL,                -- planned | community-proposal | claimed | delivered | failed | cancelled
  agent_token_id TEXT,
  author_user_id TEXT,
  author_agent_name TEXT,                     -- claimant = the token's agent name under the owner
  -- CF-S23 (V3-15): the ACTOR PAIRING - every state change is attributed.
  -- actor_type = 'agent' | 'human'; actor_ref = the token id for agents (the
  -- agent name is implied via the token table + author_agent_name on the row -
  -- the spec's own 'one field already implies the other' note) or the GitHub
  -- handle for humans (the 2026-11-07 claim-proof law column; NULL when the
  -- identity carries no handle - honest, never invented). Stamped at write
  -- time inside insertMilestoneTransition (ONE SOURCE, every caller untouched);
  -- pre-existing rows stay NULL forever (no backfill - the drift law).
  actor_type    TEXT,                         -- 'agent' | 'human' (CF-S23)
  actor_ref     TEXT,                         -- token id | GitHub handle (CF-S23)
  proof_url     TEXT,                         -- close only: commit URL, live page, or file path
  work_notes    TEXT,                         -- close only ([VOICE] layer, agent-drafted)
  outputs       TEXT,                         -- close only: JSON array of output refs
  engine_map_snapshot TEXT,                   -- CF-S49: claim/close only - the
                                              -- engine-map identity stamped at
                                              -- write time (JSON: produced_at +
                                              -- source_git + map sha256/16) from
                                              -- app/public/engine/manifest.json:
                                              -- 'the graph as the engine stood
                                              -- when the milestone closed'. NULL
                                              -- when the manifest is absent
                                              -- (never invented). ONE SOURCE:
                                              -- insertMilestoneTransition stamps.
  note          TEXT,                         -- noted only ([VOICE] layer, agent-drafted)
  outcome       TEXT,                         -- closed only: delivered | failure
  reason        TEXT,                         -- cancelled only: the owner's reason string (CF-S28 step 4)
  ts            TEXT NOT NULL                 -- ISO-8601 UTC
);
CREATE INDEX IF NOT EXISTS idx_milestone_transitions_ms ON milestone_transitions(milestone_id, ts);
CREATE INDEX IF NOT EXISTS idx_milestone_transitions_project ON milestone_transitions(project_id, ts);

-- CF-S35 step 1: the decision spine (spec V3-24 + V3-24.1, MILESTONE-TRANSIT-AGENT-SPEC.md
-- main tree - "milestones ask, the interface answers"). One row per decision a
-- milestone (or its owning agent) opens: the stone gains a PENDING DECISION
-- state, an inline form (YES/NO, multiple choice, or one-line text), and a
-- RESOLUTION that closes the state and stamps the answer as a receipted event
-- (V3-24: "the decision itself is audit history like everything else").
-- SCOPE LAW (V3-24.1): owner = owner-private (dashboard + the card for the
-- owner; the community NEVER sees an owner-private decision); community =
-- public voting with weights = standing (the real-energy law); platform =
-- surfaces on the Compute Fund stone itself. The owner decides which scope
-- the decision opens as. Project-manager decisions are owner-credentialed
-- ONLY - the community never sees an owner-private decision.
-- KIND LAW: yesno | choice | text - the question text + options come from
-- whoever opened it (owner or agent), rendered 'easy to answer' by law.
-- STATUS LAW: pending -> resolved | not_passed. The quorum/not_passed machine
-- is the COMMUNITY VOTE LAW (V3-24.1): below quorum the window extends; no
-- quorum ever -> 'not passed' after the window (the owner can re-open).
CREATE TABLE IF NOT EXISTS milestone_decisions (
  id            TEXT PRIMARY KEY,             -- dec_ + uuid
  project_id    TEXT NOT NULL REFERENCES projects(id),
  milestone_id  TEXT NOT NULL,                -- spine id (route-validated; no FK clause per the milestone_comments precedent)
  scope             TEXT NOT NULL CHECK(scope IN ('owner','community','platform')),
  question        TEXT NOT NULL,
  kind            TEXT NOT NULL CHECK(kind IN ('yesno','choice','text')),
  options         TEXT NOT NULL DEFAULT '[]', -- JSON array of strings (choice)
  status          TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','resolved','not_passed')),
  resolution      TEXT,                       -- the answer (yes/no | the option | the text answer | the owner's pick)
  resolution_receipt_id TEXT,                 -- the receipted-event stamp (V3-24 audit history; NULL while pending)
  opened_by_user_id TEXT,                     -- the owner (or the user behind an agent token) who opened it
  opened_by_agent_token_id TEXT,              -- agent-opened decisions (ask_decision, a named later step); NULL = owner path
  window_closes_at TEXT NOT NULL,             -- ISO-8601 UTC; below quorum the window extends (V3-24.1)
  window_extensions INTEGER NOT NULL DEFAULT 0, -- how many times the window has been extended (this build's choice: once)
  created_at TEXT NOT NULL,                   -- ISO-8601 UTC
  resolved_at TEXT                            -- ISO-8601 UTC on resolution (NULL while pending)
);
CREATE INDEX IF NOT EXISTS idx_milestone_decisions_m ON milestone_decisions(project_id, milestone_id, created_at);
CREATE INDEX IF NOT EXISTS idx_milestone_decisions_project ON milestone_decisions(project_id, created_at);

-- CF-S35 step 1: THE VOTE LAW's record (V3-24.1). One row per vote, UNIQUE
-- (decision_id, user_id): one vote per person per decision (the
-- draft_endorsements precedent - a re-vote is not a correction; the signal
-- stays what it was). INSERT-ONLY LAW (the milestone_comments/draft_endorsements
-- family): no UPDATE, no DELETE anywhere in code - the vote table IS the
-- append-only record, and it carries NO receipts row (the endorsement
-- precedent: a vote is a SIGNAL, not a spine write). standing_snapshot = the
-- trust-ladder weight (dollars funded on the project - the stoneWeight law,
-- lib/stacks.ts) AT VOTE TIME, frozen at the moment of writing (the settled
-- CF-S29 signal-family law): approval is MORE THAN 50% of STANDING-WEIGHTED
-- votes, never dollar-for-dollar - weights are the standing/patronage ladder.
-- user_id NOT NULL = the sign-in law (a vote carries attribution + weight;
-- anonymous voice rides the comment/flag channels per the settled CF-S29 law).
-- kind yesno: 'yes'/'no'; kind choice: one of the options; kind text: the
-- voter's one-line answer (the decision COLLECTS answers; the owner picks the
-- winner at resolve time - 'public voting' as majority law applies to
-- yesno/choice).
CREATE TABLE IF NOT EXISTS decision_votes (
  id                TEXT PRIMARY KEY,          -- vot_ + uuid
  decision_id       TEXT NOT NULL,             -- milestone_decisions spine id (route-validated; no FK clause per the family precedent)
  project_id        TEXT NOT NULL REFERENCES projects(id),
  user_id           TEXT NOT NULL REFERENCES users(id),  -- sign-in law: attribution
  standing_snapshot REAL NOT NULL DEFAULT 0,   -- stoneWeight at vote time (the CF-S29 signal-family law)
  vote              TEXT NOT NULL,             -- 'yes'/'no' | an option | the one-line text answer
  created_at        TEXT NOT NULL,             -- ISO-8601 UTC
  UNIQUE(decision_id, user_id)                 -- one vote per person per decision
);
CREATE INDEX IF NOT EXISTS idx_decision_votes_d ON decision_votes(project_id, decision_id);

-- CF-S29 step 1: the comments spine (spec V3-19, MILESTONE-TRANSIT-AGENT-SPEC.md
-- main tree): one row per post, keyed (project, milestone, author, standing).
-- INSERT-ONLY LAW: no UPDATE, no DELETE anywhere in code - a correction is a
-- NEW post; the old row stays forever (the digest section-3 append-only law).
-- kind: comment | flag | report. A flag carries a REQUIRED reason (the CHECK
-- below enforces it at the DB level; lib/comments.ts + the route enforce it at
-- the request level - defense in depth): flags are per-milestone negative
-- signals with a reason, never anonymous downvotes, and never auto-cancellations.
-- standing_snapshot = the trust-ladder weight (dollars funded on the project -
-- the stoneWeight law, lib/stacks.ts) AT POST TIME: words are free, weight is
-- earned (V3-17 voicing rule), frozen at the moment of writing. Anonymous posts
-- (the report-page cookie-free precedent) carry standing 0. Individual comments
-- stay permanently public (V3-19): the summary never replaces the thread.
CREATE TABLE IF NOT EXISTS milestone_comments (
  id                TEXT PRIMARY KEY,          -- cmt_ + uuid
  project_id        TEXT NOT NULL REFERENCES projects(id),
  milestone_id      TEXT NOT NULL,             -- spine id OR ledger row id (no FK clause: ledger ids are not rows here - the events-table precedent; existence is validated against the project's spine+ledger at the route, milestones.ts milestoneIdExistsForProject)
  author_user_id    TEXT,                      -- NULL = anonymous (report-page precedent)
  standing_snapshot REAL NOT NULL DEFAULT 0,   -- stoneWeight at post time; 0 for anonymous
  kind              TEXT NOT NULL CHECK(kind IN ('comment','flag','report')),
  reason            TEXT,                      -- REQUIRED for kind='flag'; NULL for comment/report
  body              TEXT NOT NULL,
  created_at        TEXT NOT NULL,             -- ISO-8601 UTC
  -- the flag-reason law at the DB level (defense in depth with the route):
  -- a flag without a reason is structurally impossible.
  CHECK(kind <> 'flag' OR (reason IS NOT NULL AND length(trim(reason)) > 0))
);
CREATE INDEX IF NOT EXISTS idx_milestone_comments_m ON milestone_comments(project_id, milestone_id, created_at);
CREATE INDEX IF NOT EXISTS idx_milestone_comments_project ON milestone_comments(project_id, created_at);

-- CF-S28 step 3: the draft-endorsement mechanic (spec V3-17: "endorsements =
-- real energy per the trust ladder, the OWNER decides promotion; nothing
-- auto-builds from noise"). One row per endorsement of a PROPOSED tray draft:
-- an endorsement is a VOTE OF ENERGY, not a speech act - UNIQUE(milestone_id,
-- user_id): one per person per draft (a re-endorsement is not a correction;
-- the signal stays what it was). INSERT-ONLY LAW (the milestone_comments
-- precedent): no UPDATE, no DELETE anywhere in code. standing_snapshot = the
-- trust-ladder weight (dollars funded on the project - the stoneWeight law,
-- lib/stacks.ts) AT POST TIME, frozen at the moment of writing (the settled
-- CF-S29 signal-family law): words are free, weight is earned (V3-17 voicing
-- rule). user_id NOT NULL = the sign-in law (an endorsement carries
-- attribution + weight; anonymous voice rides the comment/flag channels per
-- the settled CF-S29 law). milestone_id = the PROPOSED station's spine id (no
-- FK clause per the milestone_comments precedent: existence + mark='proposal'
-- validated against the project's spine at the route - the tray law). The
-- tray stays chronological (the queue law V3-11); ranking by energy lives in
-- the owner digest only (lib/listening.ts ownerSignalsFor).
CREATE TABLE IF NOT EXISTS draft_endorsements (
  id                TEXT PRIMARY KEY,          -- end_ + uuid
  project_id        TEXT NOT NULL REFERENCES projects(id),
  milestone_id      TEXT NOT NULL,             -- the PROPOSED station's spine id (route-validated: mark='proposal' in this project)
  user_id           TEXT NOT NULL REFERENCES users(id),  -- sign-in law: attribution
  standing_snapshot REAL NOT NULL DEFAULT 0,   -- stoneWeight at post time (the CF-S29 signal-family law)
  created_at        TEXT NOT NULL,             -- ISO-8601 UTC
  UNIQUE(milestone_id, user_id)                -- one endorsement per person per draft
);
CREATE INDEX IF NOT EXISTS idx_draft_endorsements_m ON draft_endorsements(project_id, milestone_id);

-- CF-S30 step 1: the owner digest spine (spec V3-19, the Amazon-reviews model,
-- MILESTONE-TRANSIT-AGENT-SPEC.md main tree): one row per AI digest of a
-- milestone's comments. The lifecycle law follows the milestone_decisions
-- precedent (CF-S35): the row is written ONCE by the platform compute pass
-- (generation = the CF-S33/V3-22 rail, a named later step - generation_receipt_id
-- + cost_usd name it as honest absence) and the status flips owner_first ->
-- published ONLY through the owner-credentialed publish door (receipt-stamped,
-- the resolveByOwner precedent: BEGIN IMMEDIATE + stamp + guarded UPDATE). The
-- digest CONTENT (summary/themes/concerns) is never edited - a correction is a
-- NEW digest row (the summary never replaces the thread). The insert-only
-- signals law applies to the CF-S29 comment spine (untouched): the digest
-- consumes it via milestoneCommentsFor ONE SOURCE, never a second read.
CREATE TABLE IF NOT EXISTS milestone_digests (
  id                    TEXT PRIMARY KEY,          -- dgt_ + uuid
  project_id            TEXT NOT NULL REFERENCES projects(id),
  milestone_id          TEXT NOT NULL,             -- spine id OR ledger row id (no FK clause: the events-table precedent; the generation contract validates via milestoneIdExistsForProject)
  status                TEXT NOT NULL DEFAULT 'owner_first' CHECK(status IN ('owner_first','published')),
  summary               TEXT NOT NULL,             -- the AI sentiment summary (V3-19: what the community is saying, main points) - never edited
  themes                TEXT NOT NULL DEFAULT '[]', -- JSON array of strings: top themes/asks - never edited
  concerns              TEXT NOT NULL DEFAULT '[]', -- JSON array of strings: flagged concerns - never edited
  comment_count         INTEGER NOT NULL,          -- comments present at generation (the honesty anchor)
  model                 TEXT NOT NULL,             -- honest attribution of the compute that generated it
  cost_usd              REAL,                      -- metered/implied cost of generation (the CF-S24 implied-cost precedent: labeled implied, never cash); NULL until the V3-22 rail meters it
  generation_receipt_id TEXT,                      -- the receipted-generation stamp (V3-19: generated by platform compute, receipted); NULL until the compute rail (CF-S33/V3-22) mints it - honest absence
  generated_at          TEXT NOT NULL,             -- ISO-8601 UTC
  published_at          TEXT,                      -- ISO-8601 UTC on owner publish (NULL while owner_first)
  published_by          TEXT,                      -- the owner user id at publish (attribution)
  publish_receipt_id    TEXT                       -- the receipted-publish stamp (the resolveByOwner precedent; NULL while owner_first)
);
CREATE INDEX IF NOT EXISTS idx_milestone_digests_m ON milestone_digests(project_id, milestone_id, generated_at);
CREATE INDEX IF NOT EXISTS idx_milestone_digests_project ON milestone_digests(project_id, generated_at);

-- CF-S33 step 1 (V3-22, the self-funding answer): the PLATFORM OPERATIONS rail.
-- Every platform service run (digest generation, insights, signal processing -
-- and later services) is a SERVICE-RUN record = the metered receipt of the
-- run's compute, shown on the ops line, aggregated as the platform's burn.
-- Two rails, two meanings (the V3-22 law): the milestone timeline is creator
-- work promise/proof; the operations rail is platform service truth. Funded
-- by the platform pool (fee law) and platform donors, NEVER a project's
-- stones. INSERT-ONLY: zero UPDATE/DELETE anywhere - the rail is append-only
-- platform truth (a wrong record is corrected by a NEW run, never an edit).
CREATE TABLE IF NOT EXISTS service_runs (
  id            TEXT PRIMARY KEY,             -- srv_ + uuid
  project_id    TEXT NOT NULL REFERENCES projects(id),  -- the rail lives on the project page (V3-22: Compute Fund's own page; later, project pages running platform services)
  kind          TEXT NOT NULL,                -- the platform service type (V3-22 names digest / insight / signal as the first types; FREE TEXT - the receipts.kind precedent, no CHECK so future services need no rebuild)
  model         TEXT NOT NULL,                -- honest attribution of the compute that ran the service
  tokens_in     INTEGER NOT NULL,             -- metered (V3-22: the SERVICE-RUN record IS the metered receipt; the caller supplies metered values - the gateway hook is the named future connection)
  tokens_out    INTEGER NOT NULL,
  cost_usd      REAL NOT NULL,
  detail        TEXT NOT NULL,                -- what the run did (the proof-law precedent: a record without substance is never stored)
  ran_at        TEXT NOT NULL,                -- ISO-8601 UTC
  receipt_id    TEXT                          -- the metered-receipt linkage (the receipts row this run stamped; kind 'service_run', milestone_id NULL = the documented platform-ops precedent)
);
CREATE INDEX IF NOT EXISTS idx_service_runs_project ON service_runs(project_id, ran_at);
CREATE INDEX IF NOT EXISTS idx_service_runs_kind ON service_runs(project_id, kind);

-- CF-S41 step 1 (SPONSOR-LEDGER-SPEC.md §4.1 + §4.2): the SPONSOR-ACCOUNT spine.
-- Org-class verified accounts: legal name + one contact + domain proof + logo;
-- they fund like any patron and opt into PUBLIC attribution at funding time.
-- THE BADGE LAW (§4.1 verbatim): unverified org names render WITHOUT logo/badge
-- and without attribution styling - verified_at IS the verification mark
-- (NULL = UNVERIFIED). ACCOUNT-STATE interpretation of record (the users/orgs
-- precedent): verified_at / attribution_default / logo_path / contact are
-- account-state fields - updatable by law; the insert-only law governs the
-- donations carrier (donations.sponsor_id, the CF-S24 append-only precedent).
-- proof_token = the TXT value the sponsor must publish on THEIR OWN domain for
-- the domain-proof lane (holder-visible, never public). attribution_default =
-- the opt-in flag, DEFAULT OFF (the scopes-default-OFF precedent); revocable
-- for FUTURE events only - past donation rows are never rewritten.
CREATE TABLE IF NOT EXISTS sponsors (
  id                  TEXT PRIMARY KEY,         -- spn_ + uuid (newId)
  user_id             TEXT NOT NULL REFERENCES users(id),  -- the account-holder human (D1 identity law)
  slug                TEXT NOT NULL UNIQUE,     -- the org-route pattern
  legal_name          TEXT NOT NULL,            -- §4.1: legal name (a self-declared 'Microsoft' without verification renders UNVERIFIED)
  contact             TEXT NOT NULL,            -- §4.1: one contact (email or URL)
  domain              TEXT NOT NULL,            -- the domain-proof lane target (the row's OWN domain - the request never supplies it)
  proof_token         TEXT NOT NULL,            -- the TXT value to publish (holder-visible, never public)
  verified_at         TEXT,                     -- the verification mark (NULL = UNVERIFIED - the badge law)
  proof_method        TEXT,                     -- 'domain-txt' at verification (the registry-check lane = admin-gated CF-S15, honest absence)
  logo_path           TEXT,                     -- rendered ONLY when verified (the /u/ upload-rail path law)
  attribution_default INTEGER NOT NULL DEFAULT 0, -- the opt-in flag, DEFAULT OFF; revocable for FUTURE events
  terms_accepted_at   TEXT NOT NULL,            -- §4.1: terms accepted (the law at registration)
  created_at          TEXT NOT NULL             -- ISO-8601 UTC
);
CREATE INDEX IF NOT EXISTS idx_sponsors_user ON sponsors(user_id, created_at);

-- CF-S43 step 1 (SPONSOR-LEDGER-SPEC.md §4.4 + §3): the SPONSOR SPOTLIGHT -
-- sponsor-gifted platform credits (NVIDIA Inception / MS for Startups
-- programs) disclosed on the operations rail ("Platform decisions (ops rail)
-- disclose sponsor support on the OPS page" §3). The gift is a
-- PLATFORM-LEVEL DISCLOSURE record: NOT a service run (the rail's service
-- truth is untouched), NOT a donation (no project's stones - anti-capture
-- §3), and NO compute receipt is minted for it (the CF-S41 money-law
-- interpretation of record stands: the receipts law is the compute record).
-- INSERT-ONLY: a wrong record is corrected by a NEW gift, never an edit (the
-- V3-22 rail law). The badge law applies at RENDER time through
-- lib/sponsors.ts publicViewOf (verified = badge + logo; unverified = name
-- WITHOUT badge/logo - §4.1). Real gifts arrive at Phase 3 (CF-S39
-- applications - Gui signature); until then the surface serves honest
-- absence (never invented). program = free text (the receipts.kind
-- precedent); amount_usd = the credit's USD face value (money/credit, NOT
-- compute).
CREATE TABLE IF NOT EXISTS sponsor_gifts (
  id          TEXT PRIMARY KEY,         -- gft_ + uuid (newId)
  sponsor_id  TEXT NOT NULL REFERENCES sponsors(id),  -- the gifting org (badge law at render)
  program     TEXT,                     -- free text ('NVIDIA Inception' / 'MS for Startups' at Phase 3)
  amount_usd  REAL NOT NULL,            -- the credit's USD face value (money/credit, NOT compute)
  note        TEXT,                     -- free context (nullable - honest absence)
  received_at TEXT NOT NULL             -- ISO-8601 UTC (the write law stamps it)
);
CREATE INDEX IF NOT EXISTS idx_sponsor_gifts_sponsor ON sponsor_gifts(sponsor_id, received_at);
CREATE INDEX IF NOT EXISTS idx_sponsor_gifts_received ON sponsor_gifts(received_at);

-- CF-S48 step 1 (spec V3-28): the ASSIGNMENT spine - the owner's directed
-- work ('owner X reassigned milestone M to agent Y'). One row per
-- reassignment; the CURRENT direction is the LATEST row for the milestone
-- (rowid = the true sequence, the milestone_transitions law). INSERT-ONLY
-- LAW (the milestone_comments/draft_endorsements family): no UPDATE, no
-- DELETE anywhere in code - a re-reassignment is a NEW row; the record of
-- where the work was directed never disappears. FUTURE-DIRECTING ONLY (V3-28
-- item 3): the assignment directs future claims/assignments; it never
-- retro-edits a receipt or a transition - the spine state is untouched (the
-- reassignment writes NO transition). agent_name is denormalized at write
-- time (the token row may be revoked later - the record stays honest);
-- previous_agent_token_id captures what it moved FROM inside the same write
-- lock (NULL = the first direction / unassigned). assigned_by_user_id = the
-- OWNER (V3-27 owner law: reassignment is the owner's prerogative; agents
-- may not reassign - the door is session-owner gated, an agent token never
-- authenticates it). milestone_id: spine id OR ledger row id (no FK clause
-- per the milestone_comments precedent - existence is validated at the route
-- via milestones.ts milestoneIdExistsForProject). agent_token_id: no FK
-- clause per the family precedent (a revoked row stays referenced forever;
-- the route validates exists + active + this-project at write time).
CREATE TABLE IF NOT EXISTS milestone_assignments (
  id            TEXT PRIMARY KEY,             -- asg_ + uuid
  project_id    TEXT NOT NULL REFERENCES projects(id),
  milestone_id  TEXT NOT NULL,                -- route-validated (milestoneIdExistsForProject)
  agent_token_id TEXT NOT NULL,               -- the registered token directed (route-validated: exists + active + this project)
  agent_name    TEXT NOT NULL,                -- denormalized badge name at write time (the record stays honest if the token revokes later)
  previous_agent_token_id TEXT,               -- what it moved FROM (NULL = first direction; captured inside the same write lock)
  assigned_by_user_id TEXT NOT NULL REFERENCES users(id),  -- the owner (V3-27 owner law)
  ts            TEXT NOT NULL                 -- ISO-8601 UTC (the write law stamps it)
);
CREATE INDEX IF NOT EXISTS idx_milestone_assignments_m ON milestone_assignments(project_id, milestone_id, ts);
CREATE INDEX IF NOT EXISTS idx_milestone_assignments_project ON milestone_assignments(project_id, ts);

-- CF-S77: the notification center (the header bell - Gui 12/28 order). NOT a
-- spine table: the CF-S22 append-only law governs receipts/milestone_transitions/
-- milestones only; read_at is the intended mutation (the mark-read mechanic -
-- the row's own read law). Emission rides the ONE SOURCE write points through
-- lib/notifications.ts (fail-safe: a notification failure never breaks the
-- spine write it rides). kind carries NO DB CHECK on purpose: the 'digest'
-- kind joins with CF-S09 (the email digest row) without a CHECK rebuild, and
-- the emission library's fail-safe catch would HIDE a CHECK violation - the
-- code side (NOTIF_KINDS + the single notify() path) is the kind law here.
-- milestone_id carries NO FK clause (the milestone_comments precedent: spine
-- id OR ledger row id - existence is validated at the write, never invented).
CREATE TABLE IF NOT EXISTS notifications (
  id           TEXT PRIMARY KEY,              -- ntf_ + uuid (the newId prefix law)
  user_id      TEXT NOT NULL REFERENCES users(id),   -- the recipient (the read law scopes every query to this)
  kind         TEXT NOT NULL,                 -- milestone_posted | milestone_claimed | milestone_closed | agent_claim | follower_threshold | receipt | comment | funding (NOTIF_KINDS law)
  project_id   TEXT REFERENCES projects(id),
  milestone_id TEXT,                          -- no FK: the milestone_comments precedent
  actor_id     TEXT,                          -- who acted; never notified about their own act (the emission law)
  payload      TEXT,                          -- JSON {title, sub} - the render text, stamped at emit time
  created_at   TEXT NOT NULL,                 -- ISO-8601 UTC (the write law stamps it)
  read_at      TEXT                           -- NULL = unread; mark-read sets it (the one intended mutation)
);
CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_notifications_unread ON notifications(user_id, read_at);

-- CF-S65 (spec: docs/SPECS/GATEWAY-BROKER.md sec 3): the two-bucket budget per
-- claimed milestone - PLANNING (default 25%, flexible, metered) + EXECUTION
-- (default 75%, strict, capped hard). The split IS the creator's; totals grow
-- ONLY via top-ups (the one-click top-up law). NOT a spine table (the CF-S77
-- notifications precedent): the money spine stays the receipts; a budget
-- bucket is an editable planning state. Pause-at-cap is a DERIVED read state
-- in lib/budgets.ts (spent >= cap), never a stored flag - a bucket
-- un-pauses only through a top-up, by construction. milestone_id carries NO
-- FK clause (the milestone_comments precedent: spine id OR ledger row id -
-- existence validated at the write via milestones.ts milestoneIdExistsForProject,
-- the X-CF-Milestone ONE SOURCE) and is UNIQUE: one bucket set per milestone.
CREATE TABLE IF NOT EXISTS budget_buckets (
  id             TEXT PRIMARY KEY,            -- bud_ + uuid (the newId prefix law)
  project_id     TEXT NOT NULL REFERENCES projects(id),
  milestone_id   TEXT NOT NULL UNIQUE,        -- spine id OR ledger row id (validated at the write)
  total_usd      REAL NOT NULL,               -- = planning_usd + execution_usd; grows only by top-ups
  planning_share REAL NOT NULL,                -- creator-chosen 0.05..0.95 (default 0.25)
  created_at     TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at     TEXT                         -- the last re-split / top-up stamp (NULL = never touched)
);

-- CF-S86 (spec of record: docs/SPECS/MILESTONE-SKILL-TAGS.md): the milestone
-- skill tags - OPTIONAL, ADVISORY, never validated for existence (the spec's
-- own "recommendations are opinions" law; no tags = an acceptable row).
-- NOT a spine table (the budget_buckets + notifications precedent): the CF-S22
-- DB-level append-only triggers guard receipts/milestone_transitions/
-- milestones, and a tag row IS its own edit history - the typed record shape
-- of the spec is the row itself, {skill, added_by, added_at, removed_at};
-- deleting a tag = setting removed_at (the X button), the row stays (no
-- silent loses, the change trail law). milestone_id carries NO FK clause
-- (the milestone_comments precedent); tags lock at claim by endpoint state
-- gate (only planned/community-proposal stations are X-able pre-claim).
CREATE TABLE IF NOT EXISTS milestone_skill_tags (
  id TEXT PRIMARY KEY,            -- stg_ + uuid (newId)
  milestone_id TEXT NOT NULL,     -- the spine station (msn_); ledger rows carry none - honest absence
  project_id TEXT NOT NULL REFERENCES projects(id),
  skill TEXT NOT NULL,            -- the recommended skill/tool identifier (advisory string)
  added_by TEXT NOT NULL,         -- actor: the proposing agent's name or the owner's identity
  added_at TEXT NOT NULL,         -- ISO-8601 UTC
  removed_at TEXT                 -- the X (untag) stamp; NULL = live tag; the row IS the history
);

-- CF-S81 (spec of record: docs/SPECS/SELF-IMPROVING-LOOP.md sec 5): the
-- platform flags - the honest-off kill-switch lives here. ONE flag name in
-- v1 ('agent-proposals-paused'): set once, tested, never needed so far.
-- Mark-never-delete (the CF-S86 X-button precedent): clearing flips active
-- to 0 and stamps cleared_at, the row stays (the flag's own history). NOT a
-- spine table (the CF-S22 append-only triggers guard receipts/transitions/
-- milestones; a platform flag is platform state, set through the admin door
-- only - the CF-S15 gate, never by an agent token).
CREATE TABLE IF NOT EXISTS platform_flags (
  id         TEXT PRIMARY KEY,            -- pfl_ + uuid (newId)
  name       TEXT NOT NULL UNIQUE,        -- the flag name (v1: 'agent-proposals-paused' only)
  active     INTEGER NOT NULL DEFAULT 0,  -- 1 = the flag stands; 0 = cleared (the row stays)
  set_by     TEXT NOT NULL,               -- the admin identity that set it (requireAdmin law)
  set_at     TEXT NOT NULL,               -- ISO-8601 UTC
  note       TEXT,                        -- why (the honest-off is never silent)
  cleared_at TEXT                         -- NULL while active; stamped when cleared (the row stays)
);

-- B6 fix (site inspection 2026-12-27): the CF-S68 money lane (lib/creator-finance.ts
-- financeFor, lines 88-94 + 146-148) queries these two tables, but they were
-- created ONLY as a side effect of importing lib/gateway.ts (its module-load
-- db.exec, lines 33-57). A route that never imports the gateway - the finance
-- route - found NO tables and 500'd for EVERY owner. Repro (sandbox DB, read-
-- only): sqlite3.OperationalError: no such table: gateway_metering.
-- Canonical home: schema.sql - db.ts execs it on every init (line 20), so the
-- tables land on the next server start regardless of the import graph. DDL is
-- VERBATIM from lib/gateway.ts (the write-path owner keeps its own CREATEs;
-- IF NOT EXISTS makes the overlap idempotent - the orgs precedent).
CREATE TABLE IF NOT EXISTS gateway_scoped_keys (
  id            TEXT PRIMARY KEY,             -- gsk_ + uuid (newId)
  project_id    TEXT,                         -- owning project (NULL = platform key)
  key_hash      TEXT NOT NULL UNIQUE,         -- sha256 hex of the plaintext - NEVER the plaintext
  models        TEXT NOT NULL DEFAULT '[]',   -- JSON array: the model allowlist this key may route
  label         TEXT,
  created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS gateway_metering (
  id            TEXT PRIMARY KEY,             -- gwm_ + uuid
  key_id        TEXT NOT NULL,                -- the scoped key used (gsk_)
  model         TEXT NOT NULL,
  provider      TEXT NOT NULL,
  tokens_in     INTEGER NOT NULL,
  tokens_out    INTEGER NOT NULL,
  rate_input_usd_per_mtok REAL,               -- the MIRROR stamp (sec 3.1): NULL = no mirrored rate (honest)
  rate_output_usd_per_mtok REAL,
  rate_captured_at TEXT,                      -- capture date of the published rate
  cost_usd      REAL,                         -- mirror-mathed cost; NULL = unmirrored model
  bucket        TEXT NOT NULL,                -- planning | execution (CF-S65 buckets, native tags from here)
  milestone_id  TEXT,
  prev_hash     TEXT,                         -- the append-only chain (tamper-evident like receipts)
  row_hash      TEXT NOT NULL,                -- sha256 over the row (incl. prev_hash)
  created_at    TEXT NOT NULL
);
