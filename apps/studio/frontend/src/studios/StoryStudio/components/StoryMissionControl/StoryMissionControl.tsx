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
  resolveCharacterPresence,
} from "../../../CharacterStudio/characterProfile";
import {
  AUDIENCE_OPTIONS,
  STORY_GOAL_OPTIONS,
  STORY_TYPE_OPTIONS,
  buildEnrichedPrompt,
  buildHeroSummaryRibbon,
  buildStorySetupSummary,
  familyDisplayLabel,
  parseStoryIdea,
  resolveContinueWritingCard,
  resolveFeaturedHeroOfTheDay,
  resolveFeaturedHeroes,
  resolveHeroAtmosphereFamily,
  resolveHeroTagline,
  resolveWelcomeGreeting,
  resolveLivingWelcomeLines,
  resolveIllustrationArrival,
  LAST_SEEN_ILLUSTRATION_KEY,
  resolveHeroSignatureLine,
  resolveContinueJourney,
  resolveUniverseToday,
  resolveNewCitizens,
  resolveLatestIllustration,
  VISUAL_INSPIRATION_PROMPTS,
  resolveLessonConcept,
} from "../../storyMissionControl";
import type { StoryEntryIntent, StoryRefinements } from "../../storyMissionControl";
import { getEntityAccent } from "../../../../theme/characterAccent";
import { mediaUrl } from "../../../../api/media";
import { useAuth, useStudio } from "../../../../hooks";
import { resolveDraftInventory } from "../../../../workflow";
import { duplicateIdPaths } from "../../../../workflow/canonSafeSelection";
import DuplicateIdTile from "../../../../components/integrity/DuplicateIdTile";
import BookIdentityMeta from "../../../../components/integrity/BookIdentityMeta";
import { similarTitleIds } from "../../../../workflow/canonSafeSelection";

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
  // v4.30.0 -- "Creative Draft Manager": the landing's Continue
  // Creating section navigates across studios (My Drafts, Book
  // Studio), which the story-intent contract doesn't cover -- so it
  // uses the same cross-studio primitives every deep link uses.
  const { selectEntity, setActiveSection, selectedEntity } = useStudio();
  const similarBookIds = useMemo(
    () => similarTitleIds(entities.filter((entity) => entity.type === "Book")),
    [entities],
  );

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

  // v4.30.0 -- all unfinished books (engine-staged), excluding the
  // one the Continue Journey card above already features.
  const continueCreating = useMemo(
    () =>
      resolveDraftInventory(entities).filter(
        (item) =>
          item.kind === "book" &&
          !item.complete &&
          item.entity.id !== (resumeBook?.id ?? ""),
      ),
    [entities, resumeBook],
  );
  const duplicateBookIds = useMemo(() => duplicateIdPaths(entities, "Book"), [entities]);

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
  const newStoryTitle = hasAnyBook
    ? "What adventure do you imagine today?"
    : "Create your first story";

  // ---------------------------------------------------------------
  // v4.14.1 -- "Living Story Mission Control".
  // ---------------------------------------------------------------

  const welcome = useMemo(() => resolveWelcomeGreeting(user?.display_name ?? null), [user]);

  const featuredHero = useMemo(
    () => resolveFeaturedHeroOfTheDay(entities, resumeBook, entitiesById),
    [entities, resumeBook, entitiesById],
  );

  // v7.11.1 -- "Selection Continuity". When the creator arrived on
  // this screen via a real cross-studio selection -- a Front Door
  // search opening a Character directly, or a Book whose first
  // credited Character stands in for it -- that hero is who this
  // screen means by "Featured Hero," not the generic day-rotated
  // pick `resolveFeaturedHeroOfTheDay` computes for organic browsing.
  // Without this, the TaskWorkspace header above ("Write Delta's
  // next story") and this section immediately below it could name
  // two different heroes -- the exact "visual context and
  // conversation must always agree" failure v7.11.0 exists to
  // prevent, just one level deeper than that release reached.
  const requestedHero = useMemo(() => {
    if (!selectedEntity) return null;
    if (selectedEntity.type === "Character") return selectedEntity;
    if (selectedEntity.type === "Book") {
      return getBookCharacters(selectedEntity, entitiesById)[0] ?? null;
    }
    return null;
  }, [selectedEntity, entitiesById]);

  // A real requested hero wins outright; an explicit chip click
  // (`selectedHeroId`) should agree with it too, so the hero grid,
  // ribbon, and "Build with AI" default all point at the same hero
  // as the banner and the header above -- not just the banner alone.
  useEffect(() => {
    if (requestedHero) {
      setSelectedHeroId(requestedHero.id);
    }
  }, [requestedHero]);

  const featuredHeroEntity =
    requestedHero ?? (featuredHero ? entitiesById.get(featuredHero.id) ?? null : null);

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

  // -------------------------------------------------------------
  // v4.23.0 -- "Living Universe Experience". All real data: see
  // storyMissionControl.ts's v4.23.0 block for the honest-data
  // contract behind each helper.
  // -------------------------------------------------------------
  const storyLines = useMemo(
    () => resolveLivingWelcomeLines(entities, resumeBook, entitiesById),
    [entities, resumeBook, entitiesById],
  );
  const continueJourney = useMemo(
    () => resolveContinueJourney(resumeBook, entities),
    [resumeBook, entities],
  );
  const universeToday = useMemo(() => resolveUniverseToday(entities), [entities]);
  const newCitizens = useMemo(() => resolveNewCitizens(entities), [entities]);
  const latestIllustration = useMemo(
    () => resolveLatestIllustration(entities),
    [entities],
  );

  // v4.25.0 -- "Universe celebrations", the honest version: a
  // client-side "since your last visit" banner. localStorage
  // remembers the newest published take the author has already seen;
  // when a *different* newest take appears, celebrate it once. First
  // ever visit stores silently (nothing is "new" yet), and the Canon
  // itself is never asked to back an event it can't timestamp.
  const [celebration, setCelebration] = useState<string | null>(null);

  useEffect(() => {
    if (!latestIllustration) return;
    let lastSeen: string | null = null;
    try {
      lastSeen = window.localStorage.getItem(LAST_SEEN_ILLUSTRATION_KEY);
    } catch {
      return;
    }
    if (lastSeen && lastSeen !== latestIllustration.takeId) {
      // v4.33.0 -- the celebration speaks with the character's own
      // governed signature_phrase when the newest take resolves to a
      // hero with authored presence. Deterministic, never invented.
      const arrival = resolveIllustrationArrival(entities);
      const heroEntity = arrival?.characterName
        ? entities.find(
            (e) => e.type === "Character" && e.name === arrival.characterName,
          ) ?? null
        : null;
      const phrase = heroEntity
        ? resolveCharacterPresence(heroEntity)?.signaturePhrase
        : null;
      setCelebration(
        phrase
          ? `${heroEntity!.name}: “${phrase}” -- new since your last visit: “${latestIllustration.name}”`
          : `New since your last visit: “${latestIllustration.name}”`,
      );
    }
    try {
      window.localStorage.setItem(
        LAST_SEEN_ILLUSTRATION_KEY,
        latestIllustration.takeId,
      );
    } catch {
      // Storage unavailable -- skip the celebration silently.
    }
  }, [latestIllustration]);
  const featuredSignatureLine = featuredHeroEntity
    ? resolveCharacterPresence(featuredHeroEntity)?.greeting ||
      resolveHeroSignatureLine(featuredHeroEntity)
    : "";

  const inspirationRef = useRef<HTMLDivElement | null>(null);
  const [inspireIndex, setInspireIndex] = useState(0);

  function handleInspireMe() {
    const prompt =
      VISUAL_INSPIRATION_PROMPTS[inspireIndex % VISUAL_INSPIRATION_PROMPTS.length];
    setIdea(prompt.text);
    setInspireIndex((index) => index + 1);
  }

  function heroEntityByName(name: string | null): CanonEntity | null {
    if (!name) return null;
    return (
      entities.find(
        (entity) => entity.type === "Character" && entity.name === name,
      ) ?? null
    );
  }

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
      <div className="story-mission-control-main">
      <div className="story-mission-control-header story-mission-control-observatory">
        <div className="story-mission-control-stars" aria-hidden="true">
          {Array.from({ length: 9 }, (_, i) => (
            <span key={i} className={`story-mission-control-star story-mission-control-star-${i}`} />
          ))}
          <svg
            className="story-mission-control-constellations"
            viewBox="0 0 100 100"
            preserveAspectRatio="none"
          >
            <polyline points="46,14 66,26 82,18 90,54" />
            <polyline points="40,82 55,64 74,72" />
          </svg>
        </div>
        <p className="story-mission-control-eyebrow">{welcome.eyebrow}</p>
        <h2>{welcome.headline}</h2>
        <p className="story-mission-control-subline">{welcome.subline}</p>
        {storyLines.length > 0 && (
          <div className="story-mission-control-storylines">
            {storyLines.map((line) => (
              <p key={line}>{line}</p>
            ))}
          </div>
        )}
      </div>

      {celebration && (
        <div className="story-mission-control-celebration" role="status">
          <span aria-hidden="true">✨</span>
          <span>{celebration}</span>
          <button
            type="button"
            aria-label="Dismiss"
            onClick={() => setCelebration(null)}
          >
            ✕
          </button>
        </div>
      )}

      {featuredHeroEntity && (
        <section
          className="story-mission-control-cinematic"
          style={{ "--hero-accent": getEntityAccent(featuredHeroEntity) } as CSSProperties}
        >
          <button
            type="button"
            className="story-mission-control-cinematic-portrait"
            title={`Choose ${featuredHeroEntity.name} for your next story`}
            onClick={() => setSelectedHeroId(featuredHeroEntity.id)}
          >
            {resolveHeroPortrait(featuredHeroEntity.id).imageUrl ? (
              <img
                src={resolveHeroPortrait(featuredHeroEntity.id).imageUrl ?? ""}
                alt=""
              />
            ) : (
              <GeometricAvatar size={76} accent={getEntityAccent(featuredHeroEntity)} />
            )}
          </button>
          <div className="story-mission-control-cinematic-copy">
            <span className="story-mission-control-cinematic-kicker">
              {requestedHero ? "Continuing With" : "Featured Hero"}
            </span>
            <h3>{featuredHeroEntity.name}</h3>
            <p className="story-mission-control-cinematic-role">
              {resolveHeroTagline(featuredHeroEntity)}
            </p>
            {featuredSignatureLine && (
              <blockquote className="story-mission-control-cinematic-quote">
                “{featuredSignatureLine}”
              </blockquote>
            )}
          </div>
          <Button
            variant="secondary"
            onClick={() => onIntent({ type: "new-with-ai", heroId: featuredHeroEntity.id })}
          >
            Write their story →
          </Button>
        </section>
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

          <div className="story-mission-control-idea-tools">
            <button
              type="button"
              className="story-mission-control-idea-tool"
              title="Fill the box with a curated story idea"
              onClick={handleInspireMe}
            >
              ✨ Inspire Me
            </button>
            <button
              type="button"
              className="story-mission-control-idea-tool"
              onClick={() =>
                inspirationRef.current?.scrollIntoView({ behavior: "smooth", block: "center" })
              }
            >
              📖 Browse Ideas
            </button>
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
              {continueJourney && continueJourney.chaptersWritten > 0
                ? `Open Chapter ${continueJourney.chaptersWritten} →`
                : "Continue Journey →"}
            </Button>
          }
        >
          <div className="story-mission-control-continue-body story-mission-control-continue-book">
            <span className="story-mission-control-continue-spine" aria-hidden="true">
              📖
            </span>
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
              {continueJourney && (
                <div className="story-mission-control-journey">
                  <p className="story-mission-control-journey-chapters">
                    Chapter {continueJourney.chaptersWritten} of {continueJourney.chaptersTotal}{" "}
                    written
                  </p>
                  {continueJourney.excerpt && (
                    <p className="story-mission-control-journey-excerpt">
                      “{continueJourney.excerpt}”
                    </p>
                  )}
                  {continueJourney.readMinutes > 0 && (
                    <p
                      className="story-mission-control-journey-minutes"
                      title="Derived from the real word count at 150 words per minute"
                    >
                      ~{continueJourney.readMinutes} min of story so far
                    </p>
                  )}
                </div>
              )}
            </div>
          </div>
        </Card>
      )}

      <div className="story-mission-control-inspiration" ref={inspirationRef}>
        <p className="story-mission-control-section-label">The Observatory Suggests</p>
        <div className="story-mission-control-inspiration-track">
          {VISUAL_INSPIRATION_PROMPTS.map((prompt) => {
            const promptHero = heroEntityByName(prompt.heroName);
            const portraitUrl = promptHero
              ? resolveHeroPortrait(promptHero.id).imageUrl
              : null;
            /* v4.36.0 -- "Intent-Correct Discovery Links". CTA
               wording must match destination semantics: the story
               seed is explicitly "Use this idea" (Story Architect);
               the lesson label ("Learn Vectors") opens the real
               Canon Concept in Explorer. When no Concept exists,
               the label stays plain text -- never a dead or
               mislabeled button. */
            const lessonConcept = resolveLessonConcept(
              prompt,
              entities,
            );
            return (
              <div
                key={prompt.text}
                className="story-mission-control-inspiration-card"
              >
                <button
                  type="button"
                  className="story-mission-control-inspiration-seed"
                  onClick={() => handlePromptFromCarousel(prompt.text)}
                >
                  <span className="story-mission-control-inspiration-thumb">
                    {portraitUrl ? (
                      <img src={portraitUrl} alt="" />
                    ) : (
                      <GeometricAvatar
                        size={44}
                        accent={promptHero ? getEntityAccent(promptHero) : "#8b93a7"}
                      />
                    )}
                  </span>
                  <span className="story-mission-control-inspiration-copy">
                    <span className="story-mission-control-inspiration-text">{prompt.text}</span>
                    <span className="story-mission-control-inspiration-use">Use this idea →</span>
                  </span>
                </button>
                {lessonConcept ? (
                  <button
                    type="button"
                    className="story-mission-control-inspiration-lesson-link"
                    title={`Open the ${lessonConcept.name} concept in Universe Explorer`}
                    onClick={() => {
                      selectEntity(lessonConcept.id);
                      setActiveSection("explorer");
                    }}
                  >
                    {prompt.lesson} →
                  </button>
                ) : (
                  <span className="story-mission-control-inspiration-lesson">{prompt.lesson}</span>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {newCitizens.length > 0 && (
        <div className="story-mission-control-recent">
          <p className="story-mission-control-section-label">New Citizens of Numeria</p>
          <div className="story-mission-control-citizen-row">
            {newCitizens.map((citizen) => {
              const entity = entitiesById.get(citizen.id);
              if (!entity) return null;
              const portrait = resolveHeroPortrait(citizen.id);
              return (
                <button
                  key={citizen.id}
                  type="button"
                  className="story-mission-control-citizen-card"
                  title={`Write a story with ${citizen.name}`}
                  onClick={() => onIntent({ type: "new-with-ai", heroId: citizen.id })}
                >
                  <span className="story-mission-control-recent-avatar">
                    {portrait.imageUrl ? (
                      <img src={portrait.imageUrl} alt="" />
                    ) : (
                      <GeometricAvatar size={44} accent={getEntityAccent(entity)} />
                    )}
                  </span>
                  <span className="story-mission-control-citizen-copy">
                    <span className="story-mission-control-recent-name">{citizen.name}</span>
                    {citizen.statusLines.map((line) => (
                      <span key={line} className="story-mission-control-citizen-status">
                        {line}
                      </span>
                    ))}
                  </span>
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
          🔭 Explore the Story Galaxy
        </button>
      </div>

      {/* v4.30.0 -- "Continue Creating": every book with real work
          remaining (Workflow Engine stage per book), not just the one
          persisted resume card -- the direct fix for "the Vector
          story disappeared" (it was a published CANON book no card
          happened to feature). Complete books are the Library's job;
          here only unfinished work appears, plus the door to the
          full Draft Manager. */}
      {continueCreating.length > 0 && (
        <div className="story-mission-control-drafts">
          <p className="story-mission-control-drafts-label">Continue Creating</p>
          <ul className="story-mission-control-drafts-list">
            {continueCreating
              .filter(
                (item, index, all) =>
                  all.findIndex((other) => other.entity.id === item.entity.id) === index,
              )
              .map((item) => {
                const paths = duplicateBookIds.get(item.entity.id);
                if (paths) {
                  return (
                    <DuplicateIdTile
                      key={`duplicate-${item.entity.id}`}
                      as="li"
                      className="story-mission-control-draft-row"
                      id={item.entity.id}
                      title={item.title}
                      paths={paths}
                    />
                  );
                }
                return (
              <li key={item.entity.id} className="story-mission-control-draft-row">
                <div>
                  <p className="story-mission-control-draft-title">{item.title}</p>
                  {item.entity.type === "Book" && (
                    <BookIdentityMeta
                      id={item.entity.id}
                      similarBookIds={similarBookIds.get(item.entity.id)}
                    />
                  )}
                  <p className="story-mission-control-draft-meta">
                    {item.stageLabel}
                    {item.subtitle ? ` · ${item.subtitle}` : ""}
                  </p>
                </div>
                <Button
                  variant="secondary"
                  onClick={() => {
                    if (item.deepLink.section === "stories") {
                      onIntent({
                        type: "continue-writing",
                        bookId: item.entity.id,
                      });
                    } else {
                      if (item.deepLink.entityId) {
                        selectEntity(item.deepLink.entityId);
                      }
                      setActiveSection(item.deepLink.section);
                    }
                  }}
                >
                  Continue →
                </Button>
              </li>
                );
              })}
          </ul>
          <button
            type="button"
            className="story-mission-control-browse-link"
            onClick={() => setActiveSection("drafts")}
          >
            📝 Show All Drafts
          </button>
        </div>
      )}
      </div>

      <aside className="story-mission-control-rail">
        <Card padding="small" title="Universe Today" className="story-mission-control-universe">
          <dl className="story-mission-control-universe-grid">
            {(
              [
                ["Heroes", universeToday.heroes],
                ["Books", universeToday.books],
                ["Chapters", universeToday.chapters],
                ["Illustrations", universeToday.illustrationsPublished],
                ["Voice takes", universeToday.voiceTakes],
                ["Animations", universeToday.animations],
              ] as const
            ).map(([label, value]) => (
              <div key={label} className="story-mission-control-universe-stat">
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
          {universeToday.illustrationsThisWeek > 0 && (
            <p className="story-mission-control-universe-week">
              ✨ {universeToday.illustrationsThisWeek} illustration
              {universeToday.illustrationsThisWeek === 1 ? "" : "s"} generated this week
            </p>
          )}
        </Card>

        {latestIllustration && (
          <Card
            padding="small"
            title="Fresh from the Art Department"
            className="story-mission-control-latest"
          >
            <img
              src={mediaUrl("artwork-take", latestIllustration.takeId)}
              alt={latestIllustration.name}
            />
            <p>{latestIllustration.name}</p>
          </Card>
        )}
      </aside>
    </div>
  );
}
