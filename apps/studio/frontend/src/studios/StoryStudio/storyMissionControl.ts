import type { CanonEntity } from "../../api";
import type { BookSceneAppearance } from "./storyProfile";
import { getBookCharacters } from "./storyProfile";
import { friendlyStoryStatus } from "./livingWorkspaceProfile";
import {
  readStringList,
  readText,
  signatureEffectFamily,
} from "../CharacterStudio/characterProfile";
import type { SignatureEffectFamily } from "../CharacterStudio/characterProfile";

/**
 * v4.14.0 -- "Story Mission Control". Pure, side-effect-free helpers
 * behind the new intent-first Stories landing page. Same conventions
 * as every other `*Profile.ts`/`*.ts` helper module in this codebase:
 * defensive parsing, honest empty states, never fabricates data the
 * Canon doesn't actually carry (see the release doc's "Declined, with
 * reasons" for what this deliberately leaves out -- most notably, no
 * "last edited" timestamps, since `CanonEntity` carries no
 * modification time anywhere in this Foundation, a constraint already
 * documented in `livingWorkspaceProfile.ts` since v4.5.0).
 */

/** The single shared shape every Story entry route consumes instead
 * of each reconstructing intent from scattered global state
 * (`selectedId`, `activeBookId`, `activeGalaxyKey`, ...). See PRD
 * Task 9. */
export type StoryEntryIntent =
  | { type: "continue-writing"; bookId: string; sceneId?: string }
  | { type: "new-with-ai"; heroId?: string | null; prompt?: string }
  | { type: "new-blank"; heroId?: string | null }
  | { type: "continue-draft"; draftId: string }
  | { type: "browse-library" };

export interface ContinueWritingCard {
  book: CanonEntity;
  heroName: string;
  /** Honest "where the author left off" line -- the real last-written
   * scene's number + title when scene data has been resolved for
   * this book, or a plain "Ready for its next chapter" when it
   * hasn't (or none exist yet). Never a fabricated timestamp. */
  positionLabel: string;
}

export function resolveContinueWritingCard(
  book: CanonEntity | null,
  entitiesById: Map<string, CanonEntity>,
  scenes: BookSceneAppearance[],
): ContinueWritingCard | null {
  if (!book) return null;

  const heroes = getBookCharacters(book, entitiesById);
  const heroName = heroes[0]?.name ?? "";

  const last = scenes.length > 0 ? scenes[scenes.length - 1] : null;
  const positionLabel = last
    ? `Scene ${last.sceneNumber ?? scenes.length} -- ${last.scene.name}`
    : "Ready for its next chapter";

  return { book, heroName, positionLabel };
}

export interface DraftCard {
  book: CanonEntity;
  heroName: string;
  statusLabel: string;
}

/** Real, Canon-persisted Books whose `status` field is present and
 * isn't `CANON` -- i.e. actually saved, actually still in progress.
 * Deliberately does NOT include in-progress AI Story Architect
 * sessions: nothing persists a blueprint before "Approve & Publish"
 * writes the real Book, so there is no honest data source for a
 * "Blueprint · N scenes" row before that point (see release doc). */
export function resolveDrafts(
  entities: CanonEntity[],
  entitiesById: Map<string, CanonEntity>,
  excludeBookId: string | null,
): DraftCard[] {
  return entities
    .filter((entity) => entity.type === "Book" && entity.id !== excludeBookId)
    .filter((entity) => {
      const status =
        typeof entity.data.status === "string" ? entity.data.status.trim().toUpperCase() : "";
      return status !== "" && status !== "CANON";
    })
    .map((book) => ({
      book,
      heroName: getBookCharacters(book, entitiesById)[0]?.name ?? "",
      statusLabel: friendlyStoryStatus(String(book.data.status ?? "")),
    }));
}

export interface FeaturedHero {
  id: string;
  name: string;
}

/** Every real Character, alphabetically -- same source `Story
 * Architect`'s own `listHeroOptions()` already uses -- capped to a
 * calm handful for the card's chip row; "Choose another hero" (built
 * by the component, not here) reveals the rest. No fabricated
 * "trending"/"featured" ranking: this Foundation's Canon carries no
 * such signal, so alphabetical is the only honest order. */
export function resolveFeaturedHeroes(entities: CanonEntity[], limit = 6): FeaturedHero[] {
  return entities
    .filter((entity) => entity.type === "Character")
    .map((entity) => ({ id: entity.id, name: entity.name }))
    .sort((a, b) => a.name.localeCompare(b.name))
    .slice(0, limit);
}

export interface ParsedStoryIdea {
  heroId: string | null;
  heroName: string | null;
  continueBookId: string | null;
  continueBookName: string | null;
}

