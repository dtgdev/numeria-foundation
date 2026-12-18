import {
  useEffect,
  useMemo,
  useState,
} from "react";
import type { CSSProperties } from "react";

import type { CanonEntity, CanonRelationship } from "../../api";
import { getRelationships } from "../../api";

import { Numeria } from "../../engine";

import type {
  NumeriaEntity,
  StoryAnalysis,
} from "../../engine";

import {
  Badge,
  Button,
  Card,
  GeometricAvatar,
  Icon,
} from "../../components/ui";

import { useStudio } from "../../hooks";

import { getEntityAccent } from "../../theme/characterAccent";

import {
  EntityLibrary,
  ForgeLayout,
  ForgeToolbar,
  SearchBar,
} from "../../shared";

import DirectorPanel from
  "../../intelligence/DirectorPanel/DirectorPanel";

import StoryArchitectWorkspace from
  "./components/StoryArchitect/StoryArchitectWorkspace";
import LivingBookOpening from
  "../../components/creator/LivingStoryCanvas/components/LivingBookOpening/LivingBookOpening";
import type { StoryBlueprintPublishResult } from "../../api/storyArchitect";

import {
  getBookCharacters,
  getBookLocations,
  getBookScenes,
  mapBeatsToJourney,
  mapScenesToBeats,
  NARRATIVE_BEATS,
  readSceneAtmosphere,
  readStorybookCoverMeta,
  resolveOpeningScene,
  resolveSceneLocationName,
} from "./storyProfile";

import {
  buildChapterOutline,
  friendlyStoryStatus,
  nextChapterNumber,
  resolveResumeIssue,
  resolveResumeTarget,
} from "./livingWorkspaceProfile";
import {
  GALAXY_TITLES,
  learningJourneyForBook,
  relatedBooks,
  resolveBookClassification,
  type UniverseGalaxyKey,
} from "./storyGalaxyProfile";
import {
  conceptDisplayName,
  resolveBookLearningIdentity,
  resolveStoryReadiness,
} from "./storyLearningIdentity";
import GalaxyLibrary from "./components/GalaxyLibrary/GalaxyLibrary";
import SceneDirector from "./components/SceneDirector/SceneDirector";
import ChapterWritingWorkspace from "./components/ChapterWritingWorkspace/ChapterWritingWorkspace";
import { resolveWritingTarget } from "../../workflow/writingTarget";
import {
  consumePendingWrite,
  lastWritingScene,
} from "./writingSession";
import { resolveSceneContext } from "./sceneContext";
import { resolveHeroPortrait } from "./storyGalaxyProfile";
import { resolveLocationProfile } from "../WorldStudio/locationAtlas";
import { resolveCharacterPresence } from "../CharacterStudio/characterProfile";
import StoryMissionControl from "./components/StoryMissionControl/StoryMissionControl";
import type { StoryEntryIntent } from "./storyMissionControl";

import {
  getStorybookReturnHero,
  hasStorybookBeenOpened,
  markStorybookOpened,
} from "./storybookSession";

import StorybookCover from "./components/StorybookCover/StorybookCover";
import BookOutline from "./components/BookOutline/BookOutline";
import CanonSafeBookPanel from "./components/CanonSafeBookPanel/CanonSafeBookPanel";
import ResumeIssueNotice from "./components/CanonSafeBookPanel/ResumeIssueNotice";

import { getDnaForCharacter } from "../../api/characterDna";
import type { CharacterDnaDetail } from "../../api/characterDna";
import {
  readHeroMathematicalSignature,
} from "../CharacterStudio/characterProfile";
import { heroNarrativeFamily, resolveHeroNarrative } from "../../theme/heroNarrative";

import "./StoryStudio.css";
import { useResumeHost } from "../../drafts/useResumeHost";

interface StoryStudioProps {
  onCreateStory?: (bookContext?: CanonEntity) => void;
  onOpenEntity?: (entity: NumeriaEntity) => void;
  /** v4.14.0 -- "Story Mission Control". Same hero-context creation
   * path CharacterStudio's own Hero Command Deck already uses
   * (v3.9.1) -- threaded here too so Mission Control's "Start Blank"
   * with a chosen Hero opens the manuscript editor with that Hero
   * already attached, instead of a hero-less generic Scene. */
  onCreateStoryForHero?: (character: NumeriaEntity) => void;
}

function toNumeriaEntity(entity: CanonEntity): NumeriaEntity {
  return {
    id: entity.id,
    type: entity.type,
    name: entity.name,
    path: "",
    data: {},
  };
}

function readText(
  entity: CanonEntity,
  key: string,
  fallback: string,
): string {
  const value = entity.data[key];

  return typeof value === "string" && value.trim()
    ? value.trim()
    : fallback;
}

