import type { CanonEntity } from "../../../../api";

import { Badge, Button, Card } from "../../../../components/ui";

import type { HeroStory } from "../../characterProfile";
import { readText } from "../../characterProfile";

import "./StoryForgeEntry.css";

interface StoryForgeEntryProps {
  character: CanonEntity;
  stories: HeroStory[];
  onCreateStory: () => void;
  onOpenStory: (bookId: string) => void;
}

/** v3.9.1 -- "Direct Story Forge Entry". Replaces the old read-only
 * "Story Participation" card's role as the Stories tab's *only*
 * content -- this sits above it as the tab's single, most-visible
 * action: a real one-click bridge from a selected hero straight into
 * Story Forge, carrying that hero along (see `onCreateStory`/
 * `onOpenStory`, wired in `CharacterStudio.tsx` to
 * `StudioApplication.tsx`'s shared entry point). The "Story
 * Participation" card below is untouched -- it answers a different
 * question (which Scenes already feature this hero) and stays as the
 * detailed read-only view underneath this card's simple three-state
 * action surface. All three states are driven by `getHeroStories()`
 * (real `Book.primary_characters` data, characterProfile.ts) -- never
 * fabricated, so "no stories yet" is the honest, common case for most
 * of today's real Canon. */
export default function StoryForgeEntry({
  character,
  stories,
  onCreateStory,
  onOpenStory,
}: StoryForgeEntryProps) {
  const name = readText(character, "name", "This hero");

  if (stories.length === 0) {
    return (
      <Card
        title="Story Forge"
        description="Bring this hero's own adventure to life."
        action={
          <Button onClick={onCreateStory}>
            + Create Story for {name}
          </Button>
        }
      >
        <div className="story-forge-entry-empty">
          <p>{name} has no stories yet.</p>
          <p className="story-forge-entry-empty-sub">
            Create {name}&rsquo;s first adventure.
          </p>
        </div>
      </Card>
    );
  }

  if (stories.length === 1) {
    const story = stories[0];

    return (
      <Card
        title="Story Forge"
        description="This hero's story, ready to keep writing."
        action={
          <Button onClick={() => onOpenStory(story.book.id)}>
            Open Story in Story Forge
          </Button>
        }
      >
        <div className="story-forge-entry-single">
          <button
            type="button"
            className="story-forge-entry-story-card"
            onClick={() => onOpenStory(story.book.id)}
          >
            <Badge tone="brand">Book {story.primaryBook.roman}</Badge>
            <span className="story-forge-entry-story-title">
              {story.book.name}
            </span>
            <span className="story-forge-entry-story-meta">
              {story.sceneCount} scene{story.sceneCount === 1 ? "" : "s"}
            </span>
          </button>

          <Button variant="secondary" onClick={onCreateStory}>
            Create Another Story
          </Button>
        </div>
      </Card>
    );
  }

  return (
    <Card
      title="Story Forge"
      description="This hero's adventures, ready to open or continue."
      action={
        <Button onClick={onCreateStory}>
          + Create New Story
        </Button>
      }
    >
      <ul className="story-forge-entry-list">
        {stories.map((story) => (
          <li className="story-forge-entry-row" key={story.book.id}>
            <div className="story-forge-entry-row-info">
              <Badge tone="brand">Book {story.primaryBook.roman}</Badge>
              <span className="story-forge-entry-row-title">
                {story.book.name}
              </span>
              <span className="story-forge-entry-row-meta">
                {story.sceneCount} scene{story.sceneCount === 1 ? "" : "s"}
              </span>
            </div>

            <Button
              variant="secondary"
              onClick={() => onOpenStory(story.book.id)}
            >
              Continue Writing
            </Button>
          </li>
        ))}
      </ul>
    </Card>
  );
}
