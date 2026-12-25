export interface ProjectInfo {
  root_path: string;
  foundation_id: string;
  foundation_name: string;
  foundation_version: string;
  schema_version: string;
  knowledge_root: string;
  package_workspace_count: number;
}

export interface CompilerCanonEntity {
  id: string;
  type: string;
  name: string;
  path: string;
  data: Record<string, unknown>;
}

export interface CanonTreeSummary {
  entities: number;
  relationships: number;
  entity_types: Record<string, number>;
  relationship_types: Record<string, number>;
}

export interface CanonTree {
  entities: CompilerCanonEntity[];
  summary: CanonTreeSummary;
}

export interface CompilerDiagnostic {
  severity: "info" | "warning" | "error";
  code: string;
  message: string;
  location: string | null;
}

export interface GraphStatistics {
  node_count: number;
  edge_count: number;
  edge_type_counts: Record<string, number>;
  orphaned_entity_count: number;
  acyclic_relationship_types: string[];
}

export interface CompilationReport {
  has_compiled: true;
  schema: string;
  success: boolean;
  stages_executed: number;
  duration_seconds: number | null;
  characters_processed: number;
  assets_published: number;
  generated_assets: number;
  entity_counts: Record<string, number>;
  relationship_count: number;
  published_by_format: Record<string, number>;
  error_count: number;
  warning_count: number;
  graph_statistics: GraphStatistics | null;
  diagnostics: CompilerDiagnostic[];
  packages: unknown[];
  provenance: Record<string, unknown> | null;
  incremental: boolean;
  affected_entity_count: number | null;
  loaded_extensions: string[];
}

export interface NoCompileYet {
  has_compiled: false;
}

export type CompileReportResponse = CompilationReport | NoCompileYet;

export interface DiagnosticsResponse {
  has_compiled: boolean;
  diagnostics: CompilerDiagnostic[];
}

export interface ExtensionInfo {
  name: string;
  source: string;
  entry_point: string | null;
}

export interface ExtensionsResponse {
  installed: ExtensionInfo[];
  loaded: string[];
  discovery_enabled: boolean;
}

export interface DependencyGraphEdge {
  id: string;
  type: string;
  source: string;
  target: string;
}

export interface DependencyGraph {
  entity_id: string;
  nodes: CompilerCanonEntity[];
  edges: DependencyGraphEdge[];
}

export type DependencyDirection = "ancestors" | "descendants" | "both";

const API_BASE_URL: string = import.meta.env.VITE_NUMERIA_API_BASE_URL ?? "http://localhost:8001";

async function getJson<T>(
  path: string,
  params?: Record<string, string | boolean>,
): Promise<T> {
  const query = params
    ? "?" +
      new URLSearchParams(
        Object.fromEntries(
          Object.entries(params).map(([key, value]) => [
            key,
            String(value),
          ]),
        ),
      ).toString()
    : "";

  const response = await fetch(`${API_BASE_URL}${path}${query}`);

  if (!response.ok) {
    throw new Error(
      `Request failed: ${response.status} ${response.statusText}`,
    );
  }

  return response.json() as Promise<T>;
}

export function getProjectInfo(): Promise<ProjectInfo> {
  return getJson<ProjectInfo>("/api/compiler/project");
}

export function getCanonTree(
  options: { refresh?: boolean } = {},
): Promise<CanonTree> {
  return getJson<CanonTree>("/api/compiler/canon-tree", {
    refresh: options.refresh ?? false,
  });
}

export async function runCompile(
  options: { incremental?: boolean } = {},
): Promise<CompilationReport> {
  const response = await fetch(
    `${API_BASE_URL}/api/compiler/compile?incremental=${
      options.incremental ?? false
    }`,
    { method: "POST" },
  );

  if (!response.ok) {
    throw new Error(
      `Compile failed: ${response.status} ${response.statusText}`,
    );
  }

  return response.json() as Promise<CompilationReport>;
}

export function getReport(): Promise<CompileReportResponse> {
  return getJson<CompileReportResponse>("/api/compiler/report");
}

export function getDiagnostics(): Promise<DiagnosticsResponse> {
  return getJson<DiagnosticsResponse>("/api/compiler/diagnostics");
}

export function getExtensions(): Promise<ExtensionsResponse> {
  return getJson<ExtensionsResponse>("/api/compiler/extensions");
}

export function getDependencyGraph(
  entityId: string,
  options: {
    direction?: DependencyDirection;
    maxDepth?: number;
  } = {},
): Promise<DependencyGraph> {
  const params: Record<string, string | boolean> = {
    direction: options.direction ?? "both",
  };

  if (options.maxDepth !== undefined) {
    params.max_depth = String(options.maxDepth);
  }

  return getJson<DependencyGraph>(
    `/api/compiler/entity/${encodeURIComponent(entityId)}/dependencies`,
    params,
  );
}
