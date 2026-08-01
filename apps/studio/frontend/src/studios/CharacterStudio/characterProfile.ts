import type { CanonEntity, CanonRelationship } from "../../api";

import { NARRATIVE_BEATS } from "../StoryStudio/storyProfile";

/** Pure, side-effect-free helpers computing a Character's "liveness"
 * signals -- completeness, power summary, story/lesson participation,
 * and narrative bonds -- for v0.51.0 ("Living Character Studio").
 *
 * Ground truth from the real Canon (19 real characters as of this
 * writing; one leftover empty `NUM-CHR-000001-derivative/` directory
 * with no `entity.yaml` doesn't load and isn't counted): field usage
 * genuinely varies per character, and that variance is the whole
 * point of a completeness indicator, not a bug to paper over.
 *
 * - Only one character (`Captain Chain Rule`, the oldest demo-era
 *   entry) has a literal `power` string field. Everyone else's power
 *   actually lives in `signature_abilities` (a list) -- 15 of 19
 *   characters have it; the four pre-Character-Canon-epic characters
 *   (Delta, Function, Variable, Constant) have neither.
 * - `personality` is a `{trait: true, ...}` dict for every one of the
 *   17 characters that has it, never a plain array (corrected here --
 *   v0.51.0's own docs briefly claimed otherwise without checking all
 *   17; `readTraitList` below has always handled both shapes anyway,
 *   so no code changed, only this comment).
 * - Character 1 (Detective Derivative) predates the snake_case
 *   convention the rest of the Canon settled on and still carries
 *   `educationalMission`/`mathematicalDomain` alongside (or instead
 *   of) the modern keys -- `readTextMulti` checks known aliases in
 *   order rather than assuming one canonical key.
 * - Every character's inline `relationships: [{character, dynamic}]`
 *   field (the character-to-character narrative bonds authored during
 *   the Character Canon epic) is real, rich content that was, before
 *   this version, rendered nowhere in Studio -- it's the primary
 *   source for "Relationship counts" here, distinct from (and much
 *   richer than) the formal Canon graph edges `neighborData` already
 *   surfaces in the Hero Relationship Galaxy card below.
 */

export function readText(
  entity: CanonEntity,
  key: string,
  fallback: string,
): string {
  const value = entity.data[key];

  return typeof value === "string" && value.trim()
    ? value.trim()
    : fallback;
}

/** Tries each key in order, returning the first non-empty text value
 * found -- for fields with more than one historical key name (e.g.
 * Character 1's legacy camelCase `educationalMission` alongside the
 * modern `educational_mission`). */
export function readTextMulti(
  entity: CanonEntity,
  keys: string[],
  fallback: string,
): string {
  for (const key of keys) {
    const value = readText(entity, key, "");

    if (value) {
      return value;
    }
  }

  return fallback;
}

export function readStringList(
  entity: CanonEntity,
  key: string,
): string[] {
  const value = entity.data[key];

  if (!Array.isArray(value)) {
    return [];
  }

  return value.filter(
    (item): item is string =>
      typeof item === "string" && Boolean(item.trim()),
  );
}

/** Like `readStringList`, but also accepts a `{trait: true, ...}`
 * dict shape (used by at least one real character's `personality`
 * field) -- returns the truthy keys as the trait list instead of
 * silently returning an empty list for a shape it didn't expect. */
export function readTraitList(
  entity: CanonEntity,
  key: string,
): string[] {
  const value = entity.data[key];

  if (Array.isArray(value)) {
    return value.filter(
      (item): item is string =>
        typeof item === "string" && Boolean(item.trim()),
    );
  }

  if (value && typeof value === "object") {
    return Object.entries(value as Record<string, unknown>)
      .filter(([, enabled]) => Boolean(enabled))
      .map(([trait]) => trait);
  }

  return [];
}

export interface CharacterBond {
  characterId: string;
  dynamic: string;
}

/** This character's own inline narrative bonds -- `{character:
 * <id>, dynamic: <text>}` entries authored directly on the Character
 * entity, not a formal graph relationship. Distinct from
 * `neighborData.relationships`, which reflects the much sparser
 * formal `GUIDED_BY`/`FRIEND_OF` graph edges. */
