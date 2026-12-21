import { useEffect, useState } from "react";

import {
  createCharacterReferenceSet,
  getCharacterReferenceSet,
  listCharacterReferenceSets,
  listPublishedTakes,
  listRoles,
  publishCharacterReferenceSet,
  updateCharacterReferenceSet,
  type CharacterReferenceSetDetail,
  type CharacterReferenceSetGovernedFields,
  type CharacterReferenceSetSummary,
  type PublishedTakeOption,
  type ReferenceEntry,
} from "../../api/characterReferenceSet";
import { Badge, Button, FormField, StatusMessage } from "../../components/ui";
import type { BadgeTone } from "../../components/ui";
import {
  BibleDiagnosticsPanel,
  BibleMetadataPanel,
  BibleResolvedSpecificationPanel,
  BibleUsagePanel,
  type BibleResolvedField,
  type BibleUsageItem,
} from "../../components/bible";

function emptyFields(characterId: string): CharacterReferenceSetGovernedFields {
  return { name: "", character_id: characterId, is_active: false, references: [] };
}

function fieldsFromDetail(detail: CharacterReferenceSetDetail): CharacterReferenceSetGovernedFields {
  return {
    ...detail.fields,
    references: detail.fields.references.map((entry) => ({ ...entry })),
  };
}

function usageStatusTone(item: { approval_status: string; published: boolean }): BadgeTone {
  if (item.published) return "success";
  if (item.approval_status === "approved") return "success";
  if (item.approval_status === "rejected") return "danger";
  return "neutral";
}

