import {
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import type { CSSProperties } from "react";
import { recordCanonDiagnostic } from "../../../../diagnostics/canonDiagnostics";
import { duplicateIdPaths } from "../../../../workflow/canonSafeSelection";
import DuplicateIdTile from "../../../../components/integrity/DuplicateIdTile";
import BookIdentityMeta from "../../../../components/integrity/BookIdentityMeta";
import { similarTitleIds } from "../../../../workflow/canonSafeSelection";

import type { CanonEntity } from "../../../../api";
import {
  listConstellations,
  type ConstellationSummary,
} from "../../../../api/constellations";

import { Badge, Button, EmptyState, GeometricAvatar } from "../../../../components/ui";

import { getBookCharacters, readText } from "../../storyProfile";
import {
  bookSeries,
  charactersInGalaxy,
  conceptsInGalaxy,
  galaxyAgeRange,
  galaxyStats,
  GALAXY_ACCENTS,
  GALAXY_LABELS,
  GALAXY_SUBTITLES,
  GALAXY_TITLES,
  GRADE_BANDS,
  groupBooksByGalaxy,
  groupBooksByHero,
  groupBooksBySeries,
  learningRoadForGalaxy,
  originStoryBooks,
  readBookNumber,
  resolveBookClassification,
  resolveBookGalaxy,
  resolveGradeBand,
  resolveHeroPortrait,
  storyStarLayout,
  storyConnections,
  resolveBookIllustration,
  bookProductionLine,
  resolveStoryIdentity,
  resolveFeaturedAdventure,
  resolveBeatFlow,
  type HeroCollection,
  type LearningJourneyStep,
  type UniverseGalaxyKey,
} from "../../storyGalaxyProfile";
import {
  resolveBookGeography,
  resolveLocationProfile,
} from "../../../WorldStudio/locationAtlas";
import { resolveUniverseToday } from "../../storyMissionControl";
import { resolveBookWorkflow } from "../../../../workflow";
import { useStudio } from "../../../../hooks";

import "./GalaxyLibrary.css";

/**
 * v4.6.0 -- "Living Story Galaxy Library" (Tasks 1, 2 partial, 4, 6
 * partial, 7 partial, 8). Replaces Story Forge's flat book list with
 * a drill-down browser mirroring the same Galaxy hierarchy the
 * Mathematical Universe already governs for Characters. See
 * `storyGalaxyProfile.ts` for the full data-honesty notes -- every
 * count here is real; galaxies/constellations with 0 stories say so
 * rather than hiding.
 *
 * v4.7.0 -- "Hero Collections & Living Galaxy Hub". Direct response
 * to the user's own critique of v4.6.0: "the left panel shows the
 * world, the center still shows books -- the relationship between
 * those isn't obvious." A Galaxy now opens onto a real Hub (heroes,
 * stats, reader age span) and browses primarily by Hero Collection
 * ("Netflix meets Disney+"), not a flat series shelf -- see
 * `storyGalaxyProfile.ts`'s `groupBooksByHero()` for the real,
 * co-starring-based grouping this replaces the old series-only view
 * with. Every Book card now carries real cover art (a hero's live
 * published portrait) or an honest `GeometricAvatar` silhouette in
 * the galaxy's accent color -- never a generic blue placeholder.
 *
 * All hooks are called unconditionally at the top of the component
 * (React's Rules of Hooks) -- the three view modes (`grid` /
 * `galaxy` / `collection`) only branch in the returned JSX, never in
 * which hooks run.
 */

type ViewState =
  | { mode: "grid" }
  | { mode: "galaxy"; galaxy: UniverseGalaxyKey }
  | { mode: "collection"; key: string; label: string };

interface GalaxyLibraryProps {
  books: CanonEntity[];
  entitiesById: Map<string, CanonEntity>;
  allEntities: CanonEntity[];
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  actionLabel?: string;
  onAction?: () => void;
  /** v4.7.1 -- "Galaxy Selection Integrity", Task 1. Notifies the
   * parent which Galaxy (if any) is currently open, so the canvas can
   * render Galaxy-aware content (an honest "No {Galaxy} Stories Yet"
   * empty state) instead of a generic fallback when no Book is
   * selected. */
  onActiveGalaxyChange?: (galaxy: UniverseGalaxyKey | null) => void;
}

function bookStatusLabel(book: CanonEntity): { label: string; canon: boolean } {
  const status = readText(book, "status", "").toUpperCase();
  return status === "CANON"
    ? { label: "Published", canon: true }
    : { label: "Draft", canon: false };
}

/** v4.7.0 -- real 3-tier cover art fallback, exactly the ladder the
 * user's own feedback described: a hero's live published portrait
 * first, then an honest geometric silhouette tinted with the book's
 * real galaxy accent (or a neutral tone when no galaxy resolves) --
 * never a generic blue book icon. */
function BookCover({
  book,
  entitiesById,
  allEntities,
  accent,
}: {
  book: CanonEntity;
  entitiesById: Map<string, CanonEntity>;
  allEntities: CanonEntity[];
  accent: string;
}) {
  const heroes = getBookCharacters(book, entitiesById);
  const primaryHero = heroes[0] ?? null;

  // v4.24.0 -- "Story Worlds": a real published chapter illustration
  // is the strongest cover this Canon can honestly offer; the
  // v4.7.0 hero-portrait / silhouette ladder remains the fallback.
  const illustration = resolveBookIllustration(book, allEntities);
  if (illustration) {
    return (
      <span className="galaxy-book-card-cover galaxy-book-card-cover-photo">
        <img src={illustration} alt={`Illustration from ${book.name}`} />
      </span>
    );
  }

  const portrait = primaryHero
    ? resolveHeroPortrait(primaryHero.id, allEntities)
    : null;

  if (portrait) {
    return (
      <span className="galaxy-book-card-cover galaxy-book-card-cover-photo">
        <img
          src={portrait.imageUrl}
          alt={`${primaryHero!.name}, hero of ${book.name}`}
        />
      </span>
    );
  }

  return (
    <span className="galaxy-book-card-cover galaxy-book-card-cover-silhouette">
      <GeometricAvatar size={48} accent={accent} />
    </span>
  );
}

function GalaxyBookCard({
  book,
  entitiesById,
  allEntities,
  accent,
  selected,
  similarBookIds,
  onSelect,
}: {
  book: CanonEntity;
  entitiesById: Map<string, CanonEntity>;
  allEntities: CanonEntity[];
  accent?: string;
  selected: boolean;
  similarBookIds?: string[];
  onSelect: () => void;
}) {
  const resolvedGalaxy = resolveBookGalaxy(book, entitiesById);
  const cardAccent =
    accent ?? (resolvedGalaxy ? GALAXY_ACCENTS[resolvedGalaxy] : "#8b93a7");
  const heroes = getBookCharacters(book, entitiesById);
  const band = GRADE_BANDS.find((entry) => entry.key === resolveGradeBand(book));
  const status = bookStatusLabel(book);
  const classification = resolveBookClassification(book, entitiesById, allEntities);
  const production = bookProductionLine(book, allEntities);

  return (
    <button
      type="button"
      className={
        selected
          ? "galaxy-book-card galaxy-book-card-selected"
          : "galaxy-book-card"
      }
      style={{ "--galaxy-accent": cardAccent } as CSSProperties}
      onClick={onSelect}
    >
      <BookCover
        book={book}
        entitiesById={entitiesById}
        allEntities={allEntities}
        accent={cardAccent}
      />
      <span className="galaxy-book-card-body">
        <strong>{book.name}</strong>
        <BookIdentityMeta id={book.id} similarBookIds={similarBookIds} />
        {/* v4.32.0 -- curiosity before curriculum: the governed
            story_hook leads; metadata follows. */}
        {(() => {
          const identity = resolveStoryIdentity(book);
          return identity.hook ? (
            <span className="galaxy-book-card-hook">{identity.hook}</span>
          ) : null;
        })()}
        {heroes.length > 0 && (
          <span className="galaxy-book-card-hero">
            {heroes.map((hero) => hero.name).join(" & ")}
          </span>
        )}
        {/* v4.7.1 -- Task 5, "Validate classification visibly". */}
        <span className="galaxy-book-card-classification">
          {classification
            ? classification.conceptLabel
              ? `${classification.galaxyLabel} · ${classification.conceptLabel}`
              : classification.galaxyLabel
            : "Unclassified story"}
        </span>
        {production.label && (
          <span className="galaxy-book-card-production">{production.label}</span>
        )}
        <span className="galaxy-book-card-meta">
          {band && (
            <span
              className="galaxy-book-card-stars"
              title={band.label}
              aria-label={band.label}
            >
              {"★".repeat(band.stars)}
            </span>
          )}
          <Badge tone={status.canon ? "success" : "warning"}>
            {status.label}
          </Badge>
        </span>
      </span>
    </button>
  );
}

function BookCardGrid({
  books,
  entitiesById,
  allEntities,
  accent,
  selectedId,
  onSelect,
}: {
  books: CanonEntity[];
  entitiesById: Map<string, CanonEntity>;
  allEntities: CanonEntity[];
  accent?: string;
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  if (books.length === 0) {
    return (
      <EmptyState
        icon="✦"
        title="This corner of the galaxy is waiting."
        description="No stories live here yet -- forge the first adventure in the Observatory."
      />
    );
  }

  // Canon-Safe Story Workspace (D2): duplicate-ID Books render once as
  // a non-openable integrity tile, never as a selectable card per file.
  const duplicates = duplicateIdPaths(books, "Book");
  const similarBooks = similarTitleIds(allEntities.filter((entity) => entity.type === "Book"));
  return (
    <div className="galaxy-library-book-grid">
      {books
        .filter((book, index, all) => all.findIndex((other) => other.id === book.id) === index)
        .map((book) =>
          duplicates.has(book.id) ? (
            <DuplicateIdTile
              key={`dup-${book.id}`}
              id={book.id}
              title={book.name}
              paths={duplicates.get(book.id) ?? []}
            />
          ) : (
            <GalaxyBookCard
              key={book.id}
              book={book}
              entitiesById={entitiesById}
              allEntities={allEntities}
              accent={accent}
              selected={selectedId === book.id}
              similarBookIds={similarBooks.get(book.id)}
              onSelect={() => onSelect(book.id)}
            />
          ),
        )}
    </div>
  );
}

/** v4.7.0 -- "Hero Collections", the user's own "biggest missing
 * piece" ask: "Galaxy -> Hero -> Series -> Books". One shelf per real
 * co-starring hero, sub-captioned with the hero's real series
 * name(s) when they have more than one. */
function HeroCollectionShelf({
  collection,
  entitiesById,
  allEntities,
  accent,
  selectedId,
  onSelect,
}: {
  collection: HeroCollection;
  entitiesById: Map<string, CanonEntity>;
  allEntities: CanonEntity[];
  accent: string;
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  return (
    <div className="galaxy-library-hero-shelf">
      <h3>
        <span aria-hidden="true">&#9733;</span> {collection.hero.name}{" "}
        Collection
      </h3>
      {collection.seriesNames.length > 0 && (
        <p className="galaxy-library-hero-shelf-series">
          {collection.seriesNames.join(" · ")}
        </p>
      )}
      <BookCardGrid
        books={collection.books}
        entitiesById={entitiesById}
        allEntities={allEntities}
        accent={accent}
        selectedId={selectedId}
        onSelect={onSelect}
      />
    </div>
  );
}

/** Canon-Safe Story Workspace (owner decision D3, 2026-12-10): the
 * Featured Adventure slot. Exactly one qualifying CANON Book is
 * featured as before; more than one becomes an explicit "Choose a
 * book" prompt with no preselection (display order is title, then
 * Canon ID -- never a recommendation); duplicate-ID Books are shown as
 * integrity rows that can never be selected. Choosing opens that exact
 * Canon ID through the existing `onSelect` entry path. Nothing is
 * saved as "featured". */
function FeaturedAdventure({
  books,
  entitiesById,
  allEntities,
  onSelect,
}: {
  books: CanonEntity[];
  entitiesById: Map<string, CanonEntity>;
  allEntities: CanonEntity[];
  onSelect: (id: string) => void;
}) {
  const result = useMemo(() => resolveFeaturedAdventure(books), [books]);

  // Phase 6 diagnostics: IDs and state only.
  useEffect(() => {
    if (result.kind === "choose" || result.kind === "integrity") {
      recordCanonDiagnostic(
        "featured_choice",
        [
          ...(result.kind === "choose" ? result.candidates.map((choice) => choice.id) : []),
          ...result.ambiguous.map((entry) => entry.id),
        ],
        result.kind,
      );
    }
  }, [result]);

  if (result.kind === "none") return null;

  if (result.kind === "featured") {
    return (
      <FeaturedAdventureBanner
        featured={result.book}
        warnings={result.warnings}
        entitiesById={entitiesById}
        allEntities={allEntities}
        onSelect={onSelect}
      />
    );
  }

  const candidates = result.kind === "choose" ? result.candidates : [];
  return (
    <section className="galaxy-featured galaxy-featured-choose" aria-label="Featured Adventure">
      <div className="galaxy-featured-body">
        <span className="galaxy-featured-kicker">Featured Adventure</span>
        <h3>{candidates.length > 0 ? "Choose a book" : "No book can be featured"}</h3>
        {candidates.length > 0 && (
          <p className="galaxy-featured-hook">
            More than one book qualifies. Pick one to open -- none is chosen for you.
            Listed by title, then Canon ID.
          </p>
        )}
        <ul className="galaxy-featured-candidates">
          {candidates.map((choice) => (
            <li key={choice.id} className="galaxy-featured-candidate">
              <Button onClick={() => onSelect(choice.id)}>
                {choice.title} ({choice.id})
              </Button>
              <span className="galaxy-featured-candidate-meta">
                {choice.status || "No status"}
                {choice.warnings.length > 0 ? ` · ${choice.warnings.join(" · ")}` : ""}
              </span>
            </li>
          ))}
          {result.ambiguous.map((entry) => (
            <li
              key={`ambiguous-${entry.id}`}
              className="galaxy-featured-candidate galaxy-featured-candidate-ambiguous"
              aria-disabled="true"
            >
              <strong>
                {entry.titles.join(" / ") || entry.id} ({entry.id})
              </strong>
              <span className="galaxy-featured-candidate-meta">
                {entry.warning}: {entry.paths.join(", ")}. Not openable until the
                duplicate is resolved.
              </span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

/** v4.32.0 -- "Story Discovery": the Featured Adventure banner for a
 * single qualifying Book; leads with the governed story_hook, then
 * hero portraits linking to Hero Forge, then the real beat flow --
 * curiosity before curriculum. */
function FeaturedAdventureBanner({
  featured,
  warnings,
  entitiesById,
  allEntities,
  onSelect,
}: {
  featured: CanonEntity;
  warnings: string[];
  entitiesById: Map<string, CanonEntity>;
  allEntities: CanonEntity[];
  onSelect: (id: string) => void;
}) {
  const { selectEntity, setActiveSection } = useStudio();

  const identity = resolveStoryIdentity(featured);
  const heroes = getBookCharacters(featured, entitiesById);
  const cover = resolveBookIllustration(featured, allEntities);
  const beats = resolveBeatFlow(featured, allEntities);
  // v4.34.0 -- the adventure knows where it happens (governed
  // Scene.location settings resolved through the Living World).
  const geography = resolveBookGeography(featured, allEntities);
  const settingProfile = geography.begins
    ? resolveLocationProfile(geography.begins)
    : null;
  const galaxy = resolveBookGalaxy(featured, entitiesById);
  const accent = galaxy ? GALAXY_ACCENTS[galaxy] : "#4f7cff";

  return (
    <section
      className="galaxy-featured"
      style={{ "--galaxy-accent": accent } as CSSProperties}
    >
      {cover && (
        <img
          className="galaxy-featured-cover"
          src={cover}
          alt={`Illustration from ${featured.name}`}
        />
      )}
      <div className="galaxy-featured-body">
        <span className="galaxy-featured-kicker">Featured Adventure</span>
        <h3>
          {featured.name} <span className="galaxy-featured-id">({featured.id})</span>
        </h3>
        {warnings.length > 0 && (
          <p className="galaxy-featured-setting">{warnings.join(" · ")}</p>
        )}
        {identity.hook && (
          <p className="galaxy-featured-hook">{identity.hook}</p>
        )}
        {geography.begins && (
          <p className="galaxy-featured-setting">
            Set in {geography.begins.name}
            {settingProfile?.landmarkName
              ? ` -- home of ${settingProfile.landmarkName}`
              : ""}
          </p>
        )}
        {beats.length > 1 && (
          <p className="galaxy-featured-beats">{beats.join(" → ")}</p>
        )}
        <div className="galaxy-featured-meta">
          {identity.genre && <Badge tone="creative">{identity.genre}</Badge>}
          {identity.mood.map((mood) => (
            <Badge key={mood} tone="neutral">
              {mood}
            </Badge>
          ))}
        </div>
        <div className="galaxy-featured-actions">
          <Button onClick={() => onSelect(featured.id)}>
            Open this adventure
          </Button>
          {heroes.map((hero) => {
            const portrait = resolveHeroPortrait(hero.id, allEntities);
            return (
              <button
                key={hero.id}
                type="button"
                className="galaxy-featured-hero"
                title={`Meet ${hero.name} in Hero Forge`}
                onClick={() => {
                  selectEntity(hero.id);
                  setActiveSection("characters");
                }}
              >
                {portrait ? (
                  <img src={portrait.imageUrl} alt="" />
                ) : (
                  <GeometricAvatar size={30} accent={accent} />
                )}
                <span>{hero.name}</span>
              </button>
            );
          })}
        </div>
      </div>
    </section>
  );
}

/** v4.24.0 -- "Story Galaxy Explorer": the star map. Every glowing
 * star is a real Book in this galaxy, laid out on a deterministic
 * golden-angle spiral (`storyStarLayout()` -- stable across visits,
 * never random); every line is a real Canon connection
 * (`storyConnections()` -- shared primary hero, or shared
 * educational concept). Clicking a star selects that Book exactly
 * like clicking its card. Purely presentational -- zoom levels and
 * per-galaxy particle systems are declined in the release doc. */
function StoryStarMap({
  books,
  entitiesById,
  entitiesList,
  accent,
  selectedId,
  onSelect,
}: {
  books: CanonEntity[];
  entitiesById: Map<string, CanonEntity>;
  entitiesList: CanonEntity[];
  accent: string;
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const stars = useMemo(() => storyStarLayout(books), [books]);
  const connections = useMemo(
    () => storyConnections(books, entitiesById),
    [books, entitiesById],
  );

  if (stars.length === 0) {
    return null;
  }

  const starById = new Map(stars.map((star) => [star.book.id, star]));

  return (
    <div
      className="galaxy-star-map"
      style={{ "--galaxy-accent": accent } as CSSProperties}
    >
      <svg
        className="galaxy-star-map-lines"
        viewBox="0 0 100 100"
        preserveAspectRatio="none"
        aria-hidden="true"
      >
        {connections.map((connection) => {
          const a = starById.get(connection.aId);
          const b = starById.get(connection.bId);
          if (!a || !b) return null;
          return (
            <line
              key={`${connection.aId}-${connection.bId}`}
              className={`galaxy-star-map-line galaxy-star-map-line-${connection.kind}`}
              x1={a.x}
              y1={a.y}
              x2={b.x}
              y2={b.y}
            >
              <title>{connection.label}</title>
            </line>
          );
        })}
      </svg>

      {stars.map((star) => (
        <button
          key={star.book.id}
          type="button"
          className={[
            "galaxy-star-map-star",
            // v4.32.0 -- stars glow by real workflow stage.
            `galaxy-star-map-star-stage-${
              resolveBookWorkflow(star.book, entitiesList).actionId.split(".")[1]
            }`,
            selectedId === star.book.id ? "galaxy-star-map-star-selected" : "",
          ]
            .filter(Boolean)
            .join(" ")}
          style={{ left: `${star.x}%`, top: `${star.y}%` }}
          title={star.book.name}
          onClick={() => onSelect(star.book.id)}
        >
          <span className="galaxy-star-map-glow" aria-hidden="true" />
          <span className="galaxy-star-map-label">{star.book.name}</span>
        </button>
      ))}

      {connections.length > 0 && (
        <p className="galaxy-star-map-legend">
          <span className="galaxy-star-map-legend-hero">— shared hero</span>
          <span className="galaxy-star-map-legend-concept">— shared concept</span>
        </p>
      )}
    </div>
  );
}

/** v4.7.0 -- "Learning Road" (scoped to the one real prerequisite
 * chain this Canon has). Purely presentational; every step links to
 * the real Book that introduces it, or shows an honest "not yet in a
 * story" label when `step.book` is `null`. */
function LearningRoad({
  steps,
  onSelectBook,
}: {
  steps: LearningJourneyStep[];
  onSelectBook: (id: string) => void;
}) {
  return (
    <div className="galaxy-library-learning-road">
      <h3>Learning Road</h3>
      <ol>
        {steps.map((step, index) => (
          <li key={step.conceptId}>
            {step.book ? (
              <button
                type="button"
                className="galaxy-library-learning-road-node"
                onClick={() => onSelectBook(step.book!.id)}
              >
                {step.name}
              </button>
            ) : (
              <span className="galaxy-library-learning-road-node galaxy-library-learning-road-node-pending">
                {step.name}
              </span>
            )}
            {index < steps.length - 1 && (
              <span
                className="galaxy-library-learning-road-arrow"
                aria-hidden="true"
              >
                &rarr;
              </span>
            )}
          </li>
        ))}
      </ol>
    </div>
  );
}

export default function GalaxyLibrary({
  books,
  entitiesById,
  allEntities,
  selectedId,
  onSelect,
  actionLabel,
  onAction,
  onActiveGalaxyChange,
}: GalaxyLibraryProps) {
  const [view, setView] = useState<ViewState>({ mode: "grid" });
  const [seriesFilter, setSeriesFilter] = useState<string | null>(null);
  const [heroFilter, setHeroFilter] = useState<string | null>(null);
  const [ageFilter, setAgeFilter] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<
    "all" | "canon" | "draft"
  >("all");

  const [constellations, setConstellations] = useState<
    ConstellationSummary[]
  >([]);

  const activeGalaxy =
    view.mode === "galaxy" ? view.galaxy : null;

  const grouped = useMemo(
    () => groupBooksByGalaxy(books, entitiesById),
    [books, entitiesById],
  );

  // v4.24.0 -- honest "living universe" pulse for the library header:
  // the one real creation timestamp this Canon records
  // (ArtworkTake.generation.requested_at), via the same helper the
  // Stories landing already uses.
  const universeToday = useMemo(
    () => resolveUniverseToday(allEntities),
    [allEntities],
  );

  const galaxyBooks = useMemo(
    () => (activeGalaxy ? grouped.get(activeGalaxy) ?? [] : []),
    [activeGalaxy, grouped],
  );

  const heroesInGalaxy = useMemo(() => {
    if (galaxyBooks.length > 0) {
      const counts = new Map<string, { hero: CanonEntity; count: number }>();
      for (const book of galaxyBooks) {
        for (const hero of getBookCharacters(book, entitiesById)) {
          const existing = counts.get(hero.id);
          if (existing) {
            existing.count += 1;
          } else {
            counts.set(hero.id, { hero, count: 1 });
          }
        }
      }
      return Array.from(counts.values()).sort((a, b) => b.count - a.count);
    }
    // v4.7.1 -- "Galaxy Selection Integrity", Task 3 ("Make zero-state
    // productive"). A galaxy with 0 real Books can still have real
    // Characters registered to it (`Character.galaxy`) -- show them
    // honestly (0 Books each) rather than reporting "0 Heroes" just
    // because none has co-starred in a Book yet.
    if (!activeGalaxy) {
      return [];
    }
    return charactersInGalaxy(activeGalaxy, allEntities)
      .map((hero) => ({ hero, count: 0 }))
      .sort((a, b) => a.hero.name.localeCompare(b.hero.name));
  }, [galaxyBooks, entitiesById, activeGalaxy, allEntities]);

  // v4.7.1 -- Task 3. Real Concepts registered to this galaxy via its
  // real Characters' `curriculum_mapping` -- independent of Books, so
  // a story-less galaxy still shows real curriculum coverage.
  const galaxyConcepts = useMemo(
    () =>
      activeGalaxy
        ? conceptsInGalaxy(activeGalaxy, allEntities, entitiesById)
        : [],
    [activeGalaxy, allEntities, entitiesById],
  );

  const seriesInGalaxy = useMemo(
    () => Array.from(groupBooksBySeries(galaxyBooks).keys()),
    [galaxyBooks],
  );

  const galaxyHubAgeRange = useMemo(
    () => galaxyAgeRange(galaxyBooks),
    [galaxyBooks],
  );

  const galaxyLearningRoad = useMemo(
    () =>
      activeGalaxy
        ? learningRoadForGalaxy(galaxyBooks, allEntities, entitiesById)
        : null,
    [activeGalaxy, galaxyBooks, allEntities, entitiesById],
  );

  const filteredGalaxyBooks = useMemo(
    () =>
      galaxyBooks.filter((book) => {
        if (seriesFilter && bookSeries(book) !== seriesFilter) {
          return false;
        }
        if (
          heroFilter &&
          !getBookCharacters(book, entitiesById).some(
            (hero) => hero.id === heroFilter,
          )
        ) {
          return false;
        }
        if (ageFilter && resolveGradeBand(book) !== ageFilter) {
          return false;
        }
        if (statusFilter !== "all") {
          const status = readText(book, "status", "").toUpperCase();
          if (statusFilter === "canon" && status !== "CANON") {
            return false;
          }
          if (statusFilter === "draft" && status === "CANON") {
            return false;
          }
        }
        return true;
      }),
    [
      galaxyBooks,
      seriesFilter,
      heroFilter,
      ageFilter,
      statusFilter,
      entitiesById,
    ],
  );

  const heroCollections = useMemo(
    () => groupBooksByHero(filteredGalaxyBooks, entitiesById),
    [filteredGalaxyBooks, entitiesById],
  );

  useEffect(() => {
    if (!activeGalaxy) {
      setConstellations([]);
      return;
    }

    let cancelled = false;

    listConstellations(activeGalaxy)
      .then((result) => {
        if (!cancelled) {
          setConstellations(result);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setConstellations([]);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [activeGalaxy]);

  // Task 7 (partial) -- "Story Collections". Only automatically
  // derivable collections ship: "Newest Stories" (real, by
  // `book_number`), "Origin Stories" (real, `book_number === 1`
  // across every series/galaxy -- v4.7.0), and the real curriculum
  // grade bands (real, by `target_age`). Editorial collections the
  // PRD lists ("Parent Favorites", "Teacher Picks", "Holiday
  // Stories") have no signal anywhere in Canon and are declined --
  // see the release doc.
  const newestBooks = useMemo(
    () => [...books].sort((a, b) => readBookNumber(b) - readBookNumber(a)),
    [books],
  );

  const originBooks = useMemo(() => originStoryBooks(books), [books]);

  const gradeBandCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const book of books) {
      const band = resolveGradeBand(book);
      if (band) {
        counts.set(band, (counts.get(band) ?? 0) + 1);
      }
    }
    return counts;
  }, [books]);

  // v4.32.0 -- "Suggested Journeys": per-concept curated collections
  // derived from real educational_concepts ("The World of Vectors").
  const conceptJourneys = useMemo(() => {
    const counts = new Map<string, number>();
    for (const book of books) {
      const concepts = book.data.educational_concepts;
      if (!Array.isArray(concepts)) continue;
      for (const raw of concepts) {
        if (typeof raw !== "string" || !raw.trim()) continue;
        const key = raw.trim().toLowerCase();
        counts.set(key, (counts.get(key) ?? 0) + 1);
      }
    }
    return Array.from(counts.entries())
      .sort((a, b) => a[0].localeCompare(b[0]))
      .map(([key, count]) => ({
        key,
        label: `The World of ${key.charAt(0).toUpperCase()}${key.slice(1)}`,
        count,
      }));
  }, [books]);

  const collectionBooks = useMemo(() => {
    if (view.mode !== "collection") {
      return [];
    }
    if (view.key === "newest") {
      return newestBooks;
    }
    if (view.key === "origin") {
      return originBooks;
    }
    if (view.key.startsWith("concept:")) {
      const concept = view.key.slice("concept:".length);
      return books.filter((book) => {
        const concepts = book.data.educational_concepts;
        return (
          Array.isArray(concepts) &&
          concepts.some(
            (raw) =>
              typeof raw === "string" &&
              raw.trim().toLowerCase() === concept,
          )
        );
      });
    }
    return books.filter((book) => resolveGradeBand(book) === view.key);
  }, [view, newestBooks, originBooks, books]);

  // v4.7.1 -- "Galaxy Selection Integrity", Task 4 ("Preserve
  // navigation history"). Per-galaxy, not global: each galaxy
  // remembers its own filters and last-open Book, restored on
  // re-entry, saved when leaving. A plain ref (not state) since this
  // is UI memory, not something that should trigger a re-render or
  // Canon fetch on its own.
  const galaxyHistoryRef = useRef<
    Map<
      UniverseGalaxyKey,
      {
        seriesFilter: string | null;
        heroFilter: string | null;
        ageFilter: string | null;
        statusFilter: "all" | "canon" | "draft";
        selectedBookId: string | null;
      }
    >
  >(new Map());

  function saveGalaxyHistory(galaxy: UniverseGalaxyKey) {
    galaxyHistoryRef.current.set(galaxy, {
      seriesFilter,
      heroFilter,
      ageFilter,
      statusFilter,
      selectedBookId: selectedId,
    });
  }

  // v4.7.1 -- "Galaxy Selection Integrity", Task 1 ("Clear
  // incompatible book selection"). The guiding rule: "A story may
  // appear in related recommendations across the universe, but it
  // may only appear as a primary Book inside the Galaxy where Canon
  // says it belongs." Whenever the open Galaxy changes and the
  // currently selected Book does not resolve to it, the selection is
  // cleared -- the direct fix for the reported bug (a Calculus Book
  // staying visible after selecting Number Theory).
  useEffect(() => {
    if (!activeGalaxy || !selectedId) {
      return;
    }
    const selectedBook = entitiesById.get(selectedId);
    if (!selectedBook) {
      return;
    }
    if (resolveBookGalaxy(selectedBook, entitiesById) !== activeGalaxy) {
      onSelect(null);
    }
  }, [activeGalaxy, selectedId, entitiesById, onSelect]);

  useEffect(() => {
    onActiveGalaxyChange?.(activeGalaxy);
  }, [activeGalaxy, onActiveGalaxyChange]);

  function openGalaxy(galaxy: UniverseGalaxyKey) {
    if (activeGalaxy && activeGalaxy !== galaxy) {
      saveGalaxyHistory(activeGalaxy);
    }
    const saved = galaxyHistoryRef.current.get(galaxy);
    setSeriesFilter(saved?.seriesFilter ?? null);
    setHeroFilter(saved?.heroFilter ?? null);
    setAgeFilter(saved?.ageFilter ?? null);
    setStatusFilter(saved?.statusFilter ?? "all");
    setView({ mode: "galaxy", galaxy });
    if (saved?.selectedBookId) {
      const book = entitiesById.get(saved.selectedBookId);
      if (book && resolveBookGalaxy(book, entitiesById) === galaxy) {
        onSelect(saved.selectedBookId);
      }
    }
  }

  function backToGrid() {
    if (activeGalaxy) {
      saveGalaxyHistory(activeGalaxy);
    }
    setView({ mode: "grid" });
  }

  function openCollection(key: string, label: string) {
    setView({ mode: "collection", key, label });
  }

  function scrollToCollections() {
    document
      .getElementById("galaxy-library-collections-anchor")
      ?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  if (view.mode === "grid") {
    const galaxiesWithCounts = (
      Object.keys(GALAXY_LABELS) as UniverseGalaxyKey[]
    )
      .filter((key) => key !== "uncharted")
      .map((key) => {
        const keyBooks = grouped.get(key) ?? [];
        return {
          key,
          stats: galaxyStats(keyBooks, allEntities),
        };
      });

    const uncharted = grouped.get("uncharted") ?? [];

    return (
      <div className="galaxy-library">
        <header className="galaxy-library-header galaxy-library-header-cosmic">
          <span className="galaxy-library-starfield" aria-hidden="true">
            {Array.from({ length: 10 }, (_, i) => (
              <span key={i} className={`galaxy-library-star galaxy-library-star-${i}`} />
            ))}
          </span>
          <p className="galaxy-library-eyebrow">STORY FORGE</p>
          <h2>Story Galaxy Library</h2>
          <p>
            Every adventure has a home in the Mathematical Universe --
            explore by galaxy, or jump to a collection below.
          </p>
          {universeToday.illustrationsThisWeek > 0 && (
            <p className="galaxy-library-week">
              ✨ {universeToday.illustrationsThisWeek} illustration
              {universeToday.illustrationsThisWeek === 1 ? "" : "s"} generated
              this week
            </p>
          )}
        </header>

        {onAction && actionLabel && (
          <section className="galaxy-library-observatory">
            <div className="galaxy-library-observatory-copy">
              <span className="galaxy-library-observatory-kicker">
                Creative Observatory
              </span>
              <strong>The Story Architect is ready.</strong>
              <span>Tell it your idea, and it grounds itself in real Canon.</span>
            </div>
            <Button onClick={onAction}>{actionLabel}</Button>
          </section>
        )}

        <FeaturedAdventure
          books={books}
          entitiesById={entitiesById}
          allEntities={allEntities}
          onSelect={(id) => onSelect(id)}
        />

        <div className="galaxy-library-collections">
          <button
            type="button"
            className="galaxy-library-collection-chip"
            onClick={() => openCollection("newest", "Newest Stories")}
          >
            Newest Stories
            <Badge tone="neutral">{newestBooks.length}</Badge>
          </button>

          {originBooks.length > 0 && (
            <button
              type="button"
              className="galaxy-library-collection-chip"
              onClick={() => openCollection("origin", "Origin Stories")}
            >
              Origin Stories
              <Badge tone="neutral">{originBooks.length}</Badge>
            </button>
          )}

          {GRADE_BANDS.map((band) => {
            const count = gradeBandCounts.get(band.key) ?? 0;
            if (count === 0) {
              return null;
            }
            return (
              <button
                type="button"
                key={band.key}
                className="galaxy-library-collection-chip"
                onClick={() => openCollection(band.key, band.label)}
              >
                {band.label}
                <Badge tone="neutral">{count}</Badge>
              </button>
            );
          })}

          {/* v4.32.0 -- Suggested Journeys from real concepts. */}
          {conceptJourneys.map((journey) => (
            <button
              type="button"
              key={`concept-${journey.key}`}
              className="galaxy-library-collection-chip galaxy-library-journey-chip"
              onClick={() =>
                openCollection(`concept:${journey.key}`, journey.label)
              }
            >
              🌍 {journey.label}
              <Badge tone="neutral">{journey.count}</Badge>
            </button>
          ))}
        </div>

        <div className="galaxy-library-grid">
          {galaxiesWithCounts.map(({ key, stats }) => (
            <button
              type="button"
              key={key}
              className="galaxy-library-card"
              style={
                {
                  "--galaxy-accent": GALAXY_ACCENTS[key],
                } as CSSProperties
              }
              onClick={() => openGalaxy(key)}
            >
              <span
                className="galaxy-library-card-swatch"
                aria-hidden="true"
              />
              <strong>{GALAXY_TITLES[key]}</strong>
              {GALAXY_SUBTITLES[key] && (
                <span className="galaxy-library-card-subtitle">
                  {GALAXY_SUBTITLES[key]}
                </span>
              )}
              <div className="galaxy-library-card-stats">
                <span>
                  {stats.bookCount}{" "}
                  {stats.bookCount === 1 ? "Story" : "Stories"}
                </span>
                <span>
                  {stats.conceptCount}{" "}
                  {stats.conceptCount === 1 ? "Concept" : "Concepts"}
                </span>
                {stats.canonPercent !== null && (
                  <span>{stats.canonPercent}% Canon</span>
                )}
              </div>
            </button>
          ))}

          {uncharted.length > 0 && (
            <button
              type="button"
              className="galaxy-library-card galaxy-library-card-uncharted"
              onClick={() => openGalaxy("uncharted")}
            >
              <span
                className="galaxy-library-card-swatch"
                aria-hidden="true"
              />
              <strong>Uncharted Space</strong>
              <span className="galaxy-library-card-subtitle">
                Stories not yet linked to a hero with a charted galaxy
              </span>
              <div className="galaxy-library-card-stats">
                <span>
                  {uncharted.length}{" "}
                  {uncharted.length === 1 ? "Story" : "Stories"}
                </span>
              </div>
            </button>
          )}
        </div>

        {books.length === 0 && (
          <EmptyState
            icon="🔭"
            title="The Story Galaxy is waiting."
            description="No stories exist yet -- every galaxy above is ready for its first adventure."
            action={
              onAction && actionLabel ? (
                <Button onClick={onAction}>{actionLabel}</Button>
              ) : undefined
            }
          />
        )}
      </div>
    );
  }

  if (view.mode === "collection") {
    return (
      <div className="galaxy-library">
        <button
          type="button"
          className="galaxy-library-back"
          onClick={backToGrid}
        >
          &larr; All Galaxies
        </button>

        <header className="galaxy-library-header">
          <p className="galaxy-library-eyebrow">COLLECTION</p>
          <h2>{view.label}</h2>
        </header>

        <BookCardGrid
          books={collectionBooks}
          entitiesById={entitiesById}
          allEntities={allEntities}
          selectedId={selectedId}
          onSelect={onSelect}
        />
      </div>
    );
  }

  // view.mode === "galaxy"
  const galaxy = view.galaxy;
  const accent = GALAXY_ACCENTS[galaxy];

  // v4.7.1 -- "Galaxy Selection Integrity", Task 2 ("Explain current
  // scope"). Three real states, in priority order: a Book is open
  // ("{Galaxy} -> {Series} -> {Book}"), a Hero filter is active
  // ("{Galaxy} -> {Hero}"), or neither ("Showing stories in
  // {Galaxy}"). Never invents a Constellation segment here -- see
  // `resolveBookClassification()`'s own note on why.
  const openGalaxyBook = selectedId
    ? galaxyBooks.find((book) => book.id === selectedId) ?? null
    : null;
  const activeHero = heroFilter
    ? heroesInGalaxy.find((entry) => entry.hero.id === heroFilter)?.hero ??
      null
    : null;
  const galaxyBreadcrumb = openGalaxyBook
    ? `${GALAXY_TITLES[galaxy]} → ${
        bookSeries(openGalaxyBook) || "Story"
      } → ${openGalaxyBook.name}`
    : activeHero
      ? `${GALAXY_TITLES[galaxy]} → ${activeHero.name}`
      : `Showing stories in ${GALAXY_TITLES[galaxy]}`;

  return (
    <div className="galaxy-library">
      <button
        type="button"
        className="galaxy-library-back"
        onClick={backToGrid}
      >
        &larr; All Galaxies
      </button>

      <header
        className="galaxy-library-header galaxy-library-detail-header"
        style={
          {
            "--galaxy-accent": accent,
          } as CSSProperties
        }
      >
        <p className="galaxy-library-eyebrow">GALAXY</p>
        <h2>{GALAXY_TITLES[galaxy]}</h2>
        {GALAXY_SUBTITLES[galaxy] && <p>{GALAXY_SUBTITLES[galaxy]}</p>}
        <p className="galaxy-library-breadcrumb">{galaxyBreadcrumb}</p>
      </header>

      {/* v4.7.0 -- "Galaxy Hub". Direct fix for the user's "Where are
          the stories?" critique: real Heroes/Stories/Concepts/Reader
          Age stats plus a "Continue Exploring" jump, before any book
          list, so the galaxy feels like a place with real inhabitants
          rather than an empty label above a shelf. */}
      <div
        className="galaxy-library-hub"
        style={{ "--galaxy-accent": accent } as CSSProperties}
      >
        <div className="galaxy-library-hub-stats">
          <span>
            <strong>{galaxyBooks.length}</strong>{" "}
            {galaxyBooks.length === 1 ? "Story" : "Stories"}
          </span>
          <span>
            <strong>{heroesInGalaxy.length}</strong>{" "}
            {heroesInGalaxy.length === 1 ? "Hero" : "Heroes"}
          </span>
          {galaxyHubAgeRange && (
            <span>
              Ages <strong>{galaxyHubAgeRange.min}-{galaxyHubAgeRange.max}</strong>
            </span>
          )}
          {/* v4.7.1 -- Task 3, real Concepts already registered to
              this galaxy via its real Characters' `curriculum_mapping`
              -- independent of Books, so a story-less galaxy still
              shows real curriculum coverage instead of "0". */}
          {galaxyConcepts.length > 0 && (
            <span>
              <strong>{galaxyConcepts.length}</strong>{" "}
              {galaxyConcepts.length === 1 ? "Concept" : "Concepts"}
            </span>
          )}
        </div>

        {heroesInGalaxy.length > 0 && (
          <div className="galaxy-library-hub-heroes">
            {heroesInGalaxy.map(({ hero, count }) => (
              <span key={hero.id} className="galaxy-library-hub-hero-chip">
                {hero.name}
                <Badge tone="neutral">{count}</Badge>
              </span>
            ))}
          </div>
        )}

        {galaxyBooks.length > 0 ? (
          <Button variant="secondary" onClick={scrollToCollections}>
            Continue Exploring
          </Button>
        ) : (
          // v4.7.1 -- Task 3, "one primary action: create the first
          // story here". A story-less galaxy still gets a real,
          // Galaxy-named call to action rather than a dead end.
          onAction &&
          actionLabel && (
            <Button onClick={onAction}>
              + Forge a {GALAXY_TITLES[galaxy]} Story
            </Button>
          )
        )}
      </div>

      {/* v4.24.0 -- the Story Galaxy star map: where the galaxy's
          stories live. Uses the same filtered book set as the shelves
          below, so filters shape the sky too. */}
      {filteredGalaxyBooks.length > 0 && (
        <StoryStarMap
          books={filteredGalaxyBooks}
          entitiesById={entitiesById}
          entitiesList={allEntities}
          accent={accent}
          selectedId={selectedId}
          onSelect={onSelect}
        />
      )}

      {galaxyLearningRoad && (
        <LearningRoad steps={galaxyLearningRoad} onSelectBook={onSelect} />
      )}

      {/* Task 2 (partial) -- real Constellation Canon records for this
          galaxy, shown honestly. No Book is ever bucketed into one of
          these: Concepts carry no constellation link in this
          Foundation's Canon yet (see storyGalaxyProfile.ts). */}
      <div className="galaxy-library-constellations">
        <h3>Constellations Charted</h3>
        {constellations.length === 0 ? (
          <p className="galaxy-library-constellations-empty">
            No constellations charted in this galaxy yet.
          </p>
        ) : (
          <ul>
            {constellations.map((constellation) => (
              <li key={constellation.constellation_id}>
                <strong>{constellation.display_name}</strong>
                <span>No stories placed here yet</span>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div id="galaxy-library-collections-anchor" />

      {/* Task 6 (partial) -- Story Discovery filters: only facets with
          a real, per-book Canon field ship (Series, Hero, Reader Age,
          Published/Draft). See the release doc for declined facets
          (Constellation, Symbol, Difficulty, Curriculum, Learning
          Goal -- none has real per-book data today). */}
      <div className="galaxy-library-filters">
        {seriesInGalaxy.length > 1 && (
          <div className="galaxy-library-filter-group">
            <span>Series</span>
            <div className="galaxy-library-chip-row">
              <button
                type="button"
                className={
                  seriesFilter === null
                    ? "galaxy-library-chip galaxy-library-chip-active"
                    : "galaxy-library-chip"
                }
                onClick={() => setSeriesFilter(null)}
              >
                All
              </button>
              {seriesInGalaxy.map((series) => (
                <button
                  type="button"
                  key={series}
                  className={
                    seriesFilter === series
                      ? "galaxy-library-chip galaxy-library-chip-active"
                      : "galaxy-library-chip"
                  }
                  onClick={() => setSeriesFilter(series)}
                >
                  {series}
                </button>
              ))}
            </div>
          </div>
        )}

        {heroesInGalaxy.length > 0 && (
          <div className="galaxy-library-filter-group">
            <span>Hero</span>
            <div className="galaxy-library-chip-row">
              <button
                type="button"
                className={
                  heroFilter === null
                    ? "galaxy-library-chip galaxy-library-chip-active"
                    : "galaxy-library-chip"
                }
                onClick={() => setHeroFilter(null)}
              >
                All
              </button>
              {heroesInGalaxy.map(({ hero, count }) => (
                <button
                  type="button"
                  key={hero.id}
                  className={
                    heroFilter === hero.id
                      ? "galaxy-library-chip galaxy-library-chip-active"
                      : "galaxy-library-chip"
                  }
                  onClick={() => setHeroFilter(hero.id)}
                >
                  {hero.name} ({count})
                </button>
              ))}
            </div>
          </div>
        )}

        <div className="galaxy-library-filter-group">
          <span>Reader Age</span>
          <div className="galaxy-library-chip-row">
            <button
              type="button"
              className={
                ageFilter === null
                  ? "galaxy-library-chip galaxy-library-chip-active"
                  : "galaxy-library-chip"
              }
              onClick={() => setAgeFilter(null)}
            >
              All
            </button>
            {GRADE_BANDS.filter((band) =>
              galaxyBooks.some(
                (book) => resolveGradeBand(book) === band.key,
              ),
            ).map((band) => (
              <button
                type="button"
                key={band.key}
                className={
                  ageFilter === band.key
                    ? "galaxy-library-chip galaxy-library-chip-active"
                    : "galaxy-library-chip"
                }
                onClick={() => setAgeFilter(band.key)}
              >
                {band.label}
              </button>
            ))}
          </div>
        </div>

        <div className="galaxy-library-filter-group">
          <span>Status</span>
          <div className="galaxy-library-chip-row">
            {(["all", "canon", "draft"] as const).map((status) => (
              <button
                type="button"
                key={status}
                className={
                  statusFilter === status
                    ? "galaxy-library-chip galaxy-library-chip-active"
                    : "galaxy-library-chip"
                }
                onClick={() => setStatusFilter(status)}
              >
                {status === "all"
                  ? "All"
                  : status === "canon"
                    ? "Published"
                    : "Draft"}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* v4.7.0 -- Hero Collections replace the old series-only
          shelves as the primary browse axis (the user's own "biggest
          missing piece" ask). Every real co-starring hero on a
          filtered book gets a shelf; a hero with 0 books after
          filtering simply doesn't appear (no empty shelves). */}
      {heroCollections.map((collection) => (
        <HeroCollectionShelf
          key={collection.hero.id}
          collection={collection}
          entitiesById={entitiesById}
          allEntities={allEntities}
          accent={accent}
          selectedId={selectedId}
          onSelect={onSelect}
        />
      ))}

      {filteredGalaxyBooks.length === 0 && (
        <div className="galaxy-library-empty-shelf">
          {/* v4.7.1 -- Task 3. Distinguishes a truly story-less galaxy
              (Number Theory today) from a real galaxy narrowed to 0 by
              the filters above -- two different situations, two
              different honest messages. */}
          {galaxyBooks.length === 0
            ? `This galaxy is ready for its first adventure. No ${GALAXY_TITLES[galaxy]} stories yet.`
            : "No stories match these filters yet."}
        </div>
      )}
    </div>
  );
}
