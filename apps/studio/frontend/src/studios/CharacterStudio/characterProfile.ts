import type { CanonEntity, CanonRelationship } from "../../api";
import type { CharacterDnaDetail } from "../../api/characterDna";

import { NARRATIVE_BEATS } from "../StoryStudio/storyProfile";
import { mediaUrl } from "../../api/media";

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

export interface HeroStory {
  book: CanonEntity;
  primaryBook: PrimaryBook;
  sceneCount: number;
}

/** v3.9.1 -- "Direct Story Forge Entry". Every real Book this
 * character is a `primary_characters` entry of -- the Book's own
 * authored cast list, the same plain embedded id-list field
 * `getBookCharacters()` in `storyProfile.ts` already reads (no formal
 * Character -> Book graph edge exists in the ontology), scanned
 * against the full Canon `entities` list the same way
 * `getCharacterVoiceTakeSummary()` below already does. Paired with
 * how many of this character's own resolved Scene appearances
 * (`storyAppearances`) belong to that Book, via each Scene's embedded
 * `book: {id}` pointer -- the same denormalized field `getPrimaryBook()`
 * above reads, just tallied per-Book instead of collapsed to the
 * single most common one. Sorted by Book number so "Book I" always
 * leads. A hero who isn't a primary character on any Book correctly
 * resolves to `[]` -- true for most of today's real Canon, and the
 * common case the PRD's "no stories yet" state is written for. */
export function getHeroStories(
  character: CanonEntity,
  storyAppearances: CanonEntity[],
  allEntities: CanonEntity[],
): HeroStory[] {
  const stories: HeroStory[] = [];

  for (const entity of allEntities) {
    if (entity.type !== "Book") {
      continue;
    }

    const castIds = readStringList(entity, "primary_characters");

    if (!castIds.includes(character.id)) {
      continue;
    }

    const sceneCount = storyAppearances.filter((scene) => {
      const book = scene.data.book;
      const id =
        book && typeof book === "object"
          ? (book as { id?: unknown }).id
          : undefined;

      return id === entity.id;
    }).length;

    const match = entity.id.match(/(\d+)$/);
    const number = match ? Number.parseInt(match[1], 10) : 0;

    stories.push({
      book: entity,
      primaryBook: {
        id: entity.id,
        number,
        roman: ROMAN_NUMERALS[number] ?? String(number),
      },
      sceneCount,
    });
  }

  return stories.sort((a, b) => a.primaryBook.number - b.primaryBook.number);
}


/** v1.25.0 -- "Hero Intelligence Center". This character's VoiceTake
 * records, tallied from the full Canon entity list (`entities` from
 * `useStudio()`, not the character's 1-hop `neighborData` -- VoiceTake
 * points *up* at its VoiceLine via `voice_line: {id}`, the same
 * "resolve by scanning, no denormalized pointer" convention
 * `StoryReel/storyReelProfile.ts`'s `resolveReels()` already uses for
 * narration takes). Answers the "generated takes / approved / published"
 * counts a VoiceLine's own `approval_status` alone can't: a line can be
 * approved with zero, one, or several takes recorded against it. */
export interface CharacterVoiceTakeSummary {
  generatedCount: number;
  approvedCount: number;
  publishedCount: number;
}

export function getCharacterVoiceTakeSummary(
  voiceLines: CharacterVoiceLineSummary[],
  allEntities: CanonEntity[],
): CharacterVoiceTakeSummary {
  const lineIds = new Set(voiceLines.map((line) => line.entity.id));

  let generatedCount = 0;
  let approvedCount = 0;
  let publishedCount = 0;

  for (const entity of allEntities) {
    if (entity.type !== "VoiceTake") {
      continue;
    }

    const pointer = entity.data.voice_line;
    const lineId =
      pointer && typeof pointer === "object"
        ? (pointer as { id?: unknown }).id
        : undefined;

    if (typeof lineId !== "string" || !lineIds.has(lineId)) {
      continue;
    }

    generatedCount += 1;

    if (readText(entity, "approval_status", "") === "approved") {
      approvedCount += 1;
    }

    if (entity.data.published) {
      publishedCount += 1;
    }
  }

  return { generatedCount, approvedCount, publishedCount };
}

/** v1.25.0 -- "Hero Intelligence Center". The PRD's Character Readiness
 * status vocabulary (section 7.1): richer than the binary
 * `present: boolean` `computeCompleteness()` uses, so a dimension can
 * honestly say "a record exists but isn't the resolved/published one
 * yet" (`in_progress`) instead of collapsing that into either
 * "authored" or "missing". Every status here is derived directly from
 * already-resolved data passed in by the caller -- nothing here fetches
 * or invents anything new. */
export type ReadinessStatus =
  | "authored"
  | "missing"
  | "in_progress"
  | "resolved"
  | "published";

/** v1.26.0 -- "Cinematic Hero Experience". Groups the same 14 real
 * dimensions into the 4 clusters the visual-polish spec asks for
 * (Identity/Visual/Narrative/Media) -- a presentation grouping only,
 * computed here (not duplicated in JSX) so the grouped view and the
 * flat view always agree on what each dimension is. */
export type ReadinessGroup = "identity" | "visual" | "narrative" | "media";

export interface ReadinessDimension {
  key: string;
  label: string;
  status: ReadinessStatus;
  detail: string;
  group: ReadinessGroup;
}

export interface ReadinessNextAction {
  label: string;
  detail: string;
}

export interface ReadinessResult {
  dimensions: ReadinessDimension[];
  authoredCount: number;
  totalCount: number;
  nextAction: ReadinessNextAction | null;
}

