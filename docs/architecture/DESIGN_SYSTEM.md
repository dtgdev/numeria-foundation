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

## v0.53.2 -- "The Dream UI" palette + Hero rebuild

A direct follow-up to v0.53.0, driven by an explicit reference spec
(exact hex values and an ASCII layout mockup) rather than an internal
audit. Two changes, both global in scope by request:

**Palette refresh.** Every brand/semantic token's *value* changed;
token *names* did not, so every existing `var(--numeria-canon-blue)`
etc. reference across the app -- nav, buttons, cards, badges, other
Studios' hero-like banners -- picked up the new color automatically,
with no per-component edits needed:

| Brand name | Token | Old | New |
| --- | --- | --- | --- |
| Canon Blue | `--numeria-canon-blue` | `#5969d8` | `#4f7cff` |
| Limit Violet | `--numeria-discovery-purple` | `#7568f5` | `#7b61ff` |
| Integral Gold | `--numeria-story-gold` | `#ffbf42` | `#f4b942` |
| Probability Emerald | `--numeria-success` | `#2ca56b` | `#00c896` |
| Living White | `--numeria-background` | `#f3f6fb` | `#fafbfd` |
| Delta Silver | `--numeria-delta-silver` | `#c9d1df` | `#e7edf7` |
| Aurora Cyan (new) | `--numeria-aurora-cyan` | -- | `#2dd4ff` |

