import type { CanonEntity, CanonRelationship, EntityNeighbors } from "../../api";
import type { ProductionFocus } from "../../studios/ProductionStudio/ProductionStudio";

/** v1.14.1 -- "Progressive Disclosure Context Panel". Pure,
 * side-effect-free helpers deriving the new Context Panel's section
 * view models from data this app already loads (`selectedEntity`,
 * `neighborData`, `productionFocus` -- all previously inlined as JSX
 * directly inside `StudioApplication.tsx`'s always-visible Inspector).
 * No new endpoint, no new Canon entity, no new relationship -- same
 * "no new endpoint, the graph already has it" discipline as every
 * other `*Profile.ts` module in this codebase.
 *
 * Per the spec's own "Shared Sections" requirement -- "Every Studio
 * uses the same section types. Only the data changes... No Studio
 * invents custom layouts" -- this module produces the same seven
 * section shapes (Status/Next Action/Dependencies/Related Assets/
 * Activity/Production/Metadata) regardless of which Studio is active;
 * "Dependencies"/"Activity"/"Production" are supplied by the existing
 * v1.14.0 `DependencyPanel`/`ActivityTimeline`/`ProductionSidebar`
 * components directly (they're already self-contained and already
 * scope themselves to the active Book/Scene), so this module only
 * covers the sections those three don't: Status, Next Action, Related
 * Assets, Metadata, and the Developer-Mode-only sections. */

export type ContextSectionId =
  | "status"
  | "nextAction"
  | "relatedAssets"
  | "metadata";

export interface ContextRow {
  id: string;
  label: string;
  value: string;
  tone?: "success" | "brand" | "warning" | "danger" | "neutral";
  onClick?: () => void;
}

export interface ContextAction {
  label: string;
  onClick: () => void;
}

export interface ContextSectionModel {
  id: ContextSectionId;
  title: string;
  /** Whether this section renders in Compact mode. Every section
   * still renders in Expanded mode regardless of this flag. */
  compactVisible: boolean;
  rows: ContextRow[];
  actions?: ContextAction[];
  emptyMessage?: string;
}

export type DeveloperSectionId =
  | "canonicalData"
  | "relationships"
  | "entityIds"
  | "sourcePath"
  | "diagnostics"
  | "rawJson";

export interface DeveloperSectionModel {
  id: DeveloperSectionId;
  title: string;
  rows?: ContextRow[];
  raw?: string;
  emptyMessage?: string;
}

function productionJobTone(status: string): ContextRow["tone"] {
  if (status === "succeeded") return "success";
  if (status === "failed") return "danger";
  if (status === "blocked" || status === "superseded") return "warning";
  if (status === "running" || status === "claimed") return "brand";
  return "neutral";
}

/** The spec's "Status" section: a Production's overall readiness when
 * Production Studio has a focused Production, otherwise the selected
 * entity's type -- exactly what the old always-visible Inspector's
 * title/badge already showed, just reshaped into a row list. */
export function buildStatusSection(
  selectedEntity: CanonEntity | null,
  productionFocus: ProductionFocus | null,
  isProductionFocused: boolean,
): ContextSectionModel {
  if (isProductionFocused && productionFocus) {
    return {
      id: "status",
      title: "Status",
      compactVisible: true,
      rows: [
        {
          id: "overall",
          label: "Overall",
          value: productionFocus.overallReady ? "Ready" : "In Progress",
          tone: productionFocus.overallReady ? "success" : "warning",
        },
        {
          id: "completion",
          label: "Completion",
          value: `${productionFocus.overallPercent}%`,
        },
        {
          id: "stage",
          label: "Current Stage",
          value: productionFocus.currentStage
            ? productionFocus.currentStage.charAt(0).toUpperCase() +
              productionFocus.currentStage.slice(1)
            : "--",
        },
      ],
    };
  }

  if (!selectedEntity) {
    return {
      id: "status",
      title: "Status",
      compactVisible: true,
      rows: [],
      emptyMessage: "Select an object to inspect it.",
    };
  }

  return {
    id: "status",
    title: "Status",
    compactVisible: true,
    rows: [
      { id: "type", label: "Type", value: selectedEntity.type, tone: "brand" },
      { id: "name", label: "Name", value: selectedEntity.name },
    ],
  };
}

/** The spec's "Next Action" section. Only meaningful when Production
 * Studio has a focused Production (that's the only place this app
 * already resolves a ranked recommended action) -- omitted entirely
 * otherwise rather than inventing a generic recommendation, matching
 * this project's "no info yet is a real state" convention. */
export function buildNextActionSection(
  productionFocus: ProductionFocus | null,
  isProductionFocused: boolean,
): ContextSectionModel | null {
  if (!isProductionFocused || !productionFocus) return null;

  return {
    id: "nextAction",
    title: "Next Action",
    compactVisible: true,
    rows: productionFocus.currentJob
      ? [
          {
            id: "current-job",
            label: productionFocus.currentJob.action_label,
            value: productionFocus.currentJob.status,
            tone: productionJobTone(productionFocus.currentJob.status),
          },
        ]
      : [],
    emptyMessage: "No jobs yet -- approve the recommended next step to queue one.",
  };
}

