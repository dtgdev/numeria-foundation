import type { CanonEntity } from "../../api";
import type { ProductionPlan } from "../../api/productionStudio";
import type { StudioSection } from "../../app/StudioRegistry";
import { resolveBooks } from "../../studios/BookStudio/bookProfile";
import type { BookView, BookPageView } from "../../studios/BookStudio/bookProfile";
import {
  rankNextActions,
  resolveActionSection,
} from "../../studios/DashboardStudio/dashboardProfile";
import type { StageState } from "../../studios/DashboardStudio/dashboardProfile";
import { duplicateIdPaths } from "../../workflow/canonSafeSelection";

/** Pure, side-effect-free helpers for v1.13.0 ("Project Navigator &
 * Workflow Continuity"). Same "no new endpoint, the graph already
 * has it" convention every prior release's own `*Profile.ts` helper
 * follows -- this module adds nothing to the wire, it only re-shapes
 * data `useStudio()`'s `entities` and the already-fetched
 * `ProductionPlan` already carry into a scene-level navigation model
 * `bookProfile.ts`/`dashboardProfile.ts` don't quite expose on their
 * own: a clickable Book -> Scene -> Animation -> Short Video tree, a
 * "Smart Continue" pointing at a *specific* Scene/Character/Book
 * rather than only a stage, a per-Scene workspace summary, and
 * breadcrumb trails.
 *
 * Vocabulary note: the spec that drove this release calls the
 * top-level container "Project" and groups Scenes under "Chapter."
 * This Foundation's real Canon has neither a distinct Chapter entity
 * (a Book's Story *is* its scene sequence -- see `bookProfile.ts`'s
 * own note) nor does its `Project` entity type (v0.78.0, Workspace/
 * Project) mean "one creative production" -- it means an
 * organizational folder that can reference *several* Books. This
 * module's Navigator is therefore keyed on **Book**, not on the
 * spec's literal "Project"/"Chapter" nodes -- documented at length in
 * docs/architecture/PROJECT_NAVIGATOR.md.
 */

function readPointerId(value: unknown): string | null {
  if (value && typeof value === "object") {
    const id = (value as { id?: unknown }).id;
    return typeof id === "string" && id ? id : null;
  }
  return null;
}

function readText(entity: CanonEntity | null | undefined, key: string): string {
  if (!entity) return "";
  const value = entity.data[key];
  return typeof value === "string" && value.trim() ? value.trim() : "";
}

// ---------------------------------------------------------------
// Book Timeline (spec sections 3/4: Project Navigator tree +
// governed Workflow Graph, applied at Scene granularity)
// ---------------------------------------------------------------

export interface TimelineNode {
  key: string;
  label: string;
  detail: string;
  state: StageState;
  section: StudioSection | null;
  entityId: string | null;
}

export interface SceneTimelineNode extends TimelineNode {
  sceneId: string;
  pageId: string | null;
  pageNumber: number;
}

export interface BookTimeline {
  bookId: string;
  bookTitle: string;
  scenes: SceneTimelineNode[];
  animation: TimelineNode;
  shortVideo: TimelineNode;
}

function sceneNodeFromPage(page: BookPageView): SceneTimelineNode {
  const scene = page.dependencies.scene;

  if (!scene) {
    return {
      key: page.id,
      sceneId: "",
      pageId: page.id,
      pageNumber: page.pageNumber,
      label: page.title,
      state: "not_started",
      detail: "No Scene resolved",
      section: "scene-planning",
      entityId: null,
    };
  }

  const { artworkTake, narration } = page.dependencies;

  const artworkReady =
    Boolean(artworkTake) &&
    artworkTake!.data.published === true &&
    artworkTake!.data.approval_status === "approved";

  const narrationReady =
    Boolean(narration) && narration!.data.approval_status === "approved";

  let state: StageState;
  let detail: string;

  if (!artworkReady) {
    state = "in_progress";
    detail = "Illustration Needed";
  } else if (!narrationReady) {
    state = "needs_review";
    detail = "Voice Needed";
  } else {
    state = "ready";
    detail = "Ready";
  }

  return {
    key: scene.id,
    sceneId: scene.id,
    pageId: page.id,
    pageNumber: page.pageNumber,
    label: scene.name,
    state,
    detail,
    section: "artwork",
    entityId: scene.id,
  };
}

