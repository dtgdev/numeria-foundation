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

## v4.8.2 -- Fix: "Ask directly" swallowed Enter key

**Bug report:** a user typed a real request into "Ask directly"
("I love the story but i need include dialogue between the bird and
boy make the Educational Flow better as well") and reported that "the
update is not reflected after the revision."

**Investigation.** Every apply path in this system was already
confirmed working as designed: `applySuggestion()`/
`applySuggestedValue()` in `LivingStoryCanvas.tsx` write straight to
local `draft.summary` state the instant a margin suggestion is
applied, and `storyHealth` (Story Health card, including Educational
Flow) is a `useMemo` computed live from `draft.summary` -- no publish
step is required for either to update. So if a suggestion had been
generated and applied, both the manuscript text and the Educational
Flow badge would have changed immediately, in-editor.

The user's own screenshot (`frontend.pdf`) settled it: the automatic
"Story Coach" margin note still read "There's no dialogue yet," and
no second, `ask`-sourced suggestion box was present at all --
meaning no suggestion had ever been generated, let alone applied.

Reading `StoryCoPilot.tsx`'s "Ask directly" box found the actual
defect: the `<TextArea>` had no `onKeyDown` handler. A bare
`<textarea>` does nothing on Enter except insert a newline -- the
request only ever fires from a separate "Ask the Co-Pilot" button
click. Every other free-text box that behaves like a chat input in
this app has the same shape of surface (a prompt + a clearly labeled
button), but "Ask directly" is the one box in `LivingStoryCanvas`
genuinely likely to be mistaken for a chat box, since the user is
typing a conversational request ("I love the story but...") rather
than editing prose. Pressing Enter there -- the natural instinct --
silently did nothing: no request, no suggestion, no error message.

**Fix.** `StoryCoPilot.tsx`'s "Ask directly" `<TextArea>` now submits
on Enter (mirrors `requestSuggestion("Story Co-Pilot", brief, "ask")`,
the same call the button makes) and lets Shift+Enter insert a newline
for anyone drafting a longer, multi-line ask. The placeholder text
now says so explicitly. No other free-text box in this codebase has
this shape (the other `<TextArea>` usages in `DialogueCoPilotPanel`/
`RefineCoPilotPanel`/`OpeningCoPilotPanel` are "Edit First" prose
editors, where Enter inserting a newline is the correct, expected
behavior) -- confirmed by grep before scoping the fix to this one box.

**Declined, with reasons:**
- A toast/banner nudging the user toward the "Apply, Edit First, or
  Ignore" controls after a suggestion lands. Declined because that
  banner already exists (`"Suggestion added to the margin ... Look
  for it under Margin notes"`) and rendered correctly in the
  screenshot's UI copy -- the actual defect was upstream of it (the
  request never fired), not a discoverability gap in that banner.
- Wiring the purpose-built `DialogueCoPilotPanel` (v4.1.0) as the
  default surface for dialogue requests instead of "Ask directly."
  Declined as out of scope for a bug-fix release -- the user reached
  for the general Co-Pilot box, which is a legitimate, supported path
  that simply needed to work correctly, not be replaced.

