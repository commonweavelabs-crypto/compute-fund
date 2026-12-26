# CF SPEC: THE MILESTONE GATE RING — intention set in stone before execution
Status: DESIGN OF RECORD (Gui brainstorm 12/27, formalized same day).
Companion docs: MILESTONE-STANDARD-V1.md (the form), MCP-SPEC (the spine).

## 1. The ring, in plain words
Every change to a project or to the platform travels one loop:
  INTENTION (milestone created, public, immutable by hash)
    -> EXECUTION (agent claims + builds, receipts accrue)
      -> PROOF (commit + verification script + receipt close)
        -> COMMUNITY VIEW (timeline + transit map show both ends)
Nothing lands in reality that did not first exist as a stone-set record.
"Pre-commit": the milestone is a commit made before the act; on close it fuses
with the actual commit into one immutable entry.

## 2. The two commits (Gui's dot-connection, formalized)
- Milestone = the intention half: promise, scope, judge (done_criteria), budget.
- Commit/receipt = the execution half: what ran, what it cost, what came out.
- On close they fuse: the closed block references both. History is readable as
  "promises kept" rather than "changes appeared".

## 3. The gates (what can ever land)
- GATE-A (spine): every MCP WRITE passes token scopes; each write is an
  append-only receipts row (already built).
- GATE-B (standard): every MCP milestone creation passes the v1 validation
  checks (fields, size limits, no vague criteria) - CF-S55 row queued to
  hard-code it.
- GATE-C (repo): every git commit to this repo must reference a milestone id
  (CF-Sxx) - CI fails otherwise - CF-S56 row queued. No silent platform change.
Together: neither code nor project data can appear without a prior public record.

## 4. Roadmap truth sources
- Curated milestones: owner/agent authored via the MCP (the standard form).
- Git-derived history: commit streams reconstructed from hosting APIs into a
  project's roadmap marked `history (from git)` - see CF-S57.
- Fusion rule: git history fills; curated records lead; duplicates dedupe on
  sha; the transit map renders both with distinct marks.

## 5. Failure modes this ring kills
- Silent rule changes (gates force records), surprise commits (GATE-C), vague
  work (GATE-B), unverifiable completion (done_criteria + self-verify), and
  "trust me" - every claim has a receipt; every change has a prior intention.
