import { useEffect, useMemo, useState } from "react";

import {
  ARTWORK_CATEGORIES,
  approveArtworkTake,
  evaluateArtworkTakeIdentity,
  evaluateArtworkTakeQuality,
  generateForSceneTarget,
  generateForTarget,
  getArtwork,
  getCreativeBrief,
  getSceneIllustrationBrief,
  listSceneIllustrationTargets,
  publishArtworkTake,
  regenerateWithIdentityLock,
  rejectArtworkTake,
  requestManualIdentityOverride,
  requestManualQualityReview,
} from "../../../api/artwork-authoring";
import type {
  ArtworkDetail,
  ArtworkProviderOption,
  ArtworkTakeSummary,
  CreativeBriefResponse,
  ResolvedBibleStatus,
  SceneIllustrationBriefResponse,
  SceneIllustrationOption,
} from "../../../api/artwork-authoring";

import { listCharacters, listScenePlans } from "../../../api/scenePlanning";
import type { CharacterOption, ScenePlanSummary } from "../../../api/scenePlanning";

import { mediaUrl } from "../../../api/media";

import {
  buildScenePipeline,
  resolveDownstreamImpact,
  resolveSceneCreativeContext,
} from "./sceneStoryProfile";

import PublishedArtworkCard from "../../artwork/PublishedArtworkCard";
import ArtworkTakeGallery from "../../artwork/ArtworkTakeGallery";
import PublishTakeDialog from "../../artwork/PublishTakeDialog";
import QualityStatusPanel from "../../artwork/QualityStatusPanel";
import IdentityStatusPanel from "../../artwork/IdentityStatusPanel";
import { findPublishedTake, identityTone } from "../../../shared/artwork/artworkTakeProfile";

import { Badge, Button, Card, FormField } from "../../ui";
import type { BadgeTone } from "../../ui";
import { useStudio } from "../../../hooks";

import "./ArtworkGenerationPanel.css";

/** v5.6.0 -- local pointer-id reader, mirroring the same tiny helper
 * every other profile file in this codebase defines for itself
 * rather than sharing (see `artworkProfile.ts`'s own `readPointerId`)
 * -- reads a plain embedded `{ id: "..." }` pointer field. */
function pointerId(value: unknown): string | null {
  if (value && typeof value === "object") {
    const id = (value as { id?: unknown }).id;
    return typeof id === "string" && id ? id : null;
  }
  return null;
}

function qualityTone(status: string | undefined): BadgeTone {
  if (status === "PASS") return "success";
  if (status === "WARNING") return "warning";
  if (status === "FAIL") return "danger";
  return "neutral";
}

function statusTone(status: string): BadgeTone {
  if (status === "approved") return "warning";
  if (status === "rejected") return "danger";
  return "brand";
}

function statusLabel(status: string): string {
  if (status === "draft") return "Generated";
  if (status === "approved") return "Approved";
  if (status === "rejected") return "Rejected";
  return status;
}

/** Row of the "Resolved Creative Brief" -- a checkmark (or dash), the
 * governed input's own label, and (stacked underneath, not crammed
 * onto one line) the resolved record's own name -- never a prompt
 * fragment. Reads like a brief being assembled, not a form being
 * filled in. */
function CanonRow({
  label,
  status,
  onOpenAppearanceBible,
  onFix,
  fixLabel,
}: {
  label: string;
  status: ResolvedBibleStatus;
  //  v1.8.0 -- "Character Appearance Approval & Publishing Workflow"
  //  (Diagnostics section). Only ever passed for the "Appearance"
  //  row; every other row's `status.draft_id` is always absent so
  //  this branch never fires for them.
  onOpenAppearanceBible?: (draftId: string) => void;
  //  v5.7.0 -- "Pixar Polish" (critique item 6, verbatim: "Never
  //  tell me something is missing. Help me fix it."). Only ever
  //  rendered for the fully-unresolved case below (no draft at all)
  //  -- the draft-exists branch above already has its own dedicated
  //  "Open Appearance Bible" action.
  onFix?: () => void;
  fixLabel?: string;
}) {
  if (!status.resolved && status.draft_id) {
    return (
      <div className="artwork-generation-canon-row is-unresolved artwork-generation-canon-row-draft">
        <span
          className="artwork-generation-canon-check artwork-generation-canon-check-no"
          aria-hidden="true"
        >
          {"–"}
        </span>
        <div className="artwork-generation-canon-text">
          <span className="artwork-generation-canon-label">{label}</span>
          <span className="artwork-generation-canon-value">
            Character Appearance is Draft. Approve the Appearance Bible before
            it can govern portrait generation.
          </span>
        </div>
        {onOpenAppearanceBible && (
          <Button
            variant="ghost"
            onClick={() => onOpenAppearanceBible(status.draft_id as string)}
          >
            Open Appearance Bible
          </Button>
        )}
      </div>
    );
  }

  return (
    <div
      className={
        status.resolved
          ? "artwork-generation-canon-row"
          : "artwork-generation-canon-row is-unresolved"
      }
    >
      <span
        className={
          status.resolved
            ? "artwork-generation-canon-check artwork-generation-canon-check-yes"
            : "artwork-generation-canon-check artwork-generation-canon-check-no"
        }
        aria-hidden="true"
      >
        {status.resolved ? "✓" : "⚠"}
      </span>
      <div className="artwork-generation-canon-text">
        <span className="artwork-generation-canon-label">{label}</span>
        <span className="artwork-generation-canon-value">
          {status.resolved ? status.name : `${label} missing`}
        </span>
      </div>
      {!status.resolved && onFix && (
        <Button variant="ghost" onClick={onFix}>
          {fixLabel ?? `Create ${label}`}
        </Button>
      )}
    </div>
  );
}

/** v1.15.0 -- "Creative Interaction & Gallery Experience". Review
 * item 7, verbatim: "The Creative Brief should be richer -- a
 * scannable descriptor sentence instead of a raw field table." The
 * row-by-row `CanonRow` checklist (v1.6.2) still renders underneath,
 * unchanged -- this is a summary *above* it, not a replacement, built
 * from the exact same resolved names rather than a second resolution
 * pass. Only ever includes governed inputs that actually resolved;
 * an unresolved input is silently omitted here (its own `CanonRow`
 * below already says so explicitly). */
function briefDescriptor(statuses: Array<ResolvedBibleStatus | undefined>): string[] {
  return statuses
    .filter((status): status is ResolvedBibleStatus => Boolean(status?.resolved && status.name))
    .map((status) => status.name as string);
}

type ReadinessTone = "ok" | "warn" | "block";

interface ReadinessRow {
  label: string;
  tone: ReadinessTone;
}

function readinessIcon(tone: ReadinessTone): string {
  if (tone === "ok") return "✓";
  if (tone === "warn") return "⚠";
  return "✕";
}

/**
 * v1.6.1 -- "Artwork Generation Experience". The Target -> Resolved
 * Canon -> Provider -> Generate -> Preview -> Approve -> Publish flow
 * the release's own vision statement asks for: a producer picks a
 * Character (and, optionally, an Artwork Type and a Scene/ScenePlan),
 * sees exactly which of the five governed inputs (Style, Appearance,
 * Composition, Reference Set, Quality Profile) actually resolve for
 * that Character -- via `getCreativeBrief()`, the exact same
 * resolution `generate_take()` itself performs -- picks a Generation
 * Provider, and clicks one button. No prompt box anywhere in this
 * default view; the governed prompt `build_portrait_prompt()`
 * constructs is only ever visible behind the explicit "Advanced"
 * disclosure on a generated take, never something to author here.
 *
 * Every one of the five resolvers this panel calls into already
 * existed (v1.1.0 through v1.6.0) -- this is a new Studio surface
 * over already-built architecture, not new backend behavior; the one
 * genuinely new backend piece is `generate_for_target()`, which finds
 * or creates the right Artwork slot automatically so a producer never
 * needs to know or create one by hand first.
 *
 * v1.6.2 -- "Artwork Generation Experience Polish". A round of pure
 * UX feedback on the above, none of it a backend change: the
 * Generation Provider select now shows a producer-facing name and a
 * "Ready" badge instead of a raw `provider_id`; the Resolved Canon
 * checklist is now titled "Resolved Creative Brief" and reads as a
 * brief (label, then its resolved value on its own line) rather than
 * a flat table; a new Generation Readiness card sits directly above
 * the (now visually heavier) Generate button, gating it red only when
 * there's truly nothing to generate with (no Character, no ready
 * Provider) and warning-but-allowing when some optional governed
 * input hasn't been authored yet; the Target card shows a small
 * thumbnail of whatever Artwork already exists for this exact Target,
 * if any; and a fresh, successful generation gets a celebratory
 * result header that a merely-viewed prior Attempt does not.
 */
type GenerationMode = "character" | "scene";

