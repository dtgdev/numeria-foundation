import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";

import "./FocusCosmosShell.css";

import type { CanonEntity } from "../../../../api";

import { prefersReducedMotion } from "../../characterNavigation";
import {
  resolvePrimaryVoiceLine,
  type LibraryCardProfile,
  type LibraryEntityIndex,
} from "../../characterProfile";
import {
  GALAXY_LABELS,
  GALAXY_TITLES,
  buildUniverseStars,
  summarizeGalaxyDiscovery,
  type UniverseGalaxyKey,
} from "../../universeProfile";
import { CosmosAmbientEngine } from "../../cosmosAudio";
import { listConstellations, type ConstellationSummary } from "../../../../api/constellations";
import { listGalaxies, type GalaxyExplorationState } from "../../../../api/galaxies";
import CharacterUniverse from "../CharacterUniverse/CharacterUniverse";
import UniverseHeroInspector from "../UniverseHeroInspector/UniverseHeroInspector";
import GalaxyInfoPanel from "../GalaxyInfoPanel/GalaxyInfoPanel";

type CosmosMusicState = "muted" | "ambient" | "ambientPlusVoices";

const MUSIC_STATE_LABELS: Record<CosmosMusicState, string> = {
  muted: "Cosmos Sound: Muted",
  ambient: "Cosmos Sound: Ambient",
  ambientPlusVoices: "Cosmos Sound: Ambient + Voices",
};

const MUSIC_STATE_STORAGE_KEY = "numeria.cosmos.musicState";
const AMBIENT_VOLUME = 0.35;
const CONTROLS_IDLE_MS = 4200;

function nextMusicState(current: CosmosMusicState): CosmosMusicState {
  if (current === "muted") return "ambient";
  if (current === "ambient") return "ambientPlusVoices";
  return "muted";
}

interface FocusCosmosShellProps {
  /** v2.6.1 -- "Cosmos as the Default Numeria Entry Point". "standalone"
   * is the new root-route Cosmos (`/` and `/universe`, mounted by
   * `CosmosLandingRoute.tsx`) -- no docked Studio shell exists behind
   * it, so the `#root` inert/aria-hidden workaround below is skipped
   * entirely (there's nothing to hide), and the left-side "Exit
   * Cosmos" button is replaced by a right-side "Enter Studio" button
   * (Task 2), both driven by the same `onExit` callback. "studio-overlay"
   * is the original v2.2.0 flow, unchanged: `CharacterStudio.tsx`
   * mounts this on top of its own docked shell, and Exit Cosmos /
   * the inert workaround both still apply exactly as before. */
  entryMode: "standalone" | "studio-overlay";
  characters: CanonEntity[];
  libraryProfiles: Map<string, LibraryCardProfile>;
  libraryIndex: LibraryEntityIndex;
  onExit: () => void;
  onOpenHeroStudio: (characterId: string) => void;
  onArtwork: (characterId: string) => void;
  onRelationships: (characterId: string) => void;
}

/**
 * v2.2.0 -- "Living Mathematical Cosmos". The true full-viewport Focus
 * Universe the PRD asks for: a `position: fixed` overlay portaled to
 * `document.body` (not rendered inline inside `CharacterStudio`'s own
 * subtree -- see the architecture doc addendum for why: an inline
 * overlay can't have the StudioShell chrome around it marked `inert`
 * without also disabling itself, since it would be a descendant of
 * the very elements it needs to hide). `#root` gets `inert` +
 * `aria-hidden` for as long as this is mounted, exactly mirroring
 * `Dialog.tsx`'s existing `position: fixed` + body-scroll-lock
 * pattern, just promoted to a real portal.
 *
 * Everything cosmos-specific -- ambient music, hover apparitions,
 * relationship-aware dim/brighten, galaxy travel, wheel zoom, the
 * compact glass inspector -- either lives here or in
 * `CharacterUniverse`'s `variant="cosmos"` branch (see that file).
 * The docked Universe View inside `CharacterStudio.tsx` never renders
 * this component at all except when Focus Mode is entered.
 */
