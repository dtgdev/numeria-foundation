# Contextual Story Co-Pilot (v4.0.1)

## Vision

v4.0.0 gave Story Co-Pilot a place to live -- the margin. This release gives it a
second, more specific home: right beside the creative decision the writer is
already making. The PRD's own design principle is the whole scope: "Creative
help should appear beside the creative decision -- not pull the writer away
from the story." The chapter-title field is the first (and, per Task 10, the
*only*) field this release wires up, built as a reusable pattern the next five
field types (opening paragraph, dialogue, scene ending, learning goal,
location) can adopt later without rebuilding the mechanics.

## The reusable pattern, built first

`FieldCoPilot.tsx` is the generic half of Task 10: a small "✨ Suggest..."
trigger that fades to near-invisible until the field is focused, hovered, or
empty (Task 1's own visibility rule), and expands into a compact
`role="dialog"` panel anchored beside the field -- never a full-screen modal
(Task 2). It owns everything a future field-level Co-Pilot would also need:
Escape-to-close, blur-to-close, focus management (auto-focus into the panel on
open, return focus to the trigger on close), an `aria-live="polite"`
announcer for new results, and a `prefers-reduced-motion` override that drops
the panel's entrance animation. `TitleCoPilotPanel.tsx` is the only concrete
thing that renders inside it this release -- Task 10 explicitly scopes future
field types out.

## Story-aware, not re-asked

`titleContext` (`LivingStoryCanvas.tsx`) assembles every field Task 3 names --
hero name/title/domain/symbol, signature quote and artifact, current Book and
chapter number, learning goal, manuscript text, participants and
relationships, location, target reader age, and every existing Book/Scene
title -- entirely from context this Canvas (or its v4.0.0/v3.9.x
predecessors) already resolves elsewhere. The only two genuinely new lookups
are `existingBookTitles`/`existingSceneTitles` (Task 8's conflict list) and
`participantNames` (resolving `normalizedDraft.participants` IDs against the
same `entitiesById` map the Story Continuity Panel's relationship names
already use). The writer never re-enters any of it.

## Six categories, two honest sources

`titleCoPilot.ts`'s `generateCanonTitleIdeas()` is a deterministic template
generator covering Task 4's six categories (character-led, adventure-led,
math-approachable, mystery-led, poetic/emotional, younger-reader) -- and
doubles as Task 9's fallback, since the same six patterns are what the PRD's
own worked fallback examples describe. When the AI provider is configured,
exactly one real `generateAiDraft()` call (unmodified, the same backend
`StoryCoPilot.tsx` already uses) replaces the "poetic" slot with a genuinely
AI-generated idea; the other five stay Canon-based regardless. This means the
six-category experience never depends on a fabricated "six AI ideas per
click" the existing backend can't actually produce from one call, and every
Canon-based idea is labeled exactly `"Canon-based suggestion"` -- never
presented as AI-generated, per Task 9.

## One apply codepath, not two

Task 6 is explicit: title suggestions must use the *existing* `MarginSuggestion`
/ `MarginNotes` architecture, not a second one. `MarginSuggestion` gained a
`field?: "name" | "summary"` (default `"summary"`, so every v4.0.0 source is
unaffected) and a `meta?` object (origin, hero, tone, target age, reason,
original/suggested value, conflict). `buildTitleSuggestion()` in
`titleCoPilot.ts` is the single function through which any generated idea
becomes a real `MarginSuggestion`. `LivingStoryCanvas.tsx`'s own
`applySuggestion()` -- the function `MarginNotes`' Apply button already calls
-- is what "Use Title" and "Edit First" in the anchored panel call too, just
without first requiring the idea to sit in the visible Margin Notes list.
"Save for Later" pushes the same suggestion into `suggestions`, where it shows
up in Margin Notes with its own real Apply / Edit First / Ignore controls, so
review continues through infrastructure that already exists.

## Preview before apply, with undo

Selecting an idea opens a Current/Preview comparison (Task 5) with the PRD's
four actions -- Use Title, Edit First, Save for Later, Ignore -- before
anything touches `draft.name`. Applying a title records the prior value in a
single `previousTitle` state; an "Undo title change" link appears beside the
field until the writer either uses it or edits the title by hand (which clears
the undo state, since a manual edit supersedes whatever the Co-Pilot last
applied).

## Duplicate and conflict protection

`titleConflict()` computes real Jaccard word-overlap similarity against every
existing Book/Scene title. Exact duplicates are filtered out of the idea list
entirely before it's ever shown (Task 8: "do not present exact duplicates").
Near-duplicates stay visible with a warning badge reading exactly "Similar to
an existing Book title" and are never silently applied -- every action still
requires an explicit click. The same filtering also excludes titles already
saved this session and titles the writer has ignored, so an ignored idea
doesn't immediately resurface on Refresh Ideas.

## Explaining the suggestion

Every idea carries a real `reason` string, always visible beneath it and
again in the preview ("Why this fits"). Canon-based reasons name the specific
Character DNA field or Book field they came from ("Uses Vector's canonical
artifact... from Character DNA"); the one AI-generated idea is labeled
explicitly as "a creative interpretation, not a Canon-derived fact" --
Task 7's own distinction between Canon-derived and AI-generated reasoning.

## Declined, with reasons

- **A separate age-lens selector inside the panel.** The PRD's mockup only
  shows Tone chips, and "target reader age" is already real Canon data (the
  current Book's `target_age.min`/`max`, resolved via the same
  `readStorybookCoverMeta()` v3.9.0 already built). Adding a second selector
  that could disagree with the Book's own real target age would violate
  Task 3's closing line ("the writer should not need to re-enter this
  context") more than it would help -- the resolved `targetAgeLabel` flows
  into both the AI brief and every idea's `reason`/`meta.targetAge` instead.
- **A full undo/redo history for titles.** Task 5 only asks that "applying a
  title must support undo" -- singular. A full stack would be new state
  machinery this PRD doesn't ask for; a single `previousTitle` slot, cleared
  on the next manual edit, satisfies the literal requirement.
- **Six real AI-generated ideas per click.** `ai_assist_service.py`'s
  `generate_draft()` returns one entity draft per call. Presenting six
  "AI-generated" ideas from one call, or firing six separate AI calls per
  "Suggest Titles" click, would either fabricate provenance or turn a single
  UI action into six real backend calls the PRD never asked for. One real AI
  idea, five honest Canon ideas, is the version that doesn't lie about its
  own origin.
- **The other five field types from Task 10's own list** (Opening paragraph,
  Dialogue, Scene ending, Learning goal, Location, Summary). Task 10 states
  outright: "The release only requires the title experience to be complete.
  Do not implement all future field types in this release." `FieldCoPilot.tsx`
  is built generically enough that each of those is a new `renderPanel`
  content component away, not a rebuild of the trigger/anchor/focus/keyboard
  mechanics.

## Files changed

New:
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/titleCoPilot.ts`
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/FieldCoPilot/FieldCoPilot.tsx` (+ `.css`)
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/TitleCoPilotPanel/TitleCoPilotPanel.tsx` (+ `.css`)

Modified:
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/copilotProfile.ts` -- `SuggestionSource` gains `"title"`; `MarginSuggestion` gains `field?` and `meta?`, both optional and backward compatible with every v4.0.0 source.
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/MarginNotes/MarginNotes.tsx` -- `SOURCE_LABEL` gains `title: "Title Co-Pilot"`.
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/LivingStoryCanvas.tsx` -- `heroSignature`/`signatureQuote` captured once and reused; `titleContext`/`savedTitleValues` memos; `applySuggestedSummary` generalized into `applySuggestedValue(id, value, field)` + a shared `applySuggestion()` helper both `MarginNotes` and the Title Co-Pilot's fast paths call; `previousTitle` undo state; title-field focus/hover state; `<FieldCoPilot>` + `<TitleCoPilotPanel>` mounted beside the chapter-title `<TextInput>`.
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/LivingStoryCanvas.css` -- title row header/label/undo-link styling.

Unmodified, reused as-is:
- `apps/studio/frontend/src/api/ai.ts` (`generateAiDraft`/`getAiStatus`)
- `apps/studio/frontend/src/studios/StoryStudio/storyProfile.ts` (`readStorybookCoverMeta` for `targetAgeLabel`)
- `apps/studio/frontend/src/studios/CharacterStudio/characterProfile.ts` (`readHeroMathematicalSignature`)
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/MarginNotes/MarginNotes.tsx`'s own Apply/Edit First/Ignore controls (Task 6's whole point)

## Verification

- `npx tsc -b --force` (all `*.tsbuildinfo` cleared first) -- clean, zero
  errors, exit code 0.
- `git status --porcelain` confirmed exactly the intended file set changed
  before staging -- unrelated `knowledge/`/`relationships/` content-pipeline
  output from other background processes excluded, consistent with this
  project's standing "never `git add -A`" discipline.
- Traced every title idea's `reason` back to a real Canon field or a real
  `generateAiDraft()` call; confirmed the Canon-based badge text is exactly
  `"Canon-based suggestion"` and the conflict badge text is exactly
  `"Similar to an existing Book title"`, matching the PRD's own acceptance
  phrasing.

---

# Contextual Opening Co-Pilot (v4.0.2)

## Vision

v4.0.1 proved the field-level Co-Pilot pattern on a single-line field (chapter
title). This release is the pattern's second, harder use: the manuscript
itself -- a multi-paragraph field where the whole point is to help the writer
begin, not to hand them finished prose. The PRD's own design principle draws
the line precisely: "The Co-Pilot should help the writer cross the blank
page -- not take the pen away."

## The reusable pattern, reused

`FieldCoPilot.tsx` needed zero changes. `OpeningCoPilotPanel.tsx` mounts
through the exact same `renderPanel` render-prop `TitleCoPilotPanel.tsx` used
in v4.0.1 -- same trigger visibility mechanics, same `role="dialog"` anchor,
same Escape/blur/focus-return/reduced-motion/`aria-live` behavior. Task 10's
bet -- that the mechanics would be a one-time build -- paid off: the only new
code this release is the opening-specific content and the manuscript-specific
wiring in `LivingStoryCanvas.tsx`.

## One tone vocabulary, not two

`openingCoPilot.ts` reuses `titleCoPilot.ts`'s own `TITLE_TONES`/`TitleTone`
(aliased `OPENING_TONES`/`OpeningTone`) rather than inventing a second tone
list -- Adventurous, Mysterious, Poetic, Playful, Younger Readers, and
Cinematic mean the same thing whether the writer is naming a chapter or
opening one. Each tone also carries a small governed word-choice vocabulary
(`TONE_VOCAB`) folded directly into the canon templates, so tone visibly
changes the generated language (Task 3), not just a label above it.

## Six categories, two honest sources -- again

`generateCanonOpeningIdeas()` mirrors `titleCoPilot.ts`'s own reconciliation:
Task 8 names five fallback template patterns (action, mystery, dialogue,
setting, mathematical-discovery); Task 3 requires six categories. The fifth
PRD pattern becomes five of the six generators, and one more (character-led:
"had a way of noticing what everyone else missed") completes the set. When
the AI provider is configured, one real `generateAiDraft()` call replaces the
"math-discovery-led" slot -- chosen deliberately, since weaving a real
mathematical theme into prose "without sounding instructional" (Task 7's own
worked example) is the one category a template is most likely to sound
lecture-y attempting. The other five stay Canon-based regardless, each
labeled exactly "Canon-based suggestion."

## Story-aware, including continuity

`openingContext` carries everything Task 4 lists, sharing `participantNames`
(now its own standalone `useMemo`) with `titleContext` rather than computing
it twice. Two fields are genuinely new: `chapterTitle`/`chapterNumber` (the
chapter this opening belongs to) and `priorSceneSummary` -- resolved by a new
`getPriorSceneSummary()` helper that finds the most recently authored Scene
in the same Book. Scene entities have no explicit chapter-order field, so
this sorts by entity `id` string ordering as an honest stand-in for authored
order, the same convention this project's `countScenesInBook()` and related
helpers already use elsewhere. Both continuity fields are folded into the AI
brief text itself rather than the `partial` payload, the same trick
`titleCoPilot.ts` used to avoid the backend echoing an already-filled field
back as its own "suggestion."

## Five actions, not four

