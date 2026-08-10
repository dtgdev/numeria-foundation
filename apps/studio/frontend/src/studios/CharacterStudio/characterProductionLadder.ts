import type { CanonEntity } from "../../api";
import type { StudioSection } from "../../app/StudioRegistry";
import { resolveHeroWorkflow } from "../../workflow";
import type { CharacterArtworkSummary, ReadinessResult } from "./characterProfile";

/**
 * v6.0.0 -- "Producer-First Architecture". A Character's real-world
 * production ladder ("Publish {Name}"), the artifact the PRD's
 * "biggest recommendation" asks for: treat the Character, not any
 * one Artwork/Story/Voice record, as the thing a creator is working
 * on. This is deliberately a thin *reprojection* of data this Studio
 * already computes -- `computeReadiness()` (14-dimension engine,
 * v1.25.0) and `getCharacterArtworks()` (v0.52.0) -- into the
 * PRD's own 11-step vocabulary (Character/Relationships/Appearance/
 * Portrait/Turnaround/Expressions/Story/Book Illustrations/Voice/
 * Animation/Publish). No new readiness signal is invented except one
 * (`book_illustrations`, see below), and that one is a real, direct
 * Canon query, not a guess.
 *
 * Honesty notes, since this ladder makes claims the rest of the app
 * doesn't quite make anywhere else:
 * - "Book Illustrations" has no existing per-Character signal
 *   anywhere in this Studio (`SceneArtwork` -- the entity type an
 *   illustrated Scene actually uses -- has no `HAS_ARTWORK`-style
 *   1-hop edge onto the Character the way portrait/turnaround/
 *   expression Artwork records do). This resolver computes it
 *   directly: true once any `SceneArtwork` whose `scene` pointer is
 *   one of this Character's own `storyAppearances` also carries a
 *   `published_take` pointer.
 * - v8.1.0 -- "Intelligent Resume Workflow": when this step is
 *   actionable (`illustrationsState === "available"`), its label and
 *   detail are enriched with `resolveHeroWorkflow()`'s own real,
 *   book-aware recommendation (`heroWorkflow.ts`, already computes
 *   "Illustrate Chapter N" via `mostActiveBookFor()`/
 *   `resolveBookWorkflow()`'s chapter-specific ladder) whenever that
 *   recommendation genuinely is the illustration step
 *   (`actionId === "book.illustrate"`) -- reconciling this ladder's
 *   own generic "Book Illustrations" label with the chapter-specific
 *   text the rest of the app (FrontDoor, Task Workspace) already
 *   shows for the same real gap, so the Character Workspace's single
 *   recommendation never disagrees with itself. Falls back to the
 *   honest generic label whenever no book is actively mid-
 *   illustration (done, blocked, or the hero's real next step lies
 *   elsewhere) -- never a guess.
 * - "Publish" has no dedicated Character-level concept in the Canon
 *   at all -- the real "Publish" gate in this app (Release Ceremony,
 *   `numeria_forge.production.release`) is a *Book*-level gate, not a
 *   Character-level one. This ladder's "Publish" step is a deliberate,
 *   named interpretation: the Character's own canonical Portrait is
 *   published to the Canon (the strongest "this Character is live"
 *   signal that already exists) -- documented here, and again in
 *   `docs/architecture/PRODUCER_FIRST_ARCHITECTURE.md`, so nobody
 *   mistakes it for a literal Book release gate.
 * - `blockedReason` is populated only where a real, defensible
 *   dependency exists in how this Canon actually works (Book
 *   Illustrations genuinely can't exist before the Character appears
 *   in a written Scene; Publish genuinely can't happen before a
 *   published Portrait exists). Every other incomplete step is
 *   labeled `"available"`, not `"blocked"` -- there is no real gate
 *   stopping a producer from generating a Turnaround before a
 *   Portrait, for example, so this resolver doesn't invent one.
 * - No time estimates ("8 minutes") -- there is no telemetry in this
 *   Canon recording how long any authored step actually took, and
 *   fabricating a number to match the PRD's mockup would be a made-up
 *   fact wearing a precise-looking mask. Declined, see the release
 *   docs.
 */

