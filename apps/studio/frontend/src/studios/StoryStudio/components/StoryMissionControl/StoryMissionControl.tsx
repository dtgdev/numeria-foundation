import { useEffect, useMemo, useState } from "react";

import type { CanonEntity } from "../../../../api";
import { Numeria } from "../../../../engine";
import { Badge, Button, Card, TextArea } from "../../../../components/ui";
import { getBookScenes } from "../../storyProfile";
import type { BookSceneAppearance } from "../../storyProfile";
import {
  parseStoryIdea,
  resolveContinueWritingCard,
  resolveDrafts,
  resolveFeaturedHeroes,
} from "../../storyMissionControl";
import type { StoryEntryIntent } from "../../storyMissionControl";

import "./StoryMissionControl.css";

interface StoryMissionControlProps {
  entities: CanonEntity[];
  entitiesById: Map<string, CanonEntity>;
  /** The real, still-existing Book behind the persisted
   * `activeBookId` -- `null` when there's honestly nothing to
   * resume. Resolved by the caller (`resolveResumeTarget()`, same
   * helper the old always-open dashboard already used) so this
   * component stays a pure presentation + local-parsing layer. */
  resumeBook: CanonEntity | null;
  onIntent: (intent: StoryEntryIntent) => void;
}

/** v4.14.0 -- "Story Mission Control". The new neutral landing state
 * for the Stories nav item: "What would you like to do today?"
 * instead of silently reopening whatever Book/Scene/Galaxy state
 * happened to be selected last. See the release doc for the full
 * scope + declined-with-reasons list -- most notably, no fabricated
 * "last edited" times (this Foundation's Canon carries no
 * modification timestamp anywhere), and natural-language parsing
 * limited to hero-name + "continue"+book-title matching (concept/
 * audience/tone stay Story Architect's own Vision stage's job).
 */