The preview panel adds "Insert Below" to the title panel's four actions (Use,
Edit First, Save for Later, Ignore) -- Task 5's own requirement, since an
opening can be added beneath existing text without deleting anything, which
never applied to a single-line title. `composeInsertBelow()` is a pure
function: appends with a blank-line separator when the manuscript already has
content, or is the manuscript when it doesn't.

## Undo, generalized

`applySuggestedValue()`'s summary-targeting branch now records
`previousManuscript` before writing, regardless of which source triggered the
apply. This is a deliberate generalization, not a workaround: every
pre-existing v4.0.0 suggestion source (Story Coach, Age Lens, Character
Guardian) already funnels through this same function with `field` defaulting
to `"summary"`, so Task 5's "all applied actions must support undo" is
satisfiable for openings only by extending the shared codepath -- a strictly
additive change that adds an Undo affordance nothing had before, and changes
nothing about what gets applied.

## Blank-page guidance, not auto-generation

When the manuscript is empty or near-empty (`isManuscriptNearEmpty()`, a
word-count-≤-6 heuristic covering both "empty" and "only a few words" from
Task 1/9), a quiet invitation line appears beneath the editor: "A blank page
is waiting. Begin in your own words, or ask Co-Pilot for a few opening
ideas." Nothing generates automatically -- Task 9 is explicit that the writer
must initiate, and no suggestion call fires on page load or on this state
alone.

## Declined, with reasons

- **A separate age-lens selector.** Same reasoning as v4.0.1's title panel:
  the real Book `target_age` already resolves into `targetAgeLabel`, so a
  second selector risks disagreeing with the story's own authored data.
- **Duplicate/conflict detection for openings.** Title Co-Pilot's Task 8
  explicitly asked for Jaccard-similarity conflict badges against existing
  titles; the opening PRD's own Task 8 asks only for the deterministic
  fallback template set, with no mention of comparing an opening against
  prior openings. Building conflict detection anyway would be inventing a
  requirement this PRD doesn't state, so `OpeningIdea` has no `conflict`
  field and the panel shows no such badge.
- **The undo-generalization side effect on pre-existing v4.0.0 sources.**
  Documented above, not hidden: Story Coach/Age Lens/Character Guardian
  applies now also get an Undo link where none existed before. This is a
  strictly additive, non-breaking byproduct of reusing the one apply
  codepath Task 6 requires, not a scope expansion of this release's actual
  feature.
- **The remaining Task 10 future field types** (Dialogue → Refine Voice,
  Scene ending → Suggest Endings, Learning goal → Clarify Goal, Setting →
  Suggest Settings, Summary → Refine Summary). Two of six candidate fields
  are now built (title, opening); the other four remain future work per
  Task 10's own scoping.

## Files changed

New:
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/openingCoPilot.ts`
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/OpeningCoPilotPanel/OpeningCoPilotPanel.tsx` (+ `.css`)

Modified:
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/copilotProfile.ts` -- `SuggestionSource` gains `"opening"`; `MarginSuggestionMeta` gains `category?`.
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/MarginNotes/MarginNotes.tsx` -- `SOURCE_LABEL` gains `opening: "Opening Co-Pilot"`.
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/LivingStoryCanvas.tsx` -- `getPriorSceneSummary()` helper; `participantNames` extracted into its own memo shared by both title and opening contexts; `openingContext`/`priorSceneSummary` memos; `updateField()` and `applySuggestedValue()` generalized for manuscript undo; `applyOpeningSuggestionNow`/`applyOpeningSuggestionEditedNow`/`insertOpeningBelowNow`/`undoManuscriptChange`; manuscript field wrapped with header, `<FieldCoPilot>` + `<OpeningCoPilotPanel>`, blank-page invitation, and undo button.
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/LivingStoryCanvas.css` -- manuscript row header/label/blank-invitation/undo-link styling, mirroring the title row's own pattern.

Unmodified, reused as-is:
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/FieldCoPilot/FieldCoPilot.tsx` (+ `.css`)
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/titleCoPilot.ts` (`TITLE_TONES`/`TitleTone`, reused directly)
- `apps/studio/frontend/src/api/ai.ts` (`generateAiDraft`/`getAiStatus`)

## Verification

- `npx tsc -b --force` (all `*.tsbuildinfo` cleared first) -- clean, zero
  errors, exit code 0.
- `git status --porcelain` confirmed exactly the intended file set changed
  before staging.
- Traced every opening idea's `reason` back to a real Canon field or a real
  `generateAiDraft()` call; confirmed the Canon-based badge text is exactly
  `"Canon-based suggestion"`, matching the PRD's own acceptance phrasing.
- Confirmed "Insert Below" composes rather than overwrites (`composeInsertBelow`
  is pure and covered by its blank-vs-non-blank branch), and that the title
  Co-Pilot's own behavior (Acceptance Criterion 11) is untouched by this
  release's changes.

---

# v4.0.3 -- Distinguish "unreachable" from "unconfigured" in AI status

## Problem

Both Co-Pilot panels showed the identical "AI suggestions are unavailable.
Showing Canon-based [ideas] instead." message whether the backend had
genuinely responded with `configured: false` (no `ANTHROPIC_API_KEY` set) or
the request never reached the backend at all (server not running, network
error). A developer looking at the UI alone couldn't tell which case they
were in.

## Fix

`getAiStatus()` (`apps/studio/frontend/src/api/ai.ts`) now catches its own
fetch failures internally and resolves (never rejects) with a status object
carrying a new `reachable: boolean` field -- `true` when the backend actually
answered (regardless of `configured`), `false` only when the request itself
couldn't complete. `TitleCoPilotPanel.tsx` and `OpeningCoPilotPanel.tsx` both
render a distinct message when `!reachable`: "Can't reach the AI backend."
(tone `warning`) versus the existing "AI suggestions are unavailable." (tone
`info`) when the backend responded but no key is configured. `StoryCompanion.tsx`
and `StoryCoPilot.tsx` (pre-existing v3.9.x/v4.0.0 consumers of the same
`getAiStatus()`) needed no changes -- their own catch blocks already set a
distinct "Could not reach..." detail string and remain functionally
equivalent, now simply less likely to fire since `getAiStatus()` no longer
throws for network failures.

## Verification

`npx tsc -b --force` -- clean, zero errors.

---

# v4.1.0 -- Dialogue Co-Pilot

## Scope

The full PRD asked for 11 capabilities (Improve Dialogue, Stay In Character,
Dialogue Tone, Reader Age Adaptation, Educational Coach, Character Guardian,
Relationship Awareness, Emotional Flow, Conversation Health, Mathematical
Accuracy, Cultural Sensitivity), a Living Conversation Preview, and its own
"Future Expansion" list. This release ships a Core scoped around the same
discipline as v4.0.1 (Title Co-Pilot) and v4.0.2 (Opening Co-Pilot): a third
concrete use of the `FieldCoPilot` trigger+panel pattern, grounded entirely
in real Character DNA/Voice Canon data, reusing the existing `MarginSuggestion`
suggestion system with no parallel mechanism.

## Selection detection, not a real parser

Dialogue Co-Pilot needs to know *which* substring of the manuscript is
"dialogue" before it can suggest anything. Two honest paths, both in
`dialogueCoPilot.ts`:

- **Explicit selection.** If the writer highlights text in the manuscript
  `<TextArea>`, `selectionStart !== selectionEnd` and that exact range is
  used verbatim.
- **Cursor-inside-quotes.** `findDialogueSpan(text, cursorIndex)` scans
  backward and forward from the cursor for the nearest quote-character pair
  on the *same line*, bailing out (`null`) the moment it crosses a newline
  or fails to find a matching close. This is deliberately not a real
  dialogue parser -- multi-paragraph quotes, nested quotes, and
  apostrophes-as-quotes are all out of scope, and the function admits
  defeat (returns `null`, no trigger appears) rather than guessing.

`updateDialogueSelection()` in `LivingStoryCanvas.tsx` runs on the
manuscript's `onSelect`/`onMouseUp`/`onKeyUp` and drives both detection paths.
A manual edit to the manuscript field (`updateField("summary", ...)`) clears
`dialogueSelection` immediately, since any previously-detected `[start, end)`
indices no longer point at the same text once the surrounding content shifts.

## A third apply mechanism: `rangeReplace`

Title and Opening Co-Pilot both apply by replacing the *entire* field
(`proposedSummary`). Character Guardian applies by regex find/replace
anywhere in the text (`wordSwap`). Dialogue needs a third shape: replace one
specific substring at known indices, leaving everything else untouched.
`MarginSuggestion` gains `rangeReplace?: { start, end, replacement }`, and
`applySuggestion()` checks it first (before `proposedSummary`/`wordSwap`),
dispatching to the pure `composeRangeReplace(manuscript, start, end,
replacement)` helper. `applyDialogueSuggestionNow()` reuses `applySuggestion()`
directly; `applyDialogueSuggestionEditedNow()` is its own function rather
than reusing `applySuggestedValue()`'s whole-field convention, because an
edited line still has to land at the *original* `[start, end)` range -- only
the replacement text changes, not the target.

## Grounded in real Canon, not invented judgment

