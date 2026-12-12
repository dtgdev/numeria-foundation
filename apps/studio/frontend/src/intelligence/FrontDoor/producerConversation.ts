import type { CanonEntity } from "../../api";
import { resolveWorkflow } from "../../workflow";
import type { WorkKind } from "../../workflow";
import { resolveProductionTruth } from "../ProductionTruth";
import type { HumanMilestone } from "../ProductionTruth";

import type { FrontDoorResult, FrontDoorResultItem, ResolvedIntent } from "./intentResolver";

/**
 * v7.8.0 -- "Producer Conversation". The user's own worked example:
 * typing "Limit character" got a technically-correct answer ("You
 * have 19 characters. 6 are finished. Next up: Variable...") that
 * completely ignored the word "Limit" -- a database query wearing a
 * chat box's clothes. Their ask: "I don't really want a database
 * query. I want a producer," with three concrete shapes -- a single
 * real match narrated with a real milestone checklist and one
 * recommendation, a disambiguation list when a name is ambiguous, and
 * a bare "show me all X" answered with real aggregate counts and a
 * few next questions instead of a raw list dump.
 *
 * This module is the presentation layer only. It never reads Canon
 * itself and never invents a fact: every sentence it produces is
 * built from `intentResolver.ts`'s already-resolved `FrontDoorResult`
 * (name-matching, filtering, and per-entity `WorkflowRecommendation`
 * resolution all still happen there) and `productionTruth.ts`'s
 * already-humanized milestones/stage summaries (v7.7.0's Truth
 * Engine) -- the same two real data layers every other Producer
 * surface on this page already reads from. `composeProducerConversation`
 * returns `null` for every case this release doesn't cover (filtered
 * lists, WHAT_TO_WORK_ON, BLOCKERS, PUBLISH_READINESS, UNRECOGNIZED,
 * zero-item results); `FrontDoor.tsx` falls back to its existing
 * plain-list/message rendering for those, unchanged -- see this
 * release's Declined section in
 * docs/architecture/PRODUCER_CONVERSATION.md for why.
 */

export interface ProducerMatchOption {
  id: string;
  name: string;
  subtitle: string;
  /** Text to feed back through the same intent resolver -- "open
   * <name>" always resolves to exactly this entity via
   * `ENTITY_LOOKUP`'s existing exact/substring name match, so
   * clicking a disambiguation option needs no new parsing logic. */
  chipText: string;
  /** v8.1.0 -- "Entity-First Search". The real entity type this
   * match came from -- `FrontDoorResultItem.entityKind`, unchanged,
   * just carried through. Lets the disambiguation UI group by type
   * ("Characters:" / "Books:") instead of a flat list, per the
   * spec's own "Derivative" worked example. `null` only for a
   * hypothetical future non-entity match; every real call site today
   * (`composeDisambiguation`) only ever produces Character/Book
   * matches. */
  groupLabel: "Character" | "Book" | null;
  /** Canon-Safe Story Workspace (plan rev 4): when present, clicking
   * opens exactly this item's Canon ID instead of re-running a name
   * query (two same-title Books would otherwise re-match each other). */
  openItem?: FrontDoorResultItem | null;
  /** `true` for an ambiguous-ID integrity row: shown, never clickable. */
  disabled?: boolean;
  warnings?: string[];
}

/** v8.1.0 -- groups an ordered match list by `groupLabel` into
 * contiguous runs (Characters, then Books, per
 * `composeDisambiguation`'s own ordering below), pairing each run
 * with a plural header ("Characters"/"Books") or `null` when the
 * match carries no real type. Pure and separate from rendering so
 * `FrontDoor.tsx` never re-derives the grouping itself -- a second,
 * independent grouping pass over the same real matches would risk
 * disagreeing with this one. */
export function groupMatchesByType(
  matches: ProducerMatchOption[],
): { label: string | null; items: ProducerMatchOption[] }[] {
  const groups: { label: string | null; items: ProducerMatchOption[] }[] = [];
  for (const match of matches) {
    const label = match.groupLabel ? `${match.groupLabel}s` : null;
    const last = groups[groups.length - 1];
    if (last && last.label === label) {
      last.items.push(match);
    } else {
      groups.push({ label, items: [match] });
    }
  }
  return groups;
}

