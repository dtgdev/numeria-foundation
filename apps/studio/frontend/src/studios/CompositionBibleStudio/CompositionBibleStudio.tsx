import { useEffect, useState } from "react";

import "./CompositionBibleStudio.css";

import {
  createCompositionBible,
  getCompositionBible,
  getCompositionVocabulary,
  listCompositionBibles,
  publishCompositionBible,
  updateCompositionBible,
  type CompositionBibleDetail,
  type CompositionBibleGovernedFields,
  type CompositionBibleSummary,
  type ResolvedCompositionBible,
} from "../../api/compositionBible";
import { Button, FormField, StatusMessage, TextInput } from "../../components/ui";
import type { BadgeTone } from "../../components/ui";
import {
  BibleDiagnosticsPanel,
  BibleMetadataPanel,
  BibleRail,
  BibleResolvedSpecificationPanel,
  BibleUsagePanel,
  type BibleListItem,
  type BibleResolvedField,
  type BibleUsageItem,
} from "../../components/bible";

//  Every single-select governed field, in display order -- labels are
//  derived, never a second hand-typed vocabulary of field names.
const SINGLE_SELECT_FIELDS: Array<{
  key: keyof CompositionBibleGovernedFields;
  label: string;
}> = [
  { key: "camera_distance", label: "Camera Distance" },
  { key: "camera_angle", label: "Camera Angle" },
  { key: "subject_placement", label: "Subject Placement" },
  { key: "reading_direction", label: "Reading Direction" },
  { key: "focus_strategy", label: "Focus Strategy" },
  { key: "background_complexity", label: "Background Complexity" },
  { key: "foreground_density", label: "Foreground Density" },
  { key: "negative_space", label: "Negative Space" },
  { key: "visual_emphasis", label: "Visual Emphasis" },
  { key: "page_orientation", label: "Page Orientation" },
  { key: "text_safe_area", label: "Text-Safe Area" },
  { key: "horizon_position", label: "Horizon Position" },
];

function humanize(value: string): string {
  return value.replace(/_/g, " ");
}

function emptyFields(): CompositionBibleGovernedFields {
  return {
    name: "",
    is_default: false,
    camera_distance: "",
    camera_angle: "",
    subject_placement: "",
    reading_direction: "",
    focus_strategy: "",
    background_complexity: "",
    foreground_density: "",
    negative_space: "",
    visual_emphasis: "",
    page_orientation: "",
    text_safe_area: "",
    horizon_position: "",
    depth_layers: [],
    target_use: [],
    description: null,
  };
}