export interface ComputeReadinessInput {
  entity: CanonEntity;
  bonds: CharacterBond[];
  storyAppearances: CanonEntity[];
  lessonAppearances: LessonAppearance[];
  artworks: CharacterArtworkSummary[];
  voiceProfile: CharacterVoiceProfile | null;
  voiceLines: CharacterVoiceLineSummary[];
  primaryVoiceLine: CharacterVoiceLineSummary | null;
  animationCompleteness: CompletenessResult;
}

const READY_STATUSES: ReadinessStatus[] = ["authored", "resolved", "published"];

/** v1.25.0 -- "Hero Intelligence Center". 14 dimensions -- every one of
 * them a real, already-resolvable signal this file (or its caller) can
 * already compute; none invented to hit a round number. Combines the 8
 * `computeCompleteness()` profile fields (re-derived here rather than
 * imported as a sub-result, so every dimension shares one status
 * vocabulary) with 6 richer, relationship-derived dimensions
 * (`computeCompleteness`'s binary fields can't express "a portrait
 * exists in draft" -- this can, via `in_progress`). */
export function computeReadiness(
  input: ComputeReadinessInput,
): ReadinessResult {
  const { entity } = input;
  const dimensions: ReadinessDimension[] = [];

  const authoredField = (
    key: string,
    label: string,
    present: boolean,
    authoredDetail: string,
    missingDetail: string,
    group: ReadinessGroup,
  ) => {
    dimensions.push({
      key,
      label,
      status: present ? "authored" : "missing",
      detail: present ? authoredDetail : missingDetail,
      group,
    });
  };

  authoredField(
    "summary",
    "Summary",
    Boolean(readText(entity, "summary", "")),
    "Authored in the Canon.",
    "No summary authored yet.",
    "identity",
  );

  authoredField(
    "personality",
    "Personality",
    readTraitList(entity, "personality").length > 0,
    "Traits authored in the Canon.",
    "No personality traits authored yet.",
    "identity",
  );

  authoredField(
    "power",
    "Mathematical Power",
    computePowerSummary(entity).hasContent,
    "Power or signature abilities authored.",
    "No mathematical power authored yet.",
    "identity",
  );

  authoredField(
    "mission",
    "Educational Mission",
    readStringList(entity, "teaching_objectives").length > 0 ||
      Boolean(readTextMulti(entity, ["educational_mission", "educationalMission"], "")),
    "Educational mission authored.",
    "No educational mission authored yet.",
    "identity",
  );

  authoredField(
    "visual_identity",
    "Visual Identity",
    Boolean(readText(entity, "artwork_prompt", "")),
    "Artwork prompt authored.",
    "No artwork prompt authored yet.",
    "visual",
  );

  authoredField(
    "symbol",
    "Symbol / Visual Design",
    Boolean(readText(entity, "symbol", "")) || Boolean(readText(entity, "visual_design", "")),
    "Symbol or visual design authored.",
    "No symbol or visual design authored yet.",
    "visual",
  );

  authoredField(
    "curriculum",
    "Curriculum Mapping",
    readStringList(entity, "curriculum_mapping").length > 0,
    "Curriculum mapping authored.",
    "No curriculum mapping authored yet.",
    "narrative",
  );

  authoredField(
    "bonds",
    "Character Bonds",
    input.bonds.length > 0,
    `${input.bonds.length} bond${input.bonds.length === 1 ? "" : "s"} authored.`,
    "No character bonds authored yet.",
    "narrative",
  );

  authoredField(
    "voice_identity",
    "Voice Identity",
    input.voiceProfile !== null,
    "Voice block authored.",
    "No voice block authored yet.",
    "media",
  );

  const approvedPortrait = input.artworks.find(
    (artwork) => artwork.portraitSlot && artwork.approvalStatus === "approved",
  );

  dimensions.push({
    key: "portrait",
    label: "Portrait Artwork",
    status: approvedPortrait ? "published" : input.artworks.length > 0 ? "in_progress" : "missing",
    detail: approvedPortrait
      ? "An approved portrait-slot artwork is live."
      : input.artworks.length > 0
        ? `${input.artworks.length} artwork record${input.artworks.length === 1 ? "" : "s"} drafted, none approved as the portrait yet.`
        : "No artwork authored yet.",
    group: "visual"
  });

  // v1.26.0 -- "published" now requires the primary line to actually
  // carry audio (`audioPath`), not just `approved` + `line_slot`: a
  // real character in this Canon (Detective Derivative's own
  // NUM-VOICE-000001) is approved and line-slotted with an empty
  // `audio_path`, which `resolvePrimaryVoiceLine()` still correctly
  // resolves as the primary *line* (a real Canon fact) -- but calling
  // that "published" here would tell the Hero Stage's own readiness
  // chip a real audio sample exists when it doesn't. Mirrors the
  // audioPath check `getCharacterIntelligence()`'s "voice-unpublished"
  // insight already uses.
  const hasPlayableVoiceLine = Boolean(input.primaryVoiceLine?.audioPath);

  dimensions.push({
    key: "voice_line",
    label: "Primary Voice Line",
    status: hasPlayableVoiceLine
      ? "published"
      : input.voiceLines.length > 0
        ? "in_progress"
        : "missing",
    detail: hasPlayableVoiceLine
      ? "An approved, line-slot VoiceLine has playable audio."
      : input.primaryVoiceLine
        ? "An approved, line-slot VoiceLine exists, but it has no generated audio yet."
        : input.voiceLines.length > 0
          ? `${input.voiceLines.length} VoiceLine${input.voiceLines.length === 1 ? "" : "s"} authored, none approved as the primary line yet.`
          : "No VoiceLines authored yet.",
    group: "media"
  });

  dimensions.push({
    key: "story",
    label: "Story Participation",
    status: input.storyAppearances.length > 0 ? "resolved" : "missing",
    detail:
      input.storyAppearances.length > 0
        ? `Appears in ${input.storyAppearances.length} Scene${input.storyAppearances.length === 1 ? "" : "s"}, resolved from FEATURES_CHARACTER.`
        : "Not yet featured in any Scene.",
    group: "narrative"
  });

  dimensions.push({
    key: "lesson",
    label: "Lesson Participation",
    status: input.lessonAppearances.length > 0 ? "resolved" : "missing",
    detail:
      input.lessonAppearances.length > 0
        ? `Reached by ${input.lessonAppearances.length} Lesson${input.lessonAppearances.length === 1 ? "" : "s"}, resolved from USES_SCENE.`
        : "Not yet reached by any Lesson.",
    group: "narrative"
  });

  const animation = input.animationCompleteness;

  dimensions.push({
    key: "animation",
    label: "Animation Canon",
    status:
      animation.authoredCount === 0
        ? "missing"
        : animation.authoredCount === animation.totalCount
          ? "authored"
          : "in_progress",
    detail: `${animation.authoredCount}/${animation.totalCount} animation fields authored.`,
    group: "media"
  });

  const authoredCount = dimensions.filter((dimension) =>
    READY_STATUSES.includes(dimension.status),
  ).length;

  // Next recommended action: the first `missing` dimension, in the
  // order above (roughly "profile before production before
  // performance") -- falling back to the first `in_progress` one, then
  // `null` when every dimension is authored/resolved/published (a
  // genuinely Canon-ready hero, not a fabricated "100% ready" claim).
  const missing = dimensions.find((dimension) => dimension.status === "missing");
  const inProgress = dimensions.find((dimension) => dimension.status === "in_progress");
  const target = missing ?? inProgress ?? null;

  return {
    dimensions,
    authoredCount,
    totalCount: dimensions.length,
    nextAction: target
      ? { label: `Author ${target.label}`, detail: target.detail }
      : null,
  };
}

