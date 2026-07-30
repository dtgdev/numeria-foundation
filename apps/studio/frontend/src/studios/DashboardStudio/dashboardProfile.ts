import type { CanonEntity } from "../../api";
import type {
  ProductionAction,
  ProductionPlan,
  ProductionStatus,
} from "../../api/productionStudio";
import type { StudioSection } from "../../app/StudioRegistry";

/** Pure, side-effect-free helpers for v1.10.0 ("Universe Dashboard
 * Experience Redesign").
 *
 * Same reasoning `bookProfile.ts`/`productionProfile.ts` already
 * established: everything below is derived from data the app already
 * has in memory (`entities`, a fetched `ProductionStatus`/
 * `ProductionPlan`) -- no new read endpoint needed beyond the one
 * `api/dashboard.ts` adds for live Universe Health. The whole point
 * of this module is turning "diagnostics and disconnected entities"
 * (the old dashboard) into "what am I building, how far along, what's
 * next" -- a *view* over the same Production Studio/Producer Planning
 * infrastructure (v0.85.0/v0.86.0) already computes, not a new
 * production model.
 */

export type StageState =
  | "not_started"
  | "in_progress"
  | "needs_review"
  | "ready"
  | "published"
  | "blocked";

export interface JourneyStage {
  key: string;
  label: string;
  state: StageState;
  detail: string;
  /** `null` when this stage has nowhere to deep-link yet (e.g. no
   * Production exists so Artwork/Voice/Animation stages, which live
   * on `ProductionStatus`, have nothing to resolve). */
  section: StudioSection | null;
}

export interface CurrentProductionCard {
  bookId: string;
  bookTitle: string;
  pageCount: number;
  readyPageCount: number;
  productionId: string | null;
  state: StageState;
  stateLabel: string;
}

export interface ActivityEntry {
  id: string;
  when: string;
  title: string;
  detail: string;
  section: StudioSection | null;
  entityId: string | null;
}

function readPointerId(value: unknown): string | null {
  if (value && typeof value === "object") {
    const id = (value as { id?: unknown }).id;
    return typeof id === "string" && id ? id : null;
  }
  return null;
}

function readText(entity: CanonEntity | undefined, key: string): string {
  const value = entity?.data[key];
  return typeof value === "string" && value.trim() ? value.trim() : "";
}

//: The real, server-computed stage order (`ProductionStatus.stages`)
//: mirrors `numeria_forge.production.models.STAGE_ORDER` --
//: "scenes"/"story"/"artwork"/"voice"/"animation" -- but the spec's
//: Production Journey wants the *whole* creative pipeline, including
//: three stages that never had a `ProductionStatus` entry because
//: they aren't governed production steps: World, Characters, and
//: Book (composition-readiness, distinct from the "book" stage
//: Production itself doesn't track), plus "Short Video" as the
//: export of an already-directed Animation.
const SECTION_BY_STAGE: Record<string, StudioSection | null> = {
  world: "world",
  characters: "characters",
  scenes: "scene-planning",
  story: "stories",
  artwork: "artwork",
  voice: "artwork", // narration lives inside Artwork/Book Studio's page dependencies
  book: "books",
  animation: "animation",
  "short-video": "reel",
};

function toStageState(rawState: string): StageState {
  switch (rawState) {
    case "ready":
      return "ready";
    case "in_progress":
      return "in_progress";
    case "blocked":
      return "blocked";
    case "not_started":
    default:
      return "not_started";
  }
}

function stageStateLabel(state: StageState): string {
  switch (state) {
    case "ready":
      return "Ready";
    case "in_progress":
      return "In Progress";
    case "needs_review":
      return "Needs Review";
    case "published":
      return "Published";
    case "blocked":
      return "Blocked";
    case "not_started":
    default:
      return "Not Started";
  }
}

/** Builds the full "World -> Characters -> Story -> Scene Planning ->
 * Artwork -> Narration -> Book -> Animation -> Short Video" journey
 * (spec section 2/12), merging the real `ProductionStatus.stages`
 * (when a Production exists) with client-derived World/Characters/
 * Book presence (when it doesn't, or for stages Production itself
 * doesn't track). */
export function buildProductionJourney(
  entities: CanonEntity[],
  status: ProductionStatus | null,
): JourneyStage[] {
  const worldCount = entities.filter((e) => e.type === "World").length;
  const characterCount = entities.filter((e) => e.type === "Character").length;
  const bookEntity = status
    ? entities.find((e) => e.id === status.book_id)
    : entities.find((e) => e.type === "Book");
  const pageIds = Array.isArray(bookEntity?.data.page_ids)
    ? (bookEntity!.data.page_ids as unknown[]).filter(
        (id): id is string => typeof id === "string",
      )
    : [];

  const byName = new Map(status?.stages.map((s) => [s.name, s]) ?? []);

  function fromStatus(name: string, fallbackLabel: string): JourneyStage {
    const stage = byName.get(name);
    const state = stage ? toStageState(stage.state) : "not_started";
    const errorCount =
      stage?.diagnostics.filter((d) => d.severity === "error").length ?? 0;
    const detail = stage
      ? errorCount > 0
        ? `${errorCount} blocking issue${errorCount === 1 ? "" : "s"}`
        : stageStateLabel(state)
      : "No production started yet";

    return {
      key: name,
      label: fallbackLabel,
      state,
      detail,
      section: SECTION_BY_STAGE[name] ?? null,
    };
  }

  const journey: JourneyStage[] = [
    {
      key: "world",
      label: "World",
      state: worldCount > 0 ? "ready" : "not_started",
      detail: worldCount > 0 ? `${worldCount} region${worldCount === 1 ? "" : "s"} built` : "No world built yet",
      section: "world",
    },
    {
      key: "characters",
      label: "Characters",
      state: characterCount > 0 ? "ready" : "not_started",
      detail:
        characterCount > 0
          ? `${characterCount} character${characterCount === 1 ? "" : "s"} cast`
          : "No characters cast yet",
      section: "characters",
    },
    fromStatus("story", "Story"),
    fromStatus("scenes", "Scene Planning"),
    fromStatus("artwork", "Artwork"),
    fromStatus("voice", "Narration"),
    {
      key: "book",
      label: "Book",
      state: pageIds.length > 0 ? (status?.overall_ready ? "ready" : "in_progress") : "not_started",
      detail:
        pageIds.length > 0
          ? `${pageIds.length} page${pageIds.length === 1 ? "" : "s"} composed`
          : "Not composed yet",
      section: "books",
    },
    fromStatus("animation", "Animation"),
    {
      key: "short-video",
      label: "Short Video",
      state: "not_started",
      detail: "Not started",
      section: "reel",
    },
  ];

  return journey;
}

