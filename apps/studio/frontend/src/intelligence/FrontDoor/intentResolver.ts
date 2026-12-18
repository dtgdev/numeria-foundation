import type { CanonEntity } from "../../api";
import { resolveDraftInventory } from "../../workflow";
import type { WorkInProgress } from "../../workflow";
import { resolveHeroWorkflow, resolveBookWorkflow, bookCandidates, bookCandidatesForIds } from "../../workflow";
import type { AmbiguousIdEntry, BookChoice } from "../../workflow";
import type { StudioSection } from "../../app/StudioRegistry";

/**
 * v7.3.0 -- "Intelligent Studio Front Door". This is the Producer's
 * intent resolver for the front door's one input box -- the PRD's
 * own architectural mandate, taken literally: "The Producer may use
 * AI to understand language. Actual entity retrieval must come from
 * real domain services / Canon" and "Prefer deterministic intent
 * execution where possible."
 *
 * This release's honest scope: EVERY intent this module supports is
 * resolved with zero AI calls -- plain keyword/pattern matching over
 * a bounded, enumerable vocabulary (PRD's own "initial supported
 * discovery intents" list), then real computation over the same
 * already-loaded Canon graph (`entities: CanonEntity[]`) every other
 * Studio already reads from. No new fetch, no fabricated entity, no
 * invented percentage -- filters are answered by calling straight
 * into the same deterministic resolvers Hero Forge/Book Studio/My
 * Drafts already ship (`resolveHeroWorkflow`, `resolveBookWorkflow`,
 * `resolveDraftInventory`), so "characters missing artwork" can never
 * disagree with what Hero Forge's own ladder says about that same
 * Character.
 *
 * A real LLM-backed free-form understanding layer (the PRD's own
 * "Producer may use AI to understand language" half of that sentence)
 * is declined for this Core Release -- documented in
 * docs/architecture/INTELLIGENT_STUDIO_FRONT_DOOR.md's Declined
 * section. The existing `/api/ai/*` surface (`ai_assist_service.py`)
 * is a real, single-call-per-request draft-generation service, not
 * an intent classifier, and wiring free-form NL parsing through it
 * this release would be exactly the kind of "propagate raw natural
 * language through every backend subsystem" the PRD itself warns
 * against (§14) without a queryable, testable contract behind it.
 * This resolver *is* that contract -- typed, enumerable, and provable
 * against real Canon data without a network call.
 */

export type DiscoveryDomain = "CHARACTER" | "BOOK";

export interface DiscoveryFilters {
  unfinished?: boolean;
  published?: boolean;
  missingArtwork?: boolean;
  missingVoice?: boolean;
  missingIllustrations?: boolean;
}

export type ResolvedIntent =
  | { type: "LIST"; domain: DiscoveryDomain; filters: DiscoveryFilters; nameQuery?: string; raw: string }
  | { type: "WHAT_TO_WORK_ON"; raw: string }
  | { type: "BLOCKERS"; raw: string }
  | { type: "CONTINUE"; targetName: string | null; raw: string }
  | { type: "ENTITY_LOOKUP"; targetName: string; raw: string }
  /** v7.15.0 -- "Producer Decision Engine". A real question shape
   * ("Who is Lady Limit?", "What's Vector?") is structurally the same
   * entity search as ENTITY_LOOKUP (same `findEntitiesByNameAnyType`
   * resolution -- see `resolveIntent`'s WHO_IS case, which delegates
   * to ENTITY_LOOKUP's own logic rather than duplicating it), but the
   * PRD's own worked example draws a real line on the *outcome*: "Who
   * is Lady Limit? -> Answer from Canon without opening a Studio."
   * Tagging this separately from ENTITY_LOOKUP is what lets the
   * Decision Engine's outcome-selection step (Step 6) tell "Vector"
   * (an implicit resume/continue request -- auto-navigate on a single
   * match, unchanged since v7.11.0) apart from "Who is Vector?" (an
   * explicit question -- always answer in place, never navigate),
   * even though both can resolve to the exact same entity. */
  | { type: "WHO_IS"; targetName: string; raw: string }
  | { type: "PUBLISH_READINESS"; targetName: string | null; raw: string }
  /** v7.11.0 -- "Intent-Based Navigation". A bare department/Studio
   * name ("Artwork", "Animation Studio", "Hero Forge") is pure
   * navigation -- no entity, no filter, no Producer conversation.
   * `section` is always a real, already-registered `StudioSection`
   * id (see `DEPARTMENT_ALIASES` below); this module never invents a
   * destination that isn't in `StudioRegistry.ts`. */
  | { type: "OPEN_DEPARTMENT"; section: StudioSection; raw: string }
  | { type: "UNRECOGNIZED"; raw: string };

const FILTER_PHRASES: Array<[RegExp, keyof DiscoveryFilters]> = [
  [/missing (their |its )?artwork|no artwork|without artwork|no portraits?|missing (a |their )?portraits?|without portraits?/, "missingArtwork"],
  [/missing (their |its )?voice|no voice|without voice|(needs?|needing) (a |their )?voice/, "missingVoice"],
  [/missing illustrations?|no illustrations?|not illustrated|unillustrated/, "missingIllustrations"],
  [/unfinished|in progress|incomplete|not (yet )?(done|finished|complete)/, "unfinished"],
  [/published|finished|complete(d)?|ready/, "published"],
];

