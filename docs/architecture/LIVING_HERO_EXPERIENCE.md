# Living Hero Experience (v3.8.0)

## Vision

v3.8.0's PRD ("Living Hero Experience") asks the Hero Command Deck to
stop feeling like a character profile page and become the place where
a learner meets a mathematical guardian for the first time -- the
feeling of meeting Gandalf or Sherlock Holmes, not opening a database
record. Ten tasks, most of them large asks (a living facial rig, a
narrator-voice pipeline, per-hero bespoke effect art, a segmented-image
hover system) this Foundation has no real machinery to drive honestly.

This release reconciles that vision against what v3.7.0/v3.7.1 already
shipped, extends the real gaps it found with real data this Foundation
already has, and declines the handful of asks that would require
fabricating a capability (a rig, a pipeline, per-image annotation data)
this app doesn't have -- the same discipline every release in this
series follows.

## Scope reconciliation

Several tasks turned out to already be substantially shipped before
this release started:

- **Task 2 ("Living Portrait Animation")** -- breathing, ambient
  particles, symbol glow, and hover-speedup were all real, shipped
  motion from v1.24.0/v3.7.0/v3.7.1. Task 8 below adds the one real
  gap this release found: the motion was previously identical for
  every hero regardless of their mathematical domain.
- **Task 4 ("Interactive Living Portrait")** and **Task 5 ("Hero Lore
  Explorer")** -- v3.7.1's hover CSS (rings/symbol/image respond to
  hover) and `PortraitHotspots` (a ring of real DNA-backed hotspots
  opening mini Canon cards for Artifact/Outfit/Symbol/Title/
  Background) already deliver the honest version of both: natural-
  feeling interaction and per-element mini-stories, built from real
  fields, never a fabricated per-region hover system pinned to
  generated-image pixels this Foundation has no coordinates for.
- **Task 7 ("Hero Gallery")** -- `CharacterGallery` (v3.7.1) already
  groups a hero's real Artwork records by governed category. This
  release only relabels those sections to the PRD's own wording.
- **Task 9 ("Canon Portrait Governance")** -- verified, not built.
  `resolvePortraitArtwork()` (characterProfile.ts) is the single
  frontend resolution point used by the Hero Command Deck, the
  Character Gallery, and the Character Library card; the Book
  compiler's own resolver (`numeria_forge.books.resolver`) resolves
  the same governed, published-take/portrait-slot Artwork record on
  the backend. Both paths already converge on one governed source of
  truth -- no drift found, no new code needed to make this true.

## Task 1 -- Living Hero Portrait (prompt enrichment)

`_dna_clause()` in `build_portrait_prompt()`
(`packages/numeria-forge/src/numeria_forge/artwork/prompt.py`) always
had access to `ResolvedCharacterDna.height`/`body_build`/`skin_tone`/
`hair_color`/`hair_style`/`eye_color`/`facial_hair` -- the Biological
Identity block's own appearance fields -- but never read them. This
was real, governed Canon data sitting unused despite the PRD
explicitly naming "canonical hairstyle" and asking the face to be the
portrait's primary focal point. Now folded into the same clause,
alongside a new explicit constraint on the `signature_portrait`
framing text: "No readable text, letters, numerals, labels, or UI
chrome rendered anywhere in the image."

Verified against real data: `build_portrait_prompt()` for Detective
Derivative (`NUM-CHR-000001`, DNA `NUM-DNA-000001`) now includes
"Average for age, Slim build, Medium Brown skin, Short, neat, side
part Dark Brown hair, Brown eyes" and the no-text constraint,
alongside the existing clothing/artifact/color clauses.

## Task 3 -- Hero Entrance Sequence

Two changes to `HeroIntroduction.tsx`/`.css`:

1. **Bug fix.** This component read `mathematicalSymbol` via
   `readText(character, "symbol", "")` -- Canon's `symbol` field,
   confirmed prose for all 19 characters (the exact bug v3.7.2 fixed
   in `HeroBanner.tsx`). `HeroIntroduction` was never touched by that
   fix, so it carried the same latent "giant sentence rendered as a
   4rem glyph" bug for any hero with no portrait image yet -- most of
   them. Now threads the real `heroMathematicalSignature` prop through
   from `CharacterStudio.tsx` (already computed there for `HeroBanner`)
   and applies the same length-guarded fallback.
2. **New beat.** A "signature artifact awakens" caption between the
   portrait materializing and the hero speaking, naming the real
   `mathematicalArtifact` DNA field -- skipped entirely when that
   field doesn't resolve, never a fabricated line.

**Declined, with reasons:** an ambient music transition (no music
pipeline exists for this sequence) and the hero physically "turning
toward" the learner (no rig or pose system exists to drive a
reorientation) -- both real gaps, not oversights, consistent with
v3.7.0's own "no narrator-voice pipeline" reasoning for this same
component.

