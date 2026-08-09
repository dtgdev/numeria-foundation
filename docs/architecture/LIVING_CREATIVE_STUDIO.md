# Living Creative Studio (v7.9.0, palette corrected in v7.9.1)

## v7.9.1 -- "Calm Canvas" (design direction locked in)

Immediate follow-up feedback after v7.9.0 shipped: "I would treat the visual direction as established: calm white/off-white canvas + real Numeria art + one Producer + one obvious action." v7.9.0's warm ivory/paper/linen/wood/gold/navy/green studio palette (the "atelier" treatment -- a wood-toned Studio Desk, navy/green book spines, a saturated peach-to-navy time-of-day gradient) is corrected here to the calm neutral canvas this statement establishes as the standing direction for FrontDoor and its future iterations.

**What changed (CSS only -- no structural, data, or behavioral change):**

- `.front-door`'s scoped `--numeria-surface` / `--numeria-border` / `--numeria-shadow-card` overrides are removed entirely. FrontDoor no longer reskins itself; it uses the exact same real, already-defined neutral tokens every other Studio page uses.
- The seven warm `--studio-*` tokens (`ivory`/`paper`/`linen`/`wood`/`graphite`/`gold`/`navy`/`green`) are replaced with exactly two calm, real-token-backed accents: `--studio-ink` (`--numeria-canon-blue-dark`, the same accent already used for the Producer persona line and chip hover) and `--studio-ink-soft` (`--numeria-text-muted`). No new colors are invented.
- The time-of-day Living Background is recalibrated from a saturated peach/tan/navy-night gradient to an almost-imperceptible off-white/gray tonal shift -- still a real, once-per-visit clock signal, now atmosphere rather than a competing visual event.
- The Studio Desk wrapper drops its wood/linen gradient for a plain off-white panel (same surface/border tokens as every card on the page).
- Book spines drop their navy/green colored blocks for calm off-white cards with a single thin accent-colored left border (`--studio-ink` for finished, `--studio-ink-soft` for in-progress) -- real state signal without color-blocking competing with the Producer card.
- Cast-portrait ring, universe-stat count color, and the carousel's resting background all move from warm tones to the same calm neutral/accent pair.

**Why this is the right correction.** "One Producer + one obvious action" only reads clearly when nothing else on the page fights it for visual weight. A wood-grain desk and colored book spines are exactly that kind of competition. Removing the custom palette and inheriting the app's real global tokens also means FrontDoor can never visually drift from the rest of Studio again -- there is no second palette to keep in sync.

**Verification.** `npx tsc -b --force`: clean. CSS brace balance: 97 open / 97 close. `grep` confirms zero remaining references to any removed `--studio-paper`/`-linen`/`-wood`/`-graphite`/`-navy`/`-green`/`-ivory` token. All structural markup, `livingStudio.ts` data logic, and motion timing from v7.9.0 are untouched -- this is a palette-only pass.

**Files changed:** `apps/studio/frontend/src/intelligence/FrontDoor/FrontDoor.css` only.

---

## v7.9.0 original release

## What shipped

The feedback that drove this release, verbatim: "The current page has the Google simplicity, but it doesn't yet have the Numeria soul... Google's product is search. Numeria's product is imagination." The user's own design philosophy: "Remove interface. Add wonder." and "Google says: 'Search.' Numeria should say: 'Come in. Let's create something beautiful together.'" The explicit acceptance bar: the page stays centered on one search box and one Producer; every image is real, existing Numeria artwork; the active production's artwork is featured automatically; motion is gentle and never distracting; the interface stays as simple as Google while feeling unmistakably like Numeria.

This release keeps every one of FrontDoor's four v7.4.0-v7.8.0 sections (intent bar, Producer recommendation, Continue Creating, Results/Producer Conversation) completely unchanged in structure, data flow, and behavior, and layers real atmosphere around them:

