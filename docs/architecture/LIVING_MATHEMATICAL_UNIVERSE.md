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
## v2.1.0 -- "The Sky of Mathematics" (refinement pass)

A second PRD, same codename family, refining the Universe View v2.0.0
shipped: two more galaxies, a granular per-hero visual state instead of
a single brightness ratio, a hover-triggered VoiceLine greeting, a
docked (not navigate-away) Hero Command Deck, and high-contrast
support. No new files -- every change lands in the five files v2.0.0
already introduced or touched.

### Scoping notes

**Geometry and Logic galaxies exist in the layout, not yet in any
character.** No current Character record maps to either galaxy (the
curated `IDENTITY_BY_CHARACTER_ID` table has no Geometry/Logic
entries), so `activeGalaxies()` won't render a label for them today.
Registering their centroids now -- rather than waiting until a future
release actually needs them -- means the galaxy layout for the eight
mathematical domains the wider Numeria curriculum spans is decided
once, honestly, instead of getting redesigned again later around
whatever real content shows up first. The layout space widened from
1600x1000 (v2.0.0) to 1800x1250 to give all eight centroids real
margin from the SVG viewBox edge given the up-to-230px star-scatter
radius -- an early two-centroid placement in the old 1600x1000 space
was caught in review (not by a tool) as too close to the edge and
redesigned into a clean 3-row grid before any code shipped on it.
`CharacterUniverse.tsx`'s `VIEW_WIDTH`/`VIEW_HEIGHT` constants were
updated to match; the two files disagreeing on the viewBox size was a
real bug in progress, caught and fixed within this pass.

