import type { CanonEntity } from "../../api";
import type {
  ProductionAction,
  ProductionPlan,
  ProductionStatus,
} from "../../api/productionStudio";
import type { StudioSection } from "../../app/StudioRegistry";

/** Pure, side-effect-free helpers for v1.10.0 ("Universe Dashboard
 * Experience Redesign") and v1.10.1 ("Dashboard Accuracy and Visual
 * Polish").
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
 *
 * v1.10.1 additions (product feedback: "the numbers need to be
 * trustworthy"): a single ambiguous "% Complete" collapsed Book
 * readiness and full creative-pipeline readiness into one number --
 * `computeJourneyCompletion`/`resolveBookCompletion` now compute each
 * separately from data this module already resolves. `reconcileStage`
 * cross-checks a "ready" Production Journey stage against any
 * *blocking* Recommended Action that plainly targets the same stage
 * (by keyword, the same technique `rankNextActions` already uses to
 * prioritize) so the two sections can't silently contradict each
 * other the way "Animation: Ready" next to "resolve missing music
 * warning" did. `resolveHeroArtwork` and `buildCurrentProductions`'s
 * new `primaryAction` give the hero and each production row something
 * visual/actionable to show, per the same feedback.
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

export interface RowAction {
  label: string;
  section: StudioSection;
}

export interface CurrentProductionCard {
  bookId: string;
  bookTitle: string;
  pageCount: number;
  readyPageCount: number;
  productionId: string | null;
  state: StageState;
  stateLabel: string;
  /** v1.10.1 -- every production row gets one primary next step
   * instead of only a status label (feedback item 8). */
  primaryAction: RowAction;
}

export interface ActivityEntry {
  id: string;
  when: string;
  title: string;
  detail: string;
  section: StudioSection | null;
  entityId: string | null;
}

