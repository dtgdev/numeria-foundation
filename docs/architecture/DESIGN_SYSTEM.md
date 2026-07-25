# Numeria Design Language (v0.53.0)

## What this is

Frontend-only. No new compiler work, no new Canon entities -- every
deliverable here is a token, a component, or a stylesheet under
`apps/studio/frontend/src`. The goal was narrow and concrete: Studio
already had a `tokens.css` and a `components/ui/` library from earlier
rounds, but most components didn't actually consume them -- they
hardcoded near-duplicate hex/px values instead, and in several places
(StudioShell's sidebar/header widths, StatusMessage's tone colors,
Card's every value) tokens that already existed for exactly that
purpose sat completely unused. This release is a refinement and
enforcement pass, not a from-scratch design system build: expand the
token set where it was genuinely incomplete (no font weights, no line
heights, no semantic color trios, layout tokens nobody referenced),
then rewire the real components onto it.

## Research method

Before any token or component changed, a full audit read every
`numeria-*` custom property in `styles/tokens.css`, every
`components/ui/` component, the complete icon/emoji inventory across
`src/`, the layout shell (`StudioShell`/`StudioNavigation`),
`RelationshipGraph.tsx`, `HeroBanner.tsx`, and the Animation Canon
card grid in `CharacterStudio.tsx` -- then cross-checked every
`className` this work planned to delete or relocate against an actual
grep of every `.tsx` file's rendered classes, not against the
audit's prose claims. That check mattered: the legacy CSS block in
`index.css` was reported as fully dead, but `.search-input`/
`.type-filter` (CanonStudio's search UI), `.center-state`/
`.error-state` (StudioApplication's loading/error screens), and
`.inline-error` (CharacterStudio's graph-error text) were still
load-bearing -- only reachable through that block. Those got
relocated to their real owning component's stylesheet instead of
deleted alongside the rest.

## Design tokens

`apps/studio/frontend/src/styles/tokens.css`. Everything below is
additive or a documented rename -- no existing token's *value*
changed in a way that would visibly move already-correct usages,
except the three layout tokens (see below), which were unused anyway.

**Spacing.** The existing 4px-based 8-step scale (4/8/12/16/24/32/
40/48) was already sound and unchanged; `--numeria-space-0` (0) and
`--numeria-space-9` (64px) were added for a true reset value and a
hero-scale step respectively.

**Typography.** The xs..2xl font-size scale is unchanged (nothing
consuming it should reflow); `3xl`/`4xl`/`display` were added for
Hero-scale moments. What was genuinely missing and is new: a real
weight scale (`--numeria-font-weight-regular` 400 through `-black`
900), a line-height scale (`tight` 1.1 through `relaxed` 1.65), and a
letter-spacing scale (`tight` through `wider`). Before this, every
component picked its own numeric `font-weight`/`line-height` --
Button used `800`, StudioShell's `h1` used no explicit weight at all,
HeroBanner's blockquote used `1.45` while its summary used `1.7`.
Base components now reference the shared scale.

**Color.** Brand hex values are unchanged (this wasn't a rebrand).
New: a `-soft` tint alongside each brand color for backgrounds/
selected-states that previously improvised their own light-blue/
light-purple/light-gold; and a real four-token trio (`bg`/`border`/
`text`, plus the existing base hue) for each semantic tone --
success/warning/danger/info. Before this, `Badge.css` and
`StatusMessage.css` each hardcoded their own near-duplicate tone
palettes independently (e.g. two different "success green" pairs
that happened to almost, but not exactly, match). Both now reference
the same four tokens, so a tone always means the same three colors
everywhere it appears.

**Radius / shadow.** Radius is unchanged except one addition,
`--numeria-radius-2xl` (28px), for the Hero's portrait-pending card,
which previously hardcoded that exact value. Shadow gained
`--numeria-shadow-card` (a softer elevation than `-sm`, for the base
Card component, which previously had its own one-off shadow value
that didn't match any existing token) and `--numeria-shadow-focus`
(replacing three separate hardcoded `rgba(89, 105, 216, ...)` focus-
ring declarations across Button/index.css/StudioNavigation with one
shared value).

**Motion.** `--numeria-transition-slow` (360ms) was added alongside
the existing fast/normal steps, plus two easing curves:
`--numeria-ease-standard` and `--numeria-ease-emphasized` (an
Apple-ish decelerate curve -- fast start, gentle settle). Hover lifts
on Button, Card (animation-grid cards), and the Hero stat tiles now
use `-emphasized` instead of the flat `ease` every transition used
before, which is the single biggest contributor to the "feels alive
rather than mechanical" quality the release brief asked for.

**Layout.** `--numeria-sidebar-width`/`--numeria-header-height`/
`--numeria-content-max-width` existed in `tokens.css` since an
earlier round but were never actually referenced -- `StudioShell.css`
hardcoded its own different values (`230px`/`88px`) instead. This is
the one place a token's *value* changed: the token now reads
`264px`/`76px` (a slightly wider, Apple-Mail-style sidebar and a more
compact toolbar), and `StudioShell.css` was rewired to actually
consume it, plus a new `--numeria-inspector-width` (320px) for the
right-hand inspector rail, which had the same problem.

## Icon system

`components/ui/Icon/Icon.tsx`. Before this release every icon in
Studio was a raw emoji inlined directly in JSX -- no shared visual
language, and the same glyph doing unrelated duty in different places
(✨ was simultaneously a generic "forge" action prefix, a decorative
empty-state icon, and Universe Explorer's specific icon for the
"Artifact" entity type). `Icon` is a small set of inline-SVG,
`stroke="currentColor"` line icons (one filled exception: `sparkle`,
which reads far crisper filled than outlined at icon sizes), built
entirely from primitive shapes (circles, rects, lines, simple paths)
rather than hand-drawn bezier art -- deliberately conservative given
this was built and verified without a live visual render.

Covers two things: the 8 Studio navigation icons (`dashboard`,
`explorer`, `characters`, `stories`, `world`, `canon`,
`relationships`, `build` -- replacing 🏛️🔎🦸📖🌍📚🔗🛠️ in
`StudioNavigation`/`StudioRegistry`) and a small reused-action set
(`refresh`, `sparkle`, `check`, `circle`, `search`, `close`, `plus`,
`arrow-right`) used in the "Refresh Canon" action and the "Forge
Hero"/"Forge Another Hero" buttons.

**Deliberately out of scope**, matching this project's "scoped core
first" precedent every prior round has followed: World Studio's and
Universe Explorer's decorative, entity/region-type emoji cycles
(🌲🌄🏰🌊 vs. a different 8-icon set in `WorldMap.tsx`, neither
actually driven by real region-type data -- both just cycle by
`index % n`). Unifying those, and reconciling `Δ` (HeroBanner's
watermark, U+0394) with `∆` (UniverseExplorer's Concept-type glyph,
U+2206) into one canonical symbol, is real, separable follow-up work,
not something this pass silently half-did.

## Component redesigns

**Card, Badge, StatusMessage, Button** (`components/ui/`). No API
changes -- every consumer across ~59 `Card` usages, every `Badge`,
every `StatusMessage` gets the new look for free. Card now resolves
every value (border, radius, background, shadow, padding steps) from
tokens instead of hardcoding its own; its three padding steps now
land exactly on the spacing scale (16/24/32px) instead of the
previous 14/22/30px, which matched nothing. Badge and StatusMessage
both now read their tone colors from the same semantic bg/border/text
trio in `tokens.css` instead of each maintaining an independent,
slightly-different tone palette. Button's focus ring is now
`--numeria-shadow-focus` instead of a separately-hardcoded rgba value,
and its hover/press motion uses the new emphasized easing curve.

**StudioNavigation.** The component's CSS had accumulated real drift
from its own markup: `.studio-navigation-header`/`-list` (the actual
rendered classes) had no styling at all, while `.studio-navigation-
brand`/`-logo`/`-items`/`-footer`/`-label` (dead CSS from an earlier
markup shape) were fully styled but never rendered. Rewritten so CSS
and markup match: a real brand mark (a small gradient tile + "Numeria
Studio" / "Creative Operating System", replacing what the dead
`-brand`/`-logo` rules were clearly *trying* to be), icon tiles that
highlight on the active item, tokenized spacing/color throughout, and
the dead footer/status-dot rules removed rather than left to rot
further (there's no footer element in this component and never has
been in its current markup shape).

**StudioShell.** Sidebar/inspector/header dimensions now come from
the layout tokens described above instead of being redeclared locally
in px.

**Hero (`HeroBanner.tsx`/`.css`).** The portrait frame's size used to
be declared four separate times across the file: an unconditional
300x300 base rule, a second unconditional "responsive containment"
rule further down that silently won the cascade (making the first
rule permanently dead, confirmed by reading the cascade order, not
assumed), and two media-query overrides at 1280px/720px. A direct
consequence of three rounds of incremental edits (v0.51.0's redesign,
v0.52.0/v0.52.1's portrait-pending-card additions) never getting
consolidated. Now there is exactly one source of truth: a single
`clamp(200px, 22vw, 280px)`, with the orbit rings sized as percentages
of that frame so they scale with it automatically rather than needing
their own separate breakpoint overrides. `min-height`'s duplicate
480px/420px declaration is similarly resolved to one value. Also
removed: `.hero-forge-portrait-placeholder`, CSS for a fallback state
no longer reachable since v0.52.1 replaced bare initials with the
deliberate "Portrait Coming Soon" card. Dark-surface text colors
(nickname, summary, stat labels, portrait-pending facts) now resolve
from two new inverse-text tokens (`--numeria-text-inverse-muted`/
`-soft`) instead of five different one-off `#c7cfee`-family hex
values that were all trying to be the same "translucent white on dark
background" idea. The "Forge Another Hero" button's ✨ is now the
`Icon` component.

**Relationship Galaxy (`RelationshipGraph.tsx`/new
`RelationshipGraph.css`).** The real problem this solves: Detective
Derivative alone has 72 relationships (18 `FEATURES_CHARACTER`, 47
`FOCUSES_ON`, 4 `HAS_ARTWORK`, plus a handful of 1-5 count types),
and the previous layout placed every neighbor on one flat ring with
zero collision handling -- confirmed unreadable against a live
screenshot during the v0.52.x bugfix round. The redesign groups
relationships by `type` into their own angular sector of the graph
(same-type neighbors now visually cluster instead of interleaving
randomly), and adds a legend row of toggle chips, one per relationship
type with its count. Types at or under 6 members are visible by
default; types above that threshold (the two high-cardinality types
driving most of the 72-count) start collapsed behind their chip, one
click away rather than rendered and unreadable. This is a real,
stateful behavior change (`useState` tracking manual show/hide
overrides, reset whenever the selected entity changes), not a purely
cosmetic pass. Node/edge colors are now assigned per-type from a
shared 8-color accent palette (stable via a simple string hash, so a
given relationship type always gets the same color for a given
session) instead of one flat blue for every node regardless of type.
The component also gained its own dedicated stylesheet --
`RelationshipGraph.css` -- since previously its only styling
(`.graph-node`, `.relationship-graph`, the react-flow label overrides)
lived unexplained inside `index.css`'s legacy block.

**Animation Canon cards.** CSS-only refresh of the 8-card grid in
`CharacterStudio.tsx` (Walk Cycle, Signature Entrance, Transformation,
Voice Timing, Expressions, Gestures, Visual Effects, Catchphrases): a
thin top accent bar per card cycling through the same 8-color palette
`RelationshipGraph` uses for its type legend (so the two most
"canon graph"-adjacent surfaces in Studio read as visually related),
a hover lift using the new emphasized easing, and the catchphrase
list restyled as serif/italic quotes with a gold rule instead of a
plain bulleted list -- reading as performance-bible content rather
than a generic list. (The catchphrase items already wrap themselves
in curly-quote HTML entities in `CharacterStudio.tsx`; the redesign
uses a left border rather than an added quotation-mark glyph, to
avoid doubling up.)

## What v0.53.0 does not touch

- **World Studio / Universe Explorer decorative icons.** Cataloged
  above as deliberately deferred.
- **`Δ`/`∆` glyph unification** in HeroBanner/UniverseExplorer.
- **DashboardStudio / UniverseExplorer's card-like markup**, which
  doesn't use the shared `Card` component at all today -- an existing
  inconsistency this pass didn't introduce and doesn't fix.
- **Backend, Canon schema, or compiler.** Zero Python changes, zero
  new entity types, zero new `knowledge/**/entity.yaml` content --
  consistent with the release brief.

## Verification

`tsc -b` (this project's real build-time typecheck) against the full
project `tsconfig`: clean, exit 0, after every change described above
-- including the new `Icon` component's props, `RelationshipGraph`'s
reworked state/memo structure, and `StudioRegistry`'s `icon` field
changing type from `string` to the new `IconName` union.
`vite build`/`oxlint` remain blocked on the same pre-existing,
unrelated native-binary sandbox issue documented since v0.29.0 -- not
a regression from this round.

Every class name this work deleted or relocated was checked against a
real grep of every `.tsx` file's rendered `className` (not just the
audit's prose) before deletion, both before writing the replacement
CSS and again afterward, to confirm nothing was left referencing a
class that no longer exists anywhere in the stylesheet tree.

No visual/browser render was available in this environment (no
headless browser, no screenshot tool wired to a running dev server)
-- every layout decision here (the Hero's `clamp()` sizing, the
Relationship Galaxy's angular-sector math, the token values
themselves) was verified by static review: reading the actual
cascade order, confirming class-name/selector correspondence,
tracing every prop through to its consumer, and checking brace/paren
balance programmatically. This is a real limitation worth being
honest about -- if anything here reads visually off once actually
opened in a browser, the follow-up shouldn't need another full audit,
just a targeted fix against a specific screenshot, the same pattern
that resolved the v0.52.x bug reports.