export type CharacterLadderStepKey =
  | "character"
  | "relationships"
  | "appearance"
  | "portrait"
  | "turnaround"
  | "expressions"
  | "story"
  | "book_illustrations"
  | "voice"
  | "animation"
  | "publish";

export type CharacterLadderStepState = "done" | "available" | "blocked";

export interface CharacterLadderStep {
  key: CharacterLadderStepKey;
  label: string;
  state: CharacterLadderStepState;
  detail: string;
  blockedReason: string | null;
  /** v7.0.0 -- "Numeria Navigates You". When `state === "blocked"`,
   * the ladder step key that's actually stopping this one -- the
   * PRD's "Blocking Must Become Guidance" ask ("Before we animate
   * Vector, we need: Voice, Scene Illustrations") taken only as far
   * as this ladder's two *real* gates go (`book_illustrations` needs
   * `story`; `publish` needs `portrait`). Lets the UI point a single
   * "Let's begin with {prerequisite} ->" action at the actual
   * blocking step instead of a dead click on the blocked one. `null`
   * for every "available" step -- there is no real prerequisite to
   * name for those. */
  blockedByStepKey: CharacterLadderStepKey | null;
  section: StudioSection;
}

export interface CharacterProductionLadder {
  missionLabel: string;
  steps: CharacterLadderStep[];
  completedCount: number;
  totalCount: number;
  percentComplete: number;
  currentStepLabel: string | null;
}

const READY_STATUSES = new Set(["authored", "resolved", "published"]);

function pointerId(value: unknown): string | null {
  if (value && typeof value === "object") {
    const id = (value as { id?: unknown }).id;
    return typeof id === "string" && id ? id : null;
  }
  return null;
}