const EMPTY_PARSE: ParsedStoryIdea = {
  heroId: null,
  heroName: null,
  continueBookId: null,
  continueBookName: null,
};

/** Deliberately narrow natural-language resolution (PRD Task 4,
 * scoped down -- see release doc). Only ever resolves two things,
 * both by exact, case-insensitive substring match against real Canon
 * names rather than any kind of guess:
 *
 * 1. A Hero -- but only when *exactly one* real Character's name
 *    appears in the text. Zero or multiple matches are left `null`
 *    intentionally ("don't silently guess when multiple valid
 *    choices exist" -- PRD Task 4); the visible Hero chip row on the
 *    same card is the correction UI, not a second confirm dialog.
 * 2. A "continue" target -- only when the word "continue" appears
 *    *and* an existing Book's exact title appears in the text.
 *
 * Concept, audience, and tone are intentionally never extracted here
 * -- there's no reliable, non-AI way to do that without fabricating
 * a match, and Story Architect's own Vision stage already asks for
 * all three explicitly right after this. */
export function parseStoryIdea(idea: string, entities: CanonEntity[]): ParsedStoryIdea {
  const trimmed = idea.trim();
  if (!trimmed) return EMPTY_PARSE;

  const lower = trimmed.toLowerCase();

  const heroMatches = entities.filter(
    (entity) => entity.type === "Character" && lower.includes(entity.name.toLowerCase()),
  );
  const hero = heroMatches.length === 1 ? heroMatches[0] : null;

  let continueBookId: string | null = null;
  let continueBookName: string | null = null;
  if (lower.includes("continue")) {
    const bookMatches = entities.filter(
      (entity) => entity.type === "Book" && lower.includes(entity.name.toLowerCase()),
    );
    if (bookMatches.length === 1) {
      continueBookId = bookMatches[0].id;
      continueBookName = bookMatches[0].name;
    }
  }

  return {
    heroId: hero?.id ?? null,
    heroName: hero?.name ?? null,
    continueBookId,
    continueBookName,
  };
}


// ---------------------------------------------------------------
// v4.14.1 -- "Living Story Mission Control". Transforms the neutral
// v4.14.0 landing page into an inspirational one -- a rotating
// welcome, a Featured Hero of the Day, curated idea prompts, and
// quick Audience/Story Type/Goal refinements that fold into the same
// free-text `brief` Story Architect's Vision stage already accepts
// (confirmed: `StoryBlueprintDraftRequest` has no separate
// audience/goal/genre field to bind to -- see the release doc).
// Same honesty rules as the rest of this module: no fabricated
// hero quotes (real `role`/`summary` Canon text instead), no
// fabricated "last modified" timestamps, and -- newly confirmed for
// this release -- no fabricated "% complete" for Continue Writing
// either: not one real, compiled Scene in this Foundation's Canon
// carries a draft/manuscript-progress field (a persisted Scene only
// ever exists here as an already-published, complete Scene), so
// there is no honest ratio to compute. The Continue Writing card is
// enriched visually (hero portrait) in this release, not numerically.
// ---------------------------------------------------------------

export interface WelcomeGreeting {
  eyebrow: string;
  headline: string;
  subline: string;
}

const TIME_OF_DAY_GREETING: Record<"morning" | "afternoon" | "evening", string> = {
  morning: "Good morning",
  afternoon: "Good afternoon",
  evening: "Good evening",
};

/** A curated, honestly-labeled rotation -- not AI-generated, not
 * per-user personalized beyond the real signed-in display name. One
 * new line per real calendar day (deterministic, so a page refresh
 * mid-session doesn't jitter), cycling through the list. */
const INSPIRATIONAL_SUBLINES: readonly string[] = [
  "What shall we create today?",
  "Every mathematical idea is waiting for its story.",
  "Where shall we begin?",
  "A hero is ready. So is a blank page.",
  "What will Numeria discover next?",
  // v4.25.0 -- more curated variations (still hand-written, still
  // rotated deterministically by date -- never AI-generated).
  "Somewhere in Numeria, a story is about to begin.",
  "The observatory is open.",
  "Every galaxy grows one chapter at a time.",
  "Which hero will you follow today?",
  "The universe remembers every story you finish.",
];

function timeOfDayGreeting(now: Date): string {
  const hour = now.getHours();
  if (hour < 12) return TIME_OF_DAY_GREETING.morning;
  if (hour < 18) return TIME_OF_DAY_GREETING.afternoon;
  return TIME_OF_DAY_GREETING.evening;
}

/** Task 1 -- "Living Welcome". Real time-of-day (the visitor's own
 * clock) + the real signed-in `display_name` (via `useAuth()`,
 * first name only -- "Good evening, Dawit." matches the PRD's own
 * worked example) when signed in, an honest name-less greeting when
 * not. The inspirational subline rotates by real calendar date, not
 * randomly on every render (a refresh mid-session should show the
 * same line it just showed). */
