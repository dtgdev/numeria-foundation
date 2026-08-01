# Character Navigation & Context Preservation (v1.27.1)

## What prompted this

A PRD titled "Never leave the user wondering if something happened," describing
a real, observed problem in Character Studio: clicking a Library card selects
a hero internally, but the Hero Command Deck (which can be several screens
below the Library grid) never scrolls into view -- the user's click appears to
do nothing. The same was true of every tab-opening action: clicking "Open
Artwork" or "Relationships" switched the active tab, but the viewport stayed
wherever it was, so a user scrolled halfway down a long tab's content would
switch tabs and see... whatever was already on screen, not the new content.

The PRD's own framing: "every action that changes content outside the visible
viewport must automatically bring that content into view... the application
must transport the user to the destination." Explicitly scoped as UX/
navigation only -- no new Canon model, no new backend APIs, no new data
structures, no URL routing, no React Router, no browser history.

## What shipped

### `characterNavigation.ts` -- the shared "transport" primitive

Every navigation action in this Studio (Library card select, tab bar, Hero
Command Deck's stat tiles and Open Artwork/Relationships buttons, Add
Portrait shortcut, Back to Library) needs the same three steps: scroll the
destination into view, move keyboard focus there, and respect the user's
reduced-motion preference. `scrollAndFocus(el)` does exactly this --
`el.scrollIntoView({ behavior, block: "start" })` then
`el.focus({ preventScroll: true })` -- reading `prefers-reduced-motion` live
(not cached) to choose `"smooth"` vs `"auto"`, the same convention
`CharacterStudio.css`'s existing reduced-motion rules already use for the
v1.26.0 tab-panel fade.

### The "pending navigation intent" ref pattern

The hard part of this release wasn't the scrolling -- it was sequencing it
correctly against React's render cycle. A card click calls `selectEntity()`
(context state, async-feeling but actually synchronous within the event);
the Hero Command Deck for the *new* character doesn't exist in the DOM until
after that state update commits and the component re-renders. Scrolling
immediately, inside the click handler, would scroll to the *previous*
character's (soon to be replaced) Hero section.

The fix: two `useRef`s that carry an instruction for the *next* effect run
without themselves causing a re-render.

- `pendingScrollTarget = useRef<"hero" | "tab" | null>(null)` -- set to
  `"hero"` or `"tab"` by a handler immediately before the state change that
  will make the destination exist, then read and cleared by whichever of two
  effects (`[selectedCharacter?.id]`-keyed for Hero, `[activeTab]`-keyed for
  tab panel) fires as a result.
- `skipNextTabReset = useRef(false)` -- the existing v1.25.0 behavior resets
  `activeTab` to `"overview"` on every character selection. The Add Portrait
  shortcut deliberately selects a character *and* picks the Artwork tab in
  one action; this flag tells that reset effect to stand down for one run so
  the deliberate tab choice isn't clobbered back to Overview.

Four real scenarios this had to get right, all traced through React's
automatic-batching + effect-ordering semantics before implementation:

1. **Card select (no explicit tab)** -- scroll to Hero only.
2. **Tab bar / Hero Command Deck button click** -- scroll to the tab panel
   only; the Hero stays where the user left it.
3. **Re-clicking the already-active tab** -- `setActiveTab(x)` when `x` is
   already the active value is a same-value no-op (`Object.is` bail-out), so
   the `[activeTab]` effect would never fire. `handleNavigateTab` special-
   cases this: scroll immediately instead of deferring to the effect.
4. **Add Portrait / Continue Artwork on a *different* character while
   already viewing another character's Artwork tab** -- same no-op problem
   as #3, but for `activeTab` specifically staying `"artwork"` across the
   character switch. `handleQuickArtwork` carries the same immediate-scroll
   fallback.

### Every Command Deck action, not just the two named in the PRD

The PRD names "Open Artwork" and "Relationships" explicitly, then says
"Story/Voice/Learning/Animation... apply identical behavior" and "there
shall be no exceptions." Rather than touching each button individually,
every one of Hero Banner's tab-opening controls (the two labeled buttons
*and* all six stat tiles) already called a single `onNavigateTab` prop --
so repointing that one prop from `setActiveTab` to `handleNavigateTab` gave
every one of them scroll + focus + arrival highlight for free, with zero
changes inside `HeroBanner.tsx` itself.

### Arrival highlight

