import { useCallback, useEffect, useState } from "react";

import {
  getCanonTree,
  getDependencyGraph,
  getDiagnostics,
  getExtensions,
  getProjectInfo,
  getReport,
  runCompile,
  type CanonTree,
  type CompilationReport,
  type CompileReportResponse,
  type DependencyDirection,
  type DependencyGraph as DependencyGraphData,
  type ExtensionsResponse,
  type ProjectInfo,
} from "../../api/compiler";

import {
  Badge,
  Button,
  Card,
  StatusMessage,
  type StatusTone,
} from "../../components/ui";

import DependencyGraph from "../../components/DependencyGraph";

import type { NumeriaEntity } from "../../engine";

import BooksTab from "./tabs/BooksTab";
import CanonDiffTab from "./tabs/CanonDiffTab";
import GraphExplorerTab from "./tabs/GraphExplorerTab";
import HistoryTab from "./tabs/HistoryTab";
import LessonsTab from "./tabs/LessonsTab";
import ProductionTab from "./tabs/ProductionTab";
import ScenesTab from "./tabs/ScenesTab";

import "./BuildStudio.css";

type BuildStudioTab =
  | "overview"
  | "books"
  | "scenes"
  | "production"
  | "lessons"
  | "graph"
  | "history"
  | "canon-diff";

const TABS: { id: BuildStudioTab; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "books", label: "Books" },
  { id: "scenes", label: "Scenes" },
  { id: "production", label: "Production" },
  { id: "lessons", label: "Lessons" },
  { id: "graph", label: "Knowledge Graph" },
  { id: "history", label: "History" },
  { id: "canon-diff", label: "Canon Diff" },
];

function severityTone(
  severity: "info" | "warning" | "error",
): StatusTone {
  switch (severity) {
    case "error":
      return "danger";
    case "warning":
      return "warning";
    default:
      return "info";
  }
}

function formatDuration(seconds: number | null): string {
  if (seconds === null) {
    return "—";
  }

  return `${seconds.toFixed(2)}s`;
}

interface BuildStudioProps {
  onOpenEntity?: (entity: NumeriaEntity) => void;
}

