import { useEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent, MouseEvent, WheelEvent } from "react";

import "./CharacterUniverse.css";

import type { CanonEntity } from "../../../../api";

import { prefersReducedMotion } from "../../characterNavigation";
import { readStringList, type LibraryCardProfile, type LibraryEntityIndex } from "../../characterProfile";
import {
  GALAXY_ACCENTS,
  GALAXY_CENTROIDS,
  GALAXY_LABELS,
  activeGalaxies,
  buildUniverseStars,
  classifyRelationshipDynamic,
  cullToViewport,
  withFidelityTier,
  type UniverseGalaxyKey,
  type UniverseHeroStage,
  type UniverseStar,
} from "../../universeProfile";

/**
 * v2.0.0 -- "The Living Mathematical Universe". "Don't browse heroes.
 * Discover a universe." The Character Library's entry point, replacing
 * the casting-room grid as the *default* view (Studio View, the real
 * v1.27.0 grid, stays one click away -- see the toggle in
 * CharacterStudio.tsx -- for anyone who needs fast bulk scanning
 * rather than discovery).
 *
 * Deliberately SVG + CSS keyframes, not a hand-rolled Canvas2D/WebGL
 * render loop. At this Foundation's real roster (19-25 characters)
 * every acceptance criterion the PRD asks for -- per-symbol animation,
 * hover, click, search-driven dim/focus, cinematic camera movement,
 * constellations, readiness-driven brightness -- is fully achievable
 * with declarative SVG elements and CSS `@keyframes`/`transition`,
 * which is also the only rendering approach this sandbox can verify
 * for correctness without a live browser (a raw Canvas engine's pixel
 * output can't be statically reviewed the way JSX/CSS can). See
 * LIVING_MATHEMATICAL_UNIVERSE.md for the full scoping reasoning,
 * including why true GPU/WebGL rendering and 1,000+-character load
 * testing are honest, documented gaps rather than silent omissions.
 *
 * v2.2.0 -- "Living Mathematical Cosmos" adds an optional `variant:
 * "cosmos"` mode (default remains "docked", byte-for-byte the same
 * behavior v2.1.1 shipped) consumed only by the new full-viewport
 * `FocusCosmosShell`. Every new prop below defaults to a no-op /
 * docked-safe value specifically so this file has exactly one render
 * path when `variant` is omitted -- the docked Universe View inside
 * CharacterStudio.tsx is untouched by this release.
 */

// v2.1.0 -- widened from 1600x1000 to 1800x1250 to match
// universeProfile.ts's GALAXY_CENTROIDS layout space, which was
// redesigned this release to fit the two new galaxies (Geometry,
// Logic) without their stars scattering outside the visible canvas.
const VIEW_WIDTH = 1800;
const VIEW_HEIGHT = 1250;
const VIEW_CENTER = { x: VIEW_WIDTH / 2, y: VIEW_HEIGHT / 2 };
const DEFAULT_ZOOM = 1;
const FOCUS_ZOOM = 1.55;
const GALAXY_FOCUS_ZOOM = 1.35;
const MIN_MANUAL_ZOOM = 0.7;
const MAX_MANUAL_ZOOM = 2.2;
// v2.3.0 -- "Reveal Constellation": the fit-bounds zoom range for a
// traced connected subgraph -- wide enough to comfortably show a
// small 2-3-hero cluster (near MIN) or a sprawling one spanning half
// the sky (near MAX) without ever exceeding the single-star focus
// zoom or falling below the default full-sky zoom.
const MIN_TRACE_ZOOM = 0.65;
const MAX_TRACE_ZOOM = 1.45;
// Hover camera drift -- "maybe only 20 pixels... enough that your
// brain feels 'I'm looking at this.'" 5% of the hovered star's offset
// from center, in viewBox user-space units (not literal screen px,
// but tuned to read as a comparably small nudge at default zoom).
const HOVER_DRIFT_FACTOR = 0.05;

/** A small, fixed set of decorative background stars -- purely
 * ambient, `aria-hidden`, never interactive -- generated once with the
 * same deterministic hash approach `universeProfile.ts` uses for real
 * character stars, not `Math.random()`, so the sky doesn't reshuffle
 * itself on every re-render. */
function buildBackgroundStars(count: number): Array<{ x: number; y: number; size: number; delay: number }> {
  const stars: Array<{ x: number; y: number; size: number; delay: number }> = [];
  let seed = 0x9e3779b9;

  for (let i = 0; i < count; i += 1) {
    seed = (Math.imul(seed, 48271) + 1) >>> 0;
    const x = (seed % 10000) / 10000 * VIEW_WIDTH;
    seed = (Math.imul(seed, 48271) + 1) >>> 0;
    const y = (seed % 10000) / 10000 * VIEW_HEIGHT;
    seed = (Math.imul(seed, 48271) + 1) >>> 0;
    const size = 1 + (seed % 1000) / 1000 * 1.6;
    seed = (Math.imul(seed, 48271) + 1) >>> 0;
    const delay = (seed % 5000) / 1000;

    stars.push({ x, y, size, delay });
  }

  return stars;
}

const BACKGROUND_STARS = buildBackgroundStars(140);

// v2.3.0 -- "shooting stars... nothing distracting, just enough to
// make it feel alive." A small, fixed, deterministic set (never
// `Math.random()` -- same determinism standard as
// `buildBackgroundStars()` above) of streak start points, each on its
// own long, staggered animation loop (see `universe-shooting-star` in
// CharacterUniverse.css) so they read as occasional, not constant.
const SHOOTING_STARS: Array<{ x: number; y: number; delay: number }> = [
  { x: 620, y: 180, delay: 0 },
  { x: 1180, y: 340, delay: 2.4 },
  { x: 340, y: 560, delay: 4.7 },
];

