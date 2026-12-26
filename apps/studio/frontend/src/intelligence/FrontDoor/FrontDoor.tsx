import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useAuth, useStudio } from "../../hooks";
import { navigate } from "../../app/router";
import { duplicateIdPaths, productionsByBookId, resolveDraftInventory, resolveWorkflow } from "../../workflow";
import { similarTitleIds } from "../../workflow/canonSafeSelection";
import DuplicateIdTile from "../../components/integrity/DuplicateIdTile";
import BookIdentityMeta from "../../components/integrity/BookIdentityMeta";
import { recordCanonDiagnostic, recordResumeTie } from "../../diagnostics/canonDiagnostics";
import type { WorkInProgress } from "../../workflow";
import {
  getProductionPlan,
  getReleaseReadiness,
} from "../../api/productionStudio";
import type { ProductionPlan, ReleaseReadiness } from "../../api/productionStudio";

import type { FrontDoorResult, FrontDoorResultItem, ResolvedIntent } from "./intentResolver";
import { composeGreeting, composeProducerCard, composeResultsSummary } from "./producerNarration";
import { composeProducerConversation, groupMatchesByType } from "./producerConversation";
import { decide } from "../ProducerDecisionEngine";
import { resolveProductionTruth } from "../ProductionTruth";
import {
  resolveTimeOfDay,
  resolveStudioHeroMoment,
  buildBookshelf,
  buildStudioUniverseWindow,
  buildStudioArtworkCarousel,
  buildStudioCast,
} from "./livingStudio";

import { Button, EmptyState } from "../../components/ui";

import "./FrontDoor.css";

/**
 * v7.3.0 -- "Intelligent Studio Front Door", redesigned v7.4.0 --
 * "One Page. One Producer. One Next Step." The page is now exactly
 * the four sections the PRD names and nothing else: the intent bar,
 * one Producer recommendation, a simplified Continue Creating list,
 * and Results that only appear after asking something. Both releases
 * share the same discipline: every answer comes from the same Canon
 * graph and the same deterministic resolvers (`src/workflow/`,
 * `intentResolver.ts`) every Studio already reads from -- never a
 * second, independent calculation, never a fabricated percentage or
 * time estimate.
 *
 * v7.9.0 -- "Living Creative Studio". Product feedback: the page had
 * "Google simplicity" but not "Numeria soul" -- "Google's product is
 * search. Numeria's product is imagination." This release keeps
 * every one of the four sections above completely unchanged in
 * structure and data flow, and adds atmosphere around them: a real
 * time-of-day background (the creator's own clock), the active
 * production's real published artwork as a Hero Moment, a real
 * bookshelf of the creator's own Books, a compact real Universe
 * Window, an ambient carousel of real recently-published artwork,
 * and a quiet strip of real character portraits -- all resolved by
 * the new presentation-only `livingStudio.ts`, which itself reuses
 * `dashboardProfile.ts`'s already-shipped Universe Statistics/Recent
 * Artwork Gallery/Character Carousel/Hero Artwork resolvers rather
 * than recomputing any of those aggregates a second way. See this
 * release's Declined section in
 * docs/architecture/LIVING_CREATIVE_STUDIO.md for what a literal
 * "sketches pinned on the wall, brushes, coffee mug" illustrated
 * studio room would require that this Canon has no real asset
 * category for yet.
 *
 * What this release deliberately is NOT (unchanged from v7.3.0): a
 * chat app, a free-form AI-understands-anything box, a replacement
 * for Cosmos or the existing Studio navigation, or a UI that exposes
 * the Agent Registry. The single input still resolves through
 * `intentResolver.ts` -- pattern matching over a bounded, enumerable
 * vocabulary, then real computation over already-loaded Canon data.
 *
 * Mounted at `/` by `AppRouter.tsx` (see `app/router.ts`) --
 * `/universe` remains a first-class, undiminished path straight to
 * the Cosmos experience.
 */
