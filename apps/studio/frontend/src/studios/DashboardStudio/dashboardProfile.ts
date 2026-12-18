import type { CanonEntity } from "../../api";
import type {
  ProductionAction,
  ProductionPlan,
  ProductionStatus,
} from "../../api/productionStudio";
import type { StudioSection } from "../../app/StudioRegistry";
import { resolveSceneCreativeContext } from "../../components/authoring/ArtworkGenerationPanel/sceneStoryProfile";
import { similarTitleIds } from "../../workflow/canonSafeSelection";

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
  similarBookIds: string[];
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
  /** v1.12.0 -- set only for `ArtworkTake` entries, so Recent
   * Creative Activity can show a real thumbnail instead of a bare
   * text row (spec section 5). `null` for every other activity kind
   * (VoiceTake has no image; Character/Scene/Book entries have
   * nothing visual to show without inventing one). */
  thumbnailTakeId: string | null;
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
  const books = entities.filter((entity) => entity.type === "Book");
  const similarBooks = similarTitleIds(books);
  const productionsByBook = new Map<string, CanonEntity>();
  for (const entity of entities) {
    if (entity.type !== "Production") continue;
    const bookId = readPointerId(entity.data.book);
    if (bookId) productionsByBook.set(bookId, entity);
  }

  const cards = books.map((book) => {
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
        similarBookIds: similarBooks.get(book.id) ?? [],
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
export function buildRecentActivity(entities: CanonEntity[], limit = 8): ActivityEntry[] {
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
        thumbnailTakeId: entity.type === "ArtworkTake" ? entity.id : null,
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
      thumbnailTakeId: null,
    });
  }

  return entries.sort((a, b) => Date.parse(b.when) - Date.parse(a.when)).slice(0, limit);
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


/** v1.12.0 -- "Creative Dashboard Experience". The v1.10.x releases
 * made the dashboard *trustworthy* (correct numbers, consistent
 * wording); this release makes it *inspiring* -- closer to a Pixar
 * story-department wall than a Jira board, per the spec's own framing
 * ("not a database, not a validator report"). Same discipline as
 * every prior release though: every figure below is derived from data
 * `useStudio().entities` already has in memory, or from the existing
 * `ProductionPlan`/`ProductionStatus`/`UniverseHealth` fetches this
 * page already makes -- no new backend endpoint. Note: the spec calls
 * this release "v1.11.0", but that version number was already used
 * for the "Scene Illustration Storytelling Pass" (Artwork Generation
 * Panel work, unrelated to this Dashboard release) -- this ships as
 * v1.12.0 instead, same content.
 */

// ---------------------------------------------------------------
// Creative Spotlight (spec section 2)
// ---------------------------------------------------------------

export interface CreativeSpotlight {
  sceneId: string;
  sceneName: string;
  sceneArtworkId: string;
  /** The take to show as the thumbnail -- the published take if one
   * exists, otherwise the most recent draft take, so the spotlight
   * never shows a blank thumbnail for a scene that's mid-generation. */
  thumbnailTakeId: string | null;
  educationalGoal: string | null;
  characterNames: string[];
  isPublished: boolean;
}

/** Picks the single Scene a creator is most likely mid-way through
 * right now: first preference is a `SceneArtwork` with no published
 * take yet (an unfinished slot), ordered by its `ScenePlan.sequence`
 * so it reads as "the next scene in the book," not an arbitrary one;
 * falling back to the most recently *published* scene when every
 * scene already has a published take (nothing left unfinished --
 * spotlight the most recent accomplishment instead, so the section
 * is never empty). */
