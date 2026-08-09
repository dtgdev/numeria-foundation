import type { CanonEntity } from "../../api";

/** Pure, side-effect-free helpers for v0.54.0 ("Artwork Studio").
 *
 * Unlike Character Studio's per-character Artwork gallery
 * (`characterProfile.ts`'s `getCharacterArtworks`, which walks the
 * formal `HAS_ARTWORK` graph edge from a single selected Character),
 * this Studio browses every Artwork record in the Canon at once, so
 * it reads the `character: {id: ...}` pointer embedded directly on
 * each Artwork entity instead -- there's no "selected Character" to
 * walk outward from here, and the embedded pointer is exactly the
 * field `HAS_ARTWORK` exists to mirror for graph traversal (see
 * `ArtworkValidator`'s orphan check, v0.52.0). Both are real, valid
 * ways to reach the same data; which one a given screen should use
 * depends on which entity you're already holding.
 *
 * Entirely frontend-only, and entirely derived from the same
 * `entities: CanonEntity[]` StudioContext already loads once for the
 * whole app (`getEntities()`, no filter) -- no new network calls, no
 * new backend endpoint. `GET /api/graph/entities?type=Artwork` exists
 * and would work too, but re-deriving from the already-loaded list
 * avoids a redundant fetch for a Canon this size (302 entities).
 */

export interface ArtworkRecord {
  entity: CanonEntity;
  id: string;
  name: string;
  characterId: string | null;
  characterName: string;
  category: string;
  approvalStatus: string;
  portraitSlot: boolean;
  sourcePrompt: string;
  generationMetadata: Record<string, unknown>;
  supersedesId: string | null;
  imagePath: string;
  notes: string;
}

function readText(entity: CanonEntity, key: string): string {
  const value = entity.data[key];
  return typeof value === "string" && value.trim() ? value.trim() : "";
}

function readPointerId(value: unknown): string | null {
  if (value && typeof value === "object") {
    const id = (value as { id?: unknown }).id;
    return typeof id === "string" && id ? id : null;
  }

  return null;
}

/** Every Artwork entity in the Canon, resolved with its character's
 * display name (falling back to the raw id if the character can't be
 * found -- shouldn't happen against real data, but an Artwork record
 * with a dangling `character` pointer should still render rather
 * than crash the gallery). */
export function resolveArtworkRecords(
  entities: CanonEntity[],
): ArtworkRecord[] {
  const entitiesById = new Map(
    entities.map((entity) => [entity.id, entity]),
  );

  return entities
    .filter((entity) => entity.type === "Artwork")
    .map((entity) => {
      const characterId = readPointerId(entity.data.character);
      const character = characterId
        ? entitiesById.get(characterId)
        : undefined;

      const metadata = entity.data.generation_metadata;

      return {
        entity,
        id: entity.id,
        name: entity.name,
        characterId,
        characterName: character?.name ?? characterId ?? "Unknown Hero",
        category: readText(entity, "category") || "uncategorized",
        approvalStatus: readText(entity, "approval_status") || "draft",
        portraitSlot: Boolean(entity.data.portrait_slot),
        sourcePrompt: readText(entity, "source_prompt"),
        generationMetadata:
          metadata && typeof metadata === "object"
            ? (metadata as Record<string, unknown>)
            : {},
        supersedesId: readPointerId(entity.data.supersedes),
        imagePath: readText(entity, "image_path"),
        notes: readText(entity, "notes"),
      };
    })
    .sort((a, b) => a.id.localeCompare(b.id));
}

/** v5.7.0 -- per-category glyph for the Character Dashboard and
 * "Today's Production" queue (critique item 1: "make the queue tell
 * a story"). Purely decorative -- the same `group.key`/`category`
 * strings `groupArtworkRecords()` already defines, just paired with
 * an icon so a producer scanning the queue sees a production board,
 * not a table. */
export const ARTWORK_CATEGORY_EMOJI: Record<string, string> = {
  portrait: "\u2b50",
  turnaround: "\ud83e\udded",
  expression: "\ud83d\ude0a",
  pose: "\ud83d\udd25",
  palette: "\ud83c\udfa8",
  costume: "\ud83d\udc57",
  prop: "\ud83e\udd16",
};