function detectFilters(input: string): DiscoveryFilters {
  const filters: DiscoveryFilters = {};
  for (const [pattern, key] of FILTER_PHRASES) {
    if (pattern.test(input)) filters[key] = true;
  }
  // "published" and "unfinished" are mutually exclusive -- the more
  // specific-sounding phrase (containing "unfinished"/"in progress")
  // wins if both somehow matched the same input.
  if (filters.unfinished && filters.published) delete filters.published;
  return filters;
}

function detectDomain(input: string): DiscoveryDomain | null {
  if (/\bbooks?\b|\bstor(y|ies)\b|\bchapters?\b/.test(input)) return "BOOK";
  if (/\bcharacters?\b|\bheroes\b|\bhero\b/.test(input)) return "CHARACTER";
  return null;
}

/** v7.11.0 -- "Intent-Based Navigation", extended v7.13.0 --
 * "Universal Studio Routing". PRD's own worked examples: typing
 * "Artwork", "Animation Studio", or "Hero Forge" alone should open
 * that Studio directly -- "You never navigate Numeria. Numeria
 * navigates you." Every value here is a real `StudioSection` id read
 * straight off `StudioRegistry.ts` (never a fabricated route); every
 * key is a proper-noun phrase for a *specific* Studio, matched only
 * against the *entire* (trimmed, normalized) input -- never a
 * substring -- so it can't misfire inside an unrelated sentence.
 *
 * v7.13.0 folded "story"/"stories" into this table. Story Studio
 * ("Story Forge", the Observatory) and Book Studio (the publishing
 * house) are two distinct, already-registered destinations for what
 * is, at the data-model level, the same `Book` entity -- Book Studio
 * is the compiled/finished view, Story Studio is the in-progress
 * writing workspace. A bare/collection-shaped "story"/"stories"
 * ("stories", "show me all stories", "story gallery") now routes
 * straight to Story Studio via this table, checked *before* LIST/
 * domain detection runs -- while any phrasing that carries a filter
 * or a name ("unfinished stories", "vanishing point story") still
 * falls through untouched to the existing Book-domain LIST path
 * below, since only the pure bare/wrapped-collection shape strips
 * down to exactly "story"/"stories" (see `detectDepartment`).
 *
 * Bare "characters"/"books" remain deliberately absent from this
 * table -- unlike Story vs. Book, there is no second Studio for
 * these to disambiguate against, so they're routed by the separate
 * `isBareCollectionQuery` LIST mechanism (v7.12.0) straight to their
 * own real galleries (Character Studio's Hall of Heroes, Book
 * Studio's shelf) instead of through `OPEN_DEPARTMENT`. Same
 * end-user outcome -- hard navigation, no conversational detour --
 * different mechanism, because those two already had one.
 *
 * Still declined, with reasons (see
 * docs/architecture/INTENT_BASED_NAVIGATION.md's Declined section):
 *   - "Voice" / "Voice Department" -- there is no dedicated Voice
 *     Studio section in the real registry; voice authoring lives
 *     inside Character Studio's own tabs. Mapping "Voice" to any
 *     existing section would point the creator at the wrong
 *     workspace; mapping it to a made-up one would violate this
 *     module's own "never fabricate a target" rule. The user's own
 *     v7.13.0 routing table names this "Voice Studio (when
 *     implemented)" -- i.e. still not built. Declined again.
 *   - "Learning" -- no "Learning" `StudioSection` exists in the real
 *     registry either; the Learning Model is authored today as a
 *     screen *inside* Book Studio, not a standalone destination.
 *     Fabricating a "Learning" section id to satisfy this phrase
 *     would violate the same rule. Declined this release.
 */
const DEPARTMENT_ALIASES: Record<string, StudioSection> = {
  "art department": "artwork",
  "artwork": "artwork",
  "artwork studio": "artwork",
  "illustration department": "artwork",
  "animation": "animation",
  "animations": "animation",
  "animation studio": "animation",
  "animation department": "animation",
  "world forge": "world",
  "world": "world",
  "worlds": "world",
  "canon studio": "canon",
  "canon graph": "relationships",
  "book studio": "books",
  "hero forge": "characters",
  "story forge": "stories",
  "story": "stories",
  "stories": "stories",
  "character appearance": "character-appearance",
  "character appearances": "character-appearance",
  "scene planning": "scene-planning",
  "mission control": "dashboard",
  "production center": "production-center",
  "my drafts": "drafts",
  "in progress": "drafts",
  "workspace": "workspace",
  "explorer": "explorer",
  "story reel": "reel",
  "compiler": "build",
  "diagnostics": "diagnostics",
};

/** v7.13.0 -- a department name is often wrapped in generic verb/
 * collection scaffolding ("show all artwork", "artwork gallery",
 * "browse animation", "show worlds") rather than typed bare.
 * Stripping that scaffolding before the alias lookup lets every
 * phrasing in the routing table resolve to the same real Studio
 * without adding a new alias entry per verb/noun combination. Reuses
 * the *same* `GENERIC_SCAFFOLD_WORDS` list `extractNameQuery` already
 * strips for domain words below -- one shared notion of "generic
 * sentence filler", not two. Exact match is always tried first, so
 * this can never turn an unrelated sentence into a false match -- the
 * full remainder still has to equal a real alias key exactly. */
