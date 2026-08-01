# The Living Mathematical Universe (v2.0.0)

## What prompted this

A PRD titled "Don't browse heroes. Discover a universe." -- proposing that
the Character Library stop being a grid of cards and become the entrance to
a living cosmos, where every mathematical character is a celestial object
born from the symbol it represents (Detective Derivative as `d/dx`, Captain
Integral as `∫`, Sir Sigma as `Σ`, and so on), and the interface itself
teaches mathematics before a single lesson opens. The PRD names this as a
candidate for Numeria's *defining* experience -- its own GitHub-repository-
explorer, Figma-canvas, Blender-viewport moment.

## Scoping this against what already existed

This is the largest single-pass spec this project has shipped -- 20+
sections spanning cinematic rendering, galaxy clustering, per-symbol
physics-like animation, camera navigation, search-as-discovery, audio, and
explicit 500-1,000+ character performance targets. Two research findings
shaped the scope before any code was written:

- **No mathematical-notation or domain-category field exists on 18 of the
  19 real Character records.** Only Detective Derivative's own entity.yaml
  carries a `mathematicalDomain`/`guild` pair (and it duplicates fields that
  actually belong on its linked Concept, a pre-existing data quirk this
  release didn't touch). Building the galaxy/symbol system therefore
  couldn't read structured Canon data directly -- the same situation
  `theme/characterAccent.ts` already solved for accent color in v0.55: no
  reliable field existed there either, so it ships a curated lookup table
  keyed by a stable identifier with a graceful fallback. `universeProfile.ts`
  follows the identical pattern here, keyed by Character `id` (confirmed:
  only 1 of 19 records has a `slug` field authored at all, so keying by slug
  -- the first, more "readable" design -- would have silently mis-mapped 18
  of 19 characters to the generic fallback; caught and fixed before
  shipping, see Verification).
- **`characters` (19 real records) is nowhere near the PRD's own 500-1,000+
  character stress case**, and this sandbox has no live browser to profile
  real frame rates in either case. The performance mechanisms the PRD asks
  for (viewport culling, LOD-capped animation fidelity) are implemented as
  real, functioning code paths -- not just described -- but their actual
  effect at scale is an honest, documented gap: they were verified to be
  correct and non-breaking at today's roster size (nothing is ever actually
  culled at 19 stars in a 1600x1000 layout), not load-tested at the PRD's
  own target scale.

## Real tensions between the PRD and this codebase's existing architecture

**Canvas2D/WebGL rendering engine.** The PRD's own "GPU-accelerated
animation" and cinematic-camera language reads like a request for a hand-
built render loop. Declined in favor of SVG + CSS `@keyframes`/
`transition`: at a 19-25 character roster, SVG/CSS delivers every
acceptance criterion (per-symbol animation, hover, click, search-driven
dim/focus, cinematic camera movement, constellations, readiness-driven
brightness) with zero JS render-loop code to get wrong, and -- specific to
this sandbox -- it is the only rendering approach whose correctness can
actually be statically reviewed (JSX/CSS) rather than assumed from a raw
pixel-drawing loop with no live browser available to verify it painted
anything at all.

**"Symbol first, portrait hidden until you zoom in."** True DOM-continuous
zoom-transform-into-portrait wasn't attempted; instead, the symbol stays the
star's permanent identity, and a published portrait fades in as a small
inset only on hover/selection -- the PRD's own underlying goal ("students
unconsciously associate Integral = Captain Integral") is served by the
symbol being the *only* thing shown by default, everywhere in the universe,
with the portrait staying a secondary reveal rather than a full identity
swap.

**Book galaxies.** The PRD asks for books to render as a second, larger
tier of galaxy alongside the mathematical-domain galaxies. Declined this
pass: overlaying two independent clustering axes (domain-galaxy position
*and* book-galaxy grouping) in one 2D layout without them fighting for the
same star position needs real design work this pass didn't have room for.
A character's primary Book is surfaced honestly instead, in the hover
tooltip (`Book I · 84% ready`) and available to a future pass's dedicated
Book-galaxy view.

