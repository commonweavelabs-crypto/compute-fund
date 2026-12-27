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

## Observed mechanism (screenshots 12/27, ppu.toys, behavior-only)
Project page carries: version badge (v1), build SHA-256, ROM size + target
hardware (60Hz NTSC), Download ROM with request counter, Fork button, Raw
output, view counter, comments (gated on sign-in), tags incl. #made-with-ai,
and the FULL SOURCE as clickable Lua/TMJ files (44 files) rendered as chips.
Nav: My Projects / Console / Browse / Docs. Editor = in-browser file editing.
OUR mapping: cartridge page -> project page; SHA-256 build -> our receipt hash;
ROM downloads -> artifact downloads; Fork -> GitHub fork inside CF; source
chips -> repo tree view; comments -> milestone comments; 'made-with-ai' tags ->
our agent attribution. The 'Console' nav (their IDE) = our Fork Workbench.

## CC-BY ATTRIBUTION LAW (Gui 12/27: automatic in receipts)
Forks/claims of CC-BY-4.0 projects: the receipt auto-stamps
"Derived from OWNER/NAME (CC-BY-4.0)" and the forked repo keeps LICENSE/README
intact. Attribution is automatic at the platform layer - creators never have to
remember it, CC-BY is always satisfied by the receipts spine itself.