/** Spec section 3: "Current Productions" -- every Book in the Canon,
 * ready/planning/not-started, most-composed first. */
export function buildCurrentProductions(
  entities: CanonEntity[],
): CurrentProductionCard[] {
  const productionsByBook = new Map<string, CanonEntity>();
  for (const entity of entities) {
    if (entity.type !== "Production") continue;
    const bookId = readPointerId(entity.data.book);
    if (bookId) productionsByBook.set(bookId, entity);
  }

  const cards = entities
    .filter((entity) => entity.type === "Book")
    .map((book) => {
      const pageIdsRaw = book.data.page_ids;
      const pageIds = Array.isArray(pageIdsRaw)
        ? pageIdsRaw.filter((id): id is string => typeof id === "string")
        : [];

      const entitiesById = new Map(entities.map((e) => [e.id, e]));
      const readyPages = pageIds.filter((pageId) => {
        const page = entitiesById.get(pageId);
        if (!page) return false;
        const sceneId = readPointerId(page.data.scene);
        const narrationId = readPointerId(page.data.narration);
        const layoutId = readPointerId(page.data.layout);
        return Boolean(sceneId && narrationId && layoutId);
      }).length;

      const production = productionsByBook.get(book.id) ?? null;

      let state: StageState = "not_started";
      let stateLabel = "Not Started";
      if (pageIds.length > 0 && readyPages === pageIds.length) {
        state = "ready";
        stateLabel = "Ready";
      } else if (pageIds.length > 0) {
        state = "in_progress";
        stateLabel = "Planning";
      }

      return {
        bookId: book.id,
        bookTitle: readText(book, "title") || book.name,
        pageCount: pageIds.length,
        readyPageCount: readyPages,
        productionId: production?.id ?? null,
        state,
        stateLabel,
      };
    });

  return cards.sort((a, b) => b.readyPageCount - a.readyPageCount);
}

/** Spec section 6: "Recommended Next Actions", priority-ordered
 * (blocking > publication > production > optimization) -- reuses
 * `ProductionPlanResponse.recommended_actions` verbatim (v0.86.0
 * "Producer Planning Foundation" already computes this
 * deterministically); this function only ranks/labels them for
 * display, it invents no new actions. */
export function rankNextActions(plan: ProductionPlan | null): ProductionAction[] {
  if (!plan) return [];

  const publicationKeywords = ["publish", "compile", "export"];
  const blockingKeywords = ["resolve", "fix", "error"];

  function weight(action: ProductionAction): number {
    const label = action.label.toLowerCase();
    if (blockingKeywords.some((k) => label.includes(k))) return 0;
    if (publicationKeywords.some((k) => label.includes(k))) return 1;
    return 2;
  }

  return [...plan.recommended_actions].sort((a, b) => weight(a) - weight(b));
}

/** Spec section 7: "Recent Activity". Client-derived from whatever
 * timestamp-shaped fields entities already carry (`updated_at`/
 * `created_at`, present on most authored/generated entities since
 * the approval-workflow releases) -- no new backend endpoint, same
 * "the graph already has it" reasoning as everywhere else in this
 * module. Entities without a usable timestamp are simply omitted,
 * not shown with a fake "just now". */
export function buildRecentActivity(entities: CanonEntity[]): ActivityEntry[] {
  const ACTIVITY_TYPES: Record<string, { verb: string; section: StudioSection | null }> = {
    ArtworkTake: { verb: "Generated Artwork", section: "artwork" },
    VoiceTake: { verb: "Generated Narration", section: "artwork" },
    Character: { verb: "Created Character", section: "characters" },
    Scene: { verb: "Wrote Scene", section: "stories" },
    Book: { verb: "Updated Book", section: "books" },
    AnimationDirection: { verb: "Directed Animation", section: "animation" },
  };

  const entries: ActivityEntry[] = [];

  for (const entity of entities) {
    const meta = ACTIVITY_TYPES[entity.type];
    if (!meta) continue;

    const timestamp = entity.data.updated_at ?? entity.data.created_at;
    if (typeof timestamp !== "string" || !timestamp) continue;

    const parsed = Date.parse(timestamp);
    if (Number.isNaN(parsed)) continue;

    entries.push({
      id: entity.id,
      when: timestamp,
      title: meta.verb,
      detail: entity.name,
      section: meta.section,
      entityId: entity.id,
    });
  }

  return entries.sort((a, b) => Date.parse(b.when) - Date.parse(a.when)).slice(0, 8);
}

export function relativeDay(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;

  const now = new Date();
  const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const diffDays = Math.round((startOfDay(now) - startOfDay(date)) / 86_400_000);

  if (diffDays === 0) return "Today";
  if (diffDays === 1) return "Yesterday";
  if (diffDays > 1 && diffDays < 7) return `${diffDays} days ago`;

  return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}
