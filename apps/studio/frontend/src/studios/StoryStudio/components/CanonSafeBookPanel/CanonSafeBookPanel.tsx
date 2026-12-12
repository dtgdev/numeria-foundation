/** Canon-Safe Story Workspace Entry (requirements rev 3, plan rev 4,
 * Phase 5). Read-only panel for the Book open in StoryStudio:
 * Canon ID, status, Production status, the `PART_OF_BOOK` scene list
 * (D1) with each scene's artwork state, and visible integrity states
 * (Empty / Unavailable / Broken / Duplicate ID). Nothing here creates,
 * repairs, merges or relinks a record. Never shows "last updated" or
 * "Unverified" (Q1, Q2/D5). */
import { useEffect, useMemo, useState } from "react";

import { getIntegrity } from "../../../../api";
import type { CanonEntity, CanonIntegrity, CanonRelationship } from "../../../../api";
import {
  DUPLICATE_ID_WARNING,
  bookStatus,
  bookTitle,
  linkedScenes,
  productionsForBook,
  sceneArtworkState,
} from "../../../../workflow/canonSafeSelection";
import { Badge, Button } from "../../../../components/ui";
import { recordCanonDiagnostic } from "../../../../diagnostics/canonDiagnostics";

import "./CanonSafeBookPanel.css";

interface CanonSafeBookPanelProps {
  bookId: string;
  entities: CanonEntity[];
  /** This Book's own relationships (neighbors call), or `null` when they
   * could not be loaded -- shown as Unavailable, never as Empty. */
  relationships: CanonRelationship[] | null;
  relationshipsLoading: boolean;
  relationshipsError: string;
  onOpenScene: (sceneId: string) => void;
  onOpenArtwork: (sceneArtworkId: string) => void;
  onRetry: () => void;
}

