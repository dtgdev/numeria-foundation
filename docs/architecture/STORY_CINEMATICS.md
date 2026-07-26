# Story Cinematics (v0.63.0)

## What this is

Three narrowly-scoped asks from the user, all about Story Studio's
book-level story page: replace the static 📖 emoji with a real "hero
meets hero" image, replace the static 4-stage timeline placeholder
with a real 8-beat Pixar-style dramatic structure, and add a new
Story Atmosphere banner that primes a reader with the opening scene's
mood before they read a word. Deliberately not a new content pipeline
-- both new fields are optional additions to `Scene`, resolved
entirely from data the Canon already has (a Book's real
`primary_characters`, and the already-authored `PART_OF_BOOK`
relationship ordering), following the same "extend an existing type,
no fabrication" discipline `VOICE_CANON.md` established for
Character's `voice:` block.

## The real bug this surfaced

Story Studio's library (`StoryService.list()` / `.search()`) filtered
for `type === "Story"` or `type === "Scene"`. Zero real `Story`
entities exist anywhere in the Canon -- `knowledge/stories/` is empty.
The 4 real book-length adventures live under `knowledge/books/` as
`type: Book`. Before this release, Story Studio's "story" concept --
the thing this whole feature is about -- was never actually reachable;
only individual Scenes were. `"Book"` is now included in both filters,
and `StoryStudio.tsx`'s `selectedStory` resolution treats it the same
way it already treats `"Story"`/`"Scene"`.

## Two new optional fields on `Scene`

```yaml
narrative_beat: origin

atmosphere:
  time_of_day: Morning
  weather: Gentle breeze
  mood:
    - Curious
    - Hopeful
```

- `narrative_beat` -- one of `origin`, `call`, `first_failure`,
  `mentor`, `discovery`, `victory`, `lesson`, `next_adventure` (the
  8-beat spine the user specified, in story order). Authored for all
  18 real scenes via direct editorial reading of each scene's
  existing `summary`/`emotional_beat` prose -- not every book's 4-6
  scenes maps to all 8 beats, and an unfilled beat is an honest gap,
  not a bug: Book 1 (6 scenes) fills 6 of 8, the three 4-scene books
  each fill 4 of 8.
- `atmosphere` -- `{time_of_day, weather, mood: [...]}`, free text and
  a short word list, authored for all 18 real scenes the same way.
  Not gated to only the 4 opening scenes even though only the opening
  scene's atmosphere is surfaced on the story page today -- a real
  per-scene atmosphere reveal (e.g. hovering a Timeline beat) is a
  natural next step this leaves in place for.

