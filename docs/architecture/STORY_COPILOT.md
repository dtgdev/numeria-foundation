# Story Co-Pilot (v4.0.0)

## Vision

v3.9.2 gave Story Forge a cinematic shell -- the hero invites you in, a
book opens, and writing happens inside a two-page manuscript. This
release adds the creative partner the PRD calls for: "not an AI that
writes the story for you -- a creative partner that sits beside you
like Pixar's story team." Every one of its five ways of helping surfaces
as a quiet suggestion in the margin of the page, never a rewrite that
lands on the manuscript uninvited.

## The signature feature, built first

The PRD calls out one idea as a signature feature on its own: every
suggestion must be non-destructive. That became the foundation
everything else in this release plugs into, rather than a feature
added at the end.

`copilotProfile.ts` defines `MarginSuggestion` -- a suggestion is
either a full-text rewrite proposal (`proposedSummary`, from an AI
call), a targeted word swap (`wordSwap: { find, replaceWith }`, from
Character Guardian), or a passive observation with nothing to apply at
all. `MarginNotes.tsx` renders each one as a small card clipped to the
manuscript's margin with exactly the PRD's own three actions: **✓
Apply** commits the suggestion verbatim, **✏️ Edit First** opens an
editable text box seeded with the suggestion so the author's own words
finish the sentence, **✕ Ignore** dismisses it. `LivingStoryCanvas.tsx`
never writes to `draft.summary` except through one of these three
explicit author actions -- there is no code path where a suggestion
applies itself.

## The five ways it helps

**Story Coach.** `StoryCoPilot.tsx` (supersedes v3.9.2's
`StoryCompanion`) offers five rewrite directions as one-click chips --
Improve Flow, Raise Suspense, More Humor, Simpler Language, More
Emotional -- each a real call to the existing `generateAiDraft`
backend (`entity_type: "Scene"`, unmodified). The result becomes a
margin suggestion, never a direct overwrite. Alongside the AI-backed
buttons, `computeStoryCoachNotes()` in `copilotProfile.ts` adds
*passive* observations computed from the manuscript's own text
metrics -- no dialogue present yet, every sentence running long, an
engaging short opening -- the "feedback like 'Your opening is
engaging...'" the PRD describes, generated from real measurements
rather than another AI call.

**Educational Coach.** `checkEducationalCoach()` pattern-matches
"telling" phrases -- "instantly solved," "immediately knew," "suddenly
understood" -- against the manuscript and raises the PRD's own worked
example almost verbatim: "Consider showing [hero] discovering the
answer instead of immediately knowing it. Readers learn better by
following the reasoning." A real, honest keyword heuristic, not deep
pedagogical assessment (see Declined, below).

**Character Guardian.** `checkCharacterGuardian()` cross-references
the manuscript against the hero's own real Canon
`mathematicalArtifact` -- newly fetched via `getDnaForCharacter()`
(the same call `StoryStudio.tsx` already makes for its own hero DNA),
resolved through `readHeroMathematicalSignature()`. If the manuscript
mentions a generic prop word (sword, wand, dagger, and similar) that
isn't already part of the hero's real artifact, a suggestion offers
the swap: "Detective Derivative's canonical artifact is a Magnifying
glass that reveals a curve's slope. Would you like to keep [it]
instead?" Applying performs a targeted word replacement, not a
rewrite of the whole chapter -- the rest of the author's sentence is
untouched.

**Emotion Meter.** `computeEmotionScores()` scores the manuscript
against four small word banks (Wonder, Adventure, Humor, Learning),
normalized against the text's own length. `EmotionMeter.tsx` renders
it as four live bars. A lexical heuristic, not a sentiment model --
labeled as such in the code.

**Reader Age Lens.** Six age-band buttons in `StoryCoPilot.tsx` (Age
5-7, 8-10, Middle School, High School, College, Adult), each a real AI
rewrite call instructed explicitly to keep the same story and events
and change only the language -- results land as margin suggestions
like every other Co-Pilot output.

## Story Health

