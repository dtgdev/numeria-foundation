# Hero Signature Portrait System (v3.7.0)

## Vision

Every Numeria hero should have one canonical, instantly-recognizable
portrait -- the image every book, animation, voice introduction,
cinematic sequence, and promotional poster references back to. Before
this release, the Hero Command Deck's portrait panel was governed the
same way as any other Artwork slot (`turnaround`, `expression`,
`pose`, `palette`, `costume`, `prop`) with no dedicated category, no
richer lifecycle beyond plain approved/draft, and a plain "Portrait
Coming Soon" placeholder when nothing was slotted yet.

This release adds a governed `signature_portrait` Artwork category, a
richer seven-stage portrait production lifecycle, a cinematic Hero
Command Deck redesign, ambient "living painting" animation, a
first-visit Hero Introduction sequence, and a governance diagnostic
that flags when a Character's active `CharacterReferenceSet` hasn't
been repointed at a newly published Signature Portrait.

## Scope reconciliation

The PRD's 7 tasks map to existing v1.5.0-v3.6.0 machinery far more
than a fresh read suggests. Reusing it instead of building parallel
systems was the single biggest design decision this release made:

- **Task 2 ("Mathematical Identity Through Visual Storytelling")** is
  already fully solved by `CharacterDna` (v3.6.0) and
  `_dna_clause()` in `artwork/prompt.py` (v1.6.8), which fold DNA's
  `mathematical_symbol`, `mathematical_artifact`, `signature_outfit`,
  `primary_colors`, `symbols`, `cape`, and `weapons` fields into
  *any* portrait prompt automatically, regardless of category. Task 2
  required zero new backend plumbing beyond `signature_portrait`'s own
  category framing text (see below).
- **Task 6 ("Portrait Governance")**'s core mechanic -- "the Signature
  Portrait becomes the reference image everything else derives
  from" -- is already how `resolvePortraitArtwork()`
  (`characterProfile.ts`, v0.52.0) works: it resolves *any* category's
  Artwork as the live Hero Command Deck/Library portrait once
  `portrait_slot && approval_status === "approved"`, with no per-category
  special-casing. Registering `signature_portrait` as a valid category
  was enough to make it eligible for that slot the moment one is
  approved.
- **`CharacterReferenceSet`'s `front_portrait` role** (v1.5.0) is
  exactly the semantic slot Task 6 wants a published Signature
  Portrait to fill -- reused rather than inventing a second "canon
  reference image" concept.

## Task 1 + 2 -- `signature_portrait` category

`ARTWORK_CATEGORIES` (backend `models/artwork_authoring.py`, frontend
`api/artwork-authoring.ts`) gained an eighth value,
`"signature_portrait"`, alongside the existing six plus `turnaround`.
`artwork/prompt.py`'s `build_portrait_prompt()` gained a matching
`category_framing` entry:

> "cinematic hero signature portrait -- the character's one
> definitive, iconic visual identity. Clear view of the character's
> face and signature expression, wearing their canon wardrobe,
> holding or accompanied by their mathematical artifact, their
> signature symbol visible in the frame, rendered in their canon
> color palette with character-appropriate lighting, a confident pose
> that reads their role at a glance, and an atmospheric background
> that visually expresses their mathematical domain rather than a
> plain backdrop"

Verified against real Canon data (Detective Derivative,
`NUM-CHR-000001`): calling `build_portrait_prompt()` with a
`signature_portrait`-category artwork assembles the framing text
correctly alongside the DNA clause (distinctive features, wardrobe,
palette, carried artifact) and the character's own `artwork_prompt`
field, with no changes needed to `_dna_clause()` or
`_composition_clause()`.

`ArtworkGenerationPanel.tsx`'s category `<select>` now labels this
value "Hero Signature Portrait" (instead of the default
title-cased-slug fallback), and is exempted from the Scene Plan
"Not Linked" warning row the same way `turnaround` already is --
Character-level artwork, not Scene-level.

## Task 3 + 4 -- Hero Command Deck redesign + ambient animation

`HeroBanner.tsx`/`.css` (the Hero Command Deck) redesign:

- The portrait panel now carries a `"Hero Signature Portrait"`
  eyebrow label above the frame, replacing the plain "Portrait" one.
- The pending (no approved portrait yet) state no longer shows a bare
  "Portrait Coming Soon" placeholder. It now shows the character's
  `symbol` field (already resolved elsewhere in this app via
  `readText(entity, "symbol")`, e.g. Readiness's "Symbol / Visual
  Design" dimension) at large scale plus the hero's name and role, so
  the empty state still communicates identity instead of reading as a
  broken image.
- The published state gets a `.hero-forge-portrait-symbol-badge` --
  the mathematical symbol rendered as a small glowing badge overlaid
  on the corner of the portrait frame, with a `hero-forge-symbol-glow`
  pulse animation (respecting `prefers-reduced-motion`).

This is the honest scope for Task 4 ("Portrait Animation Layer"):
real, deliberate motion built from Canon fields this app already has
(the existing atmosphere particles, the new symbol-glow pulse, the
existing signature-glow), not literal blinking-eyes/breathing/cape
rigging -- there is no 3D character rig or sprite system anywhere in
this Foundation to animate, and fabricating one for a single glow
effect would be a much larger, un-asked-for system. This mirrors the
precedent `HeroBanner`'s own earlier "living" motion work already set
(v0.60.0's Motion pass): real CSS motion over real data, no invented
rig.

## Task 5 -- Hero Introduction Animation

New component: `HeroIntroduction.tsx` /
`.css` (`CharacterStudio/components/HeroIntroduction/`). A staged,
skippable overlay that plays once per Character (persisted per-id in
`localStorage`, mirroring the same durability pattern
`StudioContext`/`FocusCosmosShell` already use), gating the
interactive Hero Command Deck the first time a hero is selected:

1. **veil** -- fade to a dark, accent-tinted backdrop.
2. **narrator** -- an animated on-screen caption line, "Meet
   {name}, {role}...".
3. **materialize** -- the portrait (or, if none is published yet, the
   glowing mathematical symbol) fades and scales into frame.
4. **speaking** -- the hero's real primary VoiceLine plays via the
   same `<audio>` mechanism `HeroBanner`'s own "Hear {name}" control
   already uses; if no audio take exists yet, the signature quote and
   voice fallback text are shown instead for a fixed reading window.

Only after this sequence completes (or the learner clicks "Skip
Introduction") does `onComplete()` fire and the real, interactive
`HeroBanner` becomes reachable -- `CharacterStudio.tsx` renders the
overlay as a sibling on top of the already-mounted `HeroBanner` inside
the same `.character-hero-arrival-target` wrapper, gated by
`showHeroIntroduction` (set from `hasSeenHeroIntroduction(character.id)`
on selection).

**Declined, with reason:** a synthesized *narrator* voice track. This
Foundation has a real per-character voice pipeline
(`numeria_forge.generation` / OpenAI TTS), but no narrator-voice actor
or narration-generation pipeline exists anywhere in it (the closest
prior art, v0.73.0's Book narration, generates in a *character's*
voice, not a narrator's). Fabricating narrator audio for this one
sequence would mean inventing a second voice-generation surface this
release didn't otherwise touch. The "narrator speaks" beat is
therefore real, animated on-screen text; the hero's own voice line
that follows it is real audio.

## Task 7 -- Portrait Readiness / lifecycle

New `computePortraitLifecycle()` in `characterProfile.ts`, layered
*alongside* (not replacing) the existing 14-dimension
`computeReadiness()` engine from v1.25.0. Replacing that engine's
`portrait` dimension outright would have meant re-deriving every
consumer of its status enum (the Overview tab's Readiness card,
Library filters, `readinessAttention`) for a narrower, portrait-only
concept -- out of scope for what this PRD actually asked for. Instead
this is a second, portrait-focused view over the same underlying
`artworks` data:

1. **DNA Complete** -- the character has a resolvable Character DNA.
2. **Signature Portrait Draft** -- a `signature_portrait` Artwork
   record exists (any approval status).
3. **Signature Portrait Approved** -- one is `approval_status:
   approved`.
4. **Signature Portrait Published** -- one is both `approved` and
   `portrait_slot: true` (i.e. it's live as the character's portrait).
5. **Animation Reference Ready** / 6. **Voice Reference Ready** / 7.
   **Story Reference Ready** -- whether the published portrait's
   character has, respectively, an approved `CharacterAppearance` /
   `CharacterReferenceSet` (animation continuity), a published primary
   VoiceLine take (voice), and at least one Scene appearance (story).

Rendered as a new "Portrait Lifecycle" chip in the Hero Command Deck's
readiness strip, after the existing voice-line chip.

## Task 6 -- Portrait Governance

Reused `CharacterReferenceSet`'s existing `front_portrait` role
(v1.5.0) as the "visual source of truth" slot Task 6 asks for, rather
than inventing a second reference-image concept. New opt-in WARNING
diagnostic in `CharacterReferenceSetValidator`
(`reference-set.stale-signature-portrait`): for each Character with a
published, portrait-slot `signature_portrait` Artwork, checks whether
that Character's single active `CharacterReferenceSet`'s
`front_portrait` role points at one of that Artwork's *published*
takes. If not, it warns -- surfacing the "someone approved a new
Signature Portrait but didn't repoint the reference set governing
future generation" gap without ever auto-rewriting the reference set
(the same "resolver enforces the floor, validator warns about
quality" split this validator module already follows for every other
check in it).

Verified against real Canon data: with no `signature_portrait`
Artwork present, the new diagnostic correctly never fires (zero false
positives against the real Foundation). With a synthetic published,
portrait-slot `signature_portrait` Artwork injected in-memory for
Detective Derivative (whose real, active `NUM-CHARREF-000001`
reference set still points its `front_portrait` role at the older
turnaround take), the diagnostic fires exactly once with the expected
message.

## Files changed

- `apps/studio/backend/app/models/artwork_authoring.py` --
  `signature_portrait` category.
- `apps/studio/frontend/src/api/artwork-authoring.ts` -- mirrored
  category constant.
- `packages/numeria-forge/src/numeria_forge/artwork/prompt.py` --
  `signature_portrait` category framing text.
- `packages/numeria-forge/src/numeria_forge/domain/canon/validation/character_reference_set.py`
  -- `reference-set.stale-signature-portrait` diagnostic.
- `apps/studio/frontend/src/components/authoring/ArtworkGenerationPanel/ArtworkGenerationPanel.tsx`
  -- category label + Scene Plan exemption.
- `apps/studio/frontend/src/studios/CharacterStudio/characterProfile.ts`
  -- `computePortraitLifecycle()` + supporting types.
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx`
  -- `portraitLifecycle` wiring + `HeroIntroduction` first-visit gating.
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.css`
  -- `position: relative` on the Hero wrapper for the intro overlay.
- `apps/studio/frontend/src/studios/CharacterStudio/components/HeroBanner/HeroBanner.tsx`
  / `.css` -- portrait panel redesign, symbol badge, lifecycle chip.
- `apps/studio/frontend/src/studios/CharacterStudio/components/HeroIntroduction/HeroIntroduction.tsx`
  / `.css` -- new first-visit introduction sequence.

## Declined, with reasons

- **Synthesized narrator voice audio** (Task 5) -- no narrator-voice
  pipeline exists in this Foundation; a real, animated on-screen
  caption is the honest substitute. See "Task 5" above.
- **Literal blink/breathe/cape-physics rigging** (Task 4) -- no 3D
  character rig or sprite animation system exists to drive; real CSS
  motion over real Canon fields (symbol glow, existing atmosphere/
  signature-glow) is the "living painting" this release actually
  ships.
- **Replacing the 14-dimension readiness engine's `portrait`
  dimension** (Task 7) -- would have forced every existing consumer of
  that status enum to be re-derived for a narrower concept; a second,
  additive `computePortraitLifecycle()` view was the lower-blast-radius
  choice.
- **Auto-rewriting `CharacterReferenceSet.front_portrait`** on
  Signature Portrait publish (Task 6) -- every other diagnostic in
  `CharacterReferenceSetValidator` only warns, never auto-fixes;
  auto-rewriting canon on someone else's behalf would break that
  established convention for this one check alone.
