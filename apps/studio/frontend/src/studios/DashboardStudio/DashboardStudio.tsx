import { useCallback, useEffect, useMemo, useState } from "react";

import { useAuth, useStudio } from "../../hooks";
import { Badge, Icon } from "../../components/ui";
import type { BadgeTone } from "../../components/ui";
import { getUniverseHealth } from "../../api/dashboard";
import type { DashboardHealth } from "../../api/dashboard";
import { getProductionPlan, getProductionStatus } from "../../api/productionStudio";
import type { ProductionPlan, ProductionStatus } from "../../api/productionStudio";
import { resolveBooks } from "../BookStudio/bookProfile";
import { duplicateIdPaths } from "../../workflow/canonSafeSelection";
import DuplicateIdTile from "../../components/integrity/DuplicateIdTile";
import BookIdentityMeta from "../../components/integrity/BookIdentityMeta";
import { buildBookTimeline, resolveSmartContinue } from "../../shared/navigator/navigatorProfile";
import type { SceneTimelineNode, TimelineNode } from "../../shared/navigator/navigatorProfile";
import NavigatorPanel from "../../shared/navigator/NavigatorPanel";
import ContinueCard from "../../components/workspace/ContinueCard";
import { mediaUrl } from "../../api/media";
import {
  buildCharacterCarousel,
  buildCreativeInsights,
  buildCurrentProductions,
  buildEducationalProgress,
  buildProductionJourney,
  buildRecentActivity,
  buildRecentArtworkGallery,
  buildUniverseStatistics,
  buildUpcomingMilestones,
  computeJourneyCompletion,
  rankNextActions,
  relativeDay,
  resolveActionSection,
  resolveBookCompletion,
  resolveCharacterSpotlight,
  resolveCreativeSpotlight,
  resolveHeroArtwork,
  resolveProductionReadinessBars,
} from "./dashboardProfile";
import type { JourneyStage, StageState } from "./dashboardProfile";
import type { StudioSection } from "../../app/StudioRegistry";

import "./DashboardStudio.css";

/** v1.10.0 -- "Universe Dashboard Experience Redesign". Replaces the
 * old validator-centric dashboard (client-side `directorService.
 * validateUniverse()`, a crude two-field heuristic completely
 * disconnected from the real 22-validator registry) with a
 * creator-facing production command center: what am I building, how
 * far along, what's next, what blocks publication -- all within five
 * seconds, without scrolling.
 *
 * Every number and status below is either already-loaded entity data
 * (`useStudio().entities`), the real Production Studio/Producer
 * Planning infrastructure (`api/productionStudio.ts`, v0.85.0/
 * v0.86.0), or the one new endpoint this release adds
 * (`api/dashboard.ts`'s `getUniverseHealth()`, fetched lazily *after*
 * the rest of the page has already rendered -- spec section 17's
 * "Project summary within 500ms, lazy load diagnostics"). Technical
 * findings themselves live on the new Universe Diagnostics page
 * (spec section 13) -- this page only ever shows grouped counts.
 */

function readPointerId(value: unknown): string | null {
  if (value && typeof value === "object") {
    const id = (value as { id?: unknown }).id;
    return typeof id === "string" && id ? id : null;
  }
  return null;
}

function stageTone(state: StageState): BadgeTone {
  switch (state) {
    case "ready":
    case "published":
      return "success";
    case "in_progress":
      return "brand"; // v1.10.1 -- distinct blue, not the same amber as needs_review
    case "needs_review":
      return "warning";
    case "blocked":
      return "danger";
    case "not_started":
    default:
      return "neutral";
  }
}

function stageGlyph(state: StageState): string {
  switch (state) {
    case "ready":
    case "published":
      return "✓"; // check -- green
    case "in_progress":
      return "→"; // in progress -- blue
    case "needs_review":
      return "⚠"; // warning -- amber
    case "blocked":
      return "✕"; // blocker -- red
    case "not_started":
    default:
      return "○"; // not started -- gray
  }
}

/** v1.10.1 -- the v1.10.0 version labeled purely off `score`, so a
 * Canon with zero critical findings could still land under 50 (the
 * old deduction formula's own bug) and get badged "Critical" right
 * next to a health-count row correctly reading "0 Critical" --
 * exactly the contradiction reported (feedback item 4). "Critical" is
 * now only ever shown when a real critical finding exists; everything
 * else is labeled purely by score. */
function healthLabel(score: number, criticalCount: number): string {
  if (criticalCount > 0) return "Critical";
  if (score >= 90) return "Excellent";
  if (score >= 75) return "Healthy";
  return "Needs Attention";
}