export interface ProducerSegment {
  label: string;
  count: number;
  /** A real filter phrase `intentResolver.ts` already parses
   * (`detectFilters`) -- clicking this re-runs the exact same,
   * unmodified filtered-LIST path every other filter chip on this
   * page already uses. */
  chipText: string;
}

export interface ProducerBookRow {
  id: string;
  title: string;
  /** The Truth Engine's own one-sentence stage summary for this
   * book -- never a raw milestone dump. */
  summary: string;
  item: FrontDoorResultItem;
}

export interface ProducerConversation {
  /** Warm paragraph lines, always at least one, rendered stacked. */
  lines: string[];
  /** Real ✓/○ milestone checklist -- present only when the
   * conversation has resolved to exactly one entity. */
  checklist?: HumanMilestone[];
  /** Present when a name search matched more than one entity. */
  matches?: ProducerMatchOption[];
  /** Real aggregate segment counts for a bare Character collection
   * browse. */
  segments?: ProducerSegment[];
  /** Per-book rows (real count is always small in this Canon) for a
   * bare Book collection browse. */
  bookRows?: ProducerBookRow[];
  /** The one action, when the conversation resolved to exactly one
   * entity. */
  primaryAction?: FrontDoorResultItem | null;
  /** A single closing chip back to the full collection -- "Show all
   * characters" / "Show all books". */
  secondaryChip?: string | null;
}

function workKindForEntity(entity: CanonEntity): WorkKind | null {
  if (entity.type === "Character") return "hero";
  if (entity.type === "Book") return "book";
  return null;
}

function stringListField(entity: CanonEntity, key: string): string[] {
  const value = entity.data[key];
  return Array.isArray(value) ? value.filter((v): v is string => typeof v === "string") : [];
}

/** Single-entity focus: a real milestone checklist plus one
 * recommendation, built from the exact same `resolveWorkflow()` +
 * `resolveProductionTruth()` pair the Producer card and Continue
 * Creating already use -- never a second, disagreeing calculation. */
function composeSingleMatch(
  entity: CanonEntity,
  item: FrontDoorResultItem,
  entities: CanonEntity[],
  cameFromDomain: "CHARACTER" | "BOOK" | null,
): ProducerConversation | null {
  const kind = workKindForEntity(entity);
  if (!kind) return null;
  const rec = resolveWorkflow(entity, entities);
  if (!rec) return null;
  const truth = resolveProductionTruth(kind, rec);

  const lines: string[] = [`I found ${entity.name}.`];
  if (entity.type === "Character") {
    const domains = stringListField(entity, "mathematical_domain");
    lines.push(
      domains.length > 0
        ? `${entity.name} represents ${domains.join(", ")}.`
        : `${entity.name} is one of your characters.`,
    );
  } else {
    lines.push(`${item.title} is one of your books.`);
  }
  lines.push("Here's where it stands:");
  lines.push(
    truth.contradiction
      ? truth.contradiction.message
      : rec.complete
        ? `${entity.name} is complete -- nothing left to do here.`
        : `Would you like to continue with ${entity.name} now?`,
  );

  return {
    lines,
    checklist: truth.milestones,
    primaryAction: rec.complete ? null : item,
    secondaryChip:
      cameFromDomain === "CHARACTER"
        ? "Show me all characters"
        : cameFromDomain === "BOOK"
          ? "Show me all books"
          : null,
  };
}

