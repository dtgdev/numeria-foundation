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

import type { ReelScene } from "./storyReelProfile";

interface GraphModeProps {
  scenes: ReelScene[];
  selectedPageId: string;
  onSelect: (pageId: string) => void;
}

interface SceneNodeData extends Record<string, unknown> {
  label: string;
  pageNumber: number;
  ready: boolean;
  issueCount: number;
  selected: boolean;
}

function SceneNode({ data }: NodeProps<Node<SceneNodeData>>) {
  return (
    <div
      className={
        "story-reel-graph-node" +
        (data.ready
          ? " story-reel-graph-node-ready"
          : " story-reel-graph-node-issues") +
        (data.selected ? " story-reel-graph-node-selected" : "")
      }
    >
      <Handle type="target" position={Position.Left} />

      <span>Scene {data.pageNumber}</span>
      <strong>{data.label}</strong>
      <em>
        {data.ready
          ? "Ready to compile"
          : `${data.issueCount} unresolved ${data.issueCount === 1 ? "dependency" : "dependencies"}`}
      </em>

      <Handle type="source" position={Position.Right} />
    </div>
  );
}

const nodeTypes = { scene: SceneNode };

/** Renders the book's scenes as a left-to-right dependency chain
 * (v0.72.0 -- "Story Visualization"), reusing the same `@xyflow/react`
 * machinery `DependencyGraph.tsx` (v0.30.0) already brought into this
 * project rather than a second graph library. Each node's color and
 * caption come straight from `BookPageView.ready`/`.dependencies.issues`
 * -- the exact dependency-completeness computation Book Studio
 * (v0.71.0) already does, not a new graph-mode-only status check --
 * satisfying "dependency status in Graph mode" without inventing a
 * second notion of "ready." Clicking a node drives the same
 * `selectedPageId` Timeline and Play mode share. */
export default function GraphMode({
  scenes,
  selectedPageId,
  onSelect,
}: GraphModeProps) {
  const initialNodes = useMemo<Node<SceneNodeData>[]>(
    () =>
      scenes.map((item, index) => ({
        id: item.page.id,
        type: "scene",
        position: { x: index * 230, y: 0 },
        data: {
          label: item.page.title,
          pageNumber: item.page.pageNumber,
          ready: item.page.ready,
          issueCount: item.page.dependencies.issues.length,
          selected: item.page.id === selectedPageId,
        },
      })),
    [scenes, selectedPageId],
  );

  const initialEdges = useMemo<Edge[]>(
    () =>
      scenes.slice(1).map((item, index) => ({
        id: `${scenes[index].page.id}-${item.page.id}`,
        source: scenes[index].page.id,
        target: item.page.id,
        markerEnd: { type: MarkerType.ArrowClosed },
        style: { strokeWidth: 2 },
      })),
    [scenes],
  );

  const [nodes, setNodes, onNodesChange] = useNodesState(initialNodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState(initialEdges);

  useEffect(() => setNodes(initialNodes), [initialNodes, setNodes]);
  useEffect(() => setEdges(initialEdges), [initialEdges, setEdges]);

  return (
    <div className="story-reel-graph">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        nodeTypes={nodeTypes}
        fitView
        minZoom={0.4}
        maxZoom={1.6}
        onNodeClick={(_, node) => onSelect(node.id)}
      >
        <Background />
        <Controls />
      </ReactFlow>
    </div>
  );
}
