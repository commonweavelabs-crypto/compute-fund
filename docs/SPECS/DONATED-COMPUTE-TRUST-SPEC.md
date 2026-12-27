# DONATED-COMPUTE TRUST SPEC (CF-S72 — the decision that unblocks CF-S25)

Status: SPEC + DECISIONS OF RECORD, written 2026-12-27 by Quinn (agent pool) on the
WAVE-3 coordinator directive. Gui ratification closes gate 3/5
(docs/SPECS/GATE-DECISIONS-LOG.md) - the one-at-a-time law: this spec lands the
decision; the ratification session is Gui's act, not the spec's.

Sources of record (nothing here invents a law; every rule cites its origin):
- GATE-DECISIONS-LOG.md gate 3/5 - Gui's recorded position (admission, rewards,
  model/hardware gates, privacy thesis, taxonomy, perks pointer).
- FUND-ACCOUNTING-AND-DONATED-COMPUTE-SPEC.md PART 3 - the CF-S25 mechanism sketch
  (runner, meter, reward, safety laws, placement).
- The CF-S72 ledger row (wave-3 queue): the four deliverables named verbatim.
- docs/ops/QWEN4-LOCAL-BENCHMARK.md - OUR OWN measured numbers on donated-class
  hardware (the benchmark floor is grounded in real measurements, never vibes).
- Existing shipped rails: the gateway allowlist (CFQ field 4 = `method`,
  app/lib/cfq.ts + app/app/api/gateway/key/route.ts), the append-only receipts
  spine (CF-S22 adversarial pass), agent tokens (CF-S13, mark-never-delete),
  flags-as-negative-signals (CF-S28), the admin console (CF-S15).

## 0. WHAT THIS SPEC DECIDES (the decision list)

Eight decisions, each with its rationale. These are the answers gate 3/5 waits on.