export function resolveWelcomeGreeting(
  displayName: string | null,
  now: Date = new Date(),
): WelcomeGreeting {
  const dayIndex = Math.floor(now.getTime() / 86400000);
  const subline =
    INSPIRATIONAL_SUBLINES[dayIndex % INSPIRATIONAL_SUBLINES.length];
  const firstName = displayName?.trim().split(/\s+/)[0] || null;
  const headline = firstName
    ? `${timeOfDayGreeting(now)}, ${firstName}.`
    : `${timeOfDayGreeting(now)}.`;

  return { eyebrow: "STORIES", headline, subline };
}

export interface FeaturedHeroOfTheDay {
  id: string;
  name: string;
}

/** Task 2 -- "Featured Hero of the Day". A real Character,
 * deterministically chosen by real calendar date (not random, not
 * "trending" -- this Canon carries no popularity signal), so the
 * spotlight actually rotates day to day instead of always landing on
 * the same hero.
 *
 * v4.14.3 -- earlier versions preferred the hero behind whatever Book
 * the author was already resuming, as an honest "recent activity"
 * signal. Real usage showed that backfires visually: when a
 * `resumeBook` exists, Continue Writing already shows that exact
 * hero a few inches below, so featuring them a second time reads as
 * a bug ("why does this screen only know one hero?") rather than
 * personalization. The date-rotated pick now explicitly excludes
 * that hero when one exists, so Featured Hero and Continue Writing
 * always show two different heroes when both are present. */
export function resolveFeaturedHeroOfTheDay(
  entities: CanonEntity[],
  resumeBook: CanonEntity | null,
  entitiesById: Map<string, CanonEntity>,
  now: Date = new Date(),
): FeaturedHeroOfTheDay | null {
  const continueHeroId = resumeBook
    ? getBookCharacters(resumeBook, entitiesById)[0]?.id ?? null
    : null;

  const allHeroes = entities
    .filter((entity) => entity.type === "Character")
    .map((entity) => ({ id: entity.id, name: entity.name }))
    .sort((a, b) => a.id.localeCompare(b.id));

  if (allHeroes.length === 0) {
    return null;
  }

  // Only exclude the Continue Writing hero when there's a real
  // alternative -- a Foundation with exactly one Character should
  // still feature them rather than show an empty spotlight.
  const candidates =
    continueHeroId && allHeroes.length > 1
      ? allHeroes.filter((hero) => hero.id !== continueHeroId)
      : allHeroes;

  const dayIndex = Math.floor(now.getTime() / 86400000);
  return candidates[dayIndex % candidates.length];
}

/** Task 6 -- "Story Goals." Real, fixed vocabulary from the PRD --
 * no AI-suggested or per-hero-customized list, so every author sees
 * the same honest set every time. */
export const STORY_GOAL_OPTIONS: readonly string[] = [
  "Curiosity",
  "Courage",
  "Persistence",
  "Mathematical Thinking",
  "Problem Solving",
  "Creativity",
];

/** Task 7 -- "Audience First." Deliberately only the age/grade bands
 * this Foundation's own math-storytelling Canon already serves --
 * the PRD's enterprise tiers ("Corporate Training") are declined
 * (see the release doc's "Declined, with reasons"). */
export const AUDIENCE_OPTIONS: readonly string[] = [
  "Ages 5-7",
  "Ages 8-10",
  "Middle School",
  "High School",
  "College",
];

/** Task 8 -- "Story Type," scoped down to the six genre choices that
 * fit this Foundation's real Canon -- the PRD's enterprise-domain
 * half of this list (Corporate Training/Healthcare/Leadership/
 * Ethics/Safety/Compliance) is declined alongside Task 14 (see the
 * release doc). */
export const STORY_TYPE_OPTIONS: readonly string[] = [
  "Adventure",
  "Mystery",
  "Comedy",
  "Fantasy",
  "Sci-Fi",
  "Historical",
];

export interface StoryRefinements {
  goals: string[];
  audience: string | null;
  storyType: string | null;
}

/** No real request field exists for audience/goal/genre on
 * `StoryBlueprintDraftRequest` (confirmed against `api/storyArchitect.ts`
 * -- it's just `{ brief, hero_id }`), so Mission Control's quick
 * selectors fold honestly into the same free-text `brief` string
 * Story Architect's own Vision stage already reads and lets an
 * author edit further -- never silently attached as hidden metadata
 * the author can't see or change. */
