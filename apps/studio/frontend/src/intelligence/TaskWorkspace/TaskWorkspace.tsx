import { useCallback, useMemo, useState } from "react";

import { useStudio } from "../../hooks";
import { navigate } from "../../app/router";
import type { StudioSection } from "../../app/StudioRegistry";
import StudioRouter from "../../app/StudioRouter";
import { resolveWorkflow } from "../../workflow";
import ContextPanel from "../../components/contextPanel/ContextPanel";
import { Button } from "../../components/ui";

import { resolveTaskContext, formatStepLabel } from "./taskContext";

import "./TaskWorkspace.css";

/**
 * v7.5.0 -- "Intelligent Task Workspace". The PRD's central ask:
 * "Continue" should open one dedicated workspace, not raw Studio
 * navigation -- "Studios are implementation details. Tasks are the
 * user experience." This component is the shell every task type
 * shares (expression selection, voice preview, story editing,
 * illustration approval, ...); the shell never changes, only the
 * Working Area's content does.
 *
 * The Working Area reuses `<StudioRouter>` verbatim -- the exact same
 * activeSection -> Studio-component switch every full Studio page
 * already renders through (`StudioApplication.tsx`). This release
 * does not rebuild a single Studio's internal tool; it re-hosts the
 * same tool inside lighter, focused chrome: a Task Header (answers
 * "where am I, what am I doing, how much remains"), a persistent
 * Producer strip (explains *why*, never *how*), the Working Area
 * itself, a collapsed-by-default Context Panel (the real v1.14.1
 * `ContextPanel` -- Current Production/Book/Scene, reused rather than
 * rebuilt), and exactly three nav controls: Continue / Back to
 * Producer / Advanced.
 *
 * Mounted at `/task/<section>` by `AppRouter.tsx` (see `app/router.ts`).
 * Reached only from Front Door's Continue actions this release --
 * see docs/architecture/INTELLIGENT_TASK_WORKSPACE.md's Declined
 * section for why every in-Studio "Continue" card (`WhatsNextCard`/
 * `ProductionMissionCard`) still opens the full Studio directly,
 * unchanged, rather than being rewired project-wide.
 *
 * `StudioRouter` requires three creation-dialog callbacks
 * (`onCreateRegion`/`onCreateCharacter`/`onAddRelationship`) that
 * only the "world"/"characters" sections ever call -- sections no
 * registered Workflow Engine resolver ever deep-links to (`hero`/
 * `book` resolvers only ever target "artwork", "stories", "books";
 * see `heroWorkflow.ts`/`bookWorkflow.ts`). They're structurally
 * unreachable for every task this release can open, so they're wired
 * to a safe, honest fallback (open full Studio navigation) rather
 * than a fabricated dialog this focused shell doesn't otherwise need.
 */
export interface TaskWorkspaceProps {
  section: StudioSection;
}

export default function TaskWorkspace({ section }: TaskWorkspaceProps) {
  const { entities, selectedEntity, selectEntity } = useStudio();

  const [advancedOpen, setAdvancedOpen] = useState(false);

  const context = useMemo(
    () => resolveTaskContext(selectedEntity, entities, section),
    [selectedEntity, entities, section],
  );
  const stepLabel = formatStepLabel(context);

  const handleBackToProducer = useCallback(() => navigate("/"), []);

  // "Continue Means Continue" -- re-resolves the same entity's real
  // recommendation fresh (reactive on `entities`, so a save/approve/
  // publish action taken inside the Working Area is picked up
  // immediately). When the entity's next real step points somewhere
  // new, Continue follows it -- staying inside the Task Workspace,
  // never asking the creator to pick a Studio. When there's nothing
  // further to auto-advance to for this one entity, Continue hands
  // back to the Producer, whose own Continue Creating list is the
  // real cross-entity "what's next" ranking -- not a guess made here.
  const handleContinue = useCallback(() => {
    if (!selectedEntity) {
      navigate("/");
      return;
    }
    const fresh = resolveWorkflow(selectedEntity, entities);
    if (fresh?.deepLink && fresh.deepLink.section !== section) {
      selectEntity(fresh.deepLink.entityId ?? selectedEntity.id);
      navigate(`/task/${fresh.deepLink.section}`);
      return;
    }
    navigate("/");
  }, [selectedEntity, entities, section, selectEntity]);

  const openEntity = useCallback(
    (entity: { id: string }) => selectEntity(entity.id),
    [selectEntity],
  );
  const openFullStudio = useCallback(() => navigate("/studio"), []);

  return (
    <div className="task-workspace">
      <header className="task-workspace-header">
        <div className="task-workspace-header-copy">
          <span className="task-workspace-eyebrow">
            {selectedEntity?.name ?? getStudioEyebrow(section)}
            {stepLabel && <> &middot; {stepLabel}</>}
          </span>
          <h1 className="task-workspace-title">{context.taskTitle}</h1>
        </div>
        <button
          type="button"
          className="task-workspace-back-link"
          onClick={handleBackToProducer}
        >
          &larr; Return to Producer
        </button>
      </header>

      <section className="task-workspace-producer" aria-label="Your Producer">
        <span className="task-workspace-producer-kicker">Your Producer</span>
        <p className="task-workspace-producer-copy">
          {context.reason || "Let's get this task done."}
        </p>
      </section>

      <div className="task-workspace-body">
        <main className="task-workspace-working-area">
          <StudioRouter
            activeSection={section}
            onCreateRegion={openFullStudio}
            onCreateCharacter={openFullStudio}
            onAddRelationship={openFullStudio}
            onOpenEntity={openEntity}
            onViewRelationships={openEntity}
          />
        </main>
        <ContextPanel productionFocus={null} isProductionFocused={false} />
      </div>

      {advancedOpen && (
        <section className="task-workspace-advanced" aria-label="Advanced">
          <dl className="task-workspace-advanced-grid">
            <dt>Canon</dt>
            <dd>
              {selectedEntity ? `${selectedEntity.type} · ${selectedEntity.id}` : "Nothing selected"}
            </dd>
            {context.recommendation && (
              <>
                <dt>Milestones</dt>
                <dd>
                  <ul className="task-workspace-advanced-milestones">
                    {context.recommendation.milestones.map((m) => (
                      <li key={m.label} className={m.done ? "milestone-done" : "milestone-pending"}>
                        {m.label}: {m.detail}
                      </li>
                    ))}
                  </ul>
                </dd>
                <dt>Action</dt>
                <dd>{context.recommendation.actionId}</dd>
              </>
            )}
          </dl>
          <p className="task-workspace-advanced-links">
            <button type="button" className="task-workspace-link" onClick={() => navigate("/generation")}>
              Generation Providers
            </button>
            <button type="button" className="task-workspace-link" onClick={() => navigate("/diagnostics")}>
              Diagnostics
            </button>
          </p>
        </section>
      )}

      <footer className="task-workspace-nav">
        <Button variant="secondary" onClick={handleBackToProducer}>
          Return to Producer
        </Button>
        <button
          type="button"
          className="task-workspace-advanced-toggle"
          onClick={() => setAdvancedOpen((open) => !open)}
          aria-expanded={advancedOpen}
        >
          {advancedOpen ? "Hide advanced" : "Advanced"}
        </button>
        <Button onClick={handleContinue}>Continue</Button>
      </footer>
    </div>
  );
}

function getStudioEyebrow(section: StudioSection): string {
  return section.replace(/-/g, " ");
}