export default function StoryMissionControl({
  entities,
  entitiesById,
  resumeBook,
  onIntent,
}: StoryMissionControlProps) {
  const [idea, setIdea] = useState("");
  const [selectedHeroId, setSelectedHeroId] = useState<string | null>(null);
  const [showAllHeroes, setShowAllHeroes] = useState(false);

  const [resumeScenes, setResumeScenes] = useState<BookSceneAppearance[]>([]);

  useEffect(() => {
    if (!resumeBook) {
      setResumeScenes([]);
      return;
    }

    let cancelled = false;

    Numeria.story
      .relationships(resumeBook.id)
      .then((result) => {
        if (cancelled) return;
        setResumeScenes(getBookScenes(resumeBook.id, result.relationships, result.neighbors));
      })
      .catch(() => {
        if (!cancelled) setResumeScenes([]);
      });

    return () => {
      cancelled = true;
    };
  }, [resumeBook]);

  const continueCard = useMemo(
    () => resolveContinueWritingCard(resumeBook, entitiesById, resumeScenes),
    [resumeBook, entitiesById, resumeScenes],
  );

  const drafts = useMemo(
    () => resolveDrafts(entities, entitiesById, resumeBook?.id ?? null),
    [entities, entitiesById, resumeBook],
  );

  const featuredHeroes = useMemo(() => resolveFeaturedHeroes(entities), [entities]);

  const allHeroes = useMemo(
    () =>
      entities
        .filter((entity) => entity.type === "Character")
        .map((entity) => ({ id: entity.id, name: entity.name }))
        .sort((a, b) => a.name.localeCompare(b.name)),
    [entities],
  );

  const parsed = useMemo(() => parseStoryIdea(idea, entities), [idea, entities]);

  // A parsed, unambiguous hero from the idea box fills the chip row
  // in automatically -- but never overrides an author's own explicit
  // chip click (`selectedHeroId` wins once set).
  const activeHeroId = selectedHeroId ?? parsed.heroId;
  const activeHeroName =
    (selectedHeroId ? entitiesById.get(selectedHeroId)?.name : parsed.heroName) ?? null;

  const hasAnyBook = entities.some((entity) => entity.type === "Book");
  const newStoryTitle = hasAnyBook ? "Start a New Story" : "Create your first story";

  function handleBuildWithAi() {
    if (parsed.continueBookId) {
      onIntent({ type: "continue-writing", bookId: parsed.continueBookId });
      return;
    }
    onIntent({
      type: "new-with-ai",
      heroId: activeHeroId,
      prompt: idea.trim() || undefined,
    });
  }

  function handleStartBlank() {
    if (parsed.continueBookId) {
      onIntent({ type: "continue-writing", bookId: parsed.continueBookId });
      return;
    }
    onIntent({ type: "new-blank", heroId: activeHeroId });
  }

  return (
    <div className="story-mission-control">
      <div className="story-mission-control-header">
        <p className="story-mission-control-eyebrow">STORIES</p>
        <h2>What would you like to do today?</h2>
      </div>

      {continueCard && (
        <Card
          title="Continue Writing"
          className="story-mission-control-continue"
          action={<Button onClick={() => onIntent({ type: "continue-writing", bookId: continueCard.book.id })}>Continue</Button>}
        >
          <p className="story-mission-control-continue-title">{continueCard.book.name}</p>
          <p className="story-mission-control-continue-meta">
            {continueCard.positionLabel}
            {continueCard.heroName ? ` · ${continueCard.heroName}` : ""}
          </p>
        </Card>
      )}

      <Card title={newStoryTitle} description="Describe your idea, or choose a hero to begin with.">
        <div className="story-mission-control-new">
          <TextArea
            value={idea}
            placeholder={
              'e.g. "I want to write an adventure about Vector." or "Teach fractions through baking."'
            }
            onChange={(event) => setIdea(event.target.value)}
            rows={3}
            autoGrow
          />

          {parsed.continueBookId && (
            <p className="story-mission-control-continue-hint">
              This sounds like you want to continue{" "}
              <strong>{parsed.continueBookName}</strong> -- both buttons below will take you
              there instead.
            </p>
          )}

          <div className="story-mission-control-hero-section">
            <p className="story-mission-control-hero-label">Who is this story about?</p>
            <div className="story-mission-control-hero-chips">
              {featuredHeroes.map((hero) => (
                <button
                  key={hero.id}
                  type="button"
                  className={`story-mission-control-hero-chip ${
                    activeHeroId === hero.id ? "story-mission-control-hero-chip-active" : ""
                  }`}
                  onClick={() => setSelectedHeroId(hero.id)}
                >
                  {hero.name}
                </button>
              ))}

              {!showAllHeroes && allHeroes.length > featuredHeroes.length && (
                <button
                  type="button"
                  className="story-mission-control-hero-chip story-mission-control-hero-chip-more"
                  onClick={() => setShowAllHeroes(true)}
                >
                  Choose another hero
                </button>
              )}
            </div>

            {showAllHeroes && (
              <select
                className="story-mission-control-hero-select"
                value={selectedHeroId ?? ""}
                onChange={(event) => setSelectedHeroId(event.target.value || null)}
              >
                <option value="">No hero selected</option>
                {allHeroes.map((hero) => (
                  <option key={hero.id} value={hero.id}>
                    {hero.name}
                  </option>
                ))}
              </select>
            )}

            {activeHeroName && !selectedHeroId && parsed.heroId && (
              <p className="story-mission-control-hero-detected">
                Detected from your idea: <Badge tone="brand">{activeHeroName}</Badge>
              </p>
            )}
          </div>

          <div className="story-mission-control-new-actions">
            <Button variant="primary" onClick={handleBuildWithAi}>
              ✨ Build with AI
            </Button>
            <Button variant="secondary" onClick={handleStartBlank}>
              Start Blank
            </Button>
          </div>
        </div>
      </Card>

      <div className="story-mission-control-browse">
        <Button variant="ghost" onClick={() => onIntent({ type: "browse-library" })}>
          Browse Story Library
        </Button>
      </div>

      {drafts.length > 0 && (
        <div className="story-mission-control-drafts">
          <p className="story-mission-control-drafts-label">Drafts</p>
          <ul className="story-mission-control-drafts-list">
            {drafts.map((draft) => (
              <li key={draft.book.id} className="story-mission-control-draft-row">
                <div>
                  <p className="story-mission-control-draft-title">{draft.book.name}</p>
                  <p className="story-mission-control-draft-meta">
                    {draft.statusLabel}
                    {draft.heroName ? ` · ${draft.heroName}` : ""}
                  </p>
                </div>
                <Button
                  variant="secondary"
                  onClick={() => onIntent({ type: "continue-draft", draftId: draft.book.id })}
                >
                  Open
                </Button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