export function buildEnrichedPrompt(
  idea: string,
  refinements: StoryRefinements,
): string {
  const lines: string[] = [];

  if (refinements.audience) {
    lines.push(`Audience: ${refinements.audience}.`);
  }
  if (refinements.storyType) {
    lines.push(`Story type: ${refinements.storyType}.`);
  }
  if (refinements.goals.length > 0) {
    lines.push(`Emphasize: ${refinements.goals.join(", ")}.`);
  }

  const trimmedIdea = idea.trim();
  if (trimmedIdea) {
    lines.push(trimmedIdea);
  }

  return lines.join(" ");
}

export interface InspirationPrompt {
  text: string;
}

/** Task 3 -- "AI Inspiration Carousel." Curated, hand-written prompt
 * text -- some naming real Canon heroes (Detective Derivative,
 * Euler) as illustrative suggestions for a *new* story idea, which
 * is exactly what the free-text brief box is for, not a claim about
 * an existing Book. Static list, not AI-generated -- the PRD asks
 * for inspiration *before* the AI call, not a second AI call just to
 * produce examples. */
export const INSPIRATION_PROMPTS: readonly InspirationPrompt[] = [
  { text: "Explain vectors using birds finding their way home." },
  { text: "Detective Derivative solves a mystery about a shrinking shadow." },
  { text: "Fractions inside a bakery, one slice at a time." },
  { text: "Euler visits the Bridge Kingdom and counts every crossing." },
  { text: "Teach limits through a runner who never quite reaches the finish line." },
];

export interface RecentlyCreatedHero {
  id: string;
  name: string;
}

/** Task 10 -- "Recent Creative Momentum," honestly scoped down to
 * heroes only (a mixed Character/Book/Scene feed would need a real
 * shared ordering across types this Canon doesn't carry). No
 * `created_at`/`modified_at` exists anywhere on `CanonEntity` -- this
 * module's own `resolveDrafts()` above already documents that same
 * gap. Character ids in this Foundation are assigned sequentially at
 * creation time (`NUM-CHR-000001`, `NUM-CHR-000002`, ...), so the
 * numeric id suffix, descending, is the one real signal this Canon
 * actually carries toward "recently created" -- an honest
 * approximation (a small number of legacy/migration ids can collide
 * or reorder slightly), never a fabricated date. */
export function resolveRecentlyCreatedHeroes(
  entities: CanonEntity[],
  limit = 3,
): RecentlyCreatedHero[] {
  return entities
    .filter((entity) => entity.type === "Character")
    .map((entity) => {
      const match = entity.id.match(/(\d+)(?!.*\d)/);
      return {
        id: entity.id,
        name: entity.name,
        numericSuffix: match ? parseInt(match[1], 10) : 0,
      };
    })
    .sort((a, b) => b.numericSuffix - a.numericSuffix)
    .slice(0, limit)
    .map(({ id, name }) => ({ id, name }));
}


/** Task 11 -- "Living Universe," scoped down per the release doc to
 * the same 8 domain-family flat-wash treatment `StoryStudio.css`
 * already established (v3.9.0) -- reused here rather than 19 bespoke
 * per-hero animated backgrounds. A Character's own real
 * `mathematical_domain` field (a list of plain tag strings on the
 * Canon record itself, e.g. Vector's `[vectors, direction, magnitude,
 * physics]`) is joined and run through the same keyword classifier
 * `signatureEffectFamily()` already uses for DNA-sourced domain
 * strings elsewhere -- no separate DNA fetch needed just to tint the
 * page background. */
export function resolveHeroAtmosphereFamily(
  entity: CanonEntity | null,
): SignatureEffectFamily {
  if (!entity) return "default";
  const domainTags = readStringList(entity, "mathematical_domain").join(" ");
  return signatureEffectFamily(domainTags);
}

/** Tasks 2 + 4 -- Featured Hero / Rich Hero Card one-line description.
 * Never a fabricated first-person quote (see release doc) -- the
 * real Canon `role` field already reads like the PRD's own worked
 * example ("Guardian of Direction"), so it's used verbatim when
 * present; a truncated first sentence of the real `summary` field is
 * the honest fallback for the few characters without a `role`. */
export function resolveHeroTagline(entity: CanonEntity): string {
  const role = readText(entity, "role", "");
  if (role) return role;

  const summary = readText(entity, "summary", "");
  if (!summary) return "";

  const firstSentence = summary.split(/(?<=[.!?])\s/)[0] ?? summary;
  return firstSentence.length > 92
    ? `${firstSentence.slice(0, 89).trimEnd()}...`
    : firstSentence;
}


// ---------------------------------------------------------------
// v4.14.2 -- "Living Story Mission Control" hierarchy/density pass.
// User feedback on v4.14.1: make Start a New Story the dominant
// area, shrink the Featured Hero card, collapse Audience/Story
// Type/Story Goals behind a "Story Setup" drawer, and surface a
// single summary ribbon once choices are made -- fewer visible
// choices, stronger focus, no new sections.
// ---------------------------------------------------------------

