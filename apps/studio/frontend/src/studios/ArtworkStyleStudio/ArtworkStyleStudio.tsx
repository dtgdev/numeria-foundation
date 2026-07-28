import { useEffect, useMemo, useState } from "react";

import "./ArtworkStyleStudio.css";

import {
  createStyleBible,
  getStyleBible,
  listStyleBibles,
  publishStyleBible,
  updateStyleBible,
  type StyleBibleDetail,
  type StyleBibleGovernedFields,
  type StyleBibleSummary,
} from "../../api/artworkStyle";
import { Badge, Button, FormField, Icon, StatusMessage, TextInput } from "../../components/ui";

//  Mirrors `numeria_forge.style.vocabulary`'s closed vocabularies
//  exactly -- single source of truth lives there; this is the "offer
//  a picker of valid choices" reader that module's own docstring
//  anticipates. Kept in sync by hand since the frontend has no
//  Python import path into the backend package.
const LINE_STYLES = ["thin", "medium", "thick", "varied", "none"];
const LIGHTING_OPTIONS = ["bright", "soft", "dramatic", "moody", "natural"];
const RENDERING_OPTIONS = [
  "painterly",
  "flat",
  "cel-shaded",
  "watercolor",
  "digital",
  "sketch",
];
const CAMERA_OPTIONS = ["cinematic", "flat", "dynamic", "eye-level", "wide"];

const HEX_COLOR_PATTERN = /^#[0-9A-Fa-f]{6}$/;

function emptyFields(): StyleBibleGovernedFields {
  return {
    name: "",
    style_family: "",
    color_palette: { primary: [] },
    line_style: "",
    lighting: "",
    rendering: "",
    camera: "",
    humor: null,
    target_age: null,
    description: null,
  };
}

function fieldsFromDetail(detail: StyleBibleDetail): StyleBibleGovernedFields {
  return {
    ...detail.fields,
    color_palette: { primary: [...detail.fields.color_palette.primary] },
  };
}

/** v1.1.0 -- "Artwork Style Bible Foundation". Browse, author, and
 * preview `StyleBible` Canon records -- the visual equivalent of a
 * Character Bible, and (once published) the governed source every
 * artwork provider now draws its visual language from. Deliberately
 * no image-generation control anywhere on this page: this Studio
 * only ever writes the `StyleBible` record itself; generating a real
 * illustration from it stays on Artwork Studio /
 * `ArtworkAuthoringPanel`, unchanged. */