function composeDisambiguation(items: FrontDoorResultItem[]): ProducerConversation {
  // v8.1.0 -- "Entity-First Search". Ordered Characters-then-Books
  // (real matches only ever come from those two real entity types
  // today) so `groupMatchesByType()` produces contiguous, headered
  // runs instead of an interleaved flat list -- the spec's own
  // "Derivative" worked example (a Character and a Book sharing a
  // name) asks for exactly this: "Characters:" / "Books:", not a
  // list a creator has to read subtitle-by-subtitle to sort out.
  const characters = items.filter((item) => item.entityKind === "Character");
  const books = items.filter((item) => item.entityKind === "Book");
  const rest = items.filter((item) => item.entityKind !== "Character" && item.entityKind !== "Book");
  const ordered = [...characters, ...books, ...rest];
  return {
    lines: [
      items.length === 1
        ? "I found 1 match, but it can't be opened: its ID is declared by more than one file."
        : `I found ${items.length} matches. Choose one.`,
    ],
    matches: ordered.map((item) => ({
      id: item.id,
      name: item.title,
      subtitle: item.subtitle,
      chipText: `Open ${item.title}`,
      groupLabel: item.entityKind,
      // Books open by Canon ID (never by title); duplicate-ID rows
      // are never openable. Nothing is preselected.
      openItem: item.entityKind === "Book" && item.selectable !== false ? item : null,
      disabled: item.selectable === false,
      warnings: item.warnings ?? [],
    })),
  };
}

function composeNoNameMatch(
  nameQuery: string,
  domain: "CHARACTER" | "BOOK",
  fallback: ProducerConversation,
): ProducerConversation {
  return {
    ...fallback,
    lines: [
      `I couldn't find anyone named "${nameQuery}" among your ${domain === "CHARACTER" ? "characters" : "books"}.`,
      ...fallback.lines,
    ],
  };
}

/** Bare Character collection browse ("show me all characters" /
 * "characters"): real aggregate counts instead of a 19-row list,
 * built from the exact same real per-character `WorkflowRecommendation`
 * milestones (`resolveHeroWorkflow`'s "Portrait published"/"Voice
 * authored") every other Character surface on this page already
 * reads -- no new classifier, no invented percentage. */
function composeCharacterCollection(
  entities: CanonEntity[],
): ProducerConversation {
  const characters = entities.filter((e) => e.type === "Character");
  const total = characters.length;
  let readyCount = 0;
  let missingArtworkCount = 0;
  let missingVoiceCount = 0;
  for (const character of characters) {
    const rec = resolveWorkflow(character, entities);
    if (!rec) continue;
    if (rec.complete) readyCount += 1;
    const portrait = rec.milestones.find((m) => m.label === "Portrait published")?.done;
    if (portrait === false) missingArtworkCount += 1;
    const voice = rec.milestones.find((m) => m.label === "Voice authored")?.done;
    if (voice === false) missingVoiceCount += 1;
  }
  const inDevelopment = total - readyCount;

  return {
    lines: [
      `You currently have ${total} ${total === 1 ? "character" : "characters"}.`,
      `${readyCount} ${readyCount === 1 ? "is" : "are"} production-ready.`,
      `${inDevelopment} ${inDevelopment === 1 ? "is" : "are"} still in development.`,
      `${missingArtworkCount} ${missingArtworkCount === 1 ? "has" : "have"} no portrait yet.`,
    ],
    segments: [
      { label: "Ready to publish", count: readyCount, chipText: "Characters ready to publish" },
      { label: "Missing artwork", count: missingArtworkCount, chipText: "Characters missing artwork" },
      { label: "Missing voice", count: missingVoiceCount, chipText: "Characters missing voice" },
      { label: "All characters", count: total, chipText: "Show me all characters" },
    ],
  };
}

const BOOK_STAGE_RANK: Record<string, number> = {
  "book.write": 0,
  "book.illustrate": 1,
  "book.learning": 2,
  "book.publish": 3,
  "book.compile": 4,
  "book.read": 5,
};

/** Bare Book collection browse ("show me all books" / "books"): this
 * Canon's real book count is always small, so -- unlike Characters --
 * every book is named, each with the Truth Engine's own one-sentence
 * stage summary (v7.7.0), never a raw milestone list. The book
 * furthest along its real production ladder (`resolveBookWorkflow`'s
 * own `actionId`) is headlined as closest to publication; ties break
 * by id, matching this app's existing deterministic sort order. */