export default function FocusCosmosShell({
  entryMode,
  characters,
  libraryProfiles,
  libraryIndex,
  onExit,
  onOpenHeroStudio,
  onArtwork,
  onRelationships,
}: FocusCosmosShellProps) {
  const [phase, setPhase] = useState<"entering" | "entered" | "exiting">("entering");
  const [cosmosSelectedId, setCosmosSelectedId] = useState<string | null>(null);
  const [constellationMode, setConstellationMode] = useState<"quiet" | "nearby" | "map">("map");
  const [focusedGalaxy, setFocusedGalaxy] = useState<UniverseGalaxyKey | null>(null);
  // v3.3.0 -- "Task 4: Cosmos Expansion and Navigation". The search
  // topology's Constellation stop -- set alongside `focusedGalaxy`
  // whenever the search box matches a Constellation's own name (see
  // `constellationMatch` below), cleared by Reset Camera exactly the
  // same way `focusedGalaxy` already is.
  const [focusedConstellationAnchor, setFocusedConstellationAnchor] = useState<{
    x: number;
    y: number;
  } | null>(null);
  const [labelsVisible, setLabelsVisible] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [resetViewSignal, setResetViewSignal] = useState(0);
  const [helpOpen, setHelpOpen] = useState(false);
  const [controlsVisible, setControlsVisible] = useState(true);
  const [voiceCaption, setVoiceCaption] = useState<{ name: string; text: string } | null>(null);

  // v3.3.0 -- "Task 4: Cosmos Expansion and Navigation". Fetched once
  // on mount -- every registered Constellation record regardless of
  // status, the same progressive-enhancement contract
  // CharacterUniverse's own `listGalaxies()`/`listConstellations()`
  // effects already use: a missing/failed fetch just means the search
  // box's Constellation stop never matches anything, not a hard
  // dependency for the Cosmos to render.
  const [constellations, setConstellations] = useState<ConstellationSummary[]>([]);
  useEffect(() => {
    let cancelled = false;
    listConstellations()
      .then((summaries) => {
        if (!cancelled) {
          setConstellations(summaries);
        }
      })
      .catch(() => {
        // Progressive enhancement -- see comment above.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // v2.7.0 -- "Cosmos Exploration Experience" galaxy discovery panel.
  // Same progressive-enhancement fetch `CharacterUniverse.tsx` already
  // runs for its own galaxy-label subtitle -- duplicated here (rather
  // than plumbed through as a prop) because this shell needs the
  // per-galaxy exploration state for the new info panel, and
  // `CharacterUniverse` doesn't currently expose it outward. Two
  // independent lightweight fetches of the same small endpoint is the
  // same tradeoff this file's own `constellations` fetch already
  // made relative to `CharacterUniverse`'s.
  const [galaxyExplorationState, setGalaxyExplorationState] = useState<
    Partial<Record<UniverseGalaxyKey, GalaxyExplorationState>>
  >({});
  useEffect(() => {
    let cancelled = false;
    listGalaxies()
      .then((summaries) => {
        if (cancelled) return;
        const next: Partial<Record<UniverseGalaxyKey, GalaxyExplorationState>> = {};
        for (const summary of summaries) {
          next[summary.slug as UniverseGalaxyKey] = summary.exploration_state;
        }
        setGalaxyExplorationState(next);
      })
      .catch(() => {
        // Progressive enhancement -- see comment above.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // v2.7.0 -- galaxy discovery panel's real Hero/Story counts, read
  // off the same `buildUniverseStars()` the Cosmos map itself renders
  // from -- never a second, divergent computation.
  const stars = useMemo(
    () => buildUniverseStars(characters, libraryProfiles, libraryIndex),
    [characters, libraryProfiles, libraryIndex],
  );

  // v2.3.0 -- "Reveal Constellation": which hero's connected subgraph
  // is currently traced, if any. Owned here (not inside
  // CharacterUniverse) so it survives independently of hover/
  // selection and can be cleared from every one of the same places
  // selection already gets cleared from (Escape, Reset View,
  // clicking empty space).
  const [traceTargetId, setTraceTargetId] = useState<string | null>(null);

  // v2.3.0 -- "near-black screen... stars slowly appearing." A veil
  // that starts fully opaque over the already-rendering cosmos (whose
  // own galaxies/nebulae stagger in via CSS `animation-delay`, see
  // CharacterUniverse.tsx) and lifts shortly after mount. Reduced
  // motion skips straight to the lifted state -- no near-black hold.
  const [entranceLifted, setEntranceLifted] = useState(() => prefersReducedMotion());

  // v2.4.0 -- Task 1: "pause when the browser tab is hidden" (both
  // audio and decorative motion). Single source of truth for both --
  // this state both drives `ambientRef.current?.setVolume(...)` below
  // and gets threaded down as `CharacterUniverse`'s `tabHidden` prop,
  // which toggles the `character-universe--tab-hidden` CSS class that
  // pauses every looping decorative animation.
  const [tabHidden, setTabHidden] = useState(
    () => typeof document !== "undefined" && document.hidden,
  );

  const [musicState, setMusicState] = useState<CosmosMusicState>(() => {
    if (typeof window === "undefined") {
      return "muted";
    }
    const stored = window.localStorage.getItem(MUSIC_STATE_STORAGE_KEY);
    return stored === "ambient" || stored === "ambientPlusVoices" || stored === "muted"
      ? stored
      : "muted";
  });

  const ambientRef = useRef<CosmosAmbientEngine | null>(null);
  const voiceAudioRef = useRef<HTMLAudioElement | null>(null);
  const idleTimer = useRef<number | null>(null);

  const transitionMs = prefersReducedMotion() ? 150 : 760;

  // -- Cinematic entrance: mount at opacity/scale 0, flip to
  // "entered" one frame later so the CSS transition actually runs
  // rather than snapping straight to the end state. --
  useEffect(() => {
    const raf = requestAnimationFrame(() => setPhase("entered"));
    return () => cancelAnimationFrame(raf);
  }, []);

  // v2.6.0 -- Task 1 "Default Cosmos Landing State": every state this
  // release's default entry needs (constellationMode="map",
  // cosmosSelectedId=null, focusedGalaxy=null) already starts correct
  // above, so the camera math in CharacterUniverse already computes
  // the full-universe framing on first render without this. Bumping
  // `resetViewSignal` once on mount anyway is what makes "automatically
  // execute Reset View" (PRD Task 1, Release Acceptance #1) a real,
  // literal fact about this code -- the same signal the "Reset Camera"
  // button bumps by hand -- rather than something that merely happens
  // to be true because every other default lines up. It also keeps
  // this correct if a future entry path (e.g. Task 3's hero-launch or
  // resumed-session state, both explicitly out of scope this release)
  // ever seeds non-default state again.
  useEffect(() => {
    setResetViewSignal((current) => current + 1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (prefersReducedMotion()) {
      return;
    }
    const timer = window.setTimeout(() => setEntranceLifted(true), 260);
    return () => window.clearTimeout(timer);
  }, []);

  // -- "Hide the entire StudioShell": mark #root inert + aria-hidden
  // for as long as this overlay is mounted, and lock body scroll --
  // the same two things `Dialog.tsx` already does for its own
  // (non-portaled, smaller-scope) overlay. --
  //
  // v2.6.1 -- Task 3: "must not depend on... hidden Studio DOM
  // elements." In `entryMode="standalone"` there is no docked
  // StudioShell mounted behind this overlay at all (see
  // `CosmosLandingRoute.tsx`), so marking `#root` inert would either
  // do nothing (if `#root` only wraps a Studio shell that isn't
  // there) or, worse, risk making the Cosmos itself inert if a future
  // layout ever nests this overlay's own portal target under `#root`.
  // Body scroll is still locked either way -- that part has nothing
  // to do with hiding a Studio shell.
  useEffect(() => {
    const root =
      entryMode === "studio-overlay"
        ? (document.getElementById("root") as (HTMLElement & { inert?: boolean }) | null)
        : null;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    if (root) {
      root.setAttribute("aria-hidden", "true");
      root.inert = true;
    }
    return () => {
      document.body.style.overflow = previousOverflow;
      if (root) {
        root.removeAttribute("aria-hidden");
        root.inert = false;
      }
    };
  }, [entryMode]);

  // -- Ambient music: one shared engine for the whole session,
  // started only if the remembered preference isn't "muted" --
  // "starts only after explicit entry into Focus Universe... default
  // first-time state may be muted until user enables." --
  useEffect(() => {
    const engine = new CosmosAmbientEngine();
    ambientRef.current = engine;
    if (musicState !== "muted") {
      engine.start(AMBIENT_VOLUME);
    }
    return () => {
      engine.stop();
    };
    // Intentionally run once -- `musicState` changes are handled by
    // the effect below via the already-created engine instance.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    window.localStorage.setItem(MUSIC_STATE_STORAGE_KEY, musicState);
    const engine = ambientRef.current;
    if (!engine) {
      return;
    }
    if (musicState === "muted") {
      engine.setVolume(0);
    } else if (engine.isRunning) {
      engine.setVolume(AMBIENT_VOLUME);
    } else {
      engine.start(AMBIENT_VOLUME);
    }
  }, [musicState]);

  // v2.4.0 -- Task 1: pause ambient audio and decorative cosmos
  // motion while the browser tab is hidden, resume both when it
  // becomes visible again. Reuses `setVolume` (the same primitive the
  // musicState effect above already uses) rather than adding a new
  // engine method -- volume 0 while hidden, restored to the user's
  // chosen level (or left at 0 if they'd muted it themselves) once
  // visible again.
  useEffect(() => {
    function handleVisibilityChange() {
      const hidden = document.hidden;
      setTabHidden(hidden);
      const engine = ambientRef.current;
      if (!engine) {
        return;
      }
      if (hidden) {
        engine.setVolume(0);
      } else if (musicState !== "muted") {
        engine.setVolume(AMBIENT_VOLUME);
      }
    }
    document.addEventListener("visibilitychange", handleVisibilityChange);
    return () => document.removeEventListener("visibilitychange", handleVisibilityChange);
  }, [musicState]);

  // -- Escape: "clears selection or exits Focus Universe" -- clears
  // the deepest open thing first (selection, then a focused galaxy),
  // only exiting once there's nothing left to back out of. --
  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key !== "Escape") {
        return;
      }
      // v2.3.0 -- a live "Reveal Constellation" trace is the deepest,
      // most deliberate state -- clear it before backing out of
      // selection/galaxy focus, same "clear the deepest open thing
      // first" rule the rest of this handler already follows.
      if (traceTargetId) {
        setTraceTargetId(null);
        return;
      }
      if (cosmosSelectedId) {
        setCosmosSelectedId(null);
        return;
      }
      if (focusedGalaxy) {
        setFocusedGalaxy(null);
        return;
      }
      requestExit();
    }
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cosmosSelectedId, focusedGalaxy, traceTargetId]);

  function requestExit() {
    if (prefersReducedMotion()) {
      onExit();
      return;
    }
    setPhase("exiting");
    window.setTimeout(onExit, transitionMs);
  }

  function registerActivity() {
    setControlsVisible(true);
    if (idleTimer.current !== null) {
      window.clearTimeout(idleTimer.current);
    }
    idleTimer.current = window.setTimeout(() => setControlsVisible(false), CONTROLS_IDLE_MS);
  }

  useEffect(() => {
    registerActivity();
    return () => {
      if (idleTimer.current !== null) {
        window.clearTimeout(idleTimer.current);
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function handleGalaxyClick(galaxy: UniverseGalaxyKey) {
    setFocusedGalaxy((current) => (current === galaxy ? null : galaxy));
  }

  // -- "Hear Voice": duck ambient, play the character's real
  // approved primary VoiceLine, surface its authored `script` as a
  // caption, restore ambient on end -- the full 5-step choreography
  // PRD section 15 asks for, minus the "star gently pulses" step
  // (declined -- CharacterUniverse doesn't expose a per-star pulse
  // hook to a caller outside itself this pass; the caption + duck are
  // the honest subset actually wired end to end). --
  function handleHearVoice(characterId: string, characterName: string, audioPath: string) {
    const audio = voiceAudioRef.current;
    if (!audio) {
      return;
    }

    ambientRef.current?.duck();

    const lines = libraryIndex.voiceLinesByCharacterId.get(characterId) ?? [];
    const primary = resolvePrimaryVoiceLine(lines);
    const captionText =
      primary?.script || primary?.fallbackText || `${characterName}'s voice line.`;

    setVoiceCaption({ name: characterName, text: captionText });
    audio.src = audioPath;
    audio.currentTime = 0;
    audio.play().catch(() => {
      setVoiceCaption(null);
      ambientRef.current?.restore();
    });
  }

  function handleVoiceEnded() {
    setVoiceCaption(null);
    ambientRef.current?.restore();
  }

  const highlightedIds = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    if (!query) {
      return new Set<string>();
    }
    return new Set(
      characters
        .filter((character) => character.name.toLowerCase().includes(query))
        .map((character) => character.id),
    );
  }, [characters, searchQuery]);

  // "Search recognizes every galaxy" (v3.0.0) -- a free-text match
  // against each galaxy's short title (e.g. "Trigonometry") travels
  // the camera there, the same destination `handleGalaxyClick`
  // already drives. A short minimum length avoids false-positives
  // on single-letter queries matching many titles at once.
  const galaxyMatch = useMemo<UniverseGalaxyKey | null>(() => {
    const query = searchQuery.trim().toLowerCase();
    if (query.length < 2) {
      return null;
    }
    const entries = Object.entries(GALAXY_TITLES) as Array<[UniverseGalaxyKey, string]>;
    const match = entries.find(([, title]) => title.toLowerCase().includes(query));
    return match ? match[0] : null;
  }, [searchQuery]);

  // v3.3.0 -- "Task 4: Cosmos Expansion and Navigation". Search
  // topology's Constellation stop: Universe -> Galaxy -> Constellation
  // -> Hero. A free-text match against a Constellation's own
  // `display_name`/`name` travels the camera to that Constellation's
  // `camera_anchor` (a tighter zoom than a bare galaxy match) and also
  // implies its parent galaxy, mirroring `galaxyMatch`'s own
  // min-length guard. Takes precedence over a plain `galaxyMatch`
  // when both match, since it's the more specific destination.
  const constellationMatch = useMemo<ConstellationSummary | null>(() => {
    const query = searchQuery.trim().toLowerCase();
    if (query.length < 2) {
      return null;
    }
    return (
      constellations.find(
        (constellation) =>
          constellation.display_name.toLowerCase().includes(query) ||
          constellation.name.toLowerCase().includes(query),
      ) ?? null
    );
  }, [constellations, searchQuery]);

  useEffect(() => {
    if (constellationMatch) {
      setFocusedGalaxy(constellationMatch.galaxy as UniverseGalaxyKey);
      setFocusedConstellationAnchor({
        x: constellationMatch.camera_anchor_x,
        y: constellationMatch.camera_anchor_y,
      });
    } else if (galaxyMatch) {
      setFocusedGalaxy(galaxyMatch);
      setFocusedConstellationAnchor(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [constellationMatch, galaxyMatch]);

  const filtersActive = searchQuery.trim().length > 0;

  const selectedCharacter = cosmosSelectedId
    ? characters.find((character) => character.id === cosmosSelectedId) ?? null
    : null;
  const selectedProfile = cosmosSelectedId ? libraryProfiles.get(cosmosSelectedId) ?? null : null;
  // v2.5.0 -- Task 2 "Holographic Character Manifestation": the hover
  // apparition drops to a single primary action ("Meet"), so "Hear
  // Voice" and "Reveal Constellation" -- previously only reachable
  // from that transient hover card -- move here, to the *persistent*
  // selected-hero inspector, rather than being cut outright. Same
  // resolution `buildUniverseStars()` uses for a star's own
  // `voiceAudioPath` (primary approved VoiceLine's audio path).
  const selectedVoiceAudioPath = selectedCharacter
    ? resolvePrimaryVoiceLine(
        libraryIndex.voiceLinesByCharacterId.get(selectedCharacter.id) ?? [],
      )?.audioPath ?? null
    : null;

  // v2.7.0 -- "Cosmos Exploration Experience" galaxy discovery panel.
  // Only computed while a galaxy is focused and no hero is selected --
  // selecting a hero always supersedes the galaxy panel in the same
  // inspector slot (see the render below).
  const galaxyDiscoverySummary = focusedGalaxy ? summarizeGalaxyDiscovery(focusedGalaxy, stars) : null;
  const focusedGalaxyConstellationCount = focusedGalaxy
    ? constellations.filter((constellation) => constellation.galaxy === focusedGalaxy).length
    : 0;

  // "Explore Galaxy" -- a real action, not a promise: it selects the
  // first hero actually in this galaxy (sorted by id for a stable,
  // deterministic choice), handing off from the galaxy panel to the
  // same Hero Inspector a direct star click already opens. The button
  // is hidden entirely when a galaxy has zero heroes (see
  // `GalaxyInfoPanel`'s own `hasHeroes` branch) rather than being
  // shown disabled with nothing real to do.
  function handleExploreGalaxy() {
    if (!focusedGalaxy) return;
    const inGalaxy = stars
      .filter((star) => star.galaxy === focusedGalaxy)
      .sort((a, b) => a.character.id.localeCompare(b.character.id));
    if (inGalaxy.length > 0) {
      setCosmosSelectedId(inGalaxy[0].character.id);
    }
  }

  return createPortal(
    <div
      className={["focus-cosmos", `focus-cosmos--${phase}`].join(" ")}
      onMouseMove={registerActivity}
      onKeyDown={registerActivity}
    >
      <div className="focus-cosmos-stage">
        <CharacterUniverse
          characters={characters}
          libraryProfiles={libraryProfiles}
          libraryIndex={libraryIndex}
          selectedCharacterId={cosmosSelectedId}
          highlightedIds={highlightedIds}
          filtersActive={filtersActive}
          onSelectCharacter={setCosmosSelectedId}
          variant="cosmos"
          constellationMode={constellationMode}
          focusedGalaxy={focusedGalaxy}
          focusedConstellationPoint={focusedConstellationAnchor}
          onGalaxyClick={handleGalaxyClick}
          showLabels={labelsVisible}
          resetViewSignal={resetViewSignal}
          onClearSelection={() => {
            setCosmosSelectedId(null);
            setTraceTargetId(null);
          }}
          traceTargetId={traceTargetId}
          tabHidden={tabHidden}
        />

        <div
          className={[
            "universe-entrance-veil",
            entranceLifted ? "universe-entrance-veil--lifted" : "",
          ]
            .filter(Boolean)
            .join(" ")}
          aria-hidden="true"
        />
        {!prefersReducedMotion() ? (
          <p className="universe-entrance-caption" aria-hidden="true">
            Welcome to Numeria&hellip;
            <span className="universe-entrance-caption-line">
              Explore the Mathematics Universe.
            </span>
          </p>
        ) : null}
      </div>

      <audio ref={voiceAudioRef} aria-hidden="true" onEnded={handleVoiceEnded} />

      <div
        className={[
          "focus-cosmos-controls",
          // v2.4.0 -- Task 1: controls fade in 1900-2400ms, the last
          // beat of the staged entry. Pointer events on the buttons
          // themselves are unconditional (see `.focus-cosmos-controls
          // > *` in the stylesheet) -- the fade only affects opacity,
          // so Exit Cosmos is clickable throughout, never blocked by
          // the entrance sequence, exactly as the PRD requires.
          !prefersReducedMotion() ? "focus-cosmos-controls-entrance" : "",
          controlsVisible ? "" : "focus-cosmos-controls--idle",
        ]
          .filter(Boolean)
          .join(" ")}
      >
        <div className="focus-cosmos-controls-left">
          {entryMode === "studio-overlay" ? (
            <button type="button" className="focus-cosmos-exit" onClick={requestExit}>
              <span aria-hidden="true">&larr;</span> Exit Cosmos
            </button>
          ) : null}
          <span className="focus-cosmos-mark" aria-hidden="true">
            Numeria
          </span>
          {focusedGalaxy ? (
            <button
              type="button"
              className="focus-cosmos-chip"
              onClick={() => setFocusedGalaxy(null)}
            >
              {GALAXY_LABELS[focusedGalaxy]} -- Return to Entire Cosmos
            </button>
          ) : null}
        </div>

        <div className="focus-cosmos-controls-right">
          <input
            type="search"
            className="focus-cosmos-search"
            placeholder="Search the cosmos..."
            value={searchQuery}
            onChange={(event) => setSearchQuery(event.target.value)}
            aria-label="Search heroes"
          />

          <button
            type="button"
            className="focus-cosmos-toggle"
            aria-pressed={constellationMode === "map"}
            onClick={() =>
              setConstellationMode((current) => (current === "map" ? "quiet" : "map"))
            }
          >
            Constellation Map: {constellationMode === "map" ? "ON" : "OFF"}
          </button>

          <button
            type="button"
            className="focus-cosmos-toggle"
            aria-pressed={labelsVisible}
            onClick={() => setLabelsVisible((current) => !current)}
          >
            Galaxy Labels
          </button>

          <button
            type="button"
            className="focus-cosmos-toggle"
            onClick={() => {
              // "Reset View" should mean the whole sky, not just "zoom
              // back to whatever star is still selected" -- clearing
              // the selection and any focused galaxy alongside the
              // zoom-multiplier reset is what actually returns the
              // camera to the default, centered, full-cosmos framing.
              setCosmosSelectedId(null);
              setFocusedGalaxy(null);
              // v3.3.0 -- "Task 4: Cosmos Expansion and Navigation".
              // Clears the Constellation-level search destination the
              // same way `focusedGalaxy` itself is cleared, so Reset
              // Camera always returns to the true full-cosmos frame
              // computed by `computeCosmosFit()`, never a stale
              // Constellation anchor.
              setFocusedConstellationAnchor(null);
              setTraceTargetId(null);
              setResetViewSignal((current) => current + 1);
            }}
          >
            Reset Camera
          </button>

          <button
            type="button"
            className="focus-cosmos-toggle"
            aria-pressed={musicState !== "muted"}
            onClick={() => setMusicState((current) => nextMusicState(current))}
          >
            <span aria-hidden="true">&#9834;</span> {MUSIC_STATE_LABELS[musicState]}
          </button>

          {entryMode === "standalone" ? (
            // v2.6.1 -- Task 2: "add a visually restrained 'Enter
            // Studio' action to the Cosmos toolbar... opens the
            // primary Studio landing destination." Reuses `onExit`
            // (via `requestExit`, so the cinematic exit transition and
            // reduced-motion short-circuit both apply exactly as they
            // already do for the studio-overlay flow's own Exit
            // Cosmos button) rather than introducing a second exit
            // pathway -- `CosmosLandingRoute.tsx` wires `onExit` to
            // `navigate("/studio")` for this mode.
            <button type="button" className="focus-cosmos-toggle" onClick={requestExit}>
              Enter Studio
            </button>
          ) : null}

          <button
            type="button"
            className="focus-cosmos-toggle"
            aria-pressed={helpOpen}
            aria-label="Cosmos controls help"
            onClick={() => setHelpOpen((current) => !current)}
          >
            ?
          </button>
        </div>
      </div>

      {helpOpen ? (
        <div className="focus-cosmos-help" role="dialog" aria-label="Cosmos controls help">
          <p>
            Hover a star to meet its hero. Click a star to lock its constellation in place.
            Scroll to zoom. Click a galaxy name to travel there. Escape clears the current
            selection, then exits the cosmos.
          </p>
          <button type="button" onClick={() => setHelpOpen(false)}>
            Close
          </button>
        </div>
      ) : null}

      {voiceCaption ? (
        <div className="focus-cosmos-caption" role="status">
          <strong>{voiceCaption.name}:</strong> {voiceCaption.text}
        </div>
      ) : null}

      {selectedCharacter ? (
        <div className="focus-cosmos-inspector">
          <UniverseHeroInspector
            character={selectedCharacter}
            profile={selectedProfile}
            onOpenStudio={() => onOpenHeroStudio(selectedCharacter.id)}
            onArtwork={() => onArtwork(selectedCharacter.id)}
            onRelationships={() => onRelationships(selectedCharacter.id)}
            onMore={() => onOpenHeroStudio(selectedCharacter.id)}
            onHearVoice={
              selectedVoiceAudioPath
                ? () =>
                    handleHearVoice(
                      selectedCharacter.id,
                      selectedCharacter.name,
                      selectedVoiceAudioPath,
                    )
                : undefined
            }
            onTraceConnections={() => setTraceTargetId(selectedCharacter.id)}
            minimal
          />
        </div>
      ) : focusedGalaxy && galaxyDiscoverySummary ? (
        // v2.7.0 -- "Clicking a galaxy should reveal a lightweight
        // information panel... that makes galaxies feel like real
        // places rather than just background decorations." Same
        // `.focus-cosmos-inspector` slot the Hero Inspector uses
        // above -- mutually exclusive with it, never both at once.
        <div className="focus-cosmos-inspector">
          <GalaxyInfoPanel
            galaxy={focusedGalaxy}
            explorationState={galaxyExplorationState[focusedGalaxy] ?? null}
            summary={galaxyDiscoverySummary}
            constellationCount={focusedGalaxyConstellationCount}
            onExploreGalaxy={handleExploreGalaxy}
            onClose={() => setFocusedGalaxy(null)}
          />
        </div>
      ) : null}
    </div>,
    document.body,
  );
}