/** A short, honest human label for each `SignatureEffectFamily` --
 * the same real, Canon-derived domain classification
 * `signatureEffectFamily()` already computes, just spelled out for
 * display in the hero summary ribbon (e.g. "linear-algebra" ->
 * "Linear Algebra"). `default` reads as the honest generic fallback
 * ("Mathematics") for the small number of heroes with no real
 * `mathematical_domain` tag on file, not a fabricated specific
 * domain. */
const FAMILY_DISPLAY_LABELS: Record<SignatureEffectFamily, string> = {
  calculus: "Calculus",
  algebra: "Algebra",
  geometry: "Geometry",
  trigonometry: "Trigonometry",
  "statistics-probability": "Statistics & Probability",
  "linear-algebra": "Linear Algebra",
  "arithmetic-fractions": "Arithmetic & Fractions",
  default: "Mathematics",
};

export function familyDisplayLabel(family: SignatureEffectFamily): string {
  return FAMILY_DISPLAY_LABELS[family];
}

export interface HeroSummaryRibbonInput {
  heroName: string | null;
  domainFamilyLabel: string | null;
  audience: string | null;
  storyType: string | null;
}

/** Task 5 -- a single stronger summary ribbon ("Vector · -> · Linear
 * Algebra · Ages 8-10 · Adventure") replacing several scattered
 * "Detected from your idea" / pill-active states with one line.
 * Renders `null` (nothing) until at least a hero is chosen -- an
 * empty ribbon with just an arrow and no content would be worse than
 * no ribbon at all. */
export function buildHeroSummaryRibbon(
  input: HeroSummaryRibbonInput,
): string | null {
  if (!input.heroName) return null;

  const parts = [input.heroName, "→"];
  if (input.domainFamilyLabel) parts.push(input.domainFamilyLabel);
  if (input.audience) parts.push(input.audience);
  if (input.storyType) parts.push(input.storyType);

  return parts.join(" · ");
}


// ---------------------------------------------------------------
// v4.14.3 -- "Living Story Mission Control" usability pass. Small,
// targeted fixes on top of v4.14.2's hierarchy work: the hero
// selection dropdown could disagree with the card grid, Featured
// Hero could repeat Continue Writing's own hero (fixed above), and
// the collapsed "Story Setup" drawer showed nothing about what had
// already been chosen.
// ---------------------------------------------------------------

/** A short summary line for the closed "Story Setup" drawer (e.g.
 * "Ages 8-10 · Adventure · Curiosity, Courage") -- exactly the
 * author's own real selections, never a fabricated default, and
 * `null` when nothing has been chosen yet (the drawer's plain
 * "Story Setup" label is enough on its own then). */
export function buildStorySetupSummary(
  audience: string | null,
  storyType: string | null,
  goals: string[],
): string | null {
  const parts: string[] = [];
  if (audience) parts.push(audience);
  if (storyType) parts.push(storyType);
  if (goals.length > 0) parts.push(goals.join(", "));

  return parts.length > 0 ? parts.join(" · ") : null;
}

// ---------------------------------------------------------------
// v4.23.0 -- "Living Universe Experience". Every helper below obeys
// the same honest-data contract as the rest of this module: real
// counts, real Canon fields, labeled derivations -- and the release
// doc's "Declined, with reasons" records what was cut for lacking a
// data source (created-at dates, star ratings, "time remaining").
// ---------------------------------------------------------------

function livingPointerId(value: unknown): string | null {
  if (value && typeof value === "object") {
    const id = (value as { id?: unknown }).id;
    return typeof id === "string" && id ? id : null;
  }
  return null;
}

/** Story-driven welcome lines -- each one a real, checkable fact
 * about this Canon (hero count; the actual resumable adventure),
 * never an invented growth claim ("3 new heroes" needs created-at
 * dates no CanonEntity carries -- see resolveRecentlyCreatedHeroes'
 * own documentation of that gap). */
export function resolveWelcomeStoryLines(
  entities: CanonEntity[],
  resumeBook: CanonEntity | null,
  entitiesById: Map<string, CanonEntity>,
): string[] {
  const lines: string[] = [];

  const heroCount = entities.filter((e) => e.type === "Character").length;
  if (heroCount > 0) {
    lines.push(`${heroCount} heroes of Numeria await.`);
  }

  if (resumeBook) {
    const heroName = getBookCharacters(resumeBook, entitiesById)[0]?.name ?? null;
    const title =
      readText(resumeBook, "title", "").trim() || resumeBook.name;
    lines.push(
      heroName
        ? `${heroName} is still waiting in “${title}”.`
        : `“${title}” is waiting for its next chapter.`,
    );
  }

  return lines;
}

