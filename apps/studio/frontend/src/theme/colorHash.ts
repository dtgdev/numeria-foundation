/**
 * v0.55 -- "Character Color". A tiny, dependency-free string hash
 * used to deterministically map an arbitrary seed (an id, a label)
 * onto an index in a fixed-size palette: the same seed always lands
 * on the same index, in every session, with no backing color data
 * required. Shared by theme/characterAccent.ts (per-Character
 * accents, new in v0.55) and components/RelationshipGraph.tsx
 * (which used an equivalent inline hash for per-relationship-type
 * accents since v0.53.0, now rebuilt on top of this one helper so
 * there's a single hashing algorithm in the app, not two).
 */
export function hashToIndex(seed: string, paletteLength: number): number {
  let hash = 0;

  for (let i = 0; i < seed.length; i += 1) {
    hash = (hash * 31 + seed.charCodeAt(i)) >>> 0;
  }

  return hash % paletteLength;
}
