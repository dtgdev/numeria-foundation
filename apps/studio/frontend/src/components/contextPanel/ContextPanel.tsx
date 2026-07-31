import { useCallback, useEffect, useMemo, useState } from "react";

import useStudio from "../../hooks/useStudio";
import { resolveSceneWorkspace } from "../../shared/navigator/navigatorProfile";
import type { ProductionFocus } from "../../studios/ProductionStudio/ProductionStudio";
import {
  buildDeveloperSections,
  buildMetadataSection,
  buildNextActionSection,
  buildRelatedAssetsSection,
  buildStatusSection,
} from "../../shared/contextPanel/contextPanelProfile";
import type { ContextSectionModel } from "../../shared/contextPanel/contextPanelProfile";
import CompactContextView from "./CompactContextView";
import ExpandedContextView from "./ExpandedContextView";
import DeveloperContextView from "./DeveloperContextView";
import { Button } from "../ui";

import "./ContextPanel.css";

/** v1.14.1 -- "Progressive Disclosure Context Panel". Replaces the
 * always-visible `StudioInspector` right rail (every Studio, every
 * screen, permanently) with a three-state panel -- Hidden (default),
 * Compact, Expanded -- that opens from the right only when the
 * creator asks for it. Per the spec: "The Context Panel should earn
 * its screen space."
 *
 * Mounted once, globally, in `StudioShell.tsx` -- same self-contained
 * "one shared mount" pattern as `ContextBanner`/`NavigatorRail`
 * (v1.13.0/v1.14.0): reads `useStudio()` directly rather than being
 * threaded through every Studio. `productionFocus` is the one piece
 * of data this component can't source from `useStudio()` itself (it's
 * local state lifted from Production Studio inside
 * `StudioApplication.tsx`), so it's the only required prop.
 *
 * Panel state persists per Studio (`numeria-studio.contextPanel.<section>`
 * in localStorage) -- "each Studio remembers independently," per the
 * spec. Developer Mode is a single global preference
 * (`numeria-studio.developerMode`), not per-Studio.
 *
 * This component is the orchestrator only: state, keyboard shortcuts,
 * the handle, the header, and search. The actual section content is
 * delegated to the three shared views the spec names --
 * `CompactContextView` / `ExpandedContextView` / `DeveloperContextView`
 * -- each of which stays "no Studio invents custom layouts" by
 * rendering the same seven section shapes for every Studio, reusing
 * the existing v1.14.0 `ProductionSidebar`/`ActivityTimeline`/
 * `DependencyPanel` components verbatim for the sections they already
 * cover. */

type PanelState = "hidden" | "compact" | "expanded";

const PANEL_STATE_PREFIX = "numeria-studio.contextPanel.";
const DEVELOPER_MODE_KEY = "numeria-studio.developerMode";

const ALL_SECTION_IDS = [
  "status",
  "nextAction",
  "dependencies",
  "relatedAssets",
  "activity",
  "production",
  "metadata",
  "developer",
];

function readPanelState(section: string): PanelState {
  try {
    const value = window.localStorage.getItem(PANEL_STATE_PREFIX + section);
    if (value === "compact" || value === "expanded" || value === "hidden") return value;
  } catch {
    // localStorage can throw in private-browsing/quota-exceeded contexts.
  }
  return "hidden";
}

function writePanelState(section: string, state: PanelState) {
  try {
    window.localStorage.setItem(PANEL_STATE_PREFIX + section, state);
  } catch {
    // Best-effort persistence only.
  }
}

function readDeveloperMode(): boolean {
  try {
    return window.localStorage.getItem(DEVELOPER_MODE_KEY) === "true";
  } catch {
    return false;
  }
}

function writeDeveloperMode(value: boolean) {
  try {
    window.localStorage.setItem(DEVELOPER_MODE_KEY, value ? "true" : "false");
  } catch {
    // Best-effort persistence only.
  }
}

function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || target.isContentEditable;
}

export interface ContextPanelProps {
  productionFocus: ProductionFocus | null;
  isProductionFocused: boolean;
  onAddRelationship?: () => void;
  onOpenCanonExplorer?: () => void;
}

