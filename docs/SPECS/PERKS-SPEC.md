# CF SPEC: PERKS SYSTEM — platform perk mechanics researched + mapped (CF-S73)

Status: SPEC v1 (claims law row CF-S73). Companion: REWARD-ACCOUNTING-SPEC.md (CF-S74),
BUSINESS-MODEL.md, DONATED-COMPUTE-TRUST-SPEC.md.
Method: web survey of Kickstarter / Patreon / Ko-fi / Indiegogo perk mechanics
(the four platforms Gui named), then a mapping onto Compute Fund's three
actor classes — patrons (cash donors), compute donors, agents.

## 1. Survey — what the platforms actually do (sources)

### Kickstarter (all-or-nothing campaign, fixed tiers)
- **Reward tiers** with price, title, description, quantity caps, and a
  **time limit** (launch-day / early-bird windows).
  Source: https://www.kickstarter.com/help/handbook/rewards
  + https://help.kickstarter.com/en-us/articles/16236688-how-do-i-add-rewards-to-my-project
- **Add-ons** that stack on top of a base tier; a backer can pledge without a
  reward at any amount (the "$1 matters" tier).
  Source: https://help.kickstarter.com/en-us/articles/16236688-how-do-i-add-rewards-to-my-project
- **Secret rewards** (private-link only) and **pledge upgrades** in the
  post-campaign pledge manager.
  Sources: https://help.kickstarter.com/en-us/articles/19106920-what-is-a-pledge-manager-and-how-do-i-complete-it
  + https://blazonagency.com/post/how-does-kickstarter-work
- **Estimated delivery dates per tier** — the platform forces the creator to
  promise a date and underpromise/overdeliver.
  Source: https://www.kickstarter.com/help/handbook/rewards
- **Fulfillment is the creator's job**; the platform records and never ships.
  Source: https://www.kickstarter.com/help/handbook/fulfillment

### Patreon (recurring memberships)
- **Tiers with explicit benefit lists**; higher tiers include lower-tier
  benefits plus extras (early access, bonus content, calls).
  Source: https://support.patreon.com/hc/en-us/articles/203913559-How-to-set-up-paid-tiers-and-benefits
- **Member limits per tier** (scarcity on an ongoing tier, not just a campaign).
  Source: same help-center article above.
- **Automatic Discord role assignment** synced to tier, removed on downgrade or
  failed payment — access is derived from payment state, never hand-managed.
  Sources: https://support.patreon.com/hc/en-us/articles/213552323-Setting-up-Discord-for-your-members
  + https://www.patreon.com/apps/discord
- **Audience-gated posts**: a post unlocks at a minimum tier.
  Source: https://help.ko-fi.com (same pattern documented on Ko-fi, below).
- Upgrades/downgrades/failed payments recompute perks automatically.
  Source: https://patronscout.com/learn/how-patreon-works

### Ko-fi (tips + flexible memberships)
- **One-off tips with 0% platform fee**, memberships/shop/commissions at 5%,
  Gold removes fees — the donation-first entry point.
  Source: https://help.ko-fi.com/hc/en-us/articles/4402945994001-Ko-fi-Memberships-and-Membership-Tiers
- **Membership tiers with perks** (DMs, shout-outs, exclusive content), a
  member-count badge shown on the tier, and **audience-gated posts** (pick the
  minimum tier that unlocks a post).
  Sources: https://help.ko-fi.com/hc/en-us/articles/4402945994001-Ko-fi-Memberships-and-Membership-Tiers
  + https://help.ko-fi.com/hc/en-us/articles/4405133970065-How-Memberships-works-with-Monthly-Supporters
- Monthly supporters can be **upgraded into memberships** without re-checkout.
  Source: https://help.ko-fi.com/hc/en-us/articles/4408304383761-Upgrading-Monthly-Supporters-to-Memberships
- Supporters are **tracked publicly** (biggest-supporter ranking, DMs).
  Source: https://more.ko-fi.com/memberships

### Indiegogo (flexible funding + perk families)
- **Standard perks, add-on perks, secret perks** — three perk families incl.
  flexible-funding campaigns that keep funds regardless of goal.
  Source: Indiegogo Help Center, "Perks: How to Use Perks"; secondary:
  https://blazonagency.com type campaign guides (standard/add-on/secret families).
- **$100-class perks raise the most money** (~30% of total funds) — mid/high
  tier design matters more than cheap tiers.
  Source: Indiegogo Help Center, "Perks: How to Use Perks to Raise Funds".
- **Fulfillment obligation survives a missed goal** under flexible funding.
  Source: Indiegogo Help Center, "Following Up and Sending Perks".
- **Perk fulfillment is a hard platform obligation** once claimed.
  Source: Indiegogo Help Center, "Perks: How to Manage Your Perk Offerings".

## 2. The ten mechanics worth importing

1. **Tier ladder** (Kickstarter/Patreon/Ko-fi): 3-5 named levels, each with an
   explicit, deliverable benefit list. CF maps: patron tiers on a project
   (RECEIPT / WATCHER / NAMED / BACKED).
