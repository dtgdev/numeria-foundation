import type { ArtworkTakeSummary } from "../../api/artwork-authoring";
import type { BadgeTone } from "../../components/ui";

/** v1.14.2 -- "Artwork Take Gallery & Published Image Replacement".
 * Pure, side-effect-free helpers shared by `PublishedArtworkCard` /
 * `ArtworkTakeGallery` / `ArtworkTakeThumbnail` / `ArtworkTakePreview`
 * / `ArtworkTakeComparison` / `PublishTakeDialog`.
 *
 * `statusTone`/`statusLabel`/`qualityTone` are the same functions
 * `ArtworkGenerationPanel.tsx` already defined locally (v1.6.4/
 * v1.6.5) -- centralized here so both the panel's own Result Card and
 * every new gallery component render an identical status vocabulary,
 * rather than two copies drifting apart. No new backend endpoint:
 * every field these helpers read (`approval_status`, `published`,
 * `quality.status`, `generation.provider_id`, `generation.
 * requested_at`) already comes back on `ArtworkTakeSummary` from the
 * existing `GET /api/artwork-authoring/artwork/{id}` response --
 * that endpoint already resolves every take belonging to one
 * Artwork/SceneArtwork slot, which is exactly the gallery's data
 * source (see docs/architecture/ARTWORK_TAKE_GALLERY.md). */

export function statusTone(status: string): BadgeTone {
  if (status === "approved") return "warning";
  if (status === "rejected") return "danger";
  return "brand";
}

export function statusLabel(status: string): string {
  if (status === "draft") return "Generated";
  if (status === "approved") return "Approved";
  if (status === "rejected") return "Rejected";
  return status;
}

export function qualityTone(status: string | undefined): BadgeTone {
  if (status === "PASS") return "success";
  if (status === "WARNING") return "warning";
  if (status === "FAIL") return "danger";
  return "neutral";
}

/** v1.16.0 -- "Character Identity Consistency for Production". Reads
 * a take-level (or per-Character) `IdentityReport`/`IdentityCharacterResult`
 * `status`/`effective_status` value, never the sibling `quality.status`
 * -- the two evaluation systems never share a badge vocabulary. */
export function identityTone(status: string | undefined): BadgeTone {
  if (status === "passed") return "success";
  if (status === "needs_review") return "warning";
  if (status === "failed") return "danger";
  if (status === "evaluation_error") return "danger";
  if (status === "overridden") return "warning";
  return "neutral";
}

export function identityLabel(status: string | undefined): string {
  if (status === "passed") return "Identity: Passed";
  if (status === "needs_review") return "Identity: Needs Review";
  if (status === "failed") return "Identity: Failed";
  if (status === "evaluation_error") return "Identity: Evaluation Error";
  if (status === "overridden") return "Identity: Overridden";
  if (status === "skipped") return "Identity: Skipped";
  return status ? `Identity: ${status}` : "Identity";
}

export type TakeFilterKey = "all" | "published" | "approved" | "draft" | "rejected";

export const TAKE_FILTERS: { key: TakeFilterKey; label: string }[] = [
  { key: "all", label: "All" },
  { key: "published", label: "Published" },
  { key: "approved", label: "Approved" },
  { key: "draft", label: "Draft" },
  { key: "rejected", label: "Rejected" },
];

export function matchesFilter(take: ArtworkTakeSummary, filter: TakeFilterKey): boolean {
  if (filter === "all") return true;
  if (filter === "published") return take.published;
  return take.approval_status === filter;
}

export function filterTakes(
  takes: ArtworkTakeSummary[],
  filter: TakeFilterKey,
): ArtworkTakeSummary[] {
  return takes.filter((take) => matchesFilter(take, filter));
}

/** Count of takes per filter bucket, for the filter chips' own count
 * badges -- computed once per render from the same `takes` array the
 * grid itself filters, so the two can never disagree. */
export function takeFilterCounts(takes: ArtworkTakeSummary[]): Record<TakeFilterKey, number> {
  return {
    all: takes.length,
    published: takes.filter((take) => take.published).length,
    approved: takes.filter((take) => take.approval_status === "approved").length,
    draft: takes.filter((take) => take.approval_status === "draft").length,
    rejected: takes.filter((take) => take.approval_status === "rejected").length,
  };
}

/** 1-based position within `takes`' own array order -- the same
 * "Attempt N" convention `ArtworkGenerationPanel.tsx`'s History list
 * already used (array order is generation order; the backend never
 * reorders `list_takes()`'s own append-only sequence). Returns `null`
 * when the take isn't found (defensive only -- shouldn't happen for
 * any take actually rendered from this same array). */
export function attemptNumber(takes: ArtworkTakeSummary[], takeId: string): number | null {
  const index = takes.findIndex((take) => take.id === takeId);
  return index === -1 ? null : index + 1;
}

/** The take a gallery should treat as "published" -- `null` when
 * nothing in this Target's history has ever been published yet
 * (matches the backend's own `published_take_id: string | null`). */
export function findPublishedTake(takes: ArtworkTakeSummary[]): ArtworkTakeSummary | null {
  return takes.find((take) => take.published) ?? null;
}

export function formatGeneratedAt(value: unknown): string {
  if (typeof value !== "string" || !value) return "Unknown date";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export function providerLabel(take: ArtworkTakeSummary): string {
  const providerId = take.generation.provider_id;
  const providerVersion = take.generation.provider_version;
  if (typeof providerId !== "string" || !providerId) return "Unknown provider";
  return providerVersion ? `${providerId} v${String(providerVersion)}` : providerId;
}

/** A take can only ever move `draft -> approved -> published` or
 * `draft -> rejected`; whether it can be published *right now* is
 * narrower still -- only an approved, not-yet-published take
 * qualifies. Centralized here so `ArtworkTakePreview`'s Publish
 * button and `ArtworkTakeComparison`'s "Publish Candidate" button
 * enforce the exact same rule the spec's acceptance criteria names
 * directly: "Do not allow a draft or rejected take to be published
 * directly." */
export function canPublish(take: ArtworkTakeSummary): boolean {
  return take.approval_status === "approved" && !take.published;
}

/** v1.15.0 -- "Creative Interaction & Gallery Experience". A single
 * badge that communicates a take's *actual* lifecycle state at a
 * glance -- `statusLabel()`/`statusTone()` above answer "what is
 * `approval_status`," which for a published take is still just
 * "approved" (identical to an approved-but-unpublished take). This
 * answers the sharper question a producer glancing at the hero image
 * actually has: "is this the live one, or still awaiting a
 * decision?" Prioritizes `published` over `approval_status` so a
 * published take never reads as merely "Approved." */
export function heroStatusLabel(take: ArtworkTakeSummary): string {
  if (take.published) return "Published";
  if (take.approval_status === "approved") return "Approved · Awaiting Publish";
  if (take.approval_status === "rejected") return "Rejected";
  return "Generated";
}

export function heroStatusTone(take: ArtworkTakeSummary): BadgeTone {
  if (take.published) return "success";
  if (take.approval_status === "approved") return "warning";
  if (take.approval_status === "rejected") return "danger";
  return "brand";
}