export function resolveCreativeSpotlight(entities: CanonEntity[]): CreativeSpotlight | null {
  const sceneArtworks = entities.filter((e) => e.type === "SceneArtwork");
  if (sceneArtworks.length === 0) return null;

  const scenePlanSequenceBySceneId = new Map<string, number>();
  for (const entity of entities) {
    if (entity.type !== "ScenePlan") continue;
    const sceneId = readPointerId(entity.data.scene);
    const sequence = entity.data.sequence;
    if (sceneId && typeof sequence === "number") scenePlanSequenceBySceneId.set(sceneId, sequence);
  }

  function buildSpotlight(sceneArtwork: CanonEntity, thumbnailTakeId: string | null): CreativeSpotlight | null {
    const sceneId = readPointerId(sceneArtwork.data.scene);
    if (!sceneId) return null;
    const scene = entities.find((e) => e.id === sceneId);
    if (!scene) return null;

    const context = resolveSceneCreativeContext(sceneId, entities);
    const participantIds = Array.isArray(scene.data.participants)
      ? (scene.data.participants as unknown[]).filter((id): id is string => typeof id === "string")
      : [];
    const characterNames = participantIds
      .map((id) => entities.find((e) => e.id === id)?.name)
      .filter((name): name is string => Boolean(name));

    return {
      sceneId,
      sceneName: scene.name,
      sceneArtworkId: sceneArtwork.id,
      thumbnailTakeId,
      educationalGoal: context.goal,
      characterNames,
      isPublished: Boolean(thumbnailTakeId && readPointerId(sceneArtwork.data.published_take) === thumbnailTakeId),
    };
  }

  const unfinished = sceneArtworks
    .filter((sa) => !readPointerId(sa.data.published_take))
    .sort((a, b) => {
      const seqA = scenePlanSequenceBySceneId.get(readPointerId(a.data.scene) ?? "") ?? Number.MAX_SAFE_INTEGER;
      const seqB = scenePlanSequenceBySceneId.get(readPointerId(b.data.scene) ?? "") ?? Number.MAX_SAFE_INTEGER;
      return seqA - seqB;
    });

  if (unfinished.length > 0) {
    const target = unfinished[0];
    // A draft take may still exist even without a published one --
    // find the most recent take pointing at this SceneArtwork's
    // owning Artwork slot isn't tracked directly, so fall back to any
    // take whose name references this scene (best-effort; if none,
    // thumbnail is simply absent and the UI shows a "not generated
    // yet" placeholder instead of guessing).
    const takes = entities.filter(
      (e) => e.type === "ArtworkTake" && readPointerId(e.data.artwork) === target.id,
    );
    const mostRecentDraft = takes
      .map((t) => ({ id: t.id, when: readNestedText(t, "generation", "requested_at") ?? "" }))
      .sort((a, b) => (b.when > a.when ? 1 : -1))[0];
    return buildSpotlight(target, mostRecentDraft?.id ?? null);
  }

  // Everything published -- spotlight the most recently completed one.
  let best: { sceneArtwork: CanonEntity; takeId: string; when: string } | null = null;
  for (const sceneArtwork of sceneArtworks) {
    const takeId = readPointerId(sceneArtwork.data.published_take);
    if (!takeId) continue;
    const take = entities.find((e) => e.id === takeId);
    const when = readNestedText(take, "generation", "requested_at") ?? "";
    if (!best || when > best.when) best = { sceneArtwork, takeId, when };
  }
  if (!best) return null;
  return buildSpotlight(best.sceneArtwork, best.takeId);
}

// ---------------------------------------------------------------
// Character Spotlight (spec section 3)
// ---------------------------------------------------------------

export interface CharacterSpotlight {
  characterId: string;
  characterName: string;
  relationshipCount: number;
  appearanceCount: number;
  sceneCount: number;
  portraitTakeId: string | null;
}

/** "Character of the Day" -- deterministic, not random, so the pick
 * doesn't change on every re-render/refresh within the same day (a
 * `Date`-derived seed instead of `Math.random()`). Counts are all
 * derived from the relationship-shaped entities the graph already
 * carries: any entity with both a `source` and `target` pointer is a
 * relationship instance (this Foundation's Canon types each
 * relationship by its own predicate, e.g. `FEATURES_CHARACTER`, not a
 * generic `Relationship` type -- so "touches this character" is
 * detected structurally rather than off a fixed predicate list). */
