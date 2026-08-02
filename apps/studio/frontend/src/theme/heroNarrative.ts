import type { SignatureEffectFamily } from "../studios/CharacterStudio/characterProfile";
import { signatureEffectFamily } from "../studios/CharacterStudio/characterProfile";

/**
 * v3.9.0 -- "Hero Storybook Entry". The PRD's own worked examples
 * ("Detective Derivative: 'Follow My First Case'", "Vector: 'Explore
 * the Mathematical Galaxy'") are per-*character* copy, but this
 * Foundation has no per-character narrative-writing pipeline -- only
 * 19 heroes exist today, and hand-authoring a bespoke invitation/
 * greeting/atmosphere for each would be exactly the kind of un-asked-
 * for content epic `signatureEffectFamily()` itself was built to
 * avoid back in v3.8.0. This module makes the same trade that
 * function already made and reuses its own grouping: one honest,
 * domain-flavored voice per `SignatureEffectFamily` (8 families,
 * including "default"), not per hero. Two heroes who share a domain
 * (Detective Derivative and Lady Limit are both Calculus) share an
 * invitation line -- that's the domain's real relatedness, the same
 * reasoning `signatureEffectFamily()`'s own doc comment gives.
 *
 * Reused by three different tasks off the exact same table, which is
 * the mechanism behind Task 8 ("Hero-Story Continuity"): the Story
 * Invitation button (Task 1), the Hero Narration greeting (Task 4),
 * and the Living Story World atmosphere label (Task 5) all resolve
 * through `resolveHeroNarrative()`, so a hero's invitation, greeting,
 * and world always agree with each other and with the Mathematical
 * Signature Field's own family-driven visual treatment
 * (`HeroBanner.tsx`) -- one source of truth, not three that could
 * drift apart.
 */
export interface HeroNarrative {
  /** Task 1 -- "Story Invitation". Rendered on the primary CTA button
   * on the Hero Command Deck, already carrying the book emoji. */
  invitation: string;
  /** Task 4 -- "Hero Narration". A single short greeting line shown
   * once the Storybook Cover is opened. */
  greeting: string;
  /** Task 5 -- "Living Story World". A short label for the ambient
   * atmosphere treatment (e.g. "Observatory of Change"). */
  atmosphereLabel: string;
  /** Task 5. One line describing the atmosphere, shown only as a
   * quiet caption -- the visual treatment itself lives in CSS,
   * keyed off the same family via `data-atmosphere-family`. */
  atmosphereDescription: string;
}

const HERO_NARRATIVE_BY_FAMILY: Record<SignatureEffectFamily, HeroNarrative> = {
  calculus: {
    invitation: "📖 Follow My First Case",
    greeting: "Welcome, Explorer. Every change leaves a clue -- let's go find it.",
    atmosphereLabel: "Observatory of Change",
    atmosphereDescription: "Floating clues drift beneath a sky of slow-turning stars.",
  },
  algebra: {
    invitation: "📖 Uncover the Pattern",
    greeting: "Welcome, Explorer. Every unknown is just a question waiting for its answer.",
    atmosphereLabel: "Hall of Balanced Equations",
    atmosphereDescription: "Glowing coordinate pathways trace the shape of a pattern taking form.",
  },
  geometry: {
    invitation: "📖 Walk the Shapes With Me",
    greeting: "Welcome, Explorer. Step carefully -- this world is built from perfect lines.",
    atmosphereLabel: "Garden of Forms",
    atmosphereDescription: "Quiet geometric lattices hold the space like a held breath.",
  },
  trigonometry: {
    invitation: "📖 Chart the Wave With Me",
    greeting: "Welcome, Explorer. Everything here moves in circles, and circles remember.",
    atmosphereLabel: "Tower of Turning Angles",
    atmosphereDescription: "Slow concentric rings pulse outward like ripples that never fade.",
  },
  "statistics-probability": {
    invitation: "📖 Weigh the Odds With Me",
    greeting: "Welcome, Explorer. Not everything is certain -- that's what makes it interesting.",
    atmosphereLabel: "Archive of Likely Things",
    atmosphereDescription: "Scattered points drift and settle, thinning and gathering like weather.",
  },
  "linear-algebra": {
    invitation: "📖 Explore the Mathematical Galaxy",
    greeting: "Welcome, Explorer. Every direction here points toward somewhere new.",
    atmosphereLabel: "Galaxy of Vectors",
    atmosphereDescription: "Faint arrows drift through open space, each one pointing true.",
  },
  "arithmetic-fractions": {
    invitation: "📖 Share Our Adventure",
    greeting: "Welcome, Explorer. Even the smallest piece has a whole story behind it.",
    atmosphereLabel: "Orchard of Equal Parts",
    atmosphereDescription: "Warm, evenly-spaced motes settle like fruit sharing one branch.",
  },
  default: {
    invitation: "📖 Step Into My Story",
    greeting: "Welcome, Explorer. Let's discover what this idea has been waiting to show you.",
    atmosphereLabel: "The Living Canon",
    atmosphereDescription: "A quiet field of light holds this story, waiting to begin.",
  },
};

export function resolveHeroNarrative(mathematicalDomain: string): HeroNarrative {
  return HERO_NARRATIVE_BY_FAMILY[signatureEffectFamily(mathematicalDomain)];
}

export function heroNarrativeFamily(mathematicalDomain: string): SignatureEffectFamily {
  return signatureEffectFamily(mathematicalDomain);
}