/** Builds the spec's "Book -> Scenes -> Animation -> Short Video"
 * tree for one Book, real-data-derived: Scene status comes from the
 * same Scene -> SceneArtwork -> ArtworkTake / BookPage -> Narration
 * walk `bookProfile.resolveBooks()` already does; Animation/Short
 * Video come from whether a Reel and an AnimationDirection exist for
 * this Book. Returns `null` when the Book id doesn't resolve to a
 * real Book. */
export function buildBookTimeline(
  entities: CanonEntity[],
  bookId: string,
): BookTimeline | null {
  const books = resolveBooks(entities);
  const book = books.find((b) => b.id === bookId) ?? null;
  if (!book) return null;

  const scenes = book.pages.map(sceneNodeFromPage);

  const reel = entities.find(
    (e) => e.type === "Reel" && readPointerId(e.data.book) === bookId,
  );

  const direction = reel
    ? entities.find(
        (e) =>
          e.type === "AnimationDirection" &&
          readPointerId(e.data.reel) === reel.id,
      )
    : undefined;

  const animation: TimelineNode = reel
    ? direction
      ? {
          key: "animation",
          label: "Animation",
          state: "ready",
          detail: "Direction attached",
          section: "animation",
          entityId: direction.id,
        }
      : {
          key: "animation",
          label: "Animation",
          state: "not_started",
          detail: "Not Started",
          section: "animation",
          entityId: reel.id,
        }
    : {
        key: "animation",
        label: "Animation",
        state: "not_started",
        detail: "No Reel yet",
        section: "reel",
        entityId: null,
      };

  const shortVideo: TimelineNode =
    animation.state === "ready"
      ? {
          key: "short-video",
          label: "Short Video",
          state: "not_started",
          detail: "Ready to Export",
          section: "reel",
          entityId: reel?.id ?? null,
        }
      : {
          key: "short-video",
          label: "Short Video",
          state: "blocked",
          detail: "Blocked by Animation",
          section: "reel",
          entityId: reel?.id ?? null,
        };

  return {
    bookId: book.id,
    bookTitle: book.title,
    scenes,
    animation,
    shortVideo,
  };
}

/** Every Book, sorted the same way `resolveBooks()` already sorts --
 * used by the Navigator/Context Banner to offer "which Book" when no
 * `activeBookId` has been chosen yet (e.g. first launch). */
export function resolveBookOptions(
  entities: CanonEntity[],
): Array<{ id: string; title: string }> {
  const duplicateIds = duplicateIdPaths(entities, "Book");
  return resolveBooks(entities)
    .filter((book) => !duplicateIds.has(book.id))
    .map((book) => ({ id: book.id, title: book.title }));
}

// ---------------------------------------------------------------
// Smart Continue (spec: "Continue Anywhere" / "Smart Continue")
// ---------------------------------------------------------------

export interface SmartContinue {
  /** e.g. "Scene 4", a Character's name, or a stage label when no
   * specific entity could be resolved from the action's own text. */
  target: string;
  /** e.g. "Generate Illustration". */
  action: string;
  reason: string;
  section: StudioSection;
  entityId: string | null;
}

const STAGE_FALLBACK_LABEL: Partial<Record<StudioSection, string>> = {
  world: "World",
  characters: "Characters",
  stories: "Story",
  "scene-planning": "Scene Planning",
  artwork: "Artwork",
  books: "Book",
  animation: "Animation",
  reel: "Short Video",
  production: "Production",
};

