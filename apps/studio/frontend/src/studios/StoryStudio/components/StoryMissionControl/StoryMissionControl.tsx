import type { CSSProperties } from "react";
import { useEffect, useMemo, useRef, useState } from "react";

import type { CanonEntity } from "../../../../api";
import { Numeria } from "../../../../engine";
import { Badge, Button, Card, GeometricAvatar, TextArea } from "../../../../components/ui";
import { getBookCharacters, getBookScenes } from "../../storyProfile";
import type { BookSceneAppearance } from "../../storyProfile";
import {
  buildLibraryEntityIndex,
  resolveLibraryPortrait,
} from "../../../CharacterStudio/characterProfile";
import {
  AUDIENCE_OPTIONS,
  INSPIRATION_PROMPTS,
  STORY_GOAL_OPTIONS,
  STORY_TYPE_OPTIONS,
  buildEnrichedPrompt,
  buildHeroSummaryRibbon,
  buildStorySetupSummary,
  familyDisplayLabel,
  parseStoryIdea,
  resolveContinueWritingCard,
  resolveDrafts,
  resolveFeaturedHeroOfTheDay,
  resolveFeaturedHeroes,
  resolveHeroAtmosphereFamily,
  resolveHeroTagline,
  resolveRecentlyCreatedHeroes,
  resolveWelcomeGreeting,
} from "../../storyMissionControl";
import type { StoryEntryIntent, StoryRefinements } from "../../storyMissionControl";
import { getEntityAccent } from "../../../../theme/characterAccent";
import { useAuth } from "../../../../hooks";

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

interface HeroGridCardProps {
  name: string;
  tagline: string;
  accent: string;
  portraitUrl: string | null;
  selected: boolean;
  onClick: () => void;
  size?: "standard" | "compact";
}

/** Tasks 2 + 4 -- shared rich hero card: a real portrait (or the
 * honest `GeometricAvatar` fallback), the hero's own accent color,
 * and a real one-line description (`resolveHeroTagline()` -- never a
 * fabricated quote). Used for both the Featured Hero banner and the
 * "Who is this story about?" selection grid so the two visually
 * agree with each other. `size="compact"` (v4.14.2) is the Featured
 * Hero's own ~25% shorter treatment -- a smaller portrait, tighter
 * card -- keeping it a clearly secondary element next to the now-
 * dominant Start a New Story card. */
function HeroGridCard({
  name,
  tagline,
  accent,
  portraitUrl,
  selected,
  onClick,
  size = "standard",
}: HeroGridCardProps) {
  const portraitSize = size === "compact" ? 52 : 40;

  return (
    <button
      type="button"
      className={`story-mission-control-hero-card story-mission-control-hero-card-${size} ${
        selected ? "story-mission-control-hero-card-selected" : ""
      }`}
      style={{ "--hero-accent": accent } as CSSProperties}
      onClick={onClick}
    >
      <span className="story-mission-control-hero-card-portrait">
        {portraitUrl ? (
          <img src={portraitUrl} alt="" />
        ) : (
          <GeometricAvatar size={portraitSize} accent={accent} />
        )}
      </span>
      <span className="story-mission-control-hero-card-copy">
        <span className="story-mission-control-hero-card-name">{name}</span>
        {tagline && (
          <span className="story-mission-control-hero-card-tagline">{tagline}</span>
        )}
      </span>
      {selected && (
        <span className="story-mission-control-hero-card-check" aria-hidden="true">
          ✓
        </span>
      )}
    </button>
  );
}

/** v4.14.0 -- "Story Mission Control", now living (v4.14.1) and
 * re-prioritized for hierarchy and density (v4.14.2). Start a New
 * Story is the one dominant area (`emphasis="featured"`); Featured
 * Hero is a compact secondary banner above it; Audience/Story
 * Type/Story Goals collapse behind a "Story Setup" drawer, summarized
 * in one ribbon line once chosen; the hero grid shows 4 cards with
 * "More Heroes" behind them; Recently Created is a compact portrait
 * strip; Browse Story Library is a small link, not a standalone
 * destination. The screen now reads, top to bottom: what do you want
 * to create, who is it about, who is it for, build with AI or start
 * blank -- with Continue Writing and Inspiration kept as clearly
 * secondary supporting sections, not new ones. See the release doc
 * for the full scope and declined-with-reasons list.
 */
