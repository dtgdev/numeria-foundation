import type { CanonEntity } from "../../api";
import type { GalaxyExplorationState } from "../../api/galaxies";

import { getEntityAccent } from "../../theme/characterAccent";

import {
  getCharacterBonds,
  readText,
  resolvePrimaryVoiceLine,
  type LibraryCardProfile,
  type LibraryEntityIndex,
} from "./characterProfile";

/**
 * v2.0.0 -- "The Living Mathematical Universe". Pure, side-effect-free
 * data layer turning the same real per-character data the Library grid
 * already computes (`LibraryCardProfile` from characterProfile.ts --
 * Readiness, portrait status, primary Book, story count) into a
 * deterministic starfield: one star per Character, positioned inside a
 * themed "galaxy" cluster, with a brightness tier and animation style
 * derived from real Canon signals, never randomized per render.
 *
 * No Canon migration. This Foundation has no `mathematicalDomain` or
 * `notation` field on 18 of 19 real Character records (only Detective
 * Derivative's own duplicated-onto-Concept fields carry one), so a
 * galaxy/symbol assignment can't be read off the Canon today. Rather
 * than invent a new required Canon field and migrate 19 records for a
 * single release's presentational layer, this follows the exact
 * precedent `theme/characterAccent.ts` already set for the same
 * problem (accent color): a curated, honestly-commented lookup table
 * keyed by the character's own slug, with a graceful, clearly-labeled
 * fallback for any character this table doesn't yet know about (a
 * future Canon addition never crashes the Universe, it just lands
 * "Uncharted" with a generic glyph). Every mapping below is a
 * real, unambiguous fact about what mathematical object each existing
 * character's name and role already represent -- Captain Integral is
 * the integral sign, not a guess.
 */

export type UniverseGalaxyKey =
  | "calculus"
  | "algebra"
  | "geometry"
  | "number-theory"
  | "linear-algebra"
  | "probability"
  | "logic"
  // v3.0.0 -- "The Great Mathematical Galaxy Expansion". Five new
  // governed Canon galaxies, registered as real places on the map
  // even though no existing Character is assigned to any of them
  // yet (see `activeGalaxies()` below -- every registered galaxy
  // now renders, not only the ones with a star already in them).
  | "trigonometry"
  | "statistics"
  | "topology"
  | "discrete-mathematics"
  | "computational-mathematics"
  | "uncharted";

export const GALAXY_LABELS: Record<UniverseGalaxyKey, string> = {
  calculus: "Calculus Galaxy",
  algebra: "Algebra Galaxy",
  geometry: "Geometry Galaxy",
  "number-theory": "Number Theory Galaxy",
  "linear-algebra": "Linear Algebra Galaxy",
  probability: "Probability Galaxy",
  logic: "Logic Galaxy",
  trigonometry: "Trigonometry Galaxy",
  statistics: "Statistics Galaxy",
  topology: "Topology Galaxy",
  "discrete-mathematics": "Discrete Mathematics Galaxy",
  "computational-mathematics": "Computational Mathematics Galaxy",
  uncharted: "Uncharted Space",
};

/** v2.7.0 -- "Cosmos Exploration Experience". User-facing labels for
 * `GalaxyExplorationState` (`"active" | "emerging" | "unexplored"`,
 * computed server-side by
 * `numeria_forge.galaxy.resolver.compute_exploration_state()`).
 * "Active" reads as jargon in a discovery panel meant for a learner,
 * not a Canon author -- "Explored" says the same real thing (this
 * galaxy has published heroes in it) in the language the v2.7.0
 * feedback itself used. The underlying value is untouched; only this
 * new display layer renames it. */
export const EXPLORATION_STATE_LABELS: Record<GalaxyExplorationState, string> = {
  active: "Explored",
  emerging: "Emerging",
  unexplored: "Unexplored",
};

/** v2.5.1 -- "Constellation Identity Emphasis". `GALAXY_LABELS` above
 * (the full "Calculus Galaxy" designation) is retained as accessible/
 * secondary text -- an `aria-label` and the non-cosmos tooltip still
 * read it in full. This is the new *primary* visible title: the
 * discipline name alone, so "CALCULUS" reads as a major destination
 * rather than a small map annotation repeating the word "Galaxy" next
 * to every single label. */
export const GALAXY_TITLES: Record<UniverseGalaxyKey, string> = {
  calculus: "Calculus",
  algebra: "Algebra",
  geometry: "Geometry",
  "number-theory": "Number Theory",
  "linear-algebra": "Linear Algebra",
  probability: "Probability",
  logic: "Logic",
  trigonometry: "Trigonometry",
  statistics: "Statistics",
  topology: "Topology",
  "discrete-mathematics": "Discrete Mathematics",
  "computational-mathematics": "Computational Mathematics",
  uncharted: "Uncharted Space",
};

