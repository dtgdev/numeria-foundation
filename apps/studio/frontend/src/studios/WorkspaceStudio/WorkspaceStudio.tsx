import { StatusMessage } from "../../components/ui";

import type { NumeriaEntity } from "../../engine";

import { useStudio } from "../../hooks";

import ProjectOverview from "./ProjectOverview";
import WorkspaceOverview from "./WorkspaceOverview";

import "./WorkspaceStudio.css";

interface WorkspaceStudioProps {
  onOpenEntity?: (entity: NumeriaEntity) => void;
}

/**
 * v0.79.0 -- "Workspace & Project Studio". Makes the Workspace ->
 * Project -> Canon hierarchy built in v0.78.0 ("Workspace
 * Foundation", domain + CLI only) visible and navigable in Studio
 * for the first time.
 *
 * Two views, chosen by Studio's shared active-context state
 * (`StudioContext`'s `activeWorkspaceId`/`activeProjectId`, set
 * either from this Studio's own "Open Project Studio" buttons or
 * from the always-visible `WorkspaceProjectSelector` in the shell
 * header):
 *
 *   - No active Project -> `WorkspaceOverview`: the active
 *     Workspace's details, Projects, recent Canon activity, entity
 *     counts, and last build.
 *   - An active Project -> `ProjectOverview`: that Project's
 *     details, global-vs-local Canon counts, Books/Stories/Reels,
 *     and last build.
 *
 * Both are read-only for now, resolved through the real backend
 * (`api/workspaceStudio.ts` -> `KnowledgeQuery`) rather than
 * anything derived client-side. No reference semantics, no
 * permissions -- both are deliberately out of scope until v0.80.0/
 * v0.81.0 per the roadmap.
 */
export default function WorkspaceStudio({
  onOpenEntity,
}: WorkspaceStudioProps) {
  const {
    workspaces,
    activeWorkspaceId,
    activeProjectId,
    setActiveProjectId,
  } = useStudio();

  if (workspaces.length === 0) {
    return (
      <StatusMessage tone="info">
        No Workspace entities found in the Canon -- run{" "}
        <code>forge workspace create</code> on the command line to create
        one.
      </StatusMessage>
    );
  }

  const workspaceId = activeWorkspaceId ?? workspaces[0].id;

  if (activeProjectId) {
    return (
      <ProjectOverview
        projectId={activeProjectId}
        onBack={() => setActiveProjectId(null)}
        onOpenEntity={onOpenEntity}
      />
    );
  }

  return (
    <WorkspaceOverview
      workspaceId={workspaceId}
      onSelectProject={setActiveProjectId}
      onOpenEntity={onOpenEntity}
    />
  );
}