export function resolveCharacterProductionLadder(
  character: CanonEntity,
  readiness: ReadinessResult,
  artworks: CharacterArtworkSummary[],
  storyAppearances: CanonEntity[],
  entities: CanonEntity[],
): CharacterProductionLadder {
  const dimension = (key: string) =>
    readiness.dimensions.find((entry) => entry.key === key) ?? null;

  const bonds = dimension("bonds");
  const visualIdentity = dimension("visual_identity");
  const symbol = dimension("symbol");
  const portrait = dimension("portrait");
  const story = dimension("story");
  const voiceLine = dimension("voice_line");
  const animation = dimension("animation");

  const turnaroundArtworks = artworks.filter(
    (artwork) => artwork.category === "turnaround",
  );
  const expressionArtworks = artworks.filter(
    (artwork) => artwork.category === "expression",
  );

  const sceneIds = new Set(storyAppearances.map((scene) => scene.id));
  let anyIllustration = false;
  let publishedIllustration = false;
  for (const entity of entities) {
    if (entity.type !== "SceneArtwork") continue;
    const sceneId = pointerId(entity.data.scene);
    if (!sceneId || !sceneIds.has(sceneId)) continue;
    anyIllustration = true;
    if (pointerId(entity.data.published_take)) {
      publishedIllustration = true;
    }
  }

  function categoryDone(list: CharacterArtworkSummary[]): boolean {
    return list.some((artwork) => artwork.approvalStatus === "approved");
  }

  const portraitDone = portrait?.status === "published";
  const storyDone = story?.status === "resolved";
  const appearanceDone =
    Boolean(visualIdentity && READY_STATUSES.has(visualIdentity.status)) &&
    Boolean(symbol && READY_STATUSES.has(symbol.status));
  const voiceDone = voiceLine?.status === "published";
  const animationDone = animation?.status === "authored";

  const illustrationsState: CharacterLadderStepState = publishedIllustration
    ? "done"
    : storyDone
      ? "available"
      : "blocked";

  // v8.1.0 -- "Intelligent Resume Workflow". Only consulted (and only
  // trusted) when this step is genuinely actionable; see the module
  // docstring's honesty note above for why "done"/"blocked" states
  // deliberately keep their original generic text instead.
  const heroIllustrationRec =
    illustrationsState === "available" ? resolveHeroWorkflow(character, entities) : null;
  const illustrationRecommendation =
    heroIllustrationRec?.actionId === "book.illustrate" ? heroIllustrationRec : null;

  const publishState: CharacterLadderStepState = portraitDone ? "done" : "blocked";

  const steps: CharacterLadderStep[] = [
    {
      key: "character",
      label: "Character",
      state: "done",
      detail: "This Character exists in the Canon.",
      blockedReason: null,
      blockedByStepKey: null,
      section: "characters",
    },
    {
      key: "relationships",
      label: "Relationships",
      state: bonds && READY_STATUSES.has(bonds.status) ? "done" : "available",
      detail: bonds?.detail ?? "No character bonds authored yet.",
      blockedReason: null,
      blockedByStepKey: null,
      section: "characters",
    },
    {
      key: "appearance",
      label: "Appearance",
      state: appearanceDone ? "done" : "available",
      detail: appearanceDone
        ? "Visual identity and symbol authored."
        : "Visual identity or symbol not fully authored yet.",
      blockedReason: null,
      blockedByStepKey: null,
      section: "character-appearance",
    },
    {
      key: "portrait",
      label: "Portrait",
      state: portraitDone ? "done" : "available",
      detail: portrait?.detail ?? "No portrait artwork authored yet.",
      blockedReason: null,
      blockedByStepKey: null,
      section: "artwork",
    },
    {
      key: "turnaround",
      label: "Turnaround",
      state: categoryDone(turnaroundArtworks) ? "done" : "available",
      detail:
        turnaroundArtworks.length > 0
          ? `${turnaroundArtworks.length} turnaround record${turnaroundArtworks.length === 1 ? "" : "s"} drafted.`
          : "No turnaround artwork authored yet.",
      blockedReason: null,
      blockedByStepKey: null,
      section: "artwork",
    },
    {
      key: "expressions",
      label: "Expressions",
      state: categoryDone(expressionArtworks) ? "done" : "available",
      detail:
        expressionArtworks.length > 0
          ? `${expressionArtworks.length} expression record${expressionArtworks.length === 1 ? "" : "s"} drafted.`
          : "No expression artwork authored yet.",
      blockedReason: null,
      blockedByStepKey: null,
      section: "artwork",
    },
    {
      key: "story",
      label: "Story",
      state: storyDone ? "done" : "available",
      detail: story?.detail ?? "Not yet featured in any Scene.",
      blockedReason: null,
      blockedByStepKey: null,
      section: "stories",
    },
    {
      key: "book_illustrations",
      label: illustrationRecommendation?.title ?? "Book Illustrations",
      state: illustrationsState,
      detail:
        illustrationRecommendation?.reason ??
        (publishedIllustration
          ? "A published Scene Illustration exists for a Scene this Character appears in."
          : anyIllustration
            ? "A Scene Illustration is drafted but not yet published."
            : "No Scene Illustration yet for a Scene this Character appears in."),
      blockedReason:
        illustrationsState === "blocked"
          ? "Book Illustrations need this Character to appear in a written Scene first."
          : null,
      blockedByStepKey: illustrationsState === "blocked" ? "story" : null,
      section: "scene-planning",
    },
    {
      key: "voice",
      label: "Voice",
      state: voiceDone ? "done" : "available",
      detail: voiceLine?.detail ?? "No VoiceLines authored yet.",
      blockedReason: null,
      blockedByStepKey: null,
      section: "characters",
    },
    {
      key: "animation",
      label: "Animation",
      state: animationDone ? "done" : "available",
      detail: animation?.detail ?? "No animation fields authored yet.",
      blockedReason: null,
      blockedByStepKey: null,
      section: "animation",
    },
    {
      key: "publish",
      label: "Publish",
      state: publishState,
      detail: portraitDone
        ? "The canonical portrait is published to the Canon."
        : "Not published yet.",
      blockedReason:
        publishState === "blocked"
          ? "Publish requires an approved, published Portrait first."
          : null,
      blockedByStepKey: publishState === "blocked" ? "portrait" : null,
      section: "artwork",
    },
  ];

  const completedCount = steps.filter((step) => step.state === "done").length;
  const currentStep = steps.find((step) => step.state !== "done") ?? null;

  return {
    missionLabel: `Publish ${character.name}`,
    steps,
    completedCount,
    totalCount: steps.length,
    percentComplete: Math.round((completedCount / steps.length) * 100),
    currentStepLabel: currentStep ? currentStep.label : null,
  };
}