export default function StoryStudio({
  onCreateStory,
  onOpenEntity,
  onCreateStoryForHero,
}: StoryStudioProps) {
  const {
    entities,
    neighborData,
    neighborsLoading,
    neighborsError,
    refreshNeighbors,
    selectedEntity,
    ambiguousSelection,
    selectedId,
    selectEntity,
    setActiveSection,
    activeBookId,
    setActiveBookId,
    refreshStudio,
  } = useStudio();

  const [query, setQuery] = useState("");
  // v4.7.1 -- "Galaxy Selection Integrity", Task 1. Which Galaxy (if
  // any) GalaxyLibrary currently has open, so the canvas fallback can
  // render Galaxy-aware content instead of a generic message.
  const [activeGalaxyKey, setActiveGalaxyKey] =
    useState<UniverseGalaxyKey | null>(null);

  // v4.3.0 -- "Mathematical Story Grounding" (Task 3, real plumbing
  // fix). When "+ Forge Story" is clicked while a real Book is
  // selected/expanded (`isBook`), pass that Book through so Story
  // Forge can auto-resolve its hero/symbol instead of opening with
  // zero surrounding Canon context.
  const handleForgeStory = () => {
    onCreateStory?.(isBook && selectedStory ? selectedStory : undefined);
  };

  // v4.8.0 -- "AI Story Architect". Authors begin here instead of a
  // blank manuscript (acceptance criterion 1): a full-workspace
  // takeover (mirrors LivingStoryCanvas's own stage-based full-screen
  // pattern below) that walks Vision -> grounded Blueprint -> Scene
  // Outline -> "Approve Blueprint & Create Story" before a single
  // Scene entity exists. "+ Forge Story" (the existing direct Scene
  // creator) stays as a secondary escape hatch, unchanged.
  const [architectOpen, setArchitectOpen] = useState(false);
  const [architectCinematic, setArchitectCinematic] = useState<{
    hero: CanonEntity | null;
    title: string;
    firstSceneId: string | null;
  } | null>(null);

  // v4.14.0 -- "Story Mission Control" (Task 4/9/10). Three-state
  // sentinels, deliberately `string | null | undefined` rather than
  // just `string | null`: `undefined` means "the Architect was opened
  // the old way (the toolbar's own '+ AI Story Architect' button), use
  // the existing inferred-from-selection logic below" -- `null` or a
  // real id means "Mission Control opened this session explicitly,
  // use this value verbatim, no fallback inference at all". A plain
  // `?? fallback` here would silently reintroduce the exact stale-
  // selection leakage this whole feature exists to fix (a Mission
  // Control "Build with AI" with no hero chosen must open hero-less,
  // not fall back to whatever Book happened to be selected before).
  const [pendingArchitectHeroId, setPendingArchitectHeroId] = useState<
    string | null | undefined
  >(undefined);
  const [pendingArchitectBrief, setPendingArchitectBrief] = useState<
    string | null | undefined
  >(undefined);

  function handleOpenStoryArchitect() {
    setPendingArchitectHeroId(undefined);
    setPendingArchitectBrief(undefined);
    setArchitectOpen(true);
  }

  // Studio Draft Lane: Home "Resume" opens the screen that owns the draft.
  useResumeHost(["story-blueprint", "scene-context"], (request) => {
    setMissionControlDismissed(true);
    if (request.kind === "story-blueprint") {
      handleOpenStoryArchitect();
    } else if (request.scope.startsWith("scene-context:") && request.targetId) {
      setWritingSceneId(request.targetId);
    } else if (request.targetId) {
      selectEntity(request.targetId); // the Story Director shows the saved proposal
    }
  });

  // v4.14.0 -- "Story Mission Control" (Task 1). No auto-restore: this
  // starts `false` on every mount of this Studio (its own local state,
  // which -- per StudioRouter's switch-based rendering -- fully resets
  // every time an author navigates away from Stories and back), so the
  // neutral "What would you like to do today?" landing is what an
  // author sees every single time, never whatever Book/Scene happened
  // to be selected in a previous visit.
  const [missionControlDismissed, setMissionControlDismissed] = useState(false);

  // v4.38.0 -- "Contextual Writing Workflow". When set, the Chapter
  // Writing Workspace is the whole Studio surface: the creator is
  // writing an existing chapter, with planning long finished.
  const [writingSceneId, setWritingSceneId] = useState<string | null>(
    null,
  );

  // Consume a cross-studio "go write this" handoff (Book Studio,
  // My Drafts, Continue Journey). One-shot per navigation; resolved
  // through the deterministic writing ladder once entities exist.
  const [pendingWrite, setPendingWrite] = useState(() =>
    consumePendingWrite(),
  );

  useEffect(() => {
    if (!pendingWrite || entities.length === 0) return;
    const book = entities.find(
      (entity) => entity.id === pendingWrite.bookId,
    );
    setPendingWrite(null);
    if (!book) return;
    setMissionControlDismissed(true);
    selectEntity(book.id);
    const target = resolveWritingTarget(book, entities, {
      requestedSceneId: pendingWrite.sceneId,
      persistedSceneId: lastWritingScene(),
    });
    if (target.sceneId) {
      setWritingSceneId(target.sceneId);
    }
    // mode "revise-structure": land on the Book page (its structure
    // is the problem to solve) -- never silently open Story Vision.
  }, [pendingWrite, entities, selectEntity]);

  // v4.14.0 -- "Story Mission Control" (Task 4/5/6/7). The single
  // dispatcher every Mission Control action funnels through --
  // translates the neutral `StoryEntryIntent` into this Studio's own
  // existing selection/creation primitives, and is the only place
  // that ever sets `missionControlDismissed` true (so the landing page
  // never reappears mid-session once an author has actually chosen
  // what to do).
  function handleMissionControlIntent(intent: StoryEntryIntent) {
    switch (intent.type) {
      case "continue-writing": {
        // v4.38.0 -- continuation begins with context: resolve the
        // exact chapter through the deterministic writing ladder and
        // open the Chapter Writing Workspace directly. Never Story
        // Vision -- that belongs exclusively to new-story creation.
        selectEntity(intent.bookId);
        setMissionControlDismissed(true);
        const book = entitiesById.get(intent.bookId);
        if (book) {
          const target = resolveWritingTarget(book, entities, {
            requestedSceneId: intent.sceneId ?? null,
            persistedSceneId: lastWritingScene(),
          });
          if (target.sceneId) {
            setWritingSceneId(target.sceneId);
          }
        }
        break;
      }
      case "continue-draft": {
        selectEntity(intent.draftId);
        setMissionControlDismissed(true);
        break;
      }
      case "new-with-ai": {
        setPendingArchitectHeroId(intent.heroId ?? null);
        setPendingArchitectBrief(intent.prompt ?? null);
        setMissionControlDismissed(true);
        setArchitectOpen(true);
        break;
      }
      case "new-blank": {
        setMissionControlDismissed(true);
        const heroEntity = intent.heroId ? entitiesById.get(intent.heroId) : undefined;
        if (heroEntity && onCreateStoryForHero) {
          onCreateStoryForHero(toNumeriaEntity(heroEntity));
        } else {
          onCreateStory?.();
        }
        break;
      }
      case "browse-library": {
        setMissionControlDismissed(true);
        break;
      }
      default:
        break;
    }
  }

  async function handleBlueprintPublished(
    result: StoryBlueprintPublishResult,
    heroEntity: CanonEntity | null,
    title: string,
  ) {
    setArchitectOpen(false);

    // Task 11 -- "Automatic Canon Integration" just wrote a real
    // Book, LearningObjective, N Scenes, and N PART_OF_BOOK
    // relationships to disk. Refresh the shared entity graph before
    // navigating anywhere, exactly like every other creator flow's
    // `onChanged`/publish handler already does (see
    // CharacterStudio.tsx's `refreshStudio()` call sites).
    await refreshStudio(result.book_id);

    try {
      const refreshedStories = await Numeria.story.list();
      setStories(refreshedStories);
    } catch {
      // Non-fatal -- refreshStudio() above already made the new Book
      // and Scenes real; the local Story Forge library list will
      // simply catch up on the next natural reload.
    }

    setArchitectCinematic({
      hero: heroEntity,
      title,
      firstSceneId: result.scene_ids[0] ?? null,
    });
  }

  function handleArchitectCinematicComplete() {
    const firstSceneId = architectCinematic?.firstSceneId ?? null;
    setArchitectCinematic(null);

    if (firstSceneId) {
      handleOpenChapter(firstSceneId);
    }
  }

  // v4.5.0 (Tasks 6/13/16, "Continue Writing" / "Story Resume").
  // `activeBookId` is already persisted to localStorage (v1.13.0) --
  // this just resolves it to a real, still-existing Book, an honest
  // `null` when there's nothing to resume.
  const [resumeDismissed, setResumeDismissed] = useState(false);

  const resumeTarget = useMemo(
    () => resolveResumeTarget(entities, activeBookId),
    [entities, activeBookId],
  );

  // Canon-Safe Story Workspace (plan rev 4, Phase 5): a stored ID that
  // no longer resolves (or resolves to more than one record) gets an
  // explicit error with Retry -- never a silent drop or title fallback.
  const resumeIssue = useMemo(
    () => resolveResumeIssue(entities, activeBookId),
    [entities, activeBookId],
  );
  const resumeIssueNotice = resumeIssue ? (
    <ResumeIssueNotice
      issue={resumeIssue}
      onRetry={() => void refreshStudio()}
      onForget={() => setActiveBookId(null)}
    />
  ) : null;

  const [analysis, setAnalysis] =
    useState<StoryAnalysis | null>(null);

  const [
    analysisLoading,
    setAnalysisLoading,
  ] = useState(false);

  const [
    analysisError,
    setAnalysisError,
  ] = useState("");

  const [stories, setStories] =
    useState<CanonEntity[]>([]);

  const [
    storiesLoading,
    setStoriesLoading,
  ] = useState(true);

  const [
    storiesError,
    setStoriesError,
  ] = useState("");

  useEffect(() => {
    let cancelled = false;

    async function loadStories() {
      setStoriesLoading(true);
      setStoriesError("");

      try {
        const result =
          await Numeria.story.list();

        if (!cancelled) {
          setStories(result);
        }
      } catch (caughtError) {
        if (!cancelled) {
          setStoriesError(
            caughtError instanceof Error
              ? caughtError.message
              : "Failed to load Story Forge content.",
          );
        }
      } finally {
        if (!cancelled) {
          setStoriesLoading(false);
        }
      }
    }

    void loadStories();

    return () => {
      cancelled = true;
    };
  }, []);

  // v4.7.2 -- "Story Learning Identity" (Task 3, "Chapter Learning
  // Arc"). Every real `INTRODUCES_CONCEPT` relationship in the whole
  // Canon (29 today, across 18 real Scenes) -- small enough to fetch
  // once, globally, rather than per-Book. Each carries a real,
  // hand-authored `description` this Book Outline reads directly
  // (see `resolveChapterMathPurpose()`), never a fabricated summary.
  const [introducesConceptRelationships, setIntroducesConceptRelationships] =
    useState<CanonRelationship[]>([]);

  useEffect(() => {
    let cancelled = false;

    getRelationships("INTRODUCES_CONCEPT")
      .then((result) => {
        if (!cancelled) {
          setIntroducesConceptRelationships(result);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setIntroducesConceptRelationships([]);
        }
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const filteredStories = useMemo(() => {
    const normalized =
      query.trim().toLowerCase();

    if (!normalized) {
      return stories;
    }

    return stories.filter(
      (story) =>
        story.name
          .toLowerCase()
          .includes(normalized) ||
        story.id
          .toLowerCase()
          .includes(normalized),
    );
  }, [query, stories]);

  // Canon-Safe Story Workspace (D2): an ambiguous selected ID resolves
  // to nothing here either -- never to the first matching library entry.
  const selectedStory = ambiguousSelection
    ? null
    : selectedEntity &&
    (
      selectedEntity.type === "Book" ||
      selectedEntity.type === "Story" ||
      selectedEntity.type === "Scene"
    )
      ? selectedEntity
      : // Canon-Safe Story Workspace (spec §2.1): never open the first
        // library entry by default -- with nothing selected the canvas
        // asks the creator to choose.
        filteredStories.find(
          (story) =>
            story.id === selectedId,
        ) ?? null;

  const isBook = selectedStory?.type === "Book";
  const isScene = selectedStory?.type === "Scene";

  // Canon-Safe Story Workspace (plan rev 4, Phase 5 / D2): a Book whose
  // Canon ID is declared by more than one file is never opened -- the
  // canvas shows the duplicate-ID integrity state instead of whichever
  // record happened to be found first.
  // The shared StudioContext never resolves a duplicated ID, so the
  // canvas only needs to know that the selection is ambiguous; the
  // app-wide AmbiguousSelectionNotice lists every declaring path.
  const selectedIsAmbiguous = Boolean(ambiguousSelection);

  // v4.35.0 -- "Scene Context & Assisted Story Direction": resolve
  // the selected Scene's real Canon connections (participants,
  // governed location + Living Place identity, sibling scenes) so no
  // "will appear here" placeholder survives where the Canon already
  // knows the answer.
  const sceneContext = useMemo(
    () =>
      isScene && selectedStory
        ? resolveSceneContext(selectedStory, entities)
        : null,
    [isScene, selectedStory, entities],
  );

  useEffect(() => {
    setAnalysis(null);
    setAnalysisError("");
  }, [selectedStory?.id]);

  // v3.9.0 -- "Hero Storybook Entry" (Task 3, "Living Storybook
  // Cover"). Reset per Book, initialized from `hasStorybookBeenOpened()`
  // so a learner who just lived through the Cinematic Book Transition
  // (Task 2) lands directly inside the Story Forge dashboard rather
  // than facing a second, redundant "open the book" click -- but a
  // learner who reaches the same Book any other way (nav rail, Story
  // Library click) still meets the cover first, every session.
  const [coverOpen, setCoverOpen] = useState(false);

  useEffect(() => {
    if (!selectedStory || !isBook) {
      return;
    }
    setCoverOpen(hasStorybookBeenOpened(selectedStory.id));
  }, [selectedStory, isBook]);

  // v3.9.0 (Task 4, "Hero Narration"). Shown once right after the
  // cover opens; replayable via a small control in the dashboard
  // header below.
  const [showGreeting, setShowGreeting] = useState(false);

  function handleOpenCover() {
    if (selectedStory) {
      markStorybookOpened(selectedStory.id);
    }
    setCoverOpen(true);
    setShowGreeting(true);
  }

  async function analyzeSelectedStory() {
    if (!selectedStory) {
      return;
    }

    setAnalysisLoading(true);
    setAnalysisError("");

    try {
      const result =
        await Numeria.director.analyzeStory(
          selectedStory.id,
        );

      setAnalysis(result);
    } catch (caughtError) {
      setAnalysisError(
        caughtError instanceof Error
          ? caughtError.message
          : "Story analysis failed.",
      );
    } finally {
      setAnalysisLoading(false);
    }
  }

  const entitiesById = useMemo(() => {
    const map = new Map<string, CanonEntity>();

    for (const entity of entities) {
      map.set(entity.id, entity);
    }

    return map;
  }, [entities]);

  // v0.63.0 -- "Story Cinematics": a Book's real cast/setting/scene
  // sequence, resolved only when a Book is selected -- the Hero
  // Image, Story Timeline, and Story Atmosphere are all specifically
  // about a book-length adventure, not a lone Scene.
  const bookCharacters = useMemo(
    () =>
      isBook && selectedStory
        ? getBookCharacters(selectedStory, entitiesById)
        : [],
    [isBook, selectedStory, entitiesById],
  );

  // v3.9.0 (Task 3 + Task 5 + Task 8, "Hero-Story Continuity"). A
  // lightweight per-Book `CharacterDna` fetch for the Book's own
  // first `bookCharacters` entry -- the same `getDnaForCharacter()`
  // call and `cancelled`-guard pattern `CharacterStudio.tsx` already
  // uses for its own Hero Command Deck (v3.7.1), reused here so the
  // Storybook Cover's mathematical symbol, the Hero Narration
  // greeting, and the Living Story World atmosphere (Task 5, below)
  // all resolve from the exact same DNA record the hero's own Command
  // Deck reads -- one shared source, not three that could drift.
  const [heroDna, setHeroDna] = useState<CharacterDnaDetail | null>(null);

  const featuredCharacterId = bookCharacters[0]?.id ?? null;

  useEffect(() => {
    if (!featuredCharacterId) {
      setHeroDna(null);
      return;
    }

    let cancelled = false;
    setHeroDna(null);

    getDnaForCharacter(featuredCharacterId)
      .then((detail) => {
        if (!cancelled) {
          setHeroDna(detail);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setHeroDna(null);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [featuredCharacterId]);

  const heroMathematicalSignature = readHeroMathematicalSignature(heroDna);
  const mathematicalDomain = heroMathematicalSignature?.mathematicalDomain || "";
  const heroNarrative = resolveHeroNarrative(mathematicalDomain);


  const bookLocations = useMemo(
    () =>
      isBook && selectedStory
        ? getBookLocations(selectedStory, entitiesById)
        : [],
    [isBook, selectedStory, entitiesById],
  );

  // v4.6.0 -- "Living Story Galaxy Library" (Tasks 12/13, "Recommendation
  // Engine" / "Story Relationships"). Every relationship here is a real,
  // deterministic Canon signal (shared heroes, shared resolved Concepts,
  // series adjacency) -- see storyGalaxyProfile.ts for the full honesty
  // notes, including why "Same Symbol" and a universal "Same Learning
  // Path" are not both always populated.
  const bookRelated = useMemo(
    () =>
      isBook && selectedStory
        ? relatedBooks(selectedStory, stories, entitiesById, entities)
        : null,
    [isBook, selectedStory, stories, entitiesById, entities],
  );

  const learningJourney = useMemo(
    () =>
      isBook && selectedStory
        ? learningJourneyForBook(selectedStory, entities, entitiesById)
        : null,
    [isBook, selectedStory, entities, entitiesById],
  );

  const bookScenes = useMemo(() => {
    if (!isBook || !selectedStory || !neighborData) {
      return [];
    }

    if (neighborData.entity_id !== selectedStory.id) {
      return [];
    }

    return getBookScenes(
      selectedStory.id,
      neighborData.relationships,
      neighborData.neighbors,
    );
  }, [isBook, selectedStory, neighborData]);

  // v4.5.0 -- "Living Story Workspace" (Task 1, "Book Outline"). Built
  // directly from the real, already-authored Scene ordering -- no
  // second numbering scheme, no fabricated future chapters.
  const chapterOutline = useMemo(
    () => buildChapterOutline(bookScenes, introducesConceptRelationships),
    [bookScenes, introducesConceptRelationships],
  );

  const nextChapterOrdinal = useMemo(
    () => nextChapterNumber(chapterOutline),
    [chapterOutline],
  );

  // v4.7.1 -- "Galaxy Selection Integrity", Task 5. Galaxy · Concept
  // classification for the open Book, shared with GalaxyBookCard's
  // own use of the same resolver. Moved below `bookScenes` in v4.7.2
  // so it can pass the Book's real Scenes through to
  // `resolveBookConcepts()`'s own real per-Scene fallback (see
  // storyGrounding.ts) -- the same reason NUM-BOOK-000001 now
  // resolves a real Concept here instead of "Unclassified".
  const bookClassification = useMemo(
    () =>
      isBook && selectedStory
        ? resolveBookClassification(selectedStory, entitiesById, entities, bookScenes)
        : null,
    [isBook, selectedStory, entitiesById, entities, bookScenes],
  );

  // v4.7.2 -- "Story Learning Identity" (Tasks 1/2). The one real
  // resolved object the new Learning Identity Card, the readiness
  // checklist, and (via `resolveBookConcepts()`'s shared fallback)
  // the Story Grounding Card / Co-Pilot modules all agree with.
  const bookLearningIdentity = useMemo(
    () =>
      isBook && selectedStory
        ? resolveBookLearningIdentity(selectedStory, entities, bookScenes)
        : null,
    [isBook, selectedStory, entities, bookScenes],
  );

  // v4.7.2 -- "Story Learning Identity" (Task 1, "Symbol"). A second,
  // independent DNA fetch -- deliberately not reusing `heroDna`
  // above, which is always the Book's *primary/first* hero (for the
  // Hero Image / Narration / Atmosphere) and may not be the same
  // Character who actually guards the Primary Concept (confirmed for
  // NUM-BOOK-000001 itself: primary hero Derivative, but Primary
  // Concept "Delta" is guarded by the Delta character). Reuses the
  // same `getDnaForCharacter()` + cancelled-guard pattern as the
  // `heroDna` effect above. `null` (never a fabricated symbol) when
  // the Primary Concept has no real `guardian`, or that guardian has
  // no real `CharacterDna` record yet (true for most Characters
  // today -- only 9 of 19+ have one).
  const conceptGuardianId = bookLearningIdentity?.primaryConcept?.guardian?.id ?? null;

  const [conceptGuardianDna, setConceptGuardianDna] =
    useState<CharacterDnaDetail | null>(null);

  useEffect(() => {
    if (!conceptGuardianId) {
      setConceptGuardianDna(null);
      return;
    }

    let cancelled = false;
    setConceptGuardianDna(null);

    getDnaForCharacter(conceptGuardianId)
      .then((detail) => {
        if (!cancelled) {
          setConceptGuardianDna(detail);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setConceptGuardianDna(null);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [conceptGuardianId]);

  const conceptSymbols = useMemo(() => {
    const signature = readHeroMathematicalSignature(conceptGuardianDna);
    if (!signature) {
      return [];
    }
    const all = [signature.mathematicalSymbol, ...signature.symbols].filter(
      (symbol): symbol is string => Boolean(symbol && symbol.trim()),
    );
    return Array.from(new Set(all));
  }, [conceptGuardianDna]);

  // v4.7.2 -- "Story Learning Identity" (Task 4, "Story Readiness").
  const storyReadiness = useMemo(() => {
    if (!isBook || !selectedStory || !bookLearningIdentity) {
      return [];
    }
    return resolveStoryReadiness({
      hasGalaxy: Boolean(bookClassification),
      hasPrimaryHero: bookCharacters.length > 0,
      hasReaderAge: Boolean(bookLearningIdentity.readerLevel),
      identity: bookLearningIdentity,
      hasChapters: chapterOutline.length > 0,
      chaptersComplete:
        chapterOutline.length > 0 &&
        chapterOutline.every((chapter) => Boolean(chapter.mathPurpose)),
    });
  }, [isBook, selectedStory, bookLearningIdentity, bookClassification, bookCharacters, chapterOutline]);

  function handleOpenChapter(sceneId: string) {
    const scene = entitiesById.get(sceneId);
    if (onOpenEntity && scene) {
      onOpenEntity(toNumeriaEntity(scene));
    } else {
      selectEntity(sceneId);
    }
  }

  function handleWriteNextChapter() {
    onCreateStory?.(isBook && selectedStory ? selectedStory : undefined);
  }

  // v4.5.0 (Task 16, "Intelligent Navigation"). Keeps the globally
  // persisted `activeBookId` (already refresh-safe since v1.13.0) in
  // sync with whichever Book the writer is actually looking at here,
  // not just the ones set from the Dashboard/Navigator/Scene Planning
  // Studio -- so "Continue Writing" from anywhere else in the app
  // resumes the right Book.
  useEffect(() => {
    // Never persist an ambiguous ID as the resume target.
    if (isBook && selectedStory && !selectedIsAmbiguous) {
      setActiveBookId(selectedStory.id);
    }
  }, [isBook, selectedStory, selectedIsAmbiguous, setActiveBookId]);

  const openingScene = useMemo(
    () => resolveOpeningScene(bookScenes),
    [bookScenes],
  );

  const beatMap = useMemo(
    () => mapScenesToBeats(bookScenes),
    [bookScenes],
  );

  // v3.9.0 -- "Hero Storybook Entry" (Task 6, "Story Progress as a
  // Journey"). See `mapBeatsToJourney()` for why this is a different
  // lens on the same real `beatMap` data, not a second parallel
  // system.
  const journeyStages = useMemo(
    () => (isBook ? mapBeatsToJourney(beatMap, coverOpen) : []),
    [isBook, beatMap, coverOpen],
  );

  const coverMeta = useMemo(
    () =>
      isBook && selectedStory
        ? readStorybookCoverMeta(selectedStory)
        : { ageGroupLabel: "", readingTimeLabel: "", learningThemeLabel: "" },
    [isBook, selectedStory],
  );

  // v3.9.0 -- "Hero Storybook Entry" (Task 7, "Smooth Return"). Which
  // hero (if any) invited the learner into this specific Book this
  // session -- see `storybookSession.ts`. `null` when the learner
  // reached this Book any other way (nav rail, Story Library click),
  // in which case there's nothing honest to "return" to and the
  // action simply doesn't render.
  const returnHeroId =
    isBook && selectedStory ? getStorybookReturnHero(selectedStory.id) : null;

  // v3.9.1 -- "Direct Story Forge Entry" (Task 4). The PRD asks for
  // the literal hero name in the button ("Back to Detective
  // Derivative"), not the generic v3.9.0 copy -- falls back to that
  // generic copy only if the id somehow doesn't resolve to a loaded
  // entity (stale/cross-session id), which should never happen in
  // practice but keeps the button honest either way.
  const returnHeroName = returnHeroId
    ? entitiesById.get(returnHeroId)?.name
    : undefined;

  function handleReturnToHero() {
    if (!returnHeroId) {
      return;
    }
    selectEntity(returnHeroId);
    setActiveSection("characters");
  }

  const atmosphereFamily = isBook ? heroNarrativeFamily(mathematicalDomain) : "default";
  const featuredAccent = bookCharacters[0]
    ? getEntityAccent(bookCharacters[0])
    : undefined;
  const accentStyle = featuredAccent
    ? ({ "--character-accent": featuredAccent } as CSSProperties)
    : undefined;

  const openingAtmosphere = useMemo(
    () =>
      openingScene
        ? readSceneAtmosphere(openingScene.scene)
        : null,
    [openingScene],
  );

  const openingLocationName = useMemo(
    () =>
      openingScene
        ? resolveSceneLocationName(
            openingScene.scene,
            entitiesById,
          )
        : "",
    [openingScene, entitiesById],
  );

  // v4.5.0 (Tasks 4/5, "Living Book Library" -- partial). Real hero
  // counts are cheap here (`primary_characters` is an embedded list,
  // no relationship fetch needed per book). Chapter/Scene counts are
  // deliberately NOT added to this list -- those live on the real
  // `PART_OF_BOOK` graph edge, only resolved for whichever Book is
  // currently selected (`neighborData`), not for every book in this
  // list at once. See the release doc's "Declined, with reasons".
  const libraryItems = filteredStories.map((story) => {
    const summary = readText(
      story,
      "summary",
      "A story from the living Numeria canon.",
    );
    const heroCount =
      story.type === "Book"
        ? getBookCharacters(story, entitiesById).length
        : 0;

    return {
      id: story.id,
      name: story.name,
      type: story.type,
      description:
        heroCount > 0
          ? `${summary} · ${heroCount} ${heroCount === 1 ? "Hero" : "Heroes"}`
          : summary,
    };
  });

  // v4.6.0 -- "Living Story Galaxy Library" (Task 1, acceptance
  // criterion 1: "Stories are no longer presented as a flat list").
  // The Galaxy Explorer is the default view; typing in the toolbar's
  // search box falls back to the familiar flat, filtered list so
  // existing search behavior is fully preserved (searching genuinely
  // wants a flat ranked list of matches, not a hierarchy to drill
  // through).
  const searchResultsLibrary = (
    <EntityLibrary
      eyebrow="STORY FORGE"
      title="Search Results"
      description={`Stories matching "${query}".`}
      entities={libraryItems}
      selectedId={
        selectedStory?.id ?? null
      }
      actionLabel="+ Forge Story"
      emptyTitle={
        storiesLoading
          ? "Loading stories..."
          : storiesError
            ? "Story Forge could not load"
            : "No stories match"
      }
      emptyDescription={
        storiesError ||
        "Try a different search, or clear it to browse the Galaxy Library."
      }
      renderIcon={(item) => (item.type === "Book" ? "📖" : "🎬")}
      onSelect={selectEntity}
      onAction={handleForgeStory}
    />
  );

  const galaxyLibrary = (
    <GalaxyLibrary
      // The Galaxy Library is a Book browser. `Numeria.story.list()`
      // also returns Scenes, which belong in the writing workspace but
      // must never appear as Featured Adventure candidates or book tiles.
      books={stories.filter((story) => story.type === "Book")}
      entitiesById={entitiesById}
      allEntities={entities}
      selectedId={selectedStory?.id ?? null}
      onSelect={selectEntity}
      actionLabel="+ Forge Story"
      onAction={handleForgeStory}
      onActiveGalaxyChange={setActiveGalaxyKey}
    />
  );

  const library = query.trim() ? searchResultsLibrary : galaxyLibrary;

  // v4.7.1 -- Task 1. Only meaningful while actually browsing the
  // Galaxy Library (not while searching, which shows a different,
  // Galaxy-agnostic panel) -- see the canvas fallback below.
  const effectiveGalaxyKey = query.trim() ? null : activeGalaxyKey;

  const toolbar = (
    <ForgeToolbar
      search={
        <SearchBar
          value={query}
          placeholder="Search stories and scenes..."
          onChange={setQuery}
        />
      }
      actions={
        <>
          {/* v4.5.0 (Task 6, "Continue Writing"). A real quick-jump
           * back to the last Book the writer was authoring in --
           * hidden once that's already what's on screen. */}
          {resumeTarget && (!isBook || selectedStory?.id !== resumeTarget.book.id) && (
            <Button
              variant="secondary"
              onClick={() => {
                selectEntity(resumeTarget.book.id);
                setResumeDismissed(true);
                // v4.38.0 -- "Continue Writing" means writing: open
                // the exact chapter, not the Book overview.
                const target = resolveWritingTarget(
                  resumeTarget.book,
                  entities,
                  { persistedSceneId: lastWritingScene() },
                );
                if (target.sceneId) {
                  setWritingSceneId(target.sceneId);
                }
              }}
            >
              Continue Writing: {resumeTarget.book.name}
            </Button>
          )}

          {/* v3.9.0 -- "Hero Storybook Entry" (Task 7, "Smooth
           * Return"). Only appears once inside an opened Book that a
           * Story Invitation actually carried the learner into --
           * see `returnHeroId` above. */}
          {/* v3.9.1 -- widened from `isBook && coverOpen &&
           * returnHeroId` to drop the `coverOpen` gate: v3.9.1's own
           * "Open in Story Forge" / "Create Story" paths deliberately
           * skip the cover (see `markStorybookOpened()` call in
           * `CharacterStudio.tsx`'s `handleQuickTransitionComplete`),
           * so gating on it would hide this button during the one
           * moment it matters most. */}
          {isBook && returnHeroId && (
            <Button variant="secondary" onClick={handleReturnToHero}>
              ← Back to {returnHeroName || "My Hero"}
            </Button>
          )}

          <Button onClick={handleOpenStoryArchitect}>
            + AI Story Architect
          </Button>

          <Button
            onClick={handleForgeStory}
            disabled={!onCreateStory}
          >
            + Forge Story
          </Button>
        </>
      }
    />
  );

  if (architectCinematic) {
    return (
      <LivingBookOpening
        character={architectCinematic.hero}
        bookTitle={architectCinematic.title || "A New Adventure"}
        direction="opening"
        onComplete={handleArchitectCinematicComplete}
      />
    );
  }

  // v4.38.0 -- an active chapter-writing session is the whole
  // surface. Gated before Mission Control so cross-studio handoffs
  // land directly in the editor.
  if (writingSceneId) {
    const writingScene = entitiesById.get(writingSceneId);
    const writingBookId = writingScene
      ? (writingScene.data.book as { id?: string } | undefined)?.id
      : undefined;
    const writingBook = writingBookId
      ? entitiesById.get(writingBookId)
      : undefined;
    if (writingScene && writingBook) {
      return (
        <ChapterWritingWorkspace
          book={writingBook}
          scene={writingScene}
          entities={entities}
          onNavigateChapter={(sceneId) => setWritingSceneId(sceneId)}
          onReviseStructure={() => {
            // Explicit structural revision -- the ONLY door from
            // writing back into planning.
            setWritingSceneId(null);
            setMissionControlDismissed(true);
            handleOpenStoryArchitect();
          }}
          onClose={() => {
            setWritingSceneId(null);
            setMissionControlDismissed(true);
          }}
          onSaved={() => void refreshStudio(writingSceneId)}
        />
      );
    }
    // Scene reference didn't resolve from Canon -- fall through to
    // the normal Studio surface (never silently to Story Vision).
  }

  if (architectOpen) {
    return (
      <StoryArchitectWorkspace
        entities={entities}
        initialHeroId={
          pendingArchitectHeroId !== undefined
            ? pendingArchitectHeroId
            : isBook && selectedStory
              ? null
              : selectedStory?.id ?? null
        }
        initialBrief={pendingArchitectBrief ?? undefined}
        onClose={() => {
          setArchitectOpen(false);
          setPendingArchitectHeroId(undefined);
          setPendingArchitectBrief(undefined);
        }}
        onPublished={handleBlueprintPublished}
      />
    );
  }

  // v4.14.0 -- "Story Mission Control" (Tasks 1-8). The new neutral,
  // intent-first landing state for this Studio -- "What would you
  // like to do today?" instead of silently reopening whatever
  // Book/Scene happened to be selected last. Deliberately gated after
  // the `architectOpen` check above (an in-progress Architect session
  // always wins) and before the normal `ForgeLayout` return below (so
  // once an author picks an intent, `missionControlDismissed` flips
  // true and this Studio behaves exactly as it always has for the
  // rest of the session).
  if (!missionControlDismissed) {
    return (
      <>
        {resumeIssueNotice}
        <StoryMissionControl
          entities={entities}
          entitiesById={entitiesById}
          resumeBook={resumeTarget?.book ?? null}
          onIntent={handleMissionControlIntent}
        />
      </>
    );
  }

  return (
    <ForgeLayout
      library={library}
      toolbar={toolbar}
      libraryLabel="Story Forge library"
      canvasLabel="Story Forge canvas"
      className={
        isBook
          ? `story-forge-layout story-atmosphere-${atmosphereFamily}`
          : "story-forge-layout"
      }
    >
      {resumeIssueNotice}
      {selectedIsAmbiguous ? (
        <Card
          title="This selection can't be opened"
          description="Its ID is declared by more than one file. See the duplicate-ID notice above; nothing is opened in its place."
        />
      ) : isBook && selectedStory && !coverOpen ? (
        <StorybookCover
          book={selectedStory}
          summary={readText(
            selectedStory,
            "summary",
            "This story is waiting for its next chapter.",
          )}
          bookCharacters={bookCharacters}
          meta={coverMeta}
          mathematicalSymbol={heroMathematicalSignature?.mathematicalSymbol || ""}
          mathematicalDomain={mathematicalDomain}
          onOpen={handleOpenCover}
        />
      ) : selectedStory ? (
        <>
          {!resumeDismissed &&
            resumeTarget &&
            resumeTarget.book.id !== selectedStory.id && (
              <section className="story-forge-greeting" style={accentStyle}>
                <p>
                  Continue where you left off? You were last writing{" "}
                  <strong>{resumeTarget.book.name}</strong>.
                </p>
                <button
                  type="button"
                  className="story-forge-greeting-dismiss"
                  onClick={() => {
                    selectEntity(resumeTarget.book.id);
                    setResumeDismissed(true);
                  }}
                >
                  Continue
                </button>
                <button
                  type="button"
                  className="story-forge-greeting-dismiss"
                  onClick={() => setResumeDismissed(true)}
                >
                  Choose Another Chapter
                </button>
              </section>
            )}

          {showGreeting && (
            <section className="story-forge-greeting" style={accentStyle}>
              <p>{heroNarrative.greeting}</p>
              <button
                type="button"
                className="story-forge-greeting-dismiss"
                onClick={() => setShowGreeting(false)}
              >
                Dismiss
              </button>
            </section>
          )}

          {isBook && !showGreeting && (
            <button
              type="button"
              className="story-forge-replay-greeting"
              onClick={() => setShowGreeting(true)}
            >
              ↻ Replay Greeting
            </button>
          )}

          <section className="story-forge-hero">
            {isBook && bookCharacters.length >= 2 ? (
              <div className="story-forge-hero-meeting">
                {[bookCharacters[0], bookCharacters[1]].map(
                  (character, index) => (
                    <div
                      className="story-forge-hero-meeting-character"
                      key={character.id}
                    >
                      <button
                        type="button"
                        className="story-forge-hero-meeting-avatar-button"
                        onClick={() =>
                          onOpenEntity
                            ? onOpenEntity(toNumeriaEntity(character))
                            : selectEntity(character.id)
                        }
                      >
                        <GeometricAvatar
                          size={88}
                          accent={getEntityAccent(character)}
                        />
                      </button>

                      <span>{character.name}</span>

                      {index === 0 && (
                        <span
                          className="story-forge-hero-meeting-word"
                          aria-hidden="true"
                        >
                          meets
                        </span>
                      )}
                    </div>
                  ),
                )}
              </div>
            ) : (
              <div className="story-forge-symbol">
                📖
              </div>
            )}

            <div>
              <Badge tone="brand">
                {selectedStory.type}
              </Badge>

              <h2>{selectedStory.name}</h2>

              {/* v4.7.1 -- "Galaxy Selection Integrity", Task 5
                  ("Validate classification visibly"). Galaxy · Concept
                  only -- no Constellation segment, since no real Book
                  has one to show (see resolveBookClassification()'s
                  own note). An honest "Unclassified story" fallback
                  when even the Galaxy can't be resolved. */}
              {isBook && (
                <p className="story-forge-classification">
                  {bookClassification
                    ? bookClassification.conceptLabel
                      ? `${bookClassification.galaxyLabel} · ${bookClassification.conceptLabel}`
                      : bookClassification.galaxyLabel
                    : "Unclassified story"}
                </p>
              )}

              <p>
                {readText(
                  selectedStory,
                  "summary",
                  "This story is waiting for its next chapter.",
                )}
              </p>
            </div>
          </section>

          {isBook && openingScene && (
            <section className="story-forge-atmosphere">
              {openingAtmosphere ? (
                <>
                  {openingLocationName && (
                    <span className="story-forge-atmosphere-item story-forge-atmosphere-location">
                      <Icon name="location" size={15} />
                      {openingLocationName}
                    </span>
                  )}

                  {openingAtmosphere.timeOfDay && (
                    <span className="story-forge-atmosphere-item">
                      {openingAtmosphere.timeOfDay}
                    </span>
                  )}

                  {openingAtmosphere.weather && (
                    <span className="story-forge-atmosphere-item">
                      {openingAtmosphere.weather}
                    </span>
                  )}

                  {openingAtmosphere.mood.map((word) => (
                    <span
                      className="story-forge-atmosphere-mood"
                      key={word}
                    >
                      {word}
                    </span>
                  ))}
                </>
              ) : (
                <span className="story-forge-atmosphere-item story-forge-atmosphere-empty">
                  Atmosphere not yet authored for this story's opening scene.
                </span>
              )}
            </section>
          )}

          {isBook && journeyStages.length > 0 && (
            <section className="story-forge-journey" style={accentStyle}>
              <p className="story-forge-journey-headline">Story Journey</p>

              <ol className="story-forge-journey-track">
                {journeyStages.map((stage) => (
                  <li
                    className={
                      stage.complete
                        ? "story-forge-journey-stage story-forge-journey-stage-complete"
                        : "story-forge-journey-stage"
                    }
                    key={stage.key}
                  >
                    <span className="story-forge-journey-dot" aria-hidden="true" />
                    <span className="story-forge-journey-label">{stage.label}</span>
                  </li>
                ))}
              </ol>
            </section>
          )}

          {isBook && (
            <CanonSafeBookPanel
              bookId={selectedStory.id}
              entities={entities}
              relationships={
                neighborData && neighborData.entity_id === selectedStory.id
                  ? neighborData.relationships
                  : null
              }
              relationshipsLoading={
                neighborsLoading ||
                (!neighborsError && neighborData?.entity_id !== selectedStory.id)
              }
              relationshipsError={neighborsError}
              onOpenScene={handleOpenChapter}
              onOpenArtwork={(sceneArtworkId) => {
                selectEntity(sceneArtworkId);
                setActiveSection("artwork");
              }}
              onRetry={() => void refreshNeighbors(selectedStory.id)}
            />
          )}

          <section className="story-forge-grid">
            {isBook && (
              <Card
                title="Book Outline"
                description="Chapters written so far, and what comes next."
              >
                <BookOutline
                  chapters={chapterOutline}
                  nextChapterNumber={nextChapterOrdinal}
                  onOpenChapter={handleOpenChapter}
                  onWriteNext={handleWriteNextChapter}
                  canWriteNext={Boolean(onCreateStory)}
                />
              </Card>
            )}

            {isBook && (
              <Card
                title="Learning Identity"
                description="What this story teaches, and to whom."
              >
                {bookLearningIdentity ? (
                  <div className="story-forge-learning-identity">
                    <div className="story-forge-learning-identity-field">
                      <span className="story-forge-learning-identity-label">
                        Primary Concept
                      </span>
                      {bookLearningIdentity.primaryConcept ? (
                        <button
                          type="button"
                          className="story-forge-entity-list-button"
                          onClick={() =>
                            onOpenEntity
                              ? onOpenEntity(
                                  toNumeriaEntity(
                                    bookLearningIdentity.primaryConcept!.concept,
                                  ),
                                )
                              : selectEntity(
                                  bookLearningIdentity.primaryConcept!.concept.id,
                                )
                          }
                        >
                          {conceptDisplayName(
                            bookLearningIdentity.primaryConcept.concept,
                          )}
                        </button>
                      ) : (
                        <p className="story-forge-learning-identity-empty">
                          No primary concept resolved yet.
                        </p>
                      )}
                    </div>

                    <div className="story-forge-learning-identity-field">
                      <span className="story-forge-learning-identity-label">
                        Symbol
                      </span>
                      <p>
                        {conceptSymbols.length > 0
                          ? conceptSymbols.join(" · ")
                          : "Symbol not yet documented"}
                      </p>
                    </div>

                    <div className="story-forge-learning-identity-field">
                      <span className="story-forge-learning-identity-label">
                        Learning Goal
                      </span>
                      {bookLearningIdentity.learningGoal ? (
                        <p>{bookLearningIdentity.learningGoal}</p>
                      ) : (
                        <p className="story-forge-learning-identity-empty">
                          Learning identity is incomplete.{" "}
                          <span className="story-forge-learning-identity-badge">
                            [ Define Learning Goal ]
                          </span>
                        </p>
                      )}
                    </div>

                    <div className="story-forge-learning-identity-field">
                      <span className="story-forge-learning-identity-label">
                        Reader Level
                      </span>
                      <p>
                        {bookLearningIdentity.readerLevel ??
                          "Reader level not yet documented"}
                      </p>
                    </div>

                    {bookLearningIdentity.relatedConcepts.length > 0 && (
                      <div className="story-forge-learning-identity-field story-forge-learning-identity-field-wide">
                        <span className="story-forge-learning-identity-label">
                          Related Concepts
                        </span>
                        <div className="story-forge-chip-row">
                          {bookLearningIdentity.relatedConcepts.map(
                            ({ concept }) => (
                              <button
                                type="button"
                                key={concept.id}
                                className="story-forge-chip"
                                onClick={() =>
                                  onOpenEntity
                                    ? onOpenEntity(toNumeriaEntity(concept))
                                    : selectEntity(concept.id)
                                }
                              >
                                {conceptDisplayName(concept)}
                              </button>
                            ),
                          )}
                        </div>
                      </div>
                    )}
                  </div>
                ) : (
                  <p>No learning identity resolved from this story's Canon data yet.</p>
                )}
              </Card>
            )}

            {isBook && (
              <Card
                title="Story Readiness"
                description="What this story still needs before it's complete."
              >
                <ul className="story-forge-readiness-list">
                  {storyReadiness.map((item) => (
                    <li
                      key={item.key}
                      className={
                        item.met
                          ? "story-forge-readiness-item story-forge-readiness-item-met"
                          : "story-forge-readiness-item"
                      }
                    >
                      <span
                        className="story-forge-readiness-glyph"
                        aria-hidden="true"
                      >
                        {item.met ? "\u2713" : "\u25CB"}
                      </span>
                      {item.label}
                    </li>
                  ))}
                </ul>
              </Card>
            )}

            <Card
              title="Story Status"
              description="Current position in the canon workflow."
            >
              <p>
                {friendlyStoryStatus(
                  readText(selectedStory, "status", "CANON"),
                )}
              </p>
            </Card>

            <Card
              title="Characters"
              description="Heroes participating in this adventure."
            >
              {isBook && bookCharacters.length > 0 ? (
                <ul className="story-forge-entity-list">
                  {bookCharacters.map((character) => (
                    <li key={character.id}>
                      <button
                        type="button"
                        className="story-forge-entity-list-button"
                        onClick={() =>
                          onOpenEntity
                            ? onOpenEntity(toNumeriaEntity(character))
                            : selectEntity(character.id)
                        }
                      >
                        <GeometricAvatar
                          size={28}
                          accent={getEntityAccent(character)}
                        />
                        {character.name}
                      </button>
                    </li>
                  ))}
                </ul>
              ) : sceneContext &&
                sceneContext.characters.length > 0 ? (
                /* v4.35.0 -- real Canon participants, never a
                   placeholder: portrait when published, governed
                   signature phrase, deep link into the exact hero. */
                <ul className="story-forge-entity-list scene-context-characters">
                  {sceneContext.characters.map((character) => {
                    const portrait = resolveHeroPortrait(
                      character.id,
                      entities,
                    );
                    const presence =
                      resolveCharacterPresence(character);
                    return (
                      <li key={character.id}>
                        <button
                          type="button"
                          className="story-forge-entity-list-button scene-context-character"
                          onClick={() =>
                            onOpenEntity
                              ? onOpenEntity(
                                  toNumeriaEntity(character),
                                )
                              : selectEntity(character.id)
                          }
                        >
                          {portrait ? (
                            <img
                              className="scene-context-portrait"
                              src={portrait.imageUrl}
                              alt=""
                            />
                          ) : (
                            <GeometricAvatar
                              size={28}
                              accent={getEntityAccent(character)}
                            />
                          )}
                          <span className="scene-context-character-body">
                            <strong>{character.name}</strong>
                            {presence?.signaturePhrase && (
                              <small>
                                “{presence.signaturePhrase}”
                              </small>
                            )}
                          </span>
                          <span className="scene-context-open">
                            Open Hero →
                          </span>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              ) : (
                <p>
                  {isScene
                    ? "This scene has no governed participants yet."
                    : "No characters resolved from this story's Canon data yet."}
                </p>
              )}
            </Card>

            <Card
              title="Location"
              description="Where this adventure takes place."
            >
              {isBook && bookLocations.length > 0 ? (
                <ul className="story-forge-entity-list">
                  {bookLocations.map((location) => (
                    <li key={location.id}>
                      <button
                        type="button"
                        className="story-forge-entity-list-button"
                        onClick={() =>
                          onOpenEntity
                            ? onOpenEntity(toNumeriaEntity(location))
                            : selectEntity(location.id)
                        }
                      >
                        <Icon name="location" size={16} />
                        {location.name}
                      </button>
                    </li>
                  ))}
                </ul>
              ) : sceneContext?.location ? (
                /* v4.35.0 -- the governed setting resolved through
                   the Living World (v4.34.0): greeting, concept,
                   landmark, connected places, deep link into the
                   Mathematical Atlas. Only what the model supports;
                   Region isn't governed Canon, so it isn't shown. */
                (() => {
                  const place = sceneContext.location;
                  const profile = resolveLocationProfile(place);
                  return (
                    <div className="scene-context-location">
                      <h4>{place.name}</h4>
                      {profile?.greeting && (
                        <blockquote>
                          “{profile.greeting}”
                        </blockquote>
                      )}
                      {profile && profile.concepts.length > 0 && (
                        <p className="scene-context-location-row">
                          <span>Primary concept</span>
                          {profile.concepts.join(", ")}
                        </p>
                      )}
                      {profile?.landmarkName && (
                        <p className="scene-context-location-row">
                          <span>Landmark</span>
                          {profile.landmarkName}
                        </p>
                      )}
                      <button
                        type="button"
                        className="story-forge-entity-list-button"
                        onClick={() => {
                          selectEntity(place.id);
                          setActiveSection("world");
                        }}
                      >
                        Open in World Forge →
                      </button>
                    </div>
                  );
                })()
              ) : (
                <p>
                  {isScene
                    ? "This scene has no governed location yet -- the Story Director below can help set one."
                    : "No location resolved from this story's Canon data yet."}
                </p>
              )}
            </Card>

            {isBook && bookRelated && (
              <Card
                title="Related Stories"
                description="Continue exploring the Numeria universe."
              >
                <div className="story-forge-related">
                  {(bookRelated.previousInSeries || bookRelated.nextInSeries) && (
                    <div className="story-forge-related-group">
                      <h4>Same Series</h4>
                      <ul className="story-forge-entity-list">
                        {bookRelated.previousInSeries && (
                          <li key={bookRelated.previousInSeries.id}>
                            <button
                              type="button"
                              className="story-forge-entity-list-button"
                              onClick={() => selectEntity(bookRelated.previousInSeries!.id)}
                            >
                              &larr; {bookRelated.previousInSeries.name}
                            </button>
                          </li>
                        )}
                        {bookRelated.nextInSeries && (
                          <li key={bookRelated.nextInSeries.id}>
                            <button
                              type="button"
                              className="story-forge-entity-list-button"
                              onClick={() => selectEntity(bookRelated.nextInSeries!.id)}
                            >
                              {bookRelated.nextInSeries.name} &rarr;
                            </button>
                          </li>
                        )}
                      </ul>
                    </div>
                  )}

                  {bookRelated.sameHero.length > 0 && (
                    <div className="story-forge-related-group">
                      <h4>Same Hero</h4>
                      <ul className="story-forge-entity-list">
                        {bookRelated.sameHero.slice(0, 3).map((related) => (
                          <li key={related.id}>
                            <button
                              type="button"
                              className="story-forge-entity-list-button"
                              onClick={() => selectEntity(related.id)}
                            >
                              {related.name}
                            </button>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {bookRelated.sameConcept.length > 0 && (
                    <div className="story-forge-related-group">
                      <h4>Same Concept</h4>
                      <ul className="story-forge-entity-list">
                        {bookRelated.sameConcept.slice(0, 3).map((related) => (
                          <li key={related.id}>
                            <button
                              type="button"
                              className="story-forge-entity-list-button"
                              onClick={() => selectEntity(related.id)}
                            >
                              {related.name}
                            </button>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {learningJourney && (
                    <div className="story-forge-related-group">
                      <h4>Learning Journey</h4>
                      <ol className="story-forge-learning-journey">
                        {learningJourney.map((step) => (
                          <li key={step.conceptId}>
                            {step.book ? (
                              <button
                                type="button"
                                className="story-forge-entity-list-button"
                                onClick={() => selectEntity(step.book!.id)}
                              >
                                {step.name}
                              </button>
                            ) : (
                              <span>{step.name}</span>
                            )}
                          </li>
                        ))}
                      </ol>
                    </div>
                  )}

                  {!bookRelated.previousInSeries &&
                    !bookRelated.nextInSeries &&
                    bookRelated.sameHero.length === 0 &&
                    bookRelated.sameConcept.length === 0 &&
                    !learningJourney && (
                      <p>No related stories charted from this story's Canon data yet.</p>
                    )}
                </div>
              </Card>
            )}
          </section>

          {isScene && selectedStory ? (
            /* v4.35.0 -- Scenes get the field-targeted Story
               Director with the Help Me flow; the analysis-based
               panel remains for Books/Stories. */
            <SceneDirector
              scene={selectedStory}
              entities={entities}
              onApplied={() => void refreshStudio(selectedStory.id)}
            />
          ) : (
            <DirectorPanel
              analysis={analysis}
              loading={analysisLoading}
              error={analysisError}
              onAnalyze={() =>
                void analyzeSelectedStory()
              }
            />
          )}

          <Card
            title="Story Timeline"
            description={
              isBook
                ? "This story's real scenes, placed on the eight-beat dramatic arc."
                : sceneContext && sceneContext.siblings.length > 0
                  ? "This scene's real place in its book -- every sibling scene, in order."
                  : "This scene isn't part of a book yet, so no timeline can be resolved."
            }
          >
            {/* v4.35.0 -- real sibling scenes, navigable. */}
            {!isBook &&
              sceneContext &&
              sceneContext.siblings.length > 0 && (
                <ol className="scene-context-timeline">
                  {sceneContext.siblings.map((sibling, index) => (
                    <li key={sibling.id}>
                      <button
                        type="button"
                        className={[
                          "scene-context-timeline-item",
                          sibling.id === selectedStory?.id
                            ? "current"
                            : "",
                        ]
                          .filter(Boolean)
                          .join(" ")}
                        onClick={() => selectEntity(sibling.id)}
                      >
                        <span>{index + 1}.</span>
                        {sibling.name}
                        {sibling.id === selectedStory?.id && (
                          <em>← current</em>
                        )}
                      </button>
                    </li>
                  ))}
                </ol>
              )}
            {isBook ? (
              <div className="story-timeline">
                {neighborsLoading && bookScenes.length === 0 ? (
                  <p className="story-forge-atmosphere-empty">
                    Loading this story's scenes...
                  </p>
                ) : (
                  NARRATIVE_BEATS.map((beat, index) => {
                    const appearance = beatMap.get(beat.key);

                    return (
                      <div
                        className="story-timeline-step"
                        key={beat.key}
                      >
                        {appearance ? (
                          <button
                            type="button"
                            className="story-timeline-beat story-timeline-beat-filled"
                            onClick={() =>
                              onOpenEntity
                                ? onOpenEntity(toNumeriaEntity(appearance.scene))
                                : selectEntity(appearance.scene.id)
                            }
                            title={appearance.scene.name}
                          >
                            <span className="story-timeline-beat-label">
                              {beat.label}
                            </span>
                            <span className="story-timeline-beat-scene">
                              {appearance.scene.name}
                            </span>
                          </button>
                        ) : (
                          <div className="story-timeline-beat story-timeline-beat-empty">
                            <span className="story-timeline-beat-label">
                              {beat.label}
                            </span>
                            <span className="story-timeline-beat-scene">
                              Not yet written
                            </span>
                          </div>
                        )}

                        {index < NARRATIVE_BEATS.length - 1 && (
                          <i className="story-timeline-connector" />
                        )}
                      </div>
                    );
                  })
                )}
              </div>
            ) : (
              <div className="story-timeline-placeholder">
                <span>Origin</span>
                <i />
                <span>Challenge</span>
                <i />
                <span>Discovery</span>
                <i />
                <span>Resolution</span>
              </div>
            )}
          </Card>
        </>
      ) : filteredStories.length > 0 ? (
        // Canon-Safe Story Workspace: stories exist but none is
        // selected -- ask, rather than opening the first one.
        <Card
          title="Choose a story"
          description="Pick a book, story or scene from the library. None is opened for you."
        />
      ) : (
        // v4.7.1 -- "Galaxy Selection Integrity", Task 1 ("Clear
        // incompatible book selection"). This is the direct fix for
        // the reported bug: GalaxyLibrary now clears an incompatible
        // Book selection whenever the open Galaxy changes, so this
        // fallback -- not a stale Book from a different Galaxy -- is
        // what actually renders. When a Galaxy is open, it names that
        // Galaxy honestly rather than a generic message.
        <Card
          title={
            effectiveGalaxyKey
              ? `No ${GALAXY_TITLES[effectiveGalaxyKey]} Stories Yet`
              : "Forge the First Story"
          }
          description={
            effectiveGalaxyKey
              ? "This galaxy is ready for its first adventure."
              : "Create an adventure that transforms a mathematical idea into a memorable experience."
          }
        >
          <Button
            onClick={() => onCreateStory?.()}
            disabled={!onCreateStory}
          >
            {effectiveGalaxyKey
              ? `+ Forge a ${GALAXY_TITLES[effectiveGalaxyKey]} Story`
              : "+ Forge Story"}
          </Button>
        </Card>
      )}
    </ForgeLayout>
  );
}