/** v3.7.0 -- "Hero Signature Portrait System" (Task 7, "Portrait
 * Readiness"). A richer, portrait-specific production lifecycle
 * layered ON TOP of (never replacing) the existing 14-dimension
 * `computeReadiness()` engine -- every stage below is a real
 * derivation of data that engine and `resolvePortraitArtwork()`
 * already surface, not a second, competing readiness score. Stages,
 * in order: `dna_complete` (the Identity-group readiness dimensions
 * are all authored -- the same "who this hero is" facts a Hero
 * Signature Portrait prompt draws from), `portrait_draft` (a
 * `category: signature_portrait` Artwork record exists in any
 * approval state), `portrait_approved` (that record is
 * `portrait_slot: true` + `approval_status: approved` --
 * `resolvePortraitArtwork()`'s own bar), `portrait_published` (an
 * approved record also resolves a real image, i.e. `imagePath` is
 * non-empty -- a published take actually exists, not just an
 * approved slot), then three downstream "Reference Ready" stages
 * read directly off the animation/voice_line/story readiness
 * dimensions, since those are exactly what governance (Task 6) means
 * by "this hero's other production surfaces are ready to reuse the
 * portrait as their reference." */
export type PortraitLifecycleStageKey =
  | "dna_complete"
  | "portrait_draft"
  | "portrait_approved"
  | "portrait_published"
  | "animation_reference_ready"
  | "voice_reference_ready"
  | "story_reference_ready";

export interface PortraitLifecycleStage {
  key: PortraitLifecycleStageKey;
  label: string;
  complete: boolean;
}

export interface PortraitLifecycleResult {
  stages: PortraitLifecycleStage[];
  completedCount: number;
  totalCount: number;
  /** The first incomplete stage's label, or `null` once every stage
   * is complete -- mirrors `ReadinessResult.nextAction`'s own "first
   * gap, not a fabricated 100%" reasoning. */
  currentStageLabel: string | null;
}

export function computePortraitLifecycle(
  readiness: ReadinessResult,
  artworks: CharacterArtworkSummary[],
): PortraitLifecycleResult {
  const identityDimensions = readiness.dimensions.filter(
    (dimension) => dimension.group === "identity",
  );
  const dnaComplete =
    identityDimensions.length > 0 &&
    identityDimensions.every((dimension) => READY_STATUSES.includes(dimension.status));

  const signaturePortraits = artworks.filter(
    (artwork) => artwork.category === "signature_portrait",
  );
  const approvedSignaturePortrait = signaturePortraits.find(
    (artwork) => artwork.portraitSlot && artwork.approvalStatus === "approved",
  );
  const publishedSignaturePortrait = Boolean(
    approvedSignaturePortrait && approvedSignaturePortrait.imagePath,
  );

  const animationDimension = readiness.dimensions.find((dimension) => dimension.key === "animation");
  const voiceLineDimension = readiness.dimensions.find((dimension) => dimension.key === "voice_line");
  const storyDimension = readiness.dimensions.find((dimension) => dimension.key === "story");

  const stages: PortraitLifecycleStage[] = [
    { key: "dna_complete", label: "DNA Complete", complete: dnaComplete },
    {
      key: "portrait_draft",
      label: "Signature Portrait Draft",
      complete: signaturePortraits.length > 0,
    },
    {
      key: "portrait_approved",
      label: "Signature Portrait Approved",
      complete: Boolean(approvedSignaturePortrait),
    },
    {
      key: "portrait_published",
      label: "Signature Portrait Published",
      complete: publishedSignaturePortrait,
    },
    {
      key: "animation_reference_ready",
      label: "Animation Reference Ready",
      complete: animationDimension?.status === "authored",
    },
    {
      key: "voice_reference_ready",
      label: "Voice Reference Ready",
      complete: voiceLineDimension?.status === "published",
    },
    {
      key: "story_reference_ready",
      label: "Story Reference Ready",
      complete: storyDimension?.status === "resolved",
    },
  ];

  const completedCount = stages.filter((stage) => stage.complete).length;
  const currentStage = stages.find((stage) => !stage.complete);

  return {
    stages,
    completedCount,
    totalCount: stages.length,
    currentStageLabel: currentStage ? currentStage.label : null,
  };
}