export function ArtworkStyleStudio() {
  const [styleBibles, setStyleBibles] = useState<StyleBibleSummary[] | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<StyleBibleDetail | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);

  const [draft, setDraft] = useState<StyleBibleGovernedFields | null>(null);
  const [creating, setCreating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionNote, setActionNote] = useState<string | null>(null);

  function refreshList(selectAfter?: string) {
    setLoading(true);
    setListError(null);
    listStyleBibles()
      .then((response) => {
        setStyleBibles(response);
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
    if (!selectedId || creating) {
      return;
    }
    let cancelled = false;
    setDetailError(null);
    setActionError(null);
    setActionNote(null);
    getStyleBible(selectedId)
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

  function updateDraft<K extends keyof StyleBibleGovernedFields>(
    key: K,
    value: StyleBibleGovernedFields[K],
  ) {
    setDraft((current) => (current ? { ...current, [key]: value } : current));
  }

  function updatePaletteText(text: string) {
    const colors = text
      .split(",")
      .map((entry) => entry.trim())
      .filter(Boolean);
    updateDraft("color_palette", { primary: colors });
  }

  async function handleSave() {
    if (!draft) return;
    setSaving(true);
    setActionError(null);
    setActionNote(null);
    try {
      if (creating) {
        const created = await createStyleBible(draft);
        setCreating(false);
        refreshList(created.id);
        setActionNote(`Created ${created.id} as a draft.`);
      } else if (selectedId) {
        const updated = await updateStyleBible(selectedId, draft);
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
      const updated = await publishStyleBible(selectedId);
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

  const invalidColors = useMemo(() => {
    if (!draft) return [];
    return draft.color_palette.primary.filter((color) => !HEX_COLOR_PATTERN.test(color));
  }, [draft]);

  return (
    <div className="artwork-style-studio">
      <aside className="artwork-style-rail">
        <header className="artwork-style-rail-header">
          <h1>Artwork Style</h1>
          <Button variant="secondary" onClick={startCreate}>
            <Icon name="plus" size={14} /> New
          </Button>
        </header>
        <p className="artwork-style-rail-description">
          The governed Style Bible every artwork provider now reads
          from -- Character + Story + Scene + Style Bible drives every
          prompt. No image generation lives here.
        </p>

        {loading && <p className="artwork-style-status">Loading...</p>}
        {listError && (
          <StatusMessage tone="danger">{listError}</StatusMessage>
        )}

        <ul className="artwork-style-list">
          {(styleBibles ?? []).map((bible) => (
            <li key={bible.id}>
              <button
                type="button"
                className={
                  "artwork-style-list-item" +
                  (bible.id === selectedId && !creating
                    ? " artwork-style-list-item-active"
                    : "")
                }
                onClick={() => {
                  setCreating(false);
                  setSelectedId(bible.id);
                }}
              >
                <span className="artwork-style-list-name">{bible.name}</span>
                <span className="artwork-style-list-meta">
                  <Badge tone={bible.status === "CANON" ? "success" : "neutral"}>
                    {bible.status}
                  </Badge>
                  {bible.is_default && <Badge tone="brand">Default</Badge>}
                </span>
              </button>
            </li>
          ))}
        </ul>
      </aside>

      <section className="artwork-style-detail">
        {detailError && <StatusMessage tone="danger">{detailError}</StatusMessage>}

        {!creating && !detail && !detailError && (
          <p className="artwork-style-status">
            Select a Style Bible, or create a new one.
          </p>
        )}

        {draft && (creating || detail) && (
          <>
            <header className="artwork-style-detail-header">
              <div>
                <h2>{creating ? "New Style Bible" : detail?.id}</h2>
                {!creating && detail && (
                  <span className="artwork-style-detail-subtitle">
                    <Badge tone={detail.status === "CANON" ? "success" : "neutral"}>
                      {detail.status}
                    </Badge>
                    {detail.is_default && <Badge tone="brand">Default</Badge>}
                  </span>
                )}
              </div>
              <div className="artwork-style-detail-actions">
                {creating && (
                  <Button variant="ghost" onClick={cancelCreate}>
                    Cancel
                  </Button>
                )}
                <Button onClick={handleSave} disabled={saving || !draft.name}>
                  {saving ? "Saving..." : creating ? "Create Draft" : "Save"}
                </Button>
                {!creating && detail && detail.status !== "CANON" && (
                  <Button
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

            <div className="artwork-style-form">
              <FormField label="Name" htmlFor="style-name" required>
                <TextInput
                  id="style-name"
                  value={draft.name}
                  onChange={(event) => updateDraft("name", event.target.value)}
                />
              </FormField>

              <FormField
                label="Style Family"
                htmlFor="style-family"
                description="A short, freeform label for this visual identity (e.g. 'storybook-warm')."
              >
                <TextInput
                  id="style-family"
                  value={draft.style_family}
                  onChange={(event) => updateDraft("style_family", event.target.value)}
                />
              </FormField>

              <FormField
                label="Primary Color Palette"
                htmlFor="style-palette"
                description="Comma-separated #RRGGBB hex colors."
                error={invalidColors.length > 0
                  ? `Not valid hex colors: ${invalidColors.join(", ")}`
                  : undefined}
              >
                <TextInput
                  id="style-palette"
                  value={draft.color_palette.primary.join(", ")}
                  onChange={(event) => updatePaletteText(event.target.value)}
                  invalid={invalidColors.length > 0}
                />
                {draft.color_palette.primary.length > 0 && (
                  <div className="artwork-style-swatches">
                    {draft.color_palette.primary.map((color, index) => (
                      <span
                        key={`${color}-${index}`}
                        className="artwork-style-swatch"
                        style={
                          HEX_COLOR_PATTERN.test(color)
                            ? { backgroundColor: color }
                            : undefined
                        }
                        title={color}
                      />
                    ))}
                  </div>
                )}
              </FormField>

              <div className="artwork-style-form-grid">
                <FormField label="Line Style" htmlFor="style-line">
                  <select
                    id="style-line"
                    className="numeria-text-input"
                    value={draft.line_style}
                    onChange={(event) => updateDraft("line_style", event.target.value)}
                  >
                    <option value="">-- select --</option>
                    {LINE_STYLES.map((option) => (
                      <option key={option} value={option}>
                        {option}
                      </option>
                    ))}
                  </select>
                </FormField>

                <FormField label="Lighting" htmlFor="style-lighting">
                  <select
                    id="style-lighting"
                    className="numeria-text-input"
                    value={draft.lighting}
                    onChange={(event) => updateDraft("lighting", event.target.value)}
                  >
                    <option value="">-- select --</option>
                    {LIGHTING_OPTIONS.map((option) => (
                      <option key={option} value={option}>
                        {option}
                      </option>
                    ))}
                  </select>
                </FormField>

                <FormField label="Rendering" htmlFor="style-rendering">
                  <select
                    id="style-rendering"
                    className="numeria-text-input"
                    value={draft.rendering}
                    onChange={(event) => updateDraft("rendering", event.target.value)}
                  >
                    <option value="">-- select --</option>
                    {RENDERING_OPTIONS.map((option) => (
                      <option key={option} value={option}>
                        {option}
                      </option>
                    ))}
                  </select>
                </FormField>

                <FormField label="Camera" htmlFor="style-camera">
                  <select
                    id="style-camera"
                    className="numeria-text-input"
                    value={draft.camera}
                    onChange={(event) => updateDraft("camera", event.target.value)}
                  >
                    <option value="">-- select --</option>
                    {CAMERA_OPTIONS.map((option) => (
                      <option key={option} value={option}>
                        {option}
                      </option>
                    ))}
                  </select>
                </FormField>
              </div>

              <FormField
                label="Humor"
                htmlFor="style-humor"
                description="Optional -- the tone of any visual humor (e.g. 'gentle, sight-gag friendly')."
              >
                <TextInput
                  id="style-humor"
                  value={draft.humor ?? ""}
                  onChange={(event) => updateDraft("humor", event.target.value || null)}
                />
              </FormField>

              <div className="artwork-style-form-grid">
                <FormField label="Target Age -- Min" htmlFor="style-age-min">
                  <TextInput
                    id="style-age-min"
                    type="number"
                    value={draft.target_age?.min ?? ""}
                    onChange={(event) =>
                      updateDraft("target_age", {
                        min: event.target.value ? Number(event.target.value) : null,
                        max: draft.target_age?.max ?? null,
                      })
                    }
                  />
                </FormField>
                <FormField label="Target Age -- Max" htmlFor="style-age-max">
                  <TextInput
                    id="style-age-max"
                    type="number"
                    value={draft.target_age?.max ?? ""}
                    onChange={(event) =>
                      updateDraft("target_age", {
                        min: draft.target_age?.min ?? null,
                        max: event.target.value ? Number(event.target.value) : null,
                      })
                    }
                  />
                </FormField>
              </div>

              <FormField label="Description" htmlFor="style-description">
                <TextInput
                  id="style-description"
                  value={draft.description ?? ""}
                  onChange={(event) => updateDraft("description", event.target.value || null)}
                />
              </FormField>
            </div>

            {!creating && detail && (
              <section className="artwork-style-preview">
                <h3>Resolved Specification</h3>
                {detail.resolved ? (
                  <dl className="artwork-style-preview-grid">
                    <div>
                      <dt>Style Family</dt>
                      <dd>{detail.resolved.style_family}</dd>
                    </div>
                    <div>
                      <dt>Line Style</dt>
                      <dd>{detail.resolved.line_style}</dd>
                    </div>
                    <div>
                      <dt>Lighting</dt>
                      <dd>{detail.resolved.lighting}</dd>
                    </div>
                    <div>
                      <dt>Rendering</dt>
                      <dd>{detail.resolved.rendering}</dd>
                    </div>
                    <div>
                      <dt>Camera</dt>
                      <dd>{detail.resolved.camera}</dd>
                    </div>
                    <div>
                      <dt>Resolver Version</dt>
                      <dd>{detail.resolved.version}</dd>
                    </div>
                  </dl>
                ) : (
                  <StatusMessage tone="warning">
                    {detail.resolution_error ??
                      "Not yet resolvable -- every governed field must be filled in and status must be CANON."}
                  </StatusMessage>
                )}

                {detail.validation_warnings.length > 0 && (
                  <div className="artwork-style-warnings">
                    <h4>Validator Warnings</h4>
                    <ul>
                      {detail.validation_warnings.map((warning, index) => (
                        <li key={index}>{warning}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </section>
            )}
          </>
        )}
      </section>
    </div>
  );
}

export default ArtworkStyleStudio;
