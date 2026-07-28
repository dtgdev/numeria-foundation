import { useEffect, useMemo, useState } from "react";

import { Badge, Card } from "../../components/ui";

import { useStudio } from "../../hooks";

import { resolveReels, type ReelBook } from "./storyReelProfile";
import TimelineMode from "./TimelineMode";
import GraphMode from "./GraphMode";
import PlayMode from "./PlayMode";

import "./StoryReel.css";

type ReelViewMode = "timeline" | "graph" | "play";

const VIEW_MODES: { id: ReelViewMode; label: string }[] = [
  { id: "timeline", label: "Timeline" },
  { id: "graph", label: "Graph" },
  { id: "play", label: "Play" },
];

/** Story Visualization (v0.72.0) -- a creator-facing reel over a
 * Book's already-composed pages (Book Studio, v0.71.0): the same six
 * real Detective Derivative origin scenes, viewed as a Timeline
 * filmstrip, a Graph of scene-to-scene dependency status, or a
 * cinematic Play mode with narration captions. All three modes read
 * `entities` from `useStudio()` -- the same whole-app Canon graph
 * every other Studio already loads -- through `resolveReels()`, so
 * this release adds zero new Canon content, zero new backend
 * endpoints, and zero new network calls.
 *
 * `selectedPageId` lives here, one level above all three modes, so
 * switching Timeline -> Graph -> Play never resets which scene is
 * showing -- the "synchronized scene selection across all three
 * modes" requirement is satisfied by lifting state up rather than by
 * each mode syncing to the others. */
export default function StoryReel() {
  // v0.93.0 -- "scopedEntities" instead of "entities": when a Canon Summary chip's project filter is active, narrows to just that Project's ids -- a no-op otherwise.
  const { scopedEntities: entities } = useStudio();

  const reels = useMemo(() => resolveReels(entities), [entities]);

  const [selectedBookId, setSelectedBookId] = useState<string | null>(null);
  const [selectedPageId, setSelectedPageId] = useState<string | null>(null);
  const [viewMode, setViewMode] = useState<ReelViewMode>("timeline");

  const selectedBook: ReelBook | null =
    reels.find((book) => book.id === selectedBookId) ?? reels[0] ?? null;

  useEffect(() => {
    if (!selectedBookId && selectedBook) {
      setSelectedBookId(selectedBook.id);
    }
  }, [selectedBookId, selectedBook]);

  useEffect(() => {
    if (!selectedBook) {
      return;
    }

    const stillPresent = selectedBook.scenes.some(
      (item) => item.page.id === selectedPageId,
    );

    if (!stillPresent) {
      setSelectedPageId(selectedBook.scenes[0]?.page.id ?? null);
    }
  }, [selectedBook, selectedPageId]);

  if (reels.length === 0) {
    return (
      <Card
        title="Nothing to visualize yet"
        description="Story Visualization reads a Book's composed pages -- compile at least one book in Book Studio first."
      >
        <p>
          No Book in the Canon has any resolved pages yet. Open Book Studio,
          compile a book, then come back here to walk its scenes.
        </p>
      </Card>
    );
  }

  const activePageId = selectedPageId ?? selectedBook?.scenes[0]?.page.id ?? "";

  return (
    <div className="story-reel">
      <div className="story-reel-header">
        <div className="story-reel-book-picker">
          {reels.map((book) => (
            <button
              key={book.id}
              type="button"
              className={
                "story-reel-book-picker-item" +
                (book.id === selectedBook?.id
                  ? " story-reel-book-picker-item-selected"
                  : "")
              }
              onClick={() => setSelectedBookId(book.id)}
            >
              {book.title}
              <Badge tone="neutral">{book.scenes.length} scenes</Badge>
            </button>
          ))}
        </div>

        <div className="story-reel-mode-tabs" role="tablist" aria-label="View mode">
          {VIEW_MODES.map((mode) => (
            <button
              key={mode.id}
              type="button"
              role="tab"
              aria-selected={viewMode === mode.id}
              className={
                "story-reel-mode-tab" +
                (viewMode === mode.id ? " story-reel-mode-tab-selected" : "")
              }
              onClick={() => setViewMode(mode.id)}
            >
              {mode.label}
            </button>
          ))}
        </div>
      </div>

      {selectedBook && (
        <Card
          title={selectedBook.title}
          description={
            selectedBook.summary || "This book's real scene sequence."
          }
          padding="large"
        >
          {viewMode === "timeline" && (
            <TimelineMode
              scenes={selectedBook.scenes}
              selectedPageId={activePageId}
              onSelect={setSelectedPageId}
            />
          )}

          {viewMode === "graph" && (
            <GraphMode
              scenes={selectedBook.scenes}
              selectedPageId={activePageId}
              onSelect={setSelectedPageId}
            />
          )}

          {viewMode === "play" && (
            <PlayMode
              scenes={selectedBook.scenes}
              selectedPageId={activePageId}
              onSelect={setSelectedPageId}
            />
          )}
        </Card>
      )}
    </div>
  );
}
