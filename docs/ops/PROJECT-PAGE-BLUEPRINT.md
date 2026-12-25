# PROJECT PAGE BLUEPRINT v1 (Gui 2026-12-25 order)
Two views of one page; everything editable stays inside platform rules.

## WHICH LAYER (his taxonomy question)
- VIDEO/EMBED display = interface (pages) + outside services (YouTube/Cloudflare CDN).
- Owner editing = OWN LOGIC (owner dashboard + MCP verbs) → data (page_content fields).
  It is NOT part of the milestone engine: editing cosmetics ≠ editing history.

## VIDEO POLICY (best practice, decided)
- OUR series + creator videos: EMBED (YouTube oEmbed) for the public platform copy
  - zero bandwidth cost, plays everywhere, one upload everywhere; originals
    stay on the creator's channel (the source of truth they own).
- OPTIONAL small self-hosted clips (platform demo reels ≤ a few minutes) via our
  media rail (R3 upload spine already ships images 2MB; video later, size-capped).
- RULE: embeds via an oEmbed WHITELIST (YouTube/Vimeo/Bilibili) - never arbitrary
  iframes (security: no rogue scripts in a trusted page).

## THE TWO VIEWS
1. PUBLIC VIEW (what everyone sees) - ordered top to bottom:
   1) HERO band: hero image (chosen by owner), project name, one-liner, stack chips,
      follow button, funding status; carousel/collage of owner images cycling beneath
      (Kickstarter pattern), 10-15 images max.
   2) CREATOR STRIP: rounded avatar + name + owner badge; links row (linktree pattern:
      site, socials, repo) - owner-editable.
   3) ROADMAP: the project's OWN transit map (already derivable from the ledger) -
      milestones with states, receipts viewable.
   4) MEDIA: owner-pasted video embeds (whitelisted) + platform-produced feature
      videos (our series covers) - labeled differently so audiences know provenance.
   5) DESCRIPTION/BIO: owner-written long description (plain text/markdown-lite).
   6) RECEIPTS/PROOF: closed milestones with receipts, runtime/token stamps.
   7) STACK + comments + listening space (CF-S28/29 spine).
   8) METRICS: honest windows only (velocity, follows) - no vanity counters.
2. OWNER VIEW (the private editor, /dashboard/<project>):
   - Fields: description, one-liner, thumbnail (discover face), hero (page face),
     up to 12 gallery images (2MB, images-only for now), links (up to 6),
     video embed links (paste URL -> oEmbed validate -> preview -> submit).
   - Every change saved as a receipted EVENT (owner <id> edited <field>) - same
     pattern as milestone reassignment (CF-S48 pattern); no retro-editing of
     history: milestones/receipts/ledger NEVER editable from the dashboard.
   - Edits apply via ONE agent verb + a manual form; both paths go through the
     same validation so agents can't bypass owner-only limits.

## WHAT ALREADY EXISTS (verified in the code)
- project-view.tsx: hero band, stack, roadmap, receipts, milestone links - LIVE.
- upload rail: logo/avatar/hero images (2MB) - LIVE (R3 spine).
- metadata/sitemap/thumbnail fallback (CF-S21) - LIVE.
- What's MISSING (this blueprint's build list): owner editing UI + MCP verbs,
  gallery images beyond logo/avatar/hero, links row, video embeds + whitelist,
  creator strip, project-scoped map wiring (currently home-scoped), carousel.

## BUILD ORDER (suggested)
1. CF-S50 OWNER EDITING: dashboard editor + MCP verb 'update_page' (fields list
   above), receipted events, public/owner two-view routing.
2. CF-S51 MEDIA + MAP WIRING: oEmbed whitelist embeds, gallery/carousel,
   creator strip, project-scoped transit map embed, optional platform video slot.
(The home-page Engine Map tab = CF-S49, unchanged.)