function composeBookCollection(
  items: FrontDoorResultItem[],
  entities: CanonEntity[],
): ProducerConversation {
  const rows: ProducerBookRow[] = [];
  let best: { item: FrontDoorResultItem; rank: number; summary: string } | null = null;

  for (const item of items) {
    const book = entities.find((e) => e.id === item.id);
    if (!book) continue;
    const rec = resolveWorkflow(book, entities);
    if (!rec) continue;
    const truth = resolveProductionTruth("book", rec);
    const rank = rec.complete ? 6 : (BOOK_STAGE_RANK[rec.actionId] ?? -1);
    rows.push({ id: item.id, title: item.title, summary: truth.stageSummary, item });
    if (!best || rank > best.rank) {
      best = { item, rank, summary: truth.stageSummary };
    }
  }

  const lines = [`You have ${items.length} ${items.length === 1 ? "book" : "books"}.`];
  if (best) {
    lines.push(
      best.rank >= 6
        ? `${best.item.title} is already finished.`
        : `${best.item.title} is closest to publication.`,
    );
  }

  return {
    lines,
    bookRows: rows,
    secondaryChip: null,
  };
}

/** The one entry point. Returns `null` for every intent/result shape
 * this release doesn't give a conversational treatment to -- callers
 * fall back to the existing plain rendering for those, unchanged. */
export function composeProducerConversation(
  intent: ResolvedIntent | null,
  result: FrontDoorResult | null,
  entities: CanonEntity[],
): ProducerConversation | null {
  if (!intent || !result || result.kind !== "list") return null;

  if (intent.type === "LIST") {
    const domain = intent.domain;
    const hasFilters = Object.keys(intent.filters).length > 0;

    if (intent.nameQuery) {
      if (result.matchedByName && result.items.length === 1) {
        const entity = entities.find((e) => e.id === result.items[0].id);
        return entity ? composeSingleMatch(entity, result.items[0], entities, domain) : null;
      }
      if (result.matchedByName && result.items.length > 1) {
        return composeDisambiguation(result.items);
      }
      // Fell back to the full domain list -- honest miss, not a dead
      // end (see intentResolver.ts's own `matchedByName` docstring).
      if (!result.matchedByName && !hasFilters) {
        const fallback =
          domain === "CHARACTER"
            ? composeCharacterCollection(entities)
            : composeBookCollection(result.items, entities);
        return composeNoNameMatch(intent.nameQuery, domain, fallback);
      }
      return null;
    }

    // v7.12.0 -- "Gallery Navigation". A bare, unfiltered, unnamed
    // collection query ("characters", "show me all books") no
    // longer reaches this function at all -- `FrontDoor.tsx`'s
    // `runIntent` now intercepts that exact shape and navigates
    // straight to the real gallery destination (Character Studio's
    // "Hall of Heroes" Library grid, or Book Studio) before
    // `resolveIntent`/this module ever run -- see
    // `intentResolver.ts`'s `isBareCollectionQuery`. Only a *filtered*
    // bare-domain browse ("unfinished characters") still reaches
    // here, and it already fell through to `null` before this release
    // too (`composeCharacterCollection`/`composeBookCollection` are
    // kept above only for `composeNoNameMatch`'s real fallback case --
    // a name search that matched nothing).
    return null;
  }

  if (
    (intent.type === "ENTITY_LOOKUP" || intent.type === "CONTINUE") &&
    result.items.length === 1 &&
    result.items[0].selectable === false
  ) {
    // A lone duplicate-ID row: show it as an integrity row, never as a
    // resolved single match (that would mean picking one of the files).
    return composeDisambiguation(result.items);
  }

  if (
    (intent.type === "ENTITY_LOOKUP" || intent.type === "CONTINUE") &&
    result.items.length === 1
  ) {
    const entity = entities.find((e) => e.id === result.items[0].id);
    return entity ? composeSingleMatch(entity, result.items[0], entities, null) : null;
  }

  // v7.11.0 -- "Intent-Based Navigation". A bare name that matched
  // more than one real entity (a genuine Character/Book name
  // collision -- see `intentResolver.ts`'s `findEntitiesByNameAnyType`)
  // gets the PRD's own "one clarification step" treatment, reusing
  // the exact same disambiguation card the v7.8.0 domain-qualified
  // name search already renders -- not a second UI.
  if (
    (intent.type === "ENTITY_LOOKUP" ||
      (intent.type === "CONTINUE" && Boolean(intent.targetName)) ||
      intent.type === "PUBLISH_READINESS") &&
    result.items.length > 1
  ) {
    return composeDisambiguation(result.items);
  }

  return null;
}