export function getCharacterBonds(
  entity: CanonEntity,
): CharacterBond[] {
  const value = entity.data.relationships;

  if (!Array.isArray(value)) {
    return [];
  }

  return value
    .filter(
      (item): item is { character: string; dynamic?: string } =>
        Boolean(item) &&
        typeof item === "object" &&
        typeof (item as { character?: unknown }).character ===
          "string",
    )
    .map((item) => ({
      characterId: item.character,
      dynamic:
        typeof item.dynamic === "string" && item.dynamic.trim()
          ? item.dynamic.trim()
          : "",
    }));
}

export interface PowerSummary {
  headline: string;
  abilities: string[];
  hasContent: boolean;
  source: "power" | "signature_abilities" | "none";
}

/** `power` (the literal field the original HeroBanner/CharacterStudio
 * were written against) exists on exactly one real character.
 * Everyone else's power is real, just filed under
 * `signature_abilities` instead -- this reads whichever is actually
 * present rather than reporting "undocumented" for the 15 characters
 * whose power genuinely is documented, just not under that key. */
export function computePowerSummary(
  entity: CanonEntity,
): PowerSummary {
  const power = readText(entity, "power", "");
  const abilities = readStringList(entity, "signature_abilities");

  if (power) {
    return {
      headline: power,
      abilities,
      hasContent: true,
      source: "power",
    };
  }

  if (abilities.length > 0) {
    return {
      headline: abilities[0],
      abilities: abilities.slice(1),
      hasContent: true,
      source: "signature_abilities",
    };
  }

  return {
    headline: "No mathematical power has been documented yet.",
    abilities: [],
    hasContent: false,
    source: "none",
  };
}

export interface CompletenessField {
  key: string;
  label: string;
  present: boolean;
}

export interface CompletenessResult {
  fields: CompletenessField[];
  authoredCount: number;
  totalCount: number;
}

/** Eight fields chosen specifically because they're the ones that
 * genuinely vary across the real 19 characters (unlike e.g.
 * `walk_cycle`/`role`, which every character already has -- scoring
 * against those would always read 100% and tell a Studio user
 * nothing). Mirrors `ScenesTab`'s "N/7 production fields authored"
 * completeness pattern (v0.47.0). */
export function computeCompleteness(
  entity: CanonEntity,
): CompletenessResult {
  const checks: { key: string; label: string; present: boolean }[] = [
    {
      key: "summary",
      label: "Summary",
      present: Boolean(readText(entity, "summary", "")),
    },
    {
      key: "personality",
      label: "Personality",
      present: readTraitList(entity, "personality").length > 0,
    },
    {
      key: "power",
      label: "Mathematical Power",
      present: computePowerSummary(entity).hasContent,
    },
    {
      key: "artwork_prompt",
      label: "Visual Identity",
      present: Boolean(readText(entity, "artwork_prompt", "")),
    },
    {
      key: "bonds",
      label: "Character Bonds",
      present: getCharacterBonds(entity).length > 0,
    },
    {
      key: "mission",
      label: "Educational Mission",
      present:
        readStringList(entity, "teaching_objectives").length > 0 ||
        Boolean(
          readTextMulti(
            entity,
            ["educational_mission", "educationalMission"],
            "",
          ),
        ),
    },
    {
      key: "visual_identity",
      label: "Symbol / Visual Design",
      present:
        Boolean(readText(entity, "symbol", "")) ||
        Boolean(readText(entity, "visual_design", "")),
    },
    {
      key: "curriculum",
      label: "Curriculum Mapping",
      present: readStringList(entity, "curriculum_mapping").length > 0,
    },
  ];

  return {
    fields: checks,
    authoredCount: checks.filter((field) => field.present).length,
    totalCount: checks.length,
  };
}

/** Scenes that `FEATURES_CHARACTER` this character -- resolvable
 * entirely from the character's own 1-hop `neighborData`, since
 * `FEATURES_CHARACTER` (Scene -> Character) is a direct edge onto the
 * Character node. No extra fetch needed. */
export function getStoryAppearances(
  characterId: string,
  neighborRelationships: CanonRelationship[],
  neighborEntities: CanonEntity[],
): CanonEntity[] {
  const sceneIds = new Set(
    neighborRelationships
      .filter(
        (relationship) =>
          relationship.type === "FEATURES_CHARACTER" &&
          relationship.target === characterId,
      )
      .map((relationship) => relationship.source),
  );

  return neighborEntities.filter(
    (entity) => entity.type === "Scene" && sceneIds.has(entity.id),
  );
}

const NARRATIVE_BEAT_LABEL_BY_KEY: Record<string, string> = Object.fromEntries(
  NARRATIVE_BEATS.map((beat) => [beat.key, beat.label]),
);

