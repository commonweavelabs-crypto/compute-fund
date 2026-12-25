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