`computeStoryHealth()` composes six rows from signals this release
already computes for other reasons: Characters (cast presence), Math
Accuracy (the existing `validateScene()` diagnostics -- unchanged),
Continuity (Character Guardian's active flag count), Educational Flow
(Educational Coach's active flag count), Emotion (the Emotion Meter's
dominant category), and Reading Difficulty (a real Flesch-Kincaid
grade level, computed locally in `computeReadingGradeLevel()` from a
heuristic syllable counter -- no external service). A star rating
(0-5) derives deterministically from the six rows. `StoryHealthCard.tsx`
renders it with the PRD's own "gentle coaching" tone -- colored labels
("Excellent" / "Good" / "Worth a look"), never a red error banner.

## Declined, with reasons

- **The Living Conversation** (hero reacts in-character to lines as
  you write, e.g. "Vector smiled." -> "I like that. It feels like
  something I would actually say."). Declined for this release.
  `ai_assist_service.py` -- read in full during scoping -- is built
  entirely around per-entity-type drafting (`generate_draft()` always
  returns fields matching a Character/Concept/Scene/Relationship
  schema, never a free-form reaction). Building this honestly would
  require new backend work: a new tool schema, a system prompt framed
  around "this is a suggested in-character reaction, not new Canon,"
  and a real decision about how a fabricated line avoids being
  mistaken for canonical dialogue. That's real backend design work,
  not a quick frontend addition -- a genuine Phase 2 candidate.
- **Story Director mode** (whole-book pacing, emotional arc,
  educational progression, hero growth, analyzed across every scene
  in a Book). Declined. Everything else in Story Co-Pilot operates on
  one Scene's manuscript; Story Director needs a materially different
  data scope -- aggregating every Scene in a Book, which no part of
  this release's data flow does. Scoped as its own future release
  rather than bolted on as an afterthought.
- **True AI-backed semantic depth for Character Guardian and
  Educational Coach.** The PRD's own worked examples (recognizing
  "sword" implies a weapon inconsistent with a lens-wielding
  detective; genuinely assessing whether a passage teaches well) both
  read as if a model understood the sentence. What's shipped instead
  is honest and real -- governed keyword lists and phrase patterns,
  clearly labeled as heuristics in `copilotProfile.ts`'s own
  docstrings -- not deep language understanding. The AI-backed version
  is a real future enhancement, once Living Conversation's backend
  tool-schema work exists to build on.
- **`StoryCompanion.tsx` (v3.9.2's AI panel), left in place,
  unmounted.** Same precedent v3.9.2 set for `SceneCreatorDialog`: the
  superseded component isn't deleted, just no longer wired into
  `LivingStoryCanvas.tsx`.

## Files changed

New:
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/copilotProfile.ts`
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/MarginNotes/MarginNotes.tsx` (+ `.css`)
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/StoryCoPilot/StoryCoPilot.tsx` (+ `.css`)
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/EmotionMeter/EmotionMeter.tsx` (+ `.css`)
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/StoryHealthCard/StoryHealthCard.tsx` (+ `.css`)

Modified:
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/LivingStoryCanvas.tsx` -- new `heroDna` fetch (`getDnaForCharacter`, mirrors `StoryStudio.tsx`'s own pattern), `suggestions` state + apply/edit/ignore handlers, `emotionScores`/`readingGrade`/`storyHealth` memoized computations, a passive-heuristics effect that appends deduped Character Guardian/Educational Coach/Story Coach observations as the manuscript changes, and the writing page now mounts `EmotionMeter` / `StoryHealthCard` / `MarginNotes` / `StoryCoPilot` in place of the old `StoryCompanion` mount.

Unmodified, reused as-is:
- `apps/studio/frontend/src/api/ai.ts` (`generateAiDraft`/`getAiStatus`)
- `apps/studio/frontend/src/api/scenes.ts` (`validateScene`/`publishScene`, `SceneValidationResult`)
- `apps/studio/frontend/src/api/characterDna.ts` (`getDnaForCharacter`)
- `apps/studio/frontend/src/studios/CharacterStudio/characterProfile.ts` (`readHeroMathematicalSignature`)
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/StoryCompanion/StoryCompanion.tsx` (left in place, no longer mounted)

## Verification

- `npx tsc -b --force` (with all `*.tsbuildinfo` cleared first) --
  clean, zero errors, exit code 0.
- `git status --porcelain` confirmed exactly the intended file set
  changed (1 modified, 5 new component directories/files) before
  staging -- no unrelated `knowledge/` content-pipeline output swept
  in.
- Traced every Story Health row and every margin suggestion back to a
  real computed signal or a real backend call -- no fabricated
  critique or invented dialogue anywhere in the new surface.
