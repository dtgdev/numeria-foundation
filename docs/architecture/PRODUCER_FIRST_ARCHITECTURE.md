# Producer-First Architecture (v6.0.0)

## What this is

The PRD's own framing: "Creators think in outcomes, not
departments." Before this release, opening Numeria after Cosmos
landed a creator in Mission Control -- a universe-wide health
summary -- and every subsequent question ("what do I do next on
Vector?") required knowing which Studio owned the answer. This
release adds a new front door, **Production Center**, that asks one
question instead -- "What would you like to continue creating?" --
and answers it with a flat list of Productions (Characters and Books
today) each carrying one percent-complete number and one Continue
action that opens the correct specialist Studio automatically.

Inside Character Studio, the Hero Command Deck gains a **Production
Mission Card**: an 11-step "Publish {Name}" ladder (Character,
Relationships, Appearance, Portrait, Turnaround, Expressions, Story,
Book Illustrations, Voice, Animation, Publish) that turns the
existing 14-dimension Readiness engine into something closer to a
single production plan, with every step directly clickable into the
Studio that owns it.

No existing Studio was removed, hidden, or demoted behind Production
Center. Hero Forge, Artwork Studio, Book Studio, Animation Studio,
Canon and everything else stay exactly where they were in the nav
rail, reachable directly, byte-for-byte as they worked before this
release -- consistent with the PRD's own "Studio Independence"
section.

## New surfaces

### Production Center (`studios/ProductionCenter/`)

`/studio` -- the app's own recommended entry point after Cosmos --
now resolves to `production-center` instead of `dashboard`
(`app/router.ts`). `/dashboard` is untouched and still reaches
Mission Control exactly as before, from a direct link or the nav
rail's own "Mission Control" entry (now second, not first).

`productionCenterProfile.ts`'s `resolveProductionCenterEntries()` is
a pure reprojection of two already-existing, already-verified
resolvers -- no new backend calls, no new per-item fetches:

- **Characters**: `resolveCharacterArtworkSummaries()`
  (`ArtworkStudio/artworkProfile.ts`, v5.6.0/v5.7.0), which is
  `entities`-only (no per-Character `neighborData` fetch). Percent
  complete is `publishedOrLiveCount / totalRecords` per Character --
  the same published-artwork-category coverage signal Artwork
  Studio's own Character Dashboard already shows.
- **Books**: `buildCurrentProductions()` (`DashboardStudio/
  dashboardProfile.ts`, v1.10.0), unchanged. Percent complete is
  `readyPageCount / pageCount`.

Both lists are merged, sorted alphabetically, and rendered as one
flat "Continue Creating" list. Clicking Continue on any row calls
the same `selectEntity(id)` + `setActiveSection(section)` pair every
other cross-Studio jump in this app already uses (`useStudio()`).

### Character Production Ladder (`CharacterStudio/characterProductionLadder.ts`)

`resolveCharacterProductionLadder()` builds an 11-step "Publish
{Name}" ladder for the currently-selected Character, rendered by the
new `ProductionMissionCard` component on the Hero Command Deck
(alongside, not instead of, the existing `WhatsNextCard` single
next-step recommendation). Each step reads from data Character
Studio already has in scope for the selected Character (no new
fetch):

- Character / Relationships / Appearance / Portrait / Story / Voice /
  Animation -- read directly from `ReadinessResult.dimensions`
  (`bonds`, `visual_identity`+`symbol`, `portrait`, `story`,
  `voice_line`, `animation`), the same 14-dimension engine
  Character Studio's Intelligence Center has used since v1.25.0.
- Turnaround / Expressions -- filtered from the Character's own
  `CharacterArtworkSummary.categories` (`ArtworkStudio/
  artworkProfile.ts`), matching `category === "turnaround"` /
  `"expression"`.
- Book Illustrations -- new logic, not a reprojection: scans
  `entities` for `SceneArtwork` records whose `scene` pointer id
  matches one of the Character's own story-appearance Scene ids
  (`FEATURES_CHARACTER` edges, already resolved by Character
  Studio's `storyAppearances`), and checks each match's
  `published_take` pointer for presence.
- Publish -- a named reinterpretation, not a real Canon concept:
  there is no Character-level "Publish" entity anywhere in the Canon,
  only the Book-level Release Ceremony (`numeria_forge/production/
  release.py`). This step is `blockedReason`-gated on Portrait being
  published, and its own click deep-links to the Character's most
  relevant Book (or Story Studio if none exists) rather than a
  fabricated Publish screen that doesn't exist anywhere else in the
  app.

`blockedReason` is populated for exactly two steps, chosen because
they're the only two genuinely enforced dependencies anywhere in the
real pipeline: Book Illustrations is blocked until Story resolves
("need this Character to appear in a written Scene first"), and
Publish is blocked until Portrait is published. Every other
incomplete step is `"available"`, not `"blocked"` -- Turnaround and
Expressions, for example, can genuinely be generated in any order,
so no fake gate is asserted between them.

## Declined (and why)

- **Cosmos as the "current Studio-first landing" the PRD asks to
  replace.** The PRD describes replacing "the current Studio-first
  landing experience," but the actual root route (`/`) has been
  Focus Cosmos -- a full 3D character-universe view, not a Studio
  list -- since v2.6.1, refined across 7+ point releases since. The
  PRD's author almost certainly doesn't know Cosmos exists as an
  internal implementation detail; replacing deliberate, well-received
  recent work based on a description that doesn't match current
  reality would be the wrong read of the PRD's actual intent.
  Production Center instead becomes the *next* screen after Cosmos
  (what `/studio` resolves to), which satisfies the same underlying
  goal -- "the first question is never 'which Studio,' it's 'what am
  I continuing'" -- without touching Cosmos.
- **Fabricated time estimates.** The PRD's own mockup shows "Estimated
  Time: 8 minutes" next to the Intelligent Next Step. No real
  generation-time telemetry exists anywhere in the Canon or the
  production job/worker infrastructure to back a number like that
  honestly, and this project has a standing discipline against
  inventing data. Declined; the ladder shows real completion counts
  and percentages instead.
- **Smart Production Graph / rich "Why is this unavailable?"
  explanations for every step.** Implemented narrowly (two real
  gates: Book Illustrations needs Story, Publish needs Portrait)
  rather than broadly. A full dependency graph across all 11 steps
  would require inventing ordering constraints (e.g. "Expressions
  before Book Illustrations") that don't actually exist in the real
  pipeline -- Artwork Studio genuinely lets any category be generated
  in any order today. Asserting fake blocks would be less honest than
  the two real ones.
- **Book Production / Episode Production graphs, and a generic
  cross-type Production abstraction.** The PRD names three Production
  types ("same architecture, different graph"). This release ships
  the Character graph in full (the PRD's own worked example, Vector)
  and reuses the existing Book workflow machinery
  (`ProductionWorkflowCard`, v5.2.0/v5.3.0) unchanged for Books inside
  Production Center's list -- Books already had their own production
  ladder from earlier releases, just not exposed at this top level.
  A from-scratch Episode Production graph has no real Canon entity
  type behind it yet (no Episode concept exists anywhere in the
  schema) and would be pure scaffolding with nothing real to point
  at; declined as out of scope for this release.
- **Producer AI digest ("Good morning. Vector is 78% complete...").**
  Explicitly marked "(Future)" in the PRD itself -- out of scope by
  the PRD's own framing, not a scoping decision made here.
- **A new generic "return to caller" navigation primitive.** The PRD's
  "Automatic Studio Routing" describes Continue routing into a Studio,
  completing a task, and automatically returning to Production
  Center. No general-purpose "return to caller" mechanism exists
  anywhere in this app today (confirmed via research; the closest
  precedent is v5.4.1's one-off, hand-wired Book-to-Production
  handoff). Building one generically for this release would be a much
  larger architectural change than the PRD's worked example needs.
  Declined for now; Continue still opens the right Studio at the
  right entity, which is the concrete, verifiable part of "Automatic
  Studio Routing" this release delivers.

## Files changed

- `apps/studio/frontend/src/studios/CharacterStudio/characterProductionLadder.ts` (new)
- `apps/studio/frontend/src/studios/CharacterStudio/components/ProductionMissionCard/ProductionMissionCard.tsx` (new)
- `apps/studio/frontend/src/studios/CharacterStudio/components/ProductionMissionCard/ProductionMissionCard.css` (new)
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx` (wire ladder + card into Hero Command Deck)
- `apps/studio/frontend/src/studios/ProductionCenter/productionCenterProfile.ts` (new)
- `apps/studio/frontend/src/studios/ProductionCenter/ProductionCenter.tsx` (new)
- `apps/studio/frontend/src/studios/ProductionCenter/ProductionCenter.css` (new)
- `apps/studio/frontend/src/studios/ProductionCenter/index.ts` (new)
- `apps/studio/frontend/src/app/StudioRegistry.ts` (new `production-center` `StudioSection` + nav entry)
- `apps/studio/frontend/src/app/router.ts` (`/studio` now resolves to `production-center`; `/dashboard` unchanged)
- `apps/studio/frontend/src/app/StudioRouter.tsx` (new `production-center` case)
- `docs/architecture/PRODUCER_FIRST_ARCHITECTURE.md` (new, this file)

## Verification performed

- `npx tsc -b --force` from `apps/studio/frontend`: clean, zero errors,
  across all new and edited files.
- Nav rail confirmed generic: `StudioNavigation.tsx` renders directly
  from the `STUDIOS` registry array, so the new "Production Center"
  entry required no separate nav-component edit.
- Real-data verification against the live Canon (`knowledge/`), not
  synthetic fixtures:
  - Replicated `resolveCharacterArtworkSummaries()`'s stage logic in
    Python against all 27 real `Artwork` entities and their
    `ArtworkTake` children: 19 Characters have at least one Artwork
    record, individual per-Character `publishedOrLiveCount /
    totalRecords` percentages range from 0% (7 Characters with only
    a `missing` take) to 100% (9 Characters fully live), aggregate
    14 of 27 records published-or-live -- consistent with, and a
    finer-grained view of, the 4-published/10-live/52% figure
    verified for the department as a whole in the v5.7.0 release.
    Confirms Production Center's percent-complete formula produces
    sane, non-degenerate 0-100% values from real data, not
    synthetic or hardcoded numbers.
  - Replicated the new Book Illustrations join logic in Python
    against real `FEATURES_CHARACTER` relationships and `SceneArtwork`
    entities: Detective Derivative and Delta (the two Characters
    with the most complete Book I content) each resolve to 6 of 6
    `SceneArtwork` records published across their shared Scenes
    1-6 -- confirming the scene-pointer join and `published_take`
    presence check work correctly against the real Canon graph, not
    just structurally-valid-looking code.