Every one of the 8 rewrite directions (`natural`, `emotional`, `simpler`,
`dramatic`, `humorous`, `mysterious`, `educational`, `inspirational` -- Task
1's own list) is templated from a real Character DNA/Voice Canon field:
`voiceSignatureLine` for natural fallback, `signatureArtifact` for dramatic,
`catchphrases` for humorous fallback, `mathematicalTopic`/`learningGoalLabel`
for educational, `signatureQuote` for inspirational fallback. Only the
`natural` direction has an AI slot (`buildAiDialogueIdea`), mirroring title's
"poetic" and opening's "math-discovery-led" precedent of reserving the AI
call for the direction hardest to template honestly. Each `DialogueIdea`
carries a `reason` string naming the real field it came from -- nothing
claims a judgment the code didn't actually make.

Dialogue gets its own 12-tone vocabulary (`DIALOGUE_TONES`: Curious,
Friendly, Funny, Serious, Mysterious, Adventurous, Emotional, Inspiring,
Teacher, Mentor, Detective, Scientific) rather than reusing
`TITLE_TONES`/`OPENING_TONES` -- a deliberate divergence from the opening
release's "reuse title's tones" precedent, justified because this PRD's own
Task 3 spells out a distinct, larger conversational-register list.

## Relationship Awareness (Task 7), from real Scene participants

`dialogueAddresseeOptions` is built from the Scene's own `participants` list
(excluding the hero) plus `getCharacterBonds()` for each one's real
`dynamic` string -- never an invented relationship label. Selecting an
addressee threads `addresseeName`/`addresseeDynamic` into every generated
idea via `addressPhrase()`, which only ever produces `" Name, dynamic--"`,
`" Name--"`, or nothing -- it does not synthesize a relationship the Canon
doesn't already record.

## Character Guardian and Educational Coach, reused directly

Both existing v4.0.0 heuristics (`checkCharacterGuardian`,
`checkEducationalCoach`) are generic over any text string, not
manuscript-specific, so PRD Tasks 5/6 are satisfied by calling them directly
against `context.selectedDialogue` inside `DialogueCoPilotPanel.tsx` and
surfacing the result as a `StatusMessage` banner -- no new
personality-judging logic was written for this release.

## Declined, with reasons

- **Living Conversation Preview.** The PRD's own mockup shows a full
  speaker-by-speaker conversation sequence with per-line attribution; the
  Canon has no structured per-line speaker data to render that honestly (a
  Scene's `summary` is prose, not a transcript). Declined rather than faked.
- **Emotional Flow and Conversation Health.** Both ask for an assessment of
  the *arc* of a conversation (tension rising/falling, "3 questions in a
  row"), which requires the same structured per-line speaker data Living
  Conversation Preview needs and the Canon doesn't have. Declined together.
- **Cultural Sensitivity.** Requires locale/cultural-context Canon data that
  does not exist in this project's Canon model. Declined rather than
  building a heuristic with no real data behind it.
- **Full Mathematical Accuracy grading.** Beyond the honest heuristic subset
  already reused from Educational Coach (Task 6), grading whether a
  character's line states a mathematical fact *correctly* would require a
  math-fact-checking system this project doesn't have. Declined.
- **Multi-language/dialect support, voice playback, screenplay export,
  animation timing hooks, teacher/parent modes, "LinguaAtlas."** All are the
  PRD's own explicitly named "Future Expansion" items. Declined as
  out-of-scope for this Core Release, consistent with how prior Story
  Co-Pilot releases have treated their own PRDs' Future Expansion lists.
- **A distinct "Compare" action.** The preview screen (Current line vs.
  Preview, with "Why this fits") already shows both versions side by side,
  satisfying the comparison need without a fifth action button.

## Files changed

New:
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/dialogueCoPilot.ts`
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/DialogueCoPilotPanel/DialogueCoPilotPanel.tsx` (+ `.css`)

Modified:
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/copilotProfile.ts` -- `SuggestionSource` gains `"dialogue"`; `MarginSuggestionMeta` gains `direction?`/`addressee?`; `MarginSuggestion` gains `rangeReplace?: { start, end, replacement }`.
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/MarginNotes/MarginNotes.tsx` -- `SOURCE_LABEL` gains `dialogue: "Dialogue Co-Pilot"`.
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/LivingStoryCanvas.tsx` -- `manuscriptRef`/`dialogueSelection`/`dialogueAddresseeId`/`dialogueCoPilotLiveMessage` state; `dialogueAddresseeOptions`/`dialogueAddressee`/`heroVoiceProfile`/`heroCatchphrases`/`dialogueContext` memos; `updateDialogueSelection()`; `applySuggestion()`'s new `rangeReplace` dispatch branch (checked first); `applyDialogueSuggestionNow`/`applyDialogueSuggestionEditedNow`; `updateField()` clears `dialogueSelection` on manual summary edits; manuscript `<TextArea>` wired with `ref` + `onSelect`/`onMouseUp`/`onKeyUp`; third `<FieldCoPilot>` trigger mounted in the manuscript row header.

Unmodified, reused as-is:
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/FieldCoPilot/FieldCoPilot.tsx` (+ `.css`)
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/copilotProfile.ts`'s `checkCharacterGuardian`/`checkEducationalCoach`
- `apps/studio/frontend/src/api/ai.ts` (`generateAiDraft`/`getAiStatus`, including v4.0.3's `reachable` field)
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/LivingStoryCanvas.css` -- the existing `.living-story-canvas-manuscript-row-header` flex layout accommodates a third trigger with no new rules needed.

## Verification

- `npx tsc -b --force` (all `*.tsbuildinfo` cleared first) -- clean, zero
  errors, exit code 0.
- Traced every dialogue idea's `reason` back to a real Canon field; confirmed
  `addressPhrase()` never fabricates a relationship not present in
  `getCharacterBonds()`.
- Confirmed `findDialogueSpan()` returns `null` (no trigger) rather than a
  guess when a line crosses a newline or has no matching quote pair.
- Confirmed the edited-fast-path (`applyDialogueSuggestionEditedNow`) still
  targets the original `[start, end)` range rather than replacing the whole
  manuscript.

---

# v4.1.1 -- Visible close button on Co-Pilot panels

## Problem

`FieldCoPilot`'s panel could only be closed by pressing Escape or clicking
outside it (blur-to-outside). Neither is discoverable -- a mouse user
opening a Co-Pilot panel with no reason to guess at a keyboard shortcut had
no visible way to dismiss it, and reported being "stuck" with the panel
open and covering the manuscript.

## Fix

`FieldCoPilot.tsx` now renders a small sticky header inside the panel --
the panel's own `panelAriaLabel` ("Title Co-Pilot" / "Opening Co-Pilot" /
"Dialogue Co-Pilot") on the left, a `×` close button on the right -- above
`renderPanel()`'s content. The button calls the same `close()` the
Escape-key handler and outside-click handler already used, so all three
dismissal paths stay in sync. Because this lives in the shared
`FieldCoPilot` wrapper rather than any individual panel, all three current
consumers (Title, Opening, Dialogue) get the fix at once, and any future
field-level Co-Pilot built on this pattern gets it automatically too.

## Verification

`npx tsc -b --force` -- clean, zero errors.

---

# v4.2.0 -- Symbol grounding + Refine Co-Pilot

## Problem

Three pieces of user feedback on the Living Story Canvas: (1) it was hard to
tell what mathematical symbol/topic a story was meant to be about --
`heroSignature.mathematicalSymbol` was already resolved for Title/Opening/
Dialogue Co-Pilot's own use, but never shown to the writer directly; (2)
there was no way to ask Co-Pilot to improve manuscript text that had
already been written -- Title/Opening/Dialogue Co-Pilot all *generate* new
content, none of them *revise* existing prose; (3) the AI-generated
suggestion in Title/Opening/Dialogue Co-Pilot wasn't guaranteed to mention
the hero's real mathematical symbol at all -- only the deterministic
Canon-based templates were.

## Fix 1: surface the symbol

`StoryContinuityPanel` gains a "Mathematical Symbol" row (from the same
`heroSignature.mathematicalSymbol` Title/Opening/Dialogue Co-Pilot already
resolve), and "Current Hero" now falls back to "No hero selected yet"
instead of rendering blank.

## Fix 2: ground the AI call, not just the Canon templates

`buildTitleBrief()`, `buildOpeningBrief()`, and `buildDialogueBrief()` each
gain an explicit `Hero's mathematical symbol: X -- weave this in
naturally.` line when the hero has one. Previously only the deterministic
Canon-based idea generators referenced `mathematicalSymbol` directly; the
one AI-generated idea per panel had no such guarantee.

## Fix 3: Refine Co-Pilot -- a fourth field-level Co-Pilot, deliberately shaped differently

`refineCoPilot.ts` + `RefineCoPilotPanel` are the fourth concrete use of the
`FieldCoPilot` pattern, but the first with no deterministic Canon-based
fallback. Title/Opening/Dialogue Co-Pilot can all honestly template a
brand-new idea from scratch (a title, an opening line, a dialogue rewrite)
by substituting real Canon fields into a fixed pattern. Refine can't:
there is no honest, non-fabricating way to template "improve this specific
paragraph the author already wrote" without an actual language model doing
real revision. Rather than build a fake "Canon-based" rewrite that would
just reorder the author's own words, Refine is AI-only and says so plainly
-- when the AI backend isn't configured or reachable, the panel shows the
same `reachable`-aware status message the others use, but offers no chips
to press instead of a hollow fallback.

Five focuses (Improve Clarity, Add Vivid Imagery, Tighten & Trim,
Age-Appropriate Tone, Ground in the Symbol) each carry an explicit
instruction to preserve every plot event and character action -- Refine
changes prose quality along one named axis, never what happens in the
scene. "Ground in the Symbol" is the direct, opt-in answer to "AI
suggestions should be grounded to the symbol of the character": it asks
the rewrite to foreground the hero's real governed symbol wherever it fits
naturally, without forcing it into text where it wouldn't belong.

The apply path reuses the *existing* `proposedSummary`/`field: "summary"`
mechanism Title/Opening already established -- no new apply mechanism, no
new undo plumbing, no new margin-note rendering. `applyRefineSuggestionNow`/
`applyRefineSuggestionEditedNow` are trivial wrappers around
`applySuggestion()`/`applySuggestedValue()`, identical in shape to Title's
own pair.

The fourth trigger's visibility rule is the mirror image of Opening's:
`(focused || hovered) && !isManuscriptNearEmpty(draft.summary)` -- Refine
only makes sense once there's something written to refine.

## Declined, with reasons

- **A Canon-based fallback for Refine.** Explained above -- doing so would
  mean inventing prose changes with no real signal behind them, which this
  project's honesty discipline doesn't support.
- **Refine acting on a text selection rather than the whole manuscript.**
  Dialogue Co-Pilot already covers the "refine one selected span" case;
  Refine's own value is in revising the whole piece at once for a
  consistent focus (e.g. "Tighten & Trim" reads the whole manuscript to
  judge what's repetitive).

## Files changed

New:
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/refineCoPilot.ts`
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/RefineCoPilotPanel/RefineCoPilotPanel.tsx` (+ `.css`)

Modified:
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/StoryContinuityPanel/StoryContinuityPanel.tsx` -- new `mathematicalSymbol` prop/row; "Current Hero" fallback text.
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/TitleCoPilotPanel/TitleCoPilotPanel.tsx`, `OpeningCoPilotPanel/OpeningCoPilotPanel.tsx`, `DialogueCoPilotPanel/DialogueCoPilotPanel.tsx` -- brief-builders each gain an explicit `mathematicalSymbol` line.
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/copilotProfile.ts` -- `SuggestionSource` gains `"refine"`.
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/MarginNotes/MarginNotes.tsx` -- `SOURCE_LABEL` gains `refine: "Refine Co-Pilot"`.
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/LivingStoryCanvas.tsx` -- `refineCoPilotLiveMessage` state; `refineContext` memo; `applyRefineSuggestionNow`/`applyRefineSuggestionEditedNow`; fourth `<FieldCoPilot>` trigger mounted in the manuscript row header; `StoryContinuityPanel` call site passes `mathematicalSymbol`.
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/LivingStoryCanvas.css` -- manuscript row header gains `flex-wrap` now that it holds up to four items.

## Verification

- `npx tsc -b --force` (all `*.tsbuildinfo` cleared first) -- clean, zero errors.
- Confirmed every brief-builder's new line is conditional on a real, non-empty `mathematicalSymbol` -- no placeholder text is ever sent to the AI backend.
- Confirmed Refine's focus instructions all explicitly state "keep every plot event" -- traced this into the actual brief text sent via `generateAiDraft()`.
- Confirmed the Refine trigger's visibility rule requires real manuscript content (`!isManuscriptNearEmpty`), so it never appears over a blank page where Opening Co-Pilot is the right tool instead.

## v4.3.0 -- "Mathematical Story Grounding"

The user's screenshot showed the exact bug their PRD names: opening Story
Forge from StoryStudio's generic "+ Forge Story" toolbar button landed on
"No hero selected" and a generic learning-goal fallback, even while the
writer was looking straight at Book III ("The Case of the Vanishing
Point") -- a real Book whose cast (Lady Limit, Tangent, Detective
Derivative, Delta) was sitting right there in Canon. The cause wasn't a
display bug: `StudioApplication.tsx`'s `openGenericSceneCreator()` passed
*zero* context into `LivingStoryCanvas` on that path -- no hero, no Book --
so there was nothing for the Canvas to resolve a hero from even in
principle.

### Fix 1 -- real plumbing: Book context now flows from Story Studio

`StoryStudio.tsx`'s `onCreateStory` prop widened from `() => void` to
`(bookContext?: CanonEntity) => void`. Its own `handleForgeStory()` wrapper
passes `selectedStory` through whenever a real Book is currently expanded
(`isBook`) -- covering the toolbar button and the empty-list action, the
two paths that can plausibly have a Book in view. `StudioApplication.tsx`
threads this through as new `sceneCreatorBookContext` state (distinct from
the pre-existing `sceneCreatorContext`, which stays reserved for an
*explicit* hero) into a new `bookContext` prop on `LivingStoryCanvas`.

### Fix 2 -- the shared resolver: `storyGrounding.ts`

New file, `apps/studio/frontend/src/components/creator/LivingStoryCanvas/storyGrounding.ts`.
Implements the PRD's own `StoryMathGrounding` shape and its resolution
order using two real Canon fields discovered during this release's
research that no prior release had wired into the frontend:

- Every `Concept` entity already carries a `guardian: {id, name}` pointer
  to the Character who teaches it (e.g. `NUM-CON-000006` "Limit" ->
  Lady Limit), authored back when the Canon Expansion epic ran.
- A `Book`'s `educational_concepts` field (plain lowercase strings like
  `"limit"`, `"tangent"`) name-matches those Concept entities directly.

`resolveGroundingHero()` walks: explicit hero -> this Book's real cast
(`getBookCharacters()`, unmodified since v0.63.0) -> a single Scene
participant (real but a no-op in this entry point today -- see Declined) ->
a linked Concept's `guardian`. When more than one candidate resolves at
the Book-cast or Concept-guardian step, resolution stops and returns
`candidateHeroes` instead of guessing. `buildStoryMathGrounding()` then
assembles the one shared object -- hero name/title/symbol/domain, matched
Concept ids/names, a `learningFocus` string pulled from the real matched
Concept's own `summary` field, and the resolved target-age label.

### Fix 3 -- LivingStoryCanvas consumes the shared object

The `character` prop is renamed internally to `explicitCharacter`; a new
`const character = heroResolution.character` (shadowing the old name)
means every one of the ~30 existing internal reads of `character` keeps
working unmodified for the explicit-hero path, while gaining auto-
resolution for the Book-first path for free. A `manualCharacter` state
(reset on close or when the incoming hero/Book context changes) lets the
writer resolve ambiguity through the new Story Grounding Card's chooser.
`titleContext`/`openingContext`/`dialogueContext`/`refineContext` now read
`heroTitle`/`mathematicalDomain`/`mathematicalSymbol` from the one shared
`grounding` object instead of each independently reading `heroSignature`
-- satisfying the PRD's "do not reconstruct hero or symbol context
separately inside each Co-Pilot module" directly, not just in spirit.

### Fix 4 -- Story Grounding Card (Task 1) doubles as the "choose what this
story teaches" surface (Task 2)

New `StoryGroundingCard` sits above Story Continuity. When a hero
resolves: shows Hero / Symbol / Concept / Learning Focus / Audience, all
real values, "Not yet set"/"Not yet linked" when a field is honestly
empty rather than fabricated. When resolution is ambiguous
(`candidateHeroes.length > 0`): renders "Who leads this chapter?" with one
real button per candidate, wired to `chooseGroundingHero()`. When nothing
resolves at all: a plain "Choose what this story teaches" message (no
fake grounding-context text is ever passed to a Co-Pilot brief).

### Fix 5 -- gated suggestions + "Grounded in" header (Tasks 2 + 8)

`FieldCoPilot` gained three new props: `disabled`/`disabledReason` (Task
2 -- Title/Opening/Dialogue/Refine's triggers stay visible but inert,
with a tooltip explaining why, whenever `grounding.heroId` is empty) and
`groundedInLabel` (Task 8 -- a "Grounded in: Hero · Symbol · Domain" line
in the panel header, reusing the sticky header block v4.1.1 already
added). Both are computed once in `LivingStoryCanvas` and passed
identically to all four `<FieldCoPilot>` call sites -- one small addition
to the shared component, not four separate ones.

### Declined, with reasons

- **Concept-first entry** (PRD: "Selecting Limits displays the related
  heroes and lets the writer choose one"). This release's Concept
  resolution only runs *from* a Book's `educational_concepts` outward to
  a guardian hero -- there's no Concept *browser/search* UI anywhere in
  this Studio yet to select a Concept from first. Building one is a
  real, separate feature (a searchable list over ~90 real Concept
  entities), not a small addition to this release. Hero-first entry, plus
  automatic Book-driven resolution, covers the bug the user actually hit.
- **Task 7, "Mathematical Grounding Check"** (Strongly grounded /
  Partially grounded / Concept implied / Not yet grounded / Potentially
  inaccurate). A real semantic-correctness classifier isn't something
  this Foundation can honestly build from a keyword match -- and a
  keyword match dressed up in five confident-sounding categories,
  including "Potentially inaccurate," would be false precision, exactly
  the kind of fabricated assessment this project's discipline avoids.
  Declined outright rather than shipped as a hollow version.
- **Task 9, "Context Mismatch Protection."** Real and buildable (scanning
  a title/manuscript for a *different* known hero's real symbol is
  honest, no invented data needed) but a genuinely separate feature --
  its own detection pass, its own three-button warning UI. Scoped out of
  this release for size; `storyGrounding.ts`'s resolver now exists as the
  foundation a future release would build this on.
- **Task 6's richer trigger** (highlight-based, explicit Undo). Already
  substantially satisfied by v4.2.0's Refine Co-Pilot (contextual action
  beside the manuscript, margin-suggestion-based, Apply/Edit
  First/Ignore, never auto-overwrites). Text-selection-scoped refinement
  and an explicit Undo control are real gaps but distinct, larger
  features -- not re-scoped into this release.
- **"Book primary character" and "Book participating characters" as two
  distinct resolution steps.** This Canon has exactly one real field for
  a Book's cast (`primary_characters`) -- there's no second, different
  list to distinguish "primary" from merely "participating." Collapsed
  to one real step in `resolveGroundingHero()`.
- **The "scene-participant" resolution step, in practice.** Wired
  honestly (participant characters are a real input to the resolver) but
  passed as `[]` at this entry point: `draft.participants` starts empty
  every time Story Forge opens (see the existing reset effect), and is
  itself seeded *from* whichever hero resolves -- not an independent
  signal yet. A real gap if this component ever gains a "start from an
  existing Scene's cast" entry point; not fabricated to look wired today.
- **Task 10, "Deterministic Fallback."** Already satisfied by existing
  work: v4.0.1/v4.0.2/v4.1.0's Canon-based Title/Opening/Dialogue
  templates already substitute real hero/symbol/domain fields and label
  themselves "Canon-based suggestion" (confirmed unchanged this release).
  No new work needed.

### Files changed

New:
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/storyGrounding.ts`
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/StoryGroundingCard/StoryGroundingCard.tsx` (+ `.css`)

Modified:
- `apps/studio/frontend/src/studios/StoryStudio/StoryStudio.tsx` -- `onCreateStory` prop widened to accept an optional Book; new `handleForgeStory()` wrapper passes the currently-expanded Book through.
- `apps/studio/frontend/src/StudioApplication.tsx` -- new `sceneCreatorBookContext` state; `openGenericSceneCreator()` accepts an optional Book; `LivingStoryCanvas` gains a `bookContext` prop.
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/LivingStoryCanvas.tsx` -- `character` prop renamed to `explicitCharacter` internally; new `bookContext` prop; hero resolution via `resolveGroundingHero()`/`manualCharacter` state; shared `grounding` object built via `buildStoryMathGrounding()`; `titleContext`/`openingContext`/`dialogueContext`/`refineContext` read symbol/domain/title from `grounding`; `StoryGroundingCard` mounted above `StoryContinuityPanel`; all four `<FieldCoPilot>` call sites gain `disabled`/`disabledReason`/`groundedInLabel`.
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/FieldCoPilot/FieldCoPilot.tsx` (+ `.css`) -- new `disabled`/`disabledReason`/`groundedInLabel` props; trigger stays visible but inert when disabled; panel header gains the "Grounded in" subtitle line.

### Verification

- `npx tsc -b --force` (all `*.tsbuildinfo` cleared first) -- clean, zero errors, after fixing two `onClick={onCreateStory}` call sites that needed a zero-arg wrapper once the prop's signature grew an optional parameter.
- Traced `resolveGroundingHero()`/`resolveBookConcepts()` against real Canon data: Book III's cast (`primary_characters: [NUM-CHR-000001, NUM-CHR-000002, NUM-CHR-000006, NUM-CHR-000007]`) resolves to 4 real candidates when no hero is explicit -- exactly the "Lady Limit, Tangent, Detective Derivative, Delta" scenario the user's screenshot named -- confirming the chooser path, not silent guessing, is what fires for that Book.
- Confirmed `NUM-CON-000006` ("Limit")'s real `guardian: {id: NUM-CHR-000006, name: Lady Limit}` and Book III's `educational_concepts: [limit, tangent, approaching, direction]` name-match `NUM-CON-000006`/`NUM-CON-000007` case-insensitively.
- Confirmed the `character` prop-to-local-variable shadow compiles and typechecks with zero changes needed at any of the ~30 pre-existing internal `character` usages.
- Confirmed disabled `FieldCoPilot` triggers stay in the tab order (never `display: none`) per this component's existing accessibility convention.

## v4.4.0 -- "Voice Storytelling"

### Problem

The user delivered an 18-task PRD: authors should be able to speak a
Scene into the manuscript editor via a new "🎙 Dictate Story" action
beside the existing Suggest Openings / Refine Writing triggers, review a
transcript before anything touches the manuscript, optionally refine it
through the existing margin-suggestion-style workflow, and never have
speech silently overwrite what they already wrote.

### Fix 1 -- `voiceCoPilot.ts`: pure helpers (Tasks 3, 5, 7, 9, 10, 15)

New file, same "pure, side-effect-free, honest about heuristic-vs-AI
origin" convention as `titleCoPilot.ts`/`openingCoPilot.ts`/
`dialogueCoPilot.ts`/`refineCoPilot.ts`. `detectVoiceCommand()` matches a
*whole* final speech-recognition utterance against a fixed six-phrase
command vocabulary (Task 10) -- never a substring inside a longer
dictated sentence, so "let's pause and think" while dictating a story is
never intercepted. `cleanupStorytellingTranscript()` is Storytelling
mode's real, deterministic cleanup (filler-word strip, sentence-start
capitalization, terminal punctuation) -- never an AI rewrite, never adds
or reorders content. `formatSpokenNarration()` is Task 9's block-parser:
a paragraph whose first line is `Name:` becomes `"spoken text" said
Name.` -- attributed prose, never forced screenplay syntax.
`composeVoiceInsert()` mirrors `openingCoPilot.ts`'s
`composeInsertBelow()`/`dialogueCoPilot.ts`'s `composeRangeReplace()`:
pure composition for each of Task 5's four cursor-aware operations
(insert / append / replace-selection / new-paragraph). The 8-focus Voice
Refine builder (Task 7) mirrors `refineCoPilot.ts` exactly: AI-only, no
deterministic fallback, because there's no honest non-fabricating way to
make spoken prose "more cinematic" from a template.

### Fix 2 -- SpeechRecognition ambient type shim

`src/types/speech-recognition-shim.d.ts` -- this repo's `lib: ["ES2023",
"DOM"]` already types the standard Web Audio (`AudioContext`,
`AnalyserNode`) and Media Capture (`getUserMedia`) APIs Tasks 11/13 use;
only `SpeechRecognition` itself is still non-standard/vendor-prefixed and
needed its own minimal declaration (just the members
`VoiceCoPilotPanel.tsx` actually calls).

### Fix 3 -- `VoiceCoPilotPanel`: bespoke trigger + cinematic overlay (Tasks
1, 2, 4, 6, 8/9, 11, 12, 13, 14, 15)

Deliberately *not* built on `FieldCoPilot` -- Task 2 asks the manuscript
to fade behind a full immersive recording screen, a different shape of
UI than `FieldCoPilot`'s small anchored dropdown every other Co-Pilot
uses. The trigger button's own label/color reflects all five states
(Task 1: Ready/Listening/Paused/Processing/Finished) even when the
overlay is closed. Recording uses the real `SpeechRecognition` API with
`continuous: true`/`interimResults: true`; a real `AnalyserNode` reading
the live `MediaStream` drives Task 11's waveform (24 bars, real
frequency data, not a canned animation); a `setInterval` timer drives
Task 12's elapsed-time display with real Pause/Resume/Stop. Task 13:
`getUserMedia` permission denial (or no `SpeechRecognition` support at
all) shows "Microphone access is disabled. Continue writing normally." --
this component never touches global keyboard handling or the manuscript
`<TextArea>`, so typing was never at risk regardless. Stopping never
inserts directly (Task 4): it always lands on a five-action transcript
preview (Insert / Refine First / Append / Replace Selection / Discard),
with a small "Start on a new paragraph" checkbox covering Task 5's
fourth cursor operation without inventing a sixth preview button. Every
insert path funnels through the existing `applySuggestedValue()` (Task
14) -- one voice insertion is just one more `setDraft` call through the
same `previousManuscript` undo slot every other Co-Pilot already uses, no
new undo plumbing. Task 6: `grounding.heroName`/`.domain`/`.symbol` and
the same "Grounded in: ..." label `FieldCoPilot` already shows are passed
straight through -- Voice reuses v4.3.0's shared resolver, it doesn't
reconstruct its own. Task 15: a React-state-only, in-session list of
finished recordings (title, transcript, mode), reopenable back into the
preview or individually discardable via a small 🗑 control.

### Declined, with reasons

- **Task 8, full "Character Voice Awareness"** (AI dialogue rewrite
  matched to *each detected speaker's own* Character DNA/Voice Canon,
  e.g. Vector's suggestion differing from Detective Derivative's). This
  release's DNA/Voice Canon fetch (`heroDna`/`readVoiceProfile`) only
  runs for the single resolved grounding hero, not for arbitrary names a
  transcript's speaker-formatter detects -- building per-detected-speaker
  DNA resolution plus a per-character AI rewrite prompt is a real,
  separate feature, not a small addition here. Shipped instead: Task 9's
  honest deterministic speaker-line formatting (`Name:` blocks become
  attributed prose), which covers the PRD's own worked example
  ("Vector:\nWelcome, explorers.") without fabricating a voice-matched
  rewrite no DNA data backs yet.
- **Task 16, "Read Aloud Preview" using "the current narrator voice."**
  This Foundation's real "narrator voice" concept is prerecorded,
  human/TTS-produced `VoiceTake`/Voice Canon audio for specific,
  already-approved lines -- not a live synthesis of arbitrary
  just-dictated manuscript prose. Wiring a generic browser
  `speechSynthesis` voice to a manuscript preview and calling it "the
  current narrator voice" would misrepresent a device TTS voice as the
  governed, approved Voice Canon system this Foundation otherwise takes
  seriously. Declined outright this release rather than shipped under a
  misleading label.
- **Task 17, "Co-Pilot Conversation"** (free natural-language requests
  during recording, automatically classified and routed to margin
  suggestions). Automatically telling apart "this utterance is dictated
  story content" from "this utterance is a request *to* Co-Pilot" from
  raw speech has no honest, reliable mechanism in this codebase -- a
  wrong classification would silently swallow story content the author
  meant to keep. Declined the automatic/implicit version; Voice
  Refinement's explicit 8-focus picker (Task 7) and the pre-existing
  Story Coach "ask" panel already cover the equivalent *explicit* request
  without guessing at intent.
- **Task 18, "Corporate Training Mode."** A full non-mathematics content
  domain (leadership/sales/compliance/onboarding/SOP terminology) is a
  separate initiative, not a manuscript-editor UI feature -- out of scope
  for this release.

### Files changed

New:
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/voiceCoPilot.ts`
- `apps/studio/frontend/src/types/speech-recognition-shim.d.ts`
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/VoiceCoPilotPanel/VoiceCoPilotPanel.tsx` (+ `.css`)

Modified:
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/LivingStoryCanvas.tsx` -- imports and mounts `VoiceCoPilotPanel` beside the Refine Co-Pilot trigger, passing `draft.summary`, `dialogueSelection` (reused for cursor awareness), the shared `grounding` object's hero/symbol/domain/label, and an `onInsert` callback that funnels into the existing `applySuggestedValue()`.

