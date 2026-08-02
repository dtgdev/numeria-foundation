# Hero Signature Portrait Experience (v3.7.1)

## Vision

v3.7.0 gave every hero a governed `signature_portrait` category, a
seven-stage production lifecycle, and a cinematic Hero Command Deck.
v3.7.1's PRD ("Hero Signature Portrait Experience") asked the portrait
to become the emotional centerpiece of Character Studio: a cinematic
image, a living painting, a mathematical identity teacher, an
explorable scene, a visual archive -- "the learner should feel like
they are meeting a living guardian, not viewing a database record."

This release reconciles that 9-task vision doc with what a Foundation
that has no 3D rig, no per-hero bespoke animation pipeline, and no
per-image annotation data can honestly ship: every new surface below
is built from real Character DNA, real readiness/lifecycle data, and
real Artwork records -- never fabricated lore, invented coordinates,
or a synthesized rig this app has no way to drive.

## Scope reconciliation

Several tasks turned out to already be substantially shipped by
v1.24.0/v3.7.0 before this release started:

- **Task 2 ("Living Portrait")** -- breathing (`hero-forge-portrait-
  breathe`), ambient particles (`hero-forge-atmosphere-dot`), and
  symbol glow (`hero-forge-symbol-glow`) were all real, shipped motion
  before this release touched the file. v3.7.1 adds one new layer on
  top (the Mathematical Signature Field, Task 3) rather than
  rebuilding what already worked.
- **Task 4 ("Hero Entrance Animation")**'s veil/materialize/speaking
  beats and the "only afterward does the interface become
  interactive" gate were already the whole shape of `HeroIntroduction`
  from v3.7.0. This release's real addition is narrower: a
  "Welcome, explorer." opening caption ahead of the existing
  per-hero narrator line (see Task 4 below).

## Task 1 -- Cinematic prompt framing

`build_portrait_prompt()`'s `signature_portrait` category-framing text
(`packages/numeria-forge/src/numeria_forge/artwork/prompt.py`) now
explicitly names a mathematical aura, drifting ambient particles, and
a fully realized background *environment* ("a real place this hero
would actually be found, not a plain backdrop") rather than the
plainer "atmospheric background" wording v3.7.0 shipped. Verified
against real Canon data (Detective Derivative, `NUM-CHR-000001`):
`build_portrait_prompt()` assembles the new framing text correctly
alongside the DNA clause and the character's own `artwork_prompt`.

## Task 2 + 3 -- Mathematical Signature Field

New: a third rotating ring inside the portrait viewport
(`.hero-forge-signature-field`), carrying real glyphs -- the
character's `symbol` field plus (once `CharacterDna` resolves) the
richer `clothing.symbols` list, deduplicated and capped at 6. Each
glyph counter-rotates at the same rate the ring spins, so it orbits
the portrait while staying visually upright. This is the honest scope
for "every hero has a unique mathematical signature animation": one
generic, real-data-driven system, not 19 hand-authored bespoke effect
libraries (Δ symbols for Detective Derivative, integration ribbons for
Captain Integral, and so on) -- declined, see below.

## Task 4 -- "Welcome, explorer."

`HeroIntroduction.tsx` gained a new `welcome` stage (a fixed on-screen
caption, "Welcome, explorer.") between the existing `veil` and
`narrator` stages -- addressed to the learner, ahead of the existing
per-hero "Meet {name}, {role}..." line. Real animated text, the same
substitute for narrator audio v3.7.0's docs already explain (no
narrator-voice pipeline exists in this Foundation).

## Task 5 -- Interactive Portrait

Pure CSS `:hover` on the dark portrait viewport: the two orbit rings
and the new signature field spin faster, the symbol badge/pending
symbol glow pulses faster, and the portrait image scales up slightly.
No JS state, so it degrades cleanly under `prefers-reduced-motion`
(an element with `animation: none` has nothing left for a `:hover`
duration override to speed up).

**Declined, with reason:** eyes following the cursor, a smile, a nod.
This Foundation has no facial rig or per-element sprite layers to
drive those -- there is no "eye" or "mouth" element separate from the
single portrait image to animate independently.

## Task 6 -- Portrait Story Hotspots