/** The hero's own governed catchphrase (`voice.signature_line`,
 * authored in the Character Voice Canon epic) -- a real quote, never
 * a generated one. "" when the character has no voice block yet. */
export function resolveHeroSignatureLine(entity: CanonEntity): string {
  const voice = entity.data.voice;
  if (voice && typeof voice === "object") {
    const line = (voice as { signature_line?: unknown }).signature_line;
    if (typeof line === "string" && line.trim()) return line.trim();
  }
  return "";
}

export interface ContinueJourneyCard {
  chaptersWritten: number;
  chaptersTotal: number;
  /** Opening of the most recently written chapter's real prose. */
  excerpt: string;
  /** ceil(totalWords / 150) -- label as a derivation wherever shown. */
  readMinutes: number;
}

/** Real journey state for the Continue Writing card: chapter counts,
 * a genuine excerpt from the last drafted Scene's `draft` prose, and
 * a labeled reading-time derivation. Never "time remaining" -- no
 * reading-position state exists to subtract from. */
export function resolveContinueJourney(
  book: CanonEntity | null,
  entities: CanonEntity[],
): ContinueJourneyCard | null {
  if (!book) return null;

  const scenes = entities
    .filter(
      (e) => e.type === "Scene" && livingPointerId(e.data.book) === book.id,
    )
    .sort((a, b) => a.id.localeCompare(b.id));

  if (scenes.length === 0) return null;

  const drafted = scenes.filter((scene) => {
    const draft = scene.data.draft;
    return typeof draft === "string" && draft.trim().length > 0;
  });

  const lastDraft =
    drafted.length > 0
      ? String(drafted[drafted.length - 1].data.draft).trim()
      : "";
  const firstSentence = lastDraft
    ? (lastDraft.split(/(?<=[.!?])\s/)[0] ?? lastDraft)
    : "";
  const excerpt =
    firstSentence.length > 120
      ? `${firstSentence.slice(0, 117).trimEnd()}...`
      : firstSentence;

  const totalWords = drafted.reduce((sum, scene) => {
    const draft = String(scene.data.draft).trim();
    return sum + (draft ? draft.split(/\s+/).length : 0);
  }, 0);

  return {
    chaptersWritten: drafted.length,
    chaptersTotal: scenes.length,
    excerpt,
    readMinutes: totalWords > 0 ? Math.ceil(totalWords / 150) : 0,
  };
}

export interface UniverseToday {
  heroes: number;
  books: number;
  chapters: number;
  illustrationsPublished: number;
  voiceTakes: number;
  animations: number;
  /** ArtworkTakes whose real `generation.requested_at` timestamp
   * falls inside the past 7 days -- the one creation timestamp this
   * Canon actually records anywhere. */
  illustrationsThisWeek: number;
}

export function resolveUniverseToday(
  entities: CanonEntity[],
  now: Date = new Date(),
): UniverseToday {
  const weekAgo = now.getTime() - 7 * 86400000;
  let illustrationsThisWeek = 0;
  let illustrationsPublished = 0;

  for (const entity of entities) {
    if (entity.type !== "ArtworkTake") continue;
    if (entity.data.published === true) illustrationsPublished += 1;
    const generation = entity.data.generation;
    if (generation && typeof generation === "object") {
      const requested = (generation as { requested_at?: unknown }).requested_at;
      if (typeof requested === "string") {
        const time = Date.parse(requested);
        if (Number.isFinite(time) && time >= weekAgo && time <= now.getTime()) {
          illustrationsThisWeek += 1;
        }
      }
    }
  }

  const count = (type: string) =>
    entities.filter((entity) => entity.type === type).length;

  return {
    heroes: count("Character"),
    books: count("Book"),
    chapters: count("Scene"),
    illustrationsPublished,
    voiceTakes: count("VoiceTake"),
    animations: count("AnimationDirection"),
    illustrationsThisWeek,
  };
}

export interface NewCitizen {
  id: string;
  name: string;
  /** Real readiness facts, one per line (portrait / voice / story
   * participation) -- never "joined yesterday" (no created-at date
   * exists on any CanonEntity). */
  statusLines: string[];
}