/** v2.5.1 -- optional subtitle shown only while a galaxy title is
 * hovered, selected, or its constellation is revealed (see
 * `GALAXY_TITLES`'s "CALCULUS" / "The Galaxy of Change" hierarchy in
 * the PRD). Deliberately only covers the five galaxies with real
 * characters today -- `geometry`, `logic`, and `uncharted` have no
 * roster to characterize a subtitle from, the same restraint
 * `GALAXY_ACCENTS`'s v2.5.0 repalette and `GALAXY_SUBTITLES`'s
 * absence for those three galaxies already applies. */
export const GALAXY_SUBTITLES: Partial<Record<UniverseGalaxyKey, string>> = {
  calculus: "The Galaxy of Change",
  algebra: "The Galaxy of Patterns",
  geometry: "The Galaxy of Shape and Space",
  "number-theory": "The Galaxy of Whole Numbers",
  "linear-algebra": "The Galaxy of Structure",
  probability: "The Galaxy of Chance",
  logic: "The Galaxy of Reasoning",
  // v3.0.0 -- subtitles for the five new galaxies, each drawn
  // directly from the PRD's own stated "Purpose" for that
  // discipline (angles/circles/waves/oscillation/periodic motion;
  // understanding data and inference; continuous space and
  // connected structures; finite mathematical structures;
  // numerical computation and simulation).
  trigonometry: "The Galaxy of Angles and Waves",
  statistics: "The Galaxy of Data and Inference",
  topology: "The Galaxy of Continuous Space",
  "discrete-mathematics": "The Galaxy of Finite Structures",
  "computational-mathematics": "The Galaxy of Numerical Computation",
};

/** v2.5.1 -- Task 3 "Trigonometry constellation identity". Researched
 * against the real Canon rather than assumed: no Character's
 * `mathematical_domain` contains a trigonometric term except Tangent's
 * own entity (`[tangent, slope, direction, local_behavior]` -- framed
 * as calculus, not a trig ratio), and the *only* Canon text anywhere
 * using the word "trigonometry" is the concept
 * `NUM-CON-000053-tangent-ratio` ("In trigonometry, tangent is a
 * ratio that relates an angle in a right triangle to the proportion
 * between its opposite and adjacent sides.") -- which has zero
 * relationships to any Character, Galaxy, or other entity. That is
 * the PRD's own second branch: "If Canon does not yet contain a
 * formal Trigonometry galaxy: do not invent one... show TRIGONOMETRY
 * CONSTELLATION only as a derived grouping." So this is a single
 * derived tag surfaced only on Tangent's own star -- not a new
 * galaxy, not a moved character (Tangent's `galaxy` stays
 * `"calculus"` in `IDENTITY_BY_CHARACTER_ID` below, unchanged), and
 * not a fabricated relationship. A future Canon-backed Trigonometry
 * galaxy (linking `NUM-CON-000053` to real characters) is real future
 * work, not this release's to invent. */
export const TRIGONOMETRY_CHARACTER_ID = "NUM-CHR-000007"; // Tangent
export const TRIGONOMETRY_LABEL = "Trigonometry";

/** v3.0.0 -- "The Great Mathematical Galaxy Expansion" registers the
 * five new galaxies themselves (label, title, subtitle, accent color,
 * centroid, atmosphere) but deliberately does not invent their listed
 * "Future constellations" (Sine/Cosine/Tangent/Unit Circle/
 * Identities for Trigonometry, Descriptive/Inferential Statistics/
 * Regression/Sampling/Experimental Design for Statistics, and so on)
 * -- none of those exist as real Canon entities today, so adding them
 * as sub-groupings here would be exactly the kind of fabricated
 * structure `TRIGONOMETRY_CHARACTER_ID`'s own precedent above
 * (v2.5.1) already declined once. A galaxy's constellations become
 * real the same way Calculus's or Algebra's would: when a Character,
 * Concept, or other Canon entity actually names one. */

/** Fixed centroid per galaxy in a layout space -- deliberately static
 * (never recomputed from roster size) so a character's galaxy always
 * occupies the same region of sky session to session. History: 1600x1000
 * (v2.0.0) -> 1800x1250 (v2.1.0, added Geometry/Logic) -> 2320x1700
 * (v3.0.0, "The Great Mathematical Galaxy Expansion" -- added
 * Trigonometry/Statistics/Topology/Discrete Mathematics/Computational
 * Mathematics, a 4-column x 3-row grid for the 12 real disciplines
 * plus Uncharted Space on its own row below). v3.0.0 also changed
 * `activeGalaxies()` below to render every registered discipline
 * unconditionally, not only ones with a star in them already --
 * Geometry and Logic (0 characters since v2.1.0) and all five new
 * galaxies (0 characters today) are now real, visible places on the
 * map, exactly matching the PRD's own "All galaxies appear in the
 * Cosmos" acceptance criterion. Registering a centroid the moment a
 * galaxy exists (rather than waiting for its first character) is the
 * same "future galaxies need zero navigation/layout changes to appear
 * correctly" principle v2.1.0 already established -- this release
 * just stops hiding the empty ones. */