- **Living Background.** A full-viewport gradient wash tied to the creator's own local clock (`resolveTimeOfDay()`), computed once per page load -- morning/afternoon/evening/night, each a distinct warm (or, at night, cool) gradient. Never a live-ticking clock; never fabricated imagery.
- **Studio Cast strip.** Up to 5 real character portraits (`buildStudioCast()`), shown only for characters with an actual published portrait-slot `Artwork` -- decorative, non-interactive, "quietly inhabiting the studio" per the vision doc. Today's Canon has 10 such characters.
- **Studio Desk.** The unchanged intent input and suggestion chips, now wrapped in a warm paper/linen frame (`.front-door-desk`) -- the "search box becomes a desk," with no change to the input's behavior.
- **Hero Moment.** The active production's own real published art, shown atop the Producer card: a Character's approved portrait for a Hero task, or a Book's most recently published scene illustration for a Book task (`resolveStudioHeroMoment()`, reusing the Dashboard's already-shipped `resolveHeroArtwork()` for books). Renders nothing -- not a placeholder -- when no real published art exists yet for the current recommendation.
- **Your Bookshelf.** Every real Book from the existing `WorkInProgress[]` inventory, rendered as a row of clickable book spines (`buildBookshelf()`), in-progress books first. Today's Canon has 6 real books. Clicking a spine reuses the exact same `handleContinueItem` navigation Continue Creating already uses.
- **Your Universe.** A compact 4-tile stat row (characters / books / illustrations / animations) pulled from the Dashboard's already-shipped `buildUniverseStatistics()`, plus an ambient artwork carousel (`buildStudioArtworkCarousel()`) that slowly crossfades through real published/approved artwork takes every 24 seconds. Today's Canon has 20 published `ArtworkTake` entities feeding the carousel.
- **Gentle motion.** A one-time fade/scale reveal on the Hero Moment image, a slow opacity crossfade on the carousel, and a subtle lift on book-spine hover -- all wrapped in `@media (prefers-reduced-motion: no-preference)` or gated in JS so a reduced-motion visitor sees static content, never a flash.

## Architecture

`apps/studio/frontend/src/intelligence/FrontDoor/livingStudio.ts` (new) is a pure presentation module with no Canon reads of its own. Every function either reads the `entities: CanonEntity[]` / `WorkInProgress[]` FrontDoor already has in memory, or calls straight into `dashboardProfile.ts`'s already-shipped (v1.10.0-v1.12.0) resolvers -- `buildUniverseStatistics()`, `buildRecentArtworkGallery()`, `buildCharacterCarousel()`, `resolveHeroArtwork()` -- so every count and image on this page is the same real, compiler-agreeing number the Dashboard already shows, never a second, possibly-disagreeing calculation. The one new piece of Canon-reading logic, `resolveHeroPortraitArtworkId()`, mirrors `heroWorkflow.ts`'s own private "has a published portrait" bar exactly, just returning the id instead of a boolean.

`FrontDoor.tsx` wires in five new `useMemo`-computed values (`heroMoment`, `bookshelf`, `universeWindow`, `artworkFrames`, `cast`) plus a `useState`-once `timeOfDay` and a reduced-motion-aware `useEffect` driving the carousel's active frame. All four pre-existing sections (Producer card, Results, Continue Creating, footer) are untouched in logic; only new markup is layered around and inside them (a hero `<img>` inside the existing `.producer-card`, a desk wrapper around the existing input row).

`FrontDoor.css` scopes a new warm palette (`--studio-ivory`, `--studio-paper`, `--studio-linen`, `--studio-wood`, `--studio-graphite`, `--studio-gold`, `--studio-navy`, `--studio-green`) to `.front-door` only, and overrides `--numeria-surface` / `--numeria-border` / `--numeria-shadow-card` at that same scope -- these cascade automatically to every already-existing descendant component (`.producer-card`, `.front-door-result-card`, `.producer-conversation-book-row`, ...) that already reads those tokens, without touching any other component's CSS file or any other Studio page.

## Verification

