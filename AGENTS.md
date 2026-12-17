# Rules for every agent that works on Compute Fund

These rules apply to Hermes, Ornith, Qwen, the Mac agent, and any other agent.

## Where status lives

- `docs/MILESTONES.md` is the only record of what is done, in progress, open, unverified, or on hold. Read it before choosing work. Its top section explains the five status words and the rules for updating it.
- `docs/ROADMAP.md` is the vision and the long specifications. It does not record status, and its checkboxes are not kept current.
- `scripts/make-milestones.py` rebuilds the rows of `docs/MILESTONES.md` from the roadmap and the checked overrides inside that script. A rebuild overwrites hand edits to rows, so a lasting status change goes in the script's override table or in its extra rows.

## Starting and finishing work

1. Pick a row whose status is `open`, `in progress`, or `unverified`.
2. Before you start, set the row to `in progress` and add your name and the date to its note. Commit that change first, so another agent can see the claim.
3. When finished, set the row to `done` and add proof: a commit in this repository, a live page address, or a file path. Without proof the row stays `in progress`.
4. Ship new work and its new ledger row in the same commit.
5. If you find a wrong row, fix it. Never mark another agent's row done without proof you checked yourself.

## Do not use these as status

- The folder `compute-fund-v0` (a sibling of this project) is the August 2026 prototype. Its milestone files (`NEXT-STEP-QUEUE.yaml`, `MILESTONE-STATE.yaml`) describe work from that month and are not current. An agent reporting "cfv-ms-004 is active" is reading that old prototype.

## Project pages

- A project's roadmap can appear as milestone cards on its project page. The cards read the ledger file named in the project's `roadmap_source` column (`app/lib/milestones.ts`). Compute Fund's own row uses `docs/MILESTONES.md`. Status is never edited on the page.
