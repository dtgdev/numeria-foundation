import { useEffect, useMemo, useState } from "react";
import type { CSSProperties } from "react";
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useEdgesState,
  useNodesState,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";

import "@xyflow/react/dist/style.css";
import "./RelationshipGraph.css";

import type {
  CanonEntity,
  CanonRelationship,
} from "../api";

import { getCharacterAccent } from "../theme/characterAccent";

interface RelationshipGraphProps {
  selectedEntity: CanonEntity;
  neighbors: CanonEntity[];
  relationships: CanonRelationship[];
  onSelectEntity: (entityId: string) => void;
}

interface CanonNodeData extends Record<string, unknown> {
  label: string;
  type: string;
  selected: boolean;
  accent: string;
}

function CanonNode({ data }: NodeProps<Node<CanonNodeData>>) {
  return (
    <div
      className={`graph-node ${
        data.selected ? "graph-node-selected" : ""
      }`}
      style={
        {
          borderLeftColor: data.accent,
          "--node-accent": data.accent,
        } as CSSProperties
      }
    >
      <Handle type="target" position={Position.Left} />

      <span>{data.type}</span>
      <strong>{data.label}</strong>

      <Handle type="source" position={Position.Right} />
    </div>
  );
}

const nodeTypes = {
  canon: CanonNode,
};

/* v0.53.0 -- "Relationship Galaxy redesign". Real production data
 * (Detective Derivative) has 72 relationships touching a single
 * character -- the previous implementation placed every neighbor on
 * one flat ring with zero collision handling, which was unreadable at
 * that count (confirmed directly against a live screenshot during the
 * v0.52.x bugfix round). This version groups relationships by `type`
 * into their own angular sector (so all Scenes cluster together, all
 * Artwork records cluster together, ...) and, since most of that
 * degree comes from a couple of very high-cardinality types
 * (FOCUSES_ON, FEATURES_CHARACTER), types over VISIBLE_BY_DEFAULT_MAX
 * start collapsed behind a legend chip instead of rendered -- the
 * default view stays readable, and every type remains one click away
 * via the legend row above the canvas.
 *
 * v0.55 -- "Relationship graph: Character color". This grouping/
 * collapse mechanism is unchanged (it's what actually solved the
 * 72-node overcrowding, independent of color) but every group used
 * to get its own color from an 8-entry per-*type* palette
 * (accentForType). That's gone: every node, edge, and legend chip
 * now shares one accent generated for the centered/selected
 * character (getCharacterAccent, theme/characterAccent.ts), so the
 * whole galaxy reads as "this character's graph" rather than a
 * type-coded legend.
 *
 * v0.57 -- investigated a report of the canvas rendering completely
 * empty despite the card header correctly showing a real relationship
 * count. Traced the data path end to end against the real backend
 * (GraphService.get_neighbors builds `relationships` and `neighbors`
 * from the exact same in-memory entity/relationship lists, so the
 * IDs can never mismatch) and re-verified every memoized value here
 * -- found no logic bug. Hardened the render path anyway against the
 * two most likely real-world causes of "container exists, canvas
 * empty": wrapped in <ReactFlowProvider> explicitly (previously
 * relying on ReactFlow's implicit self-wrapping) and gave
 * .relationship-graph an explicit `position: relative` + `min-height`
 * instead of depending solely on an inline height. Also added a real
 * empty state for the one case where "zero nodes" is legitimate data,
 * not a bug: a character with no resolvable neighbors at all. */

const VISIBLE_BY_DEFAULT_MAX = 6;

interface RelationshipEntry {
  relationship: CanonRelationship;
  neighbor: CanonEntity;
}

interface TypeGroup {
  type: string;
  accent: string;
  entries: RelationshipEntry[];
}

