# Numeria Navigates You (v7.0.0)

## What this is

The v7.0.0 PRD extends v6.0.0's Producer-First Architecture with a
sharper claim: "You Never Navigate Numeria. Numeria Navigates You."
This release takes five of the PRD's principles as far as real,
already-loaded data honestly supports, and audits the rest against
what actually shipped in v6.0.0 rather than what the PRD's mockups
assumed was already there.

The single biggest, most concrete fix in this release closes a gap
this project's own v6.0.0 audit had already flagged: Character
Studio's Hero Command Deck rendered `WhatsNextCard` (one button) and
`ProductionMissionCard` (eleven clickable step buttons plus its own
"Continue" button) stacked on top of each other -- twelve
primary-looking actions on one screen, a direct violation of the
PRD's own "One Button Rule" ("There should never be two competing
primary actions"). That's fixed here, on day one of this PRD's
adoption, not deferred.

## What shipped

### The One Button Rule (`ProductionMissionCard.tsx`)

`WhatsNextCard` no longer mounts on the Hero Command Deck
(`CharacterStudio.tsx`) -- it stays exactly as-is everywhere else
(Book Studio, Animation Studio) since it's a shared component and
those pages don't have the same two-card collision. `ProductionMissionCard`
is now the deck's only mission-control surface, redesigned to show
exactly one primary action by default: a hero "Continue: {step} ->"
button sourced from the fuller 11-step ladder (`characterProductionLadder.ts`,
v6.0.0) -- a strictly richer signal than `WhatsNextCard`'s own 3-step
`resolveHeroWorkflow()`. The full step-by-step checklist -- still
real, still every step's true state -- moved behind a "See full plan"
disclosure, collapsed by default (the PRD's own "Progressive
Disclosure" principle applied to the same surface that violated "One
Button Rule").

### Blocking Must Become Guidance (`characterProductionLadder.ts`,
`ProductionMissionCard.tsx`)

`CharacterLadderStep` gained a `blockedByStepKey` field, populated for
exactly the same two real gates v6.0.0 already computed honestly
(Book Illustrations needs Story; Publish needs Portrait) -- no new
gates invented, same discipline v6.0.0's own docs already committed
to ("Turnaround and Expressions can genuinely be generated in any
order, so no fake gate is asserted between them"). When the ladder's
current step is blocked, the card now shows structured guidance --
"{Step} isn't ready yet. Before we work on {Step}, we need: {Real
Prerequisite}." -- with the one primary button pointed at the actual
prerequisite's Studio section instead of a dead click on the blocked
step.

### Production Center: real greeting, consolidated entry point, honest
Published state (`productionCenterProfile.ts`, `ProductionCenter.tsx`)

- `resolveGreeting()` -- a real time-of-day-aware "Good morning" /
  "Good afternoon" / "Good evening", computed from the caller's actual
  clock. Not the PRD's own "(Future)"-marked AI digest -- v6.0.0
  already declined that explicitly, and this release doesn't revisit
  it.
- "New Character" / "New Book" collapse from two always-visible ghost
  buttons into one "+ Start New Production" trigger; picking a kind is
  a deliberate second click behind it, not two competing first clicks
  -- the same One Button Rule fix applied to this page's own
  "something new" area.
- Characters at 100% published-artwork-category coverage (the same
  honest signal `percentComplete` already reflects) get a "Published"
  badge and a "View" action instead of "Continue". Verified against
  real data: 15 of 19 Characters with any artwork reach 100% coverage
  under this threshold in the live Canon -- a real, non-degenerate
  signal, not a guess.

### Persistent Memory, scoped to what's real (`characterActivity.ts`)

The PRD's mockup ("Yesterday you completed Vector's expressions.
Today we'll record Vector's voice.") assumes a session log this Canon
has never had. What the Canon *does* have, on every ArtworkTake and
VoiceTake record, is a real `generation.requested_at` timestamp --
confirmed directly against `knowledge/artwork-takes/*/entity.yaml` and
`knowledge/voice-takes/*/entity.yaml` before writing a line of code,
not assumed from the TypeScript models (which don't declare this
field at all -- it's real authored provenance the compiled `CanonEntity.data`
bag carries outside the narrower Studio-editable schema).

