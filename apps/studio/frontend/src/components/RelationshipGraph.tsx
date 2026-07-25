import { useEffect, useMemo, useState } from "react";
import type { CSSProperties, KeyboardEvent } from "react";

import "./RelationshipGraph.css";

import type {
  CanonEntity,
  CanonRelationship,
} from "../api";

import { getEntityAccent } from "../theme/characterAccent";

interface RelationshipGraphProps {
  selectedEntity: CanonEntity;
  neighbors: CanonEntity[];
  relationships: CanonRelationship[];
  onSelectEntity: (entityId: string) => void;
}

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
 * v0.55 -- "Relationship graph: Character color". Every node/edge/
 * chip now shares one accent generated for the centered/selected
 * character (getCharacterAccent), so the whole galaxy reads as "this
 * character's graph" rather than a type-coded legend.
 *
 * v0.57 -- investigated a report of the canvas rendering empty.
 * Traced the data path end to end against the real backend and found
 * no logic bug; hardened the React-Flow render path defensively.
 *
 * v0.58 -- "The graph itself should look cinematic... soft glowing
 * connections... Numeria's signature feature." Replaced @xyflow/react
 * entirely with a hand-built SVG constellation: the angular-sector
 * layout math and the collapse-over-6 legend are UNCHANGED (that's
 * what actually solved the 72-node overcrowding, and it's a layout
 * concern, not a rendering-library concern) -- only how each node/
 * edge is drawn changed, from draggable boxed React Flow nodes to
 * glowing circles and soft radiating lines on a dark starfield panel,
 * auto-fit to a computed viewBox instead of pan/zoom controls. This
 * is also the one deliberate exception to this app's otherwise very
 * subtle 180-220ms motion language: the slow glow-pulse here is
 * intentionally more expressive, because this screen is meant to be
 * looked at, not just used. */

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

interface GalaxyNode {
  id: string;
  name: string;
  type: string;
  x: number;
  y: number;
  isCenter: boolean;
}

interface GalaxyEdge {
  id: string;
  x2: number;
  y2: number;
}

/** A small, deterministic (not truly random) scatter of background
 * "stars" -- purely decorative, sized to whatever the current
 * viewBox happens to be so it never looks sparse on a wide layout or
 * crowded on a tight one. */
function buildStars(
  minX: number,
  minY: number,
  width: number,
  height: number,
  count: number,
) {
  const stars: { x: number; y: number; r: number; opacity: number }[] = [];

  for (let i = 0; i < count; i += 1) {
    const a = i * 12.9898;
    const b = i * 78.233;
    const fracA = Math.abs(Math.sin(a) * 43758.5453) % 1;
    const fracB = Math.abs(Math.sin(b) * 12543.6521) % 1;

    stars.push({
      x: minX + fracA * width,
      y: minY + fracB * height,
      r: 0.6 + ((i * 7) % 5) * 0.25,
      opacity: 0.15 + ((i * 3) % 6) * 0.07,
    });
  }

  return stars;
}

