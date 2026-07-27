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

import { resolveBooks, resolveProductions } from "./productionProfile";

import "./ProductionStudio.css";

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

/**
 * v0.85.0 -- "Production Foundation". The first, deliberately narrow
 * step toward "Production becomes the center of Numeria Studio": a
 * `Production` is the root object a creator actually thinks in terms
 * of ("I'm making Book 1"), rolling up the already-existing Story
 * (Book Composition), Artwork, Voice, and Animation pipelines into
 * one status board and a deterministic Timeline. This release
 * generates nothing and calls no AI provider -- "just visibility,"
 * per the release's own scope. No AI Producer, no queue, no cost
 * tracking -- those are later, separately-dated releases.
 *
 * Read-only browsing (which Books/Productions exist) is entirely
 * client-side, derived from `entities` (see `productionProfile.ts`).
 * The real backend actions are: creating a Production (id assignment
 * + the formal HAS_PRODUCTION edge) and resolving its status (a live
 * read over three other pipelines' own Canon state, not a stored
 * field) -- the same "read-only browse first, real action second"
 * shape `BookStudio`/`AnimationStudio` established.
 */
export default function ProductionStudio() {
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

  useEffect(() => {
    setSelectedProductionId("");
    setStatus(null);
    setStatusError(null);
    setPlan(null);
    setPlanError(null);
  }, [selectedBookId]);

  async function refreshStatus(productionId: string) {
    setLoadingStatus(true);
    setStatusError(null);
    try {
      const result = await getProductionStatus(productionId);
      setStatus(result);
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

  useEffect(() => {
    if (selectedProductionId) {
      void refreshStatus(selectedProductionId);
      void refreshPlan(selectedProductionId);
    } else {
      setStatus(null);
      setStatusError(null);
      setPlan(null);
      setPlanError(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedProductionId]);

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

  return (
    <div className="numeria-production-studio">
      <header className="numeria-production-studio-header">
        <div>
          <h1>Production</h1>
          <p>
            One Production, one status board. Story, Artwork, Voice, and
            Animation, rolled up from what's already in the Canon --
            nothing here generates new content.
          </p>
        </div>

        <label className="numeria-production-book-select">
          Book
          <select value={selectedBookId} onChange={(event) => setSelectedBookId(event.target.value)}>
            {books.map((book) => (
              <option key={book.id} value={book.id}>
                {book.title}
              </option>
            ))}
          </select>
        </label>
      </header>

      {actionError && <StatusMessage tone="danger">{actionError}</StatusMessage>}

      <div className="numeria-production-studio-layout">
        <Card className="numeria-production-list-panel">
          <h2>Productions</h2>

          {productions.length === 0 && (
            <StatusMessage tone="info">
              No Production yet for this Book.
            </StatusMessage>
          )}

          <ul className="numeria-production-list">
            {productions.map((production) => (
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
                  {production.name}
                </button>
              </li>
            ))}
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
                  <div className="numeria-production-dashboard-header">
                    <h2>{status.name}</h2>
                    <Button
                      variant="secondary"
                      onClick={() => {
                        void refreshStatus(status.production_id);
                        void refreshPlan(status.production_id);
                      }}
                      disabled={loadingStatus || loadingPlan}
                    >
                      Refresh
                    </Button>
                  </div>

                  {status.graph_diagnostics.length > 0 && (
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
                  )}

                  <div className="numeria-production-next-step">
                    <h3>Next Step</h3>
                    {loadingPlan && <StatusMessage tone="info">Calculating plan...</StatusMessage>}
                    {planError && <StatusMessage tone="danger">{planError}</StatusMessage>}
                    {plan && plan.recommended_actions.length > 0 && (
                      <div className="numeria-production-next-step-recommended">
                        <strong>{plan.recommended_actions[0].label}</strong>
                        <p>{plan.recommended_actions[0].reason}</p>
                      </div>
                    )}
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

                  <div className="numeria-production-overall">
                    <div className="numeria-production-overall-bar">
                      <div
                        className="numeria-production-overall-bar-fill"
                        style={{ width: `${status.overall_percent}%` }}
                      />
                    </div>
                    <span>
                      Overall: {status.overall_percent}% --{" "}
                      <strong>{status.overall_ready ? "Ready" : "Not Ready"}</strong>
                    </span>
                  </div>
                </Card>

                <Card className="numeria-production-timeline">
                  <h2>Timeline</h2>
                  <p className="numeria-production-hint">
                    Deterministic dependency order -- Story feeds Artwork
                    and Voice, all three feed Animation. No AI planning.
                  </p>

                  <ol className="numeria-production-timeline-list">
                    {status.stages.map((stage, index) => (
                      <li key={stage.name}>
                        <div className="numeria-production-timeline-node">
                          <Badge tone={stageTone(stage.state)}>
                            {stageGlyph(stage.state)} {stageLabel(stage.name)}
                          </Badge>
                          {stage.diagnostics.length > 0 && (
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
                          )}
                        </div>
                        {index < status.stages.length - 1 && (
                          <div className="numeria-production-timeline-arrow">↓</div>
                        )}
                      </li>
                    ))}
                  </ol>
                </Card>
              </>
            )}
          </div>
        ) : (
          <Card className="numeria-production-empty-state">
            <StatusMessage tone="info">
              Select or create a Production to see its Story/Artwork/
              Voice/Animation status.
            </StatusMessage>
          </Card>
        )}
      </div>
    </div>
  );
}