// v2.3.0 -- "Numeria Awakens". Each galaxy's own atmospheric color --
// "own cloud, own color, own atmosphere" -- used for the nebula cloud
// rendered behind its stars in cosmos mode. Deliberately distinct
// hues (not a single-hue ramp) so galaxies read as different *places*,
// not different intensities of the same place.
// v2.5.0 -- "Celestial Universe Polish". Repalette to the PRD's own
// explicit per-galaxy direction: Calculus reads as blue-violet (not
// gold), Algebra leans emerald over teal, Number Theory becomes
// golden (its "dense clusters" now read as clusters of light, not
// cold blue dots), Linear Algebra gets a cool "directional light"
// blue matching its vector-ribbon/lattice atmosphere, Probability
// becomes a soft cyan-white mist rather than orange. Geometry/Logic/
// Uncharted are left as their existing neutral-leaning hues -- no
// character maps to them yet (`activeGalaxies()` never renders an
// unpopulated galaxy today), and the PRD only asks that *whenever*
// one appears undesigned it gets "only a faint neutral atmosphere,"
// which these three already read as.
export const GALAXY_ACCENTS: Record<UniverseGalaxyKey, string> = {
  calculus: "#8b7cf6",
  algebra: "#3ddc97",
  geometry: "#c4b5fd",
  "number-theory": "#f5c451",
  "linear-algebra": "#5b8def",
  probability: "#bdeefc",
  logic: "#67e8f9",
  trigonometry: "#fb923c",
  statistics: "#f472b6",
  topology: "#2dd4bf",
  "discrete-mathematics": "#ef4444",
  "computational-mathematics": "#a3e635",
  uncharted: "#94a3b8",
};

// v2.5.0 -- Task 3 "Celestial Composition": with the real roster's
// per-galaxy nebula radius (`min(260, 130 + starCount * 14)`),
// Calculus's 8 characters give it a 242px atmosphere and Number
// Theory's 4 give it 186px -- their atmospheres would overlap at
// v2.1.0's original spacing, so Number Theory was nudged apart from
// Calculus; every other pairing already cleared its combined radius
// with room to spare at that layout.
//
// v3.0.0 -- "The Great Mathematical Galaxy Expansion": rebuilt as a
// clean 4-column x 3-row grid (col spacing 520px, matching v2.1.0's
// own column spacing exactly; row spacing 400px, wide enough that
// even two adjacent max-radius (260px) nebulae never touch) so all
// 12 real disciplines get an unambiguous, evenly-spaced home with no
// per-pair nudging needed -- Number Theory's old v2.5.0 nudge is
// folded into this grid rather than layered on top of it. Uncharted
// Space (not a discipline -- the graceful-fallback bucket for any
// character `IDENTITY_BY_CHARACTER_ID` doesn't know about yet) sits
// alone on its own row below the grid, visually set apart from the
// 12 governed galaxies.
export const GALAXY_CENTROIDS: Record<UniverseGalaxyKey, { x: number; y: number }> = {
  // Row 1, y=280.
  calculus: { x: 380, y: 280 },
  algebra: { x: 900, y: 280 },
  geometry: { x: 1420, y: 280 },
  trigonometry: { x: 1940, y: 280 },
  // Row 2, y=680.
  "number-theory": { x: 380, y: 680 },
  "linear-algebra": { x: 900, y: 680 },
  probability: { x: 1420, y: 680 },
  statistics: { x: 1940, y: 680 },
  // Row 3, y=1080. Column spacing widened to 560 (from 520, which
  // rows 1-2 still use) -- v2.7.0 feedback: "Increase separation
  // between the lower galaxies... Giving them a bit more breathing
  // room would make each destination feel more significant."
  // Recentered on the same x=1160 midpoint rows 1-2 share (so the
  // grid still reads as one coherent layout, not four columns each
  // on their own axis), and kept within `VIEW_WIDTH` (2320) with
  // margin on both edges: leftmost nebula edge 320-260=60,
  // rightmost 2000+260=2260, both clear of the 0/2320 canvas bounds
  // with room for their titles.
  logic: { x: 320, y: 1080 },
  topology: { x: 880, y: 1080 },
  "discrete-mathematics": { x: 1440, y: 1080 },
  "computational-mathematics": { x: 2000, y: 1080 },
  // Row 4 -- Uncharted Space alone, set apart from the governed grid.
  uncharted: { x: 1160, y: 1480 },
};

