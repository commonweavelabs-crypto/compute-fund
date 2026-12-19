# Project Transit Map — standalone mockup module

Gui's order (2026-12-19): the visualizer is built MODULE-FIRST — its own separate
thing, NOT integrated into the website. At minimum-viable version it integrates
into each project's page later, and only on his word.

## Files

- `sample-data.json` — the whole dataset. 5 sample projects: a flagship with
  delivered history + horizon (`imageforge`), its fork inheriting the parent's
  color family (`lenskit`), an integration partner (`vidstack`), a parallel
  explorer (`audiohaus`), an early-stage project (`meshnet`). Every milestone
  state from TIMELINE-BRAINSTORM v2 is present at least once: delivered,
  failed, cancelled (with reason), claimed (one past its run date), planned,
  abandoned, and community proposals in a tray. Receipts carry model / tokens
  / cost / checksum. Credits carry given / spent / held / available.
- `variant-network.html` — variant A, "network emphasis": all five lines on one
  shared canvas; interchanges connect them. Built by Hermes.
- `variant-line.html` — variant B, "own-line emphasis": one selected project's
  line front and center, connected projects dimmed beside it, switcher pills.
  Built by Qwen for review.

## Governing rules

- `docs/SPECS/TIMELINE-BRAINSTORM.md` (v2) = the data/rules design of record:
  states, claim-and-hold, cancel-never-delete, D1-D4 + A decided.
- `docs/SPECS/TIMELINE-BRAINSTORM-2.md` = the visual brainstorm + the
  reconciliation: color = project identity, shape = milestone state, time always
  moves forward, interchange glyph conventions (see `transit-map-refs/`).
- `docs/SPECS/transit-map-refs/interchange-symbols-fleckner.jpg` — the
  interchange glyph sheet Gui ordered added to the rules.

## How to open

Any file directly: double-click, or the Hermes preview pane. No server, no
build, no network — each variant embeds its data inline.

## Hard laws baked in

- Computed layout only — no per-milestone coordinates stored anywhere; all
  positions derive from dates and topology at render time.
- History is never erased: cancelled/abandoned stones stay on their line,
  marked, with their reason in the opened panel.
- Claimed budget is held, not spent; only receipts turn hold into spend (D3);
  one claimed stone shows "past its date".
- Proposals are loose stone in a tray until supported, never on the line.
