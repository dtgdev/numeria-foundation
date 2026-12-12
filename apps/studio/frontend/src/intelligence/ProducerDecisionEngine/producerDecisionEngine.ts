import type { CanonEntity } from "../../api";
import type { StudioSection } from "../../app/StudioRegistry";

import {
  parseIntent,
  resolveIntent,
  isBareCollectionQuery,
} from "../FrontDoor/intentResolver";
import type { FrontDoorResult, ResolvedIntent } from "../FrontDoor/intentResolver";
import { composeProducerConversation } from "../FrontDoor/producerConversation";
import type { ProducerConversation } from "../FrontDoor/producerConversation";

/**
 * v7.15.0 -- "Producer Decision Engine". The user's own framing: the
 * Producer had become intelligent enough to *route*, but every route
 * lived as its own scattered branch -- one in `intentResolver.ts`
 * (classification), a second set inside `FrontDoor.tsx`'s own
 * `runIntent()` (which of five different `if`s to take), a third
 * inside `resolveHeroWorkflow`/`resolveBookWorkflow` (resume-before-
 * create ranking, v7.14.0), a fourth inside `producerConversation.ts`
 * (how to say it). None of that logic was wrong -- every real fact it
 * used was already true and already tested -- but nothing *named* the
 * sequence, and a second real entry point (a voice interface, a
 * scheduled digest, anything besides this one text box) would have
 * had to re-derive it from scratch by reading five files.
 *
 * This module is that sequence, named and typed, over the PRD's own
 * six questions. Nothing below recomputes a fact another resolver
 * already owns -- `decide()` is a thin, pure orchestrator that calls
 * the same functions `FrontDoor.tsx` already called, in the same
 * order, and returns one typed `DecisionOutcome` instead of five
 * scattered `return`/`navigate()` statements. `FrontDoor.tsx` is
 * refactored (this same release) to call `decide()` once and switch
 * on `outcome.kind` -- see that file's own `runIntent()` for the
 * wiring. Verified byte-for-byte behavior-equivalent against every
 * pre-existing case via a real-data trace (see this release's docs);
 * the two intentional behavior changes are both scoped and named
 * below.
 *
 * ## The six questions, mapped to real code
 *
 * 1. **What is the user trying to do?** `parseIntent()`
 *    (`intentResolver.ts`, unchanged) -- a bounded, enumerable verb
 *    vocabulary (resume/continue, create-by-asking-for-a-name,
 *    find/browse, ask, publish, "what's blocked", "what's next").
 * 2. **What is the subject?** Also `parseIntent()` -- name/filter
 *    extraction is already fused into the same pass as step 1 in this
 *    codebase (see `intentResolver.ts`'s own docs on why splitting
 *    verb-detection and name-extraction into two full passes over the
 *    same string was never worth the duplication). This engine treats
 *    that as one combined step, honestly, rather than pretending they
 *    run as two separate calls they don't.
 * 3. **Does related work already exist?** `resolveIntent()`
 *    (`intentResolver.ts`, unchanged) -- real Canon search
 *    (`findEntitiesByNameAnyType`), never a fabricated match.
 * 4. **Is there unfinished work? Resume or create.**
 *    `resolveHeroWorkflow()`/`resolveBookWorkflow()`, called *inside*
 *    step 3 by `characterToItem()`/`bookToItem()` -- this is exactly
 *    v7.14.0's "Resume Existing Work Before Creating New Work" ladder,
 *    unchanged and reused, not reimplemented. A bare Character name
 *    already resumes real unfinished Book work before this engine
 *    exists; this step is a name for something already true.
 * 5. **Is the request blocked?** Realized this release as: every
 *    `WorkflowRecommendation.reason` this app already computes
 *    honestly *is* the guidance sentence ("Journey Through Space
 *    needs your attention next. Chapter 4 still needs illustration.")
 *    -- previously discarded the instant a single-match result
 *    auto-navigated (`goToTask()` never saw it). `decide()` now
 *    always carries that real reason through as `guidance` on a
 *    `navigate` outcome, so the destination surface can say it instead
 *    of silently teleporting. A second, larger form of this question
 *    -- proactively refusing "Animate this" when Voice genuinely isn't
 *    authored yet, the PRD's own "Animation needs voice" example --
 *    is declined this release: the one real cross-department
 *    dependency graph for that already exists
 *    (`characterProductionLadder.ts`'s `blockedReason`/
 *    `blockedByStepKey`), but computing it requires the same
 *    relationship-neighbor traversal pipeline `CharacterStudio.tsx`
 *    assembles component-side (`computeReadiness()`'s
 *    bonds/storyAppearances/artworks/voiceLines/animationCompleteness
 *    inputs) -- reimplementing that pipeline headless inside this
 *    lightweight, `entities`-array-only module would be a second,
 *    independent calculation of the same facts, exactly the kind of
 *    duplication this whole engine exists to end. Real, scoped,
 *    future work -- see docs/architecture/PRODUCER_DECISION_ENGINE.md.
 * 6. **What is the best experience?** The `DecisionOutcome` union
 *    below -- exactly three shapes (`navigate`, `answer`, `clarify`),
 *    the PRD's own "not ten different outcomes" instruction taken
 *    literally. The PRD's fourth outcome ("perform the action
 *    automatically") is real in this app today in exactly one place
 *    -- fetching real Release Ceremony readiness after a
 *    `PUBLISH_READINESS` question -- and is carried as `followUp`
 *    metadata on an `answer` outcome rather than invented as a fourth
 *    top-level kind with no other member.
 */

