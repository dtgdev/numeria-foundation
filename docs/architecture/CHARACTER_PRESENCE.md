# Character Presence & Living Universe

*v4.33.0 -- the permanent Character Presence specification.
Companions: STORY_DISCOVERY.md, STORY_INTELLIGENCE.md,
STUDIO_IDENTITY_GUIDE.md.*

## Principle: presence, not conversation

Characters greet, welcome, and celebrate. They are never chatbots.
Every word a character "says" anywhere in Studio is **authored
governed Canon** -- written once, resolved everywhere, never
generated, never improvised. The same Canon always produces the same
experience.

## The Presence model (governed on Character)

Two blocks, complementary and never duplicating each other:

```yaml
voice:                # the narrative-voice half (Character Voice
  archetype: ...      # epic) -- HOW the hero sounds
  energy: ...
  pace: ...
  warmth: ...
  signature_line: ... # the canonical catchphrase
presence:             # v4.33.0 -- WHAT the hero says on Studio
  greeting: >         # surfaces
  signature_phrase: > # the short recurring phrase ("Something
                      # changed...")
  motto: >
  core_belief: >
```

Emotional tone / speaking style live in `voice` (energy, pace,
warmth, archetype) -- the PRD's emotional-trait list maps onto those
existing fields rather than a parallel list. All 19 voiced heroes
carry full presence as of this release; the PRD's provided lines
(Derivative, Captain Integral, Lady Limit, Pi greetings; Derivative /
Delta / Vector / Captain Integral phrases) were adopted verbatim.

## The Presence Resolver

`resolveCharacterPresence(entity)`
(`CharacterStudio/characterProfile.ts`): the one parser every surface
uses. Fallback chain where a quote is needed:
`presence.greeting` -> `voice.signature_line` -> nothing (invite,
never invent).

## Surfaces (resolve, never duplicate)

- **Hero Forge**: the Character Presence identity card (greeting,
  signature phrase, motto, core belief) under the What's Next card --
  the definitive reference.
- **Story Forge landing**: the Featured Hero banner quote is now the
  hero's greeting (signature_line fallback).
- **Book Studio**: the protagonist welcomes the reader above the
  synopsis, in their governed greeting; "Related Stories" reframed as
  "Continue the Journey".
- **Living Universe events**: the since-last-visit illustration
  celebration speaks with the resolved character's signature_phrase
  ("Gradient: 'Upward, fastest.' -- new since your last visit: ...")
  -- real event (v4.25.0 localStorage mechanism), real character
  chain, governed words.

## Validation

`CharacterPresenceValidator` (`canon.character-presence`, opt-in,
WARNING): published Characters missing the presence block, any of its
four fields, or a voice block with signature_line. Ships green
(0 findings, 19/19 authored); promote alongside the other creative
validators.

## Rules for authoring new presence

One sentence per field; first person; consistent with the hero's
voice block and prior appearances; the signature_phrase must be short
enough to recur naturally; never contradict published story content.
The validator checks presence, humans check personality.

## Future reader integration

Reader apps, games, and classroom experiences reuse these exact
fields -- a hero greets a reader with the same governed sentence that
greets a creator. Character *conversation* remains out of scope by
design; if it ever arrives, it builds on these governed anchors
rather than replacing them.
