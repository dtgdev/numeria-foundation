import { useEffect, useMemo, useRef } from "react";

import type { CanonEntity } from "../../../api";
import { useStudio } from "../../../hooks";

import "./WorkspaceProjectSelector.css";

function projectWorkspaceId(project: CanonEntity): string | null {
  const workspace = project.data.workspace;

  if (
    workspace &&
    typeof workspace === "object" &&
    "id" in (workspace as Record<string, unknown>)
  ) {
    const id = (workspace as { id?: unknown }).id;
    return typeof id === "string" ? id : null;
  }

  return null;
}

/**
 * v0.79.0 -- "Workspace & Project Studio". Two dropdowns that drive
 * `StudioContext`'s `activeWorkspaceId`/`activeProjectId` -- rendered
 * permanently in `StudioShell`'s header via its `contextSelector`
 * slot (the same "always visible regardless of section" precedent as
 * `refreshAction`), per the brief's "the selector belongs permanently
 * in the shell."
 *
 * Reads `workspaces`/`projects` from context -- already derived from
 * the full Canon graph `useStudio()` loads once -- rather than
 * calling `api/workspaceStudio.ts`. A picker only needs id/name/the
 * `workspace: {id}` link every Project entity already carries; the
 * real backend-resolved summary counts belong to Workspace/Project
 * Studio's detail views, not this control.
 */
export default function WorkspaceProjectSelector() {
  const {
    workspaces,
    projects,
    activeWorkspaceId,
    setActiveWorkspaceId,
    activeProjectId,
    setActiveProjectId,
  } = useStudio();

  const projectsInActiveWorkspace = useMemo(
    () =>
      activeWorkspaceId
        ? projects.filter(
            (project) =>
              projectWorkspaceId(project) === activeWorkspaceId,
          )
        : [],
    [projects, activeWorkspaceId],
  );

  // Runs exactly once, after the Canon has loaded: if a Project was
  // already active (restored from localStorage, or deep-linked via
  // `#workspace/<id>` -- see StudioContext.tsx), align the active
  // Workspace *to that Project* rather than defaulting to
  // `workspaces[0]` and clobbering it. Only once nothing was
  // restored does it fall back to the first Workspace.
  const didAlignInitialSelection = useRef(false);

  useEffect(() => {
    if (didAlignInitialSelection.current) return;
    if (workspaces.length === 0) return;

    if (activeProjectId) {
      const project = projects.find(
        (candidate) => candidate.id === activeProjectId,
      );

      // Entities may still be loading -- wait for the Project to
      // actually resolve before deciding anything.
      if (!project) return;

      const projectWorkspace = projectWorkspaceId(project);
      didAlignInitialSelection.current = true;

      if (projectWorkspace && projectWorkspace !== activeWorkspaceId) {
        setActiveWorkspaceId(projectWorkspace);
      }

      return;
    }

    didAlignInitialSelection.current = true;

    if (!activeWorkspaceId) {
      setActiveWorkspaceId(workspaces[0].id);
    }
  }, [
    workspaces,
    projects,
    activeProjectId,
    activeWorkspaceId,
    setActiveWorkspaceId,
  ]);

  // After the one-time alignment above, every subsequent Workspace
  // change (the user picking a new one from the dropdown) defaults
  // the Project to the first one in that Workspace, clearing a
  // selection that no longer belongs there. Deliberately does not
  // depend on `activeProjectId` -- it only reacts to the Workspace
  // changing, not to the Project it itself just set.
  useEffect(() => {
    if (!didAlignInitialSelection.current) return;
    if (!activeWorkspaceId) return;

    const stillValid =
      activeProjectId !== null &&
      projectsInActiveWorkspace.some(
        (project) => project.id === activeProjectId,
      );

    if (!stillValid) {
      setActiveProjectId(projectsInActiveWorkspace[0]?.id ?? null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeWorkspaceId, projectsInActiveWorkspace, setActiveProjectId]);

  if (workspaces.length === 0) {
    return null;
  }

  return (
    <div className="workspace-project-selector">
      <label>
        <span>Workspace</span>
        <select
          value={activeWorkspaceId ?? ""}
          onChange={(event) =>
            setActiveWorkspaceId(event.target.value || null)
          }
        >
          {workspaces.map((workspace) => (
            <option key={workspace.id} value={workspace.id}>
              {workspace.name}
            </option>
          ))}
        </select>
      </label>

      <label>
        <span>Project</span>
        <select
          value={activeProjectId ?? ""}
          onChange={(event) =>
            setActiveProjectId(event.target.value || null)
          }
          disabled={projectsInActiveWorkspace.length === 0}
        >
          {projectsInActiveWorkspace.length === 0 ? (
            <option value="">No projects</option>
          ) : (
            projectsInActiveWorkspace.map((project) => (
              <option key={project.id} value={project.id}>
                {project.name}
              </option>
            ))
          )}
        </select>
      </label>
    </div>
  );
}
