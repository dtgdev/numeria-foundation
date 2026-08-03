import {
  useEffect,
  useMemo,
  useState,
} from "react";
import type { CSSProperties } from "react";

import type { CanonEntity } from "../../../../api";
import {
  listConstellations,
  type ConstellationSummary,
} from "../../../../api/constellations";

import { Badge, Button } from "../../../../components/ui";
import EntityCard from "../../../../shared/library/EntityLibrary/EntityCard";

import { getBookCharacters, readText } from "../../storyProfile";
import {
  bookSeries,
  galaxyStats,
  GALAXY_ACCENTS,
  GALAXY_LABELS,
  GALAXY_SUBTITLES,
  GALAXY_TITLES,
  GRADE_BANDS,
  groupBooksByGalaxy,
  groupBooksBySeries,
  resolveGradeBand,
  type UniverseGalaxyKey,
} from "../../storyGalaxyProfile";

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
  onSelect: (id: string) => void;
  actionLabel?: string;
  onAction?: () => void;
}

function bookDescription(
  book: CanonEntity,
  entitiesById: Map<string, CanonEntity>,
): string {
  const summary = readText(
    book,
    "summary",
    "A story from the living Numeria canon.",
  );
  const heroCount = getBookCharacters(book, entitiesById).length;
  return heroCount > 0
    ? `${summary} · ${heroCount} ${heroCount === 1 ? "Hero" : "Heroes"}`
    : summary;
}

function bookNumber(book: CanonEntity): number {
  const value = book.data.book_number;
  return typeof value === "number" ? value : 0;
}

function BookCardList({
  books,
  entitiesById,
  selectedId,
  onSelect,
}: {
  books: CanonEntity[];
  entitiesById: Map<string, CanonEntity>;
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  if (books.length === 0) {
    return (
      <div className="galaxy-library-empty-shelf">
        No stories here yet.
      </div>
    );
  }

  return (
    <div className="galaxy-library-book-grid">
      {books.map((book) => (
        <EntityCard
          key={book.id}
          id={book.id}
          name={book.name}
          type={book.type}
          selected={selectedId === book.id}
          description={bookDescription(book, entitiesById)}
          icon={book.type === "Book" ? "📖" : "🎬"}
          onSelect={() => onSelect(book.id)}
        />
      ))}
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

  const galaxyBooks = useMemo(
    () => (activeGalaxy ? grouped.get(activeGalaxy) ?? [] : []),
    [activeGalaxy, grouped],
  );

  const heroesInGalaxy = useMemo(() => {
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
  }, [galaxyBooks, entitiesById]);

  const seriesInGalaxy = useMemo(
    () => Array.from(groupBooksBySeries(galaxyBooks).keys()),
    [galaxyBooks],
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

  const shelves = useMemo(
    () => groupBooksBySeries(filteredGalaxyBooks),
    [filteredGalaxyBooks],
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
  // `book_number`) and the real curriculum grade bands (real, by
  // `target_age`). Editorial collections the PRD lists ("Parent
  // Favorites", "Teacher Picks", "Holiday Stories") have no signal
  // anywhere in Canon and are declined -- see the release doc.
  const newestBooks = useMemo(
    () => [...books].sort((a, b) => bookNumber(b) - bookNumber(a)),
    [books],
  );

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

  const collectionBooks = useMemo(() => {
    if (view.mode !== "collection") {
      return [];
    }
    return view.key === "newest"
      ? newestBooks
      : books.filter((book) => resolveGradeBand(book) === view.key);
  }, [view, newestBooks, books]);

  function openGalaxy(galaxy: UniverseGalaxyKey) {
    setSeriesFilter(null);
    setHeroFilter(null);
    setAgeFilter(null);
    setStatusFilter("all");
    setView({ mode: "galaxy", galaxy });
  }

  function backToGrid() {
    setView({ mode: "grid" });
  }

  function openCollection(key: string, label: string) {
    setView({ mode: "collection", key, label });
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
        <header className="galaxy-library-header">
          <p className="galaxy-library-eyebrow">STORY FORGE</p>
          <h2>Story Galaxy Library</h2>
          <p>
            Every adventure has a home in the Mathematical Universe --
            explore by galaxy, or jump to a collection below.
          </p>
        </header>

        {onAction && actionLabel && (
          <Button fullWidth onClick={onAction}>
            {actionLabel}
          </Button>
        )}

        <div className="galaxy-library-collections">
          <button
            type="button"
            className="galaxy-library-collection-chip"
            onClick={() => openCollection("newest", "Newest Stories")}
          >
            Newest Stories
            <Badge tone="neutral">{newestBooks.length}</Badge>
          </button>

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
          <div className="galaxy-library-empty-shelf">
            No stories yet -- forge the first adventure in the Numeria
            universe.
          </div>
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

        <BookCardList
          books={collectionBooks}
          entitiesById={entitiesById}
          selectedId={selectedId}
          onSelect={onSelect}
        />
      </div>
    );
  }

  // view.mode === "galaxy"
  const galaxy = view.galaxy;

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
            "--galaxy-accent": GALAXY_ACCENTS[galaxy],
          } as CSSProperties
        }
      >
        <p className="galaxy-library-eyebrow">GALAXY</p>
        <h2>{GALAXY_TITLES[galaxy]}</h2>
        {GALAXY_SUBTITLES[galaxy] && <p>{GALAXY_SUBTITLES[galaxy]}</p>}
      </header>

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

      {Array.from(shelves.entries()).map(([series, seriesBooks]) => (
        <div className="galaxy-library-shelf" key={series}>
          <h3>{series}</h3>
          <BookCardList
            books={seriesBooks}
            entitiesById={entitiesById}
            selectedId={selectedId}
            onSelect={onSelect}
          />
        </div>
      ))}

      {filteredGalaxyBooks.length === 0 && (
        <div className="galaxy-library-empty-shelf">
          No stories match these filters yet.
        </div>
      )}
    </div>
  );
}
