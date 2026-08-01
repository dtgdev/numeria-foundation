# Character Library Premium Experience (v1.27.0)

## What prompted this

A creative-director review of v1.26.0's Cinematic Hero Experience, scoring the
release 8.8/10 with the Character Library named as the biggest remaining
opportunity: cards read as a data grid (identical crystal placeholder + name +
subtitle + a small readiness badge), not a premium creative tool. The review's
own recommendation -- explicit and adopted directly -- was to make v1.27.0
entirely about the Library: artwork-first cards, premium interactions, richer
metadata, and scalability for "hundreds of characters."

## The finding that shaped scope

The review's central premise was "every character already has artwork
support -- once published, the library should never show crystals again."
Checking that premise against the real Canon surfaced a governance/pipeline
gap that had to be resolved before any artwork-first design could ship
honestly:

- 18 of 19 characters have an `Artwork` record with `approval_status:
  approved` + `portrait_slot: true` -- a real, positive finding.
- But the backend's `_resolve_artwork()` (media_service.py) only serves a
  real image when either a linked, `published: true` `ArtworkTake` exists, or
  the Artwork's own `image_path` field is non-empty. Checked across all 18:
  only **2** (Delta's `NUM-ARTWORK-000009`, Captain Integral's
  `NUM-ARTWORK-000014`) have a real, on-disk, published take behind them.
  The other 16 have neither -- `mediaUrl("artwork", id)` would 404 for them
  today.

So "approved + portrait_slot" turns out to mean "the record is governed and
ready to receive art," not "the art exists yet." Building artwork-first cards
around the review's premise as stated would have shipped 16 broken `<img>`
tags. Instead, this release adds a distinct, honest `approved_pending_render`
portrait state -- the record says yes, the pixels don't exist yet -- so the
Library can say something true instead of quietly reusing the same
placeholder for "nothing started" and "approved, waiting on generation."

## What shipped

### Real per-card data, without per-card fetches

Every other per-character resolver in this Studio (`bonds`, `storyAppearances`,
`artworks`, `voiceLines`) depends on `neighborData`, a 1-hop relationship
fetch loaded only for the *selected* character -- exactly why v1.26.0 declined
per-card Library status (19 additional fetches per render).

Three of the four relationships the Library actually needs turn out not to be
formal graph edges at all -- they're plain pointers already sitting on the
target entity's own data, scannable from the full Canon `entities` list
`useStudio()` already loads once for the whole app:

- `Artwork.character.id` and `VoiceLine.character.id` point down at their
  owning Character directly.
- `Scene.participants` is a plain array of character ids, not a relationship
  edge.

`buildLibraryEntityIndex()` (characterProfile.ts) builds all three lookups in
one O(entities) pass; `buildLibraryCardProfile()` then assembles real
14-dimension Readiness (`computeReadiness()`, unchanged), real portrait
status, real Book association, and a real story count per character from O(1)
index lookups -- no `neighborData`, no per-card fetch, and built to stay a
single pass regardless of roster size (the review's own "hundreds of
characters" scalability objective).

### Artwork-first `CharacterLibraryCard`

Replaces the old casting-card (small square avatar, two badges) with a
portrait-dominant (4:5) card: a real image for Delta and Captain Integral, the
same GeometricAvatar placeholder everywhere else -- now paired with an honest
pending label ("Portrait approved -- art pending" vs. "Artwork in progress")
instead of looking identical to "nothing started." A real readiness ring sits
in the portrait's corner; the footer carries the character's role, a Book
badge (`getPrimaryBook()`, reused unchanged) or scene count, and a real "N/M
ready" badge. Hover is a quiet 180ms lift + accent glow.

### Library header + real filters

The header subtitle is now "Meet the heroes bringing mathematics to life,"
with a real summary line underneath (`{total} Heroes · {ready} Ready ·
{inProgress} In Progress · {draft} Draft`) computed from the same readiness
buckets the new Readiness filter uses -- never a fixed or rounded number.
Filters grew from Search/Role/Sort to five: Search, Role, Readiness (Ready /
In Progress / Draft), Published (published portrait / pending), and Sort --
all real, client-side operations over `libraryProfiles`.

### Readiness bucket rule

A card is "Ready" when `authoredCount / totalCount >= 0.7`, "In Progress"
when the ratio is between 0 and 0.7, and "Draft" at 0. This is a judgment
threshold, not a fact -- documented plainly as one in `CharacterStudio.tsx`'s
`readinessBucket()` -- and can be recalibrated if the real distribution across
a much larger roster later warrants a different split.

## Deliberately declined

**Redesigning `image_path` as a first authoring path for the 16 pending
characters** -- that's a content/generation-pipeline gap (running the
ArtworkTake generation + publish pipeline for 16 more characters), not a
Studio UI gap, and out of scope for a Library-presentation release.

**A dedicated "generate this portrait" action from the pending label** --
the Artwork Studio already owns that flow; the Library's job is to represent
status honestly and route people there, not duplicate the generation UI.

## Verification

`npx tsc -b --force` in `apps/studio/frontend`: clean (exit 0).

Real-data checks against the live Canon (19 characters, 27 Artwork records,
73 ArtworkTake records, 18 Scenes):

- Exactly 2 characters (Delta, Captain Integral) resolve to portrait
  `"published"` -- matches the real published-take cross-reference (their
  Artwork ids, `NUM-ARTWORK-000009` / `NUM-ARTWORK-000014`, are the only two
  of the 18 approved-portrait records with a matching `published: true`
  ArtworkTake).
- 16 characters resolve to `"approved_pending_render"` -- the real governance
  gap this release surfaces rather than papering over.
- Detective Derivative resolves to `"in_progress"` -- 5 real Artwork records,
  none `portrait_slot: true`, matching the same fact `CINEMATIC_HERO_EXPERIENCE.md`
  documented for v1.26.0.
- 0 characters resolve to `"missing"` -- every one of the 19 has at least one
  Artwork record authored.

## Files

- `apps/studio/frontend/src/studios/CharacterStudio/characterProfile.ts`
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.css`
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterLibraryCard/CharacterLibraryCard.tsx` (new)
- `apps/studio/frontend/src/studios/CharacterStudio/components/CharacterLibraryCard/CharacterLibraryCard.css` (new)
- `docs/architecture/CHARACTER_LIBRARY_PREMIUM_EXPERIENCE.md` (new)