export interface HeroArtwork {
  takeId: string;
  sceneName: string;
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

function readNestedText(entity: CanonEntity | undefined, group: string, key: string): string | null {
  const nested = entity?.data[group];
  if (!nested || typeof nested !== "object") return null;
  const value = (nested as Record<string, unknown>)[key];
  return typeof value === "string" && value ? value : null;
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

/** v1.10.1 -- keyword -> stage key, used both to reconcile a "ready"
 * journey stage against a same-topic blocking action (feedback item
 * 2/9) and to route the hero's "Continue Production" CTA at the
 * highest-priority action instead of always opening Production
 * Studio's own landing view (feedback item 3). Order matters: more
 * specific keywords (e.g. "music", tied to Animation's audio mix)
 * are checked before generic ones. Purely a presentation heuristic --
 * exactly the same keyword-matching technique `rankNextActions`
 * already uses for priority ordering, just reused to resolve *which*
 * stage an action is about, not just how urgent it is. */
const STAGE_KEYWORDS: Array<{ stage: string; keywords: string[] }> = [
  { stage: "short-video", keywords: ["short video", "export"] },
  { stage: "animation", keywords: ["animation", "music", "reel", "sound"] },
  { stage: "voice", keywords: ["narration", "voice"] },
  { stage: "artwork", keywords: ["artwork", "illustration", "scene image"] },
  { stage: "book", keywords: ["book", "compose", "compile", "page", "layout"] },
  { stage: "scenes", keywords: ["scene plan", "scene"] },
  { stage: "story", keywords: ["story"] },
  { stage: "characters", keywords: ["character"] },
  { stage: "world", keywords: ["world"] },
];

function stageKeyForAction(action: ProductionAction): string | null {
  const haystack = `${action.label} ${action.reason}`.toLowerCase();
  for (const { stage, keywords } of STAGE_KEYWORDS) {
    if (keywords.some((keyword) => haystack.includes(keyword))) return stage;
  }
  return null;
}

/** v1.10.1 -- section a "Continue Production" click should open for
 * the given action, falling back to the Production Studio landing
 * view (the old, always-the-same destination) only when no stage
 * keyword matches. */
export function resolveActionSection(action: ProductionAction): StudioSection {
  const stage = stageKeyForAction(action);
  return (stage && SECTION_BY_STAGE[stage]) || "production";
}

function isBlockingAction(action: ProductionAction): boolean {
  const label = action.label.toLowerCase();
  return ["resolve", "fix", "error", "missing"].some((k) => label.includes(k));
}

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
 * doesn't track).
 *
 * v1.10.1: also takes the fetched `ProductionPlan` so a stage the
 * server-side status resolver marked "ready" can be visibly
 * downgraded to "needs_review" when a *blocking* recommended action
 * plainly targets that same stage -- fixing the "Animation: Ready"
 * next to "resolve missing music warning" contradiction (feedback
 * item 2/9) without changing either backend resolver's own logic. */
export function buildProductionJourney(
  entities: CanonEntity[],
  status: ProductionStatus | null,
  plan: ProductionPlan | null = null,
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

  const blockingActionsByStage = new Map<string, ProductionAction>();
  for (const action of plan?.recommended_actions ?? []) {
    if (!isBlockingAction(action)) continue;
    const stage = stageKeyForAction(action);
    if (stage && !blockingActionsByStage.has(stage)) {
      blockingActionsByStage.set(stage, action);
    }
  }

  function reconcile(key: string, state: StageState, detail: string): { state: StageState; detail: string } {
    const blocker = blockingActionsByStage.get(key);
    if (!blocker) return { state, detail };
    if (state === "ready" || state === "published") {
      return { state: "needs_review", detail: `${blocker.label}` };
    }
    return { state, detail };
  }

  function fromStatus(name: string, fallbackLabel: string): JourneyStage {
    const stage = byName.get(name);
    const rawState = stage ? toStageState(stage.state) : "not_started";
    const errorCount =
      stage?.diagnostics.filter((d) => d.severity === "error").length ?? 0;
    const rawDetail = stage
      ? errorCount > 0
        ? `${errorCount} blocking issue${errorCount === 1 ? "" : "s"}`
        : stageStateLabel(rawState)
      : "No production started yet";

    const { state, detail } = reconcile(name, rawState, rawDetail);

    return {
      key: name,
      label: fallbackLabel,
      state,
      detail,
      section: SECTION_BY_STAGE[name] ?? null,
    };
  }

  const worldReconciled = reconcile(
    "world",
    worldCount > 0 ? "ready" : "not_started",
    worldCount > 0 ? `${worldCount} region${worldCount === 1 ? "" : "s"} built` : "No world built yet",
  );
  const charactersReconciled = reconcile(
    "characters",
    characterCount > 0 ? "ready" : "not_started",
    characterCount > 0
      ? `${characterCount} character${characterCount === 1 ? "" : "s"} cast`
      : "No characters cast yet",
  );
  const bookReconciled = reconcile(
    "book",
    pageIds.length > 0 ? (status?.overall_ready ? "ready" : "in_progress") : "not_started",
    pageIds.length > 0
      ? `${pageIds.length} page${pageIds.length === 1 ? "" : "s"} composed`
      : "Not composed yet",
  );
  const shortVideoReconciled = reconcile("short-video", "not_started", "Not started");

  const journey: JourneyStage[] = [
    {
      key: "world",
      label: "World",
      state: worldReconciled.state,
      detail: worldReconciled.detail,
      section: "world",
    },
    {
      key: "characters",
      label: "Characters",
      state: charactersReconciled.state,
      detail: charactersReconciled.detail,
      section: "characters",
    },
    fromStatus("story", "Story"),
    fromStatus("scenes", "Scene Planning"),
    fromStatus("artwork", "Artwork"),
    fromStatus("voice", "Narration"),
    {
      key: "book",
      label: "Book",
      state: bookReconciled.state,
      detail: bookReconciled.detail,
      section: "books",
    },
    fromStatus("animation", "Animation"),
    {
      key: "short-video",
      label: "Short Video",
      state: shortVideoReconciled.state,
      detail: shortVideoReconciled.detail,
      section: "reel",
    },
  ];

  return journey;
}

/** v1.10.1 -- "how much of the *whole* creative pipeline is done",
 * distinct from `resolveBookCompletion`'s "is the book itself
 * finished" (feedback item 2: don't collapse both into one
 * percentage). Counts `ready`/`published` stages out of the full
 * 9-stage journey `buildProductionJourney` already returns -- reuses
 * that same reconciled state rather than recomputing readiness a
 * second, possibly-inconsistent way. */
export function computeJourneyCompletion(journey: JourneyStage[]): number {
  if (journey.length === 0) return 0;
  const doneCount = journey.filter((stage) => stage.state === "ready" || stage.state === "published").length;
  return Math.round((doneCount / journey.length) * 100);
}

/** v1.10.1 -- "is the Book itself finished" (every page has a Scene,
 * Narration, and Layout assigned), independent of whether Animation/
 * Short Video (which consume the Book, not compose it) are done.
 * Reuses the identical readyPages predicate `buildCurrentProductions`
 * already applies per page, so the two numbers can't drift apart. */
export function resolveBookCompletion(
  book: CanonEntity | null,
  entities: CanonEntity[],
): number {
  if (!book) return 0;
  const pageIdsRaw = book.data.page_ids;
  const pageIds = Array.isArray(pageIdsRaw)
    ? pageIdsRaw.filter((id): id is string => typeof id === "string")
    : [];
  if (pageIds.length === 0) return 0;

  const entitiesById = new Map(entities.map((e) => [e.id, e]));
  const readyPages = pageIds.filter((pageId) => {
    const page = entitiesById.get(pageId);
    if (!page) return false;
    const sceneId = readPointerId(page.data.scene);
    const narrationId = readPointerId(page.data.narration);
    const layoutId = readPointerId(page.data.layout);
    return Boolean(sceneId && narrationId && layoutId);
  }).length;

  return Math.round((readyPages / pageIds.length) * 100);
}

/** v1.10.1 -- resolves the most recently generated *published*
 * scene illustration anywhere in the Book, for the hero image
 * (feedback item 5: "the hero should include the book cover or the
 * latest published scene artwork"). Books have no dedicated cover
 * field in Canon today, so the latest published take is the closest
 * available "what does this production actually look like" proxy --
 * walks Book -> BookPage -> Scene -> SceneArtwork -> published
 * ArtworkTake, the same pointer chain `_resolve_scene_page_context()`
 * (backend) and `sceneStoryProfile.ts` (v1.11.0) already walk, just
 * across every page instead of one Scene. */
export function resolveHeroArtwork(
  book: CanonEntity | null,
  entities: CanonEntity[],
): HeroArtwork | null {
  if (!book) return null;
  const pageIdsRaw = book.data.page_ids;
  const pageIds = Array.isArray(pageIdsRaw)
    ? pageIdsRaw.filter((id): id is string => typeof id === "string")
    : [];
  if (pageIds.length === 0) return null;

  const entitiesById = new Map(entities.map((e) => [e.id, e]));
  const sceneArtworkByScene = new Map<string, CanonEntity>();
  for (const entity of entities) {
    if (entity.type !== "SceneArtwork") continue;
    const sceneId = readPointerId(entity.data.scene);
    if (sceneId) sceneArtworkByScene.set(sceneId, entity);
  }

  let best: { takeId: string; sceneName: string; requestedAt: string } | null = null;

  for (const pageId of pageIds) {
    const page = entitiesById.get(pageId);
    const sceneId = readPointerId(page?.data.scene);
    if (!sceneId) continue;

    const sceneArtwork = sceneArtworkByScene.get(sceneId);
    const takeId = readPointerId(sceneArtwork?.data.published_take);
    if (!takeId) continue;

    const take = entitiesById.get(takeId);
    const requestedAt = readNestedText(take, "generation", "requested_at") ?? "";
    const sceneName = entitiesById.get(sceneId)?.name ?? "Scene";

    if (!best || requestedAt > best.requestedAt) {
      best = { takeId, sceneName, requestedAt };
    }
  }

  return best ? { takeId: best.takeId, sceneName: best.sceneName } : null;
}

/** Spec section 3: "Current Productions" -- every Book in the Canon,
 * ready/planning/not-started, most-composed first.
 *
 * v1.10.1: each row now also carries one `primaryAction` (feedback
 * item 8 -- "each production row should have a primary action, not
 * just a status label") instead of leaving the row a dead status
 * summary. */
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
      let primaryAction: RowAction = { label: "Start Composition", section: "books" };

      if (pageIds.length > 0 && readyPages === pageIds.length) {
        state = "ready";
        stateLabel = "Ready to Compile";
        primaryAction = { label: "Compile Book", section: "build" };
      } else if (pageIds.length > 0) {
        state = "in_progress";
        stateLabel = "Planning";
        primaryAction = { label: "Continue Composition", section: "books" };
      }

      return {
        bookId: book.id,
        bookTitle: readText(book, "title") || book.name,
        pageCount: pageIds.length,
        readyPageCount: readyPages,
        productionId: production?.id ?? null,
        state,
        stateLabel,
        primaryAction,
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
 * timestamp-shaped fields entities already carry -- no new backend
 * endpoint, same "the graph already has it" reasoning as everywhere
 * else in this module.
 *
 * v1.10.1 fix: the v1.10.0 version only checked a *top-level*
 * `updated_at`/`created_at`, which no entity in this Foundation's
 * real, hand-authored Canon actually has -- every ArtworkTake/
 * VoiceTake instead carries its real timestamp nested at
 * `generation.requested_at` (set by the generation pipeline itself),
 * which is why "Recent Activity" always rendered "No recorded
 * activity yet" against real content (feedback item 7) despite
 * dozens of real generation/approval/publish events existing. Verb
 * is picked by the take's own current state -- published beats
 * approved beats generated -- so the feed reads like the spec's own
 * "Published Scene Illustration Take 000031" example instead of a
 * generic "Generated" for every take regardless of where it ended
 * up. */
export function buildRecentActivity(entities: CanonEntity[]): ActivityEntry[] {
  const ACTIVITY_TYPES: Record<string, { verb: string; section: StudioSection | null }> = {
    Character: { verb: "Created Character", section: "characters" },
    Scene: { verb: "Wrote Scene", section: "stories" },
    Book: { verb: "Updated Book", section: "books" },
    AnimationDirection: { verb: "Directed Animation", section: "animation" },
  };

  const TAKE_TYPES: Record<string, { noun: string; section: StudioSection }> = {
    ArtworkTake: { noun: "Artwork Take", section: "artwork" },
    VoiceTake: { noun: "Narration Take", section: "artwork" },
  };

  const entries: ActivityEntry[] = [];

  for (const entity of entities) {
    const takeMeta = TAKE_TYPES[entity.type];
    if (takeMeta) {
      const timestamp = readNestedText(entity, "generation", "requested_at");
      if (!timestamp) continue;
      const parsed = Date.parse(timestamp);
      if (Number.isNaN(parsed)) continue;

      const published = entity.data.published === true;
      const approvalStatus = typeof entity.data.approval_status === "string" ? entity.data.approval_status : "";
      const verb = published
        ? `Published ${takeMeta.noun}`
        : approvalStatus === "approved"
          ? `Approved ${takeMeta.noun}`
          : approvalStatus === "rejected"
            ? `Rejected ${takeMeta.noun}`
            : `Generated ${takeMeta.noun}`;

      entries.push({
        id: entity.id,
        when: timestamp,
        title: verb,
        detail: entity.name,
        section: takeMeta.section,
        entityId: entity.id,
      });
      continue;
    }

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