export default function StoryMissionControl({
  entities,
  entitiesById,
  resumeBook,
  onIntent,
}: StoryMissionControlProps) {
  const { user } = useAuth();

  const [idea, setIdea] = useState("");
  const [selectedHeroId, setSelectedHeroId] = useState<string | null>(null);
  const [showAllHeroes, setShowAllHeroes] = useState(false);
  const [selectedGoals, setSelectedGoals] = useState<string[]>([]);
  const [selectedAudience, setSelectedAudience] = useState<string | null>(null);
  const [selectedStoryType, setSelectedStoryType] = useState<string | null>(null);
  const [isDictating, setIsDictating] = useState(false);
  // v4.14.2 -- Task 4/PRD-numbered-step-3 ("Who is it for?"):
  // Audience/Story Type/Story Goals start collapsed behind this
  // toggle so the dominant New Story card stays short until an
  // author actually wants to refine it.
  const [setupOpen, setSetupOpen] = useState(false);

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

  const continueHero = useMemo(
    () => (resumeBook ? getBookCharacters(resumeBook, entitiesById)[0] ?? null : null),
    [resumeBook, entitiesById],
  );

  const drafts = useMemo(
    () => resolveDrafts(entities, entitiesById, resumeBook?.id ?? null),
    [entities, entitiesById, resumeBook],
  );

  // v4.14.2 -- Task 6: only 4 hero cards visible initially; "More
  // Heroes" reveals the rest via the existing `<select>` fallback.
  const featuredHeroes = useMemo(() => resolveFeaturedHeroes(entities, 4), [entities]);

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

  // ---------------------------------------------------------------
  // v4.14.1 -- "Living Story Mission Control".
  // ---------------------------------------------------------------

  const welcome = useMemo(() => resolveWelcomeGreeting(user?.display_name ?? null), [user]);

  const featuredHero = useMemo(
    () => resolveFeaturedHeroOfTheDay(entities, resumeBook, entitiesById),
    [entities, resumeBook, entitiesById],
  );
  const featuredHeroEntity = featuredHero ? entitiesById.get(featuredHero.id) ?? null : null;

  const libraryIndex = useMemo(() => buildLibraryEntityIndex(entities), [entities]);

  function resolveHeroPortrait(heroId: string) {
    return resolveLibraryPortrait(
      libraryIndex.artworksByCharacterId.get(heroId) ?? [],
      libraryIndex.publishedTakeArtworkIds,
    );
  }

  const atmosphereEntity =
    featuredHeroEntity ?? (activeHeroId ? entitiesById.get(activeHeroId) ?? null : null);
  const atmosphereFamily = resolveHeroAtmosphereFamily(atmosphereEntity);

  // v4.14.2 -- Task 5: one summary ribbon ("Vector · -> · Linear
  // Algebra · Ages 8-10 · Adventure") in place of scattered
  // detected-hero/active-pill states. Domain family is read off the
  // *actively selected* hero (not the Featured Hero of the Day),
  // since the ribbon is meant to summarize what the author has
  // chosen for their own new story.
  const activeHeroEntity = activeHeroId ? entitiesById.get(activeHeroId) ?? null : null;
  const heroSummaryRibbon = useMemo(
    () =>
      buildHeroSummaryRibbon({
        heroName: activeHeroEntity?.name ?? null,
        domainFamilyLabel: activeHeroEntity
          ? familyDisplayLabel(resolveHeroAtmosphereFamily(activeHeroEntity))
          : null,
        audience: selectedAudience,
        storyType: selectedStoryType,
      }),
    [activeHeroEntity, selectedAudience, selectedStoryType],
  );

  // v4.14.3 -- Task 5: the collapsed "Story Setup" drawer should say
  // what's already been chosen instead of just "Story Setup", so
  // closing it doesn't hide the author's own selections from them.
  const setupSummary = useMemo(
    () => buildStorySetupSummary(selectedAudience, selectedStoryType, selectedGoals),
    [selectedAudience, selectedStoryType, selectedGoals],
  );

  const recentlyCreatedHeroes = useMemo(() => resolveRecentlyCreatedHeroes(entities), [entities]);

  const refinements: StoryRefinements = {
    goals: selectedGoals,
    audience: selectedAudience,
    storyType: selectedStoryType,
  };

  function toggleGoal(goal: string) {
    setSelectedGoals((current) =>
      current.includes(goal) ? current.filter((entry) => entry !== goal) : [...current, goal],
    );
  }

  function handlePromptFromCarousel(text: string) {
    onIntent({ type: "new-with-ai", heroId: activeHeroId, prompt: text });
  }

  // Task 9 -- "Talk to the Story Architect," scoped down to plain
  // dictation (see the release doc: a real conversational-AI
  // brainstorming loop needs backend infrastructure this release
  // doesn't build). Reuses the same ambient `SpeechRecognition` shim
  // v4.4.0 already declares, but -- deliberately -- not the
  // manuscript editor's full `VoiceCoPilotPanel`, which is built
  // around cursor/selection state and an AI-refine step this plain
  // idea textarea has neither of.
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const dictationBaseRef = useRef("");
  const dictationSupported =
    typeof window !== "undefined" &&
    Boolean(window.SpeechRecognition ?? window.webkitSpeechRecognition);

  useEffect(
    () => () => {
      recognitionRef.current?.stop();
    },
    [],
  );

  function startDictation() {
    const RecognitionCtor = window.SpeechRecognition ?? window.webkitSpeechRecognition;
    if (!RecognitionCtor) return;

    dictationBaseRef.current = idea.trim();
    const recognition = new RecognitionCtor();
    recognition.lang = "en-US";
    recognition.continuous = true;
    recognition.interimResults = true;

    let finalTranscript = "";

    recognition.onresult = (event) => {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const result = event.results[i];
        if (result.isFinal) {
          finalTranscript += `${result[0].transcript} `;
        } else {
          interim += result[0].transcript;
        }
      }
      const spoken = (finalTranscript + interim).trim();
      setIdea([dictationBaseRef.current, spoken].filter(Boolean).join(" "));
    };

    recognition.onerror = () => setIsDictating(false);
    recognition.onend = () => setIsDictating(false);

    recognitionRef.current = recognition;
    setIsDictating(true);
    recognition.start();
  }

  function stopDictation() {
    recognitionRef.current?.stop();
    setIsDictating(false);
  }

  function handleBuildWithAi() {
    if (parsed.continueBookId) {
      onIntent({ type: "continue-writing", bookId: parsed.continueBookId });
      return;
    }
    onIntent({
      type: "new-with-ai",
      heroId: activeHeroId,
      prompt: buildEnrichedPrompt(idea, refinements) || undefined,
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
    <div
      className={`story-mission-control story-mission-control-atmosphere-${atmosphereFamily}`}
    >
      <div className="story-mission-control-header">
        <p className="story-mission-control-eyebrow">{welcome.eyebrow}</p>
        <h2>{welcome.headline}</h2>
        <p className="story-mission-control-subline">{welcome.subline}</p>
      </div>

      {featuredHeroEntity && (
        <Card padding="small" className="story-mission-control-spotlight">
          <div className="story-mission-control-spotlight-body">
            <HeroGridCard
              name={featuredHeroEntity.name}
              tagline={resolveHeroTagline(featuredHeroEntity)}
              accent={getEntityAccent(featuredHeroEntity)}
              portraitUrl={resolveHeroPortrait(featuredHeroEntity.id).imageUrl}
              selected={false}
              onClick={() => setSelectedHeroId(featuredHeroEntity.id)}
              size="compact"
            />
            <Button
              variant="secondary"
              onClick={() => onIntent({ type: "new-with-ai", heroId: featuredHeroEntity.id })}
            >
              Write a Story
            </Button>
          </div>
        </Card>
      )}

      <Card
        emphasis="featured"
        title={newStoryTitle}
        description="Describe your idea, or choose a hero to begin with."
      >
        <div className="story-mission-control-new">
          <div className="story-mission-control-idea-row">
            <TextArea
              value={idea}
              placeholder={
                activeHeroEntity
                  ? `Describe ${activeHeroEntity.name}'s next adventure...`
                  : 'e.g. "I want to write an adventure about Vector." or "Teach fractions through baking."'
              }
              onChange={(event) => setIdea(event.target.value)}
              rows={3}
              autoGrow
            />
            {dictationSupported && (
              <button
                type="button"
                className={`story-mission-control-mic ${
                  isDictating ? "story-mission-control-mic-active" : ""
                }`}
                onClick={isDictating ? stopDictation : startDictation}
                aria-label={isDictating ? "Stop dictating" : "Dictate your idea"}
                title={isDictating ? "Stop dictating" : "Dictate your idea"}
              >
                🎙
              </button>
            )}
          </div>

          {parsed.continueBookId && (
            <p className="story-mission-control-continue-hint">
              This sounds like you want to continue{" "}
              <strong>{parsed.continueBookName}</strong> -- both buttons below will take you
              there instead.
            </p>
          )}

          <div className="story-mission-control-hero-section">
            <p className="story-mission-control-hero-label">Who is this story about?</p>
            <div className="story-mission-control-hero-grid">
              {featuredHeroes.map((hero) => {
                const entity = entitiesById.get(hero.id);
                if (!entity) return null;
                return (
                  <HeroGridCard
                    key={hero.id}
                    name={hero.name}
                    tagline={resolveHeroTagline(entity)}
                    accent={getEntityAccent(entity)}
                    portraitUrl={resolveHeroPortrait(hero.id).imageUrl}
                    selected={activeHeroId === hero.id}
                    onClick={() => setSelectedHeroId(hero.id)}
                  />
                );
              })}
            </div>

            {/* v4.14.3 -- Task 1: once a hero is active, the ribbon
                itself *is* the selection UI at this spot -- showing
                both a "No hero selected" dropdown and a hero grid at
                once was the confusing part, not the grid or the
                dropdown individually. */}
            {activeHeroId && heroSummaryRibbon ? (
              <div className="story-mission-control-hero-selected-row">
                <p className="story-mission-control-ribbon">{heroSummaryRibbon}</p>
                <button
                  type="button"
                  className="story-mission-control-hero-change"
                  onClick={() => {
                    setSelectedHeroId(null);
                    setShowAllHeroes(true);
                  }}
                >
                  Change
                </button>
              </div>
            ) : (
              <>
                {!showAllHeroes && allHeroes.length > featuredHeroes.length && (
                  <button
                    type="button"
                    className="story-mission-control-hero-more"
                    onClick={() => setShowAllHeroes(true)}
                  >
                    More Heroes
                  </button>
                )}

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
              </>
            )}

            {activeHeroName && !selectedHeroId && parsed.heroId && (
              <p className="story-mission-control-hero-detected">
                Detected from your idea: <Badge tone="brand">{activeHeroName}</Badge>
              </p>
            )}
          </div>

          <div className="story-mission-control-setup">
            <button
              type="button"
              className="story-mission-control-setup-toggle"
              onClick={() => setSetupOpen((open) => !open)}
              aria-expanded={setupOpen}
            >
              🎛 Story Setup
              {!setupOpen && setupSummary ? ` · ${setupSummary}` : ""} {setupOpen ? "▾" : "▸"}
            </button>

            {setupOpen && (
              <div className="story-mission-control-refine">
                <div className="story-mission-control-pill-row">
                  <p className="story-mission-control-pill-label">Audience</p>
                  <div className="story-mission-control-pills">
                    {AUDIENCE_OPTIONS.map((option) => (
                      <button
                        key={option}
                        type="button"
                        className={`story-mission-control-pill ${
                          selectedAudience === option ? "story-mission-control-pill-active" : ""
                        }`}
                        onClick={() =>
                          setSelectedAudience(selectedAudience === option ? null : option)
                        }
                      >
                        {option}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="story-mission-control-pill-row">
                  <p className="story-mission-control-pill-label">Story Type</p>
                  <div className="story-mission-control-pills">
                    {STORY_TYPE_OPTIONS.map((option) => (
                      <button
                        key={option}
                        type="button"
                        className={`story-mission-control-pill ${
                          selectedStoryType === option ? "story-mission-control-pill-active" : ""
                        }`}
                        onClick={() =>
                          setSelectedStoryType(selectedStoryType === option ? null : option)
                        }
                      >
                        {option}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="story-mission-control-pill-row">
                  <p className="story-mission-control-pill-label">Story Goals</p>
                  <div className="story-mission-control-pills">
                    {STORY_GOAL_OPTIONS.map((option) => (
                      <button
                        key={option}
                        type="button"
                        className={`story-mission-control-pill ${
                          selectedGoals.includes(option) ? "story-mission-control-pill-active" : ""
                        }`}
                        onClick={() => toggleGoal(option)}
                      >
                        {option}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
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

      {continueCard && (
        <Card
          padding="small"
          title="Continue Writing"
          className="story-mission-control-continue"
          action={
            <Button
              variant="secondary"
              onClick={() => onIntent({ type: "continue-writing", bookId: continueCard.book.id })}
            >
              Continue
            </Button>
          }
        >
          <div className="story-mission-control-continue-body">
            <span className="story-mission-control-continue-portrait">
              {continueHero ? (
                resolveHeroPortrait(continueHero.id).imageUrl ? (
                  <img src={resolveHeroPortrait(continueHero.id).imageUrl ?? ""} alt="" />
                ) : (
                  <GeometricAvatar size={32} accent={getEntityAccent(continueHero)} />
                )
              ) : null}
            </span>
            <div>
              <p className="story-mission-control-continue-title">{continueCard.book.name}</p>
              <p className="story-mission-control-continue-meta">
                {continueCard.positionLabel}
                {continueCard.heroName ? ` · ${continueCard.heroName}` : ""}
              </p>
            </div>
          </div>
        </Card>
      )}

      <div className="story-mission-control-inspiration">
        <p className="story-mission-control-section-label">Need inspiration?</p>
        <div className="story-mission-control-inspiration-track">
          {INSPIRATION_PROMPTS.map((prompt) => (
            <button
              key={prompt.text}
              type="button"
              className="story-mission-control-inspiration-card"
              onClick={() => handlePromptFromCarousel(prompt.text)}
            >
              {prompt.text}
            </button>
          ))}
        </div>
      </div>

      {recentlyCreatedHeroes.length > 0 && (
        <div className="story-mission-control-recent">
          <p className="story-mission-control-section-label">Recently Created Heroes</p>
          <div className="story-mission-control-recent-strip">
            {recentlyCreatedHeroes.map((hero) => {
              const entity = entitiesById.get(hero.id);
              if (!entity) return null;
              const portrait = resolveHeroPortrait(hero.id);
              return (
                <button
                  key={hero.id}
                  type="button"
                  className="story-mission-control-recent-tile"
                  title={`Write a story with ${hero.name}`}
                  onClick={() => onIntent({ type: "new-with-ai", heroId: hero.id })}
                >
                  <span className="story-mission-control-recent-avatar">
                    {portrait.imageUrl ? (
                      <img src={portrait.imageUrl} alt="" />
                    ) : (
                      <GeometricAvatar size={36} accent={getEntityAccent(entity)} />
                    )}
                  </span>
                  <span className="story-mission-control-recent-name">{hero.name}</span>
                </button>
              );
            })}
          </div>
        </div>
      )}

      <div className="story-mission-control-footer">
        <button
          type="button"
          className="story-mission-control-browse-link"
          onClick={() => onIntent({ type: "browse-library" })}
        >
          📖 Browse Story Library
        </button>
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