export default function RelationshipGraph({
  selectedEntity,
  neighbors,
  relationships,
  onSelectEntity,
}: RelationshipGraphProps) {
  const accent = useMemo(
    () => getCharacterAccent(selectedEntity.id),
    [selectedEntity.id],
  );

  const groups = useMemo<TypeGroup[]>(() => {
    const neighborsById = new Map(
      neighbors.map((neighbor) => [neighbor.id, neighbor]),
    );

    const byType = new Map<string, RelationshipEntry[]>();

    relationships.forEach((relationship) => {
      const neighborId =
        relationship.source === selectedEntity.id
          ? relationship.target
          : relationship.source;

      const neighbor = neighborsById.get(neighborId);
      if (!neighbor) {
        return;
      }

      const entries = byType.get(relationship.type) ?? [];
      entries.push({ relationship, neighbor });
      byType.set(relationship.type, entries);
    });

    return Array.from(byType.entries())
      .map(([type, entries]) => ({
        type,
        accent,
        entries,
      }))
      .sort((a, b) => b.entries.length - a.entries.length);
  }, [neighbors, relationships, selectedEntity.id, accent]);

  const [manualOverrides, setManualOverrides] = useState<
    Record<string, boolean>
  >({});

  useEffect(() => {
    setManualOverrides({});
  }, [selectedEntity.id]);

  const isTypeVisible = (type: string, count: number) =>
    type in manualOverrides
      ? manualOverrides[type]
      : count <= VISIBLE_BY_DEFAULT_MAX;

  const toggleType = (type: string, count: number) => {
    setManualOverrides((prev) => ({
      ...prev,
      [type]: !isTypeVisible(type, count),
    }));
  };

  const visibleGroups = useMemo(
    () =>
      groups.filter((group) =>
        isTypeVisible(group.type, group.entries.length),
      ),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [groups, manualOverrides],
  );

  const visibleNodeCount = useMemo(
    () =>
      visibleGroups.reduce((sum, group) => sum + group.entries.length, 0),
    [visibleGroups],
  );

  const initialNodes = useMemo<Node<CanonNodeData>[]>(() => {
    const centerX = 420;
    const centerY = 240;

    const centerNode: Node<CanonNodeData> = {
      id: selectedEntity.id,
      type: "canon",
      position: { x: centerX, y: centerY },
      data: {
        label: selectedEntity.name,
        type: selectedEntity.type,
        selected: true,
        accent,
      },
    };

    const totalWeight = visibleGroups.reduce(
      (sum, group) => sum + Math.sqrt(group.entries.length),
      0,
    );

    let angleCursor = -Math.PI / 2;
    const nodes: Node<CanonNodeData>[] = [];

    visibleGroups.forEach((group) => {
      const weight = Math.sqrt(group.entries.length) || 1;
      const sectorAngle =
        totalWeight > 0
          ? (weight / totalWeight) * Math.PI * 2
          : (Math.PI * 2) / Math.max(visibleGroups.length, 1);

      const n = group.entries.length;
      const radiusX = 260 + Math.min(n, 12) * 5;
      const radiusY = 150 + Math.min(n, 12) * 4;
      const margin = sectorAngle * 0.12;
      const usableAngle = Math.max(sectorAngle - margin * 2, 0.01);

      group.entries.forEach((entry, index) => {
        const fraction = n === 1 ? 0.5 : index / (n - 1);
        const angle =
          angleCursor + margin + fraction * usableAngle;

        nodes.push({
          id: entry.neighbor.id,
          type: "canon",
          position: {
            x: centerX + Math.cos(angle) * radiusX,
            y: centerY + Math.sin(angle) * radiusY,
          },
          data: {
            label: entry.neighbor.name,
            type: entry.neighbor.type,
            selected: false,
            accent: group.accent,
          },
        });
      });

      angleCursor += sectorAngle;
    });

    return [centerNode, ...nodes];
  }, [selectedEntity, visibleGroups, accent]);

  const initialEdges = useMemo<Edge[]>(() => {
    return visibleGroups.flatMap((group) =>
      group.entries.map(({ relationship }) => ({
        id: relationship.id,
        source: relationship.source,
        target: relationship.target,
        label: relationship.type.replaceAll("_", " "),
        markerEnd: { type: MarkerType.ArrowClosed, color: group.accent },
        animated: relationship.source === selectedEntity.id,
        style: {
          strokeWidth: 1.75,
          stroke: group.accent,
        },
        labelStyle: {
          fontSize: 10,
          fontWeight: 700,
        },
      })),
    );
  }, [visibleGroups, selectedEntity.id]);

  const [nodes, setNodes, onNodesChange] = useNodesState(initialNodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState(initialEdges);

  useEffect(() => {
    setNodes(initialNodes);
  }, [initialNodes, setNodes]);

  useEffect(() => {
    setEdges(initialEdges);
  }, [initialEdges, setEdges]);

  const canvasHeight = Math.min(
    680,
    Math.max(420, 420 + visibleNodeCount * 5),
  );

  if (visibleNodeCount === 0 && groups.length === 0) {
    return (
      <div className="relationship-galaxy">
        <p className="relationship-galaxy-empty">
          No relationships resolved from the Canon graph for this
          hero yet.
        </p>
      </div>
    );
  }

  return (
    <div className="relationship-galaxy">
      {groups.length > 0 && (
        <div
          className="relationship-galaxy-legend"
          aria-label="Filter relationships by type"
        >
          {groups.map((group) => {
            const visible = isTypeVisible(
              group.type,
              group.entries.length,
            );

            return (
              <button
                key={group.type}
                type="button"
                className={`relationship-galaxy-chip ${
                  visible ? "active" : ""
                }`}
                style={
                  visible
                    ? ({
                        "--chip-accent": group.accent,
                      } as CSSProperties)
                    : undefined
                }
                onClick={() =>
                  toggleType(group.type, group.entries.length)
                }
                title={
                  visible
                    ? `Hide ${group.type.replaceAll("_", " ")}`
                    : `Show ${group.type.replaceAll("_", " ")}`
                }
              >
                {group.type.replaceAll("_", " ")}
                <span>{group.entries.length}</span>
              </button>
            );
          })}
        </div>
      )}

      <div
        className="relationship-graph"
        style={{ height: canvasHeight }}
      >
        <ReactFlowProvider>
          <ReactFlow
            key={selectedEntity.id}
            nodes={nodes}
            edges={edges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            nodeTypes={nodeTypes}
            fitView
            fitViewOptions={{ padding: 0.3 }}
            minZoom={0.25}
            maxZoom={1.8}
            onNodeClick={(_, node) => {
              if (node.id !== selectedEntity.id) {
                onSelectEntity(node.id);
              }
            }}
          >
            <Background />
            <Controls />
          </ReactFlow>
        </ReactFlowProvider>
      </div>
    </div>
  );
}
