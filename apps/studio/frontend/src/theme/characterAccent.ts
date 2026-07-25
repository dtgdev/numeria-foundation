/**
 * v0.55 -- "Character Color". Studio's chrome (canvas, cards, text,
 * icons, navigation, buttons) went fully neutral in this release --
 * but three surfaces that are *about* one specific Character (the
 * Hero banner, the Relationship Galaxy, and profile-completeness
 * "Progress" indicators) should read as that character's own color.
 *
 * No reliable structured color field exists in the real Canon: of
 * the 19 real characters, only 1 has `color_theme` set at all, and
 * its value is free descriptive text ("Silver Blue"), not a hex or
 * otherwise parseable color. So a deterministic hash of the
 * character's id into a curated palette is always the fallback --
 * same character, same color, every session, zero Canon migration.
 *
 * v0.59 -- "the hero card should quietly reflect [his identity]."
 * 15 of the 19 real characters *do* describe a color in prose --
 * `artwork_prompt` / `visual_design` / `symbol` -- even though
 * there's no dedicated field for it. Captain Chain Rule's data
 * mentions "linked silver rings" and "a violet cape" twice over; the
 * hash was landing him on an arbitrary color that had nothing to do
 * with that. `deriveAccentFromText` now scans that prose for color
 * words *before* falling back to the hash: silver/gray/white/black
 * are deliberately excluded from the keyword map (they're metallic/
 * neutral, and would be indistinguishable from the app's own neutral
 * chrome), so what's left is whichever vivid color is actually named
 * most often. Verified against all 19 real characters directly --
 * 14 resolve to a real color mentioned in their own data, Chain Rule
 * lands on Limit Violet (2 mentions) over Canon Blue (1, from
 * "Silver Blue"), the remaining 5 (the characters without any of
 * those three fields authored yet) fall back to the hash exactly as
 * before.
 */
import type { CanonEntity } from "../api";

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
 * Vivid color words worth reading out of free-text descriptions,
 * mapped to the exact hex already in CHARACTER_ACCENTS above --
 * multiple words intentionally share a hex (violet/indigo, gold/
 * yellow, ...) so mentioning either counts toward the same total.
 * Metallic/neutral words (silver, gray, white, black, bronze, ...)
 * are deliberately left out: they read as material, not color, and
 * mapping them to anything would just collide with Studio's own
 * neutral chrome.
 */
const COLOR_KEYWORDS: Record<string, string> = {
  blue: "#4f7cff",
  violet: "#7b61ff",
  indigo: "#7b61ff",
  purple: "#a78bfa",
  lavender: "#a78bfa",
  cyan: "#2dd4ff",
  sky: "#38bdf8",
  teal: "#34d1bf",
  turquoise: "#34d1bf",
  green: "#00c896",
  emerald: "#00c896",
  gold: "#f4b942",
  yellow: "#f4b942",
  amber: "#ffa94d",
  orange: "#ffa94d",
  red: "#ff6b6b",
  crimson: "#ff6b6b",
  scarlet: "#ff6b6b",
  rose: "#f472b6",
  pink: "#fb7185",
  magenta: "#fb7185",
};

/**
 * Scans free text for the most-frequently-mentioned vivid color word
 * (ties broken by whichever appeared first) and returns its hex, or
 * null if nothing in COLOR_KEYWORDS appears at all.
 */
export function deriveAccentFromText(text: string): string | null {
  if (!text) {
    return null;
  }

  const lower = text.toLowerCase();

  const tally = new Map<
    string,
    { count: number; firstIndex: number }
  >();

  for (const [word, hex] of Object.entries(COLOR_KEYWORDS)) {
    const matches = lower.match(new RegExp(`\\b${word}\\b`, "g"));
    if (!matches || matches.length === 0) {
      continue;
    }

    const firstIndex = lower.indexOf(word);
    const existing = tally.get(hex);

    if (existing) {
      existing.count += matches.length;
      existing.firstIndex = Math.min(existing.firstIndex, firstIndex);
    } else {
      tally.set(hex, { count: matches.length, firstIndex });
    }
  }

  if (tally.size === 0) {
    return null;
  }

  const [winner] = Array.from(tally.entries()).sort(
    ([, a], [, b]) => b.count - a.count || a.firstIndex - b.firstIndex,
  );

  return winner[0];
}

/**
 * Returns a stable hex accent color for the given seed (pass a
 * Character's `id` -- names can collide or change, ids don't).
 * When `descriptionText` is supplied and names a vivid color, that
 * color wins; otherwise falls back to the deterministic hash.
 */
export function getCharacterAccent(
  seed: string,
  descriptionText?: string,
): string {
  const derived = descriptionText
    ? deriveAccentFromText(descriptionText)
    : null;

  return derived ?? CHARACTER_ACCENTS[hashToIndex(seed, CHARACTER_ACCENTS.length)];
}

/** The real Canon fields worth scanning for an authored color --
 * checked directly against all 19 real characters (see the module
 * doc comment above for the verified breakdown). */
const ACCENT_TEXT_FIELDS = [
  "color_theme",
  "artwork_prompt",
  "visual_design",
  "symbol",
];

/**
 * The one function every consumer (Hero, casting-room card,
 * Relationship Galaxy) should call -- reads the same fields off the
 * same entity the same way everywhere, so a character's accent is
 * identical across every surface it appears on, not just per call
 * site.
 */
export function getEntityAccent(entity: CanonEntity): string {
  const text = ACCENT_TEXT_FIELDS.map((key) => {
    const value = entity.data[key];
    return typeof value === "string" ? value : "";
  }).join(" ");

  return getCharacterAccent(entity.id, text);
}
