import { mediaUrl } from "../../api/media";

import {
  readLayoutRegions,
  readLayoutTemplate,
  type BookPageView,
} from "./bookProfile";

interface BookPagePreviewProps {
  page: BookPageView;
}

/** A live, in-app render of one composed page (v0.71.0 -- "Book
 * Studio") -- built directly from resolved Canon data (the page's
 * `PageLayout.regions` percentages position the artwork and
 * narration regions absolutely inside a fixed-aspect-ratio page
 * frame), not the real compiled `page-NNN.html`. Always available
 * and updates instantly as dependencies change; it will not be
 * pixel-identical to the real HTML/PDF output `book.pdf`'s
 * hand-rolled renderer produces -- see "Compiled Artifacts" below
 * for that. Mirrors Artwork Studio's own "resolve and show inline"
 * hero pattern, applied to a whole page composition instead of one
 * image. */
export default function BookPagePreview({ page }: BookPagePreviewProps) {
  const { scene, sceneArtwork, artworkTake, narration, layout } =
    page.dependencies;

  const { artwork: artworkRegion, narration: narrationRegion } =
    readLayoutRegions(layout);
  const template = readLayoutTemplate(layout);

  const narrationText =
    typeof narration?.data.text === "string" ? narration.data.text : "";

  return (
    <div className="book-studio-preview-frame">
      {template && (
        <span className="book-studio-preview-template">{template}</span>
      )}

      {artworkRegion && (
        <div
          className="book-studio-preview-region book-studio-preview-region-artwork"
          style={{
            left: `${artworkRegion.x}%`,
            top: `${artworkRegion.y}%`,
            width: `${artworkRegion.width}%`,
            height: `${artworkRegion.height}%`,
          }}
        >
          {artworkTake ? (
            <img
              key={artworkTake.id}
              src={mediaUrl("artwork-take", artworkTake.id)}
              alt={scene ? scene.name : page.title}
            />
          ) : (
            <div className="book-studio-preview-empty">
              {sceneArtwork
                ? "No published take yet"
                : "No SceneArtwork requirement"}
            </div>
          )}
        </div>
      )}

      {narrationRegion && (
        <div
          className="book-studio-preview-region book-studio-preview-region-narration"
          style={{
            left: `${narrationRegion.x}%`,
            top: `${narrationRegion.y}%`,
            width: `${narrationRegion.width}%`,
            height: `${narrationRegion.height}%`,
          }}
        >
          {narrationText ? (
            <p>{narrationText}</p>
          ) : (
            <span className="book-studio-preview-empty">
              No narration text yet
            </span>
          )}
        </div>
      )}

      {!layout && (
        <div className="book-studio-preview-empty book-studio-preview-empty-fill">
          No PageLayout resolved -- nothing to position.
        </div>
      )}
    </div>
  );
}