2. **Add-ons** (Kickstarter/Indiegogo): extras stacked on a base tier — CF maps:
   optional named attribution, milestone sponsorship of a specific row.
3. **Early-bird with a time limit** (Kickstarter): limited quantity + window —
   CF maps: first-N patrons of a milestone get the NAMED badge before the tier
   is closed (scarcity, honestly counted, not manufactured).
4. **Secret perk (private link)** (Kickstarter/Indiegogo): — CF maps: creator
   mints a private perk link for a specific community/partner; only the
   link-holder sees the perk row.
5. **Perk-state-derived access** (Patreon/Discord sync): access roles derive
   from payment state automatically, including removal on failure — CF maps:
   milestone-station watcher roles derive from the share-panel payment state
   on the same spine (never hand-granted, never stale).
6. **Audience-gated posts** (Patreon/Ko-fi): content unlocks at a minimum
   tier — CF maps: owner posts on the listening surface (CF-S28) gated to a
   min patron tier.
7. **Perk-for-compute substitution** (CF-native, the trust spec's extension of
   the donation lane): a platform no survey site offers — compute donors
   receive the SAME perks as cash donors, valued by honest weights, on
   REWARD-ACCOUNTING-SPEC.md's append-only spine.
8. **Fulfillment honesty dates** (Kickstarter estimated delivery): every perk
   carries a delivery expectation the creator states up front; CF maps: perk
   rows carry a delivery note bound to the milestone's own done criteria —
   perks can only promise what a verified milestone row already promises.
9. **Fulfillment is the creator's obligation, platform records** (all four):
   CF maps: the platform records claims/receipts/hashes (the record layer
   law, UNIVERSAL-MILESTONE-DRIVER.md §7) — it never ships perks or holds
   inventory.
10. **Public supporter standing** (Ko-fi supporter tracking + Patreon count
    badge): a public, hash-checkable patron/donor roll per project — CF maps:
    the project's public share/support panel already computes this from the
    spine; perks extend it with tier labels, computed from receipts, editable
    by nobody by hand.

## 3. What we deliberately SKIP (with reasons)
- **All-or-nothing campaign logic** (Kickstarter): CF's unit is the milestone,
  funded continuously; a failed-goal pledge-manager phase has no analog and
  Indiegogo's own fulfillment-missed-goal path (§1) shows why we avoid it.
- **Physical-goods shipping/pledge-manager logistics** (Kickstarter): CF perks
  are acknowledgment/access/influence — no physical inventory, no address
  collection, no platform-held buyer data.
- **Split-payment plans** (Kickstarter Pledge Over Time): payment plumbing with
  no platform-role; the phase-4 money lane decides rails separately.
- **Equity or profit-share-like framing of perks**: forbidden — perks are
  acknowledgment and access, NOT a market promise (the weight-mapping honesty
  law, REWARD-ACCOUNTING-SPEC.md §4).

## 4. CF perk model (spec sketch for implementation rows)
- **Tier set (per creator project, owner-configured)**:
  - `RECEIPT` (any amount / any compute): name on the project's public roll.
  - `WATCHER` (recurring or recurring-equivalent compute): listener-gated posts
    + station watcher role derived from state.
  - `NAMED` (mid tier or first-N early-bird): name attached to the milestone
    row they backed, public on the transit map card.
  - `BACKED` (high/mid tier, the $100-class lesson): picks ONE milestone row
    the perk funds (visible, hashable attribution); includes everything below.
- **Compute donors**: identical tiers, credited through the reward-accounting
  spine; weights are honest and labeled platform credits — never
  dollar-converted in user-facing copy.
- **Agents**: agents cannot hold perks; they hold tokens. A project may mint a
  STATION perk honoring an agent's work (the agent's public badge name on the
  receipt), which is acknowledgment, not account standing.
- **Spine law**: every perk grant/change/remove is a receipted append-only
  write (the ONE receiptedWrite spine, lib/db.ts) — Patreon's auto-sync lesson
  implemented as receipts, not jobs.
- **Honest absence**: a project with no perks configured renders no perk UI.

## 5. Sources (all retrieved 2026-12-27)
- kickstarter.com/help/handbook/rewards · /handbook/fulfillment
- help.kickstarter.com/en-us/articles/16236688 (+19106920 pledge manager)
- blazonagency.com/post/how-does-kickstarter-work (fee/mechanics summary)
- support.patreon.com/hc/en-us/articles/203913559 · /213552323
- patreon.com/apps/discord · patronscout.com/learn/how-patreon-works
- help.ko-fi.com/hc/en-us/articles/4402945994001 · /4405133970065 · /4408304383761
- more.ko-fi.com/memberships · more.ko-fi.com/academy
- Indiegogo Help Center: "Perks: How to Use Perks to Raise Funds",
  "Following Up and Sending Perks", "Perks: How to Manage Your Perk Offerings"