export function resolveCharacterSpotlight(
  entities: CanonEntity[],
  seed: number,
): CharacterSpotlight | null {
  const characters = entities.filter((e) => e.type === "Character");
  if (characters.length === 0) return null;

  const index = ((seed % characters.length) + characters.length) % characters.length;
  const character = characters[index];

  let relationshipCount = 0;
  let sceneCount = 0;
  for (const entity of entities) {
    const source = entity.data.source as { id?: unknown } | undefined;
    const target = entity.data.target as { id?: unknown } | undefined;
    if (!source || !target || typeof source !== "object" || typeof target !== "object") continue;
    const sourceId = (source as { id?: unknown }).id;
    const targetId = (target as { id?: unknown }).id;
    if (sourceId === character.id || targetId === character.id) relationshipCount += 1;
    if (entity.type === "FEATURES_CHARACTER" && targetId === character.id) sceneCount += 1;
  }

  const artworkIds = entities
    .filter((e) => e.type === "Artwork" && readPointerId(e.data.character) === character.id)
    .map((e) => e.id);

  const publishedTakes = entities.filter(
    (e) =>
      e.type === "ArtworkTake" &&
      e.data.published === true &&
      artworkIds.includes(readPointerId(e.data.artwork) ?? ""),
  );
  const portraitTakeId =
    publishedTakes
      .map((t) => ({ id: t.id, when: readNestedText(t, "generation", "requested_at") ?? "" }))
      .sort((a, b) => (b.when > a.when ? 1 : -1))[0]?.id ?? null;

  return {
    characterId: character.id,
    characterName: character.name,
    relationshipCount,
    appearanceCount: artworkIds.length,
    sceneCount,
    portraitTakeId,
  };
}

// ---------------------------------------------------------------
// Universe Statistics (spec section 13)
// ---------------------------------------------------------------

export interface StatTile {
  key: string;
  label: string;
  count: number;
  section: StudioSection;
}

/** "Stories" has no dedicated Canon entity type in this Foundation --
 * a Book *is* its story container (Story Studio is a narrative view
 * over a Book's Scenes, not a separate entity, per the existing
 * `stories`/`story` stage in `SECTION_BY_STAGE`) -- so the Stories
 * tile counts Books, documented rather than silently duplicated. */
export function buildUniverseStatistics(entities: CanonEntity[]): StatTile[] {
  const count = (type: string) => entities.filter((e) => e.type === type).length;
  const publishedIllustrations = entities.filter(
    (e) => e.type === "ArtworkTake" && e.data.published === true,
  ).length;

  return [
    { key: "characters", label: "Characters", count: count("Character"), section: "characters" },
    { key: "stories", label: "Stories", count: count("Book"), section: "stories" },
    { key: "scenes", label: "Scenes", count: count("Scene"), section: "scene-planning" },
    { key: "books", label: "Books", count: count("Book"), section: "books" },
    { key: "illustrations", label: "Illustrations", count: publishedIllustrations, section: "artwork" },
    { key: "voice-lines", label: "Voice Lines", count: count("VoiceLine"), section: "artwork" },
    { key: "animations", label: "Animations", count: count("AnimationDirection"), section: "animation" },
    { key: "shorts", label: "Shorts", count: count("Reel"), section: "reel" },
  ];
}

// ---------------------------------------------------------------
// Recent Artwork Gallery (spec section 10)
// ---------------------------------------------------------------

export interface GalleryItem {
  takeId: string;
  artworkName: string;
  status: "Published" | "Approved" | "Rejected" | "Draft";
  requestedAt: string;
}

export function buildRecentArtworkGallery(entities: CanonEntity[], limit = 12): GalleryItem[] {
  const takes = entities.filter((e) => e.type === "ArtworkTake");

  const items: GalleryItem[] = [];
  for (const take of takes) {
    const requestedAt = readNestedText(take, "generation", "requested_at");
    if (!requestedAt) continue;

    const published = take.data.published === true;
    const approvalStatus = typeof take.data.approval_status === "string" ? take.data.approval_status : "";
    const status: GalleryItem["status"] = published
      ? "Published"
      : approvalStatus === "approved"
        ? "Approved"
        : approvalStatus === "rejected"
          ? "Rejected"
          : "Draft";

    items.push({ takeId: take.id, artworkName: take.name, status, requestedAt });
  }

  return items.sort((a, b) => (b.requestedAt > a.requestedAt ? 1 : -1)).slice(0, limit);
}

