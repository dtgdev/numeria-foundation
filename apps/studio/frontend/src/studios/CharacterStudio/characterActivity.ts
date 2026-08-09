import type { CanonEntity } from "../../api";

/**
 * v7.0.0 -- "Numeria Navigates You". A Character's real, honest
 * "last worked on" signal -- the PRD's "Persistent Memory" ask
 * ("Yesterday you completed Vector's expressions. Today we'll record
 * Vector's voice.") taken only as far as real data actually supports.
 *
 * No session log exists anywhere in this Canon recording *when a
 * creator sat down and worked* -- only per-take generation
 * timestamps already carried by every ArtworkTake/VoiceTake record
 * (`generation.requested_at`, real production metadata, not
 * invented). This resolver finds the single most recent
 * *approved-or-published* take across all of a Character's
 * Artwork/Voice records and reports it as "{step}, {relative time}"
 * -- true relative time computed from a real timestamp against the
 * caller-supplied `now`, never a fabricated "Yesterday" unless the
 * arithmetic actually lands on one day. If nothing has ever been
 * approved or published for this Character, this resolves to `null`
 * -- an honest "nothing to report yet" rather than a guess.
 *
 * Scans the already-loaded global `entities` list -- the same
 * "entities-only, no new fetch" discipline `characterProductionLadder.ts`
 * (v6.0.0) and `resolveCharacterArtworkSummaries()` (v5.7.0) already
 * follow. `Artwork.data.character` / `VoiceLine.data.character` are
 * direct pointers to the owning Character (no relationship-table join
 * needed); `ArtworkTake.data.artwork` / `VoiceTake.data.voice_line`
 * are direct pointers back up to their parent record -- both
 * confirmed against real Canon `entity.yaml` files before writing
 * this resolver, not assumed from the TypeScript models (which don't
 * declare a `generation.requested_at` field at all; the compiled
 * `CanonEntity.data` bag carries it as real, authored provenance
 * outside the narrower Studio-editable schema).
 */

export interface CharacterLastActivity {
  stepLabel: string;
  timestamp: Date;
  relativeLabel: string;
}

function pointerId(value: unknown): string | null {
  if (value && typeof value === "object") {
    const id = (value as { id?: unknown }).id;
    return typeof id === "string" && id ? id : null;
  }
  return null;
}

function readNested(entity: CanonEntity, path: string[]): unknown {
  let node: unknown = entity.data;
  for (const key of path) {
    if (!node || typeof node !== "object") return undefined;
    node = (node as Record<string, unknown>)[key];
  }
  return node;
}

function readText(entity: CanonEntity, path: string[]): string {
  const value = readNested(entity, path);
  return typeof value === "string" ? value : "";
}

const ARTWORK_CATEGORY_STEP_LABEL: Record<string, string> = {
  portrait: "Portrait",
  turnaround: "Turnaround",
  expression: "Expressions",
};

function pluralize(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"} ago`;
}

/** Real elapsed time between two real `Date`s, rendered the way a
 * person would say it out loud -- never the literal word "Yesterday"
 * unless the gap is genuinely one calendar day. */
export function relativeTimeLabel(from: Date, now: Date): string {
  const diffMs = now.getTime() - from.getTime();
  const diffDays = Math.floor(diffMs / 86_400_000);

  if (diffDays <= 0) return "earlier today";
  if (diffDays === 1) return "yesterday";
  if (diffDays < 7) return pluralize(diffDays, "day");
  if (diffDays < 30) return pluralize(Math.floor(diffDays / 7), "week");
  if (diffDays < 365) return pluralize(Math.floor(diffDays / 30), "month");
  return pluralize(Math.floor(diffDays / 365), "year");
}

export function resolveCharacterLastActivity(
  characterId: string,
  entities: CanonEntity[],
  now: Date = new Date(),
): CharacterLastActivity | null {
  const artworkIdToCategory = new Map<string, string>();
  const voiceLineIds = new Set<string>();

  for (const entity of entities) {
    if (
      entity.type === "Artwork" &&
      pointerId(entity.data.character) === characterId
    ) {
      artworkIdToCategory.set(entity.id, readText(entity, ["category"]));
    } else if (
      entity.type === "VoiceLine" &&
      pointerId(entity.data.character) === characterId
    ) {
      voiceLineIds.add(entity.id);
    }
  }

  let best: { stepLabel: string; timestamp: Date } | null = null;

  for (const entity of entities) {
    let stepLabel: string | null = null;

    if (entity.type === "ArtworkTake") {
      const artworkId = pointerId(entity.data.artwork);
      const category = artworkId ? artworkIdToCategory.get(artworkId) : undefined;
      if (!category) continue;
      stepLabel = ARTWORK_CATEGORY_STEP_LABEL[category] ?? null;
    } else if (entity.type === "VoiceTake") {
      const voiceLineId = pointerId(entity.data.voice_line);
      if (!voiceLineId || !voiceLineIds.has(voiceLineId)) continue;
      stepLabel = "Voice";
    } else {
      continue;
    }

    if (!stepLabel) continue;

    const approvalStatus = readText(entity, ["approval_status"]);
    const published = readNested(entity, ["published"]) === true;
    if (approvalStatus !== "approved" && !published) continue;

    const requestedAt = readText(entity, ["generation", "requested_at"]);
    if (!requestedAt) continue;
    const timestamp = new Date(requestedAt);
    if (Number.isNaN(timestamp.getTime())) continue;

    if (!best || timestamp.getTime() > best.timestamp.getTime()) {
      best = { stepLabel, timestamp };
    }
  }

  if (!best) return null;

  return {
    stepLabel: best.stepLabel,
    timestamp: best.timestamp,
    relativeLabel: relativeTimeLabel(best.timestamp, now),
  };
}
