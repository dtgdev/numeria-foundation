import { useEffect, useMemo, useState } from "react";

import "./ScenePlanningStudio.css";

import {
  createScenePlan,
  getScenePlan,
  getStoryTimeline,
  listBooks,
  listCharacters,
  listConcepts,
  listLearningObjectives,
  listLocations,
  listScenePlans,
  listScenes,
  publishScenePlan,
  updateScenePlan,
  type BookOption,
  type CharacterOption,
  type ConceptOption,
  type LearningObjectiveOption,
  type LocationOption,
  type ResolvedScenePlan,
  type SceneOption,
  type ScenePlanDetail,
  type ScenePlanGovernedFields,
  type ScenePlanSummary,
  type StoryTimelineResponse,
} from "../../api/scenePlanning";
import { Badge, Button, Card, FormField, StatusMessage, TextArea, TextInput } from "../../components/ui";
import type { BadgeTone } from "../../components/ui";
import {
  BibleDiagnosticsPanel,
  BibleMetadataPanel,
  BibleResolvedSpecificationPanel,
  BibleUsagePanel,
  type BibleResolvedField,
  type BibleUsageItem,
} from "../../components/bible";
import { useStudio } from "../../hooks";
import { resolveSceneWorkspace } from "../../shared/navigator/navigatorProfile";
import type { SceneWorkspaceView } from "../../shared/navigator/navigatorProfile";
import type { StageState } from "../DashboardStudio/dashboardProfile";
import type { StudioSection } from "../../app/StudioRegistry";
import DependencyPanel from "../../components/workspace/DependencyPanel";
import NativeWriteButton from "../../components/ui/Button/NativeWriteButton";

//  This Foundation's own governed vocabularies for `required_outputs`
//  and `transition` (`REQUIRED_OUTPUT_KINDS`/`TRANSITION_KINDS` in
//  `numeria_forge.scene_plan.resolver`). Unlike Composition Bible's
//  much larger controlled vocabulary, these are two small fixed sets
//  with no dedicated `/vocabulary` endpoint -- hardcoded here the same
//  way the backend hardcodes them, not fetched.
const REQUIRED_OUTPUT_KINDS = ["artwork", "voice", "reel", "animation"] as const;
const TRANSITION_KINDS = ["cut", "fade", "match_cut", "dissolve", "hold"] as const;

function humanize(value: string): string {
  return value.replace(/_/g, " ");
}

function emptyFields(bookId: string, nextSequence: number): ScenePlanGovernedFields {
  return {
    name: "",
    book_id: bookId,
    sequence: nextSequence,
    purpose: "",
    scene_id: null,
    summary: "",
    characters: [],
    location_id: null,
    educational_objectives: [],
    concepts: [],
    required_outputs: [],
    transition: null,
    estimated_duration_seconds: null,
    notes: "",
  };
}

function fieldsFromDetail(detail: ScenePlanDetail): ScenePlanGovernedFields {
  return {
    ...detail.fields,
    characters: [...detail.fields.characters],
    educational_objectives: [...detail.fields.educational_objectives],
    concepts: [...detail.fields.concepts],
    required_outputs: [...detail.fields.required_outputs],
  };
}

function workspaceStateTone(state: StageState): BadgeTone {
  switch (state) {
    case "ready":
    case "published":
      return "success";
    case "in_progress":
      return "brand";
    case "needs_review":
      return "warning";
    case "blocked":
      return "danger";
    case "not_started":
    default:
      return "neutral";
  }
}

function usageStatusTone(item: { approval_status: string; published: boolean }): BadgeTone {
  if (item.published) return "success";
  if (item.approval_status === "approved") return "success";
  if (item.approval_status === "rejected") return "danger";
  return "neutral";
}

function toggleListValue(list: string[], value: string): string[] {
  return list.includes(value) ? list.filter((entry) => entry !== value) : [...list, value];
}