function detectDepartment(input: string): StudioSection | null {
  const normalized = input.replace(/\s+/g, " ").trim();
  if (DEPARTMENT_ALIASES[normalized]) return DEPARTMENT_ALIASES[normalized];
  const stripped = normalized
    .replace(GENERIC_SCAFFOLD_WORDS, " ")
    .replace(/\s+/g, " ")
    .trim();
  return DEPARTMENT_ALIASES[stripped] ?? null;
}

/** v7.8.0 -- "Producer Conversation". A bare domain query can also
 * carry a name ("Limit character", "vanishing point book") -- the
 * PRD's own worked example ("I typed Limit character... I don't
 * really want a database query. I want a producer."). This strips
 * the matched domain word(s) and generic sentence scaffolding
 * ("show", "me", "all", "the", ...) from the input; whatever's left
 * is a candidate name for `resolveIntent` to search for among real
 * entities of that domain's type. Pure string parsing only -- no
 * entity lookup happens here (that stays in `resolveIntent`, which
 * already owns "real computation over already-loaded Canon data" per
 * this module's own docstring); a bare collection query like "show
 * me all characters" strips down to an empty leftover and correctly
 * yields `null` (no name search attempted). */
const DOMAIN_WORD_PATTERN: Record<DiscoveryDomain, RegExp> = {
  CHARACTER: /\b(characters?|heroes|hero)\b/g,
  BOOK: /\b(books?|stor(?:y|ies)|chapters?)\b/g,
};
// v7.13.0 -- "browse"/"gallery" added so phrasings like "browse
// characters" and "hero gallery" strip down to the same empty
// leftover as "show heroes" (a real bareCollection gallery-nav
// query), instead of misreading "browse"/"gallery" as a candidate
// entity name to search for.
const GENERIC_SCAFFOLD_WORDS =
  /\b(show|me|open|find|take|to|list|all|every|any|the|an?|of|my|browse|gallery)\b/g;

function extractNameQuery(input: string, domain: DiscoveryDomain): string | null {
  const leftover = input
    .replace(DOMAIN_WORD_PATTERN[domain], " ")
    .replace(GENERIC_SCAFFOLD_WORDS, " ")
    .replace(/\s+/g, " ")
    .trim();
  return leftover.length > 0 ? leftover : null;
}

/** A bare filter phrase carries no domain/verb of its own ("only the
 * ones missing artwork") -- true when the input is *just* a filter
 * clause, no "show"/"list"/"open"/"continue" verb attached. This is
 * the contextual follow-up PRD's §17 asks for: refine the previous
 * LIST result instead of resolving a brand new intent from scratch. */
function looksLikeBareFilter(input: string): boolean {
  const hasVerb = /\b(show|list|find|open|continue|publish|what|is |are |can i)\b/.test(input);
  return !hasVerb;
}

function extractQuotedOrTrailingName(input: string, verbPattern: RegExp): string | null {
  const match = input.match(verbPattern);
  if (!match) return null;
  const rest = match[1]?.trim();
  return rest && rest.length > 0 ? rest : null;
}

/**
 * Parses free text into a structured intent. `previous` is the last
 * *resolved* intent (if any) -- used only to support bare
 * filter-phrase refinement ("Only the ones missing artwork" after
 * "Show me all characters"). Every other input is parsed fresh: this
 * is deliberately not a general conversational memory, matching the
 * PRD's own "front-door conversation stays lightweight" instruction
 * (§21).
 */
