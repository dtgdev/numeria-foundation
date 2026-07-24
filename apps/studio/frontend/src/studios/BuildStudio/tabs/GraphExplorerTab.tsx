import { useEffect, useMemo, useState } from "react";

import { getFullGraph } from "../../../api/build";
import type { FullGraphResponse } from "../../../api/build";

import { Card, StatusMessage } from "../../../components/ui";
import FullGraphExplorer from "../../../components/FullGraphExplorer";

/** "Explore generated knowledge graphs" (v0.32.0 -- "Visual Build
 * Explorer"). Every non-relationship Canon entity and every edge
 * between them, from the same cached CanonicalKnowledgeModel Build
 * Studio's other tabs already use -- not a re-read of
 * build/graph/knowledge.json, since the in-memory model is always at
 * least as fresh and Studio already has it loaded. */
export default function GraphExplorerTab() {
  const [graph, setGraph] = useState<FullGraphResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [visibleTypes, setVisibleTypes] = useState<Set<string>>(new Set());

  useEffect(() => {
    setLoading(true);

    getFullGraph()
      .then((result) => {
        setGraph(result);
        setVisibleTypes(new Set(result.nodes.map((node) => node.type)));
      })
      .catch((err) =>
        setError(
          err instanceof Error ? err.message : "Failed to load the graph.",
        ),
      )
      .finally(() => setLoading(false));
  }, []);

  const allTypes = useMemo(
    () =>
      graph
        ? Array.from(new Set(graph.nodes.map((node) => node.type))).sort()
        : [],
    [graph],
  );

  function toggleType(type: string) {
    setVisibleTypes((current) => {
      const next = new Set(current);

      if (next.has(type)) {
        next.delete(type);
      } else {
        next.add(type);
      }

      return next;
    });
  }

  if (loading) {
    return <div className="build-studio-loading">Loading the graph…</div>;
  }

  if (error) {
    return <StatusMessage tone="danger">{error}</StatusMessage>;
  }

  if (!graph || graph.nodes.length === 0) {
    return <StatusMessage tone="info">The Canon is empty.</StatusMessage>;
  }

  return (
    <Card
      title="Knowledge Graph"
      description={`${graph.nodes.length} entities, ${graph.edges.length} relationships. One column per type.`}
      padding="small"
      className="build-explorer-graph-card"
    >
      <div className="build-explorer-type-filter">
        {allTypes.map((type) => (
          <button
            key={type}
            type="button"
            className={visibleTypes.has(type) ? "active" : ""}
            onClick={() => toggleType(type)}
          >
            {type}
          </button>
        ))}
      </div>

      <FullGraphExplorer graph={graph} visibleTypes={visibleTypes} />
    </Card>
  );
}
