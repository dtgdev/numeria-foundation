/**
 * v0.55 -- "Character Color". Studio's chrome (canvas, cards, text,
 * icons, navigation, buttons) went fully neutral in this release --
 * but three surfaces that are *about* one specific Character (the
 * Hero banner, the Relationship Galaxy, and profile-completeness
 * "Progress" indicators) should read as that character's own color.
 *
 * No such field reliably exists in the real Canon to draw from: of
 * the 19 real characters, only 1 has `color_theme` set at all, and
 * its value is free descriptive text ("Silver Blue"), not a hex or
 * otherwise parseable color -- confirmed directly against the real
 * knowledge/character/*\/entity.yaml files. So the accent is instead
 * generated: a deterministic hash of the character's id into a
 * curated palette, via the same hashing approach
 * RelationshipGraph.tsx has used for relationship-type accents since
 * v0.53.0. Same character, same color, every time, with zero Canon
 * data migration required.
 */
import { hashToIndex } from "./colorHash";

export const CHARACTER_ACCENTS: readonly string[] = [
  "#4f7cff", // Canon Blue
  "#7b61ff", // Limit Violet
  "#2dd4ff", // Aurora Cyan
  "#00c896", // Probability Emerald
  "#f4b942", // Integral Gold
  "#ff6b6b", // Coral Red
  "#fb7185", // Watermelon
  "#34d1bf", // Teal
  "#ffa94d", // Amber Orange
  "#a78bfa", // Soft Purple
  "#38bdf8", // Sky Blue
  "#f472b6", // Rose Pink
];

/**
 * Returns a stable hex accent color for the given seed (pass a
 * Character's `id` -- names can collide or change, ids don't).
 */
export function getCharacterAccent(seed: string): string {
  return CHARACTER_ACCENTS[hashToIndex(seed, CHARACTER_ACCENTS.length)];
}