## Task 6 -- Hero Evolution Journey

`computeHeroTimeline()` (characterProfile.ts) reorders its 8 stages to
the PRD's own sequence (Book Debut before Animation, was the reverse)
and renames the capstone from "Legendary Status" to "Legendary Hero".
Pure data changes -- `HeroBanner.tsx` renders `stages.map()` with no
hardcoded index, so no JSX changed.

## Task 8 -- Signature Mathematical Effect

New `signatureEffectFamily()` (characterProfile.ts) maps
`CharacterDna.fields.identity.mathematical_domain` (already resolved
by v3.7.1's own DNA fetch, now also exposed on
`HeroMathematicalSignature`) to one of 7 real domain families
(Calculus, Algebra, Geometry, Trigonometry, Statistics & Probability,
Linear Algebra, Arithmetic & Fractions). Each family gets a distinct
orbit speed and glyph silhouette in the Mathematical Signature Field
(`HeroBanner.css`) -- a capsule shape for Calculus, a diamond for
Geometry, a dashed scatter for Statistics & Probability, and so on.

This is the honest scope for "every hero receives a unique visual
identity": one real, data-driven system that groups by the domain the
PRD's own worked examples group by, not 19 hand-authored bespoke effect
libraries (declined in v3.7.1 for the same reason, reaffirmed here).
Two heroes who share a domain -- Detective Derivative and Lady Limit
are both Calculus -- *should* share a family; that reflects the
domain's real relatedness, not a missed opportunity.

## Task 10 -- The Hall of Heroes

The Character Library's header now reads "Hall of Heroes" ("Walk the
gallery of legendary mathematical guardians"), and
`CharacterLibraryCard.css` gains two new pieces of idle motion:

- A published-portrait card breathes very slowly (a 1.5% scale pulse
  over 7s) and its readiness ring gets a soft accent-colored glow
  pulse -- "mathematical symbols softly glow" via the one real
  symbol-bearing element every card already has.
- An in-progress card's pending-status pill gets a slow diagonal
  shimmer sweep, visually distinct from a published card's calm
  breathing -- "communicates their journey without distracting from
  completed heroes," per the PRD.

Both fully disabled under `prefers-reduced-motion`.

## Files changed

- `packages/numeria-forge/src/numeria_forge/artwork/prompt.py` --
  `_dna_clause()` appearance fields, no-text constraint (Task 1).
- `apps/studio/frontend/src/studios/CharacterStudio/characterProfile.ts`
  -- `HeroMathematicalSignature.mathematicalDomain`,
  `signatureEffectFamily()` (Task 8), `computeHeroTimeline()` reorder/
  relabel (Task 6), `ARTWORK_CATEGORY_LABELS` rewording (Task 7).
- `apps/studio/frontend/src/studios/CharacterStudio/components/HeroBanner/HeroBanner.tsx`
  / `.css` -- per-domain signature effect family wiring + CSS variants
  (Task 8).
- `apps/studio/frontend/src/studios/CharacterStudio/components/HeroIntroduction/HeroIntroduction.tsx`
  / `.css` -- symbol bug fix, "artifact awakens" beat (Task 3).
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx`
  -- threads `heroMathematicalSignature` into `HeroIntroduction`;
  "Hall of Heroes" header rename (Task 10).
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterLibraryCard/CharacterLibraryCard.css`
  -- published-card breathing + ring glow, in-progress shimmer
  (Task 10).

## Declined, with reasons

- **True facial rig** (Tasks 1, 2, 4) -- blinking, eye-tracking,
  smiling, a physical "turn toward the learner" -- no facial rig or
  per-element sprite layers exist to animate a face or pose
  independently of the single portrait image. Reaffirms v3.7.1's own
  Task 5 finding.
- **Ambient music transition** (Task 3) -- no music pipeline exists
  for the Hero Introduction sequence.
- **Pixel-precise / segmented-image hover regions** (Task 4) -- no
  per-image annotation data exists (no coordinates for "the cape" or
  "the face" in a specific generated take); the curated hotspot ring
  from v3.7.1 remains the honest substitute.
- **19 hand-authored per-character mathematical effects** (Task 8) --
  a much larger, un-asked-for content epic; delivered instead as a
  real, 7-family, domain-driven system.
- **"Book cover appearances" / "Story illustrations" / "Behind-the-
  scenes concept art" gallery sections** (Task 7) -- no governed
  Artwork category or relationship exists for any of the three,
  reaffirming v3.7.1's own finding.

These mirror every prior release in this series: real data and real
motion this Foundation actually has, never an invented rig, pipeline,
or fabricated content surface.
