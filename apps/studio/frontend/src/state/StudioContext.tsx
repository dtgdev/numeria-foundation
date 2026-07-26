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

import type {
  CanonEntity,
  CanonSummary,
  EntityNeighbors,
} from "../api";

import type {
  StudioSection,
} from "../components/layout";

interface StudioContextValue {
  activeSection: StudioSection;
  setActiveSection: (
    section: StudioSection,
  ) => void;

  summary: CanonSummary | null;
  entities: CanonEntity[];

  selectedId: string | null;
  selectedEntity: CanonEntity | null;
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

  neighborData: EntityNeighbors | null;
  neighborsLoading: boolean;
  neighborsError: string;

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
  const [
    activeSection,
    setActiveSection,
  ] = useState<StudioSection>("canon");

  const [summary, setSummary] =
    useState<CanonSummary | null>(null);

  const [entities, setEntities] =
    useState<CanonEntity[]>([]);

  const [selectedId, setSelectedId] =
    useState<string | null>(null);

  const [selectedType, setSelectedType] =
    useState("All");

  const [query, setQuery] = useState("");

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

  const [loading, setLoading] =
    useState(true);

  const [error, setError] =
    useState("");

  const selectedEntity = useMemo(
    () =>
      entities.find(
        (entity) =>
          entity.id === selectedId,
      ) ?? null,
    [
      entities,
      selectedId,
    ],
  );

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

          return (
            matchesType &&
            matchesQuery
          );
        },
      );
    },
    [
      entities,
      query,
      selectedType,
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

            return (
              entityData[0]?.id ??
              null
            );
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
          nextSelectedId =
            entityData[0]?.id ??
            null;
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
      selectEntity,

      selectedType,
      setSelectedType,

      query,
      setQuery,

      entityTypes,
      filteredEntities,

      characters,
      worlds,
      regions,

      workspaces,
      projects,
      activeWorkspaceId,
      setActiveWorkspaceId,
      activeProjectId,
      setActiveProjectId,

      neighborData,
      neighborsLoading,
      neighborsError,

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
      selectEntity,
      selectedType,
      query,
      entityTypes,
      filteredEntities,
      characters,
      worlds,
      regions,
      workspaces,
      projects,
      activeWorkspaceId,
      setActiveWorkspaceId,
      activeProjectId,
      setActiveProjectId,
      neighborData,
      neighborsLoading,
      neighborsError,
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