export type DecisionOutcome =
  | {
      kind: "navigate";
      section: StudioSection;
      entityId: string | null;
      /** True for a bare, unfiltered, unnamed collection query
       * ("characters", "show me all books") -- the destination is
       * that domain's real gallery view, not one entity. Reuses
       * v7.12.0's "Gallery Navigation" routing verbatim. */
      openGallery: boolean;
      /** Step 5's real guidance sentence -- the already-computed
       * `WorkflowRecommendation.reason`/`FrontDoorResultItem.detail`
       * this destination was chosen for. `null` only for pure
       * department/gallery navigation, which names no single entity
       * to explain. Never fabricated, never re-derived a second way. */
      guidance: string | null;
    }
  | {
      kind: "answer" | "clarify";
      result: FrontDoorResult;
      conversation: ProducerConversation | null;
      /** Present only for a real `PUBLISH_READINESS` question -- this
       * app's one existing "perform the action automatically" case
       * (fetching real Release Ceremony readiness). `FrontDoor.tsx`
       * (or any future caller) is expected to make that real backend
       * call itself; this engine stays synchronous and never performs
       * network I/O. */
      followUp: "release-readiness" | null;
    };

export interface DecisionContext {
  entities: CanonEntity[];
  /** The previously *resolved* intent, if any -- passed straight
   * through to `parseIntent()` for the same bare-filter-refinement
   * contextual follow-up (`intentResolver.ts`'s own v7.8.0 §17
   * mechanism) that already existed. */
  previousIntent: ResolvedIntent | null;
}

export interface Decision {
  intent: ResolvedIntent;
  outcome: DecisionOutcome;
}

/** Steps 1+2: classify the request and its subject. Exported
 * separately (not just inlined into `decide()`) so a caller that
 * needs the raw `ResolvedIntent` on its own -- `FrontDoor.tsx`'s
 * contextual bare-filter-refinement state, for instance -- doesn't
 * have to re-run `decide()` a second time to get it. */
export function classify(rawInput: string, previousIntent: ResolvedIntent | null): ResolvedIntent {
  return parseIntent(rawInput, previousIntent);
}

/** The full six-step sequence in one call. Pure and synchronous --
 * exactly like every resolver it calls, this is a function of
 * already-loaded `entities` and the raw text, never a new Canon read
 * and never network I/O. */
export function decide(rawInput: string, context: DecisionContext): Decision {
  const intent = classify(rawInput, context.previousIntent);
  const outcome = decideOutcome(intent, context.entities);
  return { intent, outcome };
}

/** Steps 3-6 given an already-classified intent -- split out from
 * `decide()` so a caller that already has a `ResolvedIntent` in hand
 * (a clicked disambiguation chip, a re-run filter) can skip
 * reclassifying text that was never typed. */