/** v2.5.2 -- Task 3 "Intelligent Title Placement". Per-galaxy title
 * offset tuning layered on top of the tier-based clearance
 * (`labelY = centroid.y - tierOffset`) CharacterUniverse.tsx already
 * computes -- real, PDF-documented placement problems, not
 * speculative ones: the reference screenshot for this release showed
 * Calculus's title partially hidden behind the cosmos toolbar (both
 * sit near the top of the same 1800x1250 layout space), and
 * Probability's title crowding its own small one-star nebula.
 * `x`/`y` are additive deltas in the same SVG layout-space units
 * `GALAXY_CENTROIDS` already uses -- positive `y` moves a title DOWN
 * (toward its nebula), negative `y` moves it UP (away, more sky
 * clearance); positive `x` moves it right. Only galaxies that needed
 * a real adjustment get an entry; everything else keeps the tier-
 * based default untouched. */
export const GALAXY_LABEL_OFFSETS: Partial<Record<UniverseGalaxyKey, { x: number; y: number }>> = {
  // Calculus sits at y=300, the same band as the cosmos toolbar --
  // nudged down (toward its own nebula) so the title clears the
  // toolbar instead of running under it.
  calculus: { x: 0, y: 26 },
  // Algebra's title sat close enough to the help ("?") control in the
  // toolbar's right cluster to feel cramped -- shifted right, off that
  // seam.
  algebra: { x: 18, y: 0 },
  // Number Theory's title raised slightly further above its nebula
  // core for more separation from the densest cluster of stars.
  "number-theory": { x: 0, y: -14 },
  // Linear Algebra's nebula carries visible internal relationship
  // paths (the vector/lattice atmosphere detail) right up near the
  // default label position -- raised for clearance.
  "linear-algebra": { x: 0, y: -16 },
  // Probability's is the smallest nebula (one star) -- its title sat
  // close enough to read as part of the cluster rather than labeling
  // it from outside. Moved further out.
  probability: { x: 0, y: -22 },
};

/** One of a small, deliberately curated set of per-symbol animation
 * behaviors -- not one bespoke animation per character (19 hand-tuned
 * keyframe sets isn't a maintainable v1), but one style per
 * mathematical *shape of meaning*, matching the PRD's own worked
 * examples almost one-for-one: integral flows, sigma lights up
 * sequentially, limit pulses as if approaching, pi rotates, infinity
 * loops, gradient cascades, a function's particle rides a curve, a
 * variable occasionally morphs. Every symbol not named explicitly in
 * the PRD gets "twinkle" -- the honest default, not a fabricated
 * bespoke behavior. */
export type UniverseAnimationStyle =
  | "flow"
  | "sequential"
  | "pulse-approach"
  | "rotate"
  | "loop"
  | "cascade"
  | "particle-curve"
  | "morph"
  | "twinkle";

interface UniverseIdentity {
  symbol: string;
  galaxy: UniverseGalaxyKey;
  animation: UniverseAnimationStyle;
  /** Only used by the "morph" animation style -- the short cycle of
   * glyphs a symbol occasionally cycles through (PRD's own example:
   * x -> y -> z -> x for Variable). */
  morphCycle?: string[];
}

/** Keyed by Character id (`NUM-CHR-000001` etc.), not slug. Research
 * confirmed only 1 of the 19 real Character records (Detective
 * Derivative) actually carries a `slug:` field in Canon -- the other
 * 18 simply don't have one authored, so a slug-keyed table would
 * silently miss 18/19 characters and fall through to the generic
 * initial-letter fallback for all of them. `id` is the one field every
 * Character entity always has. Each row's own trailing comment names
 * who the id belongs to, so the table still reads as documentation. */
