# STACK BAR / STACK BUILDER — the platform spec (what it is, what it does)

> Source of truth for the floating bar module. Everything here reflects the
> shipped behavior (v3.1, 12/18). Use it for the explainer video, onboarding
> copy, and future changes.

> STATUS 12/18: **v3.1 closed.** 15 commits a3d74ec..8cd380b, all pushed and
> deployed (prod :8873). The era ledger lives in docs/OPS-MANAGER.md
> ("STACK-BAR ERA"); the explainer = docs/video-scripts/CF-STK01-STACK-BAR-EXPLAINER.md.

## What a stack is

A **stack** is a *playlist* — for tools instead of songs. Inside Compute Fund,
a stack is a named, order-light list of **projects that work together to get
one job done**: "build your first AAA game with AI", "run Qwen 4 on one 16 GB
GPU", "edit videos end to end". Stacks are the platform's **curation and
discoverability layer**:

- curate: bundle the tools YOU actually combine for a task;
- discover: browse /stacks like playlists — see what shelves other curators
  built and what each contains;
- social: the exact-set matcher ("⧉ N other curators run this exact stack ·
  first named X") shows how many people arrived at the same shelf and who
  named it first; search ranks stacks by **earned stones** (popularity),
  never by name seniority.

## The floating bar (stack builder) — the laws

1. **Nameless-first.** The dropdown button reads "▾ name the stack" until the
   user names the bin. No stale name is ever pre-filled; empty drafts and
   their claims are purged on open.
2. **Add freely; the name is requested only at save.** Chip clicks
   ("+ stack") and drag-drops land in the current bin without any name
   request. Only SAVE asks: the button itself becomes the warning —
   "name the stack to save", green → light-yellow — and the wrong-buzzer
   plays on every press until named. Naming reverts the button to green.
3. **One feedback at a time.** After a successful save: one line —
   "✓ Your stack has been successfully saved to your stack list — view your
   stacks here: **My stacks →**" — then a genuinely fresh nameless bin.
4. **Ownership.** Everything is per-user (`cf-stack-*<userId>` storage, owner
   checks server-side). Signed-out picks are HELD as a pending suggestion and
   offered after sign-in; nothing anonymous carries into any account. Creating
   requires sign-in (the honest gate, not a silent ignore).
5. **The quiet bubble.** Close (×) collapses to the ▚ bubble on the right edge
   whenever the bin holds tools (named or untitled) with a count badge;
   click = reopen exactly where you left off.
6. **Exact duplicates are blocked by the server.** Re-saving the identical
   playlist (same title + identical item set) returns the existing stack
   ("already in your stack list"); a changed item set under the same title
   earns its own version row.
7. **The claim.** An optional one-liner — "what this stack does" — with the
   stack in the save and edited via the bar.
8. **Sounds (one meaning each):** nav click (roster + card hover), drop chime
   (a project landed in the bin), save chime (the playlist is live),
   wrong-buzzer (save pressed before naming — the button itself flips yellow
   until named), cycle chime (the card's ▲▼ category-bin arrows). All routed
   through `components/sfx.ts` — ONE gate; the header's sliding speaker-switch
   (icon inside the knob) + the Sounds row in platform settings control it;
   ON by default, persisted per browser. No raw `Audio()` outside sfx.ts.

## Surfaces

- **the bar** — the builder itself (header "stack builder", selector + claim +
  radar slots in the standard CfCarousel + twins cue + feedback row).
- **the dropdown** — in-progress bins (scrollable), the user's saved stacks
  (top 8 + "view all my stacks →"), and the naming input ("+ create").
  Clicking a saved stack loads it for editing (unsaved edits protected).
- **My stacks** (/account/stacks) — one homepage-style row per stack (the
  stack name as the title, its projects as unified cards), edit-in-builder +
  delete-forever (are-you-sure; owner-only, cascade, one `stack_deleted`
  receipt).
- **/stacks** — the public playlist page: one row per stack, newest first.
- **the twins cue** — live while building ("⧉ N other curators run this exact
  stack · first named …"), on My stacks rows, and in the stack builder.
- **/stack/<slug>** — the stack page: stones, match engine, notes, family.

## The save pipeline

POST /api/stacks validates the title (2+ chars) and claim (3+ chars or
auto-composed), runs findIdenticalStack (dedupe), stamps provenance, and
returns the stack + alreadySaved. The gateway credits, funding totals, and
stone weights count only COMMITTED money (demo != 2).
