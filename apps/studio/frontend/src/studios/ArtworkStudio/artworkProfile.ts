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