/** Upgrades `dashboardProfile.rankNextActions()`'s top pick (already
 * the deterministic, server-computed highest-priority action) with a
 * *specific* target name when one can be found -- "Continue -> Scene
 * 4 -> Generate Illustration" instead of only "Continue Production."
 * Resolution order: (1) a Scene/Character/Book whose name is
 * substring-matched inside the action's own `reason` text (validator
 * diagnostic messages routinely name the offending entity); (2)
 * failing that, for an artwork/scene-planning-routed action, the
 * first not-yet-ready Scene in the active Book's timeline (the
 * planner processes `STAGE_ORDER` in order, so the first incomplete
 * stage's action and the first incomplete Scene are almost always the
 * same one); (3) failing that, the stage's own label, so the caller
 * never has to handle `null`. */
export function resolveSmartContinue(
  entities: CanonEntity[],
  plan: ProductionPlan | null,
  timeline: BookTimeline | null,
): SmartContinue | null {
  const top = rankNextActions(plan)[0];
  if (!top) return null;

  const section = resolveActionSection(top);
  const haystack = `${top.label} ${top.reason}`.toLowerCase();

  const named = entities.find(
    (entity) =>
      (entity.type === "Scene" || entity.type === "Character" || entity.type === "Book") &&
      entity.name.length > 2 &&
      haystack.includes(entity.name.toLowerCase()),
  );

  if (named) {
    return {
      target: named.name,
      action: top.label,
      reason: top.reason,
      section,
      entityId: named.id,
    };
  }

  if ((section === "artwork" || section === "scene-planning") && timeline) {
    const firstIncomplete = timeline.scenes.find((scene) => scene.state !== "ready");
    if (firstIncomplete) {
      return {
        target: firstIncomplete.label,
        action: top.label,
        reason: top.reason,
        section,
        entityId: firstIncomplete.sceneId || null,
      };
    }
  }

  return {
    target: STAGE_FALLBACK_LABEL[section] ?? "Production",
    action: top.label,
    reason: top.reason,
    section,
    entityId: null,
  };
}

// ---------------------------------------------------------------
// Scene Workspace (spec: "Scene Workspace", "Production
// Dependencies")
// ---------------------------------------------------------------

export interface DependencyRef {
  label: string;
  section: StudioSection;
  entityId: string | null;
}

export interface SceneWorkspaceView {
  sceneId: string;
  sceneName: string;
  bookId: string | null;
  bookTitle: string | null;
  pageNumber: number | null;
  artworkState: StageState;
  artworkDetail: string;
  voiceState: StageState;
  voiceDetail: string;
  animationState: StageState;
  animationDetail: string;
  previousSceneId: string | null;
  nextSceneId: string | null;
  /** Spec: "What depends on me?" -- the downstream production
   * consumers of this Scene's illustration, so publishing impact is
   * visible before a creator changes it. */
  usedBy: DependencyRef[];
}

/** Resolves the one-Scene workspace view (Artwork/Voice/Animation/
 * Book status, Previous/Next Scene, "Used By") the spec's Scene
 * Workspace section asks for, by finding which Book (if any) the
 * Scene belongs to and reusing that Book's own `buildBookTimeline()`
 * output for both the status and the Previous/Next ordering. */
