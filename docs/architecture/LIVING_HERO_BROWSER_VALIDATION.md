# Living Hero Browser Validation & Polish (v3.8.1)

## Vision

v3.8.1 asked for a browser-based validation pass over the seven
representative heroes v3.8.0 shipped a system for (Detective
Derivative, Gradient, Function, Fraction Twins, Euler, Constant,
Vector), a polish pass fixing whatever that testing found, and Skip /
Replay controls for the Hero Entrance Sequence.

## Environment constraint, and the honest substitute

This sandbox has no connected Chrome extension (`list_connected_browsers`
returned empty) and no network access to install a headless browser
(`pip install playwright` and `npm install playwright` both hit a
403 from the sandbox's egress proxy) -- there was no way to literally
click through the running app in a browser window this session.

The substitute used instead, and the reason it's a reasonable one:
every one of the seven heroes now has a real `CharacterDna` record
(`knowledge/character-dna/`), so every check the PRD asked for could
be run against real data through the *actual* functions the browser
would call at render time -- `build_portrait_prompt()`,
`signatureEffectFamily()`, the symbol/artifact resolution logic in
`HeroIntroduction.tsx` -- not simulated or guessed. This surfaced
real bugs (below), which a purely visual skim might have missed and
a purely code-reading pass without running the real data through it
would have missed too.

One genuine limitation this substitute can't cover: no `Artwork`
record with `category: signature_portrait` exists yet for *any* of
the 19 characters (`knowledge/artwork/*/entity.yaml` grep confirms
this), so there is no already-generated Hero Command Deck portrait
image to visually inspect for stray text. The "no readable text"
requirement is satisfied structurally (the prompt constraint added in
v3.8.0 is present and unconditional for every `signature_portrait`
request), but hasn't been confirmed against a rendered pixel yet --
that will only be possible once a real portrait is generated for one
of these heroes.

## Task 1 findings (all seven heroes, real DNA data)

- **DNA-derived appearance**: correct and populated for all seven.
  Testing Euler specifically surfaced a real Canon data-quality
  issue: `hair_color` sometimes holds a short attribute ("Dark
  Brown") and sometimes an already-complete descriptive sentence
  ("Long silver-blonde hair with subtle blue highlights that shimmer
  like starlight."). The old unconditional concatenation produced a
  broken clause ("Short Long silver-blonde hair...hair"); fixed in
  Task 2 below.
- **Signature effect family**: real domain-driven system confirmed
  working, but the keyword list didn't cover three of the seven real
  `mathematical_domain` strings on file ("Multivariable Calculus",
  "Function", "Mathematical Exploration"), so Gradient collided into
  the same family as Detective Derivative, and Function/Euler/Vector
  all fell through to "default" together -- undercutting "every hero
  feels distinct". Fixed in Task 2 below.
- **Symbol resolution**: correct for all seven -- each hero's DNA
  `identity.mathematical_symbol` is a real short glyph ("d/dx", "∇",
  "f(x)", "½", "e", "C", "→"), Canon's own `symbol` field is long
  prose for all seven, and the existing v3.7.2/v3.8.0 guard correctly
  prefers the DNA glyph every time. No bug found.
- **Artifact awakening**: real data exists for all seven
  (`clothing.mathematical_artifact`), but two of the seven (Gradient,
  Vector) have full lore-paragraph artifact text (190+ and 700+
  characters) instead of a short badge name. Rendered verbatim in
  "Their {artifact} awakens.", that produced an absurd run-on
  sentence filling the overlay. Fixed in Task 2 below.
- **Entrance timing**: the beat spacing itself (materialize -> artifact
  at +1.8s -> speaking at +1.7s) reads naturally and was left
  unchanged. Found a real narrow-screen bug in the same area: the
  fallback portrait-symbol glyph used a fixed `4rem` font-size, the
  only non-`clamp()` text size left in the file. Fixed in Task 2.
- **Reduced-motion**: existing CSS coverage for individual beat
  animations was already complete, but the *sequence itself* still
  ran its full ~10s of staged `setTimeout`s under reduced motion --
  each transition was instant, but the learner still waited through
  the same real-time length. Task 3 replaces this with a real skip
  to a brief reveal (see below).
- **Mobile / narrow-screen**: `HeroBanner.css` already carries real
  breakpoints (860px, 640px) for the Hero Command Deck layout and the
  Hall of Heroes grid uses `auto-fit` (no breakpoint needed). The
  8-stage Evolution Journey timeline (`flex-wrap: wrap`) was not
  covered and would wrap mid-stage, orphaning a connector dash at the
  end of one row. Fixed in Task 2.

## Task 2 -- fixes (polish only, no new features)

1. **`_dna_clause()` prompt bug** (`prompt.py`) -- a field is now
   treated as an already-complete descriptive phrase (used verbatim,
   no generic suffix appended) when it's long or already names its
   own noun, instead of unconditionally concatenating hair_style +
   hair_color and appending "hair"/"eyes". Verified against real
   Euler data: the assembled clause now reads "...Long silver-blonde
   hair with subtle blue highlights that shimmer like starlight,
   Deep emerald green with tiny golden mathematical constellations
   reflected in the iris" -- no more duplication.
2. **Signature effect family collisions** (`characterProfile.ts`) --
   added `"multivariable" -> linear-algebra` (checked before the
   plain `"calculus"` keyword, since "Multivariable Calculus"
   contains "calculus" as a substring -- routed to linear-algebra
   since multivariable calculus is fundamentally about gradient/
   vector fields, the same domain "vector"/"matrix" already map to)
   and `"function" -> algebra` (real curriculum vocabulary, not a
   one-off special case -- function notation is foundationally
   taught in algebra).
3. **Artifact-awakens line length guard** (`HeroIntroduction.tsx`) --
   `mathematicalArtifact` is now only treated as displayable when
   it's <= 60 characters, mirroring the existing `mathematicalSymbol`
   guard's shape exactly. Too-long artifact text skips the beat
   entirely (the existing `hasArtifactBeat` gate), never truncates
   into a fragment.
4. **Portrait-symbol overflow on narrow screens**
   (`HeroIntroduction.css`) -- `.hero-intro-portrait-symbol`'s
   `font-size` changed from a fixed `4rem` to `clamp(2.2rem, 9vw,
   4rem)`, scaling with the portrait frame's own `clamp()` sizing
   like every other text element in the file already does.
5. **Evolution Journey timeline mobile spacing**
   (`HeroBanner.css`) -- inside the existing `@media (max-width:
   640px)` block, `.hero-forge-timeline-track` switches from
   `flex-wrap: wrap` to a horizontally scrollable single row
   (`overflow-x: auto`), avoiding the orphaned-connector wrapping
   artifact.

## Task 3 -- Skip / Replay controls

- **Skip** was already always available (`.hero-intro-skip` renders
  unconditionally); unchanged.
- **Replay** is new: `HeroBanner` gained an optional
  `onReplayIntroduction` prop rendering a "Replay Introduction"
  button in its existing actions row, wired in `CharacterStudio.tsx`
  to `setShowHeroIntroduction(true)`. It naturally only becomes
  visible/clickable once the sequence completes: the introduction
  overlay it sits underneath has an opaque `#05060b` background and a
  higher `z-index` for its entire run, so the button is covered (and
  the click target unreachable) until the overlay unmounts -- no
  extra conditional needed.
- **Once per hero per session**: `hasSeenHeroIntroduction()` /
  `markHeroIntroductionSeen()` moved from `localStorage` to
  `sessionStorage`. The prior `localStorage` version persisted the
  "seen" flag forever (every future browser session too), which is
  stricter than "once per session" and left no way to see the
  introduction again without manually clearing storage.
  `sessionStorage` clears on tab/browser close, which is exactly
  "once per session".
- **Reduced-motion uses a brief fade**: a new `prefersReducedMotion()`
  check, read once per mount, skips the full 6-beat staged sequence
  entirely and jumps straight to the "speaking" stage (the one that
  shows the hero's real name, portrait, and voice), handing off
  quickly afterward (waits for the real voice line to finish if one
  exists, or a short fixed 1.2s window if not). The overlay's own
  veil keeps its simple background opacity fade either way -- a plain
  fade is the one motion reduced-motion guidance treats as safe, and
  nothing here adds new motion beyond it.
- **Voice/artifact effects stop cleanly on skip**: `finish()` now
  calls `audioRef.current?.pause()` explicitly before triggering
  `onComplete()`, rather than relying solely on the parent's
  unmount (which does also work today, since `onComplete` triggers a
  synchronous state update in `CharacterStudio.tsx` -- but an
  explicit pause removes any doubt and guards future callers).

## A real, unplanned finding: `tsc --noEmit -p .` was checking nothing

This session's whole-history verification shorthand,
`tsc --noEmit -p .`, points at the frontend's root `tsconfig.json`,
which declares `"files": []` and only `references` two sub-projects.
Running it directly (rather than through `tsc -b`, which follows
project references) silently type-checks zero files --
`--listFiles` under that invocation prints nothing. The PRD's own
acceptance bar, `tsc -b --force`, is the first time this session ran
the real build-mode check, and it surfaced two real, pre-existing
bugs that had been sitting invisibly the whole time:

- `HeroBanner.tsx` importing `labelForArtworkCategory` (from v3.8.0)
  and never using it -- removed.
- `PortraitHotspots.tsx` (from v3.7.1): `const hotspots: Hotspot[] =
  [...].filter(...)` only contextually types the *result* of
  `.filter()`, not the array literal before it, so each hotspot's
  `key: "artifact"` etc. widened to plain `string` and never matched
  `HotspotKey`. Fixed by splitting the literal and the filter into
  two statements so the literal gets its own direct contextual type.

`tsc -b --force` now passes cleanly. Every future release in this
series should verify with `tsc -b --force`, not `tsc --noEmit -p .`.

## Files changed

- `packages/numeria-forge/src/numeria_forge/artwork/prompt.py` --
  `_dna_clause()` already-a-phrase guard (Task 2).
- `apps/studio/frontend/src/studios/CharacterStudio/characterProfile.ts`
  -- `SIGNATURE_EFFECT_FAMILY_BY_KEYWORD` additions (Task 2).
- `apps/studio/frontend/src/studios/CharacterStudio/components/HeroBanner/HeroBanner.tsx`
  -- dead import removal (build fix), `onReplayIntroduction` prop +
  button (Task 3).
- `apps/studio/frontend/src/studios/CharacterStudio/components/HeroBanner/HeroBanner.css`
  -- timeline mobile scroll (Task 2).
- `apps/studio/frontend/src/studios/CharacterStudio/components/HeroIntroduction/HeroIntroduction.tsx`
  -- artifact length guard (Task 2), sessionStorage +
  prefersReducedMotion + explicit audio pause (Task 3).
- `apps/studio/frontend/src/studios/CharacterStudio/components/HeroIntroduction/HeroIntroduction.css`
  -- portrait-symbol clamp (Task 2).
- `apps/studio/frontend/src/studios/CharacterStudio/components/PortraitHotspots/PortraitHotspots.tsx`
  -- `Hotspot[]` type-narrowing fix (build fix).
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx`
  -- wires `onReplayIntroduction` (Task 3).

## Verification

- `tsc -b --force` -- clean (after clearing the stale
  `.tsbuildinfo` cache to force a full recheck).
- Real Canon-data prompt assembly script against Euler's real
  DNA/Canon YAML -- confirms the `_dna_clause()` fix produces a clean,
  non-duplicated appearance clause.
- Real per-hero data audit (Python script over all 7 characters' real
  DNA YAML) -- confirms the effect-family fix resolves the Gradient/
  Derivative and Function/default collisions; confirms symbol
  resolution was already correct for all 7; confirms the artifact
  length split (5 short badge names vs. 2 lore paragraphs) that
  motivated the Task 3 guard.
- `ast.parse()` on `prompt.py` -- clean.
- No pytest available in this sandbox (no network access to install
  it); Python-side verification relied on the real-data script above,
  consistent with this constraint noted in prior releases.