function nameFor(options: Array<{ id: string; name?: string; title?: string }>, id: string | null): string {
  if (!id) return "--";
  const match = options.find((option) => option.id === id);
  return match ? (match.name ?? match.title ?? id) : id;
}

/** v1.6.0 -- "Scene Planning Foundation". The production-orchestration
 * layer above a Book: browse, author, and preview `ScenePlan`
 * records -- an ordered, governed sequence that turns a pile of
 * separately-produced Artwork/Voice/Reel/Animation output into a
 * plannable Story Timeline. Laid out as the release's own spec calls
 * for -- List (which Book, which ScenePlans), Timeline (their
 * sequence-ordered shape end to end), Details (the governed-fields
 * form for whichever ScenePlan is selected), Inspector (its resolved
 * specification, diagnostics, and usage) -- reusing
 * `BibleResolvedSpecificationPanel`/`BibleDiagnosticsPanel`/
 * `BibleUsagePanel`/`BibleMetadataPanel` from `components/bible/`
 * where the shapes fit exactly (a ScenePlan resolves and validates the
 * same "resolver enforces the floor, validator warns about quality"
 * way every Bible does), but not `BibleRail` -- a ScenePlan's list is
 * Book-scoped and sequence-ordered, not a flat alphabetical rail. */
export function ScenePlanningStudio() {
  const [books, setBooks] = useState<BookOption[] | null>(null);
  const [booksError, setBooksError] = useState<string | null>(null);
  const [selectedBookId, setSelectedBookId] = useState<string | null>(null);

  const [scenes, setScenes] = useState<SceneOption[]>([]);
  const [characters, setCharacters] = useState<CharacterOption[]>([]);
  const [locations, setLocations] = useState<LocationOption[]>([]);
  const [learningObjectives, setLearningObjectives] = useState<LearningObjectiveOption[]>([]);
  const [concepts, setConcepts] = useState<ConceptOption[]>([]);
  const [pickersError, setPickersError] = useState<string | null>(null);

  const [scenePlans, setScenePlans] = useState<ScenePlanSummary[] | null>(null);
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState<string | null>(null);

  const [timeline, setTimeline] = useState<StoryTimelineResponse | null>(null);
  const [timelineError, setTimelineError] = useState<string | null>(null);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<ScenePlanDetail | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);

  const [draft, setDraft] = useState<ScenePlanGovernedFields | null>(null);
  const [creating, setCreating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionNote, setActionNote] = useState<string | null>(null);

  useEffect(() => {
    listBooks()
      .then((response) => {
        setBooks(response);
        if (response.length > 0) setSelectedBookId(response[0].id);
      })
      .catch((error: Error) => setBooksError(error.message));
  }, []);

  useEffect(() => {
    Promise.all([
      listScenes(),
      listCharacters(),
      listLocations(),
      listLearningObjectives(),
      listConcepts(),
    ])
      .then(([sceneOptions, characterOptions, locationOptions, objectiveOptions, conceptOptions]) => {
        setScenes(sceneOptions);
        setCharacters(characterOptions);
        setLocations(locationOptions);
        setLearningObjectives(objectiveOptions);
        setConcepts(conceptOptions);
      })
      .catch((error: Error) => setPickersError(error.message));
  }, []);

  function refreshList(bookId: string, selectAfter?: string) {
    setListLoading(true);
    setListError(null);
    listScenePlans(bookId)
      .then((response) => {
        const sorted = [...response].sort((a, b) => a.sequence - b.sequence);
        setScenePlans(sorted);
        if (selectAfter) {
          setSelectedId(selectAfter);
        } else if (sorted.length > 0 && !sorted.some((plan) => plan.id === selectedId)) {
          setSelectedId(sorted[0].id);
        } else if (sorted.length === 0) {
          setSelectedId(null);
        }
      })
      .catch((error: Error) => setListError(error.message))
      .finally(() => setListLoading(false));
  }

  function refreshTimeline(bookId: string) {
    setTimelineError(null);
    getStoryTimeline(bookId)
      .then((response) => setTimeline(response))
      .catch((error: Error) => setTimelineError(error.message));
  }

  useEffect(() => {
    if (!selectedBookId) return;
    setCreating(false);
    refreshList(selectedBookId);
    refreshTimeline(selectedBookId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedBookId]);

  useEffect(() => {
    if (!selectedId || creating) return;
    let cancelled = false;
    setDetailError(null);
    setActionError(null);
    setActionNote(null);
    getScenePlan(selectedId)
      .then((response) => {
        if (cancelled) return;
        setDetail(response);
        setDraft(fieldsFromDetail(response));
      })
      .catch((error: Error) => {
        if (!cancelled) setDetailError(error.message);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId, creating]);

  function startCreate() {
    if (!selectedBookId) return;
    const nextSequence =
      scenePlans && scenePlans.length > 0
        ? Math.max(...scenePlans.map((plan) => plan.sequence)) + 1
        : 1;
    setCreating(true);
    setSelectedId(null);
    setDetail(null);
    setDraft(emptyFields(selectedBookId, nextSequence));
    setActionError(null);
    setActionNote(null);
  }

  function cancelCreate() {
    setCreating(false);
    setDraft(detail ? fieldsFromDetail(detail) : null);
  }

  function updateDraft<K extends keyof ScenePlanGovernedFields>(
    key: K,
    value: ScenePlanGovernedFields[K],
  ) {
    setDraft((current) => (current ? { ...current, [key]: value } : current));
  }

  async function handleSave() {
    if (!draft || !selectedBookId) return;
    setSaving(true);
    setActionError(null);
    setActionNote(null);
    try {
      if (creating) {
        const created = await createScenePlan(draft);
        setCreating(false);
        refreshList(selectedBookId, created.id);
        refreshTimeline(selectedBookId);
        setActionNote(`Created ${created.id} as a draft.`);
      } else if (selectedId) {
        const updated = await updateScenePlan(selectedId, draft);
        setDetail(updated);
        setDraft(fieldsFromDetail(updated));
        refreshList(selectedBookId, selectedId);
        refreshTimeline(selectedBookId);
        setActionNote("Saved.");
      }
    } catch (error) {
      setActionError((error as Error).message);
    } finally {
      setSaving(false);
    }
  }

  async function handlePublish() {
    if (!selectedId || !selectedBookId) return;
    setPublishing(true);
    setActionError(null);
    setActionNote(null);
    try {
      const updated = await publishScenePlan(selectedId);
      setDetail(updated);
      setDraft(fieldsFromDetail(updated));
      refreshList(selectedBookId, selectedId);
      refreshTimeline(selectedBookId);
      setActionNote("Published -- status is now CANON.");
    } catch (error) {
      setActionError((error as Error).message);
    } finally {
      setPublishing(false);
    }
  }

  const resolved: ResolvedScenePlan | null = detail?.resolved ?? null;
  const resolvedFields: BibleResolvedField[] | null = resolved
    ? [
        { label: "Book", value: nameFor(books ?? [], resolved.book_id) },
        { label: "Sequence", value: String(resolved.sequence) },
        { label: "Purpose", value: resolved.purpose },
        { label: "Summary", value: resolved.summary || "--" },
        { label: "Scene", value: resolved.scene_id ? nameFor(scenes, resolved.scene_id) : "--" },
        {
          label: "Characters",
          value: resolved.characters.length
            ? resolved.characters.map((id) => nameFor(characters, id)).join(", ")
            : "--",
        },
        { label: "Location", value: resolved.location_id ? nameFor(locations, resolved.location_id) : "--" },
        {
          label: "Educational Objectives",
          value: resolved.educational_objectives.length
            ? resolved.educational_objectives.map((id) => nameFor(learningObjectives, id)).join(", ")
            : "--",
        },
        {
          label: "Concepts",
          value: resolved.concepts.length
            ? resolved.concepts.map((id) => nameFor(concepts, id)).join(", ")
            : "--",
        },
        { label: "Narrative Beat", value: resolved.narrative_beat ? humanize(resolved.narrative_beat) : "--" },
        {
          label: "Required Outputs",
          value: resolved.required_outputs.length
            ? resolved.required_outputs.map(humanize).join(", ")
            : "--",
        },
        { label: "Transition", value: resolved.transition ? humanize(resolved.transition) : "--" },
        {
          label: "Estimated Duration",
          value:
            resolved.estimated_duration_seconds != null
              ? `${resolved.estimated_duration_seconds}s`
              : "--",
        },
        { label: "Notes", value: resolved.notes || "--" },
      ]
    : null;

  const diagnosticMessages = useMemo(
    () => (detail?.diagnostics ?? []).map((d) => `[${d.severity}] ${d.message}`),
    [detail],
  );

  const usageItems: BibleUsageItem[] = (detail?.usage ?? []).map((item) => ({
    id: item.take_id,
    label: `${item.label} (${item.take_type})`,
    status: item.published ? "Published" : item.approval_status || "pending",
    statusTone: usageStatusTone(item),
  }));

  const timelineEntries = timeline?.entries ?? null;

  // v1.13.0 -- "Project Navigator & Workflow Continuity". Scene
  // Workspace: Artwork/Voice/Animation/Book status + "Used By"
  // dependencies for the Scene this ScenePlan resolves to, reusing
  // `navigatorProfile.resolveSceneWorkspace()` (same helper the
  // Dashboard's NavigatorPanel uses) so status glyphs stay identical
  // across Studios. Previous/Next Scene navigation reuses this
  // Studio's own already-fetched `timeline.entries` (ordered by
  // ScenePlan sequence) rather than the Book's page order, since
  // that's the ordering this Studio's own list/timeline already
  // shows the creator.
  const { entities, setActiveBookId, setActiveSceneId, setActiveSection, selectEntity } = useStudio();

  const resolvedSceneId = detail?.resolved?.scene_id ?? null;

  const sceneWorkspace: SceneWorkspaceView | null = useMemo(
    () => (resolvedSceneId ? resolveSceneWorkspace(entities, resolvedSceneId) : null),
    [entities, resolvedSceneId],
  );

  // Plants the shared activeBookId/activeSceneId context (StudioContext,
  // v1.13.0) whenever a resolvable Scene is in view, so the global
  // ContextBanner and any Studio opened next already knows "where" the
  // creator is -- spec's "Remove Manual Context Switching."
  useEffect(() => {
    if (resolvedSceneId && sceneWorkspace?.bookId) {
      setActiveBookId(sceneWorkspace.bookId);
      setActiveSceneId(resolvedSceneId);
    }
  }, [resolvedSceneId, sceneWorkspace?.bookId, setActiveBookId, setActiveSceneId]);

  const currentTimelineIndex = timelineEntries
    ? timelineEntries.findIndex((entry) => entry.scene_plan_id === selectedId)
    : -1;
  const previousTimelineEntry =
    timelineEntries && currentTimelineIndex > 0 ? timelineEntries[currentTimelineIndex - 1] : null;
  const nextTimelineEntry =
    timelineEntries && currentTimelineIndex >= 0 && currentTimelineIndex < timelineEntries.length - 1
      ? timelineEntries[currentTimelineIndex + 1]
      : null;

  function openWorkspaceSection(section: StudioSection | null, entityId: string | null) {
    if (!section) return;
    if (entityId) selectEntity(entityId);
    setActiveSection(section);
  }

  return (
    <div className="scene-planning-studio">
      <aside className="scene-planning-rail">
        <header className="scene-planning-rail-header">
          <h1>Scene Planning</h1>
        </header>
        <p className="scene-planning-rail-description">
          The production-orchestration layer above a Book: an ordered, governed
          sequence of ScenePlans that turns separately-produced Artwork/Voice/
          Reel/Animation output into a plannable Story Timeline.
        </p>

        {booksError && <StatusMessage tone="danger">{booksError}</StatusMessage>}
        {pickersError && <StatusMessage tone="danger">{pickersError}</StatusMessage>}

        <FormField label="Book" htmlFor="scene-planning-book">
          <select
            id="scene-planning-book"
            className="numeria-text-input"
            value={selectedBookId ?? ""}
            onChange={(event) => setSelectedBookId(event.target.value || null)}
          >
            {(books ?? []).map((book) => (
              <option key={book.id} value={book.id}>
                {book.title}
              </option>
            ))}
          </select>
        </FormField>

        <Button variant="secondary" onClick={startCreate} disabled={!selectedBookId}>
          + New Scene Plan
        </Button>

        {listLoading && <p className="scene-planning-status">Loading...</p>}
        {listError && <StatusMessage tone="danger">{listError}</StatusMessage>}

        <ul className="scene-planning-list">
          {(scenePlans ?? []).map((plan) => (
            <li key={plan.id}>
              <button
                type="button"
                className={
                  "scene-planning-list-item" +
                  (plan.id === selectedId && !creating ? " scene-planning-list-item-active" : "")
                }
                onClick={() => {
                  setCreating(false);
                  setSelectedId(plan.id);
                }}
              >
                <span className="scene-planning-list-seq">#{plan.sequence}</span>
                <span className="scene-planning-list-name">{plan.name || "(unnamed)"}</span>
                <span className="scene-planning-list-meta">
                  <Badge tone={plan.status === "CANON" ? "success" : "neutral"}>{plan.status}</Badge>
                </span>
              </button>
            </li>
          ))}
          {scenePlans && scenePlans.length === 0 && !listLoading && (
            <p className="scene-planning-status">No scene plans for this book yet.</p>
          )}
        </ul>
      </aside>

      <div className="scene-planning-main">
        <Card title="Story Timeline" padding="medium" className="scene-planning-timeline-card">
          {timelineError && <StatusMessage tone="danger">{timelineError}</StatusMessage>}
          {timeline?.resolution_error && (
            <StatusMessage tone="warning">{timeline.resolution_error}</StatusMessage>
          )}
          {timelineEntries && timelineEntries.length > 0 ? (
            <div className="scene-planning-timeline">
              {timelineEntries.map((entry, index) => (
                <div key={entry.scene_plan_id} className="scene-planning-timeline-entry-wrapper">
                  <button
                    type="button"
                    className={
                      "scene-planning-timeline-entry" +
                      (entry.scene_plan_id === selectedId ? " scene-planning-timeline-entry-active" : "")
                    }
                    onClick={() => {
                      setCreating(false);
                      setSelectedId(entry.scene_plan_id);
                    }}
                  >
                    <span className="scene-planning-timeline-seq">#{entry.sequence}</span>
                    <span className="scene-planning-timeline-name">{entry.name}</span>
                    {entry.narrative_beat && (
                      <span className="scene-planning-timeline-beat">{humanize(entry.narrative_beat)}</span>
                    )}
                  </button>
                  {index < timelineEntries.length - 1 && (
                    <span className="scene-planning-timeline-transition">
                      {entry.transition ? humanize(entry.transition) : "-->"}
                    </span>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <StatusMessage tone="info">
              {timeline
                ? "This book's Story Timeline is empty -- add a Scene Plan to begin."
                : "Loading timeline..."}
            </StatusMessage>
          )}
        </Card>

        <div className="scene-planning-detail-columns">
          <section className="scene-planning-detail">
            {detailError && <StatusMessage tone="danger">{detailError}</StatusMessage>}

            {!creating && !draft && !detailError && (
              <p className="scene-planning-status">Select a Scene Plan, or create a new one.</p>
            )}

            {draft && (
              <>
                <header className="scene-planning-detail-header">
                  <h2>{creating ? "New Scene Plan" : detail?.fields.name || detail?.id}</h2>
                  <div className="scene-planning-detail-actions">
                    {creating && (
                      <Button variant="ghost" onClick={cancelCreate}>
                        Cancel
                      </Button>
                    )}
                    <Button requires="canon.write" onClick={handleSave} disabled={saving || !draft.name || !draft.purpose}>
                      {saving ? "Saving..." : creating ? "Create Draft" : "Save"}
                    </Button>
                    {!creating && detail && detail.status !== "CANON" && (
                      <Button requires="canon.write"
                        variant="secondary"
                        onClick={handlePublish}
                        disabled={publishing || !detail.resolved}
                        title={
                          detail.resolved
                            ? undefined
                            : "Every required field must resolve before publishing"
                        }
                      >
                        {publishing ? "Publishing..." : "Publish"}
                      </Button>
                    )}
                  </div>
                </header>

                {actionError && <StatusMessage tone="danger">{actionError}</StatusMessage>}
                {actionNote && <StatusMessage tone="success">{actionNote}</StatusMessage>}

                {!creating && detail && (
                  <BibleMetadataPanel id={detail.id} status={detail.status} isDefault={false} rows={[]} />
                )}

                <div className="scene-planning-form">
                  <h3 className="scene-planning-form-section-label">Narrative</h3>
                  <FormField label="Name" htmlFor="scene-plan-name" required>
                    <TextInput
                      id="scene-plan-name"
                      value={draft.name}
                      onChange={(event) => updateDraft("name", event.target.value)}
                    />
                  </FormField>
                  <FormField label="Purpose" htmlFor="scene-plan-purpose" required>
                    <TextInput
                      id="scene-plan-purpose"
                      value={draft.purpose}
                      onChange={(event) => updateDraft("purpose", event.target.value)}
                    />
                  </FormField>
                  <FormField label="Summary" htmlFor="scene-plan-summary">
                    <TextArea
                      id="scene-plan-summary"
                      value={draft.summary}
                      onChange={(event) => updateDraft("summary", event.target.value)}
                    />
                  </FormField>
                  <FormField
                    label="Linked Scene"
                    htmlFor="scene-plan-scene"
                    description="Reuse an existing Scene's narrative content instead of duplicating it -- if left blank, this Scene Plan's own fields are used as-is."
                  >
                    <select
                      id="scene-plan-scene"
                      className="numeria-text-input"
                      value={draft.scene_id ?? ""}
                      onChange={(event) => updateDraft("scene_id", event.target.value || null)}
                    >
                      <option value="">-- none --</option>
                      {scenes.map((scene) => (
                        <option key={scene.id} value={scene.id}>
                          {scene.name}
                        </option>
                      ))}
                    </select>
                  </FormField>

                  <h3 className="scene-planning-form-section-label">Educational</h3>
                  <FormField label="Educational Objectives" htmlFor="scene-plan-objectives">
                    <div id="scene-plan-objectives" className="scene-planning-checklist">
                      {learningObjectives.map((option) => (
                        <label key={option.id} className="scene-planning-checkbox-row">
                          <input
                            type="checkbox"
                            checked={draft.educational_objectives.includes(option.id)}
                            onChange={() =>
                              updateDraft(
                                "educational_objectives",
                                toggleListValue(draft.educational_objectives, option.id),
                              )
                            }
                          />
                          <span>{option.name}</span>
                        </label>
                      ))}
                    </div>
                  </FormField>
                  <FormField label="Concepts" htmlFor="scene-plan-concepts">
                    <div id="scene-plan-concepts" className="scene-planning-checklist">
                      {concepts.map((option) => (
                        <label key={option.id} className="scene-planning-checkbox-row">
                          <input
                            type="checkbox"
                            checked={draft.concepts.includes(option.id)}
                            onChange={() =>
                              updateDraft("concepts", toggleListValue(draft.concepts, option.id))
                            }
                          />
                          <span>{option.name}</span>
                        </label>
                      ))}
                    </div>
                  </FormField>

                  <h3 className="scene-planning-form-section-label">Participants</h3>
                  <FormField label="Characters" htmlFor="scene-plan-characters">
                    <div id="scene-plan-characters" className="scene-planning-checklist">
                      {characters.map((option) => (
                        <label key={option.id} className="scene-planning-checkbox-row">
                          <input
                            type="checkbox"
                            checked={draft.characters.includes(option.id)}
                            onChange={() =>
                              updateDraft("characters", toggleListValue(draft.characters, option.id))
                            }
                          />
                          <span>{option.name}</span>
                        </label>
                      ))}
                    </div>
                  </FormField>

                  <h3 className="scene-planning-form-section-label">Environment</h3>
                  <FormField label="Location" htmlFor="scene-plan-location">
                    <select
                      id="scene-plan-location"
                      className="numeria-text-input"
                      value={draft.location_id ?? ""}
                      onChange={(event) => updateDraft("location_id", event.target.value || null)}
                    >
                      <option value="">-- none --</option>
                      {locations.map((location) => (
                        <option key={location.id} value={location.id}>
                          {location.name}
                        </option>
                      ))}
                    </select>
                  </FormField>

                  <h3 className="scene-planning-form-section-label">Production</h3>
                  <FormField label="Sequence" htmlFor="scene-plan-sequence" required>
                    <TextInput
                      id="scene-plan-sequence"
                      type="number"
                      value={String(draft.sequence)}
                      onChange={(event) => updateDraft("sequence", Number(event.target.value) || 0)}
                    />
                  </FormField>
                  <FormField label="Required Outputs" htmlFor="scene-plan-required-outputs">
                    <div id="scene-plan-required-outputs" className="scene-planning-checklist">
                      {REQUIRED_OUTPUT_KINDS.map((kind) => (
                        <label key={kind} className="scene-planning-checkbox-row">
                          <input
                            type="checkbox"
                            checked={draft.required_outputs.includes(kind)}
                            onChange={() =>
                              updateDraft("required_outputs", toggleListValue(draft.required_outputs, kind))
                            }
                          />
                          <span>{humanize(kind)}</span>
                        </label>
                      ))}
                    </div>
                  </FormField>
                  <FormField label="Transition" htmlFor="scene-plan-transition">
                    <select
                      id="scene-plan-transition"
                      className="numeria-text-input"
                      value={draft.transition ?? ""}
                      onChange={(event) => updateDraft("transition", event.target.value || null)}
                    >
                      <option value="">-- none --</option>
                      {TRANSITION_KINDS.map((kind) => (
                        <option key={kind} value={kind}>
                          {humanize(kind)}
                        </option>
                      ))}
                    </select>
                  </FormField>
                  <FormField label="Estimated Duration (seconds)" htmlFor="scene-plan-duration">
                    <TextInput
                      id="scene-plan-duration"
                      type="number"
                      value={draft.estimated_duration_seconds != null ? String(draft.estimated_duration_seconds) : ""}
                      onChange={(event) =>
                        updateDraft(
                          "estimated_duration_seconds",
                          event.target.value === "" ? null : Number(event.target.value),
                        )
                      }
                    />
                  </FormField>
                  <FormField label="Notes" htmlFor="scene-plan-notes">
                    <TextArea
                      id="scene-plan-notes"
                      value={draft.notes}
                      onChange={(event) => updateDraft("notes", event.target.value)}
                    />
                  </FormField>
                </div>
              </>
            )}
          </section>

          <section className="scene-planning-inspector">
            {!creating && detail && (
              <>
                {sceneWorkspace && (
                  <Card title="Scene Workspace" padding="medium" className="scene-planning-workspace-card">
                    <div className="scene-planning-workspace-nav">
                      <Button
                        variant="secondary"
                        disabled={!previousTimelineEntry}
                        onClick={() => {
                          if (previousTimelineEntry) {
                            setCreating(false);
                            setSelectedId(previousTimelineEntry.scene_plan_id);
                          }
                        }}
                      >
                        &larr; Previous Scene
                      </Button>
                      <span className="scene-planning-workspace-nav-label">
                        {sceneWorkspace.bookTitle
                          ? `${sceneWorkspace.bookTitle}${
                              sceneWorkspace.pageNumber ? ` -- Page ${sceneWorkspace.pageNumber}` : ""
                            }`
                          : sceneWorkspace.sceneName}
                      </span>
                      <Button
                        variant="secondary"
                        disabled={!nextTimelineEntry}
                        onClick={() => {
                          if (nextTimelineEntry) {
                            setCreating(false);
                            setSelectedId(nextTimelineEntry.scene_plan_id);
                          }
                        }}
                      >
                        Next Scene &rarr;
                      </Button>
                    </div>

                    <div className="scene-planning-workspace-status-grid">
                      <NativeWriteButton requires="canon.write"
                        type="button"
                        className="scene-planning-workspace-status"
                        onClick={() => openWorkspaceSection("artwork", resolvedSceneId)}
                      >
                        <span>Artwork</span>
                        <Badge tone={workspaceStateTone(sceneWorkspace.artworkState)}>
                          {sceneWorkspace.artworkDetail}
                        </Badge>
                      </NativeWriteButton>
                      <NativeWriteButton requires="canon.write"
                        type="button"
                        className="scene-planning-workspace-status"
                        onClick={() => openWorkspaceSection("artwork", resolvedSceneId)}
                      >
                        <span>Voice</span>
                        <Badge tone={workspaceStateTone(sceneWorkspace.voiceState)}>
                          {sceneWorkspace.voiceDetail}
                        </Badge>
                      </NativeWriteButton>
                      <NativeWriteButton requires="canon.write"
                        type="button"
                        className="scene-planning-workspace-status"
                        onClick={() => openWorkspaceSection("animation", resolvedSceneId)}
                      >
                        <span>Animation</span>
                        <Badge tone={workspaceStateTone(sceneWorkspace.animationState)}>
                          {sceneWorkspace.animationDetail}
                        </Badge>
                      </NativeWriteButton>
                      {sceneWorkspace.bookId && (
                        <NativeWriteButton requires="canon.write"
                          type="button"
                          className="scene-planning-workspace-status"
                          onClick={() => openWorkspaceSection("books", sceneWorkspace.bookId)}
                        >
                          <span>Book</span>
                          <Badge tone="neutral">
                            {sceneWorkspace.pageNumber ? `Page ${sceneWorkspace.pageNumber}` : "Not placed"}
                          </Badge>
                        </NativeWriteButton>
                      )}
                    </div>

                    {/* v1.14.0 -- "Unified Creative Workspace". Now the
                       shared `DependencyPanel` (spec's named
                       component) instead of a bespoke inline chip
                       list -- same "Used By" data, same click-to-open
                       behavior, just consistent with every other
                       Studio that adopts this component. "Depends On"
                       is intentionally left empty here (see
                       DependencyPanel.tsx's own header comment). */}
                    {sceneWorkspace.usedBy.length > 0 && (
                      <DependencyPanel usedBy={sceneWorkspace.usedBy} />
                    )}
                  </Card>
                )}
                <BibleResolvedSpecificationPanel
                  fields={resolvedFields}
                  resolutionError={detail.resolution_error}
                  version={detail.resolved?.version}
                  unresolvedHint="Not yet resolvable -- the Book must resolve, `sequence` must be a whole number, and `purpose` must be filled in."
                />
                <BibleDiagnosticsPanel warnings={diagnosticMessages} />
                <BibleUsagePanel
                  items={usageItems}
                  emptyMessage="No Artwork/Voice Takes have been generated for this Scene Plan yet."
                />
              </>
            )}
            {(creating || !detail) && (
              <StatusMessage tone="info">
                The Inspector (resolved specification, diagnostics, usage) becomes available once a
                Scene Plan is saved.
              </StatusMessage>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}

export default ScenePlanningStudio;