`resolveCharacterLastActivity()` finds the most recent
approved-or-published take across a Character's Artwork/Voice records
(joining `ArtworkTake.data.artwork` / `VoiceTake.data.voice_line`
pointers back to their parents, all from the already-loaded `entities`
list -- zero new fetches) and reports it as "{step}, {relative time}"
using real arithmetic against the caller's clock -- "7 days ago", not
a fabricated "Yesterday" unless the math genuinely lands on one day.
Verified against real data: 10 of 19 Characters have a real
approved/published take to report, with real elapsed times (7-8 days
in the current Canon) -- not synthetic, not hardcoded, not degenerate
(some Characters honestly have nothing to report yet, and the
resolver returns `null` for them rather than inventing a moment).
Surfaced on both the Hero Command Deck (`ProductionMissionCard`) and
Production Center's Character rows.

Scope note: this signal only recognizes Artwork categories that map to
a real ladder step (`portrait`, `turnaround`, `expression`) plus
Voice. A Character whose most recent approved take is some other
Artwork category (e.g. a `costume` record) won't surface that take as
"last activity" -- confirmed against real data (Captain Chain Rule has
a more recent approved `costume` take that this resolver correctly
skips in favor of an earlier `turnaround` take). Deliberate: this
signal is meant to answer "what production-ladder step did I last
touch", not "what's the newest approved image of any kind".

### Production Awareness (`navigatorProfile.ts`, `ContextBanner.tsx`)

`ContextBanner` (v1.13.0, mounted globally in `StudioShell`) was
Book/Scene-scoped only -- it showed nothing about which Character a
creator was working on inside Artwork/Animation/Story Studio.
`resolveBreadcrumbs()` gained an optional `character` segment, and
`ContextBanner` now passes the app's already-resolved `selectedEntity`
whenever it's a Character -- zero new fetches, since every cross-Studio
jump in this app already resolves `selectedEntity` globally. The trail
now reads "Dashboard > Vector > {Book}" while working a Character's
Artwork, not just "Dashboard > {Book}". The banner's render gate
changed from "show only with an active Book" to "show with an active
Book OR a selected Character", so this is visible even before any
Book context exists.

### Seamless Return -- already satisfied, no code change

Grepped the frontend for "Return to Studio"-style copy: none exists.
The existing "Continue: {step} ->" language (`WhatsNextCard`,
`ProductionMissionCard`) already matches the PRD's own "Continue
Production, not Return to Studio" framing. The deeper ask underneath
this principle -- automatically returning to Production Center after
a task completes inside a Studio -- is the same gap v6.0.0's own docs
already declined ("no general-purpose 'return to caller' mechanism
exists anywhere in this app today... building one generically would
be a much larger architectural change than the PRD's worked example
needs"). Still declined here for the same reason; nothing changed
about the underlying architecture that would make it cheaper now.

## Declined (and why)

- **Studios demoted to hidden-by-default "advanced destinations".**
  The PRD's "Grandma Test" section implies Studios should no longer be
  directly reachable from the nav rail. v6.0.0's own "Studio
  Independence" principle deliberately kept every Studio a first-class
  nav entry, and that's a bigger structural reversal than this PRD's
  own worked examples (Character/Production Center) require. Declined
  as out of scope for a Core Release; flagged as a real reversal, not
  a silent no-op, in the pre-implementation review of this PRD.
- **A full dependency graph across all 11 ladder steps.** Only the two
  real gates get `blockedByStepKey`/blocked-guidance treatment. Every
  other incomplete step is still `"available"`, not `"blocked"` --
  Artwork Studio genuinely lets Turnaround/Expressions/Portrait
  generate in any order today, so asserting fake ordering between them
  would be less honest than the two real dependencies this ladder
  already knows about.
- **Book-level "Published" state on Production Center.** The real
  "this Book is actually released" signal lives in the Release
  Ceremony (`numeria_forge.production.release`), which needs a
  per-Book fetch. This landing page's own "entities-only, zero extra
  fetches" design (established in v6.0.0, restated in
  `productionCenterProfile.ts`) declines to add N fetches for this.
  Books keep their existing real `statusLabel`/`continueLabel` instead
  of a fabricated "Published" claim.
