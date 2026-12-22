# DEV SPACE + ADMIN DASHBOARD — spec'd and on the ledger (CF-S14 / CF-S15) · 2026-12-22

Gui order (voice 2026-12-22): put the Quinn/development space + Cloudflare Access lock
and the platform-administrator dashboard ON THE LEDGER so nothing from these
discussions is forgotten. Milestones = the record. This doc is the one file to search.

## CF-S14 — the dev space (beta/quinn instance, PRIVATE by design)

Purpose: a second, non-public version of computefund.dev where beta/incomplete
features live (Quinn's sandbox = "our dev space"). The public must never see
half-built features (Gui: "we don't want the public to access beta features").

Current shape (operating today, zero public surface):
- Review instance = `next start -H 127.0.0.1 -p 3115` inside the sandbox
  `compute-fund-quinn`, prod DB snapshot copy, rebuilt + re-served after every
  milestone Quinn closes (standing order). ONLY reachable on this machine.
- Prod (the public site) stays 8873 + the tunnel through computefund.dev. NEVER
  a second public copy of the platform (Gui's fear: "different versions of it
  going public" — none will).

When Gui wants it reachable while remote (planned, gated on his word):
1. Subdomain `quinn.computefund.dev` (CNAME to the existing named tunnel) +
   one ingress line in `~/.cloudflared/config.yml` -> 127.0.0.1:3115. Tunnel
   restart dips the live site a few seconds (announced first).
2. LOCK: Cloudflare Access (Zero Trust, email one-time PIN) on the hostname,
   policy = ONLY commonweavelabs@gmail.com. No passwords, no app-level auth to
   build, everyone else gets the block screen. Failover if Access setup resists:
   a random unguessable path prefix — weaker, only with Gui's explicit OK.
3. Privacy laws on the instance regardless of route: test DB copy only (never
   real receipts/emails copied over), a banner on its homepage "BETA — not the
   public site" so no screenshot ever reads as the live product, and the
   instance NEVER serves checkout-bearing flows (Stripe webhook law — the
   public-URL law keeps checkout on the canonical origin only).

## CF-S15 — the platform-administrator dashboard (Gui = admin of record)

Scope "basics first" (Gui: start with what an administrator needs):
1. Identity: the platform admin = the account Gui signed in with (currently the
   only user; claim-law verified). Admin flag on `users` (single `is_admin`
   column; NOT a new account type — Accounts Charter law: personal + org only).
2. `/admin` page, reachable only with that flag (server-side check, 404 for
   everyone else — not 403-blur: an admin route 404s for non-admins).
   Panels (in order):
   - Pulse: row counts (projects, users, receipts, events, reports) + engine
     version + last-deploy marker (proves freshness, never trust a 200).
   - Reports inbox: unresolved /report submissions with relay-to-email state
     (pairs with CF-S09).
   - Agent tokens overview (CF-S13): minted tokens, last-used, revoke (owner
     does not need it, but visibility does).
   - Feature flags view-only (staff picks stay Gui-owned per the discovery law).
   - Dev-space link card: when CF-S14 route exists, the ONE place it's linked
     from (not from any public chrome — links only for is_admin).
3. Security: every admin API route re-checks is_admin SERVER-side per request;
   audit receipts for every admin action (append-only spine); no admin data
   leaves the DB. Admin chrome is invisible to non-admins (not just hidden).
4. Modularity: it is its own module (`app/app/admin/*` already exists as
   Quinn's D-TAKEDOWN admin work — CF-S15 merges WITH that, not around it);
   no admin state in shared chrome.

Build order: CF-S15 after Quinn's sandbox merge wave settles; steps 1-2 first,
flag panels after CF-S13 tokens exist.

## Already recorded elsewhere (not new here)
- MCP agent interface = docs/SPECS/MCP-SPEC-COMPUTE-FUND.md (CF-S13).
- Transit map = MILESTONE-TRANSIT-AGENT-SPEC.md (CF-S12).
- Both specs live in docs/SPECS/ and are cited from the ledger rows.
