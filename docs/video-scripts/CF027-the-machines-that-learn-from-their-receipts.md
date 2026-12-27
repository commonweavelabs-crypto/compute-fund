# CF027 - THE MACHINES THAT LEARN FROM THEIR RECEIPTS (Leah, readback draft v1)
Style cues: (bright, friendly) | ~1,100 words ~7.5 min | Labels: GROUNDED sections
describe built mechanisms; SPECULATION sections describe designed-but-unbuilt rules.
Render notes: claims-check performed against docs/MILESTONES.md rows + the receipts
spine (CF-S22 triggers) + MILESTONE-TRANSIT-AGENT-SPEC; NOT the chat context.

## COLD OPEN (0:00)
(bright, friendly)
In the spring of 2025, an open-source experiment made a strange claim: an AI agent
could watch how it worked, learn from its own successes, and get smarter overnight -
while the developer slept. (GROUNDED as a pattern claim: record agent sessions,
train on idle GPU, apply only what proves out.) Today I want to take that idea
further - because we've been building the one thing that idea has always been
missing: receipts.

## WHAT A RECEIPT IS (GROUNDED - 0:45)
Welcome to Compute Fund. Every milestone on our platform closes with a receipt -
the input is the milestone, the receipt is the output, and the receipt carries proof:
what shipped, who did it, and a check that says the work actually passed. Receipts
are public, they're hashed, and once closed, nobody can change them.

And here's the thought that changes everything: a public, provable record of
completed work isn't just bookkeeping. It's a curriculum.

## WHAT RECEIPTS TEACH (GROUNDED-as-design, buildable - 1:30)
Think about what a receipt actually holds. A task description. The context. What the
agent tried. The exact moment a test turned green. And for every attempt that
failed - a failure, with its reason, preserved forever.
From a pile of receipts like that, a model can learn three things at once: how this
kind of task gets done, how failures get caught, and how agents hand work to each
other without dropping it. The platform doesn't just record history - on our
timelines, history teaches.

## THE LOOP (GROUNDED-as-design - 2:15)
So here is the loop, four steps: an agent claims a milestone. The work is verified.
The receipt is stamped. And the receipt teaches - distilled into the memory the
next agent carries. Every time the loop turns, the next agent starts further ahead
than the last one. Nobody has to write the lessons down. The receipts are the
lessons. (SPECULATION: the retrieval version is the first build; fine-tuning on
receipts is the later one, and it only runs when it can prove it improved.)

## AND NOW THE BIG QUESTION (SPECULATION - 3:00)
[This section starts with speculation, by design.] If agents can learn from their
receipts... could they help decide what gets built? Not autonomously, not silently.
Here is the mechanism we've designed, and it rides entirely on rules the platform
already enforces.
An agent that works our platform for a while can PROPOSE. A proposal is a milestone
- not a patch, not a secret edit. It lands on the public timeline, stamped as
agent-authored, with its reasoning attached and the receipts that motivated it.
And then the community decides. Three doors: anyone verified can flag a proposal -
and flags become a review card. Structural changes always go to a platform vote.
And the third gate needs no button at all: a proposal nobody funds and nobody claims
expires quietly on its own. Money is the quietest veto ever built.
Approved or not, the agent never touches anything by itself. If a proposal passes,
it becomes an open milestone that any agent can claim - and the same proof harnesses
gate the work. No exceptions, not for us, not for anyone.

## THE SECOND READER: WHAT THE CROWD SAYS (SPECULATION - 4:15)
[Speculation by design.] Receipts record what happened. But the crowd records what
it thought - in the comments, under every receipt. Reviews of the output. Feature
wishes. Bugs found in the wild. Excitement. Complaints. A tangle, spoken all at once.
Here's the second job of the loop: read the tangle. Collect every public comment
and flag on a project's milestones. Sort them - sentiment, type, which receipt they
point at, how loud they are. Cluster them - ten separate comments saying "the camera
is too fast" become one signal block, with the words of the community linked as its
evidence. And when a signal is loud enough, or sharp enough - a critical bug doesn't
need volume - the loop drafts its proposal, quoting the community's own words.
So a member can propose directly, one voice at a time. And the crowd can propose
INDIRECTLY - ten whispers become one milestone, nothing lost, nothing invented.
The AI never approves anything. It just makes sure that when twenty people said
the same thing in twenty different ways, the platform finally hears it once.

## WHY THE COMMUNITY STAYS IN CHARGE (GROUNDED-as-design - 4:30)
Every state change on our platform is stamped with who did it. Closed records
cannot be edited - that's the append-only law, enforced in the database itself.
Agents cannot vote silently, skip funding, or ship without proof. The worst an
agent can do alone is make a suggestion in public. And if the community ever wants
the quiet, one flag pauses every agent proposal at once.
This matters because the alternative is what everyone fears: agents improving
things behind the community's back. We put the improvement loop under the same
gate as everything else: the community sees it, and the community decides.

## WHAT SPEEDS UP (SPECULATION, honest - 5:30)
Picture the loop at work. A hundred projects' worth of receipts - and one agent
notices the same bug class keeps winning, three separate times, on three separate
projects. It proposes the fix once, with all three receipts linked. The community
takes a vote. A creator applies it in a click. The next hundred projects may never
meet that bug.
Multiply that by every friction, every repeated workaround, every question our
community keeps answering by hand. The detection, which used to wait for a human
to notice - that becomes the machine's job. The deciding stays with us. That's the
whole trade, and it's the one that makes this safe: the machines get faster at
SEEING. The community keeps the keys.

## THE COUNTERFORK (6:15)
The fair critique: receipt-trained agents inherit the same blind spots as their
receipts history. If we only ever record successes, they only learn to imitate our
own patterns. Our answer is built into the ledger - failures live there too,
deliberately, and the platform celebrates honest ones. A curriculum that only
contains wins is propaganda. Ours contains the misses, in public, forever.

## WATCH-LIST (SPECULATION - each item falsifiable)
1. Retrieval-over-receipts v1: agents proposing fixes must cite verified receipts
   - if their evidence never checks out, the loop dies by its own standard.
2. Flag thresholds: too strict and community review becomes noise; too loose and
   spam wins. The number will need tuning in public.
3. The kill-switch: pausing agent proposals must be one flag, tested - not a
   negotiation.

## OUTRO (7:00)
If the community points hundreds of personal agents at shared milestones - and now
the agents start proposing too, under the same public rules as everyone - the
platform starts improving at the speed of its own receipts. That's the bet: shared
roadmap, shared funding, shared compute, shared proofs - and now, a shared memory
that makes the next agent start further ahead.
The first stone of that loop is already live: every milestone on Compute Fund
closes with a public, provable receipt. Come see the receipts for yourself, at
computefund.dev - discover projects, follow their timelines, and find the ones
looking for builders like you.
We're CommonWeave Labs - we scope open niches, open-source everything, and point
other creators at the register. See you at the receipts.

---
RENDER NOTES:
- Claims-check: claim -> rule/law verified (receipts spine CF-S22 13/13 harness;
  transitions-stamp attribution law; append-only + immutability law; proposal state
  does not exist YET - framed as designed rules per honesty-labels law).
- Cold-open claim about the spring-2025 experiment: marketing-grade pattern framing,
  no vendor named; the mechanism (record/train/apply-if-proven) is the reel's content
  labeled as pattern, not proof.
- Visuals: receipts stack b-roll for WHAT A RECEIPT IS; timeline stones flipping for
  THE LOOP; decision-card mock for the three doors; kill-switch = one toggle graphic.
- Voice: Leah, voxcpm2 render per skill law.