- **Literal "Yesterday you completed X" phrasing.** No session/day log
  exists anywhere in this Canon. `resolveCharacterLastActivity()`
  reports real relative time computed from real timestamps, and only
  ever says "yesterday" when the arithmetic genuinely lands on one
  day.
- **Producer AI digest.** Still explicitly marked "(Future)" in the
  PRD; out of scope by the PRD's own framing, restated from v6.0.0.

## Files changed

- `apps/studio/frontend/src/studios/CharacterStudio/characterActivity.ts` (new)
- `apps/studio/frontend/src/studios/CharacterStudio/characterProductionLadder.ts` (`blockedByStepKey` field + population for the two real gates)
- `apps/studio/frontend/src/studios/CharacterStudio/components/ProductionMissionCard/ProductionMissionCard.tsx` (One Button Rule redesign + blocking guidance + progressive disclosure + last-activity line)
- `apps/studio/frontend/src/studios/CharacterStudio/components/ProductionMissionCard/ProductionMissionCard.css` (new classes for the above)
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx` (remove `WhatsNextCard` mount on Hero Command Deck; wire `lastActivity` into `ProductionMissionCard`)
- `apps/studio/frontend/src/studios/ProductionCenter/productionCenterProfile.ts` (`resolveGreeting()`, `isPublished`, `lastActivity` on `ProductionCenterEntry`)
- `apps/studio/frontend/src/studios/ProductionCenter/ProductionCenter.tsx` (real greeting header, consolidated "+ Start New Production", Published badge, last-activity line)
- `apps/studio/frontend/src/studios/ProductionCenter/ProductionCenter.css` (new classes for the above)
- `apps/studio/frontend/src/shared/navigator/navigatorProfile.ts` (`resolveBreadcrumbs()` gains an optional `character` segment)
- `apps/studio/frontend/src/components/layout/ContextBanner/ContextBanner.tsx` (Character crumb via `selectedEntity`; render gate extended to Character-only contexts)
- `docs/architecture/NUMERIA_NAVIGATES_YOU.md` (new, this file)

## Verification performed

- `npx tsc -b --force` from `apps/studio/frontend`: clean, zero
  errors, exit code 0, across all new and edited files.
- Real-data verification against the live Canon (`knowledge/`), not
  synthetic fixtures, replicating both new joins in Python:
  - `resolveCharacterLastActivity()`'s Artwork -> ArtworkTake /
    VoiceLine -> VoiceTake join, against all real Artwork/ArtworkTake/
    VoiceLine entities: 10 of 19 Characters resolve a real
    approved-or-published take with a real timestamp, elapsed times
    ranging 7-8 days in the current Canon (`generation.requested_at`
    values genuinely dated 2026-08-01/08-02 against a "now" of
    2026-08-09) -- confirms the resolver produces real, varied,
    non-degenerate relative-time labels from real data, and correctly
    returns `null` for the 9 Characters with no qualifying take yet.
  - The `isPublished` 100%-coverage threshold, replicated against real
    per-Character Artwork `approval_status` values: 15 of 19
    Characters with any artwork reach 100% coverage -- confirms the
    threshold is real and reachable, not a dead branch.
- Grepped the full frontend for "Return to Studio"/"Return to " copy:
  none found, confirming the "Seamless Return" language principle is
  already satisfied by existing "Continue: {step} ->" copy with no
  code change needed.