function healthTone(score: number, criticalCount: number): BadgeTone {
  if (criticalCount > 0) return "danger";
  if (score >= 90) return "success";
  if (score >= 75) return "success";
  return "warning";
}

export default function DashboardStudio() {
  const {
    entities,
    activeProductionId,
    setActiveProductionId,
    setActiveSection,
    selectEntity,
    activeSceneId,
    setActiveBookId,
    setActiveSceneId,
  } = useStudio();
  const { user } = useAuth();

  const [status, setStatus] = useState<ProductionStatus | null>(null);
  const [statusLoading, setStatusLoading] = useState(true);
  const [plan, setPlan] = useState<ProductionPlan | null>(null);

  const [health, setHealth] = useState<DashboardHealth | null>(null);
  const [healthLoading, setHealthLoading] = useState(true);

  const books = useMemo(() => resolveBooks(entities), [entities]);

  const productions = useMemo(
    () => entities.filter((entity) => entity.type === "Production"),
    [entities],
  );

  // Canon-Safe Story Workspace (spec §2.1): never fall back to the
  // first Production or first Book. The remembered Production is used
  // only when exactly one record has its ID; otherwise a lone
  // Production/Book is used, and with several the creator chooses.
  const activeProduction = useMemo(() => {
    if (productions.length === 0) return null;
    if (activeProductionId) {
      const remembered = productions.filter((production) => production.id === activeProductionId);
      if (remembered.length === 1) return remembered[0];
    }
    return productions.length === 1 ? productions[0] : null;
  }, [productions, activeProductionId]);

  const activeBookId =
    readPointerId(activeProduction?.data.book) ??
    (activeProduction === null && books.length === 1 ? books[0].id : null);
  const activeBookMatches = books.filter((book) => book.id === activeBookId);
  const activeBook = activeBookMatches.length === 1 ? activeBookMatches[0] : null;
  const needsProductionChoice = activeProduction === null && productions.length > 1;

  useEffect(() => {
    let cancelled = false;

    if (!activeProduction) {
      setStatus(null);
      setPlan(null);
      setStatusLoading(false);
      return;
    }

    setStatusLoading(true);

    Promise.all([
      getProductionStatus(activeProduction.id).catch(() => null),
      getProductionPlan(activeProduction.id).catch(() => null),
    ]).then(([statusResult, planResult]) => {
      if (cancelled) return;
      setStatus(statusResult);
      setPlan(planResult);
      setStatusLoading(false);
    });

    return () => {
      cancelled = true;
    };
  }, [activeProduction]);

  // Lazy-loaded, independent of the primary render (spec section 17).
  useEffect(() => {
    let cancelled = false;
    setHealthLoading(true);

    getUniverseHealth()
      .then((result) => {
        if (!cancelled) setHealth(result);
      })
      .catch(() => {
        if (!cancelled) setHealth(null);
      })
      .finally(() => {
        if (!cancelled) setHealthLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const journey = useMemo(
    () => buildProductionJourney(entities, status, plan),
    [entities, status, plan],
  );

  const currentProductions = useMemo(() => buildCurrentProductions(entities), [entities]);
  // Canon-Safe Story Workspace (D2): a duplicate-ID Book is one
  // non-openable integrity tile here, never one card per file.
  const duplicateBookIds = useMemo(() => duplicateIdPaths(entities, "Book"), [entities]);
  const nextActions = useMemo(() => rankNextActions(plan), [plan]);
  const recentActivity = useMemo(() => buildRecentActivity(entities), [entities]);

  // v1.10.1 -- Book completion (is *this* book finished) vs Full
  // Production completion (is the *whole* pipeline -- World through
  // Short Video -- finished) are now tracked separately (feedback
  // item 2) instead of one ambiguous "% Complete".
  const activeBookEntity = activeBook?.entity ?? null;
  const bookPercent = useMemo(
    () => resolveBookCompletion(activeBookEntity, entities),
    [activeBookEntity, entities],
  );
  const fullProductionPercent = useMemo(() => computeJourneyCompletion(journey), [journey]);
  const heroArtwork = useMemo(
    () => resolveHeroArtwork(activeBookEntity, entities),
    [activeBookEntity, entities],
  );
  // v1.13.0 -- "Project Navigator & Workflow Continuity". Upgrades the
  // old stage-only "Continue Production" CTA with a *specific* target
  // ("Continue -> Scene 4 -> Generate Illustration") via
  // navigatorProfile.resolveSmartContinue(), built on this Book's own
  // Scene timeline (buildBookTimeline) -- same rankNextActions() top pick
  // as before, just with a named destination.
  const bookTimeline = useMemo(
    () => (activeBook ? buildBookTimeline(entities, activeBook.id) : null),
    [entities, activeBook],
  );
  const smartContinue = useMemo(
    () => resolveSmartContinue(entities, plan, bookTimeline),
    [entities, plan, bookTimeline],
  );

  // v1.12.0 -- "Creative Dashboard Experience". Every value below is
  // still derived purely from `entities` (already loaded) or the
  // `plan`/`journey` this page already computed -- no new backend
  // endpoint, same discipline as v1.10.0/v1.10.1.
  const creativeSpotlight = useMemo(() => resolveCreativeSpotlight(entities), [entities]);

  // Deterministic "Character of the Day" -- seeded off the calendar
  // day so the pick is stable for the whole day rather than
  // reshuffling on every render/refresh.
  const daySeed = useMemo(() => Math.floor(Date.now() / 86_400_000), []);
  const characterSpotlight = useMemo(
    () => resolveCharacterSpotlight(entities, daySeed),
    [entities, daySeed],
  );

  const readinessBars = useMemo(() => resolveProductionReadinessBars(journey), [journey]);
  const milestones = useMemo(() => buildUpcomingMilestones(plan), [plan]);
  const universeStats = useMemo(() => buildUniverseStatistics(entities), [entities]);
  const artworkGallery = useMemo(() => buildRecentArtworkGallery(entities), [entities]);
  const characterCarousel = useMemo(() => buildCharacterCarousel(entities), [entities]);
  const educationalProgress = useMemo(() => buildEducationalProgress(entities), [entities]);
  const creativeInsights = useMemo(() => buildCreativeInsights(entities), [entities]);
  const showCelebration = bookPercent === 100;

  const openSection = useCallback(
    (section: StudioSection | null, entityId?: string | null) => {
      if (!section) return;
      if (entityId) selectEntity(entityId);
      if (activeProduction) setActiveProductionId(activeProduction.id);
      setActiveSection(section);
    },
    [activeProduction, selectEntity, setActiveProductionId, setActiveSection],
  );

  // v1.13.0 -- NavigatorPanel row handlers. Every row also plants the
  // shared `activeBookId`/`activeSceneId` context (StudioContext,
  // v1.13.0) so the global ContextBanner and any Studio opened next
  // already knows "where" the creator just came from.
  const handleNavigatorOpenScene = useCallback(
    (scene: SceneTimelineNode) => {
      if (activeBook) setActiveBookId(activeBook.id);
      if (scene.sceneId) setActiveSceneId(scene.sceneId);
      openSection(scene.section, scene.entityId);
    },
    [activeBook, openSection, setActiveBookId, setActiveSceneId],
  );

  const handleNavigatorOpenNode = useCallback(
    (node: TimelineNode) => {
      if (activeBook) setActiveBookId(activeBook.id);
      openSection(node.section, node.entityId);
    },
    [activeBook, openSection, setActiveBookId],
  );

  const hasAnyContent =
    entities.some((e) => e.type === "World") ||
    entities.some((e) => e.type === "Character") ||
    entities.some((e) => e.type === "Book");

  if (!statusLoading && !hasAnyContent) {
    return (
      <main className="dashboard-studio">
        <section className="dashboard-empty">
          <span className="dashboard-eyebrow">Welcome to Numeria</span>
          <h1>Let&apos;s create your first educational universe.</h1>
          <p>Start by creating, in order:</p>

          <ol className="dashboard-empty-steps">
            <li>
              <button type="button" onClick={() => openSection("world")}>
                <Icon name="world" size={18} /> World
              </button>
            </li>
            <li>
              <button type="button" onClick={() => openSection("characters")}>
                <Icon name="characters" size={18} /> Character
              </button>
            </li>
            <li>
              <button type="button" onClick={() => openSection("stories")}>
                <Icon name="stories" size={18} /> Story
              </button>
            </li>
            <li>
              <button type="button" onClick={() => openSection("scene-planning")}>
                <Icon name="production" size={18} /> Scene
              </button>
            </li>
            <li>
              <button type="button" onClick={() => openSection("artwork")}>
                <Icon name="artwork" size={18} /> Artwork
              </button>
            </li>
            <li>
              <button type="button" onClick={() => openSection("books")}>
                <Icon name="books" size={18} /> Book
              </button>
            </li>
          </ol>
        </section>
      </main>
    );
  }

  return (
    <main className="dashboard-studio">
      {/* 1. Cinematic Hero Banner (v1.12.0) -- the latest published
         scene illustration (or, failing that, any published artwork
         at all) fills the whole hero as a background image behind a
         dark gradient, per the spec's "never show an empty white
         card" rule; only when the universe has no published art
         anywhere yet does the hero fall back to the plain surface
         it always had. */}
      <header
        className={`dashboard-hero ${heroArtwork ? "dashboard-hero-cinematic" : ""}`}
        style={
          heroArtwork
            ? { backgroundImage: `url(${mediaUrl("artwork-take", heroArtwork.takeId)})` }
            : undefined
        }
      >
        {heroArtwork && <div className="dashboard-hero-scrim" aria-hidden="true" />}

        <div className="dashboard-hero-copy">
          <span className="dashboard-eyebrow">
            Welcome back{user?.display_name ? `, ${user.display_name}` : ""}
          </span>

          <h1>
            {activeBook?.title ??
              (needsProductionChoice || books.length > 1
                ? "Choose what to focus on"
                : "Your first universe")}
          </h1>

          {needsProductionChoice && (
            <div className="dashboard-production-choice" role="group" aria-label="Choose a production">
              <p>More than one production exists. Pick one -- none is chosen for you.</p>
              {[...productions]
                .sort((a, b) => a.name.localeCompare(b.name) || a.id.localeCompare(b.id))
                .map((production) => (
                  <button
                    key={`${production.id}-${production.path}`}
                    type="button"
                    className="dashboard-production-choice-button"
                    onClick={() => setActiveProductionId(production.id)}
                  >
                    {production.name} ({production.id})
                  </button>
                ))}
            </div>
          )}

          {activeBook?.series && <p className="dashboard-hero-series">{activeBook.series}</p>}

          {heroArtwork && (
            <p className="dashboard-hero-art-caption">
              Latest Published Illustration -- {heroArtwork.sceneName}
            </p>
          )}

          {/* v1.10.1 -- Book Production vs. Full Production, split
             (feedback item 2): a 100%-composed Book can still sit
             inside an unfinished pipeline (Animation/Short Video not
             started), and collapsing both into one number is what
             made "100% Complete" read as misleading. */}
          <div className="dashboard-hero-progress-group">
            <div className="dashboard-hero-progress">
              <span className="dashboard-hero-progress-label">Book Production</span>
              <div
                className="dashboard-progress-bar"
                role="progressbar"
                aria-valuenow={bookPercent}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-label="Book production progress"
              >
                <div className="dashboard-progress-fill" style={{ width: `${bookPercent}%` }} />
              </div>
              <strong>{bookPercent}%</strong>
            </div>

            <div className="dashboard-hero-progress">
              <span className="dashboard-hero-progress-label">Full Production</span>
              <div
                className="dashboard-progress-bar"
                role="progressbar"
                aria-valuenow={fullProductionPercent}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-label="Full production progress"
              >
                <div
                  className="dashboard-progress-fill dashboard-progress-fill-secondary"
                  style={{ width: `${fullProductionPercent}%` }}
                />
              </div>
              <strong>{fullProductionPercent}%</strong>
            </div>
          </div>
        </div>

        <div className="dashboard-hero-actions">
          {/* v1.10.1 -- routes at the highest-priority Recommended
             Action's own Studio instead of always opening Production
             Studio's landing view, and is removed (not just left
             looking inert) when there's nowhere meaningful to go
             (feedback item 3). */}
          {/* v1.14.0 -- "Unified Creative Workspace". Extracted into
             the shared, reusable `ContinueCard` (spec's named
             component) -- same routing logic as before, just no
             longer a bespoke inline button only Dashboard can use. */}
          <ContinueCard
            smartContinue={smartContinue}
            fallbackAvailable={Boolean(activeBook)}
            onContinue={() => {
              if (activeBook) setActiveBookId(activeBook.id);
              const targetEntity = smartContinue?.entityId
                ? entities.find((e) => e.id === smartContinue.entityId)
                : null;
              if (targetEntity?.type === "Scene") setActiveSceneId(targetEntity.id);
              if (smartContinue) openSection(smartContinue.section, smartContinue.entityId);
            }}
            onFallback={() => {
              if (activeBook) setActiveBookId(activeBook.id);
              openSection("production");
            }}
          />
          {activeBook && (
            <button
              type="button"
              className="dashboard-secondary-action"
              onClick={() => {
                setActiveBookId(activeBook.id);
                openSection("books", activeBook.id);
              }}
            >
              Open Book
            </button>
          )}
          <button
            type="button"
            className="dashboard-secondary-action"
            onClick={() => openSection("build")}
          >
            Compile Book
          </button>
        </div>
      </header>

      {/* Project Navigator (v1.13.0) -- the spec's Book -> Scenes ->
         Animation -> Short Video tree, every row clickable. Rendered
         only once a Book timeline resolves (needs at least one real
         Book). */}
      {bookTimeline && (
        <NavigatorPanel
          timeline={bookTimeline}
          activeSceneId={activeSceneId}
          onOpenScene={handleNavigatorOpenScene}
          onOpenNode={handleNavigatorOpenNode}
        />
      )}

      {/* 15. Celebration Moment (v1.12.0) -- shown whenever the
         active Book crosses 100% Book Production; CSS-only, no
         confetti library, deliberately restrained per the spec's own
         "small confetti, not excessive." */}
      {showCelebration && activeBook && (
        <section className="dashboard-celebration">
          <span className="dashboard-celebration-emoji" aria-hidden="true">🎉</span>
          <div>
            <strong>Book Complete!</strong>
            <p>{activeBook.title} is fully composed and ready for publication.</p>
          </div>
          <button type="button" onClick={() => openSection("animation")}>
            Continue to Animation
          </button>
        </section>
      )}

      {/* 2. Production Journey */}
      <section className="dashboard-section">
        <div className="dashboard-section-heading">
          <div>
            <span className="dashboard-eyebrow">Pipeline</span>
            <h2>Production Journey</h2>
          </div>
        </div>

        {/* v1.10.1 -- connected flow instead of a flat card grid
           (feedback item 6): `dashboard-journey-connected` draws a
           through-line on desktop via CSS, each `<li>` becomes a node
           on it; collapses back to the original grid under the same
           breakpoint the rest of the page already uses. */}
        <ol className="dashboard-journey dashboard-journey-connected">
          {journey.map((stage: JourneyStage, index) => (
            <li key={stage.key} className={index < journey.length - 1 ? "has-connector" : ""}>
              <button
                type="button"
                className="dashboard-journey-stage"
                disabled={!stage.section}
                onClick={() => openSection(stage.section)}
              >
                <span
                  className={`dashboard-journey-glyph tone-${stageTone(stage.state)}`}
                  aria-hidden="true"
                >
                  {stageGlyph(stage.state)}
                </span>
                <span className="dashboard-journey-label">{stage.label}</span>
                <Badge tone={stageTone(stage.state)}>{stage.detail}</Badge>
              </button>
            </li>
          ))}
        </ol>
      </section>

      {/* 2. Creative Spotlight + 3. Character Spotlight (v1.12.0) */}
      <div className="dashboard-spotlight-row">
        {creativeSpotlight && (
          <section className="dashboard-section dashboard-spotlight-card">
            <div className="dashboard-section-heading">
              <div>
                <span className="dashboard-eyebrow">Creative Spotlight</span>
                <h2>{creativeSpotlight.sceneName}</h2>
              </div>
            </div>

            <div className="dashboard-spotlight-body">
              {creativeSpotlight.thumbnailTakeId && (
                <img
                  className="dashboard-spotlight-thumb"
                  key={creativeSpotlight.thumbnailTakeId}
                  src={mediaUrl("artwork-take", creativeSpotlight.thumbnailTakeId)}
                  alt={creativeSpotlight.sceneName}
                />
              )}
              <div className="dashboard-spotlight-meta">
                {creativeSpotlight.educationalGoal && (
                  <p className="dashboard-spotlight-goal">{creativeSpotlight.educationalGoal}</p>
                )}
                {creativeSpotlight.characterNames.length > 0 && (
                  <p className="dashboard-muted">
                    {creativeSpotlight.characterNames.join(" & ")}
                  </p>
                )}
                <button
                  type="button"
                  className="dashboard-secondary-action"
                  onClick={() => openSection("artwork", creativeSpotlight.sceneArtworkId)}
                >
                  Continue Scene
                </button>
              </div>
            </div>
          </section>
        )}

        {characterSpotlight && (
          <section className="dashboard-section dashboard-spotlight-card">
            <div className="dashboard-section-heading">
              <div>
                <span className="dashboard-eyebrow">Character of the Day</span>
                <h2>{characterSpotlight.characterName}</h2>
              </div>
            </div>

            <div className="dashboard-spotlight-body">
              {characterSpotlight.portraitTakeId && (
                <img
                  className="dashboard-spotlight-thumb dashboard-spotlight-portrait"
                  key={characterSpotlight.portraitTakeId}
                  src={mediaUrl("artwork-take", characterSpotlight.portraitTakeId)}
                  alt={characterSpotlight.characterName}
                />
              )}
              <div className="dashboard-spotlight-meta">
                <p className="dashboard-muted">
                  {characterSpotlight.relationshipCount} Relationships &middot;{" "}
                  {characterSpotlight.appearanceCount} Appearances &middot;{" "}
                  {characterSpotlight.sceneCount} Scenes
                </p>
                <button
                  type="button"
                  className="dashboard-secondary-action"
                  onClick={() => openSection("characters", characterSpotlight.characterId)}
                >
                  View Character
                </button>
              </div>
            </div>
          </section>
        )}
      </div>

      <div className="dashboard-columns">
        <div className="dashboard-column">
          {/* 3. Current Productions */}
          <section className="dashboard-section">
            <div className="dashboard-section-heading">
              <div>
                <span className="dashboard-eyebrow">Books</span>
                <h2>Current Productions</h2>
              </div>
            </div>

            {currentProductions.length === 0 ? (
              <p className="dashboard-muted">No books started yet.</p>
            ) : (
              <div className="dashboard-production-list">
                {currentProductions
                  .filter(
                    (card, index, all) =>
                      all.findIndex((other) => other.bookId === card.bookId) === index,
                  )
                  .map((card) =>
                  duplicateBookIds.has(card.bookId) ? (
                    <DuplicateIdTile
                      key={`dup-${card.bookId}`}
                      className="dashboard-production-card"
                      id={card.bookId}
                      title={card.bookTitle}
                      paths={duplicateBookIds.get(card.bookId) ?? []}
                    />
                  ) : (
                  <div key={card.bookId} className="dashboard-production-card">
                    <button
                      type="button"
                      className="dashboard-production-card-main"
                      onClick={() => openSection("books", card.bookId)}
                    >
                      <span className="dashboard-production-kind">Book</span>
                      <strong>{card.bookTitle}</strong>
                      <BookIdentityMeta
                        id={card.bookId}
                        similarBookIds={card.similarBookIds}
                      />
                      <span className="dashboard-production-meta">
                        {card.pageCount > 0
                          ? `${card.readyPageCount} of ${card.pageCount} page${card.pageCount === 1 ? "" : "s"}`
                          : "Not composed yet"}
                      </span>
                      <Badge tone={stageTone(card.state)}>{card.stateLabel}</Badge>
                    </button>
                    {/* v1.10.1 -- every row gets a primary action, not
                       just a status label (feedback item 8). */}
                    <button
                      type="button"
                      className="dashboard-production-card-action"
                      onClick={() => openSection(card.primaryAction.section, card.bookId)}
                    >
                      {card.primaryAction.label}
                    </button>
                  </div>
                  ),
                )}
              </div>
            )}
          </section>

          {/* 6. Recommended Next Actions */}
          <section className="dashboard-section">
            <div className="dashboard-section-heading">
              <div>
                <span className="dashboard-eyebrow">Priority</span>
                <h2>Recommended Next Actions</h2>
              </div>
            </div>

            {nextActions.length === 0 ? (
              <p className="dashboard-muted">Nothing blocking right now.</p>
            ) : (
              <div className="dashboard-action-list">
                {nextActions.map((action) => (
                  <button
                    key={action.id}
                    type="button"
                    className="dashboard-action-card"
                    onClick={() => openSection(resolveActionSection(action))}
                  >
                    <strong>{action.label}</strong>
                    <span>{action.reason}</span>
                    <Icon name="arrow-right" size={16} />
                  </button>
                ))}
              </div>
            )}
          </section>

          {/* 6. Upcoming Milestones (v1.12.0) */}
          <section className="dashboard-section">
            <div className="dashboard-section-heading">
              <div>
                <span className="dashboard-eyebrow">Upcoming</span>
                <h2>Upcoming Milestones</h2>
              </div>
            </div>

            {milestones.length === 0 ? (
              <p className="dashboard-muted">Nothing queued right now.</p>
            ) : (
              <ul className="dashboard-milestone-list">
                {milestones.map((milestone) => (
                  <li key={milestone.id}>
                    <span className="dashboard-milestone-dot" aria-hidden="true" />
                    <div>
                      <strong>{milestone.label}</strong>
                      <span>{milestone.reason}</span>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {/* 7. Production Readiness (v1.12.0) */}
          {readinessBars.length > 0 && (
            <section className="dashboard-section">
              <div className="dashboard-section-heading">
                <div>
                  <span className="dashboard-eyebrow">Readiness</span>
                  <h2>Production Readiness</h2>
                </div>
              </div>

              <div className="dashboard-readiness-list">
                {readinessBars.map((bar) => (
                  <div key={bar.key} className="dashboard-readiness-row">
                    <span className="dashboard-readiness-label">{bar.label}</span>
                    <div className="dashboard-readiness-bar">
                      <div
                        className={`dashboard-readiness-fill tone-${bar.tone}`}
                        style={{ width: `${bar.percent}%` }}
                      />
                    </div>
                    <span className="dashboard-readiness-detail">{bar.detail}</span>
                  </div>
                ))}
              </div>
            </section>
          )}
        </div>

        <div className="dashboard-column">
          {/* 4. Universe Health */}
          <section className="dashboard-section">
            <div className="dashboard-section-heading">
              <div>
                <span className="dashboard-eyebrow">Support</span>
                <h2>Universe Health</h2>
              </div>
              <button
                type="button"
                className="dashboard-link-button"
                onClick={() => openSection("diagnostics")}
              >
                View Diagnostics
              </button>
            </div>

            {healthLoading ? (
              <p className="dashboard-muted">Checking universe health...</p>
            ) : health ? (
              <>
                <div className="dashboard-health-summary">
                  <strong>{health.score} / 100</strong>
                  <Badge tone={healthTone(health.score, health.critical_count)}>
                    {healthLabel(health.score, health.critical_count)}
                  </Badge>
                </div>

                <div className="dashboard-health-counts">
                  <div>
                    <strong>{health.critical_count}</strong>
                    <span>Critical</span>
                  </div>
                  <div>
                    <strong>{health.warning_count}</strong>
                    <span>Warnings</span>
                  </div>
                  <div>
                    <strong>{health.suggestion_count}</strong>
                    <span>Suggestions</span>
                  </div>
                </div>

                {health.groups.length > 0 && (
                  <div className="dashboard-finding-groups">
                    {health.groups.slice(0, 4).map((group) => (
                      <button
                        key={group.label}
                        type="button"
                        className="dashboard-finding-group"
                        onClick={() => openSection("diagnostics")}
                      >
                        <span>{group.label}</span>
                        <span className="dashboard-finding-count">{group.count} Issues</span>
                        <span className="dashboard-finding-review">Review</span>
                      </button>
                    ))}
                  </div>
                )}
              </>
            ) : (
              <p className="dashboard-muted">Universe health is unavailable right now.</p>
            )}
          </section>

          {/* 7. Recent Activity */}
          <section className="dashboard-section">
            <div className="dashboard-section-heading">
              <div>
                <span className="dashboard-eyebrow">Timeline</span>
                <h2>Recent Activity</h2>
              </div>
            </div>

            {recentActivity.length === 0 ? (
              <p className="dashboard-muted">No recorded activity yet.</p>
            ) : (
              <ul className="dashboard-activity-list">
                {recentActivity.map((entry) => (
                  <li key={entry.id}>
                    <button
                      type="button"
                      className="dashboard-activity-entry"
                      disabled={!entry.section}
                      onClick={() => openSection(entry.section, entry.entityId)}
                    >
                      {entry.thumbnailTakeId ? (
                        <img
                          className="dashboard-activity-thumb"
                          src={mediaUrl("artwork-take", entry.thumbnailTakeId)}
                          alt=""
                        />
                      ) : (
                        <span className="dashboard-activity-day">{relativeDay(entry.when)}</span>
                      )}
                      <strong>{entry.title}</strong>
                      <span>
                        {entry.detail}
                        {entry.thumbnailTakeId && ` -- ${relativeDay(entry.when)}`}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </div>

      {/* Universe Statistics (v1.12.0) */}
      {universeStats.length > 0 && (
        <section className="dashboard-section">
          <div className="dashboard-section-heading">
            <div>
              <span className="dashboard-eyebrow">Universe</span>
              <h2>Universe Statistics</h2>
            </div>
          </div>

          <div className="dashboard-stat-tiles">
            {universeStats.map((tile) => (
              <button
                key={tile.key}
                type="button"
                className="dashboard-stat-tile"
                disabled={!tile.section}
                onClick={() => tile.section && openSection(tile.section)}
              >
                <span className="dashboard-stat-count">{tile.count}</span>
                <span className="dashboard-stat-label">{tile.label}</span>
              </button>
            ))}
          </div>
        </section>
      )}

      {/* Recent Artwork Gallery (v1.12.0) */}
      {artworkGallery.length > 0 && (
        <section className="dashboard-section">
          <div className="dashboard-section-heading">
            <div>
              <span className="dashboard-eyebrow">Gallery</span>
              <h2>Recent Artwork</h2>
            </div>
          </div>

          <div className="dashboard-artwork-gallery">
            {artworkGallery.map((item) => (
              <button
                key={item.takeId}
                type="button"
                className="dashboard-gallery-item"
                onClick={() => openSection("artwork")}
              >
                <img src={mediaUrl("artwork-take", item.takeId)} alt={item.artworkName} loading="lazy" />
                <span className={`dashboard-gallery-badge status-${item.status.toLowerCase()}`}>{item.status}</span>
                <span className="dashboard-gallery-meta">{item.artworkName}</span>
              </button>
            ))}
          </div>
        </section>
      )}

      {/* Character Carousel (v1.12.0) */}
      {characterCarousel.length > 0 && (
        <section className="dashboard-section">
          <div className="dashboard-section-heading">
            <div>
              <span className="dashboard-eyebrow">Cast</span>
              <h2>Characters</h2>
            </div>
          </div>

          <div className="dashboard-character-carousel">
            {characterCarousel.map((item) => (
              <button
                key={item.characterId}
                type="button"
                className="dashboard-carousel-item"
                onClick={() => openSection("characters", item.characterId)}
              >
                {item.portraitTakeId ? (
                  <img src={mediaUrl("artwork-take", item.portraitTakeId)} alt={item.name} loading="lazy" />
                ) : (
                  <span className="dashboard-carousel-placeholder">{item.name.charAt(0)}</span>
                )}
                <strong>{item.name}</strong>
                <span>{item.role ?? item.latestSceneName ?? ""}</span>
              </button>
            ))}
          </div>
        </section>
      )}

      {/* Educational Progress (v1.12.0) */}
      <section className="dashboard-section">
        <div className="dashboard-section-heading">
          <div>
            <span className="dashboard-eyebrow">Curriculum</span>
            <h2>Educational Progress</h2>
          </div>
        </div>

        <div className="dashboard-edu-tiles">
          <div className="dashboard-edu-tile">
            <span className="dashboard-edu-count">{educationalProgress.concepts}</span>
            <span className="dashboard-edu-label">Concepts</span>
          </div>
          <div className="dashboard-edu-tile">
            <span className="dashboard-edu-count">{educationalProgress.lessons}</span>
            <span className="dashboard-edu-label">Lessons</span>
          </div>
          <div className="dashboard-edu-tile">
            <span className="dashboard-edu-count">{educationalProgress.activities}</span>
            <span className="dashboard-edu-label">Activities</span>
          </div>
          <div className="dashboard-edu-tile">
            <span className="dashboard-edu-count">{educationalProgress.assessments}</span>
            <span className="dashboard-edu-label">Assessments</span>
          </div>
        </div>
      </section>

      {/* Creative Insights (v1.12.0) */}
      {creativeInsights.length > 0 && (
        <section className="dashboard-section">
          <div className="dashboard-section-heading">
            <div>
              <span className="dashboard-eyebrow">Insights</span>
              <h2>Creative Insights</h2>
            </div>
          </div>

          <ul className="dashboard-insight-list">
            {creativeInsights.map((insight) => (
              <li key={insight.id}>
                <button
                  type="button"
                  className="dashboard-insight-entry"
                  disabled={!insight.section}
                  onClick={() => insight.section && openSection(insight.section, insight.entityId ?? undefined)}
                >
                  {insight.text}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* 9. Quick Launch */}
      <section className="dashboard-section dashboard-quick-launch">
        <div className="dashboard-section-heading">
          <div>
            <span className="dashboard-eyebrow">Shortcuts</span>
            <h2>Quick Launch</h2>
          </div>
        </div>

        <div className="dashboard-quick-launch-grid">
          <button type="button" onClick={() => openSection("characters")}>
            <Icon name="characters" size={18} /> Create Character
          </button>
          <button type="button" onClick={() => openSection("stories")}>
            <Icon name="stories" size={18} /> Create Story
          </button>
          <button type="button" onClick={() => openSection("artwork")}>
            <Icon name="artwork" size={18} /> Generate Artwork
          </button>
          <button type="button" onClick={() => openSection("build")}>
            <Icon name="build" size={18} /> Compile Book
          </button>
          <button type="button" onClick={() => openSection("animation")}>
            <Icon name="play" size={18} /> Create Animation
          </button>
        </div>
      </section>
    </main>
  );
}
