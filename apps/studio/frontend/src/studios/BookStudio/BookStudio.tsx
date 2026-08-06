import { useMemo, useState } from "react";

import { Badge, Button, Card, EmptyState, StatusMessage } from "../../components/ui";
import type { BadgeTone } from "../../components/ui";

import { useStudio } from "../../hooks";

import { bookArtifactUrl, compileBook } from "../../api/bookStudio";
import type { BookCompileResult } from "../../api/bookStudio";

import BookPagePreview from "./BookPagePreview";
import BookReader from "./BookReader";
import { resolveBooks, type BookPageView } from "./bookProfile";
import { resolveBookExperience } from "./bookExperience";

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
  const { scopedEntities: entities, selectEntity, setActiveSection } = useStudio();

  const books = useMemo(() => resolveBooks(entities), [entities]);

  const [selectedBookId, setSelectedBookId] = useState<string>(
    () => books[0]?.id ?? "",
  );
  const [selectedPageId, setSelectedPageId] = useState<string>("");
  const [compiling, setCompiling] = useState(false);
  const [compileError, setCompileError] = useState<string | null>(null);
  const [compileResult, setCompileResult] =
    useState<BookCompileResult | null>(null);
  const [readingFrom, setReadingFrom] = useState<number | null>(null);
  const [showComposition, setShowComposition] = useState(false);

  const selectedBook =
    books.find((book) => book.id === selectedBookId) ?? books[0] ?? null;

  const experience = useMemo(
    () =>
      selectedBook
        ? resolveBookExperience(selectedBook.entity, entities)
        : null,
    [selectedBook, entities],
  );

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

  if (!selectedBook || !experience) return null;

  const readyPageCount = selectedBook.pages.filter((p) => p.ready).length;
  const totalPageCount = selectedBook.pages.length;
  const canRead = experience.draftedChapterCount > 0;

  return (
    <div className="book-experience">
      {/* ---- Bookshelf ---- */}
      <div className="book-shelf" role="tablist" aria-label="Books">
        {books.map((book) => (
          <button
            key={book.id}
            type="button"
            className={
              book.id === selectedBook.id
                ? "book-shelf-item active"
                : "book-shelf-item"
            }
            onClick={() => handleSelectBook(book.id)}
          >
            <strong>{book.title}</strong>
            <small>{book.series || "A Numeria story"}</small>
          </button>
        ))}
      </div>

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
                Publish a chapter illustration in Artwork Studio and it
                becomes this cover.
              </span>
            </div>
          )}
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

          {selectedBook.summary && (
            <p className="book-hero-summary">{selectedBook.summary}</p>
          )}

          <div className="book-hero-actions">
            <Button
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
              <Button
                variant="secondary"
                onClick={handleCompile}
                disabled={compiling}
              >
                {compiling ? "Compiling…" : "Compile HTML + PDF"}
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
                    {chapter.sceneArtworkId && (
                      <Button
                        variant="ghost"
                        onClick={() => {
                          selectEntity(chapter.sceneArtworkId!);
                          setActiveSection("artwork");
                        }}
                      >
                        Open in Artwork Studio
                      </Button>
                    )}
                  </div>
                </div>
              </li>
            ))}
          </ol>
        )}
      </Card>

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
              <strong>Book Artifacts</strong>
              <span>{compileResult?.success ? "Compiled" : "Not compiled this session"}</span>
            </div>
            <small>
              {totalPageCount > 0
                ? "Compile produces real book.html, book.pdf, and manifest.json from the composed pages."
                : "This book isn't page-composed yet -- compiling unlocks once it has BookPages."}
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
                ? `Compiled -- ${compileResult.artifact_paths.length} file(s) written.`
                : "Compile failed -- see diagnostics below."}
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
                <h4>Compiled Artifacts</h4>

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
            {experience.concepts.map((concept) => (
              <div key={concept.key} className="book-learning-concept">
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

        {experience.relatedBooks.length > 0 && (
          <>
            <h4 className="book-learning-heading">Related Stories</h4>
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
    </div>
  );
}