### Verification

- `npx tsc -b --force` (all `*.tsbuildinfo` cleared first) -- clean, zero errors.
- Confirmed the trigger sits in the toolbar beside Suggest Openings/Refine Writing, reuses `dialogueSelection`/`manuscriptRef` (no new selection-tracking code), and every insert path is a single `applySuggestedValue()` call (confirmed the existing `previousManuscript` undo slot covers it -- no new undo state added).
- Confirmed `SpeechRecognition`/`AnalyserNode`/`getUserMedia` are all real, standard or shim-typed browser APIs with no backend dependency -- Voice Storytelling works entirely client-side.
- Confirmed the component's `useEffect` cleanup stops any live `MediaStream`/`SpeechRecognition`/`AudioContext` on unmount, so closing the Living Story Canvas mid-recording never leaves the microphone open.

## v4.5.0 -- "Living Story Workspace"

### Problem

The user delivered an 18-task PRD asking Story Forge to feel like "opening
and writing a living book" instead of navigating database records: a real
chapter-by-chapter Book Outline, a Book -> Chapter -> Scene header always
visible, a "Current Story" context card, richer Book cards in the library,
"Continue Writing" as the primary action, a Story Resume prompt, Concepts
surfaced alongside Heroes/Locations, and developer terminology replaced
throughout.