export default function ArtworkGenerationPanel() {
  // v1.8.0 -- "Character Appearance Approval & Publishing Workflow"
  // (Diagnostics section). Powers the "Open Appearance Bible" one-click
  // action: selects the Draft CharacterAppearance entity and jumps the
  // Studio over to the Character Appearance section, mirroring the same
  // Context-driven navigation StudioApplication.tsx uses elsewhere.
  // v1.9.2 -- "Scene Illustration Generation UX Fix". `selectedId`/
  // `selectedEntity` read the same incoming cross-Studio selection
  // `handleOpenAppearanceBible` below already writes *to* -- Book
  // Studio's own "Open in Artwork Studio" action (v1.9.2) calls
  // `selectEntity(sceneArtworkId)` then `setActiveSection("artwork")`
  // before this panel ever mounts, so by the time it does, the
  // incoming SceneArtwork selection is already sitting in
  // `StudioContext`, waiting to be consumed below.
  const {
    entities,
    selectEntity,
    setActiveSection,
    refreshStudio,
    selectedId,
    selectedEntity,
    activeSceneId,
  } = useStudio();
  const handleOpenAppearanceBible = (draftId: string) => {
    selectEntity(draftId);
    setActiveSection("character-appearance");
  };

  const [characters, setCharacters] = useState<CharacterOption[]>([]);
  const [scenePlans, setScenePlans] = useState<ScenePlanSummary[]>([]);
  // v1.7.0 -- "Canon-Governed Character-Scene Selection". Distinguishes
  // "haven't resolved this Character's Scenes yet" (`false`) from "resolved,
  // and the Character has zero canonical Scene participation" (`true` with
  // an empty `scenePlans`) -- the empty-state message below must only ever
  // show once that resolution has actually completed, never during the
  // brief window before the very first fetch lands.
  const [scenePlansLoaded, setScenePlansLoaded] = useState(false);
  const [loadError, setLoadError] = useState("");

  // v1.6.6 -- "Scene Illustration Generation". The parallel production
  // path this release adds: "Character Artwork" (everything below,
  // unchanged since v1.6.1) resolves and generates against a
  // per-Character Artwork slot; "Scene Illustration" resolves and
  // generates against a Book's own SceneArtwork slot instead -- the
  // only difference is which slot is targeted, so Result Card/History
  // below stay completely unmodified and work for either mode as-is
  // (the backend's `get_artwork_detail()` already accepts both entity
  // types generically).
  const [mode, setMode] = useState<GenerationMode>("character");

  const [characterId, setCharacterId] = useState("");
  const [category, setCategory] = useState<string>(ARTWORK_CATEGORIES[0]);
  const [scenePlanId, setScenePlanId] = useState<string>("");
  const [providerId, setProviderId] = useState<string>("");

  const [brief, setBrief] = useState<CreativeBriefResponse | null>(null);
  const [briefLoading, setBriefLoading] = useState(false);
  const [briefError, setBriefError] = useState("");

  // v1.6.6 -- Scene Illustration's own Target -> Resolved Canon state,
  // parallel to the Character path's `brief`/`briefLoading`/
  // `briefError` above rather than reusing them -- the two response
  // shapes (`CreativeBriefResponse` vs `SceneIllustrationBriefResponse`)
  // have genuinely different fields (no Appearance/Reference Set/
  // ScenePlan on the Scene side), so keeping them separate avoids
  // fabricating always-empty rows for one mode or the other.
  const [sceneTargets, setSceneTargets] = useState<SceneIllustrationOption[]>([]);
  const [sceneArtworkId, setSceneArtworkId] = useState("");
  const [sceneBrief, setSceneBrief] = useState<SceneIllustrationBriefResponse | null>(null);
  const [sceneBriefLoading, setSceneBriefLoading] = useState(false);
  const [sceneBriefError, setSceneBriefError] = useState("");

  const [generating, setGenerating] = useState(false);
  const [generateError, setGenerateError] = useState("");

  const [artwork, setArtwork] = useState<ArtworkDetail | null>(null);
  const [lastTakeId, setLastTakeId] = useState<string | null>(null);
  // v1.6.2 -- true only immediately after a Generate click resolves;
  // cleared as soon as the Target changes or a producer browses to an
  // older Attempt via History's "View" -- the celebration belongs to
  // the click that produced it, not to every later look at the take.
  const [justGenerated, setJustGenerated] = useState(false);

  // v1.15.0 -- "Creative Interaction & Gallery Experience". "The
  // readiness section is informative... but creators don't think this
  // way. Summarize: Ready / N of M requirements satisfied / Missing:
  // .../ Open Missing Items." Collapsed by default; a producer who
  // wants the raw checklist (still exactly what v1.6.2 built) opens
  // it deliberately instead of reading past it every single time.
  const [readinessExpanded, setReadinessExpanded] = useState(false);

  const [takeBusyId, setTakeBusyId] = useState<string | null>(null);
  const [qualityBusyId, setQualityBusyId] = useState<string | null>(null);
  // v1.16.0 -- "Character Identity Consistency for Production". The
  // identity-evaluation sibling of `qualityBusyId` just above.
  const [identityBusyId, setIdentityBusyId] = useState<string | null>(null);
  // v1.6.6 -- surfaces `TakeActionResponse.recompiled_book_ids` (only
  // ever non-empty for a Scene Illustration publish) directly on the
  // same Publish click a producer already made -- the spec's own
  // "Publish -> Book immediately shows the new image" workflow, made
  // visible rather than just true.
  const [publishNotice, setPublishNotice] = useState("");

  const [showAdvanced, setShowAdvanced] = useState(false);

  // v1.14.2 -- "Artwork Take Gallery & Published Image Replacement".
  // `galleryOpen` drives the take-browsing modal opened by clicking
  // the published image or "View All Takes"; `publishCandidate` is
  // the take a producer picked to publish from inside that gallery
  // (grid selection or the comparison view) -- non-null only while
  // the confirmation dialog showing downstream impact is open.
  const [galleryOpen, setGalleryOpen] = useState(false);
  const [publishCandidate, setPublishCandidate] = useState<ArtworkTakeSummary | null>(null);

  useEffect(() => {
    listCharacters()
      .then((options) => {
        setCharacters(options);
        setCharacterId((current) => current || options[0]?.id || "");
      })
      .catch((caught: unknown) => {
        setLoadError(
          caught instanceof Error ? caught.message : "Failed to load Characters.",
        );
      });

    // v1.6.6 -- Scene Illustration's own picker. Empty is a
    // legitimate state (no Scene has a resolvable SceneArtwork slot
    // yet) -- never blocks the Character Artwork mode this panel
    // still defaults to.
    listSceneIllustrationTargets()
      .then((options) => {
        setSceneTargets(options);
        setSceneArtworkId((current) => current || options[0]?.scene_artwork_id || "");
      })
      .catch(() => {
        // Same reasoning as Scene Planning above.
      });
  }, []);

  // v1.9.2 -- "Scene Illustration Generation UX Fix". Consumes an
  // incoming cross-Studio selection: Book Studio's own "Open in
  // Artwork Studio" page action (v1.9.2) selects a SceneArtwork id and
  // switches to this section before this panel mounts. This is the
  // spec's own "Opening Artwork Studio from a Book page or Scene
  // page: open directly in Scene Illustration mode. Preselect the
  // originating Scene" requirement -- deliberately keyed on
  // `selectedId` (fires once per incoming navigation) rather than on
  // `selectedEntity` (which would also fire for every unrelated
  // context-menu selection this panel has no business reacting to),
  // and clears the selection immediately after consuming it so a
  // producer's later, manual mode/target choices are never fought
  // over by a stale navigation intent.
  useEffect(() => {
    if (!selectedId || !selectedEntity) return;
    if (selectedEntity.type !== "SceneArtwork") return;

    setMode("scene");
    setSceneArtworkId(selectedEntity.id);
    selectEntity(null);
  }, [selectedId, selectedEntity, selectEntity]);

  // v5.6.0 -- "The Art Department". The Artwork Workspace's queue
  // column (ArtworkStudio.tsx) selects a plain `Artwork` record --
  // not a `SceneArtwork` -- when a producer clicks a queue card, so
  // this Studio's Production rail (this panel, embedded unchanged)
  // opens already targeting that exact record instead of whatever
  // Character/category happened to be selected before. Mirrors the
  // SceneArtwork effect immediately above: keyed on `selectedId` so
  // it fires once per click, clears the selection after consuming it
  // so later manual Target changes are never fought over.
  useEffect(() => {
    if (!selectedId || !selectedEntity) return;
    if (selectedEntity.type !== "Artwork") return;

    const targetCharacterId = pointerId(selectedEntity.data.character);
    const targetCategory =
      typeof selectedEntity.data.category === "string" && selectedEntity.data.category
        ? selectedEntity.data.category
        : ARTWORK_CATEGORIES[0];

    setMode("character");
    if (targetCharacterId) setCharacterId(targetCharacterId);
    setCategory(targetCategory);
    selectEntity(null);
  }, [selectedId, selectedEntity, selectEntity]);

  // v1.16.3 -- "Navigator/Artwork Studio Scene Sync". The Navigator
  // (v1.13.0) and the breadcrumb/ContextBanner both read
  // `activeSceneId` directly out of `StudioContext` -- and
  // `activeSceneId` is localStorage-persisted (refresh-safe), so it's
  // often already set the instant this panel mounts, from a Scene
  // click made in an earlier session or from `ProductionSidebar`'s
  // "Illustration"/"Voice" row (which also just navigates here
  // without touching `selectedId`). Until this release, none of that
  // ever reached this panel's own Scene target picker: the mount
  // effect above always defaulted `sceneArtworkId` to whichever Scene
  // `listSceneIllustrationTargets()` happened to return first,
  // regardless of what the Navigator/breadcrumb were already showing
  // -- so a producer could see "The First Clue of Change" selected on
  // the left and "Derivative Meets Delta" targeted on the right, with
  // nothing to explain the mismatch. Deliberately a *separate* effect
  // from the `selectedId`-consuming one above rather than folded into
  // it: `activeSceneId` identifies a Scene, not a SceneArtwork, and
  // -- unlike `selectedId` -- is never cleared after being read, so
  // resolving it here (against `sceneTargets`, keyed by `scene_id`)
  // only ever re-runs when `activeSceneId` itself changes (a genuine
  // new Navigator selection) or when `sceneTargets` first finishes
  // loading, never on a producer's own later, manual Scene/Mode
  // choices inside this panel.
  useEffect(() => {
    if (!activeSceneId) return;

    const match = sceneTargets.find((option) => option.scene_id === activeSceneId);
    if (!match) return;

    setMode("scene");
    setSceneArtworkId(match.scene_artwork_id);
  }, [activeSceneId, sceneTargets]);

  // v1.7.0 -- "Canon-Governed Character-Scene Selection". Resolve
  // the Scene dropdown's contents from the Canon graph, scoped to
  // whichever Character is currently selected -- `listScenePlans()`'s
  // `character_id` filter walks `KnowledgeQuery.scenes_for_character()`
  // server-side (the same method the backend enforcement in
  // `generate_take()` and `GET /api/characters/{id}/scenes` both use),
  // never a client-side guess from names or prompts. The Selection
  // Reset Rule lives here too: `scenePlanId` is cleared *before* the
  // new list is requested, so a producer can never see (or submit) a
  // stale Scene selection that belonged to the previous Character --
  // even for the instant between switching Characters and the new
  // fetch resolving. Only runs in Character Artwork mode; Scene
  // Illustration mode has no Character-scoped Scene picker to filter.
  useEffect(() => {
    if (mode !== "character") return;

    setScenePlanId("");
    setScenePlansLoaded(false);

    if (!characterId) {
      setScenePlans([]);
      setScenePlansLoaded(true);
      return;
    }

    let cancelled = false;

    listScenePlans(null, characterId)
      .then((plans) => {
        if (cancelled) return;
        setScenePlans(plans);
      })
      .catch(() => {
        // Scene Planning content is optional -- an empty picker is a
        // legitimate state (no ScenePlans authored yet for this
        // Character's Scenes), not an error this panel should block on.
        if (!cancelled) setScenePlans([]);
      })
      .finally(() => {
        if (!cancelled) setScenePlansLoaded(true);
      });

    return () => {
      cancelled = true;
    };
  }, [mode, characterId]);

  // Re-resolve the Creative Brief every time the Character Target
  // changes, so the checklist is always describing what "Generate"
  // would currently do -- never a stale resolution from a prior
  // selection. Only runs while in Character Artwork mode.
  useEffect(() => {
    if (mode !== "character") return;
    setJustGenerated(false);

    if (!characterId) {
      setBrief(null);
      return;
    }

    let cancelled = false;
    setBriefLoading(true);
    setBriefError("");

    getCreativeBrief(characterId, category, scenePlanId || null)
      .then((loaded) => {
        if (cancelled) return;
        setBrief(loaded);
        setProviderId((current) => {
          if (current && loaded.providers.some((p) => p.provider_id === current)) {
            return current;
          }
          return loaded.providers.find((p) => p.is_default)?.provider_id
            ?? loaded.providers[0]?.provider_id
            ?? "";
        });
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setBriefError(
            caught instanceof Error ? caught.message : "Failed to resolve Canon.",
          );
        }
      })
      .finally(() => {
        if (!cancelled) setBriefLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [mode, characterId, category, scenePlanId]);

  // v1.6.6 -- Scene Illustration's own brief-resolution effect,
  // parallel to the one above -- mirrors it field-for-field except it
  // calls `getSceneIllustrationBrief()` and only runs in Scene
  // Illustration mode.
  useEffect(() => {
    if (mode !== "scene") return;
    setJustGenerated(false);

    if (!sceneArtworkId) {
      setSceneBrief(null);
      return;
    }

    let cancelled = false;
    setSceneBriefLoading(true);
    setSceneBriefError("");

    getSceneIllustrationBrief(sceneArtworkId)
      .then((loaded) => {
        if (cancelled) return;
        setSceneBrief(loaded);
        setProviderId((current) => {
          if (current && loaded.providers.some((p) => p.provider_id === current)) {
            return current;
          }
          return loaded.providers.find((p) => p.is_default)?.provider_id
            ?? loaded.providers[0]?.provider_id
            ?? "";
        });
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setSceneBriefError(
            caught instanceof Error ? caught.message : "Failed to resolve Canon.",
          );
        }
      })
      .finally(() => {
        if (!cancelled) setSceneBriefLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [mode, sceneArtworkId]);

  // Switching Generation Mode is switching Target entirely -- clear
  // whatever Result/History state belonged to the previous mode's
  // Target so a producer never sees a stale Artwork's takes labeled
  // under the mode they just switched to.
  useEffect(() => {
    setArtwork(null);
    setLastTakeId(null);
    setJustGenerated(false);
    setGenerateError("");
    setPublishNotice("");
  }, [mode]);

  // v1.14.2 -- "Artwork Take Gallery & Published Image Replacement".
  // `artwork` (the full take list) used to stay `null` until a
  // producer actually clicked Generate/Approve/Reject/Publish --
  // fine when the only consumer was the post-generate Result Card,
  // but `PublishedArtworkCard`/`ArtworkTakeGallery` need it the
  // moment a Target with existing takes is selected, so the
  // published image (or most recent take) is visible immediately,
  // per the spec's "the published image is the center of the
  // experience." `brief`/`sceneBrief.current_artwork.artwork_id` is
  // exactly the same Artwork/SceneArtwork slot id `getArtwork()`
  // already accepts (v1.6.2's own `ArtworkPreview.artwork_id`) --
  // still no new backend endpoint, just calling the existing one
  // earlier.
  useEffect(() => {
    const preview = mode === "character" ? brief?.current_artwork : sceneBrief?.current_artwork;
    if (!preview) {
      setArtwork(null);
      return;
    }
    let cancelled = false;
    getArtwork(preview.artwork_id)
      .then((loaded) => {
        if (!cancelled) setArtwork(loaded);
      })
      .catch(() => {
        // Non-fatal -- PublishedArtworkCard/gallery simply show
        // nothing new until the next successful load.
      });
    return () => {
      cancelled = true;
    };
  }, [mode, brief, sceneBrief]);

  const selectedCharacterName = useMemo(
    () => characters.find((c) => c.id === characterId)?.name ?? "",
    [characters, characterId],
  );

  // v1.7.0 -- "Canon-Governed Character-Scene Selection". True only
  // once the character-scoped Scene fetch has actually resolved (never
  // during the brief window right after switching characters, before
  // `scenePlansLoaded` flips back to `true`) and it came back empty --
  // the exact condition the requirement spec's Empty State applies to.
  // General Character artwork remains fully available either way,
  // since the Scene field itself stays optional.
  const hasNoCanonicalScenes = Boolean(characterId) && scenePlansLoaded && scenePlans.length === 0;

  const selectedSceneOption = useMemo(
    () => sceneTargets.find((s) => s.scene_artwork_id === sceneArtworkId) ?? null,
    [sceneTargets, sceneArtworkId],
  );

  // v1.14.2 -- shared label for PublishedArtworkCard / the gallery /
  // the publish confirmation dialog, so all three describe the same
  // Target the same way regardless of Generation Mode.
  const targetName = useMemo(
    () =>
      mode === "character"
        ? selectedCharacterName || "This Character"
        : selectedSceneOption?.scene_name || "This Scene",
    [mode, selectedCharacterName, selectedSceneOption],
  );

  // v1.11.0 -- "Scene Illustration Storytelling Pass". Every field
  // below is already sitting in `entities` -- the same full Canon
  // graph `useStudio()` loads once for the whole app -- so this is
  // pure client-side derivation, no new backend read. See
  // `sceneStoryProfile.ts`'s own doc comment for exactly which
  // already-authored fields (Story Cinematics' `narrative_beat`/
  // `atmosphere`, Scene Planning's `sequence`/`purpose`, Reel/
  // AnimationDirection pointers) feed each card below.
  const sceneCreativeContext = useMemo(
    () =>
      mode === "scene" && selectedSceneOption
        ? resolveSceneCreativeContext(selectedSceneOption.scene_id, entities)
        : null,
    [mode, selectedSceneOption, entities],
  );

  const scenePlanResolved = useMemo(
    () =>
      mode === "scene" && selectedSceneOption
        ? entities.some(
            (entity) =>
              entity.type === "ScenePlan" &&
              (entity.data.scene as { id?: unknown } | undefined)?.id ===
                selectedSceneOption.scene_id,
          )
        : false,
    [mode, selectedSceneOption, entities],
  );

  const downstreamImpact = useMemo(
    () =>
      mode === "scene" && selectedSceneOption
        ? resolveDownstreamImpact(
            selectedSceneOption.page_context.book_id,
            selectedSceneOption.page_context.book_title,
            entities,
          )
        : null,
    [mode, selectedSceneOption, entities],
  );

  const scenePipeline = useMemo(
    () =>
      mode === "scene" && selectedSceneOption
        ? buildScenePipeline({
            scenePlanned: scenePlanResolved,
            briefResolved: Boolean(sceneBrief),
            currentArtwork: sceneBrief?.current_artwork ?? null,
            bookPlaced: Boolean(selectedSceneOption.page_context.book_title),
          })
        : [],
    [mode, selectedSceneOption, scenePlanResolved, sceneBrief],
  );

  // v1.6.6 -- the one field genuinely shared between both briefs:
  // `providers` resolves identically regardless of mode (the domain
  // `artwork` provider registry has no notion of Character vs Scene),
  // so the Provider card and its readiness rows read from whichever
  // brief is active rather than duplicating the provider-selection
  // logic per mode.
  const activeProviders: ArtworkProviderOption[] =
    mode === "character" ? brief?.providers ?? [] : sceneBrief?.providers ?? [];

  const selectedProvider = useMemo(
    () => activeProviders.find((p) => p.provider_id === providerId) ?? null,
    [activeProviders, providerId],
  );

  // v1.6.2 -- "Generation Readiness". Nothing among the five governed
  // Bibles ever blocks Generate -- every one of them already resolves
  // "quiet if absent" (see `numeria_forge.artwork.pipeline`'s own
  // resolver contract), so a missing one is a warning, never a wall.
  // The only two things that truly block are having no Character and
  // having no ready Provider at all -- both mean there is nothing to
  // generate *with*, not just something ungoverned.
  // v1.6.3 -- "Real Provider Readiness" extends this card with real
  // provider-diagnostic rows. Blocking conditions (spec's own list,
  // verbatim): no Character; no selected provider; provider not
  // registered; provider disabled; credentials missing; invalid
  // provider configuration. Nonblocking warnings: Appearance missing;
  // Reference Set missing; selected provider doesn't support
  // reference images; optional Scene Plan absent. Every governed
  // Bible still resolves "quiet if absent" server-side (see
  // `numeria_forge.artwork.pipeline`'s own resolver contract) -- a
  // missing one is always a warning here, never a wall; only "there
  // is nothing to generate with at all" (no Character, no ready
  // Provider) truly blocks.
  const providerDiagnosticLabels: Record<string, string> = {
    "generation.provider-not-registered": "Provider Not Registered",
    "generation.provider-disabled": "Provider Disabled",
    "generation.credentials-missing": "Provider Credentials Missing",
    "generation.configuration-invalid": "Provider Configuration Invalid",
    "generation.model-missing": "Provider Configuration Invalid",
    "generation.output-format-unsupported": "Provider Configuration Invalid",
    "generation.output-size-invalid": "Provider Configuration Invalid",
    "generation.provider-not-ready": "Provider Not Ready",
  };

  const readiness = useMemo(() => {
    const rows: ReadinessRow[] = [];

    // v1.6.6 -- the one truly mode-specific readiness row: Character
    // Artwork blocks with no Character selected, Scene Illustration
    // blocks with no Scene selected. Everything else below (provider
    // readiness, governed-Bible warnings) is shared -- only which
    // Bible fields exist differs by mode.
    if (mode === "character") {
      const hasCharacter = Boolean(characterId);
      rows.push({
        label: hasCharacter ? "Character Selected" : "No Character Selected",
        tone: hasCharacter ? "ok" : "block",
      });
    } else {
      const hasScene = Boolean(sceneArtworkId);
      rows.push({
        label: hasScene ? "Scene Selected" : "No Scene Selected",
        tone: hasScene ? "ok" : "block",
      });
    }

    if (!providerId) {
      rows.push({ label: "No Provider Selected", tone: "block" });
    } else if (!selectedProvider?.ready) {
      const diagnosticLabels = (selectedProvider?.diagnostics ?? [])
        .map((d) => providerDiagnosticLabels[d.code])
        .filter((label, index, all): label is string => Boolean(label) && all.indexOf(label) === index);

      if (diagnosticLabels.length > 0) {
        for (const label of diagnosticLabels) {
          rows.push({ label, tone: "block" });
        }
      } else {
        rows.push({ label: "Provider Not Ready", tone: "block" });
      }
    } else {
      rows.push({ label: "Provider Ready", tone: "ok" });
    }

    // v1.6.6 -- Scene Illustration only ever resolves Style,
    // Composition, and Quality Profile (`generate_scene_take()` has
    // no Appearance/Reference Set/ScenePlan concept at all -- see
    // `SceneIllustrationBriefResponse`'s own narrower field set), so
    // the governed-Bible checklist below reads from whichever brief
    // is active and only lists the fields that mode's brief actually
    // has.
    const bibleFields: Array<[string, ResolvedBibleStatus | undefined]> =
      mode === "character"
        ? brief
          ? [
              ["Style", brief.style],
              ["Appearance", brief.appearance],
              ["Composition", brief.composition],
              ["Reference Set", brief.reference_set],
              ["Quality Profile", brief.quality_profile],
            ]
          : []
        : sceneBrief
          ? [
              ["Style", sceneBrief.style],
              ["Composition", sceneBrief.composition],
              ["Quality Profile", sceneBrief.quality_profile],
            ]
          : [];

    const activeBriefPresent = mode === "character" ? Boolean(brief) : Boolean(sceneBrief);
    const resolvedCount = bibleFields.filter(([, status]) => status?.resolved).length;
    const foundationCore =
      mode === "character"
        ? brief
          ? brief.style.resolved && brief.composition.resolved && brief.quality_profile.resolved
          : false
        : sceneBrief
          ? sceneBrief.style.resolved && sceneBrief.composition.resolved && sceneBrief.quality_profile.resolved
          : false;

    if (activeBriefPresent) {
      rows.push({
        label: foundationCore ? "Canon Complete" : "Canon Incomplete",
        tone: foundationCore ? "ok" : "warn",
      });

      for (const [label, status] of bibleFields) {
        if (!status?.resolved) {
          rows.push({ label: `${label} Missing`, tone: "warn" });
        }
      }
    }

    // Only a meaningful warning once a Reference Set actually resolved
    // for this Character -- otherwise "doesn't support reference
    // images" is a moot fact about a capability nothing would use
    // anyway, and once the provider itself isn't even registered
    // (`provider_kind === "unknown"`) it has no real capability to
    // report at all. Never applies in Scene Illustration mode -- a
    // scene-illustration take never resolves a Reference Set.
    if (
      mode === "character" &&
      selectedProvider &&
      brief?.reference_set.resolved &&
      selectedProvider.provider_kind !== "unknown" &&
      !selectedProvider.supports_reference_images
    ) {
      rows.push({
        label: `${selectedProvider.display_name} Doesn't Support Reference Images`,
        tone: "warn",
      });
    }

    // v1.16.1 -- "Identity Evaluation Skip-State and Rejection-Gate
    // Fix". A Turnaround is a standing character-reference sheet, not
    // tied to any one Scene -- it never needs, and should never be
    // dinged for lacking, a Scene Plan link. Every other category can
    // still reasonably be scene-specific, so this stays scoped to
    // exactly the one category that structurally never applies,
    // rather than loosening the check for all of Character Artwork.
    // v3.7.0 -- "Hero Signature Portrait System". A Hero Signature
    // Portrait is a standing, canonical reference image exactly like
    // a Turnaround -- not tied to any one Scene -- so it never needs,
    // and should never be dinged for lacking, a Scene Plan link
    // either. Same reasoning v1.16.1 already applied to Turnaround.
    if (
      mode === "character" &&
      category !== "turnaround" &&
      category !== "signature_portrait"
    ) {
      if (scenePlanId) {
        rows.push({ label: "Scene Linked", tone: "ok" });
      } else if (brief) {
        rows.push({ label: "Scene Plan Not Linked", tone: "warn" });
      }
    }

    const blocked = rows.some((row) => row.tone === "block");
    const warned = rows.some((row) => row.tone === "warn");
    const overall: ReadinessTone = blocked ? "block" : warned ? "warn" : "ok";

    // v1.15.0 -- "Creative Interaction & Gallery Experience". The
    // review's own mockup: "Ready: 3 of 6 requirements satisfied /
    // Missing: Appearance, Reference Set, Scene Link." `okCount`/
    // `missingRows` are pure derivations of the same `rows` array
    // above -- no new readiness logic, just a summarized read of it.
    const okCount = rows.filter((row) => row.tone === "ok").length;
    const missingRows = rows.filter((row) => row.tone !== "ok");

    return {
      rows,
      overall,
      resolvedCount,
      resolvedTotal: bibleFields.length,
      okCount,
      missingRows,
    };
  }, [mode, characterId, category, sceneArtworkId, providerId, selectedProvider, brief, sceneBrief, scenePlanId]);

  async function refreshArtwork(artworkId: string) {
    const loaded = await getArtwork(artworkId);
    setArtwork(loaded);
  }

  async function handleGenerate() {
    if (readiness.overall === "block") return;

    setGenerating(true);
    setGenerateError("");
    setJustGenerated(false);

    try {
      // v1.6.6 -- the only branch in this whole handler: which Target
      // is being generated against. Everything downstream (setting
      // `lastTakeId`, calling `refreshArtwork`, the celebration flag)
      // is identical either way, since both responses carry the same
      // take_id/image_path/width/height/validation shape.
      if (mode === "character") {
        if (!characterId) return;

        const result = await generateForTarget({
          character_id: characterId,
          category,
          scene_plan_id: scenePlanId || null,
          provider_id: providerId || null,
        });

        setBrief(result.brief);
        setLastTakeId(result.take_id);
        await refreshArtwork(result.artwork_id);
      } else {
        if (!sceneArtworkId) return;

        const result = await generateForSceneTarget({
          scene_artwork_id: sceneArtworkId,
          provider_id: providerId || null,
        });

        setSceneBrief(result.brief);
        setLastTakeId(result.take_id);
        await refreshArtwork(result.scene_artwork_id);
      }

      setJustGenerated(true);
    } catch (caught) {
      setGenerateError(
        caught instanceof Error ? caught.message : "Failed to generate artwork.",
      );
    } finally {
      setGenerating(false);
    }
  }

  async function handleTakeAction(
    takeId: string,
    action: "approve" | "reject" | "publish",
  ) {
    if (!artwork) return;

    setTakeBusyId(takeId);
    setPublishNotice("");

    try {
      if (action === "approve") await approveArtworkTake(takeId);
      else if (action === "reject") await rejectArtworkTake(takeId, "Rejected in Studio.");
      else {
        // v1.6.6 -- surface an automatic Book recompile (only ever
        // triggered for a Scene Illustration publish) directly on
        // this same click -- see `ArtworkTakeActionResponse.
        // recompiled_book_ids`'s own doc comment in the api client.
        //
        // v1.9.1 -- "Published Scene Artwork Propagation Fix". The
        // backend's own `message` is now already the fully-formed
        // "Book updated -- <title> now uses Take <n>." string (built
        // from real Book titles, not ids) whenever
        // `books_refreshed` is true, so this just surfaces it
        // verbatim rather than re-deriving a lesser version of the
        // same sentence from `recompiled_book_ids`.
        const result = await publishArtworkTake(takeId);
        if (result.books_refreshed) {
          setPublishNotice(result.message);
          // v1.9.1 -- "Published Scene Artwork Propagation Fix". The
          // shared `StudioContext` entity list is what Book Studio's
          // own `bookProfile.ts` derives its page-dependency view
          // from (including which ArtworkTake it thinks is live for
          // each Scene) -- refreshing it here is "refresh Canon;
          // invalidate the Book query" from this same Publish click,
          // so Book Studio shows the newly published take immediately
          // the next time it's opened, without a producer needing to
          // separately reload the page.
          void refreshStudio();
        } else if (result.recompiled_book_ids.length > 0) {
          setPublishNotice(
            `Book updated: ${result.recompiled_book_ids.join(", ")}.`,
          );
        }
      }

      await refreshArtwork(artwork.id);
    } catch (caught) {
      setGenerateError(
        caught instanceof Error ? caught.message : `Failed to ${action} take.`,
      );
    } finally {
      setTakeBusyId(null);
    }
  }

  async function handleEvaluateQuality(takeId: string) {
    if (!artwork) return;

    setQualityBusyId(takeId);

    try {
      await evaluateArtworkTakeQuality(takeId);
      await refreshArtwork(artwork.id);
    } catch (caught) {
      setGenerateError(
        caught instanceof Error ? caught.message : "Failed to evaluate quality.",
      );
    } finally {
      setQualityBusyId(null);
    }
  }

  // v1.14.3 -- "Artwork Quality Evaluation Transparency". A governed
  // fallback for exactly the case the evaluator itself cannot help
  // with: `quality.status === "ERROR"`. This never marks the
  // automated evaluation as passed -- it records a separate
  // `manual_review` block alongside whatever the (failed) automated
  // result already says, per the spec's "Manual approval must never
  // silently mark the automated evaluation as passed."
  async function handleRequestManualReview(takeId: string, reason: string) {
    if (!artwork) return;

    setQualityBusyId(takeId);

    try {
      await requestManualQualityReview(takeId, reason);
      await refreshArtwork(artwork.id);
    } catch (caught) {
      setGenerateError(
        caught instanceof Error ? caught.message : "Failed to record manual review.",
      );
    } finally {
      setQualityBusyId(null);
    }
  }

  // v1.16.0 -- "Character Identity Consistency for Production". The
  // identity-evaluation sibling of `handleEvaluateQuality()` above.
  async function handleEvaluateIdentity(takeId: string) {
    if (!artwork) return;

    setIdentityBusyId(takeId);

    try {
      await evaluateArtworkTakeIdentity(takeId);
      await refreshArtwork(artwork.id);
    } catch (caught) {
      setGenerateError(
        caught instanceof Error ? caught.message : "Failed to evaluate identity continuity.",
      );
    } finally {
      setIdentityBusyId(null);
    }
  }

  // The identity-evaluation sibling of `handleRequestManualReview()` --
  // never rewrites the automated per-Character status/score/drift,
  // only records an `override:` sub-block alongside them.
  async function handleRequestIdentityOverride(
    takeId: string,
    characterId: string,
    reason: string,
  ) {
    if (!artwork) return;

    setIdentityBusyId(takeId);

    try {
      await requestManualIdentityOverride(takeId, characterId, reason);
      await refreshArtwork(artwork.id);
    } catch (caught) {
      setGenerateError(
        caught instanceof Error ? caught.message : "Failed to record identity override.",
      );
    } finally {
      setIdentityBusyId(null);
    }
  }

  // v1.16.0's own "Regenerate with Identity Lock" action -- a distinct
  // action from the plain Regenerate button: a new ArtworkTake for the
  // same slot, re-resolving each participating Character's *current*
  // governing identity reference rather than reusing the failed take's
  // own stale one. The prior take stays in history untouched.
  async function handleRegenerateWithIdentityLock(takeId: string) {
    if (!artwork) return;

    setTakeBusyId(takeId);

    try {
      const result = await regenerateWithIdentityLock(takeId);
      setLastTakeId(result.take_id);
      setJustGenerated(true);
      await refreshArtwork(artwork.id);
    } catch (caught) {
      setGenerateError(
        caught instanceof Error
          ? caught.message
          : "Failed to regenerate with identity lock.",
      );
    } finally {
      setTakeBusyId(null);
    }
  }

  const lastTake = artwork?.takes.find((take) => take.id === lastTakeId) ?? null;

  return (
    <div className="artwork-generation-panel">
      {/* v1.11.0 -- "Scene Illustration Storytelling Pass". The
          header itself now tells a producer which of the two very
          different workflows they're in, instead of the generic
          "Generate Artwork / Pick a Character" copy every mode used
          to share -- moved here (rather than staying in
          `ArtworkStudio.tsx`'s static wrapper) because only this
          component owns `mode`. */}
      <header className="artwork-generation-header">
        <p className="artwork-generation-eyebrow">ARTWORK PIPELINE</p>
        {mode === "scene" ? (
          <>
            <h2>Generate Scene Illustration</h2>
            <p>
              Create the published illustration for a story scene. The
              illustration will be reviewed, approved, and published into
              Books, Reels, and Animation.
            </p>
          </>
        ) : (
          <>
            <h2>Generate Character Artwork</h2>
            <p>Create reusable artwork assets for a character.</p>
            <ul className="artwork-generation-header-examples">
              <li>Turnarounds</li>
              <li>Expressions</li>
              <li>Costumes</li>
              <li>Props</li>
            </ul>
          </>
        )}
      </header>

      {/* v1.6.6 -- "Scene Illustration Generation". The one control
          that decides everything below it: which kind of Artwork slot
          Generate resolves and targets. Character Artwork is this
          panel's original, unchanged flow (v1.6.1 onward); Scene
          Illustration is the new parallel production path that
          targets the SceneArtwork slot a Book's own page already
          references, so a Publish on that take can update the Book
          (see the automatic-recompile note near handleTakeAction). */}
      <Card title="Generation Mode" className="artwork-generation-mode-card">
        <div className="artwork-generation-mode-toggle" role="radiogroup" aria-label="Generation Mode">
          <label
            className={
              mode === "character"
                ? "artwork-generation-mode-option is-selected"
                : "artwork-generation-mode-option"
            }
          >
            <input
              type="radio"
              name="generation-mode"
              value="character"
              checked={mode === "character"}
              onChange={() => setMode("character")}
            />
            Character Artwork
          </label>
          <label
            className={
              mode === "scene"
                ? "artwork-generation-mode-option is-selected"
                : "artwork-generation-mode-option"
            }
          >
            <input
              type="radio"
              name="generation-mode"
              value="scene"
              checked={mode === "scene"}
              onChange={() => setMode("scene")}
            />
            Scene Illustration
          </label>
        </div>
      </Card>

      {/* ------------------------------------------------------ Target */}
      <Card title="Target" className="artwork-generation-target-card">
        <div className="artwork-generation-target-layout">
          {mode === "character" ? (
            <div className="artwork-generation-target-fields">
              <FormField label="Character" required>
                <select
                  className="artwork-generation-select"
                  value={characterId}
                  onChange={(event) => setCharacterId(event.target.value)}
                >
                  {characters.length === 0 && <option value="">No Characters found</option>}
                  {characters.map((character) => (
                    <option key={character.id} value={character.id}>
                      {character.name}
                    </option>
                  ))}
                </select>
              </FormField>

              <FormField
                label="Scene"
                description={
                  hasNoCanonicalScenes
                    ? undefined
                    : "Optional -- ties this generation to a specific Scene Plan for production provenance."
                }
                error={
                  hasNoCanonicalScenes
                    ? "No scenes are canonically associated with this character. Add the character to a scene in Scene Planning Studio before generating scene-specific character artwork."
                    : undefined
                }
              >
                <select
                  className="artwork-generation-select"
                  value={scenePlanId}
                  onChange={(event) => setScenePlanId(event.target.value)}
                  disabled={hasNoCanonicalScenes}
                >
                  <option value="">Optional</option>
                  {scenePlans.map((plan) => (
                    <option key={plan.id} value={plan.id}>
                      {plan.book_title} -- {plan.name}
                    </option>
                  ))}
                </select>
              </FormField>

              <FormField label="Artwork Type">
                <select
                  className="artwork-generation-select"
                  value={category}
                  onChange={(event) => setCategory(event.target.value)}
                >
                  {ARTWORK_CATEGORIES.map((value) => (
                    <option key={value} value={value}>
                      {value === "signature_portrait"
                        ? "Hero Signature Portrait"
                        : value.charAt(0).toUpperCase() + value.slice(1)}
                    </option>
                  ))}
                </select>
              </FormField>
            </div>
          ) : (
            <div className="artwork-generation-target-fields">
              {/* v1.6.6 -- Scene is the only required field here; the
                  Character(s) are inferred from the Scene's own
                  `participants`, never picked separately (a scene-
                  illustration prompt is built entirely from the
                  Scene's own governed fields -- see
                  `build_scene_prompt()`). Layout/Page are read-only
                  display of where this Scene already sits inside a
                  Book, resolved server-side by `_resolve_scene_page_
                  context()` -- absent entirely when the Scene hasn't
                  been placed into a Book's page_ids yet. */}
              <FormField label="Scene" required>
                <select
                  className="artwork-generation-select"
                  value={sceneArtworkId}
                  onChange={(event) => setSceneArtworkId(event.target.value)}
                >
                  {sceneTargets.length === 0 && (
                    <option value="">No Scenes with an Illustration slot found</option>
                  )}
                  {sceneTargets.map((option) => (
                    <option key={option.scene_artwork_id} value={option.scene_artwork_id}>
                      {option.scene_name}
                    </option>
                  ))}
                </select>
              </FormField>

              {/* v1.11.0 -- "Scene Illustration Storytelling Pass".
                  Replaces the old plain "Character(s)" / "Book
                  Placement" fields with a single storytelling strip:
                  which numbered scene this is, where it lives in the
                  Book, and who's in it -- so a producer instantly
                  knows which page/book they're about to affect,
                  exactly the spec's own "instead of just showing the
                  scene name" ask. */}
              <div className="artwork-generation-scene-story">
                <div className="artwork-generation-scene-story-heading">
                  {sceneCreativeContext?.sequence != null && (
                    <Badge tone="brand">Scene {sceneCreativeContext.sequence}</Badge>
                  )}
                  <strong>{selectedSceneOption?.scene_name ?? "Select a Scene"}</strong>
                </div>

                <p className="artwork-generation-scene-placement-line">
                  {selectedSceneOption?.page_context.book_title ? (
                    <>
                      Book: <strong>{selectedSceneOption.page_context.book_title}</strong>
                      {selectedSceneOption.page_context.page_number != null
                        ? ` -- Page ${selectedSceneOption.page_context.page_number}`
                        : ""}
                      {selectedSceneOption.page_context.layout_name
                        ? ` -- Layout: ${selectedSceneOption.page_context.layout_name}`
                        : ""}
                    </>
                  ) : (
                    "Not yet placed in a Book"
                  )}
                </p>

                <div className="artwork-generation-scene-characters">
                  {selectedSceneOption && selectedSceneOption.participants.length > 0 ? (
                    selectedSceneOption.participants.map((participant) => (
                      <span
                        key={participant.id}
                        className="artwork-generation-character-chip"
                        title={
                          participant.reference_set_id
                            ? `Visual Reference: ${participant.reference_role ?? "reference image"} anchors this character's identity in generation`
                            : "No Character Artwork reference set yet -- this character is in Character Bootstrap"
                        }
                      >
                        {participant.reference_take_id ? (
                          <img
                            className="artwork-generation-character-chip-thumb"
                            src={mediaUrl("artwork-take", participant.reference_take_id)}
                            alt=""
                            aria-hidden="true"
                          />
                        ) : (
                          <span aria-hidden="true">{"\u{1F464}"}</span>
                        )}
                        {participant.name}
                        {participant.reference_set_id && (
                          <span
                            className="artwork-generation-character-chip-reference-badge"
                            aria-label="Visual reference anchored"
                          >
                            {"\u{1F517}"}
                          </span>
                        )}
                      </span>
                    ))
                  ) : (
                    <span className="artwork-generation-scene-placement is-unplaced">
                      No characters listed
                    </span>
                  )}
                </div>
                {selectedSceneOption &&
                  selectedSceneOption.participants.length > 0 &&
                  selectedSceneOption.participants.some((p) => p.reference_set_id) && (
                    <p className="artwork-generation-scene-reference-note">
                      {"\u{1F517}"} Visual Reference -- published Character Artwork will be sent
                      to the provider as an Identity Lock anchor for the character(s) marked
                      above.
                    </p>
                  )}

                {sceneBrief?.current_artwork && (
                  <Button requires="media.generate"
                    variant="secondary"
                    className="artwork-generation-scene-story-cta"
                    onClick={handleGenerate}
                    disabled={generating || readiness.overall === "block"}
                  >
                    Create Another Illustration
                  </Button>
                )}
              </div>
            </div>
          )}
        </div>

        {loadError && <p className="artwork-generation-error">{loadError}</p>}
      </Card>

      {/* v1.14.2 -- "Artwork Take Gallery & Published Image
          Replacement". The published image is now the visual anchor
          of the page, immediately below the Target picker -- large,
          clickable, opens the take gallery. Replaces the old small
          `.artwork-generation-target-thumb`. */}
      <PublishedArtworkCard
        artwork={artwork}
        targetName={targetName}
        onViewTakes={() => setGalleryOpen(true)}
        onGenerateNew={handleGenerate}
        generating={generating}
      />

      {/* ---------------------------------------------- Creative Goal */}
      {mode === "scene" && sceneCreativeContext && (
        <Card title="Creative Goal" className="artwork-generation-creative-goal-card">
          {sceneCreativeContext.goal && <p className="artwork-generation-creative-goal-text">{sceneCreativeContext.goal}</p>}

          <dl className="artwork-generation-creative-goal-meta">
            {sceneCreativeContext.mood.length > 0 && (
              <div>
                <dt>Mood</dt>
                <dd>{sceneCreativeContext.mood.join(", ")}</dd>
              </div>
            )}
            {sceneCreativeContext.purpose && (
              <div>
                <dt>Purpose</dt>
                <dd>{sceneCreativeContext.purpose}</dd>
              </div>
            )}
            {sceneCreativeContext.educationalFocus && (
              <div>
                <dt>Educational Focus</dt>
                <dd>{sceneCreativeContext.educationalFocus}</dd>
              </div>
            )}
          </dl>

          {!sceneCreativeContext.goal &&
            sceneCreativeContext.mood.length === 0 &&
            !sceneCreativeContext.purpose &&
            !sceneCreativeContext.educationalFocus && (
              <p className="artwork-generation-note">
                No Story Cinematics or Scene Plan authored for this Scene yet.
              </p>
            )}
        </Card>
      )}

      {/* ------------------------------------------ Creative Journey */}
      {/* v7.10.0 -- "The Art Department". Renamed from "Production
          Pipeline" and restyled from a wrapped pill list into a
          connected horizontal stepper, per product feedback: "Creative
          Journey / Idea / Sketch / Illustration / Review / Approved /
          Published... more cinematic." Same 7 real stages, same real
          `done` state from `scenePipeline` -- only presentation
          changed. */}
      {mode === "scene" && scenePipeline.length > 0 && (
        <Card title="Creative Journey" className="artwork-generation-journey-card">
          <ol className="artwork-generation-journey-list">
            {scenePipeline.map((stage) => (
              <li
                key={stage.key}
                className={
                  stage.done
                    ? "artwork-generation-journey-stage is-done"
                    : "artwork-generation-journey-stage"
                }
              >
                <span className="artwork-generation-journey-dot" aria-hidden="true">
                  {stage.done ? "\u2713" : ""}
                </span>
                <span className="artwork-generation-journey-label">{stage.label}</span>
              </li>
            ))}
          </ol>
        </Card>
      )}

      {/* ------------------------------------------- Publishing Impact */}
      {mode === "scene" && downstreamImpact && (
        <Card
          title="Publishing Impact"
          description="This illustration is currently used by"
          className="artwork-generation-impact-card"
        >
          <ul className="artwork-generation-impact-list">
            <li className={downstreamImpact.book.present ? "is-present" : "is-absent"}>
              <span aria-hidden="true">{"\u{1F4DA}"}</span>
              <div>
                <strong>Book</strong>
                <span>{downstreamImpact.book.name ?? "Not yet placed"}</span>
              </div>
            </li>
            <li className={downstreamImpact.reel.present ? "is-present" : "is-absent"}>
              <span aria-hidden="true">{"\u{1F39E}\uFE0F"}</span>
              <div>
                <strong>Story Reel</strong>
                <span>{downstreamImpact.reel.name ?? "Not yet generated"}</span>
              </div>
            </li>
            <li className={downstreamImpact.animation.present ? "is-present" : "is-absent"}>
              <span aria-hidden="true">{"\u{1F3AC}"}</span>
              <div>
                <strong>Animation</strong>
                <span>{downstreamImpact.animation.name ?? "Not yet generated"}</span>
              </div>
            </li>
          </ul>

          <p className="artwork-generation-note">
            Publishing a new take will automatically update all published
            consumers.
          </p>
        </Card>
      )}

      {/* -------------------------------------- Resolved Creative Brief */}
      <Card
        title="Creative Brief"
        description={
          mode === "character"
            ? characterId
              ? `What Numeria will use to produce ${selectedCharacterName || "this Character"}.`
              : "Select a Character to resolve its governed Canon."
            : sceneArtworkId
              ? `What Numeria will use to illustrate ${selectedSceneOption?.scene_name || "this Scene"}.`
              : "Select a Scene to resolve its governed Canon."
        }
        className="artwork-generation-canon-card"
      >
        {mode === "character" ? (
          <>
            {briefLoading && <p className="artwork-generation-note">Resolving...</p>}
            {briefError && <p className="artwork-generation-error">{briefError}</p>}

            {brief && !briefLoading && (
              <>
                {briefDescriptor([
                  brief.appearance,
                  brief.style,
                  brief.composition,
                  brief.reference_set,
                  scenePlanId ? brief.scene_plan : undefined,
                ]).length > 0 && (
                  <p className="artwork-generation-brief-descriptor">
                    This will generate:{" "}
                    {briefDescriptor([
                      brief.appearance,
                      brief.style,
                      brief.composition,
                      brief.reference_set,
                      scenePlanId ? brief.scene_plan : undefined,
                    ]).map((name, index, all) => (
                      <span key={name} className="artwork-generation-brief-chip">
                        {name}
                        {index < all.length - 1 ? "," : ""}
                      </span>
                    ))}
                  </p>
                )}

                <div className="artwork-generation-canon-list">
                  <CanonRow
                    label="Appearance"
                    status={brief.appearance}
                    onOpenAppearanceBible={handleOpenAppearanceBible}
                    onFix={() => {
                      if (characterId) selectEntity(characterId);
                      setActiveSection("character-appearance");
                    }}
                    fixLabel="Create Appearance"
                  />
                  <CanonRow
                    label="Style"
                    status={brief.style}
                    onFix={() => setActiveSection("artwork-style")}
                    fixLabel="Open Style Bible"
                  />
                  <CanonRow
                    label="Composition"
                    status={brief.composition}
                    onFix={() => setActiveSection("composition-bible")}
                    fixLabel="Open Composition Bible"
                  />
                  <CanonRow
                    label="Reference Set"
                    status={brief.reference_set}
                    onFix={() => {
                      if (characterId) selectEntity(characterId);
                      setActiveSection("character-appearance");
                    }}
                    fixLabel="Open Reference Studio"
                  />
                  <CanonRow
                    label="Quality Profile"
                    status={brief.quality_profile}
                    onFix={() => setActiveSection("quality-profile")}
                    fixLabel="Open Quality Profile"
                  />
                  {scenePlanId && (
                    <CanonRow
                      label="Scene"
                      status={brief.scene_plan}
                      onFix={() => setActiveSection("scene-planning")}
                      fixLabel="Open Scene Planning"
                    />
                  )}
                </div>
              </>
            )}
          </>
        ) : (
          <>
            {sceneBriefLoading && <p className="artwork-generation-note">Resolving...</p>}
            {sceneBriefError && <p className="artwork-generation-error">{sceneBriefError}</p>}

            {sceneBrief && !sceneBriefLoading && (
              <>
                {briefDescriptor([sceneBrief.style, sceneBrief.composition]).length > 0 && (
                  <p className="artwork-generation-brief-descriptor">
                    This will generate:{" "}
                    {briefDescriptor([sceneBrief.style, sceneBrief.composition]).map(
                      (name, index, all) => (
                        <span key={name} className="artwork-generation-brief-chip">
                          {name}
                          {index < all.length - 1 ? "," : ""}
                        </span>
                      ),
                    )}
                  </p>
                )}

                <div className="artwork-generation-canon-list">
                  <CanonRow label="Style" status={sceneBrief.style} />
                  <CanonRow label="Composition" status={sceneBrief.composition} />
                  <CanonRow label="Quality Profile" status={sceneBrief.quality_profile} />
                </div>
              </>
            )}
          </>
        )}
      </Card>

      {/* ------------------------------------------------- Provider */}
      <Card title="Generation Provider" className="artwork-generation-provider-card">
        <FormField
          label="Provider"
          description={
            selectedProvider && !selectedProvider.ready
              ? "This provider is registered but not ready -- see the diagnostics below. It can't be used to generate until it's ready."
              : undefined
          }
        >
          <div className="artwork-generation-provider-row">
            <select
              className="artwork-generation-select"
              value={providerId}
              onChange={(event) => setProviderId(event.target.value)}
              disabled={activeProviders.length === 0}
            >
              {activeProviders.length === 0 && (
                <option value="">No providers registered</option>
              )}
              {activeProviders.map((option) => (
                <option
                  key={option.provider_id}
                  value={option.provider_id}
                  // v1.6.3 -- "Real Provider Readiness". A non-ready
                  // provider stays visible in this list (so a producer
                  // can see it exists and read its diagnostics) but is
                  // never selectable for generation -- the spec's own
                  // "Provider Selector Behavior" requirement. The
                  // currently-selected option is never disabled even if
                  // it's unready, so its own diagnostics remain visible
                  // rather than the select silently jumping away from it.
                  disabled={!option.ready && option.provider_id !== providerId}
                >
                  {option.display_name}
                  {option.is_default ? " (default)" : ""}
                  {!option.ready ? " -- Not Ready" : ""}
                </option>
              ))}
            </select>
            {selectedProvider && (
              <Badge tone={selectedProvider.ready ? "success" : "neutral"}>
                {selectedProvider.ready ? "✓ Ready" : "Not Ready"}
              </Badge>
            )}
          </div>
        </FormField>

        {selectedProvider && selectedProvider.diagnostics.length > 0 && (
          <ul className="artwork-generation-provider-diagnostics">
            {selectedProvider.diagnostics.map((diagnostic) => (
              <li key={diagnostic.code}>{diagnostic.message}</li>
            ))}
          </ul>
        )}
      </Card>

      {/* ------------------------------------------ Generation Readiness */}
      <Card
        title="Generation Readiness"
        className={`artwork-generation-readiness-card artwork-generation-readiness-${readiness.overall}`}
      >
        {/* v1.15.0 -- "Creative Interaction & Gallery Experience".
            `readiness.overall === "ok"` means every row already
            passed -- nothing to summarize past a single word. Once
            anything warns or blocks, the summary line takes over and
            the full row-by-row checklist (unchanged from v1.6.2)
            moves behind "Open Missing Items," collapsed by default. */}
        {readiness.overall === "ok" ? (
          <p className="artwork-generation-readiness-summary-line is-ok">
            <span aria-hidden="true">✓</span> Ready
          </p>
        ) : (
          <>
            <p
              className={`artwork-generation-readiness-summary-line artwork-generation-readiness-summary-${readiness.overall}`}
            >
              <span aria-hidden="true">{readinessIcon(readiness.overall)}</span>{" "}
              {readiness.okCount} of {readiness.rows.length} requirements satisfied
            </p>

            {readiness.missingRows.length > 0 && (
              <ul className="artwork-generation-readiness-missing">
                {readiness.missingRows.slice(0, 4).map((row) => (
                  <li key={row.label} className={`is-${row.tone}`}>
                    {row.label}
                  </li>
                ))}
              </ul>
            )}

            <button
              type="button"
              className="artwork-generation-readiness-toggle"
              onClick={() => setReadinessExpanded((expanded) => !expanded)}
              aria-expanded={readinessExpanded}
            >
              {readinessExpanded ? "Hide details" : "Open Missing Items"} &rsaquo;
            </button>
          </>
        )}

        {readinessExpanded && readiness.overall !== "ok" && (
          <ul className="artwork-generation-readiness-list">
            {readiness.rows.map((row) => (
              <li
                key={row.label}
                className={`artwork-generation-readiness-row artwork-generation-readiness-row-${row.tone}`}
              >
                <span aria-hidden="true">{readinessIcon(row.tone)}</span>
                {row.label}
              </li>
            ))}
          </ul>
        )}

        {readiness.resolvedTotal > 0 && (
          <p className="artwork-generation-readiness-summary">
            Ready: {readiness.resolvedCount} / {readiness.resolvedTotal}
          </p>
        )}

        <Button requires="media.generate"
          className="artwork-generation-cta"
          fullWidth
          onClick={handleGenerate}
          disabled={generating || readiness.overall === "block"}
        >
          {/* v1.9.2 -- "Scene Illustration Generation UX Fix". The
              spec's own requirement, verbatim: "Do not label it
              generically as `Generate Artwork` when Scene
              Illustration mode is active." v1.15.0 layers a second
              distinction on top -- "Replace 'Generate Character
              Artwork.' The page should understand state": once this
              Target already has at least one take, the button reads
              "Create Another Illustration" instead of implying nothing has
              been made yet. */}
          {generating
            ? "Generating..."
            : (artwork?.takes.length ?? 0) > 0
              ? "Create Another Illustration"
              : mode === "scene"
                ? "Generate Scene Illustration"
                : "Generate Character Artwork"}
        </Button>

        {/* v1.15.0 -- "Creative Interaction & Gallery Experience".
            Review item 9, verbatim: "Generation success should
            animate ... [progress bar] ... instead of an instant
            celebration." There's no real backend progress stream to
            drive this from (`generate_for_target()`/
            `generate_for_scene_target()` are single request/response
            calls) -- an indeterminate bar communicates "working" for
            the several real seconds a generation call takes without
            fabricating a percentage Numeria doesn't actually have. */}
        {generating && (
          <div
            className="artwork-generation-progress-bar"
            role="progressbar"
            aria-label="Generating artwork"
          >
            <div className="artwork-generation-progress-bar-fill" />
          </div>
        )}

        {readiness.overall === "warn" && !generating && (
          <p className="artwork-generation-note">
            Some governed inputs aren't authored yet -- Numeria will still
            generate, using its own structural defaults for whatever's
            missing.
          </p>
        )}

        {generateError && <p className="artwork-generation-error">{generateError}</p>}
      </Card>

      {/* -------------------------------------------------------- Result */}
      {artwork && lastTake && (
        <Card
          title={
            justGenerated
              ? "🎉 Artwork Generated"
              : `Artwork Take ${lastTake.id.split("-").pop()}`
          }
          className={
            justGenerated
              ? "artwork-generation-result-card artwork-generation-result-celebrate"
              : "artwork-generation-result-card"
          }
        >
          {/* v1.6.5 -- "Image-First Result Card". The generated image
              is the emotional payoff of this whole page -- it now
              renders immediately under the title, before any text,
              per this release's own design note: "people remember
              what they see, not what they read." Fields that used to
              compete with it for top-of-card attention (checksums,
              the raw timestamp, pixel dimensions) moved into the
              Advanced panel below -- still one click away, never
              deleted, just no longer fighting the image for the
              producer's first glance. */}
          <img
            className="artwork-generation-result-image"
            src={mediaUrl("artwork-take", lastTake.id)}
            alt={lastTake.name}
          />

          <div className="artwork-generation-result-summary">
            <p className="artwork-generation-result-take-id">
              Take {lastTake.id.split("-").pop()}
            </p>

            <div className="artwork-generation-result-badges">
              <Badge tone={statusTone(lastTake.approval_status)}>
                {statusLabel(lastTake.approval_status)}
              </Badge>
              {lastTake.published && <Badge tone="success">★ LIVE</Badge>}
              {lastTake.quality?.status && (
                <Badge tone={qualityTone(lastTake.quality.status)}>
                  Quality: {lastTake.quality.status}
                </Badge>
              )}
              {lastTake.identity_evaluation?.status &&
                lastTake.identity_evaluation.status !== "skipped" && (
                  <Badge tone={identityTone(lastTake.identity_evaluation.status)}>
                    Identity: {lastTake.identity_evaluation.status}
                  </Badge>
                )}
            </div>

            <dl className="artwork-generation-result-meta">
              <div>
                <dt>Provider</dt>
                <dd>
                  {String(lastTake.generation.provider_id ?? "–")}
                  {lastTake.generation.provider_version
                    ? ` v${String(lastTake.generation.provider_version)}`
                    : ""}
                </dd>
              </div>
              {/* v1.6.4 -- "First Real Image". `model` only ever appears
                  for a provider that records provenance beyond id/version
                  (the placeholder never sets `provider_metadata` at all --
                  see `pipeline.py`'s own "quiet if absent" convention). */}
              {typeof lastTake.generation.provider_metadata === "object" &&
                lastTake.generation.provider_metadata !== null &&
                "model" in (lastTake.generation.provider_metadata as Record<string, unknown>) && (
                  <div>
                    <dt>Model</dt>
                    <dd>
                      {String(
                        (lastTake.generation.provider_metadata as Record<string, unknown>)
                          .model ?? "–"
                      )}
                    </dd>
                  </div>
                )}
            </dl>
          </div>

          {/* v1.6.4 -- "First Real Image". Non-fatal `generation.*`
              diagnostics -- still surfaced prominently (safety-
              relevant), just below the compact summary now instead of
              inside a six-field grid. */}
          {Array.isArray(lastTake.generation.diagnostics) &&
            (lastTake.generation.diagnostics as unknown[]).length > 0 && (
              <ul className="artwork-generation-result-diagnostics">
                {(lastTake.generation.diagnostics as string[]).map((diagnostic) => (
                  <li key={diagnostic}>{diagnostic}</li>
                ))}
              </ul>
            )}

          {/* v1.14.3 -- "Artwork Quality Evaluation Transparency".
              Replaces the old flat failed-checks `<ul>` (which
              rendered the exact same look whether the evaluator ran
              and failed checks, or never ran at all). Now: an
              evaluator crash renders "Quality evaluation could not be
              completed" (never a verdict on the image), a real
              checks-failed result renders "Quality Review Required"
              with each blocking/advisory check named, and the image
              itself is never hidden either way. */}
          <QualityStatusPanel
            quality={lastTake.quality}
            busy={qualityBusyId === lastTake.id}
            onReevaluate={() => handleEvaluateQuality(lastTake.id)}
            onRequestManualReview={(reason) => handleRequestManualReview(lastTake.id, reason)}
          />

          {/* v1.16.0 -- "Character Identity Consistency for
              Production". The identity-evaluation sibling of the
              Quality panel just above -- a separate, parallel result,
              never merged into `quality:`. */}
          <IdentityStatusPanel
            identity={lastTake.identity_evaluation}
            busy={identityBusyId === lastTake.id}
            onReevaluate={() => handleEvaluateIdentity(lastTake.id)}
            onRequestOverride={(characterId, reason) =>
              handleRequestIdentityOverride(lastTake.id, characterId, reason)
            }
          />

          <div className="artwork-generation-result-actions">
            <Button requires="media.approve"
              variant="secondary"
              disabled={takeBusyId === lastTake.id || lastTake.approval_status === "approved"}
              onClick={() => handleTakeAction(lastTake.id, "approve")}
            >
              Approve
            </Button>
            <Button requires="media.approve"
              variant="secondary"
              disabled={takeBusyId === lastTake.id}
              onClick={() => handleTakeAction(lastTake.id, "reject")}
            >
              Reject
            </Button>
            <Button requires="media.generate" variant="secondary" onClick={handleGenerate} disabled={generating}>
              Regenerate
            </Button>
            {/* v1.16.0's own "Regenerate with Identity Lock" action --
                distinct from the plain Regenerate above: re-resolves
                each participating Character's *current* governing
                identity reference instead of reusing this take's own
                stale one. Never offered for an already-published take
                (regenerating from published art has its own Compare/
                Publish flow via the Gallery). */}
            {!lastTake.published && (
              <Button requires="media.generate"
                variant="secondary"
                disabled={takeBusyId === lastTake.id}
                onClick={() => handleRegenerateWithIdentityLock(lastTake.id)}
              >
                Regenerate with Identity Lock
              </Button>
            )}
            <Button requires="media.publish"
              disabled={
                takeBusyId === lastTake.id ||
                lastTake.approval_status !== "approved" ||
                lastTake.published
              }
              onClick={() => handleTakeAction(lastTake.id, "publish")}
            >
              Publish
            </Button>
            <Button requires="media.approve"
              variant="secondary"
              disabled={qualityBusyId === lastTake.id}
              onClick={() => handleEvaluateQuality(lastTake.id)}
            >
              {qualityBusyId === lastTake.id ? "Evaluating..." : "Re-evaluate Quality"}
            </Button>
          </div>

          {/* v1.6.6 -- "Scene Illustration Generation". Surfaces an
              automatic Book recompile directly on the Publish click
              that triggered it -- see `handleTakeAction`'s own
              comment. Never appears for a Character Artwork publish
              (recompiled_book_ids is always [] there). */}
          {publishNotice && (
            <p className="artwork-generation-note artwork-generation-publish-notice">
              {publishNotice}
            </p>
          )}

          <button
            type="button"
            className="artwork-generation-advanced-toggle"
            onClick={() => setShowAdvanced((value) => !value)}
          >
            {showAdvanced ? "Hide Advanced" : "Advanced"}
          </button>

          {showAdvanced && (
            <div className="artwork-generation-advanced">
              {/* v1.6.5 -- "Image-First Result Card". Dimensions and
                  both checksums moved here from the primary summary --
                  audit-trail detail a producer can still reach in one
                  click, no longer competing with the image and the
                  Take/Quality/Provider/Model summary for top-of-card
                  attention. */}
              <dl className="artwork-generation-result-meta">
                <div>
                  <dt>Generated</dt>
                  <dd>{String(lastTake.generation.requested_at ?? "–")}</dd>
                </div>
                <div>
                  <dt>Dimensions</dt>
                  <dd>
                    {lastTake.image.width ?? "?"}×{lastTake.image.height ?? "?"}px
                  </dd>
                </div>
                {typeof lastTake.generation.prompt_checksum === "string" && (
                  <div>
                    <dt>Prompt Checksum</dt>
                    <dd className="artwork-generation-result-checksum">
                      {String(lastTake.generation.prompt_checksum).slice(0, 16)}…
                    </dd>
                  </div>
                )}
                {typeof lastTake.image.checksum === "string" && (
                  <div>
                    <dt>Output Checksum</dt>
                    <dd className="artwork-generation-result-checksum">
                      {String(lastTake.image.checksum).slice(0, 16)}…
                    </dd>
                  </div>
                )}
              </dl>
              <h4>Generated Prompt</h4>
              <p className="artwork-generation-advanced-prompt">
                {String(lastTake.generation.prompt ?? "No prompt recorded.")}
              </p>
              <h4>Raw Generation Metadata</h4>
              <pre className="artwork-generation-advanced-json">
                {JSON.stringify(lastTake.generation, null, 2)}
              </pre>
            </div>
          )}
        </Card>
      )}

      {/* v1.14.2 -- "Artwork Take Gallery & Published Image
          Replacement". Replaces the old inline History list --
          browsing/comparing/publishing every take now lives in this
          modal, reachable from PublishedArtworkCard's image click or
          "View All Takes" button, instead of a second flat list
          competing with the Result Card above for the same
          information. */}
      {artwork && (
        <ArtworkTakeGallery
          open={galleryOpen}
          onClose={() => setGalleryOpen(false)}
          targetName={targetName}
          artwork={artwork}
          busy={takeBusyId !== null}
          onApprove={(takeId) => handleTakeAction(takeId, "approve")}
          onReject={(takeId) => handleTakeAction(takeId, "reject")}
          onRegenerate={handleGenerate}
          onPublishClick={(take) => setPublishCandidate(take)}
          qualityBusy={qualityBusyId !== null}
          onReevaluateQuality={(takeId) => handleEvaluateQuality(takeId)}
          onRequestManualReview={(takeId, reason) => handleRequestManualReview(takeId, reason)}
          identityBusy={identityBusyId !== null}
          onReevaluateIdentity={(takeId) => handleEvaluateIdentity(takeId)}
          onRequestIdentityOverride={(takeId, characterId, reason) =>
            handleRequestIdentityOverride(takeId, characterId, reason)
          }
          onRegenerateWithIdentityLock={(takeId) => handleRegenerateWithIdentityLock(takeId)}
        />
      )}

      {publishCandidate && (
        <PublishTakeDialog
          open
          onClose={() => setPublishCandidate(null)}
          candidate={publishCandidate}
          replacingTakeShortId={
            findPublishedTake(artwork?.takes ?? [])?.id.split("-").pop() ?? null
          }
          targetLabel={targetName}
          impact={downstreamImpact}
          busy={takeBusyId === publishCandidate.id}
          onConfirm={async () => {
            await handleTakeAction(publishCandidate.id, "publish");
            setPublishCandidate(null);
            setGalleryOpen(false);
          }}
        />
      )}
    </div>
  );
}