/** v3.7.1 -- "Hero Signature Portrait Experience" (Tasks 2/3/6). The
 * trimmed slice of a Character's DNA (`getDnaForCharacter()`, already
 * fetched elsewhere in this Studio -- see `CharacterDnaPanel.tsx`)
 * that the Hero Command Deck's portrait actually has a use for: the
 * fields Task 3's "Mathematical Identity Effects" and Task 6's
 * "Portrait Story Hotspots" both name by example (artifact, outfit,
 * symbol, title, background). Every field here is a real
 * `CharacterDnaGovernedFields` value, never invented -- `null` (not
 * an empty object) when no `CharacterDna` record resolves for this
 * Character yet, so callers can tell "no DNA" from "DNA with blank
 * fields" the same way `getDnaForCharacter()` itself already does. */
export interface HeroMathematicalSignature {
  mathematicalSymbol: string;
  symbols: string[];
  mathematicalArtifact: string;
  signatureOutfit: string;
  heroTitle: string;
  galaxy: string;
  constellation: string;
  /** v3.8.0 -- "Living Hero Experience" (Task 8, "Signature
   * Mathematical Effect"). `CharacterDna.fields.identity.
   * mathematical_domain` (e.g. "Calculus", "Algebra", "Geometry") --
   * already resolved by the same DNA fetch this whole interface is
   * built from, just never surfaced before. Drives
   * `signatureEffectFamily()` in HeroBanner.tsx: a real, data-driven
   * per-domain visual variation for the Mathematical Signature Field,
   * not a fabricated per-character effect library. */
  mathematicalDomain: string;
}

export function readHeroMathematicalSignature(
  dna: CharacterDnaDetail | null,
): HeroMathematicalSignature | null {
  if (!dna) {
    return null;
  }

  const { identity, clothing } = dna.fields;

  return {
    mathematicalSymbol: identity.mathematical_symbol || "",
    symbols: clothing.symbols || [],
    mathematicalArtifact: clothing.mathematical_artifact || "",
    signatureOutfit: clothing.signature_outfit || "",
    heroTitle: identity.hero_title || "",
    galaxy: identity.galaxy || "",
    constellation: identity.constellation || "",
    mathematicalDomain: identity.mathematical_domain || "",
  };
}

/** v3.8.0 -- "Living Hero Experience" (Task 8, "Signature Mathematical
 * Effect"). The PRD asks for "every hero receives a unique visual
 * identity" with worked examples per *mathematical domain* (Calculus,
 * Algebra/Geometry, Fractions, ...) -- not per individual character.
 * This Foundation has no per-hero bespoke effect-art pipeline (19
 * hand-authored libraries would be a much larger, un-asked-for
 * content epic, declined in v3.7.1 for the same reason), but it does
 * have real, governed `CharacterDna.fields.identity.
 * mathematical_domain` data. This maps that real field to one of a
 * small set of honest visual "families" -- real domain grouping, not
 * per-character fabrication -- that `HeroBanner.tsx` uses to vary the
 * Mathematical Signature Field's motion and color treatment. Two
 * heroes who share a domain (Detective Derivative and Lady Limit are
 * both Calculus) *should* share a family: that's the domain's real
 * relatedness, not a missed opportunity for more bespoke art. */
export type SignatureEffectFamily =
  | "calculus"
  | "algebra"
  | "geometry"
  | "trigonometry"
  | "statistics-probability"
  | "linear-algebra"
  | "arithmetic-fractions"
  | "default";

const SIGNATURE_EFFECT_FAMILY_BY_KEYWORD: Array<[string, SignatureEffectFamily]> = [
  // v3.8.1 -- "Living Hero Browser Validation & Polish". Browser
  // testing all 7 representative heroes surfaced a real matching gap:
  // 3 of the 7 real `mathematical_domain` strings on file
  // ("Multivariable Calculus", "Function", "Mathematical Exploration")
  // either collided into the wrong family or fell through to
  // "default" alongside unrelated heroes, undercutting "every hero
  // feels distinct". "multivariable" must be checked before the
  // plain "calculus" keyword below (its own domain string contains
  // "calculus" as a substring) -- routed to linear-algebra since
  // multivariable calculus is fundamentally about gradients and
  // vector fields, the same domain "vector"/"matrix" already map to.
  // "function" is real, common curriculum vocabulary (not a
  // one-character special case) routed to algebra, where function
  // notation is foundationally taught.
  ["multivariable", "linear-algebra"],
  ["calculus", "calculus"],
  ["differential", "calculus"],
  ["function", "algebra"],
  ["algebra", "algebra"],
  ["geometry", "geometry"],
  ["trigonometry", "trigonometry"],
  ["statistics", "statistics-probability"],
  ["probability", "statistics-probability"],
  ["linear algebra", "linear-algebra"],
  ["vector", "linear-algebra"],
  ["fraction", "arithmetic-fractions"],
  ["decimal", "arithmetic-fractions"],
  ["arithmetic", "arithmetic-fractions"],
];

