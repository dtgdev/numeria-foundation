import { useEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent } from "react";

import "./CharacterUniverse.css";

import type { CanonEntity } from "../../../../api";

import { prefersReducedMotion } from "../../characterNavigation";
import type { LibraryCardProfile } from "../../characterProfile";
import {
  GALAXY_CENTROIDS,
  GALAXY_LABELS,
  activeGalaxies,
  buildUniverseStars,
  cullToViewport,
  withFidelityTier,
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
 */

const VIEW_WIDTH = 1600;
const VIEW_HEIGHT = 1000;
const VIEW_CENTER = { x: VIEW_WIDTH / 2, y: VIEW_HEIGHT / 2 };
const DEFAULT_ZOOM = 1;
const FOCUS_ZOOM = 1.55;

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

export interface CharacterUniverseProps {
  /** Full roster -- every star in the sky, regardless of filters. */
  characters: CanonEntity[];
  libraryProfiles: Map<string, LibraryCardProfile>;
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
}

export default function CharacterUniverse({
  characters,
  libraryProfiles,
  selectedCharacterId,
  highlightedIds,
  filtersActive,
  onSelectCharacter,
}: CharacterUniverseProps) {
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [pendingFocusId, setPendingFocusId] = useState<string | null>(null);
  const selectTimeoutRef = useRef<number | null>(null);

  useEffect(
    () => () => {
      if (selectTimeoutRef.current !== null) {
        window.clearTimeout(selectTimeoutRef.current);
      }
    },
    [],
  );

  const stars = useMemo(
    () => buildUniverseStars(characters, libraryProfiles),
    [characters, libraryProfiles],
  );

  const galaxies = useMemo(() => activeGalaxies(stars), [stars]);

  const starsById = useMemo(() => {
    const map = new Map<string, UniverseStar>();
    for (const star of stars) {
      map.set(star.character.id, star);
    }
    return map;
  }, [stars]);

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
  const focusPoint = focusStar ? focusStar.position : VIEW_CENTER;
  const zoom = focusStar ? FOCUS_ZOOM : DEFAULT_ZOOM;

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

  const hoveredStar = hoveredId ? starsById.get(hoveredId) ?? null : null;

  function activateStar(characterId: string) {
    if (prefersReducedMotion()) {
      onSelectCharacter(characterId);
      return;
    }

    // "The camera slowly flies toward it" -- zoom the camera to the
    // clicked star first, then hand off to the real selection (which
    // opens the Hero Command Deck via CharacterStudio's own existing
    // scroll/focus navigation) once the flight has had time to read.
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

  return (
    <div className="character-universe">
      <svg
        className="character-universe-sky"
        viewBox={`0 0 ${VIEW_WIDTH} ${VIEW_HEIGHT}`}
        role="img"
        aria-label="Living Mathematical Universe -- select a star to open that hero"
      >
        <defs>
          <radialGradient id="universe-vignette" cx="50%" cy="42%" r="75%">
            <stop offset="0%" stopColor="#12142a" />
            <stop offset="100%" stopColor="#05060c" />
          </radialGradient>
        </defs>

        <rect x="0" y="0" width={VIEW_WIDTH} height={VIEW_HEIGHT} fill="url(#universe-vignette)" />

        <g aria-hidden="true">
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

        <g className="universe-camera" transform={cameraTransform}>
          {galaxies.map((galaxy) => {
            const centroid = GALAXY_CENTROIDS[galaxy];
            return (
              <text
                key={galaxy}
                className="universe-galaxy-label"
                x={centroid.x}
                y={centroid.y - 190}
                textAnchor="middle"
              >
                {GALAXY_LABELS[galaxy]}
              </text>
            );
          })}

          {selectedStar &&
            selectedStar.constellation.map((edge) => {
              const target = starsById.get(edge.toCharacterId);
              if (!target) {
                return null;
              }

              return (
                <line
                  key={`${selectedStar.character.id}-${edge.toCharacterId}`}
                  className="universe-constellation-edge"
                  x1={selectedStar.position.x}
                  y1={selectedStar.position.y}
                  x2={target.position.x}
                  y2={target.position.y}
                />
              );
            })}

          {fidelityStars.map(({ fullFidelity, ...star }) => {
            const isSelected = star.character.id === selectedCharacterId;
            const isHovered = star.character.id === hoveredId;
            const isDimmed =
              filtersActive && highlightedIds.size > 0 && !highlightedIds.has(star.character.id);
            const revealed = isSelected || isHovered;
            const hasPortrait = revealed && Boolean(star.portraitImageUrl);

            return (
              <g
                key={star.character.id}
                className={[
                  "universe-star",
                  `universe-star-brightness-${star.state.brightness}`,
                  fullFidelity ? `universe-star-anim-${star.animation}` : "universe-star-anim-twinkle",
                  isSelected ? "universe-star-selected" : "",
                  isDimmed ? "universe-star-dimmed" : "",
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
                }`}
                onMouseEnter={() => setHoveredId(star.character.id)}
                onMouseLeave={() =>
                  setHoveredId((current) => (current === star.character.id ? null : current))
                }
                onFocus={() => setHoveredId(star.character.id)}
                onBlur={() =>
                  setHoveredId((current) => (current === star.character.id ? null : current))
                }
                onClick={() => activateStar(star.character.id)}
                onKeyDown={(event) => handleStarKeyDown(event, star.character.id)}
              >
                {star.state.hasOrbit ? (
                  <circle className="universe-star-orbit" r={34} />
                ) : null}

                <circle className="universe-star-selection-ring" r={30} />
                <circle className="universe-star-halo" r={26} />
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

                {star.state.hasVoicePulse ? <circle className="universe-star-voice-pulse" r={16} /> : null}
              </g>
            );
          })}
        </g>
      </svg>

      {hoveredStar ? (
        <div className="universe-tooltip" role="status">
          <p className="universe-tooltip-name">{hoveredStar.character.name}</p>
          <p className="universe-tooltip-role">{hoveredStar.role}</p>
          <p className="universe-tooltip-meta">
            {hoveredStar.primaryBookRoman ? `Book ${hoveredStar.primaryBookRoman} · ` : ""}
            {Math.round(hoveredStar.readinessRatio * 100)}% ready
          </p>
        </div>
      ) : null}
    </div>
  );
}
