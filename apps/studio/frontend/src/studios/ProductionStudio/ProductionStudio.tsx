import { useEffect, useMemo, useState } from "react";

import { Badge, Button, Card, StatusMessage } from "../../components/ui";
import type { BadgeTone } from "../../components/ui";

import { useStudio } from "../../hooks";

import {
  createProduction,
  getProductionPlan,
  getProductionStatus,
} from "../../api/productionStudio";
import type { ProductionPlan, ProductionStatus } from "../../api/productionStudio";

import {
  createProductionJob,
  isTerminalJobStatus,
  listParameterizedActionTargets,
  listProductionJobs,
} from "../../api/productionJobs";
import type { ParameterizedActionTarget, ProductionJob } from "../../api/productionJobs";

import {
  fetchProductionAssets,
  fetchProductionDashboard,
} from "../../api/asset-management";
import type {
  ProductionAssetsResponse,
  ProductionDashboardResponse,
} from "../../api/asset-management";

import { getBuildHistory } from "../../api/build";
import type { BuildHistoryEntry } from "../../api/build";

import { resolveBookIdForProduction, resolveBooks, resolveProductions } from "./productionProfile";
import ProductionPipelinePanel from "./components/ProductionPipelinePanel";

import "./ProductionStudio.css";

export interface ProductionFocus {
  productionId: string;
  name: string;
  bookTitle: string;
  overallPercent: number;
  overallReady: boolean;
  currentStage: string | null;
  warnings: { code: string; message: string }[];
  currentJob: ProductionJob | null;
  recentJobs: ProductionJob[];
}

interface ProductionStudioProps {
  /** v0.90.0 -- "Production Mission Control". Fired whenever the
   * focused Production (or its live status/plan/jobs) changes, so
   * `StudioApplication` can switch the shared Inspector panel to a
   * Production-specific view instead of the generic entity-JSON dump
   * every other Studio falls back to -- mirrors the existing
   * `onOpenEntity`/`onViewRelationships` callback-lifting pattern
   * `StudioRouter` already uses for cross-Studio communication.
   * `null` when nothing is focused (no Production selected, or the
   * user has navigated away). */
  onFocusChange?: (focus: ProductionFocus | null) => void;
}

function diagnosticTone(severity: string): BadgeTone {
  const normalized = severity.toLowerCase();
  if (normalized === "error") return "danger";
  if (normalized === "warning") return "warning";
  return "neutral";
}

function stageTone(state: string): BadgeTone {
  if (state === "ready") return "success";
  if (state === "in_progress") return "warning";
  return "neutral";
}

function stageGlyph(state: string): string {
  if (state === "ready") return "✓";
  if (state === "in_progress") return "⚠";
  return "□";
}

function stageLabel(name: string): string {
  return name.charAt(0).toUpperCase() + name.slice(1);
}

const JOB_STATUS_TONE: Record<string, BadgeTone> = {
  queued: "neutral",
  claimed: "brand",
  running: "brand",
  succeeded: "success",
  failed: "danger",
  blocked: "warning",
  superseded: "warning",
  cancelled: "neutral",
  "retry-scheduled": "warning",
};

function jobStatusGlyph(status: string): string {
  if (status === "succeeded") return "✓";
  if (status === "failed") return "✗";
  if (status === "blocked" || status === "superseded") return "⚠";
  if (status === "running" || status === "claimed") return "▸";
  return "○";
}

/** Mirrors `planner.build_plan()`'s own "first non-`ready` stage,
 * else the last stage" rule for display purposes only -- this is
 * never used to decide anything, only to label a list card or the
 * Inspector with the same "current stage" a `ProductionPlan` fetch
 * would report, without a second network call per row. */
function deriveCurrentStage(status: ProductionStatus): string | null {
  const firstIncomplete = status.stages.find((stage) => stage.state !== "ready");
  if (firstIncomplete) return firstIncomplete.name;
  return status.stages.length > 0 ? status.stages[status.stages.length - 1].name : null;
}

function mostRecentJobFirst(jobs: ProductionJob[]): ProductionJob[] {
  return [...jobs].sort((a, b) => b.updated_at.localeCompare(a.updated_at));
}

/** v0.91.0 -- counts every WARNING-severity diagnostic across both
 * `graph_diagnostics` and every stage's own `diagnostics`. Exists for
 * exactly one reason: `resolve_production()`'s `overall_ready` is
 * deliberately "no ERROR blocks" only (see resolver.py's own
 * docstring) -- a stage can be `ready` with an open WARNING, like
 * Animation's `animation.missing-music`. That's the right domain
 * rule, not a bug -- but showing a bare "100% -- Ready" headline while
 * a warning sits one paragraph below it read as a contradiction. This
 * count feeds `overallReadiness()` below so the headline itself says
 * what's actually true. */
function countWarnings(status: ProductionStatus): number {
  const stageWarnings = status.stages.reduce(
    (sum, stage) =>
      sum + stage.diagnostics.filter((d) => d.severity.toLowerCase() === "warning").length,
    0,
  );
  const graphWarnings = status.graph_diagnostics.filter(
    (d) => d.severity.toLowerCase() === "warning",
  ).length;
  return stageWarnings + graphWarnings;
}

function overallReadiness(status: ProductionStatus): { label: string; tone: BadgeTone } {
  if (!status.overall_ready) {
    return { label: "Not Ready", tone: "danger" };
  }
  const warnings = countWarnings(status);
  if (warnings > 0) {
    return {
      label: `Ready · ${warnings} Warning${warnings === 1 ? "" : "s"}`,
      tone: "warning",
    };
  }
  return { label: "Ready", tone: "success" };
}

/** v0.91.0 -- a coarse, honest "how long ago" for the Overview card's
 * "Last Activity" chip. Sourced from the most recent job's own
 * `updated_at` -- there is no timestamp on `ProductionStatus` itself
 * (a live computation, not a stored record, per `api/productionStudio
 * .ts`'s own docstring), so "last activity" means the last real thing
 * the worker did, not "when this page happened to fetch." Omitted
 * entirely when no job exists yet, rather than showing a
 * fetch-time that would misrepresent itself as production history. */