export default function FrontDoor() {
  const { entities, loading, error, loadStudio, selectEntity, requestGalleryEntry } = useStudio();
  // v7.6.0 -- "The Producer's Voice". The real signed-in user's first
  // name, when one exists -- `AuthContext`'s own `UserSummary.
  // display_name` (never a hardcoded name). `null` while loading or
  // signed out, so the greeting stays unaddressed rather than guessing.
  const { user, status: authStatus } = useAuth();
  const userName = authStatus === "signed-in" ? (user?.display_name ?? null) : null;

  const [input, setInput] = useState("");
  const [lastIntent, setLastIntent] = useState<ResolvedIntent | null>(null);
  const [result, setResult] = useState<FrontDoorResult | null>(null);
  const [readiness, setReadiness] = useState<{ item: FrontDoorResultItem; readiness: ReleaseReadiness } | null>(null);
  const [enrichmentBusy, setEnrichmentBusy] = useState(false);

  // v7.4.0 -- "Progress Philosophy: do not show meaningless
  // percentages." Real production percent/readiness are still fetched
  // from the same canonical backend endpoints v7.3.0 established, but
  // now only ever rendered inside a Progressive Disclosure toggle --
  // never in the default Producer/Continue Creating/Results view.
  const [producerAdvancedOpen, setProducerAdvancedOpen] = useState(false);
  const [producerPlan, setProducerPlan] = useState<ProductionPlan | null>(null);
  const [producerPlanLoading, setProducerPlanLoading] = useState(false);

  const inventory = useMemo(() => resolveDraftInventory(entities), [entities]);
  const continueItems = useMemo(
    () => inventory.filter((item) => !item.complete).slice(0, 4),
    [inventory],
  );
  // v7.4.0 -- "Only one recommendation exists." The single highest-
  // priority unfinished item is the entire content of Section 2; it
  // may also appear again inside Section 3's list (the PRD's own
  // worked example does this too -- Detective Derivative is both the
  // Producer's pick and a Continue Creating card), so no de-dup here.
  const topItem: WorkInProgress | null = continueItems[0] ?? null;
  const producerCard = useMemo(
    () => (topItem ? composeProducerCard(topItem, entities, userName) : null),
    [topItem, entities, userName],
  );
  // v7.7.0 -- "Producer Truth Engine". The same `resolveWorkflow()`
  // recommendation the Producer card and Continue Creating already
  // read, reconciled into one human explanation instead of raw
  // milestone numbers -- see productionTruth.ts's own module
  // docstring for why this is a pure function over already-computed
  // data, never a new Canon read.
  const topTruth = useMemo(() => {
    if (!topItem) return null;
    const rec = resolveWorkflow(topItem.entity, entities);
    return rec ? resolveProductionTruth(topItem.kind, rec) : null;
  }, [topItem, entities]);

  // Canon-Safe Story Workspace (Phase 6): record tied hero resumes
  // shown on this page (IDs only).
  useEffect(() => {
    for (const item of continueItems) {
      if (item.entity.type !== "Character") continue;
      recordResumeTie(item.entity.id, resolveWorkflow(item.entity, entities));
    }
  }, [continueItems, entities]);
  // v7.6.0 -- unaddressed greeting for the empty ("everything caught
  // up") state -- same real time-of-day/name source, just no
  // recommendation to attach it to.
  const emptyGreeting = useMemo(() => composeGreeting(userName), [userName]);

  // v7.9.0 -- "Living Creative Studio" atmosphere. Computed once per
  // mount (the creator's own clock at the moment they opened the
  // page -- a real signal, not a live-ticking one, so the page never
  // re-renders mid-visit just because a minute passed).
  const [timeOfDay] = useState(() => resolveTimeOfDay());
  const heroMoment = useMemo(() => resolveStudioHeroMoment(topItem, entities), [topItem, entities]);
  const bookshelf = useMemo(() => buildBookshelf(inventory), [inventory]);

  // The shelf scrolls sideways. While more books are hidden to the
  // right, its right edge fades so it's clear there's more to see.
  const shelfRef = useRef<HTMLUListElement | null>(null);
  const [shelfHasMore, setShelfHasMore] = useState(false);
  const updateShelfHasMore = useCallback(() => {
    const shelf = shelfRef.current;
    if (!shelf) return;
    setShelfHasMore(shelf.scrollLeft + shelf.clientWidth < shelf.scrollWidth - 1);
  }, []);
  useEffect(() => {
    const shelf = shelfRef.current;
    if (!shelf) return;
    updateShelfHasMore();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(updateShelfHasMore);
    observer.observe(shelf);
    return () => observer.disconnect();
  }, [bookshelf, updateShelfHasMore]);
  const universeWindow = useMemo(() => buildStudioUniverseWindow(entities), [entities]);
  const artworkFrames = useMemo(() => buildStudioArtworkCarousel(entities), [entities]);
  const cast = useMemo(() => buildStudioCast(entities), [entities]);

  // v7.9.0 -- ambient carousel: a slow, purposeful crossfade, never
  // running when the visitor has asked for reduced motion, and
  // paused entirely once there's only one (or zero) real frame to
  // show -- an interval doing nothing every 24s would be pointless
  // work for no visible effect.
  const [carouselIndex, setCarouselIndex] = useState(0);
  useEffect(() => {
    if (artworkFrames.length <= 1) return undefined;
    if (typeof window === "undefined" || !window.matchMedia) return undefined;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return undefined;
    const id = window.setInterval(() => {
      setCarouselIndex((i) => (i + 1) % artworkFrames.length);
    }, 24000);
    return () => window.clearInterval(id);
  }, [artworkFrames.length]);
  const activeCarouselIndex = artworkFrames.length > 0 ? carouselIndex % artworkFrames.length : 0;

  // Canon-Safe Story Workspace (plan rev 4, Phase 3): every Production
  // per Book -- never last-one-wins. Readiness is only fetched when a
  // Book has exactly one; more than one is an integrity state.
  const productionsByBook = useMemo(() => productionsByBookId(entities), [entities]);
  // Canon-Safe Story Workspace (D2): duplicate-ID records render once,
  // as a non-openable integrity tile, in every list on this page.
  const duplicateIds = useMemo(() => duplicateIdPaths(entities), [entities]);
  const similarBookIds = useMemo(
    () => similarTitleIds(entities.filter((entity) => entity.type === "Book")),
    [entities],
  );
  const singleProductionFor = useCallback(
    (bookId: string): string | null => {
      const ids = productionsByBook.get(bookId) ?? [];
      return ids.length === 1 ? ids[0] : null;
    },
    [productionsByBook],
  );

  // v7.5.0 -- "Intelligent Task Workspace". Every Continue action from
  // the Producer now opens the single, focused Task Workspace instead
  // of raw Studio navigation -- "Studios are implementation details.
  // Tasks are the user experience." Reuses the same
  // selectEntity()-then-navigate() convention the pre-v7.5.0 `goTo`
  // helper used (see `app/router.ts`'s own docstring on how entity
  // focus is carried); only the destination path changes, from
  // `/<section>` (full Studio chrome) to `/task/<section>` (the
  // lighter Task Workspace shell hosting the same Studio content).
  //
  // Scoped to Front Door's own Continue actions only this release --
  // every in-Studio "Continue" card (`WhatsNextCard`/
  // `ProductionMissionCard`, rendered inside Character Studio, Book
  // Studio, Animation Studio, ...) still opens its target Studio
  // directly, unchanged. Rewiring those project-wide would mean
  // auditing every one of those mount points for a "workspace inside
  // a workspace" nesting risk (a Task Workspace opened from inside
  // Character Studio's own WhatsNextCard, for instance, still needs a
  // real "Back to Producer" exit) -- real work this release doesn't
  // do. Front Door is the one surface the PRD's "Continue Means
  // Continue" flow actually describes end to end (Front Door ->
  // Producer -> Task Workspace -> Producer), so it's the one wired
  // this release; see docs/architecture/INTELLIGENT_TASK_WORKSPACE.md's
  // Declined section.
  const goToTask = useCallback(
    (section: FrontDoorResultItem["targetSection"], entityId: string | null) => {
      selectEntity(entityId);
      navigate(`/task/${section}`);
    },
    [selectEntity],
  );

  // v7.15.0 -- "Producer Decision Engine". `runIntent` used to be five
  // separate branches, each re-deriving its own slice of the six-step
  // sequence (department check, gallery check, real Canon search,
  // single-match auto-navigate, then fall-through state for
  // everything else). All five now come from one call to `decide()`
  // (`../ProducerDecisionEngine`) -- the exact same
  // `parseIntent`/`resolveIntent`/`isBareCollectionQuery` calls, in
  // the exact same order, just named and typed in one place instead
  // of scattered across this component. Verified behavior-identical
  // for every pre-existing case via a real-data trace (see this
  // release's docs); the two intentional changes -- WHO_IS answers in
  // place instead of auto-navigating on a single match, and Step 5's
  // real `guidance` string is now threaded through on every
  // `navigate` outcome instead of being silently discarded -- are
  // both scoped and explained in `producerDecisionEngine.ts`'s own
  // module docstring.
  const runIntent = useCallback(
    (text: string) => {
      const { intent, outcome } = decide(text, { entities, previousIntent: lastIntent });

      if (outcome.kind === "navigate") {
        // Gallery shape (v7.12.0): open the domain's real gallery
        // view rather than one entity.
        if (outcome.openGallery) {
          if (outcome.section === "characters") {
            requestGalleryEntry();
          }
          navigate(`/${outcome.section}`);
          return;
        }
        // Department shape (v7.11.0): pure Studio navigation, full
        // chrome -- no entity focus to carry.
        if (outcome.entityId === null) {
          navigate(`/${outcome.section}`);
          return;
        }
        // Single-real-match shape: the same real Task Workspace
        // navigation Continue Creating/My Drafts already use.
        goToTask(outcome.section, outcome.entityId);
        return;
      }

      // "answer" | "clarify": render in place, unchanged from before
      // this refactor.
      for (const item of outcome.result.items) {
        if (item.tieChoiceIds && item.tieChoiceIds.length > 0) {
          recordCanonDiagnostic("ambiguous_resume", [item.id, ...item.tieChoiceIds], "hero_resume_tie");
        }
      }
      if (outcome.kind === "clarify") {
        // Phase 6 diagnostics: candidate IDs and intent type only.
        recordCanonDiagnostic(
          "ambiguous_search",
          outcome.result.items.map((item) => item.id),
          `${intent.type} ${outcome.result.items.length} candidates`,
        );
      }
      setLastIntent(intent);
      setResult(outcome.result);
      setReadiness(null);
      if (outcome.followUp === "release-readiness" && outcome.result.items[0]) {
        const item = outcome.result.items[0];
        const productionId = singleProductionFor(item.id);
        if (productionId) {
          setEnrichmentBusy(true);
          void getReleaseReadiness(productionId)
            .then((r) => setReadiness({ item, readiness: r }))
            .catch(() => setReadiness(null))
            .finally(() => setEnrichmentBusy(false));
        }
      }
    },
    [entities, lastIntent, singleProductionFor, goToTask, requestGalleryEntry],
  );

  const handleSubmit = useCallback(() => {
    if (!input.trim()) return;
    runIntent(input);
  }, [input, runIntent]);

  const handleChip = useCallback(
    (text: string) => {
      setInput(text);
      runIntent(text);
    },
    [runIntent],
  );

  const handleContinueItem = useCallback(
    (item: WorkInProgress) => {
      goToTask(item.deepLink.section, item.deepLink.entityId ?? item.entity.id);
    },
    [goToTask],
  );

  const handleResultAction = useCallback(
    (item: FrontDoorResultItem) => {
      goToTask(item.targetSection, item.targetEntityId);
    },
    [goToTask],
  );

  const toggleProducerAdvanced = useCallback(() => {
    setProducerAdvancedOpen((open) => !open);
    if (!producerAdvancedOpen && !producerPlan && topItem?.kind === "book") {
      const productionId = singleProductionFor(topItem.entity.id);
      if (productionId) {
        setProducerPlanLoading(true);
        void getProductionPlan(productionId)
          .then(setProducerPlan)
          .catch(() => setProducerPlan(null))
          .finally(() => setProducerPlanLoading(false));
      }
    }
  }, [producerAdvancedOpen, producerPlan, topItem, singleProductionFor]);

  // v7.4.0 -- when the Producer's own recommendation names a query
  // that produced a LIST result, replace the intentResolver's
  // structural summary with the natural-language one; every other
  // intent type's `result.summary` is already a plain sentence
  // (`intentResolver.ts` was written that way from the start), so it
  // renders unchanged.
  const resultsSummary =
    lastIntent?.type === "LIST" && result?.kind === "list"
      ? composeResultsSummary(
          result.items,
          lastIntent.domain === "CHARACTER" ? "character" : "book",
        ) ?? result.summary
      : (result?.summary ?? "");

  // v7.8.0 -- "Producer Conversation". Reads the very same
  // `lastIntent`/`result`/`entities` this page already computed for
  // the plain results list -- never a second, disagreeing
  // calculation. `null` for every case this release doesn't cover
  // (filtered lists, WHAT_TO_WORK_ON, BLOCKERS, PUBLISH_READINESS,
  // UNRECOGNIZED, zero-item results); the existing plain rendering
  // below is the unchanged fallback for those.
  //
  // Bugfix (post-v7.10.0) -- this `useMemo`, and `resultsSummary`
  // above it, used to sit *after* the `if (loading)` / `if (error)`
  // early returns below. Every hook must run unconditionally on
  // every render (Rules of Hooks) -- with the early returns above
  // this one, React skipped this `useMemo` entirely on the loading/
  // error renders, then called it once data arrived, producing
  // "Rendered more hooks than during the previous render." Moving
  // both above the early returns fixes the hook-count mismatch;
  // neither depends on anything the early returns would have
  // guarded (`lastIntent`/`result`/`entities` are all already
  // available at this point in every render).
  const conversation = useMemo(
    () => composeProducerConversation(lastIntent, result, entities),
    [lastIntent, result, entities],
  );

  if (loading) {
    return (
      <div className="front-door-state" role="status">
        <p className="front-door-mark">Numeria</p>
        <p className="front-door-message">Checking where you left off&hellip;</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="front-door-state front-door-state-error" role="alert">
        <p className="front-door-mark">Numeria</p>
        <p className="front-door-message">I couldn&rsquo;t load the universe.</p>
        <div className="front-door-actions">
          <Button onClick={() => void loadStudio()}>Try Again</Button>
          <Button variant="secondary" onClick={() => navigate("/studio")}>
            Enter Studio
          </Button>
        </div>
      </div>
    );
  }

  const suggestedPrompts = buildSuggestedPrompts(topItem);

  return (
    <div className={`front-door front-door-time-${timeOfDay}`}>
      <header className="front-door-header">
        <p className="front-door-mark">
          {/* The same "N" tile as the Studio's sidebar, so the front door
              and the Studio read as one product (Studio review). */}
          <span className="front-door-mark-icon" aria-hidden="true">
            N
          </span>
          Numeria
        </p>
        <p className="front-door-persona">Your Creative Producer</p>
        <p className="front-door-tagline">Come in. Let&rsquo;s create something beautiful together.</p>
      </header>

      {/* v7.9.0 -- "Characters quietly inhabit the studio... none are
          interactive." A small strip of real published character
          portraits -- decorative only, never a second navigation
          surface (Character Library already is that). Empty until
          real portraits exist; never a placeholder cast. */}
      {cast.length > 0 && (
        <div className="front-door-cast" aria-hidden="true">
          {cast.map((member) => (
            <div key={member.id} className="front-door-cast-member">
              <img src={member.imageUrl} alt="" loading="lazy" />
              <span className="front-door-cast-name">{member.name}</span>
            </div>
          ))}
        </div>
      )}

      {/* v7.9.0 -- "The Search Box becomes the Studio Desk." Same
          input, same Ask button, same suggested-question chips
          (still the real, dynamic `buildSuggestedPrompts` list) --
          only the surrounding frame changed. */}
      <div className="front-door-desk">
        <div className="front-door-input-row">
          <input
            type="text"
            className="front-door-input"
            placeholder="Tell Numeria what you want..."
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") handleSubmit();
            }}
            aria-label="Tell Numeria what you want"
          />
          <Button onClick={handleSubmit}>Ask</Button>
        </div>

        <div className="front-door-chips" role="list" aria-label="Suggested questions">
          {suggestedPrompts.map((prompt) => (
            <button
              key={prompt}
              type="button"
              className="front-door-chip"
              role="listitem"
              onClick={() => handleChip(prompt)}
            >
              {prompt}
            </button>
          ))}
        </div>
      </div>

      {/* Section 2 -- Producer Recommendation. Exactly one, always
          present when there's real unfinished work; a single calm
          "everything is ready" line when there isn't. Never a second
          competing card. */}
      <section className="producer-card" aria-label="Your Producer">
        {/* v7.9.0 -- Hero Moment: the active production's own real
            published art (a Character's portrait or a Book's latest
            scene illustration) -- never shown when none exists yet. */}
        {heroMoment && (
          <img className="producer-hero-moment" src={heroMoment.imageUrl} alt={heroMoment.alt} />
        )}
        <span className="producer-kicker">Your Producer</span>
        {topItem && producerCard ? (
          <>
            <p className="producer-greeting">{producerCard.greeting}</p>
            {topTruth?.contradiction && (
              <span className="producer-confidence producer-confidence-review">Needs review</span>
            )}
            {!topTruth?.contradiction && topItem.complete && (
              <span className="producer-confidence producer-confidence-ok">Confirmed</span>
            )}
            <p className="producer-headline">
              {topTruth?.contradiction ? topTruth.contradiction.message : producerCard.headline}
            </p>
            <p className="producer-next">
              {producerCard.next} {producerCard.prompt}
            </p>
            <Button className="producer-continue" variant="accent" onClick={() => handleContinueItem(topItem)}>
              Continue
            </Button>
            <button
              type="button"
              className="producer-advanced-toggle"
              onClick={toggleProducerAdvanced}
              aria-expanded={producerAdvancedOpen}
            >
              {producerAdvancedOpen ? "Hide advanced ▾" : "Advanced ▸"}
            </button>
            {producerAdvancedOpen && (
              <div className="producer-advanced">
                <p className="producer-advanced-why">{producerCard.why}</p>
                {producerPlanLoading && <p className="producer-advanced-loading">Checking on that for you&hellip;</p>}
                {producerPlan && (
                  <p className="producer-advanced-detail">
                    {producerPlan.completion_percent}% of the real production plan is complete.
                  </p>
                )}
              </div>
            )}
          </>
        ) : (
          <>
            <p className="producer-greeting">{emptyGreeting}</p>
            <p className="producer-headline">
              Everything is caught up. Ask Numeria to start something new.
            </p>
          </>
        )}
      </section>

      {/* Section 4 -- Results. Only appears after asking something;
          the Producer's own voice narrates the answer above the
          list, but this is commentary on the answer, not a second
          competing recommendation -- there is no second Continue
          button attached to it. */}
      {result && (
        <section className="front-door-results" aria-live="polite">
          {conversation ? (
            <div className="producer-conversation">
              {conversation.lines.map((line, index) => (
                <p key={index} className="producer-conversation-line">
                  {line}
                </p>
              ))}
              {conversation.checklist && (
                <ul className="producer-conversation-checklist">
                  {conversation.checklist.map((milestone) => (
                    <li
                      key={milestone.label}
                      className={milestone.done ? "checklist-done" : "checklist-pending"}
                    >
                      <span className="checklist-mark" aria-hidden="true">
                        {milestone.done ? "✓" : "○"}
                      </span>
                      {milestone.label}
                    </li>
                  ))}
                </ul>
              )}
              {conversation.matches && (
                <div className="producer-conversation-options" role="list" aria-label="Matches">
                  {/* v8.1.0 -- "Entity-First Search". Grouped by real
                      entity type (Characters/Books) with a header --
                      only shown when there's genuinely more than one
                      group, so a same-type disambiguation ("two
                      Characters named X") still renders as the
                      original flat chip row. */}
                  {(() => {
                    const groups = groupMatchesByType(conversation.matches!);
                    const showHeaders = groups.length > 1;
                    return groups.map((group, groupIndex) => (
                      <div
                        key={group.label ?? `group-${groupIndex}`}
                        className="producer-conversation-match-group"
                      >
                        {showHeaders && group.label && (
                          <div className="producer-conversation-group-label">{group.label}:</div>
                        )}
                        <div className="producer-conversation-match-chips">
                          {group.items.map((match) =>
                            match.disabled ? (
                              // Canon-Safe Story Workspace: duplicate-ID
                              // integrity row -- shown, never clickable.
                              <span
                                key={`ambiguous-${match.id}`}
                                className="front-door-chip front-door-chip-disabled"
                                role="listitem"
                                aria-disabled="true"
                                title={match.warnings?.join(" · ")}
                              >
                                {match.name}
                                {match.subtitle ? ` — ${match.subtitle}` : ""}
                                {match.warnings && match.warnings.length > 0
                                  ? ` — ${match.warnings.join(" · ")}`
                                  : ""}
                              </span>
                            ) : (
                              <button
                                key={match.id}
                                type="button"
                                className="front-door-chip"
                                role="listitem"
                                title={match.warnings?.join(" · ")}
                                onClick={() =>
                                  match.openItem
                                    ? handleResultAction(match.openItem)
                                    : handleChip(match.chipText)
                                }
                              >
                                {match.name}
                                {match.subtitle ? ` — ${match.subtitle}` : ""}
                                {match.warnings && match.warnings.length > 0
                                  ? ` — ${match.warnings.join(" · ")}`
                                  : ""}
                              </button>
                            ),
                          )}
                        </div>
                      </div>
                    ));
                  })()}
                </div>
              )}
              {conversation.segments && (
                <div className="producer-conversation-options" role="list" aria-label="Refine">
                  {conversation.segments.map((segment) => (
                    <button
                      key={segment.label}
                      type="button"
                      className="front-door-chip"
                      role="listitem"
                      onClick={() => handleChip(segment.chipText)}
                    >
                      {segment.label} ({segment.count})
                    </button>
                  ))}
                </div>
              )}
              {conversation.bookRows && (
                <ul className="producer-conversation-book-rows">
                  {conversation.bookRows.map((row) => (
                    <li key={row.id} className="producer-conversation-book-row">
                      <div className="producer-conversation-book-copy">
                        <span className="front-door-result-title">{row.title}</span>
                        <span className="front-door-result-detail">{row.summary}</span>
                      </div>
                      <Button onClick={() => handleResultAction(row.item)}>
                        {row.item.complete ? "View" : "Continue"}
                      </Button>
                    </li>
                  ))}
                </ul>
              )}
              {conversation.primaryAction && (
                <Button
                  className="producer-conversation-continue"
                  onClick={() => handleResultAction(conversation.primaryAction!)}
                >
                  Continue {conversation.primaryAction.title}
                </Button>
              )}
              {conversation.secondaryChip && (
                <button
                  type="button"
                  className="front-door-chip"
                  onClick={() => handleChip(conversation.secondaryChip!)}
                >
                  {conversation.secondaryChip}
                </button>
              )}
            </div>
          ) : (
            <>
              <p className="front-door-results-summary">{resultsSummary}</p>
              {enrichmentBusy && <p className="front-door-enriching">Checking on that for you&hellip;</p>}
              {readiness && (
                <div className="front-door-readiness">
                  <p>
                    {readiness.readiness.ready
                      ? `${readiness.item.title} is ready to publish.`
                      : `${readiness.item.title} isn't ready to publish yet.`}
                  </p>
                  <ul>
                    {readiness.readiness.gates.map((gate) => (
                      <li key={gate.name} className={gate.passed ? "gate-passed" : "gate-pending"}>
                        {gate.name}: {gate.passed ? "ready" : gate.reason}
                      </li>
                    ))}
                  </ul>
                  {readiness.readiness.ready && (
                    <Button
                      onClick={() => goToTask(readiness.item.targetSection, readiness.item.targetEntityId)}
                    >
                      Publish
                    </Button>
                  )}
                </div>
              )}
              {result.items.length > 0 && (
                <ul className="front-door-result-list">
                  {result.items.map((item) => (
                    <li
                      key={`${item.entityKind ?? "item"}-${item.id}`}
                      className="front-door-result-card"
                    >
                      <div className="front-door-result-copy">
                        <span className="front-door-result-title">
                          {item.title}
                          {item.canonId ? ` (${item.canonId})` : ""}
                        </span>
                        <span className="front-door-result-detail">
                          {item.selectable === false
                            ? item.detail
                            : item.complete
                              ? "Finished"
                              : item.actionLabel}
                        </span>
                        {item.warnings && item.warnings.length > 0 && (
                          <span className="front-door-result-detail">
                            {item.warnings.join(" · ")}
                          </span>
                        )}
                      </div>
                      <div className="front-door-result-side">
                        {item.selectable === false ? (
                          <span className="front-door-result-detail">Not openable</span>
                        ) : (
                          <Button onClick={() => handleResultAction(item)}>
                            {item.complete ? "View" : "Continue"}
                          </Button>
                        )}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </section>
      )}

      {/* Section 3 -- Continue Creating. Each card is only a title,
          one next task, and a Continue button -- nothing else. */}
      <section className="front-door-continue">
        <h2 className="front-door-section-heading">Continue Creating</h2>
        {continueItems.length === 0 ? (
          <EmptyState
            icon="✨"
            title="Everything is caught up."
            description="Ask Numeria to create a new character or book to start something new."
          />
        ) : (
          <ul className="front-door-continue-list">
            {continueItems
              .filter(
                (item, index, all) =>
                  all.findIndex((other) => other.entity.id === item.entity.id) === index,
              )
              .map((item) => {
              const duplicatePaths = duplicateIds.get(item.entity.id);
              if (duplicatePaths) {
                return (
                  <DuplicateIdTile
                    key={`dup-${item.kind}-${item.entity.id}`}
                    as="li"
                    className="front-door-continue-card"
                    id={item.entity.id}
                    title={item.title}
                    paths={duplicatePaths}
                  />
                );
              }
              // v7.7.0 -- "Producer Truth Engine". Raw milestone
              // numbers ("Story 0/6" next to "Illustrations 6/6")
              // read as a contradiction to a first-time creator even
              // when every number is individually correct -- the
              // Truth Engine reconciles them into one human sentence
              // instead. Same `resolveWorkflow()` recommendation the
              // Producer card reads -- never a second, disagreeing
              // calculation.
              const rec = resolveWorkflow(item.entity, entities);
              const truth = rec ? resolveProductionTruth(item.kind, rec) : null;
              return (
                <li key={`${item.kind}-${item.entity.id}`} className="front-door-continue-card">
                  <div className="front-door-continue-copy">
                    <span className="front-door-continue-title">{item.title}</span>
                    {item.entity.type === "Book" && (
                      <BookIdentityMeta
                        id={item.entity.id}
                        similarBookIds={similarBookIds.get(item.entity.id)}
                      />
                    )}
                    <span className="front-door-continue-next">Next: {item.stageLabel}</span>
                    {truth && (
                      <p className="front-door-continue-truth">
                        {truth.stageSummary}
                        {truth.contradiction && (
                          <span className="front-door-continue-review-badge">Needs review</span>
                        )}
                      </p>
                    )}
                  </div>
                  <Button variant="secondary" onClick={() => handleContinueItem(item)}>Continue</Button>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      {/* v7.9.0 -- "Completed productions become books... each feels
          like something that exists." Every real Book, in-progress
          first, finished last -- clicking a spine opens the same
          Task Workspace Continue Creating's own cards do. */}
      {bookshelf.length > 0 && (
        <section className="front-door-bookshelf">
          <h2 className="front-door-section-heading">Your Bookshelf</h2>
          <ul
            ref={shelfRef}
            className={
              shelfHasMore
                ? "front-door-bookshelf-list front-door-bookshelf-list-more"
                : "front-door-bookshelf-list"
            }
            onScroll={updateShelfHasMore}
          >
            {bookshelf
              .filter((entry, index, all) => all.findIndex((other) => other.id === entry.id) === index)
              .map((entry) =>
              duplicateIds.has(entry.id) ? (
                <DuplicateIdTile
                  key={`dup-${entry.id}`}
                  as="li"
                  className="front-door-book-spine-item"
                  id={entry.id}
                  title={entry.title}
                  paths={duplicateIds.get(entry.id) ?? []}
                />
              ) : (
              <li key={entry.id} className="front-door-book-spine-item">
                <button
                  type="button"
                  className={
                    entry.complete
                      ? "front-door-book-spine front-door-book-spine-complete"
                      : "front-door-book-spine"
                  }
                  onClick={() => handleContinueItem(entry.item)}
                >
                  <span className="front-door-book-spine-title">{entry.title}</span>
                  <BookIdentityMeta
                    id={entry.id}
                    similarBookIds={similarBookIds.get(entry.id)}
                  />
                  <span className="front-door-book-spine-stage">
                    {entry.complete ? "Finished" : entry.stageLabel}
                  </span>
                </button>
              </li>
              ),
            )}
          </ul>
        </section>
      )}

      {/* v7.9.0 -- "Universe Window... not spreadsheets" + "Every
          visit should quietly showcase existing artwork." Real
          aggregate counts plus a slow, real-artwork crossfade -- both
          reuse `dashboardProfile.ts`'s already-shipped resolvers. */}
      {(universeWindow.length > 0 || artworkFrames.length > 0) && (
        <section className="front-door-universe-window">
          <h2 className="front-door-section-heading">Your Universe</h2>
          {universeWindow.length > 0 && (
            <div className="front-door-universe-stats">
              {universeWindow.map((tile) => (
                <div key={tile.key} className="front-door-universe-stat">
                  <span className="front-door-universe-stat-count">{tile.count}</span>
                  <span className="front-door-universe-stat-label">{tile.label}</span>
                </div>
              ))}
            </div>
          )}
          {/* The book count includes every Book record. When some are
              flagged as possible duplicates, say so here instead of
              silently counting them once or twice: the flag only
              informs (Canon-Safe Story Workspace rule 3). */}
          {universeWindow.some((tile) => tile.key === "books") && similarBookIds.size > 0 && (
            <p className="front-door-universe-note">
              The book count includes {similarBookIds.size} books flagged as possible duplicates of each
              other. Review them before relying on the total.
            </p>
          )}
          {artworkFrames.length > 0 && (
            <div className="front-door-carousel" aria-hidden="true">
              {artworkFrames.map((frame, index) => (
                <img
                  key={frame.id}
                  src={frame.imageUrl}
                  alt=""
                  loading="lazy"
                  className={
                    index === activeCarouselIndex
                      ? "front-door-carousel-frame front-door-carousel-frame-active"
                      : "front-door-carousel-frame"
                  }
                />
              ))}
            </div>
          )}
        </section>
      )}

      <footer className="front-door-footer">
        <button type="button" className="front-door-link" onClick={() => navigate("/universe")}>
          Explore the Cosmos
        </button>
        <button type="button" className="front-door-link" onClick={() => navigate("/studio")}>
          Browse all Studios
        </button>
      </footer>
    </div>
  );
}

/** v7.6.0 -- "Fewer. Smarter." Down from six generic chips to four,
 * one of which is dynamic and real: the same top-priority item the
 * Producer card itself recommends, named directly ("Continue Detective
 * Derivative") rather than a generic "Continue Vector" placeholder --
 * never shown when there's nothing real to continue. */
function buildSuggestedPrompts(topItem: WorkInProgress | null): string[] {
  const prompts: string[] = [];
  if (topItem) prompts.push(`Continue ${topItem.title}`);
  prompts.push("What should I work on today?", "What's blocking me?", "Show me all characters");
  return prompts;
}