export function parseIntent(rawInput: string, previous: ResolvedIntent | null): ResolvedIntent {
  const raw = rawInput.trim();
  const input = raw.toLowerCase();

  if (!input) return { type: "UNRECOGNIZED", raw };

  // Contextual refinement: a bare filter phrase following a LIST
  // result narrows that same list rather than starting over.
  if (previous?.type === "LIST" && looksLikeBareFilter(input)) {
    const additional = detectFilters(input);
    if (Object.keys(additional).length > 0) {
      return {
        type: "LIST",
        domain: previous.domain,
        filters: { ...previous.filters, ...additional },
        raw,
      };
    }
  }

  if (
    /what should i work on|what('s| is) next|what do i do next|where did i (stop|leave off)|where('s| was) i|where i (left off|stopped)/.test(
      input,
    )
  ) {
    // v7.15.0 -- "Producer Decision Engine". The PRD's own worked
    // example ("Where did I stop?" -> Resume yesterday's task) named
    // a phrasing this vocabulary never actually covered -- the
    // near-identical "where i left off"/"where i stopped" phrases
    // already existed, but only as a `BARE_CONTINUE_TRAILERS` suffix
    // *after* the word "continue" (see below), never reachable as a
    // bare, verb-less question on its own. Same real outcome
    // (`WHAT_TO_WORK_ON`, unchanged), just recognizing a phrasing
    // real creators actually type.
    return { type: "WHAT_TO_WORK_ON", raw };
  }

  if (/what('s| is) blocking|what('s| is) blocked|blockers?/.test(input)) {
    return { type: "BLOCKERS", raw };
  }

  // v7.11.0 -- a bare department/Studio name, typed with no verb at
  // all ("Artwork", "Hero Forge"), is checked early and against the
  // *whole* input -- see `DEPARTMENT_ALIASES`'s own docstring for why
  // this can't misfire against a filter/publish/continue phrase.
  const bareDepartment = detectDepartment(input);
  if (bareDepartment) {
    return { type: "OPEN_DEPARTMENT", section: bareDepartment, raw };
  }

  const publishTarget =
    extractQuotedOrTrailingName(input, /^can i publish (.+?)\??$/) ??
    extractQuotedOrTrailingName(input, /^is (.+?) ready to publish\??$/) ??
    extractQuotedOrTrailingName(input, /^publish (.+?)$/);
  if (publishTarget !== null || /can i publish|ready to publish/.test(input)) {
    return { type: "PUBLISH_READINESS", targetName: publishTarget, raw };
  }

  const BARE_CONTINUE_TRAILERS =
    /^(yesterday|today|where i (left off|stopped)|from where i (left off|stopped)|what i was doing)$/;
  const rawContinueTarget =
    extractQuotedOrTrailingName(input, /^continue (.+?)$/) ??
    extractQuotedOrTrailingName(input, /^keep working on (.+?)$/) ??
    // v7.11.0 -- PRD's own Production Navigation examples ("Finish
    // Vector", "Resume Detective Derivative") name the same real
    // "continue this entity's next real step" action, just with a
    // different verb -- reuses the exact same CONTINUE resolution,
    // not a new intent type.
    extractQuotedOrTrailingName(input, /^finish (.+?)$/) ??
    extractQuotedOrTrailingName(input, /^resume (.+?)$/);
  // "Continue yesterday" / "Continue where I stopped" name no real
  // entity -- the same bare "Continue" the Producer's own top
  // recommendation already answers, not a lookup that should fail.
  const isBareContinueTrailer =
    rawContinueTarget !== null && BARE_CONTINUE_TRAILERS.test(rawContinueTarget);
  const continueTarget = isBareContinueTrailer ? null : rawContinueTarget;
  // v7.15.0 -- trailing terminal punctuation ("Continue.") used to
  // fall through this exact-match check entirely -- the PRD's own
  // worked example is typed with a period. `[.!]?` is intentionally
  // narrow (not a general punctuation-stripping pass over `input`,
  // which would risk changing every other regex in this file in one
  // sweep) -- it only widens this one bare-word check.
  if (
    continueTarget !== null ||
    isBareContinueTrailer ||
    /^continue[.!]?$/.test(input)
  ) {
    return { type: "CONTINUE", targetName: continueTarget, raw };
  }

  const openTarget =
    extractQuotedOrTrailingName(input, /^open (.+?)$/) ??
    extractQuotedOrTrailingName(input, /^show me (.+?)$/) ??
    extractQuotedOrTrailingName(input, /^find (.+?)$/) ??
    extractQuotedOrTrailingName(input, /^take me to (.+?)$/);
  if (openTarget !== null) {
    // v7.11.0 -- "Take me to Artwork" / "Open Animation Studio" name
    // a department, not an entity -- checked before the ENTITY_LOOKUP
    // fallback below so it doesn't get treated as a (failing) search
    // for an entity literally named "Artwork".
    const openDepartment = detectDepartment(openTarget);
    if (openDepartment) {
      return { type: "OPEN_DEPARTMENT", section: openDepartment, raw };
    }
  }
  if (openTarget !== null && detectDomain(openTarget) === null) {
    // "Show me all characters" has a domain word and belongs to the
    // LIST branch below, not a single-entity lookup -- only treat
    // this as ENTITY_LOOKUP when the remainder doesn't itself read as
    // a domain-wide discovery phrase ("all ...", "every ...").
    if (!/^(all|every|any)\b/.test(openTarget)) {
      return { type: "ENTITY_LOOKUP", targetName: openTarget, raw };
    }
  }

  const domain = detectDomain(input);
  if (domain) {
    const filters = detectFilters(input);
    // Only attempt a name search when no filter phrase already
    // matched -- "unfinished characters" stays a plain filtered
    // browse (unchanged from before), never a (wrong) name guess
    // built from "unfinished".
    const nameQuery =
      Object.keys(filters).length === 0 ? extractNameQuery(input, domain) ?? undefined : undefined;
    return { type: "LIST", domain, filters, nameQuery, raw };
  }

  // Character-only filters (voice/portrait/artwork) carry an implicit
  // domain even without the word "characters" -- "Who still needs a
  // voice?" only ever makes sense as a Character question, since
  // `applyBookFilters` never consumes `missingVoice`/`missingArtwork`.
  const implicitFilters = detectFilters(input);
  if (implicitFilters.missingVoice || implicitFilters.missingArtwork) {
    return { type: "LIST", domain: "CHARACTER", filters: implicitFilters, raw };
  }

  // v7.15.0 -- "Producer Decision Engine". A real question ("Who is
  // Lady Limit?", "What's Vector?") -- checked after every filter/
  // collection-query shape above (so "Who still needs a voice?" stays
  // the filtered LIST it already was, not a mis-parsed WHO_IS with
  // target "still needs a voice") but before the bare-name
  // ENTITY_LOOKUP fallback below, since "who is X" would otherwise
  // fall all the way through to that fallback with the *entire*
  // question ("who is lady limit?") as a doomed-to-fail search term.
  const whoIsMatch = input.match(/^(?:who|what)(?:'s| is| are)\s+(.+?)\??$/);
  if (whoIsMatch && whoIsMatch[1].trim().length > 0) {
    return { type: "WHO_IS", targetName: whoIsMatch[1].trim(), raw };
  }

  // v7.11.0 -- "Intent-Based Navigation". The PRD's flagship case: a
  // bare name with no verb at all ("Vector", "Detective Derivative")
  // should open that entity directly, not require "open Vector"
  // first. Reached only after every more specific pattern above has
  // already failed to match (filters, WHAT_TO_WORK_ON, BLOCKERS,
  // department, publish, continue, "open ..."/"show me ..." prefixes,
  // domain-qualified LIST) -- so this can't shadow a real filter,
  // navigation, or collection-browse phrase. `resolveIntent`'s
  // ENTITY_LOOKUP case gives an honest "nothing named X was found"
  // message for real gibberish, same as before -- this is strictly
  // the "try searching for it" fallback the PRD asks for, never a
  // fabricated match.
  return { type: "ENTITY_LOOKUP", targetName: raw, raw };
}

/** v7.12.0 -- "Gallery Navigation". The user's own worked feedback on
 * v7.8.0's Producer Conversation: "Show me all characters" isn't a
 * request for aggregate statistics ("19 characters, 6 production-
 * ready...") -- it's a request to open a Character Gallery, the same
 * way a bare "Vector" opens Vector instead of describing it. This is
 * the exact test for that shape of query: a real `LIST` intent with
 * no name search and no filter phrase at all -- "characters", "show
 * me all books", "list every character". Anything narrower (a name
 * search, "unfinished characters", "books missing illustrations")
 * keeps the existing v7.8.0 conversational treatment unchanged; only
 * this one bare shape is pure collection navigation. `FrontDoor.tsx`
 * checks this before `resolveIntent` even runs and, for a domain this
 * Canon has a real browsable gallery for, navigates straight there --
 * see docs/architecture/INTENT_BASED_NAVIGATION.md's v7.12.0 addendum
 * for which domains that is (Characters: yes, the real "Hall of
 * Heroes" Library grid; Books: the real Book Studio bookshelf) and
 * which are declined this release (Artwork, Animation -- this
 * resolver has no `DiscoveryDomain` for either; both Studios are
 * Character/Scene-scoped production workspaces today, not a flat
 * browsable entity collection -- building that is real, larger,
 * undone work, not a routing tweak). */
export function isBareCollectionQuery(intent: ResolvedIntent): boolean {
  return (
    intent.type === "LIST" &&
    !intent.nameQuery &&
    Object.keys(intent.filters).length === 0
  );
}

export interface FrontDoorResultItem {
  id: string;
  title: string;
  subtitle: string;
  statusLabel: string;
  detail: string;
  actionLabel: string;
  targetSection: StudioSection;
  targetEntityId: string | null;
  complete: boolean;
  /** v8.1.0 -- "Entity-First Search". The entity type this item was
   * built from, when it's a real named Canon entity (Character or
   * Book). `null` for work-item-derived results (WHAT_TO_WORK_ON /
   * BLOCKERS) that don't name a single entity. Lets callers
   * (`producerDecisionEngine.ts`) route a single-match lookup to the
   * entity's own home Workspace rather than the deep task the
   * recommendation engine points at. */
  entityKind: "Character" | "Book" | null;
  /** Canon-Safe Story Workspace (plan rev 4). `false` for an
   * ambiguous-ID integrity row: shown, never openable. Omitted (true)
   * for every ordinary item. */
  selectable?: boolean;
  /** Canon ID shown next to the title (AC 1). */
  canonId?: string;
  /** Review/integrity warnings ("Possible duplicate — review", ...). */
  warnings?: string[];
  /** Book IDs when this Character's resume is a tie the creator must
   * resolve (`hero.choose-book`). Used for diagnostics only. */
  tieChoiceIds?: string[];
}

export interface FrontDoorResult {
  kind: "list" | "message" | "unrecognized";
  summary: string;
  items: FrontDoorResultItem[];
  /** v7.8.0 -- the name fragment this LIST query searched for, when
   * one was extracted (see `extractNameQuery`). `null` for a plain
   * collection/filtered browse. */
  nameQuery?: string | null;
  /** v7.8.0 -- true when `nameQuery` actually narrowed `items` to
   * real name matches; false when no entity matched and `items`
   * fell back to the full (unfiltered) domain list -- an honest
   * "I didn't find that" signal for the conversational layer, never
   * a silent wrong answer. */
  matchedByName?: boolean;
}

function characterToItem(character: CanonEntity, entities: CanonEntity[]): FrontDoorResultItem {
  const rec = resolveHeroWorkflow(character, entities);
  return {
    id: character.id,
    title: character.name,
    subtitle: typeof character.data.role === "string" ? (character.data.role as string) : "Character",
    statusLabel: rec.complete ? "Active in story" : rec.title,
    detail: rec.reason,
    actionLabel: rec.complete ? "View" : rec.title,
    targetSection: rec.deepLink?.section ?? "characters",
    targetEntityId: rec.deepLink?.entityId ?? character.id,
    complete: Boolean(rec.complete),
    entityKind: "Character",
    ...(rec.actionId === "hero.choose-book"
      ? { tieChoiceIds: (rec.choices ?? []).map((choice) => choice.id) }
      : {}),
  };
}

function bookToItem(book: CanonEntity, entities: CanonEntity[]): FrontDoorResultItem {
  const rec = resolveBookWorkflow(book, entities);
  const title = typeof book.data.title === "string" && book.data.title.trim() ? book.data.title.trim() : book.name;
  return {
    id: book.id,
    title,
    subtitle: `Book · ${book.id}${typeof book.data.status === "string" ? ` · ${book.data.status}` : ""}`,
    canonId: book.id,
    statusLabel: rec.complete ? "Published" : rec.title,
    detail: rec.reason,
    actionLabel: rec.complete ? "View" : rec.title,
    targetSection: rec.deepLink?.section ?? "books",
    targetEntityId: rec.deepLink?.entityId ?? book.id,
    complete: Boolean(rec.complete),
    entityKind: "Book",
  };
}

function hasMilestone(item: ReturnType<typeof resolveHeroWorkflow>, label: string): boolean {
  return item.milestones.find((m) => m.label === label)?.done === true;
}

function applyCharacterFilters(
  character: CanonEntity,
  entities: CanonEntity[],
  filters: DiscoveryFilters,
): boolean {
  const rec = resolveHeroWorkflow(character, entities);
  if (filters.missingArtwork && hasMilestone(rec, "Portrait published")) return false;
  if (filters.missingVoice && hasMilestone(rec, "Voice authored")) return false;
  if (filters.unfinished && rec.complete) return false;
  if (filters.published && !rec.complete) return false;
  return true;
}

function applyBookFilters(book: CanonEntity, entities: CanonEntity[], filters: DiscoveryFilters): boolean {
  const rec = resolveBookWorkflow(book, entities);
  if (filters.missingIllustrations && rec.actionId !== "book.illustrate") return false;
  if (filters.unfinished && rec.complete) return false;
  if (filters.published && !rec.complete) return false;
  return true;
}

function bookChoiceToItem(choice: BookChoice, entities: CanonEntity[]): FrontDoorResultItem {
  return { ...bookToItem(choice.book, entities), warnings: choice.warnings };
}

function ambiguousToItem(entry: AmbiguousIdEntry): FrontDoorResultItem {
  return {
    id: entry.id,
    title: entry.titles.join(" / ") || entry.id,
    subtitle: `Book · ${entry.id} · duplicate ID`,
    statusLabel: entry.warning,
    detail: `Declared by: ${entry.paths.join(", ")}`,
    actionLabel: "Not openable until the duplicate is resolved",
    targetSection: "stories",
    targetEntityId: null,
    complete: false,
    entityKind: "Book",
    selectable: false,
    canonId: entry.id,
    warnings: [entry.warning],
  };
}

/** Canon-Safe Story Workspace (plan rev 4, Phase 4). General search
 * returns Characters *and* Books together -- an exact Character match
 * no longer hides matching Books (spec §2.1, AC 3). Characters keep
 * the exact-match-first rule among themselves; Books come from the
 * book-scoped search (`bookCandidates`): every unique-ID Book whose
 * title or linked character names match, plus duplicate-ID Books as
 * non-selectable integrity rows. Nothing is preselected. */
function searchCharactersAndBooks(
  entities: CanonEntity[],
  name: string,
): { characters: CanonEntity[]; books: BookChoice[]; ambiguous: AmbiguousIdEntry[] } {
  const query = name.trim().toLowerCase();
  if (!query) return { characters: [], books: [], ambiguous: [] };
  const characters = entities.filter((e) => e.type === "Character");
  const exact = characters.filter((e) => e.name.toLowerCase() === query);
  const matchedCharacters =
    exact.length > 0 ? exact : characters.filter((e) => e.name.toLowerCase().includes(query));
  const { selectable, ambiguous } = bookCandidates(name, entities);
  return { characters: matchedCharacters, books: selectable, ambiguous };
}

function searchItems(entities: CanonEntity[], name: string): FrontDoorResultItem[] {
  const { characters, books, ambiguous } = searchCharactersAndBooks(entities, name);
  return [
    ...characters.map((character) => characterToItem(character, entities)),
    ...books.map((choice) => bookChoiceToItem(choice, entities)),
    ...ambiguous.map(ambiguousToItem),
  ];
}

/** Publish readiness is a Production-level (Book-level) gate --
 * `getReleaseReadiness()` takes a Production id, and
 * `FrontDoor.tsx`'s `productionsByBook` map is keyed by Book id, not
 * Character id. "Can I publish Vector?" names a Character, so this
 * resolves to every real Book that Character stars in (`Book.data.
 * primary_characters`, the same pointer `draftInventory.ts`'s own
 * `heroNamesForBook()` already reads) before the caller looks up a
 * Production for it. Falls back to the Character itself (no
 * production-percent enrichment, no fabricated readiness) if this
 * Character doesn't appear as a primary character on any Book --
 * an honest "nothing to check yet" rather than a wrong book. When the
 * Character stars in more than one Book, every one is returned and the
 * creator chooses (never the lowest ID); duplicate-ID Books come back
 * as non-selectable integrity rows. */
function resolvePublishTargets(entity: CanonEntity, entities: CanonEntity[]): FrontDoorResultItem[] {
  if (entity.type !== "Character") return [bookToItem(entity, entities)];
  // Canon-Safe Story Workspace (plan rev 4, Phase 3): every Book this
  // Character is a primary character on -- never the lowest-ID one.
  const featuring = entities.filter((b) => {
    if (b.type !== "Book") return false;
    const ids = Array.isArray(b.data.primary_characters)
      ? (b.data.primary_characters as unknown[]).filter((id): id is string => typeof id === "string")
      : [];
    return ids.includes(entity.id);
  });
  if (featuring.length === 0) return [characterToItem(entity, entities)];
  const scoped = bookCandidatesForIds(new Set(featuring.map((b) => b.id)), entities);
  return [
    ...scoped.selectable.map((choice) => bookChoiceToItem(choice, entities)),
    ...scoped.ambiguous.map(ambiguousToItem),
  ];
}

/** Resolves a structured intent into real, actionable results. Pure
 * and synchronous -- everything here is a function of the
 * already-loaded `entities` graph, the same "no new fetch" contract
 * every resolver in `src/workflow/` already follows. Production-scoped
 * questions this release deliberately routes through the real backend
 * (`getProductionPlan`/`getReleaseReadiness`, both already canonical
 * -- see productionStudio.ts) are handled by the caller (`FrontDoor.tsx`),
 * not here; this module never fabricates a percentage or a blocker. */
export function resolveIntent(intent: ResolvedIntent, entities: CanonEntity[]): FrontDoorResult {
  switch (intent.type) {
    case "LIST": {
      const isCharacter = intent.domain === "CHARACTER";
      const typeName = isCharacter ? "Character" : "Book";
      let candidates = entities.filter((e) => e.type === typeName);
      // v7.8.0 -- "Producer Conversation". A name-bearing domain
      // query ("Limit character") narrows to real name matches
      // before filters/rendering ever run; zero matches is an honest
      // fallback to the full domain list (never a dead end), and the
      // caller (`producerConversation.ts`) reads `matchedByName` to
      // know which happened -- this module itself never fabricates a
      // match.
      let matchedByName = false;
      if (intent.nameQuery) {
        const query = intent.nameQuery.toLowerCase();
        const named = candidates.filter((e) => e.name.toLowerCase().includes(query));
        if (named.length > 0) {
          candidates = named;
          matchedByName = true;
        }
      }
      const items = candidates
        .filter((c) =>
          isCharacter
            ? applyCharacterFilters(c, entities, intent.filters)
            : applyBookFilters(c, entities, intent.filters),
        )
        .sort((a, b) => a.id.localeCompare(b.id))
        .map((c) => (isCharacter ? characterToItem(c, entities) : bookToItem(c, entities)));
      return {
        kind: "list",
        summary: describeListSummary(isCharacter ? "character" : "book", items.length, intent.filters),
        items,
        nameQuery: intent.nameQuery ?? null,
        matchedByName,
      };
    }

    case "WHAT_TO_WORK_ON": {
      const inventory = resolveDraftInventory(entities).filter((i) => !i.complete);
      if (inventory.length === 0) {
        return { kind: "message", summary: "Everything in progress is finished. Nothing needs attention right now.", items: [] };
      }
      const top = inventory[0];
      return {
        kind: "list",
        summary: `${workKindLabel(top)}: ${top.stageLabel}. ${top.reason}`,
        items: [workItemToResultItem(top)],
      };
    }

    case "BLOCKERS": {
      // Frontend-deterministic blockers: the only real, always-true
      // blocking dependency this app's own resolvers document (see
      // characterProductionLadder.ts's own "blockedReason" notes) is
      // Book Illustrations needing a written Scene first, and a
      // Character's Publish step needing a published Portrait first.
      // Anything Production-job-level (a failed generation, a
      // governance gate) is real too, but lives behind the backend
      // Release Ceremony/production-jobs endpoints -- FrontDoor.tsx
      // layers that in separately rather than this module guessing.
      const inventory = resolveDraftInventory(entities).filter((i) => !i.complete);
      if (inventory.length === 0) {
        return { kind: "message", summary: "Nothing is blocked right now.", items: [] };
      }
      return {
        kind: "list",
        summary: `${inventory.length} unfinished ${inventory.length === 1 ? "item needs" : "items need"} attention.`,
        items: inventory.slice(0, 5).map(workItemToResultItem),
      };
    }

    case "CONTINUE": {
      if (intent.targetName) {
        const items = searchItems(entities, intent.targetName);
        if (items.length === 0) {
          return { kind: "message", summary: `Nothing named "${intent.targetName}" was found.`, items: [] };
        }
        if (items.length > 1) {
          // Several real matches: the creator chooses (spec §2.1).
          return { kind: "list", summary: `I found ${items.length} matches for "${intent.targetName}".`, items };
        }
        return { kind: "list", summary: items[0].statusLabel, items };
      }
      const inventory = resolveDraftInventory(entities).filter((i) => !i.complete);
      if (inventory.length === 0) {
        return { kind: "message", summary: "Nothing is in progress right now.", items: [] };
      }
      if (inventory.length === 1) {
        return { kind: "list", summary: workItemToResultItem(inventory[0]).statusLabel, items: [workItemToResultItem(inventory[0])] };
      }
      // Canon-Safe Story Workspace (spec §2.1): several things are in
      // progress -- list them all and let the creator choose, instead
      // of resuming whichever happens to sort first.
      return {
        kind: "list",
        summary: `${inventory.length} things are in progress. Which one should we continue?`,
        items: inventory.map(workItemToResultItem),
      };
    }

    case "WHO_IS": {
      // v7.15.0 -- deliberately delegates to the exact same resolution
      // ENTITY_LOOKUP already uses (below) -- a question and a bare
      // name search the same real entities the same real way; only
      // the *outcome* (answer vs. navigate), decided one layer up by
      // `producerDecisionEngine.ts`, is allowed to differ. Never a
      // second, independent lookup that could disagree with
      // ENTITY_LOOKUP's own.
      return resolveIntent({ type: "ENTITY_LOOKUP", targetName: intent.targetName, raw: intent.raw }, entities);
    }

    case "ENTITY_LOOKUP": {
      // v7.11.0 -- may resolve to zero, one, or several real matches.
      // Canon-Safe Story Workspace (plan rev 4, Phase 4): an exact
      // Character match no longer hides matching Books -- both come
      // back, grouped Characters/Books by the caller, none preselected.
      const items = searchItems(entities, intent.targetName);
      if (items.length === 0) {
        return { kind: "message", summary: `Nothing named "${intent.targetName}" was found.`, items: [] };
      }
      const summary =
        items.length === 1
          ? `${items[0].title} -- ${items[0].statusLabel}`
          : `I found ${items.length} matches for "${intent.targetName}".`;
      return { kind: "list", summary, items };
    }

    case "PUBLISH_READINESS": {
      // Resolved as a plain lookup here; FrontDoor.tsx follows up with
      // the real `getReleaseReadiness()` backend call for the matched
      // Production before rendering a Publish button -- this module
      // never claims something is publishable on its own.
      if (!intent.targetName) {
        return { kind: "message", summary: "Which one? Try “Can I publish Vector?”", items: [] };
      }
      const { characters, books, ambiguous } = searchCharactersAndBooks(entities, intent.targetName);
      const total = characters.length + books.length + ambiguous.length;
      if (total === 0) {
        return { kind: "message", summary: `Nothing named "${intent.targetName}" was found.`, items: [] };
      }
      if (total > 1 || ambiguous.length > 0) {
        // More than one candidate (or a duplicate ID): ask, never pick.
        const items = searchItems(entities, intent.targetName);
        return { kind: "list", summary: `Which one should I check? I found ${items.length} matches for "${intent.targetName}".`, items };
      }
      const matched = characters[0] ?? books[0].book;
      const items = resolvePublishTargets(matched, entities);
      const matchedName = characters[0]?.name ?? books[0].title;
      return {
        kind: "list",
        summary:
          items.length === 1
            ? `Checking ${matchedName}'s publish readiness...`
            : `${matchedName} appears in ${items.length} books. Which one should I check?`,
        items,
      };
    }

    case "UNRECOGNIZED":
    default:
      return {
        kind: "unrecognized",
        summary: "I don't have a way to answer that yet. Try one of the suggestions below.",
        items: [],
      };
  }
}

function workKindLabel(item: WorkInProgress): string {
  const labels: Record<WorkInProgress["kind"], string> = {
    book: "Book",
    hero: "Character",
    artwork: "Artwork",
    voice: "Voice",
  };
  return labels[item.kind];
}

function workItemToResultItem(item: WorkInProgress): FrontDoorResultItem {
  return {
    id: item.entity.id,
    title: item.title,
    subtitle: item.subtitle,
    statusLabel: item.stageLabel,
    detail: item.reason,
    actionLabel: item.stageLabel,
    targetSection: item.deepLink.section,
    targetEntityId: item.deepLink.entityId ?? item.entity.id,
    complete: item.complete,
    // v8.1.0 -- WHAT_TO_WORK_ON / BLOCKERS results are deliberately
    // excluded from the entity-first routing fix in
    // producerDecisionEngine.ts (they surface a task, not a named
    // entity lookup), but the field is still populated honestly from
    // the underlying entity's real type rather than left to rot.
    entityKind: item.entity.type === "Character" || item.entity.type === "Book" ? item.entity.type : null,
  };
}

function describeListSummary(noun: "character" | "book", count: number, filters: DiscoveryFilters): string {
  const filterWords: string[] = [];
  if (filters.missingArtwork) filterWords.push("missing artwork");
  if (filters.missingVoice) filterWords.push("missing voice");
  if (filters.missingIllustrations) filterWords.push("missing illustrations");
  if (filters.unfinished) filterWords.push("unfinished");
  if (filters.published) filterWords.push("published");
  const plural = count === 1 ? noun : `${noun}s`;
  const filterText = filterWords.length > 0 ? ` (${filterWords.join(", ")})` : "";
  return `${count} ${plural}${filterText}.`;
}
