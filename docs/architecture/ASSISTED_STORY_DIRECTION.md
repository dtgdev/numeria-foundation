# Scene Context & Assisted Story Direction

*v4.35.0 -- the permanent specification for the Story Director's
assisted-authoring loop. Companions: STORY_INTELLIGENCE.md (the
learning model these fields belong to), LIVING_WORLD.md (the
location model the Scene page resolves), AI_ARCHITECTURE.md ("AI
assists. Humans create. The Canon decides.").*

## The Scene page is a contextual command center

A creator looking at a Scene in Story Forge can answer, without
searching: who is in it (governed `participants`, with portraits and
signature phrases, deep-linking into the exact hero in Hero Forge);
where it happens (governed `location`, resolved through the Living
World -- greeting, primary concept, landmark -- deep-linking into the
Mathematical Atlas); and where it sits in its book (all sibling
scenes, in order, each clickable). No placeholder survives where the
Canon already knows the answer; where the Canon is silent, the UI
says only what the model supports (Region isn't governed, so Region
isn't shown).

## From diagnosis to assistance

The Story Director's loop, with the trust boundary at every step:

```
deterministic finding  (sceneContext.ts -- pure, tested, never AI)
        |  names exactly one Canon field:
        |  learning.learning_objective / .mathematical_focus /
        |  .misconception / atmosphere / location
   [Help Me Author It]
        v
proposal               (POST /api/scenes/{id}/assist)
        |  prose fields: AI-drafted, grounded in the scene's REAL
        |    context (title, summary, prose excerpt, book, concepts
        |    with definitions, participants, Living World setting,
        |    existing learning block) -- never the warning string
        |  location: derived deterministically from sibling scenes
        |    (the model never picks Canon IDs)
        v
review / edit          (labeled "AI suggestion -- not Canon until you
        |               accept" or "Derived from Canon"; editable;
        |               "Based on:" lists the real provenance)
   [Accept]  [Discard]
        v
validate               (POST /api/scenes/{id}/apply-context --
        |               deterministic rules: bounded non-empty text;
        |               atmosphere moods within STORY_MOODS; location
        |               id must exist in Canon)
        v
write to Canon         (targeted YAML field write, everything else
                        untouched; failures return diagnostics and
                        write NOTHING)
```

Never: analyze -> silently fix Canon.

## Deterministic vs AI responsibilities

Findings, location proposals, and all validation are deterministic.
Only the prose *drafts* use the model, and each is a single-field
tool call over real context, visually distinguished until accepted.
After acceptance the value is ordinary governed Canon -- it carries no
AI marker because the human made it Canon.

## Findings over scores

The "Story Health 80/100" ring is gone: the score was a penalty sum,
not a rigorously governed formula. Both Director surfaces now lead
with states -- "Review needed - n findings" / "All clear" -- and the
findings themselves.

## Extending

To make a new Scene field assistable: add it to `SceneContextField`
+ `FIELD_TARGETS`/validation in `scene_context_service.py`, and emit
a finding for it in `sceneContext.ts`. A finding without a validated
apply path must ship `authorable: false` -- the Director never offers
help it cannot govern.