const IDENTITY_BY_CHARACTER_ID: Record<string, UniverseIdentity> = {
  "NUM-CHR-000001": {  // Detective Derivative
    symbol: "d/dx",
    galaxy: "calculus",
    animation: "flow",
  },
  "NUM-CHR-000002": {  // Delta
    symbol: "Δ", // Δ
    galaxy: "calculus",
    animation: "pulse-approach",
  },
  "NUM-CHR-000003": {  // Function
    symbol: "f(x)",
    galaxy: "algebra",
    animation: "particle-curve",
  },
  "NUM-CHR-000004": {  // Variable
    symbol: "x",
    galaxy: "algebra",
    animation: "morph",
    morphCycle: ["x", "y", "z"],
  },
  "NUM-CHR-000005": {  // Constant
    symbol: "c",
    galaxy: "algebra",
    animation: "twinkle",
  },
  "NUM-CHR-000006": {  // Lady Limit
    symbol: "lim",
    galaxy: "calculus",
    animation: "pulse-approach",
  },
  "NUM-CHR-000007": {  // Tangent
    symbol: "tan",
    galaxy: "calculus",
    animation: "twinkle",
  },
  "NUM-CHR-000008": {  // Captain Integral
    symbol: "∫", // ∫
    galaxy: "calculus",
    animation: "flow",
  },
  "NUM-CHR-000009": {  // Captain Chain Rule
    symbol: "∘", // ∘ (function composition -- the Chain Rule's own operator)
    galaxy: "calculus",
    animation: "twinkle",
  },
  "NUM-CHR-000010": {  // Sir Sigma
    symbol: "Σ", // Σ
    galaxy: "algebra",
    animation: "sequential",
  },
  "NUM-CHR-000011": {  // Matrix
    symbol: "[M]",
    galaxy: "linear-algebra",
    animation: "twinkle",
  },
  "NUM-CHR-000012": {  // Vector
    symbol: "v⃗", // v with combining right arrow above
    galaxy: "linear-algebra",
    animation: "twinkle",
  },
  "NUM-CHR-000013": {  // Fraction Twins
    symbol: "a/b",
    galaxy: "number-theory",
    animation: "twinkle",
  },
  "NUM-CHR-000014": {  // Prime Guardian
    symbol: "ℙ", // ℙ
    galaxy: "number-theory",
    animation: "twinkle",
  },
  "NUM-CHR-000015": {  // Professor Probability
    symbol: "P(x)",
    galaxy: "probability",
    animation: "twinkle",
  },
  "NUM-CHR-000016": {  // Infinity
    symbol: "∞", // ∞
    galaxy: "calculus",
    animation: "loop",
  },
  "NUM-CHR-000017": {  // Pi
    symbol: "π", // π
    galaxy: "number-theory",
    animation: "rotate",
  },
  "NUM-CHR-000018": {  // Euler
    symbol: "e",
    galaxy: "number-theory",
    animation: "twinkle",
  },
  "NUM-CHR-000019": {  // Gradient
    symbol: "∇", // ∇
    galaxy: "calculus",
    animation: "cascade",
  },
};

/** Graceful fallback for any Character this table doesn't know about
 * yet (a future Canon addition) -- the symbol is the character's own
 * initial, never a fabricated notation, and it lands in "Uncharted
 * Space" rather than being silently mis-assigned to a real galaxy. */
function fallbackIdentity(character: CanonEntity): UniverseIdentity {
  const initial = character.name.trim().charAt(0).toUpperCase() || "?";

  return {
    symbol: initial,
    galaxy: "uncharted",
    animation: "twinkle",
  };
}

export function resolveUniverseIdentity(character: CanonEntity): UniverseIdentity {
  return IDENTITY_BY_CHARACTER_ID[character.id] ?? fallbackIdentity(character);
}

/** Small deterministic string hash (FNV-1a-ish) -- same character
 * always yields the same star position, every session, no `Math.random`
 * anywhere in this module. */
function hashString(value: string): number {
  let hash = 2166136261;

  for (let i = 0; i < value.length; i += 1) {
    hash ^= value.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }

  return hash >>> 0;
}

/** Cheap deterministic "next value" derived from a seed -- an LCG
 * step, not a real PRNG, which is all a one-shot layout needs. */
function nextFrom(seed: number): number {
  return (Math.imul(seed, 1103515245) + 12345) >>> 0;
}

export interface UniverseStarPosition {
  x: number;
  y: number;
}

/** Scatters a star within its galaxy's cluster radius using a hash of
 * the character's own id -- deterministic, collision-tolerant (this
 * roster is 19-25 stars per galaxy region sized for hundreds), and
 * stable across reloads/roster reordering. */
export function computeStarPosition(
  characterId: string,
  galaxy: UniverseGalaxyKey,
): UniverseStarPosition {
  const centroid = GALAXY_CENTROIDS[galaxy];
  const seed = hashString(characterId);
  const seed2 = nextFrom(seed);

  const angle = (seed % 1000) / 1000 * Math.PI * 2;
  const radius = 60 + ((seed2 % 1000) / 1000) * 170;

  return {
    x: centroid.x + Math.cos(angle) * radius,
    y: centroid.y + Math.sin(angle) * radius,
  };
}

/** Per-star animation stagger (0-4s) so a whole galaxy doesn't twinkle
 * in perfect lockstep -- also hash-derived, not random. */
export function computeAnimationDelaySeconds(characterId: string): number {
  const seed = nextFrom(nextFrom(hashString(characterId)));
  return ((seed % 4000) / 1000);
}

export type UniverseBrightnessTier = "dim" | "glow" | "bright" | "brilliant";