export function signatureEffectFamily(mathematicalDomain: string): SignatureEffectFamily {
  const normalized = mathematicalDomain.trim().toLowerCase();
  if (!normalized) {
    return "default";
  }

  const match = SIGNATURE_EFFECT_FAMILY_BY_KEYWORD.find(([keyword]) =>
    normalized.includes(keyword),
  );

  return match ? match[1] : "default";
}

/** v3.7.1 -- "Hero Signature Portrait Experience" (Task 7, "Portrait
 * Story Timeline"). The PRD names 8 stages by example (Character DNA,
 * Signature Portrait, Voice, First Story, First Lesson, First
 * Animation, Book Debut, Legendary Status) -- every one of them a
 * real fact this Studio already resolves elsewhere, reused here
 * rather than recomputed: the first three reuse
 * `computePortraitLifecycle()`'s own stage completions above (so the
 * two views never disagree about what "DNA Complete" or "Signature
 * Portrait Published" means), and the last four are the same
 * `storyCount`/`lessonCount`/`animationAuthoredCount`/`primaryBook`
 * values `HeroBanner`'s stat tiles already display. "Legendary
 * Status" is not a fabricated 9th data point -- it's true exactly
 * when every real stage before it is, the honest capstone rather
 * than an invented achievement flag. */
export type HeroTimelineStageKey =
  | "dna"
  | "signature_portrait"
  | "voice"
  | "first_story"
  | "first_lesson"
  | "first_animation"
  | "book_debut"
  | "legendary_status";

export interface HeroTimelineStage {
  key: HeroTimelineStageKey;
  label: string;
  complete: boolean;
}

export interface HeroTimelineResult {
  stages: HeroTimelineStage[];
  completedCount: number;
  totalCount: number;
}

export function computeHeroTimeline(input: {
  portraitLifecycle: PortraitLifecycleResult | null;
  storyCount: number;
  lessonCount: number;
  animationAuthoredCount: number;
  primaryBook: PrimaryBook | null;
}): HeroTimelineResult {
  const { portraitLifecycle, storyCount, lessonCount, animationAuthoredCount, primaryBook } = input;

  const stageComplete = (key: PortraitLifecycleStageKey): boolean =>
    Boolean(portraitLifecycle?.stages.find((stage) => stage.key === key)?.complete);

  // v3.8.0 -- "Living Hero Experience" (Task 6, "Hero Evolution
  // Journey"). Same 8 real stages v3.7.1 already computed -- only the
  // order and the capstone's label change, to match the PRD's own
  // sequence (Book Debut before Animation) and wording ("Legendary
  // Hero" rather than "Legendary Status"). `HeroBanner.tsx` renders
  // `stages.map()` with no hardcoded index, so this reorder is a pure
  // data change with no JSX to update.
  const stages: HeroTimelineStage[] = [
    { key: "dna", label: "Character DNA", complete: stageComplete("dna_complete") },
    {
      key: "signature_portrait",
      label: "Signature Portrait",
      complete: stageComplete("portrait_published"),
    },
    { key: "voice", label: "Voice", complete: stageComplete("voice_reference_ready") },
    { key: "first_story", label: "First Story", complete: storyCount > 0 },
    { key: "first_lesson", label: "First Lesson", complete: lessonCount > 0 },
    { key: "book_debut", label: "Book Debut", complete: Boolean(primaryBook) },
    {
      key: "first_animation",
      label: "Animation",
      complete: animationAuthoredCount > 0,
    },
  ];

  const legendary = stages.every((stage) => stage.complete);
  stages.push({ key: "legendary_status", label: "Legendary Hero", complete: legendary });

  return {
    stages,
    completedCount: stages.filter((stage) => stage.complete).length,
    totalCount: stages.length,
  };
}

/** v3.7.1 -- "Hero Signature Portrait Experience" (Task 9, "Character
 * Gallery"). Real, human-readable labels for the governed
 * `ArtworkCategory` vocabulary (`api/artwork-authoring.ts`), reused
 * by the new Character Gallery so its section headings read as
 * "Full-Body Turnaround" / "Expression Sheet" rather than a raw
 * slug -- the same treatment `ArtworkGenerationPanel.tsx` already
 * gives `signature_portrait` alone in its category `<select>`,
 * extended here to every category. Categories with no governed
 * Artwork counterpart in this Foundation (book cover appearances,
 * story illustrations, behind-the-scenes concept art -- the three
 * Task 9 examples this release declines, see the release doc) simply
 * never appear as a gallery section, since none can ever produce a
 * matching `CharacterArtworkSummary`. */
// v3.8.0 -- "Living Hero Experience" (Task 7, "Hero Gallery"). Relabeled
// to the PRD's own section names -- "Full Body Turnaround", "Expressions",
// "Wardrobe Details", "Artifact Close-up", "Animation Poses" -- since
// these are pure renames of the same real, governed `ArtworkCategory`
// records v3.7.1 already grouped by (no schema change). "Story
// Illustrations", "Book Covers", "Promotional Posters", and "Concept
// Art" -- the PRD's other four named sections -- still have no
// governed Artwork category or character-owned relationship in this
// Foundation's Canon, so (as in v3.7.1) they simply never appear as a
// section rather than being fabricated empty.
export const ARTWORK_CATEGORY_LABELS: Record<string, string> = {
  turnaround: "Full Body Turnaround",
  expression: "Expressions",
  pose: "Animation Poses",
  palette: "Color & Material Study",
  costume: "Wardrobe Details",
  prop: "Artifact Close-up",
  signature_portrait: "Signature Portrait",
};

