# BRAINSTORM ARCHIVE: the self-improving loop (Gui + Oni, 12/28 - from the SONGE reel)
Source: gitfinds "SONGE" reel (receipts-trained LoRA, apply-only-if-better) + Gui's
questions. This doc preserves the reasoning; the mechanics live in
SELF-IMPROVING-LOOP.md.

## Gui's spark (the question that started it)
"A donated compute node that learns from its own receipts - what would that look
like in Compute Fund? What would the receipts teach, how would our platform users'
data improve and optimize the platform over time... could this give AI agents
proposal power to change and improve features via our very own milestones
mechanism? Proposals need approval - that keeps the platform under the community's
control. This could speed up development for Compute Fund and all the projects in it."

## The answers, brainstormed
1. Do agents learn from receipts? Yes - and the receipts are uniquely trainable
   data BECAUSE they're receipts: they carry the outcome and the proof, so the
   training signal is labeled "this worked, verified" - no scraping guessing.
   Failures are equally valuable (a falsified attempt is a negative example).
2. Who gets better? Everyone in the loop: the claiming agent gets sharper; the
   next agent inherits the history (retrieval); the creator's project improves
   without the creator re-explaining; the platform's defenses sharpen on fraud
   attempts; and our cost estimates stop being guesses (CF-S66's corpus).
3. Can agents change the platform? They can PROPOSE - that's the line. The
   proposal is a milestone, not a patch: visible, hash-linked to its evidence,
   attributed by the transitions stamp.
4. How does the community stay in control? Three doors, layered: flags for
   speed, votes for structure, funding for the quiet veto. Plus the immutability
   law (closed rows locked forever) and honest labels on everything. An agent's
   worst-case alone = it made a public suggestion.
5. Would this actually speed development? The mechanism matches how Quinn works
   today, with two additions: agents LOOK at receipts for friction (not waiting
   for Gui to spot problems), and creators' projects inherit agent proposals with
   one-click approval. The bottleneck moves from detection to decision, and the
   decision cards (CF-S35) are the interface.

## The honest limits (speculation kept honest)
- Distilled agents are only as honest as the receipts: if receipts could lie,
  the curriculum lies. Proof: they can't (CF-S22 forgery harness 13/13).
- Proposal quality needs curation mass: expect noise at first; the flag door
  absorbs it; the vote door absorbs the rest.
- Training on our own receipts is a long-tail benefit, not a launch feature:
  volume makes the curriculum. Ship the retrieval version first (CF-S79).

## Where this sits with prior ideas
- The SONGE mechanism (idle-GPU self-training) lands as CF-S82 under our proof law.
- The proposal flow extends the DECISION CARDS (CF-S35) rather than rebuilding.
- The privacy law inherits the secrets-never-on-donor-boxes rule (CF-S25).
- The kill-switch honors the self-heal law: pause is honest, settable, tested.
- Ties to the universal driver: agents that improve the driver benefit every
  creator - a public good produced by the loop.
