# Canon-Governed Character-Scene Selection (v1.7.0)

The Artwork Studio's Character-Artwork Scene picker used to be
unfiltered: every ScenePlan in the Foundation, regardless of whether
the selected Character actually appears in its linked Scene. A
producer could generate a take for Detective Derivative and tag it
`scene_plan_id: NUM-SCPLAN-000015` -- a Scene from Captain Integral's
own Book 4, which Derivative never appears in -- and nothing in the
UI or the backend would object. That take's `generation.scene_plan_id`
provenance would then be a lie: an asset claiming scene context the
Canon does not actually support.

This release closes that gap. Selecting a Character now filters the
Scene picker to only the Scenes that Character canonically appears in,
resolved from the Canon graph rather than inferred from any text --
and the same rule is enforced a second time, unconditionally, inside
the generation pipeline itself, so the guarantee holds for the CLI and
any direct API caller, not just the Studio's own UI.

```
Character selected in Artwork Studio
        |
        v
KnowledgeQuery.scenes_for_character(character_id)
        |  walks the existing FEATURES_CHARACTER relationship
        |  (Scene -> Character), never a name/summary/prompt
        v
Scene dropdown shows only linked Scenes, in canonical story order
        |
        v
Generate --------------------------------------------------+
        |                                                   |
        v                                                   v
Studio: POST /generate-for-target              CLI: forge artwork generate
        |                                                   |
        +-------------------- both call --------------------+
                              |
                              v
              artwork.pipeline.generate_take()
                              |
              _ensure_character_appears_in_scene()
                 -- same scenes_for_character() call --
                              |
              ArtworkTake written, or
              ArtworkPipelineError(code="artwork.character-not-in-scene")
```

## Deviation from spec: reusing `FEATURES_CHARACTER`, not a new `APPEARS_IN_SCENE`

The requirement spec proposed a new Canon relationship type,
`Character --APPEARS_IN_SCENE--> Scene`. That relationship already
exists, in the opposite direction: `FEATURES_CHARACTER` (`Scene ->
Character`) has been registered in
`knowledge/ontology/relationship-types.yaml` since v0.19.0, and 55 real
relationship entities under `knowledge/relationships/` already encode
it -- one per (Scene, Character) participation pair, covering all 18
real Scenes. Every one of those 55 relationships is byte-for-byte
consistent with the Scene's own inline `participants: [character_id,
...]` field (verified programmatically across all 18 Scenes, zero
mismatches).

Introducing a second, reverse-direction relationship type to express
the same fact the Canon already expresses would have meant either (a)
authoring 55 new relationship entities that duplicate content already
present, with the two sets inevitably drifting apart over time, or (b)
generating them mechanically from the existing `FEATURES_CHARACTER`
edges, which is strictly worse than just querying those edges directly
in the first place. `KnowledgeQuery.scenes_for_character()`
(`packages/numeria-forge/src/numeria_forge/knowledge/query.py`) walks
`FEATURES_CHARACTER` in the incoming direction from a Character --
functionally identical to what `APPEARS_IN_SCENE` would have given the
Studio, with zero new content-authoring and zero risk of the two
relationship sets disagreeing. This is the same "governed in exactly
one place, never duplicated" rule this Foundation has applied to every
prior spec deviation (see `SCENE_PLANNING.md`'s own `book`-not-`story`
section for another example).

The requirement spec's underlying intent -- "resolve participation
through explicit Canon relationships, never text inference" -- is
fully honored; only the specific relationship *name* differs from the
spec's illustrative example.

## `KnowledgeQuery.scenes_for_character()`

```python
def scenes_for_character(self, character_id: str) -> tuple[CanonEntity, ...]:
    ...