export function labelForArtworkCategory(category: string): string {
  return (
    ARTWORK_CATEGORY_LABELS[category] ||
    (category.charAt(0).toUpperCase() + category.slice(1))
  );
}

/** v1.26.0 -- "Cinematic Hero Experience". Section 13.2/13.3's
 * category + severity vocabulary, layered onto the same insight
 * shape v1.25.0 shipped -- purely presentational metadata computed
 * here (once, alongside the insight itself) rather than inferred in
 * JSX. Every insight this engine currently produces is a real,
 * non-critical cross-reference gap, never a hard failure -- so all
 * four use "recommendation", the level the PRD itself calls out for
 * "underused relationship" by name; nothing here currently qualifies
 * as "warning" (missing required identity data) or "blocker" (failed
 * media resolution), and this function won't claim one artificially
 * just to use the word. */
export type CharacterInsightCategory =
  | "Relationship Coverage"
  | "Artwork"
  | "Voice"
  | "Learning Coverage";

export type CharacterInsightSeverity =
  | "information"
  | "recommendation"
  | "warning"
  | "blocker";

export interface CharacterIntelligenceInsight {
  id: string;
  category: CharacterInsightCategory;
  severity: CharacterInsightSeverity;
  observation: string;
  reason: string;
  actionLabel: string;
  actionTab: CharacterTabKey;
}

export type CharacterTabKey =
  | "overview"
  /** v4.39.0 -- the governed identity editing surface. */
  | "identity"
  | "dna"
  | "relationships"
  | "stories"
  | "learning"
  | "voice"
  | "artwork"
  | "animation";

export interface ComputeIntelligenceInput {
  entity: CanonEntity;
  bonds: (CharacterBond & { character: CanonEntity })[];
  storyAppearances: CanonEntity[];
  lessonAppearances: LessonAppearance[];
  artworks: CharacterArtworkSummary[];
  voiceLines: CharacterVoiceLineSummary[];
}

/** v1.25.0 -- "Hero Intelligence Center". Section 15's "Character
 * Intelligence" -- a deterministic, rules-based insight engine, never
 * a model call: every insight below is a real cross-reference over
 * data already resolved elsewhere on this page (bonds against Scene
 * `participants`, artwork/voice approval status, curriculum mapping
 * against Lesson participation), and every insight's `reason` names
 * exactly which real fields were compared. Section 15.2's prohibition
 * list (no claims about personality consistency, emotional balance,
 * narrative quality, popularity, or teaching effectiveness) is
 * satisfied by construction -- this function has no access to
 * anything that would let it make those claims, and doesn't call a
 * model. */
export function getCharacterIntelligence(
  input: ComputeIntelligenceInput,
): CharacterIntelligenceInsight[] {
  const insights: CharacterIntelligenceInsight[] = [];

  for (const bond of input.bonds) {
    const sharedScene = input.storyAppearances.some((scene) =>
      readStringList(scene, "participants").includes(bond.characterId),
    );

    if (!sharedScene) {
      insights.push({
        id: `bond-${bond.characterId}`,
        category: "Relationship Coverage",
        severity: "recommendation",
        observation: `${input.entity.name} and ${bond.character.name} have an authored bond, but no Scene currently features both characters.`,
        reason: `Character Bonds records a "${bond.dynamic || "narrative"}" dynamic between them; checked against every Scene's participants list, and no shared appearance was found.`,
        actionLabel: "Open Relationships",
        actionTab: "relationships",
      });
    }
  }

  if (
    input.artworks.length > 0 &&
    !input.artworks.some((artwork) => artwork.approvalStatus === "approved")
  ) {
    insights.push({
      id: "artwork-unpublished",
      category: "Artwork",
      severity: "recommendation",
      observation: `${input.artworks.length} artwork record${input.artworks.length === 1 ? "" : "s"} exist for ${input.entity.name}, but none are approved yet.`,
      reason: "Every artwork record's own approval_status is still draft.",
      actionLabel: "Open Artwork",
      actionTab: "artwork",
    });
  }

  if (
    input.voiceLines.length > 0 &&
    !input.voiceLines.some((line) => Boolean(line.audioPath))
  ) {
    insights.push({
      id: "voice-unpublished",
      category: "Voice",
      severity: "recommendation",
      observation: `${input.voiceLines.length} VoiceLine${input.voiceLines.length === 1 ? "" : "s"} authored for ${input.entity.name}, but none has generated audio yet.`,
      reason: "Every authored VoiceLine's own audio_path is still empty.",
      actionLabel: "Open Voice",
      actionTab: "voice",
    });
  }

  const curriculum = readStringList(input.entity, "curriculum_mapping");

  if (curriculum.length > 0 && input.lessonAppearances.length === 0) {
    insights.push({
      id: "curriculum-unused",
      category: "Learning Coverage",
      severity: "recommendation",
      observation: `Curriculum mapping is authored for ${input.entity.name}, but no linked Lesson currently uses this character.`,
      reason: `${curriculum.length} curriculum reference${curriculum.length === 1 ? "" : "s"} authored, cross-checked against every Lesson reaching this character through USES_SCENE -- none found.`,
      actionLabel: "Open Learning",
      actionTab: "learning",
    });
  }

  return insights;
}


