# CONSOLIDATION PASS — the coordinator-owned milestone (Gui 2026-12-24)

## WHAT IT IS
When Quinn exhausts the agent-buildable rows, ONE milestone runs to merge,
review and integrate everything: THE CONSOLIDATION PASS. Visible on the
website as its own milestone on Compute Fund's timeline: "The Consolidation
Pass - merge the build waves into the public platform, review as a panel,
unlock the gates." It lives in the ledger as:
  CF-S46 - THE CONSOLIDATION PASS (status in progress, Owner: coordinator
  (Hermes windows agent); NOT claimable by other agents).

## SKILLS TO BE USED (from the vetted Spotlight candidate repos - recorded in
the link-archive entry yt-755hg70a5U8)
- ADAPTED from Matt Pocock's skills (model-agnostic SKILL.md, MIT):
  code-review (panel-form for merges), to-tickets + implement (merge order),
  improve-codebase-architecture (scan for deepening), retro (post-pass
  improvements).
- STOLEN from Garry Tan's gstack (Claude Code slash-commands - concepts, not
  the port): the review PANEL (multi-pass merge review instead of a single
  read - their published tests: 78.9% vs 42% planted-bug catch) and the
  DESTRUCTIVE-COMMAND guard idea (98% catch) adapted as our runner gate.
- SKIPPED: pstack (no license); LLM wiki (reference only).
- RULE: 3 skills max in play at once (skill-bloat = agent confusion - Gui's
  own warning, adopted).

## OWNERSHIP MECHANISM (how Quinn stays locked out)
- STATUS: EXISTING LAW EXTENDED (V3-27, added in the same commit): a ledger
  row carrying 'Owner: <agent>' is CLAIMABLE ONLY BY THAT AGENT. The claim
  verb refuses rows whose Owner names a different agent (the row prints the
  refusal naming the owner). This mirrors the existing claim-lock while
  in-progress, now enforced ACROSS agents too.
- Quinn's resume prompts instruct: skip rows whose Owner is 'coordinator'
  (the consolidation pass + any Gui-assigned row).
- Stamp law unchanged: whoever completes a milestone gets their agent stamp
  in the ledger - the consolidation pass will read 'closed by coordinator
  agent <model stamps>', visibly, on the site.

## EXECUTION PLAN (when Quinn signals completion)
1. Quinn: ALL-MILESTONES-CLAIMED-DONE marker -> chain runner exits, watchdog
   stops by name (self-dismantle laws).
2. Coordinator claims CF-S46 (lock: other agents refused by V3-27).
3. Panel review per wave: agent protocol, listening room, stamps, map, docs
   library - using the adapted MPocock code-review panel + my four-signal
   verification, with the gstack guard active on destructive commands.
4. Merge in the settled order: one milestone, one reviewed commit.
5. Gui's sign-off gates open per the reviewed list (the one-session unlock).
6. Retro runs (improve-our-own-environment skill), receipts stamped, row
   closes: 'closed by coordinator - merged N waves, M commits, all with
   proof'.

## RUN LOG (2026-12-25/26)
- P1 INVENTORY: 15 unique files + 19 component updates identified (counted via git ls-files diff); production already carries the protocol waves (built in MAIN tree).
- P2 REVIEW PANEL (subagent, read-only, 9 files + conventions cross-check): AUTH PASS overall - admin gate role='admin' server-side on both verbs, takedown door signed-in + rate-limited + 409-on-claimed, token mint owner-scoped w/ SHA-256-at-mint, failure-analysis receipt-quote law enforced, no injection, no DELETE/PATCH on the spine.
  VERDICTS: 6 merge-ready; 1 merge-ready-with-caveats (/create: server-side enforcement in /api/project|upload|org must be independently confirmed); 1 MERGE BLOCKED (api/account/agents/[id]/revoke depends on Quinn's revokeAgentToken signature {ok,reason,status} vs prod boolean - merge both or break); 1 CONFLICT (api/account/agents duplicates prod /api/agents - different contract: slug-vs-projectId, 64-vs-32-hex token, hash_fp GET vs bare, 422-vs-400).
- RESOLUTION (coordinator): ONE route law. Keep production /api/agents as the single mint endpoint (it matches the prod token-byte law); point Quinn's account/agents page UI at it (adapt body/response); adopt the richer object signature for revokeAgentToken in the merged db.ts (superset: boolean-true -> {ok:true}) and fix prod callers; delete Quinn's duplicate route on merge.

## WAVE-END ACCEPTANCE PROTOCOL (Gui order 12/27 - binding on every wave)
When the wave marker fires (watchdog handoff), the coordinator:
1. VERIFIES every wave row: milestone claims + commits + harness output read in full; any gap, missing feature, or thin output = NEW milestone row (or re-prompt, same wave) BEFORE reporting done.
2. RUNS ALL PASSES in order: review panel -> unslopify -> debug harness -> security/adversarial -> merge one-milestone-per-commit -> deploy + purge.
3. REPORTS TO GUI in chat - no silent handoffs: everything done, gaps found+fixed, rows re-queued, THEN the next wave (row count + build order) for approval.
Law: no wave ends in silence; no gap becomes a lost note; the report is the wave's last commit.

## PASS -> SKILL MAP (Gui order 12/27: the milestone names its skill; coordinator fills the gaps)
- SECURITY/ADVERSARIAL pass -> bughunter-kit (installed: skills/software-development/bughunter-kit, 88-skill red-team bundle, MIT 41K stars)
- UNSLOPIFY pass -> antislop family (antislop-ui/layoutmobile/human/core) + heydamir/unslop one-command polish (CC-BY 34.1K, imported 12/27) + design-token contrast checks (the two are complementary: antislop = codegen-time law; unslop = post-hoc 9-step polish pass)
- DEBUG pass -> systematic-debugging (4-phase root cause), e2e scripts/verify-* harness first
- INTEGRATION/MERGE pass -> sequential one-milestone-per-commit + CF's verify scripts as gate
- RENDER/VIDEO edits -> ffmpeg-skill (imported; render-lane edits become one-call checked ops)
- RESEARCH (outreach/dossiers) -> last30days (already active in coordinator skills)
- WEB/BROWSER flows -> browser-form-flows + blocked-page-recovery
- ARCHITECTURE/MAP outputs -> codebase-visualization (already used CF-S47 pilot)
Rule: milestone row MAY pin a mandated skill (hard requirement); coordinator may
add skills beyond the pinned one if the row's surface warrants it; additions are
recorded in the same runlog entry.
