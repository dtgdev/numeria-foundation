# Producer Truth Engine (v7.7.0)

## What shipped

The PRD's core claim: showing "Story written 0/6" next to "Illustrations 6/6" side by side is technically correct per-subsystem but produces "an impossible mental model" for a first-time creator. This release adds a reconciliation layer -- the Truth Engine -- between the existing `WorkflowRecommendation` contract (`src/workflow/types.ts`, already the one shared "what's next" signal every Studio and the Producer read from) and the two FrontDoor surfaces that displayed its raw milestones: the Producer card and the Continue Creating list.

**New module: `src/intelligence/ProductionTruth/productionTruth.ts`**

One entry point, `resolveProductionTruth(kind: WorkKind, rec: WorkflowRecommendation): ProductionTruth`, doing three real things:

1. **Human stage summary.** One sentence per real `actionId` ("Writing hasn't started.", "Illustrations are underway.", "Almost ready to publish.", etc.) -- a closed, enumerable switch over every `actionId` any resolver in `src/workflow/` emits today, with an honest `default: return rec.title` fallback for anything not yet named, never a blank line.
2. **Human milestone labels.** A one-entry rename table (`"Saved to Canon"` -> `"Safe"`, with the detail line rewritten to `"Everything you've completed is saved."` / `"Not yet saved to Canon."`) -- the PRD's own worked example. Every other milestone label in this codebase was already plain language from earlier releases, so the table stays small rather than inventing renames nothing asked for.
3. **Contradiction detection, Book only.** Compares the real counts already encoded in the "Story written" and "Chapters illustrated" milestone `detail` strings (parsed via a small `parseCount()` regex, never recomputed from Canon). When illustrated count exceeds written count, returns a single human sentence instead of two disagreeing numbers, and flips `confidence` from `"confirmed"` to `"needs-review"`.

**Wired into `src/intelligence/FrontDoor/FrontDoor.tsx`:**

- Producer card: a `topTruth` memo calls `resolveWorkflow()` (the same call `producerCard` already makes) then `resolveProductionTruth()`. When `topTruth.contradiction` exists, the card's headline becomes the contradiction's message instead of the normal headline, and a `"Needs review"` badge (`.producer-confidence-review`) appears. When there's no contradiction and the top item is complete, a `"Confirmed"` badge (`.producer-confidence-ok`) appears instead.
- Continue Creating: each card now renders `truth.stageSummary` (one line) plus, when a contradiction exists, an inline `"Needs review"` badge (`.front-door-continue-review-badge`) -- replacing the v7.6.0 raw milestone `<ul>` dump that showed every milestone's own `done`/`detail` side by side.

## Verification

- `npx tsc -b --force` in `apps/studio/frontend`: clean, no errors.
- CSS brace balance: 48 open / 48 close in `FrontDoor.css`.
- className cross-reference: all five new classes (`producer-confidence`, `producer-confidence-review`, `producer-confidence-ok`, `front-door-continue-truth`, `front-door-continue-review-badge`) present in both `FrontDoor.tsx` and `FrontDoor.css`.
- CSS custom property fallbacks verified real against `tokens.css`: `--numeria-success-text` (`#027a5c`), `--numeria-success-bg` (`#e1fbf3`), `--numeria-warning-text` (`#85550d`), `--numeria-warning-bg` (`#fff8e9`) -- fallback hex values in the new CSS now match the real token values exactly.

**Real-data trace (Detective Derivative, `NUM-BOOK-000001`):** today's actual Canon has 0/6 chapters with written prose (`Scene.draft` empty for all six scenes) but 6/6 chapters with a published `ArtworkTake` -- the exact contradiction shape the PRD's own worked example describes, not a hypothetical.

Tracing the code path: `resolveMilestones()` in `bookExperience.ts` produces milestone `"Story written"` with `detail: "0/6 chapters"` and `"Chapters illustrated"` with `detail: "6/6"`. `resolveBookWorkflow()` (`bookWorkflow.ts`) passes these through unmodified into `WorkflowRecommendation.milestones`, with `actionId: "book.write"` (since `resolveNextStep()`'s ladder already checks unwritten chapters before unillustrated ones -- the single next-step recommendation was already correct before this release; only the display layer was confusing).

`resolveProductionTruth("book", rec)` then: parses `storyCount = 0`, `illustratedCount = 6` from those two detail strings; `detectBookContradiction()` sees `illustratedCount (6) > storyCount (0)` with `storyCount === 0`, returning `{ message: "Illustrations already exist for chapters that don't have their story written yet. We'll continue by finishing the story." }`; `confidence` becomes `"needs-review"`; `composeStageSummary()` returns `"Writing hasn't started."` for `actionId: "book.write"` with `storyCount === 0`.

Result: the Producer card's headline shows the contradiction sentence with a "Needs review" badge instead of the normal headline; the Continue Creating card for Detective Derivative shows "Writing hasn't started." with an inline "Needs review" badge, instead of the old raw "Story 0/6" / "Illustrations 6/6" milestone list. A first-time creator sees one explanation, not two disagreeing numbers.

## Declined / scoped out (with reasons)

- **Hero contradiction detection.** Hero's milestone set (Portrait published / Voice authored / Appears in a story, from `heroWorkflow.ts`) carries no forward-dependency relationship in this data model -- there's no real "impossible" combination to detect. Building a check here would mean inventing a contradiction pattern with no underlying data signal. Declined.
- **Three-value confidence scale (`Confirmed` / `Likely` / `Needs review`).** This release implements only the two deterministic ends, `"confirmed" | "needs-review"`. No real data source in this codebase produces a probabilistic middle state -- a fabricated "Likely" would be UI theater, not a real signal.
- **Dedicated `[Review]` action/screen.** The PRD's mockup shows two buttons, `[Review]` and `[Continue]`. This release surfaces the contradiction explanation inline (in the headline and as a badge) but does not add a second button pointing to a nonexistent dedicated review screen -- that would be fabricated UI. Future work if a real review surface is scoped.
- **Advanced-mode raw milestone/validation/Canon-diagnostics reveal.** The PRD describes a full "Advanced mode" exposing raw Canon IDs, validation codes, and the dependency graph. FrontDoor's existing `producer-advanced` toggle (from earlier releases) already reveals the "why" and the real production-plan completion percent; this release does not add a new, separate raw-data panel beyond that existing surface.
- **New Canon reads or a new confidence/staleness signal source.** Per this project's standing discipline, the Truth Engine is a pure function over the already-computed `WorkflowRecommendation` -- it does not read Canon directly, and it does not invent a "staleness" detector, since no timestamp signal exists to honestly back one for this data shape.

## Files changed

- `apps/studio/frontend/src/intelligence/ProductionTruth/productionTruth.ts` (new)
- `apps/studio/frontend/src/intelligence/ProductionTruth/index.ts` (new, barrel export)
- `apps/studio/frontend/src/intelligence/FrontDoor/FrontDoor.tsx` (Producer card + Continue Creating card wiring)
- `apps/studio/frontend/src/intelligence/FrontDoor/FrontDoor.css` (`.producer-confidence*`, `.front-door-continue-truth`, `.front-door-continue-review-badge`)
- `docs/architecture/PRODUCER_TRUTH_ENGINE.md` (new, this file)