/** v1.27.0 -- "Character Library Premium Experience". Reads a plain
 * downward entity pointer (e.g. an Artwork or VoiceLine's own
 * `character: {id: ...}` field) the same defensive way the rest of
 * this file reads every other Canon field -- missing block, or a
 * block missing `id`, both degrade to `null` rather than throwing. */
function readPointerId(entity: CanonEntity, key: string): string | null {
  const pointer = entity.data[key];
  const id =
    pointer && typeof pointer === "object"
      ? (pointer as { id?: unknown }).id
      : undefined;

  return typeof id === "string" && id ? id : null;
}

export interface LibraryEntityIndex {
  artworksByCharacterId: Map<string, CharacterArtworkSummary[]>;
  voiceLinesByCharacterId: Map<string, CharacterVoiceLineSummary[]>;
  scenesByCharacterId: Map<string, CanonEntity[]>;
  publishedTakeArtworkIds: Set<string>;
}

/** v1.27.0 -- "Character Library Premium Experience". The Library
 * grid needs real Readiness, Book association, and portrait status
 * for every card at once, not just the selected character -- but
 * `neighborData` (the per-character 1-hop relationship fetch every
 * other per-character resolver above depends on) is only ever loaded
 * for the *selected* character, and re-fetching it 19+ times to
 * render a grid was exactly what v1.26.0 declined per-card status
 * over (see CINEMATIC_HERO_EXPERIENCE.md).
 *
 * The way out: three of the four relationships the grid actually
 * needs are never a formal graph edge in the first place -- they're
 * a plain pointer already sitting on the target entity's own data,
 * discoverable by scanning the full Canon `entities` list `useStudio()`
 * already loads once for the whole app (the same "resolve by
 * scanning, no denormalized pointer needed" convention
 * `getCharacterVoiceTakeSummary()` above already established for
 * VoiceTake -> VoiceLine):
 *
 * - Artwork carries `character: {id}` directly (confirmed against
 *   every real Artwork record in this Canon).
 * - VoiceLine carries `character: {id}` directly, same shape.
 * - Scene carries a plain `participants: [characterId, ...]` array
 *   (not a relationship edge at all) -- even simpler than the other
 *   two, no pointer-object unwrap needed.
 *
 * This builds all three lookups in one O(entities) pass, so the
 * whole Library grid (19 characters today; built to stay a single
 * pass regardless of roster size, per the "scalability" objective)
 * costs one scan, not one fetch per card. `bonds` and
 * `animationCompleteness` need no index at all -- both already read
 * straight off the character's own entity (`getCharacterBonds`,
 * `computeAnimationCompleteness`), same as they do for the selected
 * character today. */
export function buildLibraryEntityIndex(
  entities: CanonEntity[],
): LibraryEntityIndex {
  const artworksByCharacterId = new Map<string, CharacterArtworkSummary[]>();
  const voiceLinesByCharacterId = new Map<
    string,
    CharacterVoiceLineSummary[]
  >();
  const scenesByCharacterId = new Map<string, CanonEntity[]>();
  const publishedTakeArtworkIds = new Set<string>();

  for (const entity of entities) {
    if (entity.type === "Artwork") {
      const characterId = readPointerId(entity, "character");

      if (characterId) {
        const list = artworksByCharacterId.get(characterId) ?? [];
        list.push({
          entity,
          category: readText(entity, "category", ""),
          approvalStatus: readText(entity, "approval_status", "draft"),
          portraitSlot: Boolean(entity.data.portrait_slot),
          sourcePrompt: readText(entity, "source_prompt", ""),
          imagePath: readText(entity, "image_path", ""),
        });
        artworksByCharacterId.set(characterId, list);
      }
    } else if (entity.type === "VoiceLine") {
      const characterId = readPointerId(entity, "character");

      if (characterId) {
        const list = voiceLinesByCharacterId.get(characterId) ?? [];
        list.push({
          entity,
          approvalStatus: readText(entity, "approval_status", "draft"),
          lineSlot: Boolean(entity.data.line_slot),
          script: readText(entity, "script", ""),
          fallbackText: readText(entity, "fallback_text", ""),
          audioPath: readText(entity, "audio_path", ""),
        });
        voiceLinesByCharacterId.set(characterId, list);
      }
    } else if (entity.type === "Scene") {
      const participants = Array.isArray(entity.data.participants)
        ? entity.data.participants
        : [];

      for (const participantId of participants) {
        if (typeof participantId !== "string" || !participantId) {
          continue;
        }

        const list = scenesByCharacterId.get(participantId) ?? [];
        list.push(entity);
        scenesByCharacterId.set(participantId, list);
      }
    } else if (entity.type === "ArtworkTake" && entity.data.published) {
      const artworkId = readPointerId(entity, "artwork");

      if (artworkId) {
        publishedTakeArtworkIds.add(artworkId);
      }
    }
  }

  for (const list of artworksByCharacterId.values()) {
    list.sort((a, b) => a.entity.id.localeCompare(b.entity.id));
  }

  for (const list of voiceLinesByCharacterId.values()) {
    list.sort((a, b) => a.entity.id.localeCompare(b.entity.id));
  }

  for (const list of scenesByCharacterId.values()) {
    list.sort((a, b) => a.id.localeCompare(b.id));
  }

  return {
    artworksByCharacterId,
    voiceLinesByCharacterId,
    scenesByCharacterId,
    publishedTakeArtworkIds,
  };
}

export type LibraryPortraitStatus =
  | "published"
  | "approved_pending_render"
  | "in_progress"
  | "missing";

