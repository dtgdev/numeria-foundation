# Story Discovery & Emotional Engagement

*v4.32.0 -- the permanent Story Discovery specification. Companions:
STORY_INTELLIGENCE.md (educational model), STUDIO_IDENTITY_GUIDE.md
(honest-data rules).*

## Principle: curiosity before curriculum

Every discovery surface leads with the story's central mystery and
lets educational metadata follow. The hierarchy everywhere is:
story hook -> heroes -> primary concept -> age -> reading time ->
learning theme. Metadata is never removed -- only re-ordered.

## Story Identity (governed on Book)

```yaml
story_hook: >   # the central mystery in ONE sentence -- shown before
                # any metadata, everywhere
genre: ...      # one word: Adventure, Mystery, ...
mood: [...]     # from the governed vocabulary below
```

Governed mood vocabulary (StoryDiscoveryValidator.STORY_MOODS):
Adventure, Mystery, Wonder, Discovery, Friendship, Humor, Courage,
Curiosity.

All 5 real Books carry full identity as of this release; the four
PRD-authored hooks were adopted verbatim, and the Bridgeworks book's
hook was authored to match.

## Deterministic selection rules

- **Featured Adventure** (`resolveFeaturedAdventure`): the newest
  published Book -- highest id with status CANON. Ids are allocated
  sequentially, the one real recency signal. Never random.
- **Journey preview** (`resolveBeatFlow`): the Book's Scenes'
  `narrative_beat` values in story order, consecutive duplicates
  collapsed -- a spoiler-free emotional arc from governed fields, not
  an invented five-stage template.
- **Suggested Journeys**: one collection per real
  `educational_concepts` value ("The World of Vectors"), counted from
  the shelf. Editorial/manual collections remain declined (no signal).
- **Related Adventures**: shared primary hero / shared concept
  (v4.22.0 `relatedBooks` + v4.24.0 constellations) -- Canon
  relationships only.
- **Star glow** (Story Galaxy map): the Workflow Engine's real stage
  per Book -- gold = writing, purple = illustrating, bright =
  compile/read.

## Reader vs Creator information

Reader-facing: hook, heroes, genre/mood, age band, labeled reading
time, concept. Creator-facing: workflow stage, production line,
educational completeness, status badge. Cards show reader information
first; creator information sits in the chips/production row.

## Validation (deterministic, never critique)

`StoryDiscoveryValidator` (`canon.story-discovery`, opt-in, WARNING):
published Books missing story_hook / genre / mood (or using a mood
outside the governed vocabulary) / primary_characters /
educational_concepts. Reports **0 findings** against today's shelf --
it exists to keep the bar as the Canon grows. Promote to
default-enabled alongside canon.education.completeness once the
Books 1-4 learning-block pass lands.

## Surfaces shipped

Featured Adventure banner (Story Galaxy Library grid), hooks-first
book cards, stage-glowing galaxy stars, Suggested Journey chips, Book
Studio hero hook line. Book Studio reuses the same governed fields --
one authored sentence, reused everywhere.