`npx tsc -b --force` in `apps/studio/frontend`: clean, no errors. CSS brace balance: 98 open / 98 close. className cross-reference: every class referenced in the new `FrontDoor.tsx` JSX (`front-door-cast*`, `front-door-desk`, `producer-hero-moment`, `front-door-bookshelf*`, `front-door-book-spine*`, `front-door-universe-*`, `front-door-carousel*`, `front-door-time-*`, `front-door-mark-icon`) has a matching CSS rule, confirmed by diffing the extracted class sets. `front-door-continue` (a pre-existing v7.4.0 section wrapper with no dedicated CSS rule, styled only by inherited `.front-door` grid gap) is a pre-existing gap unrelated to this release and left untouched.

**Real-data trace, run against today's actual Canon** (94 `ArtworkTake`, 27 `Artwork`, 19 `Character`, 6 `Book` entities):

- Portrait-slot `Artwork` entities with a real published `ArtworkTake`: 10 of 19 characters (`NUM-CHR-000001/2/3/5/8/12/...`) -- the Studio Cast strip renders up to 5 of these as real, non-placeholder portraits.
- Published `ArtworkTake` entities: 20 -- `buildStudioArtworkCarousel()` (filtered to Published/Approved status) has real material to crossfade through.
- Real Book entities: 6 -- `buildBookshelf()` renders 6 real spines, sorted in-progress-first.
- `buildStudioUniverseWindow()` reuses the exact characters/books/illustrations/animations tiles `buildUniverseStatistics()` already computes for the Dashboard -- same real numbers, no re-derivation.
- Hero Moment resolution is dynamic per the Producer's current top recommendation; both branches (Character portrait via `resolveHeroPortraitArtworkId()`, Book scene art via the Dashboard's `resolveHeroArtwork()`) were confirmed against real data in the v1.10.0/v7.7.0 releases that first shipped those resolvers, and render nothing (not a placeholder) when the current recommendation has no published art yet.

## Declined / scoped out (with reasons)

- **Pinned sketches, storyboards, palettes, brushes, a coffee mug, blueprints, dust particles, a pencil-writing animation.** This Canon has no asset category for hand-drawn studio-decor imagery -- fabricating placeholder graphics for these would be exactly the kind of invented visual this project's discipline has declined in every prior release. The vision doc's intent (a warm, lived-in creative space) is instead delivered through the real warm palette, real character portraits, real book spines, and real artwork carousel.
- **Ambient music/sound.** The user's own vision doc marks this "Future." Not built.
- **A full inverted-color "night" dark mode.** Only the background gradient and the header text color shift for the night period; every other component keeps its existing light-mode contrast, avoiding a full dark-mode contrast audit this release doesn't do.
- **A "Relationships" Universe Window tile** (the user's own mockup example showed "412 Relationships"). `StudioContext` only exposes `entities: CanonEntity[]` to this page -- no separate relationship count is available without a new Canon read, which would break `livingStudio.ts`'s "never reads Canon on its own" discipline. Declined; the tile set stays at characters/books/illustrations/animations, all real numbers already computed elsewhere.
- **A "stories" Universe Window tile alongside "books."** `dashboardProfile.ts`'s own docstring documents `stories` as counting the same Book entities `books` already counts -- showing both would double-count the same real number under two labels.
- **Fixing the pre-existing `front-door-continue` unstyled-wrapper gap** and the pre-existing dangling `--numeria-text` / `--numeria-shadow-card` (non-scoped) custom properties. Both predate this release and are out of scope; this release avoids referencing the dangling tokens for any new rule rather than silently fixing them.

## Files changed

- `apps/studio/frontend/src/intelligence/FrontDoor/livingStudio.ts` (new -- time-of-day, hero moment, bookshelf, universe window, artwork carousel, cast resolvers)
- `apps/studio/frontend/src/intelligence/FrontDoor/FrontDoor.tsx` (new imports/computed values, cast strip, desk wrapper, hero moment image, bookshelf section, universe window + carousel section; all four pre-existing sections unchanged)
- `apps/studio/frontend/src/intelligence/FrontDoor/FrontDoor.css` (warm `--studio-*` palette + scoped token overrides, time-of-day background layer, and rules for every new class)
- `docs/architecture/LIVING_CREATIVE_STUDIO.md` (new, this file)