// v2.1.0 -- human-readable labels for `UniverseHeroStage`, reused both
// for each star's accessible name (screen readers) and, indirectly,
// as the source of truth for what each stage visually means.
const HERO_STAGE_LABELS: Record<UniverseHeroStage, string> = {
  draft: "Draft",
  crystal_cocoon: "Artwork Approved",
  rendering: "Rendering",
  published: "Portrait Published",
};

export interface CharacterUniverseProps {
  /** Full roster -- every star in the sky, regardless of filters. */
  characters: CanonEntity[];
  libraryProfiles: Map<string, LibraryCardProfile>;
  /** v2.1.0 -- same `LibraryEntityIndex` CharacterStudio.tsx already
   * builds once per roster change; `buildUniverseStars()` reads its
   * `voiceLinesByCharacterId` map to resolve each star's primary
   * VoiceLine audio for the hover-greeting feature. */
  libraryIndex: LibraryEntityIndex;
  /** The currently selected Character (Hero Command Deck owner), if
   * any -- rendered with a distinct selection ring. */
  selectedCharacterId: string | null;
  /** Ids that pass the Library's real search/role/readiness/portrait
   * filters (`visibleCharacters` in CharacterStudio.tsx) -- when
   * `filtersActive` is true, everything outside this set dims instead
   * of disappearing, and the camera glides toward the first match, the
   * same "search darkens the universe" behavior the PRD asks for,
   * driven by the exact filters Studio View already computes rather
   * than a second, parallel filter implementation. */
  highlightedIds: Set<string>;
  filtersActive: boolean;
  onSelectCharacter: (characterId: string) => void;
  /** v2.2.0 -- "cosmos" enables the full-viewport-only behaviors
   * (relationship-aware hover apparition, galaxy travel, wheel zoom,
   * "Nearby Bonds"/"Constellation Map" modes); "docked" (default) is
   * pixel-identical to v2.1.1. */
  variant?: "docked" | "cosmos";
  /** cosmos-only. "Quiet Sky" draws no hover-driven constellation
   * lines at all (only the permanent Fully-Complete/selected ones
   * every variant already draws); "Nearby Bonds" (the recommended
   * default) additionally reveals the hovered star's own bonds;
   * "Constellation Map" reveals every star's bonds at once. */
  constellationMode?: "quiet" | "nearby" | "map";
  /** cosmos-only. When set, stars outside this galaxy fade and the
   * camera centers on it -- "galaxy travel" (PRD section 13). */
  focusedGalaxy?: UniverseGalaxyKey | null;
  onGalaxyClick?: (galaxy: UniverseGalaxyKey) => void;
  /** cosmos-only. The "Galaxy labels" glass toggle. */
  showLabels?: boolean;
  /** cosmos-only. Bumping this integer recenters/resets the manual
   * wheel-zoom level -- "Reset View" / "Fit All Galaxies" (PRD section
   * 12; the two are collapsed into one control this pass, see the
   * architecture doc addendum for why). */
  resetViewSignal?: number;
  /** cosmos-only. "Hear Voice" apparition action -- delegated up to
   * `FocusCosmosShell` so this component never owns the ambient-
   * ducking audio engine itself. */
  onHearVoice?: (characterId: string, characterName: string, audioPath: string) => void;
  /** cosmos-only. "Escape or clicking empty space clears the
   * selection" -- wired to the background rect's `onClick` below, and
   * to the parent shell's "Reset View" control, so there are now two
   * ways back to the unfocused full-sky framing, not just the
   * document-level Escape handler. */
  onClearSelection?: () => void;
  /** v2.3.0 -- cosmos-only. "Reveal Constellation": the character
   * whose connected subgraph (their bonds, and everyone else's bonds
   * back to them, two hops out) should be traced, highlighted, and
   * fit inside the camera -- "these aren't characters, they're an
   * idea." Owned by the parent shell so it survives independently of
   * hover/selection. */
  traceTargetId?: string | null;
  onTraceConnections?: (characterId: string) => void;
}