export function resolveSceneWorkspace(
  entities: CanonEntity[],
  sceneId: string,
): SceneWorkspaceView | null {
  const scene = entities.find((e) => e.id === sceneId && e.type === "Scene");
  if (!scene) return null;

  const books = resolveBooks(entities);
  let ownerBook: BookView | null = null;
  let ownerPage: BookPageView | null = null;

  for (const book of books) {
    const page = book.pages.find((p) => p.dependencies.scene?.id === sceneId);
    if (page) {
      ownerBook = book;
      ownerPage = page;
      break;
    }
  }

  const timeline = ownerBook ? buildBookTimeline(entities, ownerBook.id) : null;
  const sceneIndex = timeline ? timeline.scenes.findIndex((s) => s.sceneId === sceneId) : -1;

  const artworkTake = ownerPage?.dependencies.artworkTake ?? null;
  const artworkState: StageState = artworkTake
    ? artworkTake.data.published === true && artworkTake.data.approval_status === "approved"
      ? "published"
      : "in_progress"
    : "not_started";
  const artworkDetail = artworkTake
    ? artworkState === "published"
      ? "Published"
      : `${readText(artworkTake, "approval_status") || "Draft"}`
    : "Missing";

  const narration = ownerPage?.dependencies.narration ?? null;
  const voiceState: StageState = narration
    ? narration.data.approval_status === "approved"
      ? "published"
      : "in_progress"
    : "not_started";
  const voiceDetail = narration
    ? readText(narration, "approval_status") || "Draft"
    : "Missing";

  const animationState = timeline?.animation.state ?? "not_started";
  const animationDetail = timeline?.animation.detail ?? "Not Started";

  const usedBy: DependencyRef[] = [];
  if (ownerBook && ownerPage) {
    usedBy.push({
      label: `${ownerBook.title} -- Page ${ownerPage.pageNumber}`,
      section: "books",
      entityId: ownerBook.id,
    });
  }
  if (timeline && timeline.animation.state !== "not_started" && timeline.animation.entityId) {
    usedBy.push({
      label: "Animation",
      section: "animation",
      entityId: timeline.animation.entityId,
    });
  }

  return {
    sceneId,
    sceneName: scene.name,
    bookId: ownerBook?.id ?? null,
    bookTitle: ownerBook?.title ?? null,
    pageNumber: ownerPage?.pageNumber ?? null,
    artworkState,
    artworkDetail,
    voiceState,
    voiceDetail,
    animationState,
    animationDetail,
    previousSceneId:
      sceneIndex > 0 ? timeline!.scenes[sceneIndex - 1].sceneId || null : null,
    nextSceneId:
      sceneIndex >= 0 && sceneIndex < (timeline?.scenes.length ?? 0) - 1
        ? timeline!.scenes[sceneIndex + 1].sceneId || null
        : null,
    usedBy,
  };
}

// ---------------------------------------------------------------
// Breadcrumbs (spec: "Cross-Studio Breadcrumbs" / "Context Banner")
// ---------------------------------------------------------------

export interface BreadcrumbSegment {
  label: string;
  section: StudioSection | null;
  entityId: string | null;
}

/** Builds a `Dashboard > Book > Scene > Illustration`-shaped trail
 * from whatever's currently known about the creator's position --
 * every argument optional so callers can pass only what they have
 * (e.g. Scene Planning Studio knows a Scene but not necessarily which
 * downstream Studio the creator will open next). */
export function resolveBreadcrumbs(params: {
  /** v7.0.0 -- "Numeria Navigates You" ("Production Awareness"):
   * the Character currently being worked on, if any -- e.g. inside
   * Artwork/Animation/Story Studio while a Character is selected.
   * Rendered right after Dashboard and before Book/Scene, since a
   * Character isn't scoped to one Book the way a Scene is scoped to
   * one Book. */
  character?: { id: string; name: string } | null;
  book?: { id: string; title: string } | null;
  scene?: { id: string; name: string } | null;
  currentLabel?: string | null;
}): BreadcrumbSegment[] {
  const crumbs: BreadcrumbSegment[] = [
    { label: "Dashboard", section: "dashboard", entityId: null },
  ];

  if (params.character) {
    crumbs.push({
      label: params.character.name,
      section: "characters",
      entityId: params.character.id,
    });
  }

  if (params.book) {
    crumbs.push({ label: params.book.title, section: "books", entityId: params.book.id });
  }

  if (params.scene) {
    crumbs.push({
      label: params.scene.name,
      section: "scene-planning",
      entityId: params.scene.id,
    });
  }

  if (params.currentLabel) {
    crumbs.push({ label: params.currentLabel, section: null, entityId: null });
  }

  return crumbs;
}
