import { useEffect, useMemo, useState } from "react";

import { Badge, Button, Card, EmptyState, StatusMessage } from "../../components/ui";
import type { BadgeTone } from "../../components/ui";

import { useStudio } from "../../hooks";
import { useResumeHost } from "../../drafts/useResumeHost";

import { bookArtifactUrl, compileBook } from "../../api/bookStudio";
import type { BookCompileResult } from "../../api/bookStudio";

import BookPagePreview from "./BookPagePreview";
import BookReader from "./BookReader";
import { resolveBooks, type BookPageView } from "./bookProfile";
import { duplicateIdPaths, similarTitleIds } from "../../workflow/canonSafeSelection";
import DuplicateIdTile from "../../components/integrity/DuplicateIdTile";
import BookIdentityMeta from "../../components/integrity/BookIdentityMeta";
import {
  resolveBookExperience,
  resolveBookIntelligence,
  resolveNextStep,
  resolveProductionStats,
  describeFinding,
  findNextChapterMissingLearning,
  findNextUnwrittenChapter,
  findNextUnillustratedChapter,
  resolveChapterState,
  CHAPTER_STATE_LABEL,
  CHAPTER_STATE_ICON,
  LAST_OPENED_BOOK_KEY,
} from "./bookExperience";
import type { BookChapter } from "./bookExperience";
import ProductionWorkflowCard from "./ProductionWorkflowCard";
import IllustrationProductionScreen from "./IllustrationProductionScreen";
import LearningAuthoringScreen from "./LearningAuthoringScreen";
import { createProduction, getReleaseReadiness } from "../../api/productionStudio";
import type { ReleaseReadiness } from "../../api/productionStudio";
import { resolveProductionForBook } from "../ProductionStudio/productionProfile";
import { resolveCharacterPresence } from "../CharacterStudio/characterProfile";
import {
  resolveBookGeography,
  resolveLocationProfile,
} from "../WorldStudio/locationAtlas";
import { setPendingWrite } from "../StoryStudio/writingSession";

import "./BookStudio.css";

function readinessTone(ready: boolean): BadgeTone {
  return ready ? "success" : "warning";
}

function diagnosticTone(severity: string): BadgeTone {
  if (severity === "ERROR") return "danger";
  if (severity === "WARNING") return "warning";
  return "neutral";
}

/** v4.22.0 -- "Immersive Book Experience".
 *
 * Book Studio, rebuilt around the book itself instead of its
 * metadata: a cover-led hero with real statistics, a chapter
 * journey drawn from the book's actual Scenes (including the full
 * manuscripts the Story Architect writes), a one-click full-screen
 * Reading Experience, an honest production readiness panel, and a
 * Learning panel resolved against real Concept and Character Canon.
 *
 * Everything the v0.71.0 Book Studio could do survives: the compile
 * action, artifact viewers, and the per-page dependency checklist
 * live inside the Production section (pages exist only for
 * page-composed books). All display logic is deterministic --
 * see `bookExperience.ts` for the honest-data contract.
 */