### Scoping note -- why this release stays inside Story Studio's own surfaces

Two of the PRD's literal asks (Task 1's "replace Project Navigator", Task
15's "Project -> Story" global rename) name components this Foundation
already ships as **shared, cross-Studio chrome with real, unrelated
meaning**: `NavigatorRail`/`NavigatorPanel` (mounted globally in
`StudioShell.tsx`, tracks a Book -> Scene -> Animation -> Short Video
*production* pipeline every Studio uses, not just Story Forge) and
`ContextBanner` (also global; "Project" is a real, distinct Canon entity
type from v0.78.0 Workspace/Project Studio -- an organizational folder,
unrelated to "the story being written"). Renaming or replacing either
globally would degrade or mislabel functionality Character/Artwork/
Production Studios depend on. This release instead builds Story Studio's
own "Book Outline" as a new, Story-Forge-scoped component
(`BookOutline.tsx`) living inside `StoryStudio.tsx` -- the PRD's actual
intent (a writer-friendly table of contents for the book being authored)
without breaking the unrelated global systems that happen to share
similar names.

### Fix 1 -- `livingWorkspaceProfile.ts`: pure helpers (Tasks 1, 6, 9, 13, 15, 16)

New file, same "pure, honest about what Canon actually carries" convention
as every other `*Profile.ts` in this codebase. `buildChapterOutline()`
turns a Book's real, already-ordered Scene sequence
(`storyProfile.getBookScenes()`, backed by the real `PART_OF_BOOK`
relationship) into a literal chapter list -- there is no separate Chapter
entity, so this is the one honest source, not a second parallel numbering
scheme. `nextChapterNumber()` returns the one real, un-fabricated next
slot. `friendlyStoryStatus()` relabels the real governed `status` field
(Task 15) without inventing new workflow states. `resolveResumeTarget()`
(Tasks 6/13/16) resolves the already-persisted `activeBookId`
(`localStorage`-backed since v1.13.0) to a real, still-loaded Book --
`null`, honestly, when there's nothing to resume.

### Fix 2 -- `BookOutline` component (Task 1, folding in Tasks 8/9/10/17)

New component + CSS under `StoryStudio/components/BookOutline/`. Renders
the PRD's own worked example almost verbatim: written chapters get a
filled checkmark glyph and are clickable (opens that Scene); one "+ Write
Chapter N" row (open circle glyph) offers the single honest next slot when
a Book is selected. Deliberately one component instead of four
near-duplicate widgets (Living Chapter Timeline / Story Progress Journey /
Chapter Cards / Story Journey Map all reduce to the same real chapter
list at Core Release scope -- see "Declined, with reasons").

### Fix 3 -- `StoryStudio.tsx` wiring (Tasks 1, 3, 4, 5, 6, 11, 13, 15, 16)

- **Book Outline** mounted as the first card in the Story Forge grid,
  fed by `buildChapterOutline(bookScenes)` -- real data already resolved
  by this screen's existing `neighborData`.
- **Concepts card** (Task 11) added beside the existing Characters/
  Location cards, reusing `resolveBookConcepts()` from
  `LivingStoryCanvas/storyGrounding.ts` (the same resolver the Story
  Grounding Card already relies on) -- no new resolution logic.
- **Story Status** (Task 15) now renders through `friendlyStoryStatus()`
  instead of the raw Canon value.
- **Story Library cards** (Tasks 4/5, partial) now show a real hero count
  per Book (`getBookCharacters()` is cheap -- no relationship fetch, just
  the Book's own embedded `primary_characters` list). Chapter/Scene
  counts are deliberately **not** added here -- see "Declined, with
  reasons".
- **"Continue Writing" toolbar action + Story Resume banner** (Tasks 6,
  13, 16): `resolveResumeTarget(entities, activeBookId)` drives both a
  toolbar quick-jump button and a one-time "Continue where you left off?"
  banner when the persisted last-visited Book differs from what's
  currently on screen. A new `useEffect` also keeps `activeBookId` in
  sync with whichever Book the writer is looking at inside Story Studio
  itself (previously only Dashboard/Navigator/Scene Planning Studio wrote
  to it), so "Continue Writing" from anywhere in the app now resumes the
  right Book.

### Fix 4 -- `LivingStoryCanvas.tsx` Living Book Header (Tasks 2, 12)

The topbar's plain `"{book} · Chapter N"` string became an explicit
Book -> Chapter -> Scene hierarchy strip (`living-story-canvas-orientation`
and children), staying visible for the entire writing session -- this
doubles as Task 12's "Persistent Orientation." The Scene segment reads the
live chapter-title field (`draft.name`) so it reflects whatever the author
is actually naming this scene as they type, falling back to "Untitled
scene" rather than a fabricated title.

### Declined, with reasons

- **Tasks 1 (literal) / 15 (literal), global "Project Navigator" /
  "Project" rename.** See the scoping note above -- these are shared,
  cross-Studio components with real unrelated meaning. Declined globally;
  Story Studio gets its own honestly-scoped "Book Outline" instead.
- **Task 4/5, "Last edited N minutes ago."** `CanonEntity` carries no
  modification timestamp anywhere in this Foundation's schema (confirmed
  by reading `api.ts`) -- there is no honest data to compute this from.
  Declined outright rather than fabricated.
- **Task 4/5, per-Book chapter/scene counts in the Story Library list.**
  A Book's real chapter count only resolves from the `PART_OF_BOOK`
  relationship graph, which this screen only fetches (`neighborData`) for
  whichever single Book is currently selected/expanded -- not for every
  Book in the library list simultaneously. Adding that would mean one
  relationship fetch per library row. Declined for this release; the real
  hero count (cheap, no relationship fetch) ships instead, and the real
  chapter list is one click away via the Book Outline once a Book is
  open.
- **Task 6/13/16, literal cursor-position resume ("last cursor
  position").** `LivingStoryCanvas`'s `draft` state always resets to an
  empty draft on open (confirmed by reading its own `useEffect`) -- there
  is no capability anywhere in this Foundation to reopen an existing
  Scene's prose mid-edit. "Continue Writing" here honestly means "resume
  the Book you were last authoring in, ready to write its next new
  chapter," never "reopen my exact unfinished paragraph."
- **Task 7, "Cinematic Book Opening."** Already substantially shipped by
  v3.9.0's `StorybookCover` (Book closes -> cover appears -> opens ->
  dashboard reveals, 1-2s, `hasStorybookBeenOpened()` skips it on repeat
  visits within a session). Not re-triggered on every Story Library
  reselection this release -- that would fight v3.9.1's deliberate
  "widened past the cover gate" fix for direct-entry flows.
  Re-architecting it into a full slide/turn-pages sequence is a separate,
  larger animation project, not folded into this wiring-focused release.
- **Task 8, "Living Chapter Timeline" / Task 9, "Story Progress as a
  Journey" / Task 10, "Chapter Cards" / Task 17, "Story Journey Map."**
  All four describe a different presentation of the exact same real
  chapter data `BookOutline` already renders (see Fix 2). Shipping four
  separately-styled widgets over one data source this release would be
  redundant chrome, not more honesty or more real functionality. The
  existing "Story Journey" (six-stage reading-arc lens, v3.9.0) and
  "Story Timeline" (eight-beat narrative-arc lens, v0.63.0) already cover
  the "journey, not workflow states" framing from a different angle and
  are left untouched.
- **Task 14, "Writer's Desk Atmosphere."** v3.9.2 already shipped subtle
  immersive writing-environment effects (warm paper, gentle motion) for
  `LivingStoryCanvas`. Adding a further particle/dust-motion system this
  release, on top of the real wiring work above, was descoped for effort
  reasons -- no new visual regression, but no expansion either.
- **Task 18, "Canon Without Distraction" audit.** Confirmed, not
  implemented: raw IDs, validators, and relationship internals were
  already absent from Story Studio's and Living Story Canvas's normal
  authoring views before this release (Story Grounding / Story
  Intelligence panels are the only places Canon internals surface, and
  both are explicitly opt-in). No code change was needed; this task is
  closed by inspection.

### Files changed

New:
- `apps/studio/frontend/src/studios/StoryStudio/livingWorkspaceProfile.ts`
- `apps/studio/frontend/src/studios/StoryStudio/components/BookOutline/BookOutline.tsx` (+ `.css`)

Modified:
- `apps/studio/frontend/src/studios/StoryStudio/StoryStudio.tsx` -- imports `BookOutline`/`livingWorkspaceProfile`/`resolveBookConcepts`; destructures `activeBookId`/`setActiveBookId` from `useStudio()`; adds chapter-outline, concepts, and resume-target computations; adds a `useEffect` keeping `activeBookId` in sync with the Book currently open here; mounts the Book Outline and Concepts cards; swaps in `friendlyStoryStatus()`; enriches Story Library descriptions with real hero counts; adds a "Continue Writing" toolbar action and a one-time Story Resume banner.
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/LivingStoryCanvas.tsx` -- topbar rebuilt into an explicit Book -> Chapter -> Scene orientation strip.
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/LivingStoryCanvas.css` -- `.living-story-canvas-orientation` + child classes for the new header.