```

Returns every Scene a Character canonically appears in, sorted by
canonical story order: a Scene's own Book `book_number` first, then
the Scene's numeric id suffix as a stable tiebreaker within one Book.
Scene ids in this Foundation are already assigned in a way that makes
the numeric-suffix tiebreaker reliable without needing the less-complete
`FOLLOWS_SCENE` relationship chain (only 14 of ~17 possible consecutive
pairs are authored) or a new Scene-level `sequence` field.

Returns an empty tuple for a Character with no `FEATURES_CHARACTER`
relationship pointing at it -- a legitimate answer (a Character not
yet placed in any Scene), never an error. Of the 19 real Characters in
this Foundation, 11 currently have zero canonical Scene participation
(every Character introduced in Book 2 onward that Scene Planning
content hasn't been authored for yet) -- the Empty State this release
adds is not a theoretical edge case.

This is the single method every consumer of "which Scenes does this
Character belong to" calls, so Studio, CLI, and any direct API request
can never disagree:

- The Artwork Studio's Scene picker, via
  `scene_planning_service.list_scene_plans(character_id=...)`.
- `GET /api/characters/{character_id}/scenes`
  (`app.services.characters_service`), the general-purpose query
  contract below.
- `artwork.pipeline._ensure_character_appears_in_scene()`, the backend
  enforcement inside `generate_take()`.

## `GET /api/characters/{character_id}/scenes`

```json
{
  "character_id": "NUM-CHR-000001",
  "scenes": [
    {
      "id": "NUM-SCN-000001",
      "name": "Derivative Meets Delta",
      "sequence": 1,
      "story_id": "NUM-BOOK-000001",
      "story_name": "The Adventures of Detective Derivative"
    }
  ]
}
```

`sequence` is each Scene's 1-based position *within its own Book* --
not a flat index across every returned Scene -- so a Character
appearing only in Book 4 still gets `sequence: 1, 2, 3, ...` for that
Book's Scenes.

Field names are snake_case (`character_id`, `story_id`, `story_name`)
rather than the requirement spec's illustrative camelCase example.
Every other response model in this Studio backend
(`ScenePlanSummary.book_id`, `CharacterOption.id`/`.name`, and so on)
is snake_case with no exceptions; introducing camelCase for this one
endpoint would have made it the only inconsistent shape in the whole
API for no functional benefit. The contract's meaning -- a Character
id in, an ordered list of `{scene id, scene name, order within its own
story, story id, story name}` out -- is preserved exactly.

"Story" here means `Book` (`knowledge/books/*/entity.yaml`), the same
substitution `SCENE_PLANNING.md` documents: there is no distinct
`Story` Canon entity type in this Foundation.

## Backend enforcement: `artwork.character-not-in-scene`

`_ensure_character_appears_in_scene()`
(`packages/numeria-forge/src/numeria_forge/artwork/pipeline.py`) runs
inside `generate_take()` itself, immediately after the requested
`ScenePlan` (if any) is resolved:

```python
scene_plan = _resolve_optional_scene_plan(canon, scene_plan_id)
_ensure_character_appears_in_scene(knowledge_root, canon, character.id, scene_plan)
```

A no-op when `scene_plan` is `None` (no Scene claimed -- general
Character artwork remains unrestricted, per the spec's own "the Scene
field is optional" requirement) or when the resolved ScenePlan has no
linked Scene at all. Otherwise it resolves the Character's canonical
Scenes via `scenes_for_character()` and checks whether the ScenePlan's
linked Scene id is among them; if not, it raises:

```python
raise ArtworkPipelineError(
    "The selected character does not canonically participate "
    "in the selected scene.",
    code="artwork.character-not-in-scene",
)
```

`ArtworkPipelineError` gained one new optional attribute this release,
`code: str | None = None`, defaulting to `None` for every pre-existing
raise site in this module (`str(error)` remains the whole story for
all of them -- zero behavior change). Only this one new raise site
sets it.

Because this check lives inside `generate_take()` -- the one function
both `forge artwork generate` and the Studio's
`artwork_authoring_service.generate_for_target()` call -- CLI and API
share the exact same validation rule automatically, with no duplicated
enforcement logic. This was verified directly: a real
`generate_take()` call for Delta (`NUM-CHR-000002`, who appears in
Scene 1) with `scene_plan_id=NUM-SCPLAN-000001` succeeds; the same call
for Captain Integral (`NUM-CHR-000008`, Book 4 only) with the same
`scene_plan_id` raises `artwork.character-not-in-scene`; and a call
with no `scene_plan_id` at all still succeeds for either Character,
confirming general artwork generation is untouched.

The Studio's `/generate-for-target` endpoint surfaces this as the
spec's exact JSON contract:

```json
{"code": "artwork.character-not-in-scene", "message": "The selected character does not canonically participate in the selected scene."}
```

achieved by attaching `.code` directly to the `ValueError` the service
raises from `ArtworkPipelineError` (rather than a new exception
hierarchy), and having the router read it back with a plain
`getattr(exc, "code", None)`. Every other `ValueError` this endpoint
can raise has no `.code`, so it falls through to the original
plain-string `detail`, unchanged.

## `story.character-participation-missing`: the compatibility validator

`StoryCharacterParticipationValidator`
(`packages/numeria-forge/src/numeria_forge/domain/canon/validation/story_character_participation.py`)
flags any Scene with zero incoming `FEATURES_CHARACTER` relationships
-- a Scene no Character can be filtered to in the Artwork Studio's
Scene picker, and no Character-scoped generation can target via
`scene_plan_id` today. WARNING severity, not ERROR, and opt-in
(`default_enabled=False`), per the requirement spec's own compatibility
guidance: existing Scenes without participation relationships must not
be automatically linked through guessing, and this gap should
initially be visible without blocking a compile. Against the real
Foundation today it produces zero diagnostics -- all 18 real Scenes
already carry complete `FEATURES_CHARACTER` data.

## Studio frontend: filtering, reset, and the empty state

`ArtworkGenerationPanel.tsx`'s Character-Artwork mode has a dedicated
effect, keyed on `[mode, characterId]`, that owns the Scene picker's
entire lifecycle:

1. Clears `scenePlanId` immediately -- before the new fetch is even
   requested -- so a stale Scene selection belonging to the previous
   Character can never be seen or submitted, even for the instant
   between switching Characters and the new list arriving. This is the
   spec's Selection Reset Rule.
2. Fetches `listScenePlans(null, characterId)`, which now accepts an
   optional `character_id` query param on
   `GET /api/scene-planning/scene-plans` -- filtered server-side via
   the same `scenes_for_character()` call, never a client-side guess.
3. Tracks `scenePlansLoaded` separately from the list itself, so the
   Empty State only ever renders once resolution has actually
   completed -- never during the brief window right after switching
   Characters.

The Empty State (`hasNoCanonicalScenes`) disables the Scene `<select>`
and replaces its description with the spec's exact copy: "No scenes
are canonically associated with this character. Add the character to
a scene in Scene Planning Studio before generating scene-specific
character artwork." General Character artwork generation stays fully
available regardless -- the Scene field was already optional, and
remains so.

## Verification

- `KnowledgeQuery.scenes_for_character()` against real data: Delta
  (`NUM-CHR-000002`) returns 18 Scenes in Book order starting
  `NUM-SCN-000001`; Captain Integral (`NUM-CHR-000008`) returns 4
  Scenes, correctly limited to Book 4 (`NUM-SCN-000015` through
  `000018`); an unknown character id returns zero Scenes without
  error.
- `StoryCharacterParticipationValidator` against real data: zero
  diagnostics (all 18 Scenes already have participation data);
  correctly registered opt-in in `CanonValidatorRegistry`.
- `_ensure_character_appears_in_scene()` and the full `generate_take()`
  pipeline, run against a real (copied) knowledge root: a valid
  Character/Scene combination succeeds; an invalid one is rejected
  with `artwork.character-not-in-scene`; omitting `scene_plan_id`
  still succeeds for either Character.
- `scene_planning_service.list_scene_plans(character_id=...)` against
  real data: Delta resolves to all 6 real ScenePlans (Book 1); Captain
  Integral resolves to zero (no ScenePlans authored yet for Book 4's
  Scenes, correctly excluded rather than guessed).
- A real `forge compile`-equivalent run (`FoundationCompiler().compile()`)
  against this repository's actual `knowledge/` root: the only
  ERROR-level diagnostic is a pre-existing, unrelated `DRAFT`-status
  issue on an untracked, in-progress `CharacterAppearance` record (not
  part of this release); `story.character-participation-missing`
  correctly does not appear (opt-in, not selected by default);
  diagnostic counts otherwise match the pre-existing baseline.
- `tsc --noEmit` on `apps/studio/frontend`: clean.
