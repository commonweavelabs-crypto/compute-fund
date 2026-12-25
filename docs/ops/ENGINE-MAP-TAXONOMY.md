# ENGINE MAP — NODE TAXONOMY (how the platform maps, answered to Gui's questions)
(2026-12-25 · companion to CF-S49; written into the doc library for reading later)

## THE RULE (what deserves its own node)
A node = a part of the app a PERSON would name. Not a file, not a page - a
module with its own reason to exist. The test: "would a newcomer need this
word explained to use the platform?" If yes, it can be a node. If it's a page
that just presents other nodes' data (a profile shows projects + milestones,
it doesn't DO anything of its own), it belongs INSIDE the module it presents,
not as its own node.

## YOUR QUESTIONS, ANSWERED

1. STACK BUILDER: part of the existing Discover/Project-Pages experience
   (it's how a project gets its shelf). NOT its own node - it presents and
   edits projects; it doesn't run logic of its own. If it ever grows past
   assembling into orchestrating, it earns a node.

2. PROFILE PAGES (user profiles, business/org profiles like Microsoft's,
   creator homepages): presented inside "Project Pages & Profiles" - in the
   map they're PRESENTATION surfaces over the same data. They don't get
   separate nodes until one of them grows real logic of its own (e.g. the
   sponsor company dashboard with verification tools = part of Sponsor
   Accounts). The distinction to hold: a page that SHOWS = inside; a module
   that DECIDES/DOES = its own node.

3. PAYMENT LANES: they go in "outside services" layer, named as services -
   "Stripe", "Bitcoin/Lightning", "Crypto processor" - exactly like
   Cloudflare. Not a different category. Reason: a node answers "what runs
   where": payment rails run OUTSIDE our platform, we call them. When we
   build the donated-compute matcher (people pointing their own compute at
   milestones), THAT is inside logic - "Compute Matcher" becomes its own
   node in the logic layer, and its connectors (Stripe etc.) stay outside.
   The pattern: money rails = outside; the decision engine that routes work
   and money = inside.

4. FUTURE NODES (named now so they're not surprises):
   - Compute Matcher (donated compute, when CF-S24+/R3 lands) - logic layer
   - Payments (once a processor is chosen: CF-S26) - outside layer
   - Search/Listening Room (when it grows past dashboard reads) - logic
   - Email/Notifications - outside layer
   The map grows as the platform grows - the taxonomy absorbs each new thing
   without breaking the layers.

## FRESHNESS (from CF-S49's law)
The map regenerates whenever engine-state changes - milestones claimed,
closed, features shipped - so every snapshot in a milestone receipt is the
true engine at that moment, growing over time like rings in a tree.