export default function CanonSafeBookPanel({
  bookId,
  entities,
  relationships,
  relationshipsLoading,
  relationshipsError,
  onOpenScene,
  onOpenArtwork,
  onRetry,
}: CanonSafeBookPanelProps) {
  const [integrity, setIntegrity] = useState<CanonIntegrity | null>(null);
  const [integrityUnavailable, setIntegrityUnavailable] = useState(false);

  useEffect(() => {
    let cancelled = false;
    getIntegrity()
      .then((report) => {
        if (!cancelled) {
          setIntegrity(report);
          setIntegrityUnavailable(false);
        }
      })
      .catch(() => {
        if (!cancelled) setIntegrityUnavailable(true);
      });
    return () => {
      cancelled = true;
    };
  }, [bookId]);

  const records = useMemo(
    () => entities.filter((entity) => entity.id === bookId && entity.type === "Book"),
    [entities, bookId],
  );

  const scenes = useMemo(
    () =>
      linkedScenes(
        bookId,
        entities,
        relationshipsLoading ? [] : relationshipsError ? null : relationships,
        integrity,
      ),
    [bookId, entities, relationships, relationshipsLoading, relationshipsError, integrity],
  );

  // Phase 6: IDs, state and category only -- no titles or story text.
  useEffect(() => {
    if (records.length > 1) {
      recordCanonDiagnostic("ambiguous_id", [bookId], "duplicate_book_selected");
      return;
    }
    if (records.length === 0) {
      recordCanonDiagnostic("entity_load_failed", [bookId], "book_not_found");
      return;
    }
    if (relationshipsLoading) return;
    if (scenes.state === "unavailable") {
      recordCanonDiagnostic("entity_load_failed", [bookId], "linked_scenes_unavailable");
    }
    const broken = scenes.scenes.filter((linked) => linked.state !== "ok");
    if (broken.length > 0) {
      recordCanonDiagnostic(
        "unresolved_relationship",
        broken.map((linked) => linked.relationshipId),
        "broken_part_of_book",
      );
    }
  }, [records.length, bookId, relationshipsLoading, scenes]);

  if (records.length > 1) {
    return (
      <section className="canon-safe-book-panel canon-safe-book-panel-integrity" role="alert">
        <Badge tone="neutral">{DUPLICATE_ID_WARNING}</Badge>
        <h3>
          {bookId} is declared by {records.length} files
        </h3>
        <p>
          This book will not be opened until the duplicate is resolved -- opening it would mean
          treating one file as authoritative.
        </p>
        <ul>
          {records
            .map((record) => record.path)
            .sort()
            .map((path) => (
              <li key={path}>
                <code>{path}</code>
              </li>
            ))}
        </ul>
      </section>
    );
  }

  if (records.length === 0) {
    return (
      <section className="canon-safe-book-panel canon-safe-book-panel-integrity" role="alert">
        <h3>Book {bookId} could not be loaded</h3>
        <p>It may have been removed, or its file could not be read.</p>
        <Button onClick={onRetry}>Retry</Button>
      </section>
    );
  }

  const book = records[0];
  const productions = productionsForBook(book.id, entities, relationships ?? []);

  return (
    <section className="canon-safe-book-panel" aria-label="Canon record">
      <header className="canon-safe-book-panel-header">
        <div>
          <strong>{bookTitle(book)}</strong> <code>{book.id}</code>
        </div>
        <div className="canon-safe-book-panel-meta">
          <Badge tone="neutral">{bookStatus(book) || "No status"}</Badge>
          <span>
            Production: {productions.label}
            {productions.warning ? ` (${productions.warning})` : ""}
          </span>
        </div>
        {integrityUnavailable && (
          <p className="canon-safe-book-panel-note">
            The Canon integrity report is unavailable, so unreadable files cannot be ruled out.
          </p>
        )}
      </header>

      {relationshipsLoading ? (
        <p className="canon-safe-book-panel-note">Loading linked scenes…</p>
      ) : scenes.state === "unavailable" ? (
        <div className="canon-safe-book-panel-state" role="status">
          <p>Linked scenes are unavailable: they could not be loaded, so it is unknown whether any exist.</p>
          {relationshipsError && <p className="canon-safe-book-panel-note">{relationshipsError}</p>}
          <Button onClick={onRetry}>Retry</Button>
        </div>
      ) : scenes.state === "empty" ? (
        <p className="canon-safe-book-panel-state">
          No scenes are linked to this book yet (no PART_OF_BOOK relationships).
        </p>
      ) : (
        <ol className="canon-safe-book-panel-scenes">
          {scenes.scenes.map((linked) => {
            const order =
              linked.chapter !== null
                ? `Chapter ${linked.chapter}${linked.sceneNumber !== null ? `.${linked.sceneNumber}` : ""}`
                : "Unordered";
            if (linked.state !== "ok" || !linked.scene) {
              return (
                <li key={linked.relationshipId} className="canon-safe-book-panel-broken">
                  <span>{order}</span> <code>{linked.sceneId}</code>{" "}
                  {linked.state === "broken-ambiguous"
                    ? `${DUPLICATE_ID_WARNING}: ${linked.paths.join(", ")}`
                    : `Broken: ${linked.relationshipId} points to a scene that does not exist.`}
                </li>
              );
            }
            const artwork = sceneArtworkState(linked.sceneId, entities, integrity);
            return (
              <li key={linked.relationshipId}>
                <span>{order}</span>{" "}
                <button
                  type="button"
                  className="canon-safe-book-panel-link"
                  onClick={() => onOpenScene(linked.sceneId)}
                >
                  {linked.scene.name}
                </button>{" "}
                <code>{linked.sceneId}</code>{" "}
                <span className="canon-safe-book-panel-artwork">{artwork.label}</span>{" "}
                {artwork.sceneArtworkId ? (
                  <Button onClick={() => onOpenArtwork(artwork.sceneArtworkId as string)}>
                    Open in Art Studio
                  </Button>
                ) : (
                  <span
                    className="canon-safe-book-panel-note"
                    title="No slot is created automatically."
                  >
                    Art Studio unavailable for this scene
                  </span>
                )}
              </li>
            );
          })}
        </ol>
      )}

      {scenes.incomplete && scenes.state === "ok" && (
        <p className="canon-safe-book-panel-note">
          Some Canon files could not be read, so this scene list may be incomplete.
        </p>
      )}

      {scenes.warnings.length > 0 && (
        <ul className="canon-safe-book-panel-warnings">
          {scenes.warnings.map((warning) => (
            <li key={`${warning.sceneId}-${warning.message}`}>
              <code>{warning.sceneId}</code>: {warning.message}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