export default function CharacterUniverse({
  characters,
  libraryProfiles,
  libraryIndex,
  selectedCharacterId,
  highlightedIds,
  filtersActive,
  onSelectCharacter,
  variant = "docked",
  constellationMode = "nearby",
  focusedGalaxy = null,
  onGalaxyClick,
  showLabels = true,
  resetViewSignal = 0,
  onHearVoice,
  onClearSelection,
  traceTargetId = null,
  onTraceConnections,
}: CharacterUniverseProps) {
  const isCosmos = variant === "cosmos";

  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [pendingFocusId, setPendingFocusId] = useState<string | null>(null);
  // v2.1.0 -- "hovering briefly plays a short VoiceLine greeting...
  // muted by default." Muted-by-default is a real toggle (off until
  // the person opts in), not a browser-autoplay-policy workaround --
  // this sandbox can't verify hover-triggered autoplay live, so the
  // honest, testable behavior is: audio only ever plays after an
  // explicit click on this toggle, which is itself the required user
  // gesture browsers need to unlock `<audio>.play()`. Docked-view
  // only -- cosmos's "Hear Voice" apparition action (see below)
  // supersedes it there.
  const [audioEnabled, setAudioEnabled] = useState(false);
  const selectTimeoutRef = useRef<number | null>(null);
  const greetingAudioRef = useRef<HTMLAudioElement | null>(null);

  // v2.2.0 -- cosmos-only hover apparition state. `apparitionVisible`
  // is delayed ~250ms behind `hoveredId` ("appear after ~200-300ms");
  // `pointerScreen` is real viewport pixels (`MouseEvent.clientX/Y`,
  // not SVG user-space) captured on the star itself, so the apparition
  // can anchor near the cursor with no SVG-to-screen coordinate math.
  const [apparitionVisible, setApparitionVisible] = useState(false);
  const [pointerScreen, setPointerScreen] = useState<{ x: number; y: number } | null>(null);
  const apparitionShowTimer = useRef<number | null>(null);
  const apparitionHideTimer = useRef<number | null>(null);

  // v2.2.0 -- cosmos-only manual wheel zoom, reset by bumping
  // `resetViewSignal` from the parent shell's "Reset View" control.
  const [manualZoom, setManualZoom] = useState(1);
  useEffect(() => {
    setManualZoom(1);
  }, [resetViewSignal]);

  useEffect(
    () => () => {
      if (selectTimeoutRef.current !== null) {
        window.clearTimeout(selectTimeoutRef.current);
      }
      if (apparitionShowTimer.current !== null) {
        window.clearTimeout(apparitionShowTimer.current);
      }
      if (apparitionHideTimer.current !== null) {
        window.clearTimeout(apparitionHideTimer.current);
      }
    },
    [],
  );

  const stars = useMemo(
    () => buildUniverseStars(characters, libraryProfiles, libraryIndex),
    [characters, libraryProfiles, libraryIndex],
  );

  const galaxies = useMemo(() => activeGalaxies(stars), [stars]);

  const starsById = useMemo(() => {
    const map = new Map<string, UniverseStar>();
    for (const star of stars) {
      map.set(star.character.id, star);
    }
    return map;
  }, [stars]);

  const hoveredStar = hoveredId ? starsById.get(hoveredId) ?? null : null;

  // v2.3.0 -- how many stars live in each galaxy, used to size that
  // galaxy's nebula cloud in cosmos mode ("own cloud... own
  // atmosphere") -- a denser galaxy gets a visibly larger, richer
  // cloud, entirely derived from real roster data, never a fixed
  // decorative size.
  const starsPerGalaxy = useMemo(() => {
    const counts = new Map<UniverseGalaxyKey, number>();
    for (const star of stars) {
      counts.set(star.galaxy, (counts.get(star.galaxy) ?? 0) + 1);
    }
    return counts;
  }, [stars]);

  // v2.3.0 -- "Reveal Constellation": the traced star plus everyone
  // reachable through real bonds within two hops (their own
  // `constellation` edges, and anyone else's edges pointing back at
  // them) -- "these aren't characters, they're an idea." Two hops
  // keeps the revealed cluster legible (a mentor's mentor's rival
  // would be a three-hop stretch that starts feeling arbitrary rather
  // than like one coherent idea).
  const traceStar = traceTargetId ? starsById.get(traceTargetId) ?? null : null;

  const traceConnectedIds = useMemo(() => {
    if (!traceStar) {
      return null;
    }

    const visited = new Set<string>([traceStar.character.id]);
    let frontier = [traceStar.character.id];

    for (let depth = 0; depth < 2; depth += 1) {
      const next: string[] = [];
      for (const id of frontier) {
        const source = starsById.get(id);
        if (!source) {
          continue;
        }
        for (const edge of source.constellation) {
          if (!visited.has(edge.toCharacterId)) {
            visited.add(edge.toCharacterId);
            next.push(edge.toCharacterId);
          }
        }
        for (const other of stars) {
          if (
            !visited.has(other.character.id) &&
            other.constellation.some((edge) => edge.toCharacterId === id)
          ) {
            visited.add(other.character.id);
            next.push(other.character.id);
          }
        }
      }
      frontier = next;
    }

    return visited;
  }, [traceStar, starsById, stars]);

  // The camera "slowly zooms out" to fit the whole revealed cluster --
  // a real bounding box over the traced stars' actual positions, not
  // a fixed zoom level, so a tight two-hero bond and a sprawling
  // eight-hero web both end up comfortably framed.
  const traceBounds = useMemo(() => {
    if (!traceConnectedIds) {
      return null;
    }

    let minX = Infinity;
    let minY = Infinity;
    let maxX = -Infinity;
    let maxY = -Infinity;

    for (const id of traceConnectedIds) {
      const star = starsById.get(id);
      if (!star) {
        continue;
      }
      minX = Math.min(minX, star.position.x);
      maxX = Math.max(maxX, star.position.x);
      minY = Math.min(minY, star.position.y);
      maxY = Math.max(maxY, star.position.y);
    }

    if (!Number.isFinite(minX)) {
      return null;
    }

    return {
      center: { x: (minX + maxX) / 2, y: (minY + maxY) / 2 },
      width: Math.max(maxX - minX, 260),
      height: Math.max(maxY - minY, 260),
    };
  }, [traceConnectedIds, starsById]);

  // "Search darkens the universe... the camera slowly flies toward
  // it." The first highlighted star (roster order, so it's stable
  // across re-renders) becomes the camera's focus target whenever
  // filters narrow the roster to a real subset.
  const searchFocusStar = useMemo(() => {
    if (!filtersActive || highlightedIds.size === 0 || highlightedIds.size === stars.length) {
      return null;
    }

    return stars.find((star) => highlightedIds.has(star.character.id)) ?? null;
  }, [filtersActive, highlightedIds, stars]);

  const clickFocusStar = pendingFocusId ? starsById.get(pendingFocusId) ?? null : null;
  const selectedStar = selectedCharacterId ? starsById.get(selectedCharacterId) ?? null : null;

  const focusStar = clickFocusStar ?? searchFocusStar ?? selectedStar;

  // v2.2.0 -- "galaxy travel": a focused galaxy takes priority over
  // everything except an in-flight click-focus (so clicking a star
  // mid-galaxy-focus still flies to it), and eases the required "the
  // camera centers on the galaxy" behavior onto the exact same camera
  // machinery the docked view already uses for stars.
  const galaxyFocusPoint =
    isCosmos && focusedGalaxy && !clickFocusStar ? GALAXY_CENTROIDS[focusedGalaxy] : null;

  // v2.3.0 -- "Reveal Constellation": "the camera slowly zooms out to
  // reveal the entire theorem." A live trace outranks every other
  // camera source (galaxy focus, star focus) -- once someone has
  // asked to see how an idea connects, the camera should show them
  // that and nothing else, even mid-galaxy-travel.
  const basePoint =
    traceBounds?.center ?? galaxyFocusPoint ?? (focusStar ? focusStar.position : VIEW_CENTER);

  // v2.3.0 -- hover camera drift: "maybe only 20 pixels... enough
  // that your brain feels 'I'm looking at this.'" Only active when
  // nothing more deliberate (a trace, a click-flight, a selection) is
  // already driving the camera -- a passive hover should never fight
  // an intentional camera move.
  const hoverDriftActive =
    isCosmos && hoveredStar && !traceBounds && !clickFocusStar && !selectedStar && !galaxyFocusPoint;

  const focusPoint = hoverDriftActive
    ? {
        x: basePoint.x + (hoveredStar!.position.x - VIEW_CENTER.x) * HOVER_DRIFT_FACTOR,
        y: basePoint.y + (hoveredStar!.position.y - VIEW_CENTER.y) * HOVER_DRIFT_FACTOR,
      }
    : basePoint;

  const baseZoom = traceBounds
    ? Math.min(
        Math.max(
          Math.min(VIEW_WIDTH / (traceBounds.width * 1.7), VIEW_HEIGHT / (traceBounds.height * 1.7)),
          MIN_TRACE_ZOOM,
        ),
        MAX_TRACE_ZOOM,
      )
    : galaxyFocusPoint
      ? GALAXY_FOCUS_ZOOM
      : focusStar
        ? FOCUS_ZOOM
        : DEFAULT_ZOOM;
  const zoom = baseZoom * (isCosmos ? manualZoom : 1);

  // Camera transform as an SVG `transform` *attribute* (not a CSS
  // `style.transform`) -- values are always in the viewBox's own user
  // units this way, no px/em ambiguity, and modern browsers still
  // animate attribute-driven `transform` changes via the CSS
  // `transition` rule on `.universe-camera` in the stylesheet.
  const cameraTransform = `translate(${VIEW_CENTER.x} ${VIEW_CENTER.y}) scale(${zoom}) translate(${-focusPoint.x} ${-focusPoint.y})`;

  const visibleStars = useMemo(
    () =>
      cullToViewport(stars, {
        x: 0,
        y: 0,
        width: VIEW_WIDTH,
        height: VIEW_HEIGHT,
      }),
    [stars],
  );

  const fidelityStars = useMemo(
    () => withFidelityTier(visibleStars, focusPoint),
    [visibleStars, focusPoint],
  );

  // v2.2.0 -- "on symbol hover... directly connected heroes remain
  // bright; unrelated heroes dim slightly." Bidirectional: a bond only
  // authored on one side of a pair (the real data's actual shape --
  // `dynamic` is written from one character's point of view) still
  // lights up both stars when either one is hovered.
  const hoverConnectedIds = useMemo(() => {
    if (!isCosmos || !hoveredStar || constellationMode === "quiet") {
      return null;
    }

    const connected = new Set<string>();
    for (const edge of hoveredStar.constellation) {
      connected.add(edge.toCharacterId);
    }
    for (const star of stars) {
      if (star.character.id === hoveredStar.character.id) {
        continue;
      }
      if (star.constellation.some((edge) => edge.toCharacterId === hoveredStar.character.id)) {
        connected.add(star.character.id);
      }
    }
    return connected;
  }, [isCosmos, hoveredStar, constellationMode, stars]);

  // v2.1.1 -- "Voice playback requires an intentional user action."
  // Hovering no longer plays anything by itself (v2.1.0's hover-
  // triggered effect is removed): the tooltip shows a speaker control
  // when greetings are on and the hovered star has a VoiceLine, and
  // only clicking (or keyboard-activating) that control calls
  // `.play()`. Moving between stars while greetings are on no longer
  // repeatedly triggers audio -- exactly the "more controlled and
  // elegant than direct hover autoplay" behavior asked for. Docked
  // view only -- cosmos routes "Hear Voice" through `onHearVoice`.
  function playGreeting(audioPath: string) {
    const audio = greetingAudioRef.current;

    if (!audio) {
      return;
    }

    if (audio.src !== audioPath) {
      audio.src = audioPath;
    }
    audio.currentTime = 0;
    audio.play().catch(() => {
      // Browser declined playback -- fail silently, same as v2.1.0.
    });
  }

  // v2.1.0 -- "Fully Complete -- radiant halo, constellation always
  // visible." A Fully Complete star's real narrative bonds draw
  // permanently, not just while selected; the selected star's own
  // constellation still draws too (unconditionally, as v2.0.0 shipped
  // it), deduplicated by React key if the two sets overlap.
  //
  // v2.2.0 -- cosmos adds two more sources, both opt-in via
  // `constellationMode`: the currently-hovered star ("Nearby Bonds",
  // the recommended default -- PRD section 11), and, for
  // "Constellation Map", every star at once.
  const constellationSourceStars = useMemo(() => {
    const sources = stars.filter((star) => star.state.isFullyComplete);
    if (selectedStar && !sources.includes(selectedStar)) {
      sources.push(selectedStar);
    }
    if (isCosmos && constellationMode === "nearby" && hoveredStar && !sources.includes(hoveredStar)) {
      sources.push(hoveredStar);
    }
    // v2.3.0 -- "Reveal Constellation" always draws every edge inside
    // the traced cluster, regardless of the ambient constellationMode
    // setting -- someone who explicitly asked to see a theorem's
    // connections shouldn't also have to be in "Constellation Map"
    // mode to actually see the lines.
    if (isCosmos && traceConnectedIds) {
      for (const star of stars) {
        if (traceConnectedIds.has(star.character.id) && !sources.includes(star)) {
          sources.push(star);
        }
      }
    }
    if (isCosmos && constellationMode === "map") {
      return stars;
    }
    return sources;
  }, [stars, selectedStar, isCosmos, constellationMode, hoveredStar, traceConnectedIds]);

  function activateStar(characterId: string) {
    if (prefersReducedMotion()) {
      onSelectCharacter(characterId);
      return;
    }

    // "The camera slowly flies toward it" -- zoom the camera to the
    // clicked star first, then hand off to the real selection (which
    // opens the Hero Command Deck via CharacterStudio's own existing
    // scroll/focus navigation in the docked view, or locks the
    // floating glass inspector in cosmos) once the flight has had
    // time to read.
    setPendingFocusId(characterId);

    if (selectTimeoutRef.current !== null) {
      window.clearTimeout(selectTimeoutRef.current);
    }

    selectTimeoutRef.current = window.setTimeout(() => {
      onSelectCharacter(characterId);
      setPendingFocusId(null);
    }, 550);
  }

  function handleStarKeyDown(event: KeyboardEvent<SVGGElement>, characterId: string) {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      activateStar(characterId);
    }
  }

  function handleStarEnter(characterId: string, event: MouseEvent<SVGGElement>) {
    setHoveredId(characterId);

    if (!isCosmos) {
      return;
    }

    setPointerScreen({ x: event.clientX, y: event.clientY });

    if (apparitionHideTimer.current !== null) {
      window.clearTimeout(apparitionHideTimer.current);
      apparitionHideTimer.current = null;
    }
    if (apparitionShowTimer.current !== null) {
      window.clearTimeout(apparitionShowTimer.current);
    }
    apparitionShowTimer.current = window.setTimeout(() => setApparitionVisible(true), 260);
  }

  function handleStarLeave(characterId: string) {
    if (!isCosmos) {
      setHoveredId((current) => (current === characterId ? null : current));
      return;
    }

    if (apparitionShowTimer.current !== null) {
      window.clearTimeout(apparitionShowTimer.current);
      apparitionShowTimer.current = null;
    }

    // A short grace period -- "the user should be able to move the
    // pointer from the star into the apparition" -- cancelled by the
    // apparition's own `onMouseEnter` below if the pointer lands there
    // in time.
    apparitionHideTimer.current = window.setTimeout(() => {
      setHoveredId((current) => (current === characterId ? null : current));
      setApparitionVisible(false);
    }, 180);
  }

  function handleWheelZoom(event: WheelEvent<SVGSVGElement>) {
    if (!isCosmos) {
      return;
    }
    event.preventDefault();
    setManualZoom((current) =>
      Math.min(MAX_MANUAL_ZOOM, Math.max(MIN_MANUAL_ZOOM, current + (event.deltaY > 0 ? -0.08 : 0.08))),
    );
  }

  const apparitionStar = isCosmos && apparitionVisible ? hoveredStar : null;

  // v2.3.0 -- "the character should talk to you." A real authored
  // line -- the hero's own first catchphrase, exactly as written in
  // their Canon `entity.yaml` -- stands in for scripted first-person
  // dialogue. Never fabricated: a hero with no catchphrases authored
  // yet simply shows no quote line, same honesty standard as the
  // "Portrait awaiting creation" fallback just below it.
  const apparitionQuote = apparitionStar
    ? readStringList(apparitionStar.character, "catchphrases")[0] ?? null
    : null;

  // Clamp the apparition near the cursor without letting it run off
  // either edge -- "flip position when near screen edges" (PRD
  // section 7), approximated with viewport-relative checks rather
  // than a real layout measurement pass (no live browser to measure
  // actual rendered card bounds in this sandbox).
  const apparitionFlipX =
    typeof window !== "undefined" && pointerScreen ? pointerScreen.x > window.innerWidth - 260 : false;
  const apparitionFlipY =
    typeof window !== "undefined" && pointerScreen ? pointerScreen.y > window.innerHeight - 260 : false;

  return (
    <div
      className={["character-universe", isCosmos ? "character-universe--cosmos" : ""]
        .filter(Boolean)
        .join(" ")}
    >
      <audio ref={greetingAudioRef} aria-hidden="true" />

      {!isCosmos && (
        <button
          type="button"
          className="universe-audio-toggle"
          aria-pressed={audioEnabled}
          onClick={() => setAudioEnabled((current) => !current)}
        >
          {audioEnabled ? "Voice greetings: on" : "Voice greetings: off"}
        </button>
      )}

      <svg
        className="character-universe-sky"
        viewBox={`0 0 ${VIEW_WIDTH} ${VIEW_HEIGHT}`}
        role="img"
        aria-label="Living Mathematical Universe -- select a star to open that hero"
        onWheel={isCosmos ? handleWheelZoom : undefined}
      >
        <defs>
          <radialGradient id="universe-vignette" cx="50%" cy="42%" r="75%">
            <stop offset="0%" stopColor="#12142a" />
            <stop offset="100%" stopColor="#05060c" />
          </radialGradient>
        </defs>

        <rect
          x="0"
          y="0"
          width={VIEW_WIDTH}
          height={VIEW_HEIGHT}
          fill="url(#universe-vignette)"
          onClick={isCosmos && onClearSelection ? () => onClearSelection() : undefined}
        />

        <g className="universe-bg-stars" aria-hidden="true">
          {BACKGROUND_STARS.map((star, index) => (
            <circle
              key={index}
              className="universe-bg-star"
              cx={star.x}
              cy={star.y}
              r={star.size}
              style={{ animationDelay: `${star.delay}s` }}
            />
          ))}
        </g>

        {isCosmos && (
          <g aria-hidden="true">
            {SHOOTING_STARS.map((star, index) => (
              <circle
                key={index}
                className="universe-shooting-star"
                cx={star.x}
                cy={star.y}
                r={1.6}
                style={{ animationDelay: `${star.delay}s` }}
              />
            ))}
          </g>
        )}

        <g className="universe-camera" transform={cameraTransform}>
          {/* v2.3.0 -- "galaxies should breathe... own cloud, own
           * color, own atmosphere." A soft radial-gradient cloud
           * behind each galaxy's stars, real-data-sized by
           * `starsPerGalaxy` (a denser galaxy reads as a visibly
           * larger, richer cloud -- never a fixed decorative size),
           * colored from `GALAXY_ACCENTS` so each galaxy reads as a
           * different *place*. Cosmos-only -- the docked view stays
           * exactly as flat/quiet as v2.1.1 shipped it. Rendered
           * first, so every star, edge, and label draws on top of it.
           * Staggered `animation-delay` per galaxy index gives the
           * "galaxies emerge one at a time" entrance its rhythm. */}
          {isCosmos &&
            galaxies.map((galaxy, index) => {
              const centroid = GALAXY_CENTROIDS[galaxy];
              const starCount = starsPerGalaxy.get(galaxy) ?? 0;
              const radius = Math.min(260, 130 + starCount * 14);
              return (
                <circle
                  key={`nebula-${galaxy}`}
                  className="universe-galaxy-nebula"
                  cx={centroid.x}
                  cy={centroid.y}
                  r={radius}
                  style={{
                    ["--nebula-color" as string]: GALAXY_ACCENTS[galaxy],
                    animationDelay: `${index * 0.18}s`,
                  }}
                />
              );
            })}

          {showLabels &&
            galaxies.map((galaxy, index) => {
              const centroid = GALAXY_CENTROIDS[galaxy];
              return (
                <text
                  key={galaxy}
                  className={[
                    "universe-galaxy-label",
                    isCosmos ? "universe-galaxy-label-interactive" : "",
                    isCosmos ? "universe-galaxy-label-emerge" : "",
                    focusedGalaxy === galaxy ? "universe-galaxy-label-focused" : "",
                  ]
                    .filter(Boolean)
                    .join(" ")}
                  x={centroid.x}
                  y={centroid.y - 190}
                  textAnchor="middle"
                  style={isCosmos ? { animationDelay: `${index * 0.18 + 0.1}s` } : undefined}
                  onClick={isCosmos && onGalaxyClick ? () => onGalaxyClick(galaxy) : undefined}
                >
                  {GALAXY_LABELS[galaxy]}
                </text>
              );
            })}

          {constellationSourceStars.flatMap((source) =>
            source.constellation.map((edge) => {
              const target = starsById.get(edge.toCharacterId);
              if (!target) {
                return null;
              }

              const kind = classifyRelationshipDynamic(edge.dynamic);

              return (
                <line
                  key={`${source.character.id}-${edge.toCharacterId}`}
                  className={[
                    "universe-constellation-edge",
                    `universe-constellation-edge-${kind}`,
                    source.state.isFullyComplete
                      ? "universe-constellation-edge-permanent"
                      : "",
                  ]
                    .filter(Boolean)
                    .join(" ")}
                  x1={source.position.x}
                  y1={source.position.y}
                  x2={target.position.x}
                  y2={target.position.y}
                >
                  <title>
                    {source.character.name} -- {target.character.name}: {edge.dynamic}
                  </title>
                </line>
              );
            }),
          )}

          {fidelityStars.map(({ fullFidelity, ...star }) => {
            const isSelected = star.character.id === selectedCharacterId;
            const isHovered = star.character.id === hoveredId;
            const isDimmed =
              filtersActive && highlightedIds.size > 0 && !highlightedIds.has(star.character.id);
            // v2.1.1 -- "selected star gains focus; nearby stars dim
            // slightly." A weaker, separate opacity step from the
            // search-driven `isDimmed` above (that one stays the
            // stronger "doesn't match your search" treatment) --
            // only applies when nothing already dims the star.
            const isDeselected =
              !isDimmed && Boolean(selectedCharacterId) && !isSelected;

            // v2.2.0 -- cosmos-only relationship-aware dim/brighten:
            // "directly connected heroes remain bright; unrelated
            // heroes dim slightly" while a star is hovered.
            const isRelatedToHover =
              hoverConnectedIds !== null && hoverConnectedIds.has(star.character.id);
            const isUnrelatedToHover =
              hoverConnectedIds !== null &&
              hoveredStar !== null &&
              star.character.id !== hoveredStar.character.id &&
              !isRelatedToHover;
            const isGalaxyFaded =
              isCosmos && focusedGalaxy !== null && star.galaxy !== focusedGalaxy;

            // v2.3.0 -- "Reveal Constellation": while a trace is live,
            // it takes over the brighten/dim story from hover -- the
            // traced cluster stays bright, everything else recedes,
            // "you suddenly realize these aren't characters, they're
            // an idea."
            const isTraceRelated =
              traceConnectedIds !== null && traceConnectedIds.has(star.character.id);
            const isTraceUnrelated = traceConnectedIds !== null && !isTraceRelated;

            const revealed = isSelected || isHovered;
            const hasPortrait = revealed && Boolean(star.portraitImageUrl);

            const stageLabel = HERO_STAGE_LABELS[star.state.stage];
            const statusParts = [
              stageLabel,
              star.state.hasVoicePulse ? "Voice Published" : null,
              star.state.hasOrbit ? "Story Complete" : null,
              star.state.isFullyComplete ? "Fully Complete" : null,
            ].filter((part): part is string => Boolean(part));

            return (
              <g
                key={star.character.id}
                className={[
                  "universe-star",
                  `universe-star-brightness-${star.state.brightness}`,
                  `universe-star-stage-${star.state.stage}`,
                  fullFidelity ? `universe-star-anim-${star.animation}` : "universe-star-anim-twinkle",
                  isSelected ? "universe-star-selected" : "",
                  isDimmed ? "universe-star-dimmed" : "",
                  isDeselected ? "universe-star-deselected" : "",
                  star.state.isFullyComplete ? "universe-star-fully-complete" : "",
                  isRelatedToHover ? "universe-star-hover-related" : "",
                  isUnrelatedToHover ? "universe-star-hover-unrelated" : "",
                  isGalaxyFaded ? "universe-star-galaxy-faded" : "",
                  isTraceRelated ? "universe-star-trace-related" : "",
                  isTraceUnrelated ? "universe-star-trace-unrelated" : "",
                ]
                  .filter(Boolean)
                  .join(" ")}
                style={{
                  ["--star-accent" as string]: star.accent,
                  animationDelay: `${star.animationDelaySeconds}s`,
                }}
                transform={`translate(${star.position.x} ${star.position.y})`}
                tabIndex={0}
                role="button"
                aria-label={`${star.character.name} -- ${star.role}${
                  star.primaryBookRoman ? `, Book ${star.primaryBookRoman}` : ""
                }, ${statusParts.join(", ")}`}
                onMouseEnter={(event) => handleStarEnter(star.character.id, event)}
                onMouseMove={
                  isCosmos
                    ? (event) => setPointerScreen({ x: event.clientX, y: event.clientY })
                    : undefined
                }
                onMouseLeave={() => handleStarLeave(star.character.id)}
                onFocus={() => setHoveredId(star.character.id)}
                onBlur={() =>
                  setHoveredId((current) => (current === star.character.id ? null : current))
                }
                onClick={() => activateStar(star.character.id)}
                onKeyDown={(event) => handleStarKeyDown(event, star.character.id)}
              >
                {/* v2.1.1 -- "Use only one visible state treatment at a
                 * time." `computeStarState()` already makes stage a
                 * single value (draft/crystal_cocoon/rendering/
                 * published), so the cocoon shell, rendering pulse,
                 * and radiant halo below are already mutually
                 * exclusive by construction -- isFullyComplete only
                 * ever co-occurs with stage "published". The orbit
                 * ring (Story Complete) and voice-pulse ring (Voice
                 * Published) from v2.0.0/v2.1.0 are removed here as
                 * *permanent* rings -- those two signals still exist
                 * in `star.state` and still surface in the tooltip,
                 * aria-label, and Hero Inspector, just not stacked
                 * onto every star as extra always-on rings. */}
                {star.state.isFullyComplete ? (
                  <circle className="universe-star-radiant-halo" r={38} />
                ) : null}

                <circle className="universe-star-selection-ring" r={30} />
                <circle className="universe-star-halo" r={26} />

                {/* "Artwork Approved -- crystal cocoon" -- a faceted
                 * shell around the core, real and data-driven (stage
                 * comes straight off `LibraryPortrait.status`), not a
                 * decorative flourish. */}
                {star.state.stage === "crystal_cocoon" ? (
                  <polygon
                    className="universe-star-cocoon"
                    points="0,-22 19,-11 19,11 0,22 -19,11 -19,-11"
                  />
                ) : null}

                {/* "Rendering -- light pulses" -- an expanding ring
                 * distinct from the voice-pulse ring below (different
                 * color/timing), since a portrait can be rendering
                 * while a Voice Line is already published. */}
                {star.state.stage === "rendering" ? (
                  <circle className="universe-star-rendering-pulse" r={16} />
                ) : null}

                <circle className="universe-star-core" r={16} />

                {star.animation === "particle-curve" ? (
                  <circle className="universe-star-particle" r={2.4} />
                ) : null}

                {star.animation === "morph" && star.morphCycle && star.morphCycle.length > 0 ? (
                  // Stacked glyphs, each visible for its own slice of a
                  // shared cycle via a `steps()` opacity keyframe offset
                  // by `animationDelay` -- "x -> y -> z -> x", declarative
                  // CSS only, no per-frame JS text-swapping timer.
                  star.morphCycle.map((glyph, index) => (
                    <text
                      key={glyph}
                      className="universe-star-symbol universe-star-morph-glyph"
                      textAnchor="middle"
                      dominantBaseline="central"
                      style={{
                        animationDelay: `${star.animationDelaySeconds + index * (3 / star.morphCycle!.length)}s`,
                      }}
                    >
                      {glyph}
                    </text>
                  ))
                ) : (
                  <text className="universe-star-symbol" textAnchor="middle" dominantBaseline="central">
                    {star.symbol}
                  </text>
                )}

                {hasPortrait ? (
                  <image
                    className="universe-star-portrait"
                    href={star.portraitImageUrl ?? undefined}
                    x={-20}
                    y={-46}
                    width={40}
                    height={40}
                    clipPath="circle(20px at 20px 20px)"
                  />
                ) : null}

              </g>
            );
          })}
        </g>
      </svg>

      {!isCosmos && hoveredStar ? (
        // v2.1.1 -- "Hover tooltips should be concise." Down to
        // exactly what item 11 asks for: name, symbol · galaxy,
        // readiness fraction, one optional state line -- Book and the
        // full role sentence moved out (still available in the Hero
        // Inspector once the star is selected). The speaker control
        // only appears when greetings are on AND this hero actually
        // has a playable VoiceLine; clicking it is the one and only
        // way audio plays (see `playGreeting` above).
        <div className="universe-tooltip" role="status">
          <p className="universe-tooltip-name">{hoveredStar.character.name}</p>
          <p className="universe-tooltip-meta">
            {hoveredStar.symbol} · {GALAXY_LABELS[hoveredStar.galaxy]}
          </p>
          <p className="universe-tooltip-meta">
            {hoveredStar.readinessRatio > 0
              ? `${Math.round(hoveredStar.readinessRatio * 100)}% ready`
              : "Draft"}
          </p>
          {audioEnabled && hoveredStar.voiceAudioPath ? (
            <button
              type="button"
              className="universe-tooltip-speaker"
              aria-label={`Play ${hoveredStar.character.name}'s greeting`}
              onClick={(event) => {
                event.stopPropagation();
                playGreeting(hoveredStar.voiceAudioPath as string);
              }}
            >
              <span aria-hidden="true">&#128266;</span> Hear greeting
            </button>
          ) : null}
        </div>
      ) : null}

      {apparitionStar && pointerScreen ? (
        // v2.2.0 -- "the signature interaction": a character
        // apparition, not a conventional tooltip card. Positioned in
        // real viewport pixels near the cursor (`pointerScreen`, set
        // on the star's own mouse events -- see `handleStarEnter`
        // above), flipped away from whichever screen edge it's
        // closest to. `onMouseEnter` here cancels the star's leave-
        // grace-period timer so the pointer can travel from the star
        // into the apparition without it vanishing first.
        <div
          className={[
            "universe-apparition",
            apparitionFlipX ? "universe-apparition--flip-x" : "",
            apparitionFlipY ? "universe-apparition--flip-y" : "",
          ]
            .filter(Boolean)
            .join(" ")}
          style={{
            left: pointerScreen.x,
            top: pointerScreen.y,
            ["--accent" as string]: apparitionStar.accent,
          }}
          onMouseEnter={() => {
            if (apparitionHideTimer.current !== null) {
              window.clearTimeout(apparitionHideTimer.current);
              apparitionHideTimer.current = null;
            }
          }}
          onMouseLeave={() => {
            setHoveredId(null);
            setApparitionVisible(false);
          }}
        >
          {apparitionStar.portraitImageUrl ? (
            <div className="universe-apparition-portrait">
              <img src={apparitionStar.portraitImageUrl} alt="" />
            </div>
          ) : (
            <div className="universe-apparition-symbol" aria-hidden="true">
              {apparitionStar.symbol}
            </div>
          )}

          {/* v2.3.0 -- "the character should talk to you... not a
           * popup, a manifestation." First-person intro built from the
           * hero's own real name and role (never fabricated dialogue),
           * followed by their own authored catchphrase when one
           * exists. */}
          <p className="universe-apparition-intro">
            I am {apparitionStar.character.name}.
          </p>
          <p className="universe-apparition-role">
            {apparitionStar.symbol} · {apparitionStar.role}
          </p>
          {apparitionQuote ? (
            <p className="universe-apparition-quote">&ldquo;{apparitionQuote}&rdquo;</p>
          ) : null}

          {!apparitionStar.portraitImageUrl ? (
            <p className="universe-apparition-pending">Portrait awaiting creation</p>
          ) : null}

          <div className="universe-apparition-actions">
            <button type="button" onClick={() => onSelectCharacter(apparitionStar.character.id)}>
              Meet Me
            </button>
            {apparitionStar.voiceAudioPath && onHearVoice ? (
              <button
                type="button"
                onClick={() =>
                  onHearVoice(
                    apparitionStar.character.id,
                    apparitionStar.character.name,
                    apparitionStar.voiceAudioPath as string,
                  )
                }
              >
                Hear My Voice
              </button>
            ) : (
              <button type="button" disabled>
                Voice not yet published
              </button>
            )}
            {onTraceConnections ? (
              <button
                type="button"
                onClick={() => onTraceConnections(apparitionStar.character.id)}
              >
                Reveal Constellation
              </button>
            ) : null}
          </div>
        </div>
      ) : null}
    </div>
  );
}
