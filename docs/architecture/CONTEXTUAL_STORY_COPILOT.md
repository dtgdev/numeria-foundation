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