export function resolveNewCitizens(
  entities: CanonEntity[],
  limit = 3,
): NewCitizen[] {
  const publishedArtworkIds = new Set<string>();
  for (const entity of entities) {
    if (entity.type !== "ArtworkTake" || entity.data.published !== true) continue;
    const artworkId = livingPointerId(entity.data.artwork);
    if (artworkId) publishedArtworkIds.add(artworkId);
  }

  const heroesInScenes = new Set<string>();
  for (const entity of entities) {
    if (entity.type !== "Scene") continue;
    for (const id of readStringList(entity, "participants")) {
      heroesInScenes.add(id);
    }
  }

  const entitiesById = new Map(entities.map((entity) => [entity.id, entity]));

  return resolveRecentlyCreatedHeroes(entities, limit).map(({ id, name }) => {
    const entity = entitiesById.get(id) ?? null;
    const statusLines: string[] = [];

    const hasPublishedPortrait = entities.some(
      (candidate) =>
        candidate.type === "Artwork" &&
        livingPointerId(candidate.data.character) === id &&
        candidate.data.portrait_slot === true &&
        publishedArtworkIds.has(candidate.id),
    );
    statusLines.push(
      hasPublishedPortrait ? "Portrait published" : "Awaiting portrait",
    );

    statusLines.push(
      entity && resolveHeroSignatureLine(entity)
        ? "Voice ready"
        : "Awaiting voice",
    );

    statusLines.push(
      heroesInScenes.has(id)
        ? "Already in a story"
        : "Ready for a first adventure",
    );

    return { id, name, statusLines };
  });
}

export interface LatestIllustration {
  takeId: string;
  name: string;
}

/** The most recently generated *published* ArtworkTake, by its real
 * `generation.requested_at` timestamp -- servable via
 * `mediaUrl("artwork-take", takeId)`. Null when nothing published
 * carries a timestamp. */
export function resolveLatestIllustration(
  entities: CanonEntity[],
): LatestIllustration | null {
  let best: { takeId: string; name: string; time: number } | null = null;

  for (const entity of entities) {
    if (entity.type !== "ArtworkTake" || entity.data.published !== true) continue;
    const generation = entity.data.generation;
    if (!generation || typeof generation !== "object") continue;
    const requested = (generation as { requested_at?: unknown }).requested_at;
    if (typeof requested !== "string") continue;
    const time = Date.parse(requested);
    if (!Number.isFinite(time)) continue;
    if (!best || time > best.time) {
      best = { takeId: entity.id, name: entity.name, time };
    }
  }

  return best ? { takeId: best.takeId, name: best.name } : null;
}

export interface VisualInspirationPrompt {
  text: string;
  /** Exact Canon Character name when the prompt stars a real hero --
   * lets the card show that hero's real portrait (never stock art). */
  heroName: string | null;
  /** What the story would teach -- matches the prompt's own content. */
  lesson: string;
  /** v4.36.0 -- "Intent-Correct Discovery Links": the exact Canon
   * Concept name the lesson label promises. "Learn Vectors" is a
   * concept destination, not a story seed -- clicking it must open
   * the Concept, never the Story Architect. Null when no Concept
   * entity exists yet (the label then renders as plain text -- no
   * dead-end buttons, no invented destinations). */
  conceptName: string | null;
}

/** The same curated prompts as INSPIRATION_PROMPTS, now carrying
 * their real hero + lesson so the cards can be visual. */
export const VISUAL_INSPIRATION_PROMPTS: readonly VisualInspirationPrompt[] = [
  {
    text: "Explain vectors using birds finding their way home.",
    heroName: "Vector",
    lesson: "Learn Vectors",
    conceptName: "Vector",
  },
  {
    text: "Detective Derivative solves a mystery about a shrinking shadow.",
    heroName: "Detective Derivative",
    lesson: "Discover Derivatives",
    conceptName: "Derivative",
  },
  {
    text: "Fractions inside a bakery, one slice at a time.",
    heroName: null,
    lesson: "Learn Fractions",
    conceptName: "Fraction",
  },
  {
    text: "Euler visits the Bridge Kingdom and counts every crossing.",
    heroName: "Euler",
    lesson: "Explore Graph Theory",
    // No Graph Theory Concept exists in Canon yet -- the label
    // renders as plain text until one is authored.
    conceptName: null,
  },
  {
    text: "Teach limits through a runner who never quite reaches the finish line.",
    heroName: null,
    lesson: "Understand Limits",
    conceptName: "Limit",
  },
];

/** v4.36.0 -- resolve a prompt's lesson label to its real Canon
 * Concept (exact name match, lowest id on ties). Deterministic; null
 * means the destination doesn't exist and the label must not be a
 * button. */
export function resolveLessonConcept(
  prompt: VisualInspirationPrompt,
  entities: CanonEntity[],
): CanonEntity | null {
  if (!prompt.conceptName) return null;
  const matches = entities
    .filter(
      (entity) =>
        entity.type === "Concept" &&
        entity.name === prompt.conceptName,
    )
    .sort((a, b) => a.id.localeCompare(b.id));
  return matches[0] ?? null;
}

// ---------------------------------------------------------------
// v4.25.0 -- "Living Universe Atmosphere". Dynamic greetings and
// celebrations, built entirely from real Canon facts: every line
// below is checkable against the Canon, rotated deterministically by
// calendar date -- never AI-generated, never a fabricated event.
// ---------------------------------------------------------------