**Files changed:**
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/StoryCoPilot/StoryCoPilot.tsx`

**Verification:** `npx tsc -b` clean (0 errors); confirmed via grep
that no other live, user-reachable "ask"-style textarea in
`LivingStoryCanvas/components` has the same gap.

## v4.8.3 -- Fix: Voice/Refine Co-Pilot 422 on real manuscript length

**Bug report:** a live screenshot showed "Refine Voice Story" failing
with "Couldn't reach the AI backend to refine this -- try again
shortly," while the backend's own logs told a different story:

```
INFO: "GET /api/ai/status HTTP/1.1" 200 OK
INFO: "POST /api/ai/draft HTTP/1.1" 422 Unprocessable Entity
INFO: "POST /api/ai/draft HTTP/1.1" 422 Unprocessable Entity
INFO: "POST /api/ai/draft HTTP/1.1" 422 Unprocessable Entity
```

The status check succeeded (the backend was reachable and AI was
configured); the draft request itself was rejected as malformed --
the opposite of what the on-screen message claimed.

**Root cause.** `AiDraftRequest.brief` (`app/models/ai.py`) was
`Field(min_length=3, max_length=2000)` -- sized for the short,
single-sentence rewrite instructions every other Co-Pilot sends
(Title/Opening/Dialogue briefs run well under 500 chars; the
manuscript/context those need travels separately, in `partial`).
`VoiceCoPilotPanel`'s "Refine Voice Story" and `RefineCoPilotPanel`
don't follow that pattern: both concatenate the *entire* dictated
transcript or manuscript text straight into `brief`
(`buildVoiceRefineBrief()`'s `` `Transcript to rewrite: ...` ``,
`buildRefineBrief()`'s `` `Text to rewrite: ...` ``). Any transcript
or scene manuscript longer than roughly 1800 characters -- a few
paragraphs -- pushed `brief` over the 2000-char cap and FastAPI
rejected the request outright with a 422, before it ever reached the
AI. This is deterministic: every focus button in the Refine dialog
fails identically for the same overlong transcript, matching the
three back-to-back 422s in the log.

Moving the manuscript text into `partial` instead (the pattern every
other panel uses) was considered and declined: `partial`'s documented
contract is "whatever the person already typed into a *new entity's*
form -- fill the gaps, don't overwrite deliberate choices." A refine/
rewrite task is the opposite instruction ("rewrite this existing
text"), so `brief` -- a natural-language instruction to the assistant
-- is the semantically correct field; it was just sized too small for
this legitimate use.

**Fix.** Raised `AiDraftRequest.brief`'s `max_length` from 2000 to
20000 -- comfortably covers a full picture-book scene or a lengthy
dictated transcript with headroom, while still bounding pathological
input. The AI's *response* is unaffected and unchanged: the tool
schema's `summary` field the model drafts into is still capped at
2000 chars in `ai_assist_service.py`, because that mirrors the real,
separate `SceneDraft.summary` limit (`app/models/creator.py`) the
written entity itself must satisfy -- asking the assistant to
condense a long transcript into a proper Scene summary is exactly the
intended use, not something this release touches.

**Compounding UX bug, fixed alongside:** `VoiceCoPilotPanel.runRefine()`
and `RefineCoPilotPanel.runRefine()` both had a bare `catch {}` that
discarded the real thrown error and always displayed the same
hardcoded "Couldn't reach the AI backend" string -- true only for a
genuine network failure, misleading for everything else (a validation
422, a 500, anything). `StoryCoPilot.tsx`'s `requestSuggestion()`
already does this correctly (`caughtError instanceof Error ?
caughtError.message : ...`); both panels now match that pattern, so a
future validation error (or any other real backend error) surfaces
its actual message instead of a guess.

**Files changed:**
- `apps/studio/backend/app/models/ai.py`
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/VoiceCoPilotPanel/VoiceCoPilotPanel.tsx`
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/RefineCoPilotPanel/RefineCoPilotPanel.tsx`

**Verification:** `ast.parse` clean on `ai.py`; `npx tsc -b` clean (0
errors); confirmed via grep that the tool-schema `maxLength: 2000` on
the AI's output `summary` field is a distinct, correct constraint
(mirrors `SceneDraft.summary`'s real limit) and was left untouched;
confirmed no other live Co-Pilot panel embeds unbounded manuscript
text into `brief` (Title/Opening/Dialogue/StoryCoPilot's "Ask
directly" all pass only short instructions).


## v4.8.4 -- Fix: "[object Object]" on Validate Chapter (and every
other Studio API error)

**Bug report:** a live screenshot of "Validate Chapter" showed a red
error box reading "Something went wrong / [object Object]", while the
backend logs showed a clean `POST /api/creator/scenes/validate` 422 --
the backend had a real, specific reason for the rejection; the
frontend just couldn't display it.

**Root cause and fix:** this bug wasn't Story Co-Pilot-specific -- it
lived in `apps/studio/frontend/src/api/scenes.ts`'s fetch wrapper (one
of 27 near-identical, independently duplicated wrappers across
`api/*.ts`), which passed FastAPI's array-shaped validation `detail`
straight into `new Error()`. Full root cause, the new shared
`httpError.ts` fix, and the 25-file sweep that applies it everywhere
this pattern existed are documented in
`docs/architecture/API_CLIENT_ERROR_HANDLING.md`, since the fix spans
every Studio's API client, not just this one.

With this fixed, the real validation message "Validate Chapter" was
hiding is now visible -- see that message for whatever follow-up fix
Bug 3 itself still needs.


## v4.8.5 -- Fix: real root cause of "Validate Chapter" 422 (SceneDraft.summary too small)

**Bug report:** the same "Validate Chapter" flow from v4.8.4 -- a
story with a full Emotion Meter and Story Health panel, "Educational
Flow: Good" -- 422'd on `POST /api/creator/scenes/validate`. v4.8.4
fixed the display bug that hid *why*; this release fixes the *why*
itself.

**Root cause.** `SceneDraft.summary` (`app/models/creator.py`) was
`Field(min_length=10, max_length=2000)` -- sized for the scene
summaries already published in `knowledge/scenes/` (the longest on
record: 794 characters). It was never sized for an in-progress Story
Co-Pilot manuscript: a real chapter with dialogue between characters,
built up over several rounds of "Ask directly" requests and a Voice
Refine pass (the exact prior bugs in this same session), can run well
past 2000 characters. Worse, `LivingStoryCanvas.tsx`'s own
`getFieldErrors()` had no upper bound at all -- only a `< 10` minimum
-- so "Validate Chapter" was never disabled or warned against before
submit; the only signal was the 422 itself.

Confirmed by grep this cap is a Studio-only authoring guardrail: no
compiler stage or `packages/canonical-model` schema enforces any
length limit on `Scene.summary` once an entity is actually published,
so raising it has no blast radius beyond this one form -- the same
conclusion already reached for `AiDraftRequest.brief` in v4.8.3.

**Fix.** Raised `SceneDraft.summary`'s `max_length` from 2000 to
20000, matching `AiDraftRequest.brief`'s v4.8.3 precedent exactly.
Also added the missing client-side upper-bound check to both
`getFieldErrors()` implementations that build a `SceneDraft`
(`LivingStoryCanvas.tsx` and the separate `SceneCreatorDialog.tsx`,
which duplicates the same validation shape) -- an author now sees a
plain-language "too long, trim it down" message inline while writing,
instead of only after a failed submit.

**Files changed:**
- `apps/studio/backend/app/models/creator.py`
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/LivingStoryCanvas.tsx`
- `apps/studio/frontend/src/components/creator/SceneCreatorDialog/SceneCreatorDialog.tsx`

**Verification:** `ast.parse` clean on `creator.py`; `npx tsc -b`
clean (0 errors); confirmed via grep no compiler stage or
canonical-model schema enforces a `Scene.summary` length limit;
confirmed the two `getFieldErrors()` copies are the only two
`validateScene`/`publishScene` call sites in the frontend.
