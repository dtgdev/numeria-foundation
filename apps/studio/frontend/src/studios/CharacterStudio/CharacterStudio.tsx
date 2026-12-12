import { useEffect, useMemo, useRef, useState } from "react";

import type { CanonEntity, CanonRelationship } from "../../api";
import { getRelationships } from "../../api";

import RelationshipGraph from "../../components/RelationshipGraph";

import { Badge, Button, Card, Icon, ProgressRing } from "../../components/ui";

import { useStudio } from "../../hooks";

import { getEntityAccent } from "../../theme/characterAccent";

import type { NumeriaEntity } from "../../engine";

import { HeroBanner } from "./components/HeroBanner";
import { resolveCharacterPresence } from "./characterProfile";
import { resolveHeroHome } from "../WorldStudio/locationAtlas";
import { setPendingWrite } from "../StoryStudio/writingSession";
import HeroIdentityStudio from "./components/HeroIdentityStudio/HeroIdentityStudio";
import { resolveCharacterProductionLadder } from "./characterProductionLadder";
import { resolveCharacterLastActivity } from "./characterActivity";
import ProductionMissionCard from "./components/ProductionMissionCard/ProductionMissionCard";
import HeroIntroduction, {
  hasSeenHeroIntroduction,
} from "./components/HeroIntroduction/HeroIntroduction";
import BookTransition from "./components/BookTransition/BookTransition";
import {
  markStorybookOpened,
  setStorybookReturnHero,
  markReturnToStoriesTab,
  consumeReturnToStoriesTab,
} from "../StoryStudio/storybookSession";
import StoryForgeEntry from "./components/StoryForgeEntry/StoryForgeEntry";
import QuickStoryTransition from "../../components/creator/QuickStoryTransition/QuickStoryTransition";
import CharacterEmptyState from "./components/CharacterEmptyState/CharacterEmptyState";
import CharacterLibraryCard from "./components/CharacterLibraryCard/CharacterLibraryCard";
import CharacterUniverse from "./components/CharacterUniverse/CharacterUniverse";
import UniverseHeroInspector from "./components/UniverseHeroInspector/UniverseHeroInspector";
import FocusCosmosShell from "./components/FocusCosmosShell/FocusCosmosShell";
import { scrollAndFocus } from "./characterNavigation";
import {
  GALAXY_LABELS,
  resolveUniverseIdentity,
  type UniverseGalaxyKey,
} from "./universeProfile";
import { VoiceAuthoringPanel } from "../../components/authoring/VoiceAuthoringPanel";
import ArtworkTakeStudioPanel from "./components/ArtworkTakeStudio/ArtworkTakeStudioPanel";
import CharacterDnaPanel from "./components/CharacterDnaPanel/CharacterDnaPanel";
import { getDnaForCharacter } from "../../api/characterDna";
import type { CharacterDnaDetail } from "../../api/characterDna";

import {
  buildLibraryCardProfile,
  buildLibraryEntityIndex,
  computeAnimationCompleteness,
  computeCompleteness,
  computePowerSummary,
  computeReadiness,
  computeHeroTimeline,
  computePortraitLifecycle,
  readHeroMathematicalSignature,
  getCharacterArtworks,
  getCharacterBonds,
  getCharacterIntelligence,
  getCharacterStoryBeats,
  getCharacterVoiceLines,
  getCharacterVoiceTakeSummary,
  getHeroStories,
  getLessonAppearances,
  getPrimaryBook,
  getStoryAppearances,
  readStringList,
  readText,
  readVoiceProfile,
  resolvePortraitArtwork,
  resolvePrimaryVoiceLine,
  type CharacterTabKey,
  type HeroStory,
  type LibraryCardProfile,
  type ReadinessDimension,
  type ReadinessGroup,
} from "./characterProfile";

import "./CharacterStudio.css";

