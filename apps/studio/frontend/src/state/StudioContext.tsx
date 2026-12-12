import {
  createContext,
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";

import type {
  PropsWithChildren,
} from "react";

import {
  getEntities,
  getEntityNeighbors,
  getSummary,
} from "../api";

import { resolveRoute } from "../app/router";
import { recordCanonDiagnostic } from "../diagnostics/canonDiagnostics";

import type {
  CanonEntity,
  CanonSummary,
  EntityNeighbors,
} from "../api";

import type {
  StudioSection,
} from "../components/layout";

/** v0.93.0 -- "Workspace Studio Polish". `entityIds` is the exact
 * set a clicked chip resolved to server-side (`ProjectDetail.
 * entity_ids_by_type`/`referenced_ids_by_type`) -- membership, not a
 * client-side re-derivation of Project visibility rules. */
export interface ProjectFilter {
  projectId: string;
  projectName: string;
  entityType: string;
  entityIds: Set<string>;
}

interface StudioContextValue {
  activeSection: StudioSection;
  setActiveSection: (
    section: StudioSection,
  ) => void;

  summary: CanonSummary | null;
  entities: CanonEntity[];

  selectedId: string | null;
  /** The single entity declaring `selectedId`. `null` when nothing is
   * selected, the id is missing, or the id is ambiguous (Canon-Safe
   * Story Workspace, D2: a duplicate ID never resolves to whichever
   * record happens to be found first). */
  selectedEntity: CanonEntity | null;
  /** Set when `selectedId` is declared by more than one record --
   * every declaring path, for the app-wide integrity notice. */
  ambiguousSelection: { id: string; paths: string[] } | null;
  selectEntity: (
    entityId: string | null,
  ) => void;

  selectedType: string;
  setSelectedType: (
    entityType: string,
  ) => void;

  query: string;
  setQuery: (
    query: string,
  ) => void;

  entityTypes: string[];
  filteredEntities: CanonEntity[];

  // v0.93.0 -- "Workspace Studio Polish". A Project's clickable Canon
  // Summary/Referenced Canon chips (`ProjectOverview.tsx`) set this,
  // then navigate -- an opt-in content scope every content Studio
  // (Artwork/Book/Reel/Animation, plus `filteredEntities` above,
  // which `CanonStudio` already renders) can respect without any of
  // them needing to know Projects exist. Deliberately *not* applied
  // to the raw `entities` field itself: `workspaces`/`projects`/
  // `selectedEntity` lookups below all need the full, unscoped graph
  // regardless of whether a content filter happens to be active.
  projectFilter: ProjectFilter | null;
  setProjectFilter: (filter: ProjectFilter | null) => void;
  scopedEntities: CanonEntity[];

  characters: CanonEntity[];
  worlds: CanonEntity[];
  regions: CanonEntity[];

  // v0.79.0 -- "Workspace & Project Studio". `workspaces`/`projects`
  // are derived from `entities` exactly like `characters`/`worlds`/
  // `regions` above -- no separate fetch, the full Canon graph
  // already has them. `activeWorkspaceId`/`activeProjectId` are the
  // Studio-wide "current context" the brief asked for: persisted to
  // localStorage (refresh-safe) and, for the Workspace section only,
  // mirrored into `location.hash` so a Project can be deep-linked
  // (`#workspace/NUM-PROJ-000001`). Every other section ignores both
  // entirely -- opt-in, per the brief's "avoids another large
  // migration" note.
  workspaces: CanonEntity[];
  projects: CanonEntity[];

  activeWorkspaceId: string | null;
  setActiveWorkspaceId: (workspaceId: string | null) => void;

  activeProjectId: string | null;
  setActiveProjectId: (projectId: string | null) => void;

  // v0.99.0 -- "Production Workspace". Mirrors `activeWorkspaceId`/
  // `activeProjectId` exactly: localStorage-persisted UI state, not
  // Canon persistence, so (a) the Production Studio's own selection
  // survives a page refresh, and (b) other Studios (Asset Management
  // Studio, so far) can read "which Production is the user currently
  // working in" to pre-filter themselves without Production Studio
  // having to pass anything through `StudioRouter`'s props. No hash
  // routing (unlike `activeProjectId`) -- Production doesn't have a
  // dedicated deep-linkable URL shape yet.
  activeProductionId: string | null;
  setActiveProductionId: (productionId: string | null) => void;

  // v1.13.0 -- "Project Navigator & Workflow Continuity". Same
  // localStorage-persisted "current context" shape as
  // `activeProjectId`/`activeProductionId` above -- this is the
  // Navigator's "where did the creator leave off" memory (spec:
  // "Returning tomorrow, Automatically restores"). No hash routing
  // (unlike `activeProjectId`) -- Book/Scene don't have dedicated
  // deep-linkable URL shapes yet.
  activeBookId: string | null;
  setActiveBookId: (bookId: string | null) => void;

  activeSceneId: string | null;
  setActiveSceneId: (sceneId: string | null) => void;

  neighborData: EntityNeighbors | null;
  neighborsLoading: boolean;
  neighborsError: string;

  // v7.12.0 -- "Gallery Navigation". A one-shot instruction the Front
  // Door's plural-entity navigation ("Show me all characters") sets
  // immediately before navigating, so the destination Studio can open
  // directly in its real browsable-collection view (Character
  // Studio's "Hall of Heroes" Library grid) instead of whatever view
  // it would otherwise default to (Universe View). Deliberately not a
  // persisted preference like `activeBookId` above -- it matters only
  // for the one navigation that requested it, and the destination
  // Studio consumes (resets) it the moment it acts on it, via
  // `consumeGalleryEntry()`.
  galleryEntryRequested: boolean;
  requestGalleryEntry: () => void;
  consumeGalleryEntry: () => void;

  loading: boolean;
  error: string;

  loadStudio: () => Promise<void>;
  refreshStudio: (
    preferredEntityId?: string,
  ) => Promise<void>;
  refreshNeighbors: (
    entityId?: string,
  ) => Promise<void>;
}

const StudioContext =
  createContext<StudioContextValue | null>(
    null,
  );

export function StudioProvider({
  children,
}: PropsWithChildren) {
  // v2.6.1 -- "Cosmos as the Default Numeria Entry Point". Lazily
  // seeded from the current URL (once, on mount) so a direct deep
  // link like `/characters` lands on Character Studio immediately --
  // no one-frame flash of the old "canon" default before AppRouter's
  // own URL -> activeSection sync effect can correct it. Falls back
  // to the original "canon" default for `/`, `/universe`, and any
  // unrecognized path, since those render the standalone Cosmos route
  // instead of a Studio section anyway (see app/router.ts).
  const [
    activeSection,
    setActiveSection,
  ] = useState<StudioSection>(() => {
    if (typeof window === "undefined") {
      return "canon";
    }
    const route = resolveRoute(window.location.pathname);
    return route.view === "studio" ? route.section : "canon";
  });

  const [summary, setSummary] =
    useState<CanonSummary | null>(null);

  const [entities, setEntities] =
    useState<CanonEntity[]>([]);

  const [selectedId, setSelectedId] =
    useState<string | null>(null);

  const [selectedType, setSelectedType] =
    useState("All");

  const [query, setQuery] = useState("");

  // v0.93.0 -- "Workspace Studio Polish". Declared here (ahead of
  // `filteredEntities` below, which reads it) rather than down by
  // `scopedEntities` -- both derive from it, and `filteredEntities`
  // is defined first in this file.
  const [projectFilter, setProjectFilter] =
    useState<ProjectFilter | null>(null);

  const [neighborData, setNeighborData] =
    useState<EntityNeighbors | null>(null);

  const [
    neighborsLoading,
    setNeighborsLoading,
  ] = useState(false);

  const [
    neighborsError,
    setNeighborsError,
  ] = useState("");

  // v7.12.0 -- "Gallery Navigation". See the interface docstring
  // above -- a one-shot flag, not persisted.
  const [
    galleryEntryRequested,
    setGalleryEntryRequestedState,
  ] = useState(false);

  const requestGalleryEntry = useCallback(() => {
    setGalleryEntryRequestedState(true);
  }, []);

  const consumeGalleryEntry = useCallback(() => {
    setGalleryEntryRequestedState(false);
  }, []);

  const [loading, setLoading] =
    useState(true);

  const [error, setError] =
    useState("");

  // Canon-Safe Story Workspace (D2, spec §2.1/§2.3): resolve the
  // selection only when exactly one record declares the id. A
  // duplicated id is surfaced as `ambiguousSelection` for every
  // Studio, never resolved to its first record.
  const selectedMatches = useMemo(
    () =>
      selectedId
        ? entities.filter(
            (entity) =>
              entity.id === selectedId,
          )
        : [],
    [
      entities,
      selectedId,
    ],
  );

  const selectedEntity =
    selectedMatches.length === 1
      ? selectedMatches[0]
      : null;

  const ambiguousSelection = useMemo(
    () =>
      selectedId && selectedMatches.length > 1
        ? {
            id: selectedId,
            paths: selectedMatches
              .map((entity) => entity.path)
              .sort(),
          }
        : null,
    [selectedId, selectedMatches],
  );

  useEffect(() => {
    if (ambiguousSelection) {
      recordCanonDiagnostic(
        "ambiguous_id",
        [ambiguousSelection.id],
        "selection_not_resolved",
      );
    }
  }, [ambiguousSelection]);

  const entityTypes = useMemo(
    () => [
      "All",
      ...Array.from(
        new Set(
          entities.map(
            (entity) => entity.type,
          ),
        ),
      ).sort(),
    ],
    [entities],
  );

  const filteredEntities = useMemo(
    () => {
      const normalizedQuery =
        query.trim().toLowerCase();

      return entities.filter(
        (entity) => {
          const matchesType =
            selectedType === "All" ||
            entity.type ===
              selectedType;

          const matchesQuery =
            normalizedQuery.length === 0 ||
            entity.name
              .toLowerCase()
              .includes(
                normalizedQuery,
              ) ||
            entity.id
              .toLowerCase()
              .includes(
                normalizedQuery,
              );

          // v0.93.0 -- a Project-scoped chip click narrows Canon
          // Studio's own list too, not just the specialized Studios
          // below -- same `scopedEntities` membership test, applied
          // here so `CanonStudio.tsx` needs zero changes to inherit
          // it.
          const matchesProjectFilter =
            !projectFilter ||
            projectFilter.entityIds.has(entity.id);

          return (
            matchesType &&
            matchesQuery &&
            matchesProjectFilter
          );
        },
      );
    },
    [
      entities,
      query,
      selectedType,
      projectFilter,
    ],
  );

  const characters = useMemo(
    () =>
      entities.filter(
        (entity) =>
          entity.type === "Character",
      ),
    [entities],
  );

  const worlds = useMemo(
    () =>
      entities.filter(
        (entity) =>
          entity.type === "World",
      ),
    [entities],
  );

  const regions = useMemo(
    () =>
      entities.filter(
        (entity) =>
          entity.type === "Region",
      ),
    [entities],
  );

  const scopedEntities = useMemo(
    () =>
      projectFilter
        ? entities.filter((entity) =>
            projectFilter.entityIds.has(entity.id),
          )
        : entities,
    [entities, projectFilter],
  );

  // -- v0.79.0: Workspace & Project Studio ---------------------------

  const workspaces = useMemo(
    () =>
      entities.filter(
        (entity) =>
          entity.type === "Workspace",
      ),
    [entities],
  );

  const projects = useMemo(
    () =>
      entities.filter(
        (entity) =>
          entity.type === "Project",
      ),
    [entities],
  );

  const WORKSPACE_HASH_PATTERN = /^#workspace\/(.+)$/;
  const ACTIVE_WORKSPACE_STORAGE_KEY =
    "numeria-studio.activeWorkspaceId";
  const ACTIVE_PROJECT_STORAGE_KEY =
    "numeria-studio.activeProjectId";
  const ACTIVE_PRODUCTION_STORAGE_KEY =
    "numeria-studio.activeProductionId";
  const ACTIVE_BOOK_STORAGE_KEY =
    "numeria-studio.activeBookId";
  const ACTIVE_SCENE_STORAGE_KEY =
    "numeria-studio.activeSceneId";

  const [
    activeWorkspaceId,
    setActiveWorkspaceIdState,
  ] = useState<string | null>(() => {
    try {
      return (
        window.localStorage.getItem(
          ACTIVE_WORKSPACE_STORAGE_KEY,
        ) || null
      );
    } catch {
      return null;
    }
  });

  const [
    activeProjectId,
    setActiveProjectIdState,
  ] = useState<string | null>(() => {
    const hashMatch = window.location.hash.match(
      WORKSPACE_HASH_PATTERN,
    );

    if (hashMatch) {
      return hashMatch[1];
    }

    try {
      return (
        window.localStorage.getItem(
          ACTIVE_PROJECT_STORAGE_KEY,
        ) || null
      );
    } catch {
      return null;
    }
  });

  // v0.99.0 -- "Production Workspace".
  const [
    activeProductionId,
    setActiveProductionIdState,
  ] = useState<string | null>(() => {
    try {
      return (
        window.localStorage.getItem(
          ACTIVE_PRODUCTION_STORAGE_KEY,
        ) || null
      );
    } catch {
      return null;
    }
  });

  // v1.13.0 -- "Project Navigator & Workflow Continuity".
  const [
    activeBookId,
    setActiveBookIdState,
  ] = useState<string | null>(() => {
    try {
      return (
        window.localStorage.getItem(ACTIVE_BOOK_STORAGE_KEY) || null
      );
    } catch {
      return null;
    }
  });

  const [
    activeSceneId,
    setActiveSceneIdState,
  ] = useState<string | null>(() => {
    try {
      return (
        window.localStorage.getItem(ACTIVE_SCENE_STORAGE_KEY) || null
      );
    } catch {
      return null;
    }
  });

  // A direct `#workspace/<id>` URL should also land on the Workspace
  // section, not whatever `activeSection` would otherwise default to.
  useEffect(() => {
    if (
      WORKSPACE_HASH_PATTERN.test(
        window.location.hash,
      )
    ) {
      setActiveSection("workspace");
    }
    // Only ever runs once, on mount -- this is reading the URL Studio
    // was *opened* with, not reacting to later navigation.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const setActiveWorkspaceId = useCallback(
    (workspaceId: string | null) => {
      setActiveWorkspaceIdState(workspaceId);

      try {
        if (workspaceId) {
          window.localStorage.setItem(
            ACTIVE_WORKSPACE_STORAGE_KEY,
            workspaceId,
          );
        } else {
          window.localStorage.removeItem(
            ACTIVE_WORKSPACE_STORAGE_KEY,
          );
        }
      } catch {
        // localStorage can throw in private-browsing/quota-exceeded
        // situations -- losing persistence there is fine, the
        // in-memory selection still works for this session.
      }
    },
    [],
  );

  const setActiveProjectId = useCallback(
    (projectId: string | null) => {
      setActiveProjectIdState(projectId);

      try {
        if (projectId) {
          window.localStorage.setItem(
            ACTIVE_PROJECT_STORAGE_KEY,
            projectId,
          );
        } else {
          window.localStorage.removeItem(
            ACTIVE_PROJECT_STORAGE_KEY,
          );
        }
      } catch {
        // See setActiveWorkspaceId's comment above.
      }

      if (
        activeSection === "workspace"
      ) {
        const nextHash = projectId
          ? `#workspace/${projectId}`
          : "#workspace";

        window.history.replaceState(
          null,
          "",
          nextHash,
        );
      }
    },
    [activeSection],
  );

  // v0.99.0 -- "Production Workspace". Same shape as
  // `setActiveWorkspaceId` -- no hash mirroring.
  const setActiveProductionId = useCallback(
    (productionId: string | null) => {
      setActiveProductionIdState(productionId);

      try {
        if (productionId) {
          window.localStorage.setItem(
            ACTIVE_PRODUCTION_STORAGE_KEY,
            productionId,
          );
        } else {
          window.localStorage.removeItem(
            ACTIVE_PRODUCTION_STORAGE_KEY,
          );
        }
      } catch {
        // See setActiveWorkspaceId's comment above.
      }
    },
    [],
  );

  // v1.13.0 -- "Project Navigator & Workflow Continuity". Same
  // persistence shape as `setActiveProductionId` above.
  const setActiveBookId = useCallback(
    (bookId: string | null) => {
      setActiveBookIdState(bookId);

      try {
        if (bookId) {
          window.localStorage.setItem(ACTIVE_BOOK_STORAGE_KEY, bookId);
        } else {
          window.localStorage.removeItem(ACTIVE_BOOK_STORAGE_KEY);
        }
      } catch {
        // See setActiveWorkspaceId's comment above.
      }
    },
    [],
  );

  const setActiveSceneId = useCallback(
    (sceneId: string | null) => {
      setActiveSceneIdState(sceneId);

      try {
        if (sceneId) {
          window.localStorage.setItem(ACTIVE_SCENE_STORAGE_KEY, sceneId);
        } else {
          window.localStorage.removeItem(ACTIVE_SCENE_STORAGE_KEY);
        }
      } catch {
        // See setActiveWorkspaceId's comment above.
      }
    },
    [],
  );

  const refreshNeighbors =
    useCallback(
      async (
        entityId?: string,
      ) => {
        const targetId =
          entityId ?? selectedId;

        if (!targetId) {
          setNeighborData(null);
          setNeighborsError("");
          return;
        }

        setNeighborsLoading(true);
        setNeighborsError("");

        try {
          const result =
            await getEntityNeighbors(
              targetId,
            );

          setNeighborData(result);
        } catch (caughtError) {
          setNeighborData(null);

          setNeighborsError(
            caughtError instanceof Error
              ? caughtError.message
              : "Failed to load relationships.",
          );
        } finally {
          setNeighborsLoading(false);
        }
      },
      [selectedId],
    );

  const loadStudio =
    useCallback(async () => {
      setLoading(true);
      setError("");

      try {
        const [
          summaryData,
          entityData,
        ] = await Promise.all([
          getSummary(),
          getEntities(),
        ]);

        setSummary(summaryData);
        setEntities(entityData);

        setSelectedId(
          (currentId) => {
            if (
              currentId &&
              entityData.some(
                (entity) =>
                  entity.id ===
                  currentId,
              )
            ) {
              return currentId;
            }

            // Canon-Safe Story Workspace (spec §2.1): never select the
            // first Canon record by default -- nothing is selected
            // until the creator chooses.
            return null;
          },
        );
      } catch (caughtError) {
        setError(
          caughtError instanceof Error
            ? caughtError.message
            : "Failed to load the Numeria canon.",
        );
      } finally {
        setLoading(false);
      }
    }, []);

  const refreshStudio =
    useCallback(
      async (
        preferredEntityId?: string,
      ) => {
        const [
          summaryData,
          entityData,
        ] = await Promise.all([
          getSummary(),
          getEntities(),
        ]);

        setSummary(summaryData);
        setEntities(entityData);

        let nextSelectedId =
          preferredEntityId ??
          selectedId;

        if (
          nextSelectedId &&
          !entityData.some(
            (entity) =>
              entity.id ===
              nextSelectedId,
          )
        ) {
          // Never substitute another record (spec §2.1).
          nextSelectedId = null;
        }

        setSelectedId(
          nextSelectedId,
        );

        if (nextSelectedId) {
          await refreshNeighbors(
            nextSelectedId,
          );
        } else {
          setNeighborData(null);
        }
      },
      [
        refreshNeighbors,
        selectedId,
      ],
    );

  const selectEntity =
    useCallback(
      (
        entityId: string | null,
      ) => {
        setSelectedId(entityId);
      },
      [],
    );

  useEffect(() => {
    void loadStudio();
  }, [loadStudio]);

  useEffect(() => {
    if (!selectedId) {
      setNeighborData(null);
      return;
    }

    void refreshNeighbors(
      selectedId,
    );
  }, [
    refreshNeighbors,
    selectedId,
  ]);

  const value = useMemo<
    StudioContextValue
  >(
    () => ({
      activeSection,
      setActiveSection,

      summary,
      entities,

      selectedId,
      selectedEntity,
      ambiguousSelection,
      selectEntity,

      selectedType,
      setSelectedType,

      query,
      setQuery,

      entityTypes,
      filteredEntities,

      projectFilter,
      setProjectFilter,
      scopedEntities,

      characters,
      worlds,
      regions,

      workspaces,
      projects,
      activeWorkspaceId,
      setActiveWorkspaceId,
      activeProjectId,
      setActiveProjectId,
      activeProductionId,
      setActiveProductionId,
      activeBookId,
      setActiveBookId,
      activeSceneId,
      setActiveSceneId,

      neighborData,
      neighborsLoading,
      neighborsError,

      galleryEntryRequested,
      requestGalleryEntry,
      consumeGalleryEntry,

      loading,
      error,

      loadStudio,
      refreshStudio,
      refreshNeighbors,
    }),
    [
      activeSection,
      summary,
      entities,
      selectedId,
      selectedEntity,
      ambiguousSelection,
      selectEntity,
      selectedType,
      query,
      entityTypes,
      filteredEntities,
      projectFilter,
      scopedEntities,
      characters,
      worlds,
      regions,
      workspaces,
      projects,
      activeWorkspaceId,
      setActiveWorkspaceId,
      activeProjectId,
      setActiveProjectId,
      activeProductionId,
      setActiveProductionId,
      activeBookId,
      setActiveBookId,
      activeSceneId,
      setActiveSceneId,
      neighborData,
      neighborsLoading,
      neighborsError,
      galleryEntryRequested,
      requestGalleryEntry,
      consumeGalleryEntry,
      loading,
      error,
      loadStudio,
      refreshStudio,
      refreshNeighbors,
    ],
  );

  return (
    <StudioContext.Provider
      value={value}
    >
      {children}
    </StudioContext.Provider>
  );
}

export { StudioContext };