// ---------------------------------------------------------------
// Educational Progress (spec section 12)
// ---------------------------------------------------------------

export interface EducationalProgress {
  concepts: number;
  lessons: number;
  activities: number;
  assessments: number;
}

export function buildEducationalProgress(entities: CanonEntity[]): EducationalProgress {
  const count = (type: string) => entities.filter((e) => e.type === type).length;
  return {
    concepts: count("Concept"),
    lessons: count("Lesson"),
    activities: count("Activity"),
    assessments: count("Assessment"),
  };
}

// ---------------------------------------------------------------
// Production Readiness bars (spec section 7)
// ---------------------------------------------------------------

export interface ReadinessBar {
  key: string;
  label: string;
  percent: number;
  detail: string;
  tone: "success" | "brand" | "warning" | "danger" | "neutral";
}

const READINESS_PERCENT: Record<StageState, number> = {
  not_started: 0,
  blocked: 25,
  in_progress: 45,
  needs_review: 70,
  ready: 100,
  published: 100,
};

/** Reuses the same reconciled `journey` state `buildProductionJourney`
 * already computed (stage-vs-action contradictions already resolved
 * there, v1.10.1 item 9) rather than re-deriving readiness a second,
 * possibly-inconsistent way -- just renders a subset of the most
 * production-relevant stages as filled bars instead of badges. */
export function resolveProductionReadinessBars(journey: JourneyStage[]): ReadinessBar[] {
  const relevant = journey.filter((s) => ["book", "animation", "short-video"].includes(s.key));
  return relevant.map((stage) => ({
    key: stage.key,
    label: stage.label,
    percent: READINESS_PERCENT[stage.state],
    detail: stage.detail,
    tone:
      stage.state === "ready" || stage.state === "published"
        ? "success"
        : stage.state === "in_progress"
          ? "brand"
          : stage.state === "needs_review"
            ? "warning"
            : stage.state === "blocked"
              ? "danger"
              : "neutral",
  }));
}

// ---------------------------------------------------------------
// Creative Insights (spec section 14)
// ---------------------------------------------------------------

export interface CreativeInsight {
  id: string;
  text: string;
  section: StudioSection | null;
  entityId: string | null;
}

/** Rule-based recommendations derived entirely from the already-loaded
 * graph -- deliberately plain-language and framed as "what this means
 * for your universe" rather than diagnostic severity/code language
 * (that framing already exists on the Universe Diagnostics page).
 * Not literally AI-generated; the spec's "AI-powered" framing is
 * satisfied by the *tone* of the output, not a live model call --
 * consistent with every other "the graph already has it" derivation
 * in this module. */
export function buildCreativeInsights(entities: CanonEntity[]): CreativeInsight[] {
  const insights: CreativeInsight[] = [];

  const characters = entities.filter((e) => e.type === "Character");
  const sceneCountByCharacter = new Map<string, number>();
  for (const entity of entities) {
    if (entity.type !== "FEATURES_CHARACTER") continue;
    const targetId = readPointerId(entity.data.target);
    if (targetId) sceneCountByCharacter.set(targetId, (sceneCountByCharacter.get(targetId) ?? 0) + 1);
  }

  const topCharacters = [...sceneCountByCharacter.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 2);
  for (const [characterId, sceneCount] of topCharacters) {
    const character = characters.find((c) => c.id === characterId);
    if (!character || sceneCount === 0) continue;
    insights.push({
      id: `top-character-${characterId}`,
      text: `${character.name} appears in ${sceneCount} scene${sceneCount === 1 ? "" : "s"}.`,
      section: "characters",
      entityId: characterId,
    });
  }

  const artworkCharacterIds = new Set(
    entities.filter((e) => e.type === "Artwork").map((e) => readPointerId(e.data.character)),
  );
  const charactersWithoutArtwork = characters.filter((c) => !artworkCharacterIds.has(c.id));
  if (charactersWithoutArtwork.length > 0) {
    insights.push({
      id: "characters-without-artwork",
      text: `${charactersWithoutArtwork.length} character${charactersWithoutArtwork.length === 1 ? " has" : "s have"} no artwork yet.`,
      section: "characters",
      entityId: null,
    });
  }

  const books = entities.filter((e) => e.type === "Book");
  for (const book of books) {
    const percent = resolveBookCompletion(book, entities);
    if (percent === 100) {
      insights.push({
        id: `book-ready-${book.id}`,
        text: `${readText(book, "title") || book.name} is fully composed and ready for publishing.`,
        section: "books",
        entityId: book.id,
      });
    }
  }

  return insights.slice(0, 6);
}