export default function ContextPanel({
  productionFocus,
  isProductionFocused,
  onAddRelationship,
  onOpenCanonExplorer,
}: ContextPanelProps) {
  const { activeSection, selectedEntity, neighborData, selectEntity, activeSceneId, entities } =
    useStudio();

  const [panelState, setPanelState] = useState<PanelState>(() => readPanelState(activeSection));
  const [developerMode, setDeveloperModeState] = useState<boolean>(() => readDeveloperMode());
  const [expandedSections, setExpandedSections] = useState<Set<string>>(new Set(["status"]));
  const [search, setSearch] = useState("");
  const [announcement, setAnnouncement] = useState("");

  // Every Studio remembers its own panel state independently -- load
  // it fresh whenever `activeSection` changes rather than sharing one
  // piece of state across every Studio.
  useEffect(() => {
    setPanelState(readPanelState(activeSection));
  }, [activeSection]);

  const setState = useCallback(
    (next: PanelState) => {
      setPanelState(next);
      writePanelState(activeSection, next);
      setAnnouncement(
        next === "hidden"
          ? "Context Panel Collapsed"
          : next === "compact"
            ? "Context Panel Compact"
            : "Context Panel Expanded",
      );
    },
    [activeSection],
  );

  const toggleDeveloperMode = useCallback(() => {
    setDeveloperModeState((value) => {
      const next = !value;
      writeDeveloperMode(next);
      return next;
    });
  }, []);

  const toggleSection = useCallback((id: string) => {
    setExpandedSections((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }, []);

  // Keyboard support: `]` toggles the panel, Shift+] expands every
  // section (opening the panel if needed), Shift+[ collapses every
  // section -- guarded against firing while the creator is typing
  // anywhere in the app.
  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if (isTypingTarget(event.target)) return;

      if (event.key === "]" && !event.shiftKey) {
        event.preventDefault();
        setState(panelState === "hidden" ? "compact" : "hidden");
      } else if (event.key === "]" && event.shiftKey) {
        event.preventDefault();
        if (panelState === "hidden") setState("expanded");
        setExpandedSections(new Set(ALL_SECTION_IDS));
      } else if (event.key === "[" && event.shiftKey) {
        event.preventDefault();
        setExpandedSections(new Set());
      }
    }

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [panelState, setState]);

  const sceneWorkspace = useMemo(
    () => (activeSceneId ? resolveSceneWorkspace(entities, activeSceneId) : null),
    [entities, activeSceneId],
  );

  const statusSection = useMemo(
    () => buildStatusSection(selectedEntity, productionFocus, isProductionFocused),
    [selectedEntity, productionFocus, isProductionFocused],
  );
  const nextActionSection = useMemo(
    () => buildNextActionSection(productionFocus, isProductionFocused),
    [productionFocus, isProductionFocused],
  );
  const relatedAssetsSection = useMemo(
    () => buildRelatedAssetsSection(selectedEntity, neighborData, selectEntity),
    [selectedEntity, neighborData, selectEntity],
  );
  const metadataSection = useMemo(
    () => buildMetadataSection(selectedEntity, productionFocus, isProductionFocused),
    [selectedEntity, productionFocus, isProductionFocused],
  );
  // Developer Mode content is computed only when the preference is on
  // AND the panel is actually Expanded -- "only visible sections fetch
  // /derive data," per the spec's lazy-loading requirement. `entities`/
  // `neighborData` themselves are already loaded by `useStudio()`
  // regardless (existing app-wide behavior this release doesn't
  // change), but the Developer-only row computation itself is skipped
  // entirely unless someone can actually see it.
  const developerSections = useMemo(
    () =>
      developerMode && panelState === "expanded"
        ? buildDeveloperSections(selectedEntity, neighborData)
        : [],
    [developerMode, panelState, selectedEntity, neighborData],
  );

  const compactSections: ContextSectionModel[] = [statusSection, nextActionSection]
    .filter((s): s is ContextSectionModel => s !== null)
    .filter((s) => s.compactVisible);

  if (panelState === "hidden") {
    return (
      <button
        type="button"
        className="context-panel-handle"
        onClick={() => setState("compact")}
        aria-label="Open Context Panel"
        title="Open Context Panel (])"
      >
        &lsaquo;
      </button>
    );
  }

  return (
    <aside
      className={`context-panel context-panel-${panelState}`}
      role="complementary"
      aria-label="Context Panel"
    >
      <div className="sr-only" role="status" aria-live="polite">
        {announcement}
      </div>

      <header className="context-panel-header">
        <div className="context-panel-header-row">
          <span className="context-panel-eyebrow">Context</span>
          <div className="context-panel-header-actions">
            {panelState === "compact" ? (
              <button
                type="button"
                className="context-panel-icon-button"
                onClick={() => setState("expanded")}
                title="Expand"
              >
                &rsaquo;
              </button>
            ) : (
              <button
                type="button"
                className="context-panel-icon-button"
                onClick={() => setState("compact")}
                title="Compact"
              >
                &lsaquo;
              </button>
            )}
            <button
              type="button"
              className="context-panel-icon-button"
              onClick={() => setState("hidden")}
              title="Collapse Context Panel (])"
              aria-label="Collapse Context Panel"
            >
              &times;
            </button>
          </div>
        </div>

        <h2>
          {isProductionFocused && productionFocus
            ? productionFocus.name
            : selectedEntity?.name ?? "Nothing Selected"}
        </h2>
        <p>
          {isProductionFocused && productionFocus
            ? `Production · ${productionFocus.productionId}`
            : selectedEntity
              ? `${selectedEntity.type} · ${selectedEntity.id}`
              : "Select a canon object to inspect it."}
        </p>

        {panelState === "expanded" && (
          <input
            type="search"
            className="context-panel-search"
            placeholder="Search..."
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        )}
      </header>

      <div className="context-panel-content">
        {panelState === "compact" ? (
          <CompactContextView sections={compactSections} sceneWorkspace={sceneWorkspace} />
        ) : (
          <>
            <ExpandedContextView
              statusSection={statusSection}
              nextActionSection={nextActionSection}
              relatedAssetsSection={relatedAssetsSection}
              metadataSection={metadataSection}
              sceneWorkspace={sceneWorkspace}
              neighborData={neighborData}
              search={search}
              expandedSections={expandedSections}
              onToggleSection={toggleSection}
            />

            {developerMode && (
              <DeveloperContextView
                sections={developerSections}
                expanded={expandedSections.has("developer")}
                onToggle={() => toggleSection("developer")}
              />
            )}
          </>
        )}
      </div>

      {panelState === "expanded" && !isProductionFocused && selectedEntity && (
        <footer className="context-panel-actions">
          {onAddRelationship && (
            <Button fullWidth onClick={onAddRelationship}>
              + Add Relationship
            </Button>
          )}
          {onOpenCanonExplorer && (
            <Button fullWidth variant="secondary" onClick={onOpenCanonExplorer}>
              Open in Canon Explorer
            </Button>
          )}
        </footer>
      )}

      <footer className="context-panel-dev-toggle">
        <label>
          <input type="checkbox" checked={developerMode} onChange={toggleDeveloperMode} />
          Developer Mode
        </label>
      </footer>
    </aside>
  );
}
