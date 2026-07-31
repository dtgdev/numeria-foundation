# v1.15.0 — Creative Interaction & Gallery Experience

## The review

A 14-point UX review of the Artwork Studio, with real screenshots attached, scored the app 9.0/10 overall and called the remaining work "mostly UX polish rather than architecture." The core critique: the page still felt like a form ("Generation Mode radios, Target selectors, a Generation Readiness checklist") rather than a creative tool. Its own comparison — "the page should feel like Lightroom, Figma, or Midjourney" — set the bar for this release: no new backend, no Canon changes, purely interaction and visual polish over the artwork take data v1.14.2/v1.14.3 already expose.

## What shipped

**The image now dominates and responds to interaction.** `PublishedArtworkCard` — the hero card at the top of both Generate and Browse modes — gained a double-click-to-fullscreen `Lightbox`, a large corner status badge driven by new `heroStatusLabel()`/`heroStatusTone()` helpers (`published` takes priority over `approval_status`, so "Published" and "Approved, Awaiting Publish" read distinctly instead of collapsing into one generic "Generated" label), and a dot-based `VersionHistoryDots` row beneath the take caption — click any dot to jump the hero straight to that take. A taller image frame (520px → 680px cap, 360px floor) and an SVG-illustration empty state replace the old blank box before any artwork exists.

**`Lightbox`** (new) is a true fullscreen viewer, not a reuse of the existing `Dialog` component — `Dialog` renders a titled, padded, width-capped card meant for forms; a photo viewer needs an edge-to-edge black canvas instead. It borrows exactly two behaviors from `Dialog` (Escape closes, body scroll locks while open) and adds its own: a film-strip of every take along the bottom ("exactly like a movie editor," per the review), left/right arrow-key navigation between takes, and a click-to-zoom toggle.

**`CompareSlider`** (new) gives Compare mode a genuine drag-divider before/after view — `clip-path: inset()` on the candidate image, revealed as a pointer-captured handle moves — sitting alongside (not replacing) `ArtworkTakeComparison`'s existing side-by-side grid via a mode-toggle pill. Seeing both images at full, un-clipped size still has value the slider can't offer, so both views stay available.

**Generation Readiness collapses into a summary.** The full six-row checklist (v1.6.2) now only renders behind an "Open Missing Items ›" toggle; by default a producer sees either a single "✓ Ready" line, or "{icon} N of M requirements satisfied" plus up to four missing-item labels. This is a pure presentation change over the same `readiness.rows` the checklist has always computed — `okCount`/`missingRows` are new derived fields on the existing `useMemo`, not new readiness logic.

**The Creative Brief reads as a sentence before it reads as a table.** A new `briefDescriptor()` helper collects every resolved governed input's name (Appearance, Style, Composition, Reference Set, Scene) into a "This will generate: X, Y, Z" line above the still-unchanged row-by-row `CanonRow` checklist — summary first, detail still one glance away.

**The Generate button understands state.** Once a Target has at least one take, it reads "Generate New Version" instead of implying nothing has been made yet; a fresh, in-flight generation call now shows an indeterminate progress bar (there's no real percentage to report — a single request/response call — so the bar sweeps rather than fabricating a completion fraction), and the resulting celebration card fades and scales in instead of appearing instantly.

**Publishing shows its impact before it happens.** `PublishTakeDialog`'s existing downstream-consumer list gained the same 📚/🎞️/🎬 icon scheme the standing "Publishing Impact" card already used, under an explicit "This update affects:" heading — the one moment a producer is actually about to commit to a change is now the richest one, not the plainest.

## Scope cuts

Two items from the review's "what I would build next" list were deliberately scoped down rather than fabricated at full weight:

- **Drag-to-pan and zoom** → implemented as a simpler click-to-zoom toggle (CSS class swap between a fit view and an oversized, natively-scrollable view) inside `Lightbox`. A true drag-gesture pan/zoom implementation was judged disproportionate effort for a polish pass; the click-to-zoom toggle satisfies the same underlying need — inspecting an image closer than the fit view allows — without a custom gesture engine.
- **Rich publish confirmation as a full visual affects-graph** (icons *and* thumbnails *and* a graph layout) → scoped to icons + heading, reusing the exact icon vocabulary already established on the panel's own "Publishing Impact" card, rather than building a second, divergent visual language for the same three consumer types.

Both are additive, non-breaking follow-ups if ever revisited.

## Files changed

- `apps/studio/frontend/src/shared/artwork/artworkTakeProfile.ts` — new `heroStatusLabel()` / `heroStatusTone()`.
- `apps/studio/frontend/src/components/artwork/VersionHistoryDots.tsx` / `.css` — new. Dot-based version history, caps at 12 dots before falling back to "Version N of M" text.
- `apps/studio/frontend/src/components/artwork/Lightbox.tsx` / `.css` — new. Fullscreen viewer + film strip + keyboard nav + click-to-zoom.
- `apps/studio/frontend/src/components/artwork/CompareSlider.tsx` / `.css` — new. Drag-divider before/after view.
- `apps/studio/frontend/src/components/artwork/ArtworkTakeComparison.tsx` / `.css` — mode toggle between the slider and the existing side-by-side grid.
- `apps/studio/frontend/src/components/artwork/PublishedArtworkCard.tsx` / `.css` — hero card: illustrated empty state, double-click-to-Lightbox, corner status badge, `VersionHistoryDots` row, taller image frame.
- `apps/studio/frontend/src/components/artwork/PublishTakeDialog.tsx` / `.css` — icon-scheme impact list under a "This update affects:" heading.
- `apps/studio/frontend/src/components/authoring/ArtworkGenerationPanel/ArtworkGenerationPanel.tsx` / `.css` — collapsed readiness summary + expandable detail, brief descriptor sentence, state-aware Generate button label, in-flight progress bar, celebration fade/scale-in.

## Verified

- `npx tsc -b --force`: clean after every edit in this release.
- Reviewed each of the 14 numbered critique items against the shipped components: items 1–5, 8–14 shipped as described above; item 6 (readiness summary) shipped; item 7 (brief descriptor) shipped. Item 11 ("drag-to-pan and zoom") and the depth of item 12's visual richness were the two deliberate scope cuts documented above.