New component `PortraitHotspots.tsx`/`.css`
(`CharacterStudio/components/PortraitHotspots/`): a ring of small
markers around the portrait frame, one per non-empty DNA field --
📖 Mathematical Artifact, 🎒 Outfit, ⭐ Symbol, 👑 Hero Title, 🌌
Background (the character's `galaxy`/`constellation`) -- opening a
small Canon card with that field's real text on click. Renders
nothing until `CharacterDna` resolves and only shows hotspots whose
backing field is actually non-empty.

**Declined, with reason:** pixel-precise hotspot placement pinned to
specific regions of the *generated image* (e.g. exactly where the
cape falls in this particular render). This Foundation has no
per-image annotation data -- no coordinates for "the artifact is at
(340, 210) in this take." Hotspots are laid out on a fixed, curated
ring around the frame instead, an honest simplification rather than
fabricated coordinates.

## Task 7 -- Portrait Story Timeline

New `computeHeroTimeline()` in `characterProfile.ts`: eight stages
(Character DNA, Signature Portrait, Voice, First Story, First Lesson,
First Animation, Book Debut, Legendary Status), rendered as a
connected-dot strip below the Hero Command Deck's two-region stage.
The first three stages reuse `computePortraitLifecycle()`'s own stage
completions (v3.7.0) so the Portrait Lifecycle chip and this timeline
never disagree about what "DNA Complete" means; the next four reuse
the same `storyCount`/`lessonCount`/`animationAuthoredCount`/
`primaryBook` values the Hero's own stat tiles already display.
"Legendary Status" is not a fabricated ninth data point -- it is
`true` exactly when every real stage before it is, so it can never
read as legendary without every other stage backing it up.

## Task 8 -- Canon Reference Badge

A small "Canon Portrait" pill (`.hero-forge-canon-badge`), shown only
when the *live* portrait is specifically a published, portrait-slot
`signature_portrait`-category Artwork record (`isSignaturePortraitCanon`
in `HeroBanner.tsx`) -- not merely "any approved portrait exists."
`resolvePortraitArtwork()` can resolve a `turnaround` or `costume`
take as the live portrait if that is what is approved and portrait-
slotted; this badge only fires for the real governed category the PRD
means by "the definitive reference."

## Task 9 -- Character Gallery

New `CharacterGallery.tsx`/`.css` modal + a "Gallery" button beneath
the portrait viewport. Groups this Character's real `artworks` list
(already resolved by `getCharacterArtworks()`, now threaded into
`HeroBanner` as a full prop rather than just a count) by the governed
`ArtworkCategory` vocabulary, with human labels
(`ARTWORK_CATEGORY_LABELS` in `characterProfile.ts`): Signature
Portrait, Full-Body Turnaround, Expression Sheet, Costume Detail,
Artifact Close-Up (`prop`), Animation Pose. Records without an
uploaded image yet still show as a named, honest "in production" tile
rather than being hidden.

**Declined, with reason:** "Book cover appearances", "Story
illustrations", and "Behind-the-scenes concept art" as gallery
sections. No governed Artwork category or character-owned
relationship exists for any of these three in this Foundation's Canon
-- inventing three permanently-empty sections would be worse than
omitting them.

## Files changed

- `packages/numeria-forge/src/numeria_forge/artwork/prompt.py` --
  richer `signature_portrait` category framing text.
- `apps/studio/frontend/src/studios/CharacterStudio/characterProfile.ts`
  -- `HeroMathematicalSignature` + `readHeroMathematicalSignature()`,
  `computeHeroTimeline()` + supporting types, `ARTWORK_CATEGORY_LABELS`
  + `labelForArtworkCategory()`.
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx`
  -- per-character `getDnaForCharacter()` fetch, `heroMathematicalSignature`
  + `heroTimeline` derivation, new props threaded into `HeroBanner`.
- `apps/studio/frontend/src/studios/CharacterStudio/components/HeroBanner/HeroBanner.tsx`
  / `.css` -- Mathematical Signature Field, hover interactivity,
  Canon Reference Badge, Gallery button, Portrait Story Timeline strip,
  `PortraitHotspots` + `CharacterGallery` mounted.
- `apps/studio/frontend/src/studios/CharacterStudio/components/PortraitHotspots/PortraitHotspots.tsx`
  / `.css` (new) -- Task 6.
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterGallery/CharacterGallery.tsx`
  / `.css` (new) -- Task 9.
- `apps/studio/frontend/src/studios/CharacterStudio/components/HeroIntroduction/HeroIntroduction.tsx`
  / `.css` -- "Welcome, explorer." stage (Task 4).

## Declined, with reasons

- **Per-hero bespoke mathematical effect art** (Task 3) -- 19
  hand-authored effect libraries (Δ symbols for Detective Derivative,
  integration ribbons for Captain Integral, contour lines for
  Gradient, ...) would be a much larger, un-asked-for content epic;
  delivered instead as one real, DNA-driven system that already
  differs per hero because the underlying symbols differ.
- **Eye-tracking / smile / nod / cape-hair physics** (Task 5) -- no
  facial rig or per-element sprite layers exist to drive these; see
  Task 5 above.
- **Pixel-precise hotspot coordinates** (Task 6) -- no per-image
  annotation data exists; a curated ring is the honest substitute.
- **Book cover / story illustration / concept-art gallery sections**
  (Task 9) -- no governed Artwork category or relationship exists for
  any of the three; omitted rather than shipped empty.

These mirror v3.7.0's own precedent: real data and real motion this
Foundation actually has, never an invented rig or fabricated content
surface.