### Verification

- `npx tsc -b --force` (all `*.tsbuildinfo` cleared first) -- clean, zero errors.
- Confirmed `BookOutline` reads real `PART_OF_BOOK`-ordered scene data (`storyProfile.getBookScenes()`), not a fabricated outline.
- Confirmed the Story Resume banner and "Continue Writing" toolbar button both resolve through the same `resolveResumeTarget()`, and both no-op honestly (render nothing) when `activeBookId` is unset or points at a Book that no longer exists.
- Confirmed the new `activeBookId`-sync `useEffect` in `StoryStudio.tsx` doesn't fight the pre-existing writers in `DashboardStudio.tsx`/`NavigatorRail.tsx`/`ScenePlanningStudio.tsx` -- all write the same real Book id, no conflicting values possible.
- Confirmed no changes were made to `NavigatorRail`/`NavigatorPanel`/`ContextBanner` (the shared, cross-Studio chrome) -- grep-verified zero diff outside Story Studio's own files.

## v4.6.0 -- "Living Story Galaxy Library"

### Problem

The user delivered a 14-task PRD: Story Forge's flat book list should
become a "Galaxy Explorer" mirroring the Mathematical Universe's own
Galaxy -> Constellation -> Concept -> Story hierarchy, with discovery
filters, curated collections, hero/symbol shelves, a cinematic
"universe view," recommendations, and reading-progress tracking.

### Scoping note

Two real Canon facts shaped this release before any UI work started:

1. A Book has no `galaxy` field of its own. The only honest resolution
   path is Book -> its first `primary_characters` entry with a real
   `Character.galaxy` value -- the same field the Cosmos
   (`numeria_forge.galaxy.resolver.compute_exploration_state()`)
   already reads. This is real, always resolves for all 4 existing
   Books, and is what this release's Galaxy grouping is built on.
2. `knowledge/constellations/` has exactly 3 records, all `DRAFT`, all
   under the Calculus Galaxy, all with `themes: []` -- their own
   v3.2.0 commit note says outright "do not invent heroes merely to
   populate constellations." Zero of the 90 real `Concept` records
   carry a `constellation` pointer. There is no honest way to bucket
   any Book into a Constellation today; every attempt would be
   fabricated. This one fact drove most of this release's declines.

### Fix 1 -- `storyGalaxyProfile.ts`: pure resolver helpers

New file, same "pure, side-effect-free, honest empty states, never
fabricate" convention every other `*Profile.ts` in this codebase
follows. `resolveBookGalaxy()`/`groupBooksByGalaxy()` implement the
Book -> Character.galaxy resolution above (reusing
`universeProfile.ts`'s own `GALAXY_LABELS`/`GALAXY_TITLES`/
`GALAXY_ACCENTS`/`UniverseGalaxyKey` rather than duplicating them).
`galaxyStats()` computes real per-galaxy book/concept counts (concept
count via the existing `resolveBookConcepts()` resolver) and an
"Authoring Progress" percentage (share of a galaxy's Books already at
`status: CANON`) -- deliberately not the PRD's "reader completion"
sense, which would require learner/reading-progress state this
Foundation's architecture already excludes from the Forge (see
ADR-0007, "Learner state excluded from Forge"). `bookSeries()`/
`groupBooksBySeries()` read the real `Book.series` field (Task 4,
"Story Series" -- no new Canon needed, every Book already has one).
`GRADE_BANDS` mirrors the real
`knowledge/curriculum/grade-bands.yaml` content into a frontend
constant, the same precedent `GALAXY_LABELS` itself set before its
v3.1.0 Canon promotion; `resolveGradeBand()` matches a Book's real
`target_age` against it. `relatedBooks()` computes Task 12/13's
"Recommendation Engine" / "Story Relationships" from three real,
deterministic signals: shared `primary_characters`, shared resolved
`Concept`s, and series-adjacent `book_number` ordering -- no AI call,
same heuristic-scoring convention every `*CoPilot.ts` engine already
uses. `learningJourneyForBook()` mirrors the real, already-governed
prerequisite graph in `knowledge/curriculum/prerequisite-rules.yaml`
(8 Concepts: Variable/Constant -> Function -> Limit -> Derivative ->
Tangent/Integral) and returns it only when a Book's real Concepts
actually intersect that graph.

### Fix 2 -- `GalaxyLibrary` component (Tasks 1, 2 partial, 4, 6
partial, 7 partial, 8)