export interface ArtworkGroup {
  key: string;
  label: string;
  records: ArtworkRecord[];
}

/** The seven gallery buckets: "Portrait" is a cross-cutting virtual
 * group (any record with `portrait_slot: true`, regardless of its
 * real `category`) layered on top of the six real category values
 * the schema actually defines (`turnaround`/`expression`/`pose`/
 * `palette`/`costume`/`prop`) -- a record can appear in both its
 * Portrait group and its category group at once, same as it
 * genuinely is both things in the Canon. Empty groups are omitted
 * rather than shown as a permanent empty shelf. */
export function groupArtworkRecords(
  records: ArtworkRecord[],
): ArtworkGroup[] {
  const groups: ArtworkGroup[] = [
    {
      key: "portrait",
      label: "Portrait",
      records: records.filter((record) => record.portraitSlot),
    },
    {
      key: "turnaround",
      label: "Turnaround",
      records: records.filter(
        (record) => record.category === "turnaround",
      ),
    },
    {
      key: "expression",
      label: "Expression",
      records: records.filter(
        (record) => record.category === "expression",
      ),
    },
    {
      key: "pose",
      label: "Pose",
      records: records.filter((record) => record.category === "pose"),
    },
    {
      key: "palette",
      label: "Palette",
      records: records.filter(
        (record) => record.category === "palette",
      ),
    },
    {
      key: "costume",
      label: "Costume",
      records: records.filter(
        (record) => record.category === "costume",
      ),
    },
    {
      key: "prop",
      label: "Props",
      records: records.filter((record) => record.category === "prop"),
    },
  ];

  return groups.filter((group) => group.records.length > 0);
}

// -------------------------------------------------------- v5.6.0
// "The Art Department". A real, data-derived production-lifecycle
// ladder for each Artwork record -- Concept (no takes yet) ->
// Generated (a take exists, unreviewed) -> Needs Revision (the
// latest take was rejected) -> Published (an ArtworkTake with
// `published: true` exists) -> Live (that published take is also
// this Character's `portrait_slot`, so it's the image actually
// displayed as their current portrait elsewhere in the product --
// Character Studio's Hero Banner, the Library, etc). Every stage is
// read directly off real `ArtworkTake` entities; nothing here is
// estimated or fabricated.

export type ArtworkStage =
  | "missing"
  | "generated"
  | "needs-revision"
  | "published"
  | "live";

export interface ArtworkStageInfo {
  stage: ArtworkStage;
  label: string;
  icon: string;
  detail: string;
}

interface TakeSummary {
  id: string;
  approvalStatus: string;
  published: boolean;
  hasQualityReview: boolean;
}

function resolveTakesFor(
  artworkId: string,
  entities: CanonEntity[],
): TakeSummary[] {
  return entities
    .filter(
      (entity) =>
        entity.type === "ArtworkTake" &&
        readPointerId(entity.data.artwork) === artworkId,
    )
    .map((entity) => {
      const quality = entity.data.quality;
      return {
        id: entity.id,
        approvalStatus: readText(entity, "approval_status") || "draft",
        published: Boolean(entity.data.published),
        hasQualityReview:
          quality !== null &&
          typeof quality === "object" &&
          typeof (quality as Record<string, unknown>).status === "string",
      };
    })
    .sort((a, b) => a.id.localeCompare(b.id));
}

/** The single deterministic stage a producer would point to if asked
 * "what does this record need next" -- ties (e.g. multiple rejected
 * takes) always resolve the same way because the take list is sorted
 * by id first. */
