# CF SPEC: BROWSER FORK WORKBENCH (clean-room design from behavior observation)
Status: v1 (Gui order 12/27). Inspired by ppu.toys fork-and-play UX; ZERO code
copied (their app bundle is proprietary; observed behavior only - MIT notices in
their bundle belong to embedded React).
## The flow (ours, on our spine)
1. PICK: any resident project (1,300+).
2. FORK: GitHub OAuth -> fork the project's repo in one click.
3. EDIT: browser editor opens (GitHub editor URL or embedded Monaco in-app).
4. CLAIM: the commit bar lists the project's claimable roadmap milestones;
   claiming one = MCP receipt (CF-S13 claims law).
5. BUILD: commits stream into the roadmap via the CF-S57 git translator
   (marked history-from-git), so the work is public WHILE building.
6. RETURN: open PR = receipted 'return' event; owner review flow.
What ppu.toys has that we add: milestone claims, budgets, receipts, funding,
and the PR-return record. What we borrow: the FEELING - fork-and-work, no setup.
## Prereqs: CF-S57 (commit ingest), CF-S46 (owner credential), CF-S13 (claims).