Neither field is required. `Scene` has no dedicated `CanonValidator`
today (every Scene field is free-form YAML, validated by nothing more
than the compiler's own `StrictUndefined` template rendering), and
this release doesn't add one -- it's a content and read-surface
change, not a new Canon-law.

## Which scene sets a Book's opening tone

Every real `PART_OF_BOOK` (Scene -> Book) relationship already carried
`relationship_properties: {chapter, scene_number, opening_scene}` --
but only Book 1's first scene actually had `opening_scene: true` set;
the other three books' `scene_number: 1` scenes were missing it. This
release backfills the same real property onto those three
relationships (an honest completion of existing schema, not new
data invented) so `resolveOpeningScene()` can resolve all 4 books
consistently: `opening_scene: true` first, falling back to
`scene_number: 1`, falling back to the first scene in sorted order.

## Compiler wiring

`generate_missing_assets.py`'s Scene branch of `_entity_view()` now
merges `narrative_beat` (stripped string, defaults to `""`) and
`atmosphere` (normalized to a fixed `{time_of_day, weather, mood}`
shape, every sub-field defaulted so template rendering never raises
on `StrictUndefined` even for a scene without one). `SCENE_PRODUCTION_CARD.md.j2`
(both the `packages/numeria-forge/templates/` and
`packages/numeria-forge/src/numeria_forge/templates/` dual copies,
confirmed byte-identical after the edit) renders a new "Narrative
Beat" and "Atmosphere" section, conditionally, the same pattern every
other optional section in that template already follows.

## Frontend: `storyProfile.ts`

A new helper file mirroring `characterProfile.ts`'s conventions --
pure, defensive, never-throws parsing functions operating on
`CanonEntity`/`CanonRelationship`:

- `getBookCharacters` / `getBookLocations` -- a Book's
  `primary_characters`/`primary_location` (plain embedded id-list
  fields, not a formal graph edge -- there is no
  Character -> Book relationship type in the ontology) resolved by
  direct id lookup against the full entity list, the same reasoning
  `getPrimaryBook` in `characterProfile.ts` already established for a
  Scene's embedded `book:` pointer.
- `getBookScenes` -- a Book's Scenes, resolved from the Book's own
  1-hop `neighborData` via the real `PART_OF_BOOK` edge (the same
  1-hop-neighbor-data shape `getStoryAppearances` already uses for
  `FEATURES_CHARACTER`), sorted by the real `scene_number` property.
- `resolveOpeningScene`, `mapScenesToBeats`, `readSceneAtmosphere`,
  `resolveSceneLocationName` -- the resolution logic described above.

No new fetches, no new backend endpoints -- everything resolves from
`useStudio()`'s existing `entities`/`neighborData`, the same shared
context `CharacterStudio.tsx` already relies on.

## Frontend: the three surfaces

**Hero Image.** Two `GeometricAvatar`s (the Book's first two
`primary_characters`, each tinted by `getEntityAccent`) joined by a
small "meets" word, replacing the static 📖 symbol whenever a Book
resolves at least two real characters. Falls back to the old emoji
symbol (kept, unchanged) otherwise, including for the legacy
bare-Scene selection path.

**Story Timeline.** The 8 `NARRATIVE_BEATS`, in order, each rendered
as a pill: filled and clickable (navigates to the real Scene) when a
scene claims that beat via `mapScenesToBeats`, dashed and muted
("Not yet written") when it doesn't. The old static 4-stage
placeholder is untouched and still renders for the bare-Scene
selection path.

**Story Atmosphere.** A new thin band -- hairline top/bottom border,
no fill, no card shadow, deliberately unlike every other surface on
the page -- showing the resolved opening scene's location name (via
the Scene's embedded `location: {id}` pointer, resolved directly
against the entity map, not the compiler's `OCCURS_AT` graph edge --
no extra fetch needed for what's already sitting on the Scene's own
`data`), `time_of_day`, `weather`, and `mood` words as small pill
chips. Renders an honest "Atmosphere not yet authored for this
story's opening scene" line if the opening scene resolves but has no
`atmosphere:` block yet.

**Characters / Location cards.** Previously static "will appear here"
text for every Book, regardless of data. Now real clickable rows
(avatar/location icon + name), wired through the same
`onOpenEntity` / `toNumeriaEntity` convention `CharacterStudio.tsx`
established -- `StudioRouter.tsx` now passes `onOpenEntity` into
`StoryStudio` for the first time.

## What this deliberately doesn't do

- No AI-generated artwork for the Hero Image -- the user's own message
  named this as a "later" step ("or later... real artwork"); today's
  Hero Image uses the same abstract `GeometricAvatar` system every
  other portrait-less surface in Studio already uses.
- No per-scene atmosphere reveal in the Timeline yet (e.g. hovering a
  beat to preview that scene's own atmosphere) -- `readSceneAtmosphere`
  supports it, but the user's request was specifically about the
  story-opening banner, and this release doesn't add interaction the
  user didn't ask for.
- No new `CanonValidator` for `narrative_beat`/`atmosphere` -- both
  are free-form optional fields today, consistent with every other
  Scene field; enum enforcement can follow later if the Canon grows
  past hand-authored content.

## Verification

`tsc -b` clean (exit 0) across the whole frontend project. A real,
direct `FoundationCompiler().compile()` run (`packages/numeria-forge`,
bypassing the `forge` CLI which needs `typer`, not installed in this
sandbox) against the actual repo confirms the new template sections
render for real data; a second compile pass diffed byte-for-byte
against the first build output (only `reports/compile.json`
timing/UUID fields differ -- the same standing exception every prior
determinism check in this project has documented). `vite build` could
not run in this sandbox (`@rolldown/binding-linux-arm64-gnu` native
module missing, no network access to reinstall) -- a pre-existing
sandbox limitation, not a new regression; `tsc -b`'s full type-check
is the meaningful gate available here. No live browser was available
to visually confirm the rendered layout -- the user should spot-check
on their own machine.
