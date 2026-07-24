import { useEffect, useState } from "react";

import { getBook, listBooks } from "../../../api/build";
import type { BuildBookDetail, BuildBookSummary } from "../../../api/build";

import { Badge, Card, StatusMessage } from "../../../components/ui";

/** "Inspect generated books" (v0.32.0 -- "Visual Build Explorer").
 * Reads whatever GenerateMissingAssetsStage already wrote under
 * build/stories/book|scene/... the last time a real compile ran --
 * this tab never triggers a compile itself. */
export default function BooksTab() {
  const [books, setBooks] = useState<BuildBookSummary[] | null>(null);
  const [selectedId, setSelectedId] = useState("");
  const [detail, setDetail] = useState<BuildBookDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);

    listBooks()
      .then((result) => {
        setBooks(result);

        if (result.length > 0) {
          setSelectedId(result[0].id);
        }
      })
      .catch((err) =>
        setError(
          err instanceof Error ? err.message : "Failed to load books.",
        ),
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }

    setDetailLoading(true);

    getBook(selectedId)
      .then(setDetail)
      .catch((err) =>
        setError(
          err instanceof Error ? err.message : "Failed to load the book.",
        ),
      )
      .finally(() => setDetailLoading(false));
  }, [selectedId]);

  if (loading) {
    return <div className="build-studio-loading">Loading books…</div>;
  }

  if (error) {
    return <StatusMessage tone="danger">{error}</StatusMessage>;
  }

  if (!books || books.length === 0) {
    return (
      <StatusMessage tone="info">
        No Book entities found in the Canon.
      </StatusMessage>
    );
  }

  return (
    <div className="build-explorer-split">
      <Card title="Books" padding="small" className="build-explorer-list">
        <ul className="build-explorer-picker-list">
          {books.map((book) => (
            <li key={book.id}>
              <button
                type="button"
                className={book.id === selectedId ? "active" : ""}
                onClick={() => setSelectedId(book.id)}
              >
                <strong>{book.title}</strong>
                <small>
                  {book.scene_count} scene
                  {book.scene_count === 1 ? "" : "s"}
                </small>
              </button>
            </li>
          ))}
        </ul>
      </Card>

      <Card
        title={detail?.title ?? "Select a book"}
        description={detail?.series ?? undefined}
        padding="small"
        className="build-explorer-detail"
      >
        {detailLoading ? (
          <div className="build-studio-loading">Loading…</div>
        ) : detail ? (
          <>
            {detail.summary && <p>{detail.summary}</p>}

            <h4>Generated readme</h4>
            {detail.readme?.content ? (
              <pre className="build-explorer-asset">
                {detail.readme.content}
              </pre>
            ) : (
              <StatusMessage tone="info">
                Not generated yet -- run a compile to produce{" "}
                <code>{detail.readme?.path}</code>.
              </StatusMessage>
            )}

            <h4>Scenes</h4>
            {detail.scenes.length === 0 ? (
              <p>No Scene entities reference this book.</p>
            ) : (
              <div className="build-explorer-scene-list">
                {detail.scenes.map((scene) => (
                  <details key={scene.id}>
                    <summary>
                      <Badge tone="brand">Scene</Badge>
                      <strong>{scene.name}</strong>
                    </summary>

                    {scene.summary && <p>{scene.summary}</p>}

                    {scene.readme?.content ? (
                      <pre className="build-explorer-asset">
                        {scene.readme.content}
                      </pre>
                    ) : (
                      <StatusMessage tone="info">
                        Not generated yet -- run a compile to produce{" "}
                        <code>{scene.readme?.path}</code>.
                      </StatusMessage>
                    )}
                  </details>
                ))}
              </div>
            )}
          </>
        ) : (
          <p>Select a book from the list.</p>
        )}
      </Card>
    </div>
  );
}
