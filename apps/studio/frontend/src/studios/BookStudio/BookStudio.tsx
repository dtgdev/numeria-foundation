import { useMemo, useState } from "react";

import { Badge, Button, Card, StatusMessage } from "../../components/ui";
import type { BadgeTone } from "../../components/ui";

import { useStudio } from "../../hooks";

import { bookArtifactUrl, compileBook } from "../../api/bookStudio";
import type { BookCompileResult } from "../../api/bookStudio";

import BookPagePreview from "./BookPagePreview";
import { resolveBooks, type BookPageView } from "./bookProfile";

import "./BookStudio.css";

function readinessTone(ready: boolean): BadgeTone {
  return ready ? "success" : "warning";
}

function diagnosticTone(severity: string): BadgeTone {
  if (severity === "ERROR") return "danger";
  if (severity === "WARNING") return "warning";
  return "neutral";
}

/**
 * v0.71.0 -- "Book Studio". A creator-facing workspace over the Book
 * Composition Pipeline (v0.70.0): open a Book, walk its ordered
 * pages, see each page's Scene/SceneArtwork/ArtworkTake/Narration/
 * PageLayout resolution status at a glance, preview the composed
 * page live, and compile real `book.html`/`book.pdf`/`manifest.json`
 * from the same screen -- the same "read-only browse first, real
 * action second" shape `ArtworkStudio` established for the Artwork
 * Generation Pipeline.
 *
 * Read-only browsing is entirely client-side, derived from
 * `entities` (see `bookProfile.ts`). The one real backend action is
 * `compileBook()`, which writes real files to `build/books/<id>/`
 * and unlocks the "Compiled Artifacts" viewer below.
 */
export default function BookStudio() {
  // v0.93.0 -- "scopedEntities" instead of "entities": when a Canon Summary chip's project filter is active, narrows to just that Project's ids -- a no-op otherwise.
  // v1.9.2 -- "Scene Illustration Generation UX Fix". `selectEntity` +
  // `setActiveSection` are the same cross-Studio navigation primitives
  // `ArtworkGenerationPanel.tsx`'s own "Open Appearance Bible" action
  // already uses (v1.8.0) -- reused here for the spec's own "Generate
  // New Illustration" / "Open in Artwork Studio" page action, so a
  // producer never has to leave Book Studio, find the right Scene by
  // name in a dropdown, and re-select it by hand.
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

  const selectedBook =
    books.find((book) => book.id === selectedBookId) ?? books[0] ?? null;

  const selectedPage: BookPageView | null =
    selectedBook?.pages.find((page) => page.id === selectedPageId) ??
    selectedBook?.pages[0] ??
    null;

  function handleSelectBook(bookId: string) {
    setSelectedBookId(bookId);
    setSelectedPageId("");
    setCompileResult(null);
    setCompileError(null);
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
      <StatusMessage tone="info">
        No Book entities found in the Canon.
      </StatusMessage>
    );
  }

  const readyPageCount =
    selectedBook?.pages.filter((page) => page.ready).length ?? 0;
  const totalPageCount = selectedBook?.pages.length ?? 0;
  const allPagesReady =
    totalPageCount > 0 && readyPageCount === totalPageCount;

  return (
    <div className="book-studio">
      <Card title="Books" padding="small" className="book-studio-list">
        <ul className="book-studio-picker-list">
          {books.map((book) => (
            <li key={book.id}>
              <button
                type="button"
                className={book.id === selectedBook?.id ? "active" : ""}
                onClick={() => handleSelectBook(book.id)}
              >
                <strong>{book.title}</strong>
                <small>
                  {book.pageIds.length === 0
                    ? "not composed yet"
                    : `${book.pageIds.length} page${
                        book.pageIds.length === 1 ? "" : "s"
                      }`}
                </small>
              </button>
            </li>
          ))}
        </ul>
      </Card>

      {selectedBook && (
        <>
          <Card
            title={selectedBook.title}
            description={selectedBook.series || undefined}
            padding="small"
            className="book-studio-pages"
            action={
              totalPageCount > 0 && (
                <Button
                  onClick={handleCompile}
                  disabled={compiling}
                >
                  {compiling ? "Compiling…" : "Compile HTML + PDF"}
                </Button>
              )
            }
          >
            {totalPageCount === 0 ? (
              <StatusMessage tone="info">
                This book has no <code>page_ids</code> yet -- nothing to
                compose or compile.
              </StatusMessage>
            ) : (
              <>
                <div className="book-studio-readiness">
                  <Badge tone={allPagesReady ? "success" : "warning"}>
                    {readyPageCount}/{totalPageCount} pages ready
                  </Badge>
                </div>

                <ul className="book-studio-page-list">
                  {selectedBook.pages.map((page) => (
                    <li key={page.id}>
                      <button
                        type="button"
                        className={
                          page.id === selectedPage?.id ? "active" : ""
                        }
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
              </>
            )}

            {compileError && (
              <StatusMessage tone="danger">{compileError}</StatusMessage>
            )}

            {compileResult && (
              <div className="book-studio-compile-result">
                <StatusMessage
                  tone={compileResult.success ? "success" : "danger"}
                >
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
          </Card>

          <Card
            title={selectedPage ? selectedPage.title : "Select a page"}
            description={
              selectedPage ? `Page ${selectedPage.pageNumber}` : undefined
            }
            padding="small"
            className="book-studio-detail"
          >
            {selectedPage ? (
              <>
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

                {/* v1.9.2 -- "Scene Illustration Generation UX Fix".
                    Only ever enabled once this page's Scene already
                    has a resolvable SceneArtwork slot -- the same
                    slot Artwork Studio's own Scene Illustration
                    picker (`listSceneIllustrationTargets()`) resolves
                    against. A Scene with no SceneArtwork yet has
                    nothing this action could preselect, so it stays
                    disabled with an explanatory title rather than
                    silently landing a producer on an empty picker. */}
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
                      const sceneArtwork = selectedPage.dependencies.sceneArtwork;
                      if (!sceneArtwork) return;
                      selectEntity(sceneArtwork.id);
                      setActiveSection("artwork");
                    }}
                  >
                    Open in Artwork Studio
                  </Button>
                </div>
              </>
            ) : (
              <p>Select a page from the list.</p>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