interface CharacterStudioProps {
  onCreateCharacter: () => void;
  onAddRelationship: () => void;
  onOpenEntity?: (entity: NumeriaEntity) => void;
  /** v3.9.1 -- "Direct Story Forge Entry" (Task 2). Bubbled all the
   * way up to `StudioApplication.tsx`, which owns the single shared
   * `SceneCreatorDialog` instance -- this Studio has no dialog state
   * of its own to open it with. */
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

// v1.25.0 -- "Hero Intelligence Center". The tabbed workspace's fixed
// tab order -- one entry per Experience Area the PRD's Core Release
// asks for (Overview / Relationships / Stories / Learning / Voice /
// Artwork / Animation). "Production" and "Journey" tabs from the PRD's
// own tab-list mockup are deliberately not included here: Production
// would need real cross-studio job/render diagnostics this component
// has no access to, and Journey has no authored Canon field to back it
// -- both are the PRD's own "Follow-up"/"Later" scope, not silently
// dropped but explicitly deferred (see docs/architecture).
const TAB_ORDER: { key: CharacterTabKey; label: string; icon: Parameters<typeof Icon>[0]["name"] }[] = [
  { key: "overview", label: "Overview", icon: "canon" },
  // v4.39.0 -- "Hero Identity Studio". The ONE governed editing
  // surface for who a hero is (title, role, age range, species,
  // galaxy, motto) -- everything else reads from it.
  { key: "identity", label: "Identity", icon: "characters" },
  // v2.7.1 -- "Character DNA Studio UI". The authoritative identity
  // record every downstream creative system reads from -- placed
  // right after Overview since every other tab (Voice, Artwork,
  // Animation) either already reads from it or will once wired.
  { key: "dna", label: "Character DNA", icon: "sparkle" },
  { key: "relationships", label: "Relationships", icon: "relationships" },
  { key: "stories", label: "Stories", icon: "stories" },
  { key: "learning", label: "Learning", icon: "books" },
  { key: "voice", label: "Voice", icon: "voice" },
  { key: "artwork", label: "Artwork", icon: "artwork" },
  { key: "animation", label: "Animation", icon: "walk" },
];

// v1.26.0 -- "Cinematic Hero Experience". Section 12.2's four
// readiness groups, in display order -- a presentation grouping over
// the same 14 real dimensions computeReadiness() already returns.
const READINESS_GROUP_ORDER: { key: ReadinessGroup; label: string }[] = [
  { key: "identity", label: "Identity" },
  { key: "visual", label: "Visual" },
  { key: "narrative", label: "Narrative" },
  { key: "media", label: "Media" },
];

export default function CharacterStudio({
  onCreateCharacter,
  onAddRelationship,
  onOpenEntity,
  onCreateStoryForHero,
}: CharacterStudioProps) {
  const {
    characters,
    entities,
    neighborData,
    neighborsError,
    neighborsLoading,
    selectedEntity,
    selectedId,
    ambiguousSelection,
    selectEntity,
    refreshStudio,
    refreshNeighbors,
    setActiveSection,
    galleryEntryRequested,
    consumeGalleryEntry,
  } = useStudio();

  // v0.65.0 -- "Canon Authoring Studio". Off by default -- Character
  // Studio's own reading experience (Hero, completeness, bonds, ...)
  // stays the default view; authoring is an opt-in panel a visitor
  // reaches deliberately, not something that reflows the page for
  // everyone browsing read-only.
  const [showVoiceAuthoring, setShowVoiceAuthoring] = useState(false);

  // v1.28.0 -- "Artwork Take Studio". Which Artwork Gallery record (if
  // any) has the Artwork Take Studio open -- `null` means the Gallery
  // is the destination, matching every other Card in this tab before
  // this release. Cleared whenever the selected Character changes so
  // a stale Artwork id from a previous hero never leaks into the next
  // one's Artwork tab.
  const [selectedArtworkId, setSelectedArtworkId] = useState<string | null>(null);

  // v1.25.0 -- "Hero Intelligence Center". Persistent tab navigation,
  // local component state (no React Router/URL query-param
  // infrastructure exists anywhere in this app -- every other Studio
  // navigates via local state backed by localStorage at the
  // StudioContext level, not per-page URLs -- so the PRD's literal
  // `?view=relationships` deep link is a real, deliberately deferred
  // gap; see docs/architecture). Resets to "overview" whenever the
  // selected hero changes, so switching heroes never strands a
  // visitor on a tab the new hero has nothing in.
  const [activeTab, setActiveTab] = useState<CharacterTabKey>("overview");

  // v1.26.0 -- "Character Readiness" default view is a summary (ready
  // count + items needing attention + next action, section 12.4);
  // this toggles the full 14-dimension grouped grid on demand.
  const [readinessExpanded, setReadinessExpanded] = useState(false);

  // v1.25.0 -- Library search/filter/sort. All three are honest,
  // client-side operations over the same real `characters` list the
  // grid already renders -- no new data, just a smaller/reordered view
  // of it.
  const [librarySearch, setLibrarySearch] = useState("");
  const [libraryRole, setLibraryRole] = useState("all");
  const [librarySort, setLibrarySort] = useState<
    "name" | "readiness"
  >("name");

  // v1.27.0 -- "Character Library Premium Experience": two more real
  // filters (Readiness bucket, Portrait publication) now that every
  // card has real per-character Readiness/portrait data available
  // (`buildLibraryEntityIndex`/`buildLibraryCardProfile` below) --
  // the same "hundreds of characters" scalability objective the
  // vision doc asked for.
  const [libraryReadinessFilter, setLibraryReadinessFilter] = useState<
    "all" | "ready" | "in_progress" | "draft"
  >("all");
  const [libraryPublishedFilter, setLibraryPublishedFilter] = useState<
    "all" | "published" | "pending"
  >("all");

  // v2.1.1 -- "The Elegant Universe Refinement". A real galaxy filter
  // for the compact Universe toolbar -- "all" or one specific
  // `UniverseGalaxyKey`, resolved per character via the exact
  // `resolveUniverseIdentity()` the starfield itself uses, so the
  // filter can never disagree with which galaxy a star actually
  // renders in.
  const [libraryGalaxyFilter, setLibraryGalaxyFilter] = useState<
    UniverseGalaxyKey | "all"
  >("all");

  // v2.0.0 -- "The Living Mathematical Universe". "Don't browse
  // heroes. Discover a universe." Universe View (a living starfield --
  // see components/CharacterUniverse) is the new default entry point;
  // Studio View is the exact v1.27.0 casting-room grid this file
  // already had, kept unmodified below and one click away for anyone
  // who needs fast bulk scanning/filtering rather than discovery --
  // the PRD's own "instant switch, production-friendly interface"
  // acceptance criterion.
  const [libraryView, setLibraryView] = useState<"universe" | "studio">(
    "universe",
  );

  // v7.12.0 -- "Gallery Navigation". "Show me all characters" at the
  // Front Door sets `galleryEntryRequested` right before navigating
  // here -- this is the one real signal that the visitor asked for
  // the browsable Library grid specifically, not the default Universe
  // starfield. Consumed immediately so it never re-fires on a later,
  // unrelated re-render (switching back to Universe View manually
  // afterwards works exactly as before).
  useEffect(() => {
    if (galleryEntryRequested) {
      setLibraryView("studio");
      consumeGalleryEntry();
    }
  }, [galleryEntryRequested, consumeGalleryEntry]);

  // v2.1.1 -- "Focus Mode... collapse the left navigation... expand
  // the universe canvas... keep a small exit control." Scoped to this
  // Studio's own workspace -- see the architecture doc for why a true
  // global StudioShell nav collapse is declined this pass (unclear
  // cross-Studio blast radius, no live browser to verify it doesn't
  // break other Studios). Toggling this expands the Universe
  // workspace and hides the compact toolbar's secondary controls.
  const [focusMode, setFocusMode] = useState(false);

  // Canon-Safe Story Workspace (D2): an ambiguous selected ID never
  // resolves to one of its records (the app-wide notice explains why).
  const selectedCharacter = ambiguousSelection
    ? null
    : selectedEntity?.type === "Character"
      ? selectedEntity
      : characters.find((character) => character.id === selectedId) ??
        characters[0] ??
        null;

  // v1.27.1 -- "Character Navigation & Context Preservation". Every
  // navigation action sets `pendingScrollTarget` to the destination
  // it wants ("hero" for a fresh character selection, "tab" for a
  // section change on the already-selected character) right before
  // triggering the state change that causes it, then the matching
  // effect below consumes and clears it once the new content has
  // rendered. This is a ref, not state, on purpose -- it's an
  // instruction for the *next* effect run, never something the
  // component should re-render for on its own.
  const pendingScrollTarget = useRef<"hero" | "tab" | null>(null);

  // Guards the one case where a navigation action deliberately picks
  // BOTH a new character AND a specific tab in the same click (the
  // Add Portrait / Continue Artwork shortcut) -- without this, the
  // tab-reset effect below would unconditionally snap back to
  // "overview" a moment later and silently undo the destination the
  // user just asked for.
  const skipNextTabReset = useRef(false);

  const heroSectionRef = useRef<HTMLDivElement | null>(null);
  const tabPanelRef = useRef<HTMLDivElement | null>(null);
  const libraryHeaderRef = useRef<HTMLDivElement | null>(null);

  const [heroArriving, setHeroArriving] = useState(false);
  const [tabArriving, setTabArriving] = useState(false);

  function triggerHeroArrival() {
    setHeroArriving(true);
    window.setTimeout(() => setHeroArriving(false), 700);
  }

  function triggerTabArrival() {
    setTabArriving(true);
    window.setTimeout(() => setTabArriving(false), 700);
  }

  /** Card click/keyboard activation, or any other "select this
   * character" entry point -- always lands on the Hero Command Deck,
   * regardless of what tab was active for whichever character was
   * selected before. */
  function handleSelectCharacter(characterId: string) {
    pendingScrollTarget.current = "hero";
    setGalaxyHistory([]);
    selectEntity(characterId);
  }

  /** Every tab-opening action (tab bar, Hero Command Deck's stat
   * tiles and secondary actions) routes through here instead of
   * calling `setActiveTab` directly, so every one of them gets the
   * same "transport the user to the destination" behavior the PRD
   * asks for -- "no exceptions." Clicking the already-active tab
   * still scrolls/highlights: `activeTab` won't change, so the
   * effect below would never fire, but the user still clicked
   * something and still deserves to land back on it. */
  function handleNavigateTab(tab: CharacterTabKey) {
    if (tab === activeTab) {
      scrollAndFocus(tabPanelRef.current);
      triggerTabArrival();
      return;
    }

    pendingScrollTarget.current = "tab";
    setActiveTab(tab);
  }

  /** Add Portrait / Continue Artwork (section "Add Portrait
   * Shortcut"): selects the character (if it isn't already) and
   * jumps straight to the Artwork tab in one click, skipping the
   * Hero Command Deck stop -- this Studio has no separate "Portrait
   * editor" surface of its own (that lives in Artwork Studio), so
   * the honest destination here is the Artwork tab's gallery Card,
   * the closest real thing to the PRD's "Portrait section." */
  function handleQuickArtwork(characterId: string) {
    const alreadyOnArtwork = activeTab === "artwork";

    if (characterId !== selectedCharacter?.id) {
      skipNextTabReset.current = true;
    }

    setGalaxyHistory([]);
    selectEntity(characterId);
    setActiveTab("artwork");

    // Mirrors `handleNavigateTab`'s same-tab guard: if the panel is
    // already showing Artwork (e.g. quick-actioning a second pending
    // character while still viewing the first one's Artwork tab),
    // `setActiveTab("artwork")` above is a same-value no-op and the
    // `[activeTab]` effect below will never fire -- so the scroll has
    // to happen here instead of being deferred to it.
    if (alreadyOnArtwork) {
      scrollAndFocus(tabPanelRef.current);
      triggerTabArrival();
    } else {
      pendingScrollTarget.current = "tab";
    }
  }

  useEffect(() => {
    if (skipNextTabReset.current) {
      skipNextTabReset.current = false;
    } else if (
      selectedCharacter &&
      consumeReturnToStoriesTab(selectedCharacter.id)
    ) {
      // v3.9.1 -- "Direct Story Forge Entry" (Task 4, "Preserve Return
      // Navigation"). A learner who left this hero's Stories tab for
      // Story Forge (via either the "Create Story" or "Open in Story
      // Forge" path) lands back on that same Stories tab -- not the
      // default Hero Command Deck Overview -- when Story Forge's own
      // "Back to <Hero>" carries them here.
      setActiveTab("stories");
      pendingScrollTarget.current = "tab";
    } else {
      setActiveTab("overview");
    }

    setReadinessExpanded(false);
    setSelectedArtworkId(null);
  }, [selectedCharacter?.id]);

  // v1.27.1 -- lands on the Hero Command Deck after a fresh character
  // selection. Guarded by `pendingScrollTarget` so the very first
  // render (the app's default-selected character on load) never
  // triggers an unsolicited scroll -- only an explicit navigation
  // action sets the flag.
  useEffect(() => {
    if (pendingScrollTarget.current !== "hero") {
      return;
    }

    pendingScrollTarget.current = null;
    scrollAndFocus(heroSectionRef.current);
    triggerHeroArrival();
  }, [selectedCharacter?.id]);

  // v1.27.1 -- lands on the active tab panel after a tab-only
  // navigation (the Hero Command Deck stays where it is; this fires
  // once the new panel has mounted, since `.character-tab-panel` is
  // keyed on `activeTab` and remounts on every switch).
  useEffect(() => {
    if (pendingScrollTarget.current !== "tab") {
      return;
    }

    pendingScrollTarget.current = null;
    scrollAndFocus(tabPanelRef.current);
    triggerTabArrival();
  }, [activeTab]);

  // v2.1.1 -- "Open Hero Studio" (the compact Universe Inspector's
  // primary action) switches `libraryView` to "studio" so the full
  // Character Studio can render at all (it no longer renders inline
  // under the universe), then this effect -- keyed on `libraryView`
  // itself, since `selectedCharacter?.id` doesn't change on a view
  // switch and the existing "hero" effect above would never fire --
  // lands the person on the Hero Command Deck exactly like any other
  // "hero" navigation does.
  useEffect(() => {
    if (libraryView !== "studio" || pendingScrollTarget.current !== "hero") {
      return;
    }

    pendingScrollTarget.current = null;
    scrollAndFocus(heroSectionRef.current);
    triggerHeroArrival();
  }, [libraryView]);

  // USES_SCENE (Lesson -> Scene) is fetched once, independent of which
  // character is selected -- there are only a handful in the whole
  // Canon (4 as of v0.51.0), and it's the missing hop needed to work
  // out Lesson participation from a character's own Scene appearances
  // (FEATURES_CHARACTER, 1-hop, already covered by `neighborData`).
  const [usesSceneRelationships, setUsesSceneRelationships] = useState<
    CanonRelationship[]
  >([]);

  useEffect(() => {
    let cancelled = false;

    getRelationships("USES_SCENE")
      .then((result) => {
        if (!cancelled) {
          setUsesSceneRelationships(result);
        }
      })
      .catch(() => {
        // Lesson participation degrades to "0 lessons" rather than
        // blocking the rest of the studio -- same "honest, not
        // fatal" pattern the rest of Studio uses for optional data.
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const entitiesById = useMemo(() => {
    const map = new Map<string, CanonEntity>();

    for (const entity of entities) {
      map.set(entity.id, entity);
    }

    return map;
  }, [entities]);

  const completeness = useMemo(
    () =>
      selectedCharacter
        ? computeCompleteness(selectedCharacter)
        : null,
    [selectedCharacter],
  );

  const powerSummary = useMemo(
    () =>
      selectedCharacter
        ? computePowerSummary(selectedCharacter)
        : null,
    [selectedCharacter],
  );

  const animationCompleteness = useMemo(
    () =>
      selectedCharacter
        ? computeAnimationCompleteness(selectedCharacter)
        : null,
    [selectedCharacter],
  );

  const bonds = useMemo(() => {
    if (!selectedCharacter) {
      return [];
    }

    return getCharacterBonds(selectedCharacter)
      .map((bond) => ({
        ...bond,
        character: entitiesById.get(bond.characterId) ?? null,
      }))
      .filter(
        (bond): bond is typeof bond & { character: CanonEntity } =>
          bond.character !== null,
      );
  }, [selectedCharacter, entitiesById]);

  const storyAppearances = useMemo(() => {
    if (!selectedCharacter) {
      return [];
    }

    // v4.38.1 -- participation resolves the governed source of truth
    // FIRST: every Scene whose `participants` list names this hero
    // (the field the whole authoring pipeline writes), merged with
    // the FEATURES_CHARACTER relationship-derived list (books whose
    // relationship entities exist). Book 5's scenes carry Vector in
    // `participants` but were authored without relationship
    // entities -- the tab showed "0 scenes" for a hero with a whole
    // published book. Union by id, ordered by id.
    const fromRelationships = neighborData
      ? getStoryAppearances(
          selectedCharacter.id,
          neighborData.relationships,
          neighborData.neighbors,
        )
      : [];

    const byId = new Map<string, CanonEntity>();
    for (const scene of fromRelationships) {
      byId.set(scene.id, scene);
    }
    for (const entity of entities) {
      if (entity.type !== "Scene") continue;
      const participants = entity.data.participants;
      if (
        Array.isArray(participants) &&
        participants.includes(selectedCharacter.id)
      ) {
        byId.set(entity.id, entity);
      }
    }

    return [...byId.values()].sort((a, b) => a.id.localeCompare(b.id));
  }, [selectedCharacter, neighborData, entities]);

  const primaryBook = useMemo(
    () => getPrimaryBook(storyAppearances),
    [storyAppearances],
  );

  // v1.24.0 -- "Hero Command Deck" / Story Beat Timeline. Real, per-
  // Scene `narrative_beat`s (the same 8-beat vocabulary Story
  // Studio's own Timeline and Animation Studio's Director's
  // Assistant already read), reused here rather than re-derived.
  // See `getCharacterStoryBeats()` in characterProfile.ts.
  const storyBeats = useMemo(
    () => getCharacterStoryBeats(storyAppearances),
    [storyAppearances],
  );

  const lessonAppearances = useMemo(
    () =>
      getLessonAppearances(
        storyAppearances,
        usesSceneRelationships,
        entitiesById,
      ),
    [storyAppearances, usesSceneRelationships, entitiesById],
  );

  // v0.52.0 -- "Artwork Pipeline Foundation": HAS_ARTWORK (Character ->
  // Artwork, outgoing) is 1-hop from the character, same as
  // FEATURES_CHARACTER is for Story Participation above -- resolvable
  // entirely from the character's own `neighborData`, no extra fetch.
  const artworks = useMemo(() => {
    if (!selectedCharacter || !neighborData) {
      return [];
    }

    return getCharacterArtworks(
      selectedCharacter.id,
      neighborData.relationships,
      neighborData.neighbors,
    );
  }, [selectedCharacter, neighborData]);

  const portraitArtwork = useMemo(
    () => resolvePortraitArtwork(artworks),
    [artworks],
  );

  // v0.61.0 -- "Character Voice Canon": HAS_VOICE_LINE (Character ->
  // VoiceLine, outgoing) is the same 1-hop shape as HAS_ARTWORK above,
  // resolvable from the character's own `neighborData`. `voiceProfile`
  // (the `voice:` block) is a plain field read, no relationship hop
  // needed at all.
  const voiceProfile = useMemo(
    () => (selectedCharacter ? readVoiceProfile(selectedCharacter) : null),
    [selectedCharacter],
  );

  const voiceLines = useMemo(() => {
    if (!selectedCharacter || !neighborData) {
      return [];
    }

    return getCharacterVoiceLines(
      selectedCharacter.id,
      neighborData.relationships,
      neighborData.neighbors,
    );
  }, [selectedCharacter, neighborData]);

  const primaryVoiceLine = useMemo(
    () => resolvePrimaryVoiceLine(voiceLines),
    [voiceLines],
  );

  // v1.25.0 -- "Hero Intelligence Center". Voice Identity tab's
  // generated/approved/published take counts -- resolved from the
  // full Canon `entities` list already loaded by `useStudio()`, not a
  // new fetch. See `getCharacterVoiceTakeSummary()`.
  const voiceTakeSummary = useMemo(
    () => getCharacterVoiceTakeSummary(voiceLines, entities),
    [voiceLines, entities],
  );

  // v1.25.0 -- "Hero Intelligence Center". Character Readiness engine
  // (PRD section 7): 14 real dimensions, a richer status vocabulary
  // than the plain N/8 badge this replaces on the Hero, plus one
  // deterministic "next recommended action". See computeReadiness().
  const readiness = useMemo(() => {
    if (!selectedCharacter || !animationCompleteness) {
      return null;
    }

    return computeReadiness({
      entity: selectedCharacter,
      bonds,
      storyAppearances,
      lessonAppearances,
      artworks,
      voiceProfile,
      voiceLines,
      primaryVoiceLine,
      animationCompleteness,
    });
  }, [
    selectedCharacter,
    animationCompleteness,
    bonds,
    storyAppearances,
    lessonAppearances,
    artworks,
    voiceProfile,
    voiceLines,
    primaryVoiceLine,
  ]);

  // v3.7.0 -- "Hero Signature Portrait System" (Task 7). A richer,
  // portrait-specific production lifecycle layered on top of the
  // 14-dimension readiness engine above -- see
  // `computePortraitLifecycle()` in characterProfile.ts.
  const portraitLifecycle = useMemo(() => {
    if (!readiness) {
      return null;
    }

    return computePortraitLifecycle(readiness, artworks);
  }, [readiness, artworks]);

  // v6.0.0 -- "Producer-First Architecture". "Publish {Name}" as one
  // production ladder, reprojecting the same readiness/artworks data
  // above into the PRD's own step vocabulary -- see
  // characterProductionLadder.ts for the full reasoning and honesty
  // notes (particularly around "Book Illustrations" and "Publish",
  // neither of which had an existing per-Character signal before this
  // release).
  const productionLadder = useMemo(() => {
    if (!selectedCharacter || !readiness) {
      return null;
    }

    return resolveCharacterProductionLadder(
      selectedCharacter,
      readiness,
      artworks,
      storyAppearances,
      entities,
    );
  }, [selectedCharacter, readiness, artworks, storyAppearances, entities]);

  // v3.7.1 -- "Hero Signature Portrait Experience" (Tasks 2/3/6). A
  // lightweight per-character `CharacterDna` fetch -- the same
  // `getDnaForCharacter()` call and `cancelled`-guard pattern
  // `CharacterDnaPanel.tsx` already uses, trimmed down to just the
  // fields the Hero Command Deck's new Mathematical Signature Field
  // and Portrait Story Hotspots need (see
  // `readHeroMathematicalSignature()` in characterProfile.ts).
  // `null` while loading or when no DNA record resolves yet -- both
  // read the same as "nothing to show" to `HeroBanner`, never a
  // fabricated placeholder.
  const [heroDna, setHeroDna] = useState<CharacterDnaDetail | null>(null);

  useEffect(() => {
    if (!selectedCharacter) {
      setHeroDna(null);
      return;
    }

    let cancelled = false;
    setHeroDna(null);

    getDnaForCharacter(selectedCharacter.id)
      .then((detail) => {
        if (!cancelled) {
          setHeroDna(detail);
        }
      })
      .catch(() => {
        // A DNA fetch failure degrades to "no signature data yet" --
        // the same non-fatal shape `getDnaForCharacter()` already
        // returns for "no record exists" (`null`), never a crash of
        // the Hero Command Deck over a supplementary data source.
        if (!cancelled) {
          setHeroDna(null);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [selectedCharacter]);

  const heroMathematicalSignature = useMemo(
    () => readHeroMathematicalSignature(heroDna),
    [heroDna],
  );

  // v3.7.1 -- "Hero Signature Portrait Experience" (Task 7). See
  // `computeHeroTimeline()` for why this reuses `portraitLifecycle`'s
  // own stage completions rather than recomputing them.
  const heroTimeline = useMemo(
    () =>
      computeHeroTimeline({
        portraitLifecycle,
        storyCount: storyAppearances.length,
        lessonCount: lessonAppearances.length,
        animationAuthoredCount: animationCompleteness
          ? animationCompleteness.authoredCount
          : 0,
        primaryBook,
      }),
    [portraitLifecycle, storyAppearances, lessonAppearances, animationCompleteness, primaryBook],
  );

  // v3.7.0 -- "Hero Signature Portrait System" (Task 5, "Hero
  // Introduction Animation"). First selection of a given hero plays a
  // one-time cinematic introduction before the Hero Command Deck
  // becomes interactive; `hasSeenHeroIntroduction()` persists the
  // "already met this hero" flag in localStorage per character id, the
  // same durable-per-browser pattern `StudioContext`/`FocusCosmosShell`
  // already use elsewhere in this Studio.
  const [showHeroIntroduction, setShowHeroIntroduction] = useState(false);

  useEffect(() => {
    if (!selectedCharacter) {
      setShowHeroIntroduction(false);
      return;
    }

    setShowHeroIntroduction(!hasSeenHeroIntroduction(selectedCharacter.id));
  }, [selectedCharacter]);

  // v3.9.0 -- "Hero Storybook Entry" (Task 1/2, "Story Invitation" +
  // "Cinematic Book Transition"). `bookTransitionBookId` is the id of
  // the Book the learner just accepted an invitation into -- `null`
  // means no cinematic is playing. Reset on hero switch, the same
  // guard `voicePulseSignal`/`galaxyHistory` already apply, so a
  // transition never carries over onto a newly selected hero.
  const [bookTransitionBookId, setBookTransitionBookId] = useState<string | null>(null);

  useEffect(() => {
    setBookTransitionBookId(null);
  }, [selectedCharacter?.id]);

  function handleEnterStory(bookId: string) {
    setBookTransitionBookId(bookId);
  }

  function handleBookTransitionComplete(bookId: string) {
    if (selectedCharacter) {
      // v3.9.0 (Task 7, "Smooth Return"). Remembers which hero
      // invited the learner into this Book, read back by Story
      // Studio's own Return action -- see `storybookSession.ts`.
      setStorybookReturnHero(bookId, selectedCharacter.id);
    }
    // v3.9.0 (Task 3, "Living Storybook Cover"). The cinematic itself
    // already ended with "Story Forge appears" -- landing the learner
    // on a second, redundant cover-open click would feel like the
    // cinematic hadn't actually finished. Marking it opened here, not
    // inside Story Studio, keeps that decision at the one call site
    // that actually knows a transition just played.
    markStorybookOpened(bookId);
    setBookTransitionBookId(null);
    // v4.38.1 -- "Open Story in Story Forge" follows the Contextual
    // Writing contract: hand the book to Story Forge's writing
    // resolver so the learner lands in the exact chapter (or the
    // Book page when no chapters exist) -- never the Mission Control
    // landing, never Story Vision.
    setPendingWrite(bookId);
    selectEntity(bookId);
    setActiveSection("stories");
  }

  // v3.9.1 -- "Direct Story Forge Entry". This hero's own Books, read
  // straight off real `Book.primary_characters` Canon data (never
  // fabricated) -- drives the three-state `StoryForgeEntry` card at
  // the top of the Stories tab (Task 1+3). Recomputed from the same
  // `storyAppearances`/`entities` this component already loads, so no
  // extra network fetch.
  const heroStories: HeroStory[] = useMemo(() => {
    if (!selectedCharacter) {
      return [];
    }

    return getHeroStories(selectedCharacter, storyAppearances, entities);
  }, [selectedCharacter, storyAppearances, entities]);

  // v3.9.1 (Task 2 + "Transition"). `null` means no cinematic is
  // playing -- mirrors `bookTransitionBookId` above, just for the
  // Stories tab's own, deliberately shorter "navigation transition"
  // rather than the Hero Command Deck's "Story Invitation" cinematic.
  // `bookId` is only present for the "open an existing story" path;
  // "create a new story" has no Book yet.
  const [quickTransitionTarget, setQuickTransitionTarget] = useState<{
    action: "create" | "open";
    bookId?: string;
  } | null>(null);

  useEffect(() => {
    setQuickTransitionTarget(null);
  }, [selectedCharacter?.id]);

  function handleQuickCreateStory() {
    setQuickTransitionTarget({ action: "create" });
  }

  function handleQuickOpenStory(bookId: string) {
    setQuickTransitionTarget({ action: "open", bookId });
  }

  function handleQuickTransitionComplete() {
    const target = quickTransitionTarget;
    setQuickTransitionTarget(null);

    if (!target || !selectedCharacter) {
      return;
    }

    // v3.9.1 (Task 4, "Preserve Return Navigation"). Set regardless of
    // which of the two paths below fires -- both leave the hero's own
    // Stories tab for Story Forge, so both need "Back to <Hero>" to
    // restore it. Consumed once, on arrival back at this hero -- see
    // the `[selectedCharacter?.id]` reset effect below.
    markReturnToStoriesTab(selectedCharacter.id);

    if (target.action === "open" && target.bookId) {
      // Same "who invited the learner" bookkeeping v3.9.0's Story
      // Invitation flow already does (`handleBookTransitionComplete`
      // above) -- and the same "skip the cover, it's redundant"
      // reasoning: a learner who deliberately picked this story from
      // their own Stories tab already knows what they're opening.
      setStorybookReturnHero(target.bookId, selectedCharacter.id);
      markStorybookOpened(target.bookId);
      // v4.39.2 -- the Stories tab's "Continue Writing" is the same
      // promise as the Story Invitation path (v4.38.1): hand the book
      // to Story Forge's writing resolver so the learner lands in the
      // exact chapter's writing workspace -- never Mission Control.
      // This path was missed when v4.38.1 fixed the invitation path.
      setPendingWrite(target.bookId);
      selectEntity(target.bookId);
    } else if (target.action === "create") {
      onCreateStoryForHero?.(selectedCharacter);
    }

    setActiveSection("stories");
  }

  // v1.26.0 -- "Cinematic Hero Experience". The subset of readiness
  // dimensions worth surfacing by default (section 12.4's "summary +
  // missing or blocked items + next action") -- everything else only
  // shows once "Show all 14" is toggled.
  const readinessAttention = useMemo(() => {
    if (!readiness) {
      return [];
    }

    return readiness.dimensions.filter(
      (dimension) => dimension.status === "missing" || dimension.status === "in_progress",
    );
  }, [readiness]);

    // v1.25.0 -- "Hero Intelligence Center". Character Intelligence
  // (PRD section 15): a deterministic, rules-based insight list --
  // never a model call -- cross-referencing bonds/story/artwork/voice/
  // curriculum data already resolved above. See
  // getCharacterIntelligence().
  const intelligence = useMemo(() => {
    if (!selectedCharacter) {
      return [];
    }

    return getCharacterIntelligence({
      entity: selectedCharacter,
      bonds,
      storyAppearances,
      lessonAppearances,
      artworks,
      voiceLines,
    });
  }, [selectedCharacter, bonds, storyAppearances, lessonAppearances, artworks, voiceLines]);

  // v0.62.0 -- "Living Galaxy". A monotonically increasing counter,
  // bumped every time the Hero's "Hear {name}" control fires -- the
  // Relationship Galaxy watches it and plays a single ripple from
  // its center node in response. Reset on character switch so a
  // pulse from the *previous* hero never replays against the newly
  // selected one (the center node's own key changes on switch, so
  // without this reset a stale nonzero signal would immediately
  // retrigger the ripple on the freshly mounted node).
  const [voicePulseSignal, setVoicePulseSignal] = useState(0);

  useEffect(() => {
    setVoicePulseSignal(0);
  }, [selectedCharacter?.id]);

  function handleVoiceLineTriggered() {
    setVoicePulseSignal((previous) => previous + 1);
  }

  // v0.62.2 -- "Living Galaxy" shipped click-to-switch-hero with no
  // way back: a user who clicked a neighbor node into a character
  // with zero relationships of their own had no path back to where
  // they started short of re-finding them in the casting grid. A
  // small back-stack, pushed to only when navigation happens *via
  // the galaxy* -- picking a character from the casting grid directly
  // is a deliberate fresh start and clears it, the same distinction a
  // browser's own back button makes between following a link and
  // typing a new URL.
  const [galaxyHistory, setGalaxyHistory] = useState<string[]>([]);

  function handleGalaxyNavigate(entityId: string) {
    if (selectedCharacter && selectedCharacter.id !== entityId) {
      setGalaxyHistory((previous) => [...previous, selectedCharacter.id]);
    }

    selectEntity(entityId);
  }

  function handleGalaxyBack() {
    setGalaxyHistory((previous) => {
      if (previous.length === 0) {
        return previous;
      }

      const next = previous.slice(0, -1);
      selectEntity(previous[previous.length - 1]);
      return next;
    });
  }

  const previousCharacterName =
    galaxyHistory.length > 0
      ? entitiesById.get(galaxyHistory[galaxyHistory.length - 1])?.name ??
        null
      : null;

  function openRef(entity: CanonEntity) {
    onOpenEntity?.(toNumeriaEntity(entity));
  }

  function RefChip({ entity }: { entity: CanonEntity }) {
    return (
      <button
        type="button"
        className="character-ref-chip"
        onClick={() => openRef(entity)}
        disabled={!onOpenEntity}
        title={onOpenEntity ? `Open ${entity.name}` : entity.name}
      >
        {entity.name}
      </button>
    );
  }

  // v1.26.0 -- one shared row renderer for both the default
  // "needs attention" list and the expanded, grouped 14-dimension
  // grid -- so the two views can never drift out of sync visually.
  function ReadinessItem({ dimension }: { dimension: ReadinessDimension }) {
    return (
      <li className="character-readiness-item">
        <div>
          <p className="character-readiness-label">{dimension.label}</p>
          <p className="character-readiness-detail">{dimension.detail}</p>
        </div>

        <span
          className={`character-readiness-status character-readiness-status-${dimension.status}`}
        >
          {dimension.status.replace("_", " ")}
        </span>
      </li>
    );
  }

  // v1.27.0 -- "Character Library Premium Experience". One
  // O(entities) scan (`buildLibraryEntityIndex`) shared by every
  // card, then one O(1)-lookup profile per character
  // (`buildLibraryCardProfile`) -- real 14-dimension Readiness, real
  // portrait status, real Book association, for the *whole* roster
  // at once, without the per-card `neighborData` fetch v1.26.0
  // declined this over. See characterProfile.ts for the full
  // reasoning.
  const libraryIndex = useMemo(
    () => buildLibraryEntityIndex(entities),
    [entities],
  );

  const libraryProfiles = useMemo(() => {
    const map = new Map<string, LibraryCardProfile>();

    for (const character of characters) {
      map.set(
        character.id,
        buildLibraryCardProfile(
          character,
          libraryIndex,
          usesSceneRelationships,
          entitiesById,
        ),
      );
    }

    return map;
  }, [characters, libraryIndex, usesSceneRelationships, entitiesById]);

  // v1.27.0 -- Readiness bucket a card falls into for the "Heroes /
  // Ready / In Progress / Draft" library summary and the Readiness
  // filter. Threshold picked and checked against this Canon's real
  // distribution during verification, not a round number chosen
  // first and worked backward from -- see
  // CHARACTER_LIBRARY_PREMIUM_EXPERIENCE.md.
  function readinessBucket(
    profile: LibraryCardProfile,
  ): "ready" | "in_progress" | "draft" {
    if (profile.readiness.totalCount === 0) {
      return "draft";
    }

    const ratio = profile.readiness.authoredCount / profile.readiness.totalCount;

    if (ratio >= 0.7) {
      return "ready";
    }

    return ratio > 0 ? "in_progress" : "draft";
  }

  const libraryCounts = useMemo(() => {
    let ready = 0;
    let inProgress = 0;
    let draft = 0;

    for (const character of characters) {
      const profile = libraryProfiles.get(character.id);

      if (!profile) {
        continue;
      }

      const bucket = readinessBucket(profile);

      if (bucket === "ready") {
        ready += 1;
      } else if (bucket === "in_progress") {
        inProgress += 1;
      } else {
        draft += 1;
      }
    }

    return { total: characters.length, ready, inProgress, draft };
  }, [characters, libraryProfiles]);

  // v1.25.0 -- Library redesign: real role options, derived from
  // whatever roles are actually authored across the real roster,
  // never a fixed invented list.
  const roleOptions = useMemo(() => {
    const roles = new Set<string>();

    for (const character of characters) {
      roles.add(readText(character, "role", "Canon Hero"));
    }

    return Array.from(roles).sort((a, b) => a.localeCompare(b));
  }, [characters]);

  const visibleCharacters = useMemo(() => {
    const query = librarySearch.trim().toLowerCase();

    const filtered = characters.filter((character) => {
      const matchesQuery =
        query.length === 0 ||
        character.name.toLowerCase().includes(query);

      const matchesRole =
        libraryRole === "all" ||
        readText(character, "role", "Canon Hero") === libraryRole;

      const profile = libraryProfiles.get(character.id);

      const matchesReadiness =
        libraryReadinessFilter === "all" ||
        (profile && readinessBucket(profile) === libraryReadinessFilter);

      const matchesPublished =
        libraryPublishedFilter === "all" ||
        (profile &&
          (libraryPublishedFilter === "published"
            ? profile.portrait.status === "published"
            : profile.portrait.status !== "published"));

      // v2.1.1 -- "Universe filters consolidated into a compact
      // toolbar." Resolved via the exact `resolveUniverseIdentity()`
      // the starfield itself renders from, so this filter can never
      // disagree with which galaxy a star actually appears in.
      const matchesGalaxy =
        libraryGalaxyFilter === "all" ||
        resolveUniverseIdentity(character).galaxy === libraryGalaxyFilter;

      return (
        matchesQuery &&
        matchesRole &&
        matchesReadiness &&
        matchesPublished &&
        matchesGalaxy
      );
    });

    if (librarySort === "name") {
      return filtered.sort((a, b) => a.name.localeCompare(b.name));
    }

    return filtered.sort((a, b) => {
      const aProfile = libraryProfiles.get(a.id);
      const bProfile = libraryProfiles.get(b.id);
      const aRatio = aProfile
        ? aProfile.readiness.authoredCount / aProfile.readiness.totalCount
        : 0;
      const bRatio = bProfile
        ? bProfile.readiness.authoredCount / bProfile.readiness.totalCount
        : 0;
      return bRatio - aRatio;
    });
  }, [
    characters,
    librarySearch,
    libraryRole,
    librarySort,
    libraryReadinessFilter,
    libraryPublishedFilter,
    libraryGalaxyFilter,
    libraryProfiles,
  ]);

  // v2.0.0 -- "Search darkens the universe... only the match remains
  // illuminated." Reuses the exact filter result Studio View's own
  // grid already computes (`visibleCharacters`) rather than a second,
  // parallel filter implementation for Universe View -- one set of
  // filters drives both views' "what's highlighted" logic.
  const highlightedIds = useMemo(
    () => new Set(visibleCharacters.map((character) => character.id)),
    [visibleCharacters],
  );

  const libraryFiltersActive =
    librarySearch.trim().length > 0 ||
    libraryRole !== "all" ||
    libraryReadinessFilter !== "all" ||
    libraryPublishedFilter !== "all" ||
    libraryGalaxyFilter !== "all";

  // v2.1.0 -- "The Hero Command Deck overlays beside the character,
  // not on top of it... the universe remains visible in the
  // background." When Universe View has a selection, dock the Hero
  // Command Deck as a second CSS grid column next to the starfield
  // instead of letting it stack full-width below (the v2.0.0/Studio
  // View layout) -- the person never navigates away from the sky, so
  // spatial context (which galaxy, which stars, the camera focus) is
  // never lost. A pure layout change: no JSX restructuring of the
  // large existing Hero Command Deck tree below, just a modifier class
  // on the shared grid parent (`.character-studio`, `.character-studio-
  // canvas` already has `min-width: 0` / `max-width: 100%` protections
  // from v1.25.0, confirmed safe for this before implementing).
  const isUniverseDocked = libraryView === "universe" && Boolean(selectedCharacter);

  // v2.1.1 -- "The Elegant Universe Refinement". "The universe is the
  // experience. Character information should appear only when
  // requested." Universe View now renders a compact toolbar + full-
  // bleed canvas + contextual inspector instead of the stacked
  // Library header/toggle/filters block and the full inline Hero
  // Command Deck -- both of which stay reserved for Studio View,
  // where "search/filter/sort/readiness management/bulk authoring"
  // genuinely needs them.
  const isUniverseView = libraryView === "universe";

  // v2.1.1 -- precomputed once, outside the `!isUniverseView` JSX
  // branch below, so the Studio View toggle buttons inside that
  // branch don't re-compare `libraryView` directly -- TypeScript's
  // control-flow narrowing (correctly) treats `libraryView` as
  // narrowed to `"studio"` inside `{!isUniverseView && (...)}`, which
  // would make a second `libraryView === "universe"` comparison a
  // real type error (comparing two non-overlapping literal types),
  // not a false positive.
  const isUniverseViewActive = isUniverseView;
  const isStudioViewActive = libraryView === "studio";

  const galaxyFilterOptions = (Object.keys(GALAXY_LABELS) as UniverseGalaxyKey[]).sort(
    (a, b) => GALAXY_LABELS[a].localeCompare(GALAXY_LABELS[b]),
  );

  return (
    <div
      className={[
        "character-studio",
        isUniverseDocked ? "character-studio--universe-docked" : "",
        isUniverseView ? "character-studio--universe-view" : "",
        isUniverseView && focusMode ? "character-studio--focus-mode" : "",
      ]
        .filter(Boolean)
        .join(" ")}
    >
      <section
        className={[
          "character-library-casting",
          isUniverseView ? "character-library-casting--universe" : "",
        ]
          .filter(Boolean)
          .join(" ")}
      >
        {/* v2.1.1 -- "The universe is the experience. Character
         * information should appear only when requested." The full
         * Library header (eyebrow/title/counts/Forge Hero), the
         * Universe/Studio toggle, and the full filter row now render
         * ONLY in Studio View -- "Full Library filtering interface
         * ... stays available only in Studio View, not duplicated
         * above the universe." Universe View gets its own compact
         * toolbar below instead. `libraryHeaderRef`'s scroll target
         * (v1.27.1's Back to Character Library) is therefore only
         * ever a Studio View destination now -- consistent with the
         * Back to Character Library button itself only rendering in
         * the Studio View branch of `<main>` below. */}
        {!isUniverseView && (
          <>
            <header
              ref={libraryHeaderRef}
              id="character-library-header"
              className="character-library-casting-header"
              tabIndex={-1}
            >
              <div>
                <p className="character-studio-eyebrow">
                  HERO INTELLIGENCE CENTER
                </p>

                {/* v3.8.0 -- "Living Hero Experience" (Task 10, "The
                 * Hall of Heroes"). The PRD asks to "elevate the
                 * Character Library into the Hall of Heroes" --
                 * renamed here as the honest version of that ask:
                 * same real roster, same real grid, a name and framing
                 * that reads as a gallery of legendary guardians
                 * rather than a management screen. The ambient motion
                 * that makes the cards themselves feel alive lives in
                 * CharacterLibraryCard.tsx/.css. */}
                <h2>Hall of Heroes</h2>

                <p>Walk the gallery of legendary mathematical guardians.</p>

                <p className="character-library-summary">
                  {libraryCounts.total} Heroes · {libraryCounts.ready} Ready ·{" "}
                  {libraryCounts.inProgress} In Progress ·{" "}
                  {libraryCounts.draft} Draft
                </p>
              </div>

              <Button onClick={onCreateCharacter}>
                <Icon name="sparkle" size={15} />
                Forge Hero
              </Button>
            </header>

            <div
              className="character-library-view-toggle"
              role="group"
              aria-label="Character Library view"
            >
              <button
                type="button"
                className={
                  isUniverseViewActive
                    ? "character-library-view-toggle-button character-library-view-toggle-button-active"
                    : "character-library-view-toggle-button"
                }
                aria-pressed={isUniverseViewActive}
                onClick={() => setLibraryView("universe")}
              >
                <Icon name="canon" size={14} />
                Universe View
              </button>

              <button
                type="button"
                className={
                  isStudioViewActive
                    ? "character-library-view-toggle-button character-library-view-toggle-button-active"
                    : "character-library-view-toggle-button"
                }
                aria-pressed={isStudioViewActive}
                onClick={() => setLibraryView("studio")}
              >
                <Icon name="relationships" size={14} />
                Studio View
              </button>
            </div>

            <div className="character-library-filters">
              <input
                type="search"
                className="character-library-search"
                placeholder="Search heroes by name..."
                value={librarySearch}
                onChange={(event) => setLibrarySearch(event.target.value)}
                aria-label="Search heroes by name"
              />

              <select
                className="character-library-select"
                value={libraryRole}
                onChange={(event) => setLibraryRole(event.target.value)}
                aria-label="Filter heroes by role"
              >
                <option value="all">All roles</option>
                {roleOptions.map((role) => (
                  <option key={role} value={role}>
                    {role}
                  </option>
                ))}
              </select>

              <select
                className="character-library-select"
                value={libraryReadinessFilter}
                onChange={(event) =>
                  setLibraryReadinessFilter(
                    event.target.value as
                      | "all"
                      | "ready"
                      | "in_progress"
                      | "draft",
                  )
                }
                aria-label="Filter heroes by readiness"
              >
                <option value="all">All readiness</option>
                <option value="ready">Ready</option>
                <option value="in_progress">In progress</option>
                <option value="draft">Draft</option>
              </select>

              <select
                className="character-library-select"
                value={libraryPublishedFilter}
                onChange={(event) =>
                  setLibraryPublishedFilter(
                    event.target.value as "all" | "published" | "pending",
                  )
                }
                aria-label="Filter heroes by portrait publication"
              >
                <option value="all">All portraits</option>
                <option value="published">Published portrait</option>
                <option value="pending">Portrait pending</option>
              </select>

              <select
                className="character-library-select"
                value={librarySort}
                onChange={(event) =>
                  setLibrarySort(event.target.value as "name" | "readiness")
                }
                aria-label="Sort heroes"
              >
                <option value="name">Sort: Name</option>
                <option value="readiness">Sort: Readiness</option>
              </select>
            </div>
          </>
        )}

        {/* v2.1.1 -- the compact Universe toolbar: "Left: back
         * control, title, muted hero count. Center: search + galaxy
         * filter. Right: voice toggle, display options, Forge Hero."
         * The back control switches to Studio View -- the exact
         * "Character Library" surface the removed heavy bar used to
         * scroll back to -- rather than scrolling within a header
         * that no longer renders here. The voice greetings toggle is
         * declined from this toolbar and stays inside
         * `CharacterUniverse.tsx` (it already lives beside the
         * starfield it controls; lifting it here would need a state-
         * lifting refactor this pass doesn't need). Focus Mode's own
         * toggle lives here since it's a toolbar-level control. */}
        {isUniverseView && (
          <div className="universe-compact-toolbar">
            <div className="universe-compact-toolbar-left">
              <button
                type="button"
                className="universe-compact-toolbar-back"
                onClick={() => setLibraryView("studio")}
              >
                <span aria-hidden="true">&larr;</span>
                Library
              </button>

              <h2 className="universe-compact-toolbar-title">
                Character Universe
              </h2>

              <span className="universe-compact-toolbar-count">
                {libraryCounts.total} heroes
              </span>
            </div>

            <div className="universe-compact-toolbar-center">
              <input
                type="search"
                className="universe-compact-toolbar-search"
                placeholder="Search heroes by name..."
                value={librarySearch}
                onChange={(event) => setLibrarySearch(event.target.value)}
                aria-label="Search heroes by name"
              />

              <select
                className="universe-compact-toolbar-select"
                value={libraryGalaxyFilter}
                onChange={(event) =>
                  setLibraryGalaxyFilter(
                    event.target.value as UniverseGalaxyKey | "all",
                  )
                }
                aria-label="Filter heroes by galaxy"
              >
                <option value="all">All galaxies</option>
                {galaxyFilterOptions.map((galaxyKey) => (
                  <option key={galaxyKey} value={galaxyKey}>
                    {GALAXY_LABELS[galaxyKey]}
                  </option>
                ))}
              </select>
            </div>

            <div className="universe-compact-toolbar-right">
              <button
                type="button"
                className={
                  focusMode
                    ? "universe-compact-toolbar-focus universe-compact-toolbar-focus-active"
                    : "universe-compact-toolbar-focus"
                }
                aria-pressed={focusMode}
                onClick={() => setFocusMode((current) => !current)}
              >
                <Icon name="canon" size={14} />
                {focusMode ? "Exit Focus" : "Focus Universe"}
              </button>

              <Button onClick={onCreateCharacter}>
                <Icon name="sparkle" size={15} />
                Forge Hero
              </Button>
            </div>
          </div>
        )}

        {libraryView === "universe" ? (
          // v2.0.0 -- "The Living Mathematical Universe" -- the new
          // default. `characters` (the full roster) always renders as
          // stars; `highlightedIds`/`libraryFiltersActive` (the same
          // filters Studio View's grid uses) drive dimming, not a
          // second filtered list, so the two views can never disagree
          // about what currently matches.
          <CharacterUniverse
            characters={characters}
            libraryProfiles={libraryProfiles}
            libraryIndex={libraryIndex}
            selectedCharacterId={selectedCharacter?.id ?? null}
            highlightedIds={highlightedIds}
            filtersActive={libraryFiltersActive}
            onSelectCharacter={handleSelectCharacter}
          />
        ) : (
          /* v1.27.0 -- "Character Library Premium Experience": the
           * casting-room grid renders `CharacterLibraryCard`, an
           * artwork-first card built from `libraryProfiles` (real
           * per-character Readiness, portrait status, Book
           * association). Only 2 characters in this Canon
           * (Delta, Captain Integral) have a real published portrait
           * behind them today -- see characterProfile.ts's
           * `resolveLibraryPortrait()` for why, and
           * CHARACTER_LIBRARY_PREMIUM_EXPERIENCE.md for the full
           * finding -- every other card shows the same honest
           * GeometricAvatar placeholder the Library has always used,
           * now differentiated by a real pending-state label instead
           * of looking identical to "nothing started yet." v2.0.0 --
           * unchanged, kept as Studio View. */
          <>
            {visibleCharacters.length === 0 ? (
              <CharacterEmptyState
                title="No heroes match this search"
                description="Try a different name, or clear the role, readiness, and portrait filters -- the full roster is still here."
                actions={
                  <Button
                    variant="secondary"
                    onClick={() => {
                      setLibrarySearch("");
                      setLibraryRole("all");
                      setLibraryReadinessFilter("all");
                      setLibraryPublishedFilter("all");
                    }}
                  >
                    Clear filters
                  </Button>
                }
              />
            ) : (
              <div className="character-library-grid">
                {visibleCharacters.map((character) => {
                  const profile = libraryProfiles.get(character.id);

                  if (!profile) {
                    return null;
                  }

                  const selected = selectedCharacter?.id === character.id;
                  const charAccent = getEntityAccent(character);

                  return (
                    <CharacterLibraryCard
                      key={character.id}
                      character={character}
                      profile={profile}
                      accent={charAccent}
                      selected={selected}
                      onSelect={() => handleSelectCharacter(character.id)}
                      onQuickArtworkAction={() =>
                        handleQuickArtwork(character.id)
                      }
                    />
                  );
                })}
              </div>
            )}
          </>
        )}
      </section>

      <main
        className={
          isUniverseView
            ? "character-studio-canvas character-studio-canvas--inspector"
            : "character-studio-canvas"
        }
      >
        {isUniverseView ? (
          // v2.1.1 -- "Convert Hero Command Deck into a contextual
          // right-side inspector appearing after star selection." The
          // full Hero Command Deck below (readiness, intelligence,
          // tabs) is now reserved exclusively for Studio View --
          // reached only through "Open Hero Studio" or the toolbar's
          // "Library" control -- never rendered inline under the
          // universe again.
          <UniverseHeroInspector
            character={selectedCharacter}
            profile={
              selectedCharacter
                ? libraryProfiles.get(selectedCharacter.id) ?? null
                : null
            }
            onOpenStudio={() => {
              pendingScrollTarget.current = "hero";
              setLibraryView("studio");
            }}
            onArtwork={() => {
              setActiveTab("artwork");
              pendingScrollTarget.current = "hero";
              setLibraryView("studio");
            }}
            onRelationships={() => {
              setActiveTab("relationships");
              pendingScrollTarget.current = "hero";
              setLibraryView("studio");
            }}
            onMore={() => {
              pendingScrollTarget.current = "hero";
              setLibraryView("studio");
            }}
          />
        ) : selectedCharacter &&
          completeness &&
          powerSummary &&
          animationCompleteness &&
          readiness ? (
          <>
            {/* v1.27.1 -- "Character Navigation & Context Preservation".
             * Back to Character Library: persistent once a hero is
             * selected, smooth-scrolls to the library header rather
             * than requiring the user to scroll all the way back up
             * manually (section "Back to Library"). */}
            <button
              type="button"
              className="character-back-to-library"
              onClick={() => scrollAndFocus(libraryHeaderRef.current)}
            >
              <span aria-hidden="true">&larr;</span>
              Back to Hall of Heroes
            </button>

            {/* v1.27.1 -- the Hero Command Deck's navigation target:
             * `tabIndex={-1}` so a card click or keyboard activation
             * can move real focus here without adding it to the
             * page's Tab order, and `character-panel--arriving`
             * toggles on for ~700ms after every fresh selection
             * (section "Hero Command Deck Arrival Animation"). */}
            <div
              ref={heroSectionRef}
              id="hero-command-deck"
              tabIndex={-1}
              className={[
                "character-hero-arrival-target",
                heroArriving ? "character-panel--arriving" : "",
              ]
                .filter(Boolean)
                .join(" ")}
            >
              <HeroBanner
                key={selectedCharacter.id}
                character={selectedCharacter}
                readiness={readiness}
                powerSummary={powerSummary}
                canonRelationshipCount={
                  neighborData?.relationships.length ?? 0
                }
                storyCount={storyAppearances.length}
                lessonCount={lessonAppearances.length}
                artworkCount={artworks.length}
                animationAuthoredCount={animationCompleteness.authoredCount}
                animationTotalCount={animationCompleteness.totalCount}
                primaryBook={primaryBook}
                portraitArtwork={portraitArtwork}
                portraitLifecycle={portraitLifecycle}
                artworks={artworks}
                heroMathematicalSignature={heroMathematicalSignature}
                heroTimeline={heroTimeline}
                voiceProfile={voiceProfile}
                primaryVoiceLine={primaryVoiceLine}
                onAddRelationship={onAddRelationship}
                onForgeHero={onCreateCharacter}
                onNavigateTab={handleNavigateTab}
                onVoiceLineTriggered={handleVoiceLineTriggered}
                onReplayIntroduction={() => setShowHeroIntroduction(true)}
                onEnterStory={handleEnterStory}
              />

              {/* v7.0.0 -- "Numeria Navigates You": the One
                  Button Rule. This card used to sit next to
                  `WhatsNextCard`'s own single-button recommendation --
                  two cards, each with a clickable primary-looking
                  action, on the same screen. `WhatsNextCard` no
                  longer mounts here; this card is now the Hero
                  Command Deck's only mission-control surface, with
                  exactly one primary action (sourced from the fuller
                  11-step ladder, a strictly richer signal than
                  `WhatsNextCard`'s own 3-step `resolveHeroWorkflow()`)
                  and the full step-by-step plan collapsed behind a
                  "See full plan" disclosure. See
                  `ProductionMissionCard.tsx` for the full reasoning. */}
              {productionLadder && (
                <ProductionMissionCard
                  ladder={productionLadder}
                  onStepClick={(section) => setActiveSection(section)}
                  lastActivity={resolveCharacterLastActivity(
                    selectedCharacter.id,
                    entities,
                  )}
                />
              )}

              {/* v4.33.0 -- the hero's governed Presence: the
                  definitive identity reference every other surface
                  resolves from. Authored Canon, never generated. */}
              {(() => {
                const presence = resolveCharacterPresence(selectedCharacter);
                if (!presence) return null;
                return (
                  <section className="character-presence-card">
                    <span className="character-presence-kicker">
                      Character Presence
                    </span>
                    {presence.greeting && (
                      <blockquote className="character-presence-greeting">
                        “{presence.greeting}”
                      </blockquote>
                    )}
                    <dl className="character-presence-grid">
                      {presence.signaturePhrase && (
                        <div>
                          <dt>Signature phrase</dt>
                          <dd>“{presence.signaturePhrase}”</dd>
                        </div>
                      )}
                      {presence.motto && (
                        <div>
                          <dt>Motto</dt>
                          <dd>{presence.motto}</dd>
                        </div>
                      )}
                      {presence.coreBelief && (
                        <div>
                          <dt>Core belief</dt>
                          <dd>{presence.coreBelief}</dd>
                        </div>
                      )}
                      {/* v4.34.0 -- the hero's governed home place
                          (Location.guardian / primary_resident). */}
                      {(() => {
                        const home = resolveHeroHome(
                          selectedCharacter,
                          entities,
                        );
                        if (!home) return null;
                        return (
                          <div>
                            <dt>Home</dt>
                            <dd>{home.name}</dd>
                          </div>
                        );
                      })()}
                    </dl>
                  </section>
                );
              })()}

              {/* v3.7.0 -- "Hero Signature Portrait System" (Task 5).
               * Plays once per hero (see `hasSeenHeroIntroduction()`
               * above); the Hero Command Deck rendered above is still
               * mounted underneath so its layout/data are ready the
               * instant the overlay completes, but this overlay sits
               * on top and intercepts interaction until then --
               * "only after the introduction does the Hero Command
               * Deck become interactive." */}
              {showHeroIntroduction && selectedCharacter && (
                <HeroIntroduction
                  character={selectedCharacter}
                  portraitArtwork={portraitArtwork}
                  voiceProfile={voiceProfile}
                  primaryVoiceLine={primaryVoiceLine}
                  heroMathematicalSignature={heroMathematicalSignature}
                  onComplete={() => setShowHeroIntroduction(false)}
                />
              )}

              {/* v3.9.0 -- "Hero Storybook Entry" (Task 2). Sits above
               * everything (fixed, full-viewport -- see
               * `.book-transition-overlay`), so it plays over the
               * whole Command Deck rather than being clipped to this
               * panel. */}
              {bookTransitionBookId && selectedCharacter && (
                <BookTransition
                  character={selectedCharacter}
                  bookId={bookTransitionBookId}
                  bookTitle={
                    entities.find((entity) => entity.id === bookTransitionBookId)?.name ||
                    "this story"
                  }
                  heroMathematicalSignature={heroMathematicalSignature}
                  portraitPath={
                    (portraitArtwork && portraitArtwork.imagePath) ||
                    readText(selectedCharacter, "portrait_path", "")
                  }
                  onComplete={handleBookTransitionComplete}
                />
              )}

              {/* v3.9.1 -- "Direct Story Forge Entry" (Task 2 +
               * "Transition"). Same full-viewport overlay placement as
               * `BookTransition` above, deliberately much briefer --
               * see `QuickStoryTransition.tsx`'s own doc comment for
               * why this is a distinct component rather than reusing
               * `BookTransition`. */}
              {quickTransitionTarget && selectedCharacter && (
                <QuickStoryTransition
                  character={selectedCharacter}
                  onComplete={handleQuickTransitionComplete}
                />
              )}
            </div>

            {/* v1.25.0 -- "Hero Intelligence Center" tab navigation.
             * Local component state, reset per hero -- see the
             * `activeTab` note above for why there's no URL deep
             * link yet. v1.27.1 -- every tab button now routes
             * through `handleNavigateTab` so switching sections also
             * transports the viewport to the destination (section
             * "Every Command Deck Action" -- "no exceptions"). */}
            <nav className="character-tab-nav" aria-label="Hero sections">
              {TAB_ORDER.map((tab) => {
                let count: string | number | null = null;

                if (tab.key === "relationships") {
                  count = neighborData?.relationships.length ?? 0;
                } else if (tab.key === "stories") {
                  count = storyAppearances.length;
                } else if (tab.key === "learning") {
                  count = lessonAppearances.length;
                } else if (tab.key === "voice") {
                  count = voiceLines.length;
                } else if (tab.key === "artwork") {
                  count = artworks.length;
                } else if (tab.key === "animation") {
                  count = `${animationCompleteness.authoredCount}/${animationCompleteness.totalCount}`;
                }

                return (
                  <button
                    key={tab.key}
                    type="button"
                    className={[
                      "character-tab-button",
                      activeTab === tab.key ? "active" : "",
                    ]
                      .filter(Boolean)
                      .join(" ")}
                    aria-current={activeTab === tab.key ? "true" : undefined}
                    onClick={() => handleNavigateTab(tab.key)}
                  >
                    <Icon name={tab.icon} size={15} />
                    {tab.label}
                    {count !== null && (
                      <span className="character-tab-count">{count}</span>
                    )}
                  </button>
                );
              })}
            </nav>

            <div
              ref={tabPanelRef}
              id="character-tab-content"
              tabIndex={-1}
              className={[
                "character-tab-panel",
                tabArriving ? "character-panel--arriving" : "",
              ]
                .filter(Boolean)
                .join(" ")}
              key={activeTab}
            >
            {activeTab === "overview" && (
              <>
                <Card
                  title="Character Readiness"
                  description="14 real Canon dimensions, grouped -- authored fields, resolved graph participation, and published production assets, each checked directly against the real data."
                  action={
                    <Button
                      variant="secondary"
                      onClick={() => setReadinessExpanded((value) => !value)}
                    >
                      {readinessExpanded ? "Show summary" : "Show all 14"}
                    </Button>
                  }
                >
                  <div className="character-readiness-summary">
                    <ProgressRing
                      value={readiness.totalCount === 0 ? 0 : readiness.authoredCount / readiness.totalCount}
                      size={56}
                      accent={getEntityAccent(selectedCharacter)}
                    >
                      {readiness.authoredCount}/{readiness.totalCount}
                    </ProgressRing>

                    <div>
                      <p className="character-readiness-summary-headline">
                        {readiness.authoredCount} of {readiness.totalCount} ready
                      </p>
                      <p className="character-readiness-summary-detail">
                        {readinessAttention.length === 0
                          ? "Every dimension is authored, resolved, or published."
                          : `${readinessAttention.length} area${readinessAttention.length === 1 ? "" : "s"} need attention`}
                      </p>
                    </div>
                  </div>

                  {!readinessExpanded && readinessAttention.length > 0 && (
                    <ul className="character-readiness-list">
                      {readinessAttention.map((dimension) => (
                        <ReadinessItem key={dimension.key} dimension={dimension} />
                      ))}
                    </ul>
                  )}

                  {readinessExpanded && (
                    <div className="character-readiness-groups">
                      {READINESS_GROUP_ORDER.map((group) => (
                        <div key={group.key} className="character-readiness-group">
                          <h4>{group.label}</h4>
                          <ul className="character-readiness-list">
                            {readiness.dimensions
                              .filter((dimension) => dimension.group === group.key)
                              .map((dimension) => (
                                <ReadinessItem key={dimension.key} dimension={dimension} />
                              ))}
                          </ul>
                        </div>
                      ))}
                    </div>
                  )}

                  {readiness.nextAction && (
                    <div className="character-readiness-next-action">
                      <strong>Next recommended action</strong>
                      <p>
                        {readiness.nextAction.label} -- {readiness.nextAction.detail}
                      </p>
                    </div>
                  )}
                </Card>

                <Card
                  title="Character Intelligence"
                  description="Deterministic, rules-based signals -- every one a real cross-reference over this hero's own data, never a fabricated claim about personality, quality, or popularity."
                >
                  {intelligence.length === 0 ? (
                    <CharacterEmptyState
                      title="No intelligence signals right now"
                      description="Everything cross-checked against this hero's data is consistent."
                    />
                  ) : (
                    <ul className="character-intelligence-list">
                      {intelligence.map((insight) => (
                        <li
                          key={insight.id}
                          className={`character-intelligence-item character-intelligence-severity-${insight.severity}`}
                        >
                          <span className="character-intelligence-category">
                            {insight.category}
                          </span>

                          <p className="character-intelligence-observation">
                            {insight.observation}
                          </p>
                          <p className="character-intelligence-reason">
                            {insight.reason}
                          </p>
                          <Button
                            variant="secondary"
                            onClick={() => setActiveTab(insight.actionTab)}
                          >
                            {insight.actionLabel}
                          </Button>
                        </li>
                      ))}
                    </ul>
                  )}
                </Card>

                <section className="character-detail-grid">
                  <Card
                    id="character-power"
                    title="Mathematical Power"
                    description="The mathematical ability this hero embodies."
                    emphasis="featured"
                  >
                    {powerSummary.hasContent ? (
                      <>
                        <p>{powerSummary.headline}</p>

                        {powerSummary.abilities.length > 0 && (
                          <ul className="character-ability-list">
                            {powerSummary.abilities.map((ability) => (
                              <li key={ability}>{ability}</li>
                            ))}
                          </ul>
                        )}
                      </>
                    ) : (
                      <p>{powerSummary.headline}</p>
                    )}
                  </Card>

                  <Card
                    title="Educational Mission"
                    description="What learners should understand after meeting this hero."
                  >
                    <p>
                      {readText(
                        selectedCharacter,
                        "educational_mission",
                        readText(
                          selectedCharacter,
                          "educationalMission",
                          "No educational mission has been documented yet.",
                        ),
                      )}
                    </p>

                    {readStringList(selectedCharacter, "teaching_objectives")
                      .length > 0 && (
                      <ul className="character-ability-list">
                        {readStringList(
                          selectedCharacter,
                          "teaching_objectives",
                        ).map((objective) => (
                          <li key={objective}>{objective}</li>
                        ))}
                      </ul>
                    )}
                  </Card>

                  <Card
                    title="Personality"
                    description="Traits that shape this hero's voice and behavior."
                  >
                    <div className="character-trait-list">
                      {readStringList(selectedCharacter, "personality").map(
                        (trait) => (
                          <Badge key={trait}>{trait}</Badge>
                        ),
                      )}
                    </div>
                  </Card>

                  <Card
                    title="Visual Identity"
                    description="The artistic direction for this hero."
                  >
                    <p>
                      {readText(
                        selectedCharacter,
                        "artwork_prompt",
                        "No artwork prompt has been documented yet.",
                      )}
                    </p>
                  </Card>
                </section>
              </>
            )}

            {activeTab === "identity" && selectedCharacter && (
              <HeroIdentityStudio
                key={selectedCharacter.id}
                hero={selectedCharacter}
                entities={entities}
                onSaved={() => void refreshStudio(selectedCharacter.id)}
              />
            )}

            {activeTab === "dna" && selectedCharacter && (
              // v2.7.1 -- "Character DNA Studio UI". Self-contained:
              // resolves its own DNA record for `selectedCharacter.id`
              // via `/api/character-dna`, same "dumb view / smart
              // container" pattern as `ArtworkTakeStudioPanel`.
              <CharacterDnaPanel
                key={selectedCharacter.id}
                characterId={selectedCharacter.id}
                characterName={selectedCharacter.name}
                characterAccent={getEntityAccent(selectedCharacter)}
                onChanged={() => void refreshStudio()}
              />
            )}

            {activeTab === "relationships" && (
              <>
                <Card
                  id="character-bonds"
                  title="Character Bonds"
                  description="Narrative dynamics this hero shares with the rest of the Canon -- authored directly on the character, distinct from the formal Canon graph below."
                  action={
                    <Badge tone="brand">{bonds.length} bonds</Badge>
                  }
                >
                  {bonds.length === 0 ? (
                    <CharacterEmptyState
                      title="No Character Bonds authored"
                      description="Connect this hero to the wider Canon -- an authored bond is a narrative dynamic, distinct from the formal Canon graph below."
                      actions={
                        <Button variant="secondary" onClick={onAddRelationship}>
                          Forge Relationship
                        </Button>
                      }
                    />
                  ) : (
                    // v0.57 -- timeline instead of a stacked list: a dot
                    // + connecting rail per bond so the row of names
                    // reads at a glance, the narrative dynamic underneath
                    // each one rather than competing with it for
                    // attention.
                    <ul className="character-bond-timeline">
                      {bonds.map((bond) => (
                        <li
                          key={bond.characterId}
                          className="character-bond-timeline-item"
                        >
                          <span
                            className="character-bond-timeline-marker"
                            aria-hidden="true"
                          />

                          <RefChip entity={bond.character} />

                          {bond.dynamic && <p>{bond.dynamic}</p>}
                        </li>
                      ))}
                    </ul>
                  )}
                </Card>

                <Card
                  id="character-relationship-galaxy"
                  title="Hero Relationship Galaxy"
                  description="Explore this hero's place in the living Numeria canon -- the formal Canon graph, distinct from the authored bonds above."
                  action={
                    <Badge tone="brand">
                      {neighborData?.relationships.length ?? 0}{" "}
                      relationships
                    </Badge>
                  }
                >
                  {neighborsLoading ? (
                    <p>Loading hero graph...</p>
                  ) : neighborsError ? (
                    <p className="inline-error">{neighborsError}</p>
                  ) : (
                    <RelationshipGraph
                      selectedEntity={selectedCharacter}
                      neighbors={neighborData?.neighbors ?? []}
                      relationships={neighborData?.relationships ?? []}
                      onSelectEntity={handleGalaxyNavigate}
                      voicePulseSignal={voicePulseSignal}
                      previousEntityName={previousCharacterName}
                      onNavigateBack={handleGalaxyBack}
                    />
                  )}
                </Card>
              </>
            )}

            {activeTab === "stories" && selectedCharacter && (
              <StoryForgeEntry
                character={selectedCharacter}
                stories={heroStories}
                onCreateStory={handleQuickCreateStory}
                onOpenStory={handleQuickOpenStory}
              />
            )}

            {activeTab === "stories" && (
              <Card
                id="character-story-participation"
                title="Story Participation"
                description="Scenes that feature this hero (FEATURES_CHARACTER, resolved from the Canon graph)."
                action={
                  <Badge tone="brand">
                    {storyAppearances.length} scenes
                  </Badge>
                }
              >
                {storyAppearances.length === 0 ? (
                  <CharacterEmptyState
                    title="No resolved Scene participation"
                    description="No FEATURES_CHARACTER relationship currently resolves this hero into a Scene. Once a Scene's participants list includes them, it will appear here automatically."
                  />
                ) : (
                  <>
                    <div className="character-chip-list">
                      {storyAppearances.map((scene) => (
                        <RefChip key={scene.id} entity={scene} />
                      ))}
                    </div>

                    {storyBeats.length > 0 && (
                      // v1.24.0 -- "Story Beat Timeline". Each Scene's own
                      // real, authored `narrative_beat` (the vision doc's
                      // "First Appearance / Discovery" mockup), never a
                      // separate invented sequence -- see
                      // `getCharacterStoryBeats()` in characterProfile.ts.
                      <ol className="character-story-beat-timeline">
                        {storyBeats.map((beat) => (
                          <li
                            key={beat.scene.id}
                            className="character-story-beat-item"
                          >
                            <span
                              className="character-story-beat-dot"
                              aria-hidden="true"
                            />

                            <span className="character-story-beat-label">
                              {beat.narrativeBeatLabel}
                            </span>

                            <RefChip entity={beat.scene} />
                          </li>
                        ))}
                      </ol>
                    )}
                  </>
                )}
              </Card>
            )}

            {activeTab === "learning" && (
              <Card
                id="character-lesson-participation"
                title="Lesson Participation"
                description="Lessons that reach this hero indirectly, through a Scene they already appear in (USES_SCENE -> FEATURES_CHARACTER)."
                action={
                  <Badge tone="brand">
                    {lessonAppearances.length} lessons
                  </Badge>
                }
              >
                {lessonAppearances.length === 0 ? (
                  <CharacterEmptyState
                    title="Not yet reached by any Lesson"
                    description="This resolves through USES_SCENE -> FEATURES_CHARACTER -- once a Lesson uses a Scene this hero appears in, it will appear here automatically."
                  />
                ) : (
                  <ul className="character-lesson-list">
                    {lessonAppearances.map(({ lesson, scene }) => (
                      <li key={lesson.id}>
                        <RefChip entity={lesson} />
                        <small>via {scene.name}</small>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            )}

            {activeTab === "voice" && (
              <>
                <Card
                  title="Voice Identity"
                  description="This hero's authored voice block, and how many VoiceLines/VoiceTakes exist behind it -- generated, approved, and published, resolved from the real Canon graph."
                >
                  {voiceProfile ? (
                    <dl className="character-voice-identity-grid">
                      {voiceProfile.archetype && (
                        <div className="character-voice-identity-field">
                          <dt>Archetype</dt>
                          <dd>{voiceProfile.archetype}</dd>
                        </div>
                      )}
                      {voiceProfile.ageImpression && (
                        <div className="character-voice-identity-field">
                          <dt>Age Impression</dt>
                          <dd>{voiceProfile.ageImpression}</dd>
                        </div>
                      )}
                      {voiceProfile.energy && (
                        <div className="character-voice-identity-field">
                          <dt>Energy</dt>
                          <dd>{voiceProfile.energy}</dd>
                        </div>
                      )}
                      {voiceProfile.pace && (
                        <div className="character-voice-identity-field">
                          <dt>Pace</dt>
                          <dd>{voiceProfile.pace}</dd>
                        </div>
                      )}
                      {voiceProfile.warmth && (
                        <div className="character-voice-identity-field">
                          <dt>Warmth</dt>
                          <dd>{voiceProfile.warmth}</dd>
                        </div>
                      )}
                    </dl>
                  ) : (
                    <CharacterEmptyState
                      title="No voice block authored"
                      description="This hero has no archetype, energy, pace, or warmth authored yet in the voice: block."
                      actions={
                        <Button
                          variant="secondary"
                          onClick={() => setShowVoiceAuthoring(true)}
                        >
                          Open Voice Authoring
                        </Button>
                      }
                    />
                  )}

                  <div className="character-voice-take-counts">
                    <Badge tone="neutral">
                      {voiceLines.length} line
                      {voiceLines.length === 1 ? "" : "s"} authored
                    </Badge>
                    <Badge tone="neutral">
                      {voiceTakeSummary.generatedCount} take
                      {voiceTakeSummary.generatedCount === 1 ? "" : "s"} generated
                    </Badge>
                    <Badge tone="warning">
                      {voiceTakeSummary.approvedCount} approved
                    </Badge>
                    <Badge tone="success">
                      {voiceTakeSummary.publishedCount} published
                    </Badge>
                  </div>
                </Card>

                <Card
                  title="Author Voice"
                  description="Edit this hero's voice identity, author VoiceLines, and generate/review/approve/publish audio takes -- v0.65.0's Canon Authoring Studio."
                  action={
                    <Button
                      variant="secondary"
                      onClick={() => setShowVoiceAuthoring((value) => !value)}
                    >
                      {showVoiceAuthoring ? "Hide" : "Open"}
                    </Button>
                  }
                >
                  {!showVoiceAuthoring && (
                    <p>
                      {voiceLines.length} voice line
                      {voiceLines.length === 1 ? "" : "s"} authored for{" "}
                      {selectedCharacter.name}.
                    </p>
                  )}
                </Card>

                {showVoiceAuthoring && (
                  <VoiceAuthoringPanel
                    key={selectedCharacter.id}
                    character={selectedCharacter}
                    voiceLines={voiceLines.map((line) => line.entity)}
                    onChanged={() => {
                      void refreshStudio();
                      void refreshNeighbors(selectedCharacter.id);
                    }}
                  />
                )}
              </>
            )}

            {activeTab === "artwork" && selectedArtworkId && selectedCharacter && (
              <ArtworkTakeStudioPanel
                key={selectedArtworkId}
                artworkId={selectedArtworkId}
                artworkName={
                  artworks.find((artwork) => artwork.entity.id === selectedArtworkId)
                    ?.entity.name ?? "Artwork"
                }
                characterId={selectedCharacter.id}
                characterName={selectedCharacter.name}
                category={
                  artworks.find((artwork) => artwork.entity.id === selectedArtworkId)
                    ?.category ?? ""
                }
                onClose={() => setSelectedArtworkId(null)}
                onChanged={() => void refreshStudio()}
              />
            )}

            {activeTab === "artwork" && !selectedArtworkId && (
              // v1.28.0 -- "Artwork Take Studio". "Selecting a record
              // opens Artwork Take Studio instead of a dead end" --
              // the Gallery remains valuable (it's still the fastest
              // way to see every artwork record's status at a glance)
              // but is no longer the destination; it's the index.
              <Card
                id="character-artwork-gallery"
                title="Artwork Gallery"
                description="Canonical artwork records for this hero -- turnaround, expression, pose, palette, costume, and prop pieces, each draft or approved, resolved from the Canon graph (HAS_ARTWORK). Select a record to open its Artwork Take Studio."
                action={
                  <Badge tone="brand">{artworks.length} records</Badge>
                }
              >
                {artworks.length === 0 ? (
                  <CharacterEmptyState
                    title="No Character artwork records"
                    description="No canonical artwork currently resolves to this hero (HAS_ARTWORK) -- their visual identity still falls back to initials in the Hero Stage above."
                  />
                ) : (
                  <ul className="character-artwork-list character-artwork-list-clickable">
                    {artworks.map((artwork) => (
                      <li key={artwork.entity.id}>
                        <button
                          type="button"
                          className="character-artwork-card-button"
                          onClick={() => setSelectedArtworkId(artwork.entity.id)}
                        >
                          <div className="character-artwork-list-header">
                            <strong>{artwork.entity.name}</strong>

                            {artwork.portraitSlot && (
                              <Badge tone="brand">Portrait</Badge>
                            )}

                            <Badge
                              tone={
                                artwork.approvalStatus === "approved"
                                  ? "success"
                                  : "warning"
                              }
                            >
                              {artwork.approvalStatus}
                            </Badge>

                            <Badge tone="neutral">
                              {artwork.category || "uncategorized"}
                            </Badge>
                          </div>

                          {artwork.sourcePrompt && (
                            <p className="character-artwork-prompt">
                              {artwork.sourcePrompt}
                            </p>
                          )}
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            )}

            {activeTab === "animation" && (
              <>
                <div
                  id="character-animation"
                  className="character-studio-section-heading"
                >
                  <h3>Animation Canon</h3>

                  <p>
                    The performance bible for this hero: walk cycle,
                    expressions, gestures, voice timing, entrance,
                    transformation, and effects -- the foundation for
                    shorts and longer-form animation.
                  </p>
                </div>

                <section className="character-detail-grid character-animation-grid">
                  <Card
                    icon={<Icon name="walk" size={16} />}
                    title="Walk Cycle"
                    description="How this hero moves through the world."
                  >
                    <p>
                      {readText(
                        selectedCharacter,
                        "walk_cycle",
                        "Not yet authored in the Canon.",
                      )}
                    </p>
                  </Card>

                  <Card
                    icon={<Icon name="entrance" size={16} />}
                    title="Signature Entrance"
                    description="How this hero arrives on screen."
                  >
                    <p>
                      {readText(
                        selectedCharacter,
                        "signature_entrance",
                        "Not yet authored in the Canon.",
                      )}
                    </p>
                  </Card>

                  <Card
                    icon={<Icon name="transformation" size={16} />}
                    title="Transformation"
                    description="How this hero changes when their power is invoked."
                  >
                    <p>
                      {readText(
                        selectedCharacter,
                        "transformation",
                        "Not yet authored in the Canon.",
                      )}
                    </p>
                  </Card>

                  <Card
                    icon={<Icon name="voice" size={16} />}
                    title="Voice Timing"
                    description="Pacing and delivery for this hero's dialogue."
                  >
                    <p>
                      {readText(
                        selectedCharacter,
                        "voice_timing",
                        "Not yet authored in the Canon.",
                      )}
                    </p>
                  </Card>

                  <Card
                    icon={<Icon name="expressions" size={16} />}
                    title="Expressions"
                    description="Signature facial expressions and emotional beats."
                  >
                    <div className="character-trait-list">
                      {readStringList(selectedCharacter, "expressions")
                        .length > 0 ? (
                        readStringList(
                          selectedCharacter,
                          "expressions",
                        ).map((item) => <Badge key={item}>{item}</Badge>)
                      ) : (
                        <p>Not yet authored in the Canon.</p>
                      )}
                    </div>
                  </Card>

                  <Card
                    icon={<Icon name="gestures" size={16} />}
                    title="Gestures"
                    description="Physical mannerisms that define this hero on screen."
                  >
                    <div className="character-trait-list">
                      {readStringList(selectedCharacter, "gestures")
                        .length > 0 ? (
                        readStringList(selectedCharacter, "gestures").map(
                          (item) => <Badge key={item}>{item}</Badge>,
                        )
                      ) : (
                        <p>Not yet authored in the Canon.</p>
                      )}
                    </div>
                  </Card>

                  <Card
                    icon={<Icon name="effects" size={16} />}
                    title="Visual Effects"
                    description="Effects that accompany this hero's mathematical power."
                  >
                    <div className="character-trait-list">
                      {readStringList(selectedCharacter, "visual_effects")
                        .length > 0 ? (
                        readStringList(
                          selectedCharacter,
                          "visual_effects",
                        ).map((item) => <Badge key={item}>{item}</Badge>)
                      ) : (
                        <p>Not yet authored in the Canon.</p>
                      )}
                    </div>
                  </Card>

                  <Card
                    icon={<Icon name="catchphrases" size={16} />}
                    title="Catchphrases"
                    description="Lines this hero is known for."
                  >
                    {readStringList(selectedCharacter, "catchphrases")
                      .length > 0 ? (
                      <ul className="character-catchphrase-list">
                        {readStringList(
                          selectedCharacter,
                          "catchphrases",
                        ).map((line) => (
                          <li key={line}>&ldquo;{line}&rdquo;</li>
                        ))}
                      </ul>
                    ) : (
                      <p>Not yet authored in the Canon.</p>
                    )}
                  </Card>
                </section>
              </>
            )}
            </div>
          </>
        ) : (
          <Card
            title="Forge the First Hero"
            description="Numeria is waiting for its next mathematical character."
          >
            <Button onClick={onCreateCharacter}>
              <Icon name="sparkle" size={15} />
              Forge Hero
            </Button>
          </Card>
        )}
      </main>

      {focusMode && (
        // v2.2.0 -- "Living Mathematical Cosmos": Focus Mode now opens
        // the true full-viewport portal overlay instead of the v2.1.1
        // scoped in-place grid change (see FocusCosmosShell.tsx for
        // why a portal).
        //
        // v2.6.0 -- "Cosmos Landing Experience": no longer seeded from
        // `selectedCharacter`. The PRD's own words are "Entry from
        // Universe (Character Universe) -- Always: Reset View +
        // Constellation Map ON" -- every entry now always lands on the
        // complete universe, never pre-zoomed onto whatever was
        // selected in the docked view a moment before. (Continuity
        // from a specific hero is Task 3's explicitly future "Entry
        // from Hero" behavior, out of scope this release.)
        <FocusCosmosShell
          entryMode="studio-overlay"
          characters={characters}
          libraryProfiles={libraryProfiles}
          libraryIndex={libraryIndex}
          onExit={() => setFocusMode(false)}
          onOpenHeroStudio={(characterId) => {
            setFocusMode(false);
            pendingScrollTarget.current = "hero";
            setGalaxyHistory([]);
            selectEntity(characterId);
            setLibraryView("studio");
          }}
          onArtwork={(characterId) => {
            setFocusMode(false);
            setGalaxyHistory([]);
            selectEntity(characterId);
            setActiveTab("artwork");
            pendingScrollTarget.current = "tab";
            setLibraryView("studio");
          }}
          onRelationships={(characterId) => {
            setFocusMode(false);
            setGalaxyHistory([]);
            selectEntity(characterId);
            setActiveTab("relationships");
            pendingScrollTarget.current = "tab";
            setLibraryView("studio");
          }}
        />
      )}
    </div>
  );
}