/** The spec's "Related Assets" section -- the selected entity's
 * directly connected Canon neighbors, clickable to jump straight to
 * them. This is the creator-facing counterpart to Developer Mode's
 * raw "Relationships" section below (edges + types), deliberately
 * simpler: just "what else is connected," not the edge metadata. */
export function buildRelatedAssetsSection(
  selectedEntity: CanonEntity | null,
  neighborData: EntityNeighbors | null,
  onSelectEntity: (id: string) => void,
): ContextSectionModel {
  if (!selectedEntity) {
    return {
      id: "relatedAssets",
      title: "Related Assets",
      compactVisible: false,
      rows: [],
      emptyMessage: "Select an object to see what it's connected to.",
    };
  }

  const neighbors = neighborData?.neighbors ?? [];

  return {
    id: "relatedAssets",
    title: "Related Assets",
    compactVisible: false,
    rows: neighbors.slice(0, 12).map((neighbor) => ({
      id: neighbor.id,
      label: neighbor.name,
      value: neighbor.type,
      tone: "neutral",
      onClick: () => onSelectEntity(neighbor.id),
    })),
    emptyMessage: "No connected assets yet.",
  };
}

/** The spec's "Metadata" section -- Source path + entity id, the
 * least-glamorous part of the old always-visible Inspector, now only
 * one click away instead of permanently on screen. */
export function buildMetadataSection(
  selectedEntity: CanonEntity | null,
  productionFocus: ProductionFocus | null,
  isProductionFocused: boolean,
): ContextSectionModel {
  if (isProductionFocused && productionFocus) {
    return {
      id: "metadata",
      title: "Metadata",
      compactVisible: false,
      rows: [
        { id: "production-id", label: "Production ID", value: productionFocus.productionId },
        { id: "book", label: "Book", value: productionFocus.bookTitle },
      ],
    };
  }

  if (!selectedEntity) {
    return {
      id: "metadata",
      title: "Metadata",
      compactVisible: false,
      rows: [],
      emptyMessage: "Select an object to see its metadata.",
    };
  }

  return {
    id: "metadata",
    title: "Metadata",
    compactVisible: false,
    rows: [
      { id: "id", label: "Entity ID", value: selectedEntity.id },
      { id: "type", label: "Type", value: selectedEntity.type },
      { id: "path", label: "Source", value: selectedEntity.path },
    ],
  };
}

function relationshipLabel(rel: CanonRelationship, focusId: string): string {
  const direction = rel.source === focusId ? "->" : "<-";
  const other = rel.source === focusId ? rel.target : rel.source;
  return `${rel.type} ${direction} ${other}`;
}

/** Developer Mode's six sections -- gated entirely on the global
 * Developer Mode preference (`ContextPanel.tsx`), never shown to
 * creators by default. Reuses exactly the raw data the old Inspector
 * always displayed (`selectedEntity.data`, `neighborData.relationships`)
 * -- nothing new is fetched, it's just no longer permanently visible.
 * "Diagnostics" is an honest gap: no per-entity diagnostics endpoint
 * exists yet, so it reports that rather than fabricating content. */
export function buildDeveloperSections(
  selectedEntity: CanonEntity | null,
  neighborData: EntityNeighbors | null,
): DeveloperSectionModel[] {
  if (!selectedEntity) {
    return [
      {
        id: "canonicalData",
        title: "Canonical Data",
        emptyMessage: "Select an object to inspect its Canon data.",
      },
    ];
  }

  const relationships = neighborData?.relationships ?? [];

  return [
    {
      id: "canonicalData",
      title: "Canonical Data",
      rows: Object.entries(selectedEntity.data).map(([key, value]) => ({
        id: key,
        label: key,
        value: typeof value === "string" ? value : JSON.stringify(value),
      })),
      emptyMessage: "No governed fields on this entity.",
    },
    {
      id: "relationships",
      title: "Relationships",
      rows: relationships.map((rel) => ({
        id: rel.id,
        label: relationshipLabel(rel, selectedEntity.id),
        value: rel.id,
      })),
      emptyMessage: "No relationships yet.",
    },
    {
      id: "entityIds",
      title: "Entity IDs",
      rows: [
        { id: "self", label: selectedEntity.name, value: selectedEntity.id },
        ...relationships.map((rel) => ({
          id: `${rel.id}-target`,
          label: rel.source === selectedEntity.id ? rel.target : rel.source,
          value: rel.source === selectedEntity.id ? rel.target : rel.source,
        })),
      ],
    },
    {
      id: "sourcePath",
      title: "Source Path",
      raw: selectedEntity.path,
    },
    {
      id: "diagnostics",
      title: "Diagnostics",
      emptyMessage: "No per-entity diagnostics endpoint exists yet -- see Universe Diagnostics for Canon-wide validator output.",
    },
    {
      id: "rawJson",
      title: "Raw JSON",
      raw: JSON.stringify(selectedEntity.data, null, 2),
    },
  ];
}