`.character-panel--arriving` (`CharacterStudio.css`): a ~700ms `outline`
glow keyed to the selected character's own accent color (not a fixed brand
color, consistent with every other accent-driven surface in this Studio),
applied via `outline` rather than `box-shadow` so it layers cleanly on top
of each target's own existing shadow/border instead of overwriting it. Fully
disabled under `prefers-reduced-motion: reduce`, matching the same pattern
`scrollAndFocus()` uses on the JS side.

### Add Portrait / Continue Artwork shortcut

`CharacterLibraryCard`'s existing pending-status overlay (from v1.27.0,
"Portrait approved -- art pending" / "Artwork in progress") gained a real
button beneath the status text, using the PRD's exact action wording ("Add
Portrait" / "Continue Artwork"). Clicking it selects the character and jumps
straight to the Artwork tab in one action, `stopPropagation()`-ed so it
doesn't also fire the card's own select-and-scroll-to-Hero behavior.

### Back to Character Library

A persistent control above the Hero Command Deck once any character is
selected, scrolling back to the Library header (`tabIndex={-1}`, itself now
a real scroll/focus target).

## Deliberately declined / honestly scoped down

**Appearance and Composition navigation.** The PRD lists these alongside
Artwork/Relationships/Stories/Voice/Learning/Animation as requiring identical
navigation behavior. `CharacterStudio.tsx`'s tab model (`TAB_ORDER`) only has
7 tabs: overview, relationships, stories, learning, voice, artwork,
animation. "Character Appearance Studio" and "Composition Bible Studio" are
real, separate Studio components elsewhere in this app, entirely outside this
file's navigation model and this release's file scope. Wiring them would mean
either building cross-Studio routing (explicitly out of scope: "no URL
routing... no React Router integration") or duplicating this Studio's tab
system inside two other Studios -- neither is a "purely a UX/navigation
improvement on top of the existing Character Studio," which is what this
release was scoped to. Declined, not silently dropped.

**A dedicated "Portrait editor."** The PRD's Add Portrait shortcut asks to
"scroll to Portrait section, focus Portrait editor." No such editor exists
inside `CharacterStudio.tsx` -- the Artwork tab has exactly one Card (the
artwork gallery, from a prior release) that lists every artwork record for
the character, including the portrait-slotted one. The shortcut navigates
there honestly rather than inventing a new destination that isn't real.

**Deep linking / URL routing / browser history.** Explicitly out of scope in
the PRD itself. Selection persistence across tab switches already worked
before this release (it's local React state, not reset by tab changes) --
this release didn't need to add anything for that acceptance criterion, only
verify it still held after wiring `handleNavigateTab` everywhere.

## Verification

`npx tsc -b --force` in `apps/studio/frontend`: clean (exit 0).

Traced all four navigation-intent scenarios (see above) against React 18's
automatic batching and effect-dependency semantics by hand before and after
implementation; found and fixed one real bug during that process --
`handleQuickArtwork` originally deferred its scroll entirely to the
`[activeTab]` effect, which silently no-ops when a second pending character
is quick-actioned while the Artwork tab is already showing a different
character's take gallery (scenario 4 above). Fixed with the same
immediate-scroll fallback `handleNavigateTab` already used for scenario 3.

Confirmed by reading `HeroBanner.tsx` directly that all 8 of its
tab-opening controls (2 labeled buttons + 6 stat tiles) route through the
single `onNavigateTab` prop, meaning repointing that one prop to
`handleNavigateTab` extends the new navigation behavior to every one of them
without any changes inside `HeroBanner.tsx`.

Confirmed `CharacterLibraryCard`'s outer element was already a native
`<button type="button">`, so Enter/Space keyboard activation (PRD
requirement) needed zero additional code -- native browser behavior, not
reimplemented.

Confirmed no CSS in this Studio depends on `HeroBanner`'s root element being
a *direct* child of `.character-studio-canvas` (the one rule that touches
direct children, `.character-studio-canvas > *`, only sets
`min-width`/`max-width`, not positional selectors) before wrapping it in the
new `heroSectionRef` container div.

## Files

- `apps/studio/frontend/src/studios/CharacterStudio/characterNavigation.ts` (new)
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.css`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterLibraryCard/CharacterLibraryCard.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterLibraryCard/CharacterLibraryCard.css`
- `docs/architecture/CHARACTER_NAVIGATION_CONTEXT_PRESERVATION.md` (new)