function formatRelativeTime(iso: string): string {
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return iso;
  const diffMs = Date.now() - then;
  const minutes = Math.round(diffMs / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.round(hours / 24);
  return `${days}d ago`;
}

//: v0.99.0 -- "Production Workspace". A voice/artwork target is
//: "done" iff `status_summary` starts with "Published" -- the exact
//: prefix v0.93.1's own `status_summary` construction always uses for
//: that state (see `EligibleTarget.status_summary` in
//: `numeria_forge.production.parameters`). Reusing that string
//: instead of adding a new boolean field anywhere -- this is display
//: bucketing over an existing human-readable field, not a new
//: completion computation.
function isPublishedTarget(target: ParameterizedActionTarget): boolean {
  return target.status_summary.startsWith("Published");
}
function isNotStartedTarget(target: ParameterizedActionTarget): boolean {
  return target.status_summary.startsWith("No take generated yet");
}

//: v0.99.0 -- a `ProductionAsset`'s raw `.data` dict (see
//: `fetchProductionAssets()`'s own "raw pass-through" docstring) --
//: reading `asset_kind`/`state.current` defensively since the
//: response type is intentionally `Record<string, unknown>[]`, not a
//: typed model, per `asset_management_service.get_production_assets()`
//: staying a thin, schema-agnostic passthrough.
function assetKind(asset: Record<string, unknown>): string {
  return typeof asset.asset_kind === "string" ? asset.asset_kind : "";
}
function assetIsCurrent(asset: Record<string, unknown>): boolean {
  const state = asset.state;
  if (state && typeof state === "object" && "current" in state) {
    return (state as { current?: unknown }).current !== false;
  }
  return true;
}

/**
 * v0.85.0 -- "Production Foundation", extended through v0.86-89
 * (Planning/Jobs/Worker/Handlers), redesigned in v0.90.0 ("Production
 * Mission Control") into an operational cockpit, and again in v0.99.0
 * ("Production Workspace") per product feedback: "stop adding
 * standalone pages -- start making Production the center of the
 * entire Studio." Rather than build a second, parallel page (this
 * Studio already owned exactly the readiness/plan/jobs machinery the
 * request described), v0.99.0 extends this component in place:
 *
 * - An always-visible header (name, status, %, book, last updated)
 *   answers "is this Production okay?" with zero clicks.
 * - Pipeline Cards (Book/Artwork/Voice/Animation/Assets) turn each
 *   stage's already-resolved state, plus counts pulled from the
 *   Asset Management Studio (v0.98.0) and Targeted Actions (v0.92.0/
 *   93.1) endpoints, into an "Open ->"/"Generate ->" card -- existing
 *   Studios keep owning all editing, this page only links to them.
 * - A compact Production Graph -- a fixed Production -> Book ->
 *   Artwork -> Voice -> Animation -> Assets chain, not a data-driven
 *   traversal, since no existing resolver exposes that shape as a
 *   real graph (see `_AssetContext`'s own "Story filter" limitation
 *   in v0.98.0 for the same reasoning).
 * - A Publishing Readiness panel folds the same four stage states
 *   together with the Foundation-wide compiler's last recorded
 *   result (`getBuildHistory(1)`, v0.32.0) -- explicitly labeled
 *   Foundation-wide, since compilation has never been scoped to one
 *   Production in this codebase.
 * - The existing Jobs list (v0.87-90) already *is* a chronological,
 *   read-only Activity Feed -- kept, not rebuilt.
 *
 * Zero new backend code was needed for any of this: every field
 * traces to an endpoint this Studio (or Asset Management Studio)
 * already called before v0.99.0. See docs/architecture/
 * PRODUCTION_WORKSPACE.md for the full field-by-field trace.
 */
//: v0.92.0 -- "Parameterized Production Actions". The Planning card's
//: own target-picker mini-section offers exactly the two actions this
//: release wires real handlers for -- artwork.generate/voice.generate
//: -- each paired with the parameter name `production.parameters`
//: itself declares, so the request body key always matches what the
//: backend's `validate_parameters()` expects.
const PARAMETERIZED_ACTIONS: { actionType: string; label: string; parameterName: string }[] = [
  { actionType: "artwork.generate", label: "Generate Artwork", parameterName: "artwork_id" },
  { actionType: "voice.generate", label: "Generate Voice Take", parameterName: "voice_line_id" },
];

//: v0.99.0 -- the workspace tab bar. "Characters"/"Assets"/"Book"/
//: "Voice"/"Animation" from the original request's own mockup are
//: deliberately NOT tabs here -- they're Pipeline Card links instead
//: (see the module docstring above): a tab implies inline content,
//: and rebuilding Character/Book/Voice/Animation editing inside this
//: page would be exactly the "duplicated business logic" / second
//: standalone surface the request asked to stop building.
type WorkspaceTab =
  | "overview"
  | "planning"
  | "activity"
  | "timeline"
  | "diagnostics"
  | "pipeline"
  | "publish"
  | "settings";

const WORKSPACE_TABS: { id: WorkspaceTab; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "planning", label: "Planning" },
  { id: "activity", label: "Activity" },
  { id: "timeline", label: "Timeline" },
  { id: "diagnostics", label: "Diagnostics" },
  { id: "pipeline", label: "Pipeline" },
  { id: "publish", label: "Publish" },
  { id: "settings", label: "Settings" },
];

//: v0.99.0 -- the Production Graph's fixed node sequence. Not derived
//: from any traversal -- a deliberate, hardcoded chain mirroring
//: `STAGE_ORDER` plus the two endpoints (Production/Assets) it
//: doesn't itself cover. Each node's `onOpen` is supplied at render
//: time (needs `setActiveSection`/`setActiveProductionId`/tab state).
type GraphNodeId = "production" | "book" | "artwork" | "voice" | "animation" | "assets";
const GRAPH_NODES: { id: GraphNodeId; label: string }[] = [
  { id: "production", label: "Production" },
  { id: "book", label: "Book" },
  { id: "artwork", label: "Artwork" },
  { id: "voice", label: "Voice" },
  { id: "animation", label: "Animation" },
  { id: "assets", label: "Assets" },
];