export function decideOutcome(intent: ResolvedIntent, entities: CanonEntity[]): DecisionOutcome {
  // Step 6, department shape: a bare Studio/department name is pure
  // navigation -- no entity search, no Producer conversation. Reuses
  // v7.11.0's `detectDepartment`/`OPEN_DEPARTMENT` routing verbatim.
  if (intent.type === "OPEN_DEPARTMENT") {
    return { kind: "navigate", section: intent.section, entityId: null, openGallery: false, guidance: null };
  }

  // Step 6, gallery shape: a bare, unfiltered, unnamed collection
  // query -- v7.12.0's "Gallery Navigation" routing, verbatim (only
  // Characters/Books have a real browsable gallery destination today;
  // see `isBareCollectionQuery`'s own docs for why Artwork/Animation
  // aren't reachable here).
  if (intent.type === "LIST" && isBareCollectionQuery(intent)) {
    const section: StudioSection = intent.domain === "CHARACTER" ? "characters" : "books";
    return { kind: "navigate", section, entityId: null, openGallery: true, guidance: null };
  }

  // Steps 3+4: real Canon search, with v7.14.0's resume-before-create
  // ranking already folded in (see `characterToItem`/`bookToItem`
  // inside `resolveIntent`).
  const resolved = resolveIntent(intent, entities);

  // Step 6, single-real-match shape: "You never navigate Numeria.
  // Numeria navigates you" (v7.11.0), unchanged -- except WHO_IS
  // (v7.15.0's own addition) is deliberately excluded here. That's
  // the concrete fix this release makes to the PRD's own worked
  // example: "Vector" (ENTITY_LOOKUP/CONTINUE, an implicit resume
  // request) still auto-navigates on a single match; "Who is Vector?"
  // (WHO_IS, an explicit question) never does, even when it resolves
  // to the exact same entity -- it answers in place instead. Step 5's
  // guidance is carried through here: `resolved.items[0].detail` is
  // the same real `WorkflowRecommendation.reason` string this app
  // already computed, not re-derived.
  if (
    (intent.type === "ENTITY_LOOKUP" || (intent.type === "CONTINUE" && Boolean(intent.targetName))) &&
    resolved.items.length === 1 &&
    // Canon-Safe Story Workspace: an ambiguous-ID integrity row is
    // shown, never navigated to.
    resolved.items[0].selectable !== false
  ) {
    const item = resolved.items[0];
    // v8.1.0 -- "Entity-First Search & Intelligent Resume Workflow".
    // A single real-entity match (a named ENTITY_LOOKUP, or a
    // CONTINUE that named a real target -- never the bare
    // "what should I work on next" CONTINUE, which keeps its
    // original work-item deep-link routing below unchanged) always
    // lands on that entity's own home Workspace, not the deep task
    // inside it (`item.targetSection`/`item.targetEntityId`, the
    // *destination* v7.11.0-v7.15.0 used to jump straight to). The
    // spec's Core Principle is that search always resolves to the
    // entity itself -- every field, every draft, every relationship
    // -- never just the one task the recommendation engine currently
    // points at. Step 5's real guidance sentence is still carried
    // through unchanged via `guidance`, so the destination surface
    // still says exactly what to do next; it just says it from the
    // entity's own home rather than teleporting past it.
    // `item.entityKind` is guaranteed non-null here -- this branch
    // only ever sees `characterToItem`/`bookToItem` results.
    const section: StudioSection = item.entityKind === "Book" ? "books" : "characters";
    return {
      kind: "navigate",
      section,
      entityId: item.id,
      openGallery: false,
      guidance: item.detail || null,
    };
  }

  // Everything else answers in place. `clarify` names the one real
  // case where the answer itself is a choice the creator has to make
  // (a genuine name collision -- see `findEntitiesByNameAnyType`'s
  // own docs on when this Canon actually produces one); every other
  // shape (aggregate counts, a single narrated match, "what's next",
  // "what's blocked", publish-readiness, "nothing found") is a plain
  // `answer`. Both share the same real `FrontDoorResult`/
  // `ProducerConversation` presentation layer this app already had --
  // this engine only decides *which* of the two the caller should
  // treat it as, never how to render either.
  const conversation = composeProducerConversation(intent, resolved, entities);
  const isGenuineAmbiguity =
    (intent.type === "ENTITY_LOOKUP" ||
      intent.type === "WHO_IS" ||
      intent.type === "CONTINUE" ||
      intent.type === "PUBLISH_READINESS") &&
    resolved.items.length > 1;
  const followUp: "release-readiness" | null =
    intent.type === "PUBLISH_READINESS" &&
    resolved.items.length === 1 &&
    resolved.items[0].selectable !== false
      ? "release-readiness"
      : null;

  return {
    kind: isGenuineAmbiguity ? "clarify" : "answer",
    result: resolved,
    conversation,
    followUp,
  };
}