export interface CharacterStoryBeat {
  scene: CanonEntity;
  narrativeBeat: string;
  narrativeBeatLabel: string;
}

/** A real, per-Scene "Story Beat Timeline" for this Character -- the
 * vision doc's "First Appearance / Delta Encounter / Silver Delta /
 * Discovery" mockup, built from data that already exists rather than
 * a new authored concept: each Scene this Character appears in
 * (`getStoryAppearances()`, above) already carries its own authored
 * `narrative_beat` (the same 8-beat vocabulary
 * `StoryStudio/storyProfile.ts`'s `NARRATIVE_BEATS` governs, and
 * `AnimationStudio/animationProfile.ts`'s Director's Assistant reads
 * for the same reason in v1.23.0). Scene ids are zero-padded and
 * assigned in authored order (`NUM-SCN-000001`, `000002`, ...), so
 * sorting by id is a reliable, honest proxy for "the order these
 * beats happen in the story" without inventing a separate sequence
 * field. Scenes with no `narrative_beat` authored yet are dropped
 * rather than shown with a fabricated placeholder label -- the
 * timeline only ever shows real, governed beats. */
export function getCharacterStoryBeats(
  storyAppearances: CanonEntity[],
): CharacterStoryBeat[] {
  return storyAppearances
    .map((scene) => {
      const beat = readText(scene, "narrative_beat", "");
      return beat
        ? {
            scene,
            narrativeBeat: beat,
            narrativeBeatLabel: NARRATIVE_BEAT_LABEL_BY_KEY[beat] ?? beat,
          }
        : null;
    })
    .filter((entry): entry is CharacterStoryBeat => entry !== null)
    .sort((a, b) => a.scene.id.localeCompare(b.scene.id));
}

export interface CharacterArtworkSummary {
  entity: CanonEntity;
  category: string;
  approvalStatus: string;
  portraitSlot: boolean;
  sourcePrompt: string;
  imagePath: string;
}

/** This character's Artwork gallery -- v0.52.0 ("Artwork Pipeline
 * Foundation"). `HAS_ARTWORK` is Character -> Artwork (outgoing), the
 * same 1-hop shape `FEATURES_CHARACTER` has for Story Participation
 * above, just with this character as the *source* instead of the
 * target -- resolvable entirely from the character's own 1-hop
 * `neighborData`, no extra fetch needed. Sorted by id for a stable
 * display order (mirrors the compiler's own `_entity_view` Character
 * branch, which resolves and sorts this same list for
 * `CHARACTER_CARD.md`). */
export function getCharacterArtworks(
  characterId: string,
  neighborRelationships: CanonRelationship[],
  neighborEntities: CanonEntity[],
): CharacterArtworkSummary[] {
  const artworkIds = new Set(
    neighborRelationships
      .filter(
        (relationship) =>
          relationship.type === "HAS_ARTWORK" &&
          relationship.source === characterId,
      )
      .map((relationship) => relationship.target),
  );

  return neighborEntities
    .filter((entity) => entity.type === "Artwork" && artworkIds.has(entity.id))
    .map((entity) => ({
      entity,
      category: readText(entity, "category", ""),
      approvalStatus: readText(entity, "approval_status", "draft"),
      portraitSlot: Boolean(entity.data.portrait_slot),
      sourcePrompt: readText(entity, "source_prompt", ""),
      imagePath: readText(entity, "image_path", ""),
    }))
    .sort((a, b) => a.entity.id.localeCompare(b.entity.id));
}

/** The one Artwork record (if any) that should resolve as this
 * character's live portrait: `portrait_slot: true` AND
 * `approval_status: approved` -- an unapproved or non-portrait-slot
 * record should never override the hero header, even if one exists.
 * `ArtworkValidator` (compiler-side) flags the case this deliberately
 * doesn't handle here -- more than one qualifying record for the same
 * character -- so by the time real content reaches this function,
 * at most one should ever match; if validation was skipped or
 * violated anyway, the first by sorted id wins rather than the UI
 * crashing or picking unpredictably. */
export function resolvePortraitArtwork(
  artworks: CharacterArtworkSummary[],
): CharacterArtworkSummary | null {
  return (
    artworks.find(
      (artwork) => artwork.portraitSlot && artwork.approvalStatus === "approved",
    ) ?? null
  );
}

export interface CharacterVoiceProfile {
  archetype: string;
  ageImpression: string;
  energy: string;
  pace: string;
  warmth: string;
  signatureLine: string;
  pronunciationNotes: string[];
  sampleScript: string;
}