export default function ProductionStudio({ onFocusChange }: ProductionStudioProps) {
  const { entities, activeProductionId, setActiveProductionId, setActiveSection } = useStudio();

  const books = useMemo(() => resolveBooks(entities), [entities]);
  // v5.4.1 -- "Context-Preserving Production Handoff". Prefer the
  // Book behind an already-set activeProductionId over the
  // alphabetically-first Book -- otherwise Book Studio's "Prepare to
  // Publish" hand-off can set activeProductionId correctly and this
  // selector will still land on whichever Book sorts first
  // ("The Adventures of Detective Derivative"), and the "prefer
  // activeProductionId" effect below can never find a match because
  // productions is scoped to the wrong Book from the start.
  const [selectedBookId, setSelectedBookId] = useState<string>(
    () => resolveBookIdForProduction(entities, activeProductionId) ?? books[0]?.id ?? "",
  );

  const productions = useMemo(
    () => resolveProductions(entities, selectedBookId),
    [entities, selectedBookId],
  );
  const [selectedProductionId, setSelectedProductionId] = useState<string>("");

  const [activeTab, setActiveTab] = useState<WorkspaceTab>("overview");

  const [creatingName, setCreatingName] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [createNotice, setCreateNotice] = useState<string | null>(null);
  const [status, setStatus] = useState<ProductionStatus | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [loadingStatus, setLoadingStatus] = useState(false);

  const [plan, setPlan] = useState<ProductionPlan | null>(null);
  const [planError, setPlanError] = useState<string | null>(null);
  const [loadingPlan, setLoadingPlan] = useState(false);

  const [jobs, setJobs] = useState<ProductionJob[]>([]);
  const [jobsError, setJobsError] = useState<string | null>(null);
  const [loadingJobs, setLoadingJobs] = useState(false);

  const [queueError, setQueueError] = useState<string | null>(null);

  // v0.99.0 -- Pipeline Cards / Asset Summary data. Four independent,
  // already-existing reads, fetched in parallel whenever the selected
  // Production changes; each is allowed to fail on its own (a missing
  // Asset Management Studio response shouldn't blank the whole page).
  const [dashboard, setDashboard] = useState<ProductionDashboardResponse | null>(null);
  const [productionAssets, setProductionAssets] = useState<ProductionAssetsResponse | null>(null);
  const [artworkTargets, setArtworkTargets] = useState<ParameterizedActionTarget[]>([]);
  const [voiceTargets, setVoiceTargets] = useState<ParameterizedActionTarget[]>([]);
  const [buildHistory, setBuildHistory] = useState<BuildHistoryEntry[]>([]);
  const [pipelineDataError, setPipelineDataError] = useState<string | null>(null);

  // v0.92.0: the Planning card's parameterized-action mini-section --
  // a producer picks which parameterized action, then which eligible
  // entity to target. v0.99.0 -- now derived from `artworkTargets`/
  // `voiceTargets` above (fetched unconditionally for the Pipeline
  // Cards) instead of its own separate fetch, so switching the
  // picker's Action select no longer triggers a network call.
  const [paramActionType, setParamActionType] = useState<string>(
    PARAMETERIZED_ACTIONS[0].actionType,
  );
  const paramTargets = paramActionType === "voice.generate" ? voiceTargets : artworkTargets;
  const [paramTargetId, setParamTargetId] = useState<string>("");
  const [paramQueueError, setParamQueueError] = useState<string | null>(null);

  // v0.90.0: every listed Production's own status, keyed by id --
  // powers the left rail's percent/current-stage badge so the list
  // itself already answers "which Production needs attention" before
  // any one of them is even selected. Not the Plan (a second fetch
  // per row) -- `deriveCurrentStage()` reproduces the planner's own
  // display label from the status a row already needs anyway.
  const [listStatuses, setListStatuses] = useState<Record<string, ProductionStatus>>({});

  useEffect(() => {
    setSelectedProductionId("");
    setStatus(null);
    setStatusError(null);
    setPlan(null);
    setPlanError(null);
    setJobs([]);
    setJobsError(null);
  }, [selectedBookId]);

  // v5.4.1 -- "Context-Preserving Production Handoff". Covers the
  // case the initial-state resolution above can't: `activeProductionId`
  // changing *after* this component already mounted (Book Studio's
  // "Prepare to Publish" hand-off fires while Production Studio is
  // already the active section, or a scheduled task / another Studio
  // updates it). Resyncs `selectedBookId` to match the incoming
  // Production's real Book whenever it isn't already visible in the
  // current Book's `productions` list -- without this, the
  // "prefer activeProductionId" effect below can never find it,
  // because `productions` stays scoped to whichever Book was selected
  // before the hand-off happened.
  useEffect(() => {
    if (!activeProductionId) return;
    const alreadyVisible = productions.some(
      (production) => production.id === activeProductionId,
    );
    if (alreadyVisible) return;
    const targetBookId = resolveBookIdForProduction(entities, activeProductionId);
    if (targetBookId && targetBookId !== selectedBookId) {
      setSelectedBookId(targetBookId);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeProductionId, entities]);

  // v0.90.0: auto-select -- the single biggest reported UX gap. A
  // Production existing and being visible in the list is no longer
  // distinct from it being focused: the first Production (stable,
  // alphabetical -- same order the list itself renders) is selected
  // the moment the list is non-empty and nothing valid is already
  // selected, so the dashboard is never the empty "select a
  // Production" state while a Production is sitting right there in
  // the list looking selected.
  //
  // v0.99.0: prefers `activeProductionId` (the cross-Studio "current
  // Production" context) over the first alphabetical row, so
  // returning to this page after navigating to Assets/Books/Animation
  // Studio via a Pipeline Card lands back on the same Production --
  // the acceptance criterion this release's own spec calls out by
  // name ("Returning to the Production Workspace preserves the
  // selected Production context").
  useEffect(() => {
    if (productions.length === 0) {
      if (selectedProductionId !== "") setSelectedProductionId("");
      return;
    }
    const stillValid = productions.some((production) => production.id === selectedProductionId);
    if (!stillValid) {
      const remembered =
        activeProductionId &&
        productions.some((production) => production.id === activeProductionId)
          ? activeProductionId
          : null;
      setSelectedProductionId(remembered ?? productions[0].id);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [productions]);

  useEffect(() => {
    let cancelled = false;
    Promise.all(
      productions.map(async (production) => {
        try {
          const result = await getProductionStatus(production.id);
          return [production.id, result] as const;
        } catch {
          return null;
        }
      }),
    ).then((results) => {
      if (cancelled) return;
      const next: Record<string, ProductionStatus> = {};
      for (const entry of results) {
        if (entry) next[entry[0]] = entry[1];
      }
      setListStatuses(next);
    });
    return () => {
      cancelled = true;
    };
  }, [productions]);

  async function refreshStatus(productionId: string) {
    setLoadingStatus(true);
    setStatusError(null);
    try {
      const result = await getProductionStatus(productionId);
      setStatus(result);
      setListStatuses((previous) => ({ ...previous, [productionId]: result }));
    } catch (error) {
      setStatusError(error instanceof Error ? error.message : "Failed to load status.");
      setStatus(null);
    } finally {
      setLoadingStatus(false);
    }
  }

  async function refreshPlan(productionId: string) {
    setLoadingPlan(true);
    setPlanError(null);
    try {
      const result = await getProductionPlan(productionId);
      setPlan(result);
    } catch (error) {
      setPlanError(error instanceof Error ? error.message : "Failed to load plan.");
      setPlan(null);
    } finally {
      setLoadingPlan(false);
    }
  }

  async function refreshJobs(productionId: string) {
    setLoadingJobs(true);
    setJobsError(null);
    try {
      const result = await listProductionJobs(productionId);
      setJobs(result);
    } catch (error) {
      setJobsError(error instanceof Error ? error.message : "Failed to load jobs.");
      setJobs([]);
    } finally {
      setLoadingJobs(false);
    }
  }

  // v0.99.0 -- Pipeline Cards / Asset Summary / Publishing Readiness
  // data, fetched in parallel. Every one of these already existed
  // before this release; only the "fetch them together and render
  // them on one page" part is new. Failures are collected into one
  // banner rather than blanking individual cards -- a card with no
  // data yet still renders its stage-state half from `status`.
  async function refreshPipelineData(productionId: string) {
    setPipelineDataError(null);
    const results = await Promise.allSettled([
      fetchProductionDashboard(productionId),
      fetchProductionAssets(productionId),
      listParameterizedActionTargets(productionId, "artwork.generate"),
      listParameterizedActionTargets(productionId, "voice.generate"),
      getBuildHistory(1),
    ]);
    const [dashboardResult, assetsResult, artworkResult, voiceResult, historyResult] = results;

    setDashboard(dashboardResult.status === "fulfilled" ? dashboardResult.value : null);
    setProductionAssets(assetsResult.status === "fulfilled" ? assetsResult.value : null);
    setArtworkTargets(artworkResult.status === "fulfilled" ? artworkResult.value : []);
    setVoiceTargets(voiceResult.status === "fulfilled" ? voiceResult.value : []);
    setBuildHistory(historyResult.status === "fulfilled" ? historyResult.value : []);

    const failureCount = results.filter((r) => r.status === "rejected").length;
    if (failureCount > 0) {
      setPipelineDataError(
        `${failureCount} of the Pipeline/Asset panels failed to load -- the rest of this page is still accurate.`,
      );
    }
  }

  useEffect(() => {
    if (selectedProductionId) {
      void refreshStatus(selectedProductionId);
      void refreshPlan(selectedProductionId);
      void refreshJobs(selectedProductionId);
      void refreshPipelineData(selectedProductionId);
      setActiveProductionId(selectedProductionId);
    } else {
      setStatus(null);
      setStatusError(null);
      setPlan(null);
      setPlanError(null);
      setJobs([]);
      setJobsError(null);
      setDashboard(null);
      setProductionAssets(null);
      setArtworkTargets([]);
      setVoiceTargets([]);
      setBuildHistory([]);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedProductionId]);

  // v0.92.0/v0.99.0: keep the picker's remembered target valid
  // whenever the underlying target list (now `artworkTargets`/
  // `voiceTargets`, refreshed by `refreshPipelineData`) or the chosen
  // action type changes.
  useEffect(() => {
    setParamTargetId((previous) =>
      paramTargets.some((target) => target.id === previous) ? previous : (paramTargets[0]?.id ?? ""),
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [paramActionType, artworkTargets, voiceTargets]);

  // v0.90.0: push a Production-shaped focus up to `StudioApplication`
  // whenever the thing the Inspector should show has actually
  // changed, so the shared Inspector panel can "always follow the
  // user's current focus" per the brief, instead of only ever
  // showing whatever Canon entity was last clicked in an unrelated
  // Studio.
  useEffect(() => {
    if (!onFocusChange) return;
    if (!status) {
      onFocusChange(null);
      return;
    }
    const currentJob =
      jobs.find((job) => !isTerminalJobStatus(job.status)) ?? mostRecentJobFirst(jobs)[0] ?? null;
    const warnings = [
      ...status.graph_diagnostics,
      ...status.stages.flatMap((stage) => stage.diagnostics),
    ].filter((diagnostic) => diagnostic.severity.toLowerCase() === "warning");

    onFocusChange({
      productionId: status.production_id,
      name: status.name,
      bookTitle: books.find((book) => book.id === status.book_id)?.title ?? status.book_id,
      overallPercent: status.overall_percent,
      overallReady: status.overall_ready,
      currentStage: plan?.current_stage ?? deriveCurrentStage(status),
      warnings,
      currentJob,
      recentJobs: mostRecentJobFirst(jobs).slice(0, 5),
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status, plan, jobs]);

  useEffect(() => {
    return () => {
      onFocusChange?.(null);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (books.length === 0) {
    return (
      <StatusMessage tone="info">
        No Books yet -- a Production is rooted at a Book. Compose a Book
        in Book Studio first.
      </StatusMessage>
    );
  }

  async function handleCreateProduction() {
    setBusy("create");
    setActionError(null);
    setCreateNotice(null);
    try {
      const summary = await createProduction(selectedBookId, creatingName || undefined);
      setCreatingName("");
      setCreateNotice(summary.warnings && summary.warnings.length > 0 ? summary.warnings.join(" ") : null);
      setSelectedProductionId(summary.id);
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Failed to create Production.");
    } finally {
      setBusy(null);
    }
  }

  async function handleApproveAndQueue() {
    if (!status || !plan || plan.recommended_actions.length === 0) return;
    const action = plan.recommended_actions[0];
    setBusy("queue");
    setQueueError(null);
    try {
      await createProductionJob(status.production_id, {
        actionId: action.id,
        approvedBy: "studio-user",
        note: `Approved from Production Studio's recommended next step.`,
      });
      await Promise.all([
        refreshStatus(status.production_id),
        refreshPlan(status.production_id),
        refreshJobs(status.production_id),
      ]);
    } catch (error) {
      setQueueError(error instanceof Error ? error.message : "Failed to queue job.");
    } finally {
      setBusy(null);
    }
  }

  async function handleQueueParameterizedAction() {
    if (!status || !paramTargetId) return;
    const definition = PARAMETERIZED_ACTIONS.find((a) => a.actionType === paramActionType);
    if (!definition) return;
    const target = paramTargets.find((t) => t.id === paramTargetId);
    setBusy("param-queue");
    setParamQueueError(null);
    try {
      await createProductionJob(status.production_id, {
        actionId: definition.actionType,
        approvedBy: "studio-user",
        note: `Approved from Production Studio's ${definition.label} picker (${target?.label ?? paramTargetId}).`,
        parameters: { [definition.parameterName]: paramTargetId },
      });
      await Promise.all([
        refreshStatus(status.production_id),
        refreshPlan(status.production_id),
        refreshJobs(status.production_id),
        refreshPipelineData(status.production_id),
      ]);
    } catch (error) {
      setParamQueueError(
        error instanceof Error ? error.message : "Failed to queue parameterized action.",
      );
    } finally {
      setBusy(null);
    }
  }

  // v0.99.0 -- Pipeline Card / Production Graph navigation. Every
  // "Open ->" hands off to an existing Studio via `setActiveSection`
  // -- this page never renders another Studio's editing surface
  // inline. "Generate ->" (Voice) stays on this page: there is no
  // standalone Voice Studio to link to (voice authoring lives inside
  // Character Studio's `VoiceAuthoringPanel` with no production-scope
  // prop, per this release's own research) -- it switches to the
  // Planning tab and selects the Targeted Actions picker's
  // voice.generate action instead, which already targets exactly
  // this Production.
  function openScenePlanningStudio() {
    setActiveSection("scene-planning");
  }
  function openBookStudio() {
    setActiveSection("books");
  }
  function openAssetsStudio() {
    if (selectedProductionId) setActiveProductionId(selectedProductionId);
    setActiveSection("assets");
  }
  function openAnimationStudio() {
    setActiveSection("animation");
  }
  function openVoiceGeneration() {
    setParamActionType("voice.generate");
    setActiveTab("planning");
  }
  function openCharactersStudio() {
    setActiveSection("characters");
  }

  function handleGraphNodeOpen(nodeId: GraphNodeId) {
    if (nodeId === "production") return;
    if (nodeId === "book") return openBookStudio();
    if (nodeId === "artwork") return openAssetsStudio();
    if (nodeId === "voice") return openVoiceGeneration();
    if (nodeId === "animation") return openAnimationStudio();
    if (nodeId === "assets") return openAssetsStudio();
  }

  const scenesStage = status?.stages.find((stage) => stage.name === "scenes") ?? null;
  const bookStage = status?.stages.find((stage) => stage.name === "story") ?? null;
  const artworkStage = status?.stages.find((stage) => stage.name === "artwork") ?? null;
  const voiceStage = status?.stages.find((stage) => stage.name === "voice") ?? null;
  const animationStage = status?.stages.find((stage) => stage.name === "animation") ?? null;

  const voicePublished = voiceTargets.filter(isPublishedTarget).length;
  const voiceNotStarted = voiceTargets.filter(isNotStartedTarget).length;

  const animationAssets = (productionAssets?.assets ?? []).filter(
    (asset) => assetIsCurrent(asset) && assetKind(asset) === "reel-export",
  ).length;
  const animationReports = (productionAssets?.assets ?? []).filter(
    (asset) => assetIsCurrent(asset) && assetKind(asset) === "animation-readiness-report",
  ).length;

  const totalCurrentAssets = (productionAssets?.assets ?? []).filter(assetIsCurrent).length;

  const latestBuild = buildHistory[0] ?? null;

  const publishItems = status
    ? [
        {
          name: "Scenes",
          ready: scenesStage?.state === "ready",
          detail: scenesStage?.state ?? "unknown",
        },
        { name: "Book", ready: bookStage?.state === "ready", detail: bookStage?.state ?? "unknown" },
        {
          name: "Artwork",
          ready: artworkStage?.state === "ready",
          detail: artworkStage?.state ?? "unknown",
        },
        { name: "Voice", ready: voiceStage?.state === "ready", detail: voiceStage?.state ?? "unknown" },
        {
          name: "Animation",
          ready: animationStage?.state === "ready",
          detail: animationStage?.state ?? "unknown",
        },
        {
          name: "Compiler (Foundation-wide)",
          ready: latestBuild?.success ?? null,
          detail: latestBuild
            ? latestBuild.success
              ? `Passing as of last compile (${formatRelativeTime(latestBuild.compiled_at)})`
              : `Failing -- ${latestBuild.error_count} error(s) as of last compile`
            : "No compile recorded yet",
        },
      ]
    : [];
  const publishOverallReady =
    publishItems.length > 0 && publishItems.every((item) => item.ready === true);

  return (
    <div className="numeria-production-studio">
      <header className="numeria-production-studio-header">
        <div>
          <h1>Production Workspace</h1>
          <p>
            Open one Production and see everything about it: Scenes/Story/
            Artwork/Voice/Animation readiness, the recommended next action,
            every asset and job, and whether it's ready to publish -- without
            leaving this page.
          </p>
        </div>
      </header>

      {actionError && <StatusMessage tone="danger">{actionError}</StatusMessage>}
      {createNotice && <StatusMessage tone="warning">{createNotice}</StatusMessage>}

      <div className="numeria-production-studio-layout">
        <Card className="numeria-production-list-panel">
          <div className="numeria-production-list-panel-header">
            <h2>Productions</h2>

            {books.length > 1 && (
              <label className="numeria-production-book-select">
                Book
                <select
                  value={selectedBookId}
                  onChange={(event) => setSelectedBookId(event.target.value)}
                >
                  {books.map((book) => (
                    <option key={book.id} value={book.id}>
                      {book.title}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>

          {productions.length === 0 && (
            <StatusMessage tone="info">
              No Production yet for this Book.
            </StatusMessage>
          )}

          <ul className="numeria-production-list">
            {productions.map((production) => {
              const rowStatus = listStatuses[production.id];
              const rowStage = rowStatus ? deriveCurrentStage(rowStatus) : null;
              return (
                <li key={production.id}>
                  <button
                    type="button"
                    className={
                      production.id === selectedProductionId
                        ? "numeria-production-list-item is-active"
                        : "numeria-production-list-item"
                    }
                    onClick={() => setSelectedProductionId(production.id)}
                  >
                    <span className="numeria-production-list-item-name">
                      {rowStatus?.overall_ready ? "🟢 " : ""}
                      {production.name}
                    </span>
                    {rowStatus && (
                      <span className="numeria-production-list-item-meta">
                        <span className="numeria-production-list-item-percent">
                          {rowStatus.overall_percent}%
                        </span>
                        {rowStage && (
                          <Badge tone={stageTone(rowStatus.stages.find((s) => s.name === rowStage)?.state ?? "not_started")}>
                            {stageLabel(rowStage)}
                          </Badge>
                        )}
                      </span>
                    )}
                  </button>
                </li>
              );
            })}
          </ul>

          <div className="numeria-production-create-row">
            <input
              type="text"
              placeholder="New Production name (optional)"
              value={creatingName}
              onChange={(event) => setCreatingName(event.target.value)}
            />
            <Button requires="canon.write" onClick={handleCreateProduction} disabled={busy === "create"}>
              {busy === "create" ? "Creating..." : "+ New Production"}
            </Button>
          </div>
        </Card>

        {selectedProductionId ? (
          <div className="numeria-production-board">
            {loadingStatus && <StatusMessage tone="info">Resolving status...</StatusMessage>}
            {statusError && <StatusMessage tone="danger">{statusError}</StatusMessage>}

            {status && (
              <>
                {/* v0.99.0 -- always-visible header: name, status,
                    percent, book, last updated -- the spec's own
                    "no navigation required" line, answered before any
                    tab is even chosen. */}
                <Card className="numeria-production-header-bar">
                  <div className="numeria-production-header-bar-top">
                    <div className="numeria-production-header-bar-title">
                      <h2>{status.name}</h2>
                      <Badge tone={overallReadiness(status).tone}>
                        {overallReadiness(status).label}
                      </Badge>
                    </div>
                    <div className="numeria-production-header-bar-percent">
                      {status.overall_percent}%
                    </div>
                  </div>
                  <div className="numeria-production-header-bar-meta">
                    <span>{books.find((book) => book.id === status.book_id)?.title ?? status.book_id}</span>
                    <span aria-hidden="true">·</span>
                    <span>Production</span>
                    {mostRecentJobFirst(jobs)[0] && (
                      <>
                        <span aria-hidden="true">·</span>
                        <span>
                          Last updated {formatRelativeTime(mostRecentJobFirst(jobs)[0].updated_at)}
                        </span>
                      </>
                    )}
                    <Button
                      variant="secondary"
                      className="numeria-production-header-bar-refresh"
                      onClick={() => {
                        void refreshStatus(status.production_id);
                        void refreshPlan(status.production_id);
                        void refreshJobs(status.production_id);
                        void refreshPipelineData(status.production_id);
                      }}
                      disabled={loadingStatus || loadingPlan || loadingJobs}
                    >
                      Refresh
                    </Button>
                  </div>
                  <div className="numeria-production-overall numeria-production-overall-hero">
                    <div className="numeria-production-overall-bar">
                      <div
                        className="numeria-production-overall-bar-fill"
                        style={{ width: `${status.overall_percent}%` }}
                      />
                    </div>
                  </div>
                </Card>

                {pipelineDataError && (
                  <StatusMessage tone="warning">{pipelineDataError}</StatusMessage>
                )}

                <nav className="numeria-production-tabs" aria-label="Production Workspace sections">
                  {WORKSPACE_TABS.map((tab) => (
                    <button
                      key={tab.id}
                      type="button"
                      className={
                        activeTab === tab.id
                          ? "numeria-production-tab is-active"
                          : "numeria-production-tab"
                      }
                      onClick={() => setActiveTab(tab.id)}
                    >
                      {tab.label}
                    </button>
                  ))}
                </nav>

                {activeTab === "overview" && (
                  <>
                    <Card className="numeria-production-dashboard">
                      <p className="numeria-production-section-eyebrow">Overview</p>

                      <dl className="numeria-production-stage-summary">
                        {status.stages.map((stage) => (
                          <div key={stage.name} className="numeria-production-stage-summary-row">
                            <dt>{stageLabel(stage.name)}</dt>
                            <dd>
                              <Badge tone={stageTone(stage.state)}>
                                {stageGlyph(stage.state)} {stage.state.replace("_", " ")}
                              </Badge>
                            </dd>
                          </div>
                        ))}
                      </dl>

                      <div className="numeria-production-quick-stats">
                        <span>
                          <strong>{jobs.length}</strong> job{jobs.length === 1 ? "" : "s"}
                        </span>
                        <span>
                          <strong>{countWarnings(status)}</strong> warning
                          {countWarnings(status) === 1 ? "" : "s"}
                        </span>
                        <span>
                          Publish:{" "}
                          <Badge tone={publishOverallReady ? "success" : "warning"}>
                            {publishOverallReady ? "Ready" : "Blocked"}
                          </Badge>
                        </span>
                      </div>
                    </Card>

                    <Card className="numeria-production-pipeline-cards">
                      <p className="numeria-production-section-eyebrow">Pipeline</p>
                      <div className="numeria-production-card-grid">
                        <div className="numeria-production-stage-card">
                          <h3>Scenes</h3>
                          <Badge tone={stageTone(scenesStage?.state ?? "not_started")}>
                            {stageGlyph(scenesStage?.state ?? "not_started")}{" "}
                            {(scenesStage?.state ?? "not_started").replace("_", " ")}
                          </Badge>
                          <p className="numeria-production-stage-card-detail">
                            {scenesStage?.diagnostics.length ?? 0} diagnostic
                            {(scenesStage?.diagnostics.length ?? 0) === 1 ? "" : "s"}
                          </p>
                          <Button variant="secondary" onClick={openScenePlanningStudio}>
                            Open Scene Planning →
                          </Button>
                        </div>

                        <div className="numeria-production-stage-card">
                          <h3>Book</h3>
                          <Badge tone={stageTone(bookStage?.state ?? "not_started")}>
                            {stageGlyph(bookStage?.state ?? "not_started")}{" "}
                            {(bookStage?.state ?? "not_started").replace("_", " ")}
                          </Badge>
                          <p className="numeria-production-stage-card-detail">
                            {bookStage?.diagnostics.length ?? 0} diagnostic
                            {(bookStage?.diagnostics.length ?? 0) === 1 ? "" : "s"}
                          </p>
                          <Button variant="secondary" onClick={openBookStudio}>
                            Open Book Studio →
                          </Button>
                        </div>

                        <div className="numeria-production-stage-card">
                          <h3>Artwork</h3>
                          <Badge tone={stageTone(artworkStage?.state ?? "not_started")}>
                            {stageGlyph(artworkStage?.state ?? "not_started")}{" "}
                            {(artworkStage?.state ?? "not_started").replace("_", " ")}
                          </Badge>
                          <p className="numeria-production-stage-card-detail">
                            {dashboard
                              ? `${dashboard.published_assets} Published`
                              : `${artworkTargets.filter(isPublishedTarget).length} Published`}
                          </p>
                          <p className="numeria-production-stage-card-detail">
                            {dashboard
                              ? `${dashboard.missing[0]?.missing_count ?? 0} Missing`
                              : `${artworkTargets.filter(isNotStartedTarget).length} Missing`}
                          </p>
                          <Button variant="secondary" onClick={openAssetsStudio}>
                            Open Assets Studio →
                          </Button>
                        </div>

                        <div className="numeria-production-stage-card">
                          <h3>Voice</h3>
                          <Badge tone={stageTone(voiceStage?.state ?? "not_started")}>
                            {stageGlyph(voiceStage?.state ?? "not_started")}{" "}
                            {(voiceStage?.state ?? "not_started").replace("_", " ")}
                          </Badge>
                          <p className="numeria-production-stage-card-detail">
                            {voicePublished} Published
                          </p>
                          <p className="numeria-production-stage-card-detail">
                            {voiceNotStarted} Missing
                          </p>
                          <Button variant="secondary" onClick={openVoiceGeneration}>
                            Generate →
                          </Button>
                        </div>

                        <div className="numeria-production-stage-card">
                          <h3>Animation</h3>
                          <Badge tone={stageTone(animationStage?.state ?? "not_started")}>
                            {stageGlyph(animationStage?.state ?? "not_started")}{" "}
                            {(animationStage?.state ?? "not_started").replace("_", " ")}
                          </Badge>
                          <p className="numeria-production-stage-card-detail">
                            {animationAssets} reel export{animationAssets === 1 ? "" : "s"}
                          </p>
                          <p className="numeria-production-stage-card-detail">
                            {animationReports} readiness report{animationReports === 1 ? "" : "s"}
                          </p>
                          <Button variant="secondary" onClick={openAnimationStudio}>
                            Open Animation Studio →
                          </Button>
                        </div>

                        <div className="numeria-production-stage-card">
                          <h3>Assets</h3>
                          <p className="numeria-production-stage-card-detail">
                            {totalCurrentAssets} total governed asset
                            {totalCurrentAssets === 1 ? "" : "s"}
                          </p>
                          <p className="numeria-production-stage-card-detail">
                            reel exports, animation reports, artwork &amp; voice
                            takes
                          </p>
                          <Button variant="secondary" onClick={openAssetsStudio}>
                            Open Assets Studio →
                          </Button>
                        </div>
                      </div>
                    </Card>

                    <Card className="numeria-production-graph-card">
                      <p className="numeria-production-section-eyebrow">Production Graph</p>
                      <p className="numeria-production-hint">
                        A fixed dependency chain, not a data-driven traversal --
                        click any node to open where that stage is actually
                        edited.
                      </p>
                      <div className="numeria-production-graph">
                        {GRAPH_NODES.map((node, index) => (
                          <div key={node.id} className="numeria-production-graph-item">
                            <button
                              type="button"
                              className={
                                node.id === "production"
                                  ? "numeria-production-graph-node is-current"
                                  : "numeria-production-graph-node"
                              }
                              onClick={() => handleGraphNodeOpen(node.id)}
                              disabled={node.id === "production"}
                            >
                              {node.label}
                            </button>
                            {index < GRAPH_NODES.length - 1 && (
                              <span className="numeria-production-graph-connector" aria-hidden="true">
                                →
                              </span>
                            )}
                          </div>
                        ))}
                      </div>
                      <Button variant="secondary" onClick={openCharactersStudio}>
                        Open Character Studio →
                      </Button>
                    </Card>
                  </>
                )}

                {activeTab === "planning" && (
                  <Card className="numeria-production-planning">
                    <p className="numeria-production-section-eyebrow">Planning</p>
                    <div className="numeria-production-next-step">
                      <h3>Recommended Next Step</h3>
                      {loadingPlan && <StatusMessage tone="info">Calculating plan...</StatusMessage>}
                      {planError && <StatusMessage tone="danger">{planError}</StatusMessage>}
                      {plan && plan.recommended_actions.length > 0 && (
                        <div className="numeria-production-next-step-recommended">
                          <div>
                            <strong>{plan.recommended_actions[0].label}</strong>
                            <p>{plan.recommended_actions[0].reason}</p>
                          </div>
                          <Button requires="media.generate" onClick={handleApproveAndQueue} disabled={busy === "queue"}>
                            {busy === "queue" ? "Queuing..." : "Approve and Queue"}
                          </Button>
                        </div>
                      )}
                      {queueError && <StatusMessage tone="danger">{queueError}</StatusMessage>}
                      {plan && plan.recommended_actions.length === 0 && (
                        <StatusMessage tone="success">
                          Nothing outstanding -- fully ready.
                        </StatusMessage>
                      )}
                      {plan && (plan.available_actions.length > 0 || plan.blocked_actions.length > 0) && (
                        <div className="numeria-production-next-step-lists">
                          {plan.available_actions.length > 0 && (
                            <ul className="numeria-production-action-list is-available">
                              {plan.available_actions.map((action) => (
                                <li key={action.id}>{action.label}</li>
                              ))}
                            </ul>
                          )}
                          {plan.blocked_actions.length > 0 && (
                            <ul className="numeria-production-action-list is-blocked">
                              {plan.blocked_actions.map((action) => (
                                <li key={action.id}>
                                  {action.label} -- {action.reason}
                                </li>
                              ))}
                            </ul>
                          )}
                        </div>
                      )}
                    </div>

                    <div className="numeria-production-param-action">
                      <h3>Targeted Actions</h3>
                      <div className="numeria-production-param-action-controls">
                        <label className="numeria-production-param-action-field">
                          <span className="numeria-production-param-action-field-label">
                            Action
                          </span>
                          <select
                            value={paramActionType}
                            onChange={(event) => setParamActionType(event.target.value)}
                          >
                            {PARAMETERIZED_ACTIONS.map((action) => (
                              <option key={action.actionType} value={action.actionType}>
                                {action.label}
                              </option>
                            ))}
                          </select>
                        </label>
                        <label className="numeria-production-param-action-field">
                          <span className="numeria-production-param-action-field-label">
                            Target
                          </span>
                          <select
                            value={paramTargetId}
                            onChange={(event) => setParamTargetId(event.target.value)}
                            disabled={paramTargets.length === 0}
                          >
                            {paramTargets.length === 0 && <option value="">No eligible targets</option>}
                            {paramTargets.map((target) => (
                              <option key={target.id} value={target.id}>
                                {target.label}
                              </option>
                            ))}
                          </select>
                        </label>
                        <Button requires="media.generate"
                          onClick={handleQueueParameterizedAction}
                          disabled={busy === "param-queue" || !paramTargetId}
                        >
                          {busy === "param-queue" ? "Queuing..." : "Approve and Queue"}
                        </Button>
                      </div>
                      {paramTargetId &&
                        paramTargets.find((target) => target.id === paramTargetId) && (
                          <p className="numeria-production-param-action-target-status">
                            Current status:{" "}
                            {paramTargets.find((target) => target.id === paramTargetId)!.status_summary}
                          </p>
                        )}
                      {paramTargets.length === 0 && (
                        <StatusMessage tone="info">
                          No entity is currently eligible for this action -- it must belong to
                          this Production's own Book.
                        </StatusMessage>
                      )}
                      {paramQueueError && (
                        <StatusMessage tone="danger">{paramQueueError}</StatusMessage>
                      )}
                    </div>
                  </Card>
                )}

                {activeTab === "activity" && (
                  <Card className="numeria-production-jobs">
                    <p className="numeria-production-section-eyebrow">Activity</p>
                    <div className="numeria-production-dashboard-header">
                      <h2>Activity Feed</h2>
                    </div>
                    <p className="numeria-production-hint">
                      Every job a worker has claimed and processed for this
                      Production (v0.87-89: Jobs, Worker, Handlers), most
                      recent first. Read-only.
                    </p>

                    {loadingJobs && <StatusMessage tone="info">Loading jobs...</StatusMessage>}
                    {jobsError && <StatusMessage tone="danger">{jobsError}</StatusMessage>}

                    {!loadingJobs && jobs.length === 0 && (
                      <StatusMessage tone="info">
                        No activity recorded yet -- approve the recommended
                        action on the Planning tab to queue the first one.
                      </StatusMessage>
                    )}

                    {jobs.length > 0 && (
                      <ul className="numeria-production-job-list">
                        {mostRecentJobFirst(jobs).map((job) => {
                          const latestAttempt = job.attempts[job.attempts.length - 1];
                          const touchedIds = [
                            ...(latestAttempt?.result?.created_entity_ids ?? []),
                            ...(latestAttempt?.result?.changed_entity_ids ?? []),
                          ];
                          return (
                            <li key={job.job_id} className="numeria-production-job-row">
                              <div className="numeria-production-job-row-main">
                                <Badge tone={JOB_STATUS_TONE[job.status] ?? "neutral"}>
                                  {jobStatusGlyph(job.status)} {job.status}
                                </Badge>
                                <span className="numeria-production-job-label">
                                  {job.action_label}
                                </span>
                                <span className="numeria-production-job-time">
                                  {formatRelativeTime(job.updated_at)}
                                </span>
                              </div>
                              {latestAttempt?.result?.message && (
                                <p className="numeria-production-job-message">
                                  {latestAttempt.result.message}
                                </p>
                              )}
                              {touchedIds.length > 0 && (
                                <p className="numeria-production-job-entities">
                                  {touchedIds.join(", ")}
                                </p>
                              )}
                              {latestAttempt?.result?.artifact_paths &&
                                latestAttempt.result.artifact_paths.length > 0 && (
                                  <p className="numeria-production-job-artifact">
                                    Artifact: {latestAttempt.result.artifact_paths[0]}
                                  </p>
                                )}
                            </li>
                          );
                        })}
                      </ul>
                    )}
                  </Card>
                )}

                {activeTab === "timeline" && (
                  <Card className="numeria-production-timeline">
                    <h2>Readiness Timeline</h2>
                    <p className="numeria-production-hint">
                      Deterministic dependency order -- Story feeds Artwork
                      and Voice, all three feed Animation, all four feed
                      Publish. No AI planning.
                    </p>

                    <div className="numeria-production-pipeline">
                      {status.stages.map((stage) => (
                        <div key={stage.name} className="numeria-production-pipeline-item">
                          <div
                            className={`numeria-production-pipeline-node is-${stage.state}`}
                          >
                            <span className="numeria-production-pipeline-glyph">
                              {stageGlyph(stage.state)}
                            </span>
                            <span className="numeria-production-pipeline-label">
                              {stageLabel(stage.name)}
                            </span>
                          </div>
                          <div
                            className="numeria-production-pipeline-connector"
                            aria-hidden="true"
                          >
                            <span />
                          </div>
                        </div>
                      ))}
                      <div className="numeria-production-pipeline-item">
                        <div
                          className={`numeria-production-pipeline-node is-${publishOverallReady ? "ready" : "not_started"}`}
                        >
                          <span className="numeria-production-pipeline-glyph">
                            {publishOverallReady ? "✓" : "□"}
                          </span>
                          <span className="numeria-production-pipeline-label">Publish</span>
                        </div>
                      </div>
                    </div>
                  </Card>
                )}

                {activeTab === "diagnostics" && (
                  <Card className="numeria-production-diagnostics-panel">
                    <p className="numeria-production-section-eyebrow">Diagnostics</p>
                    <h2>Diagnostics</h2>
                    <p className="numeria-production-hint">
                      Every finding the four stage pipelines and the
                      Production's own graph wiring have reported, grouped
                      by where it came from -- info, warning, and error
                      verbatim from the underlying pipeline (Book
                      Composition, the voice pipeline, Animation Studio).
                    </p>

                    {status.graph_diagnostics.length === 0 &&
                      status.stages.every((stage) => stage.diagnostics.length === 0) && (
                        <StatusMessage tone="success">
                          No diagnostics -- fully clean.
                        </StatusMessage>
                      )}

                    {status.graph_diagnostics.length > 0 && (
                      <div className="numeria-production-diagnostics-group">
                        <h3>Production</h3>
                        <ul className="numeria-production-diagnostics">
                          {status.graph_diagnostics.map((diagnostic, index) => (
                            <li key={index}>
                              <Badge tone={diagnosticTone(diagnostic.severity)}>
                                {diagnostic.severity}
                              </Badge>{" "}
                              {diagnostic.code}: {diagnostic.message}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {status.stages
                      .filter((stage) => stage.diagnostics.length > 0)
                      .map((stage) => (
                        <div key={stage.name} className="numeria-production-diagnostics-group">
                          <h3>
                            <Badge tone={stageTone(stage.state)}>
                              {stageGlyph(stage.state)}
                            </Badge>{" "}
                            {stageLabel(stage.name)}
                          </h3>
                          <ul className="numeria-production-diagnostics">
                            {stage.diagnostics.map((diagnostic, diagIndex) => (
                              <li key={diagIndex}>
                                <Badge tone={diagnosticTone(diagnostic.severity)}>
                                  {diagnostic.severity}
                                </Badge>{" "}
                                {diagnostic.code}: {diagnostic.message}
                              </li>
                            ))}
                          </ul>
                        </div>
                      ))}
                  </Card>
                )}

                {activeTab === "pipeline" && (
                  <ProductionPipelinePanel
                    bookId={status.book_id}
                    productionId={selectedProductionId}
                    onReleased={() => {
                      void refreshStatus(status.production_id);
                      void refreshPlan(status.production_id);
                      void refreshPipelineData(status.production_id);
                    }}
                  />
                )}

                {activeTab === "publish" && (
                  <Card className="numeria-production-publish">
                    <p className="numeria-production-section-eyebrow">Publish</p>
                    <div className="numeria-production-publish-header">
                      <h2>Ready to Publish</h2>
                      <Badge tone={publishOverallReady ? "success" : "warning"}>
                        Overall: {publishOverallReady ? "Ready" : "Blocked"}
                      </Badge>
                    </div>
                    <p className="numeria-production-hint">
                      Derived from the same four stage states above, plus the
                      Foundation-wide compiler's last recorded result --
                      nothing here is computed independently.
                    </p>
                    <ul className="numeria-production-publish-list">
                      {publishItems.map((item) => (
                        <li key={item.name} className="numeria-production-publish-item">
                          <Badge tone={item.ready === true ? "success" : item.ready === false ? "danger" : "neutral"}>
                            {item.ready === true ? "✓" : item.ready === false ? "✕" : "?"}
                          </Badge>
                          <span className="numeria-production-publish-item-name">{item.name}</span>
                          <span className="numeria-production-publish-item-detail">{item.detail}</span>
                        </li>
                      ))}
                    </ul>
                  </Card>
                )}

                {activeTab === "settings" && (
                  <Card className="numeria-production-settings">
                    <p className="numeria-production-section-eyebrow">Settings</p>
                    <dl className="numeria-production-settings-list">
                      <div className="numeria-production-settings-row">
                        <dt>Production ID</dt>
                        <dd>{status.production_id}</dd>
                      </div>
                      <div className="numeria-production-settings-row">
                        <dt>Name</dt>
                        <dd>{status.name}</dd>
                      </div>
                      <div className="numeria-production-settings-row">
                        <dt>Book</dt>
                        <dd>
                          {books.find((book) => book.id === status.book_id)?.title ?? status.book_id}
                          {" "}
                          ({status.book_id})
                        </dd>
                      </div>
                    </dl>
                    <StatusMessage tone="info">
                      Renaming and configuration aren't supported in Studio
                      yet -- edit <code>knowledge/**/entity.yaml</code>{" "}
                      directly, then use "Refresh Canon" in the header.
                    </StatusMessage>
                  </Card>
                )}
              </>
            )}
          </div>
        ) : (
          <Card className="numeria-production-empty-state">
            <StatusMessage tone="info">
              {productions.length === 0
                ? "Create a Production to see its Scenes/Story/Artwork/Voice/Animation status."
                : "Select a Production to see its Scenes/Story/Artwork/Voice/Animation status."}
            </StatusMessage>
          </Card>
        )}
      </div>
    </div>
  );
}