export function resolveArtworkStage(
  record: ArtworkRecord,
  entities: CanonEntity[],
): ArtworkStageInfo {
  const takes = resolveTakesFor(record.id, entities);

  if (takes.length === 0) {
    return {
      stage: "missing",
      label: "Missing",
      icon: "○",
      detail: "No take has been generated yet.",
    };
  }

  const published = takes.find((take) => take.published);
  if (published) {
    if (record.portraitSlot) {
      return {
        stage: "live",
        label: "Live",
        icon: "🔵",
        detail: "This is the Character's current live portrait.",
      };
    }
    return {
      stage: "published",
      label: "Published",
      icon: "🟢",
      detail: "A published take exists in the Canon.",
    };
  }

  const latest = takes[takes.length - 1];
  if (latest.approvalStatus === "rejected") {
    return {
      stage: "needs-revision",
      label: "Needs Revision",
      icon: "🔴",
      detail: "The latest take was rejected -- generate a new one.",
    };
  }

  return {
    stage: "generated",
    label: "Generated",
    icon: "🟡",
    detail:
      latest.approvalStatus === "approved"
        ? "Approved and ready to publish."
        : latest.hasQualityReview
          ? "Reviewed -- awaiting approval."
          : "Awaiting review.",
  };
}

export interface ArtworkQueueItem {
  record: ArtworkRecord;
  stage: ArtworkStageInfo;
  actionVerb: string;
}

/** v5.6.0 -- the Art Department's Production Queue: every Artwork
 * record that still has real work ahead of it (Live and terminal
 * Published records need no action and are left out), ordered
 * Needs Revision -> Missing -> Generated, id ascending within each
 * bucket for deterministic ordering. */
export function resolveArtworkProductionQueue(
  records: ArtworkRecord[],
  entities: CanonEntity[],
): ArtworkQueueItem[] {
  const priority: Record<ArtworkStage, number> = {
    "needs-revision": 0,
    missing: 1,
    generated: 2,
    published: 3,
    live: 4,
  };

  const items: ArtworkQueueItem[] = records.map((record) => {
    const stage = resolveArtworkStage(record, entities);
    const takes = resolveTakesFor(record.id, entities);
    const latest = takes[takes.length - 1];

    let actionVerb = "Generate";
    if (stage.stage === "needs-revision") actionVerb = "Regenerate";
    else if (stage.stage === "generated") {
      actionVerb = latest?.approvalStatus === "approved" ? "Publish" : "Review";
    }

    return { record, stage, actionVerb };
  });

  return items
    .filter((item) => item.stage.stage !== "live" && item.stage.stage !== "published")
    .sort(
      (a, b) =>
        priority[a.stage.stage] - priority[b.stage.stage] ||
        a.record.id.localeCompare(b.record.id),
    );
}

/** v5.6.0 -- the take id the Preview column should actually render:
 * a published take resolves through `mediaUrl("artwork", id)` (the
 * backend's own precedence -- see `media_service._resolve_artwork`),
 * but an unpublished take (Generated/Needs Revision stages) does
 * NOT -- that endpoint only ever serves a published take or the
 * legacy `image_path` fallback, so a freshly generated draft take
 * has to be addressed directly via `mediaUrl("artwork-take", id)`
 * instead. Returns null only for the true `missing` stage. */
export function resolveArtworkPreviewSource(
  record: ArtworkRecord,
  entities: CanonEntity[],
): { kind: "published" | "take"; id: string } | null {
  const takes = resolveTakesFor(record.id, entities);
  if (takes.length === 0) return null;

  const published = takes.find((take) => take.published);
  if (published) return { kind: "published", id: record.id };

  const latest = takes[takes.length - 1];
  return { kind: "take", id: latest.id };
}

export const ARTWORK_LADDER_STEPS = [
  "Creative Brief",
  "Artwork Generated",
  "Quality Review",
  "Approved",
  "Published",
  "Used in Books",
] as const;

/** v5.7.0 -- "Pixar Polish" (critique item 3, verbatim: "the steps
 * don't explain anything... now the ladder teaches the pipeline").
 * One sentence of what each step actually means, surfaced as caption
 * text under the ladder for whichever step is furthest-reached --
 * same underlying index `resolveArtworkLadderStep()` already
 * computed pre-rename, only the labels and this explanatory text are
 * new. "Used in Books" is worded exactly as the critique asked for,
 * but stays honest about what it covers -- see the v5.7.0 doc
 * section's "Declined" note on why this isn't a literal per-Book
 * cross-reference for every artwork category. */
