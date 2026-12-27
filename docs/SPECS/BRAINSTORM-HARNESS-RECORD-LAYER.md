# CF BRAINSTORM ARCHIVE: THE HARNESS, THE RECORD LAYER, AND THE PERSONA PRINCIPLE
Recorded: 2026-12-27 (voice brainstorm session with Gui, formalized same day).
Companion docs: UNIVERSAL-MILESTONE-DRIVER.md (sec 7), MILESTONE-STANDARD-V1.md,
MILESTONE-GATE-RING.md. This doc preserves the REASONING trail verbatim-in-spirit.

## Part 1: The physics of turn exhaustion
- A single LLM turn is always bounded: context, cost, session. Not a Hermes bug,
  not a Quinn defect - a universal property.
- "My AI worked 300 hours" = outer loop chaining hundreds of turns; the loop is
  never shown, only the result.
- Two ceilings: a SOFT one (max_turns, a real per-profile setting - raised for
  Quinn 120->400 on 12/27) and a HARD one (context window - no setting removes it).
- The hook/baton = the honest mechanism across the hard ceiling: summarize,
  commit, continue. The 300-hr claimants use exactly this chained design
  (Claude Code is a CLI designed to be driven this way).

## Part 2: Harness vs record layer (the key distinction)
- Harness = tools + loop + rules around an LLM (Hermes, Claude Code, an agent
  CLI is one). LLM only thinks; harness organizes.
- Compute Fund is NOT a harness and must not become one (no reinventing wheels).
  It is the RECORD LAYER: standard form, claims, receipts, hashes.
- Bare LLM = cannot execute (no tools, no loop). Harness + any model = works.
  Always hybrid: harness drives, model thinks, platform records + pays.
- Harness-internal settings (max_turns etc.) are per-harness; the platform never
  sees them. Local hooks = local convenience, not platform law.

## Part 3: The persona principle (what gets recorded, what surfaces)
- Yes, the harness records everything: Gui's two-year Hermes history sits on his
  machine (state.db messages, cached audio, tool transcripts) - full tape.
- Compute Fund = the HIGHLIGHT REEL, deliberately: the receipt is the finished,
  self-verified output - the persona the creator chooses to stand behind - not
  the tape. Same as GitHub: code is pushed, private thoughts are not.
- This is a product choice, and it is correct: the receipts spine stays
  legible, honest, and public; the working tape stays private on the creator's
  machine. Visibility is the creator's right on both sides.

## Part 4: The provider-compute question (the open design problem)
Question: CF brokers compute (creators get API keys to provider models pointed
at their milestones). How do we prevent them using that compute for anything
else - e.g. 300 hours of chat?
- HONEST BASELINE: if a raw provider API key is in the creator's local .env,
  the key works for ANYTHING. There is no software way to control what a key
  does once it is local. Design must not pretend otherwise.
- THE GATEWAY ANSWER (industry standard: LiteLLM/OpenRouter pattern): CF issues
  its OWN scoped keys, valid only through our gateway:
    1. Creator keys never touch provider endpoints directly; the gateway does.
    2. Gateway enforces: allowed models per claim, per-milestone budget caps
       (credits already in the standard), metering per request.
    3. Driver coupling: payouts/funding release only on self-verified receipts
       tied to claimed milestones - misuse earns nothing.
    4. Anomaly review: usage that outpaces claimed milestones gets surfaced in
       the owner dashboard (transparency instead of secret policing).
- Residual honesty: a creator who insists on burning granted credits on chat
  can, but pays their own way beyond their approved budget, earns no receipts,
  and shows on the dashboard. The economics police it better than a jail.
- Where the providers sit: CF = broker/aggregator (one invoice, many providers),
  NOT a self-hosting lab (Gui: no servers at home serving the world).

## Verdicts (set in stone this session)
1. Platform = record layer + persona principle; tape stays private.
2. Platform = broker of compute via scoped gateway keys; never raw keys.
3. Driver = 50-line reference harness; provider-agnostic.
4. Receipts = highlight reel; funding follows proof, not presence.