/** Characters who appear in no Scene's `participants` yet -- the
 * real number behind "N heroes are waiting for their first
 * adventure." */
export function resolveHeroesAwaitingFirstAdventure(
  entities: CanonEntity[],
): number {
  const inScenes = new Set<string>();
  for (const entity of entities) {
    if (entity.type !== "Scene") continue;
    for (const id of readStringList(entity, "participants")) {
      inScenes.add(id);
    }
  }
  return entities.filter(
    (e) => e.type === "Character" && !inScenes.has(e.id),
  ).length;
}

export interface IllustrationArrival {
  /** The character the newest published illustration belongs to
   * (via Artwork.character), null for scene illustrations. */
  characterName: string | null;
  daysAgo: number;
}

/** Who the newest really-published illustration "arrived from" --
 * real `ArtworkTake.generation.requested_at` + the take's parent
 * Artwork's real `character` pointer. */
export function resolveIllustrationArrival(
  entities: CanonEntity[],
  now: Date = new Date(),
): IllustrationArrival | null {
  const latest = resolveLatestIllustration(entities);
  if (!latest) return null;

  const take = entities.find((e) => e.id === latest.takeId);
  if (!take) return null;

  const generation = take.data.generation;
  const requested =
    generation && typeof generation === "object"
      ? (generation as { requested_at?: unknown }).requested_at
      : null;
  const time = typeof requested === "string" ? Date.parse(requested) : NaN;
  if (!Number.isFinite(time)) return null;

  const artworkId = livingPointerId(take.data.artwork);
  const artwork = artworkId
    ? entities.find((e) => e.id === artworkId) ?? null
    : null;
  const characterId = artwork ? livingPointerId(artwork.data.character) : null;
  const character = characterId
    ? entities.find((e) => e.id === characterId) ?? null
    : null;

  return {
    characterName: character?.name ?? null,
    daysAgo: Math.max(0, Math.floor((now.getTime() - time) / 86400000)),
  };
}

/** v4.25.0 -- richer, still-honest welcome rotation. Builds a pool
 * of real-fact lines and picks two by calendar date, so the greeting
 * changes day to day while every line stays checkable:
 *  - "{n} heroes of Numeria await."
 *  - "{hero} is still waiting in "{title}"." (real resumable book)
 *  - "{n} heroes are waiting for their first adventure."
 *  - "A new illustration arrived from {hero} today/this week."
 */
export function resolveLivingWelcomeLines(
  entities: CanonEntity[],
  resumeBook: CanonEntity | null,
  entitiesById: Map<string, CanonEntity>,
  now: Date = new Date(),
): string[] {
  const pool: string[] = [];

  const heroCount = entities.filter((e) => e.type === "Character").length;
  if (heroCount > 0) pool.push(`${heroCount} heroes of Numeria await.`);

  if (resumeBook) {
    const heroName =
      getBookCharacters(resumeBook, entitiesById)[0]?.name ?? null;
    const title = readText(resumeBook, "title", "").trim() || resumeBook.name;
    pool.push(
      heroName
        ? `${heroName} is still waiting in “${title}”.`
        : `“${title}” is waiting for its next chapter.`,
    );
  }

  const awaiting = resolveHeroesAwaitingFirstAdventure(entities);
  if (awaiting > 0) {
    pool.push(
      awaiting === 1
        ? "One hero is waiting for a first adventure."
        : `${awaiting} heroes are waiting for their first adventure.`,
    );
  }

  const arrival = resolveIllustrationArrival(entities, now);
  if (arrival && arrival.daysAgo <= 7) {
    const when = arrival.daysAgo === 0 ? "today" : "this week";
    pool.push(
      arrival.characterName
        ? `A new illustration arrived from ${arrival.characterName} ${when}.`
        : `A new illustration arrived ${when}.`,
    );
  }

  if (pool.length <= 2) return pool;

  // Deterministic pick of two, rotating by real calendar date. The
  // resumable-adventure line (index 1 when present) always survives
  // the rotation when it exists -- it's the one line with a direct
  // action attached.
  const dayIndex = Math.floor(now.getTime() / 86400000);
  const resumeLine = resumeBook ? pool[1] : null;
  const rest = pool.filter((line) => line !== resumeLine);
  const first = rest[dayIndex % rest.length];
  const second = rest[(dayIndex + 1) % rest.length];

  return resumeLine
    ? [first, resumeLine]
    : first === second
      ? [first]
      : [first, second];
}

/** localStorage key for the celebration banner -- the id of the
 * newest published ArtworkTake the author has already been shown.
 * Client-side memory only; never claims an event the Canon can't
 * back. */
export const LAST_SEEN_ILLUSTRATION_KEY =
  "numeria.stories.lastSeenIllustrationTakeId";