export const ARTWORK_LADDER_STEP_DETAILS: Record<
  (typeof ARTWORK_LADDER_STEPS)[number],
  string
> = {
  "Creative Brief": "Character, Style, and Composition Canon are ready -- nothing has been generated yet.",
  "Artwork Generated": "A take exists and is waiting on review.",
  "Quality Review": "Automated quality checks have run against the latest take.",
  Approved: "An Art Director has approved this take for publishing.",
  Published: "This take is now the record's Canon image.",
  "Used in Books": "Live wherever this Character's portrait appears across the product.",
};

/** v5.6.0 -- the 6-step visual ladder from the critique, mapped onto
 * the same real take data `resolveArtworkStage()` reads (no new
 * fields): Concept (no takes) -> Generated (a take exists) ->
 * Reviewed (its quality evaluation has run) -> Approved
 * (`approval_status: approved`) -> Published (a published take
 * exists) -> Live (that published take is also the Character's
 * `portrait_slot`). Returns the index of the furthest step reached
 * -- a record can't skip a step backward once past it, since each
 * later step's condition implies the earlier ones in practice (a
 * published take was necessarily approved first). */
export function resolveArtworkLadderStep(
  record: ArtworkRecord,
  entities: CanonEntity[],
): number {
  const takes = resolveTakesFor(record.id, entities);
  if (takes.length === 0) return 0;

  const latest = takes[takes.length - 1];
  const published = takes.some((take) => take.published);

  if (published && record.portraitSlot) return 5;
  if (published) return 4;
  if (latest.approvalStatus === "approved") return 3;
  if (latest.hasQualityReview) return 2;
  return 1;
}

// -------------------------------------------------------- v5.7.0
// "Pixar Polish" -- biggest recommendation, verbatim: "Make the
// primary object of the Artwork Studio the Character -- not the
// Artwork record... Artists think: 'I'm working on Vector today.'
// They do not think: 'I'm editing Artwork Record #27.'" These two
// resolvers back the new Character Dashboard (the Studio's new
// default view) and the department-wide metrics strip in its
// header -- both pure derivations of the exact same `ArtworkRecord[]`
// / `resolveArtworkStage()` this file already computes for the
// Queue/Preview/Production workspace; no new data source.

export interface CharacterCategoryStatus {
  key: string;
  label: string;
  complete: boolean;
  total: number;
  stage: ArtworkStage;
}

export interface CharacterArtworkSummary {
  characterId: string;
  characterName: string;
  records: ArtworkRecord[];
  categories: CharacterCategoryStatus[];
  totalRecords: number;
  publishedOrLiveCount: number;
}

const ARTWORK_STAGE_RANK: Record<ArtworkStage, number> = {
  missing: 0,
  "needs-revision": 1,
  generated: 2,
  published: 3,
  live: 4,
};

/** One row per Character with at least one Artwork record, each
 * carrying the same category buckets `groupArtworkRecords()` already
 * defines (Portrait/Turnaround/Expression/Pose/Palette/Costume/
 * Props) -- a category is "complete" once its furthest-advanced
 * record reaches `published` or `live`. Characters with zero Artwork
 * records are omitted rather than shown as an empty shelf, same
 * convention `groupArtworkRecords()` itself already follows. */
export function resolveCharacterArtworkSummaries(
  records: ArtworkRecord[],
  entities: CanonEntity[],
): CharacterArtworkSummary[] {
  const byCharacter = new Map<string, ArtworkRecord[]>();

  for (const record of records) {
    const key = record.characterId ?? record.characterName;
    const bucket = byCharacter.get(key);
    if (bucket) {
      bucket.push(record);
    } else {
      byCharacter.set(key, [record]);
    }
  }

  const summaries: CharacterArtworkSummary[] = [];

  for (const [key, charRecords] of byCharacter) {
    const groups = groupArtworkRecords(charRecords);

    const categories: CharacterCategoryStatus[] = groups.map((group) => {
      const stages = group.records.map((record) =>
        resolveArtworkStage(record, entities),
      );
      const best = stages.reduce((furthest, current) =>
        ARTWORK_STAGE_RANK[current.stage] > ARTWORK_STAGE_RANK[furthest.stage]
          ? current
          : furthest,
      );

      return {
        key: group.key,
        label: group.label,
        complete: best.stage === "published" || best.stage === "live",
        total: group.records.length,
        stage: best.stage,
      };
    });

    const publishedOrLiveCount = charRecords.filter((record) => {
      const stage = resolveArtworkStage(record, entities).stage;
      return stage === "published" || stage === "live";
    }).length;

    summaries.push({
      characterId: charRecords[0].characterId ?? key,
      characterName: charRecords[0].characterName,
      records: charRecords,
      categories,
      totalRecords: charRecords.length,
      publishedOrLiveCount,
    });
  }

  return summaries.sort((a, b) => a.characterName.localeCompare(b.characterName));
}