export interface LibraryPortrait {
  status: LibraryPortraitStatus;
  imageUrl: string | null;
  artworkId: string | null;
}

/** v1.27.0 -- "Character Library Premium Experience". Whether this
 * character's Library card can show a real portrait image today --
 * a distinct, stricter question than `resolvePortraitArtwork()`'s
 * "which Artwork record is the designated portrait," because a real
 * gap exists in this Canon between the two: 18 of 19 characters have
 * an `approval_status: approved` + `portrait_slot: true` Artwork
 * record, but the backend's `_resolve_artwork()` (media_service.py)
 * only serves real pixels for a record with either a linked
 * `published: true` ArtworkTake or a non-empty `image_path` -- and as
 * of this release, only 2 of those 18 records (Delta, Captain
 * Integral) have either. The other 16 are real, honest governance
 * approvals with no rendered art behind them yet -- `mediaUrl()`
 * would 404 for them today, so this never returns "published" unless
 * a real, on-disk-backed take actually exists (`publishedTakeArtworkIds`,
 * built from a real scan of ArtworkTake records, never fabricated).
 * `approved_pending_render` is the honest distinct state for exactly
 * this gap -- "the record says yes, the pixels don't exist yet" --
 * so the card can say something true instead of quietly reusing the
 * generic crystal placeholder for both "nothing started" and
 * "approved, waiting on generation." */
export function resolveLibraryPortrait(
  artworks: CharacterArtworkSummary[],
  publishedTakeArtworkIds: Set<string>,
): LibraryPortrait {
  const portraitArtwork = resolvePortraitArtwork(artworks);

  if (portraitArtwork) {
    if (publishedTakeArtworkIds.has(portraitArtwork.entity.id)) {
      return {
        status: "published",
        imageUrl: mediaUrl("artwork", portraitArtwork.entity.id),
        artworkId: portraitArtwork.entity.id,
      };
    }

    return {
      status: "approved_pending_render",
      imageUrl: null,
      artworkId: portraitArtwork.entity.id,
    };
  }

  return {
    status: artworks.length > 0 ? "in_progress" : "missing",
    imageUrl: null,
    artworkId: null,
  };
}

export interface LibraryCardProfile {
  readiness: ReadinessResult;
  portrait: LibraryPortrait;
  primaryBook: PrimaryBook | null;
  storyCount: number;
}

/** v1.27.0 -- "Character Library Premium Experience". The single
 * per-card assembly point: real 14-dimension Readiness, real
 * portrait status, real Book association, and a real story count,
 * for one character, using only `LibraryEntityIndex` lookups (O(1)
 * each) plus the same pure entity-field reads the selected-character
 * path already uses for `bonds`/`voiceProfile`/`animationCompleteness`
 * -- no `neighborData`, no per-card fetch. Called once per visible
 * roster row inside a `useMemo`, so re-renders don't re-scan. */
export function buildLibraryCardProfile(
  character: CanonEntity,
  index: LibraryEntityIndex,
  usesSceneRelationships: CanonRelationship[],
  entitiesById: Map<string, CanonEntity>,
): LibraryCardProfile {
  const bonds = getCharacterBonds(character)
    .map((bond) => ({
      ...bond,
      character: entitiesById.get(bond.characterId) ?? null,
    }))
    .filter(
      (bond): bond is typeof bond & { character: CanonEntity } =>
        bond.character !== null,
    );

  const storyAppearances = index.scenesByCharacterId.get(character.id) ?? [];
  const lessonAppearances = getLessonAppearances(
    storyAppearances,
    usesSceneRelationships,
    entitiesById,
  );
  const artworks = index.artworksByCharacterId.get(character.id) ?? [];
  const voiceProfile = readVoiceProfile(character);
  const voiceLines = index.voiceLinesByCharacterId.get(character.id) ?? [];
  const primaryVoiceLine = resolvePrimaryVoiceLine(voiceLines);
  const animationCompleteness = computeAnimationCompleteness(character);

  const readiness = computeReadiness({
    entity: character,
    bonds,
    storyAppearances,
    lessonAppearances,
    artworks,
    voiceProfile,
    voiceLines,
    primaryVoiceLine,
    animationCompleteness,
  });

  const portrait = resolveLibraryPortrait(
    artworks,
    index.publishedTakeArtworkIds,
  );

  return {
    readiness,
    portrait,
    primaryBook: getPrimaryBook(storyAppearances),
    storyCount: storyAppearances.length,
  };
}

// ---------------------------------------------------------------
// v4.33.0 -- "Character Presence & Living Universe". The Presence
// Resolver: every greeting, phrase, motto and belief is authored
// governed Canon (Character.presence, alongside the existing voice
// block) -- resolved here once, reused by every surface, never
// generated, never invented.
// ---------------------------------------------------------------

export interface CharacterPresence {
  greeting: string;
  signaturePhrase: string;
  motto: string;
  coreBelief: string;
}

export function resolveCharacterPresence(
  entity: CanonEntity,
): CharacterPresence | null {
  const raw = entity.data.presence;
  if (!raw || typeof raw !== "object") return null;
  const block = raw as Record<string, unknown>;
  const str = (key: string) =>
    typeof block[key] === "string" ? (block[key] as string).trim() : "";
  const presence = {
    greeting: str("greeting"),
    signaturePhrase: str("signature_phrase"),
    motto: str("motto"),
    coreBelief: str("core_belief"),
  };
  return presence.greeting ||
    presence.signaturePhrase ||
    presence.motto ||
    presence.coreBelief
    ? presence
    : null;
}