/** v2.1.0 -- "The Sky of Mathematics". The PRD asks for 8 named hero
 * states (Draft / Artwork Approved / Rendering / Portrait Published /
 * Voice Published / Story Complete / Fully Complete / Featured Hero).
 * Only 4 of these are genuinely mutually-exclusive stages of one real
 * Canon field (`LibraryPortrait.status`, the same status the Studio
 * View grid already reads: "missing" | "approved_pending_render" |
 * "in_progress" | "published"). The other 4 are independent real
 * signals that can co-occur with any stage (a character can have a
 * published Voice Line while their portrait is still rendering), so
 * modeling them as one 8-way enum would force a fake ordering onto
 * data that isn't ordered. They ship instead as the boolean flags
 * below -- honest to the underlying data, and each one still maps to
 * exactly one PRD-named visual (crystal cocoon, light pulses, sound
 * wave pulse, orbiting moon, radiant halo). "Featured Hero" is
 * declined this pass: no Character record has a `featured` field
 * anywhere in this Canon (confirmed via
 * `grep -rln "^featured:" knowledge/characters/`), and inventing one
 * for a single release's presentational layer would repeat the exact
 * mistake `IDENTITY_BY_CHARACTER_ID` was rekeyed away from in v2.0.0. */
export type UniverseHeroStage = "draft" | "crystal_cocoon" | "rendering" | "published";

export interface UniverseStarState {
  stage: UniverseHeroStage;
  brightness: UniverseBrightnessTier;
  hasOrbit: boolean; // Story Complete -- PRD's "orbiting moon appears"
  hasConstellation: boolean; // real narrative bonds authored -- "constellation visible"
  hasVoicePulse: boolean; // Voice Published -- PRD's "sound wave pulses"
  isFullyComplete: boolean; // Fully Complete -- PRD's "radiant halo, constellation always visible"
}

/** Real portrait status -> hero stage, the same `LibraryPortraitStatus`
 * the Studio View grid already reads off `resolveLibraryPortrait()` --
 * no new field, no inference. Brightness stays a separate, coarser
 * signal (still readiness-ratio-driven) so a "published" portrait on a
 * mostly-empty character doesn't outshine a near-complete one -- the
 * same two real overrides v2.0.0 shipped (a published portrait always
 * reads at least "bright"; ratio 1 + published is "brilliant"). */
export function computeStarState(profile: LibraryCardProfile): UniverseStarState {
  const { readiness, portrait, storyCount } = profile;
  const ratio =
    readiness.totalCount > 0 ? readiness.authoredCount / readiness.totalCount : 0;

  let stage: UniverseHeroStage;
  switch (portrait.status) {
    case "published":
      stage = "published";
      break;
    case "in_progress":
      stage = "rendering";
      break;
    case "approved_pending_render":
      stage = "crystal_cocoon";
      break;
    case "missing":
    default:
      stage = "draft";
      break;
  }

  let brightness: UniverseBrightnessTier;

  if (ratio >= 1 && stage === "published") {
    brightness = "brilliant";
  } else if (stage === "published" || ratio >= 0.7) {
    brightness = "bright";
  } else if (stage === "rendering" || stage === "crystal_cocoon" || ratio > 0.3) {
    brightness = "glow";
  } else {
    brightness = "dim";
  }

  const bonds = readiness.dimensions.find((dimension) => dimension.key === "bonds");
  const voiceLine = readiness.dimensions.find((dimension) => dimension.key === "voice_line");

  const hasOrbit = storyCount > 0;
  const hasConstellation = Boolean(bonds && bonds.status !== "missing");
  const hasVoicePulse = voiceLine?.status === "published";
  const isFullyComplete = ratio >= 1 && stage === "published" && hasVoicePulse && hasOrbit;

  return {
    stage,
    brightness,
    hasOrbit,
    hasConstellation,
    hasVoicePulse,
    isFullyComplete,
  };
}

// v2.2.0 -- "Living Mathematical Cosmos". The PRD asks for a typed
// relationship-visual table (Mentor/Counterpart/Partner/Rival/etc.),
// but the real Canon data has no governed categorical field for this
// -- only the free-form authored `dynamic` prose already surfaced by
// `getCharacterBonds()`/`getUniverseConstellationEdges()` above (see
// the v2.2.0 architecture doc addendum for the full audit of
// `knowledge/characters/*/entity.yaml`). `classifyRelationshipDynamic`
// is an honest, documented heuristic *presentation-layer* classifier
// over that real text -- it never invents a connection, it only picks
// which of a handful of line treatments best matches words the
// Canon's own authors already wrote. Order matters: first match wins.
export type RelationshipKind =
  | "mentor"
  | "counterpart"
  | "partner"
  | "rival"
  | "family"
  | "dependsOn"
  | "bond";

export const RELATIONSHIP_KIND_LABELS: Record<RelationshipKind, string> = {
  mentor: "Mentor",
  counterpart: "Counterpart",
  partner: "Partner",
  rival: "Rival",
  family: "Family / Origin",
  dependsOn: "Builds On",
  bond: "Bond",
};

const RELATIONSHIP_KEYWORDS: Array<[RelationshipKind, string[]]> = [
  ["mentor", ["mentor", "taught", "trained", "guided"]],
  ["rival", ["rival"]],
  ["counterpart", ["counterpart", "opposite number", "two halves", "mirror"]],
  ["family", ["family", "origin", "born from", "parent", "sibling"]],
  ["dependsOn", ["depends on", "foundation", "builds on", "built upon", "rests on"]],
  ["partner", ["partner", "closest working", "collaborat"]],
];

