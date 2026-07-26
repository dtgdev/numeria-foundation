import { mediaUrl } from "../../api/media";

import { Badge, Icon } from "../../components/ui";

import type { ReelScene } from "./storyReelProfile";
import { readNarrationText } from "./storyReelProfile";

interface TimelineModeProps {
  scenes: ReelScene[];
  selectedPageId: string;
  onSelect: (pageId: string) => void;
}

/** A horizontal filmstrip of the book's real scenes in page order,
 * each frame showing its published artwork (or an honest empty
 * state) and a ready/incomplete badge -- click a frame to select it,
 * the same `selectedPageId` Graph and Play mode share. Below the
 * strip: the selected scene's narration, read the same way Book
 * Studio's page preview already does (v0.71.0's
 * `readLayoutRegions`/narration text convention), just without the
 * page-layout framing since a reel frame isn't a printed page. */
export default function TimelineMode({
  scenes,
  selectedPageId,
  onSelect,
}: TimelineModeProps) {
  const selected = scenes.find((item) => item.page.id === selectedPageId);

  return (
    <div className="story-reel-timeline">
      <div className="story-reel-filmstrip" role="tablist" aria-label="Scenes">
        {scenes.map((item) => {
          const { page, scene } = item;
          const takeId = page.dependencies.artworkTake?.id ?? null;
          const isSelected = page.id === selectedPageId;

          return (
            <button
              key={page.id}
              type="button"
              role="tab"
              aria-selected={isSelected}
              className={
                "story-reel-frame" +
                (isSelected ? " story-reel-frame-selected" : "")
              }
              onClick={() => onSelect(page.id)}
            >
              <span className="story-reel-frame-number">
                {page.pageNumber}
              </span>

              <div className="story-reel-frame-art">
                {takeId ? (
                  <img
                    src={mediaUrl("artwork-take", takeId)}
                    alt={scene ? scene.name : page.title}
                  />
                ) : (
                  <div className="story-reel-frame-empty">
                    <Icon name="artwork" size={18} />
                  </div>
                )}
              </div>

              <span className="story-reel-frame-title">{page.title}</span>

              <div className="story-reel-frame-badges">
                <Badge tone={page.ready ? "success" : "warning"}>
                  {page.ready ? "Ready" : "Incomplete"}
                </Badge>

                {item.narrationVoiceLine && item.voiceTake && (
                  <span
                    className="story-reel-frame-narrated"
                    title="Published narration audio"
                  >
                    <Icon name="voice" size={12} />
                  </span>
                )}
              </div>
            </button>
          );
        })}
      </div>

      {selected && (
        <div className="story-reel-caption numeria-fade-in" key={selected.page.id}>
          <span className="story-reel-caption-label">
            {selected.page.title}
          </span>

          <p>
            {readNarrationText(selected.page) ||
              "No narration text yet for this scene."}
          </p>
        </div>
      )}
    </div>
  );
}