New component replacing Story Forge's flat `EntityLibrary` book list
as the default view. Three states, all hooks called unconditionally
at the top (React's Rules of Hooks) so only the returned JSX branches:

- **Galaxy grid** (default): one card per real Canon Galaxy (all 12,
  even ones with 0 Books today -- matching the PRD's own "Topology
  Galaxy -- 3 Stories" style listing, honestly showing 0 rather than
  hiding an empty galaxy), each with its accent color, real book
  count, real concept count, and real Authoring Progress. A
  "Collections" row above it offers "Newest Stories" (real, by
  `book_number`) and populated grade bands (real, by `target_age`) --
  Task 7's only automatically-derivable collections.
- **Galaxy detail**: a real "Constellations Charted" shelf (the
  galaxy's actual Constellation Canon records, or an honest "none
  charted yet" -- never a fabricated per-book assignment), Task 6's
  discovery filters (Series / Hero / Reader Age / Published-Draft,
  each combining with the others), and the galaxy's Books grouped into
  real series shelves (Task 4).
- **Collection detail**: the flat list of Books in the chosen
  collection.

Hero Shelves (Task 8) ship as the Hero filter's own chip row (each
chip already shows the hero's real story count and filters to just
their adventures on click) rather than a fifth separate screen.

Typing in the toolbar's existing search box still shows the familiar
flat, ranked `EntityLibrary` results (unchanged UX) -- the Galaxy
Explorer only replaces the *default*, empty-search view, satisfying
the PRD's own acceptance criterion 1 ("no longer a flat list") without
degrading search.

### Fix 3 -- Related Stories card (Tasks 12, 13)

`StoryStudio.tsx`'s Book detail grid gains a "Related Stories" Card
after Concepts: Same Series (previous/next via real `book_number`
ordering), Same Hero, Same Concept (each from `relatedBooks()`), and a
"Learning Journey" mini-timeline from `learningJourneyForBook()` when
the Book's Concepts intersect the real prerequisite graph. Every
sub-section only renders when it has real data; an honest "No related
stories charted yet" covers the case where none do.

### Declined, with reasons

- **Task 2, full "Constellation Shelves"** (automatic per-book
  grouping with per-constellation story counts). Blocked entirely by
  the Canon gap in the Scoping note above -- 0 of 90 Concepts point at
  a Constellation. Shipped instead: the real Constellation records,
  browsable and honestly empty, per Fix 2.
- **Task 3, "Concept Collections"** grouped by Constellation. Same
  blocker as Task 2. Books remain browsable by their real
  `educational_concepts` at the Book-detail level (already shipped in
  v4.5.0's Concepts card), not as a new Constellation-grouped screen
  that would have nothing real to group.
- **Task 5, full "Cinematic Galaxy Transition"** ("stars move,
  constellation appears, books emerge" flight sequence). Scoped down
  to a real CSS fade/slide between browser levels
  (`galaxy-library-fade-in`, reduced-motion aware). A full starfield
  flight sequence at that fidelity already exists for Characters
  (`CharacterUniverse.tsx`/`FocusCosmosShell`, built across v2.0.0-
  v2.6.1) -- porting that scale of investment to Stories is a
  separate, release-sized project, not a line item inside this one.
- **Task 6, filters for Constellation / Mathematical Symbol /
  Difficulty / Curriculum / Learning Goal.** No clean per-book Canon
  field backs any of these: Constellation is blocked as above; Symbol
  is unstructured prose on only 5 of 90 Concepts, never a clean glyph
  field; Difficulty and Curriculum have no field on Book at all;
  Learning Goal is a real field but universally undocumented today
  (the Book detail panel's own pre-existing state literally reads "No
  learning goal has been documented yet" for every Book) -- a filter
  over entirely-empty data isn't a real filter.
- **Task 7, curated editorial collections** ("Parent Favorites",
  "Teacher Picks", "Holiday Stories", "Space Adventures"). No rating,
  theme-tag, or editorial-curation signal exists anywhere in Canon.
  Shipped instead: the two collections that are genuinely derivable
  (Newest, grade bands).
- **Task 9, "Mathematical Symbol Library."** Same root cause as the
  Task 6 Symbol filter -- Concept has no structured glyph field, only
  incidental prose mentions on 5 of 90 records. Building a symbol
  browser over that would mean either fabricating glyph assignments
  for the other 85 Concepts or shipping a browser that's 94% empty by
  construction; declined outright rather than either.
- **Task 11, "Visual Story Map"** (glowing-star universe canvas).
  Same reasoning as Task 5 -- this scale of visualization already
  exists for Characters and deserves its own release if ported to
  Stories, not a rushed subset here.
- **Task 14, "Universe Progress"** (reader "Books Read X of Y",
  "Concepts Mastered X of Y", completion percentage). Requires
  learner/reading-progress tracking, which this Foundation's own
  architecture has explicitly and historically excluded from the
  Forge (ADR-0007, "Learner state excluded from Forge"). The real
  substitute this release ships instead is "Authoring Progress" (share
  of a galaxy's Books at `status: CANON`) -- a genuinely different,
  honestly-labeled metric, not a reskinned version of the declined
  one.

### Files changed

New:
- `apps/studio/frontend/src/studios/StoryStudio/storyGalaxyProfile.ts`
- `apps/studio/frontend/src/studios/StoryStudio/components/GalaxyLibrary/GalaxyLibrary.tsx` (+ `.css`)

Modified:
- `apps/studio/frontend/src/studios/StoryStudio/StoryStudio.tsx` -- imports `GalaxyLibrary`/`relatedBooks`/`learningJourneyForBook`; adds `bookRelated`/`learningJourney` computations; swaps the `library` slot to branch between the new `GalaxyLibrary` (default) and the existing flat `EntityLibrary` (active search); adds the "Related Stories" Card.
- `apps/studio/frontend/src/studios/StoryStudio/StoryStudio.css` -- `.story-forge-related`/`-group` and `.story-forge-learning-journey` classes.

### Verification

- `npx tsc -b --force` (all `*.tsbuildinfo` cleared first) -- clean, zero errors.
- Confirmed `GalaxyLibrary`'s three view modes call every hook unconditionally at the top of the component (React's Rules of Hooks) -- only the returned JSX branches on `view.mode`.
- Confirmed `resolveBookGalaxy()` resolves correctly for all 4 real Books (all -> Calculus, via Detective Derivative/Delta's real `galaxy: calculus` field) and gracefully falls back to the "Uncharted Space" bucket rather than dropping a Book if no primary hero resolves.
- Confirmed the Constellations Charted shelf renders the 3 real Calculus constellations with an honest "no stories placed here yet" and never attaches a Book to one.
- Confirmed existing search (`SearchBar` in `ForgeToolbar`) is unchanged in behavior -- typing still shows the familiar flat, filtered `EntityLibrary` list; only the empty-search default view changed.
- Confirmed Book Outline, Story Grounding, Story Timeline, and all other v0.63.0/v3.9.x/v4.x Story Studio features are untouched -- diff is scoped to the library-slot swap and the new Related Stories card.

## v4.7.0 -- "Hero Collections & Living Galaxy Hub"

### Problem

The user reviewed v4.6.0 in detail (rating it 9/10) and identified one
concrete gap: opening a Galaxy jumped straight to Constellation/filter
UI with no sense of place -- "the left panel shows the world, the
center still shows books -- the relationship between those isn't
obvious." Their feedback asked for, in order of stated priority: a
Netflix/Disney+-style Hero Collection browse ("Galaxy -> Hero ->
Series -> Books"), real cover art with an honest fallback ladder
(hero silhouette / galaxy color / hero symbol), a Galaxy landing hub
(heroes, stats, "Continue Exploring"), difficulty stars, a Learning
Road, reading progress, and themed cross-galaxy Story Collections.

### Fix 1 -- `storyGalaxyProfile.ts` additions

- `resolveHeroPortrait(characterId, allEntities)`: a hero's real, live
  portrait -- scans the same `Artwork.character` embedded pointer +
  `portrait_slot: true` + `approval_status: approved` bar
  `resolvePortraitArtwork()` (CharacterStudio) already established,
  just against the global entity list instead of a per-character
  neighbor-relationship fetch (StudioContext never loads a global
  relationship list). Returns `null` -- never a fabricated image --
  when no qualifying Artwork exists yet.
- `groupBooksByHero(books, entitiesById)`: the real Hero Collection
  grouping. Uses every co-starring hero on a Book (the full
  `primary_characters` list), not just the first entry
  `resolveBookGalaxy()` uses for placement -- so a book where
  Detective Derivative co-stars with Lady Limit produces a real,
  asymmetric shelf shape (some heroes with many books, some with one),
  never a fabricated even split.
- `GRADE_BANDS` gains a `stars` field (1-6, matching the band's
  already-real ordinal position in `grade-bands.yaml`) -- the
  difficulty-star visual the user asked for, without inventing a new
  difficulty score.
- `originStoryBooks(books)`: real, cross-galaxy "Origin Stories"
  collection -- every Book with `book_number === 1`.
- `galaxyAgeRange(galaxyBooks)`: real min/max reader age span across a
  galaxy's Books, for the new Hub.
- `learningRoadForGalaxy(galaxyBooks, allEntities, entitiesById)`:
  the same real 7-concept `LEARNING_PROGRESSION` chain
  `learningJourneyForBook()` already used, now scoped to a whole
  galaxy rather than a single Book (shared via a new
  `materializeProgression()` helper both functions call).

### Fix 2 -- Hero Collections replace series-only shelves

`GalaxyLibrary.tsx`'s galaxy-detail view now renders one shelf per
real co-starring hero ("&#9733; Detective Derivative Collection"),
each with a real series sub-caption when the hero spans more than one
series, directly addressing the user's "biggest missing piece"
feedback. The existing Series/Hero/Reader Age/Status filters still
apply -- narrowing the filtered book set narrows which hero shelves
appear (a hero with 0 books after filtering simply has no shelf,
never an empty one).

### Fix 3 -- Real cover art, 3-tier fallback

Every Book card (`GalaxyBookCard`) now carries a `BookCover`: a hero's
live published portrait when one resolves, otherwise the existing
`GeometricAvatar` silhouette tinted with the book's real galaxy accent
color -- exactly the fallback ladder the user's own feedback
described ("Hero silhouette / Galaxy colors / Hero symbol"), reusing
a component that already exists elsewhere in this codebase rather
than inventing new iconography. Cards also show a difficulty-star
badge (from `GRADE_BANDS.stars`) and a Published/Draft status badge.

### Fix 4 -- Galaxy Hub

Opening a Galaxy now shows a real Hub before any book list: story
count, hero count, real reader age span, a chip row of the galaxy's
real heroes (each showing their real book count), and a "Continue
Exploring" button that scrolls to the collections below. This is the
direct fix for "Where are the stories?" -- the galaxy now introduces
its real inhabitants before asking the user to browse.

### Fix 5 -- Learning Road

A galaxy whose real Books touch the known prerequisite graph (today,
only Calculus) shows a "Learning Road": the same real 7-concept chain
as the Book-level Learning Journey, rendered as a connected sequence
of nodes, each linking to the real Book that introduces it (or an
honest "not yet in a story" label when none does yet).

### Fix 6 -- Origin Stories collection

Added to the grid view's Collections row alongside Newest Stories and
the grade bands: every Book with a real `book_number` of 1, across
every series and galaxy -- no editorial curation needed, `book_number`
already carries this signal.

### Declined, with reasons

- **Reading Progress** ("Stories Read 12/22", "Heroes Met 5/8"). Same
  blocker as v4.6.0: this Foundation's architecture explicitly
  excludes learner/reading-progress state from the Forge (ADR-0007,
  "Learner state excluded from Forge"). "Authoring Progress" (share
  of a galaxy's Books at `status: CANON`, shipped in v4.6.0) remains
  the honest substitute -- a genuinely different metric, not a
  reskin of the declined one.
- **Full curriculum-wide Learning Road** ("Whole Numbers -> Addition
  -> ... -> Calculus"). `knowledge/curriculum/prerequisite-rules.yaml`
  only defines prerequisite edges for 8 Calculus concepts -- no other
  domain (Arithmetic, Fractions, Algebra, Geometry, etc.) has authored
  prerequisite data yet. Shipped instead: the one real chain this
  Canon has, scoped per-galaxy so it only appears where real data
  backs it.
- **Themed cross-galaxy Story Collections** ("Holiday Adventures",
  "Geometry Mysteries", "Space Missions", "Parent Favorites", "Teacher
  Classroom Pack"). Same blocker as v4.6.0 -- no rating, theme-tag, or
  editorial-curation signal exists anywhere in Canon. "Detective
  Derivative Saga"-style hero collections now ship for real via Fix 2
  above; "Origin Stories" ships via Fix 6; the rest remain declined.
- **"Beginner Algebra"-style domain+difficulty collections.** The
  Algebra galaxy has 0 real Books today (every real Book resolves to
  Calculus via its primary hero's `galaxy` field) -- a named
  collection with nothing in it isn't a real collection. The existing
  Galaxy + Reader Age filter combination already reaches this same
  narrowing honestly once Algebra has real stories.
- **Mathematical Symbol as cover art / hero symbol tier.** Concept has
  no structured glyph field (only incidental prose mentions on 5 of
  90 records, per v4.6.0's own finding) -- the fallback ladder ships
  as hero-portrait-or-`GeometricAvatar`, not a third symbol tier that
  would have to be invented.

### Files changed

Modified:
- `apps/studio/frontend/src/studios/StoryStudio/storyGalaxyProfile.ts`
  -- `resolveHeroPortrait()`, `groupBooksByHero()`/`HeroCollection`,
  `originStoryBooks()`, `galaxyAgeRange()`, `learningRoadForGalaxy()`,
  `GRADE_BANDS.stars`, exported `readBookNumber()`.
- `apps/studio/frontend/src/studios/StoryStudio/components/GalaxyLibrary/GalaxyLibrary.tsx`
  -- `BookCover`/`GalaxyBookCard`/`BookCardGrid` (replacing the old
  `EntityCard`-based `BookCardList`), `HeroCollectionShelf`,
  `LearningRoad`, Galaxy Hub section, Origin Stories collection chip.
- `apps/studio/frontend/src/studios/StoryStudio/components/GalaxyLibrary/GalaxyLibrary.css`
  -- Hub/Learning Road/Hero Collection/`galaxy-book-card` classes;
  `.galaxy-library-book-grid` changed from a vertical stack to a
  responsive card grid.

### Verification

- `npx tsc -b --force` (all `*.tsbuildinfo` cleared first) -- clean,
  zero errors.
- Confirmed `groupBooksByHero()` produces the real, asymmetric shelf
  shape against live data: Detective Derivative and Delta each
  co-star in all 4 real Books, Lady Limit in 1, Captain Integral in 1,
  Function in 1 -- exactly the "some heroes have many stories, some
  have one" shape real co-starring data produces, never an invented
  even split.
- Confirmed `resolveHeroPortrait()` returns `null` (triggering the
  `GeometricAvatar` fallback) for any hero without a real, approved,
  portrait-slot Artwork record, and a real `mediaUrl("artwork", id)`
  for any hero who has one.
- Confirmed `learningRoadForGalaxy()` returns `null` for every galaxy
  except Calculus (the only one whose real Books' Concepts touch the
  known prerequisite graph), so no other galaxy shows a fabricated
  road.
- Confirmed all React hooks in `GalaxyLibrary.tsx` remain called
  unconditionally at the top of the component across the three view
  modes (grid/galaxy/collection), preserving the v4.6.0 Rules-of-Hooks
  discipline.

## v4.7.1 -- "Galaxy Selection Integrity"

### Problem

The user's PRD identified a trust-breaking gap left open by prior
releases: the selected Galaxy, visible story collection, and open Book
could disagree. Concretely, selecting Number Theory could leave a
Calculus Book open in the detail panel as though it belonged there --
"a story may appear in related recommendations across the universe,
but it may only appear as a primary Book inside the Galaxy where Canon
says it belongs." Five tasks were requested: clear incompatible
selection on Galaxy change, breadcrumb the current scope, make the
zero-state productive, preserve per-galaxy navigation history, and
visibly validate classification on every Book.

### Fix 1 -- Auto-clear incompatible Book selection

`GalaxyLibrary.tsx` gained a `useEffect` that compares the selected
Book's real galaxy (via the existing `resolveBookGalaxy()`) against
the active galaxy on every render, and calls `onSelect(null)` on
mismatch. This is the direct fix for the reported bug and required
widening `GalaxyLibraryProps.onSelect` from `(id: string) => void` to
`(id: string | null) => void` -- a safe widening, since
`StudioContext`'s `selectEntity()` already accepts `null`. The canvas
side of the empty state (`StoryStudio.tsx`) now also reports the
active galaxy up via a new `onActiveGalaxyChange` callback, so the
fallback card reads "No Number Theory Stories Yet" / "+ Forge a Number
Theory Story" instead of a generic prompt, guarded so it doesn't leak
into the unrelated Search Results view.

### Fix 2 -- Scope breadcrumbs

The galaxy-detail header now shows one of three real, priority-ordered
breadcrumbs: `Showing stories in {Galaxy}` (galaxy only),
`{Galaxy} -> {Hero}` (hero filter active), or
`{Galaxy} -> {Series} -> {Book}` (a Book is open) -- computed from
existing `selectedId` / `heroFilter` / `galaxyBooks` state, no new
data source needed.

### Fix 3 -- Productive zero-state

Two new real, Book-independent Canon queries in
`storyGalaxyProfile.ts` -- `charactersInGalaxy()` (filters Character
entities by their real `galaxy` field) and `conceptsInGalaxy()`
(unions each of those Characters' real `curriculum_mapping` concept
ids) -- let a story-less galaxy like Number Theory show its real 4
Heroes and their real registered Concepts instead of an empty shelf.
The Hub's stats row gained a Concepts count, the Hero-shelf fallback
now lists real Heroes with 0 books rather than nothing, and the CTA
button switches from "Continue Exploring" to "+ Forge a {Galaxy}
Story" when the galaxy has zero Books. Constellations-charted reuses
the existing `listConstellations()` call from v4.6.0/v4.7.0, unchanged.

### Fix 4 -- Per-galaxy navigation history

`GalaxyLibrary.tsx` gained a `useRef<Map<UniverseGalaxyKey, {...}>>`
capturing each galaxy's hero/series/age/status filters and last-open
Book id on `backToGrid()`/`openGalaxy()` transitions, restored on
re-entry. Deliberately kept local to the component (not lifted to a
parent or persisted to any backend) since the PRD only asked for
in-session continuity. Restoring a saved Book id re-checks
`resolveBookGalaxy()` before calling `onSelect()`, guarding against
stale history pointing at a Book that has since been reclassified.

### Fix 5 -- Visible classification line

`resolveBookClassification()` (new, `storyGalaxyProfile.ts`) pairs the
existing `resolveBookGalaxy()` with the existing `resolveBookConcepts()`
(already used by the per-Book Learning Journey) to produce a
"{Galaxy} · {Concept}" line, falling back to "{Galaxy}" alone (no
resolved Concept) or "Unclassified story" (no resolved galaxy). Now
rendered on every `GalaxyBookCard` and in the Book detail panel header.

### Declined, with reasons

- **Constellation segment in the classification line** ("Calculus ·
  Great Calculus Constellation · Derivatives"). Re-confirmed for a
  third consecutive release (following v4.6.0 and v4.7.0): 0 of 90
  Concept records and 0 Character records carry a `constellation`
  pointer. Shipped instead: the honest two-segment "Galaxy · Concept"
  line, with "Unclassified story" as a true fallback rather than a
  fabricated Constellation guess.
- **Pre-scoping "+ Forge a {Galaxy} Story" to that galaxy.** The
  `onCreateStory` callback `StoryStudio.tsx` receives takes no galaxy
  parameter -- adding one would require changes outside this release's
  scope (the Forge creation flow itself). The button still opens Forge
  correctly; it just doesn't pre-select the galaxy.
- **A second "Return to All Galaxies" control inside the canvas
  fallback card.** The library panel's existing "<- All Galaxies"
  button already covers this path; a duplicate control in the canvas
  would be a redundant affordance for the same action.

### Files changed

Modified:
- `apps/studio/frontend/src/studios/StoryStudio/storyGalaxyProfile.ts`
  -- `charactersInGalaxy()`, `conceptsInGalaxy()`,
  `resolveBookClassification()`/`BookClassification`.
- `apps/studio/frontend/src/studios/StoryStudio/components/GalaxyLibrary/GalaxyLibrary.tsx`
  -- auto-clear `useEffect`, `onActiveGalaxyChange` prop, breadcrumb
  computation, `galaxyConcepts` Hub stat, Hero-shelf zero-state
  fallback, `galaxyHistoryRef` navigation history, classification span
  on `GalaxyBookCard`.
- `apps/studio/frontend/src/studios/StoryStudio/components/GalaxyLibrary/GalaxyLibrary.css`
  -- `.galaxy-library-breadcrumb`, `.galaxy-book-card-classification`.
- `apps/studio/frontend/src/studios/StoryStudio/StoryStudio.tsx`
  -- `activeGalaxyKey` state, galaxy-aware canvas fallback card,
  `bookClassification` memo and header line.
- `apps/studio/frontend/src/studios/StoryStudio/StoryStudio.css`
  -- `.story-forge-classification`.

### Verification

- `npx tsc -b --force` (all `*.tsbuildinfo` cleared first) -- clean,
  zero errors.
- Confirmed the auto-clear effect fires correctly: selecting Number
  Theory while a Calculus Book is open calls `onSelect(null)`, since
  `resolveBookGalaxy()` on the open Book resolves to `calculus !==
  "number-theory"`.
- Confirmed `charactersInGalaxy("number-theory", ...)` returns the 4
  real Number Theory Characters (Fraction Twins, Prime Guardian, Pi,
  Euler) despite 0 real Number Theory Books, and
  `conceptsInGalaxy()` returns their real unioned
  `curriculum_mapping` concepts -- the zero-state Hub is honestly
  non-empty.
- Confirmed `resolveBookClassification()` falls back correctly at each
  tier: full "Galaxy · Concept" for a Book with both resolved, "Galaxy"
  alone for a Book with no matching `Concept` in
  `resolveBookConcepts()`, and "Unclassified story" for a Book with no
  resolvable galaxy at all.
- Confirmed all React hooks in `GalaxyLibrary.tsx` remain called
  unconditionally at the top of the component across all three view
  modes, preserving Rules-of-Hooks discipline through the new
  `useRef`/`useEffect` additions.

## v4.7.2 -- "Story Learning Identity" (2026-08-03)

### Problem

The Galaxy selection was consistent (v4.7.1), and the open Book
clearly showed its home (`Calculus -> Calculus Made Easy -> The
Adventures of Detective Derivative`). But the story page itself still
reported:

- Learning Goal: not documented
- Concepts: none resolved
- Book Outline: chapters with no stated learning purpose
- Story Timeline: present, but not connected to the mathematical
  progression

The story had a home; its educational identity was still incomplete.

### Root causes (confirmed against real Canon data before writing
any UI)

1. **Concepts: none resolved.** `resolveBookConcepts()`'s only path
   was a free-text match of `Book.educational_concepts` against real
   `Concept` names. For NUM-BOOK-000001 those labels are
   "change"/"observation"/"difference"/"curiosity"/"evidence" -- none
   of which name-match a real Concept ("Delta", "Derivative", ...).
   Zero matches, every time, for this Book.
2. **Learning Goal: not documented.** The old card read
   `Book.educational_mission`, a field this Canon doesn't populate for
   any of the 4 real Books.
3. **Book Outline: no learning purpose per chapter.** The Outline
   already resolved real chapters correctly; it just had no
   "Math:"/"Story:" line at all.

Two real, previously-unused Canon signals resolved all three
honestly:

- Every real **Scene** already carries a real `concepts: [id, ...]`
  list (ID-precise, unlike the Book's free-text labels), plus an
  inline `book: {id}` pointer back to its Book -- independent of the
  graph `PART_OF_BOOK` edge.
- Every real **LearningObjective** entity (4 total, one per real
  Book) carries a real `objective` sentence and an
  `introduced_in.work_id` pointing at exactly the Book it belongs to
  -- a genuine, already-authored 1:1 mapping, not a fabricated
  pairing.
- Every real Scene -> Concept `INTRODUCES_CONCEPT` relationship (29
  total) carries a real hand-authored `description` sentence -- the
  honest source for a chapter's "Math:" purpose line.

### Fix 1 -- shared resolver gets a real fallback (Task 1/2)

`resolveBookConcepts()` (`storyGrounding.ts`) keeps its original
free-text path first (still wins when it matches), then falls back to
aggregating every Scene's real `concepts` list, most-frequent concept
first, ties broken by earliest introduction. The Scene set comes from
whichever the caller has: a precise, already-resolved `bookScenes`
list (StoryStudio's `PART_OF_BOOK`-based `getBookScenes()`) when
given, or -- when the caller has only a flat `entities` array, as
`LivingStoryCanvas`'s Story Grounding Card and every Co-Pilot module
do -- a new `deriveBookScenesFromEntities()` helper that filters
`entities` for real Scenes whose own inline `book.id` matches, no
neighbor-graph fetch required. Because this lives in the one shared
resolver, every consumer (Story Grounding Card, all 4 Co-Pilot
modules, Galaxy classification, and the new Learning Identity Card)
agrees on the same resolved Concepts without duplicating logic --
directly satisfying the PRD's "same learning identity everywhere"
acceptance criterion.

For NUM-BOOK-000001 this now resolves "Delta" (6/6 Scenes) as Primary
Concept, with "Derivative" as a Related Concept (1/6 Scenes) -- real,
verified against the actual Scene YAML.

### Fix 2 -- Learning Identity Card (Task 1)

New `storyLearningIdentity.ts` (`resolveBookLearningIdentity()`)
composes, per Book: Primary Concept + Related Concepts (from Fix 1),
Learning Goal (the real `LearningObjective.objective` where
`introduced_in.work_id === book.id`), and Reader Level (the Book's
real `target_age` range mapped onto the existing v4.7.0 grade-band
resolver, formatted "{Band} - Ages {min}-{max}"). Symbol comes from a
second, independent `getDnaForCharacter()` fetch keyed on the Primary
Concept's real `guardian` -- deliberately not the Book's primary hero
DNA fetch, since the Concept's guardian and the Book's lead Character
are frequently different people (confirmed for Book 1: primary hero
is Derivative, but Primary Concept "Delta" is guarded by the Delta
Character).

The old "Learning Goal" and "Concepts" Cards on the story page are
replaced by one "Learning Identity" Card (Primary Concept, Symbol,
Learning Goal, Reader Level, plus a read-only Related Concepts chip
row) -- per the PRD's explicit "replace ... with one prominent
section." When the Learning Goal is genuinely absent, the Card shows
the PRD's exact copy, "Learning identity is incomplete. [ Define
Learning Goal ]", rendered as a static badge rather than a
clickable button (see Declined, below).

### Fix 3 -- Chapter Learning Arc (Task 3)

`buildChapterOutline()` (`livingWorkspaceProfile.ts`) now takes the
Book's real `INTRODUCES_CONCEPT` relationships and resolves, per
chapter: a "Story:" line from the Scene's real `narrative_beat` (the
same 8-beat vocabulary the Story Timeline already uses), and a
"Math:" line from `resolveChapterMathPurpose()` -- the real
`description` of the Scene's `introductory: true` `INTRODUCES_CONCEPT`
edge (falling back to any edge for that Scene, `reinforcement`
included, when no `introductory` edge exists). Chapters with no real
`INTRODUCES_CONCEPT` edge yet show "Math focus not yet defined"
rather than inventing a purpose.

### Fix 4 -- Story Readiness checklist (Task 4)

New `resolveStoryReadiness()` returns a fixed six-item ✓/○ list
(Galaxy assigned, Primary hero assigned, Reader age assigned, Primary
concept assigned, Learning goal assigned, Chapter learning arc
complete) -- every item a fact already resolved elsewhere on the page,
restated as a compact glance rather than a new diagnostics surface,
per the PRD's explicit caution against turning this into a dashboard.

### Declined, with reasons

- **Live Concept/Symbol/Related-Concept editing (Task 2's "lightweight
  editor").** Confirmed via `book_studio.py`/`creator.py`/
  `world_creator.py` that no PUT/PATCH endpoint exists for editing an
  existing Book's fields -- only POST (create) and Book-compile
  actions. Building live classification editing would require new
  backend write infrastructure outside this release's scope. The
  Related Concepts chip row and Primary Concept field are read-only,
  resolved from real data.
- **A functional "[ Define Learning Goal ]" button.** Same reason --
  there is no write endpoint to target. The PRD's exact copy is
  rendered as a static badge (not a `<button>`) so it reads as an
  honest status marker, not a dead control.
- **A live "Add Focus" action on chapters with no Math purpose.** Same
  constraint -- `INTRODUCES_CONCEPT` relationships are authored Canon
  data with no Studio write path today.

### Files changed

New:
- `apps/studio/frontend/src/studios/StoryStudio/storyLearningIdentity.ts`
  -- `BookLearningIdentity`, `conceptDisplayName()`,
  `resolveBookLearningIdentity()`, `ReadinessItem`,
  `resolveStoryReadiness()`, `resolveChapterMathPurpose()`.

Modified:
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/storyGrounding.ts`
  -- `resolveBookConcepts()` real-Scene fallback,
  `deriveBookScenesFromEntities()`, `readConceptGuardian()` exported.
- `apps/studio/frontend/src/studios/StoryStudio/storyGalaxyProfile.ts`
  -- `resolveBookClassification()` forwards `bookScenes`.
- `apps/studio/frontend/src/studios/StoryStudio/livingWorkspaceProfile.ts`
  -- `ChapterOutlineNode.storyPurpose`/`mathPurpose`,
  `buildChapterOutline()` takes `introducesConceptRelationships`.
- `apps/studio/frontend/src/studios/StoryStudio/components/BookOutline/BookOutline.tsx`
  -- Story:/Math: chapter lines.
- `apps/studio/frontend/src/studios/StoryStudio/components/BookOutline/BookOutline.css`
  -- `.book-outline-purpose`, `.book-outline-purpose-math`.
- `apps/studio/frontend/src/studios/StoryStudio/StoryStudio.tsx`
  -- `introducesConceptRelationships` fetch, `bookClassification`
  moved below `bookScenes`, `bookLearningIdentity` memo, concept
  guardian DNA fetch, `conceptSymbols`, `storyReadiness` memo,
  Learning Identity + Story Readiness Cards replacing the old
  Learning Goal + Concepts Cards, removal of the now-superseded
  `bookConcepts` memo.
- `apps/studio/frontend/src/studios/StoryStudio/StoryStudio.css`
  -- `.story-forge-learning-identity*`, `.story-forge-chip*`,
  `.story-forge-readiness*`.

### Verification

- `npx tsc -b --force` (all `*.tsbuildinfo` cleared first) -- clean,
  zero errors.
- Confirmed against real Canon YAML: NUM-BOOK-000001 has exactly 6
  real Scenes (via inline `book.id`), each with a real `concepts` id
  list; Primary Concept resolves to "Delta" (title "Difference", 6/6
  Scenes), Related Concepts to "Derivative" (1/6 Scenes).
- Confirmed `NUM-LO-000001` ("Recognize Change") is the one real
  LearningObjective with `introduced_in.work_id: NUM-BOOK-000001`,
  giving a real Learning Goal sentence ("Identify whether something
  has changed and describe the difference.") and real `grade_band:
  Early`.
- Confirmed Delta (`NUM-CHR-000002`) has no `CharacterDna` record --
  Symbol honestly resolves to "Symbol not yet documented" rather than
  a fabricated value, exactly the kind of gap the PRD's "do not invent
  a learning goal silently" principle extends to.
- Confirmed the same `resolveBookConcepts()` call now agrees whether
  invoked with a precise `bookScenes` list (StoryStudio) or from a
  flat `entities` array alone (`LivingStoryCanvas`'s Story Grounding
  Card and Co-Pilot briefs) -- both resolve the same "Delta" primary
  concept for Book 1.
