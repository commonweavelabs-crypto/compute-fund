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