/** This character's `voice:` block -- v0.61.0 ("Character Voice
 * Canon"). Unlike every other profile field on this page, `voice` is
 * a nested object rather than a flat string/list, so it isn't read
 * with `readText`/`readStringList` directly -- this pulls the block
 * out once and normalizes every sub-field the same defensive way
 * those helpers do (missing block, or a block missing individual
 * keys, both degrade to empty strings/lists rather than throwing).
 * Returns `null` when the character has no `voice:` block at all, so
 * call sites can distinguish "no voice identity authored yet" from
 * "authored but some fields are blank". */
export function readVoiceProfile(
  entity: CanonEntity,
): CharacterVoiceProfile | null {
  const raw = entity.data.voice;

  if (!raw || typeof raw !== "object") {
    return null;
  }

  const voice = raw as Record<string, unknown>;

  const text = (key: string): string => {
    const value = voice[key];
    return typeof value === "string" && value.trim() ? value.trim() : "";
  };

  const notes = Array.isArray(voice.pronunciation_notes)
    ? voice.pronunciation_notes.filter(
        (item): item is string =>
          typeof item === "string" && Boolean(item.trim()),
      )
    : [];

  return {
    archetype: text("archetype"),
    ageImpression: text("age_impression"),
    energy: text("energy"),
    pace: text("pace"),
    warmth: text("warmth"),
    signatureLine: text("signature_line"),
    pronunciationNotes: notes,
    sampleScript: text("sample_script"),
  };
}

export interface CharacterVoiceLineSummary {
  entity: CanonEntity;
  approvalStatus: string;
  lineSlot: boolean;
  script: string;
  fallbackText: string;
  audioPath: string;
}

/** This character's VoiceLine records -- v0.61.0 ("Character Voice
 * Canon"), the audio-asset counterpart to `getCharacterArtworks`
 * above, same `HAS_VOICE_LINE` (Character -> VoiceLine, outgoing)
 * 1-hop shape as `HAS_ARTWORK`. Sorted by id for the same stable
 * display order the compiler's `_entity_view` Character branch
 * already resolves for `CHARACTER_CARD.md`'s "Voice Lines" section. */
export function getCharacterVoiceLines(
  characterId: string,
  neighborRelationships: CanonRelationship[],
  neighborEntities: CanonEntity[],
): CharacterVoiceLineSummary[] {
  const voiceLineIds = new Set(
    neighborRelationships
      .filter(
        (relationship) =>
          relationship.type === "HAS_VOICE_LINE" &&
          relationship.source === characterId,
      )
      .map((relationship) => relationship.target),
  );

  return neighborEntities
    .filter(
      (entity) => entity.type === "VoiceLine" && voiceLineIds.has(entity.id),
    )
    .map((entity) => ({
      entity,
      approvalStatus: readText(entity, "approval_status", "draft"),
      lineSlot: Boolean(entity.data.line_slot),
      script: readText(entity, "script", ""),
      fallbackText: readText(entity, "fallback_text", ""),
      audioPath: readText(entity, "audio_path", ""),
    }))
    .sort((a, b) => a.entity.id.localeCompare(b.entity.id));
}

/** The one VoiceLine record (if any) that should resolve as this
 * character's live "Hear {name}" line: `line_slot: true` AND
 * `approval_status: approved` -- mirrors `resolvePortraitArtwork`'s
 * exact reasoning, including the same "first by sorted id wins if
 * validation was skipped" fallback (`VoiceValidator`'s
 * ambiguous-line-slot check is the thing that should prevent more
 * than one match from ever reaching real content). */
export function resolvePrimaryVoiceLine(
  voiceLines: CharacterVoiceLineSummary[],
): CharacterVoiceLineSummary | null {
  return (
    voiceLines.find(
      (line) => line.lineSlot && line.approvalStatus === "approved",
    ) ?? null
  );
}

export interface LessonAppearance {
  lesson: CanonEntity;
  scene: CanonEntity;
}

/** Lessons that reach this character two hops out --
 * `USES_SCENE` (Lesson -> Scene) into a Scene this character already
 * appears in. `FEATURES_CHARACTER` alone (1-hop) can't see this;
 * `usesSceneRelationships` must be fetched separately (there are only
 * 4 in the whole Canon today) and `entitiesById` must include Lessons,
 * which the already-loaded `entities` list does. */
