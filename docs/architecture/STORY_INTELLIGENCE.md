# Story Intelligence & Educational Authoring

*v4.31.0 -- the permanent specification for the educational Story
Content Model. Companion documents: STUDIO_IDENTITY_GUIDE.md (honest-
data rules), CREATIVE_WORKFLOW_ENGINE.md (readiness milestones).*

## Philosophy

A great educational story teaches without feeling like a lesson. The
educational design is invisible to the reader and explicit to authors,
teachers, and production tools. Educational knowledge is **structured,
not generated**: authored once as governed Canon, reused everywhere --
never re-inferred by AI, never embedded only in prompts.

## The Chapter Learning Model (Scene.learning)

Every Scene of a Book may carry a governed `learning` block:

```yaml
learning:
  mathematical_focus: >      # the chapter's ONE primary math objective
  learning_objective: >      # what the learner should be able to do
  misconception: >           # what learners commonly believe + how the
                             # story corrects it
  discovery_moment: >        # where in the narrative the idea lands
  key_takeaway: >            # one sentence to remember
  vocabulary:                # reusable by glossary / teacher guides /
    - term: ...              # assessments / narration
      definition: ...
  real_world_connection: >   # where the idea appears outside the story
```

Reference implementation: the Vector book (NUM-SCN-000020..27) --
authored from the real manuscript, chapter by chapter, tracing the
arc position -> difference -> direction -> magnitude -> vector ->
application -> symbol.

The learning *arc* is expressed by composition, not a new structure:
`narrative_beat` (v0.63) gives the story position, `discovery_moment`
the turn, `key_takeaway` the consolidation, and the existing v0.46.0
`transition_to_lesson` the hand-off into practice -- the PRD's
Question -> Discovery -> Practice -> Mastery stages map onto fields
that already exist plus this block, rather than duplicating them.

## Atmosphere Bible (Scene.atmosphere)

The v0.63.0 block -- `time_of_day`, `weather`, `mood[]` -- is the
governed atmosphere every Scene should carry; artwork, narration and
animation guidance read it. Extended fields (lighting, palette,
ambient music style) are documented extension slots: add them under
`atmosphere` when a consumer exists; the validator only requires the
block's presence.

## Production guidance (existing, not new)

Illustration / narration / animation guidance are the v0.46.0
production-card fields already governed on Scene: `visual_action`,
`dialogue_objective`, `animation_cues`, `video_adaptation`,
`emotional_beat`, `misconception_addressed`, `transition_to_lesson`.
Book 1's 18 scenes carry them fully; the Story Architect's books
adopt them as they are authored up.

## World context (Scene.location)

Every Scene points at a real `Location` entity (`location: {id}`).
NUM-LOC-000005 "The Whispering Woods" was created for the Vector
book. A Region layer between Location and Galaxy would require a new
entity type -- excluded by this release's own out-of-scope rule.

## Book-level educational identity

`educational_concepts` (resolved case-insensitively against Concept
entities, whose governed `kid_friendly_definition`,
`common_misconceptions`, and `real_world_examples` the Learning panel
already surfaces) and `target_age {min,max}`.

## The Story Intelligence Engine (deterministic, never critique)

Two mirrored implementations of one contract:

- **Backend:** `EducationalCompletenessValidator`
  (`canon.education.completeness`, opt-in, WARNING) -- codes
  `education.missing-learning-block`, `-mathematical-focus`,
  `-learning-objective`, `-misconception`, `-vocabulary`,
  `-atmosphere`, `-location`, `education.dangling-location`,
  `-educational-concepts`, `-target-age`. Every finding names the
  exact missing Canon field and file.
- **Frontend:** `resolveBookIntelligence()` (`bookExperience.ts`) --
  the same checks rendered live in Book Studio's "Educational
  completeness" list, plus the assembled glossary and per-chapter
  learning rows.

Both are pure functions of Canon state. Neither analyzes prose,
scores quality, or generates advice.

## Story Readiness

The Book milestones (v4.28.0) gained "Learning model authored (n/total
chapters)" -- real counts, never percentages.

## Current state of the real Canon (at ship time)

Vector book: 8/8 chapters fully authored (0 findings). Books 1-4: 18
scenes carry atmosphere + location + production cards (v0.63/v0.46)
but not yet `learning` blocks -- exactly the 18 findings the validator
reports. That back-catalogue authoring pass is the promotion gate for
making the validator default-enabled.

## Future integration

Curriculum, assessment, and teacher surfaces consume this model
as-is: vocabulary -> glossaries and assessments; misconception ->
diagnostic questions; mathematical_focus + Concept links ->
curriculum sequencing; atmosphere + production cards -> generation
prompts. Teacher/reader metadata blocks (grade band, duration,
discussion topics, reading level) are documented extension slots on
Book, deferred until their consuming Studio exists -- fields without
consumers invite drift.
