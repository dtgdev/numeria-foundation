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

import type { DependencyGraph as DependencyGraphData } from "../api/compiler";

interface DependencyGraphProps {
  graph: DependencyGraphData;
  onSelectEntity?: (entityId: string) => void;
}

type NodeRole = "root" | "ancestor" | "descendant";

interface DependencyNodeData extends Record<string, unknown> {
  label: string;
  type: string;
  role: NodeRole;
}

function DependencyNode({ data }: NodeProps<Node<DependencyNodeData>>) {
  return (
    <div className={`dependency-graph-node dependency-graph-node-${data.role}`}>
      <Handle type="target" position={Position.Left} />

      <span>{data.type}</span>
      <strong>{data.label}</strong>

      <Handle type="source" position={Position.Right} />
    </div>
  );
}

const nodeTypes = {
  dependency: DependencyNode,
};

/** Visualizes one entity's dependency subgraph -- ancestors
 * (everything transitively pointing at it) to the left, descendants
 * (everything it transitively points at) to the right, root in the
 * middle (v0.30.0 -- "Canon Authoring", "graph visualization of
 * dependencies"). Distinct from RelationshipGraph (1-hop neighbors,
 * used by Canon Explorer): this renders GET
 * /api/compiler/entity/{id}/dependencies's induced multi-hop
 * subgraph. */
export default function DependencyGraph({
  graph,
  onSelectEntity,
}: DependencyGraphProps) {
  const initialNodes = useMemo<Node<DependencyNodeData>[]>(() => {
    const rootId = graph.entity_id;

    // Ancestors: node ids reachable via an edge pointing *at* rootId
    // (directly or via another ancestor). Descendants: the mirror.
    // A node can appear in both incoming and outgoing chains for a
    // cyclic-looking (non-acyclic) relationship type; role picks
    // whichever direction it's reachable from first, purely for
    // left/right placement -- both sides still render every edge.
    const incoming = new Set<string>();
    const outgoing = new Set<string>();
    let frontier = new Set([rootId]);

    for (let depth = 0; depth < graph.nodes.length && frontier.size > 0; depth += 1) {
      const next = new Set<string>();

      for (const edge of graph.edges) {
        if (frontier.has(edge.target) && edge.source !== rootId && !incoming.has(edge.source)) {
          incoming.add(edge.source);
          next.add(edge.source);
        }
      }

      frontier = next;
    }

    frontier = new Set([rootId]);

    for (let depth = 0; depth < graph.nodes.length && frontier.size > 0; depth += 1) {
      const next = new Set<string>();

      for (const edge of graph.edges) {
        if (frontier.has(edge.source) && edge.target !== rootId && !outgoing.has(edge.target)) {
          outgoing.add(edge.target);
          next.add(edge.target);
        }
      }

      frontier = next;
    }

    const ancestorEntities = graph.nodes.filter(
      (entity) => entity.id !== rootId && incoming.has(entity.id),
    );
    const descendantEntities = graph.nodes.filter(
      (entity) =>
        entity.id !== rootId &&
        outgoing.has(entity.id) &&
        !incoming.has(entity.id),
    );

    const columnGapY = 90;
    const columnX = { ancestor: 60, root: 420, descendant: 780 };

    const rootEntity = graph.nodes.find((entity) => entity.id === rootId);

    const rootNode: Node<DependencyNodeData> | null = rootEntity
      ? {
          id: rootEntity.id,
          type: "dependency",
          position: {
            x: columnX.root,
            y:
              (Math.max(ancestorEntities.length, descendantEntities.length) *
                columnGapY) /
              2,
          },
          data: {
            label: rootEntity.name,
            type: rootEntity.type,
            role: "root",
          },
        }
      : null;

    const ancestorNodes = ancestorEntities.map((entity, index) => ({
      id: entity.id,
      type: "dependency",
      position: { x: columnX.ancestor, y: index * columnGapY },
      data: {
        label: entity.name,
        type: entity.type,
        role: "ancestor" as const,
      },
    }));

    const descendantNodes = descendantEntities.map((entity, index) => ({
      id: entity.id,
      type: "dependency",
      position: { x: columnX.descendant, y: index * columnGapY },
      data: {
        label: entity.name,
        type: entity.type,
        role: "descendant" as const,
      },
    }));

    return [
      ...(rootNode ? [rootNode] : []),
      ...ancestorNodes,
      ...descendantNodes,
    ];
  }, [graph]);

  const initialEdges = useMemo<Edge[]>(
    () =>
      graph.edges.map((edge) => ({
        id: edge.id,
        source: edge.source,
        target: edge.target,
        label: edge.type.replaceAll("_", " "),
        markerEnd: { type: MarkerType.ArrowClosed },
        style: { strokeWidth: 2 },
        labelStyle: { fontSize: 10, fontWeight: 700 },
      })),
    [graph],
  );

  const [nodes, setNodes, onNodesChange] = useNodesState(initialNodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState(initialEdges);

  useEffect(() => setNodes(initialNodes), [initialNodes, setNodes]);
  useEffect(() => setEdges(initialEdges), [initialEdges, setEdges]);

  return (
    <div className="dependency-graph">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        nodeTypes={nodeTypes}
        fitView
        minZoom={0.25}
        maxZoom={1.8}
        onNodeClick={(_, node) => onSelectEntity?.(node.id)}
      >
        <Background />
        <Controls />
      </ReactFlow>
    </div>
  );
}