export function classifyRelationshipDynamic(dynamic: string): RelationshipKind {
  const text = dynamic.toLowerCase();
  for (const [kind, keywords] of RELATIONSHIP_KEYWORDS) {
    if (keywords.some((keyword) => text.includes(keyword))) {
      return kind;
    }
  }
  return "bond";
}

export interface UniverseConstellationEdge {
  toCharacterId: string;
  dynamic: string;
}

/** Real narrative bonds (`getCharacterBonds`, the same inline
 * `relationships:` list the Hero Command Deck's own Bonds section
 * reads), filtered to only the characters actually present in this
 * Universe's own star set -- a bond pointing at an id that never
 * resolves is silently dropped rather than drawing a line to nothing. */
export function getUniverseConstellationEdges(
  character: CanonEntity,
  knownCharacterIds: Set<string>,
): UniverseConstellationEdge[] {
  return getCharacterBonds(character)
    .filter((bond) => knownCharacterIds.has(bond.characterId))
    .map((bond) => ({ toCharacterId: bond.characterId, dynamic: bond.dynamic }));
}

export interface UniverseStar {
  character: CanonEntity;
  role: string;
  symbol: string;
  galaxy: UniverseGalaxyKey;
  animation: UniverseAnimationStyle;
  morphCycle?: string[];
  accent: string;
  position: UniverseStarPosition;
  animationDelaySeconds: number;
  state: UniverseStarState;
  primaryBookRoman: string | null;
  storyCount: number;
  readinessRatio: number;
  portraitImageUrl: string | null;
  constellation: UniverseConstellationEdge[];
  voiceAudioPath: string | null;
}

/** The one assembly point this module exists for -- builds the full
 * star set for the Universe view from data the Library grid already
 * computed once (`libraryProfiles`, `libraryIndex`), so switching
 * between Universe View and Studio View is free: no second fetch, no
 * second scan. `libraryIndex` (added v2.1.0) is the same
 * `LibraryEntityIndex` CharacterStudio.tsx already builds once per
 * roster change -- its `voiceLinesByCharacterId` map is how the Hero
 * Command Deck's own "Hear [Character]" control resolves audio, reused
 * here unchanged for the hover-greeting feature. */
export function buildUniverseStars(
  characters: CanonEntity[],
  libraryProfiles: Map<string, LibraryCardProfile>,
  libraryIndex: LibraryEntityIndex,
): UniverseStar[] {
  const knownIds = new Set(characters.map((character) => character.id));

  return characters
    .map((character) => {
      const profile = libraryProfiles.get(character.id);

      if (!profile) {
        return null;
      }

      const identity = resolveUniverseIdentity(character);
      const state = computeStarState(profile);
      const voiceLines = libraryIndex.voiceLinesByCharacterId.get(character.id) ?? [];
      const primaryVoiceLine = resolvePrimaryVoiceLine(voiceLines);

      const star: UniverseStar = {
        character,
        role: readText(character, "role", "Canon Hero"),
        symbol: identity.symbol,
        galaxy: identity.galaxy,
        animation: identity.animation,
        accent: getEntityAccent(character),
        position: computeStarPosition(character.id, identity.galaxy),
        animationDelaySeconds: computeAnimationDelaySeconds(character.id),
        state,
        primaryBookRoman: profile.primaryBook?.roman ?? null,
        storyCount: profile.storyCount,
        readinessRatio:
          profile.readiness.totalCount > 0
            ? profile.readiness.authoredCount / profile.readiness.totalCount
            : 0,
        portraitImageUrl: profile.portrait.imageUrl,
        constellation: getUniverseConstellationEdges(character, knownIds),
        voiceAudioPath: primaryVoiceLine?.audioPath ?? null,
      };

      // `morphCycle` is genuinely optional on `UniverseStar` -- only
      // assigned (not set to `undefined`) so the key is truly absent
      // for every non-"morph" star, matching an optional property's
      // real semantics rather than a present-but-undefined field.
      if (identity.morphCycle) {
        star.morphCycle = identity.morphCycle;
      }

      return star;
    })
    .filter((star): star is UniverseStar => star !== null);
}

/** v3.0.0 -- "The Great Mathematical Galaxy Expansion" changed this
 * from "only galaxies with a star" to "every registered discipline,
 * always" -- the PRD's own "All galaxies appear in the Cosmos"
 * acceptance criterion, taken literally. A galaxy with zero
 * characters today (Geometry, Logic, and all five new v3.0.0
 * galaxies) still renders as a real place on the map -- a nebula
 * cloud, an atmosphere, a title -- just with no stars inside it yet.
 * `uncharted` is the one exception and stays populated-only: it's
 * not a discipline, it's `fallbackIdentity()`'s graceful catch-all
 * for a future Character this module's lookup table doesn't know
 * about, so labeling it unconditionally would put a permanent,
 * meaningless "Uncharted Space" on the map even when every real
 * character has a known home. */