function fieldsFromDetail(detail: CompositionBibleDetail): CompositionBibleGovernedFields {
  return {
    ...detail.fields,
    depth_layers: [...detail.fields.depth_layers],
    target_use: [...detail.fields.target_use],
  };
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

/** v1.3.0 -- "Composition Bible Foundation". Browse, author, and
 * preview `CompositionBible` Canon records -- how an illustration is
 * framed and balanced (camera, subject placement, reading direction,
 * focus, background/foreground density, negative space, visual
 * emphasis, page orientation, text-safe area, horizon position, depth
 * layering), governed Canon, not a prompt fragment. Feeds
 * `build_portrait_prompt()`/`build_scene_prompt()` alongside (not
 * instead of) a resolved Style Bible / Appearance Bible: this Studio
 * only ever writes the `CompositionBible` record itself; generating a
 * real illustration from it stays on Artwork Studio /
 * `ArtworkAuthoringPanel`, unchanged. Built on the shared
 * `components/bible/` layout, same pattern Artwork Style Studio and
 * Character Appearance Studio already use. Every controlled field's
 * allowed values come from `getCompositionVocabulary()` -- fetched
 * once, never hand-duplicated here -- so this file has no free-form
 * prompt editor and no independently-maintained vocabulary list. */
export function CompositionBibleStudio() {
  const [bibles, setBibles] = useState<CompositionBibleSummary[] | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const [vocabulary, setVocabulary] = useState<Record<string, string[]> | null>(null);
  const [vocabularyError, setVocabularyError] = useState<string | null>(null);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<CompositionBibleDetail | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);

  const [draft, setDraft] = useState<CompositionBibleGovernedFields | null>(null);
  const [creating, setCreating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionNote, setActionNote] = useState<string | null>(null);

  function refreshList(selectAfter?: string) {
    setLoading(true);
    setListError(null);
    listCompositionBibles()
      .then((response) => {
        setBibles(response);
        if (selectAfter) {
          setSelectedId(selectAfter);
        } else if (!selectedId && response.length > 0) {
          setSelectedId(response[0].id);
        }
      })
      .catch((error: Error) => setListError(error.message))
      .finally(() => setLoading(false));
  }

  useEffect(refreshList, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    getCompositionVocabulary()
      .then((response) => setVocabulary(response.fields))
      .catch((error: Error) => setVocabularyError(error.message));
  }, []);

  useEffect(() => {
    if (!selectedId || creating) {
      return;
    }
    let cancelled = false;
    setDetailError(null);
    setActionError(null);
    setActionNote(null);
    getCompositionBible(selectedId)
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
    setCreating(true);
    setDetail(null);
    setDraft(emptyFields());
    setActionError(null);
    setActionNote(null);
  }

  function cancelCreate() {
    setCreating(false);
    setDraft(detail ? fieldsFromDetail(detail) : null);
  }

  function updateDraft<K extends keyof CompositionBibleGovernedFields>(
    key: K,
    value: CompositionBibleGovernedFields[K],
  ) {
    setDraft((current) => (current ? { ...current, [key]: value } : current));
  }

  async function handleSave() {
    if (!draft) return;
    setSaving(true);
    setActionError(null);
    setActionNote(null);
    try {
      if (creating) {
        const created = await createCompositionBible(draft);
        setCreating(false);
        refreshList(created.id);
        setActionNote(`Created ${created.id} as a draft.`);
      } else if (selectedId) {
        const updated = await updateCompositionBible(selectedId, draft);
        setDetail(updated);
        setDraft(fieldsFromDetail(updated));
        refreshList(selectedId);
        setActionNote("Saved.");
      }
    } catch (error) {
      setActionError((error as Error).message);
    } finally {
      setSaving(false);
    }
  }

  async function handlePublish() {
    if (!selectedId) return;
    setPublishing(true);
    setActionError(null);
    setActionNote(null);
    try {
      const updated = await publishCompositionBible(selectedId);
      setDetail(updated);
      setDraft(fieldsFromDetail(updated));
      refreshList(selectedId);
      setActionNote("Published -- status is now CANON.");
    } catch (error) {
      setActionError((error as Error).message);
    } finally {
      setPublishing(false);
    }
  }

  const railItems: BibleListItem[] = (bibles ?? []).map((bible) => ({
    id: bible.id,
    name: bible.name,
    status: bible.status,
    isDefault: bible.is_default,
    subtitle: null,
  }));

  const resolved: ResolvedCompositionBible | null = detail?.resolved ?? null;
  const resolvedFields: BibleResolvedField[] | null = resolved
    ? [
        ...SINGLE_SELECT_FIELDS.map(({ key, label }) => ({
          label,
          value: humanize(String(resolved[key as keyof ResolvedCompositionBible])),
        })),
        { label: "Depth Layers", value: resolved.depth_layers.join(", ") },
        { label: "Target Use", value: resolved.target_use.map(humanize).join(", ") },
      ]
    : null;

  const usageItems: BibleUsageItem[] = (detail?.usage ?? []).map((item) => ({
    id: item.take_id,
    label: item.label,
    status: item.published ? "Published" : item.approval_status || "pending",
    statusTone: usageStatusTone(item),
  }));

  return (
    <div className="composition-bible-studio">
      <BibleRail
        title="Composition"
        description="How a scene is framed, balanced, and visually communicated -- governed Canon, not a prompt fragment. Feeds build_portrait_prompt() and build_scene_prompt() alongside the Foundation's Style Bible and Appearance Bibles. No image generation lives here."
        items={railItems}
        selectedId={selectedId}
        isCreating={creating}
        loading={loading}
        error={listError}
        onSelect={(id) => {
          setCreating(false);
          setSelectedId(id);
        }}
        onCreate={startCreate}
      />

      <section className="composition-bible-detail">
        {vocabularyError && (
          <StatusMessage tone="danger">
            Could not load the controlled vocabulary: {vocabularyError}
          </StatusMessage>
        )}
        {detailError && <StatusMessage tone="danger">{detailError}</StatusMessage>}

        {!creating && !detail && !detailError && (
          <p className="composition-bible-status">
            Select a Composition Bible, or create a new one.
          </p>
        )}

        {draft && (creating || detail) && vocabulary && (
          <>
            <header className="composition-bible-detail-header">
              <h2>{creating ? "New Composition Bible" : detail?.fields.name}</h2>
              <div className="composition-bible-detail-actions">
                {creating && (
                  <Button variant="ghost" onClick={cancelCreate}>
                    Cancel
                  </Button>
                )}
                <Button requires="canon.write" onClick={handleSave} disabled={saving || !draft.name}>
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
                        : "Every governed field must resolve before publishing"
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
              <BibleMetadataPanel
                id={detail.id}
                status={detail.status}
                isDefault={detail.is_default}
                rows={[]}
              />
            )}

            <div className="composition-bible-form">
              <FormField label="Name" htmlFor="composition-name" required>
                <TextInput
                  id="composition-name"
                  value={draft.name}
                  onChange={(event) => updateDraft("name", event.target.value)}
                />
              </FormField>

              <FormField
                label="Active Default"
                htmlFor="composition-is-default"
                description="At most one CANON Composition Bible should be the Foundation's active default at a time."
              >
                <label className="composition-bible-checkbox-row">
                  <input
                    id="composition-is-default"
                    type="checkbox"
                    checked={draft.is_default}
                    onChange={(event) => updateDraft("is_default", event.target.checked)}
                  />
                  <span>Use as the Foundation's default Composition Bible</span>
                </label>
              </FormField>

              <div className="composition-bible-form-grid">
                {SINGLE_SELECT_FIELDS.map(({ key, label }) => (
                  <FormField key={key} label={label} htmlFor={`composition-${key}`}>
                    <select
                      id={`composition-${key}`}
                      className="numeria-text-input"
                      value={draft[key] as string}
                      onChange={(event) => updateDraft(key, event.target.value as never)}
                    >
                      <option value="">-- select --</option>
                      {(vocabulary[key] ?? []).map((option) => (
                        <option key={option} value={option}>
                          {humanize(option)}
                        </option>
                      ))}
                    </select>
                  </FormField>
                ))}
              </div>

              <FormField
                label="Depth Layers"
                htmlFor="composition-depth-layers"
                description="Front-to-back layering, in order (e.g. foreground, then subject, then background)."
              >
                <div id="composition-depth-layers" className="composition-bible-checklist">
                  {(vocabulary.depth_layers ?? []).map((option) => (
                    <label key={option} className="composition-bible-checkbox-row">
                      <input
                        type="checkbox"
                        checked={draft.depth_layers.includes(option)}
                        onChange={() =>
                          updateDraft("depth_layers", toggleListValue(draft.depth_layers, option))
                        }
                      />
                      <span>{humanize(option)}</span>
                    </label>
                  ))}
                </div>
              </FormField>

              <FormField
                label="Target Use"
                htmlFor="composition-target-use"
                description="Which prompt-building contexts this Composition Bible governs."
              >
                <div id="composition-target-use" className="composition-bible-checklist">
                  {(vocabulary.target_use ?? []).map((option) => (
                    <label key={option} className="composition-bible-checkbox-row">
                      <input
                        type="checkbox"
                        checked={draft.target_use.includes(option)}
                        onChange={() =>
                          updateDraft("target_use", toggleListValue(draft.target_use, option))
                        }
                      />
                      <span>{humanize(option)}</span>
                    </label>
                  ))}
                </div>
              </FormField>

              <FormField label="Description" htmlFor="composition-description">
                <TextInput
                  id="composition-description"
                  value={draft.description ?? ""}
                  onChange={(event) =>
                    updateDraft("description", event.target.value || null)
                  }
                />
              </FormField>
            </div>

            {!creating && detail && (
              <>
                <BibleResolvedSpecificationPanel
                  fields={resolvedFields}
                  resolutionError={detail.resolution_error}
                  version={detail.resolved?.version}
                  unresolvedHint="Not yet resolvable -- every governed field must be filled in and status must be CANON."
                />
                <BibleDiagnosticsPanel warnings={detail.validation_warnings} />
                <BibleUsagePanel
                  items={usageItems}
                  emptyMessage="No Artwork Takes have been generated with this Composition Bible yet."
                />
              </>
            )}
          </>
        )}
      </section>
    </div>
  );
}

export default CompositionBibleStudio;
