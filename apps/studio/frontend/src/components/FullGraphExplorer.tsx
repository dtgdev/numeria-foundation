import { useEffect, useMemo } from "react";
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  useEdgesState,
  useNodesState,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";

import "@xyflow/react/dist/style.css";

import type { FullGraphResponse } from "../api/build";

interface FullGraphExplorerProps {
  graph: FullGraphResponse;
  visibleTypes: Set<string>;
  onSelectEntity?: (entityId: string) => void;
}

interface GraphNodeData extends Record<string, unknown> {
  label: string;
  type: string;
}

function GraphNode({ data }: NodeProps<Node<GraphNodeData>>) {
  return (
    <div className="full-graph-node">
      <Handle type="target" position={Position.Left} />

      <span>{data.type}</span>
      <strong>{data.label}</strong>

      <Handle type="source" position={Position.Right} />
    </div>
  );
}

const nodeTypes = { graphNode: GraphNode };

const COLUMN_WIDTH = 240;
const ROW_HEIGHT = 84;

/** The whole Canon graph, not one entity's neighborhood (v0.32.0 --
 * "Visual Build Explorer": "explore generated knowledge graphs").
 * Nodes are grouped into one column per entity type -- a simple,
 * deterministic layout (no force simulation dependency) that scales
 * fine for a Canon of dozens to low hundreds of entities. Distinct
 * from `DependencyGraph`, which is scoped to one entity's
 * ancestors/descendants. */
export default function FullGraphExplorer({
  graph,
  visibleTypes,
  onSelectEntity,
}: FullGraphExplorerProps) {
  const visibleNodeEntities = useMemo(
    () => graph.nodes.filter((entity) => visibleTypes.has(entity.type)),
    [graph.nodes, visibleTypes],
  );

  const initialNodes = useMemo<Node<GraphNodeData>[]>(() => {
    const types = Array.from(
      new Set(visibleNodeEntities.map((entity) => entity.type)),
    ).sort();

    const columnIndexByType = new Map(
      types.map((type, index) => [type, index]),
    );

    const countByType = new Map<string, number>();

    return visibleNodeEntities
      .slice()
      .sort((a, b) => a.type.localeCompare(b.type) || a.id.localeCompare(b.id))
      .map((entity) => {
        const row = countByType.get(entity.type) ?? 0;
        countByType.set(entity.type, row + 1);

        return {
          id: entity.id,
          type: "graphNode",
          position: {
            x: (columnIndexByType.get(entity.type) ?? 0) * COLUMN_WIDTH,
            y: row * ROW_HEIGHT,
          },
          data: { label: entity.name, type: entity.type },
        };
      });
  }, [visibleNodeEntities]);

  const initialEdges = useMemo<Edge[]>(() => {
    const visibleIds = new Set(visibleNodeEntities.map((entity) => entity.id));

    return graph.edges
      .filter(
        (edge) => visibleIds.has(edge.source) && visibleIds.has(edge.target),
      )
      .map((edge) => ({
        id: edge.id,
        source: edge.source,
        target: edge.target,
        label: edge.type.replaceAll("_", " "),
        markerEnd: { type: MarkerType.ArrowClosed },
        style: { strokeWidth: 1.5 },
        labelStyle: { fontSize: 9, fontWeight: 700 },
      }));
  }, [graph.edges, visibleNodeEntities]);

  const [nodes, setNodes, onNodesChange] = useNodesState(initialNodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState(initialEdges);

  useEffect(() => setNodes(initialNodes), [initialNodes, setNodes]);
  useEffect(() => setEdges(initialEdges), [initialEdges, setEdges]);

  return (
    <div className="full-graph-explorer">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        nodeTypes={nodeTypes}
        fitView
        minZoom={0.1}
        maxZoom={1.8}
        onNodeClick={(_, node) => onSelectEntity?.(node.id)}
      >
        <Background />
        <Controls />
      </ReactFlow>
    </div>
  );
}