// ---------------------------------------------------------------
// Character Carousel (spec section 11)
// ---------------------------------------------------------------

export interface CarouselCharacter {
  characterId: string;
  name: string;
  role: string | null;
  latestSceneName: string | null;
  portraitTakeId: string | null;
}

export function buildCharacterCarousel(entities: CanonEntity[]): CarouselCharacter[] {
  const characters = entities.filter((e) => e.type === "Character");

  const latestSceneByCharacter = new Map<string, { name: string; when: string }>();
  for (const entity of entities) {
    if (entity.type !== "FEATURES_CHARACTER") continue;
    const targetId = readPointerId(entity.data.target);
    const sceneId = readPointerId(entity.data.source);
    if (!targetId || !sceneId) continue;
    const scene = entities.find((e) => e.id === sceneId);
    if (!scene) continue;
    // No per-relationship timestamp exists -- use the Scene's own
    // narrative order (ScenePlan.sequence) as a stable "latest"
    // proxy instead of fabricating a date.
    const scenePlan = entities.find(
      (e) => e.type === "ScenePlan" && readPointerId(e.data.scene) === sceneId,
    );
    const sequence = typeof scenePlan?.data.sequence === "number" ? scenePlan.data.sequence : 0;
    const existing = latestSceneByCharacter.get(targetId);
    const existingSequence = existing ? Number(existing.when) : -1;
    if (!existing || sequence > existingSequence) {
      latestSceneByCharacter.set(targetId, { name: scene.name, when: String(sequence) });
    }
  }

  return characters.map((character) => {
    const artworkIds = entities
      .filter((e) => e.type === "Artwork" && readPointerId(e.data.character) === character.id)
      .map((e) => e.id);
    const publishedTakes = entities.filter(
      (e) =>
        e.type === "ArtworkTake" &&
        e.data.published === true &&
        artworkIds.includes(readPointerId(e.data.artwork) ?? ""),
    );
    const portraitTakeId =
      publishedTakes
        .map((t) => ({ id: t.id, when: readNestedText(t, "generation", "requested_at") ?? "" }))
        .sort((a, b) => (b.when > a.when ? 1 : -1))[0]?.id ?? null;

    return {
      characterId: character.id,
      name: character.name,
      role: readText(character, "role") || null,
      latestSceneName: latestSceneByCharacter.get(character.id)?.name ?? null,
      portraitTakeId,
    };
  });
}

// ---------------------------------------------------------------
// Upcoming Milestones (spec section 6)
// ---------------------------------------------------------------

export interface Milestone {
  id: string;
  label: string;
  reason: string;
}

/** Distinct from `rankNextActions` (which surfaces `recommended_
 * actions`, the priority-ranked "do this now" list already shown in
 * "Recommended Next Actions"): this reads `ProductionPlan.available_
 * actions` -- the broader forward-looking set of everything eligible
 * to run next, not just the top-priority pick -- for a genuine
 * "what's coming up" list rather than a re-labeled duplicate of the
 * existing section. No fabricated ETAs: the spec's mockup shows "with
 * ETA," but this Foundation has no scheduling data to compute one
 * from, so none is invented. */
export function buildUpcomingMilestones(plan: ProductionPlan | null): Milestone[] {
  if (!plan) return [];
  return plan.available_actions.slice(0, 6).map((action) => ({
    id: action.id,
    label: action.label,
    reason: action.reason,
  }));
}