export interface ArtworkDepartmentMetrics {
  total: number;
  missing: number;
  generated: number;
  needsRevision: number;
  published: number;
  live: number;
  progressPercent: number;
}

/** v5.7.0 -- backs the "ART DEPARTMENT / 27 records / 13 missing /
 * ..." metrics strip (critique item 10). `progressPercent` is
 * (published + live) / total across the *whole* Canon, not a
 * literal day-over-day delta -- there is no per-day time-series data
 * in the Canon to compute a real "today's progress" figure, so this
 * release reports honest overall completion instead of fabricating
 * one; see the v5.7.0 doc section's "Declined" note. */
export function resolveArtworkDepartmentMetrics(
  records: ArtworkRecord[],
  entities: CanonEntity[],
): ArtworkDepartmentMetrics {
  const metrics: ArtworkDepartmentMetrics = {
    total: records.length,
    missing: 0,
    generated: 0,
    needsRevision: 0,
    published: 0,
    live: 0,
    progressPercent: 0,
  };

  for (const record of records) {
    const stage = resolveArtworkStage(record, entities).stage;
    if (stage === "missing") metrics.missing += 1;
    else if (stage === "generated") metrics.generated += 1;
    else if (stage === "needs-revision") metrics.needsRevision += 1;
    else if (stage === "published") metrics.published += 1;
    else if (stage === "live") metrics.live += 1;
  }

  const done = metrics.published + metrics.live;
  metrics.progressPercent =
    metrics.total > 0 ? Math.round((done / metrics.total) * 100) : 0;

  return metrics;
}

export interface VersionChainEntry {
  record: ArtworkRecord;
  isCurrent: boolean;
}

/** The full supersedes chain a record belongs to, oldest first --
 * walking `supersedesId` backward and scanning for any record whose
 * `supersedesId` points at this one forward. `supersedes` is a plain
 * embedded pointer field, not a separate relationship type (only
 * `HAS_ARTWORK` is registered in the ontology), so this is a direct
 * scan over the already-resolved record list rather than a graph
 * query -- fine at this Canon's real size (8 Artwork records today).
 * A record with no supersedes relationship in either direction
 * returns a single-entry chain (itself). */
export function buildVersionChain(
  target: ArtworkRecord,
  allRecords: ArtworkRecord[],
): VersionChainEntry[] {
  const byId = new Map(
    allRecords.map((record) => [record.id, record]),
  );

  const chain: ArtworkRecord[] = [target];

  // Walk backward (older revisions this record supersedes).
  let cursor = target;
  const seenBackward = new Set([target.id]);
  while (cursor.supersedesId && !seenBackward.has(cursor.supersedesId)) {
    const previous = byId.get(cursor.supersedesId);
    if (!previous) {
      break;
    }
    chain.unshift(previous);
    seenBackward.add(previous.id);
    cursor = previous;
  }

  // Walk forward (any newer revision that supersedes this one).
  cursor = target;
  const seenForward = new Set([target.id]);
  // eslint-disable-next-line no-constant-condition
  while (true) {
    const next = allRecords.find(
      (record) => record.supersedesId === cursor.id,
    );
    if (!next || seenForward.has(next.id)) {
      break;
    }
    chain.push(next);
    seenForward.add(next.id);
    cursor = next;
  }

  return chain.map((record) => ({
    record,
    isCurrent: record.id === target.id,
  }));
}
