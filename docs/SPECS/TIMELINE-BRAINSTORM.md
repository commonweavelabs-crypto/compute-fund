# Project timeline: roadmap, milestones and forks on every project page

*brainstorm-v2, 2026-12-17, Gui's order: document first, build only on his word.*
Status: NOT BUILT. Sections 1 to 8 are the design, rewritten after checking it against
the existing rules (section 9). Section 10 lists the decisions still open.
The rules it was checked against are collected, with file and line citations, in
`_existing-milestone-rules-digest.md` beside this file.

## 1. What it is, in one breath

Every project page gets one timeline: a line the project travels along. Behind the
"today" mark sit the milestones already delivered, each with its receipt. Ahead sits the
horizon: what is coming, when it is meant to run, what budget of compute credits it
needs, and how much of the project's pool is available for it. Where the project was
forked, the line branches.

The physical picture (Gui's physicalization rule, `docs/PHYSICALIZATION.md`): a milestone
is a stone set on the road. While it is only written down it is loose stone that can still
be moved. When its budget is claimed it is set, and carries a checksum like a receipt
does, so anyone can see it has not been reshaped. When the work is done, the receipt is the
stamp on that stone.

Words used here (the plain-language gloss rule, and the precise-words rule in
`GAME-THEORY-MECHANISMS.md` lines 187 to 189):
- **Milestone**: the input. The work to be done, how we will know it is finished, what
  comes out of it, and the budget of compute credits it needs.
- **Receipt**: the output. The record of what actually ran, with its checksum.
- **Credits**: money given to a project, held by the platform as compute. Not cash.
- **Claim**: the owner's act of unlocking one milestone's budget from those credits.
- **Spent**: what the receipts show was used.
- **Horizon**: the part of the road still ahead.

## 2. What the user sees

One reusable block, `ProjectTimeline`, the same on every project page. Recommended
placement: a full-width section between the question panel and the receipts, collapsed
to a summary line on small screens.

```
 delivered                          today                      horizon
 ────●────────●────────●────────────┬────────○────────○──────○──────────▶
     ▲        ▲        ▲            │        ▲        ▲      ▲
   stone    stone    stone          │    planned   claimed  proposed
   +receipt +receipt +receipt        │   budget 50  budget  budget 20
                                      │   not claimed  of 50  (supporters: 3)
                                      └────╲ branch: forked on 2027-01-05 → child project
```

Three zones:
- **Delivered**: milestones with a receipt, newest nearest "today".
- **Today**: the mark between what is delivered and what is ahead.
- **Horizon**: milestones not yet delivered, in order of planned date. Without dates,
  "next" first, then "later".

Above the horizon, one honest line: "Credits available for the next milestone: 120."

One stone shows: the title, the status word, the date (delivered date, planned run date,
or deadline), its budget and how much is claimed, and whether an output file or a proof
link exists.

Opening a stone shows a detail panel: what will be done and how we will know it is
finished; the budget, the amount claimed and the amount spent; the receipts and output
files for that milestone, with download where a file exists; who set the stone (the
maintainer by hand, a named agent, or a community proposal) and when; the earlier
versions; the checksum of the set copy once it is set; a button to give credits to the
project, and a button to propose a successor when the stone is already set.

Forked projects: the branch leaves the line at the fork date and ends in the child
project's card. The child's own page starts with "Forked from [project] on [date]" and
counts the milestones delivered there since.

Empty states, each honest:
- Claimed project with no milestones: "No milestones set yet" and, for the owner, a
  button to set the first one.
- Unclaimed project (an imported mirror): says the upstream maintainers have not
  claimed it and that anyone may propose a milestone in the meantime.
- No forks yet: says so. It never shows a fork that is not recorded.

## 3. How milestones get on the timeline

Four doors, each writing the same record with its source attached:

1. **By hand**: the verified owner uses a short form on the project page or dashboard:
   title, what will be done, how we will know it is finished, what comes out, the budget
  of credits it needs, an optional date.
2. **Through an agent**: the owner creates a project key on the dashboard (named, can be
   switched off, works for that one project only). An agent holding the key can list,
   add, update and finish milestones through a small API. Every change shows "set by
   agent [name]".
3. **Community proposals**: anyone may propose a milestone. It appears as loose stone in
   a proposals tray, not on the line. When enough people support it, it moves to the
   horizon as planned, where the owner can adopt it. This is the endorsement queue
   already planned in the roadmap.
4. **By the platform**: claims, receipts, forks and status changes are written by the
   platform when the real action happens, never typed in by anyone.

## 4. Milestone states

These follow the milestone object already specified in `docs/SPEC-V2.md` lines 44 to 49
(written date, claimed date, delivered date) and the loop in `GAME-THEORY-MECHANISMS.md`
lines 133 to 137.

```
 proposed ──▶ planned ──▶ claimed (set) ──▶ delivered (receipt)
   (tray)      on horizon   budget unlocked      │
                  │             │                └─▶ failed (a receipt shows failure)
                  │             └─▶ abandoned by the owner
                  └─▶ removed by the owner
```

| State | Meaning | Who may change it |
|---|---|---|
| proposed | suggested by the community | supporters; the owner may adopt it |
| planned | written down, on the horizon, waiting for a claim | owner and agents, freely |
| claimed | its budget is unlocked, so it is set in stone | see section 5 |
| delivered | a receipt exists | platform only |
| failed | a receipt shows the work ran and failed | platform only; still a real result |
| abandoned | the owner gave it up after claiming it | owner only, and it stays visible |

A date that passes with no receipt is shown as "past its date" on the stone. The stone
stays on the horizon until it is delivered or abandoned.

## 5. What may change, and when

- **Before claiming (proposed, planned)**: the owner and agents may edit anything or
  remove it. Each edit is saved as a numbered version.
- **At the claim**: the platform saves a frozen copy (what will be done, how we will know
  it is finished, what comes out, date, budget) and its checksum. The stone shows a
  short form of that checksum, the way a receipt does.
- **After claiming**: nobody edits the frozen copy: not the owner, not an agent, not the
  platform. Still allowed: progress notes, receipts, output files, delivering it.
- **A needed change after claiming**: the owner proposes a successor milestone and
  abandons the old one. The old stone stays on the line, marked abandoned, so nobody
  sees history rewritten.
- (Superseded by section 11: a claimed milestone can be cancelled.) **Credits are not moved by abandoning**: the unused part of the claimed budget stays
  with the project as compute credits for its next milestone. This is the existing rule
  (`GAME-THEORY-MECHANISMS.md` lines 139 to 144) and it is one of the open decisions in
  section 10.

## 6. What is stored

- `milestones`: project, title, what will be done, how we will know it is finished, what
  comes out, state, written date, planned date, deadline, budget in credits, who set it
  and how (by hand, which agent, proposal), successor link, and the frozen copy with its
  checksum once claimed.
- `milestone_versions`: every change, append-only.
- `receipts` gain a milestone reference and the receipt kinds `milestone`, `artifact`
  and `rent` named in the roadmap's R1 row, which the live schema does not have yet.
- The link between credits and milestones stays as it is today: credits are given to the
  project, and a claim authorizes part of them. The claim is recorded against the
  milestone, and receipts record what was spent.
- Forks: a fork record (parent project, child project, date). None exists in the live
  schema today.
- Compute Fund's own page: its record file `docs/MILESTONES.md` feeds the same block
  through an adapter, so the platform shows its own road the way it asks of others.

## 7. Safety

- The server decides state and permission for every request. The page never sends a
  state change on its own.
- Only the verified owner may create, rename or switch off agent keys. An agent key
  reaches one project's milestones and nothing else: no credits, no claims, no claiming
  of budgets.
- A claimed milestone's frozen copy is refused by the data layer itself, not only by the
  form.
- Uploads: size and type limits, a checksum made by the server, files stored by the
  platform.
- Public proposal form: a hidden trap field for bots and an hourly limit, as on the
  report page.
- The timeline shows only real actions. Nothing on it is entered for display.

## 8. Build order

1. T1: the records (states, versions, frozen copies) and the owner's form, on one project.
2. T2: the timeline block on every project page, reading what exists, with the Compute
   Fund adapter. The milestone cards built on 2026-12-17 become its list view.
3. T3: the claim against a milestone and the freeze at the claim.
4. T4: agent keys and the agent API.
5. T5: community proposals and support.
6. T6: the fork branch, once a fork record exists.

## 9. Check against the existing rules

Sources: `G` = `docs/GAME-THEORY-MECHANISMS.md`, `S2` = `docs/SPEC-V2.md`,
`RM` = `docs/ROADMAP.md`, `QS` = `docs/QUESTION-STANDARD.md`, `AC` = `docs/ACCOUNTS-CHARTER.md`,
`PH` = `docs/PHYSICALIZATION.md`.

Agrees with the existing rules:
- **A milestone is the unit of work and of funding, and it is an outcome with a budget**
  (G 42 to 43, 133 to 135; PH line 7). The timeline shows one stone per outcome with its
  budget.
- **Credits sit with the platform, and claiming only authorizes spending**
  (G 126 to 127, 129, 162; S2 line 63). Section 6 keeps that model.
- **The normal path has no approval vote**: the owner writes the milestone, claims it, and
  the receipts follow (G 386 to 387). "Set in stone" at the claim follows this. The
  seven-day review for low-trust projects is specified for a later phase (S2 lines 80 to
  85 and 129 to 132) and is not shown by the timeline until it exists.
- **No tribunals** (S2 lines 18 to 24). The timeline has no dispute buttons.
- **Receipts come from the platform, never typed in by people** (G line 164; S2 lines 11
  to 12). Only delivered, failed and spent amounts come from receipts.
- **History is corrected by adding records, never by erasing** (AC lines 68 to 69). The
  abandoned stone and the numbered versions follow this.
- **Only the verified owner may act on a project** (the claim route in
  `app/app/api/claim/route.ts`). Community members can only propose.
- **A fork keeps the receipt history and the credits stay with the original**
  (G 228 to 232; S2 lines 115 to 116). The branch shows the link to the parent and
  nothing about moving credits.

Where this design differs from what exists, or where the existing documents disagree
with each other (each one is a decision for Gui in section 10):
1. **Locking at the claim is new.** Today the owner can overwrite the roadmap text freely,
   with no history kept (`app/lib/db.ts` lines 358 to 365), while the charter says history
   is never erased (AC lines 68 to 69) and the physicalization note asks for a checksum on
   every milestone (PH line 17).
2. **"Approved by the community" has no mechanism today.** The documents give three
   things: funding as the market's choice (G lines 233 to 234), a later seven-day review
   for low-trust projects (G lines 390 to 395), and support counts for proposals (RM line
   65). The design uses the claim as the setting moment and leaves approval as a
   decision.
3. **Money marked for one milestone does not exist today.** Gifts go to the project
   (`donations` table), and marking a gift for one milestone would be a new mechanism.
4. **Unused credits after abandoning**: the later rule says they stay with the project as
   compute credits (G lines 139 to 144); the question standard's older field says they
   return to the fund (QS line 22). The design follows the later rule and flags it.
5. **Status words**: four sets exist today (the project record's five words, the demo
   data's three, the schema's four, the spec's review states). The timeline uses its own
   five for product display, mapped from each source by the adapter, and the project
   record for Compute Fund's own work stays as it is.
6. **The fork window**: public copy says ninety days, the live discovery rule uses
   fourteen and twenty-one days without receipts, and the documents differ on whether
   the clock counts per gift or per project. The timeline does not show any fork-window
   count until that is settled.
7. **Receipt kinds**: the live schema has four kinds and none for milestones. T1 adds the
   milestone reference; the kinds named in the roadmap's R1 row arrive with that work.

## 10. Decisions for Gui

Decided by Gui on 2026-12-17 (his words: "whenever the creator claims the fund ... once he claims it then he cannot change it"):
- **D1, when a stone is set: at the claim.** No separate approval count. The owner writes the
  milestone, it is visible to everyone, the claim button is usable only while the project's
  credits cover its budget, and the stone locks the moment the owner claims.
- **D2, one account per project: yes.** People fund the project, not single milestones. The
  horizon is there to be seen; a milestone's budget is checked against the project's
  credits.
- **D3, claiming is not running.** A claimed milestone holds its budget and runs on the run
  date the owner sets, which may be later. A run date that passes with no receipt shows as
  "past its date".
- **D4, community reactions are feedback only.** Comments and support or objection on a
  milestone are visible and change nothing by themselves.

How the hold works, to match the existing rules (`GAME-THEORY-MECHANISMS.md` lines 126 to
127, 139 to 144, 162): at the claim the budget is HELD for that milestone so the same
credits cannot be claimed twice. Only receipts turn held credits into spent ones. If the
owner abandons a claimed milestone, the unused hold goes back to the project's credits
(see open decision A).

Guard kept from the existing rules: one claim cannot take the whole account. A claim is
limited to the smaller of what the project can use and what the project's standing
allows (`SPEC-V2.md` line 63), so one milestone cannot swallow every credit given.

Decided by Gui on 2026-12-17, second round ("the credit goes back to the project's account"):
- **A, credits left when a claimed milestone is cancelled: they return to the project's
  credits.**

## 11. Cancelling a claimed milestone

Case for allowing it, and the rule proposed:
- **Allowed, never deleted.** Life happens after a claim: a dependency breaks, the approach
  turns out wrong, or the community raises a real objection. A creator who cannot cancel
  would either spend credits on work they know is wrong or pretend it did not happen.
  Cancelling costs less than either.
- **The stone stays on the line, marked cancelled, with the owner's reason.** One line of
  reason is required. The record cannot be removed, so a pattern of cancelled work stays
  visible to everyone.
- **Credits return to the project.** Whatever was held and not spent goes back to the
  project's credits. If a run had already started, the receipts of that partial run stay
  and only the unspent part returns.
- **A replacement is a new milestone**, proposed and claimed like any other. The new one
  can name the cancelled one it replaces.
- **Community objection.** People can object in comments on the stone, and the owner can
  cancel on that basis. If the owner keeps a milestone the community rejects, the existing
  rules already answer it: people stop giving credits, and a project that delivers nothing
  for long enough enters the fork window. There is no vote that forces a cancel and no
  tribunal.

## 12. Look and feel (brainstorm, nothing built)

Agreed so far: a line with the milestones on it; clicking one opens everything about it.

What the opened view must show:
- What it was going to run: the work, how we would know it is finished, the run date,
  the budget.
- What actually ran, if it ran: each run with the model used, the tokens in and out, the
  cost, and whether it succeeded or failed.
- The output: files to download, with their checksums, and proof links.
- The money: how many people gave credits to the project and the total, the amount held
  for this milestone and the amount spent.
- The record: who set the stone and how, earlier versions, comments, and if it was
  cancelled, the reason.

Three shapes to compare (images of each can be generated for review):
1. **Rail**: one horizontal line across the page, delivered stones on the left, the horizon
   to the right, a branch dropping down at a fork. Strong first impression; weak on
   phones and for long histories.
2. **Path**: one vertical line with a stone on each side in turn, scrolling down from
   delivered to horizon. Works on every screen width and for any length; the fork becomes
   a second path starting beside the parent.
3. **Board**: stones as cards in three columns (delivered, claimed, horizon). Easiest to
   build and to read as a list; loses the feeling of a road.

Add-on ideas:
- A summary line above the timeline: how many delivered, how many claimed, how many
  planned, and the credits available now.
- Small filters: all, delivered, claimed, horizon, forks.
- A claimed stone shows a small clock or calendar mark when its run date is set.
- A cancelled stone is drawn outlined, not filled, so the eye skips it but still sees it.

## 13. Still open

2. **Dates**: recommended optional. A milestone without a date sits on the horizon as
   "next" or "later" instead of on a date; a claimed milestone can still get a run date.
3. **Unclaimed projects**: recommended that nobody sets milestones or claims until the
   project is claimed, and that the community may only propose.
4. **Placement**: recommended a full-width section on the project page. The alternative
   is a separate tab.