1. ADMISSION GATE = registered, vetted account (email + GitHub-style identity).
   NOT invitation-only. Invites are an organic-growth tool, never a lock.
   (Gate log: Gui's position recorded verbatim.)
2. MODEL GATE = an approved-models list only (official tier + starred tier,
   section 2). The project-level CFQ allowlist stays exactly as shipped; the
   approved list is the PLATFORM CEILING under it (section 2.4).
3. HARDWARE GATE = serve-time tokens/s capability benchmark at claim, metered by
   infrastructure. Floor DECIDED: 10 honest tok/s steady for pool admission;
   25 tok/s steady for premium tier; 50 tok/s recorded as the fast-lane
   benchmark, NOT an admission gate (section 3 - the research that finalizes
   the numbers Gui asked for).
4. PRIVACY LAW = nodes process, they do not store. Node-visible data is public
   by law; secrets never ride a milestone (section 4).
5. TAXONOMY = six named malicious-behavior classes, each with its detection
   rail (section 5).
6. LIFECYCLE = flag -> review -> ban-with-appeal, reputation as the economic
   lock (section 6).
7. REWARDS = platform credits, voting weights, perks - NEVER cash. No legal-
   tender positioning; same append-only ledger spine as cash receipts, honestly
   labeled (CF-S74 owns the accounting) (section 7).
8. PLACEMENT = CF-S25 builds AFTER this spec + the CF-S64 metering core; the
   R2/R3 prerequisite from PART 3 stands (section 8).

## 1. THE POOL (what donated compute is)

A community member points their computer at the platform to run milestones of
projects they love. That compute counts as patronage - real work contributed -
and earns what a cash patron earns (trust weight, stones, standing), while the
receiving creator gets the compute spent as credits-in-kind stamped on the
receipts. (PART 3, verbatim scope.) The trust layer in this spec is what makes
that open door safe to open: an open pool is only as good as its gates, its
taxonomy and its lifecycle.

## 2. APPROVED-MODELS LIST (the model gate)

### 2.1 The list (initial, from the gate-3 brainstorm)

OFFICIAL TIER - official weights, permissive license, publisher checksum:
- qwen4-family (the floor model - qwen4-class MoE and below)
- kimi-k3
- glm-5
- deepseek (official releases only)
- devstral
- llama-3.3
- qwen3-vl (vision variant - vision work products stay receipted the same)

STARRED TIER - added by coordinator proposal + Gui approval, each with a
recorded rationale (why it is exceptional, what it serves). The starred set is
the premium tier's candidate pool (section 3.3). Empty at writing; the first
additions are a Gui ratification item (section 9).

### 2.2 Admission rules for any model (official or starred)

- OFFICIAL WEIGHTS ONLY: the model ships from its publisher's own release.
  Quantized packs are allowed ONLY when built from official weights by a known
  packer with a published checksum (the unsloth/Basalt precedent - our own
  benchmark doc verified every SHA-256 against the publisher; that practice is
  the law here too: checksum-verify at node admission, record the hash on the
  node's identity receipt).
- PERMISSIVE LICENSE required (Apache-2.0 / MIT class). Copyleft licenses are
  recorded but not admitted for serving - the pool runs work products for
  creators, and license hygiene is not the platform's fight to lose.
- UNCENSORED / ABLITERATED VARIANTS ARE REFUSED BY NAME (our own benchmark
  doc's precedent: 'Uncensored variants were not downloaded or used' - the
  platform's content policy stands on donated compute too).
- Each approved model carries a MINIMUM HARDWARE PROFILE (VRAM/RAM/engine
  notes) so creators know what a node must have, and the benchmark tier
  (section 3) so the floor is model-relative, not guessed.

### 2.3 Governance (who changes the list)

Addition/removal = coordinator proposal + Gui approval (the one-at-a-time
law), receipt-stamped on the admin spine (admin actions are receipted - the
CF-S15 law). Removal of a model from the list does not retroactively invalidate
closed milestones; it stops new claims on it.

### 2.4 Relationship to the shipped gateway allowlist (no second law)

The CFQ `method` field is ALREADY the project-level model allowlist (gateway
key issue + 403 off-list at the chat route - shipped, CF-S13 wave). The
approved-models list is the PLATFORM CEILING under it: a donated node may only
SERVE models on the approved list, and the project's `method` stays a subset
of whatever the node serves. Both gates apply; neither replaces the other. The
build is a subset-check at job dispatch (CF-S25 step), not a new enforcement
surface.

## 3. NODE CAPABILITY BENCHMARK (the hardware gate)

### 3.1 The measurement law

- SERVE-TIME TOKENS/S, INFRASTRUCTURE-METERED. The donor node runs a standard
  benchmark prompt through the platform gateway; the gateway meter measures
  tokens out per wall second (the CF-S64 metering core is the instrument -
  'funding releases on receipts, never on usage' applies with full force:
  a node never self-reports its own speed). Same double-stamp law as money
  receipts: donor-node meter + platform verifier (PART 3).
- Benchmark at CLAIM time: a node/admission is benchmarked before its first
  paid job; re-benchmarked (a) quarterly - paired with the rates re-sync
  (gate 1 cadence), (b) after an engine or hardware change the node declares,
  (c) on any fraud flag (section 5.3).

### 3.2 The floor - DECIDED (this is the research Gui asked to finalize)

Gui floated 50 tok/s; the coordinator's recorded estimate was ~10-15 honest
tok/s steady. Our own measured numbers settle it (docs/ops/QWEN4-LOCAL-BENCHMARK.md,
2026-12-17, RTX 5070 Ti 16GB - donated-class hardware, not a server farm):
- 35B-class MoE (qwen4-35B-A3B), untuned llama.cpp Q4_K_XL route: 29-33 tok/s.
- Same model on a fast engine pack (Basalt NVFP4): 177-269 tok/s.
- A 7-9B-class model on a modest GPU: comfortably above 50 tok/s; on CPU
  offload, tens of tok/s.

DECISION - three numbers, three jobs:
- ADMISSION FLOOR = 10 honest tok/s steady on an approved model. A node below
  the floor is not admitted to the pool at all. Rationale: the floor is about
  honest serving, not prestige - it admits modest-GPU 7-9B boxes and CPU-
  offload 30B+ MoE boxes alike, and it is the number a donated PC can actually
  hit without tuning. 10 is the bottom of the coordinator's 10-15 estimate;
  15 is recorded as the comfortable tier, not a gate.
- PREMIUM TIER = 25 tok/s steady. Above the floor, nodes at 25+ tok/s qualify
  for premium-model access in the execution bucket (the CF-S67 trust-score
  tiers ride here: premium = earned by verified capacity + verified receipts
  history, never bought). Rationale: 25 sits between the two measured routes -
  an untuned Q4 route on a 16GB card hits it (29-33 measured); a donated box
  that can hold that steady is genuinely useful for 30B+ class work.
- FAST-LANE BENCHMARK = 50 tok/s. Gui's number, RECORDED, not an admission
  gate: it is the mark a fast-engine pack on 16GB-class hardware hits (177-269
  measured). Nodes at the fast lane get priority in job dispatch (first pick
  on queued jobs), never exclusion of slower nodes - the pool needs every
  honest node.

### 3.3 Benchmark fingerprinting (the anti-fraud instrument)

The benchmark is not just a speed number - it is a fingerprint:
- The benchmark outputs are hashed and spot-checked (the P2-09 failure-
  analysis precedent: quality checks read by a person / scripted checks), so
  'claims qwen4, serves a small substitute' is caught at claim, not after
  paid work. (Gate log: 'model-quality fraud caught by benchmark
  fingerprinting at claim + double-run receipt verification' - the law, verbatim.)
- DOUBLE-RUN VERIFICATION: a sampled share of benchmark runs is re-run and
  compared (same fingerprint class, same speed band); divergence flags.
- Speed-band honesty: a node reporting 180 tok/s on a config the measured
  table says cannot hold it is a flag, not a win - the fingerprint checks
  the number against the hardware profile.

## 4. PRIVACY LAW (the verified thesis)

- NODES PROCESS, THEY DO NOT STORE. Sessions/memories live on the agent side;
  a donated node holds nothing after the run. (Gate log: 'VERIFIED CORRECT' -
  the thesis was checked before it became law.)
- NODE-VISIBLE DATA IS PUBLIC BY LAW: milestone text + pushed code is what a
  node sees, and that class of data is public anyway. The law removes any
  privacy argument for secrecy around it - and removes any excuse for a node
  to keep it.
- NO SECRETS IN MILESTONES: deny-laws + verified pre-claim (the gate log's
  named caveats). A milestone that would leak credentials is refused before
  claim, not sanitized after.
- DONOR-BOX ISOLATION (PART 3 safety law, carried): donor boxes NEVER hold
  platform keys or creator envs; the runner pulls jobs ONLY from opted-in
  projects; secret isolation is mandatory.

## 5. MALICIOUS-BEHAVIOR TAXONOMY (six named classes)

The gate log names the classes; each gets its detection rail here. The rail is
the point - a taxonomy without a detector is a poem.

### 5.1 Receipt forgery
Fake receipts (minted spend, phantom runs). DETECTION: receipts are
infrastructure-generated and append-only (CF-S22 adversarial pass shipped:
forgery attempts must 4XX or be structurally impossible; DB-level triggers on
the spine); the double-stamp law (donor meter + platform verifier) means a
forged receipt has no matching meter row - the verifier side catches it by
construction. COUNTER: structurally impossible at the spine; attempts are
logged and flagged (section 6).

### 5.2 Milestone-content tampering
Editing closed milestones, rewriting history. DETECTION: the transitions spine
is INSERT-ONLY (CF-S13/CF-S22); current state = latest transition by rowid;
there is no edit path. A tamper attempt is a structural impossibility at the
DB level; anything that looks like history rewriting is flagged by the
rowid-sequence check (CF-S34 runtime stamps read the same spine).

### 5.3 Model-quality fraud
Claiming an approved model, serving something weaker (or serving nothing -
proxying to a free tier). DETECTION: benchmark fingerprinting at claim
(section 3.3) + double-run receipt verification + spot quality checks on
sampled work products. COUNTER: flag -> re-benchmark -> premium-tier revocation
-> pool ban on the second strike (section 6 ladder).

### 5.4 Claim squatting
Holding claims without working them (starving real nodes/creators). DETECTION:
the claim law (CF-S13: one active token per project+agent, ownership gates) +
idle-claim release: a claim past its declared window with no receipt activity
returns to the pool automatically (the PART 3 'flaky donor nodes re-queue'
semantics, extended to idle squatters). History is receipted, so squatting is
visible forever.

### 5.5 Credit farming
Gaming the reward loop (self-dealing, sybil nodes, wash runs). DETECTION:
one account = one node identity at admission (section 1 - email + GitHub
identity; sybil nodes need sybil identities, which the admission gate costs
real effort to mint); per-node metering + rate caps (the hourly-cap precedent
rides); cross-receipt correlation (a node that only ever serves its own
account's milestones is flagged - the receipts spine makes this visible by
construction). COUNTER: the economic lock - rewards are reputation-weighted
(section 7), so farming burns the very standing it tried to farm. Expected
value of farming is negative by design.

### 5.6 Exfil attempts
Using a milestone job to extract data (prompt-injection payloads aimed at the
runner, requests for platform keys, attempts to read donor-side files).
DETECTION + COUNTER: the privacy law (section 4) makes the attack surface
empty - node-visible data is public by law, nothing secret rides a milestone,
donor boxes hold no keys; the runner sandbox (PART 3: container/isolation
MANDATORY - 'the platform never runs creator code on donor PCs raw') contains
what does run; the runner pulls jobs ONLY (opt-in allowlist) and makes no
arbitrary outbound calls carrying milestone context. Any attempt is a flag
(class named in the report), never a silent failure.

## 6. FLAG -> REVIEW -> BAN-WITH-APPEAL (the lifecycle)

### 6.1 FLAG
Two sources, both receipted:
- HUMAN FLAGS: any user/owner flags with a REASON REQUIRED (the CF-S28 law,
  verbatim: 'reason required; owners cancel, flags only signal' - a flag is a
  negative signal, never a punishment by itself).
- AUTOMATIC FLAGS: the detection rails of section 5 (benchmark miss,
  fingerprint divergence, forgery attempt logged, idle-claim expiry,
  correlation flag). Each auto-flag names its class from the taxonomy.

### 6.2 REVIEW
Coordinator review through the admin console (the CF-S15 surface + the reports
inbox pattern). Review reads the APPEND-ONLY spine only - receipts,
transitions, flags, fingerprints - and never edits it (the review itself is
receipted: admin actions are receipted, CF-S15 law). Every review outcome
carries the evidence rows it read (the receipt-quote pattern).

### 6.3 THE LADDER (proportional, receipted)
1. WARNING - first minor offense; the record names it; reputation untouched.
2. WEIGHT/REPUTATION REDUCTION - repeated or medium offenses; standing drops
   on the trust ladder (the economic lock bites here: standing is the
   currency of the pool).
3. PREMIUM-SUSPENSION - the node loses premium-tier access (back to admission
   floor only).
4. POOL BAN - agent tokens revoked (MARK, NEVER DELETE - the CF-S13 law), node
   identity suspended, all standing frozen.

### 6.4 APPEAL (the 'with-appeal' half, mandatory)
- One appeal per action, addressed to Gui (the one-at-a-time law: bans are
  human decisions, never pure automation - the ladder above may PROPOSE, Gui
  DISPOSES on the top rung).
- The appeal re-reads the SAME append-only evidence; no new facts are invented
  in review, in either direction.
- Appeal outcomes: upheld / reversed / reduced (each step receipted). A
  reversed ban unfreezes standing as of the ban date minus the served time -
  time served counts, honestly.

### 6.5 THE ECONOMIC LOCK (why this is loss-aversion, not policing)
Reputation (weights, perks, premium access) IS the lock: a long history on the
pool is worth more than any single theft (gate log, verbatim). A node that
steals once destroys standing it spent real work building - the pool does not
need to catch everything, because the honest majority will not risk the
ledger of their own history. This is the design answer to 'what if a bad actor
slips through': they slip through once, and the record keeps score forever.

### 6.6 Takedown law applies
Work products produced on donated compute are covered by the platform takedown
law (PART 3, verbatim: 'the takedown law applies to work products too').

## 7. REWARDS (never cash)

- COMPUTE CREDITS, WEIGHTS, PERKS - NOT CASH. No legal-tender positioning.
  Same append-only ledger spine as cash receipts, HONESTLY LABELED (the
  CF-S74 reward-accounting spec owns the accounting; the positioning law is
  here: credits are platform currency, not money, and never presented as a
  market promise - the no-returns law holds on donated compute exactly as on
  cash).
- PARITY LAW (PART 3 recommendation, adopted with its review clause): stones
  weight counts compute-hours like dollars - 1 compute-credit-hour = 1 donated
  credit-hour against the trust ladder's thresholds - REVIEWED AFTER A PILOT
  (section 9 sets the pilot).
- COMPUTE PATRONAGE NEVER AUTO-PURCHASES TRUST (PART 3 pushback, adopted
  verbatim): it is patronage-in-kind for the trust ladder's same thresholds.
- PERKS: the CF-S73 research lane (Kickstarter/Patreon/Ko-fi/IndieGoGo survey)
  owns perk design; this spec fixes only the non-cash positioning.

## 8. RUNNER SAFETY LAWS + PLACEMENT (what CF-S25 builds, in order)

Carried from PART 3 (the mechanism sketch stands; this spec decides the gates):
- THE RUNNER: sandboxed agent runtime on the donor's machine; container/
  isolation MANDATORY; pulls jobs ONLY from projects the donor opted into.
- THE METER: the same gateway metering runs on the donor node; outputs are
  tokens out (work products) + wall-watt hours; both convert to compute-
  credits at the node's cost profile; receipts generated by INFRASTRUCTURE on
  both sides (donor meter + platform verifier) - the double-stamp law.
- TASK TIMEOUTS + RE-QUEUE semantics for flaky nodes; idle-claim release for
  squatters (section 5.4).
- SECRET ISOLATION: donor boxes never hold platform keys or creator envs.

BUILD ORDER (unblocked by this spec, gated by the rails that must exist first):
1. CF-S64 GATEWAY BROKER CORE - the metering instrument (scoped keys ->
   gateway -> provider adapters; append-only metering ledger). Everything in
   sections 3/5/7 measures through it. FIRST.
2. CF-S25 EPIC STEPS - pool admission (section 1), approved-models ceiling
   (section 2), benchmark at claim (section 3), runner + job queue (section 8),
   reward accounting (rides CF-S74). AFTER CF-S64.
3. The PART 3 prerequisite stands: R2 (GitHub ingest) + R3 (artifact
   connectors) are the work-product rails donated compute produces INTO.
   CF-S25 steps that produce work products ride after them.

## 9. OPEN ITEMS FOR GUI (the ratification agenda)

1. RATIFY this spec -> gate 3/5 closes (GATE-DECISIONS-LOG.md: 'FINAL DECISION
   WAITING ON: CF-S72 trust spec landing').
2. APPROVE the floor numbers (10 admission / 25 premium / 50 fast-lane
   recorded) - section 3.2 is the research that finalizes Gui's floated 50.
3. FIRST STARRED-TIER ADDITIONS (section 2.1) - coordinator proposes, Gui
   approves, rationale recorded.
4. SET THE PILOT REVIEW POINT (section 7): after the pilot's N compute-hours,
   the parity law (1 compute-credit-hour = 1 donated credit-hour) is reviewed
   against real receipt data - the recommendation stands, the review is real.

## 10. WHAT THIS SPEC DOES NOT DECIDE (honest boundaries)

- Pricing/rates: CF-S64 + gate 1 (mirror provider published rates - decided
  elsewhere, referenced not re-decided here).
- Crypto rails: gate 2 (NOWPayments hosted first - decided elsewhere).
- Perk mechanics: CF-S73 research lane (this spec fixes only non-cash).
- Reward accounting internals: CF-S74 (this spec fixes the positioning law).
- The CF-S25 epic's internal step design: this spec decides the GATES; the
  epic's build steps get their own row records when claimed.