function humanizeRole(role: string): string {
  return role
    .split("_")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

interface CharacterReferenceSetSectionProps {
  characterId: string;
  characterName: string;
}

/** v1.5.0 -- "Character Reference Set Foundation". A new section
 * inside Character Appearance Studio (not a separate top-level
 * Studio page, per the product's own framing: this is production
 * *execution* machinery riding alongside the Appearance Bible it
 * complements, not a new creative-specification surface). Governs
 * which already-*published* Artwork Takes are this Character's
 * authoritative visual references -- Canon points only at Canon:
 * every option the reference picker offers comes from
 * `/published-takes`, never an arbitrary upload. Reuses the same
 * shared `components/bible/` panels every other governed-Canon
 * "Bible" Studio in this codebase already stands on. */
export function CharacterReferenceSetSection({
  characterId,
  characterName,
}: CharacterReferenceSetSectionProps) {
  const [referenceSets, setReferenceSets] = useState<CharacterReferenceSetSummary[]>([]);
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState<string | null>(null);

  const [roles, setRoles] = useState<string[]>([]);
  const [publishedTakes, setPublishedTakes] = useState<PublishedTakeOption[]>([]);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<CharacterReferenceSetDetail | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);

  const [draft, setDraft] = useState<CharacterReferenceSetGovernedFields | null>(null);
  const [creating, setCreating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionNote, setActionNote] = useState<string | null>(null);

  function refreshList(selectAfter?: string) {
    setListLoading(true);
    setListError(null);
    listCharacterReferenceSets()
      .then((response) => {
        const forCharacter = response.filter((item) => item.character_id === characterId);
        setReferenceSets(forCharacter);
        if (selectAfter) {
          setSelectedId(selectAfter);
        } else if (!selectedId && forCharacter.length > 0) {
          setSelectedId(forCharacter[0].id);
        } else if (forCharacter.length === 0) {
          setSelectedId(null);
          setDetail(null);
        }
      })
      .catch((error: Error) => setListError(error.message))
      .finally(() => setListLoading(false));
  }

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => {
    setSelectedId(null);
    setDetail(null);
    setCreating(false);
    refreshList();
  }, [characterId]);

  useEffect(() => {
    listRoles()
      .then(setRoles)
      .catch(() => setRoles([]));
  }, []);

  useEffect(() => {
    listPublishedTakes(characterId)
      .then(setPublishedTakes)
      .catch(() => setPublishedTakes([]));
  }, [characterId]);

  useEffect(() => {
    if (!selectedId || creating) {
      return;
    }
    let cancelled = false;
    setDetailError(null);
    setActionError(null);
    setActionNote(null);
    getCharacterReferenceSet(selectedId)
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
    setDraft(emptyFields(characterId));
    setActionError(null);
    setActionNote(null);
  }

  function cancelCreate() {
    setCreating(false);
    setDraft(detail ? fieldsFromDetail(detail) : null);
  }

  function updateDraft<K extends keyof CharacterReferenceSetGovernedFields>(
    key: K,
    value: CharacterReferenceSetGovernedFields[K],
  ) {
    setDraft((current) => (current ? { ...current, [key]: value } : current));
  }

  function addReferenceRow() {
    setDraft((current) => {
      if (!current) return current;
      const nextRole = roles.find((role) => !current.references.some((r) => r.role === role));
      const entry: ReferenceEntry = {
        role: nextRole ?? roles[0] ?? "",
        artwork_take_id: "",
        checksum: "",
        take_label: "",
        published: false,
      };
      return { ...current, references: [...current.references, entry] };
    });
  }

  function updateReferenceRow(index: number, patch: Partial<ReferenceEntry>) {
    setDraft((current) => {
      if (!current) return current;
      const references = current.references.map((entry, i) =>
        i === index ? { ...entry, ...patch } : entry,
      );
      return { ...current, references };
    });
  }

  function removeReferenceRow(index: number) {
    setDraft((current) => {
      if (!current) return current;
      return { ...current, references: current.references.filter((_, i) => i !== index) };
    });
  }

  async function handleSave() {
    if (!draft) return;
    setSaving(true);
    setActionError(null);
    setActionNote(null);
    try {
      if (creating) {
        const created = await createCharacterReferenceSet(draft);
        setCreating(false);
        refreshList(created.id);
        setActionNote(`Created ${created.id} as a draft.`);
      } else if (selectedId) {
        const updated = await updateCharacterReferenceSet(selectedId, draft);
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
      const updated = await publishCharacterReferenceSet(selectedId);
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

  const resolvedFields: BibleResolvedField[] | null = detail?.resolved
    ? detail.resolved.references.map((reference) => ({
        label: humanizeRole(reference.role),
        value: `${reference.artwork_take_id} (checksum ${reference.checksum.slice(0, 12)}...)`,
      }))
    : null;

  const usageItems: BibleUsageItem[] = (detail?.usage ?? []).map((item) => ({
    id: item.take_id,
    label: item.label,
    status: item.published ? "Published" : item.approval_status || "pending",
    statusTone: usageStatusTone(item),
  }));

  return (
    <section className="character-reference-set-section">
      <header className="character-reference-set-section-header">
        <div>
          <h3>Reference Set</h3>
          <p className="character-reference-set-section-description">
            Which already-published Artwork Takes are {characterName || "this Character"}'s
            authoritative visual references -- structured pointers a reference-capable provider
            can use alongside the prompt, never folded into prompt text.
          </p>
        </div>
        <Button variant="secondary" onClick={startCreate}>
          + New Reference Set
        </Button>
      </header>

      {listLoading && <p className="character-reference-set-status">Loading...</p>}
      {listError && <StatusMessage tone="danger">{listError}</StatusMessage>}

      {!listLoading && referenceSets.length > 0 && !creating && (
        <ul className="character-reference-set-list">
          {referenceSets.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                className={
                  "character-reference-set-list-item" +
                  (item.id === selectedId ? " character-reference-set-list-item-active" : "")
                }
                onClick={() => setSelectedId(item.id)}
              >
                <span>{item.name}</span>
                <span className="character-reference-set-list-meta">
                  <Badge tone={item.status === "CANON" ? "success" : "neutral"}>
                    {item.status}
                  </Badge>
                  {item.is_effective_active && <Badge tone="brand">Active</Badge>}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}

      {!listLoading && referenceSets.length === 0 && !creating && (
        <p className="character-reference-set-status">
          No Reference Set yet for {characterName || "this Character"}.
        </p>
      )}

      {detailError && <StatusMessage tone="danger">{detailError}</StatusMessage>}

      {draft && (creating || detail) && (
        <div className="character-reference-set-detail">
          <div className="character-reference-set-detail-actions">
            <Button requires="canon.write" onClick={handleSave} disabled={saving || !draft.name}>
              {saving ? "Saving..." : creating ? "Create Draft" : "Save"}
            </Button>
            {creating && (
              <Button variant="ghost" onClick={cancelCreate}>
                Cancel
              </Button>
            )}
            {!creating && detail && detail.status !== "CANON" && (
              <Button requires="canon.write"
                variant="secondary"
                onClick={handlePublish}
                disabled={publishing || !detail.resolved}
                title={
                  detail.resolved
                    ? undefined
                    : "Every reference must point at a published, checksummed Artwork Take"
                }
              >
                {publishing ? "Publishing..." : "Publish"}
              </Button>
            )}
          </div>

          {actionError && <StatusMessage tone="danger">{actionError}</StatusMessage>}
          {actionNote && <StatusMessage tone="success">{actionNote}</StatusMessage>}

          {!creating && detail && (
            <BibleMetadataPanel
              id={detail.id}
              status={detail.status}
              isDefault={detail.is_effective_active}
              rows={[{ label: "Character", value: characterName || characterId }]}
            />
          )}

          <div className="character-reference-set-form">
            <FormField label="Name" htmlFor="reference-set-name" required>
              <input
                id="reference-set-name"
                className="numeria-text-input"
                value={draft.name}
                onChange={(event) => updateDraft("name", event.target.value)}
              />
            </FormField>

            <label className="character-reference-set-checkbox-row">
              <input
                type="checkbox"
                checked={draft.is_active}
                onChange={(event) => updateDraft("is_active", event.target.checked)}
              />
              <span>
                Active -- this is the one Reference Set generation should use for{" "}
                {characterName || "this Character"}
              </span>
            </label>

            <FormField
              label="References"
              htmlFor="reference-set-references"
              description="Each row points a governed role at one published Artwork Take. Only published takes for this Character are offered."
              action={
                <Button variant="ghost" onClick={addReferenceRow}>
                  + Add Reference
                </Button>
              }
            >
              <div id="reference-set-references" className="character-reference-set-rows">
                {draft.references.length === 0 && (
                  <p className="character-reference-set-status">No references yet.</p>
                )}
                {draft.references.map((entry, index) => {
                  const take = publishedTakes.find((t) => t.take_id === entry.artwork_take_id);
                  const missingChecksum = Boolean(take && !take.has_checksum);
                  return (
                    <div className="character-reference-set-row" key={index}>
                      <select
                        className="numeria-text-input"
                        value={entry.role}
                        onChange={(event) =>
                          updateReferenceRow(index, { role: event.target.value })
                        }
                      >
                        <option value="">-- role --</option>
                        {roles.map((role) => (
                          <option key={role} value={role}>
                            {humanizeRole(role)}
                          </option>
                        ))}
                      </select>
                      <select
                        className="numeria-text-input"
                        value={entry.artwork_take_id}
                        onChange={(event) =>
                          updateReferenceRow(index, { artwork_take_id: event.target.value })
                        }
                      >
                        <option value="">-- published take --</option>
                        {publishedTakes.map((option) => (
                          <option key={option.take_id} value={option.take_id}>
                            {option.label}
                            {option.has_checksum ? "" : " (no checksum yet)"}
                          </option>
                        ))}
                      </select>
                      {missingChecksum && (
                        <span className="character-reference-set-row-warning">
                          This take has no recorded checksum -- it can't resolve yet.
                        </span>
                      )}
                      <Button variant="ghost" onClick={() => removeReferenceRow(index)}>
                        Remove
                      </Button>
                    </div>
                  );
                })}
              </div>
            </FormField>
          </div>

          {!creating && detail && (
            <>
              <BibleResolvedSpecificationPanel
                fields={resolvedFields}
                resolutionError={detail.resolution_error}
                version={detail.resolved?.version}
                unresolvedHint="Not yet resolvable -- every reference must point at a published, checksummed Artwork Take, and status must be CANON."
              />
              <BibleDiagnosticsPanel warnings={detail.validation_warnings} />
              <BibleUsagePanel
                items={usageItems}
                emptyMessage="No Artwork Takes have been generated with this Reference Set yet."
              />
            </>
          )}
        </div>
      )}
    </section>
  );
}

export default CharacterReferenceSetSection;