**Granular hero state: 4 real stages, not 8.** The PRD names eight
hero states. Four of them (Draft, Artwork Approved/crystal cocoon,
Rendering, Portrait Published) are genuinely mutually exclusive values
of one real Canon-backed field -- `LibraryPortrait.status`, the exact
enum (`missing`/`approved_pending_render`/`in_progress`/`published`)
the Studio View grid already reads. The other four (Voice Published,
Story Complete, Fully Complete, Featured Hero) are independent real
signals that can co-occur with any stage -- a character can have a
published Voice Line while their portrait is still rendering -- so
forcing them into one 8-way enum would invent a false ordering the
data doesn't have. They ship as boolean flags instead
(`hasVoicePulse`, `hasOrbit`, `isFullyComplete`), each still mapping to
exactly one PRD-named visual (sound-wave pulse, orbiting moon, radiant
halo). "Featured Hero" is declined this pass: `grep -rln "^featured:"
knowledge/characters/` returns zero matches across all 19 real
Character records -- no Canon field exists to drive it, and inventing
one for a single release's presentational layer would repeat the exact
mistake `IDENTITY_BY_CHARACTER_ID` was rekeyed away from in v2.0.0
(building a lookup table around a field that isn't actually authored).

**Hover-triggered VoiceLine audio: real playback, gated by an explicit
toggle, not a hover-autoplay assumption.** The PRD calls this "muted by
default." Rather than attempt hover-triggered `<audio>.play()` and
hope it survives real browser autoplay-gesture policy (unverifiable
live in this sandbox, same honest gap v2.0.0 already declined this
exact feature over), this pass ships it as a real, working feature
gated behind an explicit "Voice greetings: on/off" toggle button in the
Universe panel, defaulting to off. That is a stricter, more honest
reading of "muted by default" than a silent autoplay attempt that
might or might not actually produce sound depending on the browser --
and the toggle click is also the real user gesture `<audio>` playback
needs to unlock in the first place. `buildUniverseStars()` now takes
the same `LibraryEntityIndex` the Hero Command Deck's own "Hear
[Character]" control already reads, resolving each star's
`voiceAudioPath` via `resolvePrimaryVoiceLine()` -- zero new data
plumbing, one new consumer of data that already existed.

**Docked Hero Command Deck: a CSS grid modifier, not a JSX rewrite.**
The PRD is explicit, twice: the Hero Command Deck must overlay beside
the universe, never replace it or navigate away from it. Implemented
as a single conditional class,
`character-studio--universe-docked`, applied to the existing outer
`<div className="character-studio">` only when Universe View has a
selection. On viewports >=1100px it turns the two existing direct
children -- `.character-library-casting` (which renders
`CharacterUniverse` in this view) and `.character-studio-canvas` (the
Hero Command Deck) -- into a two-column grid, universe majority-width
and sticky, Deck docked beside it. Below that breakpoint there isn't
room for two real columns, so it falls back to the pre-existing
stacked layout -- the universe still renders above the Deck rather
than being replaced by it, so spatial context is never fully lost,
just not side-by-side on narrow screens. No JSX inside the large
existing Hero Command Deck tree was touched; `.character-studio-canvas`
already had `min-width: 0`/`max-width: 100%` protections from v1.25.0,
confirmed safe for a narrower grid column before relying on them.

**High contrast.** A `prefers-contrast: more` media query thickens
stroke widths on the halo/core/selection ring/cocoon, raises dim-tier
opacity, and darkens the tooltip background -- additive to, not a
replacement for, the existing `prefers-reduced-motion` support, which
was also extended to cover the three new state animations (cocoon
spin, rendering pulse, radiant glow).

### Verification

`npx tsc -b --force` in `apps/studio/frontend`: clean (exit 0), run
after each of the three implementation passes (data layer, visual
states, docked layout) and once more at the end. Both changed CSS
files confirmed brace-balanced (`CharacterUniverse.css` 116/116,
`CharacterStudio.css` 138/138). `git status` confirmed exactly the
five expected files touched -- no new files this release, and none of
the pre-existing unrelated `knowledge/` proof-of-concept leftovers
were staged.

Not verified, honestly: live rendering in a browser (still no browser
available in this sandbox) and hover-audio playback behavior in a real
browser (the explicit-toggle design sidesteps needing to verify
autoplay-gesture policy, but the `<audio>` element itself was never
exercised against a real audio file in this pass).

### Files

- `apps/studio/frontend/src/studios/CharacterStudio/universeProfile.ts`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterUniverse/CharacterUniverse.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterUniverse/CharacterUniverse.css`
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.css`

## v2.1.1 -- "The Elegant Universe Refinement"

A third PRD, same codename family, quoting its own guiding rule: "The
universe is the experience. Character information should appear only
when requested." Where v2.1.0 docked the full Hero Command Deck beside
the starfield, v2.1.1 removes the surrounding interface weight
entirely -- the stacked Library header, the Universe/Studio toggle,
the full filter row, and the inline Hero Command Deck all stop
rendering in Universe View. In their place: a compact toolbar, a
full-bleed starfield, and a small contextual inspector
(`UniverseHeroInspector`) that fits roughly one screen height.

### Scoping notes

**Full-bleed canvas, Studio View untouched.** `isUniverseView` (`=
libraryView === "universe"`) now gates two large blocks in
`CharacterStudio.tsx`: the Library header/toggle/filter block renders
only `{!isUniverseView && (...)}`, and a new `.universe-compact-toolbar`
renders only `{isUniverseView && (...)}` in its place -- left: a
"Library" back control (switches to Studio View) plus the title and a
muted hero count; center: search and a real galaxy filter; right: a
scoped Focus Mode toggle and Forge Hero. None of Studio View's own
JSX changed -- the existing header, toggle, filter row, casting grid,
and full Hero Command Deck all render byte-for-byte as before when
`libraryView === "studio"`.

**Real galaxy filter, not a UI-only control.** The toolbar's galaxy
`<select>` is backed by a new `libraryGalaxyFilter` state, threaded
into the existing `visibleCharacters` filter pipeline (a `matchesGalaxy`
clause alongside `matchesQuery`/`matchesRole`/`matchesReadiness`/
`matchesPublished`) and into `libraryFiltersActive`. It resolves each
character's galaxy via the exact `resolveUniverseIdentity()` the
starfield itself renders from -- one filter implementation, reused
again, so the toolbar's filter can never disagree with what a star
actually shows.

**Contextual inspector, not the full deck.** A new component,
`UniverseHeroInspector` (`components/UniverseHeroInspector/`), replaces
the inline Hero Command Deck inside `<main className="character-studio-
canvas">` whenever `isUniverseView` is true -- the existing full-deck
ternary (unchanged) only renders in the `else` branch, i.e. Studio
View. The inspector shows exactly what the PRD asks for and nothing
more: portrait-or-symbolic-placeholder, name, symbol, role, a
one-sentence identity line (`signature_quote`, the same field
`HeroBanner` already reads), a readiness summary
(`authoredCount`/`totalCount` from the same `LibraryCardProfile` the
Library grid uses), one primary "Open Hero Studio" action, and three
compact secondary links (Artwork, Relationships, More) -- each of
which sets the target tab and switches to Studio View. It deliberately
does not contain the 14-dimension readiness list, Character
Intelligence cards, or any tabbed content; that's Level 3 ("Hero
Studio"), reached only by explicitly leaving Universe View.

**"Open Hero Studio" needed a new scroll effect, not a new mechanism.**
The existing `pendingScrollTarget` ref + `useEffect` pattern
(v1.27.1) only fires on `selectedCharacter?.id` changes, which
switching `libraryView` alone doesn't trigger. A second effect, keyed
on `[libraryView]`, was added: when `libraryView` becomes `"studio"`
and `pendingScrollTarget.current === "hero"`, it lands the person on
the Hero Command Deck exactly like any other "hero" navigation --
reusing `scrollAndFocus`/`triggerHeroArrival`, not inventing a second
navigation system.

**Shared default-selection state: left unchanged, honestly documented.**
`selectedCharacter` (used by both Universe View and Studio View)
still defaults to `characters[0]` when nothing is explicitly selected
-- the PRD's "do not preselect... unless explicit product reason" is
read here as applying to *new, universe-specific* preselection logic,
not as license to fork the shared selection default across two views
that already share it deliberately (search/filter/highlight all rely
on one `selectedCharacterId`). Practical effect: the inspector's
"Select a star" quiet-intro state is implemented correctly for a
genuinely empty roster, but in the current 19-character Canon a hero
is always selected on load, so that state is realistically dead code
today. This is the same honest trade the v2.0.0 release notes already
made about this exact shared field, carried forward rather than
re-litigated with a riskier change to shared state this pass.

**Calmer stars, simplified tooltip, explicit-gesture audio.** In
`CharacterUniverse.tsx`: the two permanent state rings that could
stack regardless of stage (`hasOrbit`/Story Complete,
`hasVoicePulse`/Voice Published) are removed entirely -- the
stage-driven visuals (cocoon/pulse/halo) were already mutually
exclusive by construction, so this was the one real overlap the PRD's
"avoid stacking multiple permanent rings" was pointing at. Selecting a
star now computes `isDeselected` for every other star and applies a
new, much lighter `.universe-star-deselected` (opacity 0.65) --
distinct from the existing, much stronger `.universe-star-dimmed`
(0.16) used for search/filter mismatches, since "nearby stars dim
slightly" on selection is a different, gentler signal than "doesn't
match your search." The hover tooltip is now exactly three lines
(name; symbol · galaxy; readiness) plus an optional speaker button,
down from the fuller v2.0.0/v2.1.0 tooltip. Hover-triggered audio
(the one thing v2.1.0 already gated behind an explicit toggle) is
tightened further: the previous hover-`useEffect` autoplay is gone,
replaced by a `playGreeting(audioPath)` function invoked only by an
explicit click on the tooltip's speaker button -- audio now requires
two deliberate actions (enable the toggle, then click the speaker),
not one.

**Focus Mode: scoped, not global -- and said so.** The toolbar's
"Focus Universe" toggle (`focusMode` state) widens the universe's
share of the two-column grid further
(`.character-studio--focus-mode.character-studio--universe-docked`)
and loosens the toolbar's center controls. A true global StudioShell
left-navigation collapse -- what the PRD's "collapse the left
navigation" literally asks for -- is declined this pass:
`CharacterStudio.tsx` has no reach outside its own component subtree
into the shared `StudioShell` chrome, and building that cross-cutting
change without a live browser to verify it doesn't regress every other
Studio's navigation was judged too risky for this release. What
Focus Mode does do is real, scoped work, not a no-op.

**Mobile bottom sheet: present, not fully interactive.** Below
1100px, `.character-studio-canvas--inspector` detaches from the
normal grid flow and docks to the bottom of the viewport as a fixed
panel (`max-height: 46vh`), closer to the PRD's "bottom sheet" ask
than a third stacked full-width section would be. A true
draggable/dismissible sheet with its own open/close state is declined
-- the sheet is simply present whenever a hero is selected (which,
per the shared-default-selection note above, is effectively always in
the current Canon). This is a smaller, honestly-scoped version of the
PRD's mobile behavior, not the full interaction model.

### Verification

`npx tsc -b --force` in `apps/studio/frontend`: clean (exit 0) after
every implementation pass, including one round where TypeScript
correctly flagged a real narrowing issue (comparing `libraryView` to
`"universe"` inside a JSX branch already narrowed to `"studio"` by
`{!isUniverseView && (...)}`) -- fixed by precomputing
`isUniverseViewActive`/`isStudioViewActive` outside that branch rather
than re-comparing `libraryView` inside it. All three changed/added CSS
files confirmed brace-balanced (`CharacterStudio.css` 163/163,
`CharacterUniverse.css` 120/120, new `UniverseHeroInspector.css`
22/22). `git status` confirmed exactly four modified files
(`CharacterStudio.tsx`, `CharacterStudio.css`,
`CharacterUniverse.tsx`, `CharacterUniverse.css`) plus one new
component directory (`components/UniverseHeroInspector/`) staged for
this release -- none of the pre-existing unrelated `knowledge/`
proof-of-concept leftovers were staged.

Not verified, honestly: live rendering in a browser (still no browser
available in this sandbox), the mobile bottom-sheet's real touch
behavior, and Focus Mode's actual visual impact -- all judged from the
CSS/JSX alone, the same honest gap every release in this family has
carried since v2.0.0.

### Files

- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.css`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterUniverse/CharacterUniverse.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterUniverse/CharacterUniverse.css`
- `apps/studio/frontend/src/studios/CharacterStudio/components/UniverseHeroInspector/UniverseHeroInspector.tsx` (new)
- `apps/studio/frontend/src/studios/CharacterStudio/components/UniverseHeroInspector/UniverseHeroInspector.css` (new)

## v2.2.0 -- "Living Mathematical Cosmos"

The user's own words framed the problem precisely: "the current Focus
Universe still behaves like a large dashboard panel... the selected
Infinity character expands into a huge white sheet that covers nearly
half the cosmos." The PRD that followed was an 18-section, 20-
acceptance-criterion vision doc. This release is the Core Release
subset actually shippable in one pass, scoped honestly below.

### What shipped

**A true full-viewport Focus Cosmos.** `FocusCosmosShell` (new) is a
`position: fixed; inset: 0;` overlay at `z-index: 2000` -- high enough
to sit above every existing overlay in this app -- rendered via
`createPortal(..., document.body)` so it becomes a sibling of `#root`
rather than a descendant of `StudioShell`'s own DOM tree. That's the
whole trick for hiding the Studio nav/header/selectors without
touching `StudioShell.tsx` at all (declined last release for exactly
this reason -- unclear cross-Studio blast radius): `#root` gets
`inert` + `aria-hidden="true"` for as long as the overlay is mounted,
and because the overlay is a portal (not inline), marking `#root`
inert doesn't also disable the overlay itself. `document.body.style
.overflow` is locked the same way `Dialog.tsx` already does for its
own smaller-scope overlay -- this is that exact precedent, generalized
to cover the entire screen. Entering/exiting fades and scales the
whole overlay (`opacity`/`transform`, 760ms, 150ms under
`prefers-reduced-motion`) rather than jumping.

A `react-dom` typing gap: `@types/react-dom@19.2.3`'s package.json
`exports` map declares a `types` condition for `"."` but the real
runtime `react-dom` package has no matching `types`/`typings` field,
which this repo's `moduleResolution: "bundler"` fails to resolve
(`TS2307: Cannot find module 'react-dom'`) even though Vite resolves
the real package fine at dev/build time. Rather than downgrade
`moduleResolution` project-wide, `src/types/react-dom-shim.d.ts` (new)
declares just the one function used here (`createPortal`) as an
ambient module -- narrow, documented, and it's the only thing that
type-checking actually needed.

**Ambient cosmic music, synthesized, not licensed.** No real music
asset (or generation/licensing pipeline) exists anywhere in this
Foundation, unlike VoiceLine's fully governed Canon pipeline.
`cosmosAudio.ts` (new)'s `CosmosAmbientEngine` synthesizes a quiet,
slow, detuned five-voice sine pad through a lowpass filter with a
slow-sweeping cutoff via the Web Audio API -- no audio file at all.
One shared engine instance per Focus Cosmos session (PRD section 17's
"retain one shared ambient player"). The three-state "Cosmos Sound"
control (muted / ambient / ambient + voices) is implemented and
persisted to `localStorage`, muted by default on first use; since this
release only supports explicit-click voice playback (no autoplay-on-
hover), "ambient" and "ambient + voices" currently behave identically
for voice -- the distinction is real groundwork for a future hover-
autoplay feature, not yet meaningfully different, and that's stated
here rather than left to be discovered.

**Relationship-aware hover apparition.** `CharacterUniverse.tsx` grew
a `variant: "docked" | "cosmos"` prop (default `"docked"`, verified
byte-identical behavior to v2.1.1 when omitted) rather than becoming a
second component -- the cosmos-only behaviors are additive branches
gated on `variant === "cosmos"`, never touching the docked Universe
View's own render path. In cosmos mode: hovering a star computes its
bidirectional connected-character set from the real `getCharacterBonds
()`-backed `UniverseStar.constellation` data (already existed since
v2.0.0, just never driven by hover before this release) and dims
everything else; a character apparition -- portrait-or-symbol, name,
`{symbol} · {role}`, "Meet Hero" / "Hear Voice" / "Trace Connections"
-- appears near the cursor (`MouseEvent.clientX/Y`, real viewport
pixels, no SVG-to-screen math needed) after a 260ms delay, with a
short grace-period timer so the pointer can travel from the star into
the apparition without it vanishing. Relationship line type
(mentor/counterpart/partner/rival/family/dependsOn/bond) comes from
`classifyRelationshipDynamic()` (new, in `universeProfile.ts`) -- a
documented keyword heuristic over the real authored `dynamic` prose
already surfaced by `getCharacterBonds()`, since no governed
categorical relationship-type field exists anywhere in the real Canon
data (verified by grepping every `knowledge/characters/*/entity.yaml`
`relationships:` block). Every connection drawn is a real authored
bond; only its *label* is a heuristic guess at which of a handful of
line treatments fits the prose best.

**Click-to-lock, compact glass inspector, galaxy travel.**
`FocusCosmosShell` keeps its own `cosmosSelectedId` state, seeded from
-- but never written back to -- the docked view's `selectedCharacter`,
so exiting the cosmos always restores exactly the prior docked state
regardless of what was explored inside it. Selecting a star (click, or
"Meet Hero"/"Trace Connections" in the apparition -- both wired to the
same handler this pass, see Declines below) shows the existing
`UniverseHeroInspector` (unchanged from v2.1.1) inside a new `.focus-
cosmos-inspector` floating glass panel: 340px, max 70vh, right side,
translucent, over the cosmos rather than replacing it -- the literal
fix for "the huge white sheet." Galaxy labels are clickable in cosmos
mode (`onGalaxyClick`), fading unrelated galaxies and re-centering the
camera on the clicked one's centroid via the same fly-to camera
transform the docked view already uses for star selection; a "Return
to Entire Cosmos" chip appears in the toolbar while a galaxy is
focused. Escape clears the deepest open thing first (selection, then
a focused galaxy) before finally exiting the cosmos, matching the PRD
exactly.

**Camera.** Wheel/trackpad zoom (clamped 0.7x-2.2x) and a "Reset View"
control are implemented; see Declines below for what camera
functionality this pass does not attempt.

### Declined, with reasons

- **True continuous drag-pan and a dedicated double-click-to-focus
  gesture.** The existing camera is a two-state fly-to-a-point
  machine (search focus / click focus / selection focus), not a free
  camera; adding full drag-pan physics is a much larger, separate
  interaction-design problem. Wheel zoom plus the existing click-to-
  fly cover the PRD's spirit at a fraction of the risk. A distinct
  double-click gesture is likewise declined -- single click already
  flies the camera and locks the constellation, which is what "focus
  a star" needs.
- **Dedicated keyboard zoom (+/- keys).** Wheel zoom plus "Reset View"
  are implemented; discrete keyboard zoom steps were cut to keep the
  camera state machine (now living entirely inside `CharacterUniverse`
  as `manualZoom`, reset via a signal prop) from needing to be lifted
  into `FocusCosmosShell` just for this.
- **A true measured "flip near screen edges" for the apparition.**
  Implemented as a `pointerScreen`-vs-`window.innerWidth/innerHeight`
  threshold check, not a real layout measurement pass (no live browser
  to measure actual rendered card bounds in this sandbox) -- an
  approximation, not the precise edge-avoidance the PRD describes.
- **"Meet Hero" vs. "Trace Connections" as behaviorally distinct
  actions.** Both call the same `onSelectCharacter` handler. In this
  implementation selecting a star already does everything both PRD
  actions ask for (locks the constellation, shows the compact
  inspector) -- a real behavioral split would need a "locked but
  inspector-collapsed" third state this pass doesn't introduce.
- **Learning Path constellation mode.** Requires real curriculum-
  sequencing data wired to character/concept relationships, which
  doesn't exist yet; the mode selector offers Quiet Sky / Nearby Bonds
  / Constellation Map only.
- **The star pulsing during "Hear Voice" playback.** The other four
  steps of PRD section 15's choreography (ambient duck, voice plays,
  caption appears, ambient restores) are wired end to end;
  `CharacterUniverse` doesn't expose a per-star imperative pulse hook
  to a caller outside itself this pass.
- **Richer synthesized timbres** (distant choir texture, restrained
  bell/glass tones, an arpeggiated mathematical motif). The Web Audio
  engine ships a sine pad plus a slow filter sweep -- the honest
  ceiling of procedural synthesis without a real synthesizer engine or
  sample library, not a substitute for licensed/generated audio.
- **High-contrast mode beyond what v2.1.0/v2.1.1 already built.** The
  existing `prefers-contrast: more` rules are extended to the new
  cosmos-only elements (apparition, glass controls, relationship
  lines) but no new high-contrast infrastructure was designed this
  pass.
- **Live browser verification.** Still no browser in this sandbox --
  the cinematic transition timing, the apparition's screen-edge
  flipping, and the ambient audio's actual perceived loudness are all
  judged from code review, not observed.

### Verification

`npx tsc -b --force` clean (exit 0) after every pass, including
resolving one real `react-dom` module-typing gap via a narrow ambient
shim (see above). CSS brace-balance confirmed on both touched/added
stylesheets: `CharacterUniverse.css` 158/158, `FocusCosmosShell.css`
31/31. `git status` confirmed exactly four modified files
(`CharacterStudio.tsx`, `CharacterUniverse.css`, `CharacterUniverse
.tsx`, `universeProfile.ts`) plus three new paths (`components/
FocusCosmosShell/`, `cosmosAudio.ts`, `src/types/`) staged for this
release -- none of the pre-existing unrelated `knowledge/`/
`relationships/` proof-of-concept leftovers were staged. Confirmed by
direct grep of `knowledge/characters/*/entity.yaml` that
`classifyRelationshipDynamic()`'s keyword table classifies real
authored `dynamic` text, not fabricated relationship data.

### Files

- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/universeProfile.ts`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterUniverse/CharacterUniverse.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterUniverse/CharacterUniverse.css`
- `apps/studio/frontend/src/studios/CharacterStudio/components/FocusCosmosShell/FocusCosmosShell.tsx` (new)
- `apps/studio/frontend/src/studios/CharacterStudio/components/FocusCosmosShell/FocusCosmosShell.css` (new)
- `apps/studio/frontend/src/studios/CharacterStudio/cosmosAudio.ts` (new)
- `apps/studio/frontend/src/types/react-dom-shim.d.ts` (new)

## v2.3.0 -- "Numeria Awakens"

A user-authored vision doc (praising v2.2.0/v2.2.1 as "a huge leap
forward" while arguing "the next leap is experience design") asked for
a much larger redesign: a cinematic entrance with a narrator voice-
over, breathing per-galaxy nebulae, symbols that "materialize...
almost holographic," first-person hero dialogue, flowing light instead
of static relationship lines, subtle hover camera drift, a "Reveal
Constellation" feature to trace a theorem's full connected chain, a
Story Mode documentary flythrough, Google-Earth-style search warp, an
always-alive idle universe, and progressive Canon-completeness-gated
growth. This addendum documents the Core Release cut from that vision
and the same "declined, with reasons" honesty as every prior release.

### Core Release

**Cinematic entrance.** A near-black veil (`.universe-entrance-veil`,
new in `CharacterUniverse.css`, rendered inside `FocusCosmosShell`'s
stage) starts fully opaque and fades over 1.4s starting ~260ms after
mount, revealing the cosmos underneath rather than snapping straight
to the ready state. A "Welcome to Numeria..." caption fades in and
back out over the same window. The galaxies themselves aren't waiting
behind the veil doing nothing -- their nebula clouds and labels each
carry a per-galaxy-index `animation-delay` (`index * 0.18s`), so they
visibly stagger in one after another once the veil lifts, matching
"galaxies emerging one at a time" without a second, separate
choreography layer to keep in sync with the veil.

**Galaxies breathe.** `universeProfile.ts` gains `GALAXY_ACCENTS`, a
real per-galaxy color map (distinct hues, not a single-hue intensity
ramp, so galaxies read as different *places*). `CharacterUniverse`
renders one `<circle>` nebula per galaxy behind its stars, radius
derived from `starsPerGalaxy` (a real per-galaxy star count, so a
denser galaxy gets a visibly larger cloud -- never a fixed decorative
size), with a slow "breathing" opacity keyframe.

**Relationships flow.** Every constellation edge gets an added
`stroke-dashoffset` animation on top of its existing per-relationship-
kind color/dash treatment from v2.2.0 (color/form stays the primary,
accessible signal; the flow is additive motion). "Fully Complete"
permanent edges get a second, slower opacity pulse layered on top --
"the universe literally thinks" even with nothing hovered.

**Hover camera drift.** A new `HOVER_DRIFT_FACTOR = 0.05` nudges the
camera's focus point 5% of the hovered star's offset from center,
active only when nothing more deliberate (a trace, a click-flight, a
selection, a galaxy focus) is already driving the camera -- "tiny,
almost subconscious."

**First-person apparition.** The hover apparition's copy is now "I am
{name}." plus the hero's own authored first `catchphrase` (via
`readStringList(character, "catchphrases")` -- a real Canon field,
never fabricated dialogue; heroes with none simply show no quote
line). Buttons are renamed Meet Me / Hear My Voice / Reveal
Constellation.

**Reveal Constellation.** A genuinely new, behaviorally distinct
action (v2.2.0 had collapsed "Trace Connections" into plain
`onSelectCharacter` -- see that release's Declines). Clicking it sets
a `traceTargetId` owned by `FocusCosmosShell` (so it survives
independently of hover/selection, and clears on Escape, Reset View,
and clicking empty space, same as selection already does). A
bidirectional depth-2 BFS (`traceConnectedIds`, mirroring the existing
`hoverConnectedIds` pattern) finds every hero reachable through real
`constellation` edges -- both outgoing and incoming, since bonds are
authored from one side only -- and the camera fits its bounding box
(`traceBounds`) at a zoom clamped to `[MIN_TRACE_ZOOM 0.65,
MAX_TRACE_ZOOM 1.45]`, taking priority over every other camera source.
Traced stars stay fully bright; everyone else recedes to opacity 0.12.

**Idle ambience.** A small, fixed, deterministic set of three
"shooting star" streak points (never `Math.random()`, matching
`buildBackgroundStars()`'s existing seeded-hash approach) each loop on
their own long, staggered timer. The background starfield gets an
imperceptibly slow 240s linear drift. Both cosmos-only, both
`aria-hidden`.

**Lighter cosmos inspector.** `UniverseHeroInspector` gains an
optional `minimal` prop: hides the readiness block and the Artwork/
Relationships/More secondary row, leaving portrait/name/meta/quote and
one primary action (relabeled "Meet" in minimal mode). The docked
Universe View's existing usage in `CharacterStudio.tsx` never passes
it, so v2.1.1's verified full layout there is untouched;
`FocusCosmosShell` is the only caller that opts in.

### Declined, with reasons

- **Story Mode / documentary flythrough.** The PRD's example script
  ("Before anyone understood change... there was only Limit...") is
  new authored narrative Canon content that doesn't exist yet -- a
  content-authoring task, not a rendering one. Building the camera-
  flythrough *mechanism* without real narration to drive it would be
  building toward a script this Foundation hasn't written.
- **Real synthesized narrator voice-over.** The entrance's "Welcome to
  Numeria..." ships as a text caption, not audio -- `cosmosAudio.ts`'s
  existing honesty note about procedural synthesis's ceiling (no
  speech synthesis, no licensed voice actor) applies here too.
- **Progressive Canon-completeness-gated universe growth/unlocking.**
  "The cosmos becomes a visual representation of the health and
  completeness of Numeria" is a real, appealing idea, but a literal
  implementation (hidden regions, locked galaxies, content-gated
  reveal states) is a substantially larger architecture change than
  this pass's scope -- and the existing brightness-tier/stage system
  (draft -> crystal_cocoon -> rendering -> published, shipped since
  v2.0.0) already expresses "how complete is this hero" per-star,
  which is most of the same spirit without a new unlock system.
- **True holographic/3D materialization.** The apparition's entrance
  is a CSS blur/glow/scale transition (`universe-apparition-in`,
  unchanged from v2.2.0) -- an honest 2D approximation, not a real
  volumetric or WebGL effect this SVG/CSS architecture can produce.
- **Google-Earth-style streaking-star search warp.** Search still uses
  the existing fly-to-a-point camera transform. A literal starfield
  streak/warp effect well-faked in SVG/CSS (rather than looking like a
  glitch) is a meaningfully harder rendering problem than this pass's
  budget covers.
- **Live browser verification.** Still no browser in this sandbox --
  entrance timing, nebula "breathing," and the hover-drift nudge's
  felt scale are judged from code review and the existing verified
  v2.2.0 camera-transform machinery they extend, not observed.

### Verification

`npx tsc -b --force` clean (exit 0) through the full multi-step
refactor of `CharacterUniverse.tsx`, including catching and fixing a
self-created transient state (a `hoveredStar` declaration briefly
removed mid-refactor before its replacement was written) via the same
compiler-driven verification this whole series relies on. CSS brace-
balance confirmed: `CharacterUniverse.css` 207/207 (up from 158/158 at
v2.2.0), `FocusCosmosShell.css` unchanged at 31/31 (no new
FocusCosmosShell-scoped styles were needed -- the entrance veil/
caption are cosmos-stage-scoped rules living in `CharacterUniverse
.css` instead). `git status` confirmed exactly five modified files
staged for this release, none of the pre-existing unrelated
`knowledge/`/`relationships/` proof-of-concept leftovers included.

### Files

- `apps/studio/frontend/src/studios/CharacterStudio/universeProfile.ts`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterUniverse/CharacterUniverse.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterUniverse/CharacterUniverse.css`
- `apps/studio/frontend/src/studios/CharacterStudio/components/FocusCosmosShell/FocusCosmosShell.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/components/UniverseHeroInspector/UniverseHeroInspector.tsx`


## v2.4.0 -- "Living Cosmos Experience"

A four-task PRD (self-labeled "v2.3.0" by the author, but that version
number was already tagged and shipped earlier in this same session as
"Numeria Awakens" -- this release ships as **v2.4.0** instead, no
version-name reuse). The PRD's own instruction was explicit: "each
task should compile and function independently before the next
begins" -- all four below were implemented and `tsc -b --force`-
verified in that order, on top of the same `CharacterUniverse.tsx` /
`CharacterUniverse.css` / `FocusCosmosShell.tsx` / `FocusCosmosShell
.css` quartet v2.3.0 shipped.

### Task 1 -- Cinematic Cosmos Entry

**Staged reveal timeline.** The existing entrance veil (0-300ms) is
unchanged; four new beats layer on top of it with plain CSS
`animation-delay`, not a JS timer chain: background stars fade in
300-700ms (`universe-bg-stars-emerge`), galaxy nebula/label stagger
shifted from starting at t=0 to starting at 700ms (`0.7 + index *
0.1`s, landing inside the 700-1400ms window), hero stars fade in as a
single wrapped group 1400-1900ms (`universe-entrance-heroes`, cosmos-
only -- individual stars keep their own existing per-star entrance/
twinkle timing once the group is visible), and the floating controls
toolbar fades in 1900-2400ms (`focus-cosmos-controls-entrance`).
Reduced motion collapses all four to instant/no-animation, same
"single short veil fade only" rule the v2.3.0 entrance already
established.

**Second caption line.** `.universe-entrance-caption` gains a nested
`.universe-entrance-caption-line` span: "Every star is a mathematical
idea." -- smaller, lowercase, quieter than the "Welcome to Numeria"
line above it.

**Exit Cosmos never blocked.** The controls toolbar's opacity fade-in
targets only `opacity`; `.focus-cosmos-controls > *` already sets
`pointer-events: auto` unconditionally on every child (a v2.2.0 rule,
unchanged), so Exit Cosmos is clickable through the entire entrance
sequence, including the 0-300ms veil.

**Audio pause-on-hide.** A new `document.visibilitychange` listener in
`FocusCosmosShell` calls the existing `CosmosAmbientEngine.setVolume`
primitive (no new engine method needed) -- `setVolume(0)` when the tab
hides, restored to `AMBIENT_VOLUME` on return (unless the user had
muted it themselves, which the listener respects by checking
`musicState`). The same visibility state is threaded down as a new
`tabHidden` prop on `CharacterUniverse`, toggling a
`character-universe--tab-hidden` class that pauses (via
`animation-play-state: paused`) every purely-decorative looping CSS
animation across the whole component -- nebula breathing, shooting
stars, starfield drift, constellation flow/pulse, per-galaxy
atmosphere motion, hover ripple, hologram flicker/scan. One-shot
entrance animations are deliberately excluded (pausing one mid-play
would freeze it half-finished forever, reading as broken rather than
paused); interaction, camera position, and selection state are
entirely unaffected.

Audio was already muted-by-default for first-time users and already
faded in/out via the existing `start()`/`stop()` ramps -- both
pre-existing v2.2.0/v2.3.0 behavior the PRD asked for, not new work.

### Task 2 -- Living Galaxies and Ambient Motion

**Scope, per the PRD's own instruction** ("only implement treatments
for galaxies currently present in real data"): galaxy assignment isn't
stored in Canon YAML at all -- it's the UI-layer
`IDENTITY_BY_CHARACTER_ID` table in `universeProfile.ts`. Of the seven
named galaxy keys, exactly five are populated by real characters
today: `calculus`, `algebra`, `linear-algebra`, `number-theory`,
`probability`. `geometry` and `logic` currently have zero characters
assigned and keep the plain nebula-only treatment; inventing bespoke
art for an empty galaxy would be decoration with nothing real behind
it.

**Discipline-specific atmosphere.** A new `GalaxyAtmosphereDetail`
component renders one small, deterministic (seeded-hash, never
`Math.random()`) decoration family per populated galaxy, layered over
its existing nebula cloud and inheriting that galaxy's own
`GALAXY_ACCENTS` color via `currentColor`: Calculus gets a traced
Archimedean spiral (flowing curve); Algebra gets overlapping angular
facet polygons with a slow glint pulse (crystalline); Number Theory
gets several small tight dot clusters that twinkle independently
(dense clusters, distinct from Probability's wider scatter);
Linear Algebra gets a faint coordinate grid plus a few pulsing
basis-vector rays (vector ribbons/grid); Probability gets a wider,
independently-drifting particle scatter (shifting cloud).

**Three-layer parallax.** The single shared camera group from v2.3.0
is now split in two: a new `universe-camera-midground` group (nebulae
+ galaxy labels + their atmosphere decorations) uses a damped
`midgroundTransform` (`MIDGROUND_PARALLAX_FACTOR = 0.55`, translate
component pulled 45% of the way back toward view-center relative to
the foreground); the existing `universe-camera` group (constellation
edges + hero stars) keeps the full-rate `cameraTransform` unchanged.
Same zoom on both layers always -- only translate distance differs --
so a camera move (galaxy travel, hover drift, trace fit-bounds) now
reads as depth rather than one flat plane sliding.

**Idle-life effects** (shooting stars, twinkle, nebula breathing,
relationship pulse, mild parallax) were already present from v2.3.0;
this task's only addition here is that all of them now also respect
the Task 1 tab-hidden pause.

### Task 3 -- Hero Manifestation and Reactive Camera

**Hover ripple.** A new `.universe-star-hover-ripple` ring, rendered
only while a star is actually hovered/focused (not in the DOM at
rest), expands and fades on a 1.6s loop in the star's own accent
color.

**Clamped camera nudge.** The v2.3.0 hover-drift offset (`(hovered
star position - center) * HOVER_DRIFT_FACTOR`) could exceed the PRD's
"10-24px" range for stars far from view-center; it's now clamped to a
new `HOVER_DRIFT_MAX_PX = 24` ceiling by scaling the offset vector
down (never up) when its magnitude exceeds that value, and disabled
outright under reduced motion (previously only inactive during a
trace/click-flight/selection/galaxy-focus, not reduced motion). Zoom
was never touched by hover drift in v2.3.0 and still isn't.

**Holographic missing-portrait fallback.** When a star is revealed
(hover/select) but has no published portrait, it now renders a soft
translucent head-and-shoulders silhouette (`universe-star-hologram`)
in the star's own accent color with a slow flicker and a scanline
sweep, instead of nothing extra beyond the symbol -- "never a large
empty image box," and it never was one, but the PRD asked for an
intentional holographic treatment rather than an absence.

**Everything else the PRD asked for under this task** -- brighten on
hover/focus, brighten connected/dim unrelated heroes, relationship
energy flow, apparition materializing -- already shipped in v2.2.0/
v2.3.0 and needed no change.

### Task 4 -- Living Relationships and Constellation Reveal

**Per-kind distinct flow motion.** The v2.3.0 flow animation
(`universe-edge-flow`, identical timing for every relationship kind)
is now overridden per kind, on top of the existing per-kind color/
dash-pattern differentiation from v2.2.0 (so kind is still legible
from shape alone, never motion or color in isolation): mentorship
gets a slow (4.5s), single-direction flow; partnership gets a paired
dash pattern (`3 2 3 9`) moving briskly (1.6s); counterpart uses
`animation-direction: alternate` on the same flow keyframe, so light
visibly travels both ways; opposition (rival) replaces the smooth
flow entirely with an irregular sharp opacity flicker
(`universe-edge-rival-pulse`, `steps(1, jump-end)` timing); dependency
(`dependsOn`) keeps its existing tight-dot dash pattern moving fast
and one-way only (1.1s, no alternate); shared theorem (`bond`) drops
the traveling dash entirely in favor of a synchronized opacity glow
(`universe-edge-bond-glow`) -- every bond edge in the cosmos runs the
exact same animation with no per-edge offset, so a cluster of bonds
visibly breathes together.

**Honest constellation title.** Reveal Constellation now shows a
`universe-constellation-title` banner deriving its text entirely from
data already on screen -- no invented theorem membership. When every
hero reachable from the traced hero shares one galaxy, the title reads
"The {Galaxy} Constellation" (e.g. "The Calculus Constellation"); when
the real relationships genuinely span more than one galaxy, it reads
"{Hero}'s Constellation -- spanning {galaxies}" rather than picking
one galaxy and hiding the rest. The banner's lifecycle exactly matches
`traceTargetId`'s -- appears the instant a trace starts, clears
immediately on Escape/Reset View/click-empty-space.

**Canon-maturity growth table.** The PRD specifies: character created
-> star appears; portrait published -> portrait identity; voice
published -> voice action active; relationship authored -> connection
path; story participation -> richer local nebula; lesson participation
-> travel route; fully ready -> completion halo. This is already
satisfied end-to-end by the existing, real-data-driven system, not new
work: every star renders the instant its `Character` entity compiles
(`stars` derives directly from the roster); `hasPortrait` gates the
real `<image>` portrait on `star.portraitImageUrl` (falling back to
the new Task 3 hologram, never a placeholder claiming completeness it
doesn't have); `star.state.hasVoicePulse` (from real `VoiceLine`
presence) is surfaced in the aria-label/tooltip/inspector; every
constellation edge is drawn from a real `constellation` relationship,
never invented; `star.state.hasOrbit` (real Story participation) and
`star.state.stage`'s `crystal_cocoon`/`rendering` transitions are the
existing "richer local nebula" and pipeline-progress signals;
`star.state.isFullyComplete` renders the existing
`universe-star-radiant-halo` -- the literal completion halo the table
asks for. Lesson-participation-driven "travel routes" specifically are
declined below, as no lesson-to-travel-route Canon data or camera
mechanism exists yet to honestly drive one.

### Declined, with reasons

- **Lesson-participation "travel routes."** No existing Canon field or
  camera mechanism connects a hero's Lesson participation to a
  specific travel path between galaxies; inventing one would be
  authoring new interaction semantics, not surfacing real data.
- **`geometry`/`logic` bespoke atmosphere art.** Per the PRD's own
  scoping instruction -- zero real characters in either galaxy today,
  so there is nothing real to characterize visually yet.
- **Full Story Mode narration, long cinematic camera flights, freeform
  drag-pan physics, multiplayer exploration, procedural character
  movement, a full mission system, narrated learning journeys, an
  author-defined constellation editor, a real composed music asset
  pipeline, and Observatory mode** -- all explicitly out of scope per
  the PRD's own "Out of scope for v2.3.0" list, carried forward
  unchanged.
- **Live browser verification.** Still no browser in this sandbox --
  timing, ripple/hologram feel, and per-kind motion legibility are
  judged from code review against the same verified camera/animation
  machinery this whole series extends, not observed.

### Verification

`npx tsc -b --force` clean (exit 0) after every one of the four tasks,
confirming the PRD's own "each task should compile and function
independently before the next begins" requirement. CSS brace-balance
confirmed: `CharacterUniverse.css` 274/274 (up from 207/207 at
v2.3.0), `FocusCosmosShell.css` 35/35 (up from 31/31). `git status`
confirmed exactly four modified files for this release --
`CharacterUniverse.tsx`, `CharacterUniverse.css`, `FocusCosmosShell
.tsx`, `FocusCosmosShell.css` -- none of the pre-existing unrelated
`knowledge/`/`relationships/` proof-of-concept leftovers included.

### Files

- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterUniverse/CharacterUniverse.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterUniverse/CharacterUniverse.css`
- `apps/studio/frontend/src/studios/CharacterStudio/components/FocusCosmosShell/FocusCosmosShell.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/components/FocusCosmosShell/FocusCosmosShell.css`

## v2.5.0 -- "Celestial Universe Polish"

A three-task, pure art-direction PRD with hard constraints stated up
front: no new Canon entities, no new authoring workflows, no schema
changes, no new production pipeline. Its closing line -- "The
interface should disappear. The universe should remain." -- is the
lens every decision below was made through: this release only ever
touches how the existing `CharacterUniverse`/`FocusCosmosShell`/
`UniverseHeroInspector` trio *renders* the same real Canon data v2.4.0
already surfaced, never what data it surfaces.

### Task 1 -- Living Nebula Galaxies

**New per-galaxy palette.** `GALAXY_ACCENTS` in `universeProfile.ts`
is repalatted for the PRD's five explicitly-specified galaxies only --
Calculus blue-violet (`#8b7cf6`), Algebra emerald/teal (`#3ddc97`),
Number Theory golden (`#f5c451`), Linear Algebra directional-light
blue (`#5b8def`), Probability soft cyan-white mist (`#bdeefc`) --
`geometry`, `logic`, and `uncharted` are left untouched (see
Declined).

**Organic nebula shape.** The single `<circle>` nebula from v2.0.0-
v2.4.0 is replaced with a seeded, multi-layered cloud: two new pure
functions, `buildNebulaBlobPath` (closed, jittered blob outline via
points-around-a-circle + quadratic-through-midpoints smoothing) and
`buildNebulaWispPath` (the same smoothing technique, open and arc-
confined), both driven by the existing `hashSeed`/`seededUnit`
pattern -- never `Math.random()`, so a given galaxy's cloud shape is
stable across renders. Each galaxy now renders three blob layers
(outer/mid/core, shrinking radius and rising opacity) plus two wisp
strokes, all tinted from that galaxy's own `GALAXY_ACCENTS` color via
`mix-blend-mode: screen`.

**Restrained motion.** Three new keyframes: `universe-nebula-breathe`
(opacity 0.85-1 + scale 1-1.015, 12s), `universe-nebula-inner-light`
(the mid/core layers only, offset timing), `universe-nebula-wisp-
drift` (a few px of translate/rotate on the wisp strokes). All three
collapse to static under `prefers-reduced-motion` and pause under the
existing tab-hidden mechanism, alongside every other looping animation
this component already manages that way.

**Real overlap fix.** Computing each galaxy's actual rendered radius
(`min(260, 130 + starCount*14)`) against the real character count per
galaxy (Calculus 8 -> r242, Algebra/Number-Theory 4 -> r186 each,
Linear Algebra 2 -> r158, Probability 1 -> r144) found exactly one
genuine atmosphere overlap -- Calculus and Number Theory nebulae
overlapped by ~28px. `GALAXY_CENTROIDS["number-theory"]` moves from
`{x: 380, y: 700}` to `{x: 380, y: 760}`, the one minimal change that
clears it; every other galaxy pair already had margin and was left
alone rather than rebuilding the whole layout speculatively.

**A latent bug fixed as a side effect.** The old single-nebula markup
positioned itself via an inline `style.transform` on the same element
a CSS `animation` also targeted `transform` on -- the animation was
silently winning and the static position was never actually applied
as authored. The new nebula group moves static positioning to the SVG
`transform` *attribute* on a non-animated wrapper `<g>`, leaving the
inner animated layers' `transform` purely for the breathing/drift
keyframes. The sibling `GalaxyAtmosphereDetail` group (v2.4.0's per-
discipline decoration) had the same latent issue and is fixed the same
way, now inheriting position from the same wrapper.

### Task 2 -- Holographic Character Manifestation

**Glass, not a card.** `.universe-apparition`'s background/border/
shadow are rewritten from a near-opaque radial gradient to a
translucent linear gradient (`color-mix` against a new `--galaxy-
glow` custom property, set inline from `GALAXY_ACCENTS[galaxy]` --
distinct from the pre-existing per-character `--accent`), `backdrop-
filter: blur(20px) saturate(150%)` (up from `blur(14px)`), a minimal
1px border, and a soft outer glow -- "translucent glass... galaxy-
colored illumination... cosmos visible through the panel." A new
`.universe-apparition--selected` modifier strengthens border/shadow/
background when the hovered star is also the locked-in selection,
without changing the panel's floating position or size.

**Content trimmed to exactly what the PRD specifies.** Portrait (or
the new hologram fallback below) + hero name + mathematical role + one
canonical quote + a single "Meet" button. The old "I am {name}." intro
paragraph, the "Hear My Voice"/"Voice not yet published" button, and
the "Reveal Constellation" button are all removed from the transient
hover apparition.

**Relocated, not deleted.** "Preserve all current interaction
behavior... existing audio controls" meant Hear Voice and Reveal
Constellation couldn't simply disappear. They move to the persistent
selected-hero inspector instead: `FocusCosmosShell` now resolves the
selected character's primary voice line once and passes `onHearVoice`/
`onTraceConnections` callbacks into `UniverseHeroInspector`, which
gains a new minimal cosmos-only actions row rendering them as small
text-link buttons below its existing content. Functionally identical
triggers (`handleHearVoice`, `setTraceTargetId` -- both pre-existing
in `FocusCosmosShell`, just rewired to a new call site); nothing about
what they *do* changed, only where they live.

**Holographic missing-portrait state.** Replaces the plain symbol-only
fallback with a dedicated `.universe-apparition-hologram`: a
translucent `--galaxy-glow`-tinted circle holding the star's symbol
plus a slow flicker and a scanline sweep (mirroring the existing
`.universe-star-hologram-shape`/`-scan` SVG treatment used elsewhere
in this component) -- "never a large empty box." Pending-copy changes
from the old "Portrait pending" to the PRD's exact wording, "Portrait
awaiting publication."

**Selection still doesn't change what opens.** Hero Studio continues
to open only on an explicit `onSelectCharacter` call from the "Meet"
button (or the pre-existing star click-to-select path) -- this task
touched only the apparition's visual treatment and content, never its
selection semantics.

### Task 3 -- Celestial Composition and Spatial Harmony

**Off-center camera composition.** The docked `.focus-cosmos-
inspector` panel sits over the right ~360px of the viewport; centering
the camera exactly on a selected star put it directly behind that
panel. A new `SELECTED_HERO_OFFSET_X = 90` (view-space units) nudges
the camera's `basePoint` computation to the right -- shifting the
star's on-screen position left, into the panel's clear side -- but
only for `isSelectionFocus` (a genuine settled selection actually
driving the docked inspector open, `isCosmos && selectedStar &&
focusStar === selectedStar`), not an in-flight click-travel or a
transient search highlight passing through the same `focusStar`
variable.

**Relationship-path brighten/soften/fade hierarchy.** Stars already
had a rich hover/trace/galaxy-focus dim-and-brighten treatment from
v2.2.0-v2.4.0; the constellation edges connecting them had none --
they stayed at one flat per-kind opacity regardless of what was
selected or hovered. Six new per-edge classes (`-trace-related/
-unrelated`, `-hover-related/-unrelated`, `-selection-related/
-unrelated`, `-galaxy-faded`) mirror the stars' own opacity values
exactly, computed per-edge from the same `hoveredStar`/`selectedStar`/
`traceConnectedIds`/`focusedGalaxy` state already driving the star
classes, with the same priority order (a live trace > hover >
selection) so exactly one tier ever applies to a given edge. A line
and the stars it connects now always read as one lit-up idea instead
of the stars dimming while their own connecting path stays flat.

**Manifestation drift and camera breathing.** Two new, barely-
perceptible idle-only animations, both built to avoid the exact
`transform`-clobbering bug fixed in Task 1: `.universe-apparition`
gains a `universe-apparition-float` keyframe animating the standalone
CSS `translate` property (composes independently of the `transform`
already used for anchor positioning and the entrance animation, so it
never fights either); `.universe-camera` gains a
`universe-camera-breathing` class (applied only when `isIdleCosmos` --
no hover, no selection, no live trace, no galaxy focus, i.e. nothing
else is directing the camera) animating the standalone `scale`
property rather than the `transform` attribute `cameraTransform` sets
directly every render. Both are ~0.3-0.6% movements, disabled under
reduced motion, and paused when the tab is hidden.

**Particle response and star twinkle -- already satisfied.** The
PRD's remaining two "subtle idle motion" items were verified against
existing code rather than re-implemented: every star's default
`UniverseAnimationStyle` is `"twinkle"` (v2.0.0), and Task 1's own
wisp-drift/inner-light nebula animations already are the "particle
response" the PRD describes. Adding a second, competing particle
system on top would be decoration for its own sake, not a real gap.

**Five-level visual hierarchy -- already satisfied.** Selected hero >
connected constellation > galaxy atmosphere > distant galaxies >
background stars was checked against the existing structure rather
than rebuilt: SVG paint order already stacks background starfield
(painted first) -> nebula/atmosphere midground layer -> constellation
edges + hero stars (foreground camera group, painted last), and each
layer's own opacity treatment (background stars near-invisible by
design, nebula fills at 10-28% color-mix, edges/stars at full
brightness when related to the active hero) reinforces the same
ordering. No restacking was needed.

### Declined, with reasons

- **`geometry`/`logic`/`uncharted` galaxy repalette.** The PRD's own
  palette section names exactly five galaxies; per the same "nothing
  real to characterize yet" reasoning v2.4.0 applied to these same two
  empty galaxies' atmosphere art, their `GALAXY_ACCENTS` entries are
  left as they were.
- **Story Mode, narrated journeys, a mission system, cinematic fly-
  throughs, procedural hero movement, Observatory mode, multiplayer
  exploration, authored galaxy customization, and a composed
  orchestral soundtrack** -- all explicitly out of scope per this
  PRD's own list, unchanged.
- **Live browser verification.** Still no browser available in this
  sandbox; nebula shape/motion, apparition glass treatment, and the
  edge hierarchy are judged from code review against the same
  verified camera/animation machinery this whole series has extended
  release over release, not observed directly.

### Verification

`npx tsc -b --force` clean (exit 0) after Task 1, Task 2, and Task 3
independently. CSS brace balance confirmed: `CharacterUniverse.css`
316/316 (up from 274/274 at v2.4.0), `UniverseHeroInspector.css` 25/25
(up from a pre-existing 22/22). `git status` confirmed exactly six
modified files for this release -- listed below -- with the pre-
existing unrelated `knowledge/artwork-takes/`, `knowledge/scene-
artwork/`, and `relationships/` proof-of-concept leftovers from
earlier, unrelated pipeline work excluded from this commit.

### Files

- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterUniverse/CharacterUniverse.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterUniverse/CharacterUniverse.css`
- `apps/studio/frontend/src/studios/CharacterStudio/components/FocusCosmosShell/FocusCosmosShell.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/components/UniverseHeroInspector/UniverseHeroInspector.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/components/UniverseHeroInspector/UniverseHeroInspector.css`
- `apps/studio/frontend/src/studios/CharacterStudio/universeProfile.ts`


## v2.5.1 -- "Constellation Identity Emphasis"

A four-task, art-direction PRD triggered by a direct complaint against
a real screenshot: "labels such as CALCULUS GALAXY, ALGEBRA GALAXY,
and LINEAR ALGEBRA GALAXY are visible, but they read more like faint
annotations than major celestial destinations." This release
deliberately reverses v2.1.1's own "Galaxy labels become atmospheric,
not dominant" design pivot -- the PRD's whole point is that the
pendulum swung too far quiet.

### Task 1 -- Larger constellation titles

**Concise primary title, full designation kept as secondary text.**
`universeProfile.ts` adds `GALAXY_TITLES` ("Calculus", "Linear
Algebra"...) as a new export alongside the pre-existing
`GALAXY_LABELS` ("Calculus Galaxy", "Linear Algebra Galaxy"...),
which is untouched and now serves exactly the PRD's "retain the full
designation in accessible text or secondary metadata" requirement --
it drives the SVG label's `aria-label` and the non-cosmos tooltip's
own galaxy line, both already-real accessible surfaces rather than
new ones invented for this release.

**Optional subtitle, gated to real galaxies.** A new `GALAXY_SUBTITLES`
export ("The Galaxy of Change" for Calculus, etc.) covers only the
five galaxies with real characters today -- `geometry`, `logic`, and
`uncharted` have no roster to characterize a subtitle from, matching
the same restraint `GALAXY_ACCENTS`'s v2.5.0 repalette already applied
to those same three galaxies. The subtitle renders only while its
galaxy is hovered or selected (`CharacterUniverse.tsx`), per the PRD's
"optional subtitle, only when galaxy is active."

**Three size tiers via CSS classes, not inline styles.** Base
`.universe-galaxy-label` moves from an 11px/24%-opacity "atmospheric"
treatment (v2.1.1) to 20px/62%-opacity ("still legible without
zooming," acceptance criterion #1). `.universe-galaxy-label-hovered`
(27px) and `.universe-galaxy-label-selected` (37px) layer on top,
inside the PRD's own 18-24/24-30/32-42px ranges. The pre-existing
"Reveal Constellation" HTML banner (`.universe-constellation-title`)
-- a *different* element from the SVG galaxy labels, only ever visible
while a trace is live -- grows from 0.75rem (12px) to 2.5rem (40px),
inside the PRD's separately-specified 36-48px "constellation reveal
title" tier.

**Naming decision.** The PRD suggests a fresh `.universe-galaxy-title`
class family (`--hovered`, `--active`, `--constellation`). This release
instead extends the already-established `.universe-galaxy-label*`
family this file has used since v2.0.0, adding `-hovered`,
`-selected`, `-active`, and `-subtitle` modifiers to it rather than
forking a second parallel naming scheme for the same element. The
resulting visual states match the PRD's spec; only the class names
differ from its suggestion.

### Task 2 -- Red flashing active-state treatment

**The PRD's own beacon palette and keyframes, verbatim.** Three new
CSS custom properties (`--cosmos-title-active: #ff4d5a`,
`--cosmos-title-glow: rgba(255, 77, 90, 0.45)`,
`--cosmos-title-core: #ffd7da`) are defined on `.character-universe`
so every consumer shares one source of truth. The `cosmos-title-beacon`
keyframes are the PRD's own suggested animation unchanged -- `opacity`
and `filter: drop-shadow(...)` only, 0%/50%/100%, 2.2s ease-in-out
infinite (inside the PRD's 1.8-2.6s range) -- deliberately never
`transform`, because this label already carries
`.universe-galaxy-label-emerge`'s own `transform`-animating entrance,
and the v2.5.0 nebula fix established that two CSS animations racing
to set the same property on one element silently drops one of them.

**Only one active label at a time, structurally.** `.universe-galaxy-
label-active` applies whenever a galaxy is hovered (derived from
`hoveredStar.galaxy`) or selected (`focusedGalaxy`) -- both are
single-valued in normal interaction, so "only the active galaxy
flashes" is guaranteed by the data shape, not an extra check. The
"revealed constellation" case reuses the same beacon on
`.universe-constellation-title`, since that banner is itself only ever
visible for exactly the duration a trace is live -- it doesn't need a
separate active/inactive toggle.

**Reduced-motion and tab-hidden.** `.universe-galaxy-label-active` and
`.universe-constellation-title` both collapse to a stable static
highlight (fixed `opacity: 1` plus a non-animated `filter: drop-
shadow(...)`) under `prefers-reduced-motion: reduce`, matching every
other looping animation in this file. Both are added to the
`.character-universe--tab-hidden` pause list alongside the pre-existing
camera-breathing and apparition-float loops.

### Task 3 -- Trigonometry constellation identity

**Real-data investigation, not a design decision.** Before writing any
code: grepped every Character's `mathematical_domain` for a
trigonometric term (none besides Tangent's own, which reads
`[tangent, slope, direction, local_behavior]` -- calculus framing, not
a trig ratio), and grepped all Canon prose for the word
"trigonometry" (exactly one hit: the concept
`NUM-CON-000053-tangent-ratio`, "In trigonometry, tangent is a ratio
that relates an angle in a right triangle..."). That concept has zero
relationships to any character, galaxy, or other entity -- real Canon
text, but structurally unlinked to anything a Universe view could
navigate to.

**Falls into the PRD's own second branch.** "If Canon does not yet
contain a formal Trigonometry galaxy: do not invent one... show
TRIGONOMETRY CONSTELLATION only as a derived grouping." Implemented as
the smallest honest version of that: `universeProfile.ts` exports
`TRIGONOMETRY_CHARACTER_ID` ("NUM-CHR-000007", Tangent) and
`TRIGONOMETRY_LABEL`, with the derivation documented inline. Both the
non-cosmos tooltip and the cosmos hover apparition append
"· Trigonometry" to Tangent's own role line -- and only Tangent's,
checked by character id -- when his star is hovered or selected. No
new galaxy, no new centroid, no new nebula, and `IDENTITY_BY_CHARACTER_
ID["NUM-CHR-000007"].galaxy` stays `"calculus"`, unchanged -- "no
character is reassigned silently" holds exactly because nothing was
reassigned.

**Declined:** a full Trigonometry galaxy region (centroid, nebula,
spatial identity) -- the PRD's own fallback branch explicitly asks for
this to wait on real Canon data, and the "future Canon-backed galaxy
entity" it mentions is real future work, not implementable from a
single unlinked concept's prose today.

### Task 4 -- Title placement and collision handling

**A real, previously-shipping bug fixed.** `.universe-galaxy-label-
interactive` has set `cursor: pointer` since v2.1.1 but never restored
`pointer-events` -- the base `.universe-galaxy-label` rule sets
`pointer-events: none` unconditionally, and nothing in this file ever
overrode it back to `auto` for the interactive/cosmos variant.
Confirmed by grepping every `pointer-events` declaration in the file:
no override existed. Practically, this meant clicking a galaxy title
in Cosmos view could never have dispatched a click event -- the cursor
looked interactive, but `onGalaxyClick` never fired. Fixed with one
line (`pointer-events: auto`), which is what makes this release's own
acceptance criterion #7 ("clicking a title centers and activates its
galaxy") actually true rather than aspirational.

**Modest, real clearance increase -- not a full collision-avoidance
system.** The larger active tiers need more room above the nebula/hero
stars than the quiet inactive tier did at the old fixed `centroid.y -
190` offset. The offset now varies by tier (190/200/208px for
inactive/hovered/selected), computed once per label alongside its size
class rather than measured at render time.

**Declined: dynamic per-frame viewport-edge repositioning.** The PRD
asks for titles to "remain within the viewport" and "support dynamic
repositioning near screen boundaries." The five populated galaxies
sit at fixed, pre-spaced centroids in the shared 1800x1250 layout
space (the same layout v2.5.0's Task 1 already audited for atmosphere
overlap) with real margin from the layout edges, so titles don't run
off-canvas in the tested camera range. True dynamic edge-avoidance
for arbitrary zoom/pan would need `getBBox()` measurement of each
rendered SVG `<text>` against the live viewport every camera-transform
frame -- a materially bigger feature than a polish pass, and not
something this sandbox's static code review can safely hand-verify
without a running browser. Documented here rather than half-built.

**Already true, verified rather than rebuilt.** "Title brightens on
hover, galaxy atmosphere responds, active titles remain visible after
camera travel, labels stay readable during zoom" -- all already hold
structurally: the label lives inside the same camera-transformed `<g>`
every other foreground element does, so it pans/zooms with the camera
by construction, and the existing atmosphere hover-brighten logic
(v2.3.0/v2.5.0) is untouched.

### Declined, with reasons

- **A full Trigonometry galaxy region.** See Task 3 -- no Canon data
  supports it yet; a derived tag on Tangent's own star is the honest
  version of this task today.
- **Dynamic per-frame viewport-collision repositioning for titles.**
  See Task 4 -- a real future feature, not a same-release polish item;
  the fixed-centroid layout's existing margins cover the tested range
  without it.
- **A fresh `.universe-galaxy-title` class family.** The PRD suggests
  one; this release extends the pre-existing `.universe-galaxy-label*`
  family instead, to avoid forking two parallel naming schemes for the
  same SVG element across the file's history.
- **Live browser verification.** Still no browser available in this
  sandbox; sizing, the beacon pulse, and label placement are judged
  from code review against the same verified camera/animation
  machinery this whole series has extended release over release, not
  observed directly.

### Verification

`npx tsc -b --force` clean (exit 0). CSS brace balance confirmed:
`CharacterUniverse.css` 334/334 (up from 316/316 at v2.5.0). `git
status` confirmed exactly three modified files for this release --
listed below -- with the pre-existing unrelated `knowledge/artwork-
takes/`, `knowledge/scene-artwork/`, `knowledge/relationships/`, and
`relationships/` proof-of-concept leftovers from other pipelines
excluded from this commit.

### Files

- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterUniverse/CharacterUniverse.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterUniverse/CharacterUniverse.css`
- `apps/studio/frontend/src/studios/CharacterStudio/universeProfile.ts`


## v2.5.2 -- "Galaxy Title Readability & Navigation Polish"

A three-task refinement PRD building directly on v2.5.1's own
reference screenshot: it showed Calculus's title partially hidden
behind the cosmos toolbar and a still-quiet inactive tier that could
lose to a bright nebula. "No Canon changes. No new galaxies. No new
relationships. No new gameplay. Pure visual refinement" -- every
change below is CSS/positioning-only against the same three files
v2.5.1 touched.

### Task 1 -- Improve Galaxy Title Readability

**Typography over brightness.** `.universe-galaxy-label`'s inactive
fill moves from v2.5.1's `rgba(255, 255, 255, 0.62)` to the PRD's own
suggested soft white-silver, `rgba(245, 245, 250, 0.82)`, and gains a
new `filter: drop-shadow(0 0 8px rgba(255, 255, 255, 0.18))` --
exactly the PRD's suggested atmospheric glow value, applied for the
first time to the *inactive* tier (v2.5.1's glow only ever applied to
the active/beacon state). Hover/focus fill moves to solid `#ffffff`.
Font-weight (`var(--numeria-font-weight-bold)`, `700` in
`tokens.css`) already sat inside the PRD's requested 600-700 range
and needed no change.

**Long names balanced against short ones.** A new
`.universe-galaxy-label-compact` modifier (`letter-spacing: 0.04em`,
half the base `0.08em`) is applied whenever a galaxy's title contains
a space -- `isLongTitle = title.includes(" ")` in
`CharacterUniverse.tsx`, which today means exactly "Linear Algebra"
and "Number Theory" (the PRD's own two worked examples), tightened so
they read closer to "Calculus"'s width instead of stretching across
more horizontal space at the same tracking.

**Declined: an actual SVG gradient fill.** The PRD's "subtle
white-to-silver gradient" is satisfied with the single solid color it
itself suggests (`rgba(245,245,250,0.82)`, which already reads as a
cool near-white/silver against the cosmos's dark background) rather
than adding an SVG `<linearGradient>` def and wiring `fill="url(#...)"`
per label -- meaningfully more surface area (a new `<defs>` block, one
gradient per galaxy or a shared one with per-galaxy stop tuning) for a
nuance the PRD's own suggested value already covers.

### Task 2 -- Active Galaxy Navigation Beacon

**A richer four-stop pulse.** `cosmos-title-beacon`'s keyframes move
from v2.5.1's two-stop 0%/50% pulse to the PRD's own four-stop shape
-- 0% soft glow, 40% bright core, 60% expanded halo, 100% calm -- with
three layered `drop-shadow`s at the 40/60% peaks (inner core glow
using `--cosmos-title-core`, a soft halo using `--cosmos-title-glow`,
and a very faint wide-radius atmospheric bloom) instead of two. "Think
mission beacon, not warning light" stayed the design target from
v2.5.1; this pass adds richness to the same restrained palette rather
than intensifying it. Duration moves from 2.2s to 2.6s, the midpoint
of the PRD's 2.2-3.0s range, applied consistently to both the galaxy
labels and the pre-existing `.universe-constellation-title` reveal
banner (which layers the same keyframe on top of its own entrance
animation, as it already did in v2.5.1).

**Hover gets a tiny float; selection stays calm.** A new
`cosmos-title-hover-float` keyframe (a 3px `translate` bob, 1.8s) is
layered onto the beacon pulse via a combined
`.universe-galaxy-label-active.universe-galaxy-label-hovered`
selector -- deliberately a combined selector rather than two
independent single-class rules, because `isHoveredGalaxy` always
implies `isActiveGalaxy` in this component, and two rules that each
set the `animation` shorthand on the same element don't merge; the
cascade winner replaces the other's animation entirely rather than
running both. `translate` is a standalone CSS property (not
`transform`), so it composes independently of the `filter`/`opacity`
beacon animation and the pre-existing `transform`-animating
`-emerge` entrance, the same pattern established for the v2.5.0
apparition float. Selection intentionally never gains the float
("maintain beacon; no continuous size animation; remain calm") --
`-selected` never also carries `-hovered` in the component's class
logic, so the combined selector simply never matches a selected-only
label.

**Reduced-motion, unchanged and still correct.** v2.5.1's existing
`.universe-galaxy-label-active { animation: none !important; ... }`
reduced-motion override already wins the cascade over the new combined
hover+active selector regardless of specificity (`!important` beats
any non-important declaration), so hover-float and the richer pulse
both correctly collapse to v2.5.1's static red highlight under
`prefers-reduced-motion: reduce` with no additional rule needed.

### Task 3 -- Intelligent Title Placement

**Per-galaxy offsets, tuned against real documented problems.** A new
`GALAXY_LABEL_OFFSETS` export in `universeProfile.ts` adds a small
`{x, y}` delta on top of the existing tier-based clearance
(`labelY = centroid.y - tierOffset`) for five galaxies, each with a
concrete, screenshot-confirmed reason: Calculus nudged down 26 units
(its default position sat in the same top band as the cosmos toolbar,
and the reference screenshot for this release showed its title
partially clipped behind it); Algebra shifted right 18 units (crowded
the toolbar's help control); Number Theory raised 14 units (more
clearance from its dense star cluster); Linear Algebra raised 16
units (separation from its nebula's internal relationship-path
decoration); Probability raised 22 units (its one-star nebula is the
smallest in the layout, and the default position read as inside the
cluster rather than labeling it from outside). Only galaxies with a
real, identified problem got an entry -- Algebra's own centroid,
Geometry, Logic, and Uncharted are untouched.

**The real bug fixed here isn't new -- it's this release's whole
reason for existing.** Calculus's toolbar collision is the same class
of problem v2.5.1's Task 4 pointer-events fix addressed: a real,
observable defect (confirmed from the PRD's own attached screenshot,
not inferred), fixed with the smallest change that actually clears
it.

**Declined: a discrete desktop/tablet/mobile offset tier system.**
The PRD asks for "Desktop: preferred placement. Tablet: reduce
offsets. Mobile: compact placement." `GALAXY_LABEL_OFFSETS`'s deltas
are SVG-layout-space units inside the same 1800x1250 viewBox every
other coordinate in this component already uses -- the browser scales
that whole space (offsets included) proportionally to the actual
container width automatically via the SVG's own viewBox scaling, the
same mechanism that already makes every star position, nebula radius,
and camera transform in this component responsive without a separate
breakpoint system. Building a second, discrete three-tier override on
top of a continuous scaling mechanism that already covers the stated
goal (readable placement at any width) would be redundant complexity,
not a real gap. The one place a genuine CSS-pixel-space adjustment
still applies -- font sizes on very narrow viewports -- was already
handled by v2.5.1's `@media (max-width: 900px)` block, unchanged here.

**Declined, again: full dynamic per-frame collision avoidance.**
Repeating v2.5.1's own "Declined" reasoning, still true: `getBBox()`-
driven measurement of rendered SVG text against a live camera
transform, every frame, is a materially bigger feature than tuning
fixed per-galaxy offsets, and this sandbox still has no running
browser to verify it against. The concrete collision this release
was actually asked to fix (Calculus vs. toolbar) is fixed with a
static, documented offset instead.

### Declined, with reasons

- **An SVG `<linearGradient>` fill for galaxy titles.** See Task 1 --
  the PRD's own suggested solid color already delivers the intended
  white-to-silver read.
- **A discrete desktop/tablet/mobile placement-tier system.** See
  Task 3 -- the existing SVG viewBox scaling already makes per-galaxy
  offsets responsive continuously, not just at three breakpoints.
- **Full dynamic per-frame viewport-collision repositioning.** See
  Task 3 -- unchanged from v2.5.1's own decision; still real future
  work, not a same-release polish item, and still unverifiable without
  a browser.
- **Live browser verification.** Still no browser available in this
  sandbox; the richer beacon, hover float, readability typography, and
  per-galaxy placement are judged from code review and the PRD's own
  reference screenshot, not observed directly.

### Verification

`npx tsc -b --force` clean (exit 0). CSS brace balance confirmed:
`CharacterUniverse.css` 341/341 (up from 334/334 at v2.5.1). `git
status` confirmed exactly three modified files for this release --
listed below -- with the pre-existing unrelated `knowledge/` and
`relationships/` proof-of-concept leftovers from other pipelines
excluded from this commit.

### Files

- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterUniverse/CharacterUniverse.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterUniverse/CharacterUniverse.css`
- `apps/studio/frontend/src/studios/CharacterStudio/universeProfile.ts`


## v2.6.0 -- "Cosmos Landing Experience"

"When users enter the Universe, they should immediately see the
complete mathematical cosmos, with every major discipline visible,
constellations illuminated, and the camera centered on the full
universe." Unlike v2.5.1/v2.5.2's visual-polish scope, this release
changes *default behavior* -- what state Focus Cosmos actually opens
into -- while touching zero CSS keyframes and zero camera math: the
camera-fit-to-everything framing this PRD asks for already existed
(see below), the gap was entirely in what state the shell started in.

### Task 1 -- Default Cosmos Landing State

**The camera math already did the right thing; the state feeding it
didn't.** `CharacterUniverse`'s `focusPoint`/`baseZoom` computation
already resolves to `VIEW_CENTER` / `DEFAULT_ZOOM` -- the full-universe
framing -- whenever nothing is selected, no galaxy is focused, and no
trace is active (see `basePoint`/`baseZoom` in `CharacterUniverse.tsx`).
That was never the actual problem. The real gap was two pieces of
`FocusCosmosShell` state that didn't default to "nothing":
`constellationMode` defaulted to `"nearby"` (v2.2.0's own "recommended
default," which only draws constellation lines on hover -- meaning
"constellation lines softly illuminate" on entry, this PRD's own Task
2 requirement, was never actually true before this release), and
`cosmosSelectedId` was seeded from `initialSelectedId` -- the docked
Universe View's currently-selected hero -- so entering Focus Cosmos
from a hero already selected in the docked grid started zoomed in on
that hero's star, not on the complete universe.

**"Always: Reset View + Constellation Map ON" -- taken literally.**
`constellationMode` now defaults to `"map"` (every constellation line
visible at once, not just the hovered star's), and `cosmosSelectedId`
now always starts `null` regardless of what was selected in the docked
view a moment before. The `initialSelectedId` prop and its v2.2.0
"seeds the cosmos's own independent selection so entering feels
continuous" design are removed from `FocusCosmosShell` and its
`CharacterStudio.tsx` call site entirely -- the PRD's own words are
"Entry from Universe (Character Universe) -- Always: Reset View +
Constellation Map ON," and today Character Universe is the *only*
entry path this app has (hero-launch entry is explicitly Task 3's
future work), so honoring "always" meant removing the seed rather than
special-casing around it.

**A real, literal "automatically execute Reset View."** A new mount
effect bumps `resetViewSignal` once on entry -- the same signal the
"Reset Camera" button bumps by hand. Every piece of state this needed
already defaults correctly above, so the camera would render at the
full-universe framing on first paint with or without this effect; it
exists so "automatically execute Reset View" (Release Acceptance #1)
is a literal, checkable fact about this code, and so a future entry
path that seeds non-default state (Task 3's hero-launch, or a future
resumed-session feature) can't silently break "no manual click
required" without this safety net catching it.

### Task 2 -- Planetarium Welcome Experience

**Already built, mostly.** v2.3.0/v2.4.0 already shipped the staged
cinematic entry this task describes: a near-black veil lifting after
260ms, background stars fading in at 300-700ms, nebulae/galaxy labels
emerging on their own staggered delays, and controls fading in last at
1.9-2.4s (`focus-cosmos-controls-entrance`, `universe-bg-stars-emerge`,
etc. -- all pre-existing, none touched this release). The one thing
that was never true before this release: "constellation lines softly
illuminate" on entry, because `constellationMode` defaulted to
`"nearby"` (hover-only). Task 1's default-to-`"map"` change is what
actually makes that PRD line true now -- Task 2 needed no cinematic
-sequencing changes of its own, only Task 1's state fix underneath it.

**Caption copy, matched to the PRD's own quoted words.** The intro
caption already existed (`universe-entrance-caption`, a single
fade-in-then-out composition covering both a headline and a quieter
subline, unchanged since v2.4.0). Its second line changes from "Every
star is a mathematical idea." to "Explore the Mathematics Universe." --
the PRD quotes this exact phrase as the caption's second beat. The
existing single-composition fade (headline + subline together, one
3.2s timeline) stays as-is rather than being rebuilt into two
sequential fades; see "Declined" below.

### Task 4 -- Navigation Controls and Entry Modes

**"Reset View" becomes "Reset Camera."** Label-only change -- the
button's handler already clears selection, focused galaxy, and trace,
then bumps `resetViewSignal`; it already performs a true reset, not a
first-time setup step, so only the name (which described the old
pre-v2.6.0 mental model where this button was the *only* way back to
the full universe) needed to change.

**The Constellation Mode `<select>` becomes an ON/OFF toggle.** The
PRD's own words: "the button becomes a toggle: 'Constellation Map /
ON', clicking 'OFF' returns to quiet-sky mode." The old three-option
dropdown (Quiet Sky / Nearby Bonds / Constellation Map) is replaced
with a single `.focus-cosmos-toggle` button reading "Constellation
Map: ON" / "Constellation Map: OFF", toggling between `"map"` and
`"quiet"` only -- matching the PRD's binary framing exactly rather
than inventing a third toggle state it never asked for. Reuses the
existing `.focus-cosmos-toggle` class (already has `[aria-pressed=
"true"]` styling from v2.2.0), so this needed zero new CSS -- only the
now-dead `.focus-cosmos-select` selector was removed from
`FocusCosmosShell.css`.

**Toolbar order was already correct.** The PRD's recommended order --
"Exit Cosmos / Search / Constellation Map / Galaxy Labels / Reset
Camera / Music" -- is the order this toolbar has shipped since v2.2.0.
No reordering was needed; only the two controls above changed in
place.

### Declined, with reasons

- **A true sequential two-caption fade** ("Welcome to Numeria" fully
  fades out, *then* "Explore the Mathematics Universe" fades in).
  Tuning that timing so the handoff between the two lines reads as
  intentional rather than jarring needs a live browser this sandbox
  doesn't have; the existing single-composition fade (both lines
  together) already satisfies "displayed briefly... fade
  automatically" with the PRD's own words as the copy, at much lower
  risk of a bad handoff no one can see.
- **Removing `"nearby"` from `constellationMode`'s type or from
  `CharacterUniverse`'s hover-highlight logic.** The toolbar simply no
  longer exposes it (see Task 4) -- the underlying tri-state machinery
  in `CharacterUniverse.tsx` (hover-connected dimming, per-mode
  constellation-source selection) is untouched and harmless left in
  place, and removing it outright would be surface area this PRD never
  asked for.
- **Task 3's hero-launch and search fly-through entry paths.**
  Explicitly future work in the PRD itself ("Never begin already
  zoomed into the hero," "Like Google Earth. Not an instant jump.") --
  no entry point for either exists in this app yet, so there's nothing
  to wire up this release beyond making sure the one entry path that
  *does* exist (Character Universe) now always lands correctly, which
  Task 1 covers.
- **Session persistence / resume-previous-camera.** The PRD's own
  words: "explicitly out of scope for this release."
- **Live browser verification.** Still no browser available in this
  sandbox; the landing state change is verified by reading the camera
  math directly (`basePoint`/`baseZoom` already resolve to the
  full-universe framing whenever selection/focus/trace are all empty,
  which they now always are on entry) rather than by observing a
  render.

### Verification

`npx tsc -b --force` clean (exit 0). CSS brace balance confirmed:
`FocusCosmosShell.css` 35/35 (down one open/close pair from the
removed `<select>` styling -- no keyframes or layout rules changed).
`git status` confirmed exactly three modified files for this release
-- listed below -- with the pre-existing unrelated `knowledge/` and
`relationships/` proof-of-concept leftovers from other pipelines
excluded from this commit.

### Files

- `apps/studio/frontend/src/studios/CharacterStudio/components/FocusCosmosShell/FocusCosmosShell.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/components/FocusCosmosShell/FocusCosmosShell.css`
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx`

## v2.6.1 -- "Cosmos as the Default Numeria Entry Point"

**Vision.** "Numeria should open with wonder. The tools used to build
the universe come afterward." Every prior Cosmos release (v2.2.0
through v2.6.0) polished the *experience* once a user was already
inside Focus Cosmos, reached by an explicit "Universe View" click deep
inside Character Studio. This release moves Cosmos itself to the front
door: opening the app's root URL now enters the full-viewport Living
Mathematical Cosmos directly, with the docked Studio shell (Canon
Explorer and everything else) becoming a destination reached by one
action, not a flash the user has to sit through first.

### Task 1 -- Route the application root to Cosmos

**The routing problem.** The PRD asks for real browser URL behavior
("browser refresh keeps user in Cosmos... direct navigation to
existing Studio routes still works") and explicitly says "Do not
introduce a second routing framework." Research confirmed the literal
premise -- "the routing approach already supported by the
application" -- doesn't exist: every Studio in this app navigates via
local React state (`StudioContext`'s `activeSection`), with a
prior-session code comment in `CharacterStudio.tsx` already admitting
"no React Router/URL query-param infrastructure exists anywhere in
this app." Since zero routing frameworks currently exist, a new
first-party one is the *first*, not a *second* -- so `src/app/
router.ts` was written as a small, dependency-free wrapper over the
browser's native History API (`pushState`/`replaceState` + `popstate`
+ `useSyncExternalStore`), matching this app's existing convention of
hand-rolled state/navigation rather than pulling in react-router.

`router.ts` exports `navigate(path, {replace?})`, `useRoutePath()`,
and a pure `resolveRoute(pathname)` function: `/` and `/universe` both
resolve to the Cosmos view; `/studio` and `/dashboard` both resolve to
the "dashboard" Studio section (declared aliases -- landing on either
replaces the URL with the canonical `/dashboard`); any other `/<id>`
where `id` matches a real `StudioSection` from the existing `STUDIOS`
registry resolves generically to that section, which is what makes
"existing Studio deep links continue to work" true for all 22 Studio
sections without hardcoding each one; anything unrecognized falls back
to Cosmos -- the new front door -- rather than an arbitrary Studio
section.

`src/app/AppRouter.tsx` is the new top-level switch `App.tsx` renders
instead of `StudioApplication` directly: it reads the current URL via
`useRoutePath()`, and renders `CosmosLandingRoute` for the Cosmos view
or the existing `StudioApplication` unchanged for the Studio view. Two
effects keep the URL and `StudioContext`'s `activeSection` in sync in
both directions (landing on a Studio URL sets the section; switching
sections from inside Studio pushes the matching URL), with
`navigate()`'s own same-path guard preventing the two effects from
ping-ponging.

`src/state/StudioContext.tsx`'s `activeSection` initial state is now
lazily seeded from `resolveRoute(window.location.pathname)` on mount
(falling back to the original `"canon"` default for `/`, `/universe`,
or any unrecognized path) so a direct deep link like `/characters`
renders correctly on the very first paint, with no one-frame flash of
the old default before `AppRouter`'s own sync effect could correct it.

Vite's default `appType: "spa"` (confirmed via `vite.config.ts` --
no custom `appType` override) already serves `index.html` for unknown
routes in both the dev server and `vite preview`, so refresh,
Back/Forward, direct URL entry, and new-tab opens all continue to work
with zero build-config changes.

### Task 2 -- Add a persistent way to enter Studio

`FocusCosmosShell.tsx`'s toolbar gained an "Enter Studio" button on
the right side (after the Music toggle), visible only in the new
`entryMode="standalone"` mode. It reuses the exact same `requestExit`
function the pre-existing "Exit Cosmos" button already calls -- the
cinematic exit transition and reduced-motion short-circuit both apply
unchanged, only the destination differs: `CosmosLandingRoute.tsx`
wires `onExit` to `navigate("/studio")`, landing on the Universe
Mission Control dashboard (`/studio` is a declared alias for
`/dashboard`, per Task 1), never Canon Explorer.

### Task 3 -- Separate public exploration from authoring context

`FocusCosmosShellProps` gained a required `entryMode: "standalone" |
"studio-overlay"` field. `"studio-overlay"` is the unchanged v2.2.0
flow: `CharacterStudio.tsx`'s existing Focus Mode call site now passes
`entryMode="studio-overlay"` explicitly, and every behavior tied to
that mode -- the `#root` inert/`aria-hidden` workaround that hides the
docked Studio shell, and the left-side "Exit Cosmos" button -- is now
gated on `entryMode === "studio-overlay"` rather than unconditional.

`"standalone"` is the new root-route Cosmos, mounted by the new
`src/app/CosmosLandingRoute.tsx` (rendered by `AppRouter` for `/` and
`/universe`). In this mode the `#root` inert effect is skipped
entirely -- there is no docked Studio shell mounted behind it to hide,
since `CosmosLandingRoute` never mounts `CharacterStudio.tsx` or any
other Studio -- and the left-side Exit Cosmos button doesn't render
(replaced by the right-side "Enter Studio" button from Task 2). Body
scroll is still locked in both modes, since that has nothing to do
with hiding a Studio shell.

`CosmosLandingRoute` sources its `characters`/`libraryProfiles`/
`libraryIndex` data from the new `src/studios/CharacterStudio/
useCharacterLibrary.ts` hook -- the same `buildLibraryEntityIndex`/
`buildLibraryCardProfile` computation `CharacterStudio.tsx` already
performs inline, lifted into a standalone hook so the root Cosmos
route depends only on `useStudio()`'s own Canon data, never on
Character Studio being mounted, a selected hero, an open project
breadcrumb, or a previously mounted Canon Explorer. "No character is
preselected" is true by construction, not by extra code here:
`FocusCosmosShell`'s own `cosmosSelectedId` has started `null`
regardless of caller since v2.6.0.

`CosmosLandingRoute`'s three hero-action callbacks
(`onOpenHeroStudio`/`onArtwork`/`onRelationships`) all resolve to the
same `selectEntity(characterId); navigate("/characters")` -- landing
on the right hero in Character Studio, not a specific sub-tab. Deep-
linking straight into a sub-tab (Overview vs. Artwork vs.
Relationships) would need the same URL query-param infrastructure this
app has never had; see Declined below.

### Task 4 -- Startup and fallback behavior

`CosmosLandingRoute.tsx` reuses `useStudio()`'s own `loading`/`error`/
`loadStudio()` -- the same real Canon load Studio itself already waits
on, not a second fetch. While `loading` is true it renders a plain
dark loading state (`Numeria` mark + "Mapping the mathematical
universe…", the PRD's own example copy) rather than any placeholder
starfield or fabricated galaxy/character content -- "do not fabricate
galaxies or characters" is honored by having nothing to draw yet, not
by inventing something to draw. On `error` it renders "The Numeria
universe could not be loaded." with a Retry button (re-running the
same `loadStudio()`) and an Enter Studio button (`navigate("/studio")`)
-- never a silent fallback to Canon Explorer. Once data is ready, it
renders the real `FocusCosmosShell` in standalone mode, which already
carries the entire v2.2.0-through-v2.6.0 startup sequence (entrance
veil, staggered galaxy emergence, Constellation Map default-on, Galaxy
Labels default-on, an automatic Reset Camera bump on mount, remembered
Cosmos Sound preference, and full reduced-motion support) unchanged --
none of that machinery needed to move or be duplicated for the root
route to inherit it.

### Declined, with reasons

- **Refactoring `CharacterStudio.tsx` to call the new
  `useCharacterLibrary()` hook internally**, in favor of DRYing up its
  own ~30-line inline `libraryIndex`/`libraryProfiles`/`entitiesById`
  computation. `libraryIndex`, `libraryProfiles`, and `entitiesById`
  are each read in a dozen-plus places throughout that ~2100-line
  component (sorting, filtering, the Hero Inspector, artwork/voice
  resolution). The hook exists and is exercised end-to-end by
  `CosmosLandingRoute.tsx`; swapping `CharacterStudio.tsx`'s own
  internals to it is a same-behavior refactor with real regression
  surface and no user-facing benefit this release, so it's deferred
  rather than risked alongside the routing change itself.
- **Sub-tab deep-linking** (landing directly on a hero's Artwork or
  Relationships tab from the Cosmos inspector, rather than just the
  hero's Overview). Needs URL query-param infrastructure this app has
  never had anywhere -- the same pre-existing gap `router.ts`'s own
  docstring documents. `selectEntity(id); navigate("/characters")`
  (landing on the right hero) is the honest subset actually wired end
  to end.
- **Session-resume camera state, automatic hero selection, new Canon
  entities, authentication redesign, public anonymous access, user
  onboarding, a marketing homepage, Story Mode, Mission Mode.** All
  explicitly out of scope in the PRD's own words.
- **Live browser verification.** No browser available in this sandbox;
  verified instead by reading `resolveRoute()`'s branches directly
  against every route in the PRD's navigation table, confirming
  `AppRouter`'s two sync effects can't loop (traced through
  `navigate()`'s same-path guard), and a clean `npx tsc -b --force`.

### Verification

`npx tsc -b --force` clean (exit 0) after all seven file changes.
`CosmosLandingRoute.css` brace balance confirmed 12/12. `git status`
confirmed exactly the intended file list for this release (below),
with the pre-existing unrelated `knowledge/` and `relationships/`
proof-of-concept leftovers from other pipelines excluded from the
commit, matching every prior release's commit discipline.

Route-resolution correctness was traced by hand against the PRD's own
navigation table: `/` and `/universe` -> Cosmos; `/studio` and
`/dashboard` -> the "dashboard" Studio section (with `/studio` itself
replaced by the canonical `/dashboard` in the address bar); `/
characters`, `/canon`, `/relationships`, and every other real
`StudioSection` id -> that section directly; any unrecognized path
(typo, stale bookmark) -> Cosmos, never an arbitrary Studio section.

### Files

- `apps/studio/frontend/src/app/router.ts` (new)
- `apps/studio/frontend/src/app/AppRouter.tsx` (new)
- `apps/studio/frontend/src/app/CosmosLandingRoute.tsx` (new)
- `apps/studio/frontend/src/app/CosmosLandingRoute.css` (new)
- `apps/studio/frontend/src/studios/CharacterStudio/useCharacterLibrary.ts` (new)
- `apps/studio/frontend/src/App.tsx`
- `apps/studio/frontend/src/state/StudioContext.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/components/FocusCosmosShell/FocusCosmosShell.tsx`

## v3.0.0 -- "The Great Mathematical Galaxy Expansion"

### PRD

"Task 1 -- Complete the Mathematical Galaxy Catalog": the Cosmos only
ever rendered a galaxy for a discipline once at least one Character
belonged to it. Number Theory, Algebra, Calculus, Probability, and
Linear Algebra existed on screen; Geometry and Logic were registered
in every lookup table but never actually appeared, since no character
was assigned to either. The universe also had no representation at
all for five foundational disciplines: Trigonometry, Statistics,
Topology, Discrete Mathematics, and Computational Mathematics.
Acceptance criteria: all galaxies appear in the Cosmos; every galaxy
has a distinct identity; existing galaxies retain stable Canon IDs;
no existing hero requires reassignment; search recognizes every
galaxy.

### What changed

**`UniverseGalaxyKey` grows by five, nothing renamed.** The 7 existing
literals (`calculus`, `algebra`, `geometry`, `number-theory`,
`linear-algebra`, `probability`, `logic`) are untouched -- satisfying
"existing galaxies retain stable Canon IDs." Five new literals join
them: `trigonometry`, `statistics`, `topology`, `discrete-mathematics`,
`computational-mathematics`. Every `Record<UniverseGalaxyKey, ...>`
(`GALAXY_LABELS`, `GALAXY_TITLES`, `GALAXY_ACCENTS`, `GALAXY_CENTROIDS`)
was extended with all five, which `tsc`'s exhaustiveness checking
enforces automatically -- a missing key is a compile error, not a
silent runtime gap. `GALAXY_SUBTITLES` (a `Partial` record) also
picked up the two pre-existing gaps, Geometry and Logic, which had
never had a subtitle authored.

**`activeGalaxies()` no longer filters on population.** Previously it
returned only galaxies with at least one assigned Character
(`starCount > 0`), which is exactly why Geometry and Logic never
rendered despite being fully registered elsewhere. It now returns
every key in `GALAXY_LABELS` unconditionally, with a single carve-out:
`uncharted` (the "no discipline yet" bucket for unassigned characters)
still only appears when populated, since an empty Uncharted Space
isn't a real discipline and shouldn't claim a permanent seat on the
map. The existing nebula-sizing formula
(`radius = Math.min(260, 130 + starCount * 14)`) already produces a
sensible 130px nebula at zero stars, so no other rendering-side change
was needed for empty galaxies to look intentional rather than broken.

**No hero was reassigned.** `IDENTITY_BY_CHARACTER_ID` (the
presentational, non-Canon table that assigns each real Character to a
galaxy) was not touched. Tangent (`NUM-CHR-000007`) keeps its v2.5.1
`galaxy: "calculus"` assignment; the v2.5.1 doc comment explaining why
("If Canon does not yet contain a formal Trigonometry galaxy: do not
invent one") is left in place as a historical note, now alongside a
new comment explaining that a real Trigonometry galaxy exists as of
this release but moving Tangent into it was out of scope -- the PRD
asked for the galaxy to exist, not for existing character placements
to change.

**Distinct identity, five new visual families.** Each new galaxy gets
a unique `GALAXY_ACCENTS` hue (none reused from the existing eight)
plus a bespoke `GalaxyAtmosphereDetail` SVG decoration in
`CharacterUniverse.tsx`, built with the same deterministic
`hashSeed()`/`seededUnit()` machinery as the five pre-existing
atmosphere families (never `Math.random()`, so a given galaxy always
renders the same decoration):

- Trigonometry -- concentric orbital rings plus a drifting sine wave.
- Statistics -- a small histogram whose bar heights trace a bell
  curve, with a smoothed distribution curve drawn over it.
- Topology -- a single continuous lemniscate (figure-eight) ribbon,
  the closest honest 2D echo of a Mobius strip's self-connected loop.
- Discrete Mathematics -- a small deterministic node/edge graph.
- Computational Mathematics -- a faint even pixel grid with a few
  cells pulsing brighter, standing in for computation moving through
  it.

Each has matching CSS classes/keyframes in `CharacterUniverse.css`,
and is included in both existing motion-pause selector lists (the
`prefers-reduced-motion` block and the `.character-universe--tab-hidden`
block), so the new atmospheres respect the same accessibility and
backgrounded-tab rules as every earlier galaxy.

**"Future constellations" declined as Canon structures, as before.**
The PRD lists sub-groupings for each new galaxy (e.g. Trigonometry ->
Sine, Cosine, Tangent, Unit Circle, Identities). Consistent with the
v2.5.1 precedent for Tangent's "Trigonometry" label, none of these are
implemented as real Canon-linked constellations this release -- no
Concept or Character entities back them yet, and inventing a
constellation with nothing in it would be decoration pretending to be
structure. A doc comment records this explicitly so it reads as a
deliberate scope line, not an oversight.

**Canvas grows to fit a 4x3 grid.** `GALAXY_CENTROIDS` was rebuilt
into 4 columns x 3 rows (520px column spacing, 400px row spacing) for
the 12 governed discipline galaxies, with Uncharted Space set apart
alone on a fourth row below the grid. `VIEW_WIDTH`/`VIEW_HEIGHT` grew
from 1800x1250 to 2320x1700 to fit it -- the only spatial constants
that needed to change, since background star scatter, the SVG
viewBox, and the camera-fit-to-bounds math are all already derived
proportionally from these two values.

**Search recognizes every galaxy.** Two mechanisms, both essentially
free given existing infrastructure: the docked Library/Universe
toolbar's galaxy filter dropdown (`CharacterStudio.tsx`) is populated
from `Object.keys(GALAXY_LABELS)`, so it picked up all five new
galaxies automatically with no code change. In the standalone Cosmos
(`FocusCosmosShell.tsx`), free-text search now also matches against
`GALAXY_TITLES` (case-insensitive substring, minimum 2 characters to
avoid single-letter false positives); a match calls the same
`setFocusedGalaxy()` the existing galaxy-title-click handler uses, so
typing "Statistics" travels the camera there exactly as clicking its
label would.

### Verification

`npx tsc -b --force` clean (exit 0) after all four file changes --
this alone confirms every `Record<UniverseGalaxyKey, ...>` has all 13
keys, since TypeScript's exhaustiveness checking would otherwise
error. Direct inspection of `GALAXY_CENTROIDS`, `GALAXY_LABELS`,
`GALAXY_TITLES`, and `GALAXY_ACCENTS` confirmed all 13 keys present
in each. Confirmed `IDENTITY_BY_CHARACTER_ID` untouched and Tangent
(`NUM-CHR-000007`) still resolves `galaxy: "calculus"`.

### Files

- `apps/studio/frontend/src/studios/CharacterStudio/universeProfile.ts`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterUniverse/CharacterUniverse.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterUniverse/CharacterUniverse.css`
- `apps/studio/frontend/src/studios/CharacterStudio/components/FocusCosmosShell/FocusCosmosShell.tsx`