export function getLessonAppearances(
  storyAppearances: CanonEntity[],
  usesSceneRelationships: CanonRelationship[],
  entitiesById: Map<string, CanonEntity>,
): LessonAppearance[] {
  const sceneIds = new Set(
    storyAppearances.map((scene) => scene.id),
  );

  const seen = new Map<string, LessonAppearance>();

  for (const relationship of usesSceneRelationships) {
    if (relationship.type !== "USES_SCENE") {
      continue;
    }

    if (!sceneIds.has(relationship.target)) {
      continue;
    }

    const lesson = entitiesById.get(relationship.source);
    const scene = entitiesById.get(relationship.target);

    if (lesson && scene && !seen.has(lesson.id)) {
      seen.set(lesson.id, { lesson, scene });
    }
  }

  return Array.from(seen.values());
}

/** Eight fields mirroring the Animation Canon card grid in
 * `CharacterStudio.tsx` (Walk Cycle, Signature Entrance,
 * Transformation, Voice Timing, Expressions, Gestures, Visual
 * Effects, Catchphrases) -- v0.53.2's Hero redesign wants an
 * "Animation" stat tile alongside Power/Stories/Lessons/
 * Relationships/Artwork, and this is the real completeness signal
 * for it, the same "N/M authored" pattern `computeCompleteness`
 * already uses for the profile-fields badge. */
export function computeAnimationCompleteness(
  entity: CanonEntity,
): CompletenessResult {
  const checks: CompletenessField[] = [
    {
      key: "walk_cycle",
      label: "Walk Cycle",
      present: Boolean(readText(entity, "walk_cycle", "")),
    },
    {
      key: "signature_entrance",
      label: "Signature Entrance",
      present: Boolean(readText(entity, "signature_entrance", "")),
    },
    {
      key: "transformation",
      label: "Transformation",
      present: Boolean(readText(entity, "transformation", "")),
    },
    {
      key: "voice_timing",
      label: "Voice Timing",
      present: Boolean(readText(entity, "voice_timing", "")),
    },
    {
      key: "expressions",
      label: "Expressions",
      present: readStringList(entity, "expressions").length > 0,
    },
    {
      key: "gestures",
      label: "Gestures",
      present: readStringList(entity, "gestures").length > 0,
    },
    {
      key: "visual_effects",
      label: "Visual Effects",
      present: readStringList(entity, "visual_effects").length > 0,
    },
    {
      key: "catchphrases",
      label: "Catchphrases",
      present: readStringList(entity, "catchphrases").length > 0,
    },
  ];

  return {
    fields: checks,
    authoredCount: checks.filter((field) => field.present).length,
    totalCount: checks.length,
  };
}

const ROMAN_NUMERALS: Record<number, string> = {
  1: "I",
  2: "II",
  3: "III",
  4: "IV",
  5: "V",
  6: "VI",
  7: "VII",
  8: "VIII",
};

export interface PrimaryBook {
  id: string;
  number: number;
  roman: string;
}

/** Which Book this character's story appearances are actually drawn
 * from, for the Hero tag row ("Detective * Living Canon * Book I").
 * Every Scene entity carries an embedded `book: {id: NUM-BOOK-...}`
 * pointer already present in the character's own `storyAppearances`
 * (no extra fetch needed) -- this tallies the most common one and
 * parses the trailing digits off its id for the number, rather than
 * fetching the Book entity itself just to read `book_number`. Real
 * characters can appear in more than one book's scenes; the most
 * frequent one wins. Characters with zero story appearances (most of
 * the Canon today) correctly resolve to `null` -- no book tag rather
 * than a fabricated one. */
export function getPrimaryBook(
  storyAppearances: CanonEntity[],
): PrimaryBook | null {
  const counts = new Map<string, number>();

  for (const scene of storyAppearances) {
    const book = scene.data.book;
    const id =
      book && typeof book === "object"
        ? (book as { id?: unknown }).id
        : undefined;

    if (typeof id === "string" && id) {
      counts.set(id, (counts.get(id) ?? 0) + 1);
    }
  }

  if (counts.size === 0) {
    return null;
  }

  const [topId] = Array.from(counts.entries()).sort(
    (a, b) => b[1] - a[1],
  )[0];

  const match = topId.match(/(\d+)$/);
  const number = match ? Number.parseInt(match[1], 10) : 0;

  return {
    id: topId,
    number,
    roman: ROMAN_NUMERALS[number] ?? String(number),
  };
}