`--numeria-delta-silver` was defined in `tokens.css` since v0.53.0 but
had zero real consumers anywhere in the app (checked directly before
touching it) -- so repurposing its value for "surfaces, subtle depth"
carried no risk, and the Hero glow (below) is its first real use.
Every hardcoded rgba() triplet elsewhere in the codebase that was
quietly reusing the *old* Canon Blue/Limit Violet/Integral Gold RGB
values for focus rings and decorative glows (`TextInput`, `TextArea`,
`CanonStudio`, `WorldStudio`, `WorldMap`, `StoryStudio`,
`BuildStudio`, `EntityLibrary`, `RelationshipCreatorDialog`,
`StudioNavigation`, `index.css`'s global focus ring) was swept to the
new values too -- otherwise those surfaces would have kept showing
the old palette's exact color baked into a raw rgba() rather than a
token, silently contradicting the "apply globally" intent.

**Aurora Cyan's first job**: the Hero's stat-tile hover state (a
cyan glow ring + lift) -- "interactive highlights and motion," used
nowhere else yet, deliberately sparing per the brief.

**Hero rebuild.** The v0.53.0 Hero was a dark navy/purple gradient
banner with a two-column portrait+content layout and a flat 5-stat
row. This is a ground-up replacement on the new palette's own terms:
a light `--numeria-surface` card (not dark), rounded to
`--numeria-radius-2xl`, a near-invisible border (`rgba(23,32,56,
0.05)`) instead of a hard edge, and a soft blurred Canon-Blue-to-
Delta-Silver radial glow behind the content instead of a saturated
fill. Layout is now one centered column -- name, quote, portrait, a
role/"Living Canon"/Book tag row, summary, actions -- ending in a 2x3
stat grid (Power, Stories, Lessons, Relationships, Artwork,
Animation), matching the reference mockup exactly rather than
approximately.

Two of those six tiles needed new data that didn't exist as a
reusable helper before:

- **Animation** -- `computeAnimationCompleteness` (new, in
  `characterProfile.ts`), the same "N/M authored" pattern
  `computeCompleteness` already uses, applied to the 8 Animation
  Canon fields instead of the 8 profile fields.
- **Book** (the tag row's "Book I") -- `getPrimaryBook` (new), which
  tallies the `book: {id: ...}` pointer already embedded on every
  Scene in the character's own `storyAppearances` (no extra fetch)
  and picks the most frequent one. Verified against the real repo
  directly rather than trusted on faith: Detective Derivative appears
  in scenes across all 4 books (6/4/4/4), so "most frequent" resolves
  to Book 1 -- "Book I" -- exactly matching what the reference mockup
  showed for this character, not a coincidence manufactured to fit
  it.

"Character Bonds" is no longer one of the Hero's stat tiles -- the
reference mockup only names six, and bonds already has its own full
`Card` section further down the page (`#character-bonds`) that this
change didn't touch. The content isn't gone, just no longer
duplicated in the Hero.

Verified: `tsc -b` clean (exit 0). Every class name in the rebuilt
`HeroBanner.tsx`/`.css` cross-checked both directions (every
`className` in the TSX has a matching CSS rule and vice versa) before
and after the rewrite. `getPrimaryBook`'s output checked against a
direct parse of the real repo's Scene/relationship YAML, not just
unit-level trust in the code. As with v0.53.0, no live browser render
was available -- the same limitation applies here.

## v0.55 -- "Character Color"

The user's brief for this round was nine words long, one concept per
line: Canvas 98% White, Cards White + tiny shadow, Text Almost black,
Icons Gray, Navigation Silver, Buttons Gray, Hero Character color,
Relationship graph Character color, Progress Character color. Read
together it's one rule, not nine: Studio's generic chrome (the parts
of the screen that are true for every character) goes fully neutral,
and exactly three surfaces that are *about* one specific character
(the Hero banner, the Relationship Galaxy, and the profile-
completeness "Progress" indicators) get that character's own color
instead.

**No such color exists in the Canon to draw from.** Checked directly
against the real `knowledge/character/*/entity.yaml` files before
writing a line of code: of 19 real characters, exactly 1 has
`color_theme` set at all (`NUM-CHR-000009-captain-chain-rule`), and
its value is free descriptive text -- "Silver Blue" -- not a hex or
otherwise parseable color. So "Character color" had to be generated,
not read: `theme/colorHash.ts` exports a tiny deterministic string
hash (`hashToIndex`), and `theme/characterAccent.ts` uses it to map a
character's `id` onto one of 12 curated accent hues
(`getCharacterAccent`). Same character, same color, every session,
with zero Canon data migration. This mirrors -- and now literally
shares code with -- the hashing approach `RelationshipGraph.tsx` has
used for relationship-type accents since v0.53.0.

**Neutral chrome.** `styles/tokens.css`: `--numeria-background` moved
from the blue-tinted "Living White" (`#fafbfd`) to a true ~98% neutral
white (`#fafafa`); `--numeria-text-primary/-secondary/-muted` moved
from a blue-black scale to a true neutral gray/near-black scale;
`--numeria-shadow-card` shrank from a soft 24px-blur elevation to a
barely-there 6px one ("Cards: white + tiny shadow"); `--numeria-
border`, `-border-strong`, `-surface-soft`, `-surface-selected`, and
`-shadow-sm/md/lg/focus` all lost their blue tint the same way.
`Button.css`'s primary variant (every CTA in the app, including
"Forge Relationship" and "Create Character") moved off Canon Blue
onto a solid near-black fill. `StudioNavigation.css` flipped from the
v0.53.2 dark navy gradient rail to a full light silver rail (two new
tokens, `--numeria-surface-silver` / `-silver-elevated`, replacing
`--numeria-surface-dark` / `-dark-elevated`, which had zero remaining
consumers once this landed -- checked by grep, not assumed). Icons
needed no direct edit: they're `stroke="currentColor"` by design
(v0.53.0), so they inherited gray for free once their containers did.

**Three character-colored surfaces.** `components/ui/Badge` gained an
`accentColor?: string` prop -- when set, it renders a `color-mix()`
tint/text pair from that hex instead of the tone palette, via a new
`.numeria-badge-accent` class, and existing `tone`-based Badges
elsewhere (Artwork approval status, role chips, bond counts) are
untouched since they never pass it. `HeroBanner.tsx` computes
`getCharacterAccent(character.id)` once and threads it through a
`--character-accent` custom property on the root section; the glow,
the portrait-pending gradient, the stat-tile hover ring, and the
completeness Badge all resolve through it instead of the fixed Canon
Blue/Limit Violet/Aurora Cyan that v0.53.2 hardcoded.
`RelationshipGraph.tsx` replaced its 8-color per-relationship-*type*
palette (`accentForType`) with one accent for the centered/selected
character, applied uniformly to every node, edge, and legend chip --
the v0.53.0/v0.53.1 angular type-grouping and collapse-over-6 legend
mechanism is unchanged, since that's what actually solved the
72-node overcrowding problem and has nothing to do with color.
`CharacterStudio.tsx`/`.css`: the sidebar's per-character completeness
Badge and library avatar now use that character's own accent (a
solid fill, not the old Canon-Blue-to-Limit-Violet gradient every
avatar shared regardless of who it was), and the "Profile
Completeness" checklist's `✓` color moved off a hardcoded Canon Blue
onto the selected character's accent via the same `--character-
accent` pattern.

**Deliberately left alone.** The Animation Canon cards' per-card
8-color cycling top bar (v0.53.0) wasn't named in the brief and
didn't encode any real data field to begin with -- neutralized to a
single flat `--numeria-border-strong` bar rather than extended to
character color, since it's decoration, not a Hero/Relationship-
graph/Progress surface. Every other Studio (Dashboard, Canon,
World, Story, Build, Artwork, Universe Explorer, the creator
dialogs, text input focus rings) still uses Canon Blue for its own
internal accents -- the brief's neutral-chrome list named Canvas,
Cards, Text, Icons, Navigation, and Buttons specifically, not every
studio-local accent in the app, and recoloring all of them was
judged out of scope for a nine-line brief rather than assumed.

Verified: `tsc -b` clean (exit 0). Every new/changed `className` and
custom property (`--character-accent`, `--node-accent`, `--badge-
accent`) cross-checked by grep in both directions -- no orphaned CSS
rule, no unset custom property. `--numeria-surface-dark`/`-dark-
elevated` confirmed to have zero remaining references anywhere in
the app before being replaced. `vite build` itself is still blocked
in this sandbox by the pre-existing native-binary issue (documented
since v0.29.0); `tsc -b` is this round's automated check, consistent
with every prior release here.

## v0.56 -- refining "Character Color"

A follow-up mockup landed the day after v0.55 shipped, tightening
five specific things the first pass got only approximately right.
Read together with v0.55's brief, the net effect is: v0.55 decided
*which* surfaces get color (Hero, Relationship Graph) versus stay
neutral (everything else); v0.56 tunes *how* neutral "neutral" reads,
and walks back one call -- Progress isn't character-colored after
all, it's emotionally-toned.

**Buttons.** "White -> Gray border -> Tiny shadow" is softer than
what shipped: v0.55's primary button was a solid near-black fill,
which read more like "the one colored thing chrome has left" than
neutral. `Button.css`'s primary variant is now the same white surface
every card uses, distinguished only by a firmer `--numeria-border-
strong` border and `--numeria-shadow-small` -- visually closer to
secondary than to a CTA, which is the point: *most* buttons are
neutral now, full stop.

**Navigation.** The v0.55 rail used a silver gradient as its resting
background. This mockup draws three distinct states -- Living White
at rest, Delta Silver on hover, a slightly deeper silver when
selected -- plus one new detail: a 3px Canon Blue indicator bar on
the active item, "a whisper" of color on an otherwise fully neutral
rail. `StudioNavigation.css`: background back to `--numeria-
background`; `.studio-navigation-item:hover` / `.active` now resolve
through `--numeria-surface-silver` / `-silver-elevated`; the
indicator is an absolutely-positioned `::before` (so it never shifts
layout) using `--numeria-canon-blue` directly, uniformly across every
studio -- not a per-section color, matching the one example the
mockup actually gave ("Characters... the blue is a whisper").

**Shadows.** "Only two." The v0.55 four-step scale (`shadow-card`/
`-sm`/`-md`/`-lg`) collapses into `--numeria-shadow-small` (every
ordinary surface -- cards, buttons, chips, dialogs, the nav mark) and
`--numeria-shadow-hero` (the one component it's named after). Every
consumer across all ~19 CSS files that referenced the old four tokens
was repointed, not aliased -- grepped clean before and after, no
token left with zero consumers, consistent with this project's
running "no dead CSS" discipline. `--numeria-shadow-focus` stayed
separate; a focus ring isn't an elevation shadow.

**Motion.** "Very subtle, Apple-level: 180-220ms, ease-out, tiny
scale, soft fade." `--numeria-transition-fast`/`-normal`/`-slow` moved
from a 160/240/360ms spread on plain `ease` to 200/220/320ms on
`cubic-bezier(0, 0, 0.2, 1)` (a true decelerate/ease-out curve, no
bounce). Button and nav-item hover/active states moved from
translate-based "lifts" (`translateY`/`translateX`) to a tiny
`scale()` -- 1.015 on button hover, 0.985 on press, 1.01 on nav-item
hover -- which is what "tiny scale" in the brief was asking for
literally, not just in spirit.

**Progress, reverted.** v0.55 made completeness/authored-count
indicators render in the selected character's own accent color. This
mockup calls that out directly: "Progress: never blue. Completion is
emotional," followed by a five-way palette -- Success (Probability
Emerald), Learning (Canon Blue), Creative (Limit Violet), Warning
(Integral Gold), Error (Soft Crimson). Clarified directly rather than
assumed: this replaces the character-accent treatment for the three
Progress sites (Hero's authored-count badge, the sidebar's per-
character badge, the Profile Completeness checklist), while Hero and
Relationship Graph keep their character accent -- those were never
"Progress." `HeroBanner.tsx` restored a `completenessTone()` helper
(full -> success, zero -> danger, partial -> warning) and switched its
Badge back from `accentColor` to `tone`; `CharacterStudio.tsx`'s
sidebar badge did the same; `.character-completeness-present span`
in `CharacterStudio.css` went from `var(--character-accent, ...)` to
a flat `var(--numeria-success)` -- each authored field reads as its
own small win, independent of the character or the overall ratio.
`--numeria-danger` itself softened from a harsher alarm-red to "Soft
Crimson" so Error reads as one register among five emotional tones,
not a severity siren. `Badge` gained two new tones, `learning` and
`creative` (Canon Blue / Limit Violet bg-border-text trios), completing
the five-way palette as available options -- only success/warning/
danger have a concrete consumer this round; learning/creative are
ready for whichever surface needs them next, the same way `brand`/
`neutral` already sat unused by some Studios before they adopted them.

Two clarifying questions were asked before touching code, since both
would have meant redoing work if guessed wrong: whether "Progress"
reverting to semantic tones should touch Hero/Relationship Graph too
(answer: no, only the completeness/authored-count sites), and whether
the nav indicator should be one color for every studio or one per
studio (answer: one Canon Blue whisper for all). Both were answered
with the recommended option before implementation began.

Verified: `tsc -b` clean (exit 0). Grepped clean for dead shadow
tokens (`shadow-sm`/`-md`/`-lg`/`-card` no longer referenced anywhere
outside their own removed declarations) and for orphaned `--character-
accent` custom-property wiring after the Progress revert. `vite
build` remains blocked by the pre-existing sandbox native-binary
issue (documented since v0.29.0); `tsc -b` is this round's automated
check, same as every release since.

## v0.57 -- Character Studio polish round 1

Round 1 of a two-round follow-up ("contained wins first, then the two
big rewrites" -- confirmed via AskUserQuestion before starting): five
scoped, low-risk items plus one investigation, deferring the
Character Library casting-room grid, the cinematic Relationship
Galaxy rewrite, and the floating AI assistant to a Round 2 release.

**Relationship Galaxy investigation.** Reported: the card header
correctly shows a real relationship count, but the canvas below it
renders empty. Traced the data path end to end against the real
backend rather than guessing: `GraphService.get_neighbors` (`apps/
studio/backend/app/services/__init__.py`) builds both `neighbors` and
`relationships` from the exact same in-memory entity/relationship
list, so the two can never disagree on ID -- confirmed by direct
code reading, not assumption. Re-verified every memoized value in
`RelationshipGraph.tsx` (groups, visibleGroups, initialNodes,
initialEdges) and found no logic bug; the v0.53.1 infinite-loop fix
is still in place and correct. `RelationshipGraph` is also proven to
remount fresh on every character switch (CharacterStudio.tsx swaps
it for a `<p>Loading...</p>` element during the fetch, a different
element type at the same JSX position, which forces React to
unmount/remount rather than reuse the instance), which rules out a
stale-viewport-after-switch explanation. Unable to reach a definitive
root cause without a live browser in this sandbox, so the render path
was hardened against the two most plausible real-world causes
instead of leaving it unchanged: wrapped in `<ReactFlowProvider>`
explicitly rather than relying on React Flow's implicit self-wrap,
gave `.relationship-graph` an explicit `position: relative` +
`min-height` instead of depending solely on an inline height, added
`fitViewOptions={{ padding: 0.3 }}` and a `key={selectedEntity.id}`
on `<ReactFlow>` for extra insurance against stale internal state,
and added a real empty state (`.relationship-galaxy-empty`) for the
one case where zero nodes is legitimate data, not a bug. If this
persists after the fix, the next step is checking the browser
console for a runtime error at the moment the card scrolls into
view.

**Portrait "Coming Soon."** Replaced the initials-plus-status-block
placeholder (`DD` / "Artwork Pipeline Active" / a two-column Status/
Records readout) with a quieter composition: a new `portrait` icon
(a framed silhouette, built from the same primitives-only approach
as the rest of the icon set) centered on the existing soft
character-accent gradient, a two-line "Portrait / Coming Soon"
caption, and one small line of meta text only when artwork is
already approved and pending render. `getInitials()` was removed
from `HeroBanner.tsx` since nothing calls it anymore.

**Card hierarchy.** `Card` gained an `emphasis?: "standard" |
"featured"` prop -- featured renders a larger title/description and
a firmer border. `character-detail-grid` moved from a flat 2x2 to
three columns with the featured card (`Mathematical Power`) spanning
the full row via `.numeria-card-featured { grid-column: 1 / -1; }`,
so Educational Mission, Personality, and Visual Identity share an
equal-weight row beneath it -- one dominant card instead of four
identical boxes.

**Character Bonds timeline.** Replaced the stacked list (name,
paragraph, divider, repeat) with `.character-bond-timeline`: a
continuous vertical rail (`::before` on the `<ul>`) with a small dot
per bond (`.character-bond-timeline-marker`), the character name and
dynamic text to its right. Reads as a sequence rather than a stack of
independent blocks.

**Animation Canon icons.** `Card` gained an optional `icon` slot
(`.numeria-card-icon`, a small rounded square left of the title) --
opt-in, not applied anywhere except the eight Animation Canon cards
this round. Nine new icons were added to the icon system (`portrait`
plus `walk`/`entrance`/`transformation`/`voice`/`gestures`/`effects`/
`catchphrases`/`expressions`), each built from the same conservative
circle/rect/line/simple-path primitives every existing icon uses --
no freehand illustration, consistent with the icon system's
established approach given no live browser render is available to
sanity-check anything fancier.

Round 2 -- the Character Library "casting room" grid, a cinematic
non-React-Flow rebuild of the Relationship Galaxy, and a floating
"Ask [Character]" AI assistant (scripted greeting for its first
pass, a real LLM-backed persona as an explicit follow-up) -- is
scoped but intentionally not started this round, per the sequencing
the user chose.

Verified: `tsc -b` clean (exit 0). Grepped clean for dead classNames
left behind by the portrait and bonds rewrites
(`hero-forge-portrait-pending-initials/-eyebrow/-facts`,
`character-bond-list`) -- zero remaining references anywhere.
`vite build` still blocked by the pre-existing sandbox native-binary
issue; `tsc -b` remains this round's automated check.

## v0.58 -- Character Studio Round 2: casting room + cinematic galaxy

Round 2 of the two-round follow-up: the two biggest, riskiest pieces
deferred from v0.57 (Character Library grid, Relationship Galaxy
rewrite). The floating "Ask [Character]" assistant is still deferred
-- it wasn't part of this request.

**Character Library, "casting room."** The library was a narrow left
sidebar (`minmax(260px, 320px)`) holding a vertical list of compact
rows -- there wasn't room for "large portraits" or "three columns" in
that space, so the fix wasn't just restyling the rows, it was
restructuring the page: `CharacterStudio` went from a persistent
two-pane grid (library sidebar + canvas) to a single-column stack --
a full-width casting-room gallery on top, the selected hero's full
dossier below it. `.character-library-grid` is a 3-column grid
(collapsing to 2, then 1, at narrower widths) of
`.character-casting-card`s: a large portrait panel (the same
silhouette-on-character-accent-gradient treatment the Hero banner's
"Portrait Coming Soon" placeholder uses, since no real character has
an approved portrait image yet), then name, role, and completeness
badges below it. Hover lifts with a small scale and picks up the
card's own character accent as its border color -- consistent with
this app's "character color" system rather than a generic gray
hover. `Card`'s new `emphasis`/`icon` additions and the shared
`getCharacterAccent` helper (both v0.57/v0.55) made this a
restyling-plus-restructuring job, not a from-scratch build.

**Relationship Galaxy, cinematic rebuild.** `@xyflow/react` is gone
from this one component (it's still used by `FullGraphExplorer.tsx`
and `DependencyGraph.tsx` elsewhere in Studio, so the dependency
itself stays in `package.json` -- this was a component-level
replacement, not a library removal). The angular-sector layout math
and the collapse-over-6 legend from v0.53.0 are byte-for-byte
unchanged -- that's what actually solved the 72-relationship
overcrowding problem, and it's a layout concern independent of how
each node happens to be drawn. What changed is everything downstream
of that layout: a hand-built SVG constellation instead of draggable
boxed React Flow nodes. Nodes are glowing circles (a blurred halo
layer + a crisp core, via one shared SVG `<filter>` combining
`feGaussianBlur` and `feMerge`), edges are soft glowing lines radiating
from the centered character, and the whole thing sits on a dark
"planetarium" panel with a scattered starfield -- the one deliberately
dark, deliberately more-expressive-motion surface left in an
otherwise neutral, very-subtle-motion app, because this screen was
explicitly called out as wanting to be looked at, not just used.
Pan/zoom/drag controls are gone in favor of an auto-fit SVG
`viewBox` computed from the actual node bounds each render, so
nothing is ever clipped, just denser when a large collapsed type is
expanded. Click-to-navigate is preserved (now a `role="button"`
`<g>` per node, keyboard-operable via Enter/Space). Legend chips
above the canvas are untouched.

Verified: `tsc -b` clean (exit 0). Cross-checked every className
between `RelationshipGraph.tsx` and `.css` in both directions --
the only "unmatched" hit was `.relationship-galaxy-edges`, which is
a grouping element for the shared glow filter, not something that
needs its own visual rule. Confirmed `@xyflow/react` still has real
consumers elsewhere before leaving it in `package.json`, and that no
leftover `.graph-node`/`.graph-node-selected`/React-Flow-specific
classNames remain anywhere in this component's CSS. `vite build`
remains blocked by the pre-existing sandbox native-binary issue;
`tsc -b` is this round's automated check, as with every prior round.

## v0.59 -- Character Studio polish: less empty, more alive, more theirs

Feedback on v0.58's casting room and cinematic galaxy praised the
structure but flagged three specific things: casting cards feel
mostly-empty above the name, the Hero's "Portrait Coming Soon"
silhouette reads as a stock placeholder rather than something
designed, and the character-accent system is a pure hash -- Captain
Chain Rule (whose own Canon text describes "linked silver rings" and
"a violet cape") ends up on whatever color the hash lands on rather
than one that reflects who he actually is. The user was explicit that
this round should not add features -- it's the same three surfaces,
made to feel considered instead of provisional. The Artwork Gallery's
"this wants to become Lightroom" observation was explicitly deferred
by the user ("you'll get there once images exist") and isn't part of
this round.

**Data-informed character accents.** `theme/characterAccent.ts` still
falls back to the v0.55 deterministic hash (`getCharacterAccent`), but
now tries real Canon text first. `deriveAccentFromText` scans a
character's free-text identity fields for vivid-color keywords (blue,
violet, emerald, crimson, and so on -- deliberately excluding
metallic/neutral words like silver, gray, white, black, since those
describe material, not the character's own hue) and picks whichever
color is mentioned most, ties broken by first mention. `getEntityAccent
(entity)` is the one function every consumer should call now: it reads
`color_theme`, `artwork_prompt`, `visual_design`, and `symbol` off the
entity's Canon data and hands the combined text to
`deriveAccentFromText`, falling back to the old hash only when no
color word is present. Verified against all 19 real characters via a
standalone Python simulation (not just code review) before writing any
TypeScript: 14 of 19 resolve to a real derived color, 5 fall back to
the hash, and Captain Chain Rule resolves to Limit Violet exactly as
his `artwork_prompt` ("...a violet cape...") and `visual_design`
predict. `CharacterStudio.tsx`, `HeroBanner.tsx`, and
`RelationshipGraph.tsx` all now call `getEntityAccent` instead of
hashing on `id` alone -- "the application stays neutral, the hero
changes" per the user's framing: this only touches per-character
accent surfaces, not the chrome around them.

**Casting-card empty space.** `.character-casting-portrait` was a 4:5
panel built around a single 40px silhouette icon -- a tall box mostly
full of gradient. It's 1:1 now, and holds a bigger, more detailed mark
(see below) instead of a small icon, so the panel reads as
deliberately minimal rather than emptied-out. Still square enough that
real portrait artwork drops in later without a relayout.

**Geometric silver avatar.** Replaces the literal person-silhouette
icon (`Icon name="portrait"`) everywhere no real portrait exists yet
-- the Hero banner's "Portrait Coming Soon" frame and every casting
card. New `components/ui/GeometricAvatar`: a low-poly hexagonal gem,
six triangular SVG facets radiating from a center point in six
distinct silver-gray shades (simulating faceted light rather than a
flat fill), with a thin outline stroked in a `color-mix` of the
character's own accent -- "the application stays neutral, the hero
changes" again, this time at the level of a single stroke rather than
a whole surface. Deliberately abstract rather than figurative, per
"very abstract, almost Pixar concept art" -- conservative SVG
primitives only (`<polygon>`, no freehand bezier art), consistent with
this project's standing caution around anything fancier without a live
browser render to sanity-check it. The old `portrait` entry in
`Icon.tsx`'s `IconName` union and `STROKE_PATHS` is now dead code with
both call sites replaced, and has been removed.

Verified: `tsc -b` clean (exit 0). Grepped for `"portrait"` across
`src/` to confirm zero remaining references to the removed icon
(the one unrelated hit, `artworkProfile.ts`'s `key: "portrait"`, is an
Artwork Studio content-type key, not this icon). Cross-checked every
`numeria-geometric-avatar*` className between `GeometricAvatar.tsx`
and its `.css` in both directions -- all match. `vite build` remains
blocked by the pre-existing sandbox native-binary issue; `tsc -b` is
this round's automated check, as with every prior round.

v0.60 -- "Motion": the user's next named request ("everything already
exists, now make it feel alive" -- hover rises, hero fades, galaxy
nodes animating into place, stats counting up, nav sliding, artwork
cross-fading, cards breathing on hover) is scoped as a separate
release, tracked but not started as of this round.

## v0.60 -- Motion: "everything already exists, now make it feel alive"

The user's own framing for this release, verbatim: no new features,
just the seven specific moments they called out -- cards rising on
hover, the Hero fading in on character change, Relationship Galaxy
nodes animating into place, stat tiles counting up, the nav "sliding
subtly," Artwork cross-fading, and casting cards breathing on hover.
Every addition here reuses the v0.56 motion tokens
(`--numeria-transition-fast/-normal/-slow`, 200/220/320ms on the same
ease-out curve) rather than inventing new durations, and every new
animation is gated behind `prefers-reduced-motion: reduce`, following
the precedent already set by the Relationship Galaxy's pulse and the
Hero's orbiting rings.

**Cards gently rise on hover.** Previously only one grid
(`.character-animation-grid > .numeria-card:hover`) had a hover lift;
everywhere else, `Card` only changed its border color. `Card.css` now
carries the lift itself (`box-shadow` -> `--numeria-shadow-hero`,
`translateY(-2px)`) on the base `.numeria-card:hover` rule, so every
Card in the app gets it consistently, and the one-off override in
`CharacterStudio.css` was removed as now-redundant.

**Character cards breathe on hover.** Deliberately distinct from the
generic Card lift above -- the casting cards already had a static
hover lift (`translateY(-3px) scale(1.012)`) from v0.58; that's now an
infinite, very small (1.012 -> 1.02) scale oscillation over 2.4s
(`character-casting-breathe`), so the cards read as alive rather than
just elevated, matching "breathe slightly," not "rise."

**Hero fades in when changing characters.** `HeroBanner` now carries
the `key={character.id}` at its call site in `CharacterStudio.tsx`,
so React fully remounts it per character (rather than patching props
in place) -- exactly the behavior this reveal-on-change effect needs.
A new shared utility, `.numeria-fade-in` (opacity + 6px upward drift,
`index.css`), plays once on mount. This one utility class is reused
by the Artwork Studio preview below, rather than each surface
inventing its own keyframe.

**Statistics count up from zero.** New `hooks/useCountUp.ts`: an
ease-out-cubic count from 0 to a target integer over 700ms, skipping
straight to the target under reduced motion. Applied to five of the
Hero's six stat tiles (Stories, Lessons, Relationships, Artwork, and
Animation's authored count -- Power's tile is free text, not a
number, so it's untouched). Because the Hero now fully remounts per
character (see above), this hook's "start at 0" behavior naturally
recurs on every character switch without any extra wiring between the
fade-in and the count-up.

**Relationship Galaxy nodes animate into place.** Every node fades in
with a small index-based stagger (35ms per node, capped at 12) via a
new `relationship-galaxy-node-enter` keyframe. Deliberately
opacity-only, not a scale/position "pop": the outer `<g>` per node
already carries its layout position via an SVG `transform` attribute
(not CSS), and this project's standing rule -- set when the Icon
system was built -- is to stay conservative with SVG transform
interactions given no live browser render available to sanity-check
transform-origin edge cases against. A staggered fade reads as
"arriving" without that risk, and doesn't touch the existing
`relationship-galaxy-pulse` halo animation at all.

**Navigation slides subtly.** The active-item indicator (the 3px
Canon Blue bar) previously appeared and disappeared instantly with
the `.active` class toggle. A true shared-element slide between two
different nav buttons isn't possible in pure CSS; the honest
approximation is that every item's own indicator now transitions in
independently (opacity 0->1, `translateX(-3px)` -> `translateX(0)`)
whenever it becomes active, so selecting a different studio reads as
a small motion rather than a snap.

**Artwork cross-fades.** The preview panel re-rendered in place on
every thumbnail click with no transition. It now carries
`key={selected.id}` plus the same shared `.numeria-fade-in` utility
the Hero uses -- a fade-in on the new preview, not a true two-image
cross-dissolve (that would need both the outgoing and incoming image
mounted simultaneously, more moving parts for a first pass); documented
here as the same kind of honest approximation as the nav indicator,
not a claim of the more elaborate effect.

Verified: `tsc -b` clean (exit 0). Grepped every new className,
keyframe, and CSS custom property introduced this round
(`numeria-fade-in`, `character-casting-breathe`,
`relationship-galaxy-node-enter` / `--node-enter-delay`,
`.studio-navigation-item::before`, `.numeria-card:hover`,
`useCountUp`) to confirm each has exactly the producer/consumer pairs
intended, with no orphaned rules left behind. Specifically checked
every new `animation:` declaration only ever combines a single
duration+easing source (never two `--numeria-ease-*`/
`--numeria-transition-*` tokens together in one shorthand, which is
invalid multi-value CSS) -- this project's existing `transition:`
declarations elsewhere already combine a transition-token with a
separate ease-token and that convention was left alone as pre-existing,
working, browser-tested behavior; it was deliberately not repeated
in any new `animation:` shorthand added this round, since there was
no prior precedent for it in that context to lean on. `vite build`
remains blocked by the pre-existing sandbox native-binary issue;
`tsc -b` is this round's automated check, as with every prior round.

## v0.60.1 -- casting-card follow-ups

Three small, concrete fixes from a live look at the shipped v0.59/
v0.60 build, plus one deliberately deferred idea.

**Gem size.** The GeometricAvatar in each casting card was 48px
against a full square panel -- correctly proportioned but too small to
be the card's visual anchor. It's 68px now (+42%), still comfortably
inside the panel with room for real portrait art later.

**Signature quote content.** The Hero's quote for Detective Derivative
was falling through to the generic fallback text
("Every mathematical idea holds a story waiting to be discovered.")
because no character in the Canon has ever had a `signature_quote`
field -- not a code bug, a content gap. Added
`signature_quote: Every change leaves a slope behind.` to Detective
Derivative's `entity.yaml`, reusing his own first `catchphrases` entry
rather than inventing new copy. Scoped to Detective Derivative only,
per the feedback; the other 18 characters have the same gap and would
need the same treatment as a separate content pass.

**Selection outline.** `.character-casting-card.selected` used a full
`var(--character-accent)` border plus a matching glow -- for a
character whose own accent happens to be blue (Detective Derivative),
this made the grid's selection state itself read as "blue," which
runs against "the application stays neutral, the hero changes."
Selected cards now get `--numeria-border-strong` (the same neutral
firming every other emphasized element uses) plus one small 8px
accent-colored dot in the corner -- the same "whisper, not a block of
color" move the nav's active indicator already uses.

**Deferred: per-domain sigil geometry.** "The placeholder geometry
could eventually vary by character class or mathematical domain" was
framed as a future idea, not a request for this round (the same
"eventually" framing the user used for the Artwork Gallery's Lightroom
redesign in v0.59, which stayed deferred). Noted here for whenever
that round comes, not implemented now -- the single shared gem stays
as the interim placeholder for all characters.

Verified: `tsc -b` clean (exit 0).

## v0.61.0 -- the "Hear {name}" control

Character Voice Canon (see `docs/architecture/VOICE_CANON.md`) added a
new Hero surface: a small control beneath the signature-quote
blockquote that plays or reveals a character's voice line.

**Visual treatment.** A hairline-border pill (`--numeria-border`,
`--numeria-radius-pill`), muted secondary text
(`--numeria-text-secondary`), and a small filled play glyph tinted
with the character's own accent -- the same "whisper, not a block of
color" restraint the nav active-indicator (v0.56) and the casting-card
selection dot (v0.60.1) both already established for this app. On
hover, the border and text pick up the character accent and primary
text color respectively; the background never fills. No new color
tokens were introduced -- this control is composed entirely from
existing surface/border/text/accent tokens.

**Three-state behavior, not a single click handler.** Real `<audio>`
playback when an approved, line-slotted VoiceLine has a non-empty
`audio_path`; a click-to-reveal italic text fallback (the VoiceLine's
`fallback_text`, or the Character's own `voice.signature_line` if no
VoiceLine record exists yet) when there's voice content but no audio;
and the control simply doesn't render at all when a character has
neither. That last state is a deliberate difference from the Artwork
Gallery pattern (which always renders, with its own "no records yet"
empty-state copy, because it's a whole section) -- a single small Hero
control has no honest empty state worth the visual weight of always
showing it.

**New icon.** `Icon.tsx` gained `"play"`, a filled triangle glyph
following the same "filled reads crisper than stroked at 10-16px"
reasoning `sparkle` already established, rather than adding another
stroked-line primitive to `STROKE_PATHS` that would look like a hollow
outline at this control's small size.

Verified: `tsc -b` clean (exit 0). Confirmed via grep that every new
prop (`voiceProfile`, `primaryVoiceLine`), every new className
(`hero-forge-hear`, `hero-forge-hear-control`,
`hero-forge-hear-fallback`), and the new `"play"` icon name each have
exactly the producer/consumer pairs intended.

## v0.62.0 -- Living Galaxy

Narrowly scoped to interaction and narrative meaning on top of the
existing v0.58 cinematic Relationship Galaxy -- no graph editing, no
new pan/zoom/layout controls. Six pieces:

**Edges draw outward from the hero.** Each edge is a straight SVG
line from the center node to its neighbor; `stroke-dasharray`/
`stroke-dashoffset` (plain geometry-adjacent attributes, not a
`transform` -- doesn't carry the transform-origin risk the v0.60
Motion-pass doc comment flagged for SVG transforms) animate it from
fully hidden to fully drawn, staggered with the same per-index delay
formula the v0.60 node-enter fade already uses, so a node and its own
connecting line arrive together. Switching the active hero replays
this naturally -- React's keyed reconciliation unmounts the old node/
edge set and mounts an entirely new one (every id changes), no extra
wiring needed.

**Hovering or keyboard-focusing a neighbor node brightens only that
path.** A single `activeNodeId` piece of state, set on
mouseenter/focus and cleared on mouseleave/blur (never for the center
node, which has no relationship to itself). The hovered node and its
one edge get `.active` (fuller opacity, thicker stroke); everything
else gets `.dimmed` (opacity 0.28 for nodes, 0.1 for edges). Applied
to the whole node `<g>` so halo, core, and both text labels dim as one
unit, and to the transition between them like every other simple
hover-state change in this app -- not gated behind `prefers-reduced-
motion`, only the decorative entrance/pulse animations are.

**A detail strip surfaces the relationship type and its real authored
description.** Every relationship entity in the real Canon already
carries a `description` field -- verified across `HAS_ARTWORK`,
`GUIDED_BY`, `FRIEND_OF`, `FEATURES_CHARACTER`, and more, not assumed.
Rather than a floating SVG tooltip (which would need viewBox-to-
screen-pixel positioning math with no live browser here to verify
against), this is a dedicated dark strip below the canvas -- matching
the one deliberately dark "planetarium" surface v0.58 established --
that updates on the same hover/focus state the brighten-one-path
interaction already tracks. Keyboard users get this for free via the
nodes' existing `onFocus`/`onBlur` support, which a hover-only tooltip
wouldn't have provided.

**Clicking a node switches the active hero.** Already existed
(`onSelectEntity`, wired since v0.53.0's original React Flow version)
-- confirmed working as-is, no changes needed. The detail strip's
closing line ("Click {name} to make them the active hero") makes the
existing behavior discoverable rather than adding a new one.

**A voice-line pulse.** The Hero's "Hear {name}" control (v0.61.0)
now calls an optional `onVoiceLineTriggered` prop on every click
(audio playback or text-fallback reveal alike); `CharacterStudio.tsx`
turns that into a monotonically increasing `voicePulseSignal` counter
passed down to the Galaxy, which renders a single-shot expanding ring
on the center node keyed by that counter (a fresh key each trigger
replays the CSS animation declaratively, no `setTimeout`/JS-orchestrated
cleanup needed -- consistent with this app's established animation
style). The counter resets to 0 whenever the selected character
changes, so a pulse from the previous hero can never replay against a
freshly selected one.

**Reduced motion.** The edge draw-in, the hover dim/brighten
*transition* (the resulting dim/active state still applies, just
instantly), and the voice-line ripple are all disabled under
`prefers-reduced-motion: reduce`, joining the ambient halo pulse and
node-enter fade v0.60 already gated. The click-to-switch and detail-
strip behaviors have no motion to gate in the first place.

Verified: `tsc -b` clean (exit 0). Confirmed every new prop
(`voicePulseSignal`, `onVoiceLineTriggered`) and className
(`.relationship-galaxy-detail*`, `.relationship-galaxy-voice-pulse`,
`.active`/`.dimmed` on both nodes and edges) has exactly the producer/
consumer pairs intended, with no orphaned rules. Confirmed via a
direct sample of real relationship entities across five different
types that `description` is populated on all of them, not assumed
from a single example.

## v0.62.1 -- Living Galaxy edge-draw regression fix

A live screenshot from the user immediately after v0.62.0 shipped
showed the Relationship Galaxy's edges completely invisible -- the
graph looked disconnected even though the sidebar's own relationship
count and the underlying `layout.edges` data (confirmed via code
review, not just assumption) were both correct. Four nodes, zero
visible lines between them.

Root cause: the v0.62.0 "edges draw outward" entrance effect animated
`stroke-dasharray`/`stroke-dashoffset` via a `--edge-length` custom
property set inline per edge. This was shipped without any way to
render-check it in this sandbox (no live browser connection, no
headless browser available, no network to install one), and it broke
-- almost certainly a browser-support/interpolation gap animating an
SVG geometry-adjacent property whose *base* value depends on `var()`.
This is exactly the risk category the v0.60 Motion-pass doc comment
already named and avoided for SVG *transforms* ("stay conservative...
without a live browser to sanity-check... A staggered fade reads as
'arriving' without that risk") -- v0.62.0 didn't apply that same
caution to dasharray/dashoffset, and should have.

Fix: reverted the edge entrance effect to a plain opacity fade,
mechanically identical to the already-shipped, unreported-as-broken
`.relationship-galaxy-node-enter` animation nodes already use. Also
pulled back the voice-line pulse ring's `r` (radius) animation to the
same opacity-only approach out of caution, even though it hadn't been
specifically reported broken -- `r` now stays a fixed, plain SVG
attribute (the same pattern the halo/core circles already use
safely) rather than something animated via CSS keyframes.

Lesson for future rounds in this project: opacity is the only SVG/CSS
animation target this codebase can ship with confidence without a
live render to verify against. Geometry-adjacent properties
(dasharray, dashoffset, r, cx, cy) and transforms both carry real,
unverifiable-here risk and should default to a static value with only
opacity animated around it, not the reverse.

Verified: `tsc -b` clean (exit 0). Confirmed no remaining references
to the removed `--edge-length` custom property or the old
`relationship-galaxy-edge-draw` keyframe name anywhere in the
component. Could not re-verify visually against a live browser
(still no connection available in this session) -- the fix is
justified by mechanism (identical to proven-working node animation),
not by a fresh screenshot, and should be spot-checked by the user.

## v0.62.2 -- Living Galaxy navigation trail

A live screenshot showed the real gap this closes: clicking a
neighbor node in the Galaxy correctly switched the active hero (as
designed since v0.53.0), but the newly selected character had zero
relationships of their own -- a valid, expected Canon state -- and
there was no way back except manually re-finding the previous
character in the casting grid.

Fix: `CharacterStudio.tsx` now tracks a small back-stack
(`galaxyHistory`, an array of character ids) that is pushed to only
when navigation happens *through the Galaxy* -- picking a character
directly from the casting grid is a deliberate fresh start and clears
it, the same distinction a browser makes between following a link and
typing a new URL. `RelationshipGraph.tsx` renders a small "← Back to
{name}" pill (same quiet, hairline-border treatment as the v0.61.0
Hero "Hear" control) whenever that history is non-empty -- including,
critically, in the zero-relationships empty state, which is exactly
where the reported bug happened and where the previous version had no
back affordance rendered at all.

Verified: `tsc -b` clean; confirmed the back control renders in both
the empty-state and populated-canvas render paths, and that
`onNavigateBack` correctly pops one entry per click rather than
clearing the whole trail.


## v0.63.0 -- Story Cinematics

The user's own words: "every story begins with... a book emoji...
instead of... a moment." Three narrowly-scoped asks -- a real Hero
Image, a real dramatic-structure Timeline, and a new Story Atmosphere
banner -- all specifically about a Book's story page, not a
diagramming or editing tool.

Real bug found and fixed along the way: Story Studio's library
(`StoryService.list()`/`.search()`) only ever matched
`type === "Story"` or `"Scene"`. Zero real `Story` entities exist
anywhere in the Canon (`knowledge/stories/` is empty) -- the 4 real
book-length adventures live under `knowledge/books/` as `type: Book`.
Story Studio's "story" concept was never actually reachable at the
level the user was describing; `"Book"` is now included in both
filters.

**Hero Image.** Two `GeometricAvatar`s -- this Book's real
`primary_characters`, resolved by direct id lookup against the full
entity list (there is no formal Character -> Book graph edge, the
same reasoning `getPrimaryBook` in `characterProfile.ts` already
established for a Scene's embedded `book:` pointer) -- joined by a
small "meets" word, each tinted by `getEntityAccent`. Falls back to
the old static 📖 symbol (kept, unchanged) whenever fewer than two
characters resolve, or the selected story is a bare Scene rather than
a Book.

**Story Timeline.** The old 4-stage "Origin / Challenge / Discovery /
Resolution" row was entirely static JSX, not driven by any Canon
field. Replaced (for Book selections) with the real 8-beat
Pixar-style dramatic spine the user specified -- Origin, Call, First
Failure, Mentor, Discovery, Victory, Lesson, Next Adventure -- each
beat showing whichever real Scene claims it via a new optional
`narrative_beat` field, or an honest "Not yet written" state. A real
Book's 4-6 scenes don't fill all 8 beats, and that's a true gap, not
a bug: Book 1 fills 6 of 8 (no scene reads as a First Failure or a
Next Adventure beat), the three 4-scene books fill 4 of 8 each.
Scenes are resolved from the Book's own 1-hop `neighborData` via the
existing `PART_OF_BOOK` (Scene -> Book) relationship, sorted by the
already-authored `scene_number` relationship property -- no new
relationship type, no new backend endpoint.

**Story Atmosphere.** A new thin, hairline-bordered band (no fill, no
card shadow -- deliberately unlike every other surface on the page)
showing the opening scene's location, time of day, weather, and mood
words. "Before reading, you already feel the scene," per the user's
own framing. Sourced from a new optional `atmosphere: {time_of_day,
weather, mood}` field on Scene, resolved for whichever scene carries
`opening_scene: true` on its `PART_OF_BOOK` edge -- which, before this
release, only Book 1's first scene actually had set (an honest gap
now closed: the other three books' first scenes get the same real
`opening_scene: true` property, since every book's `scene_number: 1`
is unambiguously its opening scene).

**Characters / Location cards.** Previously static "will appear here"
placeholder text for every Book, unconditionally -- these have never
been wired to anything. Now list the Book's real
`primary_characters`/`primary_location` as clickable rows (avatar or
location icon + name), routed through the same `onOpenEntity` /
`toNumeriaEntity` convention `CharacterStudio.tsx` already
established, newly wired from `StudioRouter.tsx` into `StoryStudio`
for the first time.

**Content.** `narrative_beat` and `atmosphere` were authored for all
18 real scenes via direct editorial reading of each scene's existing
`summary`/`emotional_beat` text (already-authored Canon prose, not
fabricated) -- not generated from a template. Compiler-side,
`generate_missing_assets.py`'s Scene branch merges both fields (the
same optional-field, StrictUndefined-safe-default convention every
other Scene field already follows), and `SCENE_PRODUCTION_CARD.md.j2`
(both template copies, confirmed byte-identical) renders a new
"Narrative Beat" and "Atmosphere" section. No new CanonValidator was
added -- Scene has no dedicated validator today (fields are free-form
YAML, same as every other Scene field), and this release doesn't
introduce Canon-law enforcement, only content and a read surface.

Verified: `tsc -b` clean (exit 0) across the whole frontend project.
A real, direct `FoundationCompiler().compile()` run (bypassing the
`forge` CLI, which needs `typer` and isn't installed in this sandbox)
against the actual repo confirms the new template sections render
correctly for real scene data; a second compile pass diffed
byte-for-byte against the first (only `reports/compile.json`
timing/UUID fields differ, the same standing exception every prior
determinism check in this project has documented). `vite build`
itself could not run in this sandbox (`@rolldown/binding-linux-arm64-gnu`
native module missing, no network to reinstall) -- a pre-existing
sandbox limitation unrelated to this change, not a new regression;
`tsc -b`'s full type-check is the meaningful gate available here and
it passed clean. No live browser was available to visually confirm
the new Hero/Timeline/Atmosphere layout -- flagging this the same way
v0.62.1 did, so the user can spot-check on their own machine.
