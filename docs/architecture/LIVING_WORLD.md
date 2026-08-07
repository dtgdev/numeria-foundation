# The Living Mathematical World

*v4.34.0 -- the permanent world-building specification. Companions:
CHARACTER_PRESENCE.md, STORY_DISCOVERY.md, STORY_INTELLIGENCE.md.*

## Principle: mathematics lives somewhere

Children remember Hogwarts, Narnia, and the Shire long after they
forget individual chapters. Numeria's places exist so mathematical
ideas gain the same emotional anchors: vectors live in the Whispering
Woods, limits at the Horizon Overlook, integration at Integral's
Harbor. Every place exists for a reason -- decorative locations are
never created.

## The Living Place model (governed on Location)

```yaml
subtitle: >              # one-line identity
story_hook: >            # curiosity before curriculum
educational_meaning: >   # what mathematics lives here
primary_concepts: [...]  # the ideas this place anchors
landmark:
  name: >                # e.g. The Silver Telescope
  meaning: >             # its educational meaning -- landmarks teach
atmosphere:
  mood: [...]            # shared STORY_MOODS vocabulary (v4.32.0)
  lighting: >
  sounds: [...]
history:
  founding: >
  legend: >
presence:
  greeting: >            # the place greets visitors -- authored,
                         # never generated (Presence rule, v4.33.0)
guardian: NUM-CHR-...    # pre-existing residency fields
primary_resident: [...]
related_locations: [...] # governed connections
first_appearance: {book: n}
```

All five Locations are fully authored. Landmarks: the Silver
Telescope (Observatory of Change), the Infinite Bridge (Bridgeworks),
the Endless Road (Horizon Overlook), the Tide Ledger (Integral's
Harbor), the Arrow Trail (Whispering Woods). Every landmark's meaning
is a mathematical idea in miniature.

## The Atlas Resolver

`studios/WorldStudio/locationAtlas.ts` -- pure, deterministic, covered
by the workflow determinism suite (8 tests):

- `resolveLocationProfile(entity)` parses the governed identity.
- `resolveLocationChronicle(location, entities)` derives what the
  graph already knows: residents (guardian first), scenes set here
  (`Scene.location.id`), books traveling through (scene book pointers
  + governed first_appearance), connected places. Ordering by id.
- `resolveHeroHome(hero, entities)` -- the reverse lookup: a hero's
  governed home place.
- `resolveBookGeography(book, entities)` -- where an adventure begins
  and every place it visits, in chapter order.
- `resolveLocationIllustration(location, entities)` -- honest place
  imagery: the first published illustration among scenes set there
  (the same published-ArtworkTake rule as book covers); null means no
  image, never a placeholder pretending otherwise.

## Surfaces

- **World Forge -- the Mathematical Atlas**: location discovery cards
  (illustration or landmark emblem, subtitle, hook, concepts,
  resident, scene count); selecting a place opens its full profile --
  greeting, educational meaning, landmark, founding, legend,
  atmosphere, resident/book/connection chips that navigate to Hero
  Forge, Book Studio, or the neighboring place.
- **Book Studio**: "Set in the Whispering Woods -- home of The Arrow
  Trail, journeying through ..." resolved from each chapter's
  governed setting.
- **Story Forge**: the Featured Adventure banner names its setting
  and landmark.
- **Hero Forge**: the Presence identity card gains a governed Home
  row.

## Educational geography

The association children build -- "I learned vectors in the
Whispering Woods" -- comes from `primary_concepts` +
`educational_meaning` + the landmark meaning, resolved onto every
surface a place appears on. One authored source, reused everywhere.

## Validation

`LivingPlaceValidator` (`canon.living-place`, opt-in, WARNING, 9
codes `world.*`): published Locations must carry story_hook,
educational_meaning, landmark (name + meaning), atmosphere (moods
within STORY_MOODS), history (founding + legend), presence greeting,
a resident hero, and primary_concepts. Ships green: 5/5 authored,
0 findings.

## Rules for new places

Author the identity before publishing (the validator holds the bar);
one landmark per place, and its meaning must teach; moods come from
the shared vocabulary; greetings follow the Presence rules (one
authored sentence, consistent voice, never generated); connections
are governed `related_locations`, not invented geometry. No
coordinates, no distances, no maps that imply geography the Canon
doesn't govern.

## Future integration

Games, AR/VR, museums, and reader apps reuse these exact fields: a
place greets a player with the same governed sentence that greets a
creator, and its landmark carries the same meaning on a museum wall
as in Book Studio. Travel routes, regions, and world timelines build
on this model when their Canon (typed routes, region membership,
governed timestamps) is authored -- never before.