export default function BookStudio() {
  const {
    scopedEntities: entities,
    selectEntity,
    setActiveSection,
    setActiveProductionId,
    refreshStudio,
  } = useStudio();

  const books = useMemo(() => resolveBooks(entities), [entities]);
  // Canon-Safe Story Workspace (D2, spec §2.1): duplicate-ID Books are
  // shown once as integrity tiles and are never selectable; only Books
  // with a unique ID can be opened, and none is opened by default when
  // there is more than one.
  const duplicateBookIds = useMemo(() => duplicateIdPaths(entities, "Book"), [entities]);
  const similarBookIds = useMemo(
    () => similarTitleIds(entities.filter((entity) => entity.type === "Book")),
    [entities],
  );
  const selectableBooks = useMemo(
    () => books.filter((book) => !duplicateBookIds.has(book.id)),
    [books, duplicateBookIds],
  );

  // v4.28.0 -- workspace memory: reopen the book the author was last
  // working on (localStorage; falls back to the first book when the
  // remembered one no longer exists).
  const [selectedBookId, setSelectedBookId] = useState<string>(() => {
    try {
      const remembered = window.localStorage.getItem(LAST_OPENED_BOOK_KEY);
      if (remembered && selectableBooks.some((book) => book.id === remembered)) {
        return remembered;
      }
    } catch {
      /* storage unavailable */
    }
    // Never default to the first Book; a lone selectable Book is fine.
    return selectableBooks.length === 1 && books.length === 1 ? selectableBooks[0].id : "";
  });

  useEffect(() => {
    if (!selectedBookId) return;
    try {
      window.localStorage.setItem(LAST_OPENED_BOOK_KEY, selectedBookId);
    } catch {
      /* storage unavailable */
    }
  }, [selectedBookId]);
  const [selectedPageId, setSelectedPageId] = useState<string>("");
  const [compiling, setCompiling] = useState(false);
  const [compileError, setCompileError] = useState<string | null>(null);
  const [compileResult, setCompileResult] =
    useState<BookCompileResult | null>(null);
  const [readingFrom, setReadingFrom] = useState<number | null>(null);
  // v5.2.0 -- "Production Workflow Card": the chapter currently open
  // in the in-Studio Illustration production screen, or null when
  // it's closed. A real BookChapter, never just a number -- the
  // screen needs the Scene's own summary/beat/sceneArtworkId, not a
  // re-lookup.
  const [illustratingChapter, setIllustratingChapter] =
    useState<BookChapter | null>(null);
  // v5.4.0 -- "Book Creation Flow": the chapter currently open in the
  // Learning Model authoring screen, mirroring `illustratingChapter`
  // exactly.
  const [editingLearningChapter, setEditingLearningChapter] =
    useState<BookChapter | null>(null);

  // Studio Draft Lane: Home "Resume" of a learning-block draft opens its
  // chapter's Learning Model screen once the book is loaded.
  const [resumeLearningSceneId, setResumeLearningSceneId] = useState<string | null>(null);
  useResumeHost(["learning-block"], (request) => {
    if (!request.targetId) return;
    const scene = entities.find((entity) => entity.id === request.targetId);
    const bookId = (scene?.data.book as { id?: string } | undefined)?.id;
    if (bookId) setSelectedBookId(bookId);
    setResumeLearningSceneId(request.targetId);
  });
  // v5.4.0 -- true while Continue Creating is finding-or-creating the
  // book's Production and handing off to Production Studio for the
  // "publish" step. A real async operation (a Production entity may
  // need to be created), so the button needs a busy state rather than
  // pretending the hand-off is instant.
  const [preparingPublish, setPreparingPublish] = useState(false);
  const [publishError, setPublishError] = useState<string | null>(null);
  // v5.5.0 -- "Creative Continuity & Production Confidence". A
  // concise preflight of the same governed gates Production Studio's
  // Release Ceremony itself checks (`getReleaseReadiness()`, v5.0.0),
  // shown here so a producer sees exactly what's complete or
  // blocking *before* clicking through -- never a duplicated gate
  // check, always the real endpoint. Null when there's no Production
  // yet (nothing to preflight) or the ladder isn't at "publish" yet.
  const [publishPreflight, setPublishPreflight] =
    useState<ReleaseReadiness | null>(null);
  const [showComposition, setShowComposition] = useState(false);

  const selectedBook =
    selectableBooks.find((book) => book.id === selectedBookId) ??
    (selectableBooks.length === 1 && books.length === 1 ? selectableBooks[0] : null);

  const experience = useMemo(
    () =>
      selectedBook
        ? resolveBookExperience(selectedBook.entity, entities)
        : null,
    [selectedBook, entities],
  );

  useEffect(() => {
    if (!resumeLearningSceneId || !experience) return;
    const chapter = experience.chapters.find((c) => c.scene.id === resumeLearningSceneId);
    if (chapter) {
      setEditingLearningChapter(chapter);
      setResumeLearningSceneId(null);
    }
  }, [resumeLearningSceneId, experience]);

  // v4.31.0 -- the Chapter Learning Model + deterministic educational
  // completeness (client mirror of EducationalCompletenessValidator).
  const intelligence = useMemo(
    () =>
      selectedBook
        ? resolveBookIntelligence(selectedBook.entity, entities)
        : null,
    [selectedBook, entities],
  );

  // v5.5.0 -- "Creative Continuity & Production Confidence". Fetch
  // the real preflight the moment the ladder actually reaches
  // "publish" for this book -- re-runs whenever the book, its
  // Production, or the underlying entities change, so the preflight
  // never goes stale after a producer publishes another take or
  // writes another chapter elsewhere in Book Studio. Silently clears
  // (rather than erroring) when there's no Production yet -- that's
  // the expected state right up until "Continue Creating" creates
  // one, not a failure.
  useEffect(() => {
    if (!selectedBook || !experience) {
      setPublishPreflight(null);
      return;
    }
    const step = resolveNextStep(selectedBook.entity, experience);
    if (step.kind !== "publish") {
      setPublishPreflight(null);
      return;
    }
    const existing = resolveProductionForBook(entities, selectedBook.id);
    const productionId = existing?.id;
    if (!productionId) {
      setPublishPreflight(null);
      return;
    }
    let cancelled = false;
    getReleaseReadiness(productionId)
      .then((readiness) => {
        if (!cancelled) setPublishPreflight(readiness);
      })
      .catch(() => {
        if (!cancelled) setPublishPreflight(null);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedBook, experience, entities]);

  // v5.2.0 -- "Production Workflow Card": per-row actions. Each row
  // targets a real chapter the row's own resolver found (see
  // `bookExperience.ts`'s `findNextUnwrittenChapter`/
  // `findNextUnillustratedChapter`) -- never the ladder's single
  // highest-priority recommendation.
  function handleWriteChapter(chapter: BookChapter) {
    if (!selectedBook) return;
    setPendingWrite(selectedBook.id, chapter.scene.id);
    selectEntity(selectedBook.id);
    setActiveSection("stories");
  }

  function handleIllustrateChapter(chapter: BookChapter) {
    setIllustratingChapter(chapter);
  }

  function handleEditLearning(chapter: BookChapter) {
    setEditingLearningChapter(chapter);
  }

  const selectedPage: BookPageView | null =
    selectedBook?.pages.find((page) => page.id === selectedPageId) ??
    selectedBook?.pages[0] ??
    null;

  function handleSelectBook(bookId: string) {
    setSelectedBookId(bookId);
    setSelectedPageId("");
    setCompileResult(null);
    setCompileError(null);
    setReadingFrom(null);
    setShowComposition(false);
  }

  async function handleCompile() {
    if (!selectedBook) return;

    setCompiling(true);
    setCompileError(null);

    try {
      const result = await compileBook(selectedBook.id);
      setCompileResult(result);
    } catch (error) {
      setCompileError(
        error instanceof Error ? error.message : "Compile failed.",
      );
    } finally {
      setCompiling(false);
    }
  }

  // v5.3.0/v5.4.0 -- "The Creative Producer" / "Book Creation Flow":
  // one deterministic "Continue Creating" button, reusing the exact
  // `resolveNextStep()` ladder (write > illustrate > learning >
  // publish > compile > read). It's the Hero's single smart action --
  // clicking it performs whichever real step the ladder finds next,
  // through the exact same handlers the per-row buttons use.
  //
  // v5.4.0 adds the "learning" and "publish" branches: "learning"
  // opens the same `LearningAuthoringScreen` the Production Workflow
  // Card's row opens; "publish" is the real hand-off into the
  // governed Release Ceremony (Production Studio's `release_book()`)
  // -- this screen never publishes anything itself. It finds this
  // book's existing Production if one exists (`resolveProductionForBook()`)
  // or creates one (`createProduction()`, the same call Production
  // Studio's own "New Production" control makes), then navigates
  // there. No gate logic is duplicated here -- Production Studio's
  // own readiness check runs when the creator lands.
  async function handleContinueCreating() {
    if (!selectedBook || !experience) return;
    const step = resolveNextStep(selectedBook.entity, experience);
    if (step.kind === "write") {
      const chapter = experience.chapters.find(
        (c) => c.number === step.chapterNumber,
      );
      if (chapter) handleWriteChapter(chapter);
      return;
    }
    if (step.kind === "illustrate") {
      // v5.4.1 -- "Context-Preserving Production Handoff". Was keyed
      // on `sceneArtworkId`, which broke the moment the ladder above
      // started recommending chapters with *no* Artwork slot yet
      // (multiple such chapters all share `sceneArtworkId === null`,
      // so the old `.find()` matched whichever came first, not the
      // one the ladder actually named). `chapterNumber` is unique and
      // always set, the same key `"write"`/`"learning"` already use.
      const chapter = experience.chapters.find(
        (c) => c.number === step.chapterNumber,
      );
      if (chapter) handleIllustrateChapter(chapter);
      return;
    }
    if (step.kind === "learning") {
      const chapter = experience.chapters.find(
        (c) => c.number === step.chapterNumber,
      );
      if (chapter) handleEditLearning(chapter);
      return;
    }
    if (step.kind === "publish") {
      setPublishError(null);
      setPreparingPublish(true);
      try {
        // v5.4.1 -- "Context-Preserving Production Handoff".
        // `resolveProductionForBook()` (not `resolveProductions()[0]`,
        // which sorted by name and could silently pick either of two
        // real duplicate Productions) is the one deterministic
        // Production for this Book. `setActiveProductionId()` -- not
        // `selectEntity()`, the generic Inspector-selection setter
        // that has nothing to do with which Production Studio opens
        // -- is Production Studio's own cross-Studio "current
        // Production" context, the thing that actually determines
        // what's selected when the creator lands there.
        const existing = resolveProductionForBook(entities, selectedBook.id);
        const productionId =
          existing?.id ?? (await createProduction(selectedBook.id)).id;
        setActiveProductionId(productionId);
        setActiveSection("production");
      } catch (error) {
        setPublishError(
          error instanceof Error
            ? error.message
            : "Could not open Production Studio.",
        );
      } finally {
        setPreparingPublish(false);
      }
      return;
    }
    if (step.kind === "compile") {
      void handleCompile();
      return;
    }
    setReadingFrom(step.chapterNumber ?? 1);
  }

  if (books.length === 0) {
    return (
      <EmptyState
        icon="📖"
        title="The publishing house is ready."
        description="No books exist yet -- forge your first story and it arrives here as a book."
        action={
          <Button onClick={() => setActiveSection("stories")}>
            ✍ Open Story Forge
          </Button>
        }
      />
    );
  }

  const shelf = (
    <>
      <p className="book-shelf-count">
        {books.length} {books.length === 1 ? "Book" : "Books"} in your library.
      </p>
      <div className="book-shelf" role="tablist" aria-label="Books">
        {books
          .filter((book, index, all) => all.findIndex((other) => other.id === book.id) === index)
          .map((book) =>
            duplicateBookIds.has(book.id) ? (
              <DuplicateIdTile
                key={`dup-${book.id}`}
                className="book-shelf-item"
                id={book.id}
                title={book.title}
                paths={duplicateBookIds.get(book.id) ?? []}
              />
            ) : (
              <button
                key={book.id}
                type="button"
                className={
                  book.id === selectedBook?.id
                    ? "book-shelf-item active"
                    : "book-shelf-item"
                }
                onClick={() => handleSelectBook(book.id)}
              >
                <strong>{book.title}</strong>
                <small>
                  {book.series || "A Numeria story"}
                </small>
                <BookIdentityMeta
                  id={book.id}
                  similarBookIds={similarBookIds.get(book.id)}
                />
              </button>
            ),
          )}
      </div>
    </>
  );

  if (!selectedBook || !experience) {
    return (
      <div className="book-experience">
        {shelf}
        <p className="book-shelf-count">
          Choose a book from the shelf. None is opened for you.
        </p>
      </div>
    );
  }

  const readyPageCount = selectedBook.pages.filter((p) => p.ready).length;
  const totalPageCount = selectedBook.pages.length;
  const canRead = experience.draftedChapterCount > 0;

  // v5.3.0 -- "The Creative Producer": the same real ladder
  // `handleContinueCreating()` acts on, computed again here purely to
  // label the Hero's primary button and show its real reason.
  const nextStep = resolveNextStep(selectedBook.entity, experience);
  const productionStats = resolveProductionStats(
    selectedBook.entity,
    experience,
    intelligence?.learningAuthoredCount ?? 0,
  );

  return (
    <div className="book-experience">
      {/* ---- Bookshelf ---- */}
      {/* v7.12.0 -- "Gallery Navigation". A real one-line count above
          the shelf -- the same honest, always-agreeing summary
          Character Studio's "Hall of Heroes" header already gives
          ("19 Heroes..."), scaled to this Canon's real book count
          (always small -- see producerConversation.ts's own
          `composeBookCollection` comment). This is what "Show me all
          books" now lands on, so the Producer's one-line introduction
          the PRD asked for ("Here are your books") is this real
          count, not a separate paragraph that could drift from it. */}
      {shelf}

      {/* ---- Hero ---- */}
      <section className="book-hero">
        <div
          className={
            experience.coverUrl
              ? "book-hero-cover"
              : "book-hero-cover book-hero-cover-typographic"
          }
        >
          {experience.coverUrl ? (
            <img
              src={experience.coverUrl}
              alt={`Cover artwork for ${selectedBook.title}`}
            />
          ) : (
            <div className="book-hero-cover-text">
              <span className="book-hero-cover-world">Numeria</span>
              <span className="book-hero-cover-title">
                {selectedBook.title}
              </span>
              <span className="book-hero-cover-hint">
                Illustrate a chapter and it becomes this cover.
              </span>
            </div>
          )}
        </div>

        {/* v5.3.0 -- "The cover becomes the dashboard." Real
            department counts, the same four `resolveProductionStats()`
            computes for `ProductionWorkflowCard` -- never a second,
            drifting set of numbers. */}
        <div className="book-hero-department-stats" aria-label="Production status">
          {productionStats.map((stat) => (
            <div
              key={stat.label}
              className={
                stat.done
                  ? "book-hero-department-stat done"
                  : "book-hero-department-stat"
              }
            >
              <span className="book-hero-department-icon" aria-hidden="true">
                {stat.done ? "✓" : stat.icon}
              </span>
              <span className="book-hero-department-label">{stat.label}</span>
              <span className="book-hero-department-detail">{stat.detail}</span>
            </div>
          ))}
        </div>

        <div className="book-hero-body">
          <span className="book-hero-kicker">A Numeria Storybook</span>
          <h1 className="book-hero-title">{selectedBook.title}</h1>

          <div className="book-hero-badges">
            {experience.concepts.map((concept) => (
              <Badge key={concept.key} tone="learning">
                {concept.name}
              </Badge>
            ))}
            {experience.targetAge && (
              <Badge tone="neutral">
                Ages {experience.targetAge.min}–{experience.targetAge.max}
              </Badge>
            )}
            {experience.chapters.length > 0 && (
              <Badge
                tone={
                  experience.draftedChapterCount === experience.chapters.length
                    ? "success"
                    : "warning"
                }
              >
                {experience.draftedChapterCount}/{experience.chapters.length}{" "}
                chapters written
              </Badge>
            )}
          </div>

          {/* v4.32.0 -- curiosity before curriculum: the governed
              story_hook leads the hero, before the synopsis. */}
          {typeof selectedBook.entity.data.story_hook === "string" &&
            selectedBook.entity.data.story_hook.trim() && (
              <p className="book-hero-hook">
                {(selectedBook.entity.data.story_hook as string).trim()}
              </p>
            )}

          {/* v4.33.0 -- the protagonist welcomes the reader, in
              their own governed voice (Character.presence.greeting --
              authored Canon, resolved, never generated). */}
          {(() => {
            const protagonist = experience.characters[0];
            const presence = protagonist
              ? resolveCharacterPresence(protagonist.entity)
              : null;
            if (!protagonist || !presence?.greeting) return null;
            return (
              <div className="book-hero-presence">
                {protagonist.portraitUrl && (
                  <img src={protagonist.portraitUrl} alt="" />
                )}
                <blockquote>
                  <strong>{protagonist.name}:</strong> “{presence.greeting}”
                </blockquote>
              </div>
            );
          })()}

          {/* v4.34.0 -- the world of this book: where the adventure
              begins and the places it travels through, resolved from
              each chapter's governed Scene.location (Living World). */}
          {(() => {
            const geography = resolveBookGeography(
              selectedBook.entity,
              entities,
            );
            if (!geography.begins) return null;
            const profile = resolveLocationProfile(geography.begins);
            return (
              <p className="book-hero-world">
                Set in <strong>{geography.begins.name}</strong>
                {profile?.landmarkName && (
                  <> -- home of {profile.landmarkName}</>
                )}
                {geography.visited.length > 1 && (
                  <>
                    {", journeying through "}
                    {geography.visited
                      .slice(1)
                      .map((place) => place.name)
                      .join(", ")}
                  </>
                )}
              </p>
            );
          })()}

          {selectedBook.summary && (
            <p className="book-hero-summary">{selectedBook.summary}</p>
          )}

          {/* v5.3.0 -- "The biggest missing feature... one giant
              button: Continue Creating." One deterministic primary
              action, reusing the real write/illustrate/compile/read
              ladder. The explicit Read/Write/Compile buttons below
              stay -- this doesn't remove manual control, it adds the
              one-click path on top of it. */}
          <div className="book-hero-continue">
            <Button requires="canon.write"
              onClick={() => void handleContinueCreating()}
              disabled={preparingPublish}
              title={nextStep.reason}
            >
              {preparingPublish ? "Opening Production Studio…" : "🚀 Continue Creating"}
            </Button>
            <span className="book-hero-continue-reason">{nextStep.label}</span>
          </div>

          {/* v5.5.0 -- "Creative Continuity & Production Confidence".
              Real preflight, straight from `get_release_readiness()`
              -- the exact same four gates the Release Ceremony itself
              checks, never a second reimplementation of that logic.
              Only rendered once the ladder has actually reached
              "publish" and a real Production exists to check. */}
          {nextStep.kind === "publish" && publishPreflight && (
            <div className="book-hero-preflight">
              <h4>
                Prepare to Publish preflight
                {publishPreflight.ready ? " -- ready" : " -- not ready yet"}
              </h4>
              <ul>
                {publishPreflight.gates.map((gate) => (
                  <li key={gate.name}>
                    <Badge tone={gate.passed ? "success" : gate.required ? "danger" : "neutral"}>
                      {gate.passed ? "✓" : gate.required ? "✗" : "–"} {gate.name}
                    </Badge>
                    <span>{gate.reason}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="book-hero-actions">
            <Button
              variant="secondary"
              onClick={() => setReadingFrom(1)}
              disabled={!canRead}
              title={
                canRead
                  ? undefined
                  : "No chapter prose yet -- write the story in Story Forge first."
              }
            >
              📖 Read Book
            </Button>
            <Button
              variant="secondary"
              onClick={() => setActiveSection("stories")}
            >
              ✍ Continue Writing
            </Button>
            {totalPageCount > 0 && (
              <Button requires="canon.write"
                variant="secondary"
                onClick={handleCompile}
                disabled={compiling}
              >
                {compiling ? "Generating…" : "Generate Printable Book"}
              </Button>
            )}
          </div>

          <div className="book-hero-stats">
            <div className="book-hero-stat">
              <strong>{experience.chapters.length}</strong>
              <span>Chapters</span>
            </div>
            <div className="book-hero-stat">
              <strong>{experience.totalWords.toLocaleString()}</strong>
              <span>Words</span>
            </div>
            <div
              className="book-hero-stat"
              title="Derived from the real word count at 150 words per minute"
            >
              <strong>
                {experience.readingMinutes > 0
                  ? `~${experience.readingMinutes} min`
                  : "—"}
              </strong>
              <span>Reading time</span>
            </div>
            <div className="book-hero-stat">
              <strong>{experience.illustratedChapterCount}</strong>
              <span>Illustrations</span>
            </div>
            <div className="book-hero-stat">
              <strong>{experience.characters.length}</strong>
              <span>Characters</span>
            </div>
            {totalPageCount > 0 && (
              <div className="book-hero-stat">
                <strong>{totalPageCount}</strong>
                <span>Pages</span>
              </div>
            )}
          </div>
        </div>
      </section>

      {/* ---- Production Workflow Card (v5.2.0) ----
          Replaces the v4.28.0/v4.29.0 single-recommendation
          WhatsNextCard for Book Studio specifically: the readiness
          checklist itself is now the production workflow, each
          incomplete row carrying its own one-click action. Compile
          still runs through the same handleCompile() the old
          recommendation card used -- that action has no per-chapter
          shape, so it stays reachable from the Production Center
          section below rather than duplicated here. */}
      <ProductionWorkflowCard
        book={selectedBook.entity}
        experience={experience}
        learningAuthoredCount={intelligence?.learningAuthoredCount ?? 0}
        onWriteChapter={handleWriteChapter}
        onIllustrateChapter={handleIllustrateChapter}
        onEditLearning={handleEditLearning}
      />

      {publishError && (
        <StatusMessage tone="danger">{publishError}</StatusMessage>
      )}

      {/* ---- Production Center ---- */}
      <Card
        title="Production Center"
        description="Real readiness, straight from the Canon."
        padding="small"
      >
        <div className="book-production-tracks">
          {[experience.artworkTrack, experience.narrationTrack]
            .filter(
              (track): track is NonNullable<typeof track> => track !== null,
            )
            .map((track) => {
              const percent =
                track.total > 0
                  ? Math.round((track.ready / track.total) * 100)
                  : 0;
              return (
                <div key={track.label} className="book-production-track">
                  <div className="book-production-track-head">
                    <strong>{track.label}</strong>
                    <span>
                      {track.ready}/{track.total} · {percent}%
                    </span>
                  </div>
                  <div
                    className="book-production-bar"
                    role="progressbar"
                    aria-valuenow={percent}
                    aria-valuemin={0}
                    aria-valuemax={100}
                  >
                    <div
                      className="book-production-bar-fill"
                      style={{ width: `${percent}%` }}
                    />
                  </div>
                  <small>{track.detail}</small>
                </div>
              );
            })}

          <div className="book-production-track">
            <div className="book-production-track-head">
              <strong>Printable Book</strong>
              <span>{compileResult?.success ? "Generated" : "Not generated yet"}</span>
            </div>
            <small>
              {totalPageCount > 0
                ? "Generates the printable book: an HTML page, a PDF, and a build record."
                : "This book doesn't have laid-out pages yet -- once it does, you can generate a printable version."}
            </small>
          </div>
        </div>

        {compileError && (
          <StatusMessage tone="danger">{compileError}</StatusMessage>
        )}

        {compileResult && (
          <div className="book-studio-compile-result">
            <StatusMessage tone={compileResult.success ? "success" : "danger"}>
              {compileResult.success
                ? `Generated -- ${compileResult.artifact_paths.length} file(s) written.`
                : "Something went wrong -- see details below."}
            </StatusMessage>

            {compileResult.diagnostics.length > 0 && (
              <ul className="book-studio-diagnostics">
                {compileResult.diagnostics.map((diagnostic, index) => (
                  <li key={index}>
                    <Badge tone={diagnosticTone(diagnostic.severity)}>
                      {diagnostic.severity}
                    </Badge>
                    <span>
                      {diagnostic.code}: {diagnostic.message}
                    </span>
                  </li>
                ))}
              </ul>
            )}

            {compileResult.success && (
              <div className="book-studio-artifacts">
                <h4>Generated Files</h4>

                <div className="book-studio-artifact-links">
                  <a
                    href={bookArtifactUrl(selectedBook.id, "book.html")}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Open book.html
                  </a>
                  <a
                    href={bookArtifactUrl(selectedBook.id, "book.pdf")}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Open book.pdf
                  </a>
                  <a
                    href={bookArtifactUrl(
                      selectedBook.id,
                      "manifest.json",
                    )}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Open manifest.json
                  </a>
                </div>

                <div className="book-studio-artifact-viewers">
                  <div className="book-studio-artifact-viewer">
                    <span>book.html</span>
                    <iframe
                      key={`html-${compileResult.artifact_paths.length}`}
                      title={`${selectedBook.title} -- compiled HTML`}
                      src={bookArtifactUrl(selectedBook.id, "book.html")}
                    />
                  </div>

                  <div className="book-studio-artifact-viewer">
                    <span>book.pdf</span>
                    <iframe
                      key={`pdf-${compileResult.artifact_paths.length}`}
                      title={`${selectedBook.title} -- compiled PDF`}
                      src={bookArtifactUrl(selectedBook.id, "book.pdf")}
                    />
                  </div>
                </div>
              </div>
            )}
          </div>
        )}

        {totalPageCount > 0 && (
          <div className="book-composition">
            <button
              type="button"
              className="book-composition-toggle"
              onClick={() => setShowComposition((open) => !open)}
            >
              {showComposition ? "▾" : "▸"} Pages &amp; Composition{" "}
              <Badge tone={readyPageCount === totalPageCount ? "success" : "warning"}>
                {readyPageCount}/{totalPageCount} pages ready
              </Badge>
            </button>

            {showComposition && selectedPage && (
              <div className="book-composition-body">
                <ul className="book-studio-page-list">
                  {selectedBook.pages.map((page) => (
                    <li key={page.id}>
                      <button
                        type="button"
                        className={page.id === selectedPage.id ? "active" : ""}
                        onClick={() => setSelectedPageId(page.id)}
                      >
                        <Badge tone={readinessTone(page.ready)}>
                          {page.pageNumber}
                        </Badge>
                        <span>{page.title}</span>
                      </button>
                    </li>
                  ))}
                </ul>

                <div className="book-composition-detail">
                  <BookPagePreview page={selectedPage} />

                  <h4>Dependencies</h4>
                  <ul className="book-studio-dependency-list">
                    <li>
                      <Badge
                        tone={
                          selectedPage.dependencies.scene ? "success" : "danger"
                        }
                      >
                        Scene
                      </Badge>
                      <span>
                        {selectedPage.dependencies.scene?.name ?? "unresolved"}
                      </span>
                    </li>
                    <li>
                      <Badge
                        tone={
                          selectedPage.dependencies.sceneArtwork
                            ? "success"
                            : "danger"
                        }
                      >
                        SceneArtwork
                      </Badge>
                      <span>
                        {selectedPage.dependencies.sceneArtwork?.name ??
                          "unresolved"}
                      </span>
                    </li>
                    <li>
                      <Badge
                        tone={
                          selectedPage.dependencies.artworkTake &&
                          selectedPage.dependencies.artworkTake.data
                            .published &&
                          selectedPage.dependencies.artworkTake.data
                            .approval_status === "approved"
                            ? "success"
                            : "warning"
                        }
                      >
                        ArtworkTake
                      </Badge>
                      <span>
                        {selectedPage.dependencies.artworkTake
                          ? `${selectedPage.dependencies.artworkTake.id} (${
                              selectedPage.dependencies.artworkTake.data
                                .approval_status
                            }${
                              selectedPage.dependencies.artworkTake.data
                                .published
                                ? ", published"
                                : ""
                            })`
                          : "unresolved"}
                      </span>
                    </li>
                    <li>
                      <Badge
                        tone={
                          selectedPage.dependencies.narration &&
                          selectedPage.dependencies.narration.data
                            .approval_status === "approved"
                            ? "success"
                            : "warning"
                        }
                      >
                        Narration
                      </Badge>
                      <span>
                        {selectedPage.dependencies.narration
                          ? `${selectedPage.dependencies.narration.data.approval_status}`
                          : "unresolved"}
                      </span>
                    </li>
                    <li>
                      <Badge
                        tone={
                          selectedPage.dependencies.layout
                            ? "success"
                            : "danger"
                        }
                      >
                        PageLayout
                      </Badge>
                      <span>
                        {selectedPage.dependencies.layout?.name ?? "unresolved"}
                      </span>
                    </li>
                  </ul>

                  {selectedPage.dependencies.issues.length > 0 && (
                    <StatusMessage tone="warning" title="Not ready to compile">
                      <ul>
                        {selectedPage.dependencies.issues.map((issue) => (
                          <li key={issue}>{issue}</li>
                        ))}
                      </ul>
                    </StatusMessage>
                  )}

                  <div className="book-studio-page-actions">
                    <Button
                      variant="secondary"
                      disabled={!selectedPage.dependencies.sceneArtwork}
                      title={
                        selectedPage.dependencies.sceneArtwork
                          ? undefined
                          : "This Scene doesn't have an illustration slot yet."
                      }
                      onClick={() => {
                        const sceneArtwork =
                          selectedPage.dependencies.sceneArtwork;
                        if (!sceneArtwork) return;
                        selectEntity(sceneArtwork.id);
                        setActiveSection("artwork");
                      }}
                    >
                      Open in Artwork Studio
                    </Button>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}
      </Card>


      {/* ---- Story Journey ---- */}
      <Card
        title="Story Journey"
        description="Every chapter of this book, from its real Scenes."
        padding="small"
      >
        {experience.chapters.length === 0 ? (
          <StatusMessage tone="info">
            This book has no chapters yet. Open Story Forge and let the Story
            Architect turn its vision into scenes.
          </StatusMessage>
        ) : (
          <ol className="book-journey">
            {experience.chapters.map((chapter) => (
              <li key={chapter.scene.id} className="book-journey-chapter">
                <div className="book-journey-marker">
                  <span className="book-journey-number">{chapter.number}</span>
                </div>

                <div className="book-journey-card">
                  <div className="book-journey-head">
                    <h3>{chapter.title}</h3>
                    <div className="book-journey-chips">
                      {(() => {
                        const state = resolveChapterState(chapter);
                        return (
                          <Badge tone={state === "ready" ? "success" : "neutral"}>
                            {CHAPTER_STATE_ICON[state]} {CHAPTER_STATE_LABEL[state]}
                          </Badge>
                        );
                      })()}
                      {chapter.narrativeBeat && (
                        <Badge tone="learning">{chapter.narrativeBeat}</Badge>
                      )}
                      <Badge tone={chapter.wordCount > 0 ? "success" : "warning"}>
                        {chapter.wordCount > 0
                          ? `${chapter.wordCount.toLocaleString()} words`
                          : "Not written yet"}
                      </Badge>
                      <Badge
                        tone={chapter.illustrationUrl ? "success" : "neutral"}
                      >
                        {chapter.illustrationUrl
                          ? "Illustrated"
                          : "Awaiting artwork"}
                      </Badge>
                      {/* v5.5.0 -- "Creative Continuity & Production
                          Confidence". The one case worth calling out
                          distinctly: a take has already cleared
                          review and is ready to go live, but the
                          reader-facing Book still shows the previous
                          published take (or nothing) until someone
                          actually publishes it. Silent otherwise --
                          "Illustrated"/"Awaiting artwork" above
                          already say everything true for the
                          unambiguous published/none cases. */}
                      {chapter.artworkStatus === "approved" && (
                        <Badge tone="warning">
                          🟡 New take ready to publish
                        </Badge>
                      )}
                    </div>
                  </div>

                  {chapter.illustrationUrl && (
                    <img
                      className="book-journey-illustration"
                      src={chapter.illustrationUrl}
                      alt={`Illustration for ${chapter.title}`}
                    />
                  )}

                  {chapter.summary && (
                    <p className="book-journey-summary">{chapter.summary}</p>
                  )}
                  {chapter.emotionalBeat && (
                    <p className="book-journey-emotion">
                      <em>{chapter.emotionalBeat}</em>
                    </p>
                  )}

                  {/* v4.31.0 -- Chapter Learning Model, from the
                      Scene's governed learning block. */}
                  {(() => {
                    const intel = intelligence?.chapters.find(
                      (c) => c.sceneId === chapter.scene.id,
                    );
                    if (!intel?.learning?.mathematicalFocus) {
                      return (
                        <p className="book-journey-learning book-journey-learning-empty">
                          🎓 This chapter's math focus hasn't been authored
                          yet -- add a learning block to its Scene.
                        </p>
                      );
                    }
                    return (
                      <div className="book-journey-learning">
                        <p>
                          <strong>Mathematical focus:</strong>{" "}
                          {intel.learning.mathematicalFocus}
                        </p>
                        {intel.learning.misconception && (
                          <p>
                            <strong>Misconception addressed:</strong>{" "}
                            {intel.learning.misconception}
                          </p>
                        )}
                        {intel.learning.keyTakeaway && (
                          <p>
                            <strong>Takeaway:</strong>{" "}
                            {intel.learning.keyTakeaway}
                          </p>
                        )}
                        {(intel.atmosphere || intel.locationName) && (
                          <p className="book-journey-learning-meta">
                            {intel.locationName && `📍 ${intel.locationName}`}
                            {intel.locationName && intel.atmosphere ? " · " : ""}
                            {intel.atmosphere &&
                              [
                                intel.atmosphere.timeOfDay,
                                intel.atmosphere.weather,
                                intel.atmosphere.mood.join(", "),
                              ]
                                .filter(Boolean)
                                .join(" · ")}
                          </p>
                        )}
                      </div>
                    );
                  })()}

                  <div className="book-journey-actions">
                    <Button
                      variant="ghost"
                      disabled={chapter.wordCount === 0}
                      title={
                        chapter.wordCount === 0
                          ? "This chapter has no prose yet."
                          : undefined
                      }
                      onClick={() => setReadingFrom(chapter.number)}
                    >
                      Read from here
                    </Button>
                    {chapter.sceneArtworkId ? (
                      <Button
                        variant="ghost"
                        onClick={() => setIllustratingChapter(chapter)}
                      >
                        {chapter.illustrationUrl
                          ? `View Illustration -- Chapter ${chapter.number}`
                          : `🎨 Illustrate Chapter ${chapter.number}`}
                      </Button>
                    ) : (
                      // v5.1.0 -- "Intent-Driven Navigation & One-Click
                      // Production". Honest dead-end handling: rather
                      // than silently showing no Artwork action at all
                      // (the pre-v5.1.0 behavior), an explainable
                      // disabled state names the real reason -- no
                      // governed SceneArtwork slot exists yet for this
                      // chapter, so there is genuinely nowhere for a
                      // working "Illustrate" action to deep-link to
                      // (creating that slot is Canon-authoring work,
                      // out of this release's scope).
                      <Button
                        variant="ghost"
                        disabled
                        title="No Artwork slot exists yet for this chapter -- it has not been assigned to a SceneArtwork record."
                      >
                        🎨 Illustrate Chapter {chapter.number}
                      </Button>
                    )}
                  </div>
                </div>
              </li>
            ))}
          </ol>
        )}
      </Card>

      {/* ---- Learning ---- */}
      <Card
        title="What This Book Teaches"
        description="Resolved against real Concept and Character Canon."
        padding="small"
      >
        {experience.concepts.length === 0 ? (
          <StatusMessage tone="info">
            No learning concept is attached to this book yet -- set one in
            Story Forge and the learning profile appears here.
          </StatusMessage>
        ) : (
          <div className="book-learning-concepts">
            {experience.concepts.map((concept, index) => (
              <div key={concept.key} className="book-learning-concept">
                <span
                  className={`book-learning-concept-icon book-learning-concept-icon-${index % 5}`}
                  aria-hidden="true"
                >
                  {concept.name.charAt(0).toUpperCase()}
                </span>
                <strong>{concept.name}</strong>
                {concept.kidFriendlyDefinition ? (
                  <p>{concept.kidFriendlyDefinition}</p>
                ) : concept.summary ? (
                  <p>{concept.summary}</p>
                ) : (
                  <p className="book-learning-muted">
                    This concept isn't in the Concept Canon yet.
                  </p>
                )}
              </div>
            ))}
          </div>
        )}

        {/* v4.31.0 -- the book's real glossary, assembled from every
            chapter's governed vocabulary entries. */}
        {intelligence && intelligence.glossary.length > 0 && (
          <>
            <h4 className="book-learning-heading">Vocabulary</h4>
            <dl className="book-glossary">
              {intelligence.glossary.map((entry) => (
                <div key={entry.term} className="book-glossary-entry">
                  <dt>{entry.term}</dt>
                  <dd>{entry.definition}</dd>
                </div>
              ))}
            </dl>
          </>
        )}

        {/* v4.31.0 -- deterministic educational completeness: the
            client mirror of the EducationalCompletenessValidator.
            Each finding names the exact missing Canon field. */}
        {intelligence && (
          <>
            <h4 className="book-learning-heading">Learning Readiness</h4>
            {intelligence.findings.length === 0 ? (
              <p className="book-learning-complete">
                ✓ Every chapter carries its full learning model
                (math idea, common mistake, vocabulary, mood, location).
              </p>
            ) : (
              <ul className="book-learning-findings">
                {intelligence.findings.map((finding) => (
                  <li key={`${finding.sceneId}-${finding.field}`}>
                    Chapter {finding.chapterNumber} is missing{" "}
                    {describeFinding(finding.field)}
                  </li>
                ))}
              </ul>
            )}
          </>
        )}

        {experience.characters.length > 0 && (
          <>
            <h4 className="book-learning-heading">Characters</h4>
            <div className="book-character-row">
              {experience.characters.map((character) => (
                <div key={character.entity.id} className="book-character-card">
                  {character.portraitUrl ? (
                    <img
                      src={character.portraitUrl}
                      alt={`Portrait of ${character.name}`}
                    />
                  ) : (
                    <div className="book-character-placeholder">
                      {character.name.charAt(0)}
                    </div>
                  )}
                  <strong>{character.name}</strong>
                  {character.title && <span>{character.title}</span>}
                </div>
              ))}
            </div>
          </>
        )}

        {/* v5.3.0 -- "What This Book Teaches could become magical...
            Places." Real visited locations, from the same
            `resolveBookGeography()` the Hero's "Set in..." line
            already uses -- no new data, just a visual card treatment. */}
        {(() => {
          const geography = resolveBookGeography(selectedBook.entity, entities);
          if (geography.visited.length === 0) return null;
          return (
            <>
              <h4 className="book-learning-heading">Places</h4>
              <div className="book-places-row">
                {geography.visited.map((place) => (
                  <div key={place.id} className="book-place-card">
                    <span aria-hidden="true">📍</span>
                    <strong>{place.name}</strong>
                  </div>
                ))}
              </div>
            </>
          );
        })()}

        {experience.relatedBooks.length > 0 && (
          <>
            <h4 className="book-learning-heading">Continue the Journey</h4>
            <div className="book-related-row">
              {experience.relatedBooks.map((related) => (
                <button
                  key={related.entity.id}
                  type="button"
                  className="book-related-card"
                  onClick={() => handleSelectBook(related.entity.id)}
                >
                  <strong>{related.title}</strong>
                  <span>{related.reason}</span>
                </button>
              ))}
            </div>
          </>
        )}
      </Card>

      {/* ---- Reading Experience overlay ---- */}
      {readingFrom !== null && (
        <BookReader
          title={selectedBook.title}
          chapters={experience.chapters}
          startAt={readingFrom}
          onClose={() => setReadingFrom(null)}
        />
      )}

      {/* ---- Illustration production screen overlay (v5.2.0) ----
          The "one simple production screen": Brief -> Generate/
          Upload -> Draft -> Regenerate/Approve -> success, entirely
          inside Book Studio. `nextChapter` is recomputed fresh every
          render from the live `experience.chapters` (excluding the
          chapter currently open by scene id, not by illustration
          state) -- immune to the async refreshStudio() race between
          approving a take and the entity list actually updating. */}
      {illustratingChapter && (() => {
        const nextChapter =
          experience.chapters.find(
            (c) =>
              c.scene.id !== illustratingChapter.scene.id &&
              c.illustrationUrl === null,
          ) ?? null;
        const learningTarget = nextChapter
          ? null
          : findNextChapterMissingLearning(experience);
        return (
          <IllustrationProductionScreen
            bookTitle={selectedBook.title}
            chapter={illustratingChapter}
            chapterIntel={intelligence?.chapters.find(
              (c) => c.sceneId === illustratingChapter.scene.id,
            )}
            nextChapter={nextChapter}
            nextOverallSuggestion={
              learningTarget
                ? `🎓 Complete Learning for Chapter ${learningTarget.number}`
                : null
            }
            onClose={() => setIllustratingChapter(null)}
            onPublished={() => {
              void refreshStudio(selectedBook.id);
            }}
            onContinueToChapter={(next) => setIllustratingChapter(next)}
          />
        );
      })()}

      {/* ---- Learning Model authoring screen overlay (v5.4.0) ----
          "Book Creation Flow": closes the write gap the Production
          Workflow Card's Learning row used to decline. Mirrors the
          Illustration screen's own hand-off contract exactly --
          `nextChapter` is recomputed fresh from live `experience`
          data (excluding the chapter currently open by scene id), and
          `onSaved` refreshes the shared entity list through the same
          `refreshStudio()` call the Illustration screen's
          `onPublished` uses, so returning to Book Studio reflects the
          new state immediately (PRD point 3, Return-to-Book
          continuity). When no other chapter is missing a learning
          model, the hand-off looks ahead to whatever department is
          still incomplete (write -> illustrate -> Prepare to
          Publish) using the same resolvers the ladder itself uses --
          never a made-up suggestion. */}
      {editingLearningChapter && (() => {
        const nextChapter =
          experience.chapters.find(
            (c) => {
              if (c.scene.id === editingLearningChapter.scene.id) return false;
              const learning = c.scene.data.learning;
              const focus =
                learning && typeof learning === "object"
                  ? (learning as Record<string, unknown>).mathematical_focus
                  : undefined;
              return typeof focus !== "string" || focus.trim() === "";
            },
          ) ?? null;
        let nextOverallSuggestion: string | null = null;
        if (!nextChapter) {
          const unwritten = findNextUnwrittenChapter(experience);
          const unillustrated = findNextUnillustratedChapter(experience);
          if (unwritten) {
            nextOverallSuggestion = `✍ Continue writing -- Chapter ${unwritten.number}`;
          } else if (unillustrated && unillustrated.sceneArtworkId) {
            nextOverallSuggestion = `🎨 Illustrate Chapter ${unillustrated.number}`;
          } else {
            nextOverallSuggestion = "Prepare to Publish";
          }
        }
        return (
          <LearningAuthoringScreen
            bookTitle={selectedBook.title}
            chapter={editingLearningChapter}
            nextChapter={nextChapter}
            nextOverallSuggestion={nextOverallSuggestion}
            onClose={() => setEditingLearningChapter(null)}
            onSaved={() => {
              void refreshStudio(selectedBook.id);
            }}
            onContinueToChapter={(next) => setEditingLearningChapter(next)}
          />
        );
      })()}
    </div>
  );
}