export default function RelationshipGraph({
  selectedEntity,
  neighbors,
  relationships,
  onSelectEntity,
}: RelationshipGraphProps) {
  const accent = useMemo(
    () => getEntityAccent(selectedEntity),
    [selectedEntity],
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

  const layout = useMemo(() => {
    const nodes: GalaxyNode[] = [
      {
        id: selectedEntity.id,
        name: selectedEntity.name,
        type: selectedEntity.type,
        x: 0,
        y: 0,
        isCenter: true,
      },
    ];

    const edges: GalaxyEdge[] = [];

    const totalWeight = visibleGroups.reduce(
      (sum, group) => sum + Math.sqrt(group.entries.length),
      0,
    );

    let angleCursor = -Math.PI / 2;

    visibleGroups.forEach((group) => {
      const weight = Math.sqrt(group.entries.length) || 1;
      const sectorAngle =
        totalWeight > 0
          ? (weight / totalWeight) * Math.PI * 2
          : (Math.PI * 2) / Math.max(visibleGroups.length, 1);

      const n = group.entries.length;
      const radius = 130 + Math.min(n, 14) * 9;
      const margin = sectorAngle * 0.12;
      const usableAngle = Math.max(sectorAngle - margin * 2, 0.01);

      group.entries.forEach((entry, index) => {
        const fraction = n === 1 ? 0.5 : index / (n - 1);
        const angle = angleCursor + margin + fraction * usableAngle;

        const x = Math.cos(angle) * radius;
        const y = Math.sin(angle) * radius;

        nodes.push({
          id: entry.neighbor.id,
          name: entry.neighbor.name,
          type: entry.neighbor.type,
          x,
          y,
          isCenter: false,
        });

        edges.push({
          id: entry.relationship.id,
          x2: x,
          y2: y,
        });
      });

      angleCursor += sectorAngle;
    });

    return { nodes, edges };
  }, [selectedEntity, visibleGroups]);

  const bounds = useMemo(() => {
    const pad = 90;
    const xs = layout.nodes.map((node) => node.x);
    const ys = layout.nodes.map((node) => node.y);

    const minX = Math.min(...xs) - pad;
    const maxX = Math.max(...xs) + pad;
    const minY = Math.min(...ys) - pad;
    const maxY = Math.max(...ys) + pad;

    return {
      minX,
      minY,
      width: Math.max(maxX - minX, 360),
      height: Math.max(maxY - minY, 360),
    };
  }, [layout]);

  const stars = useMemo(
    () =>
      buildStars(
        bounds.minX,
        bounds.minY,
        bounds.width,
        bounds.height,
        60,
      ),
    [bounds],
  );

  const canvasHeight = Math.min(
    680,
    Math.max(420, 420 + visibleNodeCount * 5),
  );

  function handleNodeActivate(node: GalaxyNode) {
    if (!node.isCenter) {
      onSelectEntity(node.id);
    }
  }

  function handleNodeKeyDown(
    event: KeyboardEvent<SVGGElement>,
    node: GalaxyNode,
  ) {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      handleNodeActivate(node);
    }
  }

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
        style={
          {
            height: canvasHeight,
            "--character-accent": accent,
          } as CSSProperties
        }
      >
        <svg
          className="relationship-galaxy-canvas"
          viewBox={`${bounds.minX} ${bounds.minY} ${bounds.width} ${bounds.height}`}
          preserveAspectRatio="xMidYMid meet"
          role="img"
          aria-label={`${selectedEntity.name}'s relationship galaxy`}
        >
          <defs>
            <filter
              id="galaxy-glow"
              x="-60%"
              y="-60%"
              width="220%"
              height="220%"
            >
              <feGaussianBlur stdDeviation="4" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          {stars.map((star, index) => (
            <circle
              key={index}
              className="relationship-galaxy-star"
              cx={star.x}
              cy={star.y}
              r={star.r}
              opacity={star.opacity}
            />
          ))}

          <g className="relationship-galaxy-edges" filter="url(#galaxy-glow)">
            {layout.edges.map((edge) => (
              <line
                key={edge.id}
                className="relationship-galaxy-edge"
                x1={0}
                y1={0}
                x2={edge.x2}
                y2={edge.y2}
              />
            ))}
          </g>

          {layout.nodes.map((node, index) => (
            <g
              key={node.id}
              className={`relationship-galaxy-node ${
                node.isCenter ? "center" : ""
              }`}
              transform={`translate(${node.x}, ${node.y})`}
              style={
                {
                  "--node-enter-delay": `${Math.min(index, 12) * 35}ms`,
                } as CSSProperties
              }
              role={node.isCenter ? undefined : "button"}
              tabIndex={node.isCenter ? undefined : 0}
              aria-label={
                node.isCenter ? undefined : `Open ${node.name}`
              }
              onClick={() => handleNodeActivate(node)}
              onKeyDown={(event) => handleNodeKeyDown(event, node)}
            >
              <circle
                className="relationship-galaxy-node-halo"
                r={node.isCenter ? 22 : 12}
                filter="url(#galaxy-glow)"
              />

              <circle
                className="relationship-galaxy-node-core"
                r={node.isCenter ? 10 : 5}
              />

              <text
                className="relationship-galaxy-node-type"
                y={node.isCenter ? 34 : 20}
                textAnchor="middle"
              >
                {node.type}
              </text>

              <text
                className="relationship-galaxy-node-label"
                y={node.isCenter ? 50 : 34}
                textAnchor="middle"
              >
                {node.name}
              </text>
            </g>
          ))}
        </svg>
      </div>
    </div>
  );
}
