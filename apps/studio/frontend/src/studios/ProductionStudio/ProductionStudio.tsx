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

import { resolveBooks, resolveProductions } from "./productionProfile";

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
      label: `Ready \u00b7 ${warnings} Warning${warnings === 1 ? "" : "s"}`,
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

/**
 * v0.85.0 -- "Production Foundation", extended through v0.86-89
 * (Planning/Jobs/Worker/Handlers), and redesigned in v0.90.0
 * ("Production Mission Control") into the operational cockpit those
 * five releases were building toward: select a Production and
 * immediately see its full status board, its recommended next action
 * with a one-click "Approve and Queue," and the real jobs a worker has
 * processed for it -- rather than three separate, disconnected reads
 * a creator had to piece together themselves.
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

export default function ProductionStudio({ onFocusChange }: ProductionStudioProps) {
  const { entities } = useStudio();

  const books = useMemo(() => resolveBooks(entities), [entities]);
  const [selectedBookId, setSelectedBookId] = useState<string>(() => books[0]?.id ?? "");

  const productions = useMemo(
    () => resolveProductions(entities, selectedBookId),
    [entities, selectedBookId],
  );
  const [selectedProductionId, setSelectedProductionId] = useState<string>("");

  const [creatingName, setCreatingName] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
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

  // v0.92.0: the Planning card's parameterized-action mini-section --
  // a producer picks which parameterized action, then which eligible
  // entity to target, kept entirely separate from the planner-driven
  // `plan.recommended_actions[0]` flow above (parameterized actions
  // are never planner-recommended by this release's own design).
  const [paramActionType, setParamActionType] = useState<string>(
    PARAMETERIZED_ACTIONS[0].actionType,
  );
  const [paramTargets, setParamTargets] = useState<ParameterizedActionTarget[]>([]);
  const [paramTargetId, setParamTargetId] = useState<string>("");
  const [loadingParamTargets, setLoadingParamTargets] = useState(false);
  const [paramTargetsError, setParamTargetsError] = useState<string | null>(null);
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

  // v0.90.0: auto-select -- the single biggest reported UX gap. A
  // Production existing and being visible in the list is no longer
  // distinct from it being focused: the first Production (stable,
  // alphabetical -- same order the list itself renders) is selected
  // the moment the list is non-empty and nothing valid is already
  // selected, so the dashboard is never the empty "select a
  // Production" state while a Production is sitting right there in
  // the list looking selected.
  useEffect(() => {
    if (productions.length === 0) {
      if (selectedProductionId !== "") setSelectedProductionId("");
      return;
    }
    const stillValid = productions.some((production) => production.id === selectedProductionId);
    if (!stillValid) {
      setSelectedProductionId(productions[0].id);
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

  async function refreshParamTargets(productionId: string, actionType: string) {
    setLoadingParamTargets(true);
    setParamTargetsError(null);
    try {
      const result = await listParameterizedActionTargets(productionId, actionType);
      setParamTargets(result);
      setParamTargetId((previous) =>
        result.some((target) => target.id === previous) ? previous : (result[0]?.id ?? ""),
      );
    } catch (error) {
      setParamTargetsError(
        error instanceof Error ? error.message : "Failed to load eligible targets.",
      );
      setParamTargets([]);
      setParamTargetId("");
    } finally {
      setLoadingParamTargets(false);
    }
  }

  useEffect(() => {
    if (selectedProductionId) {
      void refreshStatus(selectedProductionId);
      void refreshPlan(selectedProductionId);
      void refreshJobs(selectedProductionId);
    } else {
      setStatus(null);
      setStatusError(null);
      setPlan(null);
      setPlanError(null);
      setJobs([]);
      setJobsError(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedProductionId]);

  // v0.92.0: re-fetch eligible targets whenever the selected
  // Production or the chosen parameterized action type changes --
  // never cached across either, so a Book edit that adds/removes an
  // eligible Artwork/VoiceLine is reflected the next time this picker
  // is opened.
  useEffect(() => {
    if (selectedProductionId) {
      void refreshParamTargets(selectedProductionId, paramActionType);
    } else {
      setParamTargets([]);
      setParamTargetId("");
      setParamTargetsError(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedProductionId, paramActionType]);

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
    try {
      const summary = await createProduction(selectedBookId, creatingName || undefined);
      setCreatingName("");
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
        refreshParamTargets(status.production_id, paramActionType),
      ]);
    } catch (error) {
      setParamQueueError(
        error instanceof Error ? error.message : "Failed to queue parameterized action.",
      );
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="numeria-production-studio">
      <header className="numeria-production-studio-header">
        <div>
          <h1>Production</h1>
          <p>
            Mission control for one Production: its Story/Artwork/
            Voice/Animation status, the recommended next action, and
            the jobs a worker has actually processed for it.
          </p>
        </div>
      </header>

      {actionError && <StatusMessage tone="danger">{actionError}</StatusMessage>}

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
            <Button onClick={handleCreateProduction} disabled={busy === "create"}>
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
                <Card className="numeria-production-dashboard">
                  <p className="numeria-production-section-eyebrow">Overview</p>
                  <div className="numeria-production-dashboard-header">
                    <div>
                      <p className="numeria-production-book-line">
                        Book: {books.find((book) => book.id === status.book_id)?.title ?? status.book_id}
                      </p>
                      <h2>{status.name}</h2>
                    </div>
                    <Button
                      variant="secondary"
                      onClick={() => {
                        void refreshStatus(status.production_id);
                        void refreshPlan(status.production_id);
                        void refreshJobs(status.production_id);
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
                    <div className="numeria-production-overall-line">
                      <span>
                        Overall: <strong>{status.overall_percent}%</strong>
                      </span>
                      <Badge tone={overallReadiness(status).tone}>
                        {overallReadiness(status).label}
                      </Badge>
                    </div>
                  </div>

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
                    {mostRecentJobFirst(jobs)[0] && (
                      <span>
                        Last activity {formatRelativeTime(mostRecentJobFirst(jobs)[0].updated_at)}
                      </span>
                    )}
                  </div>
                </Card>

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
                        <Button onClick={handleApproveAndQueue} disabled={busy === "queue"}>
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

                  {/* v0.92.0 -- "Parameterized Production Actions": a
                      second, separate mini-section -- never folded
                      into the planner-driven recommendation above,
                      since a parameterized action is never
                      plan-recommended by this release's own design.
                      The producer picks the action, then the exact
                      target; the UI stays deterministic -- it only
                      ever lists entities the backend already confirmed
                      eligible.

                      v0.93.1 renamed this section from "Generate
                      Artwork or Voice Take" to "Targeted Actions" --
                      the old name named today's two actions instead
                      of the pattern, so it would have needed renaming
                      again the moment animation.generate or a
                      publish.take action is registered. The two
                      selects also gained real visible "Action"/
                      "Target" labels (previously aria-label only),
                      and the selected target's current take state
                      (Published / Approved, not yet published / N
                      draft takes / No take generated yet) now renders
                      under the controls -- a producer can see what
                      they're about to regenerate before they queue
                      another take, rather than discovering it only
                      after the fact in Job History. */}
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
                          disabled={loadingParamTargets || paramTargets.length === 0}
                        >
                          {paramTargets.length === 0 && <option value="">No eligible targets</option>}
                          {paramTargets.map((target) => (
                            <option key={target.id} value={target.id}>
                              {target.label}
                            </option>
                          ))}
                        </select>
                      </label>
                      <Button
                        onClick={handleQueueParameterizedAction}
                        disabled={busy === "param-queue" || !paramTargetId}
                      >
                        {busy === "param-queue" ? "Queuing..." : "Approve and Queue"}
                      </Button>
                    </div>
                    {!loadingParamTargets &&
                      !paramTargetsError &&
                      paramTargetId &&
                      paramTargets.find((target) => target.id === paramTargetId) && (
                        <p className="numeria-production-param-action-target-status">
                          Current status:{" "}
                          {paramTargets.find((target) => target.id === paramTargetId)!.status_summary}
                        </p>
                      )}
                    {loadingParamTargets && (
                      <StatusMessage tone="info">Loading eligible targets...</StatusMessage>
                    )}
                    {paramTargetsError && (
                      <StatusMessage tone="danger">{paramTargetsError}</StatusMessage>
                    )}
                    {!loadingParamTargets && !paramTargetsError && paramTargets.length === 0 && (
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

                <Card className="numeria-production-jobs">
                  <p className="numeria-production-section-eyebrow">Execution</p>
                  <div className="numeria-production-dashboard-header">
                    <h2>Jobs</h2>
                  </div>
                  <p className="numeria-production-hint">
                    Approved production work, claimed and processed by
                    the worker (v0.87-89: Jobs, Worker, Handlers).
                  </p>

                  {loadingJobs && <StatusMessage tone="info">Loading jobs...</StatusMessage>}
                  {jobsError && <StatusMessage tone="danger">{jobsError}</StatusMessage>}

                  {!loadingJobs && jobs.length === 0 && (
                    <StatusMessage tone="info">
                      No jobs recorded yet -- approve the recommended
                      action above to queue the first one.
                    </StatusMessage>
                  )}

                  {jobs.length > 0 && (
                    <ul className="numeria-production-job-list">
                      {mostRecentJobFirst(jobs).map((job) => {
                        const latestAttempt = job.attempts[job.attempts.length - 1];
                        return (
                          <li key={job.job_id} className="numeria-production-job-row">
                            <div className="numeria-production-job-row-main">
                              <Badge tone={JOB_STATUS_TONE[job.status] ?? "neutral"}>
                                {jobStatusGlyph(job.status)} {job.status}
                              </Badge>
                              <span className="numeria-production-job-label">
                                {job.action_label}
                              </span>
                            </div>
                            {latestAttempt?.result?.message && (
                              <p className="numeria-production-job-message">
                                {latestAttempt.result.message}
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

                <Card className="numeria-production-timeline">
                  <h2>Timeline</h2>
                  <p className="numeria-production-hint">
                    Deterministic dependency order -- Story feeds Artwork
                    and Voice, all three feed Animation. No AI planning.
                  </p>

                  <div className="numeria-production-pipeline">
                    {status.stages.map((stage, index) => (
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
                        {index < status.stages.length - 1 && (
                          <div
                            className="numeria-production-pipeline-connector"
                            aria-hidden="true"
                          >
                            <span />
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </Card>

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
              </>
            )}
          </div>
        ) : (
          <Card className="numeria-production-empty-state">
            <StatusMessage tone="info">
              {productions.length === 0
                ? "Create a Production to see its Story/Artwork/Voice/Animation status."
                : "Select a Production to see its Story/Artwork/Voice/Animation status."}
            </StatusMessage>
          </Card>
        )}
      </div>
    </div>
  );
}