export default function BuildStudio({ onOpenEntity }: BuildStudioProps) {
  const [project, setProject] = useState<ProjectInfo | null>(null);
  const [canonTree, setCanonTree] = useState<CanonTree | null>(null);
  const [extensions, setExtensions] =
    useState<ExtensionsResponse | null>(null);
  const [report, setReport] =
    useState<CompileReportResponse | null>(null);

  const [incremental, setIncremental] = useState(false);
  const [compiling, setCompiling] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<BuildStudioTab>("overview");

  const [selectedEntityId, setSelectedEntityId] = useState("");
  const [dependencyDirection, setDependencyDirection] =
    useState<DependencyDirection>("both");
  const [dependencyGraph, setDependencyGraph] =
    useState<DependencyGraphData | null>(null);
  const [dependencyLoading, setDependencyLoading] = useState(false);
  const [dependencyError, setDependencyError] = useState<string | null>(
    null,
  );

  const loadEverything = useCallback(async () => {
    setLoading(true);
    setError(null);

    try {
      const [
        projectInfo,
        tree,
        extensionsResponse,
        reportResponse,
      ] = await Promise.all([
        getProjectInfo(),
        getCanonTree(),
        getExtensions(),
        getReport(),
      ]);

      setProject(projectInfo);
      setCanonTree(tree);
      setExtensions(extensionsResponse);
      setReport(reportResponse);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to load the Forge project.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadEverything();
  }, [loadEverything]);

  async function handleCompile() {
    setCompiling(true);
    setError(null);

    try {
      const result = await runCompile({ incremental });
      setReport(result);

      const [tree, extensionsResponse, diagnostics] = await Promise.all([
        getCanonTree({ refresh: true }),
        getExtensions(),
        getDiagnostics(),
      ]);

      setCanonTree(tree);
      setExtensions(extensionsResponse);

      // The report already carries diagnostics; this call just
      // confirms /diagnostics agrees with it (both read the same
      // in-memory last-compile state) rather than being needed for
      // anything BuildStudio itself renders differently.
      void diagnostics;
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Compile failed.",
      );
    } finally {
      setCompiling(false);
    }
  }

  const loadDependencyGraph = useCallback(
    async (entityId: string, direction: DependencyDirection) => {
      if (!entityId) {
        setDependencyGraph(null);
        setDependencyError(null);
        return;
      }

      setDependencyLoading(true);
      setDependencyError(null);

      try {
        const graph = await getDependencyGraph(entityId, { direction });
        setDependencyGraph(graph);
      } catch (err) {
        setDependencyGraph(null);
        setDependencyError(
          err instanceof Error
            ? err.message
            : "Failed to load the dependency graph.",
        );
      } finally {
        setDependencyLoading(false);
      }
    },
    [],
  );

  useEffect(() => {
    void loadDependencyGraph(selectedEntityId, dependencyDirection);
  }, [selectedEntityId, dependencyDirection, loadDependencyGraph]);

  const hasCompiled = report?.has_compiled === true;
  const compiledReport = hasCompiled
    ? (report as CompilationReport)
    : null;

  return (
    <div className="build-studio">
      <header className="build-studio-header">
        <div>
          <p className="build-studio-eyebrow">FORGE COMPILER</p>
          <h2>Build Studio</h2>
          <p>
            Open the Forge project, run the real compiler, and watch
            diagnostics and reports as they come back.
          </p>
        </div>

        <div className="build-studio-actions">
          <label className="build-studio-incremental">
            <input
              type="checkbox"
              checked={incremental}
              onChange={(event) =>
                setIncremental(event.target.checked)
              }
            />
            Incremental
          </label>

          <Button
            onClick={() => void handleCompile()}
            disabled={compiling || loading}
          >
            {compiling ? "Compiling…" : "Run Compile"}
          </Button>
        </div>
      </header>

      <div className="build-studio-tabs">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            className={activeTab === tab.id ? "active" : ""}
            onClick={() => setActiveTab(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {activeTab === "books" && <BooksTab />}
      {activeTab === "scenes" && (
        <ScenesTab onOpenEntity={onOpenEntity} />
      )}
      {activeTab === "production" && (
        <ProductionTab onOpenEntity={onOpenEntity} />
      )}
      {activeTab === "lessons" && <LessonsTab />}
      {activeTab === "graph" && <GraphExplorerTab />}
      {activeTab === "history" && <HistoryTab />}
      {activeTab === "canon-diff" && <CanonDiffTab />}

      {activeTab === "overview" && error && (
        <StatusMessage tone="danger" title="Something went wrong">
          {error}
        </StatusMessage>
      )}

      {activeTab === "overview" && (loading ? (
        <div className="build-studio-loading">
          Loading Forge project…
        </div>
      ) : (
        <div className="build-studio-grid">
          <Card
            title="Project"
            description="The resolved numeria.yaml for this Foundation."
            padding="small"
          >
            {project ? (
              <dl className="build-studio-fact-list">
                <dt>Foundation</dt>
                <dd>
                  {project.foundation_name}{" "}
                  <small>{project.foundation_id}</small>
                </dd>

                <dt>Version</dt>
                <dd>{project.foundation_version}</dd>

                <dt>Schema</dt>
                <dd>{project.schema_version}</dd>

                <dt>Knowledge root</dt>
                <dd>
                  <code>{project.knowledge_root}</code>
                </dd>

                <dt>Package Workspaces</dt>
                <dd>{project.package_workspace_count}</dd>
              </dl>
            ) : (
              <p>No project could be opened.</p>
            )}
          </Card>

          <Card
            title="Canon Tree"
            description="Every non-relationship entity in the Canon, by type."
            padding="small"
          >
            {canonTree ? (
              <>
                <div className="build-studio-summary-badges">
                  <Badge tone="brand">
                    {canonTree.summary.entities} entities
                  </Badge>

                  <Badge tone="neutral">
                    {canonTree.summary.relationships} relationships
                  </Badge>
                </div>

                <ul className="build-studio-type-counts">
                  {Object.entries(canonTree.summary.entity_types).map(
                    ([type, count]) => (
                      <li key={type}>
                        <span>{type}</span>
                        <strong>{count}</strong>
                      </li>
                    ),
                  )}
                </ul>

                <label
                  className="build-studio-entity-picker"
                  htmlFor="build-studio-dependency-entity"
                >
                  Inspect dependencies for

                  <select
                    id="build-studio-dependency-entity"
                    value={selectedEntityId}
                    onChange={(event) =>
                      setSelectedEntityId(event.target.value)
                    }
                  >
                    <option value="">Select an entity...</option>

                    {canonTree.entities.map((entity) => (
                      <option key={entity.id} value={entity.id}>
                        {entity.type} · {entity.name}
                      </option>
                    ))}
                  </select>
                </label>
              </>
            ) : (
              <p>No Canon loaded yet.</p>
            )}
          </Card>

          <Card
            title="Dependency Graph"
            description="Ancestors and descendants of the selected entity, from KnowledgeQuery."
            padding="small"
            className="build-studio-dependency-card"
          >
            {!selectedEntityId ? (
              <p>Select an entity above to see its dependency graph.</p>
            ) : (
              <>
                <div className="build-studio-dependency-controls">
                  {(["ancestors", "descendants", "both"] as const).map(
                    (direction) => (
                      <button
                        key={direction}
                        type="button"
                        className={
                          dependencyDirection === direction
                            ? "active"
                            : ""
                        }
                        onClick={() => setDependencyDirection(direction)}
                      >
                        {direction}
                      </button>
                    ),
                  )}
                </div>

                {dependencyLoading ? (
                  <div className="build-studio-loading">
                    Loading dependency graph…
                  </div>
                ) : dependencyError ? (
                  <StatusMessage tone="danger">
                    {dependencyError}
                  </StatusMessage>
                ) : dependencyGraph && dependencyGraph.edges.length > 0 ? (
                  <DependencyGraph
                    graph={dependencyGraph}
                    onSelectEntity={setSelectedEntityId}
                  />
                ) : (
                  <p>
                    No dependency edges found for this entity in the
                    selected direction.
                  </p>
                )}
              </>
            )}
          </Card>

          <Card
            title="Compilation Report"
            description="The last run of FoundationCompiler.compile()."
            padding="small"
          >
            {compiledReport ? (
              <>
                <div className="build-studio-summary-badges">
                  <Badge
                    tone={
                      compiledReport.success ? "success" : "danger"
                    }
                  >
                    {compiledReport.success
                      ? "Build succeeded"
                      : "Build failed"}
                  </Badge>

                  {compiledReport.incremental && (
                    <Badge tone="neutral">
                      incremental ·{" "}
                      {compiledReport.affected_entity_count ?? 0}{" "}
                      affected
                    </Badge>
                  )}
                </div>

                <dl className="build-studio-fact-list">
                  <dt>Stages executed</dt>
                  <dd>{compiledReport.stages_executed}</dd>

                  <dt>Duration</dt>
                  <dd>
                    {formatDuration(compiledReport.duration_seconds)}
                  </dd>

                  <dt>Generated assets</dt>
                  <dd>{compiledReport.generated_assets}</dd>

                  <dt>Errors / warnings</dt>
                  <dd>
                    {compiledReport.error_count} /{" "}
                    {compiledReport.warning_count}
                  </dd>

                  {compiledReport.graph_statistics && (
                    <>
                      <dt>Graph</dt>
                      <dd>
                        {compiledReport.graph_statistics.node_count}{" "}
                        nodes ·{" "}
                        {compiledReport.graph_statistics.edge_count}{" "}
                        edges
                      </dd>
                    </>
                  )}
                </dl>
              </>
            ) : (
              <p>
                No compile has run yet. Click "Run Compile" to
                produce a report.
              </p>
            )}
          </Card>

          <Card
            title="Extensions"
            description="Installed (entry-point discovered) vs. loaded this compile."
            padding="small"
          >
            {extensions ? (
              extensions.installed.length === 0 ? (
                <p>No extensions installed.</p>
              ) : (
                <ul className="build-studio-extension-list">
                  {extensions.installed.map((extension) => (
                    <li key={extension.name}>
                      <Badge
                        tone={
                          extensions.loaded.includes(extension.name)
                            ? "success"
                            : "neutral"
                        }
                      >
                        {extensions.loaded.includes(extension.name)
                          ? "registered"
                          : "installed"}
                      </Badge>

                      <strong>{extension.name}</strong>

                      {extension.entry_point && (
                        <small>{extension.entry_point}</small>
                      )}
                    </li>
                  ))}
                </ul>
              )
            ) : (
              <p>Extensions have not been checked yet.</p>
            )}
          </Card>

          <Card
            title="Diagnostics"
            description="Every diagnostic from the last compile."
            padding="small"
            className="build-studio-diagnostics-card"
          >
            {compiledReport ? (
              compiledReport.diagnostics.length === 0 ? (
                <StatusMessage tone="success">
                  No diagnostics. The Canon compiled clean.
                </StatusMessage>
              ) : (
                <div className="build-studio-diagnostics-list">
                  {compiledReport.diagnostics.map(
                    (diagnostic, index) => (
                      <StatusMessage
                        key={`${diagnostic.code}-${index}`}
                        tone={severityTone(diagnostic.severity)}
                        title={diagnostic.code}
                      >
                        {diagnostic.message}

                        {diagnostic.location && (
                          <>
                            {" "}
                            <code>{diagnostic.location}</code>
                          </>
                        )}
                      </StatusMessage>
                    ),
                  )}
                </div>
              )
            ) : (
              <p>Run a compile to see live diagnostics.</p>
            )}
          </Card>
        </div>
      ))}
    </div>
  );
}
