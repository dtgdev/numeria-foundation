# Numeria Studio Identity Guide

*v4.27.0 -- the permanent design reference for every Studio surface.
New UI work follows this guide; deviations are design decisions to be
documented, not accidents.*

Numeria Studio is **the Creative Operating System for Educational
Universes**. Every screen answers "What would you like to create
today?" -- never "Which tool would you like to use?"

## 1. The Creative Campus

The application is one campus of five departments (v4.26.0). Every
studio belongs to exactly one, declared in
`app/StudioRegistry.ts` (`NavGroup`, `NAV_GROUP_ORDER`):

| Department | Accent token | Meaning |
|---|---|---|
| Create | `--numeria-dept-create` (story gold) | The forges: heroes, stories, scenes, worlds |
| Produce | `--numeria-dept-produce` (discovery purple) | The art/film departments and publishing house |
| Discover | `--numeria-dept-discover` (aurora cyan) | Mission Control, Workspace, Explorer |
| Universe | `--numeria-dept-universe` (canon blue) | Canon Studio, Canon Graph -- the law |
| Operations | `--numeria-dept-operations` (neutral) | Infrastructure: available, de-emphasized, never washed |

**Color is context, never decoration.** A department accent appears
on: the rail's group label, the active nav item's edge, and the
studio's faint shell wash (`genesis-shell-dept-*`, 5% color-mix).
Semantic tones (success/warning/danger/learning/creative) come only
from `tokens.css` and keep their meanings everywhere.
`NAV_GROUP_ACCENTS` (TS) mirrors the `--numeria-dept-*` tokens by
hand -- change both together.

## 2. Tokens are law

`src/styles/tokens.css` is the single source for color, spacing,
radius, shadow, type scale, and motion. Component CSS references
tokens; raw hex/px values in component CSS are defects (legacy
occurrences are being retired opportunistically).

## 3. Typography

- Studio/section headings: the token type scale; hero titles and
  manuscript/reading surfaces may use the serif stack (Georgia) --
  the "storybook voice." UI chrome never uses the serif.
- Kickers/eyebrows: `--numeria-font-size-xs`, uppercase,
  letter-spacing 0.08-0.2em, muted color.
- Body: default sans stack; reading surfaces 18-20px / 1.8-1.9
  line-height (Story Review Studio, BookReader).

## 4. Cards

`ui/Card` for chrome cards. Custom cards (hero banners, star maps)
share: token radius (10-18px by prominence), token borders,
`--numeria-shadow-card`, and the standard hover (below). Cards may
differ in content, never in behavior.

## 5. Motion

One motion language, from tokens (v0.56 "Apple-level, very subtle"):
`--numeria-transition-fast` (200ms) for hover/selection,
`-normal` (220ms) for lifts/expands, `-slow` (320ms) rare;
`--numeria-ease-emphasized` only for expand/collapse tails.

- Hover lift: `translateY(-2px)` + soft shadow (book cards).
- Hero covers: `translateY(-4px) rotate(-0.5deg)` -- lifting a book.
- Brighten: `filter: brightness(1.03-1.07)`.
- Ambient life (twinkle/float/breathe): 4-8s cycles, opacity/filter
  only, never layout.
- **Everything animated sits behind
  `@media (prefers-reduced-motion: no-preference)`.** No exceptions.

## 6. Empty states

Use `ui/EmptyState`: one glyph, one inviting sentence, one primary
action. Never "No data" / "Nothing found" / "Unknown" / "Missing".
The sentence names the department's voice ("The publishing house is
ready.", "The Story Galaxy is waiting.") and stays truthful about
what exists.

## 7. Status language

Statuses mirror governed Canon fields and are never renamed away
from their meaning: `CANON` displays as **Published**, non-CANON as
**Draft**; take lifecycle uses **approved / rejected / published**
exactly as the backend records them. One concept, one label -- and
the label never claims more than the field it displays.

## 8. Honest data (the prime rule)

Every number, quote, image, greeting, and celebration is a real Canon
fact or a *labeled* derivation of one (e.g. reading time =
`ceil(words/150)`, said so in a title/caption).

- Images render only when a really-published ArtworkTake backs them
  (`resolveLibraryPortrait` discipline).
- AI commentary is author-requested, never proactive. No invented
  scores, star ratings, or completion percentages.
- The only creation timestamp in Canon is
  `ArtworkTake.generation.requested_at`; date-based claims are
  limited to what it can prove. (Standing gap: a governed
  `created_at` on entities would unlock event feeds and milestone
  celebrations.)
- Client-side memory (localStorage) may power preferences and
  "since your last visit" moments; it never fabricates Canon events.
  Established keys: `numeria.nav.collapsedDepartments`,
  `numeria.nav.recentStudios`,
  `numeria.stories.lastSeenIllustrationTakeId`.

## 9. Microcopy

Encouraging, creative, consistent. Prefer the campus vocabulary:
Explore (not Browse), Forge/Create (not Add), "Open Chapter N" (not
Continue), "The Observatory Suggests" (not Need inspiration?). Em
dashes are written `--` in source. Never bureaucratic; never
overclaiming.

## 10. Icons

`ui/Icon`'s curated monochrome SVG set for all per-studio icons, one
weight and scale. Emoji glyphs are the carved-out exception for
department dividers, EmptyState illustrations, and inline action
flavor (📖 ✍ ✨ 🔭) -- decorative, aria-hidden, never load-bearing.

## 11. Interaction rules

- Deep-links between studios reuse `selectEntity` +
  `setActiveSection` (v1.9.2 pattern) -- no studio reimplements
  another's actions behind its own governance.
- Escape closes overlays; overlays trap reading focus
  (`role="dialog"`).
- Collapsing navigation never hides the active location.
- Fast operations never gain themed loading screens; loading
  language is reserved for real waits.
