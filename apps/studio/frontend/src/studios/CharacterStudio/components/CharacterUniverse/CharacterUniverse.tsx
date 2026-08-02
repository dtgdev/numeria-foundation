import { useEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent, MouseEvent, WheelEvent } from "react";

import "./CharacterUniverse.css";

import type { CanonEntity } from "../../../../api";
import { listGalaxies, type GalaxyExplorationState } from "../../../../api/galaxies";
import { listConstellations } from "../../../../api/constellations";

import { prefersReducedMotion } from "../../characterNavigation";
import { readStringList, type LibraryCardProfile, type LibraryEntityIndex } from "../../characterProfile";
import {
  GALAXY_ACCENTS,
  GALAXY_CENTROIDS,
  GALAXY_LABEL_OFFSETS,
  GALAXY_LABELS,
  GALAXY_SUBTITLES,
  GALAXY_TITLES,
  TRIGONOMETRY_CHARACTER_ID,
  TRIGONOMETRY_LABEL,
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
// v3.0.0 -- "The Great Mathematical Galaxy Expansion" widened the
// layout space from 1800x1250 to fit a 4-column x 3-row grid of all
// 12 governed discipline galaxies plus Uncharted Space on its own
// row below (see GALAXY_CENTROIDS in universeProfile.ts for the
// exact grid). Every bound in this module (background star scatter,
// SVG viewBox, camera-fit math) is already derived from these two
// constants, so widening them is the only change needed here.
const VIEW_WIDTH = 2320;
const VIEW_HEIGHT = 1700;
const VIEW_CENTER = { x: VIEW_WIDTH / 2, y: VIEW_HEIGHT / 2 };
const DEFAULT_ZOOM = 1;
const FOCUS_ZOOM = 1.55;
const GALAXY_FOCUS_ZOOM = 1.35;
// v3.3.0 -- "Task 4: Cosmos Expansion and Navigation". The search
// topology's middle stop -- "Universe -> Galaxy -> Constellation ->
// Hero" -- gets its own zoom tier between a bare galaxy-travel
// (GALAXY_FOCUS_ZOOM) and a single-star focus (FOCUS_ZOOM), so
// landing on a matched Constellation's own `camera_anchor` visibly
// reads as "closer than the whole galaxy, not yet a single hero."
const CONSTELLATION_FOCUS_ZOOM = 1.45;
// v2.5.0 -- Task 3 "Celestial Composition": the cosmos-only selected-
// hero inspector (FocusCosmosShell's .focus-cosmos-inspector) is
// docked to the right edge of the viewport -- centering the camera
// exactly on a selected star puts it directly behind that panel. This
// is how far past the star's own position (view-space units, to the
// right) the focus point is nudged, which shifts the star's
// on-screen position left of center instead -- "off-center when
// appropriate," leaving the panel's side of the screen clear.
const SELECTED_HERO_OFFSET_X = 90;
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
// v2.4.0 -- Task 3 clamp: the PRD calls for "10-24px, never changing
// zoom" -- the raw factor above can exceed that for stars far from
// center, so the resulting offset vector's magnitude is clamped to
// this ceiling (viewBox user-space units, tuned 1:1 with screen px at
// default zoom) before it ever reaches the camera transform.
const HOVER_DRIFT_MAX_PX = 24;
// v2.4.0 -- Task 2 three-layer parallax: the midground (nebulae +
// galaxy labels) drifts less than the foreground (constellation edges
// + hero stars) as the camera moves, so galaxy travel and hover drift
// both read as depth rather than a single flat plane sliding.
const MIDGROUND_PARALLAX_FACTOR = 0.55;

// v3.3.0 -- "Task 4: Cosmos Expansion and Navigation". "Reset Camera
// should frame every galaxy, maintain consistent margins, avoid
// clipping labels, preserve readability" -- and "camera framing
// adapts automatically" as the universe grows. Before this release
// the unfocused default camera was just the identity view (zoom 1,
// centered on the fixed VIEW_CENTER) -- coincidentally close to
// correct at exactly 12 galaxies + Uncharted, but a hardcoded
// coincidence, not a computed fit: nothing recalculates it if a
// future galaxy lands further out, and nothing accounts for the
// vertical room a title/subtitle/exploration-detail label stack
// needs above a top-row galaxy versus a nebula's own radius below
// it. `computeCosmosFit()` replaces that hardcoded fallback with a
// real fit-bounds computation over the galaxies actually being
// rendered (`activeGalaxies()`'s own output, not every possible key)
// -- the same "fit a bounding box into the viewBox, clamp the zoom"
// shape `traceBounds`'s own MIN/MAX_TRACE_ZOOM clamp already
// established for Reveal Constellation, applied here to "the whole
// sky" instead of one traced subgraph.
//
// GALAXY_LABEL_CLEARANCE_TOP: the tallest a galaxy's own label stack
// ever gets above its centroid -- the largest tier offset
// (`isSelectedGalaxy` -> 208px, see the label-rendering block below)
// plus room for the subtitle/unexplored-detail/constellation-count
// lines beneath the title, so a top-row galaxy's own title is never
// clipped by the fitted frame's top edge.
const GALAXY_LABEL_CLEARANCE_TOP = 260;
// GALAXY_NEBULA_MAX_RADIUS: the largest a nebula cloud ever renders
// (`Math.min(260, 130 + starCount * 14)` in the nebula-rendering
// block below) -- used as the fit-bounds margin on every other edge,
// so a dense galaxy's own atmosphere is never clipped either.
const GALAXY_NEBULA_MAX_RADIUS = 260;
// COSMOS_FIT_MARGIN: extra breathing room on every edge beyond the
// label/nebula clearance above -- "maintain consistent margins," a
// fixed value so every Reset Camera frame reads the same regardless
// of how many galaxies are currently active.
const COSMOS_FIT_MARGIN = 90;
// The fit's own zoom is clamped the same way `traceBounds`'s is:
// never zoomed in past the classic single-screen "whole sky" view
// (1.0, matching the old hardcoded DEFAULT_ZOOM this replaces) even
// if today's active galaxy set happens to be small, and never zoomed
// out past a readability floor even if a future release's galaxy
// count grows far beyond today's 12 -- "expanded universe remains
// readable" / "preserve readability."
const MIN_COSMOS_FIT_ZOOM = 0.55;
const MAX_COSMOS_FIT_ZOOM = 1;

/** Fit-bounds camera framing for "every galaxy currently on the map"
 * -- `Reset Camera`'s real destination once no star/galaxy/trace is
 * driving the camera. Pure function of the active galaxy list (via
 * `GALAXY_CENTROIDS`, which is itself static layout data), so it's
 * cheap to recompute in a `useMemo` keyed only on that list, and it
 * automatically reframes itself the moment a future release adds a
 * galaxy further from today's grid -- no per-release VIEW_WIDTH/
 * VIEW_HEIGHT hand-tuning required for Reset Camera to keep working. */
function computeCosmosFit(galaxyKeys: UniverseGalaxyKey[]): { center: { x: number; y: number }; zoom: number } {
  if (galaxyKeys.length === 0) {
    return { center: VIEW_CENTER, zoom: DEFAULT_ZOOM };
  }

  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;

  for (const key of galaxyKeys) {
    const centroid = GALAXY_CENTROIDS[key];
    minX = Math.min(minX, centroid.x);
    maxX = Math.max(maxX, centroid.x);
    minY = Math.min(minY, centroid.y);
    maxY = Math.max(maxY, centroid.y);
  }

  minX -= GALAXY_NEBULA_MAX_RADIUS + COSMOS_FIT_MARGIN;
  maxX += GALAXY_NEBULA_MAX_RADIUS + COSMOS_FIT_MARGIN;
  minY -= GALAXY_LABEL_CLEARANCE_TOP + COSMOS_FIT_MARGIN;
  maxY += GALAXY_NEBULA_MAX_RADIUS + COSMOS_FIT_MARGIN;

  const width = maxX - minX;
  const height = maxY - minY;
  const center = { x: (minX + maxX) / 2, y: (minY + maxY) / 2 };
  const zoom = Math.min(
    Math.max(Math.min(VIEW_WIDTH / width, VIEW_HEIGHT / height), MIN_COSMOS_FIT_ZOOM),
    MAX_COSMOS_FIT_ZOOM,
  );

  return { center, zoom };
}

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

// v2.4.0 -- Task 2 "discipline-specific visual character per galaxy."
// Scoped, per the PRD's own instruction, to exactly the galaxies with
// real characters assigned today in `IDENTITY_BY_CHARACTER_ID`
// (calculus, algebra, linear-algebra, number-theory, probability) --
// `geometry` and `logic` have zero real characters as of this release
// and intentionally keep the plain nebula-only treatment rather than
// invented decoration for an empty galaxy. Every point below is
// computed from the galaxy's own key + radius (deterministic, no
// `Math.random()`) so the pattern is stable across re-renders and
// unique per galaxy without needing extra per-character data.
function hashSeed(key: string): number {
  let seed = 0x811c9dc5;
  for (let i = 0; i < key.length; i += 1) {
    seed = (Math.imul(seed ^ key.charCodeAt(i), 16777619)) >>> 0;
  }
  return seed;
}

function seededUnit(seed: number, salt: number): number {
  const value = (Math.imul(seed + salt, 2654435761) >>> 0) % 10000;
  return value / 10000;
}

// v2.5.0 -- "Celestial Universe Polish" Task 1: "Perfect circles must
// no longer be visible." Builds a closed, smoothly-curved, irregular
// blob outline centered on the origin -- a fixed number of points
// scattered around a circle with seeded per-point radius jitter, then
// connected as a closed quadratic spline (each source point is a
// curve control point, the curve actually passes through the
// midpoint between consecutive points) so the boundary reads as an
// organic cloud edge rather than a jagged polygon. Deterministic --
// same galaxy, same seed, same shape every render -- never
// `Math.random()`, matching every other decorative shape in this
// file.
function buildNebulaBlobPath(seed: number, saltBase: number, radius: number, pointCount: number, jitter: number): string {
  const points: Array<{ x: number; y: number }> = [];
  for (let i = 0; i < pointCount; i += 1) {
    const angle = (i / pointCount) * Math.PI * 2;
    const wobble = 1 - jitter / 2 + seededUnit(seed, saltBase + i * 13) * jitter;
    const r = radius * wobble;
    points.push({ x: Math.cos(angle) * r, y: Math.sin(angle) * r });
  }

  const mid = (a: { x: number; y: number }, b: { x: number; y: number }) => ({
    x: (a.x + b.x) / 2,
    y: (a.y + b.y) / 2,
  });

  const start = mid(points[points.length - 1], points[0]);
  let d = `M ${start.x.toFixed(1)},${start.y.toFixed(1)} `;
  for (let i = 0; i < points.length; i += 1) {
    const next = points[(i + 1) % points.length];
    const m = mid(points[i], next);
    d += `Q ${points[i].x.toFixed(1)},${points[i].y.toFixed(1)} ${m.x.toFixed(1)},${m.y.toFixed(1)} `;
  }
  return `${d}Z`;
}

// v2.5.0 -- Task 1: a soft, open, gently-curved stroke drifting near
// a nebula's edge -- "atmospheric wisps." Built the same way as the
// blob outline above (seeded points + quadratic-through-midpoints
// smoothing) but left open (no closing `Z`) and confined to an arc
// rather than a full loop, so it reads as a trailing streamer, not
// another ring.
function buildNebulaWispPath(seed: number, saltBase: number, radius: number): string {
  const pointCount = 5;
  const arcSpan = Math.PI * (0.7 + seededUnit(seed, saltBase) * 0.4);
  const arcStart = seededUnit(seed, saltBase + 1) * Math.PI * 2;
  const points: Array<{ x: number; y: number }> = [];
  for (let i = 0; i < pointCount; i += 1) {
    const t = i / (pointCount - 1);
    const angle = arcStart + t * arcSpan;
    const wobble = 0.78 + seededUnit(seed, saltBase + 2 + i * 9) * 0.34;
    const r = radius * wobble;
    points.push({ x: Math.cos(angle) * r, y: Math.sin(angle) * r });
  }

  let d = `M ${points[0].x.toFixed(1)},${points[0].y.toFixed(1)} `;
  for (let i = 1; i < points.length - 1; i += 1) {
    const mx = (points[i].x + points[i + 1].x) / 2;
    const my = (points[i].y + points[i + 1].y) / 2;
    d += `Q ${points[i].x.toFixed(1)},${points[i].y.toFixed(1)} ${mx.toFixed(1)},${my.toFixed(1)} `;
  }
  const last = points[points.length - 1];
  d += `T ${last.x.toFixed(1)},${last.y.toFixed(1)}`;
  return d;
}

/** Cosmos-only decorative marks layered over a galaxy's nebula cloud,
 * one visual family per discipline -- "flowing curves" for Calculus,
 * "crystalline" facets for Algebra, "dense clusters" for Number
 * Theory, "vector ribbons/grids" for Linear Algebra, and a "shifting
 * particle cloud" for Probability. Purely decorative and
 * `aria-hidden`; the real per-star content (symbol, portrait, status)
 * is unaffected. */
function GalaxyAtmosphereDetail({ galaxy, radius }: { galaxy: UniverseGalaxyKey; radius: number }) {
  const seed = hashSeed(galaxy);

  if (galaxy === "calculus") {
    // "Flowing curves... a spiral." An Archimedean spiral traced from
    // the core outward, echoing the accumulation/rate-of-change
    // character of the discipline itself.
    const points: string[] = [];
    const turns = 2.4;
    const steps = 28;
    for (let i = 0; i <= steps; i += 1) {
      const t = i / steps;
      const angle = t * turns * Math.PI * 2 + seededUnit(seed, 1) * Math.PI * 2;
      const r = radius * 0.12 + radius * 0.62 * t;
      points.push(`${(Math.cos(angle) * r).toFixed(1)},${(Math.sin(angle) * r).toFixed(1)}`);
    }
    return (
      <polyline
        className="universe-galaxy-atmosphere universe-galaxy-atmosphere-calculus"
        points={points.join(" ")}
      />
    );
  }

  if (galaxy === "algebra") {
    // "Crystalline patterns." A handful of overlapping angular
    // facets, deterministically sized/rotated off the galaxy's own
    // seed so every algebra-family galaxy still reads as distinctly
    // faceted without literally repeating one fixed shape.
    const facetCount = 4;
    const facets = Array.from({ length: facetCount }, (_, i) => {
      const baseAngle = (i / facetCount) * Math.PI * 2 + seededUnit(seed, i * 7 + 2) * 0.6;
      const size = radius * (0.3 + seededUnit(seed, i * 11 + 3) * 0.25);
      const cx = Math.cos(baseAngle) * radius * 0.32;
      const cy = Math.sin(baseAngle) * radius * 0.32;
      const rotate = seededUnit(seed, i * 13 + 5) * 60;
      const points = [0, 1, 2, 3, 4, 5]
        .map((p) => {
          const a = (p / 6) * Math.PI * 2;
          return `${(cx + Math.cos(a) * size).toFixed(1)},${(cy + Math.sin(a) * size).toFixed(1)}`;
        })
        .join(" ");
      return (
        <polygon
          key={i}
          className="universe-galaxy-atmosphere universe-galaxy-atmosphere-algebra"
          points={points}
          style={{ animationDelay: `${i * 0.4}s`, transformOrigin: `${cx}px ${cy}px`, ["--facet-rotate" as string]: `${rotate}deg` }}
        />
      );
    });
    return <>{facets}</>;
  }

  if (galaxy === "number-theory") {
    // "Dense clusters." Small tight groups of points rather than one
    // even scatter -- a handful of cluster centers, each with a
    // handful of nearby dots, echoing how number-theoretic structure
    // clumps (primes, residue classes) rather than spreading evenly.
    const clusterCount = 4;
    const dotsPerCluster = 5;
    const dots: Array<{ cx: number; cy: number; r: number; delay: number }> = [];
    for (let c = 0; c < clusterCount; c += 1) {
      const clusterAngle = seededUnit(seed, c * 17 + 1) * Math.PI * 2;
      const clusterDist = radius * (0.25 + seededUnit(seed, c * 19 + 2) * 0.4);
      const centerX = Math.cos(clusterAngle) * clusterDist;
      const centerY = Math.sin(clusterAngle) * clusterDist;
      for (let d = 0; d < dotsPerCluster; d += 1) {
        const jitterAngle = seededUnit(seed, c * 23 + d * 5 + 3) * Math.PI * 2;
        const jitterDist = seededUnit(seed, c * 29 + d * 7 + 4) * radius * 0.12;
        dots.push({
          cx: centerX + Math.cos(jitterAngle) * jitterDist,
          cy: centerY + Math.sin(jitterAngle) * jitterDist,
          r: 1.4 + seededUnit(seed, c * 31 + d * 9 + 5) * 1.2,
          delay: seededUnit(seed, c * 37 + d * 11 + 6) * 4,
        });
      }
    }
    return (
      <>
        {dots.map((dot, i) => (
          <circle
            key={i}
            className="universe-galaxy-atmosphere universe-galaxy-atmosphere-number-theory"
            cx={dot.cx}
            cy={dot.cy}
            r={dot.r}
            style={{ animationDelay: `${dot.delay}s` }}
          />
        ))}
      </>
    );
  }

  if (galaxy === "linear-algebra") {
    // "Vector ribbons/grids." A few basis-vector-like rays from the
    // core plus a faint background grid -- the two visual signatures
    // of linear algebra itself (vectors, coordinate structure).
    const vectorCount = 3;
    const vectors = Array.from({ length: vectorCount }, (_, i) => {
      const angle = (i / vectorCount) * Math.PI * 2 + seededUnit(seed, i * 5 + 1) * 0.8;
      const length = radius * (0.45 + seededUnit(seed, i * 8 + 2) * 0.25);
      return { x2: Math.cos(angle) * length, y2: Math.sin(angle) * length };
    });
    const gridLines = [-0.4, -0.13, 0.13, 0.4].map((offset) => radius * offset);
    return (
      <>
        {gridLines.map((pos, i) => (
          <line
            key={`h-${i}`}
            className="universe-galaxy-atmosphere universe-galaxy-atmosphere-linear-algebra-grid"
            x1={-radius * 0.5}
            y1={pos}
            x2={radius * 0.5}
            y2={pos}
          />
        ))}
        {gridLines.map((pos, i) => (
          <line
            key={`v-${i}`}
            className="universe-galaxy-atmosphere universe-galaxy-atmosphere-linear-algebra-grid"
            x1={pos}
            y1={-radius * 0.5}
            x2={pos}
            y2={radius * 0.5}
          />
        ))}
        {vectors.map((v, i) => (
          <line
            key={`vec-${i}`}
            className="universe-galaxy-atmosphere universe-galaxy-atmosphere-linear-algebra-vector"
            x1={0}
            y1={0}
            x2={v.x2}
            y2={v.y2}
            style={{ animationDelay: `${i * 0.5}s` }}
          />
        ))}
      </>
    );
  }

  if (galaxy === "probability") {
    // "Shifting particle clouds." A wider, softer scatter than Number
    // Theory's tight clusters -- each particle drifts independently
    // via its own CSS animation-delay, reading as a cloud in motion
    // rather than a fixed constellation of points.
    const particleCount = 14;
    const particles = Array.from({ length: particleCount }, (_, i) => {
      const angle = seededUnit(seed, i * 3 + 1) * Math.PI * 2;
      const dist = seededUnit(seed, i * 7 + 2) * radius * 0.55;
      return {
        cx: Math.cos(angle) * dist,
        cy: Math.sin(angle) * dist,
        r: 1 + seededUnit(seed, i * 11 + 3) * 1.6,
        delay: seededUnit(seed, i * 13 + 4) * 6,
      };
    });
    return (
      <>
        {particles.map((p, i) => (
          <circle
            key={i}
            className="universe-galaxy-atmosphere universe-galaxy-atmosphere-probability"
            cx={p.cx}
            cy={p.cy}
            r={p.r}
            style={{ animationDelay: `${p.delay}s` }}
          />
        ))}
      </>
    );
  }

  if (galaxy === "geometry") {
    // v2.7.0 -- "Cosmos Exploration Experience" feedback: "Geometry:
    // crystalline polygons slowly rotating." Geometry has carried the
    // same generic nebula every other undesigned galaxy gets since
    // v2.1.0 (it has no characters assigned to it yet) -- this is its
    // first real signature. Three concentric regular-polygon outlines
    // (hexagon / pentagon / square, geometry's own visual grammar of
    // shape), each spinning at its own slow rate via CSS, alternating
    // direction so they read as independent facets rather than one
    // rigid rotating unit -- distinct from Algebra's twinkling filled
    // facets above.
    const polygons: Array<{ sides: number; radiusFactor: number; duration: number; reverse: boolean }> = [
      { sides: 6, radiusFactor: 0.56, duration: 34, reverse: false },
      { sides: 5, radiusFactor: 0.38, duration: 26, reverse: true },
      { sides: 4, radiusFactor: 0.22, duration: 19, reverse: false },
    ];
    return (
      <>
        {polygons.map((poly, i) => {
          const r = radius * poly.radiusFactor;
          const rotateOffset = seededUnit(seed, i * 9 + 2) * 360;
          const points = Array.from({ length: poly.sides }, (_, p) => {
            const a = (p / poly.sides) * Math.PI * 2 + seededUnit(seed, i * 13 + 3) * Math.PI * 2;
            return `${(Math.cos(a) * r).toFixed(1)},${(Math.sin(a) * r).toFixed(1)}`;
          }).join(" ");
          return (
            <polygon
              key={i}
              className={[
                "universe-galaxy-atmosphere",
                "universe-galaxy-atmosphere-geometry-poly",
                poly.reverse ? "universe-galaxy-atmosphere-geometry-poly-reverse" : "",
              ]
                .filter(Boolean)
                .join(" ")}
              points={points}
              style={{
                ["--geometry-rotate-duration" as string]: `${poly.duration}s`,
                ["--geometry-rotate-offset" as string]: `${rotateOffset}deg`,
              }}
            />
          );
        })}
      </>
    );
  }

  // v3.0.0 -- "The Great Mathematical Galaxy Expansion": one more
  // visual family per new discipline, same construction style as
  // the five above (deterministic off `seed`/`seededUnit`, never
  // `Math.random()`).

  if (galaxy === "trigonometry") {
    // "Orbital rings, rotating circles, harmonic light waves." A
    // few concentric rings (orbits) plus a sine wave threaded
    // through them (the harmonic/periodic-motion signature).
    const ringCount = 3;
    const rings = Array.from({ length: ringCount }, (_, i) => {
      const r = radius * (0.3 + (i / ringCount) * 0.55);
      return (
        <circle
          key={i}
          className="universe-galaxy-atmosphere universe-galaxy-atmosphere-trigonometry-ring"
          cx={0}
          cy={0}
          r={r}
          style={{ animationDelay: `${i * 1.3}s` }}
        />
      );
    });
    const wavePoints: string[] = [];
    const waveSteps = 24;
    for (let i = 0; i <= waveSteps; i += 1) {
      const t = i / waveSteps;
      const x = (t - 0.5) * radius * 1.5;
      const y = Math.sin(t * Math.PI * 4 + seededUnit(seed, 3) * Math.PI * 2) * radius * 0.18;
      wavePoints.push(`${x.toFixed(1)},${y.toFixed(1)}`);
    }
    return (
      <>
        {rings}
        <polyline
          className="universe-galaxy-atmosphere universe-galaxy-atmosphere-trigonometry-wave"
          points={wavePoints.join(" ")}
        />
      </>
    );
  }

  if (galaxy === "statistics") {
    // "Flowing data streams, glowing histogram bars, shimmering
    // distributions." A row of bars whose heights trace a rough
    // bell curve (histogram-as-distribution), plus a smooth curve
    // drawn over them.
    const barCount = 9;
    const bars = Array.from({ length: barCount }, (_, i) => {
      const t = i / (barCount - 1);
      const bell = Math.exp(-Math.pow((t - 0.5) * 2.6, 2));
      const jitter = 0.85 + seededUnit(seed, i * 7 + 11) * 0.3;
      const height = radius * 0.5 * bell * jitter;
      const x = (t - 0.5) * radius * 1.4;
      return (
        <rect
          key={i}
          className="universe-galaxy-atmosphere universe-galaxy-atmosphere-statistics-bar"
          x={x - radius * 0.05}
          y={-height}
          width={radius * 0.1}
          height={height}
          style={{ animationDelay: `${i * 0.25}s` }}
        />
      );
    });
    const curvePoints: string[] = [];
    const curveSteps = 20;
    for (let i = 0; i <= curveSteps; i += 1) {
      const t = i / curveSteps;
      const bell = Math.exp(-Math.pow((t - 0.5) * 2.6, 2));
      const x = (t - 0.5) * radius * 1.4;
      const y = -radius * 0.5 * bell - 4;
      curvePoints.push(`${x.toFixed(1)},${y.toFixed(1)}`);
    }
    return (
      <>
        {bars}
        <polyline
          className="universe-galaxy-atmosphere universe-galaxy-atmosphere-statistics-curve"
          points={curvePoints.join(" ")}
        />
      </>
    );
  }

  if (galaxy === "topology") {
    // "Flowing ribbons, Mobius surfaces, interconnected space." A
    // figure-eight (lemniscate) traced as a continuous ribbon --
    // the closest honest 2D echo of a Mobius strip's one-sided,
    // self-connected loop.
    const points: string[] = [];
    const steps = 48;
    const a = radius * 0.6;
    for (let i = 0; i <= steps; i += 1) {
      const t = (i / steps) * Math.PI * 2 + seededUnit(seed, 5) * Math.PI * 2;
      const denom = 1 + Math.sin(t) * Math.sin(t);
      const x = (a * Math.cos(t)) / denom;
      const y = (a * Math.sin(t) * Math.cos(t)) / denom;
      points.push(`${x.toFixed(1)},${y.toFixed(1)}`);
    }
    return (
      <polyline
        className="universe-galaxy-atmosphere universe-galaxy-atmosphere-topology"
        points={points.join(" ")}
      />
    );
  }

  if (galaxy === "discrete-mathematics") {
    // "Graph lattices, crystalline networks, binary constellations."
    // A small deterministic graph -- a handful of nodes connected
    // by edges -- the literal visual grammar of graph theory itself.
    const nodeCount = 7;
    const nodes = Array.from({ length: nodeCount }, (_, i) => {
      const angle = (i / nodeCount) * Math.PI * 2 + seededUnit(seed, i * 9 + 2) * 0.5;
      const dist = radius * (0.3 + seededUnit(seed, i * 13 + 3) * 0.45);
      return { x: Math.cos(angle) * dist, y: Math.sin(angle) * dist };
    });
    const edges: Array<[number, number]> = [];
    for (let i = 0; i < nodeCount; i += 1) {
      const next = (i + 1) % nodeCount;
      edges.push([i, next]);
      if (seededUnit(seed, i * 17 + 4) > 0.55) {
        edges.push([i, (i + 3) % nodeCount]);
      }
    }
    return (
      <>
        {edges.map(([from, to], i) => (
          <line
            key={i}
            className="universe-galaxy-atmosphere universe-galaxy-atmosphere-discrete-edge"
            x1={nodes[from].x}
            y1={nodes[from].y}
            x2={nodes[to].x}
            y2={nodes[to].y}
          />
        ))}
        {nodes.map((n, i) => (
          <circle
            key={i}
            className="universe-galaxy-atmosphere universe-galaxy-atmosphere-discrete-node"
            cx={n.x}
            cy={n.y}
            r={3.2}
            style={{ animationDelay: `${i * 0.3}s` }}
          />
        ))}
      </>
    );
  }

  if (galaxy === "computational-mathematics") {
    // "Digital star grids, computational energy, algorithmic
    // particles." A faint even pixel-grid of small squares (the
    // "digital" signature) with a few brighter cells pulsing --
    // computation happening somewhere in the grid.
    const gridSize = 5;
    const cellSpan = (radius * 1.1) / gridSize;
    const cells: Array<{ x: number; y: number; active: boolean; delay: number }> = [];
    for (let row = 0; row < gridSize; row += 1) {
      for (let col = 0; col < gridSize; col += 1) {
        const salt = row * gridSize + col;
        cells.push({
          x: (col - (gridSize - 1) / 2) * cellSpan,
          y: (row - (gridSize - 1) / 2) * cellSpan,
          active: seededUnit(seed, salt * 6 + 1) > 0.72,
          delay: seededUnit(seed, salt * 6 + 2) * 5,
        });
      }
    }
    return (
      <>
        {cells.map((cell, i) => (
          <rect
            key={i}
            className={
              cell.active
                ? "universe-galaxy-atmosphere universe-galaxy-atmosphere-computational-cell-active"
                : "universe-galaxy-atmosphere universe-galaxy-atmosphere-computational-cell"
            }
            x={cell.x - cellSpan * 0.32}
            y={cell.y - cellSpan * 0.32}
            width={cellSpan * 0.64}
            height={cellSpan * 0.64}
            style={cell.active ? { animationDelay: `${cell.delay}s` } : undefined}
          />
        ))}
      </>
    );
  }

  return null;
}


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
  /** v3.3.0 -- "Task 4: Cosmos Expansion and Navigation". Cosmos-only.
   * When the in-Cosmos search matches a Constellation, its own
   * `camera_anchor` (not the parent galaxy's centroid) becomes the
   * travel destination -- "Universe -> Galaxy -> Constellation ->
   * Hero." Owned by the parent shell; `null`/unset falls back to
   * `focusedGalaxy`'s own centroid exactly as before this release. */
  focusedConstellationPoint?: { x: number; y: number } | null;
  /** cosmos-only. The "Galaxy labels" glass toggle. */
  showLabels?: boolean;
  /** cosmos-only. Bumping this integer recenters/resets the manual
   * wheel-zoom level -- "Reset View" / "Fit All Galaxies" (PRD section
   * 12; the two are collapsed into one control this pass, see the
   * architecture doc addendum for why). */
  resetViewSignal?: number;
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
  // v2.5.0 -- "Holographic Character Manifestation" moved the
  // apparition's own "Hear Voice"/"Reveal Constellation" buttons to
  // the persistent selected-hero inspector (`FocusCosmosShell` wires
  // those two actions there now, directly), so the corresponding
  // `onHearVoice`/`onTraceConnections` callback props this component
  // used to accept are gone -- `traceTargetId` stays, since it's
  // still how an *already-running* Reveal Constellation trace gets
  // rendered here, just no longer how one gets *started*.
  traceTargetId?: string | null;
  /** v2.4.0 -- "Living Cosmos Experience". Cosmos-only. True while the
   * browser tab is hidden (`document.visibilitychange`), owned by
   * `FocusCosmosShell` since it already listens for the audio side of
   * the same event. Pauses every purely-decorative CSS animation
   * (nebula breathing, shooting stars, starfield drift, constellation
   * flow/pulse) via a single class toggle -- interaction, camera, and
   * selection state are completely unaffected, only ambient motion
   * stops spending cycles on an invisible tab. */
  tabHidden?: boolean;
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
  focusedConstellationPoint = null,
  onGalaxyClick,
  showLabels = true,
  resetViewSignal = 0,
  onClearSelection,
  traceTargetId = null,
  tabHidden = false,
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

  // Task 2 -- "Galaxy Canon System". Fetched once on mount: which
  // galaxies are Active (published heroes), Emerging (draft Canon
  // only), or Unexplored (no heroes yet) -- computed server-side by
  // `numeria_forge.galaxy.resolver.compute_exploration_state()` from
  // the real Character roster, never guessed here. Missing/failed
  // fetch just means every galaxy falls back to its existing
  // hover-subtitle behavior (see `subtitle` below) -- this is a
  // progressive enhancement, not a hard dependency for the Cosmos to
  // render.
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

  // Task 3 -- "Constellation Framework". "Separate galaxies from
  // constellations. Galaxies become mathematical worlds.
  // Constellations become mathematical ideas." Fetched once on mount,
  // same progressive-enhancement contract as `galaxyExplorationState`
  // above: a per-galaxy count of every registered Constellation Canon
  // record (any status, not just PUBLISHED -- this is a "does this
  // world have named mathematical ideas yet" signal, not a governance
  // gate). This is deliberately NOT the same thing as
  // `UniverseConstellationEdge`/"Reveal Constellation" elsewhere in
  // this file (a hero's own web of relationship bonds) -- see
  // docs/architecture/CONSTELLATION_FRAMEWORK.md for the full
  // three-way disambiguation. Full click-to-travel into a
  // Constellation's own `camera_anchor` is deferred to a future
  // release; this is read-only surfacing only.
  const [constellationCountByGalaxy, setConstellationCountByGalaxy] = useState<
    Partial<Record<UniverseGalaxyKey, number>>
  >({});
  useEffect(() => {
    let cancelled = false;
    listConstellations()
      .then((summaries) => {
        if (cancelled) return;
        const next: Partial<Record<UniverseGalaxyKey, number>> = {};
        for (const summary of summaries) {
          const key = summary.galaxy as UniverseGalaxyKey;
          next[key] = (next[key] ?? 0) + 1;
        }
        setConstellationCountByGalaxy(next);
      })
      .catch(() => {
        // Progressive enhancement -- see comment above.
      });
    return () => {
      cancelled = true;
    };
  }, []);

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
  // v3.3.0 -- "Task 4: Cosmos Expansion and Navigation" -- see
  // `computeCosmosFit()`'s own doc comment above. Recomputed only
  // when the active galaxy set itself changes, not on every render.
  const cosmosFit = useMemo(() => computeCosmosFit(galaxies), [galaxies]);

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

  // v2.4.0 -- Task 4: "an honest, real-Canon-derived constellation
  // title... do not invent theorem membership. Use only real
  // relationships and authored curriculum or story data." No new
  // authored data is invented here -- the title is derived entirely
  // from data already real and on-screen: the traced hero's own
  // galaxy assignment (`GALAXY_LABELS`, the same real mapping used
  // for every galaxy label in this component) when every connected
  // hero shares that galaxy, or an honest "connects N galaxies"
  // phrasing when the traced relationships genuinely span more than
  // one (never papering over a cross-domain connection as if it were
  // single-discipline).
  const traceConstellationTitle = useMemo(() => {
    if (!traceStar || !traceConnectedIds) {
      return null;
    }
    const galaxiesInvolved = new Set<UniverseGalaxyKey>();
    galaxiesInvolved.add(traceStar.galaxy);
    for (const id of traceConnectedIds) {
      const star = starsById.get(id);
      if (star) {
        galaxiesInvolved.add(star.galaxy);
      }
    }
    if (galaxiesInvolved.size === 1) {
      return `The ${GALAXY_LABELS[traceStar.galaxy]} Constellation`;
    }
    const sortedLabels = Array.from(galaxiesInvolved)
      .map((key) => GALAXY_LABELS[key])
      .sort();
    return `${traceStar.character.name}'s Constellation -- spanning ${sortedLabels.join(", ")}`;
  }, [traceStar, traceConnectedIds, starsById]);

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
    isCosmos && focusedGalaxy && !clickFocusStar
      ? (focusedConstellationPoint ?? GALAXY_CENTROIDS[focusedGalaxy])
      : null;

  // v2.3.0 -- "Reveal Constellation": "the camera slowly zooms out to
  // reveal the entire theorem." A live trace outranks every other
  // camera source (galaxy focus, star focus) -- once someone has
  // asked to see how an idea connects, the camera should show them
  // that and nothing else, even mid-galaxy-travel.
  // v2.5.0 -- Task 3: only a genuine *selection* (the docked
  // inspector is actually showing) gets the off-center nudge -- an
  // in-flight click-travel or a search highlight passing through
  // `focusStar` doesn't yet have that panel open, so centering stays
  // exactly on the star until the selection itself settles.
  const isSelectionFocus = isCosmos && Boolean(selectedStar) && focusStar === selectedStar;

  // v2.5.0 -- Task 3: "very subtle idle floating motion... camera
  // breathing." Only kicks in once nothing is actively directing the
  // camera -- no hover drift, no live trace, no galaxy travel, no
  // locked-in selection -- so it never fights the deliberate camera
  // moves above; it's purely what the universe does with itself when
  // no one's looking at anything in particular.
  const isIdleCosmos =
    isCosmos &&
    !hoveredStar &&
    !selectedStar &&
    traceConnectedIds === null &&
    focusedGalaxy === null;
  const basePoint =
    traceBounds?.center ??
    galaxyFocusPoint ??
    (focusStar
      ? isSelectionFocus
        ? { x: focusStar.position.x + SELECTED_HERO_OFFSET_X, y: focusStar.position.y }
        : focusStar.position
      : isCosmos
        ? cosmosFit.center
        : VIEW_CENTER);

  // v2.3.0 -- hover camera drift: "maybe only 20 pixels... enough
  // that your brain feels 'I'm looking at this.'" Only active when
  // nothing more deliberate (a trace, a click-flight, a selection) is
  // already driving the camera -- a passive hover should never fight
  // an intentional camera move.
  const hoverDriftActive =
    isCosmos && hoveredStar && !traceBounds && !clickFocusStar && !selectedStar && !galaxyFocusPoint;

  // v2.4.0 -- reduced-motion disables the hover nudge outright (the
  // PRD's "disabled under reduced motion" for Task 3's camera nudge),
  // and the offset vector is clamped to HOVER_DRIFT_MAX_PX so it never
  // reads as more than the small "I'm looking at this" nudge the PRD
  // describes, no matter how far the hovered star sits from center.
  const rawDriftX = hoveredStar ? (hoveredStar.position.x - VIEW_CENTER.x) * HOVER_DRIFT_FACTOR : 0;
  const rawDriftY = hoveredStar ? (hoveredStar.position.y - VIEW_CENTER.y) * HOVER_DRIFT_FACTOR : 0;
  const rawDriftMagnitude = Math.hypot(rawDriftX, rawDriftY);
  const driftScale =
    rawDriftMagnitude > HOVER_DRIFT_MAX_PX && rawDriftMagnitude > 0 ? HOVER_DRIFT_MAX_PX / rawDriftMagnitude : 1;

  const focusPoint =
    hoverDriftActive && !prefersReducedMotion()
      ? {
          x: basePoint.x + rawDriftX * driftScale,
          y: basePoint.y + rawDriftY * driftScale,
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
      ? (focusedConstellationPoint ? CONSTELLATION_FOCUS_ZOOM : GALAXY_FOCUS_ZOOM)
      : focusStar
        ? FOCUS_ZOOM
        : isCosmos
          ? cosmosFit.zoom
          : DEFAULT_ZOOM;
  const zoom = baseZoom * (isCosmos ? manualZoom : 1);

  // Camera transform as an SVG `transform` *attribute* (not a CSS
  // `style.transform`) -- values are always in the viewBox's own user
  // units this way, no px/em ambiguity, and modern browsers still
  // animate attribute-driven `transform` changes via the CSS
  // `transition` rule on `.universe-camera` in the stylesheet.
  const cameraTransform = `translate(${VIEW_CENTER.x} ${VIEW_CENTER.y}) scale(${zoom}) translate(${-focusPoint.x} ${-focusPoint.y})`;

  // v2.4.0 -- Task 2 three-layer parallax: same camera math, but the
  // translate component is damped toward VIEW_CENTER so the midground
  // (nebulae + labels) moves a visibly smaller distance than the
  // foreground during any camera move -- zoom stays identical so
  // nothing in either layer changes scale relative to the other.
  const midgroundFocusPoint = {
    x: VIEW_CENTER.x + (focusPoint.x - VIEW_CENTER.x) * MIDGROUND_PARALLAX_FACTOR,
    y: VIEW_CENTER.y + (focusPoint.y - VIEW_CENTER.y) * MIDGROUND_PARALLAX_FACTOR,
  };
  const midgroundTransform = `translate(${VIEW_CENTER.x} ${VIEW_CENTER.y}) scale(${zoom}) translate(${-midgroundFocusPoint.x} ${-midgroundFocusPoint.y})`;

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
      className={[
        "character-universe",
        isCosmos ? "character-universe--cosmos" : "",
        isCosmos && tabHidden ? "character-universe--tab-hidden" : "",
      ]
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

        <g
          className={["universe-bg-stars", isCosmos ? "universe-bg-stars-emerge" : ""]
            .filter(Boolean)
            .join(" ")}
          aria-hidden="true"
        >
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

        <g className="universe-camera-midground" transform={midgroundTransform}>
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
              const nebulaDelay = isCosmos ? `${0.7 + index * 0.1}s` : `${index * 0.18}s`;
              const nebulaSeed = hashSeed(galaxy);
              // v2.7.0 -- "Cosmos Exploration Experience" feedback:
              // "Right now, every galaxy appears equally alive."
              // `galaxyExplorationState` (Task 2 -- "Galaxy Canon
              // System", already fetched above) has only ever driven
              // the galaxy *label*'s subtitle text (the "Awaiting
              // Discovery" swap) -- the nebula cloud itself has always
              // rendered at one flat intensity regardless of state.
              // This is the first real visual difference: an Explored
              // (`"active"`, real published heroes) galaxy keeps
              // today's baseline brightness unchanged; an Emerging
              // galaxy (draft Canon only) reads dimmer with a slow
              // pulse -- present, but visibly quieter; an Unexplored
              // galaxy (no heroes yet) stays faint and still. Defaults
              // to the unchanged baseline while the fetch is still in
              // flight or fails (same progressive-enhancement contract
              // `isUnexplored` below already uses), so a slow/failed
              // network never dims a galaxy that actually has heroes.
              const explorationState = galaxyExplorationState[galaxy] ?? "active";
              const nebulaStateClass =
                explorationState === "unexplored"
                  ? "universe-galaxy-nebula-cloud-unexplored"
                  : explorationState === "emerging"
                    ? "universe-galaxy-nebula-cloud-emerging"
                    : "universe-galaxy-nebula-cloud-active";
              // v2.5.0 -- Task 1 "Living Nebula Galaxies": three
              // layered blob outlines (outer haze / mid body / dense
              // core) built from independent salts so they don't all
              // share one silhouette, plus two open wisp strokes
              // drifting past the edge -- "gradient layers, volumetric
              // depth... atmospheric wisps." Positioned with the SVG
              // `transform` *attribute* (not a CSS `style.transform`)
              // on the outer, non-animated wrapper specifically so the
              // CSS breathe/drift animations below -- which animate
              // the CSS `transform` property on their own inner
              // groups -- never clobber this translate.
              return (
                <g key={`nebula-group-${galaxy}`} transform={`translate(${centroid.x}, ${centroid.y})`}>
                  <g
                    className={`universe-galaxy-nebula-cloud ${nebulaStateClass}`}
                    style={{
                      ["--nebula-color" as string]: GALAXY_ACCENTS[galaxy],
                      // v2.4.0 -- Task 1 staged entry: galaxies awaken
                      // 700-1400ms, so the existing per-galaxy stagger
                      // now starts after the veil/bg-stars beats
                      // instead of at t=0. Docked (non-cosmos) view
                      // never adds `isCosmos` gating here, so it is
                      // unaffected -- this delay only matters while
                      // the emerge animation actually plays
                      // (cosmos-only CSS).
                      animationDelay: nebulaDelay,
                    }}
                  >
                    <path
                      className="universe-galaxy-nebula universe-galaxy-nebula-outer"
                      d={buildNebulaBlobPath(nebulaSeed, 1, radius, 10, 0.4)}
                    />
                    <path
                      className="universe-galaxy-nebula universe-galaxy-nebula-mid"
                      d={buildNebulaBlobPath(nebulaSeed, 101, radius * 0.7, 9, 0.32)}
                    />
                    <path
                      className="universe-galaxy-nebula universe-galaxy-nebula-core"
                      d={buildNebulaBlobPath(nebulaSeed, 211, radius * 0.4, 8, 0.26)}
                    />
                    <path
                      className="universe-galaxy-nebula-wisp"
                      d={buildNebulaWispPath(nebulaSeed, 301, radius * 0.94)}
                    />
                    <path
                      className="universe-galaxy-nebula-wisp universe-galaxy-nebula-wisp-2"
                      d={buildNebulaWispPath(nebulaSeed, 347, radius * 1.1)}
                    />
                  </g>
                  {/* v2.4.0 -- Task 2: discipline-specific atmosphere,
                   * scoped to the 5 galaxies with real characters
                   * today (see `GalaxyAtmosphereDetail` above). Sits
                   * on the same fade-in timing as its nebula so the
                   * decoration arrives with its cloud, not before. */}
                  <g
                    className="universe-galaxy-atmosphere-group"
                    style={{
                      color: GALAXY_ACCENTS[galaxy],
                      animationDelay: nebulaDelay,
                    }}
                    aria-hidden="true"
                  >
                    <GalaxyAtmosphereDetail galaxy={galaxy} radius={radius} />
                  </g>
                </g>
              );
            })}

          {showLabels &&
            galaxies.map((galaxy, index) => {
              const centroid = GALAXY_CENTROIDS[galaxy];
              // v2.5.1 -- Task 1/2/4 "Constellation Identity Emphasis".
              // Three size/color tiers instead of one flat label:
              // inactive (quiet, still legible), hovered, and selected
              // (`focusedGalaxy`, set via click/galaxy-travel) -- the
              // PRD's own 18-24 / 24-30 / 32-42px hierarchy, all driven
              // by CSS classes rather than inline styles so the sizing
              // lives in one place (CharacterUniverse.css) alongside
              // every other visual tier this component already has.
              const isSelectedGalaxy = focusedGalaxy === galaxy;
              const isHoveredGalaxy =
                isCosmos && !isSelectedGalaxy && hoveredStar !== null && hoveredStar.galaxy === galaxy;
              const isActiveGalaxy = isSelectedGalaxy || isHoveredGalaxy;
              // Larger active text needs more clearance above the
              // nebula/hero stars than the quiet inactive tier -- a
              // real, modest offset increase (not a full dynamic
              // viewport-collision system; see docs "Declined").
              const tierOffset = isSelectedGalaxy ? 208 : isHoveredGalaxy ? 200 : 190;
              // v2.5.2 -- Task 3 "Intelligent Title Placement": a
              // per-galaxy nudge on top of the tier offset, tuned
              // against real documented placement problems (Calculus
              // running under the cosmos toolbar, Probability crowding
              // its one-star nebula, etc. -- see `GALAXY_LABEL_OFFSETS`
              // in universeProfile.ts for the reasoning per galaxy).
              const placementOffset = GALAXY_LABEL_OFFSETS[galaxy];
              const labelX = centroid.x + (placementOffset?.x ?? 0);
              const labelY = centroid.y - tierOffset + (placementOffset?.y ?? 0);
              // Task 2 -- "Galaxy Canon System": "Unexplored should
              // inspire curiosity rather than look unfinished." An
              // Unexplored galaxy (no heroes yet, per
              // `galaxyExplorationState`) swaps its normal hover
              // subtitle for a two-line invitation instead of the
              // galaxy's own descriptive subtitle -- the same active/
              // hover trigger every other galaxy already uses.
              const isUnexplored = galaxyExplorationState[galaxy] === "unexplored";
              const subtitle = isActiveGalaxy
                ? isUnexplored
                  ? "Awaiting Discovery"
                  : GALAXY_SUBTITLES[galaxy]
                : undefined;
              const unexploredDetail =
                isActiveGalaxy && isUnexplored
                  ? "Future mathematical adventures begin here."
                  : undefined;
              // Task 3 -- "Constellation Framework": a minimal,
              // additive third label line -- only shown for an
              // Active, non-Unexplored galaxy that actually has one
              // or more registered Constellation records (never a
              // fabricated "0 constellations" line). Mutually
              // exclusive with `unexploredDetail` above (an Unexplored
              // galaxy has no heroes yet, so it isn't claiming
              // authored mathematical ideas either), so both safely
              // share the same vertical offset below the subtitle.
              const constellationCount = constellationCountByGalaxy[galaxy] ?? 0;
              const constellationLabel =
                isActiveGalaxy && !isUnexplored && constellationCount > 0
                  ? `${constellationCount} constellation${constellationCount === 1 ? "" : "s"}`
                  : undefined;
              const title = GALAXY_TITLES[galaxy];
              // v2.5.2 -- Task 1 "long names remain visually balanced":
              // two-word titles (Linear Algebra, Number Theory) get
              // tighter letter-spacing so they occupy visual space
              // closer to a single short word like Calculus, instead
              // of reading stretched at the same tracking value.
              const isLongTitle = title.includes(" ");
              return (
                <g key={galaxy}>
                  <text
                    className={[
                      "universe-galaxy-label",
                      isCosmos ? "universe-galaxy-label-interactive" : "",
                      isCosmos ? "universe-galaxy-label-emerge" : "",
                      isSelectedGalaxy ? "universe-galaxy-label-selected" : "",
                      isHoveredGalaxy ? "universe-galaxy-label-hovered" : "",
                      isActiveGalaxy ? "universe-galaxy-label-active" : "",
                      isLongTitle ? "universe-galaxy-label-compact" : "",
                    ]
                      .filter(Boolean)
                      .join(" ")}
                    x={labelX}
                    y={labelY}
                    textAnchor="middle"
                    style={isCosmos ? { animationDelay: `${0.7 + index * 0.1 + 0.1}s` } : undefined}
                    onClick={isCosmos && onGalaxyClick ? () => onGalaxyClick(galaxy) : undefined}
                    aria-label={GALAXY_LABELS[galaxy]}
                  >
                    {title}
                  </text>
                  {subtitle ? (
                    <text
                      className={[
                        "universe-galaxy-label-subtitle",
                        isUnexplored ? "universe-galaxy-label-subtitle-unexplored" : "",
                      ]
                        .filter(Boolean)
                        .join(" ")}
                      x={labelX}
                      y={labelY + 24}
                      textAnchor="middle"
                    >
                      {subtitle}
                    </text>
                  ) : null}
                  {unexploredDetail ? (
                    <text
                      className="universe-galaxy-label-unexplored-detail"
                      x={labelX}
                      y={labelY + 44}
                      textAnchor="middle"
                    >
                      {unexploredDetail}
                    </text>
                  ) : null}
                  {constellationLabel ? (
                    <text
                      className="universe-galaxy-label-constellation-count"
                      x={labelX}
                      y={labelY + 44}
                      textAnchor="middle"
                    >
                      {constellationLabel}
                    </text>
                  ) : null}
                </g>
              );
            })}

        </g>

        {/* v2.4.0 -- Task 2 three-layer parallax: constellation edges
         * and hero stars are the foreground layer -- they move at the
         * full camera rate (`cameraTransform`), while the nebulae and
         * galaxy labels above (midground) move at a damped rate, so a
         * camera move reads as depth rather than one flat plane. */}
        <g
          className={["universe-camera", isIdleCosmos ? "universe-camera-breathing" : ""]
            .filter(Boolean)
            .join(" ")}
          transform={cameraTransform}
        >
          {constellationSourceStars.flatMap((source) =>
            source.constellation.map((edge) => {
              const target = starsById.get(edge.toCharacterId);
              if (!target) {
                return null;
              }

              const kind = classifyRelationshipDynamic(edge.dynamic);

              // v2.5.0 -- Task 3 "Celestial Composition": relationship
              // paths get the same brighten/soften/fade hierarchy the
              // stars they connect already have, so a hero activation
              // (trace, hover, or selection) reads as one coherent
              // picture instead of stars dimming while their own
              // connecting lines stay flatly lit. Priority mirrors the
              // stars' own precedence -- a live trace is the most
              // deliberate signal and overrides hover, which in turn
              // overrides a passive selection.
              const touchesHovered =
                hoveredStar !== null &&
                (source.character.id === hoveredStar.character.id ||
                  target.character.id === hoveredStar.character.id);
              const touchesSelected =
                selectedStar !== null &&
                (source.character.id === selectedStar.character.id ||
                  target.character.id === selectedStar.character.id);
              const bothInTrace =
                traceConnectedIds !== null &&
                traceConnectedIds.has(source.character.id) &&
                traceConnectedIds.has(target.character.id);

              const isTraceRelated = traceConnectedIds !== null && bothInTrace;
              const isTraceUnrelated = traceConnectedIds !== null && !bothInTrace;
              const isHoverRelated =
                !isTraceRelated &&
                !isTraceUnrelated &&
                hoverConnectedIds !== null &&
                touchesHovered;
              const isHoverUnrelated =
                !isTraceRelated &&
                !isTraceUnrelated &&
                hoverConnectedIds !== null &&
                !touchesHovered;
              const isSelectionRelated =
                !isTraceRelated &&
                !isTraceUnrelated &&
                hoverConnectedIds === null &&
                touchesSelected;
              const isSelectionUnrelated =
                !isTraceRelated &&
                !isTraceUnrelated &&
                hoverConnectedIds === null &&
                selectedStar !== null &&
                !touchesSelected;
              const isGalaxyFaded =
                isCosmos &&
                focusedGalaxy !== null &&
                source.galaxy !== focusedGalaxy &&
                target.galaxy !== focusedGalaxy;

              return (
                <line
                  key={`${source.character.id}-${edge.toCharacterId}`}
                  className={[
                    "universe-constellation-edge",
                    `universe-constellation-edge-${kind}`,
                    source.state.isFullyComplete
                      ? "universe-constellation-edge-permanent"
                      : "",
                    isTraceRelated ? "universe-constellation-edge-trace-related" : "",
                    isTraceUnrelated ? "universe-constellation-edge-trace-unrelated" : "",
                    isHoverRelated ? "universe-constellation-edge-hover-related" : "",
                    isHoverUnrelated ? "universe-constellation-edge-hover-unrelated" : "",
                    isSelectionRelated ? "universe-constellation-edge-selection-related" : "",
                    isSelectionUnrelated ? "universe-constellation-edge-selection-unrelated" : "",
                    isGalaxyFaded ? "universe-constellation-edge-galaxy-faded" : "",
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

          {/* v2.4.0 -- Task 1 staged entry: heroes fade in as a
           * group 1400-1900ms, after the galaxies have already
           * awoken -- a single wrapper class/animation rather than
           * per-star delays keeps this cheap and keeps every star's
           * own existing entrance/hover/selection animation delays
           * untouched. Cosmos-only; the docked view never adds the
           * emerge class, so it renders exactly as before. */}
          <g className={isCosmos ? "universe-entrance-heroes" : undefined}>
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

                {/* v2.4.0 -- Task 3: hover triggers a subtle ripple
                 * effect -- a soft expanding ring that loops only
                 * while the star is actually hovered/focused,
                 * cosmos-only, purely decorative. Reduced motion (see
                 * CSS) collapses this to a static ring, no expansion. */}
                {isCosmos && isHovered ? (
                  <circle className="universe-star-hover-ripple" r={16} aria-hidden="true" />
                ) : null}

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
                ) : revealed ? (
                  // v2.4.0 -- Task 3: "missing-portrait fallback must
                  // use symbol + soft silhouette/holographic geometry
                  // preserving galaxy color, never a large empty
                  // image box." Only rendered once a star is actually
                  // revealed (hover/select) -- same trigger as the
                  // real portrait above -- so a resting star never
                  // shows anything extra. A soft holographic
                  // silhouette (rounded head + shoulders) in the
                  // star's own accent color, not a gray placeholder
                  // box.
                  <g className="universe-star-hologram" transform="translate(0, -26)" aria-hidden="true">
                    <path
                      className="universe-star-hologram-shape"
                      d="M0,-14 a10,10 0 1 1 -0.01,0 Z M-14,16 a14,12 0 0 1 28,0 Z"
                    />
                    <line className="universe-star-hologram-scan" x1={-14} y1={2} x2={14} y2={2} />
                  </g>
                ) : null}

              </g>
            );
          })}
          </g>
        </g>
      </svg>

      {/* v2.4.0 -- Task 4: constellation title banner, cosmos-only,
       * shown for exactly as long as a trace is live -- clears the
       * instant Reveal Constellation is cleared (Escape, Reset View,
       * clicking empty space), same lifecycle as `traceTargetId`
       * itself, so it never lingers as stale state. */}
      {isCosmos && traceConstellationTitle ? (
        <div className="universe-constellation-title" role="status" aria-live="polite">
          {traceConstellationTitle}
        </div>
      ) : null}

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
            {hoveredStar.character.id === TRIGONOMETRY_CHARACTER_ID
              ? ` · ${TRIGONOMETRY_LABEL}`
              : ""}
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
        // apparition. v2.5.0 -- "Holographic Character Manifestation"
        // rebuilds this as a translucent glass panel with the cosmos
        // visible through it, trimmed to exactly five things: a
        // portrait-or-hologram, the hero's name, their mathematical
        // role, one canonical quote, and a single "Meet" action --
        // down from the three-button layout v2.3.0 shipped ("Hear
        // Voice" and "Reveal Constellation" move to the persistent
        // selected-hero inspector below, see `UniverseHeroInspector`,
        // rather than being cut outright). Positioned in real
        // viewport pixels near the cursor (`pointerScreen`, set on
        // the star's own mouse events -- see `handleStarEnter`
        // above), flipped away from whichever screen edge it's
        // closest to. `onMouseEnter` here cancels the star's leave-
        // grace-period timer so the pointer can travel from the star
        // into the apparition without it vanishing first.
        <div
          className={[
            "universe-apparition",
            apparitionFlipX ? "universe-apparition--flip-x" : "",
            apparitionFlipY ? "universe-apparition--flip-y" : "",
            apparitionStar.character.id === selectedCharacterId
              ? "universe-apparition--selected"
              : "",
          ]
            .filter(Boolean)
            .join(" ")}
          style={{
            left: pointerScreen.x,
            top: pointerScreen.y,
            ["--accent" as string]: apparitionStar.accent,
            // "Galaxy-colored illumination" -- the manifestation's
            // glass glow/border reads as belonging to its home
            // galaxy's nebula (Task 1's own palette), not just the
            // individual character's accent (still used for the
            // quote's own tint, a subtler personal touch).
            ["--galaxy-glow" as string]: GALAXY_ACCENTS[apparitionStar.galaxy],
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
            // "An animated symbol + soft silhouette/holographic
            // geometry preserving galaxy color, never a large empty
            // image box" -- mirrors the same flicker + scanline
            // language the starfield's own `.universe-star-hologram`
            // fallback already uses (see `GalaxyAtmosphereDetail`'s
            // sibling treatment above), rebuilt in HTML/CSS since this
            // panel lives outside the SVG.
            <div className="universe-apparition-hologram" aria-hidden="true">
              <span className="universe-apparition-hologram-symbol">
                {apparitionStar.symbol}
              </span>
              <span className="universe-apparition-hologram-scan" />
            </div>
          )}

          <p className="universe-apparition-name">{apparitionStar.character.name}</p>
          <p className="universe-apparition-role">
            {apparitionStar.symbol} · {apparitionStar.role}
            {apparitionStar.character.id === TRIGONOMETRY_CHARACTER_ID ? (
              <span className="universe-apparition-trig-tag"> · {TRIGONOMETRY_LABEL}</span>
            ) : null}
          </p>
          {apparitionQuote ? (
            <p className="universe-apparition-quote">&ldquo;{apparitionQuote}&rdquo;</p>
          ) : null}

          {!apparitionStar.portraitImageUrl ? (
            <p className="universe-apparition-pending">Portrait awaiting publication.</p>
          ) : null}

          <div className="universe-apparition-actions">
            <button type="button" onClick={() => onSelectCharacter(apparitionStar.character.id)}>
              Meet
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