/** v2.7.0 -- "Cosmos Exploration Experience", galaxy discovery panel.
 * "Clicking a galaxy should reveal a lightweight information panel"
 * showing real counts, not placeholders -- Heroes and Stories are
 * both read straight off the same `UniverseStar[]` the map itself
 * renders, so the panel can never disagree with what's actually on
 * screen. `lessonCount` is honestly `0` for every galaxy today: no
 * `Lesson` Canon record carries a `galaxy` field yet (confirmed via
 * `grep -rn "galaxy" packages/numeria-forge/src/numeria_forge/
 * lessons/*.py` -- no match), so there is no real per-galaxy lesson
 * count to report. Zero is the honest answer, not a fabricated one --
 * the same restraint `GALAXY_SUBTITLES`'s deliberate gaps and
 * `constellationLabel`'s "never a fabricated '0 constellations'
 * line" already established elsewhere in this file. A future release
 * that adds `Lesson.galaxy` (or resolves it transitively through
 * Concept/Character) can replace this literal `0` with a real
 * computation without changing this function's shape. */
export interface GalaxyDiscoverySummary {
  galaxy: UniverseGalaxyKey;
  heroCount: number;
  storyCount: number;
  lessonCount: number;
}

export function summarizeGalaxyDiscovery(
  galaxy: UniverseGalaxyKey,
  stars: UniverseStar[],
): GalaxyDiscoverySummary {
  const inGalaxy = stars.filter((star) => star.galaxy === galaxy);
  return {
    galaxy,
    heroCount: inGalaxy.length,
    storyCount: inGalaxy.reduce((sum, star) => sum + star.storyCount, 0),
    lessonCount: 0,
  };
}

export function activeGalaxies(stars: UniverseStar[]): UniverseGalaxyKey[] {
  const present = new Set<UniverseGalaxyKey>();

  for (const star of stars) {
    present.add(star.galaxy);
  }

  return (Object.keys(GALAXY_LABELS) as UniverseGalaxyKey[]).filter(
    (key) => key !== "uncharted" || present.has(key),
  );
}

const VIEWPORT_PADDING = 220;

/** Real viewport culling, not just a documented intention -- stars
 * (and their constellation edges) whose position falls outside the
 * current visible rect (padded, so a star mid-transition off-screen
 * doesn't pop) are skipped entirely rather than rendered invisibly.
 * At today's real roster (19-25 characters, one 1600x1000 layout
 * space that comfortably fits on screen at the default zoom) nothing
 * is ever actually culled -- this was verified directly, not assumed
 * -- but the mechanism runs unconditionally, so it engages for real
 * the moment a roster or zoom level makes it necessary, rather than
 * needing to be built later. Stress-testing at the PRD's own
 * 500-1,000+ character scale wasn't possible against this Canon's
 * real 19 characters and is an honest, documented gap -- see
 * LIVING_MATHEMATICAL_UNIVERSE.md. */
export function cullToViewport(
  stars: UniverseStar[],
  viewport: { x: number; y: number; width: number; height: number },
): UniverseStar[] {
  const minX = viewport.x - VIEWPORT_PADDING;
  const maxX = viewport.x + viewport.width + VIEWPORT_PADDING;
  const minY = viewport.y - VIEWPORT_PADDING;
  const maxY = viewport.y + viewport.height + VIEWPORT_PADDING;

  return stars.filter(
    (star) =>
      star.position.x >= minX &&
      star.position.x <= maxX &&
      star.position.y >= minY &&
      star.position.y <= maxY,
  );
}

/** Full-fidelity per-symbol animation is capped to the N stars nearest
 * the current camera focus point (LOD -- section "Performance"); every
 * other visible star still twinkles, just via the cheap shared
 * `twinkle` keyframe instead of its own bespoke animation. At today's
 * roster this cap (60) never actually binds -- documented, not hidden. */
const FULL_FIDELITY_CAP = 60;

export function withFidelityTier(
  stars: UniverseStar[],
  focus: UniverseStarPosition,
): Array<UniverseStar & { fullFidelity: boolean }> {
  const ranked = stars
    .map((star) => ({
      star,
      distance: Math.hypot(star.position.x - focus.x, star.position.y - focus.y),
    }))
    .sort((a, b) => a.distance - b.distance);

  const fullFidelityIds = new Set(
    ranked.slice(0, FULL_FIDELITY_CAP).map((entry) => entry.star.character.id),
  );

  return stars.map((star) => ({
    ...star,
    fullFidelity: fullFidelityIds.has(star.character.id),
  }));
}