**Audio greeting on hover.** The PRD calls this "optional, muted by
default." Declined for this pass -- browser autoplay policy nuances around
what counts as a user gesture for unlocking audio on hover (as opposed to
click) weren't something this sandbox could verify live, and getting it
wrong silently (audio that never plays, or an unexpected browser warning)
felt worse than an honest gap. VoiceLine data and playback already exist
elsewhere in this Studio (Hero Command Deck's "Hear \[Character]"); wiring
that into hover is a clean, scoped follow-up.

**True per-pixel "cascading light" (∇) and "liquid light flowing" (∫).**
Implemented as CSS approximations (a vertical brightness sweep for
Gradient, an animated drop-shadow pulse for Integral/Derivative) rather than
literal per-pixel shader effects -- documented in `CharacterUniverse.css`
itself as an honest approximation, not a silently lowered bar.

## What shipped

### `universeProfile.ts` (new) -- the data layer

Pure, side-effect-free functions building a deterministic star field from
data the Library grid already computes:

- `IDENTITY_BY_CHARACTER_ID`: a curated symbol/galaxy/animation-style table
  for all 19 real characters, keyed by Character `id` (see above for why
  not `slug`). Graceful fallback (`fallbackIdentity()`) for any future
  character not yet in the table -- initial letter, "Uncharted Space"
  galaxy, `twinkle` animation, never a crash or a silent mis-assignment.
- `computeStarPosition()` / `computeAnimationDelaySeconds()`: hash-derived
  (not `Math.random()`), so a character's star always lands in the same
  spot in the same galaxy, session to session -- the same determinism
  discipline this Foundation's compiler enforces everywhere else.
- `computeStarState()`: turns the Library grid's own real `LibraryCardProfile`
  (Readiness ratio, portrait status, story count, bonds) into brightness
  tier (dim/glow/bright/brilliant), orbit presence (story participation),
  constellation eligibility (real narrative bonds), and voice pulse
  (published, playable VoiceLine) -- every signal here is a real Canon
  fact, none invented to hit a round number.
- `buildUniverseStars()`: the one assembly point, reusing
  `buildLibraryEntityIndex()`/`buildLibraryCardProfile()` CharacterStudio.tsx
  already computes once per roster change -- switching between Universe
  View and Studio View costs nothing extra.
- `cullToViewport()` / `withFidelityTier()`: real, functioning viewport
  culling and LOD-fidelity capping (see Verification for what was and
  wasn't provable at this roster size).

### `components/CharacterUniverse/CharacterUniverse.tsx` + `.css` (new)

The starfield itself -- an SVG panel on a dark, cinematic background
(reusing the exact `#0a0b12`/`#0b0d16` palette `RelationshipGraph.css`
already established in v0.58 for this app's one other "meant to be looked
at" surface). Renders: ~140 decorative background stars (deterministic,
`aria-hidden`); galaxy labels at fixed centroids; every real character as
an interactive star (keyboard-focusable, `role="button"`) with brightness
class, per-symbol animation class, story-participation orbit, voice pulse,
and a portrait inset that fades in on hover/selection; constellation lines
drawn only for the selected character's real narrative bonds; a camera `<g>`
whose SVG `transform` attribute is CSS-transitioned (900ms, a deliberate
exception to this app's normal 180-220ms motion language, same precedent
`RelationshipGraph.css` already set) toward a click or a search match; a
hover tooltip (name, role, Book, readiness %). Nine curated per-symbol
animation styles (`flow`, `sequential`, `pulse-approach`, `rotate`, `loop`,
`cascade`, `particle-curve`, `morph`, `twinkle`) map one-for-one onto every
worked example the PRD itself names (∫ flows, Σ lights up sequentially, lim
pulses as if approaching, π rotates, ∞ circulates, ∇ cascades, f(x)'s
particle rides a CSS `offset-path` curve, Variable's `x → y → z → x` morph
cycles through stacked glyphs via `steps()` keyframes) -- every symbol not
named explicitly in the PRD gets the honest `twinkle` default. Fully
respects `prefers-reduced-motion` (reusing `characterNavigation.ts`'s own
`prefersReducedMotion()`): camera stops transitioning, all
per-symbol/orbit/voice-pulse animation stops, only the first morph glyph
stays visible.

### `CharacterStudio.tsx`/`.css` -- wiring

- New `libraryView` state (`"universe" | "studio"`, defaulting to
  `"universe"` per the PRD's own "the default Character Library is
  replaced" acceptance criterion), with an always-visible two-button toggle
  in the Library header -- Studio View is the exact, unmodified v1.27.0
  casting-room grid, one click away for anyone doing bulk scanning/editing
  rather than discovery.
- `highlightedIds`/`libraryFiltersActive`: derived from the *same*
  `visibleCharacters` the Studio View grid already filters on (search,
  role, readiness, portrait) -- Universe View's "search darkens the
  universe" dimming reuses this one filter result rather than a second,
  parallel implementation that could drift out of sync.
- Selecting a star calls `handleSelectCharacter()`, the exact function
  Library cards already use -- Hero Command Deck reveal, scroll, and focus
  all come from the existing v1.27.1 navigation system unchanged. A star
  click zooms the camera to it first (unless reduced motion is on), then
  hands off to that navigation ~550ms later -- "the camera slowly flies
  toward it, then the Hero Command Deck gracefully appears."

## Verification

`npx tsc -b --force` in `apps/studio/frontend`: clean (exit 0).

Caught and fixed two real issues during this pass, not after: (1) the
`morphCycle` optional field's TypeScript shape initially conflicted with a
`satisfies UniverseStar` assertion when combined with `.filter(...): star is
UniverseStar` -- fixed by assigning it conditionally rather than always
setting the key to `string[] | undefined`. (2) The identity table was
originally keyed by Character `slug` (a more human-readable design) --
re-checked against the real Canon data (`grep "^slug:"` across all 19
`entity.yaml` files) and found only Detective Derivative actually has one
authored; the other 18 would have silently fallen through to the generic
fallback identity, defeating the entire release. Re-keyed to Character `id`
(confirmed present and stable on every record) before shipping, with the
real id-to-character mapping cross-checked against a fresh read of all 19
`entity.yaml` files.

Confirmed via `grep` that the CSS files (`CharacterUniverse.css`,
`CharacterStudio.css`) have balanced braces. Confirmed the exact SVG
`transform`-attribute + CSS-`transition` approach (rather than
`style.transform`) avoids px/user-unit ambiguity, matching how SVG
presentation attributes are documented to interact with CSS transitions.

Not verified, honestly: live rendering in a browser (no browser available
in this sandbox), and behavior at the PRD's own 500-1,000+ character scale
(this Canon has 19 real characters; the culling/LOD mechanisms run
unconditionally and were confirmed to change nothing at today's scale, but
were never exercised against a roster large enough to make them bind).

## Out of scope, declined with reasons

VR, planet exploration, physics simulation, multiplayer collaboration,
procedural storytelling, real-time weather, and dynamic AI conversations
were all explicitly out of scope in the PRD itself. Raw Canvas2D/WebGL
rendering, true continuous zoom-transform portrait reveal, Book-tier
galaxies, hover-triggered audio greetings, and literal per-pixel symbol
shader effects were in the PRD but declined this pass for the reasons
above -- real gaps, not silent omissions.

## Files

- `apps/studio/frontend/src/studios/CharacterStudio/universeProfile.ts` (new)
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterUniverse/CharacterUniverse.tsx` (new)
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterUniverse/CharacterUniverse.css` (new)
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.css`
- `docs/architecture/LIVING_MATHEMATICAL_UNIVERSE.md` (new)
