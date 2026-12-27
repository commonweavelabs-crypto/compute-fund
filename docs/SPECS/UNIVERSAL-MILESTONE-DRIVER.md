# CF SPEC: UNIVERSAL MILESTONE DRIVER — v1 (brainstorm turned blueprint)
Status: BLUEPRINT v1 (Gui order 12/27). Companion: MILESTONE-GATE-RING.md,
MILESTONE-STANDARD-V1.md, BROWSER-FORK-WORKBENCH.md.
Owner: the platform. Any agent, any model, any machine.

## 1. The physics nobody tells you (why 300-hour videos seem magic)
A single LLM turn is ALWAYS bounded - by context, by cost, by the session.
"Opus worked 3 days straight" is never one turn: it is an OUTER LOOP chaining
hundreds of turns. Every agent-runner on the market (Claude Code, agent SDKs,
background agents) is exactly that outer loop. So the answer to "is it the
model?" is: NO. It has nothing to do with model size or capability. It is
turn exhaustion, and it is solved ORCHESTRATION-wise, once, for everyone.
Quinn is not worse than Opus at this - a 3B-active MoE chains turns just as
well when the chain exists. v7 IS our chain. The videos just never show the
chain, only the result.

## 2. What our v7 already is
The local instantiation of the driver: commit -> post-commit hook -> bridge ->
next row. It works on one profile in one repo. The platform question is: can
the same loop be offered to EVERY creator's agent? Yes - because execution
happens on THEIR machine; our side only records.

## 3. The universal driver (platform-side) = a LOOP SPEC over our MCP
The loop, model-agnostic, runner-agnostic; the creator plugs ANY agent
(Claude Code, a local Qwen, Opus) into it:
  1. READ: GET /mcp roadmap -> open milestones for claim (standard form).
  2. CLAIM: MCP claim verb -> receipt (they own the station).
  3. EXECUTE: their agent works their local checkout (their tools).
  4. PROOF: run their done_criteria self-check (the standard mandates self-verify).
  5. COMMIT: push to their fork.
  6. CLOSE: MCP close verb + proof refs -> card flips, receipt hashed.
  7. NEXT: loop resumes at 1. Turn exhaustion is absorbed by the loop.
The only platform-side additions needed:
  - a driver PROFILE (config: poll cadence, claim filters, gating: rows)
  - the loop runner itself: three flavors, smallest first:
      a) a ~50-line Python/bash reference driver we ship (pull-based; works
         with ANY agent CLI the creator points it to - including Hermes)
      b) a GitHub Action wrapper (runs in CI for people with no local box)
      c) an MCP "next()" verb that returns the next claimable row for smart
         agents that self-loop - the 300-hour models just need one verb.
  - docs page: creator onboarding, exactly like MCP connect is today.

## 4. What we deliberately do NOT need
- No watchdog-for-others: the driver lives on THEIR machine; our spine only
  records. Their failure modes are theirs; our receipts never lie.
- No model gate: the loop works for Opus and for local 3B. The standard's
  done_criteria + self-verify keep quality honest regardless of model.
- No central orchestration service to babysit: the receipts spine + the loop
  spec are the product.

## 5. Why this matters to the thesis
This is the platform's real product surface for builders: "point your agent at
your roadmap; we handle the record-keeping, proof, and funding." The 300-hour
claim becomes an ordinary feature: chained turns over an immutable chain.
Milestones = blocks. The driver = the miner. Everyone runs their own miner.

## 6. Build order (proposed rows)
- CF-S60: reference driver script (50 lines, agent-agnostic, ships in docs/)
- CF-S61: GitHub-Action wrapper (driver-as-CI for the fork workbench flow)
- CF-S62: MCP next() verb + driver docs page (onboarding)
- CF-S63: creator driver profile (claims filters, gating rows, cadence)
Sequenced AFTER the current wave + validation gate (CF-S55/56).


## 7. CLARIFICATION (Gui Q&A 12/27): the platform IS the ledger, NOT the harness
- A harness = tools + loop + rules around an LLM (Hermes, Claude Code, our driver). The LLM
  only thinks; the harness organizes. An agent CLI IS a harness.
- Compute Fund does not need to BE a harness. It is the RECORD LAYER: standard form,
  claims, receipts, hashes. Harnesses CALL it via MCP verbs (read/claim/close/next).
- Who drives execution? ALWAYS the creator's own harness+model on their machine:
  (a) harness mode: their Claude Code / Hermes / Cursor - the milestone system is
      just verbs they call between turns (our case today);
  (b) driver-hosted mode: makers with no harness run our reference driver (CF-S60),
      a minimal 50-line harness, pointed at ANY model provider (OpenAI, Anthropic,
      ollama local, etc.) - the provider choice is theirs; the loop is ours.
- 'Select 30 milestones and hit submit': submit = claims recorded in the spine on OUR
  side; execution streams from THEIR machine's commits (CF-S57 translator) - and the
  funding/budget gates apply at claim time (CF-S26 money lane).
- Harness-internal settings (max_turns etc.) are each harness's own affair; the
  platform never enforces them. Our hooks are a LOCAL convenience, not platform law:
  the platform law is the standard (done_criteria + self-verify + receipts).
- So: LLM alone = cannot (no tools, no loop). Harness + any model = works.
  Hybrid always: harness drives, model thinks, platform records + pays.

## 3b. Driver-as-CI (CF-S61, deployed 2026-12-28)
For makers without a local box: the reference driver is wrapped as a scheduled
GitHub Action - .github/workflows/milestone-driver.yml driving one honest cycle
of scripts/milestone-driver.sh per run. Deployed law:
  - cadence = cron ("17 */3 * * *"); CF_POLL_SECONDS=0 = ONE cycle per
    invocation, the cron is the only timer;
  - skip-gated: the driver's next() selection drops '[gated]' titles itself -
    the workflow adds NO second selector (one translation law);
  - honest-empty: empty claimable set -> "[driver] nothing claimable now" and
    exit 0 - a green run with an honest line, never a red failure;
  - credentials env-only: the agent command rides the CF_AGENT_CMD repository
    secret; if the secret is absent the wrapper stands down BEFORE the loop
    (exit 0 + the printed reason) - skipped, never failed, never logged;
  - interpreter-agnostic: the driver's python step reads CF_PYTHON (CI sets
    `python3`; the local default remains the resident Windows interpreter);
  - content access: contents:write - the driver commits close-proof artifacts
    inside CF_REPO_DIR under its usual rules.
Companion row: CF-S61 (the ledger is the status source).
